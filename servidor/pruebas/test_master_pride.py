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
    A.w.close(); await asyncio.sleep(.5); A, ra = await cli(loginA)                  # sale y vuelve a entrar
    p = (get(ra, 0x13, 0x35) or [b''])[0]
    if not p:
        await A.send(msg(0x13, 0x34, b'')); p = (get(await A.rd(), 0x13, 0x35) or [b''])[0]
    q = p[2 + p[1] + 99:]; cab = struct.pack('<I', pid) + Lu('MANADA') + Lu(NICK)
    check('al volver a entrar, 13/35 trae el pride y su MASTER', q.startswith(cab), q[:40].hex())
    check('  miembros y marca de MASTER como en la grabacion', q[len(cab):len(cab) + 12] == bytes.fromhex('000000000200000000000008'))
    # la marca: solo la registra el MASTER, y viaja en el perfil al volver a entrar
    pedido = msg(0x14, 0x86, pad(bytes(4) + La('803803427906')))
    marca = lambda: con.execute('SELECT marca FROM prides WHERE id=?', (pid,)).fetchone()[0]
    await B.send(pedido); r = await B.rd()
    check('un miembro no registra la marca, y se le avisa', marca() == '' and get(r, 0x14, 0x87)[0][:1] != bytes(1)
          and bool(get(r, 0x13, 0x0f)), ops(r))
    await A.send(pedido); r = await A.rd()
    check('el MASTER si la registra', marca() == '803803427906' and get(r, 0x14, 0x87) == [bytes(16)], ops(r))
    # la ficha que ve otro jugador (13/24 -> 13/25): nombre, marca e intro del pride, sin el aviso interno
    con.execute("UPDATE prides SET intro='hola', aviso='solo miembros' WHERE id=?", (pid,)); con.commit()
    await B.send(msg(0x13, 0x24, pad(La(NA) + Lu(NICK)))); r = await B.rd()
    f = (get(r, 0x13, 0x25) or [b''])[0]
    check('13/25: la ficha de otro trae su pride, marca e intro', f[2 + f[1] + 72:].startswith(
        cab + bytes(4) + b'\x02' + La('803803427906') + bytes(3) + Lu('hola') + bytes.fromhex('0008')), f.hex())
    check('13/25: sin el aviso interno', 'solo miembros'.encode('utf-16-le') not in f and bool(f))
    con.execute("UPDATE prides SET intro='', aviso='' WHERE id=?", (pid,)); con.commit()
    for quien, login, estado in (('MASTER', loginA, '0008'), ('miembro', loginB, '0800')):
        (A if quien == 'MASTER' else B).w.close(); await asyncio.sleep(.5); X, rx = await cli(login)
        p = (get(rx, 0x13, 0x35) or [b''])[0]
        if not p:
            await X.send(msg(0x13, 0x34, b'')); p = (get(await X.rd(), 0x13, 0x35) or [b''])[0]
        q = p[2 + p[1] + 99:][len(cab):]
        X.w.close()
        check(f'perfil del {quien} con la marca y su estado', q.startswith(bytes(4) + b'\x02' + La('803803427906') + bytes(4)
              + bytes.fromhex(estado)), q[:32].hex())
    # contra los dos 13/35 reales con pride (GUION2)
    import glob, json, pride
    reales = []
    for f in glob.glob('proxy-game-*GUION2/private-streams.jsonl'):
        for l in open(f, encoding='utf-8'):
            r = json.loads(l)
            if r.get('kind') == 'data' and r.get('server_port') == 39702 and r['direction'] == 'server_to_client':
                b = bytes.fromhex(r['hex'])
                while len(b) >= 8:
                    m = t3.decrypt_message(b)
                    if not m or not m['total']: break
                    if m['header'][1:3] == b'\x35\x13' and len(m['body']) > 128: reales.append(m['body'])
                    b = b[m['total']:]
    con.execute('UPDATE cuentas SET apodo=NULL'); con.commit(); con.row_factory = sqlite3.Row
    lu = lambda b, o: b[o + 1:o + 1 + b[o]].decode('utf-16-le')
    for real in reales:
        yo = lu(real, 1); o = 2 + real[1] + 99; rid = struct.unpack_from('<I', real, o)[0]
        nom = lu(real, o + 4); jefe = lu(real, o + 5 + real[o + 4])
        for t in ('prides', 'pride_miembros'): con.execute(f'DELETE FROM {t}')
        otro = next(lu(x, 1) for x in reales if lu(x, 1) != yo)
        con.execute("INSERT INTO prides (id, nombre, lider, creado) VALUES (?,?,?,0)", (rid, nom, jefe))
        for c_ in (yo, otro): con.execute('INSERT INTO pride_miembros VALUES (?,?,?,0)', (rid, c_, 8 if c_ == jefe else 4))
        con.commit()
        base = real[:o].ljust(128, b'\0')
        check('perfil con pride = real, byte a byte', pride.perfil_con_pride(con, yo, base) == real)
        # el o-4 es el 3er puesto del torneo, igual para todos: con marca propia no cambia
        con.execute("UPDATE prides SET marca='102401102201'")
        check('con marca, el 3er puesto del torneo no se toca', pride.perfil_con_pride(con, yo, base)[:o] == real[:o])
    check('habia 2 perfiles reales con pride', len(reales) == 2, len(reales))
    print('RESULTADO:', 'OK - master del pride' if all(res) else 'revisar', f'({sum(res)}/{len(res)})')
    for x in (A, B): x.w.close()
    srv.close(); await srv.wait_closed(); con.close()
asyncio.run(main())
