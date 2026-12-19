import asyncio
import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

scripts = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(scripts))
Lens = runpy.run_path(str(scripts / "optical-zoom.py"))["Lens"]


class TestLens(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.zoom = 250
        self.writes = []

        async def call(method, path, **kw):
            self.assertEqual(path, "settings/device")
            if method == "GET":
                return {"zoom": self.zoom}
            self.assertEqual(method, "PATCH")
            self.assertEqual(set(kw["json"]), {"zoom"})
            self.zoom = kw["json"]["zoom"]
            self.writes.append(self.zoom)

        self.lens = Lens(call)
        await self.lens.start()

    async def test_preserve_intermediate_start(self):
        with patch.object(asyncio, "sleep", new=AsyncMock()):
            for target in (100, 100, 200, 300, 400, self.lens.original):
                await self.lens.set(target)
        self.assertEqual(self.writes, [100, 200, 300, 400, 250])

    async def test_external_change(self):
        self.zoom = 180
        with self.assertRaises(RuntimeError):
            await self.lens.set(400)
        self.assertFalse(self.writes)

    async def test_invalid_target(self):
        with self.assertRaises(ValueError):
            await self.lens.set(900)
        self.assertFalse(self.writes)

    async def test_missing_zoom(self):
        with self.assertRaises(ValueError):
            await Lens(AsyncMock(return_value={})).start()

    async def test_rejected_update(self):
        self.lens.call = AsyncMock(side_effect=[{"zoom": 250}, RuntimeError("HTTP 403")])
        with self.assertRaises(RuntimeError):
            await self.lens.set(100)
        self.assertEqual(self.lens.last, 250)
