"""Run in the LAN venv. No listener, devices or game files needed."""
import unittest
from types import SimpleNamespace
from aiohttp import web
from online.lan import Room
from online.protocol.pad import HEADER
import time

async def offer():
    return '{"owner":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","job":2,"name":"Guest"}'

class Tests(unittest.IsolatedAsyncioTestCase):
    async def test_gate(self):
        room=Room(None,'127.0.0.1')
        req=SimpleNamespace(text=offer,path='/offer',remote='127.0.0.1',headers={})
        with self.assertRaises(web.HTTPForbidden):
            await room.signal(req)
        req.headers['Authorization']=room.token
        with self.assertRaises(web.HTTPForbidden):
            await room.signal(req)
        req.headers['Origin']='http://127.0.0.1:8765'
        room.seats[0].pc=room.seats[1].pc=object()
        with self.assertRaises(web.HTTPConflict):
            await room.signal(req)
        room.seats[0].pc=room.seats[1].pc=None
        room.testing=True
        req.remote='192.168.0.2'
        with self.assertRaises(web.HTTPForbidden):
            await room.signal(req)

    async def test_short_code(self):
        room=Room(None,'127.0.0.1')
        room.alias='rbo.local'
        room.pin='001234'
        room.seats[0].pc=room.seats[1].pc=object()
        req=SimpleNamespace(text=offer,path='/offer',remote='127.0.0.1',headers={'Origin':'http://rbo.local:8765','Authorization':room.pin})
        with self.assertRaises(web.HTTPConflict):
            await room.signal(req)
        req.headers['Authorization']='999999'
        for _ in range(5):
            with self.assertRaises(web.HTTPForbidden):
                await room.signal(req)
        with self.assertRaises(web.HTTPTooManyRequests):
            await room.signal(req)
        req.headers['Authorization']=room.token
        with self.assertRaises(web.HTTPConflict):
            await room.signal(req)

    async def test_locked_roster(self):
        from online.players import Choice
        room=Room(None,'127.0.0.1')
        choice=Choice.parse(dict(owner='b'*48,job=3,name='B'))
        room.seats[1].choice=choice
        self.assertEqual(room.freeze(),[None,choice])
        req=SimpleNamespace(text=offer,path='/offer',remote='127.0.0.1',
            headers={'Origin':'http://127.0.0.1:8765','Authorization':room.pin})
        with self.assertRaises(web.HTTPConflict):
            await room.signal(req)
        room.seats[0].choice=Choice.parse(dict(owner='a'*48,job=4,name='A'))
        with self.assertRaises(web.HTTPConflict):
            await room.signal(req)
        room.thaw()
        self.assertFalse(room.locked)
        self.assertTrue(all(s.choice is None for s in room.seats))

    async def test_build_session(self):
        import online.select_ui
        from online.builds import Builds
        room=Room(None,'127.0.0.1')
        builds=Builds(SimpleNamespace(room=room))
        seat=room.seats[0]
        seat.session='guest1'
        seat.pc=object()
        seat.choice=object()
        req=SimpleNamespace(headers={'Session':'wrong'})
        with self.assertRaises(web.HTTPForbidden):
            await builds.request(req)
        req.headers['Session']=seat.session
        room.phase='Playing'
        with self.assertRaises(web.HTTPConflict):
            await builds.request(req)
        room.phase='Stage map'
        builds.drafts[seat]=(seat.session,'current',None,time.monotonic()+30)
        with self.assertRaises(ValueError):
            builds.apply({},seat,'old-session','current',[16])
        seat.choice=SimpleNamespace(path=lambda root:None)
        builds.profiles.root=None
        with self.assertRaises(ValueError):
            builds.apply({},seat,seat.session,'stale',[16])
        self.assertEqual(builds.pump({}),(2,))
        seat.pc=None
        self.assertEqual(builds.pump({}),())

    async def test_pause(self):
        room=Room(None,'127.0.0.1')
        guards=[1,16,2]
        room=room.seats[0];room.focus=True
        self.assertEqual(room.sample(True,guards),0)
        raw=HEADER.pack(1,0,64,room.epoch,1,0)
        self.assertTrue(room.pad.receive(raw,time.monotonic()*1000))
        self.assertEqual(room.sample(True,guards),64)
        guards[1]=16
        self.assertEqual(room.sample(False,guards),0)
        self.assertEqual(guards,[1,0,2])
        self.assertEqual(room.sample(True,guards),0)
        self.assertFalse(room.pad.receive(raw,time.monotonic()*1000))

if __name__=='__main__':
    unittest.main()
