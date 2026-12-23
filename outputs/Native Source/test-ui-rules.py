"""Re-derives the creation rules from the game and compares them with ex3ui.data.

Skill trees: the engine's availability routine (FUN_00408850) is asked which
skills a job can see for many skill-level combinations; the smallest levels
that reveal each skill are its requirements. Name plates: FUN_00408a60 gives
each skill's SKILL_NAME sheet and cell. Stat costs: the real status page is
driven point by point and the pool is read back.

  EX3_MUTE=1 PYTHONPATH=work/cpu /opt/homebrew/bin/python3 "outputs/Native Source/test-ui-rules.py"

Each probe runs the host once in a child process, with code spliced in at a
fixed point of the non-interactive test path; the host file is not modified."""
import json, os, subprocess, sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
from ex3ui import data  # noqa: E402

SKILL_MARK = " if read(0xb07958)[0]==0:assert call(0x435ae0)==1\n"
SKILL_PROBE = r'''
 lv,mx=player+0x1c0,player+0xb20
 def visible(job,levels):
  put(0x25109c8,job)
  u.mem_write(lv,bytes(1200))
  for k,v in levels.items():put(lv+4*k,v)
  call(0x408850,player)
  m=struct.unpack('<300I',u.mem_read(mx,1200))
  return {i:v for i,v in enumerate(m) if v}
 out={}
 for job in range(2,14):
  base=visible(job,{})
  witness={sid:{} for sid in base}
  maxes=dict(base)
  queue=list(base)
  while queue:
   x=queue.pop(0)
   for level in range(1,maxes[x]+1):
    w=dict(witness[x]);w[x]=level
    for y,m in visible(job,w).items():
     maxes[y]=max(maxes.get(y,0),m)
     if y not in witness:witness[y]=w;queue.append(y)
  while True:
   new=[y for y in visible(job,dict(maxes)) if y not in witness]
   if not new:break
   for y in new:witness[y]=dict(maxes)
   maxes.update(visible(job,dict(maxes)))
  reqs={}
  for y,w in witness.items():
   need={}
   for k in list(w):
    if y in visible(job,{a:b for a,b in w.items() if a!=k}):continue
    level=w[k]
    while level>1 and y in visible(job,{**w,k:level-1}):level-=1
    need[k]=level
   reqs[y]=need
  out[job]={'base':sorted(base),'max':maxes,'req':reqs}
 visible(2,{})
 call(0x406aa0)
 plates={}
 for sid in sorted({s for j in out.values() for s in j['max']}):
  put(gate+0xdc00,0xffffffff);put(gate+0xdc04,0xffffffff)
  call(0x408a60,sid,gate+0xdc00,gate+0xdc04)
  plates[sid]=(read(gate+0xdc00)[0],read(gate+0xdc04)[0])
 print('RULES '+json.dumps({'trees':out,'plates':plates}))
 raise SystemExit
'''
STAT_MARK = "  assert field(0x44)[0]==5 and name_bytes()[:2]==first\n"
STAT_PROBE = r'''  assert field(0x44)[0]==5
  for _ in range(70):step(0)
  pool=0x25109c8+0x38
  costs={}
  for row in range(6):
   while field(0x178)[0]!=row:
    pulse(8 if field(0x178)[0]<row else 4)
    for _ in range(4):step(0)
   put(pool,5000)
   for _ in range(60):
    before,value=read(pool)[0],field(0x17c+4*row)[0]
    pulse(1)
    for _ in range(3):step(0)
    if field(0x17c+4*row)[0]==value:break
    costs.setdefault(value+1,set()).add(before-read(pool)[0])
  print('COSTS '+json.dumps({v:sorted(c) for v,c in costs.items()}))
  raise SystemExit
'''


def probe(mark, code, tag):
    script = (f"import json,os,sys\nfrom pathlib import Path\nos.environ.pop('EX3_LIVE',None)\n"
              f"src=Path({str(here / 'ex3host.py')!r})\ns=src.read_text()\n"
              f"mark={mark!r}\nassert s.count(mark)==1,'splice point moved'\n"
              f"s=s.replace(mark,mark+{code!r} if mark.startswith(' if') else {code!r},1)\n"
              "sys.argv=[str(src)];sys.path.insert(0,str(src.parent))\n"
              "exec(compile(s,str(src),'exec'),{'__name__':'__main__','__file__':str(src)})\n")
    env = dict(os.environ, EX3_MUTE='1', PYTHONPATH=str(here.parents[1] / 'work' / 'cpu'))
    out = subprocess.run([sys.executable, '-c', script], env=env, capture_output=True, text=True,
                         cwd=here.parents[1])
    line = next((x for x in out.stdout.splitlines() if x.startswith(tag + ' ')), None)
    if line is None:
        print(out.stdout[-2000:], out.stderr[-2000:])
        raise SystemExit(f'FAILED: {tag} probe did not report')
    return json.loads(line[len(tag) + 1:])


failures = []


def check(ok, what):
    print(('PASS: ' if ok else 'FAIL: ') + what)
    if not ok:
        failures.append(what)


found = probe(SKILL_MARK, SKILL_PROBE, 'RULES')
for job in data.JOBS:
    got = found['trees'][str(data.engine_job(job))]
    base, rules = data.tree(job)
    check(sorted(got['base']) == sorted(base), f'{data.class_label(job)}: starting skills {sorted(base)}')
    got_max = {int(k): v for k, v in got['max'].items()}
    got_req = {int(k): {int(a): b for a, b in v.items()} for k, v in got['req'].items()}
    if job in data.SECRET_TREES:
        got_max = {k: v for k, v in got_max.items() if k in rules}
        got_req = {k: v for k, v in got_req.items() if k in rules}
    check(got_max == {s: m for s, (m, _) in rules.items()},
          f'{data.class_label(job)}: every learnable skill and its max level')
    check(got_req == {s: dict(r) for s, (_, r) in rules.items()},
          f'{data.class_label(job)}: skill requirements')
plates = {int(k): tuple(v) for k, v in found['plates'].items()}
wrong = [s for s, cell in plates.items() if data.SKILLS[s].plate != cell]
check(not wrong, f'name plate cells for {len(plates)} skills' + (f' (wrong: {wrong})' if wrong else ''))

costs = probe(STAT_MARK, STAT_PROBE, 'COSTS')
measured = {int(v): c for v, c in costs.items()}
# measured: shown value before the raise -> points it took
wrong = {v: c for v, c in measured.items() if c != [data.stat_cost(v)]}
check(len(measured) >= 40 and not wrong,
      f'stat costs from value 1 to {max(measured)} match 2 + value // 10' + (f' (wrong: {wrong})' if wrong else ''))
if failures:
    raise SystemExit('FAILED: ' + '; '.join(failures))
print('PASS: skill trees, name plates and stat costs match the game')
