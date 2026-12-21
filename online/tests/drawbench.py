"""Three actor EX3 baseline without browser or network. Use disposable guest records."""
import sys,os
from pathlib import Path
from online.players import Choice
from online.tests import browser
sys.argv=['online.host','--test']
browser.joined.set()
browser.check=lambda *args:None
browser.done.set()
s=Path('online/host.py').read_text().replace('    room.start()',"""    for i,seat in enumerate(room.seats):
        seat.pc=object()
        seat.choice=Choice.parse(dict(owner='ab'[i]*48,job=(2,10)[i],name=('Sword','Aco')[i]))""")
s=s.replace('    threading.Thread(target=drive,daemon=True).start()', '''    code=code.replace('     t0=time.perf_counter()',extra)
    code=code.replace('       t3=time.perf_counter()', '       t3=time.perf_counter()\\n       if n%10==0:print("FRAME",n,hashlib.sha256(buf.raw).hexdigest()[:16],count)')
    code=code.replace('  assert opening(window)>0','  pass')
    code=code.replace('time.sleep(max(0,deadline-time.monotonic()))','pass')''')
extra="""     if n==340 and os.getenv('PROFILE_BLOCKS'):
      perf=c.CDLL(str(work/'perf.dylib'))
      perf.profile.argtypes=[c.c_void_p]
      assert perf.profile(u._uch)==0
      u.ctl_flush_tb()
     if n==360 and os.getenv('PROFILE_BLOCKS'):
      perf.report()
      raise SystemExit
     t0=time.perf_counter()"""
exec(compile(s,'online/host.py','exec'))
