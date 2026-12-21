"""Exercise the DirectDraw lifecycle without starting a game or touching saves."""
import ex3host as h
desc,output=h.gate+0xb000,h.gate+0xb100
total=0
for i in range(128):
 keys=[]
 for w,height in ((16,16),(1024,1024),(640,480),(512,512)):
  h.put(desc,124,0x100f,height,w)
  assert h.dispatch('dd0x18',[h.dd,desc,output,0])==(4,0)
  key=h.read(output)[0]
  keys.append(key)
  addr=h.surfs[key][9]
  assert h.read(addr)[0]==0
  h.put(addr,123)
  total+=h.surface_sizes[addr]
  h.textures_live[key]=b'test'
  h.addresses[key]=1
  assert h.dispatch('s0x4',[key])==(1,2)
  assert h.dispatch('s0x8',[key])==(1,1)
  assert h.read(addr)[0]==123
 for key in keys[::2]+keys[1::2]:
  assert h.dispatch('s0x8',[key])==(1,0)
  assert key not in h.textures_live and key not in h.addresses
 assert not h.surfs and not h.surface_sizes and len(h.free_regions)==1
assert total>512*1024*1024 and h.surf_at-0x30000000<8*1024*1024
print("PASS: cumulative bytes",total,"address range",h.surf_at-0x30000000)
