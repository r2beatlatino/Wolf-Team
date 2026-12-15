"""Volver a la lista de servidores (13/30 -> 13/31) y reentrar con conexion nueva; la lista del
lobby (15/03) se actualiza a los demas al entrar y salir, sin duplicar la cuenta."""
import asyncio, sys, importlib.util, os, tempfile
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'sv.db')
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
SCR = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(SCR, 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
res = []
def check(n, ok, det=''): res.append(ok); print(('OK   ' if ok else 'FALLA'), n, '' if ok else det)
PORT = 39805
async def main():
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(PORT, g, ns, rmap, ros, SCR, 'test_sv', host='127.0.0.1')
    async def entrar(login):
        C = Cli(*await asyncio.open_connection('127.0.0.1', PORT)); await C.send(login); await C.rd(0.8); return C
    A = await entrar(loginA)
    B = await entrar(loginB); ra = await A.rd(0.4)
    nB = ll._parse_login_user(enc(loginB, 0), t3).encode('utf-16-le')
    l = get(ra, 0x15, 0x03)
    check('entra B: A recibe la lista del lobby con B', bool(l) and nB in l[-1] and l[-1][2] == 2, ops(ra))
    await B.send(msg(0x13, 0x30, b'')); rb = await B.rd(0.4)
    check('13/30 -> 13/31 = 16x00 (real GUION2)', get(rb, 0x13, 0x31) == [bytes(16)], ops(rb))
    B2 = await entrar(loginB)                                  # conexion nueva antes de cerrar la vieja
    ra = await A.rd(0.4)
    l = get(ra, 0x15, 0x03)
    check('reentra B: lista sin duplicar (2 jugadores)', bool(l) and l[-1][2] == 2, [x[2] for x in l])
    B.w.close(); await asyncio.sleep(0.4); ra = await A.rd(0.4)
    l = get(ra, 0x15, 0x03)
    check('se cierra la conexion vieja de B: B sigue en la lista (la nueva)', bool(l) and nB in l[-1] and l[-1][2] == 2, [x[2] for x in l])
    B2.w.close(); await asyncio.sleep(0.4); ra = await A.rd(0.4)
    l = get(ra, 0x15, 0x03)
    check('B se va del todo: A ve la lista solo con A', bool(l) and l[-1][2] == 1 and nB not in l[-1], [x[2] for x in l])
    print('RESULTADO:', f'OK - lista de servidores ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    A.w.close(); srv.close(); await srv.wait_closed()
asyncio.run(main())
