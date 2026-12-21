"""Summarize host frame submission and guest playback from a local --test log."""
import ast,re,sys
from pathlib import Path

def summarize(path):
    text=Path(path).read_text()
    print(Path(path).name)
    windows=re.findall(r'Host fps, p95 ms, frames >20ms ([\d.]+) ([\d.]+) (\d+)',text)
    if windows:
        print('Host %.2f fps across %d intervals, worst 2s p95 %.2f ms, %d over 20 ms'%(
            len(windows)/sum(1/float(f) for f,p,m in windows),len(windows)*120,
            max(float(p) for f,p,m in windows),sum(int(m) for f,p,m in windows)))
    groups=[int(n) for n in re.findall(r'^GROUP \d+ (\d+)',text,re.M)]
    if 'RIDER ' in text:print('Rider multi-hit intervals',len(groups),'peak',max(groups,default=0))
    for row in text.splitlines():
        if row.startswith(('Metal visible','Sender fps','Guest decoded')):print(row)
    for i in [2,3]:
        playback=re.search(r'^Battle playback '+str(i)+r' (\{.*?\})',text,re.M)
        if not playback:
            print('P%d missing playback sample'%i)
            continue
        sample=ast.literal_eval(playback[1])
        print('P%d %.2f fps across %.2f s, %d dropped'%(i,sample['fps'],sample['elapsed']/1000,sample['drops']))
    if 'Traceback' in text or 'battle mode returned' in text:print('Check for interruption or scene changes')

if __name__=='__main__':
    for path in sys.argv[1:]:summarize(path)
