"""Execute selected EX3 graphics routines locally. No native execution of guest code."""
from pathlib import Path
import tempfile,re,os,shutil,time as _time,sys as _sys
for _st in (_sys.stdout,_sys.stderr):
 if hasattr(_st,'reconfigure'):
  try:_st.reconfigure(encoding='utf-8',errors='replace')
  except Exception:pass
import hashlib,json,struct,pefile
_LIB_EXT='dll' if _sys.platform=='win32' else ('so' if _sys.platform.startswith('linux') else 'dylib')
_recomp_root=Path(os.getenv('EX3_ROOT_DIR','').strip()) if os.getenv('EX3_ROOT_DIR','').strip() else Path(__file__).resolve().parents[2]
_work_root=Path(os.getenv('EX3_WORK_DIR','').strip()) if os.getenv('EX3_WORK_DIR','').strip() else (_recomp_root/'work')
def _find_native_lib(stem):
 libdir=os.getenv('EX3_NATIVE_LIBDIR','').strip()
 if libdir:
  for fn in (f'lib{stem}.so',f'{stem}.so'):
   cand=Path(libdir)/fn
   if cand.is_file():return cand
 for fn in (f'{stem}.{_LIB_EXT}',f'lib{stem}.{_LIB_EXT}'):
  cand=_work_root/fn
  if cand.is_file():return cand
 return _work_root/f'{stem}.{_LIB_EXT}'
_native_cpu_path=_find_native_lib('ex3_native')
if os.getenv('EX3_NATIVE','1')!='0' and _native_cpu_path.is_file():
 if str(_recomp_root) not in _sys.path:_sys.path.insert(0,str(_recomp_root))
 from recomp.native_cpu import *
 Uc=NativeCPU
else:
 from unicorn import *
 from unicorn.x86_const import *
root=(_recomp_root/'outputs') if os.getenv('EX3_ROOT_DIR','').strip() else Path(__file__).resolve().parents[1]
def _find_game_dir():
 env=os.getenv('RBO_GAME_DIR','').strip()
 cands=[Path(env)] if env else []
 cands+=[root/'Ragnarok Battle Offline.app/Contents/Resources/Game',root.parent/'Game',root.parent,root/'Game']
 for d in cands:
  if (d/'RBO_Ex3.exe').is_file() or (d/'RBO_Ex3J.exe').is_file():return d
 return root/'Ragnarok Battle Offline.app/Contents/Resources/Game'
_game_dir=_find_game_dir()
_exe_path=(_game_dir/'RBO_Ex3.exe') if (_game_dir/'RBO_Ex3.exe').is_file() else (_game_dir/'RBO_Ex3J.exe')
report=json.loads((root/'RBO_Ex3.exe.imports.json').read_text())
exe=_exe_path.read_bytes()
_got_sha=hashlib.sha256(exe).hexdigest()
_exp_sha=report['artifact']['sha256']
_known_shas={_exp_sha,'05b14b047e49dabb026c96150f8d5aab497d20d9b2d52f5e59a8aef1af5b8dc0'}
def _norm_text(raw):
 b=bytearray(raw)
 if len(b)>0x3d86f and b[0x3d865]==0xba and b[0x3d86a]==0xb9:
  b[0x3d866:0x3d86a]=b'\x80\x02\x00\x00'
  b[0x3d86b:0x3d86f]=b'\xe0\x01\x00\x00'
 return bytes(b)
pe=pefile.PE(data=exe)
_sec_hashes={s.Name.rstrip(b'\0'):hashlib.sha256(_norm_text(s.get_data()) if s.Name.rstrip(b'\0')==b'.text' else s.get_data()).hexdigest() for s in pe.sections}
_code_ok=(_got_sha in _known_shas or (
 _sec_hashes.get(b'.text')=='94440a0a03ad801c3899ff26d66ce8d27b803dd981265b0161cbcb9248c0cbc9' and
 _sec_hashes.get(b'.rdata')=='8467c191665b738bbba73732118f7e0b6017cdaf5213dd0a9f4c911271f84ffc'))
if not _code_ok:
 _msg=(f"Wrong RBO_Ex3.exe version.\n\n"
       f"File: {_exe_path} ({len(exe)} bytes)\n"
       f"Expected SHA-256: {_exp_sha} (EN) or 05b14b04... (JP)\n"
       f"Got SHA-256:      {_got_sha}\n\n"
       f"Use a matching EX3 v4.000 RBO_Ex3.exe or RBO_Ex3J.exe.")
 print(_msg,flush=True)
 if os.getenv('EX3_LIVE')=='play' and not os.getenv('EX3_TEST_MUTE'):
  try:
   if _sys.platform=='win32':
    import ctypes as _ct; _ct.windll.user32.MessageBoxW(0,_msg,"RBO EX3 — Wrong EXE Version",0x10)
   elif _sys.platform=='darwin':
    import subprocess as _sp; _sp.run(["osascript","-e",f'display dialog "{_msg.replace(chr(34),chr(39))}" with title "RBO EX3" buttons {{"OK"}} default button "OK"'],check=False)
  except Exception:pass
 raise SystemExit(1)
u=Uc(UC_ARCH_X86,UC_MODE_32)
if _sys.platform=='win32':
 print('WIN CPU:', 'native' if getattr(u,'is_native',False) else 'unicorn', 'dll:', (_recomp_root/'work/ex3_native.dll').is_file(), flush=True)
if getattr(u,'is_native',False):
 _ru32=u.read_u32;_wu32=u.write_u32;_ram0=u._ram_base
 def put(a,*v):
  if len(v)==1:_wu32(a,v[0])
  else:u.mem_write(a,struct.pack('<'+'I'*len(v),*v))
 def read(a,n=1):
  if n==1:return (_ru32(a),)
  return struct.unpack('<'+'I'*n,u.mem_read(a,4*n))
else:
 def put(a,*v):u.mem_write(a,struct.pack('<'+'I'*len(v),*v))
 def read(a,n=1):return struct.unpack('<'+'I'*n,u.mem_read(a,4*n))
def reg(r):return u.reg_read(r)
def setreg(r,v):u.reg_write(r,v)
base=pe.OPTIONAL_HEADER.ImageBase
u.mem_map(base,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095)
for sec in pe.sections:
 _sd=sec.get_data()
 if sec.Name.rstrip(b'\0')==b'.text':_sd=_norm_text(_sd)
 u.mem_write(base+sec.VirtualAddress,_sd)
# Stack and import gates sit above the static actor pool, which runs through 0xd2e7d00.
stack=0x14100000;gate=0x13000000;end=gate+0xfffc
u.mem_map(stack-0x100000,0x100000)
u.mem_map(gate,0x10000)
u.mem_map(0x2572000,0xe000000-0x2572000)
heap_base,heap_limit,heap_at=0xe000000,0x12000000,0xe000000
u.mem_map(heap_base,heap_limit-heap_base)
heap2,heap2_limit=0x50000000,0x70000000
u.mem_map(heap2,heap2_limit-heap2)
save_temp=tempfile.TemporaryDirectory(prefix="ex3-slots-")
save_root=Path(save_temp.name)
savedata_seed_dir=_game_dir/"DATA/SaveData"
savedata_root=(_work_root/"savedata") if (os.getenv("EX3_LIVE")=="play" and not os.getenv("EX3_TEST_MUTE")) else save_root
def character_slot(path):
 parts=path.replace(chr(92),'/').lower().removeprefix('./').split('/')
 if len(parts)==3 and parts[:2]==['data','savedata'] and re.fullmatch(r'chr_data(?:0[1-9]|[12][0-9]|30)\.sv4',parts[2]):
  return save_root/parts[2]
 return None
def savedata_file(path):
 raw_parts=path.replace(chr(92),'/').removeprefix('./').split('/')
 parts=[p.lower() for p in raw_parts]
 if len(parts)==3 and parts[:2]==['data','savedata'] and raw_parts[2] and '..' not in raw_parts[2]:
  leaf=raw_parts[2]
  target=savedata_root/leaf
  if savedata_root.is_dir():
   for entry in savedata_root.iterdir():
    if entry.name.lower()==parts[2]:target=entry;break
  seed=None
  if savedata_seed_dir.is_dir():
   for entry in savedata_seed_dir.iterdir():
    if entry.name.lower()==parts[2]:seed=entry;break
  return target,seed
 return None,None
files={};next_handle=0x100;virt_at=0x20000000
committed=set();reserved={}
def virtual_alloc(addr,size,kind):
 """MEM_COMMIT must return zeros after MEM_DECOMMIT. A second commit leaves bytes alone."""
 global virt_at
 size=(max(size,1)+0xfff)&~0xfff
 if addr==0:
  addr=virt_at;virt_at+=size
 if addr<0x20000000 or addr+size>0x30000000:raise MemoryError("CRT range exhausted")
 try:u.mem_map(addr,size)
 except UcError:pass
 if kind&0x2000:reserved[addr]=size
 if kind&0x1000:
  page=addr
  while page<addr+size:
   if page not in committed:
    u.mem_write(page,b'\0'*0x1000);committed.add(page)
   page+=0x1000
 return addr
def virtual_free(addr,size,kind):
 if kind&0x8000 and size==0:size=reserved.get(addr,0)
 size=(max(size,0)+0xfff)&~0xfff
 page=addr
 while page<addr+size:
  committed.discard(page)
  try:u.mem_write(page,b'\0'*0x1000)
  except UcError:pass
  page+=0x1000
 if kind&0x8000:reserved.pop(addr,None)
 return 1
def guest_bytes(addr,limit=4096):
 out=bytearray()
 while len(out)<limit:
  b=u.mem_read(addr,1)[0]
  if b==0:break
  out.append(b);addr+=1
 return bytes(out)
# Track guest allocations independently from the CRT header. Coalesce
# adjacent spans so repeated map loads can reuse large decoded assets.
from bisect import bisect_left
allocations={}
free_spans=[]
def heap_free(ptr):
 size=allocations.pop(ptr,None)
 if size is None:return 0
 addr=ptr-16;size+=16
 i=bisect_left(free_spans,(addr,))
 if i and sum(free_spans[i-1])==addr:
  i-=1;addr,n=free_spans.pop(i);size+=n
 if i<len(free_spans) and addr+size==free_spans[i][0]:
  size+=free_spans.pop(i)[1]
 free_spans.insert(i,(addr,size))
 return 1
def heap_alloc(size,zero):
 global heap_at,heap_limit
 size=max(16,(size+15)&~15)
 need=size+16
 for i,(addr,span) in enumerate(free_spans):
  if span<need:continue
  if span==need:free_spans.pop(i)
  else:free_spans[i]=(addr+need,span-need)
  break
 else:
  if heap_at+need>heap_limit:
   if heap_at<heap2:heap_at,heap_limit=heap2,heap2_limit
   if heap_at+need>heap_limit:raise MemoryError('guest heap exhausted')
  addr=heap_at;heap_at+=need
 allocations[addr+16]=size
 u.mem_write(addr,struct.pack('<4I',size,1,0,0))
 if zero:u.mem_write(addr+16,bytes(size))
 return addr+16
def heap_realloc(ptr,size,zero):
 if ptr==0:return heap_alloc(size,zero)
 old=allocations.get(ptr)
 if old is None:return 0
 if size<=old:return ptr
 fresh=heap_alloc(size,False)
 u.mem_write(fresh,bytes(u.mem_read(ptr,old)))
 if zero:u.mem_write(fresh+old,bytes(size-old))
 heap_free(ptr)
 return fresh
from functools import cache
_PAC_ORDER=('DATA01.PAC','DATA02.PAC','ETC.PAC','CG.PAC','SE.PAC','BGM.PAC','BG01.PAC','BG02.PAC','Update01.PAC','Ex1Disc.PAC','E11Disc.PAC','Ex2Disc.PAC','Ex3Disc.pac')
_PAC_RANK={arc.upper():idx for idx,arc in enumerate(_PAC_ORDER)}
@cache
def archive_index():
 """Read one PAC member. Loose files win. Later discs override earlier archives."""
 game=_game_dir/"DATA"
 index={}
 for f in game.rglob("*"):
  if f.is_file():index.setdefault(f.name.upper(),(f,0,f.stat().st_size,str(f)))
 members={}
 for arc in _PAC_ORDER:
  path=game/arc
  if not path.exists():continue
  with path.open('rb') as f:
   n=struct.unpack('<II',f.read(8))[1]^0xe3df59ac
   offset=8+68*n
   for i in range(n):
    row=f.read(68)
    name=bytes(x^((61+3*i*k)&255) for k,x in enumerate(row[:59])).split(b'\0')[0]
    size=struct.unpack_from('<I',row,64)[0]^0xe3df59ac
    members[name.upper().decode('latin1')]=(path,offset,size,arc+':'+name.decode('latin1'))
    offset+=size
 return members|index
_JP_TITLE_SHA='2b2887527862ef54a077903e739e4483f6bdb20f00d050c832b2cd38314ccf0b'
_JP_SKILL_NAME_SHAS={
 'SKILL_NAME01':(0,'9b4fd17e9c50786746af7b014a34e55fb8a93caafb0ffb07d5eb7cfadf74b452'),
 'SKILL_NAME02':(1,'c16b9216002bdab3b361e003f0804363e84f7c45ecf33b1588d9cbc28e53a235'),
 'SKILL_NAME03':(2,'0b431e9b89a46e5b4793003148df55303a88082851cf21078ecba155546602db'),
}
def derived_bytes(basename, data):
 """English sheets and story scripts live next to the lobby sheet. Packed files stay untouched."""
 folder=_work_root
 stem=Path(basename).stem.upper()
 ext=Path(basename).suffix.upper()
 # The title and creation sheets already carry the English line under the Japanese.
 # Preserve third-party English TITLE.IMG (e.g. Chaiwat) and only overlay TITLE.EN.bgra on JP TITLE.IMG.
 if stem in ('C_CREATE01','C_CREATE02'):return data
 if ext=='.IMG' and len(data)>=20:
  if stem in _JP_SKILL_NAME_SHAS:
   sheet_idx,jp_sha=_JP_SKILL_NAME_SHAS[stem]
   w,h=struct.unpack_from('<II', data, 12)
   if w==512 and h==512 and len(data)==20+w*h*4 and hashlib.sha256(data).hexdigest()==jp_sha:
    import ex3ui.skills
    return data[:20]+ex3ui.skills.render_plate_sheet(sheet_idx)
  bg=folder/(stem+'.EN.bgra')
  w,h=struct.unpack_from('<II', data, 12)
  if bg.is_file() and bg.stat().st_size==w*h*4 and len(data)==20+w*h*4:
   if stem=='TITLE' and hashlib.sha256(data[20:]).hexdigest()!=_JP_TITLE_SHA:
    return data
   return data[:20]+bg.read_bytes()
 elif ext=='.FOB':
  alt=folder/(stem+'.EN.fob')
  if alt.is_file() and alt.stat().st_size==len(data):
   return alt.read_bytes()
 elif stem=='SWORDMAN_M' and ext in ('.DAT','.DT2'):
  # Swordman M Tackle (act 94) hitboxes have bit 24 (0x01000000) set at +0x50 in both
  # DATA02.PAC:SWORDMAN_M.DAT and Ex3Disc.pac:SWORDMAN_M.DT2, which suppresses EX3's native
  # damage numbers and DMG/s tracking on Tackle's ram hits. Clear only bit 24 when exact.
  buf=None
  offs=(0x45974,0x459ec) if ext=='.DAT' else (0x4650c,0x46584)
  for off in offs:
   if len(data)>=off+0x54 and struct.unpack_from('<7I',data,off)==(3,4,2,4,0xc8,0,0xc8):
    fl=struct.unpack_from('<I',data,off+0x50)[0]
    if fl&0x01000000:
     if buf is None:buf=bytearray(data)
     struct.pack_into('<I',buf,off+0x50,fl&~0x01000000)
  if buf is not None:return bytes(buf)
 return data
def archive_bytes(basename):
 entry=archive_index().get(basename.upper())
 if entry is None:return None,None
 path,offset,size,source=entry
 with path.open('rb') as f:
  f.seek(offset)
  return derived_bytes(basename, f.read(size)),source
gates={};gate_by_name={}
def bind(name):
 if name in gate_by_name:return gate_by_name[name]
 a=gate+len(gates)*8
 gates[a]=name;gate_by_name[name]=a
 return a
for lib in report['imports']:
 for f in lib['functions']:put(int(f['iat_va'],16),bind(f['name'] or '#'+str(f['ordinal'])))
com_at=0x12000000
u.mem_map(com_at,0x200000)
def obj(kind):
 global com_at
 p=com_at;com_at+=0x200
 put(p,p+4);put(p+4,*(bind(kind+hex(i*4)) for i in range(64)))
 return p
dd=obj('dd');clip=obj('clip')
surf_at=0x30000000;surf_at_hi=0x80000000;surf_limit_hi=0xe0000000
textures_live={};addresses={};menu_cache={};white_cell_cache={};hud_overrides={};_styled_bubbles={};_hud_tex_ver=0
surface_refs={};surface_sizes={};free_regions=[];free_handles=[]
def release_surface(key):
 global _hud_tex_ver
 if key not in surface_refs:return 0
 surface_refs[key]-=1
 if surface_refs[key]:return surface_refs[key]
 del surface_refs[key]
 addr=surfs.pop(key)[9];size=surface_sizes.pop(addr)
 addresses.pop(key,None);textures_live.pop(key,None);menu_cache.pop(key,None)
 if hud_overrides.pop(key,None) is not None:_hud_tex_ver+=1
 _styled_bubbles.pop(key,None)
 u.mem_unmap(addr,size)
 free_handles.append(key)
 spans=sorted(free_regions+[(addr,size)])
 free_regions.clear()
 for a,length in spans:
  if free_regions and sum(free_regions[-1])==a:
   start,prev=free_regions.pop();a=start;length+=prev
  free_regions.append((a,length))
 return 0
def surf_buf(nbytes):
 global surf_at,surf_at_hi
 size=(max(nbytes,4)+0xfff)&~0xfff
 for i,(a,length) in enumerate(free_regions):
  if length<size:continue
  if size==length:free_regions.pop(i)
  else:free_regions[i]=(a+size,length-size)
  u.mem_map(a,size);surface_sizes[a]=size
  return a
 if surf_at+size<=heap2:
  addr=surf_at;surf_at+=size
 elif surf_at_hi+size<=surf_limit_hi:
  addr=surf_at_hi;surf_at_hi+=size
 else:
  raise MemoryError("surface range exhausted")
 surface_sizes[addr]=size
 u.mem_map(addr,size)
 return addr
ticks=0;surfs={}
def desc(w,h,buf):
 v=[0]*31;v[:5]=[124,0x100f,h,w,w*4];v[9]=buf
 v[18:26]=[32,0x40,0,32,0xff0000,0xff00,255,0]
 return v
def wsprintf(dest,fmt,args):
 raw=guest_bytes(fmt);out=bytearray();i=ai=0
 while i<len(raw):
  if raw[i]!=37 or i+1==len(raw):
   out.append(raw[i]);i+=1;continue
  i+=1
  if raw[i]==37:
   out.append(37);i+=1;continue
  zero=False;width=0
  if raw[i]==48:
   zero=True;i+=1
  while i<len(raw) and 48<=raw[i]<=57:
   width=width*10+raw[i]-48;i+=1
  spec=chr(raw[i]);i+=1;val=args[ai];ai+=1
  if spec in 'di':
   piece=str(val-0x100000000 if val>=0x80000000 else val)
  elif spec=='u':piece=str(val)
  elif spec in 'xX':piece=format(val,spec)
  elif spec=='c':piece=chr(val&255)
  elif spec=='s':piece=guest_bytes(val).decode('latin1')
  else:piece=''
  if width>len(piece):piece=('0' if zero else ' ')*(width-len(piece))+piece
  out+=piece.encode('latin1')
 out.append(0);u.mem_write(dest,bytes(out));return len(out)-1
# Direct EX3 device calls outside the main draw-list submission.
device={'target':0,'texture':0,'state':{},'sampler':{},'transforms':{},'draws':[],'stencil':255}
# Pop counts include this. Each one is a call on DAT_00a2ef28 in the original.
# An offset missing here has no observed site, so it must not return S_OK.
device_argc={0x8:1,0xc:2,0x10:3,0x14:1,0x18:1,0x20:3,0x28:7,0x2c:3,0x34:2,0x50:3,0x68:8,0x8c:3,0x94:4}
device_logged=set()
def sampler_width(width):
 """Fold the stage-0 sampler into the raster width. Address 1 wraps; filter 2 is linear."""
 if not width:return 0
 s=device['sampler']
 addr=s.get((0,12),3)
 au=s.get((0,13),addr)
 av=s.get((0,14),addr)
 filt=s.get((0,16),s.get((0,17),1))
 bits=0
 if au==1:bits|=1<<16
 if av==1:bits|=1<<17
 if filt==2:bits|=1<<18
 return (width&0xffff)|bits
def shade_bits():
 state=device['state']
 blend={(5,2):2,(1,4):3,(10,1):4,(1,2):6}.get((state.get(19),state.get(20)),1)
 bits=blend<<16
 if state.get(15):bits|=1<<19|(state.get(24,0)&255)<<24
 if state.get(52):bits|=(9 if state.get(55)==5 else state.get(56,8)&7)<<20
 return bits
def queue_strip(width,height,key,verts):
 if len(verts)<128:verts+=bytes(128-len(verts))
 device['draws'].append((width,height,key,verts[:128]))
def flush_device():
 draws=device['draws']
 if not draws:return
 target=device['target'] or read(0xa33ab8)[0]
 d=surfs.get(target)
 if d is None or d[3]!=640 or d[2]!=480 or d[4]!=2560:raise ValueError(('EX3 render target',target))
 dest=c.create_string_buffer(bytes(u.mem_read(d[9],480*2560)))
 batch=bytearray()
 refs={}
 for width,height,key,verts in draws:
  if key not in refs:
   if key:
    sheet=surfs[key]
    refs[key]=bytes(u.mem_read(sheet[9],sheet[4]*sheet[2]))
   else:refs[key]=bytes([255]*4)
  addr=c.cast(c.c_char_p(refs[key]),c.c_void_p).value
  batch.extend(struct.pack('@PiI128s',addr,width,height,verts))
 raster.drawBatch(dest,bytes(batch),len(draws))
 u.mem_write(d[9],dest.raw[:-1])
 addresses.pop(target,None);textures_live.pop(target,None);menu_cache.pop(target,None)
 draws.clear()
def device_method(off,a):
 state=device['state']
 if off==8:return 1,0
 if off==0x14:return 1,0
 if off==0x18:flush_device();return 1,0
 if off==0x20:
  flush_device()
  if a[1] not in surfs:return 3,0x80070057
  device['target']=a[1];return 3,0
 if off==0x28:
  flush_device()
  if a[3]&1:
   key=device['target'] or read(0xa33ab8)[0]
   d=surfs[key]
   u.mem_write(d[9],struct.pack('<I',a[4])*(d[2]*d[4]//4))
   addresses.pop(key,None);textures_live.pop(key,None);menu_cache.pop(key,None)
  if a[3]&4:device['stencil']=a[6]&255
  return 7,0
 if off==0x2c:device['transforms'][a[1]]=bytes(u.mem_read(a[2],64));return 3,0
 if off==0x34:device['viewport']=read(a[1],6);return 2,0
 if off==0x50:state[a[1]]=a[2];return 3,0
 if off==0x8c:
  if a[1]==0:device['texture']=a[2]
  return 3,0
 if off==0x94:device['sampler'][a[1],a[2]]=a[3];return 4,0
 if off==0x64:
  # DrawPrimitive. Same pretransformed FVF as the indexed path, any whole batch.
  # The slot next to the observed DrawIndexedPrimitive calls takes six dwords.
  _,kind,fmt,vp,n,flags=a[:6]
  if (fmt&0xe)!=4 or fmt!=0x1c4:return 6,0x80070057
  if kind==2:
   if n<2 or n&1 or n>8192:return 6,0x80070057
  elif kind==4:
   if n<3 or n%3 or n>8192:return 6,0x80070057
  elif kind==5:
   if n<3 or n>8192:return 6,0x80070057
  else:return 6,0x80070057
  raw=bytes(u.mem_read(vp,32*n))
  key=0 if kind==2 else device['texture']
  if key and key not in surfs:return 6,0x80070057
  w,h=(surfs[key][3],surfs[key][2]) if key else (1,1)
  h=(h&0xffff)|shade_bits()
  sw=0 if kind==2 else sampler_width(w)
  if kind==2:
   for i in range(0,n,2):queue_strip(0,h,0,raw[i*32:i*32+64])
  elif kind==4:
   for i in range(0,n,3):
    tri=raw[i*32:i*32+96]
    queue_strip(sw,h,key,tri+tri[-32:])
  else:
   i=0
   while i+3<n:
    queue_strip(sw,h,key,raw[i*32:(i+4)*32])
    i+=2
   if i+2<n:
    tri=raw[i*32:(i+3)*32]
    queue_strip(sw,h,key,tri+tri[-32:])
  return 6,0
 if off==0x68:
  # DrawIndexedPrimitive. Same pretransformed FVF and batch shapes as DrawPrimitive.
  _,kind,fmt,vp,n,ip,m,flags=a[:8]
  if fmt!=0x1c4:return 8,0x80070057
  if kind==2:
   if m<2 or m&1 or m>8192:return 8,0x80070057
  elif kind==4:
   if m<3 or m%3 or m>8192:return 8,0x80070057
  elif kind==5:
   if m<3 or m>8192:return 8,0x80070057
  else:return 8,0x80070057
  ids=struct.unpack('<'+'H'*m,u.mem_read(ip,2*m))
  if max(ids)>=n:return 8,0x80070057
  raw=b''.join(bytes(u.mem_read(vp+32*i,32)) for i in ids)
  key=0 if kind==2 else device['texture']
  if key and key not in surfs:return 8,0x80070057
  w,h=(surfs[key][3],surfs[key][2]) if key else (1,1)
  h=(h&0xffff)|shade_bits()
  sw=0 if kind==2 else sampler_width(w)
  if kind==2:
   for i in range(0,m,2):queue_strip(0,h,0,raw[i*32:i*32+64])
  elif kind==4:
   for i in range(0,m,3):
    tri=raw[i*32:i*32+96]
    queue_strip(sw,h,key,tri+tri[-32:])
  else:
   i=0
   while i+3<m:
    queue_strip(sw,h,key,raw[i*32:(i+4)*32])
    i+=2
   if i+2<m:
    tri=raw[i*32:(i+3)*32]
    queue_strip(sw,h,key,tri+tri[-32:])
  return 8,0
 if off not in device_logged:
  device_logged.add(off)
  known=device_argc.get(off)
  print('d3d',hex(off),'unhandled argc',known if known is not None else 'unknown')
 known=device_argc.get(off)
 if known is None:raise KeyError(('d3d',hex(off)))
 return known,0
def dispatch(name,a):
 def close_handle(handle):
  f=files.pop(handle,None)
  if not f:return
  if 'fp' in f:f['fp'].close()
  elif 'target' in f:f['target'].write_bytes(f['data'])
 if name=='CloseHandle':
  close_handle(a[0])
  return 1,1
 if name=='PathFileExistsA':
  path=guest_bytes(a[0]).decode('latin1')
  slot=character_slot(path)
  if slot is not None:return 1,int(slot.is_file())
  target,seed=savedata_file(path)
  if target is not None:return 1,int(target.is_file() or (seed is not None and seed.is_file()))
  leaf=path.replace(chr(92),'/').split('/')[-1].upper()
  return 1,int(bool(leaf and archive_index().get(leaf) is not None))
 if name=='DeleteFileA':
  path=guest_bytes(a[0]).decode('latin1')
  slot=character_slot(path)
  if slot is not None and slot.is_file():slot.unlink();return 1,1
  target,_=savedata_file(path)
  if target is not None and target.is_file():target.unlink();return 1,1
  return 1,0
 if name=='HeapAlloc':return 3,heap_alloc(a[2],a[1]&8)
 if name=='HeapReAlloc':return 4,heap_realloc(a[2],a[3],a[1]&8)
 if name=='HeapFree':return 3,heap_free(a[2])
 if name=='GlobalAlloc':return 2,heap_alloc(a[1],a[0]&0x40)
 if name=='GlobalFree':return 1,0 if heap_free(a[0]) else a[0]
 if name=='VirtualAlloc':return 4,virtual_alloc(a[0],a[1],a[2])
 if name=='VirtualFree':return 3,virtual_free(a[0],a[1],a[2])
 if name=='PathRenameExtensionA':
  path=bytearray(guest_bytes(a[0],260));ext=guest_bytes(a[1],32)
  dot=path.rfind(46);slash=max(path.rfind(92),path.rfind(47))
  if dot>slash:path=path[:dot]
  merged=bytes(path)+ext+b'\0'
  u.mem_write(a[0],merged);return 2,1
 if name=='CharUpperA':
  if a[0]<0x10000:return 1,ord(chr(a[0]&255).upper())
  text=bytearray(guest_bytes(a[0],260))
  for i,b in enumerate(text):
   if 97<=b<=122:text[i]=b-32
  if text:u.mem_write(a[0],bytes(text))
  return 1,a[0]
 if name=='wsprintfA':return 0,wsprintf(a[0],a[1],a[2:])
 if name.startswith('d3d'):
  off=int(name[3:],16)
  # GetDeviceCaps. A failure here makes every texture load abort.
  if off==0xc:
   # The caller passes a 0xbc-byte caps buffer. A larger write overwrites the return address.
   u.mem_write(a[1],b'\0'*0xbc)
   return 2,0
  return device_method(off,a)
 if name=='CreateFileA':
  global next_handle
  path=guest_bytes(a[0]).decode('latin1')
  slot=character_slot(path)
  writing=bool(a[1]&0x40000000)
  if slot is not None:
   if writing:
    if a[4]!=2:return 7,0xffffffff
    data,source=b'',str(slot)
   else:
    if not slot.is_file():return 7,0xffffffff
    data,source=slot.read_bytes(),str(slot)
   handle=next_handle;next_handle+=1
   files[handle]={'data':data,'pos':0,'source':source}
   if writing:files[handle]['target']=slot
   return 7,handle
  target,seed=savedata_file(path)
  if target is not None:
   disp=a[4]
   if writing:
    savedata_root.mkdir(parents=True,exist_ok=True)
    if disp==2:
     fp=target.open('w+b')
    elif disp in (3,4):
     if not target.is_file() and seed is not None and seed.is_file():
      shutil.copy2(seed,target)
     if target.is_file():fp=target.open('r+b')
     elif disp==4:fp=target.open('w+b')
     else:return 7,0xffffffff
    else:
     return 7,0xffffffff
    src_path=target
   else:
    src_path=target if target.is_file() else (seed if seed is not None and seed.is_file() else None)
    if src_path is None:return 7,0xffffffff
    fp=src_path.open('rb')
   handle=next_handle;next_handle+=1
   files[handle]={'fp':fp,'writable':writing,'source':str(src_path)}
   return 7,handle
  if writing:return 7,0xffffffff
  leaf=path.replace(chr(92),'/').split('/')[-1].upper()
  if 'savedata' in path.lower() or not leaf:return 7,0xffffffff
  data,source=archive_bytes(leaf)
  if data is None:return 7,0xffffffff
  handle=next_handle;next_handle+=1
  files[handle]={'data':data,'pos':0,'source':source}
  return 7,handle
 if name=='WriteFile':
  f=files.get(a[0])
  if not f:
   if a[3]:put(a[3],0)
   return 5,0
  if 'fp' in f:
   if not f.get('writable'):
    if a[3]:put(a[3],0)
    return 5,0
   blob=bytes(u.mem_read(a[1],a[2]))
   written=f['fp'].write(blob)
   if a[3]:put(a[3],written)
   return 5,1
  if 'target' not in f or f['pos']+a[2]>0x10000:
   if a[3]:put(a[3],0)
   return 5,0
  pos=f['pos'];stop=pos+a[2]
  f['data']=f['data'][:pos].ljust(pos,b'\0')+bytes(u.mem_read(a[1],a[2]))+f['data'][stop:]
  f['pos']=stop
  if a[3]:put(a[3],a[2])
  return 5,1
 if name=='ReadFile':
  f=files.get(a[0])
  if f is None:
   if a[3]:put(a[3],0)
   return 5,0
  if 'fp' in f:
   chunk=f['fp'].read(a[2])
   if chunk:u.mem_write(a[1],chunk)
   if a[3]:put(a[3],len(chunk))
   return 5,1
  chunk=f['data'][f['pos']:f['pos']+a[2]];f['pos']+=len(chunk)
  if chunk:u.mem_write(a[1],chunk)
  put(a[3],len(chunk));return 5,1
 if name=='GetFileSize':
  if a[1]:put(a[1],0)
  f=files.get(a[0])
  if not f:return 2,0xffffffff
  if 'fp' in f:return 2,os.fstat(f['fp'].fileno()).st_size
  return 2,len(f['data'])
 if name=='SetFilePointer':
  f=files.get(a[0])
  if f is None:return 4,0xffffffff
  off=a[1]-0x100000000 if a[1]>=0x80000000 else a[1]
  if 'fp' in f:
   pos=f['fp'].seek(off,a[3])
   return 4,pos&0xffffffff
  size=len(f['data'])
  pos=off if a[3]==0 else f['pos']+off if a[3]==1 else size+off
  f['pos']=max(0,min(size,pos));return 4,f['pos']
 if name=='DirectDrawCreateEx' :put(a[1],dd);return 4,0
 if name=='QueryPerformanceFrequency':put(a[0],60000,0);return 1,1
 if name=='PeekMessageA':return 5,0
 if name=='QueryPerformanceCounter':
  global ticks
  ticks+=1000;put(a[0],ticks,0);return 1,1
 if name in ('timeGetTime','GetTickCount'):
  ticks+=16;return 0,ticks
 if name in ('GetLocalTime','GetSystemTime'):
  u.mem_write(a[0],struct.pack('<8H',2026,12,2,15,12,0,0,0));return 1,0
 if name=='SetRect':put(a[0],*a[1:5]);return 5,1
 if name in ('GetClientRect','GetWindowRect'):put(a[1],0,0,640,480);return 2,1
 if name=='GetSystemMetrics':return 1,640 if a[0]==0 else 480
 if name=='dd0x10':put(a[2],clip);return 4,0
 if name=='dd0x18':
  v=read(a[1],31);w,h=v[3],v[2]
  if not (0<w<=2048 and 0<h<=2048):w,h=640,480
  p=free_handles.pop() if free_handles else obj('s')
  surface_refs[p]=1;buf=surf_buf(w*h*4)
  surfs[p]=desc(w,h,buf);hud_overrides.pop(p,None);_styled_bubbles.pop(p,None);put(a[2],p);return 4,0
 if name=='s0x4':
  surface_refs[a[0]]+=1
  return 1,surface_refs[a[0]]
 if name=='s0x8':return 1,release_surface(a[0])
 if name in ('dd0x4','dd0x8'):return 1,1
 if name=='s0x64':
  put(a[2],*surfs[a[0]]);return 5,0
 if name=='s0x80':
  # Unlock may publish new pixels under an existing texture handle.
  addresses.pop(a[0],None);textures_live.pop(a[0],None);menu_cache.pop(a[0],None)
  return 2,0
 if name=='s0x58':put(a[1],*surfs[a[0]]);return 2,0
 if name=='s0x1c':
  # IDirectDrawSurface7::BltFast. EX3 saves the outgoing scene for its fade.
  dest,x,y,source,rect,flags=a[:6]
  src,dst=surfs[source],surfs[dest]
  l,t,r,b=read(rect,4) if rect else (0,0,src[3],src[2])
  if not (l<r<=src[3] and t<b<=src[2] and x+r-l<=dst[3] and y+b-t<=dst[2]):return 6,0x80070057
  pixels=bytes(u.mem_read(src[9]+t*src[4],(b-t)*src[4]))
  for i in range(b-t):
   u.mem_write(dst[9]+(y+i)*dst[4]+4*x,pixels[i*src[4]+4*l:i*src[4]+4*r])
  textures_live.pop(dest,None);addresses.pop(dest,None);menu_cache.pop(dest,None)
  return 6,0
 if name=='s0x14':
  dst=surfs[a[0]];size=dst[4]*dst[2]
  if a[4]&0x400:u.mem_write(dst[9],bytes(u.mem_read(a[5]+80,4))*(size//4))
  else:
   src=surfs[a[2]];assert src[2:5]==dst[2:5]
   u.mem_write(dst[9],bytes(u.mem_read(src[9],size)))
  addresses.pop(a[0],None);textures_live.pop(a[0],None);menu_cache.pop(a[0],None)
  return 6,0
 simple={'AdjustWindowRect':3,'SetWindowLongA':3,'GetDesktopWindow':0,'MoveWindow':6,'ClientToScreen':2,'ShowWindow':2,'UpdateWindow':1,'GetWindowLongA':2}
 if name in simple:return simple[name],1
 return {'dd0x6c':3,'dd0x20':5,'dd0x50':3,'dd0x54':6,'dd0x58':3,'s0x74':3,'clip0x20':3,'s0x70':2}[name],0
fmt_base=gate+0xa000
pixel_formats=[
 (32,0x41,0,32,0x00ff0000,0x0000ff00,0x000000ff,0xff000000),
 (32,0x41,0,16,0x0f00,0x00f0,0x000f,0xf000),
 (32,0x40,0,32,0x00ff0000,0x0000ff00,0x000000ff,0),
 (32,0x40,0,16,0xf800,0x07e0,0x001f,0),
]
for i,fmt in enumerate(pixel_formats):put(fmt_base+i*32,*fmt)
enum_gate=bind('enum_next');enum_state={}
def begin_format():
 sp=reg(UC_X86_REG_ESP)-12
 put(sp,enum_gate,fmt_base+32*enum_state['i'],enum_state['ctx'])
 setreg(UC_X86_REG_ESP,sp);setreg(UC_X86_REG_EIP,enum_state['cb'])
def hook(uc,pc,size,data):
 sp=reg(UC_X86_REG_ESP);ret,*args=read(sp,10)
 name=gates[pc]
 if name=='d3d10':
  enum_state.update(ret=ret,sp=sp,ctx=args[2],cb=args[1],i=0)
  begin_format();return
 if name=='enum_next':
  enum_state['i']+=1
  if enum_state['i']<len(pixel_formats):begin_format();return
  setreg(UC_X86_REG_EAX,0);setreg(UC_X86_REG_ESP,enum_state['sp']+16);setreg(UC_X86_REG_EIP,enum_state['ret']);return
 try:n,result=dispatch(name,args)
 except KeyError:
  print('missing',name,'ret',hex(ret),'args',[hex(x) for x in args])
  raise
 setreg(UC_X86_REG_EAX,result);setreg(UC_X86_REG_ESP,sp+4+4*n);setreg(UC_X86_REG_EIP,ret)
u.hook_add(UC_HOOK_CODE,hook,begin=gate,end=end-1)
# Equivalent 32-bit pixel paths for FUN_00414d10 on host-backed surfaces.
def copy_texture(uc,pc,size,data):
 sp=reg(UC_X86_REG_ESP)
 ret,s,src,x,y,w,h,palette,kind=read(sp,9)
 d=surfs.get(s)
 if not d or d[21]!=32 or not w or not h or x+w>d[3] or y+h>d[2] or kind>3:return
 count=w*h
 dest=d[9]+y*d[4]+4*x
 if kind==0:out=bytes(u.mem_read(src,count*4))
 else:
  data=bytes(u.mem_read(src,count))
  out=bytearray(count*4)
  if kind==2:
   out[3::4]=data
   for i,b in enumerate(u.mem_read(palette,3)):out[2-i::4]=bytes([b])*count
  else:
   lut=bytes(u.mem_read(palette,1024))
   for i in range(3):out[2-i::4]=data.translate(lut[i::4])
   out[3::4]=data.translate(bytes([0]+[255]*255)) if kind==1 else u.mem_read(src+count,count)
  out=bytes(out)
 if d[4]==w*4:u.mem_write(dest,out)
 else:
  for row in range(h):u.mem_write(dest+row*d[4],out[row*w*4:(row+1)*w*4])
 # This replaces FUN_00414d10, including its unlock. Drop the cached sheet
 # or the next frame keeps the picture from before the hit.
 addresses.pop(s,None);textures_live.pop(s,None);menu_cache.pop(s,None)
 setreg(UC_X86_REG_EAX,1);setreg(UC_X86_REG_ESP,sp+4);setreg(UC_X86_REG_EIP,ret)
u.hook_add(UC_HOOK_CODE,copy_texture,begin=0x414d10,end=0x414d10)
# FUN_00415060. Kinds 0 and 1 are 16-bit effect sheets; kind 2 is RGBA.
# Leaving 0 and 1 to the guest walks every pixel and holds the animation.
def copy_image(uc,pc,size,user):
 sp=reg(UC_X86_REG_ESP)
 ret,s,src,sx,sy,sw,sh,x,y,w,h,kind=read(sp,12)
 d=surfs.get(s)
 if kind not in (0,1,2) or not d or d[21]!=32 or x+w>d[3] or y+h>d[2] or sx+w>sw or sy+h>sh or not w or not h:return
 if sw>8192 or sh>8192:return
 raster=globals().get('raster')
 if kind==2:
  offset=src+4*(sw*sy+sx)
  pixels=u.mem_read(offset,4*((h-1)*sw+w))
  swap=getattr(raster,'swapBGRA',None)
  if swap:
   buf=c.create_string_buffer(bytes(pixels),len(pixels))
   swap(buf,len(pixels))
   pixels=buf.raw
  else:
   pixels[0::4],pixels[2::4]=pixels[2::4],pixels[0::4]
  packed=w==sw
 else:
  blit=getattr(raster,'blitImage',None)
  if not blit:return
  raw=bytes(u.mem_read(src+2*(sw*sy+sx),2*((h-1)*sw+w)))
  buf=c.create_string_buffer(w*h*4)
  if not blit(buf,w*4,raw,sw*2,w,h,kind):return
  pixels=buf.raw
  packed=True
 dest=d[9]+y*d[4]+4*x
 if packed and d[4]==w*4:u.mem_write(dest,bytes(pixels))
 else:
  stride=w*4 if packed else sw*4
  for row in range(h):u.mem_write(dest+row*d[4],bytes(pixels[stride*row:stride*row+w*4]))
 addresses.pop(s,None);textures_live.pop(s,None);menu_cache.pop(s,None)
 setreg(UC_X86_REG_EAX,1);setreg(UC_X86_REG_ESP,sp+4);setreg(UC_X86_REG_EIP,ret)
u.hook_add(UC_HOOK_CODE,copy_image,begin=0x415060,end=0x415060)
def fix_anim_loop_scan(uc,pc,size,user):
 # Original RBO_Ex3 FUN_00446fc0 omits case 9 (HP-gated branch used by Sograt Desert
 # boss kind=54 in Arena 3 & 4), causing an infinite loop on hitstun recovery (+0x2d8).
 sp=reg(UC_X86_REG_ESP)
 ret,actor=read(sp,2)
 act_id=u.mem_read(actor+0x60,1)[0]
 frm_id=u.mem_read(actor+0x61,1)[0]
 hdr=read(actor+0x80c)[0]
 res=frm_id+1
 if hdr:
  tbl_acts,tbl_frms=read(hdr+4,2)
  base_idx=read(tbl_acts+act_id*12+8)[0] if tbl_acts else 0
  u2=frm_id
  for _ in range(256):
   fa=tbl_frms+(base_idx+u2)*300
   op,arg=u.mem_read(fa+0xb,2)
   if op in (0,6):
    res=arg;break
   if op in (2,4,5):
    res=u2+1;break
   if op in (1,3,7,8,9):
    u2+=1;continue
   res=u2+1;break
  else:
   res=u2+1
 setreg(UC_X86_REG_EAX,res&0xffffffff)
 setreg(UC_X86_REG_ESP,sp+4)
 setreg(UC_X86_REG_EIP,ret)
u.hook_add(UC_HOOK_CODE,fix_anim_loop_scan,begin=0x446fc0,end=0x446fc0)
def _archive_rank(path):
 leaf=path.replace('\\','/').split('/')[-1].upper()
 entry=archive_index().get(leaf)
 if entry is None:return -1
 src=entry[3]
 if ':' in src:
  arc=src.split(':',1)[0].upper()
  if arc in _PAC_RANK:return _PAC_RANK[arc]
 return len(_PAC_ORDER)
def fix_dt2_precedence(uc,pc,size,user):
 # Original FUN_00406140(dt2_path, dat_path) compares PAC mount indices so newer disc .DT2
 # action overlays (e.g. Ex3Disc.pac:FOX.DT2, SWORDMAN_M.DT2, etc.) override older .DAT files,
 # while newer .DAT files (e.g. Ex3Disc.pac:SYSTEMEFFECT.DAT) beat older .DT2 files.
 # Because our CreateFileA hook serves archive members directly, FUN_00426d50 saw every .DAT
 # as a loose disk file (ret 0) and FUN_00406140 always returned 1, skipping all 94 .DT2 patches!
 sp=reg(UC_X86_REG_ESP)
 ret,p_dt2,p_dat=read(sp,3)
 r_dt2=_archive_rank(guest_bytes(p_dt2).decode('latin1','ignore')) if p_dt2 else -1
 r_dat=_archive_rank(guest_bytes(p_dat).decode('latin1','ignore')) if p_dat else -1
 res=0xffffffff if (r_dt2>=0 and r_dt2>r_dat) else 1
 setreg(UC_X86_REG_EAX,res)
 setreg(UC_X86_REG_ESP,sp+4)
 setreg(UC_X86_REG_EIP,ret)
u.hook_add(UC_HOOK_CODE,fix_dt2_precedence,begin=0x406140,end=0x406140)
def unmapped(uc,access,address,size,value,user):
 print('unmapped',hex(address),'eip',hex(reg(UC_X86_REG_EIP)))
 return False
u.hook_add(UC_HOOK_MEM_READ_UNMAPPED|UC_HOOK_MEM_WRITE_UNMAPPED|UC_HOOK_MEM_FETCH_UNMAPPED,unmapped)
draw_functions=[0x43c5f0,0x439450,0x473cb0,0x473890,0x473f20,0x474d40,0x45f0a0,0x43c600,0x470090,0x444860,0x470730,0x433ec0,0x46bd80,0x475c90,0x43c5e0,0x43c5c0,0x433ea0]
def call(fn,*args):
 sp=stack-512;put(sp,end,*args);setreg(UC_X86_REG_ESP,sp)
 try:u.emu_start(fn,end,timeout=0 if fn in draw_functions or fn in (0x43c170,0x467130,0x40b450,0x40b380) else 120000000,count=0)
 finally:
  if reg(UC_X86_REG_EIP)!=end:print('return',hex(fn),hex(reg(UC_X86_REG_EIP)),reg(UC_X86_REG_EAX))
 assert reg(UC_X86_REG_EIP)==end
 return reg(UC_X86_REG_EAX)
cues={}
audio_pending=False
from functools import lru_cache
@lru_cache(maxsize=48)
def effect_bytes(name):
 return archive_bytes(name)[0]
ambient_slots=set()
bgm_links={}
active_bgm_banks={-1:None,-2:None}
active_bgm_gen={-1:0,-2:0}
fade_bind_bank={}
fade_armed_gen={}
def _is_ambient_cue(slot,name,raw_path=''):
 low=(name or '').lower()
 rp=(raw_path or '').replace('/','\\').lower()
 # Any sound loaded from \se\ (e.g. st12_conveyor_on/off, st13_chat_open/minotaur_cry,
 # st10_bg_water, st11_bg_kisimi, st05_bg_wave1, st03_horong) or into banks >= 9 is
 # environmental/ambient and must NEVER replace main BGM on channel -1.
 if '\\se\\' in rp or '_bg_' in low or slot>=9:return True
 if low and low!='null.wav':
  try:
   src=archive_bytes(low)[1]
   if src and str(src).upper().startswith('SE.PAC:'):return True
  except Exception:pass
 return False
def ambient_bank(slot):
 # Stage 1 loads bird ambient into bank 8, while Stages 2/3/5/7/10-15 load
 # clear.wav into bank 8 and ambient loops into banks 9/10+. Track which banks
 # last loaded ambient cues so clear.wav always replaces boss BGM on channel -1.
 if slot in ambient_slots:return True
 if slot>=9:return True
 name=(cues.get((True,slot,0)) or cues.get((True,slot,1)) or '').lower()
 return _is_ambient_cue(slot,name)
def audio_event(uc,pc,size,user):
 global audio_pending
 if pc==0x467030:
  audio_pending=True
  return
 if pc==0x466750:
  if 'window' not in globals():return
  ret_pc=read(reg(UC_X86_REG_ESP))[0]
  bank=struct.unpack('<i',bytes(u.mem_read(reg(UC_X86_REG_ESP)+4,4)))[0]
  if bank<0:
   window.stopCue(-1);window.stopCue(-2)
   active_bgm_banks[-1]=None;active_bgm_banks[-2]=None
   active_bgm_gen[-1]+=1;active_bgm_gen[-2]+=1
  else:
   from_fade=(ret_pc==0x466a94)
   for _ch in (-1,-2):
    if active_bgm_banks[_ch]==bank:
     # Ignore stale fade completions armed before the current track on this bank started.
     if from_fade and fade_armed_gen.get((_ch,bank))!=active_bgm_gen[_ch]:
      continue
     window.stopCue(_ch);active_bgm_banks[_ch]=None;active_bgm_gen[_ch]+=1
  return
 if pc in (0x466be0,0x466c10,0x466c40):
  # Bind, set, and arm the centibel ramp (FUN_00466be0, FUN_00466c10, FUN_00466c40).
  if 'window' not in globals():return
  n=5 if pc==0x466c10 else 3 if pc==0x466be0 else 2
  vals=struct.unpack('<'+'i'*n, bytes(u.mem_read(reg(UC_X86_REG_ESP)+4, 4*n)))
  if pc==0x466be0:
   fade,kind,bank=vals
   if kind==3:
    fch=-2 if ambient_bank(bank) else -1
    fade_bind_bank[fade]=(bank,fch)
    if active_bgm_banks[fch]!=bank:
     return
    # Native mixer uses channel 8 as the Ambient bus sentinel for kind==3; route
    # non-ambient banks (including clear.wav on bank 8) to Music bus (0).
    window.cueFadeBind(fade,kind,8 if fch==-2 else 0)
   else:
    fade_bind_bank.pop(fade,None)
    window.cueFadeBind(fade,kind,bank)
  elif pc==0x466c10:
   fb=fade_bind_bank.get(vals[0])
   if fb is not None and active_bgm_banks[fb[1]]!=fb[0]:
    return
   window.cueFadeSet(*vals)
  else:
   fb=fade_bind_bank.get(vals[0])
   if fb is not None:
    bank,fch=fb
    if active_bgm_banks[fch]!=bank:
     if vals[1]==1:fade_armed_gen[(fch,bank)]=-1
     return
    if vals[1]==1:fade_armed_gen[(fch,bank)]=active_bgm_gen[fch]
    else:fade_armed_gen.pop((fch,bank),None)
   window.cueFadeArm(*vals)
  return
 slot,arg,path,loop=read(reg(UC_X86_REG_ESP)+4,4)
 if pc==0x466570:
  # FUN_00466570(bank, seg_from, seg_to, loop_flag): configures BGM segment chain and loop.
  bgm_links[slot]=(arg,path,loop)
  return
 if pc==0x4665a0:
  # Bank, then segment. Segment 0 is the intro and segment 1 is the part that loops.
  raw_path=guest_bytes(path,260).decode('latin1','replace')
  cname=raw_path.replace('/','\\').split('\\')[-1]
  if arg==0:
   cues.pop((True,slot,1),None)
   bgm_links.pop(slot,None)
  cues[True,slot,arg]=cname
  if cname.lower()!='null.wav':
   if _is_ambient_cue(slot,cname,raw_path):ambient_slots.add(slot)
   else:ambient_slots.discard(slot)
  return
 if pc==0x466670:
  if 'window' not in globals():return
  intro,looped=cues.get((True,slot,0)),cues.get((True,slot,1))
  channel=-2 if ambient_bank(slot) else -1
  link=bgm_links.get(slot)
  if link is not None:
   seg_from,seg_to,loop_flag=link
   first_name=cues.get((True,slot,seg_from)) or intro or looped
   second_name=cues.get((True,slot,seg_to)) if seg_to!=seg_from else None
  else:
   first_name=intro or looped
   second_name=looped if (intro and looped and intro!=looped) else None
   loop_flag=1
  if not first_name:return
  active_bgm_banks[channel]=slot
  active_bgm_gen[channel]+=1
  window.followCue(channel,None,0)
  if second_name and first_name!=second_name:
   data=archive_bytes(first_name)[0]
   if not data:return
   status=window.playCue(channel,data,len(data),0)
   more=archive_bytes(second_name)[0]
   if more:window.followCue(channel,more,len(more))
  else:
   data=archive_bytes(first_name)[0]
   if not data:return
   status=window.playCue(channel,data,len(data),1 if loop_flag else 0)
  name=first_name
  if status==1 and os.getenv("EX3_CHECK_SOUND"):successful_cues.add(name.lower())
  if status!=1 or name not in heard:print('audio',name,status,f'(bank={slot} ch={channel})')
  heard.add(name)
  return
 if pc==0x466820:
  # The guest retries a failed DirectSound channel allocation. Play each
  # queued cue once even though this host uses Core Audio instead.
  if read(reg(UC_X86_REG_ESP))[0] in retry_sites:return
  arg=loop
 channel=slot
 if pc==0x466940:
  cues[False,slot]=guest_bytes(arg,260).split(b'\\')[-1].decode('latin1')
  return
 if 'window' not in globals():return
 if pc==0x466900:
  window.stopCue(channel)
  return
 name=cues.get((False,slot))
 if not name:
  if slot not in unheard:print("unknown cue",slot,hex(pc))
  unheard.add(slot);return
 # Deduplicate identical non-looping SFX triggered across many grouped enemies in the same frame.
 if not arg:
  _now_sfx=_time.monotonic()
  _sfx_key=name.lower()
  if _now_sfx-_sfx_last_played.get(_sfx_key,-1.0)<0.035:return
  _sfx_last_played[_sfx_key]=_now_sfx
 data=effect_bytes(name)
 if data:
  status=window.playCue(channel,data,len(data),int(bool(arg)))
  if status==1 and os.getenv("EX3_CHECK_SOUND"):successful_cues.add(name.lower())
  if status!=1 or name not in heard:print('audio',name,status,f'(bank={slot} ch={channel})')
  heard.add(name)
heard=set();unheard=set();successful_cues=set();retry_sites={0x4671ec};_sfx_last_played={}
import ex3ui

if os.getenv('EX3_LIVE')=='play':
 for pc in [0x467030,0x466570,0x4665a0,0x466940,0x466820,0x4668a0,0x466900,0x466670,0x466750,0x466be0,0x466c10,0x466c40]:
  u.hook_add(UC_HOOK_CODE,audio_event,begin=pc,end=pc)
if __name__=='__main__':
 call(0x43ac70);call(0x406a10)
 assert call(0x415890,1,0,0x1000000,640,480,32)
 assert call(0x4163e0,255,0,0)
 put(0x256bc6c,0x256bc58)
 u.mem_write(0x4a0a18,struct.pack('<4f',208.0,480.0,208.0,32.0))
 for addr,n in [(0x4a08d8,1),(0x4a0910,2),(0x4a09b8,1),(0x4a0980,1),(0x4a09f0,16),(0x4a0d00,16)]:
  call(0x476e70,addr,n,1024,1024)
 call(0x4774c0);call(0x477530)
 put(0x256bd14,0,8,9,7,1,2);put(0x256bca0,6)
 import ctypes as c,zlib
 work=_work_root
 _settings_path=work/'settings.json'
 def _load_ui_style():
  env=os.getenv('EX3_UI_STYLE','').strip().lower()
  if env in ('modern','original'):return env
  try:
   if _settings_path.is_file():
    val=json.loads(_settings_path.read_text(encoding='utf-8')).get('ui_style','modern')
    if val in ('modern','original'):return val
  except Exception:pass
  return 'modern'
 ui_style=_load_ui_style()
 def _save_ui_style(style):
  if os.getenv('EX3_TEST_MUTE'):return
  try:
   data={}
   if _settings_path.is_file():
    try:data=json.loads(_settings_path.read_text(encoding='utf-8'))
    except Exception:data={}
   if not isinstance(data,dict):data={}
   data['ui_style']=style
   _settings_path.parent.mkdir(parents=True,exist_ok=True)
   _settings_path.write_text(json.dumps(data,indent=2),encoding='utf-8')
  except Exception:pass
 raster=c.CDLL(str(_find_native_lib('raster')))
 raster.drawQuad.argtypes=[c.c_void_p,c.c_char_p,c.c_int,c.c_int,c.c_char_p]
 raster.coverAlpha.argtypes=[c.c_char_p,c.c_int]
 raster.coverIfClear.argtypes=[c.c_char_p,c.c_int]
 raster.coverIfClear.restype=c.c_int
 raster.paintNode.argtypes=[c.c_void_p,c.c_char_p,c.c_int,c.c_char_p,c.c_int,c.c_int]
 raster.paintNode.restype=c.c_int
 put(0x256bcd8,1234);put(0x256bcbc,1235);put(0x256bc88,255,255,255)
 call(0x477010);call(0x476e70,0x4a08a8,1,1024,512)
 print('BG',read(0x4a08d0,2),struct.unpack('<4f',u.mem_read(0x4a08c0,16)))
 textures={}
 from EX3Assets import extract
 imgs={}
 for name,raw,source in extract(_game_dir/"DATA"):
  if name not in imgs:imgs[name]=raw;print(name,source)
 for key,name in [(1234,'TITLE'),(1235,'TITLE_BG001'),(1236,'LOBBY'),(1237,'C_CREATE01'),(1238,'C_CREATE02'),(1239,'RESULT'),(1240,'NOBOT')]:
  raw=imgs.get(name+".IMG")
  if raw is None:raw=archive_bytes(name+".IMG")[0]
  w,h=struct.unpack_from('<II',raw,12)
  assert len(raw)==20+w*h*4
  pixels=raw[20:]
  translated=work/(name+'.EN.bgra')
  if name not in ('C_CREATE01','C_CREATE02') and translated.exists() and translated.stat().st_size==w*h*4:
   if name!='TITLE' or hashlib.sha256(pixels).hexdigest()==_JP_TITLE_SHA:
    pixels=translated.read_bytes()
  textures[key]=(pixels,w,h)
 _lobby_bgra_textures={}
 for _tk in (1236,1237,1238):
  if _tk in textures:
   _tp,_tw,_th=textures[_tk]
   _tb=c.create_string_buffer(_tp)
   raster.swapBGRA(_tb,len(_tp))
   _traw=bytes(_tb.raw)
   _lobby_bgra_textures[_tk]=(_tw,_th,_traw,c.cast(c.c_char_p(_traw),c.c_void_p).value)
 menu_cache.clear();white_cell_cache.clear()
 def paint_layers(dest, hide_solid_white=False, all_layers=False, menu=True):
  live={}
  swapped={}
  def image_for(key):
   if key in textures:return textures[key]
   if key in live:return live[key]
   d=surfs.get(key)
   if not d:return None
   w,h,pitch=d[3],d[2],d[4]
   if not (0<w<=2048 and 0<h<=2048 and pitch>=w*4):return None
   # menu_cache is invalidated on every surface unlock, blit, or release.
   # Match surface geometry/pointer as well in case a handle is reused.
   sig=(d[9],w,h,pitch,d[25])
   cached=menu_cache.get(key)
   if cached and cached[0]==sig:
    live[key]=cached[1]
    if cached[2]:swapped[key]=cached[2]
    return live[key]
   raw=bytes(u.mem_read(d[9],h*pitch))
   if pitch!=w*4:
    raw=b''.join(raw[row*pitch:row*pitch+w*4] for row in range(h))
   # XRGB sheets leave alpha at 0. Coverage is in the color, and black is empty.
   # Sheets like ST_SELECT.IMG already carry real alpha despite d[25]==0; preserve it.
   if d[25]==0:
    buf=c.create_string_buffer(raw)
    if raster.coverIfClear(buf,len(raw)):raw=buf.raw
   live[key]=(raw,w,h)
   if len(menu_cache)>=64:menu_cache.clear();white_cell_cache.clear()
   menu_cache[key]=[sig,live[key],None]
   return live[key]
  # The standing character is linked from layer heads past the menu's
  # first 16. The stage map stays on those 16 so a leftover sprite cannot cover it.
  # The animated tavern links the head of each layer to the next.
  # The outer loop already visits those heads in painter order. Following
  # each suffix again repaints tens of thousands of nodes per menu frame.
  heads=read(0x7662d0,256*3)
  for layer in reversed(range(256 if all_layers else 16)):
   if not menu and layer<16:continue
   nodes=[]
   p=heads[3*layer]
   while p and not (0x7662d0<=p<0x766ed0):
    nodes.append(p)
    p=read(p)[0]
   for p in nodes:
    kind=read(p+8)[0]
    if kind==6:
     raster.paintNode(dest,bytes(u.mem_read(p,64)),64,None,0,0)
    elif kind in (1,2):
     blob=bytes(u.mem_read(p,100 if kind==1 else 252))
     key=struct.unpack_from('<I',blob,0x58 if kind==1 else 0x78)[0]
     image=image_for(key)
     if image:raster.paintNode(dest,blob,len(blob),*image)
     else:raster.paintNode(dest,blob,len(blob),None,0,0)
    elif kind in (3,13):
     key=read(p+256)[0]
     # draw_queue already drew the room, shadow and actors in BGRA.
     # Keep walking all heads for UI, but do not paint the world twice.
     if all_layers and layer>=90 and key in surfs and read(0x766ec4)[0]:continue
     image=image_for(key)
     if image:
      verts=bytes(u.mem_read(p+128,128))
      if key in (1237,1238):
       # EX3 menu vertices use D3D integer pixel centers. The rasterizer
       # samples at half pixels. Align the atlas to avoid next-row bleed.
       adjusted=bytearray(verts)
       for off in range(0,128,32):
        vx,vy=struct.unpack_from('<ff',verts,off)
        struct.pack_into('<ff',adjusted,off,vx+.5,vy+.5)
       verts=bytes(adjusted)
      # The ordered quad path swaps red and blue. UI sheets and character
      # sprites are stored for that swap. The 1024 tavern pictures are already
      # BGRA, so swap those once here and the draw puts the warm colors back.
      raw,w,h=image
      if key not in textures and w>=512:
       if key not in swapped:
        buf=c.create_string_buffer(raw)
        raster.swapBGRA(buf,len(raw))
        swapped[key]=(buf.raw,w,h)
        if key in menu_cache:menu_cache[key][2]=swapped[key]
       image=swapped[key]
      if hide_solid_white:
       tex,tw,th=image
       u0,v0=struct.unpack_from('<ff',verts,24)
       u1,v1=struct.unpack_from('<ff',verts,96+24)
       if u1<u0:u0,u1=u1,u0
       if v1<v0:v0,v1=v1,v0
       wck=(key,int(u0*1024),int(v0*1024),int(u1*1024),int(v1*1024))
       skip=white_cell_cache.get(wck)
       if skip is None:
        white=n=0
        for sy in range(4):
         for sx in range(4):
          tx=min(tw-1,max(0,int((u0+(u1-u0)*(sx+0.5)/4)*tw)))
          ty=min(th-1,max(0,int((v0+(v1-v0)*(sy+0.5)/4)*th)))
          px=tex[4*(ty*tw+tx):4*(ty*tw+tx)+4]
          n+=1
          if px[3]>200 and px[0]>240 and px[1]>240 and px[2]>240:white+=1
        skip=(white*2>=n)
        if len(white_cell_cache)>512:white_cell_cache.clear()
        white_cell_cache[wck]=skip
       # This sheet is XRGB. A cell that is mostly opaque white is empty padding,
       # and covering the map with it hides the stage marker.
       if skip:continue
      drew=raster.drawQuad(dest,*image,verts)
      if not drew and read(p+256)[0] in textures:
       # A glyph cell can collapse to a zero-width quad. That is empty, not a failed draw.
       xs=[struct.unpack_from('<f',verts,i*32)[0] for i in range(4)]
       ys=[struct.unpack_from('<f',verts,i*32+4)[0] for i in range(4)]
       if max(xs)-min(xs)>0.5 and max(ys)-min(ys)>0.5:assert drew
 draw_queue=None
 def paint_version(frame):
  # Font 2 would draw this into a sheet. That sheet needs a device texture the
  # title can create only after graphics init, so the line is stamped here.
  glyphs={
   'V':(0x11,0x11,0x11,0x11,0x11,0x0A,0x04),'e':(0x00,0x0E,0x11,0x1F,0x10,0x0E,0x00),
   'r':(0x00,0x16,0x19,0x10,0x10,0x10,0x00),'s':(0x00,0x0F,0x10,0x0E,0x01,0x1E,0x00),
   'i':(0x04,0x00,0x0C,0x04,0x04,0x0E,0x00),'o':(0x00,0x0E,0x11,0x11,0x11,0x0E,0x00),
   'n':(0x00,0x16,0x19,0x11,0x11,0x11,0x00),':':(0x00,0x04,0x00,0x00,0x04,0x00,0x00),
   '4':(0x04,0x0A,0x12,0x1F,0x02,0x02,0x00),'.':(0x00,0x00,0x00,0x00,0x00,0x04,0x00),
   '0':(0x0E,0x11,0x13,0x15,0x19,0x11,0x0E),' ':(0,0,0,0,0,0,0),
  }
  text='Version: 4.000'
  x,y=632-len(text)*6,468
  for ch in text:
   rows=glyphs[ch]
   for row,bits in enumerate(rows):
    for col in range(5):
     if bits&(1<<(4-col)):
      for dx,dy,color in ((1,1,b'\x00\x00\x00\xff'),(0,0,b'\xff\xff\xff\xff')):
       px,py=x+col+dx,y+row+dy
       if 0<=px<640 and 0<=py<480:frame[(py*640+px)*4:(py*640+px)*4+4]=color
   x+=6
 def pick_title_background():
  # The sheet stays on the original bilingual title. The background is whichever
  # title_bg file the original counter finds, not the town picture every time.
  call(0x433f10)
  count=read(0xb29688)[0]
  if count<1:return
  call(0x433f60)
  path=guest_bytes(0xadfd84,260).split(b'\0',1)[0].decode('latin1')
  leaf=path.replace('\\','/').split('/')[-1]
  data,source=archive_bytes(leaf)
  if not data:return
  w,h=struct.unpack_from('<II', data, 12)
  if len(data)!=20+w*h*4:return
  textures[1235]=(data[20:],w,h)
  print('title background',leaf,source,'of',count)
 pick_title_background()
 menu_buf=c.create_string_buffer(640*480*4)
 def _use_hd_lobby():
  return bool(interactive and draw_queue and hasattr(window,'presentSized'))
 def _present_lobby(frame):
  if len(frame)==1280*960*4 and hasattr(window,'presentSized'):
   window.presentSized(frame,2)
  else:
   window.present(frame)
 def render(lobby=False,menu=True,hd=None):
  # A frame starts with empty pools. The cursor triangle is taken from a
  # 50-slot list, and the drawer writes through a null pointer once that
  # list is full. Counts used to survive from the previous menu frame.
  put(0x4b7e48,0);put(0x80473c,0);put(0x4b7e40,0);put(0x4b7e44,0);put(0x7662c8,0)
  u.mem_write(0x7662d0,bytes(3072))
  if lobby:
   # Keep tavern waitress actors grounded on the floor (y==0) if a transition perturbs their height.
   _wp=read(0x22e84ec+0x974)[0]
   _wseen=set()
   while _wp and _wp not in _wseen:
    _wseen.add(_wp)
    if read(_wp+0x34)[0] in (190,191):
     if struct.unpack_from('<i',bytes(u.mem_read(_wp+0x9c,4)),0)[0]<0:
      put(_wp+0x9c,0)
    _wp=read(_wp+4)[0]
   # During allocation the normal battle camera targets an empty group.
   # Frame the standing preview around the tavern script's horizontal
   # origin. Restore the script camera before the next update.
   preview=read(0x4a5974)[0]==2 and read(0x4a2964)[0] in (5,6,7)
   if preview:
    camera=read(0x48fb10,3)
    call(0x4335f0,24);call(0x433600,120)
   if any(read(0x22e84ec+i*0x974)[0] for i in range(6)):call(0x444640)
   call(0x43c5f0)
   call(0x40bb80);call(0x40f0b0);call(0x40f1a0)
   call(0x46f570);call(0x43c5c0)
  else:
   call(0x477070)
   if read(0x256bd30)[0]==3:call(0x472e30)
   if read(0x256bcb8)[0]:call(0x478070)
   call(0x477ab0);call(0x477130,9,255)
  use_hd=(_use_hd_lobby() if hd is None else bool(hd)) and lobby and draw_queue
  if use_hd:
   draw_queue(None,True,scale=2,menu=menu)
   if preview:put(0x48fb10,*camera)
   return hd_buf
  frame=menu_buf
  c.memset(frame,0,len(frame))
  # The tavern room and its people hang off the scene root. The menu card
  # hangs off the layer heads, so the card is painted over the room.
  if lobby and draw_queue:
   draw_queue(frame,False,menu=menu)
   if preview:put(0x48fb10,*camera)
  paint_layers(frame, all_layers=lobby, menu=menu)
  if not lobby:paint_version(frame)
  if interactive:return frame
  front,back=read(0xa33ab4,2)
  u.mem_write(surfs[back][9],frame.raw)
  presented=call(0x4163e0,255,0,0)
  out=bytes(u.mem_read(surfs[front][9],len(frame)))
  assert out==frame.raw and any(out),(presented,read(0x4a5974)[0],read(0x4a6468)[0])
  return out
 def png(data,path):
  if os.getenv('EX3_LIVE')=='play' and not path.name.startswith('clock'):return
  def chunk(tag,body):return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))
  w,h=(1280,960) if len(data)==1280*960*4 else (640,480)
  rgb=bytearray(w*h*3)
  for j in range(3):rgb[j::3]=data[2-j::4]
  lines=b''.join(b'\0'+rgb[i:i+w*3] for i in range(0,len(rgb),w*3))
  path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(lines))+chunk(b'IEND',b''))
 interactive=os.getenv('EX3_LIVE')=='play'
 _set_fps_vis=None
 _set_battle_state=None
 if interactive:
  import time
  _win_lib=_find_native_lib('ex3window') if os.getenv('EX3_NATIVE_LIBDIR') else (work/f'ex3window.{_LIB_EXT}')
  window=globals().get('_reused_window') or c.CDLL(str(_win_lib))
  window.present.argtypes=[c.c_void_p]
  window.presentSized.argtypes=[c.c_void_p,c.c_int]
  window.followCue.argtypes=[c.c_int,c.c_char_p,c.c_int]
  window.cueFadeBind.argtypes=[c.c_int,c.c_int,c.c_int]
  window.cueFadeSet.argtypes=[c.c_int,c.c_int,c.c_int,c.c_int,c.c_int]
  window.cueFadeArm.argtypes=[c.c_int,c.c_int]
  _set_fps_vis=getattr(window,'setFpsVisible',None)
  if _set_fps_vis:_set_fps_vis.argtypes=[c.c_int]
  _set_battle_state=getattr(window,'setBattleState',None)
  if _set_battle_state:_set_battle_state.argtypes=[c.c_int]
  window.openWindow()
  _KEY_LABELS=["Right","Left","Up","Down","Attack","Jump","Guard","Status","Pause","Skill 1","Skill 2","Skill 3"]
  _KEY_DEFAULTS=([124,123,126,125,6,7,8,9,0,1,2,3] if sys.platform=="darwin" else [0x27,0x25,0x26,0x28,0x5A,0x58,0x43,0x56,0x41,0x53,0x44,0x46])
  _KEY_NAMES_MAC={0:"A",1:"S",2:"D",3:"F",4:"H",5:"G",6:"Z",7:"X",8:"C",9:"V",11:"B",12:"Q",13:"W",14:"E",15:"R",16:"Y",17:"T",18:"1",19:"2",20:"3",21:"4",22:"6",23:"5",24:"=",25:"9",26:"7",27:"-",28:"8",29:"0",30:"]",31:"O",32:"U",33:"[",34:"I",35:"P",36:"Enter",37:"L",38:"J",39:"'",40:"K",41:";",42:"\\",43:",",44:"/",45:"N",46:"M",47:".",48:"Tab",49:"Space",50:"`",51:"Bksp",53:"Esc",123:"Left",124:"Right",125:"Down",126:"Up",82:"Num0",83:"Num1",84:"Num2",85:"Num3",86:"Num4",87:"Num5",88:"Num6",89:"Num7",91:"Num8",92:"Num9"}
  _KEY_NAMES_WIN={0x25:"Left",0x26:"Up",0x27:"Right",0x28:"Down",0x20:"Space",0x09:"Tab",0x0D:"Enter",0x1B:"Esc",0x08:"Bksp",0x10:"Shift",0x11:"Ctrl",0xBC:",",0xBE:".",0xBF:"/",0xBA:";",0xDE:"'",0xDB:"[",0xDD:"]",0xDC:"\\",0xBD:"-",0xBB:"=",0xC0:"`"}
  def _key_name(code):
   if sys.platform=="darwin":return _KEY_NAMES_MAC.get(code,f"#{code}")
   if 0x30<=code<=0x5A:return chr(code)
   if 0x60<=code<=0x69:return f"Num{code-0x60}"
   return _KEY_NAMES_WIN.get(code,f"#{code}")
  def _apply_key_map(codes):
   fn=getattr(window,"setKeyMap",None)
   if fn and len(codes)==12:
    fn.argtypes=[c.POINTER(c.c_int),c.c_int]
    arr=(c.c_int*12)(*codes)
    fn(arr,12)
  def _load_key_map():
   p=work/"keys.json"
   if p.is_file():
    try:
     import json as _jk
     d=_jk.loads(p.read_text(encoding="utf-8"))
     arr=d.get(sys.platform)
     if isinstance(arr,list) and len(arr)==12 and all(isinstance(v,int) for v in arr):
      return list(arr)
    except Exception:pass
   return list(_KEY_DEFAULTS)
  def _save_key_map(codes):
   p=work/"keys.json"
   try:
    import json as _jk
    d=_jk.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}
    if not isinstance(d,dict):d={}
    d[sys.platform]=list(codes)
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(_jk.dumps(d,indent=2),encoding="utf-8")
   except Exception:pass
  _cur_keys=_load_key_map()
  _apply_key_map(_cur_keys)
  def menu_music(name):
   intro=archive_bytes(name+'01.wav')[0]
   loop=archive_bytes(name+'02.wav')[0]
   if intro and loop:
    active_bgm_banks[-1]=None
    active_bgm_gen[-1]+=1
    window.followCue(-1,None,0)
    if window.playCue(-1,intro,len(intro),0)==1:
     window.followCue(-1,loop,len(loop))
     print("menu music",name)
  def tick_tavern_actors(ticks=2):
   # EX3 ticks tavern actors & Stage00.fob at 120 Hz (Timer 0 = 120, Timer 1 = 60 render).
   if read(0x22e84ec+0x974)[0]:
    _sync_tavern_secret_sprites()
    # Never let menu navigation inputs (Up/Down/Left/Right) leak into tavern actor combat AI.
    for _slot in range(3):
     put(gate+0x8014+16*_slot,0);put(gate+0x8050+4*_slot,0)
    for _ in range(ticks):
     call(0x444640)
     call(0x43bfb0)
     call(0x43bfc0)
     call(0x43bfe0)
    _clamp_tavern_secret_poses()
  def menu_key(image,allowed):
   _present_lobby(image)
   last=0
   deadline=time.monotonic()
   while True:
    key=window.pollKeys()
    if key<0:raise SystemExit
    if not key&0x10000 and key&allowed and not last&allowed:return key&allowed
    last=key
    # The class card waits here. Advance the tavern at native 120Hz (2 ticks per 60Hz frame).
    if read(0x22e84ec+0x974)[0]:
     tick_tavern_actors(2)
     _present_lobby(render(True,menu=(ui_style!='modern')))
    now=time.monotonic()
    deadline=max(deadline+1/60,now)
    if deadline>now:time.sleep(deadline-now)
 if not interactive:
  count=read(0x256bca0)[0]
  print('menu',read(0x256bd14,count))
  for i in range(count):
   assert read(0x256bcdc)[0]==i
   png(render(),work/f'title{i}.png')
   put(0xadfee0,8);call(0x478290)
  assert read(0x256bcdc)[0]==0
  put(0xadfee0,4);call(0x478290)
  assert read(0x256bcdc)[0]==count-1
  put(0xadfee0,8);call(0x478290)
  put(0xadfee0,16);print('confirm',call(0x478290),read(0x256bd30))
  assert read(0x256bd30)[0]==3
  for t in range(60):
   result=call(0x478390)
   assert result==(2 if t==59 else 1),(result,t)
  print('Normal Mode transition',result,read(0x255fa4c))
 put(0xbc80bc,gate+0x8000);put(gate+0x8000,gate+0x8010,gate+0x8020,gate+0x8030)
 put(0x251fd38,gate+0x9000);put(0xbc80c4,gate+0x8050,3)
 put(0x4a63e4,1236)
 for addr,n in [(0x48a230,22),(0x48a658,1),(0x48a690,12),(0x48a930,1),(0x48a968,1),(0x48a9a0,1),(0x48a9d8,5),(0x48aaf0,1),(0x48ab28,1),(0x48ab60,7)]:
  call(0x476e70,addr,n,1024,1024)
 put(0x4a64e8,1237);put(0x4a5e7c,1238)
 for addr,n in [(4765976, 14), (4766552, 1), (4766624, 1), (4766696, 1), (4766888, 10), (4766744, 3), (4767568, 3), (4767704, 2), (4767808, 2), (4767920, 21), (4768776, 1), (4768832, 12), (4762768, 2), (4763704, 11), (4764408, 11), (4765112, 12), (4765880, 2), (4767384, 4), (4762864, 18), (4763608, 1), (4763656, 1)]:call(0x476e70,addr,n,1024,1024)
 call(0x469360);call(0x407630)
 for slot in range(3):call(0x456780,slot,0xffffffff)
 for i in range(3):call(0x407e30,0x4a2920+0x1018*i,i)
 # FUN_0043c610(0) up to the Direct3D submission. EX3 builds the actual draw list.
 textures_live={};menu_cache.clear();hud_overrides.clear();_styled_bubbles.clear()
 class Tex(c.Structure):
  _fields_=[('tex',c.c_void_p),('w',c.c_int),('h',c.c_int),('key',c.c_uint32)]
 raster.drawBatch.argtypes=[c.c_void_p,c.c_char_p,c.c_int]
 raster.drawBatchHD.argtypes=raster.drawBatch.argtypes
 _draw_batch_clear=getattr(raster,'drawBatchClear',None)
 _draw_batch_hd_clear=getattr(raster,'drawBatchHDClear',None)
 if _draw_batch_clear is not None:_draw_batch_clear.argtypes=raster.drawBatch.argtypes
 if _draw_batch_hd_clear is not None:_draw_batch_hd_clear.argtypes=raster.drawBatch.argtypes
 raster.swapBGRA.argtypes=[c.c_char_p,c.c_int]
 raster.blitImage.argtypes=[c.c_void_p,c.c_int,c.c_char_p,c.c_int,c.c_int,c.c_int,c.c_int]
 raster.blitImage.restype=c.c_int
 _has_any_alpha=getattr(raster,'hasAnyAlpha',None)
 if _has_any_alpha is not None:
  _has_any_alpha.argtypes=[c.c_void_p,c.c_int]
  _has_any_alpha.restype=c.c_int
 raster.buildBatch.argtypes=[c.c_void_p,c.c_uint32,c.c_int,c.c_void_p,c.c_uint32,c.c_int,c.c_void_p,c.c_uint32,c.c_int,c.c_void_p,c.c_uint32,c.c_int,c.c_void_p,c.c_uint32,c.c_int,c.c_void_p,c.c_uint32,c.c_int,c.c_uint32,c.POINTER(Tex),c.c_int,c.c_void_p,c.c_int]
 raster.buildBatch.restype=c.c_int
 strip_pack=struct.Struct('@Pii128s')
 addresses={}
 batch_slab=c.create_string_buffer(strip_pack.size*4096)
 frame_buf=c.create_string_buffer(640*480*4)
 hd_buf=c.create_string_buffer(1280*960*4)
 # Per-character lives state for 2-3 player co-op (3 lives per character;
 # survivors can finish the stage after a teammate loses all lives).
 def signed32(v):
  return v-0x100000000 if v>=0x80000000 else v
 life_state={"active":False,"respawns":[0,0,0],"dying":[False,False,False],"eliminated":[False,False,False],"elim_ticks":[0,0,0],"last_hit_actor":0}
 def sync_engine_lives():
  if not life_state["active"]:return
  rem=sum(life_state["respawns"][i] for i in range(3) if not life_state["eliminated"][i])
  put(0xadff78,rem)
  put(0xade9c0,sum(1 for i in range(3) if life_state["dying"][i]))
 def suppress_eliminated():
  if not life_state["active"] or not any(life_state["eliminated"]):return
  ps=read(0xadff5c,3)
  for i,p in enumerate(ps):
   if p and life_state["eliminated"][i]:
    put(p+0x854,0);put(p+0x848,0)
    put(p+0x858,read(p+0x858)[0]&~3)
    put(p+0x28,(read(p+0x28)[0]&~0x80)|0x20)
    put(0x24b1d58+4*i,1)
    st=read(p+0x814)[0]
    if st and read(st+0x18)[0]>0:put(st+0x18,0)
    # Stop dead corpse blink/flash unconditionally and hide corpse offscreen after collapse (~1s).
    # Also follow a living survivor's X so stage-exit / boss-door triggers and camera leashes
    # never block progression behind an eliminated player.
    put(p+0x4c8,0)
    put(p+0x3f4,0,2,0)
    life_state["elim_ticks"][i]+=1
    if life_state["elim_ticks"][i]>=60:
     put(p+0x9c,0x10000)
     alive_xs=[signed32(read(ap+0x98)[0]) for ai,ap in enumerate(ps) if ap and not life_state["eliminated"][ai]]
     if alive_xs:
      sx=max(alive_xs)&0xffffffff
      put(p+0x98,sx);put(p+0xa4,sx)
 def init_party_lives():
  _hud_card_meta.clear()
  ps=read(0xadff5c,3)
  per=read(0xadff78)[0]
  active=sum(1 for p in ps if p)>1
  life_state["active"]=active
  life_state["respawns"]=[per if ps[i] else 0 for i in range(3)]
  life_state["dying"]=[False,False,False]
  life_state["eliminated"]=[False,False,False]
  life_state["elim_ticks"]=[0,0,0]
  life_state["last_hit_actor"]=0
  if active:
   total=sum(life_state["respawns"])
   put(0xadff78,total);put(0xadfea4,total);put(0xade9c0,0)
 def reset_party_lives():
  life_state["active"]=False
  life_state["respawns"]=[0,0,0]
  life_state["dying"]=[False,False,False]
  life_state["eliminated"]=[False,False,False]
  life_state["elim_ticks"]=[0,0,0]
  life_state["last_hit_actor"]=0
 def find_dying_slot():
  ps=read(0xadff5c,3)
  cand=life_state["last_hit_actor"]
  if cand and cand in ps:
   idx=ps.index(cand)
   if not life_state["dying"][idx] and not life_state["eliminated"][idx]:
    st=read(cand+0x814)[0]
    if st and signed32(read(st+0x18)[0])<=0:return idx
  for idx,p in enumerate(ps):
   if not p or life_state["dying"][idx] or life_state["eliminated"][idx]:continue
   st=read(p+0x814)[0]
   if st and signed32(read(st+0x18)[0])<=0:return idx
  return None
 def on_player_hit_44cd40(uc,pc,sz,user):
  if life_state["active"]:life_state["last_hit_actor"]=read(reg(UC_X86_REG_ESP)+4)[0]
 def on_player_death_436c40(uc,pc,sz,user):
  if not life_state["active"] or read(0xb07950)[0]==1:return
  slot=find_dying_slot()
  ps=read(0xadff5c,3)
  if slot is None:
   if any(ps[i] and not life_state["eliminated"][i] for i in range(3)):
    sp=reg(UC_X86_REG_ESP);ret=read(sp)[0]
    setreg(UC_X86_REG_ESP,sp+4);setreg(UC_X86_REG_EIP,ret)
   return
  if life_state["respawns"][slot]>0:
   life_state["dying"][slot]=True;sync_engine_lives()
   sp=reg(UC_X86_REG_ESP);ret=read(sp)[0]
   setreg(UC_X86_REG_ESP,sp+4);setreg(UC_X86_REG_EIP,ret)
   return
  life_state["eliminated"][slot]=True;life_state["dying"][slot]=False
  if any(ps[i] and not life_state["eliminated"][i] for i in range(3)):
   sync_engine_lives()
   sp=reg(UC_X86_REG_ESP);ret=read(sp)[0]
   setreg(UC_X86_REG_ESP,sp+4);setreg(UC_X86_REG_EIP,ret)
   return
  put(0xadff78,0);put(0xade9c0,0)
 def on_player_respawn_4468a0(uc,pc,sz,user):
  if not life_state["active"]:return
  sp=reg(UC_X86_REG_ESP);act_ptr=read(sp+4)[0]
  ps=read(0xadff5c,3)
  if act_ptr not in ps:return
  slot=ps.index(act_ptr)
  if read(0xb07950)[0]==0 and not life_state["eliminated"][slot] and life_state["respawns"][slot]>0:
   life_state["dying"][slot]=False;life_state["respawns"][slot]-=1
   sync_engine_lives();setreg(UC_X86_REG_EIP,0x446820);return
  life_state["dying"][slot]=False;life_state["eliminated"][slot]=True
  sync_engine_lives();suppress_eliminated();setreg(UC_X86_REG_EIP,0x446860)
 def on_cleanup_filter_444530(uc,pc,sz,user):
  if not life_state["active"] or not any(life_state["eliminated"]):return
  sp=reg(UC_X86_REG_ESP);ret,act_ptr,mask=read(sp,3)
  if mask&2:
   ps=read(0xadff5c,3)
   for i,p in enumerate(ps):
    if p==act_ptr and life_state["eliminated"][i]:
     setreg(UC_X86_REG_EAX,0);setreg(UC_X86_REG_ESP,sp+4);setreg(UC_X86_REG_EIP,ret);return
 def on_player_reach_425410(uc,pc,sz,user):
  if not life_state["active"] or not any(life_state["eliminated"]):return
  sp=reg(UC_X86_REG_ESP);ret,mode,thresh=read(sp,3)
  thresh_s=signed32(thresh)
  ps=read(0xadff5c,3)
  elim={ps[i] for i in range(3) if ps[i] and life_state["eliminated"][i]}
  cur=read(0x22e84ec)[0];seen=set();alive_total=0;passed=0
  while cur and cur not in seen and len(seen)<16:
   seen.add(cur)
   if cur not in elim:
    alive_total+=1
    if signed32(read(cur+0x98)[0])>=thresh_s:passed+=1
   cur=read(cur+4)[0]
  res=(1 if passed>0 else 0) if mode==0 else (1 if (alive_total>0 and passed>=alive_total) else 0)
  setreg(UC_X86_REG_EAX,res);setreg(UC_X86_REG_ESP,sp+4);setreg(UC_X86_REG_EIP,ret)
 def on_player_bounds_437fa6(uc,pc,sz,user):
  if not life_state["active"] or not any(life_state["eliminated"]):return
  ps=read(0xadff5c,3)
  elim={ps[i] for i in range(3) if ps[i] and life_state["eliminated"][i]}
  cur=read(0x22e84ec)[0];seen=set();mn=0x7fffffff;mx=-0x80000000
  while cur and cur not in seen and len(seen)<16:
   seen.add(cur)
   if cur not in elim:
    x=signed32(read(cur+0xa4)[0])
    if x<mn:mn=x
    if x>mx:mx=x
   cur=read(cur+4)[0]
  put(0xadeb50,mn&0xffffffff);put(0xadeb58,mx&0xffffffff)
 def on_hud_shared_lives_47181e(uc,pc,sz,user):
  # In multiplayer, hide the shared top-right leaf counter; per-character counters sit under each HUD card.
  if life_state["active"]:setreg(UC_X86_REG_EIP,0x471956)
 for _pc,_fn in (
  (0x44cd40,on_player_hit_44cd40),
  (0x436c40,on_player_death_436c40),
  (0x4468a0,on_player_respawn_4468a0),
  (0x444530,on_cleanup_filter_444530),
  (0x425410,on_player_reach_425410),
  (0x437fa6,on_player_bounds_437fa6),
  (0x47181e,on_hud_shared_lives_47181e),
 ):
  u.hook_add(UC_HOOK_CODE,_fn,begin=_pc,end=_pc)
 hud_textures={}
 hud_tex_cache={}
 _hud_card_cache=[None,None,None]
 _hud_dps_cache=[None,None,None]
 _hud_gem_cache=[None,None,None]
 _hud_fps_cache=[None]
 _pending_boss_warning=[False]
 def on_boss_banner_43b6e0(uc,pc,sz,usr):
  # Stage 4 (Orc Hero) calls FUN_0043b6e0 with 'BOSS MONSTER "Orc Hero"' but
  # omits the FUN_0046de10 WARNING!! animation call that other bosses trigger.
  if read(0xbc7dfc)[0]==3 and read(0x256b798)[0]==0:
   str_ptr=read(reg(UC_X86_REG_ESP)+8)[0]
   if str_ptr and guest_bytes(str_ptr,32).startswith(b'BOSS MONSTER'):
    _pending_boss_warning[0]=True
 u.hook_add(UC_HOOK_CODE,on_boss_banner_43b6e0,begin=0x43b6e0,end=0x43b6e0)
 _battle_fps=[60,60]
 def sync_native_fps(cur_fps,target_fps):
  cur_fps=max(0,min(999,int(cur_fps)))
  target_fps=max(1,min(999,int(target_fps)))
  _battle_fps[0]=cur_fps;_battle_fps[1]=target_fps
  put(0xadea64,cur_fps);call(0x437410,1)
  put(0xadea14,target_fps);call(0x437410,0)
 _hud_card_meta={}
 _hud_tex_next=0xf1000001
 _tex_table_ver=-1
 _UV_FULL=struct.pack('<ffff',0.0,0.0,1.0,1.0)
 _orig_hud_card_ys=(read(0x49d17c)[0],read(0x49d184)[0],read(0x49d18c)[0])
 _tavern_hide_menu=[False]
 _tavern_hd_render=[False]
 def apply_ui_style_mem():
  global _hud_tex_ver
  if ui_style=='modern':
   for a in (0x49d17c,0x49d184,0x49d18c):put(a,(-2000)&0xffffffff)
  else:
   for a,v in zip((0x49d17c,0x49d184,0x49d18c),_orig_hud_card_ys):put(a,v)
   node=read(0x256b940)[0]
   steps=0
   while node and steps<8:
    steps+=1
    ny=signed32(read(node+0x20)[0])
    if ny<0:put(node+0x20,ny+2016)
    node=read(node)[0]
   if hud_overrides or _styled_bubbles:
    hud_overrides.clear();_styled_bubbles.clear();_hud_tex_ver+=1
 def toggle_ui_style():
  global ui_style
  ui_style='original' if ui_style=='modern' else 'modern'
  _save_ui_style(ui_style)
  apply_ui_style_mem()
  lbl='Modern' if ui_style=='modern' else 'Original'
  if 'window' in globals() and hasattr(window,'showToast'):
   try:window.showToast(f'UI Style: {lbl}'.encode())
   except Exception:pass
  return ui_style
 apply_ui_style_mem()
 def emit_hud_quad(x0,y0,w,h,tex,color,u0=0.0,v0=0.0,u1=0.0,v1=0.0):
  node=call(0x40faf0)
  if not node:return
  x1,y1=x0+w,y0+h
  verts=struct.pack(
   '<ffffIIffffffIIffffffIIffffffIIff',
   x0,y0,0.0,1.0,color,0,u0,v0,
   x1,y0,0.0,1.0,color,0,u1,v0,
   x0,y1,0.0,1.0,color,0,u0,v1,
   x1,y1,0.0,1.0,color,0,u1,v1,
  )
  u.mem_write(node+0x80,verts)
  put(node+0x100,tex)
  call(0x40fa90,0x19,node)
 def _get_hud_buff_tex(label,tstr,rgb,warn):
  global _hud_tex_ver,_hud_tex_next
  ckey=(label,tstr,rgb,warn)
  hit=hud_tex_cache.get(ckey)
  if hit is not None:
   # Refresh LRU order
   del hud_tex_cache[ckey]
   hud_tex_cache[ckey]=hit
   return hit
  lw,lh,tw,th,bgra=ex3ui.hud.render_buff_pill(label,tstr,rgb,warn)
  ptr=c.cast(c.c_char_p(bgra),c.c_void_p).value
  tkey=_hud_tex_next
  _hud_tex_next=_hud_tex_next+1 if _hud_tex_next<0xf1ffffff else 0xf1000001
  while tkey in hud_textures:
   tkey=tkey+1 if tkey<0xf1ffffff else 0xf1000001
  hud_textures[tkey]=(tw,th,bgra,ptr)
  val=(tkey,lw,lh)
  hud_tex_cache[ckey]=val
  if len(hud_tex_cache)>64:
   old_k,old_v=next(iter(hud_tex_cache.items()))
   del hud_tex_cache[old_k]
   hud_textures.pop(old_v[0],None)
  _hud_tex_ver+=1
  return val
 def restyle_skill_bubbles():
  global _hud_tex_ver
  h0=read(0x22e830c)[0];h1=read(0x22e83ac)[0]
  if not h0 and not h1 and not hud_overrides:return
  # Evict overrides for released surfaces
  if hud_overrides:
   stale=[s for s in hud_overrides if s not in surfs]
   for s in stale:
    del hud_overrides[s]
    _styled_bubbles.pop(s,None)
   if stale:_hud_tex_ver+=1
  if _styled_bubbles and len(_styled_bubbles)>64:
   for s in [k for k in _styled_bubbles if k not in surfs]:
    del _styled_bubbles[s]
  for head_addr in (0x22e830c,0x22e83ac):
   cur=read(head_addr)[0]
   steps=0
   while cur and steps<32:
    steps+=1
    nxt,surf=read(cur+4,2)
    if surf and surf in surfs and read(cur+0x80)[0]:
     # cur+0x70 != 0 / cur+0x74 != 0 is a framed RO speech/chat/Vending/victory bubble
     # rendered by FUN_004507b0 with 0xff000000 (black) vertex tint + RO frame; cur+0x8c != 0
     # is fixed-Y framed text. Only replace standalone floating skill-cast shouts.
     if read(cur+0x70)[0]!=0 or read(cur+0x74)[0]!=0 or read(cur+0x8c)[0]!=0:
      if surf in hud_overrides:
       del hud_overrides[surf]
       _hud_tex_ver+=1
      cur=nxt
      continue
     str_ptr,str_arg=read(cur+0x54,2)
     if str_ptr:
      sig=(cur,str_ptr,str_arg)
      if _styled_bubbles.get(surf)!=sig:
       try:raw=bytes(u.mem_read(str_ptr,256)).split(b'\x00',1)[0]
       except Exception:raw=b''
       label=ex3ui.hud.clean_skill_text(raw)
       _styled_bubbles[surf]=sig
       if label:
        lw,lh,tw,th,bgra=ex3ui.hud.render_skill_pill(label)
        ptr=c.cast(c.c_char_p(bgra),c.c_void_p).value
        hud_overrides[surf]=(tw,th,bgra,ptr,lw,lh)
        u.mem_write(cur+0x1c,struct.pack('<ffff',float(lw),float(lh),float(lw),float(lh)))
        u.mem_write(cur+0x2c,_UV_FULL)
        put(cur+0x44,lw);put(cur+0x48,lh)
        cx=(-lw//2)&0xffffffff;cy=(-lh)&0xffffffff
        put(cur+0x3c,cx);put(cur+0x40,cy)
        put(cur+0x78,cx);put(cur+0x7c,cy)
        _hud_tex_ver+=1
       elif surf in hud_overrides:
        del hud_overrides[surf]
        _hud_tex_ver+=1
      else:
       ov=hud_overrides.get(surf)
       if ov is not None:
        _,_,_,_,lw,lh=ov
        cx=(-lw//2)&0xffffffff;cy=(-lh)&0xffffffff
        if bytes(u.mem_read(cur+0x2c,16))!=_UV_FULL or read(cur+0x44,2)!=(lw,lh) or read(cur+0x3c)[0]!=cx or read(cur+0x78)[0]!=cx:
         u.mem_write(cur+0x1c,struct.pack('<ffff',float(lw),float(lh),float(lw),float(lh)))
         u.mem_write(cur+0x2c,_UV_FULL)
         put(cur+0x44,lw);put(cur+0x48,lh)
         put(cur+0x3c,cx);put(cur+0x40,cy)
         put(cur+0x78,cx);put(cur+0x7c,cy)
    cur=nxt
 def draw_party_buff_timers_hud(dps_slots=()):
  if read(0xadeafc)[0] or read(0xadff7c)[0]:return
  alpha=(read(0x2569798)[0]*read(0x256b924)[0])//255
  if alpha<=0 or read(0x4b7e48)[0]>9900:return
  hud_y=signed32(read(0x256979c)[0])
  ps=read(0xadff5c,3)
  card_xs=(0,213,426)
  base_y=16.0+hud_y+(40.5 if ui_style=='modern' else (56.0 if life_state["active"] else 38.5))
  col=(alpha<<24)|0x00ffffff
  for i,p in enumerate(ps):
   if not p or life_state["eliminated"][i]:continue
   best={}
   cur=read(p+0x958)[0]
   steps=0
   while cur and steps<32:
    steps+=1
    nxt,kind,bid,ticks=read(cur,4)
    # Skip internal hidden Storm Gust chill stack tracker (bid=74, kind=0, mode=5)
    if bid==74 and kind==0 and read(cur+0x18)[0]==5:
     cur=nxt;continue
    if (bid<0x10000 or bid in ex3ui.hud.BUFF_INFO) and 30<=ticks<0x100000:
     prev=best.get(bid)
     if prev is None or ticks>prev[0]:
      stat_val=signed32(read(cur+0x20)[0]) if bid==58 else 0
      best[bid]=(ticks,stat_val,kind)
    cur=nxt
   # Endure (Male & Female Swordman) stores its 120Hz super-armor countdown directly in actor+0x724
   # rather than the actor+0x958 status linked list.
   endure_t=signed32(read(p+0x724)[0])
   if 60<=endure_t<0x100000:
    et60=(endure_t+1)//2
    prev11=best.get(11)
    if prev11 is None or et60>prev11[0]:
     best[11]=(et60,0,0)
   if not best:continue
   items=sorted(best.items(),key=lambda kv:kv[1][0])[:8]
   bx=card_xs[i]+4.0
   by=base_y+(15.0 if i in dps_slots else 0.0)
   max_x=card_xs[i]+206.0
   rows=0
   for bid,(ticks,stat_val,kind) in items:
    if bid==58 and stat_val<0:
     label,rgb='AGI-',0xd080ff
    elif bid==62 and kind==7:
     label,rgb='CURSE',0xc860ff
    else:
     info=ex3ui.hud.BUFF_INFO.get(bid) or ex3ui.hud.STATUS_KIND_INFO.get(kind)
     if info is None:
      _slot_j=_active_ui_jobs[i] if i<len(_active_ui_jobs) else None
      sk=ex3ui.data.skill(_slot_j,bid) if (bid in ex3ui.data.SKILLS or (_slot_j in ex3ui.data.SECRET_SKILLS and bid in ex3ui.data.SECRET_SKILLS[_slot_j])) else None
      label=(sk.name.replace(' ','')[:6].upper() if sk is not None else f'B{bid}')
      rgb=0xffe478
     else:
      label,rgb=info
    secs=(ticks+59)//60
    tstr=f'{secs//60}:{secs%60:02d}' if secs>=60 else f'{secs}s'
    warn=secs<=5
    tkey,lw,lh=_get_hud_buff_tex(label,tstr,rgb,warn)
    if bx+lw>max_x and bx>card_xs[i]+4.5:
     rows+=1
     if rows>=2:break
     bx=card_xs[i]+4.0
     by+=lh+2.0
    emit_hud_quad(bx,by,float(lw),float(lh),tkey,col,0.0,0.0,1.0,1.0)
    bx+=lw+2.0
 def draw_party_lives_hud():
  if not life_state["active"] or read(0xadeafc)[0] or read(0xadff7c)[0]:return
  alpha=(read(0x2569798)[0]*read(0x256b924)[0])//255
  sys_tex=read(0x256b654)[0]
  if alpha<=0 or not sys_tex or read(0x4b7e48)[0]>9960:return
  hud_y=signed32(read(0x256979c)[0])
  ps=read(0xadff5c,3)
  card_xs=(0,213,426)
  for i,p in enumerate(ps):
   if not p:continue
   elim=life_state["eliminated"][i]
   lives=0 if elim else (1+life_state["respawns"][i])
   digits=[lives//10,lives%10] if lives>=10 else [lives]
   glyphs=[0x11,0x0f]+digits
   bx=card_xs[i]+4.5
   by=16.0+hud_y+37.5
   gw,gh,step=14.0,14.0,12.5
   if elim:rgb=0x00ff5858
   elif lives==1:rgb=0x00ffd248
   else:rgb=0x00ffffff
   col=(alpha<<24)|rgb
   # Layer 0x19 prepends, so emit glyphs first and backdrop last.
   gx=bx+2.0
   for g in glyphs:
    u0,v0,du,dv=struct.unpack('<4f',u.mem_read(0x49f570+g*40,16))
    emit_hud_quad(gx,by,gw,gh,sys_tex,col,u0,v0,u0+du,v0+dv)
    gx+=step
   pill_w=(gx-bx)+3.0
   bg_col=(int(alpha*0.62)<<24)|0x00101620
   emit_hud_quad(bx-1.0,by-1.0,pill_w,gh+2.0,0,bg_col)
 _active_ui_jobs=[2,None,None]
 _secret_run_ticks=[0,0,0]
 _secret_regen_ticks=[0,0,0]
 _secret_dead_notified=[False,False,False]
 _secret_base_bps=[[10000,10000],[10000,10000],[10000,10000]]
 _secret_last_bps=[[0,0],[0,0],[0,0]]
 _bongun_x_prev=[False,False,False]
 _bongun_xx_buf=[False,False,False]
 _kafra_branch_patch=[None,None,None]
 _kafra_branch_seq=[0,0,0]
 _kafra_branch_armed=[False,False,False]
 _kafra_air_ticks=[0,0,0]
 _KAFRA_BRANCH_PAT=struct.pack('<6i',248,0,91,1,109,-148)
 # Real, self-cleaning damaging Kafra sub-actor records written into Player Kafra's cloned FOB
 # tail (512B CRT slack) so Dry Branch & Shadow Branch summon real Kafra Clones & Giant Blades
 # on every stage (no little carts, zero ghost-actor leaks or crashes):
 _KAFRA_BRANCH_SUMMONS=(
  (86,10,0),    # 0: Front Attacking Kafra Clone (immediate slash mot 86 -> autonomous mot 83 -> vanish)
  (76,70,0),    # 1: Giant Falling Blade I (Reign of Blades)
  (86,-20,0),   # 2: Close-Flank Attacking Kafra Clone
  (77,75,0),    # 3: Giant Falling Blade II (Reign of Blades)
  (86,-130,0),  # 4: Rear Attacking Kafra Clone (for Shadow Branch after phasing past enemies)
 )
 _arena_pre_go_pos={}
 _arena_pre_go_hp={}
 _DOPPEL_ST8_PAT=struct.pack('<8i',127,15,6,0,1,-1,-1,-1)
 _DOPPEL_ST8_PATCH=struct.pack('<8i',127,15,-1,-1,-1,-1,-1,-1)
 # Exact boss-death FOB system calls in DOPPELGANGER.FOB & KAFRA.FOB:
 #   437930(0x0a) = stop BGM, 437930(0x0b) = kill all enemies on screen,
 #   437520(0x03) = 600-tick boss slow-mo, 437520(0x06) = set boss-defeated flag (0xb07a74).
 # Changing the case ID (short at +4) to 99 hits the no-op default branch cleanly in player slots only.
 _SECRET_BOSS_DEATH_TAIL=struct.pack('<14H',1,0,0,0,1,3,1,0,0,0,1,11,0,1)+struct.pack('<2H',0,2)
 _SECRET_BOSS_DEATH_CALLS=(
  (struct.pack('<4H',1,0,3,0)+_SECRET_BOSS_DEATH_TAIL+struct.pack('<3H',0,0x10,0)),
  (struct.pack('<4H',1,0,6,0)+_SECRET_BOSS_DEATH_TAIL+struct.pack('<3H',0,0x10,0)),
  (struct.pack('<4H',1,0,10,0)+_SECRET_BOSS_DEATH_TAIL+struct.pack('<3H',0,0x10,2)),
  (struct.pack('<4H',1,0,11,0)+_SECRET_BOSS_DEATH_TAIL+struct.pack('<3H',0,0x10,2)),
 )
 _SECRET_ACT_SKILL={
  14:{63:8,64:8,56:9,70:10,72:11,94:3,97:4},
  15:{68:8,96:9,70:10,75:11,57:11,90:3,93:4},
  16:{81:8,68:10,7:10,71:11,72:3,8:3,9:3,70:4},
  17:{81:8,83:9,70:10,71:11},
 }
 # Playable enemy characters (Bongun=16/cid=33, Munak=17/cid=36) have empty enemy
 # command tables in their FOBs. Inject native command entries directly into
 # cdata+0x6e98 (using the cloned FOB's 512-byte CRT tail + CRT-allocated 0x18
 # entries freed automatically by FUN_00444b40 on teardown). Ordered low->high
 # priority because prepending to cmd_head puts the last entry at the front.
 # Tuple: (cmd_id, input_id, mot, required_skill_ids, stat_reqs, sp_cost, is_air)
 # stat_reqs: tuple of (stat_id, min_val) where 0=STR, 1=AGI, 2=VIT, 3=INT, 4=DEX, 5=LUK
 _ENEMY_PLAYABLE_CMDS={
  16:(
   (10,0,81,(8,),(),12,False),              # Talisman Strike (236+Z, 12 SP)
   (20,3,68,(),(),0,False),                 # Flying Dropkick (22+Z, 0 SP free dive!)
   (21,3,68,(),(),0,True),                  # Aerial Dropkick (air 22+Z, 0 SP)
   (30,4,71,(11,),(),18,False),             # Earthquake Leap (22+X, 18 SP)
   (40,32,72,(),(),0,False),                # Backflip Vault (623+Z, 0 SP evasive kick!)
   (41,32,72,(),(),0,True),                 # Aerial Backflip Vault (air 623+Z, 0 SP)
   (50,33,70,(4,),(),26,False),             # Payon Seal Rush (623+X, 26 SP)
  ),
  17:(
   (10,0,81,(8,),(),20,False),              # Spinning Barrage (236+Z)
   (20,1,83,(9,),(),35,False),              # Spirit Tempest (236+X)
   (30,3,70,(10,),(),12,False),             # Charm Dash (22+Z)
   (40,4,71,(11,),(),20,False),             # Leaping Pounce (22+X)
   (41,4,71,(11,),((1,10),),20,True),       # Aerial Pounce (air 22+X, AGI 10)
  ),
 }
 # Exact set_command_check_data records inside DOPPELGANGER.FOB / KAFRA.FOB.
 # Each tuple: (raw_bytes, required_skill_ids, required_stat_thresholds, sp_cost).
 # When a player slot hasn't learned a move, overwriting flags (int at +12) -> 0
 # BEFORE 0x43bea0 disables the command natively: 0 SP spent, 0 animation flash,
 # clean normal-attack fallback, while Boss Doppelganger & Boss Kafra stay untouched.
 # Balanced SP costs are injected natively (Kafra's cond type 3 @ +40; Doppelganger's
 # action op 1 in cmd_entry[5]) so SP checks & deductions work identically to standard classes.
 _SECRET_FOB_CMDS={
  14:(
   (struct.pack('<13i',1,1,1,3,0,1,7,3,-1,-1,0,63,-1),(8,),(),25),              # Dark Bash (236+X)
   (struct.pack('<13i',150,0,0,3,-1,-1,-1,-1,-1,-1,0,64,-1),(8,),((0,10),),12), # Second Bash (26+Z, STR>=10)
   (struct.pack('<13i',3,1,0,3,0,1,7,3,-1,-1,0,56,-1),(9,),(),35),              # Dark Magnum (236+Z)
   (struct.pack('<13i',4,1,3,3,0,1,7,3,-1,-1,0,72,-1),(11,),(),28),             # Dark Endure (22+Z)
   (struct.pack('<13i',5,1,4,3,0,1,7,3,-1,-1,0,70,-1),(10,),(),30),             # Clown Provoke (22+X)
   (struct.pack('<17i',140,1,22,3,0,1,-1,-1,-1,0,75,1,1,-1,0,82,-1),(),((0,20),(4,10)),18), # Auto Counter (Z+X)
   (struct.pack('<13i',125,1,4,4,0,1,7,3,-1,-1,0,65,-1),(),((1,20),),15),       # Ground Thrust (air 22+X)
   (struct.pack('<13i',130,1,33,3,0,1,7,3,-1,-1,0,94,-1),(3,),(),35),           # Rushing Attack (623+X)
   (struct.pack('<13i',160,1,29,3,0,1,7,3,-1,-1,0,97,-1),(4,),(),55),           # Mad Clowns (426+Z)
  ),
  15:(
   (struct.pack('<15i',10,1,0,3,0,1,7,3,-1,3,10,-1,0,68,-1),(8,),(),25),        # Cleaver Break (236+Z)
   (struct.pack('<15i',80,1,1,3,0,1,7,3,-1,3,0,-1,0,96,-1),(9,),(),30),         # Energy Bomb (236+X)
   (struct.pack('<15i',30,1,3,3,0,1,7,3,-1,3,5,-1,0,70,-1),(10,),(),25),        # Cart Slow (22+Z)
   (struct.pack('<15i',40,1,4,3,0,1,7,3,-1,3,5,-1,0,75,-1),(11,),(),35),        # Reign of Blades (22+X)
   (struct.pack('<15i',20,1,5,3,0,1,7,3,-1,3,5,-1,0,57,-1),(10,11),(),40),      # 22+Z+X combo
   (struct.pack('<15i',50,1,22,3,0,1,7,3,-1,3,2,-1,0,81,-1),(),((3,20),(4,10)),20), # Kafra CORP. (Z+X)
   (struct.pack('<15i',60,1,32,3,0,1,7,3,-1,3,0,-1,0,90,-1),(3,),(),35),        # Dry Branch (623+Z)
   (struct.pack('<15i',70,1,33,3,0,1,7,3,-1,3,0,-1,0,93,-1),(4,),(),55),        # Shadow Dry Branch (623+X)
  ),
 }

 def _reset_arena_pre_go_guard():
  _arena_pre_go_pos.clear()
  _arena_pre_go_hp.clear()

 def _tick_arena_pre_go_guard():
  """Freeze Arena enemies and shield players until GO! unlocks movement (timer 0xadfef8 > 0)."""
  if call(0x433fb0)!=1:return
  if read(0xadfef8)[0]!=0:
   if _arena_pre_go_pos or _arena_pre_go_hp:
    _arena_pre_go_pos.clear();_arena_pre_go_hp.clear()
   return
  ps=[p for p in read(0xadff5c,3) if p]
  pset=set(ps)
  for p in ps:
   st=read(p+0x814)[0]
   if not st:continue
   if p not in _arena_pre_go_hp:
    _arena_pre_go_hp[p]=read(st+0x18)[0]
   elif read(st+0x18)[0]!=_arena_pre_go_hp[p]:
    put(st+0x18,_arena_pre_go_hp[p])
  ep=read(0x22e84ec+0x974)[0]
  seen=set()
  while ep and ep not in seen:
   seen.add(ep)
   if ep not in pset and read(ep+0x814)[0]:
    if ep not in _arena_pre_go_pos:
     _arena_pre_go_pos[ep]=(read(ep+0x98)[0],read(ep+0x9c)[0])
    if u.mem_read(ep+0x60,1)[0]!=0:
     u.mem_write(ep+0x60,bytes([0,0]));put(ep+0x6c,0)
    put(ep+0x98,_arena_pre_go_pos[ep][0]);put(ep+0xa0,0)
   ep=read(ep+4)[0]

 def _tavern_ui_jobs():
  out=[None,None,None]
  j0=globals().get('job')
  if j0 not in ex3ui.data.JOBS:
   _slj=globals().get('_selected_leader_job')
   j0=_slj[0] if isinstance(_slj,list) and _slj else _slj
  if j0 in ex3ui.data.JOBS:out[0]=j0
  gjs=globals().get('guest_jobs') or ()
  for i,gj in enumerate(gjs[:2]):
   if gj in ex3ui.data.JOBS:out[i+1]=gj
  return out

 _tavern_preview_x={}
 def _clamp_tavern_secret_poses():
  ujs=_tavern_ui_jobs()
  if not any(j in ex3ui.data.SECRET_JOBS for j in ujs):
   if _tavern_preview_x:_tavern_preview_x.clear()
   return
  in_preview=(read(0x4a5974)[0]==2)
  if not in_preview and _tavern_preview_x:
   _tavern_preview_x.clear()
  _TAVERN_OK_ACTS={0,10,230,231,232,234,235}
  def _pin_actor(a,cid):
   put(a+0x34,cid)
   cur_act=u.mem_read(a+0x60,1)[0]
   if in_preview:
    if cur_act!=0:
     u.mem_write(a+0x60,bytes([0,0]));put(a+0x6c,0)
    put(a+0xa0,0);put(a+0xa4,0)
    if a not in _tavern_preview_x:
     _tavern_preview_x[a]=read(a+0x98)[0]
    else:
     put(a+0x98,_tavern_preview_x[a])
   elif cur_act not in _TAVERN_OK_ACTS:
    u.mem_write(a+0x60,bytes([0,0]));put(a+0x6c,0)
    put(a+0xa0,0);put(a+0xa4,0)
  ps=read(0xadff5c,3)
  for s in range(3):
   j=ujs[s]
   p=ps[s]
   if j not in ex3ui.data.SECRET_JOBS or not p:continue
   _pin_actor(p,ex3ui.data.chara_id(j))
  slot_map={0x22ebda0+s*0x734c:ex3ui.data.chara_id(j) for s,j in enumerate(ujs) if j in ex3ui.data.SECRET_JOBS}
  ep=read(0x22e84ec+0x974)[0]
  seen=set()
  while ep and ep not in seen:
   seen.add(ep)
   cid=slot_map.get(read(ep+0x808)[0])
   if cid is not None:
    _pin_actor(ep,cid)
   ep=read(ep+4)[0]

 def _sync_tavern_secret_sprites():
  ujs=_tavern_ui_jobs()
  if not any(j in ex3ui.data.SECRET_JOBS for j in ujs):return
  ps=read(0xadff5c,3)
  need_reload=False
  for s in range(3):
   j=ujs[s]
   if j not in ex3ui.data.SECRET_JOBS:continue
   base=0x22ebda0+s*0x734c
   if not ps[s] and not read(base+0x1c)[0]:continue
   cid=ex3ui.data.chara_id(j)
   if read(base+4)[0]!=cid:
    put(0xbd3fb0+4*s,cid)
    need_reload=True
  if need_reload:
   try:call(0x4090f0,0)
   except Exception:pass
  _clamp_tavern_secret_poses()

 def _apply_secret_chara_slots(ui_jobs):
  """Map secret playable jobs (14=Doppelganger->68, 15=Kafra->117, 16=Bongun->33, 17=Munak->36) into player slots 0..2 only."""
  for s in range(3):
   j=ui_jobs[s] if s<len(ui_jobs) else None
   _active_ui_jobs[s]=j
   if j in ex3ui.data.SECRET_JOBS:
    put(0xbd3fb0+4*s,ex3ui.data.chara_id(j))

 def _patch_secret_player_slots():
  """Apply player-only runtime bug fixes and FOB command gating to player slots 0..2 without touching enemy/boss slots 10..49."""
  _secret_run_ticks[:]=[0,0,0]
  _secret_regen_ticks[:]=[0,0,0]
  _secret_dead_notified[:]=[False,False,False]
  _secret_base_bps[:]=[[10000,10000],[10000,10000],[10000,10000]]
  _secret_last_bps[:]=[[0,0],[0,0],[0,0]]
  _bongun_x_prev[:]=[False,False,False]
  _bongun_xx_buf[:]=[False,False,False]
  _kafra_branch_armed[:]=[False,False,False]
  _kafra_air_ticks[:]=[0,0,0]
  ps=read(0xadff5c,3)
  for s in range(3):
   j=_active_ui_jobs[s]
   if j not in ex3ui.data.SECRET_JOBS:
    _kafra_branch_patch[s]=None
    continue
   if j!=15:_kafra_branch_patch[s]=None
   cdata=0x22ebda0+s*0x734c
   cid=read(cdata+4)[0]
   p=ps[s]
   fob_h=read(cdata+0x6e94)[0]
   if 0<=fob_h<64 and ((j==14 and cid==68) or (j==15 and cid==117) or (j==16 and cid==33) or (j==17 and cid==36)):
    already_cloned=(bytes(u.mem_read(0x00aadce0+fob_h*0x120,8))==b'__p_fob_')
    prog_ptr,prog_sz,fn_cnt,fn_tbl,var_cnt,var_tbl,orig_pinned=read(0x00aadde4+fob_h*0x120,7)
    if prog_ptr and not already_cloned:
     try:
      scan_len=min(prog_sz,0x20000) if prog_sz else 0x12000
      blob=bytes(u.mem_read(prog_ptr,scan_len))
      # Clone this player slot's FOB into a genuine CRT-allocated FOB slot (fn_47c23c) so Boss
      # Doppelganger, Boss Kafra, NPC Kafra, and co-op slots keep unmodified FOBs AND EX3's
      # native teardown (fn_428100 / fn_429e30 -> fn_47c20d free) frees the clone cleanly on
      # Return to Tavern / Stage Select / Stage Clear with zero crashes or double-frees.
      new_h=None
      for cand_h in range(63,-1,-1):
       if read(0x00aadde4+cand_h*0x120)[0]==0:
        new_h=cand_h;break
      if new_h is not None and prog_sz:
       new_prog=call(0x47c23c,prog_sz+512)
       new_fn=call(0x47c23c,fn_cnt*36) if (fn_cnt and fn_tbl) else 0
       new_vtbl=call(0x47c23c,var_cnt*8) if (var_cnt and var_tbl) else 0
       if new_prog and (not fn_cnt or new_fn) and (not var_cnt or new_vtbl):
        u.mem_write(new_prog,bytes(u.mem_read(prog_ptr,prog_sz))+bytes(512))
        if new_fn:
         u.mem_write(new_fn,bytes(u.mem_read(fn_tbl,fn_cnt*36)))
        if new_vtbl:
         for vi in range(var_cnt):
          vcnt,vptr=read(var_tbl+vi*8,2)
          nvptr=0
          if vcnt and vptr:
           nvptr=call(0x47c23c,vcnt*4)
           if nvptr:u.mem_write(nvptr,bytes(u.mem_read(vptr,vcnt*4)))
          put(new_vtbl+vi*8,vcnt,nvptr)
        slot_base=0x00aadce0+new_h*0x120
        name_buf=bytearray(0x104)
        tag=f"__p_fob_{s}__\0".encode('ascii')
        name_buf[:len(tag)]=tag
        u.mem_write(slot_base,bytes(name_buf))
        put(slot_base+0x104,new_prog,prog_sz,fn_cnt,new_fn,var_cnt,new_vtbl,orig_pinned)
        put(cdata+0x6e94,new_h)
        prog_ptr=new_prog
       else:
        if new_prog:call(0x47c20d,new_prog)
        if new_fn:call(0x47c20d,new_fn)
        if new_vtbl:call(0x47c20d,new_vtbl)
      if j==14:
       # Fix Doppelganger Stage 8 glitch: neutralize L0[2000] SetEnemyParam(1) (40000 HP, gd=0, boss armor)
       # ONLY in this player slot's own FOB buffer. Boss Doppelganger (slot 10+) is untouched.
       off=blob.find(_DOPPEL_ST8_PAT)
       if off!=-1:
        u.mem_write(prog_ptr+off,_DOPPEL_ST8_PATCH)
        print(f"secret-fix: patched player slot {s+1} Doppelganger Stage 8 FOB @ +{hex(off)}")
      # Neutralize boss-defeat FOB calls (slow-motion, enemy wipe, BGM stop, boss-defeated flag)
      # ONLY in this player slot's FOB so secret characters die like normal playable characters.
      bd_n=0
      for bd_pat in _SECRET_BOSS_DEATH_CALLS:
       bd_off=blob.find(bd_pat)
       if bd_off!=-1:
        u.mem_write(prog_ptr+bd_off+4,struct.pack('<H',99))
        bd_n+=1
      if bd_n:
       print(f"secret-fix: neutralized {bd_n} boss-death FOB calls for slot {s+1} (job {j})")
      if j==15:
       # Make Kafra's Dry Branch (623+Z) & Shadow Branch (623+X) work on EVERY stage:
       # L[1150] spawns two identical mot 91 branches (which only do something in Stage 8).
       # Write 5 genuine, high-damage opcode-248 summon records into Player Kafra's cloned FOB
       # 512-byte CRT tail (prog_ptr + prog_sz, offset < 0x10000) so:
       #   - Dry Branch (mot 90) throws the Dead Branch (r1) + cycles Kafra Clones & Giant Blades (r2).
       #   - Shadow Branch (mot 93) summons TWO attacking Kafra Clones flanking rear & front (r1 + r2).
       # Boss Kafra keeps her original unmodified FOB.
       br_off=blob.find(_KAFRA_BRANCH_PAT)
       if br_off!=-1 and prog_sz and prog_sz+len(_KAFRA_BRANCH_SUMMONS)*60<0x10000:
        rpat=struct.pack('<3H',1,1,br_off)
        r1=blob.find(rpat)
        r2=blob.find(rpat,r1+2) if r1!=-1 else -1
        if r1!=-1 and r2!=-1:
         summon_offs=[]
         for si,(smot,sdx,sdy) in enumerate(_KAFRA_BRANCH_SUMMONS):
          soff=prog_sz+si*60
          rec_bytes=struct.pack('<15i',248,0,smot,1,sdx,sdy,1,2,1,1,0x20000,65543,14,100,-1)
          u.mem_write(prog_ptr+soff,rec_bytes)
          summon_offs.append(soff)
         u.mem_write(prog_ptr+r2+4,struct.pack('<H',summon_offs[0]))
         _kafra_branch_patch[s]=(prog_ptr+r1+4,prog_ptr+r2+4,br_off,summon_offs)
         print(f"secret-fix: wired Kafra Dry Branch summons ({len(summon_offs)} damaging modes) for slot {s+1}")
      # Gate unlearned skills & stat moves natively inside this player slot's FOB command table,
      # then rebuild cdata+0x6e98 via fn_444b40 + fn_4449d0 (since 0x43be20 already parsed the
      # unpatched FOB earlier!). Zero SP drain, zero startup flash, clean normal-attack fallback.
      ridx=call(0x456790,s)
      rec=call(0x4562e0,ridx if ridx<30 else s)
      if rec:
       bstats=read(rec+0x20,6)
       bonus=read(rec+0x3c,6)
       eff=[bstats[k]+bonus[k] for k in range(6)]
       locked_n=0
       sp_wired=[]
       for pat,req_sids,req_stats,sp_cost in _SECRET_FOB_CMDS.get(j,()):
        need_lock=(any(read(rec+0x54+4*sid)[0]<=0 for sid in req_sids) or
                   any(eff[si]<th for si,th in req_stats))
        off=blob.find(pat)
        if off!=-1:
         if need_lock:
          u.mem_write(prog_ptr+off+4,b'\x00\x00\x00\x00')   # unlink from cmd_head
          u.mem_write(prog_ptr+off+12,b'\x00\x00\x00\x00')  # zero state mask (blocks follow-ups too)
          locked_n+=1
         elif j==15 and sp_cost>0:
          # Patch Kafra's native condition-3 SP requirement/deduction directly in her cloned FOB.
          u.mem_write(prog_ptr+off+40,struct.pack('<i',sp_cost))
         elif j==14 and sp_cost>0:
          cmd_id=struct.unpack_from('<i',pat,0)[0]
          mot=struct.unpack_from('<i',pat,len(pat)-8)[0]
          sp_wired.append((cmd_id,mot,sp_cost))
       call(0x444b40,cdata+0x6e98)
       call(0x4449d0,cdata)
       if j==14 and sp_wired and prog_sz:
        # Wire native FUN_0041bae0 case 1 ([1, sp_cost, 0, mot, -1]) into Doppelganger's
        # command action list using the 512-byte CRT tail of his cloned FOB buffer.
        sp_base=prog_ptr+prog_sz
        for wi,(cmd_id,mot,sp_cost) in enumerate(sp_wired):
         if wi>=24 or not (0<=cmd_id<300):continue
         ent=read(cdata+0x6e98+(cmd_id+1)*4)[0]
         if ent:
          act_ptr=sp_base+wi*20
          u.mem_write(act_ptr,struct.pack('<5i',1,sp_cost,0,mot,-1))
          put(ent+20,act_ptr)
       if j in _ENEMY_PLAYABLE_CMDS and prog_sz:
        # Inject unlocked native command entries into cdata+0x6e98 for playable enemy characters.
        # Ground mask [3,0,1,7,3,-1], air mask [4,0,1,7,3,-1], conds & action arrays live in the
        # cloned FOB's 512-byte CRT tail; each 0x18 entry is CRT-allocated and freed by FUN_00444b40.
        tail=prog_ptr+prog_sz
        mask_gnd=tail
        mask_air=tail+24
        cond_free=tail+48
        u.mem_write(mask_gnd,struct.pack('<6i',3,0,1,7,3,-1))
        u.mem_write(mask_air,struct.pack('<6i',4,0,1,7,3,-1))
        u.mem_write(cond_free,struct.pack('<i',-1))
        cond_cursor=tail+320
        inj_n=0
        for ci,(cmd_id,inp_id,mot,req_sids,stat_reqs,sp_cost,is_air) in enumerate(_ENEMY_PLAYABLE_CMDS[j]):
         if req_sids and any(read(rec+0x54+4*sid)[0]<=0 for sid in req_sids):
          locked_n+=1
          continue
         inp_tbl=read(0xadd9b8+inp_id*4)[0]
         if not inp_tbl:continue
         ent=call(0x47c23c,0x18)
         if not ent:continue
         act_ptr=tail+56+ci*20
         if sp_cost>0:
          u.mem_write(act_ptr,struct.pack('<5i',1,sp_cost,0,mot,-1))
         else:
          u.mem_write(act_ptr,struct.pack('<3i',0,mot,-1))
         if stat_reqs:
          c_ints=[4]
          for st_id,st_min in stat_reqs:
           c_ints.extend((0,st_id,st_min))
          c_ints.extend((-1,-1))
          c_bytes=struct.pack(f'<{len(c_ints)}i',*c_ints)
          c_ptr=cond_cursor
          u.mem_write(c_ptr,c_bytes)
          cond_cursor+=len(c_bytes)
         else:
          c_ptr=cond_free
         m_ptr=mask_air if is_air else mask_gnd
         old_head=read(cdata+0x6e98)[0]
         u.mem_write(ent,struct.pack('<6I',old_head,inp_id,inp_tbl,m_ptr,c_ptr,act_ptr))
         put(cdata+0x6e98,ent)
         put(cdata+0x6e98+(cmd_id+1)*4,ent)
         inj_n+=1
        if inj_n:
         print(f"secret-fix: injected {inj_n} native commands for slot {s+1} (job {j})")
       if locked_n:
        print(f"secret-fix: gated {locked_n} unlearned FOB commands for slot {s+1} (job {j})")
     except Exception as err:
      print(f"secret-fix: slot {s+1} FOB patch skipped",err)
   if j==14 and cid==68 and p:
    # Fix Doppelganger player-only DAT bugs (Boss Doppelganger in slot 10+ has its own DAT copy and stays untouched):
    # 1. Crouching hurtbox (mot 12 f0..f2, mot 13 f0..f1, mot 14 f0..f1) was standing-height (-145/-115) so high
    #    attacks like the Prontera Knight charge (bottom -82) ran over crouched Doppelganger. Match Swordman (-70).
    # 2. Stand/Crouch Guard (mot 44 & 45) only looped startup frames (spr 11 / 22) without raising the sword.
    #    Use Doppelganger's real guard sprites (12->13 stand, 23->25 crouch, held with dur=-1).
    try:
     dat=read(p+0x80c)[0]
     btbl=read(dat+12)[0] if dat else 0
     if btbl:
      crouch_box=struct.pack('<4h',-40,-70,38,0)
      for mot,fmax in ((12,3),(13,2),(14,2)):
       for fi in range(fmax):
        fp=call(0x448500,p,mot,fi)
        if fp and read(fp+0xfc)[0]:
         for hi in range(3):
          bi=signed32(read(fp+0x100+hi*4)[0])
          if bi>=0:u.mem_write(btbl+bi*8,crouch_box)
     fp44_0=call(0x448500,p,44,0);fp44_1=call(0x448500,p,44,1)
     if fp44_0 and fp44_1 and struct.unpack('<h',u.mem_read(fp44_1,2))[0]==11:
      u.mem_write(fp44_0,struct.pack('<h',12))
      u.mem_write(fp44_1,struct.pack('<h',13))
      u.mem_write(fp44_1+6,struct.pack('<h',-1))
     fp45_0=call(0x448500,p,45,0);fp45_1=call(0x448500,p,45,1)
     if fp45_0 and fp45_1 and struct.unpack('<h',u.mem_read(fp45_1,2))[0]==22:
      u.mem_write(fp45_0,struct.pack('<h',23))
      u.mem_write(fp45_1,struct.pack('<h',25))
      u.mem_write(fp45_1+6,struct.pack('<h',-1))
     # 3. Player death & 3-lives respawn (mot 26 & mot 31): Boss Doppelganger's f45 ends with op 6 arg 0
     #    (delete actor -> Bus Error crash & no respawn!) after a 30-frame boss death explosion.
     #    Match Swordman: f06 branches on HP<=0 with op 7 (death blink) -> f44 (lying spr=79, dur=120)
     #    -> f45 end=(6, 255, 0) which calls FUN_004468a0 for full 3-lives respawn / Game Over.
     for dmot in (26,31):
      df6=call(0x448500,p,dmot,6);df44=call(0x448500,p,dmot,44);df45=call(0x448500,p,dmot,45)
      if df6 and df44 and df45:
       u.mem_write(df6+0xb,bytes([7,44,0]))
       u.mem_write(df44,struct.pack('<h',79));u.mem_write(df44+6,struct.pack('<h',120));u.mem_write(df44+0xb,bytes([1,0,0]))
       u.mem_write(df45,struct.pack('<h',79));u.mem_write(df45+6,struct.pack('<h',1));u.mem_write(df45+0xb,bytes([6,255,0]))
     # Populate Doppelganger's missing system/stage motions (player slot only; Boss Doppelganger untouched):
     # - mot 221: Game Over / eliminated lying pose (called by FUN_00446860) -> unused mot 26 f43 (spr=79)
     # - mot 233: ceiling/pit drop-in (Stage 2 Area 8 before Phreeoni waits for all players to reach mot 230!)
     #            -> copy mot 240 (Swordman-identical 7-frame pure fall) with f06 end=(0,230,0)
     # - mot 220/227: cutscene stand-in / idle -> copy mot 235 / 230
     mtbl=read(dat+4)[0] if dat else 0
     if mtbl:
      if read(mtbl+221*12)[0]==0:
       df43=call(0x448500,p,26,43)
       foff26=read(mtbl+26*12+8)[0]
       if df43:
        u.mem_write(df43,struct.pack('<h',79));u.mem_write(df43+6,struct.pack('<h',-1));u.mem_write(df43+0xb,bytes([2,0,0]))
        put(mtbl+221*12,1,0,foff26+43)
      df240_6=call(0x448500,p,240,6)
      if df240_6 and tuple(u.mem_read(df240_6+0xb,2))==(0,0):
       u.mem_write(df240_6+0xb,bytes([0,230]))
      for dst_m,src_m in ((233,240),(220,235),(227,230)):
       if read(mtbl+dst_m*12)[0]==0 and read(mtbl+src_m*12)[0]>0:
        u.mem_write(mtbl+dst_m*12,bytes(u.mem_read(mtbl+src_m*12,12)))
     # Match Player Doppelganger's Dark Magnum (mot 56, atbl[16..18]: 120/120/350) to Swordman's
     # Magnum Break (400/400/1000) and enable f06's hit-list reset (+0x38=1) so all 3 hits
     # (f05 + f06 + f14) connect just like Swordman. Boss Doppelganger keeps its unmodified DAT.
     atbl_d=read(dat+0x10)[0] if dat else 0
     if atbl_d:
      for ai_d,pw_d in ((16,400),(17,400),(18,1000)):
       ap_d=atbl_d+ai_d*0x78
       put(ap_d+0x10,pw_d); put(ap_d+0x18,pw_d)
     fp56_6=call(0x448500,p,56,6)
     if fp56_6:put(fp56_6+0x38,1)
    except Exception as err:
     print("secret-fix: Doppelganger DAT patch skipped",err)
   if j==15 and cid==117 and p:
    # Fix Kafra 623+B (Shadow Dry Branch, mot 93) crash: frame 20 ends with op 6 (delete actor!),
    # which frees the player actor slot and crashes/softlocks. Patch ONLY this player slot's DAT
    # frame 20 end=(6,0) -> (0,0) (return cleanly to idle). Boss Kafra (slot 10+) is untouched.
    try:
     fp20=call(0x448500,p,93,20)
     if fp20 and tuple(u.mem_read(fp20+0xb,2))==(6,0):
      u.mem_write(fp20+0xb,bytes([0,0]))
      print(f"secret-fix: patched player slot {s+1} Kafra mot 93 f20 @ {hex(fp20)}")
     # Fix Kafra player death & 3-lives respawn (mot 26): Boss Kafra's f07 jumps to f18->f19->mot 110
     # (infinite loop on ground, never calling FUN_004468a0!). Patch f07->f23 (spr=61, dur=120)->f24 end=(6,255,0).
     kf7=call(0x448500,p,26,7);kf23=call(0x448500,p,26,23);kf24=call(0x448500,p,26,24)
     if kf7 and kf23 and kf24:
      u.mem_write(kf7+0xb,bytes([7,23,0]))
      u.mem_write(kf23,struct.pack('<h',61));u.mem_write(kf23+6,struct.pack('<h',120));u.mem_write(kf23+0xb,bytes([1,0,0]))
      u.mem_write(kf24,struct.pack('<h',61));u.mem_write(kf24+6,struct.pack('<h',1));u.mem_write(kf24+0xb,bytes([6,255,0]))
     # Populate Kafra's missing system/stage motions (player slot only; Boss Kafra untouched):
     # - mot 50: respawn drop-in (FUN_00446820) -> copy mot 39 (8-frame vertical fall/land ending in mot 0)
     # - mot 233: Stage 2 Area 8 ceiling drop-in -> patch f05 end=(0,0) to (0,230) so Stage 2 Area 8
     #            doesn't softlock waiting for all players to reach mot 230 before Phreeoni!
     # - mot 52: stage clear victory pose (FUN_00447720) -> copy mot 230
     # - mot 27: spinning knockdown -> copy patched mot 26; mot 11/37/40 -> copy 10/36/39
     dat=read(p+0x80c)[0]
     mtbl=read(dat+4)[0] if dat else 0
     if mtbl:
      for dst_m,src_m in ((50,39),(52,230),(27,26),(11,10),(37,36),(40,39)):
       if read(mtbl+dst_m*12)[0]==0 and read(mtbl+src_m*12)[0]>0:
        u.mem_write(mtbl+dst_m*12,bytes(u.mem_read(mtbl+src_m*12,12)))
     kf233_5=call(0x448500,p,233,5)
     if kf233_5 and tuple(u.mem_read(kf233_5+0xb,2))==(0,0):
      u.mem_write(kf233_5+0xb,bytes([0,230]))
     dat=read(p+0x80c)[0]
     btbl,atbl_k=read(dat+12,2) if dat else (0,0)
     if btbl:
      for mot,fmax in ((12,3),(13,1)):
       for fi in range(fmax):
        fp=call(0x448500,p,mot,fi)
        if fp and read(fp+0xfc)[0]:
         for hi in range(3):
          bi=signed32(read(fp+0x100+hi*4)[0])
          if bi>=0:
           x1,y1,x2,y2=struct.unpack('<4h',u.mem_read(btbl+bi*8,8))
           if y1<-70:u.mem_write(btbl+bi*8,struct.pack('<4h',x1,-70,x2,y2))
     # Balance Player Kafra skill powers (Boss Kafra in slot 10+ keeps her unmodified DAT):
     # - Giant Cleaver / Cleaver Break (mot 68, atbl[23]): raise 400 -> 700 base power
     # - Energy Bomb (mot 96, atbl[31,32]): raise weak 50/hit aura explosion -> 220/hit
     # - Kafra Clone slash (mot 86, atbl[30]): raise 140 -> 380 so Shadow/Dry Branch clones hit hard
     # - Giant Falling Blades (mot 76..79, atbl[26..29]): raise 120 -> 400 & clear f04 op-5 wait
     if atbl_k:
      put(atbl_k+23*0x78+0x10,700); put(atbl_k+23*0x78+0x18,700)
      for ai_k in (31,32):
       put(atbl_k+ai_k*0x78+0x10,220); put(atbl_k+ai_k*0x78+0x18,220)
      put(atbl_k+30*0x78+0x10,380); put(atbl_k+30*0x78+0x18,380)
      for ai_k in (26,27,28,29):
       put(atbl_k+ai_k*0x78+0x10,400); put(atbl_k+ai_k*0x78+0x18,400)
     for bm_k in (76,77,78,79):
      bf4_k=call(0x448500,p,bm_k,4)
      if bf4_k:u.mem_write(bf4_k+0xb,bytes([1,0,0]))
     # Let summoned Kafra Clones (mot 86 -> mot 83) transition into mot 85 (vanish + self-delete)
     # after one brief idle cycle instead of looping mot 83 forever on screen.
     cf83_5=call(0x448500,p,83,5)
     if cf83_5 and tuple(u.mem_read(cf83_5+0xb,2))==(2,1):
      u.mem_write(cf83_5+0xb,bytes([0,85,0]))
     # Fix Kafra Air Guard (mot 46 f00..f03): mark airborne posture f34=4 (was standing 1)
     # so she cannot freeze-guard or walk in midair.
     for kfi46 in range(4):
      kf46=call(0x448500,p,46,kfi46)
      if kf46:put(kf46+0x34,4)
    except Exception as err:
     print("secret-fix: Kafra DAT patch skipped",err)
   if j==16 and cid==33 and p:
    # Fix Bongun player-only DAT issues (Stage 4 Payon Cave enemy Bonguns keep their own DAT untouched):
    # 1. Walk (mot 10): snappy Jiangshi hop matching Swordman/Thief speed (dur=4..5, f28=0xf, vx=850).
    # 2. Attack table (atbl, dat+0x10): clear popup-suppress flag & rebalance Bongun powers up to base-class
    #    tiers so Lv40 Bongun hits hard alongside Swordman/Thief/Kafra/Doppelganger.
    # 3. Ground-hugging hitboxes (y2=+4) on ALL Bongun attacks (mot 1, 2, 3, 4, 5/6, 68, 71, 72, 81) so
    #    small enemies (Plankton, Lunatic, Vadon, Desert Wolf Baby, Deviace, Orc Baby) never get whiffed over.
    # 4. Distinct normals (0 SP, unconditional cancels):
    #    - Standing Z (mot 1): crisp 3-hit Jiangshi Claws (f34=0x20201).
    #    - Neutral X (mot 2): Reverse Backstep Sweep (+0xc0=0, f34=0x20201 unconditional cancel!).
    #    - Forward X (4/6+X) & unconditional X>X (mot 3 = mot 2 f09..f24): Forward Heavy Palm Smash!
    #    - Crouching Z (mot 4 @ off6+2..+5) & Crouching X (mot 5/6 @ off70+19..+24): real low attacks!
    #    - Air Z (mot 7 = Flying Dropkick mot 68, 0 SP) & Air X (mot 8/9 = Backflip Vault mot 72, 0 SP),
    #      both usable freely on Jump 1 AND Double Jump!
    # 5. Higher, responsive Jumps (mot 35/36/37) & Double Jumps (mot 38/39) with enemy-AI auto-counter
    #    triggers (+0xc0, +0x10c, +0x110) cleared on mot 35/36 f03..f07.
    # 6. True 4-frame airborne Air Guard (mot 46 @ off65+0..+3, f28=0, f34=4) matching Swordman so
    #    Bongun can NEVER freeze-guard, walk in midair, or sky-climb with Guard+Jump+Up.
    # 7. 3-lives death & respawn (mot 26) & missing system/stage motions.
    try:
     dat=read(p+0x80c)[0]
     mtbl,ftbl,btbl,atbl=read(dat+4,4) if dat else (0,0,0,0)
     # 1. Fast, snappy Jiangshi walk (mot 10)
     for fi,dur,vx in ((0,4,640),(1,5,1024),(2,5,1024),(3,5,1024),(4,5,1024),(5,4,640)):
      fp=call(0x448500,p,10,fi)
      if fp:
       u.mem_write(fp+6,struct.pack('<h',dur))
       u.mem_write(fp+0x2c,struct.pack('<2h',vx,0))
       put(fp+0x28,0xf)
     # Tighten normal Z (mot 1), Neutral X (mot 2 f00..f08), Forward X / X>X (mot 2 f09..f24),
     # Dropkick (mot 68), and Backflip Vault (mot 72) windups & recovery.
     for m_id,f_durs in (
      (1,((0,3),(1,2),(2,3),(6,6),(7,4),(8,3),(9,3),(10,4))),
      (2,((0,3),(1,3),(2,3),(3,2),(4,5),(5,3),(6,3),(7,2),(8,1),
          (9,1),(10,2),(11,2),(12,3),(13,2),(14,2),(15,1),(16,6),(17,5),(18,3),(19,3),(20,3),(21,3),(22,4),(23,4))),
      (68,((0,2),(1,1))),
      (72,((0,2),(1,1),(5,4),(8,4),(9,5))),
     ):
      for fi,dur in f_durs:
       fp=call(0x448500,p,m_id,fi)
       if fp:u.mem_write(fp+6,struct.pack('<h',dur))
     # Clean up mot 1 (Z): clear enemy op-5 repeat on f05 & ev=7 on f04.
     fp1_4=call(0x448500,p,1,4); fp1_5=call(0x448500,p,1,5)
     if fp1_4:put(fp1_4+0xc0,0)
     if fp1_5:u.mem_write(fp1_5+0xb,bytes([1,0,0]))
     # Clean up mot 2 (Neutral X reverse backstep f00..f08 & Forward Heavy Palm f09..f24):
     # - f00 keeps the reverse backstep (vx=-2600, ax=220).
     # - f04 clears on-hit conditional event (+0xc0=0) so Neutral X finishes cleanly on f08 while
     #   f04..f06 have f34=0x20201 (unconditional cancel into X>X heavy palm or skills!).
     # - f09 clears proximity trigger so Forward X (mot 3) fires unconditionally!
     fp2_0=call(0x448500,p,2,0); fp2_4=call(0x448500,p,2,4); fp2_5=call(0x448500,p,2,5)
     fp2_9=call(0x448500,p,2,9); fp2_15=call(0x448500,p,2,15)
     if fp2_0:u.mem_write(fp2_0+0x2c,struct.pack('<4h',-2600,0,220,0))
     if fp2_4:put(fp2_4+0xc0,0)
     if fp2_5:u.mem_write(fp2_5+0xb,bytes([1,0,0]))
     if fp2_9:
      put(fp2_9+0xc0,0); put(fp2_9+0x10c,0); put(fp2_9+0x110,0xffffffff)
     if fp2_15:u.mem_write(fp2_15+0x2c,struct.pack('<4h',3200,0,0,0))
     # 2. Balance Bongun's 9 attack records (atbl, 120 bytes each) to match base-class damage tiers,
     #    with real player knockback/launch presets and zero enemy-only popup-suppress flags.
     if atbl:
      for aidx,p10,p18,r0,r1,r2,r3,kb3c,kb40,kb44 in (
       (0,240,240, 2,1, 8,0, 1,0,3), # Z hit 1 / Crouch Z (crisp hitstun)
       (1,260,260, 2,1, 8,0, 1,0,3), # Z hit 2
       (2,330,330, 7,2, 8,1, 1,0,3), # Z hit 3 finisher (knockdown!)
       (3,320,320, 2,1, 8,0, 1,0,3), # Neutral X Backstep Sweep (crisp hitstun, visible popup!)
       (4,500,500, 7,2, 8,1, 1,0,3), # Forward X / X>X / Crouch X Heavy Palm (knockdown launch!)
       (5,760,760,15,4,13,1, 2,4,3), # Talisman Strike 12 SP (hard-hitting launch!)
       (6,400,400, 7,2, 8,1, 1,0,3), # Flying Dropkick Air Z / 22+Z 0 SP (knockdown!)
       (7,1150,1150,15,4,13,1,2,4,3),# Earthquake Leap / Payon Seal Rush (heavy Boss-tier launch!)
       (8,440,440, 7,2, 8,1, 1,0,3), # Backflip Vault Air X / 623+Z 0 SP (knockback launch!)
      ):
       ap=atbl+aidx*0x78
       put(ap+0x00,r0,r1,r2,r3)
       put(ap+0x10,p10); put(ap+0x18,p18)
       put(ap+0x3c,kb3c); put(ap+0x40,kb40); put(ap+0x44,kb44)
       put(ap+0x50,0)
     # 3. Ground-hugging hitboxes (y2=+4) on ALL Bongun attacks so small enemies (Plankton -34,
     #    Lunatic -36, Vadon -52, Desert Wolf Baby -66, Deviace -76) are always hit cleanly!
     bi_z2=30; bi_x2=82
     if btbl:
      for hm,hfi,box_xy in (
       (1,3,(-8,-135,68,4)),
       (1,4,(-22,-110,74,4)),
       (1,5,(-22,-110,78,4)),
       (2,4,(-24,-115,96,4)),
       (2,16,(-30,-115,102,4)),
       (68,2,(-12,-165,130,4)),
       (71,3,(-54,-172,152,4)),
       (72,2,(-28,-135,96,4)),
      ):
       hfp=call(0x448500,p,hm,hfi)
       if hfp and read(hfp+0x120)[0]:
        hbi=signed32(read(hfp+0x124)[0])
        if hbi>=0:
         u.mem_write(btbl+hbi*8,struct.pack('<4h',*box_xy))
         if (hm,hfi)==(1,4):bi_z2=hbi
         elif (hm,hfi)==(2,16):bi_x2=hbi
      fp3_11=call(0x448500,p,3,11)
      bi3=signed32(read(fp3_11+0x124)[0]) if (fp3_11 and read(fp3_11+0x120)[0]) else 114
      if bi3>=0:u.mem_write(btbl+bi3*8,struct.pack('<4h',-44,-155,108,4))
     # 5. Higher, responsive jumps with authentic auto anti-air proximity counter preserved on mot 35/36!
     fp35=call(0x448500,p,35,1)
     if fp35:u.mem_write(fp35+0x2c,struct.pack('<4h',850,-3500,0,148))
     fp36=call(0x448500,p,36,1)
     if fp36:u.mem_write(fp36+0x2c,struct.pack('<4h',0,-3500,0,148))
     for jm in (35,36):
      fp_0=call(0x448500,p,jm,0)
      if fp_0:u.mem_write(fp_0+6,struct.pack('<h',2))
      fp_t=call(0x448500,p,jm,1)
      if fp_t:put(fp_t+0x28,0xf); put(fp_t+0x34,4,0,1)
      for afi in range(2,12):
       afp=call(0x448500,p,jm,afi)
       if afp:
        put(afp+0x28,0); put(afp+0x34,4); put(afp+0x3c,1)
        if 2<=afi<=11:u.mem_write(afp+0xd,bytes([12]))
      for lfi,ldur in ((12,3),(13,3)):
       lfp=call(0x448500,p,jm,lfi)
       if lfp:
        u.mem_write(lfp+6,struct.pack('<h',ldur))
        if lfi==13:put(lfp+0x3c,1)
     fp37=call(0x448500,p,37,0)
     if fp37:
      u.mem_write(fp37+0x2c,struct.pack('<4h',-750,-3500,0,148))
      put(fp37+0x28,0xf); put(fp37+0x34,4,0,1)
     for afi in range(1,6):
      afp=call(0x448500,p,37,afi)
      if afp:put(afp+0x28,0); put(afp+0x34,4); put(afp+0x3c,1)
     # Enable unconditional Chain & Special cancel windows (0x20201) on Z (mot 1), Neutral X (mot 2),
     # and Forward X / X>X (mot 2 f16..f18) so combos and cancels flow freely on hit OR whiff!
     for fi in (3,4,5,6):
      fp1=call(0x448500,p,1,fi)
      if fp1:put(fp1+0x34,0x20201)
     for fi in (4,5,6,16,17,18):
      fp2=call(0x448500,p,2,fi)
      if fp2:put(fp2+0x34,0x20201)
     # Fix Bongun Flying Dropkick / Air Z (mot 68): crisp diving dropkick usable freely in midair
     # (Jump 1 & Double Jump) or on ground (22+Z). Set landing frame end[2]=6 on f00/f01 (matching
     # Swordman mot 7) so touching the ground during startup lands cleanly on f06 instead of looping
     # f00->f00 forever, and give f02 a slight upward hop (vy=-550) so ground 22+Z leaps cleanly!
     for fi in (0,1):
      fp68=call(0x448500,p,68,fi)
      if fp68:
       put(fp68+0x28,0); put(fp68+0x34,4)
       u.mem_write(fp68+0xb,bytes([1,0,6]))
     fp68_2=call(0x448500,p,68,2)
     if fp68_2:u.mem_write(fp68_2+0x2c,struct.pack('<4h',780,-550,0,150))
     for fi in (2,3,4):
      fp68=call(0x448500,p,68,fi)
      if fp68:put(fp68+0x34,0x20204)
     fp68_5=call(0x448500,p,68,5)
     if fp68_5:put(fp68_5+0x34,4)
     for fi,dur in ((8,3),(11,4),(12,4),(13,3)):
      fp68=call(0x448500,p,68,fi)
      if fp68:u.mem_write(fp68+6,struct.pack('<h',dur))
     # Fix Bongun Backflip Vault / Air X (mot 72): set landing frame end[2]=5 on f00/f01 (matching
     # Swordman mot 8) so pressing Air X right before touching the ground lands cleanly on f05 -> mot 0
     # instead of looping f00->f00 forever!
     for fi in (0,1):
      fp72=call(0x448500,p,72,fi)
      if fp72:
       put(fp72+0x28,0); put(fp72+0x34,4)
       u.mem_write(fp72+0xb,bytes([1,0,5]))
     fp72_2=call(0x448500,p,72,2)
     if fp72_2:u.mem_write(fp72_2+0x2c,struct.pack('<4h',-950,-1150,0,135))
     for fi in (2,3,4):
      fp72=call(0x448500,p,72,fi)
      if fp72:put(fp72+0x34,0x20204)
     # Fix Bongun Payon Seal Rush (mot 70 -> 71) & Earthquake Leap (mot 71):
     # - Clear enemy-AI op-5 repeat loops (mot 70 f08, mot 71 f05 & f11) so they never hang.
     # - Trim sluggish f02/f04 windups on mot 70 & set airborne posture f34=4 on mot 71 f09..f13
     #   so landing ALWAYS transitions to f14 -> mot 0!
     for fi,dur in ((2,5),(4,4)):
      fp70=call(0x448500,p,70,fi)
      if fp70:u.mem_write(fp70+6,struct.pack('<h',dur))
     fp70_8=call(0x448500,p,70,8)
     if fp70_8:u.mem_write(fp70_8+0xb,bytes([1,0,0]))
     fp71_5=call(0x448500,p,71,5)
     if fp71_5:u.mem_write(fp71_5+0xb,bytes([1,0,0]))
     fp71_11=call(0x448500,p,71,11)
     if fp71_11:u.mem_write(fp71_11+0xb,bytes([1,0,14]))
     for fi in range(9,14):
      fp71=call(0x448500,p,71,fi)
      if fp71:put(fp71+0x34,4); put(fp71+0xc0,0); put(fp71+0x10c,0); put(fp71+0x110,0xffffffff)
     # Fix Bongun hitstun (mot 23/24) to match Swordman (f00 dur=3, f01 dur=-1 hold, f02..f04 recovery)
     # and build missing Crouch Hitstun (mot 25, f34=2, f04 -> mot 13) in Bongun's unused mot 18 (off=95).
     for hm in (23,24):
      hf0=call(0x448500,p,hm,0); hf1=call(0x448500,p,hm,1)
      hf2=call(0x448500,p,hm,2); hf3=call(0x448500,p,hm,3); hf4=call(0x448500,p,hm,4)
      if hf0 and hf1 and hf2 and hf3 and hf4:
       u.mem_write(hf0+6,struct.pack('<h',3)); u.mem_write(hf0+0xa,bytes([255,1,0,0]))
       u.mem_write(hf0+0x11,bytes([1])); u.mem_write(hf0+0x18,bytes([1,3])); put(hf0+0x28,0); put(hf0+0x38,0xa)
       u.mem_write(hf1+6,struct.pack('<h',-1)); u.mem_write(hf1+0xa,bytes([0,2,1,0])); u.mem_write(hf1+0x18,bytes([0,0])); put(hf1+0x28,0)
       u.mem_write(hf2+6,struct.pack('<h',2)); put(hf2+0x28,0x3)
       u.mem_write(hf3+6,struct.pack('<h',2)); u.mem_write(hf3+0x18,bytes([0,0])); put(hf3+0x28,0)
       u.mem_write(hf4+6,struct.pack('<h',2)); u.mem_write(hf4+0xb,bytes([0,0,0])); u.mem_write(hf4+0x18,bytes([0,0])); put(hf4+0x28,0)
     if mtbl and ftbl and read(mtbl+25*12)[0]==0:
      c18,_,off18=read(mtbl+18*12,3); c23,_,off23=read(mtbl+23*12,3)
      if c18>=5 and c23>=5:
       u.mem_write(ftbl+off18*300,bytes(u.mem_read(ftbl+off23*300,5*300)))
       for fi in range(5):
        fp25=ftbl+(off18+fi)*300
        u.mem_write(fp25,struct.pack('<h',162))
        put(fp25+0x34,2)
        if fi==4:
         u.mem_write(fp25+0xb,bytes([0,13,0])); put(fp25+0x28,0xf)
       put(mtbl+25*12,5,0,off18)
     # Fix Bongun mot 27 ground-bounce frame f05 posture (f34=4) & gravity (ay=80) so knockdown getup is crisp.
     b27_5=call(0x448500,p,27,5); b27_7=call(0x448500,p,27,7)
     if b27_5:
      put(b27_5+0x34,4)
      u.mem_write(b27_5+0x2c,struct.pack('<4h',0,-320,0,80))
     if b27_7:u.mem_write(b27_7+6,struct.pack('<h',10))
     fp71_9=call(0x448500,p,71,9)
     if fp71_9:u.mem_write(fp71_9+0x2c,struct.pack('<4h',-600,-2400,0,150))
     for lfi,ldur in ((14,3),(15,4)):
      lfp=call(0x448500,p,71,lfi)
      if lfp:u.mem_write(lfp+6,struct.pack('<h',ldur))
     # Real crouch animation: enter (mot 12: spr 188) -> hold (mot 13: spr 162 squat) -> stand (mot 14: 188 -> 0).
     # Clamp crouch hurtbox (bi=173) to (-40,-65,38,0) so Prontera Horse Knight (bottom -82) passes cleanly overhead!
     fp12=call(0x448500,p,12,0)
     bi_cr_b=173
     if fp12:
      u.mem_write(fp12,struct.pack('<h',188))
      u.mem_write(fp12+6,struct.pack('<h',2))
      u.mem_write(fp12+0xa,bytes([255,0,13,0]))
      u.mem_write(fp12+0x11,bytes([1]))
      u.mem_write(fp12+0x18,bytes([1,3]))
      put(fp12+0x28,0xf); put(fp12+0x34,2,0xa,1)
      if btbl and read(fp12+0xfc)[0]:
       bi=signed32(read(fp12+0x100)[0])
       if bi>0:
        bi_cr_b=bi
        u.mem_write(btbl+bi*8,struct.pack('<4h',-40,-65,38,0))
     # Ensure Crouch Hitstun (mot 25) also uses the low crouch hurtbox bi_cr_b.
     if mtbl and ftbl and read(mtbl+25*12)[0]>=5:
      _,__,off25_b=read(mtbl+25*12,3)
      for fi in range(5):
       put(ftbl+(off25_b+fi)*300+0xfc,1,bi_cr_b,0xffffffff,0xffffffff)
     if mtbl and ftbl:
      c7,_,off7=read(mtbl+7*12,3)
      c6,_,off6=read(mtbl+6*12,3)
      c65,_,off65=read(mtbl+65*12,3)
      c70,_,off70=read(mtbl+70*12,3)
      fp17=call(0x448500,p,17,0)
      if read(mtbl+38*12)[0]==0 and c7>=6 and c6>=6 and c65>=24 and fp12 and fp17:
       f12_raw=bytes(u.mem_read(fp12,300))
       f17_raw=bytes(u.mem_read(fp17,300))
       def _wframe(addr,tpl,spr,dur,end3,vx=0,vy=0,f11=0,f18=(1,0),f28=0,f34=1,f38=0,f3c=0,aidx=-1,abidx=-1):
        u.mem_write(addr,tpl)
        u.mem_write(addr,struct.pack('<h',spr))
        u.mem_write(addr+6,struct.pack('<h',dur))
        u.mem_write(addr+0xa,bytes([255 if f11 else 0,end3[0],end3[1],end3[2]]))
        u.mem_write(addr+0x11,bytes([f11]))
        u.mem_write(addr+0x18,bytes(f18))
        u.mem_write(addr+0x2c,struct.pack('<2h',vx,vy))
        put(addr+0x28,f28); put(addr+0x34,f34,f38,f3c)
        put(addr+0xc4,1 if aidx>=0 else 0,aidx if aidx>=0 else 0xffffffff)
        put(addr+0x120,1 if abidx>=0 else 0,abidx if abidx>=0 else 0xffffffff,0xffffffff)
       # Crouch Hold (mot 13, 2f @ off7+0..+1), Stand Up (mot 14, 2f @ off7+2..+3), Standing Guard (mot 44 @ off7+4..+5)
       _wframe(ftbl+off7*300,f12_raw,162,1,(1,0,0),f11=1,f18=(0,3),f28=0xf,f34=2,f38=0xa,f3c=1)
       _wframe(ftbl+(off7+1)*300,f12_raw,162,-1,(2,1,0),f11=0,f18=(0,0),f28=0,f34=2,f38=0,f3c=1)
       put(mtbl+13*12,2,0,off7)
       _wframe(ftbl+(off7+2)*300,f12_raw,188,2,(1,0,0),f11=1,f18=(1,3),f28=0xf,f34=1,f38=0xa,f3c=1)
       _wframe(ftbl+(off7+3)*300,f17_raw,0,2,(0,0,0),f11=0,f18=(1,0),f28=0,f34=1,f38=0,f3c=1)
       put(mtbl+14*12,2,0,off7+2)
       _wframe(ftbl+(off7+4)*300,f17_raw,75,2,(1,0,0),f11=1,f18=(1,3),f28=0xf,f34=1,f38=0xa,f3c=0)
       _wframe(ftbl+(off7+5)*300,f17_raw,76,-1,(2,1,0),f11=0,f18=(1,0),f28=0xf,f34=1,f38=0,f3c=1)
       put(mtbl+44*12,2,0,off7+4)
       # True 4-frame airborne Air Guard (mot 46 @ off65+0..+3) matching SWORDMAN_M.DT2:
       # preserves gravity (f28=0), airborne posture (f34=4), lands cleanly into f02 -> f03 -> mot 0!
       _wframe(ftbl+off65*300,f17_raw,75,3,(1,1,2),f11=1,f18=(1,3),f28=0,f34=4,f38=0xa,f3c=1)
       _wframe(ftbl+(off65+1)*300,f17_raw,76,3,(2,1,2),f11=0,f18=(1,0),f28=0,f34=4,f38=0,f3c=1)
       _wframe(ftbl+(off65+2)*300,f17_raw,126,3,(1,0,0),f11=0,f18=(1,0),f28=0xf,f34=1,f38=0,f3c=1)
       _wframe(ftbl+(off65+3)*300,f17_raw,131,2,(0,0,0),f11=0,f18=(1,0),f28=0,f34=1,f38=0,f3c=1)
       put(mtbl+46*12,4,0,off65)
       # Crouching Guard (mot 45, 2f @ off6+0..+1) using low crouch squat spr 162 & crouch hurtbox bi_cr_b
       _wframe(ftbl+off6*300,f12_raw,162,2,(1,0,0),f11=1,f18=(1,3),f28=0xf,f34=2,f38=0xa,f3c=0)
       _wframe(ftbl+(off6+1)*300,f12_raw,162,-1,(2,1,0),f11=0,f18=(1,0),f28=0xf,f34=2,f38=0,f3c=1)
       put(mtbl+45*12,2,0,off6)
       # Crouching Z (mot 4, 4f @ off6+2..+5): fast low Jiangshi claw swipe hitting small enemies cleanly!
       _wframe(ftbl+(off6+2)*300,f12_raw,188,2,(1,0,0),vx=600,f28=0xf,f34=2,f38=0xa,f3c=0)
       _wframe(ftbl+(off6+3)*300,f12_raw,84,4,(1,0,0),f28=0xf,f34=0x20202,f38=1,f3c=0,aidx=0,abidx=bi_z2)
       _wframe(ftbl+(off6+4)*300,f12_raw,85,3,(1,0,0),f28=0,f34=0x20202,f38=0,f3c=0)
       _wframe(ftbl+(off6+5)*300,f12_raw,162,2,(0,13,0),f28=0xf,f34=0x20202,f38=0,f3c=1)
       put(mtbl+4*12,4,0,off6+2)
       # Crouching X / 3X (mot 5 & 6, 5f @ off70+19..+23): heavy low lunging palm sweep!
       if c70>=25:
        _wframe(ftbl+(off70+19)*300,f12_raw,188,2,(1,0,0),f28=0xf,f34=2,f38=0xa,f3c=0)
        _wframe(ftbl+(off70+20)*300,f12_raw,94,2,(1,0,0),vx=2200,f28=0xf,f34=2,f38=0,f3c=0)
        _wframe(ftbl+(off70+21)*300,f12_raw,95,5,(1,0,0),f28=0xf,f34=0x20202,f38=1,f3c=0,aidx=4,abidx=bi_x2)
        _wframe(ftbl+(off70+22)*300,f12_raw,96,4,(1,0,0),f28=0,f34=0x20202,f38=0,f3c=0)
        _wframe(ftbl+(off70+23)*300,f12_raw,162,2,(0,13,0),f28=0xf,f34=2,f38=0,f3c=1)
        put(mtbl+5*12,5,0,off70+19); put(mtbl+6*12,5,0,off70+19)
       # Air Z (mot 7 = Flying Dropkick mot 68, 0 SP) & Air X (mot 8/9 = Backflip Vault mot 72, 0 SP),
       # usable freely on BOTH Jump 1 AND Double Jump!
       u.mem_write(mtbl+7*12,bytes(u.mem_read(mtbl+68*12,12)))
       u.mem_write(mtbl+8*12,bytes(u.mem_read(mtbl+72*12,12)))
       u.mem_write(mtbl+9*12,bytes(u.mem_read(mtbl+72*12,12)))
       # Native Double Jump: Forward (mot 38 @ off65+6..+14) & Neutral (mot 39 @ off65+15..+23)
       # Copy Jump 1's auto anti-air proximity boxes & events (mot 35/36 f03..f07) onto Double Jump
       # f01..f05 so Bongun's auto anti-air Flying Dropkick works on BOTH Jump 1 AND Double Jump!
       f35_1_raw=bytes(u.mem_read(fp35,300)) if fp35 else f17_raw
       for djm,base_o,dvx,ev0,bi0 in ((38,off65+6,800,20,240),(39,off65+15,0,24,263)):
        _wframe(ftbl+base_o*300,f35_1_raw,115,2,(1,0,0),vx=dvx,vy=-3300,f28=0xf,f34=4,f3c=0)
        u.mem_write(ftbl+base_o*300+0x30,struct.pack('<2h',0,148))
        _wframe(ftbl+(base_o+1)*300,f17_raw,118,3,(1,0,7),f28=0,f34=4,f3c=1)
        _wframe(ftbl+(base_o+2)*300,f17_raw,120,3,(1,0,7),f28=0,f34=4,f3c=1)
        _wframe(ftbl+(base_o+3)*300,f17_raw,121,3,(1,0,7),f28=0,f34=4,f3c=1)
        _wframe(ftbl+(base_o+4)*300,f17_raw,123,3,(1,0,7),f28=0,f34=4,f3c=1)
        _wframe(ftbl+(base_o+5)*300,f17_raw,124,3,(1,0,7),f28=0,f34=4,f3c=1)
        _wframe(ftbl+(base_o+6)*300,f17_raw,125,3,(2,5,7),f28=0,f34=4,f3c=1)
        _wframe(ftbl+(base_o+7)*300,f17_raw,126,3,(1,0,0),f28=0xf,f34=1,f3c=0)
        _wframe(ftbl+(base_o+8)*300,f17_raw,131,2,(0,0,0),f28=0xf,f34=1,f3c=1)
        for pk in range(5):
         pfp=ftbl+(base_o+1+pk)*300
         put(pfp+0xc0,ev0+pk if pk<4 else 0)
         put(pfp+0x10c,1)
         put(pfp+0x110,bi0+2*pk)
        put(mtbl+djm*12,9,0,base_o)
      # Move Talisman Strike (original mot 3 f06..f17) into dedicated skill slot 81, and point mot 3
      # (Forward 4/6+X and X>X follow-up) to mot 2's forward heavy palm half (off2+9, 16f) — distinct
      # from Z (mot 1) and Neutral X reverse backstep (mot 2)!
      if read(mtbl+81*12)[0]==0 and read(mtbl+3*12)[0]>0:
       c3_b,u3_b,o3_b=read(mtbl+3*12,3)
       if c3_b>=18:
        put(mtbl+81*12,c3_b-6,u3_b,o3_b+6)
        fp81_rec=ftbl+(o3_b+12)*300
        u.mem_write(fp81_rec+6,struct.pack('<h',8))
       else:
        u.mem_write(mtbl+81*12,bytes(u.mem_read(mtbl+3*12,12)))
       c2_b,u2_b,o2_b=read(mtbl+2*12,3)
       if c2_b>=25:
        put(mtbl+3*12,16,u2_b,o2_b+9)
       else:
        u.mem_write(mtbl+3*12,bytes(u.mem_read(mtbl+2*12,12)))
      for dst_m,src_m in ((50,36),(52,230),(220,230),(221,32),(227,230),(232,231),(233,150),(234,230),(235,230)):
       if read(mtbl+src_m*12)[0]>0 and read(mtbl+dst_m*12)[0]==0:
        u.mem_write(mtbl+dst_m*12,bytes(u.mem_read(mtbl+src_m*12,12)))
     bf14=call(0x448500,p,26,14);bf15=call(0x448500,p,26,15)
     bf16=call(0x448500,p,26,16);bf17=call(0x448500,p,26,17)
     if bf14 and bf15 and bf16 and bf17:
      u.mem_write(bf14+0xb,bytes([7,16,0]))
      u.mem_write(bf15+0xb,bytes([0,0,0]))
      u.mem_write(bf16,struct.pack('<h',166));u.mem_write(bf16+6,struct.pack('<h',120));u.mem_write(bf16+0xb,bytes([1,0,0]))
      u.mem_write(bf17,struct.pack('<h',166));u.mem_write(bf17+6,struct.pack('<h',1));u.mem_write(bf17+0xb,bytes([6,255,0]))
     # Ensure Bongun Air Recovery (mot 28) airborne frames mark airborne/cancelable cleanly.
     for rfi in (1,2):
      rfp=call(0x448500,p,28,rfi)
      if rfp:put(rfp+0x34,4); put(rfp+0x3c,1)
    except Exception as err:
     print("secret-fix: Bongun DAT patch skipped",err)
   if j==17 and cid==36 and p:
    # Fix Munak player-only DAT issues (Stage 4 Payon Cave enemy Munaks keep their own DAT untouched):
    # 1. Normal Z (mot 1) & X (mot 2/3): tighten windups, keep Z cleanly grounded (no accidental
    #    midair hover), and wire native Chain Combo cancel flags (0x20201 / 0x10101).
    # 2. Separate Forward Jump (mot 35, vx=+700), Neutral Jump (mot 36, vx=0), Back Jump (mot 37, vx=-600),
    #    and Native Double Jump (mot 38 forward, mot 39 neutral) with crisp gravity (vy=-2800, ay=150)
    #    and full airborne cancel flags (f34=4, f3c=1) in mot 70's 23 spare frame slots (off70+12..+34).
    # 3. Grounded Crouch Z (mot 4) & Crouch X (mot 5/6) with chain cancel flags (0x20202 / 0x10102),
    #    plus dedicated Air Z (mot 7 @ off6, f34=0x10104) -> Air X (mot 8/9 = mot 71 Leaping Pounce).
    # 4. Fix Hitstun (mot 23/24/25) to match Swordman (mot 25 crouch hitstun has f34=2, f00 dur=3,
    #    f01 dur=-1, f04 f28=0 so she never floats in midair when hit while crouching!).
    # 5. Add forward hitboxes to Charm Dash (mot 70 f06..f08) & crisp gravity to Leaping Pounce (mot 71).
    # 6. 3-lives death & respawn (mot 26), fixed mot 27/28 knockdown/air-recovery, & system motions.
    try:
     dat=read(p+0x80c)[0]
     mtbl,ftbl,btbl,atbl=read(dat+4,4) if dat else (0,0,0,0)
     f70_34_saved=None
     # Balance Munak's attack records (atbl[0..36]) with real player knockback/launch presets
     # (multi-hit starters keep targets in combo; finishers & specials knock back / launch like Swordman).
     if atbl:
      for ai_m in range(37):
       ap_m=atbl+ai_m*0x78
       if ai_m in (0,1):     r=(2,1,8,0); kb=(1,0,3); pw=150   # Z hits 1-2 (crisp knockback)
       elif ai_m==2:         r=(7,2,8,1); kb=(1,0,3); pw=180   # Z hit 3 knockdown finisher
       elif ai_m in (3,4,5,6):r=(2,1,8,0);kb=(1,0,3); pw=145   # X hits 1-4 rapid claw knockback
       elif ai_m==7:         r=(7,2,8,1); kb=(1,0,3); pw=195   # X hit 5 knockdown finisher
       elif ai_m in (8,9,10,11,12,14,15,16,17,18,19): r=(0,0,0,0); kb=(0,0,0); pw=145  # Spinning Barrage
       elif ai_m==13:        r=(7,2,8,1); kb=(1,0,3); pw=200   # Spinning Barrage hit 6 knockdown
       elif ai_m==20:        r=(15,4,13,1);kb=(2,4,3);pw=280   # Spinning Barrage bonus launch slam
       elif 21<=ai_m<=32:    r=(0,0,0,0); kb=(0,0,0); pw=220   # Spirit Tempest spinning hits
       elif ai_m==33:        r=(15,4,13,1);kb=(2,4,3);pw=400   # Spirit Tempest launch slam finisher
       elif ai_m in (34,35): r=(2,1,8,0); kb=(1,0,3); pw=180   # Leaping Pounce hits 1-2 (crisp knockback)
       else:                 r=(7,2,8,1); kb=(1,0,3); pw=225   # Leaping Pounce hit 3 knockdown
       put(ap_m+0x00,*r)
       put(ap_m+0x10,pw); put(ap_m+0x18,pw)
       put(ap_m+0x3c,kb[0]); put(ap_m+0x40,kb[1]); put(ap_m+0x44,kb[2])
       put(ap_m+0x50,0)
     # 1. Tighten normal Z (mot 1) & X (mot 2) windups, keep mot 1 grounded, reduce mot 2 dash speed
     #    so all 5 claw hits connect cleanly, and add Chain Combo flags.
     for fi in (0,1,2):
      fp1=call(0x448500,p,1,fi)
      if fp1:u.mem_write(fp1+6,struct.pack('<h',3))
      fp2=call(0x448500,p,2,fi)
      if fp2:u.mem_write(fp2+6,struct.pack('<h',3))
     fp2_3=call(0x448500,p,2,3)
     if fp2_3:u.mem_write(fp2_3+0x2c,struct.pack('<2h',1100,0))
     fp1_3=call(0x448500,p,1,3)
     if fp1_3:
      u.mem_write(fp1_3+0x2c,struct.pack('<4h',1100,0,0,0))
      put(fp1_3+0x28,0xf); put(fp1_3+0x34,1)
     for fi in (4,5,6):
      fp1=call(0x448500,p,1,fi)
      if fp1:
       u.mem_write(fp1+0xb,bytes([1,0,0]))
       put(fp1+0x34,0x20201)
     for fi in (7,8):
      fp1=call(0x448500,p,1,fi)
      if fp1:
       u.mem_write(fp1+6,struct.pack('<h',2))
       u.mem_write(fp1+0xb,bytes([1,0,0]))
       put(fp1+0x34,0x20201)
     for fi in (3,4,5,6,7):
      fp2=call(0x448500,p,2,fi)
      if fp2:put(fp2+0x34,0x10101)
     # 4. Fix Munak hitstun (mot 23/24/25) to match Swordman (crouch hitstun mot 25 gets f34=2 & never wipes gravity).
     for hm in (23,24,25):
      hf0=call(0x448500,p,hm,0); hf1=call(0x448500,p,hm,1)
      hf2=call(0x448500,p,hm,2); hf3=call(0x448500,p,hm,3); hf4=call(0x448500,p,hm,4)
      if hf0 and hf1 and hf2 and hf3 and hf4:
       post=2 if hm==25 else 1
       u.mem_write(hf0+6,struct.pack('<h',3)); u.mem_write(hf0+0xa,bytes([255,1,0,0]))
       u.mem_write(hf0+0x11,bytes([1])); u.mem_write(hf0+0x18,bytes([1,3])); put(hf0+0x28,0); put(hf0+0x34,post,0xa,0)
       u.mem_write(hf1+6,struct.pack('<h',-1)); u.mem_write(hf1+0xa,bytes([0,2,1,0])); u.mem_write(hf1+0x18,bytes([0,0])); put(hf1+0x28,0); put(hf1+0x34,post)
       u.mem_write(hf2+6,struct.pack('<h',2)); put(hf2+0x28,0x3); put(hf2+0x34,post)
       u.mem_write(hf3+6,struct.pack('<h',2)); u.mem_write(hf3+0x18,bytes([0,0])); put(hf3+0x28,0); put(hf3+0x34,post)
       u.mem_write(hf4+6,struct.pack('<h',2)); u.mem_write(hf4+0xb,bytes([0,13 if hm==25 else 0,0])); u.mem_write(hf4+0x18,bytes([0,0])); put(hf4+0x28,0xf if hm==25 else 0); put(hf4+0x34,post)
     if mtbl and ftbl:
      c36,_,off36=read(mtbl+36*12,3)
      c37,_,off37=read(mtbl+37*12,3)
      c7,_,off7=read(mtbl+7*12,3)
      c6,_,off6=read(mtbl+6*12,3)
      c70,_,off70=read(mtbl+70*12,3)
      # Build separate Neutral (mot 36), Back (mot 37), Forward (mot 35), & Double Jumps (mot 38/39),
      # plus grounded Crouch Z (mot 4), Crouch X (mot 5/6), and Air Z (mot 7 @ off6).
      if c36>=8 and c37==5:
       jmp_tpl=bytes(u.mem_read(ftbl+off37*300,5*300))
       def _write_munak_jump(dst_off,vx,vy,ay=150,is_dj=False):
        u.mem_write(ftbl+dst_off*300,jmp_tpl)
        f0=ftbl+dst_off*300
        u.mem_write(f0+6,struct.pack('<h',2))
        u.mem_write(f0+0x2c,struct.pack('<4h',vx,vy,0,ay))
        u.mem_write(f0+0xa,bytes([0 if is_dj else 255,1,0,0]))
        u.mem_write(f0+0x11,bytes([0 if is_dj else 1]))
        u.mem_write(f0+0x18,bytes([1,0 if is_dj else 3]))
        put(f0+0x28,0xf); put(f0+0x34,4,0,0 if is_dj else 1)
        for afi in (1,2):
         af=ftbl+(dst_off+afi)*300
         u.mem_write(af+6,struct.pack('<h',4))
         u.mem_write(af+0xb,bytes([1 if afi==1 else 2,0 if afi==1 else 1,3]))
         put(af+0x28,0); put(af+0x34,4,0,1)
        f3=ftbl+(dst_off+3)*300; f4=ftbl+(dst_off+4)*300
        u.mem_write(f3+6,struct.pack('<h',3)); u.mem_write(f3+0xb,bytes([1,0,0])); put(f3+0x28,0xf); put(f3+0x34,1,0,0)
        u.mem_write(f4+6,struct.pack('<h',3)); u.mem_write(f4+0xb,bytes([0,0,0])); put(f4+0x28,0); put(f4+0x34,1,0,1)
       _write_munak_jump(off36,0,-2800,150,False)     # mot 36: Neutral Jump
       _write_munak_jump(off37,-600,-2800,150,False)  # mot 37: Back Jump
       put(mtbl+36*12,5,0,off36)
       put(mtbl+37*12,5,0,off37)
       fp12=call(0x448500,p,12,0)
       fp17=call(0x448500,p,17,0)
       bi_cr_m=145
       if fp12 and c7>=5:
        if btbl and read(fp12+0xfc)[0]:
         bi=signed32(read(fp12+0x100)[0])
         if bi>0:
          bi_cr_m=bi
          u.mem_write(btbl+bi*8,struct.pack('<4h',-40,-65,38,0))
        f12_raw=bytes(u.mem_read(fp12,300))
        # Real low crouching squat animation: mot 12 (spr 115) -> mot 13 (spr 116) -> mot 14 (spr 115 -> 0)
        # All crouch states (12, 13, 14 f00, 25, 45) share bi_cr_m (-40,-65,38,0) so Prontera Horse Knight passes overhead!
        u.mem_write(fp12,struct.pack('<h',115))
        u.mem_write(fp12+6,struct.pack('<h',2))
        u.mem_write(fp12+0xa,bytes([255,0,13,0]))
        u.mem_write(fp12+0x11,bytes([1]))
        u.mem_write(fp12+0x18,bytes([1,3]))
        put(fp12+0x28,0xf); put(fp12+0x34,2,0xa,1)
        m13_0=ftbl+off7*300; m13_1=ftbl+(off7+1)*300
        u.mem_write(m13_0,f12_raw); u.mem_write(m13_0,struct.pack('<h',116)); u.mem_write(m13_0+6,struct.pack('<h',1))
        u.mem_write(m13_0+0xa,bytes([255,1,0,0])); u.mem_write(m13_0+0x11,bytes([1])); u.mem_write(m13_0+0x18,bytes([0,3]))
        put(m13_0+0x28,0xf); put(m13_0+0x34,2,0xa,1)
        u.mem_write(m13_1,f12_raw); u.mem_write(m13_1,struct.pack('<h',116)); u.mem_write(m13_1+6,struct.pack('<h',-1))
        u.mem_write(m13_1+0xa,bytes([0,2,1,0])); u.mem_write(m13_1+0x11,bytes([0])); u.mem_write(m13_1+0x18,bytes([0,0]))
        put(m13_1+0x28,0); put(m13_1+0x34,2,0,1)
        put(mtbl+13*12,2,0,off7)
        m14_0=ftbl+(off36+5)*300; m14_1=ftbl+(off36+6)*300
        u.mem_write(m14_0,f12_raw); u.mem_write(m14_0,struct.pack('<h',115)); u.mem_write(m14_0+6,struct.pack('<h',2))
        u.mem_write(m14_0+0xa,bytes([255,1,0,0])); u.mem_write(m14_0+0x11,bytes([1])); u.mem_write(m14_0+0x18,bytes([1,3]))
        put(m14_0+0x28,0xf); put(m14_0+0x34,1,0xa,1)
        u.mem_write(m14_1,f12_raw); u.mem_write(m14_1,struct.pack('<h',0)); u.mem_write(m14_1+6,struct.pack('<h',2))
        u.mem_write(m14_1+0xa,bytes([0,0,0,0])); u.mem_write(m14_1+0x11,bytes([0])); u.mem_write(m14_1+0x18,bytes([1,0]))
        put(m14_1+0x28,0); put(m14_1+0x34,1,0,1)
        put(mtbl+14*12,2,0,off36+5)
        # Ensure Crouch Hitstun (mot 25) also uses low crouch hurtbox bi_cr_m!
        c25_m,_,off25_m=read(mtbl+25*12,3)
        for fi in range(min(c25_m,5)):
         put(ftbl+(off25_m+fi)*300+0xfc,1,bi_cr_m,0xffffffff,0xffffffff)
       if fp17 and fp12 and c7>=5 and c6>=2:
        f17_raw=bytes(u.mem_read(fp17,300))
        f12_raw=bytes(u.mem_read(fp12,300))
        # Standing Guard (mot 44 @ off7+3..+4)
        mg_0=ftbl+(off7+3)*300; mg_1=ftbl+(off7+4)*300
        u.mem_write(mg_0,f17_raw); u.mem_write(mg_0,struct.pack('<h',1)); u.mem_write(mg_0+6,struct.pack('<h',2))
        u.mem_write(mg_0+0xa,bytes([255,1,0,0])); u.mem_write(mg_0+0x11,bytes([1])); u.mem_write(mg_0+0x18,bytes([1,3]))
        put(mg_0+0x28,0xf); put(mg_0+0x34,1,0xa,0)
        u.mem_write(mg_1,f17_raw); u.mem_write(mg_1,struct.pack('<h',1)); u.mem_write(mg_1+6,struct.pack('<h',-1))
        u.mem_write(mg_1+0xa,bytes([0,2,1,0])); u.mem_write(mg_1+0x11,bytes([0])); u.mem_write(mg_1+0x18,bytes([1,0]))
        put(mg_1+0x28,0xf); put(mg_1+0x34,1,0,1)
        put(mtbl+44*12,2,0,off7+3)
        # Crouching Guard (mot 45 @ off6+0..+1) using low crouch squat spr 116 & low crouch hurtbox bi_cr_m!
        cg_0=ftbl+off6*300; cg_1=ftbl+(off6+1)*300
        u.mem_write(cg_0,f12_raw); u.mem_write(cg_0,struct.pack('<h',116)); u.mem_write(cg_0+6,struct.pack('<h',2))
        u.mem_write(cg_0+0xa,bytes([255,1,0,0])); u.mem_write(cg_0+0x11,bytes([1])); u.mem_write(cg_0+0x18,bytes([1,3]))
        put(cg_0+0x28,0xf); put(cg_0+0x34,2,0xa,0)
        u.mem_write(cg_1,f12_raw); u.mem_write(cg_1,struct.pack('<h',116)); u.mem_write(cg_1+6,struct.pack('<h',-1))
        u.mem_write(cg_1+0xa,bytes([0,2,1,0])); u.mem_write(cg_1+0x11,bytes([0])); u.mem_write(cg_1+0x18,bytes([1,0]))
        put(cg_1+0x28,0xf); put(cg_1+0x34,2,0,1)
        put(mtbl+45*12,2,0,off6)
       # Use Munak's spare frame slots freed from mot 70 (off70+12..+30) for Forward Jump (mot 35),
       # Double Jumps (mot 38/39), and True 4-frame airborne Air Guard (mot 46 @ off70+27..+30).
       f70_34_saved=bytes(u.mem_read(ftbl+(off70+34)*300,300)) if c70>=35 else None
       if c70>=35 and fp12:
        _write_munak_jump(off70+12,700,-2800,150,False)  # mot 35: Forward Jump (5f @ +12..+16)
        put(mtbl+35*12,5,0,off70+12)
        _write_munak_jump(off70+17,650,-2500,150,True)   # mot 38: Forward Double Jump (5f @ +17..+21)
        put(mtbl+38*12,5,0,off70+17)
        _write_munak_jump(off70+22,0,-2500,150,True)     # mot 39: Neutral Double Jump (5f @ +22..+26)
        put(mtbl+39*12,5,0,off70+22)
        if fp17:
         f17_ag=bytes(u.mem_read(fp17,300))
         for agi,(agspr,agdur,agend,ag11,ag18,ag28,ag34,ag38) in enumerate((
          (1,3,(1,1,2),1,(1,3),0,4,0xa),
          (1,3,(2,1,2),0,(1,0),0,4,0),
          (115,3,(1,0,0),0,(1,0),0xf,1,0),
          (0,2,(0,0,0),0,(1,0),0,1,0),
         )):
          agp=ftbl+(off70+27+agi)*300
          u.mem_write(agp,f17_ag); u.mem_write(agp,struct.pack('<h',agspr)); u.mem_write(agp+6,struct.pack('<h',agdur))
          u.mem_write(agp+0xa,bytes([255 if ag11 else 0,agend[0],agend[1],agend[2]]))
          u.mem_write(agp+0x11,bytes([ag11])); u.mem_write(agp+0x18,bytes(ag18))
          put(agp+0x28,ag28); put(agp+0x34,ag34,ag38,1)
         put(mtbl+46*12,4,0,off70+27)
        # Preserve original Spinning Barrage (mot 81 <- mot 3) & Spirit Tempest (mot 83 <- mot 4 f10..f30),
        # clear enemy-AI op-5 repeat loops (f06 & f18) so neither skill ever hangs, and zero unused
        # synthetic slots (4..9) so we never invent fake moves or duplicate skills on basic buttons!
        if read(mtbl+83*12)[0]==0 and read(mtbl+4*12)[0]>0:
         c3_m,u3_m,o3_m=read(mtbl+3*12,3)
         c4_m,u4_m,o4_m=read(mtbl+4*12,3)
         if c3_m>=31:
          put(mtbl+81*12,c3_m,u3_m,o3_m)
          u.mem_write(ftbl+(o3_m+6)*300+0xb,bytes([1,0,0]))
          u.mem_write(ftbl+(o3_m+18)*300+0xb,bytes([1,0,0]))
         else:
          u.mem_write(mtbl+81*12,bytes(u.mem_read(mtbl+3*12,12)))
         if c4_m>=31:
          put(mtbl+83*12,c4_m-10,u4_m,o4_m+10)
          u.mem_write(ftbl+(o4_m+18)*300+0xb,bytes([1,0,0]))
         else:
          u.mem_write(mtbl+83*12,bytes(u.mem_read(mtbl+4*12,12)))
         u.mem_write(mtbl+3*12,bytes(u.mem_read(mtbl+2*12,12)))
        # Clear unused crouch normal slots (4..6) — EX3 falls back cleanly to Z/X.
        # Give air normal slots (7..9) a safe 2-frame "continue falling & land" fallback (@ off6+2..+3)
        # so pressing Z/X in midair never freezes on an empty motion and never invents fake attacks!
        for zm in (4,5,6):
         put(mtbl+zm*12,0,0,0)
        if c6>=4:
         f12_raw_af=bytes(u.mem_read(fp12,300))
         af0=ftbl+(off6+2)*300; af1=ftbl+(off6+3)*300
         u.mem_write(af0,f12_raw_af); u.mem_write(af0,struct.pack('<h',97)); u.mem_write(af0+6,struct.pack('<h',3))
         u.mem_write(af0+0xa,bytes([0,2,0,1])); u.mem_write(af0+0x11,bytes([0])); u.mem_write(af0+0x18,bytes([1,0]))
         put(af0+0x28,0); put(af0+0x34,4,0,1); put(af0+0xc4,0,0xffffffff); put(af0+0x120,0,0xffffffff,0xffffffff)
         u.mem_write(af1,f12_raw_af); u.mem_write(af1,struct.pack('<h',1)); u.mem_write(af1+6,struct.pack('<h',2))
         u.mem_write(af1+0xa,bytes([0,0,0,0])); u.mem_write(af1+0x11,bytes([0])); u.mem_write(af1+0x18,bytes([1,0]))
         put(af1+0x28,0xf); put(af1+0x34,1,0,1); put(af1+0xc4,0,0xffffffff); put(af1+0x120,0,0xffffffff,0xffffffff)
         for zm in (7,8,9):
          put(mtbl+zm*12,2,0,off6+2)
      # Map missing system/stage motions only (do NOT duplicate skills on mot 7/8/9).
      for dst_m,src_m in ((50,36),(52,230),(220,230),(221,32),(227,230),(232,231),(233,150),(234,230),(235,230)):
       if read(mtbl+src_m*12)[0]>0 and read(mtbl+dst_m*12)[0]==0:
        u.mem_write(mtbl+dst_m*12,bytes(u.mem_read(mtbl+src_m*12,12)))
     fp71_4=call(0x448500,p,71,4)
     if fp71_4:u.mem_write(fp71_4+0x2c,struct.pack('<4h',650,-2300,0,150))
     for lfi,ldur in ((7,3),(8,3),(9,3),(10,3),(11,4)):
      lfp=call(0x448500,p,71,lfi)
      if lfp:u.mem_write(lfp+6,struct.pack('<h',ldur))
     # Tighten Munak's authentic Charm Dash (mot 70) and end cleanly on f11 (no invented hitboxes).
     for m70_f,m70_d in ((0,3),(1,3),(2,3),(3,2),(4,2),(5,2),(6,3),(7,3),(8,3),(9,3),(10,3)):
      fp70=call(0x448500,p,70,m70_f)
      if fp70:u.mem_write(fp70+6,struct.pack('<h',m70_d))
     fp70_6=call(0x448500,p,70,6)
     if fp70_6:u.mem_write(fp70_6+0x2c,struct.pack('<4h',1800,0,0,0))
     fp70_10=call(0x448500,p,70,10)
     if fp70_10:u.mem_write(fp70_10+0xb,bytes([1,0,0]))
     fp70_11=call(0x448500,p,70,11)
     if fp70_11 and f70_34_saved and mtbl and read(mtbl+70*12)[0]>12:
      u.mem_write(fp70_11,f70_34_saved)
      u.mem_write(fp70_11,struct.pack('<h',114))
      u.mem_write(fp70_11+6,struct.pack('<h',2))
      u.mem_write(fp70_11+0xb,bytes([0,0,0]))
      put(fp70_11+0x28,0xf); put(fp70_11+0x34,1,0,1)
      _,u70,o70=read(mtbl+70*12,3)
      put(mtbl+70*12,12,u70,o70)
     mf9=call(0x448500,p,26,9);mf11=call(0x448500,p,26,11);mf24=call(0x448500,p,26,24)
     if mf9 and mf24:
      u.mem_write(mf9+0xb,bytes([7,24,0]))
      u.mem_write(mf24,struct.pack('<h',27));u.mem_write(mf24+6,struct.pack('<h',120));u.mem_write(mf24+0xb,bytes([6,255,0]))
     # Fix Munak mot 26 (normal knockdown) f11 op-5 infinite lying loop (end=(5,10,0) -> (1,0,0))
     # and crisp ground-bounce gravity (ay=16 -> 80) + knockdown lying holds on both mot 26 & 27!
     if mf11:u.mem_write(mf11+0xb,bytes([1,0,0]))
     for km_m in (26,27):
      kf4=call(0x448500,p,km_m,4)
      if kf4:
       put(kf4+0x34,4)
       u.mem_write(kf4+0x2c,struct.pack('<4h',0,-320,0,80))
      for kfi,kdur in ((6,8),(7,8),(8,8)):
       kfp=call(0x448500,p,km_m,kfi)
       if kfp:u.mem_write(kfp+6,struct.pack('<h',kdur))
     # Fix Munak mot 27 (air-hit/juggle knockdown) infinite lying loop (f10 end=(2,9,0) -> (1,0,0))
     # so getup frames f11..f22 run cleanly, and replace mot 28 (Air Recovery, which was a copy of
     # mot 27 with the same infinite loop!) with a real 5-frame air recovery hop from mot 37.
     m27_f10=call(0x448500,p,27,10)
     if m27_f10:u.mem_write(m27_f10+0xb,bytes([1,0,0]))
     if mtbl and ftbl:
      c28,_,off28=read(mtbl+28*12,3)
      c37_now,_,off37_now=read(mtbl+37*12,3)
      if c28>5 and c37_now==5:
       rec_bytes=bytes(u.mem_read(ftbl+off37_now*300,5*300))
       u.mem_write(ftbl+off28*300,rec_bytes)
       r0=ftbl+off28*300
       u.mem_write(r0+6,struct.pack('<h',3))
       u.mem_write(r0+0x2c,struct.pack('<2h',-450,-1050))
       u.mem_write(r0+0x32,struct.pack('<h',64))
       put(r0+0x28,0xf); put(r0+0x34,4,0xa,0)
       for rfi in (1,2):
        rf=ftbl+(off28+rfi)*300
        u.mem_write(rf+6,struct.pack('<h',3))
        put(rf+0x34,4); put(rf+0x3c,1)
       put(mtbl+28*12,5,0,off28)
     # Lower Munak's high attack hitboxes to y2=+4 so she hits small enemies (Plankton, Lunatic, Vadon) cleanly!
     if btbl:
      for hm_m in (1,2,71,81,83):
       cnt_m,_,off_m=read(mtbl+hm_m*12,3)
       for fi_m in range(cnt_m):
        fp_m=ftbl+(off_m+fi_m)*300
        ac_m=read(fp_m+0x120)[0]
        for k_m in range(min(ac_m,3)):
         bi_m=signed32(read(fp_m+0x124+k_m*4)[0])
         if bi_m>=0:
          bx1,by1,bx2,by2=struct.unpack('<4h',u.mem_read(btbl+bi_m*8,8))
          if by2<-20:u.mem_write(btbl+bi_m*8,struct.pack('<4h',bx1,by1,bx2,4))
    except Exception as err:
     print("secret-fix: Munak DAT patch skipped",err)

 def _tick_secret_player_fixes(slot_bits):
  """Per-tick player-only fixes, real combat ATK scaling, and resting regen stacking for secret characters."""
  if not any(j in ex3ui.data.SECRET_JOBS for j in _active_ui_jobs):return
  ps=read(0xadff5c,3)
  locked=bool(read(0x2563c18)[0] or read(0xadeafc)[0] or read(0xadff7c)[0])
  for s in range(3):
   j=_active_ui_jobs[s]
   if j not in ex3ui.data.SECRET_JOBS:continue
   p=ps[s]
   if not p:
    _secret_run_ticks[s]=0;_secret_regen_ticks[s]=0;_bongun_x_prev[s]=False
    continue
   bits=slot_bits[s] if s<len(slot_bits) else 0
   act=u.mem_read(p+0x60,1)[0]
   frm=u.mem_read(p+0x61,1)[0]
   st_p=read(p+0x814)[0]
   c_p=read(p+0x81c)[0]
   if st_p:
    hp_now=signed32(read(st_p+0x18)[0])
    if hp_now<=0:
     if not _secret_dead_notified[s]:
      _secret_dead_notified[s]=True
      if life_state["active"]:life_state["last_hit_actor"]=p
      call(0x436c40)
    else:
     _secret_dead_notified[s]=False
   # Look up this player's save record for Lv 1..10 skill scaling and passive regen.
   ridx=call(0x456790,s)
   rec=call(0x4562e0,ridx if ridx<30 else s)
   sk_map=_SECRET_ACT_SKILL.get(j,{})
   active_sid=sk_map.get(act)
   active_lv=read(rec+0x54+4*active_sid)[0] if (rec and active_sid is not None) else 0
   if c_p and rec:
    # Apply Mastery (+3%/Lv) and active skill level scaling directly to EX3's combat ATK/MATK
    # basis-point multipliers (combat+0x58 & combat+0x64, 10000=100%), NEVER to st_p+0x44/0x48
    # (which are HP/SP regen speed rates!). Preserve any external buffs (Blessing/Provoke/etc.).
    lv5=min(10,read(rec+0x54+4*5)[0])
    base_pct=100+3*lv5
    if j==16 and active_sid in (10,3):
     eff_pct=((100+5*min(10,active_lv))*base_pct)//100
    elif active_lv>0:
     eff_pct=((70+6*min(10,active_lv))*base_pct)//100
    else:
     eff_pct=base_pct
    for idx_m,off_m in ((0,0x58),(1,0x64)):
     cur_v=signed32(read(c_p+off_m)[0])
     if cur_v>0 and cur_v!=_secret_last_bps[s][idx_m]:
      _secret_base_bps[s][idx_m]=cur_v
     new_v=max(100,(_secret_base_bps[s][idx_m]*eff_pct)//100)
     put(c_p+off_m,new_v)
     _secret_last_bps[s][idx_m]=new_v
   if st_p and rec:
    # Passive Dark Vitality / Storage Vigor / Spirit Vitality / Soul Vitality (sid 7) &
    # Shadow Aura / Express Service / Hopping Rhythm / Floating Grace (sid 2).
    # Include act==13 (crouch hold / resting) so passive regen ALWAYS stacks cleanly with
    # EX3's native resting recovery instead of getting cancelled on frame 3!
    lv7=min(10,read(rec+0x54+4*7)[0])
    lv2=min(10,read(rec+0x54+4*2)[0])
    hp=signed32(read(st_p+0x18)[0]);mhp=signed32(read(st_p+0x1c)[0])
    sp=signed32(read(st_p+0x20)[0]);msp=signed32(read(st_p+0x24)[0])
    if hp>0 and ((lv7>0 and act in (0,12,13)) or (lv2>0 and act in (0,10,12,13,55,61))):
     _secret_regen_ticks[s]+=2 if act==13 else 1
     iv=max(30,130-8*(lv7+lv2//2))
     if _secret_regen_ticks[s]>=iv:
      _secret_regen_ticks[s]=0
      h_gain=max(2,(mhp*(lv7+lv2))//450) if hp<mhp else 0
      s_gain=max(2,(msp*(lv7+lv2))//350) if sp<msp else 0
      if h_gain:put(st_p+0x18,min(mhp,hp+h_gain))
      if s_gain:put(st_p+0x20,min(msp,sp+s_gain))
    else:
     _secret_regen_ticks[s]=0
   if j==14:
    # 1. Doppelganger 66 Run fix: read EX3's masked engine pad (0x4694f0) so releasing forward OR
    #    EX3 masking input at area/stage transitions stops running cleanly even while holding forward.
    pad_p=read(p+0x810)[0]
    eng_bits=call(0x4694f0,pad_p) if pad_p else bits
    pad_locked=bool(pad_p and eng_bits==0 and bits!=0)
    if act==61 and (1<=frm<=6 or locked or pad_locked):
     _secret_run_ticks[s]+=1
     facing_left=bool(u.mem_read(p+0x54c,1)[0])
     fwd_bit=2 if facing_left else 1
     if locked or pad_locked or (_secret_run_ticks[s]>=4 and (eng_bits&fwd_bit)==0):
      nxt=0 if locked else 58
      u.mem_write(p+0x60,bytes([nxt,0]));put(p+0x6c,0)
      if nxt==0:put(p+0xa0,0)
      _secret_run_ticks[s]=0
    else:
     _secret_run_ticks[s]=0
    # 2. Doppelganger Air Guard fix: keep draining guard gauge even after releasing C midair.
    if act==46 and frm==1 and (bits&64)==0 and st_p:
     gd=signed32(read(st_p+0x28)[0])
     if gd>0:put(st_p+0x28,max(0,gd-4))

   elif j==15:
    # 1. Kafra 66 Sprint fix: exit sprint loop cleanly when EX3 masks pad for area/stage transitions.
    if act==55:
     pad_p=read(p+0x810)[0]
     eng_bits=call(0x4694f0,pad_p) if pad_p else bits
     if locked or (pad_p and eng_bits==0 and bits!=0):
      u.mem_write(p+0x70,b'\x00')
      if locked:
       u.mem_write(p+0x60,bytes([0,0]));put(p+0x6c,0);put(p+0xa0,0)
    # 2. Kafra Air Guard fix: EX3 doesn't drain Kafra's guard gauge on mot 46 f02/f03; drain 4/tick like Swordman.
    if act==46 and frm in (2,3) and st_p:
     gd=signed32(read(st_p+0x28)[0])
     if gd>0:put(st_p+0x28,max(0,gd-4))
    # 3. Kafra Air Z (mot 7) & Air X (mot 8) recovery fix:
    #    Kafra's jump lasts ~2s and mot 7/8 f05 loops f04<->f05 forever until landing, freezing her
    #    in the final attack pose on whiff. After f05's 3-frame follow-through completes while airborne,
    #    transition cleanly into her native falling animation (mot 36 f05, spr 28<->29).
    if act in (7,8) and frm==5 and signed32(read(p+0x9c)[0])<0:
     _kafra_air_ticks[s]+=1
     if _kafra_air_ticks[s]>=6:
      u.mem_write(p+0x60,bytes([36,5]));put(p+0x6c,0)
      _kafra_air_ticks[s]=0
    else:
     _kafra_air_ticks[s]=0
    # 4. Kafra Dry Branch (mot 90) & Shadow Branch (mot 93):
    #    - Dry Branch throws the Dead Branch (r1) + cycles Kafra Clones & Giant Falling Blades (r2).
    #    - Shadow Branch summons TWO attacking Kafra Clones flanking rear & front (r1 + r2).
    bp=_kafra_branch_patch[s]
    if bp:
     r1_addr,r2_addr,br_off,summon_offs=bp
     if act==90 and frm==0:
      if not _kafra_branch_armed[s]:
       _kafra_branch_armed[s]=True
       chosen=summon_offs[_kafra_branch_seq[s]%4]
       _kafra_branch_seq[s]+=1
       u.mem_write(r1_addr,struct.pack('<H',br_off))
       u.mem_write(r2_addr,struct.pack('<H',chosen))
     elif act==93 and frm==0:
      if not _kafra_branch_armed[s]:
       _kafra_branch_armed[s]=True
       u.mem_write(r1_addr,struct.pack('<H',summon_offs[4]))  # Rear Attacking Kafra Clone (mot 86 @ -130)
       u.mem_write(r2_addr,struct.pack('<H',summon_offs[0]))  # Front Attacking Kafra Clone (mot 86 @ +10)
     elif act not in (90,93):
      _kafra_branch_armed[s]=False
   elif j in (16,17):
    # - Bongun unconditional X > X natural combo (with input buffer): pressing X again at any point
    #   during mot 2 (f01..f07) queues the follow-up and chains straight into Forward Heavy Palm Smash
    #   (mot 3) at f04..f07 on hit OR whiff!
    if j==16:
     x_now=bool(bits&32)
     if act==2 and not locked:
      if frm>=1 and x_now and not _bongun_x_prev[s]:_bongun_xx_buf[s]=True
      if _bongun_xx_buf[s] and 4<=frm<=7:
       _bongun_xx_buf[s]=False
       u.mem_write(p+0x60,bytes([3,0]));put(p+0x6c,0)
       act=3;frm=0
     else:
      _bongun_xx_buf[s]=False
     _bongun_x_prev[s]=x_now
     # - Bongun Double Jump auto anti-air: mirror Jump 1's authentic proximity detection box
     #   (btbl[240..248]: dx in [-10..160], dy in [-135..55]) onto Double Jump (mot 38/39 f01..f05)
     #   so Flying Dropkick (mot 68) auto-triggers on BOTH Jump 1 AND Double Jump!
     if not locked and act in (38,39) and 1<=frm<=6:
      px=signed32(read(p+0x98)[0]); py_aa=signed32(read(p+0x9c)[0])
      fl=bool(u.mem_read(p+0x54c,1)[0])
      pset_aa={q for q in ps if q}
      ep_aa=read(0x22e84ec+0x974)[0]; seen_aa=set()
      while ep_aa and ep_aa not in seen_aa:
       seen_aa.add(ep_aa)
       if ep_aa not in pset_aa and (read(ep_aa+0x28)[0]&0x12)==0x12:
        st_e=read(ep_aa+0x814)[0]
        if st_e and signed32(read(st_e+0x18)[0])>0:
         ex=signed32(read(ep_aa+0x98)[0]); ey=signed32(read(ep_aa+0x9c)[0])
         dx=(px-ex) if fl else (ex-px)
         dy=ey-py_aa
         if -10<=dx<=160 and -135<=dy<=55:
          u.mem_write(p+0x60,bytes([68,0]));put(p+0x6c,0)
          act=68;frm=0;break
       ep_aa=read(ep_aa+4)[0]
    # - Safety net: if any hitstun/air-guard/transition ever leaves y < 0 in a grounded state or with
    #   zeroed gravity (vy==0 and ay==0), restore gravity so neither character can EVER float or
    #   air-walk or sky-climb with Guard+Jump+Up!
    # - Drain Air Guard gauge cleanly if C is released midair.
    py=signed32(read(p+0x9c)[0])
    if py<0 and act in (0,10,12,13,14,27,28,35,36,37,38,39,44,45,46):
     vb=call(0x453120,p+0xb8)
     if act in (0,10,12,13,14,44,45):
      fall_f=10 if j==16 else 1
      u.mem_write(p+0x60,bytes([36,fall_f]));put(p+0x6c,0)
      if vb:
       if signed32(read(vb+4)[0])<=0:put(vb+4,300)
       if signed32(read(vb+12)[0])<=0:put(vb+12,150)
     elif vb and signed32(read(vb+4)[0])==0 and signed32(read(vb+12)[0])==0:
      put(vb+4,300); put(vb+12,150)
    if act==46 and frm==1 and (bits&64)==0 and st_p:
     gd=signed32(read(st_p+0x28)[0])
     if gd>0:put(st_p+0x28,max(0,gd-4))

 # Toggleable gameplay modifiers loaded from modifiers.ini (next to the app/exe).
 # Zero overhead when all values are at defaults (1 / 1.0).
 _MOD_DEFAULTS={
  "enemy_count":1,
  "enemy_hp":1.0,
  "mvp_hp":1.0,
  "enemy_damage":1.0,
  "player_damage":1.0,
  "exp_rate":1.0,
  "max_active_enemies":48,
 }
 _MOD_TEMPLATE="""# RBO EX3 Gameplay Modifiers (edit before opening the game or before entering a stage)
# Leave values at 1 / 1.0 for standard unmodified gameplay.
[Modifiers]
enemy_count = 1
enemy_hp = 1.0
mvp_hp = 1.0
enemy_damage = 1.0
player_damage = 1.0
exp_rate = 1.0
max_active_enemies = 48
"""
 _mods=dict(_MOD_DEFAULTS)
 _mod_spawn_hooked=[False]
 _mod_replaying=[False]
 _mod_spawn_q=[]
 _mod_scaled_enemies={}
 _mod_enemy_bps={}
 _mod_player_base_bps=[[10000,10000],[10000,10000],[10000,10000]]
 _mod_player_last_bps=[[0,0],[0,0],[0,0]]
 _mod_player_exp=[None,None,None]
 # Known RBO / EX1-EX3 Boss & MVP character IDs (fallback: any enemy with base MaxHP >= 8000).
 _MVP_BOSS_CIDS={16,22,31,32,37,43,45,48,50,51,57,61,62,63,68,72,73,74,80,82,85,87,90,95,97,100,105,110,117,118,120,122,125}
 _NON_COMBAT_CIDS={0,1,2,3,4,5,6,7,8,9,10,11,12,13}

 def _modifiers_ini_path():
  env_p=os.getenv("EX3_MODIFIERS","").strip()
  if env_p:return Path(env_p)
  if os.getenv("EX3_TEST_MUTE"):return None
  cand=_recomp_root/"modifiers.ini"
  if cand.is_file():return cand
  return cand

 def _load_modifiers():
  import configparser
  _mods.clear(); _mods.update(_MOD_DEFAULTS)
  p=_modifiers_ini_path()
  if p is None:return _mods
  if not p.is_file():
   if interactive:
    try:p.write_text(_MOD_TEMPLATE,encoding="utf-8")
    except OSError:
     try:
      p=_work_root/"modifiers.ini"
      if not p.is_file():p.write_text(_MOD_TEMPLATE,encoding="utf-8")
     except OSError:return _mods
   else:return _mods
  try:
   cp=configparser.ConfigParser(inline_comment_prefixes=(';', '#'))
   cp.read(p,encoding="utf-8")
   sec=cp["Modifiers"] if "Modifiers" in cp else {}
   def _get_int(k,lo,hi,dft):
    try:return max(lo,min(hi,int(float(str(sec.get(k,dft)).strip()))))
    except Exception:return dft
   def _get_flt(k,lo,hi,dft):
    try:return max(lo,min(hi,float(str(sec.get(k,dft)).strip())))
    except Exception:return dft
   _mods["enemy_count"]=_get_int("enemy_count",1,5,1)
   _mods["enemy_hp"]=_get_flt("enemy_hp",0.1,20.0,1.0)
   _mods["mvp_hp"]=_get_flt("mvp_hp",0.1,20.0,1.0)
   _mods["enemy_damage"]=_get_flt("enemy_damage",0.1,10.0,1.0)
   _mods["player_damage"]=_get_flt("player_damage",0.1,10.0,1.0)
   _mods["exp_rate"]=_get_flt("exp_rate",0.1,10.0,1.0)
   _mods["max_active_enemies"]=_get_int("max_active_enemies",16,120,48)
  except Exception as err:
   print("modifiers: failed to parse",p,err)
  active={k:v for k,v in _mods.items() if v!=_MOD_DEFAULTS[k]}
  if active:
   print("modifiers active:",active,flush=True)
  return _mods

 def _on_spawn_425170(uc,pc,sz,usr):
  if _mod_replaying[0] or _mods["enemy_count"]<=1:return
  if read(0xadeafc)[0] or read(0xadff7c)[0]:return
  args=read(reg(UC_X86_REG_ESP)+4,13)
  _mod_spawn_q.append((1,args))

 def _on_spawn_4252e0(uc,pc,sz,usr):
  if _mod_replaying[0] or _mods["enemy_count"]<=1:return
  if read(0xadeafc)[0] or read(0xadff7c)[0]:return
  args=read(reg(UC_X86_REG_ESP)+4,12)
  # Only duplicate regular enemies (arg0==2, arg1==3); never NPCs/props (arg0==5, arg1==4).
  if args[0]==2 and args[1]==3:
   _mod_spawn_q.append((2,args))

 def _reset_battle_modifiers():
  _load_modifiers()
  _mod_spawn_q.clear()
  _mod_scaled_enemies.clear()
  _mod_enemy_bps.clear()
  _mod_player_base_bps[:]=[[10000,10000],[10000,10000],[10000,10000]]
  _mod_player_last_bps[:]=[[0,0],[0,0],[0,0]]
  _mod_player_exp[:]=[None,None,None]
  if _mods["enemy_count"]>1 and not _mod_spawn_hooked[0]:
   u.hook_add(UC_HOOK_CODE,_on_spawn_425170,begin=0x425170,end=0x425170)
   u.hook_add(UC_HOOK_CODE,_on_spawn_4252e0,begin=0x4252e0,end=0x4252e0)
   _mod_spawn_hooked[0]=True

 def _tick_battle_modifiers():
  ec=_mods["enemy_count"]
  ehp=_mods["enemy_hp"]
  mhp_mul=_mods["mvp_hp"]
  edmg=_mods["enemy_damage"]
  pdmg=_mods["player_damage"]
  expr=_mods["exp_rate"]
  if ec==1 and abs(ehp-1.0)<1e-4 and abs(mhp_mul-1.0)<1e-4 and abs(edmg-1.0)<1e-4 and abs(pdmg-1.0)<1e-4 and abs(expr-1.0)<1e-4:
   return
  ps=read(0xadff5c,3)
  pset={p for p in ps if p}
  # 1. Replay regular enemy spawns when enemy_count > 1 (respecting max_active_enemies FPS cap
  #    and skipping bosses/MVPs, NPCs/props, and cutscenes).
  if _mod_spawn_q and ec>1:
   q=list(_mod_spawn_q); _mod_spawn_q.clear()
   if not read(0xadeafc)[0] and not read(0xadff7c)[0]:
    # Snapshot current enemy actors & active combat count.
    active_cnt=0
    cid_sample={}
    ep=read(0x22e84ec+0x974)[0]; seen=set()
    while ep and ep not in seen:
     seen.add(ep)
     if ep not in pset:
      st=read(ep+0x814)[0]
      if st and signed32(read(st+0x18)[0])>0 and (read(ep+0x28)[0]&0x12)==0x12:
       active_cnt+=1
       ecid=read(ep+0x34)[0]
       if ecid not in cid_sample:
        cid_sample[ecid]=(signed32(read(st+0x1c)[0]),read(ep+0x28)[0])
     ep=read(ep+4)[0]
    cap=_mods["max_active_enemies"]
    _mod_replaying[0]=True
    try:
     for kind,args in q:
      if active_cnt>=cap:break
      cid=args[3] if kind==1 else args[4]
      if cid in _MVP_BOSS_CIDS or cid in _NON_COMBAT_CIDS:continue
      samp=cid_sample.get(cid)
      if samp is not None:
       s_mhp,s_f28=samp
       orig_mhp=_mod_scaled_enemies.get(cid,s_mhp)
       if s_mhp<=0 or s_mhp>=8000 or (s_f28&0x12)!=0x12:continue
      for k in range(1,ec):
       if active_cnt>=cap:break
       dx=(1 if (k&1) else -1)*(36*((k+1)//2))
       nargs=list(args)
       if kind==1:
        # Find an unused enemy AI slot (0..31 in 0xaad560) so we never clobber an active enemy slot.
        fs=None
        for cand_s in range(32):
         if read(0xaad560+4*cand_s)[0]==0:fs=cand_s;break
        if fs is None:break
        nargs[0]=fs
        nargs[5]=max(0x40,signed32(args[5])+dx)&0xffffffff
        extra=call(0x425170,*nargs)
       else:
        nargs[6]=max(0x40,signed32(args[6])+dx)&0xffffffff
        extra=call(0x4252e0,*nargs)
       if extra:
        call(0x447790,extra)
        active_cnt+=1
    except Exception as err:
     print("modifiers: spawn duplicate skipped",err)
    finally:
     _mod_replaying[0]=False
  # 2. Scale enemy & MVP HP and enemy outgoing damage.
  if abs(ehp-1.0)>1e-4 or abs(mhp_mul-1.0)>1e-4 or abs(edmg-1.0)>1e-4:
   ep=read(0x22e84ec+0x974)[0]; seen=set()
   live_enemies=set()
   while ep and ep not in seen:
    seen.add(ep)
    if ep not in pset:
     st=read(ep+0x814)[0]
     if st and (read(ep+0x28)[0]&0x12)==0x12:
      mhp_now=signed32(read(st+0x1c)[0])
      if mhp_now>0:
       live_enemies.add(ep)
       if ep not in _mod_scaled_enemies:
        ecid=read(ep+0x34)[0]
        is_mvp=(ecid in _MVP_BOSS_CIDS) or (mhp_now>=8000) or bool(read(0x256b798)[0])
        hmul=mhp_mul if is_mvp else ehp
        if abs(hmul-1.0)>1e-4:
         nmhp=max(1,int(round(mhp_now*hmul)))
         chp=signed32(read(st+0x18)[0])
         nhp=max(1,int(round(chp*hmul))) if chp>0 else chp
         put(st+0x1c,nmhp); put(st+0x18,min(nmhp,nhp))
        _mod_scaled_enemies[ep]=(st,mhp_now,is_mvp)
       if abs(edmg-1.0)>1e-4:
        c_p=read(ep+0x81c)[0]
        if c_p:
         base_pair,last_pair=_mod_enemy_bps.get(ep,([10000,10000],[0,0]))
         for idx_m,off_m in ((0,0x58),(1,0x64)):
          cv=signed32(read(c_p+off_m)[0])
          if cv>0 and cv!=last_pair[idx_m]:base_pair[idx_m]=cv
          nv=max(100,int(round(base_pair[idx_m]*edmg)))
          put(c_p+off_m,nv); last_pair[idx_m]=nv
         _mod_enemy_bps[ep]=(base_pair,last_pair)
    ep=read(ep+4)[0]
   if len(_mod_scaled_enemies)>len(live_enemies)+32:
    for k in list(_mod_scaled_enemies):
     if k not in live_enemies:
      _mod_scaled_enemies.pop(k,None); _mod_enemy_bps.pop(k,None)
  # 3. Scale player outgoing damage (for both standard & secret jobs, preserving buffs/mastery).
  if abs(pdmg-1.0)>1e-4:
   for s,p in enumerate(ps):
    if not p:continue
    c_p=read(p+0x81c)[0]
    if not c_p:continue
    for idx_m,off_m in ((0,0x58),(1,0x64)):
     cv=signed32(read(c_p+off_m)[0])
     if cv>0 and cv!=_mod_player_last_bps[s][idx_m]:
      _mod_player_base_bps[s][idx_m]=cv
     nv=max(100,int(round(_mod_player_base_bps[s][idx_m]*pdmg)))
     put(c_p+off_m,nv)
     _mod_player_last_bps[s][idx_m]=nv
     if _active_ui_jobs[s] in ex3ui.data.SECRET_JOBS:
      _secret_last_bps[s][idx_m]=nv
  # 4. Scale player EXP gains (monitor rpg_p + 0x0c delta).
  if abs(expr-1.0)>1e-4:
   for s,p in enumerate(ps):
    if not p:
     _mod_player_exp[s]=None;continue
    rpg=read(p+0x818)[0]
    if not rpg:continue
    lv=signed32(read(rpg+0x08)[0])
    cur_exp=signed32(read(rpg+0x0c)[0])
    prev=_mod_player_exp[s]
    if prev is not None and lv==prev[0] and cur_exp>prev[1]:
     delta=cur_exp-prev[1]
     bonus=int(round(delta*(expr-1.0)))
     if bonus!=0:
      new_exp=max(0,cur_exp+bonus)
      put(rpg+0x0c,new_exp)
      cur_exp=new_exp
    _mod_player_exp[s]=(lv,cur_exp)

 def draw_modern_party_cards_hud():
  global _hud_tex_ver
  if read(0xadeafc)[0] or read(0xadff7c)[0]:return
  alpha=(read(0x2569798)[0]*read(0x256b924)[0])//255
  if alpha<=0 or read(0x4b7e48)[0]>9900:return
  hud_y=signed32(read(0x256979c)[0])
  ps=read(0xadff5c,3)
  card_xs=(0,213,426)
  col=(alpha<<24)|0x00ffffff
  for i,p in enumerate(ps):
   tkey=0xf0ffff01+i
   if p:
    st=read(p+0x814)[0]
    rpg=read(p+0x818)[0]
    lv=read(rpg+0x08)[0] if rpg else 1
    hp=signed32(read(st+0x18)[0]) if st else 0
    max_hp=max(1,signed32(read(st+0x1c)[0])) if st else 1
    sp=signed32(read(st+0x20)[0]) if st else 0
    max_sp=max(1,signed32(read(st+0x24)[0])) if st else 1
    meta=_hud_card_meta.get((i,p))
    if meta is None:
     try:
      ridx=call(0x456790,i)
      rec=call(0x4562e0,ridx if ridx<30 else i)
      if i<len(_active_ui_jobs) and _active_ui_jobs[i] in ex3ui.data.JOBS:
       cls=_active_ui_jobs[i]
      else:
       cls=read(rec)[0]
      raw=bytes(u.mem_read(rec+4,16)).split(b'\0',1)[0]
      import unicodedata as _ud
      nm=_ud.normalize('NFKC',raw.decode('cp932','replace')).strip() or f'Player{i+1}'
      if cls in ex3ui.data.JOBS:jb=ex3ui.data.class_label(cls)
      elif cls in (0,1):jb='Novice M' if cls==0 else 'Novice F'
      else:jb=''
     except Exception:
      nm,jb=f'Player{i+1}',''
     meta=(nm,jb)
     if len(_hud_card_meta)>12:_hud_card_meta.clear()
     _hud_card_meta[(i,p)]=meta
    nm,jb=meta
    elim=bool(life_state["active"] and life_state["eliminated"][i])
    lives=(0 if elim else (1+life_state["respawns"][i])) if life_state["active"] else None
    ckey=(True,nm,jb,lv,hp,max_hp,sp,max_sp,lives,elim)
    prev=_hud_card_cache[i]
    if prev is None or prev[0]!=ckey:
     lw,lh,tw,th,bgra=ex3ui.hud.render_player_card(i,nm,jb,lv,hp,max_hp,sp,max_sp,lives=lives,eliminated=elim)
     ptr=c.cast(c.c_char_p(bgra),c.c_void_p).value
     hud_textures[tkey]=(tw,th,bgra,ptr)
     _hud_card_cache[i]=(ckey,lw,lh)
     _hud_tex_ver+=1
    else:
     lw,lh=prev[1],prev[2]
   else:
    ckey=(False,)
    prev=_hud_card_cache[i]
    if prev is None or prev[0]!=ckey:
     lw,lh,tw,th,bgra=ex3ui.hud.render_empty_card(i)
     ptr=c.cast(c.c_char_p(bgra),c.c_void_p).value
     hud_textures[tkey]=(tw,th,bgra,ptr)
     _hud_card_cache[i]=(ckey,lw,lh)
     _hud_tex_ver+=1
    else:
     lw,lh=prev[1],prev[2]
   emit_hud_quad(card_xs[i]+1.0,16.5+hud_y,float(lw),float(lh),tkey,col,0.0,0.0,1.0,1.0)
  # Layer 0x19 prepends, so emitting the airy frosted top-strip last draws it BEHIND Stage/Area/Time/Zeny.
  line_col=(int(alpha*0.42)<<24)|0x00bcd6f2
  emit_hud_quad(0.0,15.0+hud_y,640.0,1.0,0,line_col)
  strip_col=(int(alpha*0.38)<<24)|0x00283c58
  emit_hud_quad(0.0,float(hud_y),640.0,16.0,0,strip_col)
 def draw_modern_fps_hud():
  global _hud_tex_ver
  if read(0xadeafc)[0] or read(0xadff7c)[0]:return
  alpha=(read(0x2569798)[0]*read(0x256b924)[0])//255
  if alpha<=0 or read(0x4b7e48)[0]>9900:return
  hud_y=signed32(read(0x256979c)[0])
  fps_val=_battle_fps[0]
  tkey=0xf0ffff18
  prev=_hud_fps_cache[0]
  if prev is None or prev[0]!=fps_val:
   lw,lh,tw,th,bgra=ex3ui.hud.render_fps_pill(fps_val)
   ptr=c.cast(c.c_char_p(bgra),c.c_void_p).value
   hud_textures[tkey]=(tw,th,bgra,ptr)
   _hud_fps_cache[0]=(fps_val,lw,lh)
   _hud_tex_ver+=1
  else:
   lw,lh=prev[1],prev[2]
  emit_hud_quad(3.0,1.5+hud_y,float(lw),float(lh),tkey,(alpha<<24)|0x00ffffff,0.0,0.0,1.0,1.0)
 def draw_modern_dps_hud():
  global _hud_tex_ver
  active_slots=set()
  if read(0xadeafc)[0] or read(0xadff7c)[0]:return active_slots
  base_alpha=(read(0x2569798)[0]*read(0x256b924)[0])//255
  if base_alpha<=0 or read(0x4b7e48)[0]>9900:return active_slots
  hud_y=signed32(read(0x256979c)[0])
  card_xs=(0,213,426)
  node=read(0x256b940)[0]
  steps=0
  while node and steps<8:
   steps+=1
   nxt=read(node)[0]
   n_alpha=read(node+0x44)[0]
   if n_alpha>0:
    a=(n_alpha*base_alpha)//255
    if a>0:
     dps=read(node+0x18)[0]
     nx=signed32(read(node+0x1c)[0])
     slot=0 if nx<160 else (1 if nx<380 else 2)
     active_slots.add(slot)
     tkey=0xf0ffff11+slot
     prev=_hud_dps_cache[slot]
     if prev is None or prev[0]!=dps:
      lw,lh,tw,th,bgra=ex3ui.hud.render_dps_pill(dps)
      ptr=c.cast(c.c_char_p(bgra),c.c_void_p).value
      hud_textures[tkey]=(tw,th,bgra,ptr)
      _hud_dps_cache[slot]=(dps,lw,lh)
      _hud_tex_ver+=1
     else:
      lw,lh=prev[1],prev[2]
     emit_hud_quad(card_xs[slot]+3.0,56.5+hud_y,float(lw),float(lh),tkey,(a<<24)|0x00ffffff,0.0,0.0,1.0,1.0)
   node=nxt
  return active_slots
 def draw_modern_gem_hud():
  global _hud_tex_ver
  active_slots=set()
  if read(0xadeafc)[0] or read(0xadff7c)[0]:return active_slots
  base_alpha=(read(0x2569798)[0]*read(0x256b924)[0])//255
  if base_alpha<=0 or read(0x4b7e48)[0]>9900:return active_slots
  hud_y=signed32(read(0x256979c)[0])
  card_xs=(0,213,426)
  for slot in range(3):
   base=0x2563d38+slot*0x60
   state,icon_id,val_ptr,cached_val=read(base,4)
   if state==6 or icon_id not in (0x13,0x14):continue
   # Modern UI places DMG/s on the left and Gemstone on the right, so keep the
   # gemstone visible even while EX3 fades slot_alpha (base+0x34) for DMG/s.
   a=base_alpha
   if a<=0:continue
   cnt=signed32(read(val_ptr)[0]) if val_ptr else signed32(cached_val)
   active_slots.add(slot)
   tkey=0xf0ffff14+slot
   gkey=(icon_id,cnt)
   prev=_hud_gem_cache[slot]
   if prev is None or prev[0]!=gkey:
    lw,lh,tw,th,bgra=ex3ui.hud.render_gem_pill(icon_id,cnt)
    ptr=c.cast(c.c_char_p(bgra),c.c_void_p).value
    hud_textures[tkey]=(tw,th,bgra,ptr)
    _hud_gem_cache[slot]=(gkey,lw,lh)
    _hud_tex_ver+=1
   else:
    lw,lh=prev[1],prev[2]
   emit_hud_quad(card_xs[slot]+209.0-float(lw),56.5+hud_y,float(lw),float(lh),tkey,(a<<24)|0x00ffffff,0.0,0.0,1.0,1.0)
  return active_slots
 def _native_gem_hud_hook(uc,pc,size,user):
  # Suppress native FUN_00472930 in Modern UI (avoids double-drawing behind our HD pill),
  # and in Original UI fix single-digit (<10) count overlap inside the 16px gemstone icon.
  sp=reg(UC_X86_REG_ESP)
  ret,param_1=read(sp,2)
  if ui_style!='modern':
   sys_tex=read(0x256b654)[0]
   hud_y=signed32(read(0x256979c)[0])
   if sys_tex and param_1>0:
    for slot in range(3):
     base=0x2563d38+slot*0x60
     state,icon_id,val_ptr,cached_val=read(base,4)
     if state==6 or icon_id==0xffffffff:continue
     slot_alpha=read(base+0x34)[0]
     num_alpha=read(base+0x4c)[0]
     a_icon=(slot_alpha*param_1)//255
     if a_icon<=0:continue
     cx,cy=read(0x49d178+slot*8,2)
     iy=cy+0x24+hud_y
     # Draw digits starting at cx+0xa1 (1px clear of the 16px icon at cx+0x90..0xa0).
     a_num=(num_alpha*a_icon)//255
     if a_num>0:
      cnt=max(0,signed32(read(val_ptr)[0]) if val_ptr else signed32(cached_val))
      dx=float(cx+0xa1)
      dy=float(iy+6)
      col_n=(a_num<<24)|0x00ffffff
      for ch in str(cnt):
       di=ord(ch)-48
       u0,v0,du,dv=struct.unpack('<4f',u.mem_read(0x49ee90+di*40,16))
       emit_hud_quad(dx-0.5,dy-0.5,8.0,8.0,sys_tex,col_n,u0,v0,u0+du,v0+dv)
       dx+=7.0
     if icon_id<0x20:
      u0,v0,du,dv=struct.unpack('<4f',u.mem_read(0x49f570+icon_id*40,16))
      emit_hud_quad(float(cx+0x90)-0.5,float(iy)-0.5,16.0,16.0,sys_tex,(a_icon<<24)|0x00ffffff,u0,v0,u0+du,v0+dv)
  setreg(UC_X86_REG_ESP,sp+4)
  setreg(UC_X86_REG_EIP,ret)
 u.hook_add(UC_HOOK_CODE,_native_gem_hud_hook,begin=0x472930,end=0x472930)
 # The render passes are all void, no-argument guest routines. Return
 # directly to the next pass, leaving the simulation calls independent.
 draw_returns=struct.pack('<'+'I'*len(draw_functions),*draw_functions[1:],end)
 draw_functions_modern=[fn for fn in draw_functions if fn not in (0x474d40,0x470090)]
 draw_returns_modern=struct.pack('<'+'I'*len(draw_functions_modern),*draw_functions_modern[1:],end)
 def submit_passes():
  global _hud_tex_ver
  if ui_style=='modern':restyle_skill_bubbles()
  sp=stack-512
  dr=draw_returns_modern if ui_style=='modern' else draw_returns
  u.mem_write(sp,dr)
  setreg(UC_X86_REG_ESP,sp)
  saved_dps=read(0x256b940)[0] if ui_style=='modern' else 0
  if saved_dps:put(0x256b940,0)
  try:
   u.emu_start(draw_functions[0],end)
   assert reg(UC_X86_REG_EIP)==end and reg(UC_X86_REG_ESP)==sp+len(dr)
  finally:
   if saved_dps:put(0x256b940,saved_dps)
  if ui_style=='modern':
   draw_modern_fps_hud()
   draw_modern_party_cards_hud()
   sub_slots=draw_modern_dps_hud()|draw_modern_gem_hud()
   draw_party_buff_timers_hud(sub_slots)
  else:
   draw_party_lives_hud()
 tex_table=None
 def battle_frame(scale=1):
  submit_passes()
  return draw_queue(scale=scale)
 def draw_queue(dest=None,clear=True,scale=1,menu=True):
  global batch_slab,tex_table,_tex_table_ver
  # Guest surfaces and transitions are always 640x480. Only the final
  # battle pass may use the independent high resolution framebuffer.
  if scale==2:
   assert dest is None
   dest=hd_buf
  elif dest is None:dest=frame_buf
  use_par_clear=bool(clear and ((scale==2 and _draw_batch_hd_clear is not None) or (scale!=2 and _draw_batch_clear is not None)))
  if clear and not use_par_clear:c.memset(dest,0,len(dest))
  size=read(0x4b7e48)[0]*268
  assert size<=2680000
  tri_count=min(read(0x80473c)[0],50)
  quad2_count=min(read(0x4b7e40)[0],(0x4d7e08-0x4b91d8)//252)
  state_count=min(read(0x4b7e44)[0],2000)
  toggle_count=min(read(0x7662c8)[0],100)
  _native_ram=u._ram_base if getattr(u,'is_native',False) else 0
  if _native_ram:
   if menu:heads_ptr=_native_ram+0x7662d0
   else:
    heads=u.mem_read(0x7662d0,3072)
    for layer in range(16):heads[layer*12:layer*12+4]=bytes(4)
    heads_ptr=c.addressof(c.c_char.from_buffer(heads))
  else:
   quads=u.mem_read(0x4d7e08,size) if size else bytearray()
   tris=u.mem_read(0x4b7e50,tri_count*100) if tri_count else bytearray()
   quad2=u.mem_read(0x4b91d8,quad2_count*252) if quad2_count else bytearray()
   state=u.mem_read(0x4a6500,state_count*36) if state_count else bytearray()
   toggle=u.mem_read(0x803dc0,toggle_count*24) if toggle_count else bytearray()
   heads=u.mem_read(0x7662d0,3072)
   if not menu:
    for layer in range(16):heads[layer*12:layer*12+4]=bytes(4)
  # Every release, blit and unlock removes its cached texture. Rebuild
  # before drawing whenever any current surface is missing from the cache.
  if tex_table is None or len(textures_live)!=len(surfs) or len(tex_table)!=len(surfs)+len(hud_textures)+len(_lobby_bgra_textures) or _tex_table_ver!=_hud_tex_ver:
   table=[]
   for key,d in surfs.items():
    ov=hud_overrides.get(key)
    if ov is not None:
     if key not in textures_live or not textures_live[key]:
      textures_live[key]=b''
      addresses[key]=ov[3]
     table.append(Tex(ov[3],ov[0],ov[1],key&0xffffffff))
     continue
    if key not in textures_live or not textures_live[key]:
     nbytes=d[2]*d[4]
     if _native_ram and _has_any_alpha is not None and d[4]==d[3]*4 and nbytes>0:
      sptr=_native_ram+(d[9]&0xffffffff)
      if _has_any_alpha(sptr,nbytes):
       textures_live[key]=True
       addresses[key]=sptr
      else:
       raw=bytes(u.mem_read(d[9],nbytes))
       buf=c.create_string_buffer(raw)
       if raster.coverIfClear(buf,len(raw)):raw=bytes(buf.raw)
       textures_live[key]=raw
       addresses[key]=c.cast(c.c_char_p(textures_live[key]),c.c_void_p).value
     else:
      raw=bytes(u.mem_read(d[9],nbytes))
      # Sheets that already have alpha (the battle HUD) must be left alone.
      # A panel whose alpha is still 0 keeps its art in the color channel.
      if raw and not any(raw[3+i*4] for i in range(min(48,len(raw)//4))):
       buf=c.create_string_buffer(raw)
       if raster.coverIfClear(buf,len(raw)):raw=bytes(buf.raw)
      textures_live[key]=raw
      addresses[key]=c.cast(c.c_char_p(textures_live[key]),c.c_void_p).value
    table.append(Tex(addresses[key],d[3],d[2],key&0xffffffff))
   for hkey,(hw,hh,_hraw,hptr) in hud_textures.items():
    table.append(Tex(hptr,hw,hh,hkey&0xffffffff))
   for lkey,(lw,lh,_lraw,lptr) in _lobby_bgra_textures.items():
    if lkey not in surfs:
     table.append(Tex(lptr,lw,lh,lkey&0xffffffff))
   table.sort(key=lambda item:item.key)
   tex_table=(Tex*len(table))(*table)
   _tex_table_ver=_hud_tex_ver
  tex=tex_table
  need=max(1,size//268+tri_count+quad2_count+state_count+toggle_count)
  if need*strip_pack.size>len(batch_slab):batch_slab=c.create_string_buffer(need*strip_pack.size)
  root=read(0x766ec4)[0]
  if _native_ram:
   count=raster.buildBatch(_native_ram+0x4d7e08 if size else None,0x4d7e08,size,heads_ptr,0x7662d0,3072,_native_ram+0x4b7e50 if tri_count else None,0x4b7e50,tri_count*100,_native_ram+0x4b91d8 if quad2_count else None,0x4b91d8,quad2_count*252,_native_ram+0x4a6500 if state_count else None,0x4a6500,state_count*36,_native_ram+0x803dc0 if toggle_count else None,0x803dc0,toggle_count*24,0x766ec4,tex,len(tex),batch_slab,need) if size or tri_count or quad2_count or root else 0
  else:
   def view(buf):
    return None if not buf else c.addressof(c.c_char.from_buffer(buf))
   count=raster.buildBatch(view(quads),0x4d7e08,size,view(heads),0x7662d0,3072,view(tris),0x4b7e50,len(tris),view(quad2),0x4b91d8,len(quad2),view(state),0x4a6500,len(state),view(toggle),0x803dc0,len(toggle),0x766ec4,tex,len(tex),batch_slab,need) if size or tri_count or quad2_count or root else 0
  if use_par_clear:
   draw=_draw_batch_hd_clear if scale==2 else _draw_batch_clear
  else:
   draw=raster.drawBatchHD if scale==2 else raster.drawBatch
  return dest,draw(dest,batch_slab,count)

 scene_submissions=[]
 def submit_scene(uc,pc,size,user):
  # The game submits its own queue during area changes, outside battle_frame.
  # Presenting here as well as on the display clock burst the wipe and stalled
  # the part load on a full software frame. The back buffer is still filled so
  # the original capture (BltFast) sees this submission. A fully opaque black
  # wipe is already a solid frame, so the load does not redraw the whole scene.
  sp=reg(UC_X86_REG_ESP)
  ret,head,flags=read(sp,3)
  assert head==0x766ec4
  fade=read(0x255fa28)[0]
  alpha,red,green,blue=read(0x255fa4c)[0],read(0x255fa40)[0],read(0x255fa44)[0],read(0x255fa48)[0]
  if fade and alpha>=255 and not (red|green|blue):
   if _tavern_hd_render[0]:
    c.memset(hd_buf,0,len(hd_buf))
    image=None
   else:
    c.memset(frame_buf,0,len(frame_buf))
    image=frame_buf
  elif _tavern_hd_render[0]:
   draw_queue(scale=2,menu=not _tavern_hide_menu[0])
   image=None
  else:image,_=draw_queue(menu=not _tavern_hide_menu[0])
  if image is not None:
   back=read(0xa33ab8)[0]
   u.mem_write(surfs[back][9],image.raw)
  scene_submissions.append(head)
  setreg(UC_X86_REG_EAX,1);setreg(UC_X86_REG_ESP,sp+4);setreg(UC_X86_REG_EIP,ret)
 u.hook_add(UC_HOOK_CODE,submit_scene,begin=0x413d40,end=0x413d40)
 def arm_view():
  # The lobby transform reads the view matrix. Leave it in place for the later graphics init.
  if read(0xa2edc0)[0]==0x804fc8:return
  d3d=gate+0x7000;vt=d3d+4
  put(d3d,vt)
  for i in range(64):put(vt+4*i,bind(f'd3d{i*4:x}'))
  put(0xa2ef28,d3d)
  for ctor in (0x40fce0,0x413000,0x4130b0,0x413160):call(ctor)
  call(0x4154c0)
  put(0xa2edc0,0x804fc8)
 records_loaded=[False]
 def init_records():
  if records_loaded[0]:return
  records_loaded[0]=True
  call(0x434ae0)
  if not read(0xadeb44)[0]:call(0x435750)
  if not read(0xbc7bb8)[0]:call(0x434f10)
  call(0x434320)
 def ensure_title_engine():
  arm_view()
  call(0x4373a0,0xffffffff);call(0x4373d0,0xffffffff);call(0x437350,2,0x78)
  if call(0x4104d0)!=1:raise OSError('texture formats')
  if read(0xbc7be8)[0]==0 and call(0x43a6d0)!=1:raise OSError('fonts')
  call(0x424ff0);call(0x443580)
  if read(0xbd349c)[0]==0 and call(0x444e10)!=1:raise OSError('actors')
  if read(0xb07958)[0]==0 and call(0x435ae0)!=1:raise OSError('map names')
  if not read(0x2553b14)[0] and call(0x43acf0)!=1:raise OSError('characters')
  if not read(0x25109c0)[0] and call(0x455770)!=1:raise OSError('skills')
  if not read(0x251fcc4)[0]:call(0x4624b0)
  init_records()
 def step_sound_fades():
  sound=read(0x251fd38)[0]
  if sound:
   for ch in (0x14,0x15):call(0x466ab0,sound+ch*0x20)
 def reset_title_screen():
  window.stopCue(-2);window.stopCue(-1)
  put(0x255fa28,0);put(0x255fa4c,0)
  put(0x256bcd8,1234);put(0x256bcbc,1235)
  put(0x256bc88,255,255,255);put(0x256bcb8,0);put(0x256bcb4,1)
  put(0x256bd30,0);put(0x256bca8,0);put(0x256bc78,0);put(0x256bd10,0)
  call(0x477010);call(0x476e70,0x4a08a8,1,1024,512)
  put(gate+0x8014,0);put(gate+0x8050,0)
  for slot in (1,2):put(gate+0x8050+4*slot,0);put(gate+0x8014+16*slot,0)
  call(0x438380);call(0x4383a0)
 def run_title_utility():
  ensure_title_engine()
  saved_cam=read(0xa2ed64,3)
  window.stopCue(-2);window.stopCue(-1)
  put(0x256bcbc,0)
  put(0xbc91a4,8);call(0x437380,1);put(0xbc91a0,8)
  window.caption(b"Utility   |   Z advances   |   X returns to title")
  try:
   if call(0x4578d0)!=1 or call(0x457940,0)!=1 or call(0x457ad0)!=1:raise OSError('utility setup')
  except Exception as error:
   put(0xa2ed64,*saved_cam)
   if os.getenv("EX3_TEST_MUTE"):raise
   print("utility did not open",error)
   return
  try:
   wait_rel=True
   step=0
   while True:
    t0=time.monotonic()
    key=window.pollKeys()
    if key<0:save_temp.cleanup();raise SystemExit(0)
    if key&0x40000:time.sleep(0.016);continue
    if key&0x10000:key=(key&~0x10000)|32
    key&=~0x20000
    if wait_rel:
     wait_rel=bool(key&0x3f)
     key=0
    put(gate+0x8014,key);put(gate+0x8050,key)
    for slot in (1,2):put(gate+0x8050+4*slot,0);put(gate+0x8014+16*slot,0)
    code=call(0x457bc0)&255
    step_sound_fades()
    c.memset(frame_buf,0,len(frame_buf))
    call(0x458210)
    window.present(frame_buf)
    step+=1
    if code==0:save_temp.cleanup();raise SystemExit(0)
    if code==2:break
    if code==3:
     call(0x457a30,0)
     if call(0x4578d0)!=1 or call(0x457940,0)!=1 or call(0x457ad0)!=1:break
    time.sleep(max(0,t0+1/60-time.monotonic()))
  finally:
   call(0x457a30,0)
   put(0xa2ed64,*saved_cam)
 def run_replay_battle():
  window.stopCue(-2);window.stopCue(-1)
  put(0xbc91a4,0);call(0x437380,1);put(0xbc91a0,0)
  if call(0x43bd00)!=1 or call(0x46c1c0)!=1 or call(0x43be20,0)!=1:
   call(0x43bec0,0)
   return 7
  call(0x43bea0)
  window.caption(b"Replay   |   Z or X exits replay")
  wait_rel=True
  res=1
  try:
   deadline=time.monotonic()
   while True:
    key=window.pollKeys()
    if key<0:save_temp.cleanup();raise SystemExit(0)
    if key&0x40000:time.sleep(0.016);deadline=time.monotonic();continue
    if key&0x10000:key=(key&~0x10000)|32
    key&=~0x20000
    if wait_rel:
     wait_rel=bool(key&0x3f)
     key=0
    put(gate+0x8050,key);put(gate+0x8014,key)
    for slot in (1,2):put(gate+0x8050+4*slot,0);put(gate+0x8014+16*slot,0)
    res=call(0x43c170)&255
    if res==1:res=call(0x43c170)&255
    step_sound_fades()
    if res!=1:break
    replay_scale=window.battleScale()
    replay_buf,_=battle_frame(replay_scale)
    window.presentSized(replay_buf,replay_scale)
    now=time.monotonic()
    deadline=max(deadline+1/60,now-1/240)
    time.sleep(max(0,deadline-time.monotonic()))
  finally:
   call(0x43bec0,0)
  return res
 def sync_ranking_characters(clear=False):
  for i in range(1,30):
   p=save_root/f'chr_data{i:02d}.sv4'
   if p.exists():p.unlink()
  if clear:return
  src=work/('test-characters-'+str(os.getppid())) if (os.getenv("EX3_TEST_MUTE") and os.getenv("EX3_SAVE_TEST")) else (work/'characters')
  if not src.is_dir():return
  idx=1
  for p in sorted(src.glob('class-*.sv4')):
   if idx>=30:break
   try:
    blob=p.read_bytes()
    if len(blob)==0x66c:
     (save_root/f'chr_data{idx:02d}.sv4').write_bytes(blob)
     idx+=1
   except OSError:pass
 def run_title_ranking():
  ensure_title_engine()
  saved_cam=read(0xa2ed64,3)
  sync_ranking_characters()
  try:
   while True:
    window.stopCue(-2);window.stopCue(-1)
    put(0x256bcbc,0)
    if read(0xb29688)[0]==0:call(0x433f10)
    if read(0xadfd84)[0]==0:call(0x433f60)
    put(0xbc91a4,0x0d);call(0x437380,1);put(0xbc91a0,0x0d)
    window.caption(b"View Ranking   |   Arrows move   |   Z confirms   |   X back")
    try:
     call(0x45ac80)
     if call(0x45ae80,0)!=1:raise OSError('ranking setup')
     call(0x45af30)
    except Exception as error:
     if os.getenv("EX3_TEST_MUTE"):raise
     print("view ranking did not open",error)
     return
    next_code=2
    try:
     wait_rel=True
     while True:
      t0=time.monotonic()
      key=window.pollKeys()
      if key<0:save_temp.cleanup();raise SystemExit(0)
      if key&0x40000:time.sleep(0.016);continue
      if key&0x10000:key=(key&~0x10000)|32
      key&=~0x20000
      if wait_rel:
       wait_rel=bool(key&0x3f)
       key=0
      put(gate+0x8014,key);put(gate+0x8050,key)
      for slot in (1,2):put(gate+0x8050+4*slot,0);put(gate+0x8014+16*slot,0)
      code=call(0x45b860)&255
      step_sound_fades()
      c.memset(frame_buf,0,len(frame_buf))
      call(0x45f060)
      window.present(frame_buf)
      if code in (0,2,3,5):
       next_code=code
       break
      time.sleep(max(0,t0+1/60-time.monotonic()))
    finally:
     call(0x45aef0,0)
    if next_code==0:save_temp.cleanup();raise SystemExit(0)
    if next_code==3:
     res=run_replay_battle()
     if res==7:continue
    break
  finally:
   sync_ranking_characters(clear=True)
   put(0xa2ed64,*saved_cam)
 def _import_directory():
  if str(root.parent) not in sys.path:sys.path.insert(0,str(root.parent))
  from online import directory
  return directory

 def run_text_prompt(title,initial="",max_len=24,mask=False,upper=False):
  if not hasattr(window,"nameEntry") or not hasattr(window,"nextNameKey"):return None
  window.nameEntry(1)
  typed=list(initial[:max_len])
  cache=ex3ui.SceneCache(4)
  try:
   while True:
    t0=time.monotonic()
    key=window.pollKeys()
    if key<0:save_temp.cleanup();raise SystemExit(0)
    if key&0x40000:time.sleep(0.016);continue
    if hasattr(window,"typingName") and not window.typingName():
     return None
    ch=window.nextNameKey()
    while ch:
     if ch==27:return None
     if ch==13:return "".join(typed)
     if ch==8:typed[:]=typed[:-1]
     elif 32<=ch<127 and len(typed)<max_len:
      c_str=chr(ch).upper() if upper else chr(ch)
      typed.append(c_str)
     ch=window.nextNameKey()
    val="".join(typed)
    raw=bytearray(render())
    scene=cache.get((title,val,mask),lambda:ex3ui.multiplayer.paint_text_prompt(title,val,mask))
    ex3ui.present(raw,scene)
    window.present((c.c_char*len(raw)).from_buffer(raw))
    time.sleep(max(0,t0+1/60-time.monotonic()))
  finally:
   window.nameEntry(0)

 def run_create_room():
  import json as _json
  name="EX3 Room";password="";is_public=True;cursor=0;prev=0x3ffff;cache=ex3ui.SceneCache(8)
  window.caption(b"Create Room   |   Up / Down move   |   Z edits   |   X back")
  while True:
   t0=time.monotonic()
   key=window.pollKeys()
   if key<0:save_temp.cleanup();raise SystemExit(0)
   if key&0x40000:time.sleep(0.016);continue
   if key&0x10000:key=(key&~0x10000)|32
   pressed=key&~prev;prev=key
   if pressed&4:cursor=(cursor-1)%5
   elif pressed&8:cursor=(cursor+1)%5
   elif pressed&32:return False
   elif cursor==2 and (pressed&(1|2|16)):is_public=not is_public
   elif pressed&16:
    if cursor==0:
     res=run_text_prompt("ROOM NAME",name,24,False)
     if res is not None:name=res.strip() or "EX3 Room"
     prev=0x3ffff
    elif cursor==1:
     res=run_text_prompt("PASSWORD",password,32,True)
     if res is not None:password=res
     prev=0x3ffff
    elif cursor==3:
     cfg_path=work/'lan60'/'create_room.json'
     cfg_path.parent.mkdir(parents=True,exist_ok=True)
     cfg_path.write_text(_json.dumps({"name":name,"password":password,"is_public":is_public}),encoding="utf-8")
     try:os.chmod(cfg_path,0o600)
     except OSError:pass
     return True
    elif cursor==4:return False
   raw=bytearray(render())
   scene=cache.get((name,len(password),is_public,cursor),lambda:ex3ui.multiplayer.paint_create_room(name,password,is_public,cursor))
   ex3ui.present(raw,scene)
   window.present((c.c_char*len(raw)).from_buffer(raw))
   time.sleep(max(0,t0+1/60-time.monotonic()))

 def run_waiting_room(room,online_mode):
  cursor=0;prev=0x3ffff;status_msg="";cache=ex3ui.SceneCache(8)
  prev_phase=getattr(room,"phase","Title")
  if getattr(room,"locked",False) and hasattr(room,"thaw"):
   room.thaw("Waiting")
  else:
   room.phase="Waiting"
   if hasattr(room,"bump_room"):room.bump_room()
  window.caption(b"Waiting Room   |   Up / Down move   |   Z selects   |   X title")
  try:
   while True:
    t0=time.monotonic()
    key=window.pollKeys()
    if key<0:save_temp.cleanup();raise SystemExit(0)
    if key&0x40000:time.sleep(0.016);continue
    if key&0x10000:key=(key&~0x10000)|32
    snap=room.room_snapshot()
    p2_on=bool(room.seats[0].pc)
    p3_on=bool(room.seats[1].pc)
    is_room_locked=bool(getattr(room,"join_locked",False) or getattr(room,"locked",False))
    actions=["Start Game","Arena Mode","Unlock Room" if is_room_locked else "Lock Room","Copy Invite"]
    if p2_on:actions.append("Kick P2")
    if p3_on:actions.append("Kick P3")
    actions.append("Return to Solo")
    if cursor>=len(actions):cursor=len(actions)-1
    pressed=key&~prev;prev=key
    if pressed&4:cursor=(cursor-1)%len(actions);status_msg=""
    elif pressed&8:cursor=(cursor+1)%len(actions);status_msg=""
    elif pressed&32:return None
    elif pressed&16:
     act=actions[cursor]
     if act=="Start Game":
      call(0x433fa0,0);call(0x467e30)
      return 0
     if act=="Arena Mode":
      call(0x433fa0,1);init_records()
      return 1
     if act in ("Lock Room","Unlock Room"):
      if is_room_locked:
       room.join_locked=False
       if getattr(room,"locked",False) and hasattr(room,"thaw"):room.thaw("Waiting")
       else:
        room.locked=False
        if hasattr(room,"bump_room"):room.bump_room()
       status_msg="Room unlocked."
      else:
       room.join_locked=True
       if hasattr(room,"bump_room"):room.bump_room()
       status_msg="Room locked."
     elif act=="Copy Invite":
      if hasattr(window,"inviteLAN"):window.inviteLAN(None)
      status_msg=f"Copied! Code: {room.code}" if getattr(room,"code","") else "Copied invite link!"
     elif act=="Kick P2" and hasattr(room,"kick"):
      room.kick(0);status_msg="Removed P2."
     elif act=="Kick P3" and hasattr(room,"kick"):
      room.kick(1);status_msg="Removed P3."
     elif act=="Return to Solo":
      if "stop_online_session" in globals():
       stop_online_session()
       if hasattr(window,"inviteLAN"):window.inviteLAN(b"")
       return "solo"
      save_temp.cleanup();raise SystemExit(76)
    is_room_locked=bool(getattr(room,"join_locked",False) or getattr(room,"locked",False))
    info={"title":getattr(room,"room_name","") or "WAITING ROOM","code":getattr(room,"code",""),
          "locked":is_room_locked,"online_mode":online_mode,
          "is_public":bool(getattr(room,"is_public",True)),"has_password":bool(getattr(room,"has_password",False)),
          "party":snap.get("party",[])}
    sig=(tuple(actions),cursor,status_msg,info["title"],info["code"],info["locked"],
         tuple((p.get("slot"),p.get("name"),p.get("job"),p.get("lv"),p.get("status")) for p in info["party"]))
    raw=bytearray(render())
    scene=cache.get(sig,lambda:ex3ui.multiplayer.paint_waiting_room(info,actions,cursor,status_msg))
    ex3ui.present(raw,scene)
    window.present((c.c_char*len(raw)).from_buffer(raw))
    time.sleep(max(0,t0+1/60-time.monotonic()))
  finally:
   room.phase=prev_phase
   if hasattr(room,"bump_room"):room.bump_room()

 def _open_room_url(url):
  if sys.platform=="win32":
   import webbrowser
   webbrowser.open(url)
  else:
   import subprocess
   subprocess.Popen(["open","-b","com.google.Chrome","--",url])

 def _copy_clipboard(text):
  if sys.platform=="win32":
   try:
    import subprocess
    subprocess.run(["clip"],input=str(text).encode("utf-16-le"),check=False,creationflags=0x08000000)
   except Exception:pass
  else:
   try:
    import subprocess
    subprocess.run(["pbcopy"],input=str(text),text=True,check=False)
   except Exception:pass

 def _find_char_save(job_id,slot_num):
  cdir=work/'characters'
  p=cdir/f'class-{job_id}-s{slot_num}.sv4'
  if p.is_file() and p.stat().st_size==0x66c:return p
  if slot_num==1:
   p2=cdir/f'class-{job_id}.sv4'
   if p2.is_file() and p2.stat().st_size==0x66c:return p2
  return None

 def _decode_char_brief(path,job_id):
  if not path or not path.is_file():return None
  eng_job=ex3ui.data.engine_job(job_id)
  tmp=save_root/'chr_data30.sv4'
  try:
   blob=path.read_bytes()
   if len(blob)!=0x66c:return None
   tmp.write_bytes(blob)
   if call(0x456a90,29,gate+0xd000)!=1 or read(gate+0xd000)[0]!=eng_job:return None
   import unicodedata as _ud
   raw=bytes(u.mem_read(gate+0xd000+4,16)).split(b'\x00',1)[0]
   nm=''.join(ch for ch in _ud.normalize('NFKC',raw.decode('cp932','ignore')) if ch.isalnum())[:7] or 'Saved'
   lv=read(gate+0xd000+0x18)[0]
   return nm,lv
  except Exception:return None
  finally:tmp.unlink(missing_ok=True)

 def _apply_sword_lv40_cheat(addr,eng_job,spent_stats=0,spent_skills=0):
  """Apply authentic EX3 Level 40 stats/skills/EXP/job-bonuses when a new character is named 'sword'."""
  sg=sum(signed32(read(0x250bbd8+lv*4)[0]) for lv in range(2,41))
  sk=sum(signed32(read(0x2512398+lv*4)[0]) for lv in range(2,41))
  put(addr+0x18,40)
  put(addr+0x1c,40)
  put(addr+0x38,max(0,100+sg-spent_stats))
  put(addr+0x504,max(0,2+sk-spent_skills))
  put(addr+0x508,1350000)
  put(addr+0x50c,1350000)
  jb_base=0x250be34+((eng_job//2)*101+40)*24
  u.mem_write(addr+0x3c,bytes(u.mem_read(jb_base,24)))

 def _reset_record_lv1(addr):
  put(addr+0x18,1);put(addr+0x1c,1)
  put(addr+0x38,100);put(addr+0x504,2)
  put(addr+0x508,0);put(addr+0x50c,0)
  u.mem_write(addr+0x3c,bytes(24))

 def _load_or_build_record(job_id,slot_num,char_name):
  eng_job=ex3ui.data.engine_job(job_id)
  cand=_find_char_save(job_id,slot_num)
  tmp=save_root/'chr_data30.sv4'
  if cand and cand.is_file():
   try:
    blob=cand.read_bytes()
    if len(blob)==0x66c:
     tmp.write_bytes(blob)
     if call(0x456a90,29,gate+0xd000)==1 and read(gate+0xd000)[0]==eng_job:
      return bytes(u.mem_read(gate+0xd000,0x660))
   except Exception:pass
   finally:tmp.unlink(missing_ok=True)
  u.mem_write(gate+0xd000,bytes(0x660))
  call(0x456210,gate+0xd000)
  put(gate+0xd000,eng_job)
  clean=re.sub(r'[^A-Za-z0-9]','',str(char_name or ''))[:7] or 'PLAYER'
  u.mem_write(gate+0xd000+4,''.join(chr(ord(v)+0xfee0) for v in clean).encode('cp932')+b'\0')
  put(gate+0xd000+0x20,10,10,9,9,9,9,0)
  for sk in ((5,7),(12,14),(20,21),(35,36),(54,56),(43,48))[(eng_job-2)//2]:
   put(gate+0xd000+0x54+4*sk,1)
  put(gate+0xd000+0x504,0)
  if clean.lower()=='sword':
   _apply_sword_lv40_cheat(gate+0xd000,eng_job,spent_stats=100,spent_skills=2)
  return bytes(u.mem_read(gate+0xd000,0x660))

 _cheat_chars_unlocked=[False]
 _CHEAT_HOLD_SECONDS=5.0
 def _play_cheat_unlock_se():
  if 'window' not in globals():return
  try:
   data=effect_bytes('new_skill.wav')
   if data:window.playCue(13,data,len(data),0)
  except Exception:pass

 def _pick_guest_character(title="CHARACTER",allow_save_toggle=False):
  import json as _json
  if 'import_legacy_characters' in globals():
   try:import_legacy_characters()
   except Exception:pass
  jobs=[
   (2,"Swordman M"),(3,"Swordman F"),(4,"Archer M"),(5,"Archer F"),
   (6,"Magician M"),(7,"Magician F"),(8,"Merchant M"),(9,"Merchant F"),
   (10,"Acolyte M"),(11,"Acolyte F"),(12,"Thief M"),(13,"Thief F"),
   (14,"Doppelganger"),(15,"Kafra"),
  ]
  if _cheat_chars_unlocked[0]:
   jobs.extend([(16,"Bongun"),(17,"Munak")])
  brief_cache={}
  def _slot_info(jid,snum):
   key=(jid,snum)
   if key not in brief_cache:
    p=_find_char_save(jid,snum)
    brief_cache[key]=(p,_decode_char_brief(p,jid) if p else None)
   return brief_cache[key]
  cfg_p=work/"lan"/"stream_char.json"
  ji,sl,nm,use_local=0,1,"PLAYER",True
  if cfg_p.is_file():
   try:
    d=_json.loads(cfg_p.read_text(encoding="utf-8"))
    jid=int(d.get("job",2))
    for k,(v,_) in enumerate(jobs):
     if v==jid:ji=k;break
    sl=max(1,min(3,int(d.get("slot",1))))
    nm=re.sub(r'[^A-Za-z0-9]','',str(d.get("name","PLAYER")))[:7] or "PLAYER"
    if "use_local" in d:use_local=bool(d["use_local"])
   except Exception:pass
  cur=0;prev=0x3ffff;cache=ex3ui.SceneCache(8)
  v_hold_since=None;unlock_msg="";unlock_until=0.0;del_armed=None
  n_rows=6 if allow_save_toggle else 5
  window.caption(b"Character   |   Left / Right change   |   Z confirm   |   C delete save   |   X back")
  while True:
   t0=time.monotonic()
   k=window.pollKeys()
   if k<0:save_temp.cleanup();raise SystemExit(0)
   if k&0x40000:time.sleep(0.016);continue
   if k&0x10000:k=(k&~0x10000)|32
   pr=k&~prev;prev=k
   if (k&128) and not (k&0x50000) and not _cheat_chars_unlocked[0]:
    if v_hold_since is None:v_hold_since=t0
    elif t0-v_hold_since>=_CHEAT_HOLD_SECONDS:
     _cheat_chars_unlocked[0]=True
     jobs.extend([(16,"Bongun"),(17,"Munak")])
     ji=len(jobs)-2
     v_hold_since=None
     unlock_msg="Bongun & Munak unlocked!"
     unlock_until=t0+4.0
     _play_cheat_unlock_se()
     if hasattr(window,"showToast"):
      try:window.showToast(b"Secret unlocked: Bongun & Munak!")
      except Exception:pass
   else:
    v_hold_since=None
   if unlock_until and t0>=unlock_until:
    unlock_msg="";unlock_until=0.0
   found_sv,brief=_slot_info(jobs[ji][0],sl)
   if pr&64 and cur==1 and found_sv:
    if del_armed==(jobs[ji][0],sl):
     ex3ui.saves.SaveSlots(work/'characters').delete(jobs[ji][0],sl)
     brief_cache.pop((jobs[ji][0],sl),None)
     del_armed=None
     unlock_msg=f"Deleted Save {sl}";unlock_until=t0+3.0
     try:
      sd=effect_bytes('sys_se02.wav')
      if sd:window.playCue(2,sd,len(sd),0)
     except Exception:pass
     found_sv,brief=_slot_info(jobs[ji][0],sl)
    else:
     del_armed=(jobs[ji][0],sl)
     unlock_msg=f"Press C again to delete Save {sl}";unlock_until=t0+3.5
   elif pr&0x3f:
    del_armed=None
   if pr&4:cur=(cur-1)%n_rows
   elif pr&8:cur=(cur+1)%n_rows
   elif pr&1:
    if cur==0:ji=(ji+1)%len(jobs)
    elif cur==1:sl=(sl%3)+1
    elif allow_save_toggle and cur==3:use_local=not use_local
   elif pr&2:
    if cur==0:ji=(ji-1)%len(jobs)
    elif cur==1:sl=((sl-2)%3)+1
    elif allow_save_toggle and cur==3:use_local=not use_local
   elif pr&32:return None
   elif pr&16:
    if cur==2:
     res=run_text_prompt("NAME",nm,7,False,False)
     prev=0x3ffff
     if res is not None:
      cn=re.sub(r'[^A-Za-z0-9]','',res)[:7]
      if cn:nm=cn
    elif allow_save_toggle and cur==3:
     use_local=not use_local
    elif cur==(4 if allow_save_toggle else 3):
     eff_nm=brief[0] if (use_local and brief) else nm
     try:
      cfg_p.parent.mkdir(parents=True,exist_ok=True)
      cfg_p.write_text(_json.dumps({"job":jobs[ji][0],"slot":sl,"name":nm,"use_local":use_local}),encoding="utf-8")
     except Exception:pass
     if allow_save_toggle:
      save_dest=(work/'characters'/f'class-{jobs[ji][0]}-s{sl}.sv4') if use_local else None
      upload_src=found_sv if (use_local and found_sv) else None
      return jobs[ji][0],sl,eff_nm,save_dest,upload_src
     return jobs[ji][0],sl,eff_nm
    elif cur==(5 if allow_save_toggle else 4):return None
   slot_desc=f"{sl} ({brief[0]} Lv.{brief[1]})" if brief else f"{sl} (Empty)"
   rows=[f"< Class: {jobs[ji][1]} >",f"< Save Slot: {slot_desc} >",f"Name: {brief[0] if (use_local and brief) else nm}"]
   if allow_save_toggle:
    if not use_local:sv_lbl="No (host save)"
    elif brief:sv_lbl=f"Yes - {brief[0]} Lv.{brief[1]} (sync)"
    else:sv_lbl="New (sync to local)"
    rows.append(f"< Local Save: {sv_lbl} >")
   rows.extend(["Continue","Back"])
   raw=bytearray(render())
   sc=cache.get((cur,ji,sl,nm,use_local if allow_save_toggle else None,brief,unlock_msg),lambda:ex3ui.multiplayer.paint_menu(rows,cur,unlock_msg,"",title_override=title))
   ex3ui.present(raw,sc)
   window.present((c.c_char*len(raw)).from_buffer(raw))
   time.sleep(max(0,t0+1/60-time.monotonic()))

 def _run_lockstep_battle(sess,stage_idx,mode_id,records,slots,delay,my_name="",ui_jobs=None,local_save_info=None):
  global audio_pending,ticks
  import base64 as _b64
  window.stopCue(-2);window.stopCue(-1)
  window.caption(b"Loading Lockstep (Beta) stage...")
  ticks=1000000
  put(0x2558010,0x4f33);put(0x2558018,1000000)
  ensure_title_engine()
  call(0x408820)
  for i,rec in enumerate(records[:3]):
   raw_rec=_b64.b64decode(rec) if isinstance(rec,str) else rec
   addr=call(0x4562e0,i)
   u.mem_write(addr,raw_rec[:0x660])
   call(0x456780,i,i)
  for i in range(len(records),3):
   addr=call(0x4562e0,i)
   u.mem_write(addr,bytes(0x660))
   put(addr,0xffffffff)
   call(0x456780,i,0xffffffff)
  put(0xbc91a4,0);call(0x437380,1);put(0xbc91a0,0)
  put(0xb07948,int(stage_idx))
  if call(0x43bd00)!=1:raise RuntimeError(f"could not open stage {stage_idx}")
  _ls_ui=list(ui_jobs[:3]) if ui_jobs else [read(call(0x4562e0,i))[0] for i in range(len(records[:3]))]
  _apply_secret_chara_slots(_ls_ui)
  if call(0x46c1c0)!=1 or call(0x43be20,0)!=1:raise RuntimeError("could not init battle")
  _patch_secret_player_slots()
  call(0x43bea0)
  _patch_secret_player_slots()
  _hud_card_meta.clear()
  _reset_arena_pre_go_guard()
  init_party_lives()
  for _ in range(2):
   call(0x43c170)
   _tick_arena_pre_go_guard()
   suppress_eliminated()
  ticks=1000000
  put(0x2558010,0x4f33);put(0x2558018,1000000)
  sess.begin_stage(delay,slots)
  sess.send_ready()
  deadline_r=time.monotonic()+20.0
  while True:
   k=window.pollKeys()
   if k<0:sess.send_abort("Peer closed.");save_temp.cleanup();raise SystemExit(0)
   if k&0x10000:sess.send_abort("Peer cancelled.");return "Cancelled."
   if all(s in sess.ready_slots for s in slots):break
   if time.monotonic()>deadline_r:sess.send_abort("Sync timeout.");return "Timed out waiting for peer."
   ls_scale=window.battleScale()
   ls_buf,_=battle_frame(ls_scale)
   window.presentSized(ls_buf,ls_scale)
   time.sleep(0.016)
  window.caption(f"RBO EX3 (Lockstep Beta · {sess.code})   |   {len(slots)}P   |   T chat   |   Esc twice to leave".encode())
  ls_tick=0;prev_k=0x3ffff;last_esc=0.0;last_h=0;last_ht=-1
  _pop_chat=getattr(window,"popChat",None)
  _push_chat=getattr(window,"pushChat",None)
  _chat_buf=c.create_string_buffer(256) if _pop_chat else None
  _chat_name=(my_name or f"P{(sess.slot or 0)+1}")[:16]
  deadline=time.monotonic();aborted=[False]
  def _poll_wait():
   kk=window.pollKeys()
   if kk<0:aborted[0]=True;return False
   if (kk&0x10000) and not (kk&0x40000):return False
   return True
  try:
   while True:
    t0=time.monotonic()
    k=window.pollKeys()
    if k<0:sess.send_abort("Peer closed.");save_temp.cleanup();raise SystemExit(0)
    pr=k&~prev_k;prev_k=k
    if pr&0x10000:
     if t0-last_esc<2.0:
      sess.send_abort("Peer left.")
      return "Left lockstep match."
     last_esc=t0
     if hasattr(window,"showToast"):window.showToast(b"Press Esc again to leave")
    if _pop_chat:
     try:
      cn=_pop_chat(_chat_buf,256)
      if cn>0:
       ctxt=_chat_buf.raw[:cn].decode("utf-8","ignore").strip()
       if ctxt:
        sess.send_chat(_chat_name,ctxt)
        if _push_chat:_push_chat(f"P{(sess.slot or 0)+1} {_chat_name}: {ctxt[:160]}".encode("utf-8","replace"))
     except Exception:pass
    for csl,cnm,ctxt in sess.pop_chats():
     if _push_chat:
      try:_push_chat(f"P{csl+1} {cnm or f'P{csl+1}'}: {ctxt}".encode("utf-8","replace"))
      except Exception:pass
    my_bits=(k&0xff) if not (k&0x40000) else 0
    try:
     f_in=sess.exchange(ls_tick,my_bits,poll_fn=_poll_wait,timeout=20.0)
    except RuntimeError as e:
     if aborted[0]:save_temp.cleanup();raise SystemExit(0)
     return str(e)
    _ls_bits=[0,0,0]
    for si,psl in enumerate(slots):
     b=f_in.get(psl,0)
     if life_state["active"] and life_state["eliminated"][si]:b=0
     _ls_bits[si]=b
     put(gate+0x8050+4*si,b);put(gate+0x8014+16*si,b)
    for si in range(len(slots),3):
     put(gate+0x8050+4*si,0);put(gate+0x8014+16*si,0)
    res=call(0x43c170)&255
    _tick_arena_pre_go_guard()
    _tick_secret_player_fixes(_ls_bits)
    suppress_eliminated()
    if res==1:
     res=call(0x43c170)&255
     _tick_arena_pre_go_guard()
     _tick_secret_player_fixes(_ls_bits)
     suppress_eliminated()
    if audio_pending:
     audio_pending=False
     call(0x467130)
    if ls_tick%60==30:
     ps=read(0xadff5c,3)
     hv=0x811c9dc5
     for p in ps:
      if p:
       x,y=read(p+0x98,2)
       act=read(p+0x60)[0]&255
       st=read(p+0x814)[0]
       hp=read(st+0x18)[0] if st else 0
       hv=((hv^x^y^act^hp)*0x01000193)&0xffffffff
     if last_ht>=0 and not sess.check_hash(last_ht,last_h):
      snap_p=[(read(p+0x98,2),read(p+0x60)[0]&255) for p in ps if p]
      print(f"[lockstep] DESYNC at tick={last_ht} local_h={hex(last_h)} players={snap_p}",file=sys.stderr,flush=True)
      if hasattr(window,"showToast"):window.showToast(b"Desync detected (Lockstep Beta)")
     sess.send_hash(ls_tick,hv)
     last_h=hv;last_ht=ls_tick
    if res!=1:
     return "Stage cleared!" if res==6 else "Match ended."
    if not (k&0x40000):
     ls_scale=window.battleScale()
     ls_buf,_=battle_frame(ls_scale)
     window.presentSized(ls_buf,ls_scale)
    ls_tick+=1
    deadline=max(deadline+1/60,time.monotonic()-1/120)
    time.sleep(max(0,deadline-time.monotonic()))
  finally:
   if local_save_info and sess.slot in slots:
    try:
     my_idx=slots.index(sess.slot)
     ls_job,ls_slot=local_save_info
     addr=call(0x4562e0,my_idx)
     if read(addr)[0]==ex3ui.data.engine_job(ls_job):
      data_b=bytes(u.mem_read(addr,0x660))
      u.mem_write(gate+0xd000,data_b)
      tmp_sv=save_root/'chr_data30.sv4'
      if call(0x456b00,29,gate+0xd000)==1 and tmp_sv.is_file():
       blob=tmp_sv.read_bytes()
       if len(blob)==0x66c:
        dest=work/'characters'/f'class-{ls_job}-s{ls_slot}.sv4'
        dest.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as tf:
         tf.write(blob);tf.flush();os.fsync(tf.fileno());tmp_p=Path(tf.name)
        os.replace(tmp_p,dest)
      tmp_sv.unlink(missing_ok=True)
    except Exception as _lse:
     print("[lockstep] local save sync failed:",_lse,file=sys.stderr,flush=True)
   reset_party_lives()
   window.stopCue(-2);window.stopCue(-1)
   try:call(0x43bec0,0)
   except Exception:pass
   for si in range(3):
    put(call(0x4562e0,si),0xffffffff)
    call(0x456780,si,0xffffffff)
   sess.close()
   if sys.exc_info()[0] is not SystemExit:
    window.caption(b"Returning to title...")
    save_temp.cleanup()
    raise SystemExit(73)

 def _run_lockstep_host():
  import base64 as _b64
  if str(root.parent) not in sys.path:sys.path.insert(0,str(root.parent))
  try:
   from online.lockstep import LockstepSession,random_code
  except Exception as e:return str(e)
  ch=_pick_guest_character("HOST CHARACTER")
  if ch is None:return ""
  h_job,h_slot,h_name=ch
  code=random_code()
  sess=LockstepSession(code,"host")
  sess.start()
  _copy_clipboard(code)
  stage_idx=0;ls_delay=2;cur=0;prev=0x3ffff;status="Code copied! Share with friends.";cache=ex3ui.SceneCache(8)
  window.caption(f"Lockstep Host (Beta)   |   Code: {code}".encode())
  try:
   while True:
    t0=time.monotonic()
    k=window.pollKeys()
    if k<0:save_temp.cleanup();raise SystemExit(0)
    if k&0x40000:time.sleep(0.016);continue
    if k&0x10000:k=(k&~0x10000)|32
    pr=k&~prev;prev=k
    if sess.error:
     print("[lockstep] host error:",sess.error,file=sys.stderr,flush=True)
     return sess.error
    if sess.closed.is_set():
     print("[lockstep] host relay disconnected",file=sys.stderr,flush=True)
     return "Relay disconnected."
    if pr&4:cur=(cur-1)%5
    elif pr&8:cur=(cur+1)%5
    elif pr&1:
     if cur==0:stage_idx=(stage_idx+1)%9
     elif cur==1:ls_delay=min(15,ls_delay+1)
    elif pr&2:
     if cur==0:stage_idx=(stage_idx-1)%9
     elif cur==1:ls_delay=max(1,ls_delay-1)
    elif pr&32:return "Cancelled."
    elif pr&16:
     if cur==2:
      _copy_clipboard(code);status="Code copied!"
     elif cur==3:
      slots=sorted(sess.peers) if sess.peers else [0]
      if 0 not in slots:slots=[0]+slots
      h_rec=_load_or_build_record(h_job,h_slot,h_name)
      jobs=[h_job];recs=[_b64.b64encode(h_rec).decode("ascii")]
      for sl in slots[1:]:
       gi=sess.guest_info.get(sl)
       if gi and gi.get("record"):
        jobs.append(int(gi.get("job",2)))
        recs.append(gi["record"])
       else:
        jobs.append(2)
        recs.append(_b64.b64encode(_load_or_build_record(2,1,f"P{sl+1}")).decode("ascii"))
      sess.send_start(stage_idx,0,jobs,recs,slots,delay=ls_delay,seed=0x52424f33)
      try:
       return _run_lockstep_battle(sess,stage_idx,0,recs,slots,ls_delay,h_name,ui_jobs=jobs,local_save_info=(h_job,h_slot))
      except Exception as e:
       import traceback;traceback.print_exc()
       return str(e)
     elif cur==4:return ""
    pcnt=len(sess.peers) if sess.connected.is_set() else 1
    rows=[f"< Stage: {stage_idx+1} >",f"< Delay: {ls_delay}f ({ls_delay*1000//60}ms) >",f"Code: {code} ({pcnt}/3) [Copy]","Start Stage","Back"]
    st="Connecting..." if not sess.connected.is_set() else status
    raw=bytearray(render())
    sc=cache.get((cur,stage_idx,ls_delay,pcnt,st),lambda:ex3ui.multiplayer.paint_menu(rows,cur,"",st,title_override="LOCKSTEP (BETA)"))
    ex3ui.present(raw,sc)
    window.present((c.c_char*len(raw)).from_buffer(raw))
    time.sleep(max(0,t0+1/60-time.monotonic()))
  finally:
   if not sess.closed.is_set():sess.close()

 def _run_lockstep_guest(code):
  import base64 as _b64
  if str(root.parent) not in sys.path:sys.path.insert(0,str(root.parent))
  try:
   from online.lockstep import LockstepSession
  except Exception as e:return str(e)
  code=str(code or "").strip().upper()
  if len(code)!=5:return "Invalid 5-letter room code."
  ch=_pick_guest_character("GUEST CHARACTER")
  if ch is None:return ""
  g_job,g_slot,g_name=ch
  g_rec=_load_or_build_record(g_job,g_slot,g_name)
  g_b64=_b64.b64encode(g_rec).decode("ascii")
  sess=LockstepSession(code,"guest")
  sess.start()
  sent_info=False;prev=0x3ffff;cache=ex3ui.SceneCache(8)
  window.caption(f"Lockstep Guest (Beta)   |   Code: {code}   |   X cancel".encode())
  try:
   while True:
    t0=time.monotonic()
    k=window.pollKeys()
    if k<0:save_temp.cleanup();raise SystemExit(0)
    if k&0x10000:k=(k&~0x10000)|32
    pr=k&~prev;prev=k
    if pr&32:return "Cancelled."
    if sess.error:
     print("[lockstep] guest error:",sess.error,file=sys.stderr,flush=True)
     return sess.error
    if sess.closed.is_set():
     print("[lockstep] guest relay disconnected",file=sys.stderr,flush=True)
     return "Disconnected from relay."
    if sess.connected.is_set() and not sent_info:
     sent_info=True
     sess.send_join_info(g_job,g_b64,g_name)
    if sess.start_ev.is_set() and sess.start_msg:
     sm=sess.start_msg
     try:
      return _run_lockstep_battle(sess,sm["stage"],sm.get("mode",0),sm["records"],sm["slots"],sm.get("delay",4),g_name,ui_jobs=sm.get("jobs"),local_save_info=(g_job,g_slot))
     except Exception as e:
      import traceback;traceback.print_exc()
      return str(e)
    pcnt=len(sess.peers) if sess.connected.is_set() else 0
    st=f"Waiting for host ({pcnt}/3)..." if sess.connected.is_set() else "Connecting to relay..."
    rows=[f"Room Code: {code}","Cancel (X / Esc)"]
    raw=bytearray(render())
    sc=cache.get((pcnt,st),lambda:ex3ui.multiplayer.paint_menu(rows,1,"",st,title_override="LOCKSTEP (BETA)"))
    ex3ui.present(raw,sc)
    window.present((c.c_char*len(raw)).from_buffer(raw))
    time.sleep(max(0,t0+1/60-time.monotonic()))
  finally:
   if not sess.closed.is_set():sess.close()

 def _choose_join_mode(url,code=None):
  if not code:
   m=re.search(r"/r/([A-HJ-NP-Z2-9]{5})/",str(url or ""))
   if m:code=m.group(1)
  opts=["Join in Game (Stream)"]+(["Join Lockstep (Beta)"] if code else [])+["Open in Browser","Back"]
  cur=0;prev=0x3ffff;cache=ex3ui.SceneCache(8)
  window.caption(b"Join Room   |   Up / Down move   |   Z select   |   X back")
  while True:
   t0=time.monotonic()
   k=window.pollKeys()
   if k<0:save_temp.cleanup();raise SystemExit(0)
   if k&0x40000:time.sleep(0.016);continue
   if k&0x10000:k=(k&~0x10000)|32
   pr=k&~prev;prev=k
   if pr&4:cur=(cur-1)%len(opts)
   elif pr&8:cur=(cur+1)%len(opts)
   elif pr&32:return ""
   elif pr&16:
    pick=opts[cur]
    if pick=="Back":return ""
    if pick=="Open in Browser":
     _open_room_url(url)
     return "Opening in browser..."
    if pick=="Join Lockstep (Beta)":
     return _run_lockstep_guest(code)
    if pick=="Join in Game (Stream)":
     ch=_pick_guest_character("JOIN CHARACTER",allow_save_toggle=True)
     if ch is None:
      prev=0x3ffff;continue
     pin=""
     if "?room=" not in str(url) and str(url).startswith("http://"):
      p=run_text_prompt("ROOM PIN","",16,False,False)
      prev=0x3ffff
      if p is None:continue
      pin=p
     if str(root.parent) not in sys.path:sys.path.insert(0,str(root.parent))
     try:
      from online.guest_stream import run_stream_guest
     except Exception as e:
      return f"Stream unavailable ({e})"
     res=run_stream_guest(url,window,ch[0],ch[1],ch[2],pin=pin,local_save_path=ch[3],upload_save_path=ch[4])
     if res=="quit":save_temp.cleanup();raise SystemExit(0)
     reset_title_screen()
     return "Left room." if res=="left" else str(res)
   raw=bytearray(render())
   sc=cache.get((cur,tuple(opts)),lambda:ex3ui.multiplayer.paint_menu(opts,cur,"","",title_override="JOIN ROOM"))
   ex3ui.present(raw,sc)
   window.present((c.c_char*len(raw)).from_buffer(raw))
   time.sleep(max(0,t0+1/60-time.monotonic()))

 def _read_clipboard():
  if sys.platform=="win32":
   try:
    u32,k32=c.windll.user32,c.windll.kernel32
    u32.GetClipboardData.restype=c.c_void_p
    k32.GlobalLock.restype=c.c_void_p
    if not u32.OpenClipboard(0):return ""
    try:
     h=u32.GetClipboardData(13)
     if not h:return ""
     p=k32.GlobalLock(h)
     if not p:return ""
     try:return c.wstring_at(p).strip()
     finally:k32.GlobalUnlock(h)
    finally:u32.CloseClipboard()
   except Exception:return ""
  try:
   import subprocess
   return subprocess.check_output(["pbpaste"],text=True).strip()
  except Exception:return ""

 def run_lobby_browser():
  import subprocess
  directory=_import_directory()
  rooms=[];cursor=0;prev=0x3ffff;status_msg="";loading=True;cache=ex3ui.SceneCache(8)
  window.caption(b"Lobbies   |   Up / Down move   |   Z joins   |   X back")
  def do_refresh():
   nonlocal rooms,status_msg,loading,cursor
   loading=True;status_msg=""
   try:
    rooms=directory.list_rooms()
    cursor=0
    if rooms:
     import threading as _th
     from concurrent.futures import ThreadPoolExecutor as _TPE
     snap=list(rooms[:6])
     def _ping_all():
      def _one(rm):
       est=rm.get("pingMs")
       if isinstance(est,(int,float)) and est>0:
        rm["ping_ms"]=int(est)
        return
       ms=directory.ping_room(rm.get("code",""))
       rm["ping_ms"]=-1 if ms is None else ms
      with _TPE(max_workers=len(snap)) as ex:
       list(ex.map(_one,snap))
     _th.Thread(target=_ping_all,daemon=True).start()
   except Exception as e:
    rooms=[];status_msg=str(e)
   loading=False
  do_refresh()
  while True:
   t0=time.monotonic()
   key=window.pollKeys()
   if key<0:save_temp.cleanup();raise SystemExit(0)
   if key&0x40000:time.sleep(0.016);continue
   if key&0x10000:key=(key&~0x10000)|32
   visible=rooms[:6]
   total=len(visible)+3
   if cursor>=total:cursor=total-1
   pressed=key&~prev;prev=key
   if pressed&4:cursor=(cursor-1)%total
   elif pressed&8:cursor=(cursor+1)%total
   elif pressed&32:return
   elif pressed&16:
    if cursor<len(visible):
     rm=visible[cursor]
     pw=""
     if rm.get("hasPassword"):
      pw=run_text_prompt("PASSWORD","",32,True)
      prev=0x3ffff
      if pw is None:continue
     try:
      url=directory.join_room(rm["code"],pw)
      status_msg=_choose_join_mode(url,rm["code"])
      window.caption(b"Lobbies   |   Up / Down move   |   Z joins   |   X back")
      prev=0x3ffff
     except Exception as e:
      status_msg=str(e)
    elif cursor==len(visible):
     code=run_text_prompt("ROOM CODE","",5,False,True)
     prev=0x3ffff
     if code:
      try:
       url=directory.join_room(code,"")
       status_msg=_choose_join_mode(url,code)
       window.caption(b"Lobbies   |   Up / Down move   |   Z joins   |   X back")
       prev=0x3ffff
      except Exception as e:
       if "password" in str(e).lower():
        pw=run_text_prompt("PASSWORD","",32,True)
        prev=0x3ffff
        if pw is not None:
         try:
          url=directory.join_room(code,pw)
          status_msg=_choose_join_mode(url,code)
          window.caption(b"Lobbies   |   Up / Down move   |   Z joins   |   X back")
          prev=0x3ffff
         except Exception as e2:
          status_msg=str(e2)
       else:
        status_msg=str(e)
    elif cursor==len(visible)+1:
     do_refresh()
    else:
     return
   sig=(tuple((r.get("code"),r.get("players"),r.get("locked"),r.get("hasPassword"),r.get("name"),r.get("ping_ms")) for r in visible),cursor,status_msg,loading)
   raw=bytearray(render())
   scene=cache.get(sig,lambda:ex3ui.multiplayer.paint_lobby_browser(rooms,cursor,status_msg,loading))
   ex3ui.present(raw,scene)
   window.present((c.c_char*len(raw)).from_buffer(raw))
   time.sleep(max(0,t0+1/60-time.monotonic()))

 def run_controls_menu():
  pop_raw=getattr(window,"popRawKey",None)
  if pop_raw:pop_raw.restype=c.c_int
  codes=list(_cur_keys)
  total=14  # 12 keys + Reset Defaults + Back
  vis=8
  cur=0;top=0;prev=0x3fffff;status="Controller/Steam Deck ready: A=Atk B=Str X/RT=Grd Y=Spc LB/RB/LT=Skills";cache=ex3ui.SceneCache(8)
  window.caption(b"Controls   |   Up / Down move   |   Enter rebind   |   Esc back")
  while True:
   t0=time.monotonic()
   k=window.pollKeys()
   if k<0:save_temp.cleanup();raise SystemExit(0)
   if k&0x40000:time.sleep(0.016);continue
   if k&0x10000:k=(k&~0x10000)|32
   pr=k&~prev;prev=k
   if pop_raw:pop_raw()
   if pr&4:cur=(cur-1)%total
   elif pr&8:cur=(cur+1)%total
   elif pr&32:return
   elif pr&16:
    if cur==12:
     codes=list(_KEY_DEFAULTS)
     _cur_keys[:]=codes;_apply_key_map(codes);_save_key_map(codes)
     status="Reset to defaults!"
    elif cur==13:
     return
    elif pop_raw:
     st_wait=f"Press new key for {_KEY_LABELS[cur]} (Esc cancels)..."
     pop_raw()
     while True:
      tt=time.monotonic()
      kk=window.pollKeys()
      if kk<0:save_temp.cleanup();raise SystemExit(0)
      rk=pop_raw()
      if rk>=0:
       esc_code=53 if sys.platform=="darwin" else 0x1B
       if rk==esc_code:
        status="Cancelled."
       else:
        for oi in range(12):
         if oi!=cur and codes[oi]==rk:codes[oi]=codes[cur]
        codes[cur]=rk
        _cur_keys[:]=codes;_apply_key_map(codes);_save_key_map(codes)
        status=f"{_KEY_LABELS[cur]} -> {_key_name(rk)}"
       prev=0x3fffff
       break
      if cur<top:top=cur
      elif cur>=top+vis:top=cur-vis+1
      rows=[]
      for idx in range(top,min(total,top+vis)):
       if idx<12:rows.append(f"{_KEY_LABELS[idx]}: {'...' if idx==cur else _key_name(codes[idx])}")
       elif idx==12:rows.append("Reset Defaults")
       else:rows.append("Back")
      raw=bytearray(render())
      sc=cache.get(("wait",cur,top,tuple(codes)),lambda:ex3ui.multiplayer.paint_menu(rows,cur-top,"",st_wait,title_override="CONTROLS"))
      ex3ui.present(raw,sc)
      window.present((c.c_char*len(raw)).from_buffer(raw))
      time.sleep(max(0,tt+1/60-time.monotonic()))
   if cur<top:top=cur
   elif cur>=top+vis:top=cur-vis+1
   rows=[]
   for idx in range(top,min(total,top+vis)):
    if idx<12:rows.append(f"{_KEY_LABELS[idx]}: {_key_name(codes[idx])}")
    elif idx==12:rows.append("Reset Defaults")
    else:rows.append("Back")
   raw=bytearray(render())
   sc=cache.get((cur,top,tuple(codes),status),lambda:ex3ui.multiplayer.paint_menu(rows,cur-top,"",status,title_override="CONTROLS"))
   ex3ui.present(raw,sc)
   window.present((c.c_char*len(raw)).from_buffer(raw))
   time.sleep(max(0,t0+1/60-time.monotonic()))

 def run_multiplayer_menu():
  import subprocess,threading
  online_mode=os.getenv("RBO_ONLINE_MODE","")
  room=globals().get("lan")
  if getattr(room,"is_noop",False):room=None
  def _ui_style_row():
   return f"UI Style: {'Modern' if ui_style=='modern' else 'Original'}"
  def _is_locked():
   return bool(room is not None and (getattr(room,"join_locked",False) or getattr(room,"locked",False)))
  def _rebuild_items():
   return ((["Waiting Room","Unlock Room" if _is_locked() else "Lock Room"] if room is not None else [])+["Show Invite","Controls",_ui_style_row(),"Return to Solo","Back"]) if online_mode else ["Host LAN","Host Online","Host Lockstep (Beta)","Browse Lobbies","Join Link","Join Lockstep (Beta)","Controls",_ui_style_row(),"Back"]
  def _start_seamless(target_mode):
   nonlocal online_mode,room,items,cursor,prev,status_msg
   done_ev=threading.Event();res_box=[None,None]
   def _worker():
    try:res_box[0]=start_online_session(target_mode)
    except Exception as exc:res_box[1]=exc
    finally:done_ev.set()
   threading.Thread(target=_worker,daemon=True).start()
   dots=0;msg_base="Creating online room" if target_mode=="online" else "Starting LAN room"
   while not done_ev.is_set():
    t0=time.monotonic()
    k=window.pollKeys()
    if k<0:save_temp.cleanup();raise SystemExit(0)
    dots=(dots+1)%48
    st=msg_base+"."*(1+(dots//12)%3)
    raw=bytearray(render())
    scene=cache.get(("busy",st),lambda s=st:ex3ui.multiplayer.paint_menu(items,cursor,online_mode,s))
    ex3ui.present(raw,scene)
    window.present((c.c_char*len(raw)).from_buffer(raw))
    time.sleep(max(0,t0+1/60-time.monotonic()))
   if res_box[1] is not None:
    status_msg=str(res_box[1]).splitlines()[0][:88]
    prev=0x3ffff
    return None
   room,inv=res_box[0]
   online_mode=target_mode
   items=_rebuild_items();cursor=0
   if hasattr(window,"inviteLAN") and inv:window.inviteLAN(inv)
   res=run_waiting_room(room,online_mode)
   if res=="solo":
    online_mode="";room=None;items=_rebuild_items();cursor=0;status_msg="Returned to solo."
   elif res in (0,1):
    return res
   window.caption(b"Multiplayer   |   Up / Down move   |   Z confirms   |   X back")
   prev=0x3ffff
   return None
  items=_rebuild_items()
  cursor=0;prev=0x3ffff;status_msg="";cache=ex3ui.SceneCache(8)
  window.caption(b"Multiplayer   |   Up / Down move   |   Z confirms   |   X back")
  while True:
   t0=time.monotonic()
   key=window.pollKeys()
   if key<0:save_temp.cleanup();raise SystemExit(0)
   if key&0x40000:time.sleep(0.016);continue
   if key&0x10000:key=(key&~0x10000)|32
   pressed=key&~prev;prev=key
   if pressed&4:cursor=(cursor-1)%len(items);status_msg=""
   elif pressed&8:cursor=(cursor+1)%len(items);status_msg=""
   elif pressed&32:return None
   elif (pressed&(1|2|16)) and items[cursor].startswith("UI Style:"):
    st_now=toggle_ui_style()
    items=_rebuild_items()
    status_msg=f"UI Style: {'Modern' if st_now=='modern' else 'Original'}"
   elif pressed&16:
    choice=items[cursor]
    if choice=="Back":return None
    if choice=="Waiting Room" and room is not None:
     res=run_waiting_room(room,online_mode)
     if res=="solo":
      online_mode="";room=None;items=_rebuild_items();cursor=0;status_msg="Returned to solo."
     elif res in (0,1):return res
     else:
      items=_rebuild_items()
      if cursor>=len(items):cursor=len(items)-1
     window.caption(b"Multiplayer   |   Up / Down move   |   Z confirms   |   X back")
     prev=0x3ffff
    elif choice in ("Lock Room","Unlock Room") and room is not None:
     if _is_locked():
      room.join_locked=False
      if getattr(room,"locked",False) and hasattr(room,"thaw"):room.thaw("Title")
      else:
       room.locked=False
       if hasattr(room,"bump_room"):room.bump_room()
      status_msg="Room unlocked."
     else:
      room.join_locked=True
      if hasattr(room,"bump_room"):room.bump_room()
      status_msg="Room locked."
     items=_rebuild_items()
    elif choice=="Host LAN":
     if "start_online_session" in globals():
      res=_start_seamless("lan")
      if res in (0,1):return res
     else:
      save_temp.cleanup();raise SystemExit(74)
    elif choice=="Host Online":
     try:has_dir=_import_directory().configured()
     except Exception:has_dir=False
     if has_dir:
      if not run_create_room():
       window.caption(b"Multiplayer   |   Up / Down move   |   Z confirms   |   X back")
       prev=0x3ffff;continue
     if "start_online_session" in globals():
      res=_start_seamless("online")
      if res in (0,1):return res
     else:
      save_temp.cleanup();raise SystemExit(75)
    elif choice=="Host Lockstep (Beta)":
     status_msg=_run_lockstep_host()
     window.caption(b"Multiplayer   |   Up / Down move   |   Z confirms   |   X back")
     prev=0x3ffff
    elif choice=="Join Lockstep (Beta)":
     lcode=run_text_prompt("ROOM CODE","",5,False,True)
     prev=0x3ffff
     if lcode:
      status_msg=_run_lockstep_guest(lcode)
     window.caption(b"Multiplayer   |   Up / Down move   |   Z confirms   |   X back")
     prev=0x3ffff
    elif choice=="Controls":
     run_controls_menu()
     window.caption(b"Multiplayer   |   Up / Down move   |   Z confirms   |   X back")
     prev=0x3fffff
    elif choice=="Browse Lobbies":
     run_lobby_browser()
     window.caption(b"Multiplayer   |   Up / Down move   |   Z confirms   |   X back")
     prev=0x3ffff
    elif choice=="Return to Solo":
     if "stop_online_session" in globals():
      stop_online_session()
      if hasattr(window,"inviteLAN"):window.inviteLAN(b"")
      online_mode="";room=None;items=_rebuild_items();cursor=0;status_msg="Returned to solo."
     else:
      save_temp.cleanup();raise SystemExit(76)
    elif choice=="Show Invite":
     if hasattr(window,"inviteLAN"):window.inviteLAN(None)
     status_msg="Copied invite link!"
    elif choice=="Join Link":
     import ipaddress
     from urllib.parse import urlparse
     clip=_read_clipboard()
     ok=bool(re.fullmatch(r"https://(?:[a-z0-9-]+\.(?:free\.pinggy\.net|trycloudflare\.com)|[a-z0-9.-]+/r/[A-HJ-NP-Z2-9]{5})/\?room=[A-Za-z0-9_-]{24}",clip))
     if not ok and re.fullmatch(r"http://[0-9a-zA-Z.-]+:8765/?(?:\?room=[A-Za-z0-9_-]{24})?",clip):
      h=urlparse(clip).hostname or ""
      if h.endswith(".local"):
       ok=True
      else:
       try:ok=ipaddress.IPv4Address(h).is_private
       except ValueError:ok=False
     if ok:
      status_msg=_choose_join_mode(clip)
      window.caption(b"Multiplayer   |   Up / Down move   |   Z confirms   |   X back")
      prev=0x3ffff
     else:
      status_msg="Copy a valid room link first."
   raw=bytearray(render())
   scene=cache.get((tuple(items),cursor,status_msg,online_mode,ui_style),lambda:ex3ui.multiplayer.paint_menu(items,cursor,online_mode,status_msg))
   ex3ui.present(raw,scene)
   window.present((c.c_char*len(raw)).from_buffer(raw))
   time.sleep(max(0,t0+1/60-time.monotonic()))

 def run_title_menu():
  reset_title_screen()
  online_mode=os.getenv("RBO_ONLINE_MODE","")
  room=globals().get("lan")
  if getattr(room,"is_noop",False):room=None
  if online_mode and room is not None and not os.getenv("EX3_TEST_MUTE") and not os.getenv("LAN_RETURN_TITLE"):
   os.environ["LAN_RETURN_TITLE"]="1"
   res=run_waiting_room(room,online_mode)
   if res in (0,1):return res
   if res=="solo":
    online_mode="";room=None
  def _build_mp_hint():
   if os.getenv("EX3_TEST_MUTE"):return None
   if ui_style=='original' and not online_mode:return None
   return ex3ui.multiplayer.title_hint(online_mode,getattr(room,"code",""),"Ctrl" if sys.platform=="win32" else "Cmd")
  mp_hint=_build_mp_hint()
  window.caption(b"EX3   |   Up / Down move   |   Z confirms   |   X back   |   F2 Controls")
  wait_rel=bool(online_mode)
  _wt=[0,0.0,0.0,0.0,0]
  while True:
   t0=time.monotonic()
   key=window.pollKeys()
   if key<0:save_temp.cleanup();raise SystemExit(0)
   unfocused=bool(key&0x40000)
   if unfocused:
    key=0
   else:
    if key&0x10000:key=(key&~0x10000)|32
    if (key&(0x200000|64)) and not wait_rel:
     run_controls_menu()
     window.caption(b"EX3   |   Up / Down move   |   Z confirms   |   C or F2 Controls")
     wait_rel=True;continue
    key&=~0x20000
    if wait_rel:
     wait_rel=bool(key&(0x3f|128))
     key=0
   put(gate+0x8014,key);put(gate+0x8050,key)
   for slot in (1,2):put(gate+0x8050+4*slot,0);put(gate+0x8014+16*slot,0)
   _ta=time.perf_counter()
   code=call(0x478390)&255
   step_sound_fades()
   _tb=time.perf_counter()
   tbuf=render()
   _tc=time.perf_counter()
   if mp_hint is not None:
    tb=bytearray(tbuf)
    ex3ui.present(tb,mp_hint)
    tbuf=(c.c_char*len(tb)).from_buffer(tb)
   window.present(tbuf)
   if _sys.platform=='win32' and _wt[4]<8:
    _td=time.perf_counter()
    _wt[0]+=1;_wt[1]+=_tb-_ta;_wt[2]+=_tc-_tb;_wt[3]+=_td-_tc
    if _wt[0]==15:
     print(f"WIN title ms call={_wt[1]*1000/15:.1f} render={_wt[2]*1000/15:.1f} present={_wt[3]*1000/15:.1f}",flush=True)
     _wt=[0,0.0,0.0,0.0,_wt[4]+1]
   if code==0:
    print("Title menu Exit selected",flush=True)
    save_temp.cleanup()
    raise SystemExit(0)
   if code==2:
    mode_id=call(0x433fb0)
    print("Title menu mode selected",mode_id,flush=True)
    if mode_id==1:init_records()
    return mode_id
   if code==5:
    print("Title menu View Ranking selected",flush=True)
    run_title_ranking()
    reset_title_screen()
    window.caption(b"EX3   |   Up / Down move   |   Z confirms   |   X back   |   F2 Controls")
    wait_rel=True
   elif code==6:
    print("Title menu Online Mode selected",flush=True)
    res=run_multiplayer_menu()
    if res in (0,1):return res
    reset_title_screen()
    mp_hint=_build_mp_hint()
    window.caption(b"EX3   |   Up / Down move   |   Z confirms   |   X back   |   F2 Controls")
    wait_rel=True
   elif code==7:
    print("Title menu Utility selected",read(0x251281c)[0],flush=True)
    reset_title_screen()
    ucur=0;uprev=0x3fffff;ucache=ex3ui.SceneCache(8)
    window.caption(b"Utility   |   Up / Down move   |   Z select   |   X back")
    while True:
     ut0=time.monotonic()
     uk=window.pollKeys()
     if uk<0:save_temp.cleanup();raise SystemExit(0)
     if uk&0x40000:time.sleep(0.016);continue
     if uk&0x10000:uk=(uk&~0x10000)|32
     upr=uk&~uprev;uprev=uk
     u_opts=[
      "Controls (Key Bindings)",
      f"UI Style: {'Modern' if ui_style=='modern' else 'Original'}",
      "Game Utility / Replays",
      "Back",
     ]
     if upr&4:ucur=(ucur-1)%len(u_opts)
     elif upr&8:ucur=(ucur+1)%len(u_opts)
     elif upr&32:break
     elif ucur==1 and (upr&(1|2|16)):
      toggle_ui_style()
     elif upr&16:
      if ucur==0:
       run_controls_menu()
       window.caption(b"Utility   |   Up / Down move   |   Z select   |   X back")
       uprev=0x3fffff
      elif ucur==2:
       run_title_utility()
       break
      else:break
     u_opts=[
      "Controls (Key Bindings)",
      f"UI Style: {'Modern' if ui_style=='modern' else 'Original'}",
      "Game Utility / Replays",
      "Back",
     ]
     uraw=bytearray(render())
     usc=ucache.get((ucur,ui_style),lambda opts=u_opts:ex3ui.multiplayer.paint_menu(opts,ucur,"","",title_override="UTILITY"))
     ex3ui.present(uraw,usc)
     window.present((c.c_char*len(uraw)).from_buffer(uraw))
     time.sleep(max(0,ut0+1/60-time.monotonic()))
    reset_title_screen()
    mp_hint=_build_mp_hint()
    window.caption(b"EX3   |   Up / Down move   |   Z confirms   |   X back   |   F2 Controls")
    wait_rel=True
   time.sleep(max(0,t0+1/60-time.monotonic()))
 def import_legacy_characters():
  dest=work/'characters'
  marker=dest/'.legacy-imported'
  if marker.is_file():
   return
  seen_sha={hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.glob('class-*.sv4')} if dest.is_dir() else set()
  cands=[]
  for src_dir in (savedata_seed_dir,savedata_root):
   if not src_dir.is_dir():continue
   for p in sorted(src_dir.iterdir(),key=lambda x:x.name.lower()):
    if p.is_file() and re.fullmatch(r'chr_data(?:0[1-9]|[12][0-9]|30)\.sv4',p.name.lower()) and p.stat().st_size==0x66c:
     cands.append(p)
  if not cands:
   return
  tmp_slot=save_root/'chr_data30.sv4'
  imported=0
  try:
   for p in cands:
    blob=p.read_bytes()
    h=hashlib.sha256(blob).hexdigest()
    if h in seen_sha:
     continue
    tmp_slot.write_bytes(blob)
    if call(0x456a90,29,gate+0xd000)!=1:
     continue
    job=read(gate+0xd000)[0]
    if not 2<=job<=13:
     continue
    for slot in (1,2,3):
     sfx='' if slot==1 else f'-s{slot}'
     out=dest/f'class-{job}{sfx}.sv4'
     if not out.exists():
      dest.mkdir(parents=True,exist_ok=True)
      out.write_bytes(blob)
      seen_sha.add(h)
      imported+=1
      break
  except Exception as e:
   print('Legacy save import error:',e,flush=True)
  finally:
   tmp_slot.unlink(missing_ok=True)
  dest.mkdir(parents=True,exist_ok=True)
  marker.write_text(str(imported)+'\n',encoding='utf-8')
  if imported:
   print(f'Imported {imported} character save(s) into {dest}',flush=True)

 if interactive:
  if not os.getenv('EX3_TEST_MUTE'):import_legacy_characters()
  run_title_menu()
 def open_lobby_room():
  # Hall of Fame (0x45ac80 -> 0x43bc60 -> 0x469360) wipes the pad allocator pool
  # used by the 3 lobby player structs at 0x4a2920; rebuild them before Lobby opens.
  call(0x469360);call(0x407630)
  for _s in range(3):call(0x456780,_s,0xffffffff)
  for _i in range(3):call(0x407e30,0x4a2920+0x1018*_i,_i)
  # Empty map slots are -1. Zero is a real id, and the name lookup then
  # reads a null path. Map 0x96 is the one the lobby always loads.
  # Texture create reads the device at 0xa2ef28, which the title leaves unset.
  keep=(0x4a5974,0x4a596c,0x4a6468,0x4a63e0,0x4a63e4,0x4a64e8,0x4a5e7c)
  saved={addr:read(addr)[0] for addr in keep}
  arm_view()
  # Enumerate the original formats so texture create has a 4444 descriptor.
  if call(0x4104d0)!=1:raise OSError('texture formats')
  if read(0xbc7be8)[0]==0 and call(0x43a6d0)!=1:raise OSError('fonts')
  put(0x4a64d0,0xffffffff)
  if call(0x408820)!=1:raise OSError('skill script')
  call(0x424ff0)
  call(0x443580)
  if read(0xbd349c)[0]==0 and call(0x444e10)!=1:raise OSError('actors')
  if read(0xb07958)[0]==0 and call(0x435ae0)!=1:raise OSError('map names')
  # Stage00.fob is the lobby script. SetLoadCharaList fills the character ids.
  # 0x409020 does this and also resets the menu, so call only these two.
  if call(0x434110,0)!=1:raise OSError('lobby script')
  call(0x4250d0)
  if call(0x434220)!=1:raise OSError('lobby init')
  if call(0x4090f0,0)!=1:raise OSError('lobby files')
  for _ in range(8):call(0x4340e0)
  for addr,value in saved.items():put(addr,value)
 open_lobby_room()
 if not 0<=read(0x25109c8)[0]<=13:put(0x25109c8,0)
 for t in range(500):
  # The lobby script starts a fade. The original steps it once a frame.
  call(0x472df0)
  if read(0x22e84ec+0x974)[0]:call(0x444640)
  if t==140 and not interactive:png(render(True),work/'title10.png')
  # Playing has to keep drawing this fade. A long stretch with no window
  # update is what gets the app force-quit.
  if interactive and t%4==0:
   _present_lobby(render(True,menu=(ui_style!='modern')))
   if window.pollKeys()<0:raise SystemExit
  put(gate+0x8010,16 if t in (145,175) else 0);put(gate+0x8050,read(gate+0x8010)[0])
  assert call(0x40b380)==1
 assert read(0x4a5974)[0]==2
 if not interactive:png(render(True),work/"title11.png")
 pad=read(0x4a2920)[0]
 for t in range(100):
  put(gate+0x8050,16 if t==1 else 0)
  call(0x40b450)
  if t==1:print("input",call(0x469610,pad))
  assert call(0x40b380)==1
 print("player",read(0x4a2964),read(0x25109c8))
 if not interactive:png(render(True),work/"title12.png")
 def step(key):
  put(gate+0x8014,key);put(gate+0x8050,key);call(0x40b450);assert call(0x40b380)==1
 def tap(key):
  step(key)
  for _ in range(65):step(0)
 choices=[]
 # The live game is already on the class card. Walking every class and
 # redrawing it here never reaches the window, so the app looks frozen.
 if not interactive:
  for idx in range(14):
   choice=read(0x25109c8)[0]
   if choice in choices:break
   choices.append(choice)
   shot=render(True)
   if len(choices)==1:
    call(0x43bfc0)
    nxt=render(True)
    changed=sum(a!=b for a,b in zip(shot,nxt))
    if changed<64:raise AssertionError(('tavern did not animate',changed))
   png(shot,work/f'class{choice}.png')
   tap(1)
  print('available',choices)
 if read(0xbc7be8)[0]==0:assert call(0x43a6d0)==1
 font=read(0xbc7be8)[0]
 assert font and all(read(font+i*12)[0] for i in range(6))
 if not interactive:
  tap(16);print('confirm class',read(0x4a2964))
  png(render(True),work/'title13.png')
  assert choices==list(range(2,14)) and read(0x4a2964)[0]==4
  print('PASS: EX3 isolated title through character name entry')
 player=0x4a2920
 def field(offset,n=1):return read(player+offset,n)
 def name_bytes():return bytes(u.mem_read(player+0x160,16))
 def pulse(key):
  step(key);step(0)
 first=bytes(u.mem_read(0x48c718,2));second=bytes(u.mem_read(0x48c718+7,2))
 if not interactive:
  assert name_bytes()==bytes(16) and field(0x15c)[0]==0 and field(0x44)[0]==4
  pulse(16)
  assert name_bytes()[:2]==first and name_bytes()[2:]==bytes(14) and field(0x15c)[0]==1 and field(0x44)[0]==4
  pulse(1)
  assert field(0x154)[0]==1
  pulse(16)
  assert name_bytes()[:4]==first+second and field(0x15c)[0]==2 and field(0x44)[0]==4
  pulse(0x20)
  assert name_bytes()[:4]==first+bytes(2) and field(0x15c)[0]==1 and field(0x44)[0]==4
  pulse(0x20)
  assert name_bytes()==bytes(16) and field(0x15c)[0]==0 and field(0x44)[0]==4
  pulse(0x20)
  assert field(0x44)[0]==3
 # BSS leaves the script slot at 0. The loader treats -1 as "nothing open".
 put(0x4a64d0,0xffffffff)
 assert call(0x408820)==1 and read(0x4a64d0)[0]!=0xffffffff
 if read(0xb07958)[0]==0:assert call(0x435ae0)==1
 for _ in range(70):step(0)
 hotseat=[]
 leader_slot=1
 use_slots=False
 guests_live=False
 guest_save=[]
 reselect=None
 import unicodedata
 def character_dir():
  # Mute/manual tests keep an isolated profile; live play uses work/characters.
  if os.getenv("EX3_TEST_MUTE"):return work/('test-characters-'+str(os.getppid()))
  return work/'characters'
 def decode_save(path,job_id):
  blob=path.read_bytes()
  if len(blob)!=0x66c:raise ValueError('unexpected save length')
  (save_root/'chr_data30.sv4').write_bytes(blob)
  if call(0x456a90,29,gate+0xd000)!=1 or read(gate+0xd000)[0]!=ex3ui.data.engine_job(job_id):raise ValueError('not a save for this class')
  raw=bytes(u.mem_read(gate+0xd000+4,16)).split(b'\x00',1)[0]
  name=''.join(ch for ch in unicodedata.normalize('NFKC',raw.decode('cp932','ignore')) if ch.isalnum())[:7]
  return name,read(gate+0xd000+0x18)[0],read(gate+0xd000+0x20,6)
 slots=ex3ui.saves.SaveSlots(character_dir(),decode_save)
 def pace_frame(deadline):
  now=time.monotonic()
  deadline[0]=max(deadline[0]+1/60,now)
  if deadline[0]>now:time.sleep(deadline[0]-now)
 _hd_scene_buf=[None]
 def present_scene(raw,scene,hd_blits=None):
  if len(raw)==1280*960*4 and hasattr(window,'presentSized'):
   if _hd_scene_buf[0] is None:_hd_scene_buf[0]=bytearray(1280*960*4)
   out=_hd_scene_buf[0]
   out[:]=raw
   ex3ui.present(out,scene,scale=2)
   if hd_blits:
    for bgra,bw,bh,bx,by in hd_blits:
     bstride=bw*4
     for row in range(bh):
      do=((by+row)*1280+bx)*4
      out[do:do+bstride]=bgra[row*bstride:(row+1)*bstride]
   window.presentSized((c.c_char*len(out)).from_buffer(out),2)
   return
  buf=bytearray(raw)
  ex3ui.present(buf,scene)
  if hd_blits and hasattr(window,'presentSized'):
   if _hd_scene_buf[0] is None:_hd_scene_buf[0]=bytearray(1280*960*4)
   out=_hd_scene_buf[0]
   src=memoryview(buf).cast('I')
   dst=memoryview(out).cast('I')
   for y in range(480):
    srow=src[y*640:(y+1)*640]
    d0=y*2*1280
    dst[d0:d0+1280:2]=srow
    dst[d0+1:d0+1280:2]=srow
    dst[d0+1280:d0+2560]=dst[d0:d0+1280]
   for bgra,bw,bh,bx,by in hd_blits:
    bstride=bw*4
    for row in range(bh):
     do=((by+row)*1280+bx)*4
     out[do:do+bstride]=bgra[row*bstride:(row+1)*bstride]
   window.presentSized((c.c_char*len(out)).from_buffer(out),2)
  else:
   window.present((c.c_char*len(buf)).from_buffer(buf))
 _sheet_img_cache=[None]
 _sheet_small_cache={}
 _sheet_big_cache={}
 def ensure_sheet_portrait(job_id):
  if job_id in _sheet_big_cache:return True
  try:
   cs=ex3ui.party.load_custom_portrait(job_id,(130,128))
   cb=ex3ui.party.load_custom_portrait(job_id,(260,256))
   if cs and cb:
    _sheet_small_cache[job_id]=cs
    _sheet_big_cache[job_id]=cb
    return True
   if job_id in ex3ui.data.SECRET_JOBS:
    pac=_game_dir/"DATA"/"DATA01.PAC"
    s=ex3ui.party.load_dat_portrait(pac,job_id,(130,128))
    b=ex3ui.party.load_dat_portrait(pac,job_id,(260,256))
    if s and b:
     _sheet_small_cache[job_id]=s
     _sheet_big_cache[job_id]=b
     return True
    return False
   if _sheet_img_cache[0] is None:_sheet_img_cache[0]=read_archive('C_CREATE02.IMG')
   img=_sheet_img_cache[0]
   if not img:return False
   s=ex3ui.party.load_sheet_portraits(img,(130,128),(job_id,))
   b=ex3ui.party.load_sheet_portraits(img,(260,256),(job_id,))
   if job_id in s and job_id in b:
    _sheet_small_cache[job_id]=s[job_id]
    _sheet_big_cache[job_id]=b[job_id]
    return True
  except Exception:pass
  return False
 if interactive:
  menu_music("chara_select")
 _selected_leader_job=[None]
 if interactive and (not os.getenv('EX3_TEST_MUTE') or os.getenv('EX3_ROSTER_TEST')):
  def pick_roster():
   global use_slots,leader_slot
   hotseat.clear()
   slots.invalidate()
   portraits={}
   portraits_final=set()
   hd_big=_sheet_big_cache
   hd_small=_sheet_small_cache
   def sync_sheet_portraits():
    for r in model.rows:
     j=r['job']
     if j is not None and j not in portraits_final and ensure_sheet_portrait(j):
      portraits[j]=hd_small[j]
      portraits_final.add(j)
   _vis=ex3ui.data.visible_jobs(_cheat_chars_unlocked[0])
   _j0=_selected_leader_job[0] if _selected_leader_job[0] in _vis else read(0x25109c8)[0]
   if _j0 not in _vis:put(0x25109c8,2);_j0=2
   model=ex3ui.party.PartySetup(slots,_j0,cheat_unlocked=_cheat_chars_unlocked[0])
   sync_sheet_portraits()
   found=[(s,info.name,info.level) for s in ex3ui.data.SLOTS if (info:=slots.info(model.rows[0]['job'],s)).exists]
   print('party saves',model.rows[0]['job'],found)
   cache=ex3ui.SceneCache()
   # Initial class already settled for 70 ticks before pick_roster opened.
   card=[read(0x25109c8)[0],70,0]   # job on the card, engine ticks since it changed, input cooldown
   deadline=[time.monotonic()]
   def steer(want):
    # Step the class card faster while fading in so portraits settle cleanly to full opacity.
    want_eng=ex3ui.data.engine_job(want)
    shown=read(0x25109c8)[0]
    if shown!=card[0]:card[:2]=[shown,0]
    if shown!=want_eng and card[2]<=0:
     step(1 if (want_eng-shown)%12<=6 else 2)
     card[1]+=1
     card[2]=4
    else:
     ticks_n=4 if (shown==want_eng and shown not in portraits_final) else 2
     for _ in range(ticks_n):
      step(0)
      card[1]+=1
     card[2]-=1
    return shown
   def draw(key,build,hd_rows=True):
    sync_sheet_portraits()
    tick_tavern_actors(2)
    raw=render(True,menu=False)
    # Wait until EX3's class card has fully faded in (~70 engine ticks) if sheet portraits weren't loaded.
    if card[1]>=70 and card[0] not in portraits_final:
     portraits[card[0]]=ex3ui.party.crop_portrait(render(True,menu=True,hd=False))
     portraits_final.add(card[0])
    hd_blits=ex3ui.party.hd_portrait_blits(model,hd_big,hd_small,include_rows=hd_rows) if hd_big else None
    present_scene(raw,cache.get((key,model.state_key(),tuple(sorted(portraits_final))),build),hd_blits=hd_blits)
    pace_frame(deadline)
   def ask_name(index):
    window.nameEntry(1)
    typed=[]
    model.names[index]=''
    window.caption(f"Name P{index+1}   |   Type a name   |   Return accepts   |   Esc back".encode())
    try:
     while True:
      ch=window.nextNameKey()
      while ch:
       if ch==27:return None
       if ch==13 and typed:return ''.join(typed)
       if ch==8:typed[:]=typed[:-1]
       elif 32<=ch<127 and len(typed)<7 and chr(ch).isalnum():typed.append(chr(ch))
       model.names[index]=''.join(typed)
       ch=window.nextNameKey()
      if window.pollKeys()<0:raise SystemExit
      steer(model.rows[index]['job'])
      draw(('name',index),lambda:ex3ui.party.paint_name(model,index,model.names[index],portraits),hd_rows=False)
    finally:
     model.names.pop(index,None)
     window.nameEntry(0)
   while True:
    window.caption(b"Party setup   |   Up/Down field   |   Left/Right change   |   Z start   |   C delete save   |   X back")
    previous=0x3ffff
    v_hold_since=None
    banner_until=0.0
    while True:
     key=window.pollKeys()
     if key<0:raise SystemExit
     esc_pressed=bool((key&0x10000) and not (previous&0x10000))
     pressed=0 if key&0x50000 else key&~previous&0x7f
     previous=key
     now_t=time.monotonic()
     if (key&128) and not (key&0x50000) and not model.cheat_unlocked and model.confirm_delete is None:
      if v_hold_since is None:v_hold_since=now_t
      elif now_t-v_hold_since>=_CHEAT_HOLD_SECONDS:
       _cheat_chars_unlocked[0]=True
       model.unlock_cheat()
       v_hold_since=None
       banner_until=now_t+4.0
       _play_cheat_unlock_se()
       if hasattr(window,"showToast"):
        try:window.showToast(b"Secret unlocked: Bongun & Munak!")
        except Exception:pass
     else:
      v_hold_since=None
     if banner_until and now_t>=banner_until:
      model.banner=''
      banner_until=0.0
     if esc_pressed and model.confirm_delete is not None:
      model.confirm_delete=None
      continue
     action=model.handle(pressed)
     if action=='deleted':
      banner_until=now_t+3.0
      try:
       sd=effect_bytes('sys_se02.wav')
       if sd:window.playCue(2,sd,len(sd),0)
      except Exception:pass
      if hasattr(window,"showToast"):
       try:window.showToast(model.banner.encode())
       except Exception:pass
     if esc_pressed or action=='back':
      save_temp.cleanup();raise SystemExit(73)
     if action=='start':break
     focus=model.rows[model.focused[0]]['job']
     steer(focus if focus is not None else model.rows[0]['job'])
     draw('party',lambda:ex3ui.party.paint(model,portraits),hd_rows=(model.confirm_delete is None))
    hotseat.clear()
    cancelled=False
    for index,job_id,slot in model.players()[1:]:
     info=slots.info(job_id,slot)
     if info.exists:hotseat.append((job_id,info.name,slot,True))
     else:
      nm=ask_name(index)
      if nm is None:
       hotseat.clear()
       cancelled=True
       break
      hotseat.append((job_id,nm,slot,False))
     print('hotseat',index+1,job_id,hotseat[-1][1],'slot',slot)
    if not cancelled:break
   leader_job=model.rows[0]['job']
   _selected_leader_job[0]=leader_job
   want_eng=ex3ui.data.engine_job(leader_job)
   while not (steer(leader_job)==want_eng and card[1]>2):
    if window.pollKeys()<0:raise SystemExit
    draw('party',lambda:ex3ui.party.paint(model,portraits))
   use_slots=True
   leader_slot=model.rows[0]['slot']
   print('Chosen class',leader_job,'slot',leader_slot)
  pick_roster()
  reselect=pick_roster
  window.caption(b"Opening character...")
 elif interactive:
  def choose_class(caption):
   window.caption(caption)
   previous=0x3ffff
   deadline=time.monotonic()
   while True:
    key=window.pollKeys()
    if key<0:raise SystemExit
    esc_pressed=bool((key&0x10000) and not (previous&0x10000))
    if esc_pressed:save_temp.cleanup();raise SystemExit(73)
    if not key&0x10000:
     pressed=key&~previous
     if pressed&32:save_temp.cleanup();raise SystemExit(73)
     if pressed&16:return
     if pressed&3 in (1,2):tap(pressed&3)
     tick_tavern_actors(2)
     _present_lobby(render(True,menu=(ui_style!='modern')))
    previous=key
    now=time.monotonic()
    deadline=max(deadline+1/60,now)
    if deadline>now:time.sleep(deadline-now)
  choose_class(b"Choose class   |   Left / Right   |   Z confirms   |   X / Esc title")
  reselect=lambda:choose_class(b"Choose class   |   Left / Right   |   Z confirms   |   X / Esc title")
  window.caption(b"Opening character...")
 else:
  for _ in range(int(os.getenv('EX3_CLASS_NEXT','0'))):tap(1)
 def enter_creation():
  # Z on the class card opens name entry (creation state 4).
  for _ in range(3):
   tap(16)
   for _ in range(70):step(0)
   if field(0x44)[0]>=4:return True
  return False
 assert enter_creation() and field(0x44)[0]==4 and field(0x14c,3)==(0,28,0) and field(0x15c)[0]==0
 def prepare_graphics():
  # The device enumerates texture formats. GetCaps succeeds so the original loader can build surfaces.
  # The view matrix may already be armed so the tavern can sit behind the character card.
  arm_view()
  assert read(0xa2ed64,3)==(0,180,0)
  assert call(0x4104d0)==1
  if not read(0x2553b14)[0]:assert call(0x43acf0)==1 and read(0x2553b14)[0]
  if read(0xbd349c)[0]==0:assert call(0x444e10)==1
  if not read(0x25109c0)[0]:assert call(0x455770)==1 and read(0x25109c0)[0]!=0
  # Skill names are image strips. The loader also replaces the portrait ids, so put those back.
  portrait=read(0x4a63e4)[0],read(0x4a64e8)[0],read(0x4a5e7c)[0]
  if read(0x4a64d4)[0]==0:assert call(0x406c70)==1
  elif read(0x4a64ec)[0]==0:assert call(0x406bb0)==1
  put(0x4a63e4,portrait[0]);put(0x4a64e8,portrait[1]);put(0x4a5e7c,portrait[2])
  # The typed name is painted into its own sheet. The sheet has to exist before the first letter.
  # Loading the room may allocate the name sheet without setting up
  # glyph dimensions. Always initialize slot zero before drawing its text.
  call(0x475210,0,2,0,0xff,0xff,0xff)
  if not read(0x25699d0)[0]:assert call(0x475500)==1
  call(0x4753b0,0,0,player+0x160)
  # Skill levels on the creation page spend from this pool. It has to exist
  # before the first point, or the effect list is empty.
  if not read(0x251fcc4)[0]:
   if call(0x4624b0)!=1 or not read(0x251fcd0)[0]:
    raise OSError('character skill effects')
  # The English skill name plates shown in the skill tree's detail panel.
  plates=[]
  for n in (1,2,3):
   raw=imgs.get(f'SKILL_NAME0{n}.IMG') or archive_bytes(f'SKILL_NAME0{n}.IMG')[0]
   w,h=struct.unpack_from('<II',raw,12) if raw and len(raw)>=20 else (0,0)
   plates.append((raw[20:],w,h) if w and len(raw)==20+w*h*4 else None)
  ex3ui.skills.set_plates(plates)
 def frame(key=0):
  if read(0x22e84ec+0x974)[0]:call(0x444640)
  call(0x43bfb0)
  call(0x472df0)
  put(gate+0x8014,key);put(gate+0x8050,key);call(0x40b450)
  res=call(0x40b380)
  if res==1:
   for _slot in range(3):
    put(gate+0x8014+16*_slot,0);put(gate+0x8050+4*_slot,0)
   call(0x43bfc0)
   call(0x43bfe0)
   _clamp_tavern_secret_poses()
  return res
 def show_page(text):
  window.caption(text)
  if interactive:tick_tavern_actors(2)
  elif read(0x22e84ec+0x974)[0]:call(0x43bfc0)
  if ui_style=='modern':
   if read(0x4a5974)[0]==4 and read(0x4a63ec)[0]!=0 and read(0x4a63e8)[0] in (4,6) and '_get_tavern_scene' in globals():
    present_scene(render(True,menu=False),_get_tavern_scene())
   else:
    _present_lobby(render(True,menu=False))
  else:
   _present_lobby(render(True))
 manual=interactive and (not os.getenv("EX3_TEST_MUTE") or os.getenv("EX3_MANUAL_TEST"))
 def has_profile():
  job_now=_selected_leader_job[0] if _selected_leader_job[0] in ex3ui.data.JOBS else read(0x25109c8)[0]
  if use_slots:return slots.exists(job_now,leader_slot)
  return slots.legacy_path(job_now).is_file()
 created_hotkeys=None
 if manual:
  menu_deadline=[time.monotonic()]
  def pace():
   now=time.monotonic()
   if menu_deadline[0]>now:time.sleep(menu_deadline[0]-now)
   menu_deadline[0]=max(menu_deadline[0],now)+1/60
  cells={}
  for index in range(5*14):
   addr=0x48c718+index*7
   label=unicodedata.normalize("NFKC",bytes(u.mem_read(addr,2)).decode('cp932','replace'))
   if len(label)==1:cells[ord(label)]=addr
  prepare_graphics()
 if manual and not has_profile():
  # Creation: name (4), status tree (5), skill tree (6), confirm (7), created (8).
  # Both trees: Left/Right select, Up raises, Down lowers, Z next, X back.
  cache=ex3ui.SceneCache()
  bindings=ex3ui.hotkeys.Bindings()
  guide_open=False
  create_guide_scroll=[0]
  create_guide_all=[False]
  skill_focus=[None]
  previous=0
  held=[0,0]
  def class_now():return _selected_leader_job[0] if _selected_leader_job[0] in ex3ui.data.JOBS else read(0x25109c8)[0]
  def typed_name():
   return unicodedata.normalize("NFKC",name_bytes().split(b'\0',1)[0].decode("cp932","replace"))
  def skill_levels():
   sids=ex3ui.data.class_skills(class_now())
   levels,base,maxima=read(player+0x1c0,300),read(player+0x670,300),read(player+0xb20,300)
   return {s:levels[s] for s in sids},{s:base[s] for s in sids},{s:maxima[s] for s in sids}
  def creation_scene(state):
   job_now,name=class_now(),typed_name()
   if state==4:return ('name',job_now,name),lambda:ex3ui.creation.paint_name(job_now,name)
   values=tuple(1+v for v in field(0x17c,6))
   levels,base,maxima=skill_levels()
   learned=tuple(sorted(levels.items()))
   if guide_open and state in (5,6):
    view=ex3ui.status.StatusView(job_now,name,values,0,0,levels)
    return ('moves',job_now,name,values,learned,state,create_guide_scroll[0],create_guide_all[0]),lambda:ex3ui.guide.paint(view,state-4,scroll=create_guide_scroll[0],show_all=create_guide_all[0])
   if state==5:
    bonus=read(0x25109c8+0x3c,6)
    view=ex3ui.status.StatusView(job_now,name,values,read(0x25109c8+0x38)[0],field(0x178)[0],levels,bonus)
    return ('status',view[:5],learned,bonus),lambda:ex3ui.status.paint(view)
   keys=tuple(sorted(bindings.map.items()))
   if state==6:
    view=ex3ui.skills.SkillView(job_now,name,levels,base,focused_skill(),read(0x25109c8+0x504)[0],bindings)
    return ('skills',job_now,name,learned,skill_focus[0],view.points,keys),lambda:ex3ui.skills.paint(view)
   bonus=read(0x25109c8+0x3c,6)
   return ('confirm',job_now,name,values,learned,keys,bonus),lambda:ex3ui.creation.paint_confirm(job_now,name,values,levels,bindings,bonus=bonus)
  def select_skill(sid):
   # The engine page can only select skills it lists (maximum > 0).
   skill_focus[0]=sid
   if skill_levels()[2].get(sid):
    put(player+0x1b0,sid);call(0x4089a0,player)
  def focused_skill():
   job_now=class_now()
   if skill_focus[0] not in ex3ui.data.class_skills(job_now):
    sid=field(0x1b0)[0]
    select_skill(sid if sid in ex3ui.data.class_skills(job_now) else ex3ui.skills.layout(job_now)[1][0])
   return skill_focus[0]
  def leave_name_entry():
   # Clear typed letters immediately, then pulse X to return to class select.
   for _ in range(16):
    if not field(0x15c)[0]:break
    call(0x407cf0,player+0x14c)
   for _ in range(12):
    if field(0x44)[0]<4:return
    pulse(32)
  sword_lv40_applied=[False]
  while field(0x44)[0]<8:
   state=field(0x44)[0]
   prev_state=state
   if state<4:
    if sword_lv40_applied[0]:
     _reset_record_lv1(0x25109c8)
     sword_lv40_applied[0]=False
    reselect()
    bindings=ex3ui.hotkeys.Bindings()
    skill_focus[0]=None
    previous=0
    if not enter_creation():
     show_page(b"Choose class   |   Z or Return to confirm")
     pace();continue
    if has_profile():break
    continue
   window.nameEntry(int(state==4))
   typing=state==4 and window.typingName()
   key=window.pollKeys()
   if key<0:raise SystemExit
   if key&0x40000:
    time.sleep(.016);continue
   pressed=key&~previous
   previous=key
   # Holding an arrow repeats it, so stats can be raised quickly.
   arrows=key&0xf
   held[:]=[arrows,held[1]+1] if arrows and arrows==held[0] else [arrows,0]
   if held[1]>=18 and (held[1]-18)%4==0:pressed|=arrows
   engine=0
   if state in (5,6) and (guide_open or pressed&128):
    if pressed&128 or guide_open and pressed&32:
     guide_open=not guide_open
     if guide_open:create_guide_scroll[0]=0;create_guide_all[0]=False
    elif guide_open and pressed&64:create_guide_all[0]=not create_guide_all[0];create_guide_scroll[0]=0
    elif guide_open and pressed&4:create_guide_scroll[0]=max(0,create_guide_scroll[0]-1)
    elif guide_open and pressed&8:create_guide_scroll[0]+=1
    held[:]=[0,0]
   elif state in (5,6,7) and not guide_open and (pressed&64):
    toggle_ui_style()
    held[:]=[0,0]
   elif state==4:
    while (ch:=window.nextNameKey()):
     if ch==13:
      call(0x40a0d0,player)
      break
     if ch==27 or (ch==8 and not field(0x15c)[0]):
      leave_name_entry()
      break
     if ch==8:call(0x407cf0,player+0x14c)
     elif ch in cells:call(0x407c10,player+0x14c,cells[ch])
     call(0x4753b0,0,0,player+0x160)
    if not typing:
     if pressed&0x10000:leave_name_entry()
     else:engine=key&0x3f
   elif state==5:
    if ui_style=='original':
     engine=pressed&0x3f
    else:
     # The engine page lists stats vertically; the tree shows them as columns.
     for bit,mapped in ((2,4),(1,8),(4,1),(8,2),(16,16),(32,32)):
      if pressed&bit:
       engine=mapped
       break
   elif state==6:
    if ui_style=='original':
     engine=pressed&0x3f
    else:
     job_now=class_now()
     sid=focused_skill()
     if pressed&3:select_skill(ex3ui.skills.navigate(job_now,sid,1 if pressed&1 else -1))
     elif pressed&12 and field(0x1b0)[0]==sid:engine=1 if pressed&4 else 2
     elif pressed&16:engine=16
     elif pressed&32:engine=32
     for name,bit in ex3ui.hotkeys.KEYS:
      if pressed&bit and ex3ui.data.bindable(sid,job_now) and skill_levels()[0].get(sid):
       print('hotkey',name,'bound' if bindings.toggle(bit,sid) else 'cleared',sid,ex3ui.data.skill(job_now,sid).name)
   else:
    engine=pressed&0x30
   # The engine ignores a page for 60 frames (player+0x100c) while its windows
   # slide in. Those windows are hidden behind the trees, so the wait only drops presses.
   if ui_style=='modern' and state>=5:put(player+0x100c,0)
   step(engine)
   state=field(0x44)[0]
   if prev_state==4 and state==5:
    if typed_name().strip().lower()=='sword':
     _apply_sword_lv40_cheat(0x25109c8,ex3ui.data.engine_job(class_now()))
     sword_lv40_applied[0]=True
     _play_cheat_unlock_se()
     if hasattr(window,"showToast"):
      try:window.showToast(b"Cheat activated: Level 40!")
      except Exception:pass
    elif sword_lv40_applied[0]:
     _reset_record_lv1(0x25109c8)
     sword_lv40_applied[0]=False
   if state>=8:break
   if state<4:continue
   if state==6:bindings.prune(read(player+0x1c0,300))
   tick_tavern_actors(2)
   if ui_style=='original' and not guide_open:
    window.caption({4:b"Name entry (Original UI)   |   Type or arrows   |   Z / Return accepts",
                    5:b"Status (Original UI)   |   Up/Down stat   |   Left/Right edit   |   V Moves   |   C Modern UI",
                    6:b"Skills (Original UI)   |   Up/Down skill   |   Left/Right edit   |   V Moves   |   C Modern UI",
                    7:b"Confirm (Original UI)   |   Z creates character   |   X back   |   C Modern UI"}[state])
    _present_lobby(render(True))
   else:
    window.caption(b"Move guide   |   V or X to return" if guide_open else {4:b"Name entry   |   Type a name   |   Return accepts   |   Esc back to party setup",
                    5:b"Status tree   |   Left/Right stat   |   Up raises   |   Down lowers   |   Z skill tree   |   C Original UI",
                    6:b"Skill tree   |   Left/Right skill   |   Up raises   |   Down lowers   |   S D F hotkey   |   Z confirm   |   C Original UI",
                    7:b"Confirm   |   Z creates this character   |   X back to skill tree   |   C Original UI"}[state])
    view_key,build=creation_scene(state)
    present_scene(render(True,menu=False),cache.get(view_key,build))
   pace()
  window.nameEntry(0)
  if field(0x44)[0]==8:created_hotkeys=dict(bindings.map)
 if manual and field(0x44)[0]<8:
  # A saved character is loaded over a placeholder made here. Name it directly:
  # a reselect may have moved the letter grid cursor.
  for _ in range(16):
   if field(0x15c)[0]==0:break
   call(0x407cf0,player+0x14c)
  call(0x407c10,player+0x14c,0x48c718)
  call(0x40a0d0,player)
  for _ in range(6):
   if field(0x44)[0]>=8:break
   for _ in range(70):step(0)
   if field(0x44)[0]>=5:pulse(16)
   if window.pollKeys()<0:raise SystemExit
  if field(0x44)[0]!=8:raise RuntimeError(f'placeholder character stopped in creation state {field(0x44)[0]}')
 if manual and field(0x44)[0]==8:
  actor=read(0xadff5c)[0]
  assert actor and field(0x44)[0]==8
  _sync_tavern_secret_sprites()
  print('character created',hex(actor))
  show_page(b"Opening the lobby...")
  if ui_style=='modern':
   # Fast-advance EX3's hidden creation->lobby slide-in so Modern Tavern UI appears cleanly without delay.
   for _ in range(110):
    step(0);step(0);tick_tavern_actors(2)
    if _%16==0:
     _present_lobby(render(True,menu=False))
     if window.pollKeys()<0:raise SystemExit
   assert read(0x4a5e78)[0]==2 and field(0x44)[0]==8 and field(0x100c)[0]==0
   step(0)
   assert read(0x4a5974)[0]==3
   for n in range(90):
    for _ in range(2):
     if read(0x4a5974)[0]!=3:break
     tick_tavern_actors(1);step(0)
    if n%16==0:
     _present_lobby(render(True,menu=False))
     if window.pollKeys()<0:raise SystemExit
    if read(0x4a5974)[0]!=3:break
   else:raise AssertionError('intro did not finish')
   assert read(0x4a5974)[0]==4
   for _ in range(400):
    if read(0x4a63e8)[0]==4:break
    assert frame()==1
    if read(0x4a63e8)[0]!=4:assert frame()==1
    if _%16==0:
     _present_lobby(render(True,menu=False))
     if window.pollKeys()<0:raise SystemExit
   else:raise AssertionError('menu did not reach the choice list')
  else:
   for _ in range(110):
    step(0);step(0);tick_tavern_actors(2);_present_lobby(render(True,menu=True));pace()
    if _%2==0 and window.pollKeys()<0:raise SystemExit
   assert read(0x4a5e78)[0]==2 and field(0x44)[0]==8 and field(0x100c)[0]==0
   step(0)
   assert read(0x4a5974)[0]==3
   for n in range(90):
    for _ in range(2):
     if read(0x4a5974)[0]!=3:break
     tick_tavern_actors(1);step(0)
    _present_lobby(render(True,menu=True));pace()
    if n%2==0 and window.pollKeys()<0:raise SystemExit
    if read(0x4a5974)[0]!=3:break
   else:raise AssertionError('intro did not finish')
   assert read(0x4a5974)[0]==4
   for _ in range(400):
    if read(0x4a63e8)[0]==4:break
    assert frame()==1
    if read(0x4a63e8)[0]!=4:assert frame()==1
    _present_lobby(render(True,menu=True));pace()
    if _%2==0 and window.pollKeys()<0:raise SystemExit
   else:raise AssertionError('menu did not reach the choice list')
 else:
  pulse(16)
  assert name_bytes()[:2]==first and field(0x15c)[0]==1 and field(0x44)[0]==4
  for _ in range(40):
   scroll,rows,col,offset=field(0x14c,4)
   if scroll+offset==rows-1:break
   pulse(8)
  else:raise AssertionError(field(0x14c,4))
  assert col==0
  for _ in range(8):
   if field(0x154)[0]==12:break
   pulse(1)
  assert field(0x154)[0]==12 and name_bytes()[:2]==first
  if not manual:prepare_graphics()
  pulse(16)
  assert field(0x44)[0]==5 and name_bytes()[:2]==first
  for _ in range(70):step(0)
  pulse(16)
  assert field(0x44)[0]==6
  for _ in range(70):step(0)
  pulse(16)
  assert field(0x44)[0]==7 and name_bytes()[:2]==first
  print('PASS: EX3 name entry through creation state 7')
  assert read(0xadff5c)[0]!=0
  for _ in range(70):step(0)
  pulse(16)
  assert field(0x44)[0]==8 and name_bytes()[:2]==first and read(0xadff5c)[0]!=0
  actor=read(0xadff5c)[0]
  print('PASS: EX3 character creation stored the actor',hex(actor))
  def keep_awake():
   if interactive and window.pollKeys()<0:raise SystemExit
  for _ in range(220):
   step(0)
   if _%8==0:keep_awake()
  assert read(0x4a5e78)[0]==2 and field(0x44)[0]==8 and field(0x100c)[0]==0
  step(0)
  assert read(0x4a5974)[0]==3 and read(0x4a2918)[0]==1 and name_bytes()[:2]==first
  print('PASS: EX3 creation returns to lobby mode 3')
  for n in range(90):
   call(0x43bfc0);step(0)
   if n%8==0:keep_awake()
   if read(0x4a5974)[0]!=3:break
  else:raise AssertionError('intro did not finish')
  assert read(0x4a5974)[0]==4
  print('PASS: EX3 intro opens the next menu')
  for _ in range(400):
   if read(0x4a63e8)[0]==4:break
   assert frame()==1
   if _%8==0:keep_awake()
  else:raise AssertionError('menu did not reach the choice list')
 progress=work/'stage-clears'
 job=_selected_leader_job[0] if _selected_leader_job[0] in ex3ui.data.JOBS else read(0x25109c8)[0]
 eng_job=ex3ui.data.engine_job(job)
 persist=interactive and not os.getenv("EX3_TEST_MUTE")
 profile=work/'characters'
 if interactive and os.getenv("EX3_TEST_MUTE") and os.getenv("EX3_SAVE_TEST"):
  profile=work/('test-characters-'+str(os.getppid()))
  persist=True
 if use_slots:
  character=profile/f"class-{job}-s{leader_slot}.sv4"
  location=profile/f"class-{job}-s{leader_slot}.stage"
  source=character if character.is_file() else None
  if source is None and leader_slot==1 and (profile/f"class-{job}.sv4").is_file():source=profile/f"class-{job}.sv4"
  stage_source=location if location.is_file() else None
  if stage_source is None and source is not None and not character.is_file() and leader_slot==1 and (profile/f"class-{job}.stage").is_file():
   stage_source=profile/f"class-{job}.stage"
 else:
  character=profile/f"class-{job}.sv4"
  location=profile/f"class-{job}.stage"
  source=character if character.is_file() else None
  stage_source=location if location.is_file() else None
 scratch=save_root/'chr_data30.sv4'
 record=call(0x4562e0,0)
 decoded=gate+0xd000
 last_saved=None
 def snapshot():return bytes(u.mem_read(record,0x660))
 def describe(data):
  return (hashlib.sha256(data).hexdigest()[:16],struct.unpack_from('<8I',data,24),struct.unpack_from('<2I',data,0x508))
 def decode_slot():
  return call(0x456a90,29,decoded)==1 and read(decoded)[0]==eng_job
 def atomic_write(path,data):
  with tempfile.NamedTemporaryFile(dir=profile,delete=False) as f:
   f.write(data);f.flush();os.fsync(f.fileno())
  os.replace(f.name,path)
 guest_saved={}
 def persist_guest_records():
  for party_slot,job_id,path in guest_save:
   try:
    addr=call(0x4562e0,party_slot)
    if read(addr)[0]!=ex3ui.data.engine_job(job_id):raise ValueError('class changed')
    data=bytes(u.mem_read(addr,0x660))
    if guest_saved.get(party_slot)==data:continue
    u.mem_write(decoded,data)
    if call(0x456b00,29,decoded)!=1 or call(0x456a90,29,decoded)!=1 or bytes(u.mem_read(decoded,0x660))!=data:
     raise ValueError('round trip')
    atomic_write(path,scratch.read_bytes())
    guest_saved[party_slot]=data
    print('saved guest',party_slot+1,job_id,path.name)
   except (OSError,ValueError) as error:
    print('guest save failed',party_slot,error)
 def checkpoint(stage=None):
  global last_saved
  if not persist:return
  data=snapshot()
  try:
   if data!=last_saved:
    if read(record)[0]!=eng_job or call(0x456b00,29,record)!=1 or not decode_slot() or u.mem_read(decoded,0x660)!=data:
     raise OSError("EX3 save verification failed")
    atomic_write(character,scratch.read_bytes())
    last_saved=data
    print("saved character",job,describe(data))
   if stage is not None:atomic_write(location,str(stage).encode())
  except OSError as e:
   print("Save failed",e);window.caption(b"Save failed - see live-session.log")
  if guests_live:persist_guest_records()
 if persist:
  try:
   profile.mkdir(exist_ok=True)
   if source is not None:
    saved=source.read_bytes()
    if len(saved)!=0x66c:raise OSError("Unexpected save length")
    scratch.write_bytes(saved)
    if not decode_slot():raise OSError("Invalid character save")
    last_saved=bytes(u.mem_read(decoded,0x660))
    u.mem_write(record,last_saved)
    call(0x4563e0,0,player+0x160)
    call(0x456420,0,player+0x194)
    for offset in (0x1c0,0x670):call(0x4564e0,0,player+offset)
    call(0x4753b0,0,0,player+0x160)
    print("loaded character",job,describe(snapshot()))
    if stage_source is not None:
     stage=stage_source.read_bytes()
     if stage.isdigit() and len(stage)<=2 and int(stage)<29:put(0x2553c20,int(stage))
  except OSError as e:
   persist=False
   print("Save protected",e)
   window.caption(b"Cannot read save - Z to play without saving")
   menu_key(render(True,menu=(ui_style!='modern')),16)
 if (persist and profile==work/"characters") or (interactive and os.getenv("EX3_RESUME_TEST")):
  ids=set()
  if use_slots:
   ids={stage_id for stage_id in range(29) if (progress/f"{job}-s{leader_slot}-{stage_id}").is_file()}
   if leader_slot==1:ids|={stage_id for stage_id in range(29) if (progress/f"{job}-{stage_id}").is_file()}
  else:ids={stage_id for stage_id in range(29) if (progress/f"{job}-{stage_id}").is_file()}
  for stage_id in sorted(ids):
   call(0x456750,0,stage_id)
   print("restored stage clear",job,stage_id)
 checkpoint()
 profile_slots=ex3ui.saves.SaveSlots(profile)
 if persist and created_hotkeys is not None:
  try:
   profile_slots.save_hotkeys(job,leader_slot if use_slots else 1,created_hotkeys,legacy=not use_slots)
   print('saved hotkeys',created_hotkeys)
  except OSError as error:print('hotkeys not saved',error)
 _tavern_scene_cache=ex3ui.SceneCache(8)
 def _in_tavern_menu():
  return read(0x4a5974)[0]==4 and read(0x4a63ec)[0]!=0 and read(0x4a63e8)[0] in (4,6)
 def _get_tavern_scene():
  cnt=min(6,read(0x4a6440)[0])
  acts=tuple(read(0x4a6424+4*i)[0] for i in range(cnt))
  cur=read(0x4a6444)[0]
  confirm=(read(0x4a63e8)[0]==6)
  rec=call(0x4562e0,0)
  cls=job if job in ex3ui.data.JOBS else read(rec)[0]
  lv=max(1,read(rec+0x18)[0])
  raw_n=bytes(u.mem_read(rec+4,16)).split(b'\0',1)[0]
  cname=unicodedata.normalize('NFKC',raw_n.decode('cp932','replace')).strip()
  is_ar=bool(call(0x433fb0))
  sig=(acts,cur,confirm,cname,cls,lv,is_ar,ui_style)
  return _tavern_scene_cache.get(sig,lambda:ex3ui.tavern.paint(acts,cur,confirm=confirm,char_name=cname,job_id=cls,level=lv,is_arena=is_ar,ui_style=ui_style))
 _MENU_SE_CH={'sys_se01.wav':1,'sys_se02.wav':2,'sys_se06.wav':3,'sys_se03.wav':4,'sys_se04.wav':9,'new_skill.wav':13}
 def _play_menu_se(name):
  if 'window' not in globals():return
  try:
   data=effect_bytes(name)
   if data:window.playCue(_MENU_SE_CH.get(name,1),data,len(data),0)
  except Exception:pass
 def check_status(key,caption):
  global last_saved
  # The tavern menu maps its cursor to action 1 for Check Status (0040ae70).
  if ui_style=='original':return False
  if not key&16 or read(0x4a5974)[0]!=4 or read(0x4a63e8)[0]!=4:return False
  index=read(0x4a6444)[0]
  if index>=read(0x4a6440)[0] or read(0x4a6424+4*index)[0]!=1:return False
  _play_menu_se('sys_se01.wav')
  from ex3ui.respec import Draft
  raw=snapshot()
  name=unicodedata.normalize('NFKC',raw[4:20].split(b'\0',1)[0].decode('cp932','replace'))
  slot=leader_slot if use_slots else 1
  mapping=profile_slots.load_hotkeys(job,slot)
  draft=Draft(raw,name,read(0x2512614,100),mapping,job_override=job)
  print('Check Status',job,draft.values,draft.points,draft.sp,draft.levels,flush=True)
  background=bytes(render(True,menu=False))
  previous=key
  repeat=0
  scene=None
  while True:
   bits=window.pollKeys()
   if bits<0:checkpoint();raise SystemExit
   if bits&0x40000:
    time.sleep(.016);continue
   pressed=bits&~previous
   repeat=repeat+1 if bits&15 and bits&15==previous&15 else 0
   if repeat>=18 and (repeat-18)%4==0:pressed|=bits&15
   previous=bits
   if scene is None or pressed:
    p_page,p_focus,p_sid,p_moves,p_scroll,p_all=draft.page,draft.focus,draft.sid,draft.moves,draft.move_scroll,draft.move_show_all
    p_vals,p_lvls,p_binds=list(draft.values),dict(draft.levels),dict(draft.bindings.map)
    action=draft.input(pressed)
    if action=='cancel':
     _play_menu_se('sys_se02.wav')
     break
    if action=='save':
     updated=draft.encode()
     if persist:
      try:
       u.mem_write(decoded,updated)
       if call(0x456b00,29,decoded)!=1 or not decode_slot() or bytes(u.mem_read(decoded,0x660))!=updated:
        raise OSError('Build verification failed')
       atomic_write(character,scratch.read_bytes())
       last_saved=updated
      except OSError as error:
       _play_menu_se('sys_se03.wav')
       print('Build not saved',error)
       window.caption(b"Build not saved - Z retries, X goes back")
       continue
      if mapping!=draft.bindings.map:
       try:profile_slots.save_hotkeys(job,slot,draft.bindings.map,legacy=not use_slots)
       except OSError as error:print('Hotkeys not saved',error)
     _play_menu_se('sys_se01.wav')
     u.mem_write(record,updated)
     call(0x4567e0,0)
     call(0x456420,0,player+0x194)
     for offset in (0x1c0,0x670):call(0x4564e0,0,player+offset)
     print('Build updated',draft.values,draft.points,draft.sp,draft.levels,flush=True)
     break
    if pressed:
     if draft.moves!=p_moves:
      _play_menu_se('sys_se01.wav' if draft.moves else 'sys_se02.wav')
     elif draft.page>p_page:
      _play_menu_se('sys_se01.wav')
     elif draft.page<p_page:
      _play_menu_se('sys_se02.wav')
     elif draft.levels!=p_lvls:
      unlocked=any(p_lvls.get(k,0)==0 and v>0 for k,v in draft.levels.items())
      _play_menu_se('new_skill.wav' if unlocked else 'sys_se04.wav')
     elif draft.values!=p_vals:
      _play_menu_se('sys_se04.wav')
     elif draft.bindings.map!=p_binds:
      _play_menu_se('sys_se01.wav')
     elif draft.focus!=p_focus or draft.sid!=p_sid or draft.move_scroll!=p_scroll or draft.move_show_all!=p_all:
      _play_menu_se('sys_se06.wav')
     elif pressed&(12|16|0x200|0x400|0x800):
      _play_menu_se('sys_se03.wav')
    scene=draft.paint()
    window.caption(b"Build moves" if draft.moves else (b"Edit status",b"Edit skills",b"Save build")[draft.page])
   present_scene(background,scene)
   pace()
  # Consume held confirmation so it cannot immediately reopen the menu.
  while True:
   bits=window.pollKeys()
   if bits<0:checkpoint();raise SystemExit
   if not bits&(16|32|65536):break
   time.sleep(.01)
  window.caption(caption)
  return True
 if manual:
  menu_music("sakaba")
  show_page(b"Lobby   |   Up / Down   |   Z confirms   |   X cancels")
  lobby_c_held=bool(window.pollKeys()&64)
  while True:
   key=window.pollKeys()
   if key<0:checkpoint();raise SystemExit
   if key&0x10000:
    if read(0x4a5974)[0]==3:key=0
    else:time.sleep(.02);continue
   if check_status(key,b"Lobby   |   Up / Down   |   Z confirms   |   X cancels"):key=0
   c_down=bool(key&64)
   if c_down and _in_tavern_menu():
    if not lobby_c_held:toggle_ui_style()
    key&=~64
   lobby_c_held=c_down
   k6=key&0x3f
   lobby=frame(k6)
   if lobby==1:
    lobby=frame(k6)
   step_sound_fades()
   if lobby==3:checkpoint();save_temp.cleanup();raise SystemExit(73)
   if lobby in (2,6):break
   if ui_style=='modern':
    if _in_tavern_menu():
     present_scene(render(True,menu=False),_get_tavern_scene())
    else:
     _present_lobby(render(True,menu=False))
   else:
    _present_lobby(render(True))
   pace()
 else:
  for _ in range(20):assert frame()==1
  result=frame(16)
  for _ in range(400):
   if result!=1:break
   result=frame()
  assert result==2
 # Release initial lobby surfaces and SkillPrintInfo.Fob (DAT_004a64d0) cleanly so
 # re-entering the tavern after a stage never collides with Stage00.fob or leaks VRAM.
 for _a in (0x4a63e4,0x4a64e8,0x4a5e7c):
  if read(_a)[0] in (1236,1237,1238):put(_a,0)
 call(0x409150,0)
 def stage_image():
  # Map quads hang off the layer heads. The battle walk starts at the scene
  # root, which does not point at those heads, so that walk draws nothing.
  for fn in (0x40fa00,0x439450,0x472e30,0x468480,0x468a70):call(fn)
  c.memset(frame_buf,0,len(frame_buf))
  paint_layers(frame_buf,hide_solid_white=True)
  return frame_buf,read(0x4b7e48)[0]
 def select_frame(key=0):
  put(gate+0x8014,key);put(gate+0x8050,key);call(0x40b450)
  return call(0x468100)
 if os.getenv("EX3_LIVE") and not getattr(u,"is_native",False) and (work/"math.dylib").is_file():
  u.ctl_flush_tb()
  mathlib=c.CDLL(str(work/"math.dylib"))
  mathlib.installMath.argtypes=[c.c_void_p]
  assert mathlib.installMath(u._uch)==0
 # Guests use independent EX3 character records for the current battle.
 # Only the leader owns the active save and controls the map and shops.
 guest_jobs=[None,None]
 hotseat_records=[]
 for i,item in enumerate(hotseat):guest_jobs[i]=item[0]
 def party_caption():
  labels=[]
  for i,j in enumerate(guest_jobs):
   if j is None:label="off"
   elif i<len(hotseat):label=f"{hotseat[i][1]} slot {hotseat[i][2]}"
   elif j==job:label="copy"
   else:label=f"class {j}"
   labels.append(f"P{i+2} {label}")
  hint="party chosen" if hotseat else "2 / 3 cycle guests"
  window.caption((f"Choose stage | Z confirms | {hint} | "+" | ".join(labels)).encode())
 def cycle_guest(index):
  choices=[None,job]
  if persist:choices.extend(j for j in ex3ui.data.JOBS if j!=job and ((profile/f"class-{j}-s1.sv4").is_file() or (profile/f"class-{j}.sv4").is_file()))
  old=guest_jobs[index]
  guest_jobs[index]=choices[(choices.index(old)+1)%len(choices)] if old in choices else None
  if guest_jobs[0] is None and guest_jobs[1] is not None:
   if index==1:guest_jobs[0]=job
   else:guest_jobs[1]=None
  party_caption()
 def start_party():
  original=[]
  global guests_live
  while len(hotseat_records)<len(hotseat):
   job_id,name,slot,existed=hotseat[len(hotseat_records)]
   path=profile/f"class-{job_id}-s{slot}.sv4"
   loaded=None
   if existed:
    src=path if path.is_file() else (profile/f"class-{job_id}.sv4" if slot==1 else None)
    try:
     if src is None:raise ValueError('missing')
     blob=src.read_bytes()
     if len(blob)!=0x66c:raise ValueError('invalid length')
     scratch.write_bytes(blob)
     if call(0x456a90,29,decoded)!=1 or read(decoded)[0]!=ex3ui.data.engine_job(job_id):raise ValueError('invalid record')
     loaded=bytes(u.mem_read(decoded,0x660))
    except (OSError,ValueError) as err:
     print('guest slot unreadable',slot,err)
     name=name if name and name!='SAVED' else 'Player'
   if loaded is None:
    g_eng=ex3ui.data.engine_job(job_id)
    u.mem_write(decoded,bytes(0x660))
    call(0x456210,decoded)
    put(decoded,g_eng)
    u.mem_write(decoded+4,''.join(chr(ord(v)+0xfee0) for v in name).encode('cp932')+b'\0')
    put(decoded+0x20,10,10,9,9,9,9,0)
    for skill in ((5,7),(12,14),(20,21),(35,36),(54,56),(43,48))[(g_eng-2)//2]:
     put(decoded+0x54+4*skill,1)
    put(decoded+0x504,0)
    if name.strip().lower()=='sword':
     _apply_sword_lv40_cheat(decoded,g_eng,spent_stats=100,spent_skills=2)
    loaded=bytes(u.mem_read(decoded,0x660))
   hotseat_records.append(loaded)
   guest_save.append((len(hotseat_records),job_id,path))
  for slot,j in enumerate(guest_jobs,1):
   if j is None:break
   hot=slot<=len(hotseat_records)
   data=hotseat_records[slot-1] if hot else snapshot()
   if j!=job:
    try:
     if not hot:
      blob_path=profile/f"class-{j}-s1.sv4"
      if not blob_path.is_file():blob_path=profile/f"class-{j}.sv4"
      blob=blob_path.read_bytes()
      if len(blob)!=0x66c:raise ValueError("invalid length")
      scratch.write_bytes(blob)
      if call(0x456a90,29,decoded)!=1 or read(decoded)[0]!=ex3ui.data.engine_job(j):raise ValueError("invalid record")
      data=bytes(u.mem_read(decoded,0x660))
    except (OSError,ValueError) as err:
     print("guest unavailable",slot,err)
     guest_jobs[slot-1:]=[None]*(3-slot)
     break
   addr=call(0x4562e0,slot)
   original.append((addr,bytes(u.mem_read(addr,0x660)),call(0x456790,slot)))
   u.mem_write(addr,data)
   call(0x456780,slot,slot)
  if original:print("local party",call(0x4567c0),guest_jobs)
  guests_live=bool(guest_save)
  return original
 def end_party(original):
  global guests_live
  reset_party_lives()
  for slot,(addr,old,index) in enumerate(original,1):
   if slot<=len(hotseat_records):hotseat_records[slot-1]=bytes(u.mem_read(addr,0x660))
  if guests_live:persist_guest_records()
  guests_live=False
  for slot,(addr,old,index) in enumerate(original,1):
   u.mem_write(addr,old);call(0x456780,slot,index)
   put(gate+0x8050+4*slot,0);put(gate+0x8014+16*slot,0)
 def enter_tavern_mode():
  global audio_pending
  reset_party_lives()
  audio_pending=False
  window.stopCue(-2);window.stopCue(-1)
  active_bgm_banks[-1]=None;active_bgm_banks[-2]=None
  put(0xbc91a4,4);call(0x437380,1)
  call(0x43bec0,0)
  put(0xbc91a0,4)
 def visit_tavern():
  try:
   if read(0x4a64d0)[0]!=0xffffffff:call(0x408840)
   if call(0x409020)!=1 or call(0x4090f0,0)!=1:raise OSError("tavern setup")
   call(0x409270)
   _sync_tavern_secret_sprites()
  except Exception as error:
   if os.getenv("EX3_TEST_MUTE"):raise
   print("tavern did not open",error)
   window.caption(b"Returning to stage selection...")
   return
  menu_music("sakaba")
  window.caption(b"Tavern   |   Arrows move   |   Z confirms   |   X cancels")
  shown_hub=-1
  step=-1
  tavern_c_held=bool(window.pollKeys()&64)
  t_deadline=time.monotonic()
  while True:
   step+=1
   if step>=1400 and os.getenv("EX3_TEST_MUTE"):raise TimeoutError("Tavern did not return to the stage map")
   key=window.pollKeys()
   if key<0:checkpoint();raise SystemExit
   if key&0x10000:
    time.sleep(0.016);t_deadline=time.monotonic();continue
   key&=~0x20000
   if check_status(key,b"Tavern   |   Arrows move   |   Z confirms   |   X cancels"):key=0
   c_down=bool(key&64)
   if c_down and _in_tavern_menu():
    if not tavern_c_held:toggle_ui_style()
    key&=~64
   tavern_c_held=c_down
   put(gate+0x8014,key);put(gate+0x8050,key)
   for slot in (1,2):
    put(gate+0x8050+4*slot,0);put(gate+0x8014+16*slot,0)
   try:
    # Drive both the return-to-tavern transition (0x40b490) and the active Tavern
    # hub (frame) at EX3's exact native 120 Hz tick rate (2 ticks per 60 Hz frame)
    # so there is no speedup on entry and no 0.5x slowdown once inside the Tavern.
    k6=key&0x3f
    _sync_tavern_secret_sprites()
    lobby=1
    for _ in range(2):
     if lobby!=1:break
     lobby=(frame(k6) if read(0x4a5974)[0]==4 else call(0x40b490))&255
    _clamp_tavern_secret_poses()
    # 458600 waits for sound channels 0x14/0x15 to finish fading before opening the Tavern hub.
    # Drain those stale battle-exit fade cues cleanly instead of stalling hub 8 for 4-5 seconds.
    sound=read(0x251fd38)[0]
    if sound:
     _drain=300 if read(0x4a5974)[0] in (0,7,8) else 1
     for channel in (0x14,0x15):
      for _ in range(_drain):
       if call(0x466c60,channel)!=1:break
       call(0x466ab0,sound+channel*0x20)
    _in_tm=(ui_style=='modern' and _in_tavern_menu())
    _tavern_hide_menu[0]=(ui_style=='modern')
    _use_vhd=_use_hd_lobby()
    _tavern_hd_render[0]=_use_vhd
    try:call(0x40f860)
    finally:
     _tavern_hide_menu[0]=False
     _tavern_hd_render[0]=False
    # Scene submission only updates the backing store. The tavern owns
    # its display clock just as the battle and map loops do.
    if _in_tm:
     if _use_vhd:
      present_scene(hd_buf.raw,_get_tavern_scene())
      if os.getenv('EX3_TAVERN_TEST') and step in (90,240,420,600):
       png(bytes(_hd_scene_buf[0]),work/f'clock-tavern{step}.png')
     else:
      _timg=ex3ui.present(bytearray(frame_buf.raw),_get_tavern_scene())
      window.present((c.c_char*len(_timg)).from_buffer(_timg))
      if os.getenv('EX3_TAVERN_TEST') and step in (90,240,420,600):
       png(bytes(_timg),work/f'clock-tavern{step}.png')
    else:
     if _use_vhd:
      window.presentSized(hd_buf,2)
      if os.getenv('EX3_TAVERN_TEST') and step in (90,240,420,600):
       png(hd_buf.raw,work/f'clock-tavern{step}.png')
     else:
      window.present(frame_buf)
      if os.getenv('EX3_TAVERN_TEST') and step in (90,240,420,600):
       png(frame_buf.raw,work/f'clock-tavern{step}.png')
   except Exception as error:
    if os.getenv("EX3_TEST_MUTE"):raise
    print("tavern interrupted",error)
    break
   hub=read(0x4a5974)[0]
   if hub!=shown_hub:
    print("tavern hub",hub,"menu",read(0x4a6468)[0],"player",read(0x4a2964)[0])
    shown_hub=hub
    if hub==4:checkpoint()
   if lobby==3:checkpoint();raise SystemExit(73)
   if lobby==2:
    print("tavern returned to the stage map")
    break
   if lobby==6:
    print("tavern returned to the arena list")
    break
   if lobby not in (0,1):
    if os.getenv("EX3_TEST_MUTE"):raise AssertionError(lobby)
    print("tavern left the hub",lobby)
    break
   now=time.monotonic()
   t_deadline=max(t_deadline+1/60,now-1/240)
   if t_deadline>now:time.sleep(t_deadline-now)
  for _a in (0x4a63e4,0x4a64e8,0x4a5e7c):
   if read(_a)[0] in (1236,1237,1238):put(_a,0)
  call(0x409150,0)
  checkpoint()
 def prepare_title_background():
  # The title counts title_bg pictures in FUN_00433f10 and picks one in
  # FUN_00433f60. This host enters battle without that title.
  if read(0xb29688)[0]==0:call(0x433f10)
  if read(0xb29688)[0]==0:return False
  if read(0xadfd84)[0]==0:call(0x433f60)
  return True
 def setup_result_card():
  if not prepare_title_background():return False
  call(0x45ac80)
  if call(0x45ae80,0)!=1:return False
  call(0x45af30)
  return True
 def setup_ranking():
  if not prepare_title_background():return False
  if call(0x454cf0)==0:return False
  if call(0x454d70,0)==0:return False
  call(0x454e20)
  return True
 def setup_arena_list():
  if call(0x4018d0)!=1:return False
  if call(0x401b60,0)!=1:return False
  return call(0x401ba0)!=0
 def setup_ending():
  if call(0x441ea0)!=1:return False
  return call(0x441f10)!=0
 def setup_ending_scroll():
  if call(0x4247d0)!=1:return False
  if call(0x424820)!=1:return False
  call(0x43ba60)
  return True
 def leave_result_card(code):
  return {0:0xff,2:2,3:0,5:2}.get(code)
 def leave_ranking(code):
  return {0:0xff,2:0xb,3:2}.get(code)
 def leave_arena_list(code):
  return {0:0xff,2:0,3:2}.get(code)
 def leave_ending(code):
  return {0:0xff,2:4,3:7}.get(code)
 def leave_ending_scroll(code):
  return {0:0xff,2:2}.get(code)
 # FUN_0043f9c0 names the mode. The frame function is the one FUN_0043fab0 polls.
 post_battle_screens={
  0x0d:(b"Result   |   Z confirms   |   X cancels",setup_result_card,lambda:call(0x45b860),lambda:call(0x45f060),lambda:call(0x45aef0,0),leave_result_card),
  3:(b"Ranking   |   Z confirms   |   X cancels",setup_ranking,lambda:call(0x454f60),lambda:call(0x455730),lambda:call(0x454dc0,0),leave_ranking),
  7:(b"Stage list   |   Z confirms   |   X cancels",setup_arena_list,lambda:call(0x401c20),lambda:call(0x403290),lambda:call(0x401bd0,0),leave_arena_list),
  10:(b"Ending   |   Z confirms   |   X cancels",setup_ending,lambda:call(0x442070),lambda:call(0x4422f0),lambda:call(0x442030,0),leave_ending),
  0x0e:(b"Ending scroll   |   Z confirms   |   X cancels",setup_ending_scroll,lambda:call(0x424a50),lambda:call(0x424ac0),lambda:call(0x424950,0),leave_ending_scroll),
 }
 def run_battle_screen(mode,spec):
  caption,setup,update,draw,release,leave=spec
  window.caption(caption)
  try:
   if not setup():raise OSError("screen setup")
  except Exception as error:
   if os.getenv("EX3_TEST_MUTE"):raise
   print("screen did not open",hex(mode),error)
   return "quit"
  step=-1
  while True:
   step+=1
   if step>=1800 and os.getenv("EX3_TEST_MUTE"):raise TimeoutError("screen did not leave")
   start=time.monotonic()
   key=window.pollKeys()
   if key<0:checkpoint();raise SystemExit
   if key&0x10000:
    time.sleep(0.016);continue
   key&=~0x20000
   put(gate+0x8014,key);put(gate+0x8050,key)
   for slot in (1,2):
    put(gate+0x8050+4*slot,0);put(gate+0x8014+16*slot,0)
   code=update()&255
   step_sound_fades()
   c.memset(frame_buf,0,len(frame_buf))
   draw()
   window.present(frame_buf)
   if step==0:
    print("result screen open",hex(mode))
    os.environ["EX3_RESULT_SHOWN"]=hex(mode)
   if step in (20,60,120):
    raw=bytes(frame_buf.raw)
    print("result screen",hex(mode),"step",step,"pixels",sum(raw))
    if os.getenv("EX3_RESULT_TEST"):png(raw,work/f"clock-result{mode:x}-{step}.png")
   nxt=leave(code)
   if nxt is not None:
    print("result screen",hex(mode),"returned",code,"next",hex(nxt&0xffffffff))
    release()
    return nxt
   time.sleep(max(0,start+1/60-time.monotonic()))
 def present_battle_result(result):
  # FUN_0043fab0 after 0x43c170. The fade that ends a life stays inside that update.
  mode={2:1,5:3,7:0x0d,8:0x0e,9:10,10:7}[result]
  print("battle result",result,"opens mode",hex(mode))
  call(0x43bec0,0)
  while True:
   if mode in (0,1):return "battle"
   if mode in (2,0xb,0xc):return "title"
   if mode in (6,7):return "map"
   if mode==4:
    window.stopCue(-2);window.stopCue(-1)
    active_bgm_banks[-1]=None;active_bgm_banks[-2]=None
    put(0xbc91a4,4);call(0x437380,1);put(0xbc91a0,4)
    return "tavern"
   if mode==0xff:return "quit"
   spec=post_battle_screens.get(mode)
   if spec is None:
    print("battle result mode not available",hex(mode))
    return "quit"
   window.stopCue(-2);window.stopCue(-1)
   active_bgm_banks[-1]=None;active_bgm_banks[-2]=None
   put(0xbc91a4,mode);call(0x437380,1);put(0xbc91a0,mode)
   mode=run_battle_screen(mode,spec)
   if isinstance(mode,str):return mode
 def arena_stage_select():
  init_records()
  window.stopCue(-2);window.stopCue(-1)
  active_bgm_banks[-1]=None;active_bgm_banks[-2]=None
  put(0xbc91a4,7);call(0x437380,1);put(0xbc91a0,7)
  call(0x4373a0,0xffffffff);call(0x4373d0,0xffffffff)
  if not setup_arena_list():raise OSError("arena list setup")
  previous_arena_key=0
  wait_arena_release=True
  if os.getenv('EX3_TEST_MUTE'):
   window.caption(b"Arena   |   Up / Down select   |   Z confirms   |   X title")
  else:
   party_caption()
  try:
   while True:
    start=time.monotonic()
    key=window.pollKeys()
    if key<0:checkpoint();raise SystemExit
    if key&0x40000:time.sleep(.02);continue
    if key&0x10000:key=(key&~0x10000)|32
    if wait_arena_release:
     wait_arena_release=bool(key&0x3f)
     key=0
    if not hotseat and (not os.getenv('EX3_TEST_MUTE') or os.getenv('EX3_PARTY_TEST')):
     for index,bit in enumerate((0x80000,0x100000)):
      if key&bit and not previous_arena_key&bit:cycle_guest(index)
    previous_arena_key=key
    put(gate+0x8014,key&0x3f);put(gate+0x8050,key&0x3f)
    for slot in (1,2):put(gate+0x8050+4*slot,0);put(gate+0x8014+16*slot,0)
    code=call(0x401c20)&255
    step_sound_fades()
    c.memset(frame_buf,0,len(frame_buf))
    call(0x403290)
    window.present(frame_buf)
    if code==0:
     save_temp.cleanup();raise SystemExit(0)
    if code==3:
     checkpoint()
     window.caption(b"Returning to title...")
     save_temp.cleanup();raise SystemExit(73)
    if code==2:
     window.stopCue(-1)
     selected=read(0xb07948)[0]
     window.caption(b"Loading the selected arena stage...")
     print('PASS: EX3 arena list confirmed stage',selected)
     return selected
    time.sleep(max(0,start+1/60-time.monotonic()))
  finally:
   call(0x401bd0,0)
 while True:
  if interactive and call(0x433fb0)==1:
   cursor=arena_stage_select()
  else:
   put(0xbc91a4,6);call(0x437380,1);put(0xbc91a0,6)
   call(0x4373a0,0xffffffff);call(0x4373d0,0xffffffff)
   assert call(0x467f60)==1 and call(0x467f90)==1
   opened=[i for i in range(read(0x2553b88)[0]+1) if read(0x49ceac+i*8)[0]&4]
   print('PASS: EX3 stage select loaded',read(0x2553b88)[0],read(0x2553c24)[0],'open',opened)
   for _ in range(120):
    _sf_t0=time.monotonic() if interactive else 0
    result=select_frame()
    if interactive:
     window.present(stage_image()[0])
     if window.pollKeys()<0:raise SystemExit
     time.sleep(max(0,_sf_t0+1/60-time.monotonic()))
    if read(0x2553b80)[0]==1 and read(0x2553c2c)[0]==0xff:break
   else:raise AssertionError('stage list did not accept input')
   if interactive:
    menu_music("stage_select")
    previous_map_key=0
    wait_release=True
    if os.getenv('EX3_TEST_MUTE'):
     window.caption(b"Choose stage   |   Left / Right   |   Z or Return to confirm")
    else:
     party_caption()
    while True:
     start=time.monotonic()
     key=window.pollKeys()
     if key<0:raise SystemExit
     if key&0x10000:time.sleep(.02);continue
     if wait_release:
      wait_release=bool(key&0x33)
      key=0
     cursor=read(0x2553c24)[0]
     if not hotseat and (not os.getenv('EX3_TEST_MUTE') or os.getenv('EX3_PARTY_TEST')):
      for index,bit in enumerate((0x80000,0x100000)):
       if key&bit and not previous_map_key&bit:cycle_guest(index)
     # The standalone session has no lobby to cancel back to. Keep the map
     # active on X, including when an attack key is held during the fade.
     if key&32 and not previous_map_key&32:
      print('stage map stays open on X',cursor)
     previous_map_key=key
     result=select_frame(key&19)
     if result==3:
      print('stage selector requested lobby, reopening map')
      call(0x4680b0,0)
      assert call(0x467f60)==1 and call(0x467f90)==1
      continue
     if result==2 or read(0x2553b80)[0]==3:break
     window.present(stage_image()[0])
     time.sleep(max(0,start+1/60-time.monotonic()))
   else:
    if os.getenv('EX3_LIVE')=='test':
     png(stage_image()[0].raw,work/'select.png')
     for n in range(int(os.getenv('EX3_NEXT','0'))):
      select_frame(1)
      for _ in range(90):select_frame()
    cursor=read(0x2553c24)[0]
    result=select_frame(0x10)
   for _ in range(180):
    if result==2:break
    _sf_t0=time.monotonic() if interactive else 0
    result=select_frame()
    if interactive:
     window.present(stage_image()[0])
     if window.pollKeys()<0:raise SystemExit
     time.sleep(max(0,_sf_t0+1/60-time.monotonic()))
   if interactive:
    window.stopCue(-1)
    cursor=read(0xb07948)[0]
    window.caption(b"Loading the selected stage...")
   assert result==2 and read(0x2553b80)[0]==3 and read(0xb07948)[0]==cursor
   print('PASS: EX3 stage select confirmed stage',cursor)
   call(0x4680b0,0)
  pads=[0,0]
  def open_battle():
   put(0xbc91a4,0);put(0xbc91a0,0)
   opened=start_party()
   assert call(0x43bd00)==1 and read(0xbc7dfc)[0]==cursor
   _apply_secret_chara_slots([job]+list(guest_jobs))
   print('PASS: EX3 battle scene opened on stage',cursor)
   assert call(0x46c1c0)==1 and call(0x43be20,0)==1
   _patch_secret_player_slots()
   _reset_battle_modifiers()
   call(0x43bea0)
   _patch_secret_player_slots()
   checkpoint(None if call(0x433fb0) else cursor)
   assert read(0xbc7dfc)[0]==cursor
   _reset_arena_pre_go_guard()
   init_party_lives()
   return opened
  party=open_battle()
  # Buffer C only through basic attack recovery. The engine decides when
  # guard can start. Never patch the actor or replay a released attack.
  guard_ticks=[0,0,0]
  battle_bindings=ex3ui.hotkeys.Bindings(profile_slots.load_hotkeys(job,leader_slot if use_slots else 1))
  if battle_bindings.map:print('skill hotkeys',{ex3ui.hotkeys.key_name(b):ex3ui.data.skill(job,sid).name for b,sid in battle_bindings.map.items()})
  macros=ex3ui.hotkeys.MacroPlayer()
  hotkey_watch=[]
  def buffered_pad(slot,bits,who):
   if not who or bits & (0x30 | 0xf80):  # another action supersedes a queued guard
    guard_ticks[slot]=0
   elif (bits&64 or guard_ticks[slot]) and (read(who+96)[0]&255) in (1,2):
    if bits&64:guard_ticks[slot]=20 if slot else 16
    else:
     guard_ticks[slot]-=1
     return bits|64
   else:guard_ticks[slot]=0
   return bits
  def apply_skill_hotkeys(key):
   # S/D/F replay the bound skill's command on the leader's pad.
   if life_state["active"] and life_state["eliminated"][0]:return key
   hero=read(0xadff5c)[0]
   facing_left=bool(hero and u.mem_read(hero+0x54c,1)[0])
   fired=len(macros.fired)
   key=macros.feed(key,battle_bindings,job,facing_left,lambda sid:read(record+0x54+4*sid)[0]>0)
   if hero and len(macros.fired)>fired:
    stats=read(hero+0x814)[0]
    hotkey_watch[:]=[macros.fired[-1],0,read(stats+0x18,4) if stats else None,set()]
    print('skill hotkey',ex3ui.data.skill(job,hotkey_watch[0]).name,'facing','left' if facing_left else 'right')
   if hotkey_watch and hero:
    hotkey_watch[1]+=1
    hotkey_watch[3].add(read(hero+96)[0]&255)
    if hotkey_watch[1]==90:
     stats=read(hero+0x814)[0]
     print('skill hotkey result',hotkey_watch[0],'hp/sp',hotkey_watch[2],'->',read(stats+0x18,4) if stats else None,'actions',sorted(hotkey_watch[3]))
     hotkey_watch.clear()
   return key
  def update_battle(key):
   players=None
   key=apply_skill_hotkeys(key)
   if (key&64 or any(guard_ticks) or any(v&64 for v in pads)) and not read(0x2563c18)[0] and not key&256:
    players=read(0xadff5c,3)
    key=buffered_pad(0,key,players[0])
   elif any(guard_ticks):guard_ticks[:]=[0,0,0]
   _slot_bits=[key,0,0]
   put(gate+0x8050,key);put(gate+0x8014,key)
   for slot in range(1,len(party)+1):
    bits=pads[slot-1]
    if life_state["active"] and life_state["eliminated"][slot]:bits=0
    if players:bits=buffered_pad(slot,bits,players[slot])
    _slot_bits[slot]=bits
    put(gate+0x8050+4*slot,bits);put(gate+0x8014+16*slot,bits)
   out=call(0x43c170)&255
   _tick_arena_pre_go_guard()
   _tick_secret_player_fixes(_slot_bits)
   _tick_battle_modifiers()
   if _pending_boss_warning[0]:
    _pending_boss_warning[0]=False
    if read(0x256b798)[0]==0:call(0x46de10)
   suppress_eliminated()
   return out
  if os.getenv('EX3_LIVE'):
   while True:
    # Discard menu translations so the renderer uses native geometry hooks.
    import time
    # Finish heavy initial loading before starting the real-time clock.
    for _ in range(2):assert update_battle(0)==1
    actor=read(0xadff5c)[0]
    guard_ticks[:]=[0,0,0]
    macros.reset();hotkey_watch.clear()
    testing_live=os.getenv('EX3_LIVE')=='test'
    if party and interactive:window.caption(f"RBO EX3   |   {1+len(party)} players   |   Esc pause menu   |   K shortcut disabled".encode())
    elif interactive:window.caption(b"RBO EX3   |   Arrows Z/X C V   |   S D F skill hotkeys   |   K clears part   |   Esc pause")
    start=time.monotonic();deadline=start;shown=0
    count=0
    area_test=testing_live and bool(os.getenv("EX3_AREA"))
    encountered=set()
    # The EX3 HUD clock advances 1/120 second per simulation tick.
    # Default to 120 FPS (1 tick/frame); set EX3_FPS=60 for 60 FPS (2 ticks/frame).
    fps120=interactive and not testing_live and os.getenv("EX3_FPS","120")!="60"
    frame_dt=1/120 if fps120 else 1/60
    render_120=fps120
    tgt_fps=120 if fps120 else 60
    sync_native_fps(tgt_fps,tgt_fps)
    fps_t0=time.monotonic();fps_cnt=0
    if interactive and _set_fps_vis:_set_fps_vis(0)
    ema_tick=0.002
    ema_draw=0.004
    limit=15000 if area_test else 720 if testing_live else 20000000
    result=1
    test_clear=getattr(window,"testClear",None) if interactive else None
    _hud_card_meta.clear()
    pause_footer=ex3ui.guide.pause_footer()
    pause_cache=ex3ui.SceneCache(8)
    pause_bg_key=None
    pause_bg_raw=None
    pause_comp_key=None
    pause_comp_buf=None
    guide_slot=None
    guide_scroll=0
    guide_show_all=False
    guide_keys=0
    guide_block=0
    guide_comp_buf=None
    def battle_guide(slot,scroll=0,show_all=False):
     addr=party[slot-1][0] if slot else record
     cls=_active_ui_jobs[slot] if (slot<len(_active_ui_jobs) and _active_ui_jobs[slot] in ex3ui.data.JOBS) else read(addr)[0]
     raw=bytes(u.mem_read(addr+4,16)).split(b'\0',1)[0]
     name=unicodedata.normalize('NFKC',raw.decode('cp932','replace'))
     levels={sid:read(addr+0x54+4*sid)[0] for sid in ex3ui.data.class_skills(cls)}
     # Use live effective combat stats (base + job bonus + passives/buffs) when actor is active.
     base_vals=read(addr+0x20,6)
     bonus_vals=read(addr+0x3c,6)
     p_act=read(0xadff5c+4*slot)[0]
     rpg_ptr=read(p_act+0x818)[0] if p_act else 0
     if rpg_ptr:
      eff_vals=read(rpg_ptr+0x54,6)
      bonus_vals=tuple(max(0,e-b) for e,b in zip(eff_vals,base_vals))
     view=ex3ui.status.StatusView(cls,f'P{slot+1} {name}',base_vals,0,0,levels,bonus_vals)
     return ex3ui.guide.paint(view,None,party_size=len(party)+1,scroll=scroll,show_all=show_all)
    kill_held=False
    def defeat_current_part():
     # 4495d0 is the script command that zeroes health and starts the death.
     targets=[]
     enemy=read(0x22e84ec+0x974)[0]
     seen=set()
     while enemy and enemy not in seen and len(targets)<400:
      seen.add(enemy)
      nxt=read(enemy+4)[0]
      if enemy!=actor:
       stat=read(enemy+0x814)[0]
       if stat and read(stat+0x18)[0]>0:targets.append(enemy)
      enemy=nxt
     for enemy in targets:
      try:call(0x4495d0,enemy)
      except Exception as error:
       print("could not defeat enemy",hex(enemy),error)
       break
     print("cleared",len(targets),"enemies in this part")
    for n in range(limit):
     if area_test:
      enemy=read(0x22e84ec+0x974)[0]
      dx=[]
      x=read(actor+152)[0]
      while enemy:
       encountered.add(read(enemy+52)[0])
       dx.append(read(enemy+152)[0]-x)
       enemy=read(enemy+4)[0]
      delta=min(dx,key=abs) if dx else 999
      key=1 if delta>=0 else 2
      if abs(delta)<115 and n%36 in (3,14):key|=32
     elif testing_live and os.getenv("EX3_TURN"):key=1 if 570<n<630 else 2 if 630<n<690 else 16 if n==700 else 0
     elif testing_live:key=(1|(16 if n%30<5 else 0)) if n>570 else (1 if n>390 else 0)
     else:
      key=window.pollKeys()
      if key<0:break
      if party:
       for i in range(len(party)):pads[i]=window.guestPad(i+1)
      elif key&0x20000 and not kill_held:defeat_current_part()
      kill_held=bool(key&0x20000)
      key&=~0x20000
      # 0x40000: the window is not key. Hold this frame. Esc is 0x10000, and the
      # original pause menu opens on button 0x100 (FUN_0043a790 / FUN_0043a850).
      if key&0x40000:
       guard_ticks[:]=[0,0,0]
       time.sleep(0.016);deadline=time.monotonic();continue
      if key&0x10000:key=(key&~0x10000)|0x100
      # Keep the original pause page intact while the read-only guide owns input.
      guide_block &= key
      key &= ~guide_block
      pressed=key & ~guide_keys
      guide_keys=key
      if guide_slot is not None:
       if pressed & (128|32|256):
        guide_slot=None
        guide_comp_buf=None
        guide_block=key
        key=0
        fps_t0=time.monotonic();fps_cnt=0;deadline=fps_t0
        print('Returned to pause menu',read(0x2563c18)[0],flush=True)
       elif pressed & 64:
        guide_show_all=not guide_show_all
        guide_scroll=0
        guide_scene=battle_guide(guide_slot,0,guide_show_all)
        guide_comp_buf=None
       elif pressed & 4:
        guide_scroll=max(0,guide_scroll-1)
        guide_scene=battle_guide(guide_slot,guide_scroll,guide_show_all)
        guide_comp_buf=None
       elif pressed & 8:
        guide_scroll+=1
        guide_scene=battle_guide(guide_slot,guide_scroll,guide_show_all)
        guide_comp_buf=None
       elif pressed & 3 and party:
        guide_slot=(guide_slot+(1 if pressed&1 else -1))%(1+len(party))
        guide_scroll=0
        guide_scene=battle_guide(guide_slot,0,guide_show_all)
        guide_comp_buf=None
      elif pressed&128 and read(0x2563c18)[0]:
       guide_slot=0
       guide_scroll=0
       guide_show_all=False
       guide_scene=battle_guide(guide_slot,0,False)
       guide_scale=window.battleScale() if interactive else 1
       guide_background=(hd_buf if guide_scale==2 else frame_buf).raw
       guide_comp_buf=None
      elif pressed&64 and read(0x2563c18)[0]:
       toggle_ui_style()
       guide_block|=64
       key&=~64
      if guide_slot is not None:
       if interactive and _set_battle_state:_set_battle_state(0)
       if guide_comp_buf is None:
        _gbuf=ex3ui.present(bytearray(guide_background),guide_scene,scale=guide_scale)
        guide_comp_buf=(c.c_char*len(_gbuf)).from_buffer(_gbuf)
       window.presentSized(guide_comp_buf,guide_scale)
       time.sleep(1/60)
       deadline=time.monotonic()
       continue
     submitted=len(scene_submissions)
     tick_t0=time.perf_counter()
     result=update_battle(key)
     if interactive and not fps120 and result==1:result=update_battle(key)
     ema_tick=ema_tick*0.85+(time.perf_counter()-tick_t0)*0.15
     # A part change submits from inside the update. Show that frame once, on
     # this clock, instead of skipping it or presenting it mid-load.
     if interactive and audio_pending:
      audio_pending=False
      call(0x467130)
     if n%1200==0:print("surfaces",len(surfs),sum(surface_sizes.values())>>20,"MiB","peak address",hex(surf_at))
     if testing_live and os.getenv('EX3_TURN') and n in (610,670):
      assert u.mem_read(actor+0x54c,1)[0]==int(n==670)
     if persist and n%300==299:checkpoint()
     sim_n=(n>>1) if fps120 else n
     if test_clear and (not fps120 or (n&1)) and test_clear(sim_n,call,read,decoded):
      call(0x43c120,1);call(0x407090,1);result=6
     if result!=1:
      print('battle mode returned',result,n);break
     # 0x2563c18 is the pause-menu page. Keep presenting it while it is open.
     # 0x255fa28 is the original in-stage wipe (FUN_00472e30). Present every
     # step of it. While the clock is behind, the old 4-frame skip turned
     # that wipe into a jump. Both simulation ticks above still run.
     fading=not testing_live and read(0x255fa28)[0]
     part_change=len(scene_submissions)!=submitted
     paused=read(0x2563c18)[0]
     if not paused:
      pause_bg_key=None;pause_bg_raw=None;pause_comp_key=None;pause_comp_buf=None
     if area_test:draw_due=n%120==0 or 7800<=n<9000
     elif fps120:
      if render_120 and ema_tick+ema_draw>0.0080:render_120=False
      elif not render_120 and ema_tick+ema_draw<0.0068:render_120=True
      draw_due=render_120 or (n&1)==0
     else:draw_due=True  # A late wakeup must not discard the next combat frame.
     pause_dirty=False
     if paused and not testing_live:
      pstate=read(0xbc7af8)[0]
      pcur=read(0xbc7b08)[0]
      is_ar=bool(call(0x433fb0))
      _pscale=window.battleScale() if interactive else 1
      _pbg_key=(_pscale,ui_style,_battle_fps[0],pstate if ui_style!='modern' else 0,pcur if ui_style!='modern' else 0)
      _pcomp_key=(_pbg_key,pstate,pcur,is_ar)
      pause_dirty=(_pcomp_key!=pause_comp_key)
     if pause_dirty or fading or part_change or draw_due:
      shown+=1
      fps_cnt+=1
      _now_fps=time.monotonic()
      if _now_fps-fps_t0>=0.5:
       sync_native_fps(int(round(fps_cnt/(_now_fps-fps_t0))),tgt_fps)
       fps_t0=_now_fps;fps_cnt=0
       if paused and not testing_live:
        _pbg_key=(_pscale,ui_style,_battle_fps[0],pstate if ui_style!='modern' else 0,pcur if ui_style!='modern' else 0)
        _pcomp_key=(_pbg_key,pstate,pcur,is_ar)
      if interactive and _set_battle_state:
       _hud_alpha=(read(0x2569798)[0]*read(0x256b924)[0])//255
       _live_combat=(not paused and not fading and not read(0xadeafc)[0] and not read(0xadff7c)[0] and _hud_alpha>0 and read(0x4b7e48)[0]<=9900)
       _set_battle_state(1 if _live_combat else 0)
      scale=window.battleScale() if interactive else 1
      draw_t0=time.perf_counter()
      if paused and not testing_live:
       if _pbg_key!=pause_bg_key or pause_bg_raw is None:
        _pbuf,count=battle_frame(scale)
        pause_bg_raw=_pbuf.raw
        pause_bg_key=_pbg_key
        pause_comp_key=None
       if _pcomp_key!=pause_comp_key or pause_comp_buf is None:
        if ui_style=='modern':
         pscene=pause_cache.get(('m',pstate,pcur,is_ar,ui_style),lambda:ex3ui.pause.paint(pstate,pcur,is_arena=is_ar,ui_style=ui_style))
        else:
         pscene=pause_cache.get(('o',ui_style),lambda:ex3ui.pause.original_footer(ui_style))
        image=ex3ui.present(bytearray(pause_bg_raw),pscene,scale=scale)
        pause_comp_buf=(c.c_char*len(image)).from_buffer(image)
        pause_comp_key=_pcomp_key
       buf=pause_comp_buf
      else:
       buf,count=battle_frame(scale)
      if not testing_live:
       # Submit combat as soon as it is rendered. The deadline below
       # still paces each pair of simulation ticks at 60 Hz.
       window.presentSized(buf,scale)
       if not paused:
        ema_draw=ema_draw*0.85+(time.perf_counter()-draw_t0)*0.15
       if os.getenv("EX3_CLOCK_TEST") and n in (360,420,453,480,540,600,660,720,780):
        png(buf.raw,work/f"clock{n}.png")
      elif area_test:
       if n in (7800,8160,8880,12000,14640):png(buf.raw,work/f"area{n}.png")
      elif n in (180,420,550,610,670,705,719):png(buf.raw,work/f'live{n}.png')
     if n%120==0:print('play',n,shown,round(time.monotonic()-start,2),read(actor+0x98,2),read(actor+0x60)[0]&255)
     if not testing_live:
      now=time.monotonic()
      # A part load can spend the whole wipe budget in one tick. Keep the
      # following wipe frames on the 60Hz clock instead of bursting them.
      deadline=max(deadline+frame_dt,now-(1/60 if fps120 else 1/240))  # bound catch-up after stalls
      time.sleep(max(0,deadline-time.monotonic()))
    if interactive and _set_fps_vis:_set_fps_vis(1)
    if interactive and _set_battle_state:_set_battle_state(0)
    if testing_live:
     assert n==limit-1 and count>0 and result==1
     if area_test:
      print("Enemy types",sorted(encountered),"scene submissions",len(scene_submissions))
      assert scene_submissions and {25,84,92}<=encountered
      print("PASS: Prontera field combat, area transition and tree encounter")
     print('PASS:',limit,'updates',shown,'frames',round(time.monotonic()-start,3))
    if interactive and os.getenv("EX3_CHECK_SOUND"):
     assert {"st01_poring.wav","arc_f_arrow.wav","hit01.wav"}<=successful_cues,successful_cues
     print("PASS: enemy, Archer and hit effects accepted by NSSound")
    if interactive and result!=6:
     checkpoint()
     if result==3:
      print("returning to title",flush=True)
      window.caption(b"Returning to title...")
      save_temp.cleanup()
      raise SystemExit(73)
     if result==10 and call(0x433fb0)==1:
      call(0x43bec0,0)
      checkpoint()
      end_party(party)
      break
     if result in (2,5,7,8,9,10):
      action=present_battle_result(result)
      checkpoint()
      if action=="title":
       print("returning to title",flush=True)
       window.caption(b"Returning to title...")
       save_temp.cleanup()
       raise SystemExit(73)
      if action=="battle":
       end_party(party)
       cursor=read(0xb07948)[0]
       party=open_battle()
       continue
      if action=="tavern":
       visit_tavern()
       end_party(party)
      elif action=="quit":
       save_temp.cleanup()
       raise SystemExit(0)
      else:
       end_party(party)
      break
    if interactive and result==6:
     # 43fab0 maps battle result 6 to lobby mode 4. That lobby is the
     # tavern: 409020 loads sakaba music and the buy screens, then the
     # player leaves it for the stage map.
     reason=read(0x4a63e0)[0]
     print("battle finished",reason,cursor)
     enter_tavern_mode()
     if reason==1:
      call(0x456750,call(0x433fb0),cursor)
      if persist and profile==work/"characters" and cursor<29 and call(0x456710,0,cursor)==1:
       try:
        progress.mkdir(exist_ok=True)
        leaf=f"{job}-s{leader_slot}-{cursor}" if use_slots else f"{job}-{cursor}"
        (progress/leaf).touch()
       except OSError as error:print("Cannot store stage clear",error)
     checkpoint()
     print("record",read(0x25109c8)[0],"clear",call(0x456710,0,cursor))
     visit_tavern()
     end_party(party)
     put(0x2553c20,cursor)
     put(gate+0x8014,0);put(gate+0x8050,0)
     break
    save_temp.cleanup()
    raise SystemExit(0)
   put(0x2553c20,cursor)
   put(gate+0x8014,0);put(gate+0x8050,0)
   continue
  break
 frames=max(8,int(os.getenv('EX3_FRAMES','600')))
 for n in range(frames):
  key=1 if 420<=n<460 else 16 if n==480 else 0
  put(gate+0x8050,key);put(gate+0x8014,key)
  result=call(0x43c170)&255
  assert result==1,(n,result)
  live_actor=read(0xadff5c)[0]
  # Entering battle rebuilds the actor pool, so the lobby address is reused
  # for the player. Follow that pointer once, then it has to stay put.
  if n==0 and live_actor:actor=live_actor
  assert read(0xbc7dfc)[0]==cursor and live_actor==actor,(n,cursor,hex(actor),hex(live_actor))
  if n in [0,1,7,459,485,490,500] or n%60==0:
   print('frame',n,hex(read(actor+0x28)[0]),read(actor+0x60)[0]&255,read(actor+0x98,3),hex(heap_at),hex(surf_at))
  assert read(actor+0x28)[0]&0xf0==0x10
  if n in (419,459,485,540):
   assert (read(actor+0x60)[0]&255,read(actor+0x98)[0])=={419:(0,300),459:(10,405),485:(1,405),540:(0,405)}[n]
  if n==7:print('PASS: EX3 eight battle updates retained stage and player',cursor,hex(actor))

 print('PASS: EX3 battle updates',frames)
 record=call(0x4562e0,0)
 expected=bytes(u.mem_read(record,0x660))
 assert call(0x456b00,29,record)==1
 slot=save_root/'chr_data30.sv4'
 assert slot.stat().st_size==0x66c
 dest=gate+0xd000
 assert call(0x456a90,29,dest)==1
 assert bytes(u.mem_read(dest,0x660))==expected
 print('PASS: EX3 disposable save and reload, all 1632 character bytes match')
 save_temp.cleanup()
 if os.getenv('EX3_DRAW'):
  buf,count=battle_frame()
  assert count>0
  png(buf.raw,work/'battle.png')
