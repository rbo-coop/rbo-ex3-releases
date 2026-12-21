"""Compare native interpolation and x87 truncation against original EX3 code."""
import ctypes as c,random,struct,hashlib
from pathlib import Path
from unicorn import *
from unicorn.x86_const import *
import pefile
raw=Path('outputs/Ragnarok Battle Offline.app/Contents/Resources/Game/RBO_Ex3.exe').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='7126d21bc8fa672dca1fbc660c19dc09b2c3a4866334baae18db016f39d6edb5'
image=pefile.PE(data=raw).get_memory_mapped_image()
m=c.CDLL('work/lan60/motion.dylib')
m.installMotion.argtypes=[c.c_void_p]
def machine(fast):
    u=Uc(UC_ARCH_X86,UC_MODE_32)
    u.mem_map(0x400000,0x1000000)
    u.mem_map(0x24b4000,4096)
    u.mem_write(0x400000,image[:0x100000])
    u.mem_write(0x670000,bytes.fromhex("d9 2d 00 01 67 00"))
    u.emu_start(0x670000,0x670006)
    if fast:
        assert m.installMotion(u._uch)==0
        u.mem_write(0x47c4ec,bytes.fromhex('83 ec 08 dd 0c 24 58 5a c3'))
    return u
slow,fast=machine(False),machine(True)
print("x87",slow.reg_read(UC_X86_REG_FPCW))
r=random.Random(476)
def run(u):
    for p,data in blocks:u.mem_write(p,data)
    u.reg_write(UC_X86_REG_ESP,0x600000)
    u.emu_start(fn,0x610000)
    if fn==0x44e030:return (u.mem_read(0x630000,480),u.mem_read(0x640000,8),u.mem_read(0x24b41c8,12))
    if fn==0x44e150:return u.mem_read(0x620000,72)
    return u.mem_read(0x660000,44) if fn==0x44dd30 else u.reg_read(UC_X86_REG_EAX)
for fn in (0x44dd30,0x44de60,0x44df40,0x44e150,0x44e030):
    for i in range(2000):
        t=r.choice([0.,1.,r.random()])
        blocks=[(0x65000c,struct.pack('f',t))]
        if fn==0x44dd30:
            for ptr in (0x620000,0x630000):
                blocks.append((ptr,struct.pack('18i',*(r.randrange(-5000,5000) for _ in range(18)))))
            blocks.append((0x600000,struct.pack('IIIffII',0x610000,0x620000,0x630000,r.uniform(-1,1),r.uniform(-1,1),0x650000,0x660000)))
        elif fn==0x44e030:
            data=bytearray(r.randbytes(40*92))
            for j in range(40):
                if r.randrange(5)==0:struct.pack_into('I',data,j*92+r.choice([52,56]),0)
                if r.randrange(10)==0:struct.pack_into('I',data,j*92+40,65535)
            blocks.extend([(0x620000,bytes(data)),(0x600000,struct.pack('5I',0x610000,0x620000,0x630000,0x640000,0x640004))])
        elif fn==0x44e150:
            blocks.extend([(0x630000,struct.pack('2f2i2f4if',0,0,54,-20,r.uniform(-3,3),r.uniform(-3,3),24,32,-5,5,t)),(0x600000,struct.pack('3I',0x610000,0x620000,0x630000))])
        else:
            for ptr in (0x620000,0x630000):
                blocks.extend([(ptr,struct.pack('I',ptr+256)),(ptr+288,r.randbytes(8))])
            blocks.extend([(0x640000,struct.pack('4f',*(r.random() for _ in range(4)))),(0x600000,struct.pack('5I',0x610000,0x620000,0x630000,0x640000,0x650000))])
        if fn==0x44df40:blocks.append((0x640010,struct.pack('3i',*(r.randrange(0,128) for _ in range(3)))))
        a,b=run(slow),run(fast)
        assert a==b,(hex(fn),i,a,b)
    print('PASS',hex(fn),2000)

for i in range(2000):
    s=r.randbytes(80)
    vs=b''.join(struct.pack('3f',r.uniform(-200,800),r.uniform(-200,800),r.uniform(10,1000))+bytes(20) for k in range(4))
    def finish(u):
        u.mem_write(0x620000,s)
        u.mem_write(0x630080,vs)
        for reg,val in [(UC_X86_REG_ESP,0x600000),(UC_X86_REG_ESI,0x620000),(UC_X86_REG_EBX,0x630000),(UC_X86_REG_EDI,0x630080)]:
            u.reg_write(reg,val)
        u.emu_start(0x44e8d5,0x44e96a)
        return u.mem_read(0x630080,132)
    a,b=finish(slow),finish(fast)
    assert a==b,(i,[(k,x,y) for k,(x,y) in enumerate(zip(a,b)) if x!=y][:10])
print("PASS finish sprite",2000)
