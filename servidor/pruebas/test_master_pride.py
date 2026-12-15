"""El MASTER se reconoce como MASTER aunque su nombre no tenga 9 letras. El juego compara su nombre (13/35) con el del
MASTER del pride (17/01, 17/07) y, si no son iguales, esconde Aceptar, Rechazar, Ceder y Expulsar (visto el 15/12)."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os, sqlite3, struct
WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3, cuentas_db
exec(open(os.path.join(WV, 'pruebas', 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
NA, NB = (ll._parse_login_user(enc(l, 0), t3) for l in (loginA, loginB))
Lu = lambda s: bytes([2 * len(s)]) + s.encode('utf-16-le')
La = lambda s: bytes([len(s)]) + s.encode()
pad = lambda b: b.ljust((len(b) + 15) // 16 * 16, b'\x00')
NICK = 'Lobito'

async def main():
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(39798, g, ns, rmap, ros, os.path.join(WV, 'pruebas'), 'test_master', host='127.0.0.1')
    con = sqlite3.connect(os.environ['WV_CUENTAS_DB'], timeout=10)
    async def cli(login):
        c = Cli(*await asyncio.open_connection('127.0.0.1', 39798)); await c.send(login); return c, await c.rd()
    A, _ = await cli(loginA); A.w.close(); await asyncio.sleep(.5)                   # crea la cuenta
    con.execute('UPDATE cuentas SET apodo=? WHERE nombre=?', (NICK, NA)); con.commit()
    A, ra = await cli(loginA); B, _ = await cli(loginB)
    p = (get(ra, 0x13, 0x35) or [b''])[0]
    if not p:
        await A.send(msg(0x13, 0x34, b'')); p = (get(await A.rd(), 0x13, 0x35) or [b''])[0]
    check('13/35: el nombre va con su largo, sin espacios', p[1:].startswith(Lu(NICK)), p[:24].hex())
    n = 2 + p[1]; exp, din = con.execute('SELECT experiencia, dinero FROM cuentas WHERE nombre=?', (NA,)).fetchone()
    check('  y los numeros detras, corridos (6 ceros y la experiencia)', p[n:n + 6] == bytes(6)
          and struct.unpack_from('<I', p, n + 6)[0] == exp and len(p) == 128, p[n:n + 12].hex())
    await A.send(msg(0x17, 0x00, pad(Lu('MANADA') + Lu('lema')))); r = await A.rd()
    c = (get(r, 0x17, 0x01) or [b''])[0]
    check('17/01: el MASTER es el mismo nombre que 13/35', c[5:].startswith(Lu('MANADA') + Lu(NICK)), ops(r))
    pid = struct.unpack_from('<I', c, 1)[0]
    await B.send(msg(0x17, 0x06, pad(struct.pack('<I', pid)))); r = await B.rd()
    check('17/07: idem', (Lu('MANADA') + Lu(NICK)) in (get(r, 0x17, 0x07) or [b''])[0])
    await B.send(msg(0x17, 0x0a, pad(struct.pack('<I', pid) + b'\x01'))); await B.rd(); await A.rd()
    await A.send(msg(0x17, 0x0e, pad(La(NB) + Lu(NB) + b'\x01'))); r = await A.rd()
    check('aceptar: queda de miembro', con.execute('SELECT COUNT(*) FROM pride_miembros WHERE pride_id=?', (pid,)).fetchone()[0] == 2, ops(r))
    await A.send(msg(0x17, 0x1e, b'')); r = await A.rd()
    check('17/1f: cuenta y apodo del MASTER', (La(NA) + Lu(NICK)) in (get(r, 0x17, 0x1f) or [b''])[0])
    print('RESULTADO:', 'OK - master del pride' if all(res) else 'revisar', f'({sum(res)}/{len(res)})')
    for x in (A, B): x.w.close()
    srv.close(); await srv.wait_closed(); con.close()
asyncio.run(main())
