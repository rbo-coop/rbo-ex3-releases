"""Exercise the real EX3 pause page with two disposable characters."""
import runpy
import flowtest
from flowtest import RIGHT, X, S

flow = runpy.run_path(str(flowtest.here/'test-flow-skills.py'))
flowtest.profile()
def battle(n):
    if n > 625:
        return -1
    return {360:65536,385:128,386:128,405:RIGHT,425:X,426:X,450:65536,490:S}.get(n,0)

original_present = flowtest.ScriptedWindow._present
def capture(self, buf):
    if self.battle_frames in (395,415):
        flowtest.png(bytes(buf), flowtest.shots/f'pause-guide-{self.battle_frames}.png')
    original_present(self, buf)
flowtest.ScriptedWindow._present = capture
log, window = flowtest.run(flow['SCRIPTS'],flow['NAMES'],battle,prefix='pause-guide',shot_frames=(395,415))
assert log.count('Paused move guide') == 2
assert 'Paused move guide 1 2 (4, 1, 1, 1, 3, 1)' in log
assert 'Paused move guide 2 2 (10, 10, 9, 9, 9, 9)' in log
assert 'Returned to pause menu ' in log and 'Returned to pause menu 0' not in log
assert flow['provoke_spent'](log)>0
print('PASS: paused, opened guide, switched players, returned to pause, resumed combat')
