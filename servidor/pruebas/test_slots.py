"""A crea sala; B y C se unen. Verifica en lo que recibe A:
 - 16/05: cada jugador = [equipo][pos][flag][ID] ANTES de su nombre, con SU ID.
 - A rojo/0, B azul/0 (arriba), C rojo/1.  - 16/07 empujado: nombre e ID del que entro."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
SALA='proxy-game-20261118-122955-SALA'; A1='proxy-game-20261117-123605-A1'; B1='proxy-game-20261117-125319-B1'
JOIN=next((d for d in sorted(os.listdir('.')) if 'JOIN2' in d), None)
dec=lambda d: ll._decode_dir_msgs(d,'client_to_server',39702,t3)
sc,ac,bc,jc=dec(SALA),dec(A1),dec(B1),dec(JOIN)
f=lambda m,b2,b1: next((x for x in m if x[2]==b2 and x[3]==b1), None)
enc=lambda m,s: t3.encrypt_message(m[1],m[3],m[2],s,m[4])
loginA=f(sc,0x13,0x00); createA=f(sc,0x16,0x0c); poll=f(sc,0x16,0x00); join=f(jc,0x16,0x06)
logins=[f(ac,0x13,0x00), f(bc,0x13,0x00) or f(ac,0x13,0x00)]

async def rd(reader, dur=0.6):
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

def parse_state(b):
    tl=b[5]; p=6+tl+32; res=[]
    while p+16<len(b):
        team,pos,flag=b[p],b[p+1],b[p+2]; pid=b[p+3:p+5].hex(); p+=16
        La=b[p]
        if La==0: break
        nm=b[p+1:p+1+La].decode('latin1'); Lu=b[p+1+La]; p+=2+La+Lu+73
        res.append((nm,team,pos,pid))
    return res

async def main():
    g,ns,rmap,ros=ll.principal_responder_data(A1)
    scr=os.path.dirname(os.path.abspath(__file__))
    srv=await ll.principal_server(39797,g,ns,rmap,ros,scr,'test_slots',host='127.0.0.1')
    ra,wa=await asyncio.open_connection('127.0.0.1',39797)
    wa.write(enc(loginA,0)); await wa.drain(); await rd(ra)
    wa.write(enc(createA,1)); await wa.drain(); await rd(ra)
    otros=[]
    for lg in logins:
        r,w=await asyncio.open_connection('127.0.0.1',39797)
        w.write(enc(lg,0)); await w.drain(); await rd(r,0.4)
        w.write(enc(poll,1)); await w.drain(); await rd(r,0.4)
        w.write(enc(join,2)); await w.drain(); mine=await rd(r,0.6)
        otros.append((r,w,mine))
    rA=await rd(ra,0.6)
    infos=[x[2] for x in rA if (x[0],x[1])==(0x16,0x07)]
    # el ultimo en entrar (C) recibe el 16/05 completo: ahi se ven los 3
    est=[x[2] for x in otros[-1][2] if (x[0],x[1])==(0x16,0x05)]
    jug=parse_state(est[-1]) if est else []
    print('C ve (nombre, equipo, pos, ID):', jug)
    for h in infos:
        print(' 16/07 a A: nick', h[28:28+h[27]].decode('latin1'), 'idx', h[7], 'equipo', h[12], 'pos', h[13], 'ID', h[14:16].hex())
    slots=[(t,p) for _,t,p,_ in jug]
    ids=[i for *_,i in jug]
    ok = slots==[(1,0),(2,0),(1,1)] and len(set(ids))==3 and len(infos)==2
    ok = ok and all(h[14:16].hex()==ids[k+1] and (h[12],h[13])==slots[k+1] and h[7]==k+1 for k,h in enumerate(infos))
    print('RESULTADO:', 'OK - slots de arriba hacia abajo, IDs y nombres alineados' if ok else 'revisar')
    for _,w,_ in otros: w.close()
    wa.close(); srv.close(); await srv.wait_closed()
asyncio.run(main())
