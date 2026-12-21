from pathlib import Path
import re,json,hashlib,csv,collections
root=Path(__file__).resolve().parents[1]
def parse(s):
 r=json.loads((root/('RBO_Ex3'+s+'.exe.imports.json')).read_text())
 return r['artifact']['sha256'],{int(f['iat_va'],16):(d['name'],f['name'] or '#'+str(f['ordinal'])) for d in r['imports'] for f in d['functions']}
sha,imports=parse('')
_,jp=parse('J')
exe=root/'Ragnarok Battle Offline.app/Contents/Resources/Game/RBO_Ex3.exe'
assert hashlib.sha256(exe.read_bytes()).hexdigest()==sha
refs=collections.defaultdict(list)
for line in (root.parent/'work/dis').read_text().splitlines():
 m=re.match(r'\s*([\da-f]+):\s+(calll|jmpl|movl)\s+\*?0x([a-f0-9]+)(?:,|\s|$)',line)
 if m:refs[int(m[3],16)].append('0x'+m[1]+' '+m[2])
# Check import jump stubs directly because linear disassembly can lose alignment.
import struct
b=exe.read_bytes()
pe=struct.unpack_from('<I',b,60)[0]
section=pe+24+struct.unpack_from('<H',b,pe+20)[0]
_,rva,n,off=struct.unpack_from('<IIII',b,section+8)
assert b[section:section+5]==b'.text'
code=b[off:off+n]
for addr in imports:
 pos=code.find(b'\xff\x25'+struct.pack('<I',addr))
 if pos<0:continue
 stub=hex(0x400000+rva+pos)
 if stub+' jmpl' not in refs[addr]:refs[addr].append(stub+' jmpl')
 for m in re.finditer(r'(?m)^\s*([a-f0-9]+):\s+calll\s+'+stub+r'\b', (root.parent/'work/dis').read_text()):
  refs[addr].append('0x'+m[1]+' via '+stub)
with (root/'EX3 Windows calls.csv').open('w') as f:
 w=csv.writer(f);w.writerow(['DLL','Import','IAT address','Direct references and pointer loads'])
 for addr,entry in imports.items():w.writerow([*entry,hex(addr),' | '.join(refs[addr])])
print(len(imports),len(jp),set(imports.values())^set(jp.values()),sum(bool(refs[a]) for a in imports))
