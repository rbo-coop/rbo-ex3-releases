import sys, subprocess
import flowtest
from flowtest import RIGHT,DOWN,UP,Z,X
if len(sys.argv)==1:
    for phase in ("edit","reload"):
        subprocess.run([sys.executable,"-u",__file__,phase],check=True)
    raise SystemExit
if sys.argv[1]=="reload":
    log,w=flowtest.run({b'Party setup':[{40:Z}], b'Lobby':[{35:DOWN,65:Z},{30:-1}],
       b'Edit status':[{20:Z}], b'Edit skills':[{25:UP,40:Z}], b'Save build':[{25:Z}]},
       {},prefix='reloaded-build',shot_frames=(15,),watchdog=450)
    assert 'loaded character 2' in log and 'Check Status 2 [2, 2, 1, 1, 1, 1] 96 2' in log
    assert 'Build updated [2, 2, 1, 1, 1, 1] 96 1' in log
    print('PASS: loaded and edited the saved build in a fresh process')
    raise SystemExit
flowtest.profile()
scripts={
 b'Party setup':[{40:Z}],b'Status tree':[{30:UP,40:UP,60:Z}],
 b'Skill tree':[{30:UP,50:Z}],b'Confirm':[{40:Z}],
 b'Lobby':[{35:DOWN,65:Z},{30:Z},{30:Z},{30:-1}],
 b'Edit status':[{22:DOWN,32:RIGHT,42:UP,55:Z},{25:DOWN,40:X},{30:X}],
 b'Edit skills':[{22:DOWN,40:Z}], b'Save build':[{30:Z}],
 b'Choose stage':[{30:-1}]}
log,w=flowtest.run(scripts,{b'Name entry':[b'BUILD\r']},prefix='respec',shot_frames=(18,),watchdog=450)
assert log.count('Check Status')==3 and log.count('Build updated')==1
assert 'Build updated [2, 2, 1, 1, 1, 1] 96 2' in log
assert log.count('Check Status 2 [2, 2, 1, 1, 1, 1] 96 2')==2
print('PASS: respec, reopen and cancel')
