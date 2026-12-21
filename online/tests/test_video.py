import asyncio, unittest, time
from types import SimpleNamespace
from aiortc.mediastreams import MediaStreamError
from online.video import Video

class VideoTest(unittest.IsolatedAsyncioTestCase):
    async def test_congested_peer(self):
        hub=Video(None)
        fast,slow=hub.subscribe(),hub.subscribe()
        hub.views.update([fast,slow])
        hub.key=False
        for n in range(3):
            frame=SimpleNamespace(is_keyframe=n==0)
            for view in hub.views:view.push(frame)
            self.assertIs(await fast.recv(),frame)
        self.assertTrue(slow.frames.empty())
        self.assertTrue(hub.key)
        key=SimpleNamespace(is_keyframe=True)
        slow.push(key)
        self.assertIs(await slow.recv(),key)
        fast.stop()
        slow.stop()
        self.assertFalse(hub.views)

    async def test_last_leave(self):
        hub=Video(None)
        frame=SimpleNamespace(is_keyframe=True)
        hub.capture=lambda key:time.sleep(.003) or frame
        guest=hub.subscribe()
        self.assertIs(await asyncio.wait_for(guest.recv(),1),frame)
        guest.stop()
        if hub.worker:await asyncio.wait_for(hub.worker,1)
        self.assertIsNone(hub.worker)
        with self.assertRaises(MediaStreamError):await guest.recv()
