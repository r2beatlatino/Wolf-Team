"""BLOQUE 4: partida con 2 cuentas simuladas. UDP propio en la ficha, iniciar, cargar,
eliminaciones -> marcador, B abandona -> fin (16/27), A pide resultados -> vuelta a la sala."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
SALA='proxy-game-20261118-122955-SALA'; A1='proxy-game-20261117-123605-A1'
dec=lambda d: ll._decode_dir_msgs(d,'client_to_server',39702,t3)
sc,ac=dec(SALA),dec(A1)
f=lambda m,b2,b1: next((x for x in m if x[2]==b2 and x[3]==b1), None)
loginA=f(sc,0x13,0x00); createA=f(sc,0x16,0x0c); loginB=f(ac,0x13,0x00); poll=f(sc,0x16,0x00)
def msg(b2,b1,body): return (0,0,b2,b1,body)
enc=lambda m,s: t3.encrypt_message(m[1],m[3],m[2],s,m[4])
class Cli:
    def __init__(s,r,w): s.r,s.w,s.seq,s.buf=r,w,0,b''
    async def send(s,m): s.w.write(enc(m,s.seq)); s.seq+=1; await s.w.drain()
    async def rd(s,dur=0.4):
        out=[]; end=asyncio.get_event_loop().time()+dur
        while asyncio.get_event_loop().time()<end:
            try:
                d=await asyncio.wait_for(s.r.read(8192),timeout=0.15)
                if d==b'': break
                s.buf+=d
            except asyncio.TimeoutError: pass
            while len(s.buf)>=8:
                m=t3.decrypt_message(s.buf)
                if not m or m['total']>len(s.buf) or not m['checksum_ok']: break
                out.append((m['header'][2],m['header'][1],m['body'])); s.buf=s.buf[m['total']:]
        return out
get=lambda rs,b2,b1: [x[2] for x in rs if (x[0],x[1])==(b2,b1)]
ops=lambda rs: [f'{a:02x}/{b:02x}' for a,b,_ in rs]
res=[]
def check(n,ok,det=''): res.append(ok); print(('OK   ' if ok else 'FALLA'), n, det)
UDP_A=bytes.fromhex('26ac82f0701fc0a80103701f00000000'); UDP_B=bytes.fromhex('26ac82f07020c0a80103702000000000')
async def main():
    g,ns,rmap,ros=ll.principal_responder_data(A1)
    srv=await ll.principal_server(39795,g,ns,rmap,ros,os.path.dirname(os.path.abspath(__file__)),'test_partida',host='127.0.0.1')
    A=Cli(*await asyncio.open_connection('127.0.0.1',39795)); await A.send(loginA); await A.rd()
    await A.send(msg(0x12,0x00,UDP_A)); ra=await A.rd()
    check('12/00 -> 12/01 eco con la UDP de A', get(ra,0x12,0x01)[:1]==[b'\x00'+UDP_A[:15]])
    await A.send(createA); await A.rd()
    B=Cli(*await asyncio.open_connection('127.0.0.1',39795)); await B.send(loginB); await B.rd()
    await B.send(msg(0x12,0x00,UDP_B)); await B.rd(); await B.send(poll); await B.rd()
    await B.send(msg(0x16,0x06,bytes([1])+bytes(15))); rb=await B.rd(); ra=await A.rd()
    st=get(rb,0x16,0x05)[0]
    pa=bytes.fromhex('c0a80103701f'); pb=bytes.fromhex('c0a801037020')
    check('ficha de sala: A con 28703 y B con 28704', st.count(pa)==2 and st.count(pb)==2)
    i7=get(ra,0x16,0x07)[0]
    check('ficha 16/07 de B (a A) con UDP 28704', pb in i7 and pa not in i7)
    await B.send(msg(0x16,0x3c,bytes([1])+bytes(15))); await B.rd(); await A.rd()
    await A.send(msg(0x16,0x18,b'')); ra=await A.rd(); rb=await B.rd()
    check('iniciar: A recibe 16/17 [0,3],[1,3] + 16/19', [b[:3].hex() for b in get(ra,0x16,0x17)]==['000003','000103'] and bool(get(ra,0x16,0x19)), ops(ra))
    check('iniciar: B tambien', [b[:3].hex() for b in get(rb,0x16,0x17)]==['000003','000103'] and bool(get(rb,0x16,0x19)))
    await A.send(msg(0x16,0x22,b'')); ra=await A.rd(); rb=await B.rd()
    check('cargado A: 16/17 [0,4] a ambos + 16/23 a A', get(ra,0x16,0x17)[0][:3].hex()=='000004' and get(rb,0x16,0x17)[0][:3].hex()=='000004' and get(ra,0x16,0x23)==[ll._MATCH_LOADED23])
    await B.send(msg(0x16,0x22,b'')); await B.rd(); await A.rd()
    await A.send(msg(0x16,0x34,bytes.fromhex('0100000100000100070c000000000000'))); ra=await A.rd(); rb=await B.rd()
    check('B elimina a A (lo manda A, el que muere): 16/35 = real (00 0000 0100 01 00)', get(rb,0x16,0x35)[:1]==[bytes.fromhex('00000001000100000000000000000000')], get(rb,0x16,0x35)[0].hex() if get(rb,0x16,0x35) else '')
    await B.send(msg(0x16,0x34,bytes.fromhex('0001010100000100b90b000101000000'))); rb=await B.rd(); ra=await A.rd()
    check('A elimina a B con bonus (lo manda B): 16/35 = real (00 0200 0100 00 01)', get(ra,0x16,0x35)[:1]==[bytes.fromhex('00020001000001000000000000000000')], get(ra,0x16,0x35)[0].hex() if get(ra,0x16,0x35) else '')
    await A.send(msg(0x14,0x70,bytes(16))); ra=await A.rd()
    check('14/70 -> 14/71', bool(get(ra,0x14,0x71)))
    await B.send(msg(0x16,0x72,bytes(32))); rb=await B.rd()
    check('16/72 -> 16/73', bool(get(rb,0x16,0x73)))
    await B.send(msg(0x16,0x0a,bytes(16))); rb=await B.rd(); ra=await A.rd()
    check('B abandona: A recibe 16/0b 0001 + 16/27 (fin)', [b[:2].hex() for b in get(ra,0x16,0x0b)]==['0001'] and get(ra,0x16,0x27)==[ll.make_end_body(2,1,1)] and get(ra,0x16,0x27)[0][2]==1, ops(ra))
    import sqlite3
    hist = [r for r in sqlite3.connect(ll.cuentas_db.DB_PATH).execute('select nombre,resultado from partida_jugadores order by rowid desc limit 2')]
    check('base: B abandona -> A partida NO VALIDA (real PERFILES 03:00:44), B abandono', sorted(x[1] for x in hist)==['abandono','invalida'], str(hist))
    await A.send(msg(0x16,0x32,bytes(16))); ra=await A.rd()
    check('A 16/32 -> 16/33 resultados', len(get(ra,0x16,0x33))==1 and len(get(ra,0x16,0x33)[0])==48)
    ra=await A.rd(10.8)
    check('a los 10 s: 13/67 + 16/1b (vuelta a la sala)', bool(get(ra,0x13,0x67)) and bool(get(ra,0x16,0x1b)), ops(ra))
    avisos=[x for x in get(ra,0x13,0x0f) if x[7]==4]
    check('aviso real: PARTIDA NO VALIDA ... No se entregan GP, oro ni victoria.', len(avisos)==1 and avisos[0][14:14+avisos[0][13]].decode('utf-16-le')==ll.AVISO_ABANDONO, ops(ra))
    print('RESULTADO:', f'OK - partida completa ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    for c in (A,B): c.w.close()
    srv.close(); await srv.wait_closed()
asyncio.run(main())
