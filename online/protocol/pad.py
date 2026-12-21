"""EX3 v1 input receiver. One instance per approved slot, on the host loop."""
from collections import deque
from struct import Struct

HEADER = Struct("!BBHIII")
EDGE = Struct("!IHBB")
U32 = 0xffffffff
BUTTONS = tuple(1 << i for i in range(8))


def newer(value, previous):
    return 0 < (value - previous) & U32 < 0x80000000


def unpack(data):
    if not 16 <= len(data) <= 80:
        raise ValueError("size")
    version, count, held, epoch, seq, stamp = HEADER.unpack_from(data)
    if version != 1 or held > 255 or len(data) != 16 + count*8:
        raise ValueError("header")
    edges = list(EDGE.iter_unpack(data[16:]))
    for i, (eid, bit, down, reserved) in enumerate(edges):
        if bit not in BUTTONS or down > 1 or reserved:
            raise ValueError("edge")
        if i and not newer(eid, edges[i-1][0]):
            raise ValueError("edge order")
    return epoch, seq, held, edges


class GuestPad:
    """Call receive on each message and sample once per 60 Hz frame.
    All times are local monotonic milliseconds. Never trust a client clock.
    """
    def __init__(self, epoch):
        self.epoch = None
        self.resume(epoch)

    def resume(self, epoch):
        if not 0 < epoch <= U32 or epoch == self.epoch:
            raise ValueError("fresh nonzero epoch required")
        self.epoch = epoch
        self.active = True
        self.seq = self.last = self.rate_time = None
        self.credit = 32.
        self.ack = self.held = self.output = 0
        self.queues = {bit: deque() for bit in BUTTONS}

    def suspend(self):
        self.active = False
        self.held = self.output = 0
        for q in self.queues.values():
            q.clear()

    def receive(self, data, now):
        if not self.active:
            return False
        if self.last is not None and now-self.last >= 250:
            self.suspend()
            return False
        if self.rate_time is not None:
            self.credit = min(32., self.credit + max(0, now-self.rate_time)*.25)
        self.rate_time = now
        if self.credit < 1:
            return False
        self.credit -= 1
        try:
            epoch, seq, held, edges = unpack(data)
        except ValueError:
            return False
        if epoch != self.epoch or (self.seq is not None and not newer(seq, self.seq)):
            return False
        self.seq, self.last, self.held = seq, now, held
        for eid, bit, down, _ in edges:
            if not newer(eid, self.ack):
                continue
            # Sender repeats the newest eight edges. A gap here is already
            # out of the retransmit window. Retire it and use held state.
            self.ack = eid
            q = self.queues[bit]
            if len(q) >= 8:
                q.clear()
            if (q[-1][0] if q else bool(self.output & bit)) != bool(down):
                q.append((bool(down), now))
        return True

    def sample(self, now):
        if self.last is not None and now-self.last >= 250:
            self.suspend()
        if not self.active:
            return 0
        result = 0
        for bit, q in self.queues.items():
            while q and now-q[0][1] >= 100:
                q.popleft()
            down = q.popleft()[0] if q else bool(self.held & bit)
            if down:
                result |= bit
        self.output = result
        return result
