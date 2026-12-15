"""WinDivert TCP reflection proxy, narrowly scoped by endpoint and process path.

No binary patches, TLS decryption, persistent rules or security exclusions.
Test mode uses loopback only. Live mode admits only the two known game paths.
Reflection approach documented by the official WinDivert streamdump example.
"""
import ctypes as C,socket,struct,threading,time,json,os,argparse,subprocess,uuid,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
class Address(C.Structure):
 _fields_=[('timestamp',C.c_int64),('flags',C.c_uint32),('reserved',C.c_uint32),('data',C.c_ubyte*64)]
class TcpRow(C.Structure):
 _fields_=[(name,C.c_uint32) for name in ('state','local','local_port','remote','remote_port','pid')]
def socket_owner(ip,port,remote,remote_port):
 helper=C.WinDLL('iphlpapi');size=C.c_uint32(0)
 helper.GetExtendedTcpTable(None,C.byref(size),False,2,5,0)
 buffer=C.create_string_buffer(size.value)
 if helper.GetExtendedTcpTable(buffer,C.byref(size),False,2,5,0):return None
 count=struct.unpack_from('<I',buffer.raw)[0]
 for index in range(count):
  row=TcpRow.from_buffer_copy(buffer.raw,4+index*C.sizeof(TcpRow))
  if socket.ntohs(row.local_port&65535)!=port or socket.ntohs(row.remote_port&65535)!=remote_port:continue
  if socket.inet_ntoa(struct.pack('<I',row.local))!=ip or socket.inet_ntoa(struct.pack('<I',row.remote))!=remote:continue
  return row.pid
 return None
def process_path(pid):
 kernel=C.WinDLL('kernel32',use_last_error=True)
 kernel.OpenProcess.restype=C.c_void_p;kernel.OpenProcess.argtypes=[C.c_uint32,C.c_bool,C.c_uint32]
 kernel.QueryFullProcessImageNameW.argtypes=[C.c_void_p,C.c_uint32,C.c_wchar_p,C.POINTER(C.c_uint32)]
 kernel.CloseHandle.argtypes=[C.c_void_p]
 handle=kernel.OpenProcess(0x1000,False,pid)
 if not handle:return None
 try:
  size=C.c_uint32(32768);name=C.create_unicode_buffer(size.value)
  return name.value if kernel.QueryFullProcessImageNameW(handle,0,name,C.byref(size)) else None
 finally:kernel.CloseHandle(handle)

def partir(offset,data,skip):
 """Del trozo `data` que empieza en `offset`, cuantos bytes caen dentro de los primeros `skip` (no se guardan) y el resto."""
 quitados=max(0,min(len(data),skip-offset))
 return quitados,data[quitados:]

