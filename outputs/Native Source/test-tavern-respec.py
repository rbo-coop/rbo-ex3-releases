"""Exercise Check Status after the battle clock has run, using a simulated clear."""
import flowtest
from flowtest import Z, X, DOWN, UP
flowtest.profile()
class TavernInput:
    def get(self,frame,default):
        read = active[0]
        if read(0x4a5974)[0]==4 and read(0x4a63e8)[0]==4:
            if read(0x4a63f0)[0] or frame%20:return 0
            return Z if read(0x4a6424+4*read(0x4a6444)[0])[0]==1 else DOWN
        return Z if frame%45==30 else 0

active=[]
def finish(self,n,call,read,decoded):
    if n==320:active.append(read)
    return n==320
flowtest.ScriptedWindow.testClear = finish
scripts = {
    b'Party setup':[{40:Z}], b'Status tree':[{30:Z}], b'Skill tree':[{30:Z}],
    b'Confirm':[{30:Z}], b'Lobby':[{35:Z,90:Z}],
    b'Choose stage':[{30:Z,90:Z,150:Z},{30:-1}],
    b'Tavern':[TavernInput(),{40:-1}],
    b'Edit status':[{20:UP,40:Z}], b'Edit skills':[{30:Z}], b'Save build':[{30:Z}]
}
log,w=flowtest.run(scripts,{b'Name entry':[b'TEST\r']},lambda n:0 if n<450 else -1,
                   prefix='tavern-respec',shot_frames=(15,400),watchdog=1300)
assert 'battle finished' in log and 'Build updated [2, 1, 1, 1, 1, 1]' in log
assert w.visits[b'Tavern']==2
print('PASS: battle to tavern, Check Status, save and return')
