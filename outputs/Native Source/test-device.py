"""Regression tests using an isolated copy of EX3's device and heap."""
import ctypes as c,struct
import ex3host as h
h.c=c
h.raster=c.CDLL(str(h.root.parent/'work/raster.dylib'))
h.raster.drawBatch.argtypes=[c.c_void_p,c.c_char_p,c.c_int]
a=h.heap_alloc(48,False)
b=h.heap_alloc(16,False)
h.put(a,77)
assert h.heap_free(a) and h.heap_free(b)
assert not h.heap_free(a)
assert h.heap_alloc(80,True)==a and h.read(a)==(0,)
h.put(a,123)
p=h.heap_realloc(a,100,True)
assert h.read(p)==(123,) and h.read(p+80)==(0,)
print('PASS: coalesced free space, zero fill and realloc')
def invoke(off,*args):
 assert h.dispatch('d3d'+format(off,'x'),[0,*args])==(len(args)+1,0)
buf=h.heap_alloc(640*480*4,True)
h.surfs[1]=h.desc(640,480,buf)
invoke(0x20,1,0)
invoke(0x28,0,0,1,0xff000000,0,0)
invoke(0x14)
invoke(0x50,19,5)
invoke(0x50,20,6)
invoke(0x94,0,16,1)
invoke(0x8c,0,0)
v=h.heap_alloc(128,True)
ids=h.heap_alloc(8,True)
h.u.mem_write(ids,struct.pack('<4H',0,1,2,3))
for i in range(4):
 h.u.mem_write(v+i*32,struct.pack('<4fII2f',(i%2)*50,(i//2)*50,1,1,0xff123456,0,0,0))
invoke(0x68,5,0x1c4,v,4,ids,4,0)
invoke(0x18)
assert h.read(buf+4*(20*640+20))[0]==0xff123456
assert h.read(buf+4*(70*640+70))[0]==0xff000000
# Two indexed triangles, then a strip longer than one quad. An odd list is rejected.
batch=h.heap_alloc(6*32,True)
bidx=h.heap_alloc(16,True)
h.u.mem_write(bidx,struct.pack('<8H',0,1,2,3,4,5,0,0))
def vert(i,x,y,color):
 h.u.mem_write(batch+i*32,struct.pack('<4fII2f',x,y,1,1,color,0,0,0))
vert(0,200,200,0xff00ff00);vert(1,230,200,0xff00ff00);vert(2,200,230,0xff00ff00)
vert(3,300,40,0xff0000ff);vert(4,360,40,0xff0000ff);vert(5,300,100,0xff0000ff)
invoke(0x68,4,0x1c4,batch,6,bidx,6,0)
assert h.dispatch('d3d68',[0,4,0x1c4,batch,6,bidx,5,0])==(8,0x80070057)
strip=h.heap_alloc(12,True)
h.u.mem_write(strip,struct.pack('<6H',0,1,2,1,2,3))
invoke(0x68,5,0x1c4,batch,6,strip,6,0)
invoke(0x18)
assert h.read(buf+4*(205*640+205))[0]==0xff00ff00
assert h.read(buf+4*(50*640+310))[0]==0xff0000ff
print('PASS: direct device setup, clear, indexed strip and scene flush')
