"""Compare EX3 WAN Rider runs without exposing addresses or profile data."""
import re,sys
from pathlib import Path

for arg in sys.argv[1:]:
    log=Path(arg).read_text(errors='replace')
    metal=re.search(r'Metal ([\d.]+) gaps (\d+) encoded ([\d.]+) skip (\d+)',log)
    guests=re.findall(r'P ([23]) draw fps [\d.]+ unique rAF fps ([\d.]+) p95 ([\d.]+) max ([\d.]+) gaps (\d+) span ([\d.]+)',log)
    if not metal or len(guests)!=2 or 'RIDER ' not in log:
        print(Path(arg).stem,'incomplete Rider test')
        continue
    print(Path(arg).stem,'host fps/gaps and encoder fps/skips',*metal.groups())
    for row in guests:
        print('P'+row[0],'unique fps, p95 ms, max ms, gaps, seconds',*row[1:])
    print('largest group',max(map(int,re.findall(r'GROUP \d+ (\d+)',log)),default=0))
