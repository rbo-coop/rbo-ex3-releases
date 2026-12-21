"""Run the original EX3 draw call and the fused path against identical inputs."""
import ctypes as c,mmap,math,random,struct,hashlib
from pathlib import Path
import pefile
from unicorn import *
from unicorn.x86_const import *
raw=Path('outputs/Ragnarok Battle Offline.app/Contents/Resources/Game/RBO_Ex3.exe').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='7126d21bc8fa672dca1fbc660c19dc09b2c3a4866334baae18db016f39d6edb5'
image=pefile.PE(data=raw).get_memory_mapped_image()[:0x100000]
lib=c.CDLL('work/lan60/mapped.dylib')
lib.shareRegion.argtypes=[c.c_void_p,c.c_uint,c.c_uint,c.c_uint,c.c_void_p]
pages=[]
def machine(fast):
    u=Uc(UC_ARCH_X86,UC_MODE_32)
    for i,(addr,n) in enumerate(((0x400000,0x1000000),(0x14000000,0x100000))):
        buf=mmap.mmap(-1,n);pages.append(buf)
        ptr=c.addressof(c.c_char.from_buffer(buf))
        u.mem_map_ptr(addr,n,UC_PROT_ALL,ptr)
        if fast:assert lib.shareRegion(u._uch,i,addr,n,ptr)==0
    u.mem_write(0x400000,image)
    u.mem_write(0x670000,bytes.fromhex("d9 2d 00 01 67 00"))
    u.emu_start(0x670000,0x670006)
    for ptr,fn in [(0xa37730,math.sin),(0xa385e0,math.cos)]:
        u.mem_write(ptr,struct.pack('360f',*(fn(math.radians(a)) for a in range(360))))
    u.mem_write(0x8058d8,struct.pack('16f',*[float(k%5==0) for k in range(16)]))
    u.mem_write(0xa2edc0,struct.pack('I',0x804fc8))
    for fn in [lib.installMath]+([lib.installMotion,lib.installSpritePass] if fast else []):
        fn.argtypes=[c.c_void_p]
        assert fn(u._uch)==0
    return u
slow,fast=machine(False),machine(True)
r=random.Random(1964)
def draw(u):
    sp=0x140ff000
    u.mem_write(sp,struct.pack('II',0x610000,0x620000))
    u.mem_write(0x620000,bytes(sprite))
    u.mem_write(0x4b7e48,bytes(4))
    u.mem_write(0x4d7e08,bytes(268))
    u.mem_write(0x7662d0,bytes(3072))
    u.mem_write(0x808630,b'\x01\x02')
    u.reg_write(UC_X86_REG_ESP,sp)
    u.emu_start(0x44e5b0,0x610000,count=20000)
    assert u.reg_read(UC_X86_REG_EIP)==0x610000
    return (u.reg_read(UC_X86_REG_EAX),u.reg_read(UC_X86_REG_ESP),u.mem_read(0x4b7e48,4),u.mem_read(0x7662d0,3072),u.mem_read(0x4d7e08,268),u.mem_read(0x804fc8,64))
visible=0
for i in range(1200):
    sprite=bytearray(132)
    struct.pack_into('I',sprite,4,8821)
    struct.pack_into('9i',sprite,16,r.randint(-800,800),r.randint(-500,500),0,r.randint(2,200),r.randint(2,180),10,25,5,7)
    struct.pack_into('4h',sprite,52,28,19,40,84)
    struct.pack_into('3f',sprite,60,0,0,r.uniform(-40,40))
    struct.pack_into('5I',sprite,72,0xff302014,0x10000,r.choice([0,2,4]),0,r.randrange(256))
    struct.pack_into('i',sprite,104,r.randrange(2))
    struct.pack_into('3i',sprite,108,0,0,r.randint(-90,90))
    struct.pack_into('3f',sprite,120,r.choice([-1,1]),1,1)
    a,b=draw(slow),draw(fast)
    visible+=a[0]
    assert a==b,(i,a[:2],b[:2],[(j,k,x,y) for j in range(2,6) for k,(x,y) in enumerate(zip(a[j],b[j])) if x!=y][:10])
assert 0<visible<1200
print('PASS sprite comparisons',visible,'visible',1200-visible,'clipped')
