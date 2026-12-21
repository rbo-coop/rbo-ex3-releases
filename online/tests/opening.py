"""Decode the entire original movie with a virtual clock. No exports or saves."""
import ctypes, io, wave
from online.opening import play
class Player:
    now=frames=stops=0
    skip=False
    def caption(self,name):pass
    def pollKeys(self):return 16 if self.skip and 1<self.now<1.03 else 0
    def present(self,p):
        assert ctypes.string_at(p,4)
        self.frames+=1
    def playCue(self,slot,data,size,loop):
        with wave.open(io.BytesIO(data)) as w:
            self.duration=w.getnframes()/w.getframerate()
            assert 95<self.duration<97 and w.getnchannels()==1
            assert any(w.readframes(w.getnframes()))
        return 1
    def stopCue(self,slot):self.stops+=1
    def sleep(self,t):self.now+=t
for skip in (False,True):
    p=Player()
    p.skip=skip
    n=play(p,clock=lambda:p.now,sleep=p.sleep)
    assert n==p.frames and p.stops==1
    if skip:assert 28<n<33 and not p.pollKeys()
    else:assert n>2800 and abs(p.now-p.duration)<.15
    print('PASS opening',n,p.now,p.duration)
