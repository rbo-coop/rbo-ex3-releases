"""Check adaptation against the installed offline source without launching it."""
from pathlib import Path
import os
path=Path('outputs/Native Source/ex3host.py')
a=Path('online/host.py').read_text()
for key in ('LAN_MAP','LAN_PHASE','LAN_SPRITES'):
    os.environ.pop(key,None)
for mode in ('0','1'):
    os.environ['LAN_MOTION']=mode
    exec(a[a.index('code=path.read_text()'):a.index('scope=dict(')])
    exec("if True:\n"+a[a.index("    edit('   if j is None"):a.index('    if sys.stdout.isatty()')])
    exec(a[a.index("    edit('  window.openWindow()",a.index('    if sys.stdout.isatty()')):a.index("    print('Press Command")].strip())
    exec(a[a.index("if os.getenv('LAN_PHASE'"):a.index('try:\n    exec(compile(code')])
    compile(code,str(path),'exec')
    assert "work/'characters'" not in code and "work/'stage-clears'" not in code
    assert 'rider.approach' not in code and 'intervals=[]' not in code
    assert code.count('window.presentSized(buf,scale)')==1
    assert code.count('until=deadline+(.0052 if fps120 else .0105)')==(1 if os.name!='nt' else 0)
    assert ('installSpritePass' in code)==(mode=='1' and not use_native)
    print('PASS production adapter LAN_MOTION='+mode)
