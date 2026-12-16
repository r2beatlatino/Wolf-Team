"""Offline Buddy envelope/body decoder. No sockets, outgoing calls or key logging.
Fixed protocol material is read from the verified local Buddy2.dll copy.
Real-session verification requires the account owner to supply the known password
locally; passwords, names, decrypted bodies and derived keys are never returned.
"""
from pathlib import Path
import struct,json
from Crypto.Cipher import AES
ROOT=Path(__file__).resolve().parent
MAGIC=0x2dbabe65
def frame(opcode,body=b''):
 if len(body)>65531:raise ValueError('Frame too large')
 return struct.pack('<HH',len(body)+4,opcode)+body
def parse_frame(data,opcode):
 if len(data)<4 or struct.unpack_from('<HH',data)!=(len(data),opcode):raise ValueError('Unexpected frame')
 return data[4:]
def buddy_dll():
 """Buddy2.dll del juego (no va en el repo). Orden: WV_BUDDY_DLL, la carpeta del juego de jugar.py
 (datos/jugar.json o WV_JUEGO), la del escritorio y la ruta antigua. Antes solo miraba la antigua
 (Documents/work/client): al mudar el proyecto la mensajeria dejo de abrir el login (15/12)."""
 import os
 cands=[os.environ.get('WV_BUDDY_DLL')]
 try:cands.append(os.path.join(json.loads((ROOT.parent/'datos'/'jugar.json').read_text(encoding='utf-8')).get('juego') or '','Buddy2.dll'))
 except (OSError,ValueError):pass
 cands+=[os.path.join(os.environ.get('WV_JUEGO') or os.path.expanduser(r'~\Desktop\wolfteam veterano\WolfVeterano'),'Buddy2.dll'),
         str(ROOT.parent.parent/'work/client/Buddy2.dll')]
 for c in cands:
  if c and os.path.isfile(c):return c
 raise FileNotFoundError('No encuentro Buddy2.dll del juego (WV_BUDDY_DLL o la carpeta del juego)')
_CLAVE=None
def fixed_key():
 global _CLAVE
 if _CLAVE is None:
  import pefile
  _CLAVE=pefile.PE(buddy_dll(),fast_load=True).get_data(0x2a1c0,16)
 return _CLAVE
def open_envelope(request,challenge):
 body=parse_frame(request,0x1010)
 if len(body)!=240 or len(challenge)!=4:raise ValueError('Unexpected login envelope size')
 clear=AES.new(fixed_key(),AES.MODE_ECB).decrypt(body[:64])
 if clear[52:56]!=challenge:raise ValueError('Challenge mismatch')
 user=clear[:52].split(b'\0',1)[0]
 if not user:raise ValueError('Empty envelope identity')
 return user,body[64:]
def derive_key(user,password,challenge,native_words=True):
 digest=sha0(user+password+challenge)[:16]
 return b''.join(digest[i:i+4][::-1] for i in range(0,16,4)) if native_words else digest
def sha0(data):
 original=len(data);data+=b'\x80';data+=b'\0'*((56-len(data)%64)%64);data+=struct.pack('>Q',original*8)
 h=[0x67452301,0xefcdab89,0x98badcfe,0x10325476,0xc3d2e1f0]
 def rol(x,n):return ((x<<n)|(x>>(32-n)))&0xffffffff
 for start in range(0,len(data),64):
  w=list(struct.unpack('>16I',data[start:start+64]))
  for t in range(16,80):w.append(w[t-3]^w[t-8]^w[t-14]^w[t-16])
  a,b,c,d,e=h
  for t in range(80):
   if t<20:f=(b&c)|((~b)&d);k=0x5a827999
   elif t<40:f=b^c^d;k=0x6ed9eba1
   elif t<60:f=(b&c)|(b&d)|(c&d);k=0x8f1bbcdc
   else:f=b^c^d;k=0xca62c1d6
   value=(rol(a,5)+f+e+k+w[t])&0xffffffff;e=d;d=c;c=rol(b,30);b=a;a=value
  h=[(x+y)&0xffffffff for x,y in zip(h,(a,b,c,d,e))]
 return struct.pack('>5I',*h)
def decode_body(ciphertext,key):
 if not ciphertext or len(ciphertext)%16:raise ValueError('Body alignment mismatch')
 clear=AES.new(key,AES.MODE_ECB).decrypt(ciphertext)
 blocks=[clear[i:i+16] for i in range(0,len(clear),16)]
 if any(struct.unpack_from('<I',block)[0]!=MAGIC for block in blocks):raise ValueError('Body validation failed')
 return b''.join(block[4:] for block in blocks)
def captured_frames(folder):
 rows=[json.loads(line) for line in (folder/'private-streams.jsonl').read_text(encoding='utf-8').splitlines()]
 streams={direction:b''.join(bytes.fromhex(r['hex']) for r in rows if r['kind']=='data' and r['server_port']==39704 and r['direction']==direction) for direction in ('client_to_server','server_to_client')}
 decoded={}
 for direction,data in streams.items():
  offset=0;decoded[direction]={}
  while offset+4<=len(data):
   size,opcode=struct.unpack_from('<HH',data,offset)
   if size<4 or offset+size>len(data):raise ValueError('Incomplete Buddy frame')
   decoded[direction][opcode]=data[offset:offset+size];offset+=size
  if offset!=len(data):raise ValueError('Trailing incomplete bytes')
 return decoded
def validate_capture(folder,password):
 messages=captured_frames(folder);reply=parse_frame(messages['server_to_client'][0x1001],0x1001)
 if len(reply)!=8:raise ValueError('Unexpected challenge body')
 user,encrypted=open_envelope(messages['client_to_server'][0x1010],reply[:4])
 for native in (True,False):
  try:clear=decode_body(encrypted,derive_key(user,password,reply[:4],native))
  except ValueError:continue
  matches=clear[4:24].split(b'\0',1)[0]==password
  return {'success':matches,'challenge_matched':True,'validated_blocks':len(encrypted)//16,'decoded_body_bytes':len(clear),'password_field_matches_input':matches,'digest_word_order':'native_little_endian' if native else 'standard_digest','scope':'Offline validation only; no account data or decrypted body included.'}
 return {'success':False,'challenge_matched':True,'validated_blocks':0,'scope':'Known password or encoding did not validate the candidate body transformation. No network request made.'}
