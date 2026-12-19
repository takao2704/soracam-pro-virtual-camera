"""Control optical zoom on one SoraCam Pro. Closing restores the starting value."""
import argparse
import asyncio
import tkinter as tk
from tkinter import ttk

import aiohttp
from camera_api import camera_api


class Lens:
    def __init__(self, call):
        self.call = call
        self.original = self.last = None

    async def read(self):
        value = (await self.call("GET", "settings/device")).get("zoom")
        if type(value) is not int or not 100 <= value <= 400:
            raise ValueError("Cannot confirm zoom")
        return value

    async def start(self):
        self.original = self.last = await self.read()

    async def set(self, target):
        if self.original is None or target not in (100, 200, 300, 400, self.original):
            raise ValueError("Invalid zoom")
        current = await self.read()
        if current == target:
            self.last = current
            return
        if current != self.last:
            raise RuntimeError("Zoom changed elsewhere")
        try:
            await self.call("PATCH", "settings/device", json={"zoom": target})
        except (asyncio.TimeoutError, aiohttp.ClientError):
            # The device may have accepted the request before the connection failed.
            if await self.read() == target:
                self.last = target
            raise
        self.last = target
        for _ in range(6):
            await asyncio.sleep(0.5)
            if await self.read() == target:
                return
        raise RuntimeError("Check zoom in the viewer")


async def panel(lens, name):
    await lens.start()
    root = tk.Tk()
    root.title("ソラカメ Pro ｜ 光学ズーム")
    root.resizable(False, False)
    box = ttk.Frame(root, padding=20)
    box.pack()
    ttk.Label(box, text=name, font=("", 16, "bold")).pack()
    status = tk.StringVar(value=f"現在 {lens.original / 100:g} 倍")
    ttk.Label(box, textvariable=status).pack(pady=10)
    row = ttk.Frame(box)
    row.pack()
    commands = asyncio.Queue(maxsize=1)
    busy = closing = False

    def choose(value):
        nonlocal closing
        if value is None:
            closing = True
        elif not busy and not closing and commands.empty():
            commands.put_nowait(value)

    buttons = []
    for i in range(1, 5):
        button = ttk.Button(row, text=f"{i} 倍", width=6, command=lambda n=i: choose(n * 100))
        button.pack(side="left")
        buttons.append(button)
    restore = ttk.Button(box, text=f"元の倍率に戻す（{lens.original/100:g} 倍）",
                         command=lambda: choose(lens.original))
    restore.pack(pady=10)
    buttons.append(restore)
    ttk.Label(box, text="他の視聴者とクラウド録画にも反映されます。").pack()
    ttk.Label(box, text="閉じると元の倍率に戻します。").pack()
    root.protocol("WM_DELETE_WINDOW", lambda: choose(None))
    root.createcommand("tk::mac::Quit", lambda: choose(None))
    task = None
    try:
        while True:
            root.update()
            if commands.empty() and not closing:
                await asyncio.sleep(0.04)
                continue
            value = None if closing else commands.get_nowait()
            busy = True
            for b in buttons:
                b.state(["disabled"])
            status.set("確認中…")
            task = asyncio.create_task(lens.set(lens.original if value is None else value))
            while not task.done():
                root.update()
                await asyncio.sleep(0.04)
            try:
                await task
                if value is None:
                    break
                status.set(f"現在 {value/100:g} 倍")
            except Exception:
                status.set("倍率を確認できません。ビューワーで確認してください。")
                if value is None:
                    from tkinter import messagebox
                    if messagebox.askretrycancel("復元できません", "再試行しますか？ キャンセルする場合はビューワーで倍率を確認してください。"):
                        continue
                    return
            busy = False
            for b in buttons:
                b.state(["!disabled"])
    finally:
        root.destroy()
        if task is not None and not task.done():
            await asyncio.gather(task, return_exceptions=True)
        if not closing and lens.last != lens.original:
            await lens.set(lens.original)


async def main(args):
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as http:
        await panel(Lens(await camera_api(http, args)), args.camera)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--camera", required=True)
    try:
        asyncio.run(main(parser.parse_args()))
    except (Exception, KeyboardInterrupt) as exc:
        raise SystemExit(f"{type(exc).__name__}: ソラカメビューワーで倍率を確認してください。") from None
