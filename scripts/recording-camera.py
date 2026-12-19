"""Follow the newest cloud recording and feed the macOS OBS camera extension."""
import argparse
import asyncio
import contextlib
import io
import logging
import sys
import time
from collections import deque
from datetime import datetime

import aiohttp
import av
import pyvirtualcam
from yarl import URL

from camera_api import camera_api


class PlaybackError(Exception):
    pass


async def fetch(http, url):
    if url.scheme != "https":
        raise PlaybackError("Expected HTTPS media URL")
    async with http.get(url, allow_redirects=False) as response:
        if response.status != 200:
            raise PlaybackError(f"Media HTTP {response.status}")
        return await response.read()


async def playlist(http, call):
    try:
        stream = await call("GET", "recording/stream")
    except RuntimeError as exc:
        if str(exc) == "SORACOM HTTP 404":
            raise PlaybackError("No recent recording available (HTTP 404)") from None
        raise
    if not stream["playList"]:
        raise PlaybackError("No cloud recordings available")
    master = URL(stream["playList"][-1]["url"], encoded=True)
    lines = (await fetch(http, master)).decode().splitlines()
    for line in lines:
        if line and not line.startswith("#"):
            return master.join(URL(line, encoded=True)), stream["expiryTime"] / 1000
    raise PlaybackError("No HLS variant")


def segments(url, data):
    start = None
    for line in data.decode().splitlines():
        if line.startswith("#EXT-X-PROGRAM-DATE-TIME:"):
            start = datetime.fromisoformat(line.split(":", 1)[1]).timestamp()
        elif line and not line.startswith("#") and start is not None:
            yield start, url.join(URL(line, encoded=True))
            start = None


async def follow(http, call, queue):
    # A renewed playlist overlaps the previous one. Use UTC, not sequence numbers.
    last = None
    expires = 0
    failures = 0
    next_poll = 0.0
    while True:
        try:
            if time.time() >= expires - 20:
                url, expires = await playlist(http, call)
                print("Recording playlist ready", flush=True)
            items = list(segments(url, await fetch(http, url)))
            if not items:
                raise PlaybackError("No timestamped segments")
            start, part = items[-1]
            if time.time() - start > 15:
                if last is None:
                    print("Waiting for recent cloud recordings", flush=True)
                await asyncio.sleep(2)
                continue
            if last is None or start > last:
                # Poll just before the next expected publication, then more closely.
                interval = start - items[-2][0] if len(items) > 1 else 2
                next_poll = time.monotonic() + min(interval, 2) - 0.55
                payload = await fetch(http, part)
                if queue.full():
                    queue.get_nowait()
                queue.put_nowait((start, payload, time.time() - start))
                last = start
                failures = 0
            await asyncio.sleep(max(0.25, next_poll - time.monotonic()))
        except (aiohttp.ClientError, TimeoutError, PlaybackError, RuntimeError) as exc:
            failures += 1
            if failures > 4:
                raise
            expires = 0
            reason = str(exc) if isinstance(exc, PlaybackError) else type(exc).__name__
            print(f"Refreshing recording stream ({reason})", flush=True)
            await asyncio.sleep(2 ** failures)


async def play(queue, seconds):
    loop = asyncio.get_running_loop()
    count = 0
    arrivals = deque(maxlen=6)
    delay = None
    with contextlib.ExitStack() as stack:
        camera = None
        deadline = float("inf")
        while True:
            try:
                start, payload, age = await asyncio.wait_for(queue.get(), min(25, deadline - loop.time()))
            except TimeoutError:
                if loop.time() >= deadline:
                    break
                raise PlaybackError("No new recording for 25 seconds. Check cloud recording availability.") from None
            # The first playlist can arrive anywhere in a segment. Avoid locking
            # that initial offset into the rest of the session.
            if delay is None:
                delay = max(age - 1.2, min(age + 0.15, 3.6))
            else:
                arrivals.append(age)
                target = max(arrivals) + 0.15
                delay = max(age - 1.2, delay - 0.1, min(target, delay + 0.2))
            with av.open(io.BytesIO(payload), format="mpegts") as media:
                first = None
                for frame in media.decode(video=0):
                    if first is None:
                        first = frame.time
                    recorded = start + frame.time - first
                    if camera is None:
                        camera = stack.enter_context(pyvirtualcam.Camera(
                            width=1280, height=720, fps=20, backend="obs"))
                        print(f"Recording {frame.width}x{frame.height}, virtual camera open", flush=True)
                        deadline = loop.time() + seconds
                    wait = recorded + delay - time.time()
                    if wait < -0.05:
                        continue
                    if loop.time() >= deadline:
                        break
                    await asyncio.sleep(max(0, min(wait, deadline - loop.time())))
                    if loop.time() >= deadline:
                        break
                    camera.send(frame.reformat(width=1280, height=720, format="rgb24").to_ndarray())
                    count += 1
                    if count == 1 or count % 100 == 0:
                        print(f"Frames: {count}, recording age: {time.time()-recorded:.2f}s", flush=True)
            if loop.time() >= deadline:
                break
    print(f"Stopped after {count} frames", flush=True)


async def main(args):
    logging.disable(logging.CRITICAL)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as http:
        call = await camera_api(http, args)
        queue = asyncio.Queue(maxsize=1)
        async with asyncio.TaskGroup() as group:
            producer = group.create_task(follow(http, call, queue))
            await play(queue, args.seconds)
            producer.cancel()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--camera", required=True)
    parser.add_argument("--seconds", type=int, default=120, choices=range(1, 3601), metavar="1..3600")
    try:
        asyncio.run(main(parser.parse_args()))
    except KeyboardInterrupt:
        pass
    except Exception as error:
        while isinstance(error, ExceptionGroup):
            error = error.exceptions[0]
        print(str(error) if isinstance(error, PlaybackError) else type(error).__name__, file=sys.stderr)
        sys.exit(1)
