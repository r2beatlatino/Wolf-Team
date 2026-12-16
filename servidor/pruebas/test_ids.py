"""Verifica IDs unicos: A y B reciben IDs distintos en el login (13/01) y el 16/07 que llega a A
cuando entra B lleva el ID de B (no el de A) -> A ve a B como OTRO jugador con su nombre."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
SALA='proxy-game-20261118-122955-SALA'; A1='proxy-game-20261117-123605-A1'
JOIN=next((d for d in sorted(os.listdir('.')) if 'JOIN2' in d), None)
sc=ll._decode_dir_msgs(SALA,'client_to_server',39702,t3)
ac=ll._decode_dir_msgs(A1,'client_to_server',39702,t3)
jc=ll._decode_dir_msgs(JOIN,'client_to_server',39702,t3)
f=lambda m,b2,b1: next((x for x in m if x[2]==b2 and x[3]==b1), None)
loginA=f(sc,0x13,0x00); createA=f(sc,0x16,0x0c)
loginB=f(ac,0x13,0x00); pollB=f(sc,0x16,0x00); joinB=f(jc,0x16,0x06)
enc=lambda m,s: t3.encrypt_message(m[1],m[3],m[2],s,m[4])

async def rd(reader, dur=0.8):
    buf=b''; out=[]; end=asyncio.get_event_loop().time()+dur
    while asyncio.get_event_loop().time()<end:
        try:
            d=await asyncio.wait_for(reader.read(8192),timeout=0.2)
            if d==b'': break
            buf+=d
        except asyncio.TimeoutError: pass
        while len(buf)>=8:
            m=t3.decrypt_message(buf)
            if not m or m['total']>len(buf) or not m['checksum_ok']: break
            out.append((m['header'][2],m['header'][1],m['body'])); buf=buf[m['total']:]
    return out

def login_id(msgs):
    b=next((x[2] for x in msgs if (x[0],x[1])==(0x13,0x01)), None)
    return b[1:3].hex() if b else None

async def main():
    g,ns,rmap,ros=ll.principal_responder_data(A1)
    scr=os.path.dirname(os.path.abspath(__file__))
    srv=await ll.principal_server(39798,g,ns,rmap,ros,scr,'test_ids',host='127.0.0.1')
    ra,wa=await asyncio.open_connection('127.0.0.1',39798)
    wa.write(enc(loginA,0)); await wa.drain(); la=await rd(ra,0.4)
    wa.write(enc(createA,1)); await wa.drain(); await rd(ra,0.4)
    rb,wb=await asyncio.open_connection('127.0.0.1',39798)
    wb.write(enc(loginB,0)); await wb.drain(); lb=await rd(rb,0.4)
    wb.write(enc(pollB,1)); await wb.drain(); await rd(rb,0.4)
    idA, idB = login_id(la), login_id(lb)
    print('ID de A en login:', idA, '| ID de B en login:', idB)
    wb.write(enc(joinB,2)); await wb.drain(); await rd(rb,0.8)
    rA=await rd(ra,0.8)
    info=[x[2] for x in rA if (x[0],x[1])==(0x16,0x07)]
    est=[x[2] for x in rA if (x[0],x[1])==(0x16,0x05)]
    ok=False
    if info:
        h=info[-1]; L=h[27]; nick=h[28:28+L].decode('latin1')
        print('16/07 que llega a A: nick', nick, 'ID', h[14:16].hex())
        ok = h[14:16].hex()==idB and idA!=idB
    print('A recibio', [f'{x[0]:02x}/{x[1]:02x}' for x in rA])
    if est:
        e=est[-1]
        print('16/05 trozo:', e.hex()[-60:])
        print('16/05 en A contiene ID A:', bytes.fromhex(idA) + b'\x00\x00\x3d\x00' in e,
              '| ID B:', bytes.fromhex(idB) + b'\x00\x00\x3d\x00' in e,
              '| ID grabado 6f0a:', b'\x6f\x0a\x00\x00\x3d\x00' in e)
    print('RESULTADO:', 'OK - IDs unicos, A ve a B con SU ID' if ok else 'revisar')
    for w in (wa,wb): w.close()
    srv.close(); await srv.wait_closed()
asyncio.run(main())
