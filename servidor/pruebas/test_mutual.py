"""Parte 2: A crea sala, B se une (16/06). Verifica que B recibe 16/05 con A+B,
y que A recibe un empuje 16/05 con A+B (se ven mutuamente)."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os, re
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
def names(b): return [x.group().decode('utf-16-le','ignore') for x in re.finditer(rb'(?:[\x20-\x7e\xa1]\x00){3,}',b)]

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

# los nombres que trae la grabacion de cada uno (base temporal: sin apodos)
NA, NB = (ll._parse_login_user(enc(l, 0), t3) for l in (loginA, loginB))

async def main():
    g,ns,rmap,ros=ll.principal_responder_data(A1)
    scr=os.path.dirname(os.path.abspath(__file__))
    srv=await ll.principal_server(39799,g,ns,rmap,ros,scr,'test_mutual',host='127.0.0.1')
    ra,wa=await asyncio.open_connection('127.0.0.1',39799)
    wa.write(enc(loginA,0)); await wa.drain(); await rd(ra,0.4)
    wa.write(enc(createA,1)); await wa.drain(); await rd(ra,0.4)
    print('A creo su sala.')
    rb,wb=await asyncio.open_connection('127.0.0.1',39799)
    wb.write(enc(loginB,0)); await wb.drain(); await rd(rb,0.4)
    wb.write(enc(pollB,1)); await wb.drain(); await rd(rb,0.4)
    # B se une
    wb.write(enc(joinB,2)); await wb.drain()
    rB=await rd(rb,0.8)
    estadoB=[body for (b2,b1,body) in rB if (b2,b1)==(0x16,0x05)]
    nB=names(estadoB[-1]) if estadoB else []
    print('B al unirse recibe 16/05 con jugadores:', [n for n in nB if n in (NA, NB)] or nB)
    # A debe haber recibido un empuje 16/05 con A+B
    rA=await rd(ra,0.8)
    # Como el real: A solo recibe la FICHA (16/07) del que entra
    fichas=[body[28:28+body[27]].decode('latin1') for (b2,b1,body) in rA if (b2,b1)==(0x16,0x07)]
    print('A recibe la ficha 16/07 de:', fichas)
    okB=(NA in nB and NB in nB)
    okA=NB in fichas
    print('RESULTADO:', 'OK - A y B se ven mutuamente' if (okA and okB) else f'parcial (B ve ambos={okB}, A ve ambos={okA})')
    for w in (wa,wb): w.close()
    srv.close(); await srv.wait_closed()
asyncio.run(main())
