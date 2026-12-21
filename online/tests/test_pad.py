import unittest
import subprocess
from pathlib import Path
from online.protocol.pad import HEADER,EDGE,GuestPad,unpack

def packet(n,bits,*edges,epoch=1):
    return HEADER.pack(1,len(edges),bits,epoch,n,0)+b''.join(EDGE.pack(*e,0) for e in edges)

class Tests(unittest.TestCase):
    def setUp(self):
        self.pad=GuestPad(1)

    def test_guard_vector(self):
        raw=bytes.fromhex('010100400000000100000007000003e80000000900400100')
        self.assertTrue(self.pad.receive(raw,0))
        self.assertFalse(self.pad.receive(raw,1))
        self.assertEqual(self.pad.sample(2),64)
        self.assertEqual(self.pad.ack,9)
        self.pad.receive(packet(8,0),16)
        self.assertEqual(self.pad.sample(16),0)

    def test_quick_double_tap(self):
        data=packet(3,0,(1,1,1),(2,1,0),(3,1,1),(4,1,0))
        self.pad.receive(data,0)
        self.assertEqual([self.pad.sample(i*16) for i in range(5)],[1,0,1,0,0])

    def test_reorder_lost_release_and_wrap(self):
        self.pad.receive(packet(0xffffffff,16,(1,16,1)),0)
        self.assertEqual(self.pad.sample(1),16)
        self.pad.receive(packet(1,0),16)
        self.assertFalse(self.pad.receive(packet(0,16),17))
        self.assertEqual(self.pad.sample(18),0)

    def test_bad_packets(self):
        for data in (b'',bytes(81),packet(2,256),packet(1,0,(1,3,1)),
                     packet(2,0,(1,16,2)),packet(2,1)[:-1],packet(2,1,epoch=99),
                     packet(3,1,(2,1,1),(1,1,0)),packet(2,0,(3,1,1))[:-1]+b'X'):
            self.assertFalse(self.pad.receive(data,0))
        self.assertIsNone(self.pad.seq)

    def test_silence(self):
        self.pad.receive(packet(1,32),0)
        self.assertEqual(self.pad.sample(99),32)
        self.assertEqual(self.pad.sample(100),0)
        self.assertFalse(self.pad.receive(packet(2,32),101))

    def test_pause_focus_disconnect(self):
        for epoch in range(1,4):
            self.pad.receive(packet(2,64,(1,64,1),epoch=epoch),0)
            self.pad.suspend()
            self.assertEqual(self.pad.sample(5),0)
            self.pad.resume(epoch+1)
            self.assertFalse(self.pad.receive(packet(3,64,epoch=epoch),10))
            self.assertTrue(self.pad.receive(packet(1,0,epoch=epoch+1),12))

    def test_rate(self):
        self.assertEqual(sum(self.pad.receive(packet(i,0),0) for i in range(80)),16)
        self.assertTrue(self.pad.receive(packet(81,0),10))

    def test_js_trace_with_loss(self):
        pad=GuestPad(2)
        result=[]
        trace=subprocess.check_output(['node',Path(__file__).with_name('trace.mjs')],text=True)
        for n,raw in enumerate(trace.splitlines(),1):
            if n not in (337,397,420):
                pad.receive(bytes.fromhex(raw),n*16)
            result.append(pad.sample(n*16))
        self.assertEqual([i for i,v in enumerate(result,1) if v==16],[396,397])  # held until release arrives
        self.assertEqual(result.count(64),1)
        self.assertEqual(result.count(1),49)