class Proxy:
 def __init__(self,host,ports,allowed,session,upstreams=None,allowed_names=(),byte_limit=4*1024*1024,redact=None):
  # allowed_names: nombres de ejecutable aceptados en cualquier carpeta (grabador para otro PC).
  # byte_limit=None: sin limite por conexion (grabacion larga).
  # redact {puerto: n}: NO se guardan los primeros n bytes que el cliente manda a ese puerto (login).
  self.allowed_names={n.lower() for n in allowed_names};self.byte_limit=byte_limit;self.redact=redact or {}
  self.host=host;self.ports=ports;self.reverse={v:k for k,v in ports.items()};self.allow_all='*' in set(allowed);self.allowed={os.path.normcase(str(Path(p).resolve())) for p in allowed if p!='*'};self.session=session
  session.mkdir(parents=True,exist_ok=True);self.lock=threading.RLock();self.flows={};self.stop=threading.Event();self.listeners=[];self.connections=[];self.threads=[];self.handle=None;self.errors=[]
  self.upstreams=upstreams or {}
  if any(destination[0]!='127.0.0.1' for destination in self.upstreams.values()):raise ValueError('Overrides must be local test services')
  path=ROOT/'tools/WinDivert-2.2.2-A/x64/WinDivert.dll'
  self.dll=C.WinDLL(str(path),use_last_error=True)
  self.dll.WinDivertOpen.argtypes=[C.c_char_p,C.c_int,C.c_int16,C.c_uint64];self.dll.WinDivertOpen.restype=C.c_void_p
  self.dll.WinDivertRecv.argtypes=[C.c_void_p,C.c_void_p,C.c_uint,C.POINTER(C.c_uint),C.POINTER(Address)];self.dll.WinDivertRecv.restype=C.c_bool
  self.dll.WinDivertSend.argtypes=[C.c_void_p,C.c_void_p,C.c_uint,C.POINTER(C.c_uint),C.POINTER(Address)];self.dll.WinDivertSend.restype=C.c_bool
  self.dll.WinDivertClose.argtypes=[C.c_void_p];self.dll.WinDivertClose.restype=C.c_bool
  self.dll.WinDivertHelperCalcChecksums.argtypes=[C.c_void_p,C.c_uint,C.POINTER(Address),C.c_uint64];self.dll.WinDivertHelperCalcChecksums.restype=C.c_bool
 def log(self,kind,**fields):
  with self.lock:
   with (self.session/'private-streams.jsonl').open('a',encoding='utf-8') as file:file.write(json.dumps({'time':time.time(),'kind':kind,**fields})+'\n')
 def thread(self,target,*args):
  thread=threading.Thread(target=target,args=args,daemon=True);self.threads.append(thread);thread.start();return thread
 def start(self):
  if C.sizeof(Address)!=80:raise ValueError('Unexpected WinDivert address size')
  if not C.windll.shell32.IsUserAnAdmin():raise PermissionError('UAC administrator permission required')
  for original,local in self.ports.items():
   listener=socket.socket();listener.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1);listener.bind(('0.0.0.0',local));listener.listen(8);listener.settimeout(.2);self.listeners.append(listener);self.thread(self.accept,listener,original)
  destinations=' or '.join(f'tcp.DstPort == {p}' for p in self.ports)
  sources=' or '.join(f'tcp.SrcPort == {p}' for p in self.reverse)
  # Only the authorized server and our proxy reply ports are diverted.
  expression=f'outbound and ip and tcp and ((ip.DstAddr == {self.host} and ({destinations})) or (ip.DstAddr == {self.host} and ({sources})))'
  self.handle=self.dll.WinDivertOpen(expression.encode(),0,123,0)
  if self.handle in (None,C.c_void_p(-1).value):self.handle=None;raise C.WinError(C.get_last_error())
  self.log('started',filter=expression,server=self.host,ports=self.ports,allowed_paths=sorted(self.allowed));self.thread(self.packets)
 def packets(self):
  packet=C.create_string_buffer(65535);length=C.c_uint();address=Address()
  while not self.stop.is_set():
   if not self.dll.WinDivertRecv(self.handle,packet,len(packet),C.byref(length),C.byref(address)):
    if not self.stop.is_set():self.errors.append('receive: '+str(C.get_last_error()));self.stop.set()
    break
   raw=bytearray(packet.raw[:length.value]);changed=False
   try:
    ihl=(raw[0]&15)*4;src=socket.inet_ntoa(raw[12:16]);dst=socket.inet_ntoa(raw[16:20]);sp,dp=struct.unpack_from('!HH',raw,ihl)
    if sp in self.reverse:
     original=self.reverse[sp]
     with self.lock:flow=self.flows.get((dst,dp,original))
     if flow:
      raw[12:16],raw[16:20]=raw[16:20],raw[12:16];struct.pack_into('!H',raw,ihl,original)
      if not address.flags&(1<<18):address.flags&=~(1<<17)
      changed=True
    elif dst==self.host and dp in self.ports:
     key=(dst,sp,dp)
     with self.lock:flow=self.flows.get(key)
     if flow is None and raw[ihl+13]&2 and not raw[ihl+13]&16:
      pid=socket_owner(src,sp,dst,dp)
      path=process_path(pid) if pid else None
      if self.allow_all or (path and (os.path.normcase(path) in self.allowed or os.path.basename(path).lower() in self.allowed_names)):
       flow={'pid':pid,'local':src,'source_port':sp,'server_port':dp,'session':uuid.uuid4().hex}
       with self.lock:self.flows[key]=flow
       self.log('flow',**flow)
     if flow:
      struct.pack_into('!H',raw,ihl+2,self.ports[dp]);raw[12:16],raw[16:20]=raw[16:20],raw[12:16]
      if not address.flags&(1<<18):address.flags&=~(1<<17)
      changed=True
    if changed:
     C.memmove(packet,bytes(raw),len(raw))
     if not self.dll.WinDivertHelperCalcChecksums(packet,len(raw),C.byref(address),0):raise RuntimeError('checksum calculation failed')
   except Exception as error:
    self.errors.append(str(error));self.stop.set()
    # Restore original bytes/address for a failed transformation.
    if changed:break
   if not self.dll.WinDivertSend(self.handle,packet,length.value,None,C.byref(address)):
    self.errors.append('send: '+str(C.get_last_error()));self.stop.set();break
 def accept(self,listener,original):
  while not self.stop.is_set():
   try:peer,address=listener.accept()
   except socket.timeout:continue
   except OSError:return
   with self.lock:flow=self.flows.get((address[0],address[1],original))
   if not flow:peer.close();continue
   self.thread(self.relay,peer,original,flow)
 def relay(self,peer,port,flow):
  remote=None
  try:
   remote=socket.create_connection(self.upstreams.get(port,(self.host,port)),timeout=10);peer.settimeout(1);remote.settimeout(1)
   with self.lock:self.connections.extend([peer,remote])
   def transfer(source,target,direction):
    offset=0
    try:
     while not self.stop.is_set():
      try:data=source.recv(16384)
      except socket.timeout:continue
      if not data:
       try:target.shutdown(socket.SHUT_WR)
       except OSError:pass
       break
      if self.byte_limit and offset+len(data)>self.byte_limit:raise ValueError('Session byte limit')
      skip=self.redact.get(port,0) if direction=='client_to_server' else 0
      quitados,resto=partir(offset,data,skip)
      if quitados:self.log('redacted',session=flow['session'],server_port=port,direction=direction,offset=offset,bytes=quitados)
      if resto:self.log('data',session=flow['session'],server_port=port,direction=direction,offset=offset+quitados,bytes=len(resto),hex=resto.hex())
      target.sendall(data);offset+=len(data)
    except OSError as error:
     if not self.stop.is_set():self.log('connection_error',session=flow['session'],error=str(error))
     for stream in (source,target):
      try:stream.shutdown(socket.SHUT_RDWR)
      except OSError:pass
   other=self.thread(transfer,peer,remote,'client_to_server');transfer(remote,peer,'server_to_client')
   while other.is_alive() and not self.stop.is_set():other.join(.2)
  except Exception as error:self.log('connection_error',session=flow['session'],error=str(error))
  finally:
   peer.close()
   if remote:remote.close()
 def close(self):
  self.stop.set()
  for stream in self.listeners+self.connections:
   try:stream.close()
   except OSError:pass
  if self.handle:self.dll.WinDivertClose(self.handle);self.handle=None
  for thread in self.threads:thread.join(.5)
  self.log('stopped',errors=self.errors)

