from pathlib import Path
import struct
def extract(d):
 for archive in ['Ex3Disc.pac','Ex2Disc.PAC','E11Disc.PAC','Ex1Disc.PAC','CG.PAC']:
  if not (d/archive).is_file(): continue
  with (d/archive).open('rb') as f:
   n=struct.unpack('<II',f.read(8))[1]^0xe3df59ac
   assert n<100000
   offset=8+68*n
   for i in range(n):
    row=f.read(68)
    name=bytes(x^((61+3*i*k)&255) for k,x in enumerate(row[:59])).split(b'\0')[0]
    size=struct.unpack_from('<I',row,64)[0]^0xe3df59ac
    if name.upper() in (b'C_CREATE01.IMG',b'C_CREATE02.IMG',b'LOBBY.IMG',b'TITLE.IMG',b'TITLE_BG001.IMG'):
     pos=f.tell()
     assert size<5000000
     f.seek(offset)
     yield name.decode().upper(),f.read(size),archive
     f.seek(pos)
    offset+=size
