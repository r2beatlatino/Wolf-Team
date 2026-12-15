"""BLOQUE 3: perfil de otro jugador (13/24->13/25), lista de jugadores del lobby (solo
conectados) y chat del lobby, contra la captura GUION."""
import asyncio, sys, importlib.util, os, tempfile
DBT = os.path.join(tempfile.mkdtemp(), 'cuentas_b3.db'); os.environ['WV_CUENTAS_DB'] = DBT
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
cdb = ll.cuentas_db
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
res=[]
def check(n,ok,det=''): res.append(ok); print(('OK   ' if ok else 'FALLA'), n, det)
REAL_T = '00124300750065006e0074006100410030003100000000000000b6440f0040420f0000000000ec040000404b4c00003d000000000000000000000000000000000100000000000000100000001a0000000c00000000000000030000000000000000000000000000000000000000000000'
REAL_F = '00124300750065006e00740061004200300032000000000000002f480f00941b0f0000000000e20c0000404b4c00003d0000000000000000000000000100000000000000000000001a000000000000001400000000000000050000000000000000000000000000000000000000000000'
cT = dict(experiencia=1000630, puntos=1260, dinero=5000000, nivel=0x3d, derrotas=0, victorias=1, muertes=16, kills=26, partidas=3)
g = bytearray(cdb.make_other_profile_body('CuentaA01', cT)); g[80] = 0x0c        # [80] sin identificar
check('13/25 CuentaA01 = real (salvo 1 campo sin identificar)', bytes(g).hex() == REAL_T)
cF = dict(experiencia=1001519, puntos=3298, dinero=5000000, nivel=0x3d, derrotas=1, victorias=0, muertes=26, kills=0, partidas=5)
g = bytearray(cdb.make_other_profile_body('CuentaB02', cF)); g[80] = 0x14; g[30:34] = bytes.fromhex('941b0f00')
check('13/25 CuentaB02 = real (salvo 2 campos sin identificar)', bytes(g).hex() == REAL_F)
check('13/25 nombre corto (Nauzer) = 96 bytes como el real', len(cdb.make_other_profile_body('Nauzer', cdb.Cuentas(DBT).ver('Nauzer'))) == 96)
check('pedido 13/24 -> nombre', cdb.parse_profile_request(bytes.fromhex('094375656e7461413031124300750065006e0074006100410030003100be9300')) == 'CuentaA01')
check('chat del lobby = real (que fue)', ll.make_chat_body('CuentaB02', bytes.fromhex('0000000000000e71007500650020006600750065000000000000000000000000')).hex()
      == '00000000000000124300750065006e0074006100420030003200000e7100750065002000660075006500000000000000')
async def main():
    g_,ns,rmap,ros=ll.principal_responder_data(A1)
    srv=await ll.principal_server(39798,g_,ns,rmap,ros,os.path.dirname(os.path.abspath(__file__)),'test_b3',host='127.0.0.1')
    A=Cli(*await asyncio.open_connection('127.0.0.1',39798)); await A.send(loginA); await A.rd(0.8)
    B=Cli(*await asyncio.open_connection('127.0.0.1',39798)); await B.send(loginB); await B.rd(0.8)
    nA = ll._parse_login_user(enc(loginA, 0), t3); nB = ll._parse_login_user(enc(loginB, 0), t3)
    await A.send(msg(0x15,0x20,bytes(16))); ra = await A.rd(0.6)
    lst = get(ra,0x15,0x03)
    txt = lst[0] if lst else b''
    check('lista del lobby: 2 jugadores, los conectados', bool(lst) and txt[2] == 2 and nA.encode('utf-16-le') in txt and nB.encode('utf-16-le') in txt, ops(ra))
    check('lista del lobby: sin jugadores grabados de otros', bool(lst) and txt.count(b'\x00\x00\x3d\x00') <= 3)
    req = bytes([len(nA)]) + nA.encode() + bytes([2*len(nA)]) + nA.encode('utf-16-le')
    await B.send(msg(0x13,0x24,req.ljust(32, b'\x00'))); rb = await B.rd(0.5)
    p = get(rb,0x13,0x25)
    check(f'B ve el perfil de {nA} (13/25 con su nombre)', bool(p) and nA.encode('utf-16-le') in p[0], ops(rb))
    await A.send(msg(0x13,0x0e,bytes.fromhex('0000000000000e71007500650020006600750065000000000000000000000000'))); ra = await A.rd(0.4); rb = await B.rd(0.4)
    check('chat del lobby llega a los dos', bool(get(ra,0x13,0x0f)) and bool(get(rb,0x13,0x0f)))
    for pant in (3, 4, 1, 0):
        await A.send(msg(0x15,0x1e,bytes([pant])+bytes(15))); ra = await A.rd(0.4)
        f = get(ra,0x15,0x1f)
        check(f'pantalla {pant}: 15/1f = 00 {pant:02x} (eco real)', f[:1] == [bytes([0,pant]).ljust(16,b"\x00")], ops(ra))
    print('RESULTADO:', f'OK - Bloque 3 ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    for c in (A,B): c.w.close()
    srv.close(); await srv.wait_closed()
asyncio.run(main())