def self_test():
 session=ROOT/('proxy-local-test-'+time.strftime('%Y%m%d-%H%M%S'))
 fixture=ROOT.parent.parent/'work/winsock-local-validation/WolfTraceTarget.exe'
 control=fixture.with_name('WolfTraceControl.exe')
 proxy=Proxy('127.0.0.1',{19501:19521},[fixture],session)
 result={'success':False,'scope':'synthetic loopback only','control_uses_same_endpoint':True}
 try:
  proxy.start()
  target=subprocess.run([str(fixture),'19501'],capture_output=True,text=True,timeout=20)
  # Same endpoint, different executable: validate process-path isolation.
  other=subprocess.run([str(control),'19501'],capture_output=True,text=True,timeout=20)
  time.sleep(.5)
  result.update(target_exit=target.returncode,control_exit=other.returncode,target_error=target.stderr.strip(),control_error=other.stderr.strip())
 except Exception as error:result['test_error']=str(error)
 finally:proxy.close()
 rows=[json.loads(line) for line in (session/'private-streams.jsonl').read_text().splitlines()]
 flows=[r for r in rows if r['kind']=='flow'];data=[r for r in rows if r['kind']=='data']
 for direction in ('client_to_server','server_to_client'):
  chunks=[r for r in data if r['direction']==direction];stream=b''.join(bytes.fromhex(r['hex']) for r in chunks)
  result[direction+'_verified']=stream==bytes(range(256))
 result.update(flows=len(flows),proxy_errors=proxy.errors)
 result['success']=result.get('target_exit')==0 and result.get('control_exit')==0 and len(flows)==1 and all(result.get(d+'_verified') for d in ('client_to_server','server_to_client')) and not proxy.errors
 (ROOT/'transparent-proxy-validation.json').write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))

def main():
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--self-test',action='store_true');parser.add_argument('--seconds',type=int,default=180);parser.add_argument('--label',default='session');args=parser.parse_args()
 if args.self_test:return self_test()
 if not re.fullmatch(r'[A-Za-z0-9_-]{1,32}',args.label):parser.error('Use an anonymous label such as A1, A2 or B1')
 paths=[((__import__('os').environ.get('WV_JUEGO') or __import__('os').path.expanduser(r'~\Desktop\wolfteam veterano\WolfVeterano')) + r'\Wolfteam.bin'),ROOT.parent.parent/'work/client/Wolfteam.bin']
 proxy=Proxy('149.34.50.94',{39701:31001,39702:31002,39704:31004},paths,ROOT/('proxy-game-'+time.strftime('%Y%m%d-%H%M%S')+'-'+args.label))
 active=ROOT/'active-proxy.json'
 def publish(ready):
  temporary=active.with_suffix('.tmp')
  temporary.write_text(json.dumps({'ready':ready,'session':str(proxy.session),'label':args.label,'pid':os.getpid(),'time':time.time()}),encoding='utf-8');temporary.replace(active)
 try:
  proxy.start();proxy.log('capture_label',label=args.label);publish(True);print('READY: authorized game endpoints only; '+str(proxy.session),flush=True)
  deadline=time.monotonic()+min(max(args.seconds,1),3600)  # hasta 60 min: grabacion unica con guion (GUION_GRABACION.md)
  while time.monotonic()<deadline and not proxy.stop.wait(.2):
   if (proxy.session/'stop.request').exists():break
 finally:
  proxy.close()
  try:
   current=json.loads(active.read_text()) if active.exists() else {}
   if current.get('pid')==os.getpid():publish(False)
  except (OSError,ValueError):pass
if __name__=='__main__':main()
