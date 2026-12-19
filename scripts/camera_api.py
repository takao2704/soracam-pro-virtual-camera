"""Authenticated requests to the selected SoraCam Pro device in Japan."""
import json
from pathlib import Path
from urllib.parse import quote

API = "https://api.soracom.io/v1"


async def camera_api(http, args):
    profile = json.loads((Path.home() / ".soracom" / (args.profile + ".json")).read_text())

    async def request(method, path, **kwargs):
        async with http.request(method, API + path, allow_redirects=False, **kwargs) as response:
            if method == "PATCH" and response.status == 204:
                return None
            if response.status != 200:
                raise RuntimeError(f"SORACOM HTTP {response.status}")
            return await response.json()

    auth = await request("POST", "/auth", json={k: profile[k] for k in ("authKeyId", "authKey")})
    headers = {"X-Soracom-API-Key": auth["apiKey"], "X-Soracom-Token": auth["token"]}
    devices = await request("GET", "/sora_cam_2/devices", headers=headers)
    if isinstance(devices, dict):
        devices = devices["devices"]
    matches = [d for d in devices if isinstance(d, dict) and d.get("name") == args.camera]
    if len(matches) != 1:
        raise RuntimeError("Expected one matching Pro camera")
    device = quote(matches[0]["deviceId"], safe="")

    async def call(method, path, **kwargs):
        result = await request(method, f"/sora_cam_2/sora_cam_pro/devices/{device}/{path}",
                               headers=headers, **kwargs)
        if method == "PATCH" and result is None:
            return None
        if result["deviceId"] != matches[0]["deviceId"]:
            raise RuntimeError("Unexpected camera in response")
        return result

    return call
