"""Read a groupbench.py log, excluding the same 30 startup frames as the benchmark."""
import math
import sys
from pathlib import Path

def report(log):
    rows = [line.split() for line in Path(log).read_text().splitlines()]
    times = {int(r[1]): float(r[-1]) for r in rows if r and r[0]=='cost' and int(r[1])>=30}
    hits = [(int(r[1]), int(r[2])) for r in rows if r and r[0]=='GROUP' and int(r[1]) in times]
    if not times or not hits or not any(r and r[0]=='FPS' for r in rows):
        raise SystemExit('Missing completed rider fight or multi-target hit')
    if sorted(times)!=list(range(30,2100)):
        raise SystemExit('Missing rider frames')
    ordered = sorted(times.values())
    print(f'{len(times)} frames, {1000*len(times)/sum(ordered):.2f} fps')
    for percent in (50,95,99,100):
        print(f'p{percent} {ordered[math.ceil(len(times)*percent/100)-1]:.2f} ms')
    print(f'{sum(t>25 for t in ordered)} intervals above 25 ms')
    for frame,count in hits:
        print(f'Frame {frame}, {count} targets, {times[frame]:.2f} ms, '
              f'peak within two frames {max(times.get(i,0) for i in range(frame-2,frame+3)):.2f} ms')

if __name__=='__main__':
    report(sys.argv[1])
