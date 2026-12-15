"""BLOQUE 2 completo con 2 cuentas simuladas (A = master, B = invitado):
crear, unirse por numero, cargado, cambiar equipo, Listo, chat, opciones, expulsar,
volver a entrar, salir del master -> pase de master a B."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os, json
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
def msg(b2,b1,body,b0=0): return (0,b0,b2,b1,body)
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
ops=lambda rs: [f'{a:02x}/{b:02x}' for a,b,_ in rs]
def get(rs,b2,b1): return [x[2] for x in rs if (x[0],x[1])==(b2,b1)]
res=[]
def check(nombre, ok, detalle=''):
    res.append(ok); print(('OK   ' if ok else 'FALLA'), nombre, detalle)

nB = ll._parse_login_user(enc(loginB, 0), t3).encode()   # el nombre que trae la grabacion de cada uno
async def main():
    g,ns,rmap,ros=ll.principal_responder_data(A1)
    scr=os.path.dirname(os.path.abspath(__file__))
    srv=await ll.principal_server(39796,g,ns,rmap,ros,scr,'test_bloque2',host='127.0.0.1')
    A=Cli(*await asyncio.open_connection('127.0.0.1',39796)); await A.send(loginA); await A.rd()
    await A.send(createA); ra=await A.rd()
    d0d=get(ra,0x16,0x0d); check('crear: 16/0d con numero de sala 1', bool(d0d) and d0d[0][5]==1)
    B=Cli(*await asyncio.open_connection('127.0.0.1',39796)); await B.send(loginB); await B.rd()
    await B.send(poll); rb=await B.rd()
    lst=get(rb,0x16,0x01); check('lista: cabecera trae numero 1', bool(lst) and lst[0][3]==1 and lst[0][4]==1)
    await B.send(msg(0x16,0x06,bytes([1])+bytes(15))); rb=await B.rd(); ra=await A.rd()
    st=get(rb,0x16,0x05)
    check('unirse: B recibe 16/07 + 16/05', '16/07' in ops(rb) and bool(st))
    check('unirse: A recibe la ficha de B', any(b[28:28+b[27]]==nB for b in get(ra,0x16,0x07)), ops(ra))
    check('16/05: master=jugador 0, sala 1', bool(st) and st[0][2]==0 and st[0][3]==1)
    tl=st[0][5] if st else 0
    check('16/05: la config dice 2 jugadores', bool(st) and st[0][6+tl+26]==2)
    def siguientes(b):
        tl=b[5]; p=6+tl+32; out=[]
        while p+16<=len(b):
            p+=16; La=b[p]
            if La==0: break
            Lu=b[p+1+La]; p+=2+La+Lu; out.append(b[p+68]); p+=73
        return out
    check('16/05: "siguiente" = [1, 0x42] como el real', bool(st) and siguientes(st[0])==[1,0x42], str(siguientes(st[0])) if st else '')
    await B.send(msg(0x16,0x52,b'')); rb=await B.rd(); ra=await A.rd()
    check('cargado: B recibe 0001 y 0000', [b[1] for b in get(rb,0x16,0x53)]==[1,0])
    check('cargado: B NO recibe 16/07 despues (como el real)', not get(rb,0x16,0x07), ops(rb))
    check('cargado: A recibe 0001', [b[1] for b in get(ra,0x16,0x53)]==[1])
    await B.send(msg(0x16,0x12,bytes(16))); rb=await B.rd(); ra=await A.rd()
    t=get(ra,0x16,0x13)
    check('equipo: B pasa a rojo pos 1 (A lo ve)', bool(t) and t[0][1:4]==bytes([1,1,1]), t[0][:4].hex() if t else '')
    await B.send(msg(0x16,0x3c,bytes([1])+bytes(15))); rb=await B.rd(); ra=await A.rd()
    check('Listo: A ve 16/3d 00 01 01', [b[:3].hex() for b in get(ra,0x16,0x3d)]==['000101'])
    await B.send(msg(0x16,0x3c,bytes(16))); await B.rd(); ra=await A.rd()
    check('quitar Listo: 00 01 00', [b[:3].hex() for b in get(ra,0x16,0x3d)]==['000100'])
    chat=bytes.fromhex('0000000000000868006f006c00610000')
    await B.send(msg(0x13,0x0e,chat)); rb=await B.rd(); ra=await A.rd()
    c=get(ra,0x13,0x0f)
    check('chat: A recibe "hola" de CuentaA01', bool(c) and 'CuentaA01' in c[0].decode('utf-16-le','ignore').replace('\x00','') or (bool(c) and b'T\x00h\x00u' in c[0] and b'h\x00o\x00l\x00a' in c[0]))
    check('chat: B tambien lo ve', bool(get(rb,0x13,0x0f)))
    opt=bytes.fromhex('2a4d006100740065006d006f007300200061006c00670075006e006f00730020006c006f0062006f0073000003300000000500780064000a04c0020a5c00020000000000640000000000000000000000')
    await A.send(msg(0x16,0x14,opt)); ra=await A.rd(); rb=await B.rd()
    real=bytes.fromhex('002a4d006100740065006d006f007300200061006c00670075006e006f00730020006c006f0062006f0073000003300000000500780064000a04c0020a006400')
    a15=get(ra,0x16,0x15)
    check('opciones: 16/15 identico al real', bool(a15) and a15[0].rstrip(b'\x00')==real.rstrip(b'\x00'))
    check('opciones: B recibe 16/15 + fichas', bool(get(rb,0x16,0x15)) and len(get(rb,0x16,0x07))==2)
    await A.send(msg(0x16,0x50,bytes([1])+bytes(15))); ra=await A.rd(); rb=await B.rd()
    check('expulsar: A recibe 16/51 y 16/0b 0001', '16/51' in ops(ra) and [b[:2].hex() for b in get(ra,0x16,0x0b)]==['0001'])
    check('expulsar: B recibe 16/0b 0001', [b[:2].hex() for b in get(rb,0x16,0x0b)]==['0001'])
    await B.send(poll); rb=await B.rd()
    await B.send(msg(0x16,0x06,bytes([1])+bytes(15))); rb=await B.rd(); ra=await A.rd()
    info=get(rb,0x16,0x07)
    check('volver a entrar: B es jugador 1, azul arriba', bool(info) and (info[0][7],info[0][12],info[0][13])==(1,2,0))
    await A.send(msg(0x16,0x0a,bytes(16))); ra=await A.rd(); rb=await B.rd()
    check('A sale: A recibe 16/0b 0000', [b[:2].hex() for b in get(ra,0x16,0x0b)][:1]==['0000'], ops(ra))
    check('A sale: B recibe 16/0b 0000 + 16/0f 0001 (B es master)',
          [b[:2].hex() for b in get(rb,0x16,0x0b)]==['0000'] and [b[:2].hex() for b in get(rb,0x16,0x0f)]==['0001'])
    await A.send(poll); ra=await A.rd()
    lst=get(ra,0x16,0x01)
    check('la sala sigue en la lista (B la mantiene)', bool(lst) and lst[0][3]==1)
    print('RESULTADO:', f'OK - Bloque 2 completo ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    for c in (A,B): c.w.close()
    srv.close(); await srv.wait_closed()
asyncio.run(main())
