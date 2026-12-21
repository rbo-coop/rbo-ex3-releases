"""Offline launcher applying the native mapped.dylib/sprite-pass acceleration from online/host.py."""
import hashlib, os, sys
from pathlib import Path

src = Path(__file__).resolve().parent
root = src.parents[1]
sys.path.insert(0, str(src))
path = src / 'ex3host.py'
code = path.read_text()

mapped = root / 'work/lan60/mapped.dylib'
if os.getenv('EX3_FAST', '1') != '0' and mapped.is_file():
    def edit(a, b):
        global code
        assert code.count(a) == 1, a
        code = code.replace(a, b)
    edit("pe=pefile.PE(data=exe)", """if hashlib.sha256(exe).hexdigest()!='7126d21bc8fa672dca1fbc660c19dc09b2c3a4866334baae18db016f39d6edb5':
 raise ValueError('Fast drawing hooks require the English EX3 build')
pe=pefile.PE(data=exe)""")
    edit('  assert mathlib.installMath(u._uch)==0', """  assert mathlib.installMath(u._uch)==0
  motion=c.CDLL(str(work/'lan60/motion.dylib'))
  motion.installMotion.argtypes=[c.c_void_p]
  assert motion.installMotion(u._uch)==0
  motion.installSpritePass.argtypes=[c.c_void_p]
  assert motion.installSpritePass(u._uch)==0
  assert bytes(u.mem_read(0x47c4ec,6))==bytes.fromhex('55 8b ec 83 c4 f4')
  u.mem_write(0x47c4ec,bytes.fromhex('83 ec 08 dd 0c 24 58 5a c3'))""")
    edit('base=pe.OPTIONAL_HEADER.ImageBase', """import ctypes as ramct, mmap
ramlib=ramct.CDLL(str(work/'lan60/mapped.dylib'))
ramlib.shareRegion.argtypes=[ramct.c_void_p,ramct.c_uint,ramct.c_uint,ramct.c_uint,ramct.c_void_p]
backing=[]
def map_fixed(address,length):
 pages=mmap.mmap(-1,length,flags=mmap.MAP_ANON|mmap.MAP_PRIVATE)
 pointer=ramct.addressof(ramct.c_char.from_buffer(pages))
 u.mem_map_ptr(address,length,UC_PROT_ALL,pointer)
 assert ramlib.shareRegion(u._uch,len(backing),address,length,pointer)==0
 backing.append(pages)
base=pe.OPTIONAL_HEADER.ImageBase""")
    for start in ('base,', 'stack-0x100000,', '0x2572000,', 'heap_base,', 'heap2,'):
        edit('u.mem_map(' + start, 'map_fixed(' + start)
    edit('mathlib=c.CDLL(str(work/"math.dylib"))', 'mathlib=ramlib')
    edit("motion=c.CDLL(str(work/'lan60/motion.dylib'))", 'motion=ramlib')
    edit('  quads=u.mem_read(0x4d7e08,size) if size else bytearray()', """  pool=memoryview(backing[0])
  def borrow(address,amount):
   offset=address-base
   assert offset>=0 and 0<=amount<=len(pool)-offset
   return pool[offset:offset+amount]
  quads=borrow(0x4d7e08,size)""")
    for line in ('tris=u.mem_read(0x4b7e50,tri_count*100)', 'quad2=u.mem_read(0x4b91d8,quad2_count*252)',
                 'state=u.mem_read(0x4a6500,state_count*36)', 'toggle=u.mem_read(0x803dc0,toggle_count*24)',
                 'heads=u.mem_read(0x7662d0,3072)'):
        edit(line, line.replace('u.mem_read', 'borrow'))

exec(compile(code, str(path), 'exec'), dict(__file__=str(path), __name__='__main__'))
