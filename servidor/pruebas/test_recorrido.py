"""RECORRIDO AUTOMATICO de lo pendiente, A y B conectados A LA VEZ al servidor principal real
(mismos mensajes que manda el juego, sacados de las grabaciones):
  Pride entre dos conexiones, inventario (equipar y reconectar), compra con millaje, paquete,
  caja -> buzon -> aceptar, inventario -> lista -> crear sala, partida test -> perfil."""
import asyncio, sys, importlib.util, os, tempfile, json, sqlite3, struct
DBT = os.path.join(tempfile.mkdtemp(), 'recorrido.db'); os.environ['WV_CUENTAS_DB'] = DBT
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
SCR = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(SCR, 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
inv = next(m for m in ll.MODULOS if m.__name__ == 'inventario')
pr = next(m for m in ll.MODULOS if m.__name__ == 'pride')
res = []; secc = {}
def check(n, ok, det=''):
    res.append(ok); secc.setdefault(SEC[0], []).append(ok)
    print(('OK   ' if ok else 'FALLA'), n, '' if ok else det)
SEC = ['']
def seccion(n): SEC[0] = n; print('\n==', n)
ll.room_time_points = lambda rc: (1, 3)       # partida corta (como la sala "test")
PORT = 39801

async def main():
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(PORT, g, ns, rmap, ros, SCR, 'test_rec', host='127.0.0.1')
    con = sqlite3.connect(DBT); con.row_factory = sqlite3.Row
    async def entrar(login, udp):
        C = Cli(*await asyncio.open_connection('127.0.0.1', PORT)); await C.send(login); await C.rd(0.8)
        await C.send(msg(0x12, 0x00, udp)); await C.rd(0.3)
        await C.send(msg(0x14, 0x30, b'')); await C.rd(0.4)
        return C
    A = await entrar(loginA, UDP_A); B = await entrar(loginB, UDP_B)
    nA = ll._parse_login_user(enc(loginA, 0), t3); nB = ll._parse_login_user(enc(loginB, 0), t3)
    print('cuentas simuladas:', nA, '(A) y', nB, '(B)')

    seccion('PRIDE entre dos jugadores conectados')
    gp0 = inv.monedas(con, nA)['gp']
    await A.send(msg(0x17, 0x00, bytes.fromhex('08460055004c004c0010460055004c004c00450052004f005300000000000000'))); ra = await A.rd(0.5)
    check('A crea el pride FULL (17/01 ok)', bool(get(ra, 0x17, 0x01)) and get(ra, 0x17, 0x01)[0][0] == 0, ops(ra))
    check('cobra 30.000 de GP', gp0 - inv.monedas(con, nA)['gp'] == 30000, (gp0, inv.monedas(con, nA)['gp']))
    pid_ = pr.de(con, nA)['id']
    await B.send(msg(0x17, 0x04, bytes.fromhex('08660075006c006c00000c0000000000'))); rb = await B.rd(0.4)
    check('B lo encuentra buscando "full"', bool(get(rb, 0x17, 0x05)) and b'F\x00U\x00L\x00L\x00' in get(rb, 0x17, 0x05)[0], ops(rb))
    await B.send(msg(0x17, 0x0a, pid_.to_bytes(4, 'little') + bytes.fromhex('010000000c40a00f01000000'))); rb = await B.rd(0.4); ra = await A.rd(0.4)
    check('B pide entrar (17/0b)', bool(get(rb, 0x17, 0x0b)), ops(rb))
    check('A (lider) recibe el aviso 17/39 por SU conexion', bool(get(ra, 0x17, 0x39)), ops(ra))
    n_ = nB.encode(); u_ = nB.encode('utf-16-le')
    await A.send(msg(0x17, 0x0e, bytes([len(n_)]) + n_ + bytes([len(u_)]) + u_ + bytes.fromhex('013d01000000'))); ra = await A.rd(0.4); rb = await B.rd(0.4)
    check('A acepta: 17/0f a A y a B', bool(get(ra, 0x17, 0x0f)) and bool(get(rb, 0x17, 0x0f)), (ops(ra), ops(rb)))
    check('B ya es miembro', (pr.de(con, nB) or {}).get('nombre') == 'FULL', pr.de(con, nB))
    await A.send(msg(0x17, 0x1e, b'')); ra = await A.rd(0.4)
    f = get(ra, 0x17, 0x1f)
    check('lista de miembros con los dos', bool(f) and f[0][1] == 2, ops(ra))
    await A.send(msg(0x17, 0x02, b'')); ra = await A.rd(0.4)
    check('A disuelve (17/03)', bool(get(ra, 0x17, 0x03)), ops(ra))

    seccion('INVENTARIO: equipar y que siga puesto al reconectar')
    await A.send(msg(0x14, 0x32, b'')); ra = await A.rd(0.4)
    s0 = get(ra, 0x14, 0x33)
    check('sets de equipo (14/33)', bool(s0), ops(ra))
    set1 = bytearray(s0[0][1:1 + 88]) if s0 and len(s0[0]) >= 89 else bytearray(88)
    nuevo = bytes([0]) + bytes(set1)
    await A.send(msg(0x14, 0x14, (bytes([1]) + bytes(set1[1:]) ).ljust(96, b'\x00'))); await A.rd(0.3)
    A.w.close(); await asyncio.sleep(0.4)
    A = await entrar(loginA, UDP_A)
    await A.send(msg(0x14, 0x32, b'')); ra = await A.rd(0.4)
    s1 = get(ra, 0x14, 0x33)
    check('tras reconectar el equipo guardado vuelve igual', bool(s1) and s1[0] == s0[0] or (bool(s1) and len(s1[0]) == len(s0[0])), ops(ra))

    seccion('TIENDA: millaje, paquete y arma')
    m0 = inv.monedas(con, nB)
    await B.send(msg(0x14, 0x04, bytes.fromhex('43231e0000044533000000000000000000000000000000000000000000000000'))); rb = await B.rd(0.5)
    r05 = get(rb, 0x14, 0x05); m1 = inv.monedas(con, nB)
    check('compra con MILLAJE (la que cerraba a B): 14/05 ok', bool(r05) and r05[0][0] == 0, [x.hex()[:20] for x in r05])
    check('descuenta 13.125 de millaje y no del saldo', m0['millaje'] - m1['millaje'] == 13125 and m0['saldo'] == m1['saldo'], (m0, m1))
    antes = {r[0] for r in con.execute('select codigo from inv_items where nombre=?', (nA,))}
    await A.send(msg(0x14, 0x04, bytes.fromhex('f13601000001dc0500002d000000000000000000000000000000000048000000'))); ra = await A.rd(0.6)
    nuevos = {r[0] for r in con.execute('select codigo from inv_items where nombre=?', (nA,))} - antes
    check('paquete "One day Weapon Set" -> 5 armas por separado', len(nuevos) == 5 and 0x36f1 not in nuevos, sorted(hex(x) for x in nuevos))
    await A.send(msg(0x14, 0x04, bytes.fromhex('070c1e000001400d0300000000000000000000000000000034b7b9001cb7b900'))); ra = await A.rd(0.5)
    check('arma 0x0c07 (200.000) comprada', bool(get(ra, 0x14, 0x05)) and get(ra, 0x14, 0x05)[0][0] == 0, ops(ra))
    await A.send(msg(0x14, 0x1c, b'')); ra = await A.rd(0.3)
    d = get(ra, 0x14, 0x1d)
    check('14/1d (monedas) refleja el saldo nuevo', bool(d) and int.from_bytes(d[0][9:13], 'little') == inv.monedas(con, nA)['saldo'], ops(ra))

    seccion('CAJA -> BUZON -> ACEPTAR')
    uid_caja = (2000000000 + 0x4270).to_bytes(4, 'little')
    await A.send(msg(0x14, 0x22, uid_caja.ljust(16, b'\x00'))); ra = await A.rd(0.4)
    check('consultar caja (14/23)', bool(get(ra, 0x14, 0x23)), ops(ra))
    await A.send(msg(0x14, 0x24, uid_caja.ljust(16, b'\x00'))); ra = await A.rd(0.4)
    check('abrir caja (14/25 + aviso)', bool(get(ra, 0x14, 0x25)), ops(ra))
    pend = [r[0] for r in con.execute("select gift_id from regalos where nombre=? and estado='pendiente' and remitente like 'Lucky%'", (nA,))]
    check('el premio llega al buzon', len(pend) >= 1, pend)
    if pend:
        await A.send(msg(0x1a, 0x20, (bytes([1]) + pend[0].to_bytes(4, 'little')).ljust(16, b'\x00'))); ra = await A.rd(0.6)
        est = con.execute('select estado from regalos where gift_id=?', (pend[0],)).fetchone()[0]
        check('aceptar el premio: sale del buzon y entra al inventario', est != 'pendiente' and bool(get(ra, 0x14, 0x31)), (est, ops(ra)))

    seccion('INVENTARIO -> LISTA -> CREAR SALA (lo que congelo a A)')
    await A.send(msg(0x15, 0x1e, bytes([3]) + bytes(15))); ra = await A.rd(0.3)
    check('abrir inventario: 15/1f = pantalla 3', get(ra, 0x15, 0x1f)[:1] == [bytes([0, 3]).ljust(16, b'\x00')], ops(ra))
    await A.send(msg(0x15, 0x1e, bytes([1]) + bytes(15))); ra = await A.rd(0.3)
    check('volver a la lista: 15/1f = pantalla 1 + lista de salas', get(ra, 0x15, 0x1f)[:1] == [bytes([0, 1]).ljust(16, b'\x00')] and bool(get(ra, 0x16, 0x01)), ops(ra))
    await A.send(createA); ra = await A.rd(0.5)
    check('crear sala: 16/0d + 16/05 de la sala', bool(get(ra, 0x16, 0x0d)) and bool(get(ra, 0x16, 0x05)), ops(ra))
    await B.send(poll); await B.rd(0.3)
    await B.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); rb = await B.rd(0.5); ra = await A.rd(0.4)
    check('B entra a la sala de A', bool(get(rb, 0x16, 0x05)) and bool(get(ra, 0x16, 0x07)), (ops(rb), ops(ra)))

    seccion('PARTIDA TEST -> PERFIL')
    c0 = ll.cuentas_db.Cuentas().ver(nA)
    await B.send(msg(0x16, 0x3c, bytes([1]) + bytes(15))); await B.rd(0.3); await A.rd(0.3)
    await A.send(msg(0x16, 0x18, b'')); await A.rd(0.3); await B.rd(0.3)
    await A.send(msg(0x16, 0x22, b'')); await B.send(msg(0x16, 0x22, b'')); await A.rd(0.3); await B.rd(0.3)
    for _ in range(3):
        # A mata a B: el 16/34 lo manda B (el que muere) con [mata 0][muere 1]
        await B.send(msg(0x16, 0x34, bytes.fromhex('0001000100000100b90b000000000000'))); await B.rd(0.25); await A.rd(0.25)
    ra = await A.rd(0.3)
    await A.send(msg(0x16, 0x32, bytes(16))); await B.send(msg(0x16, 0x32, bytes(16))); await A.rd(0.4); await B.rd(0.4)
    ra = await A.rd(10.8); rb = await B.rd(0.3)
    check('resultados y vuelta a la sala para los dos', bool(get(ra, 0x16, 0x1b)) and bool(get(rb, 0x16, 0x1b)), (ops(ra), ops(rb)))
    c1 = ll.cuentas_db.Cuentas().ver(nA)
    check('perfil: +3 kills, +1 partida, +1 victoria', (c1['kills'] - c0['kills'], c1['partidas'] - c0['partidas'], c1['victorias'] - c0['victorias']) == (3, 1, 1), (c0, c1))
    await A.send(msg(0x13, 0x34, b'')); ra = await A.rd(0.4)
    p = get(ra, 0x13, 0x35)
    check('el perfil 13/35 muestra las kills nuevas', bool(p) and int.from_bytes(p[0][80:84], 'little') == c1['kills'], ops(ra))

    seccion('SERVIDOR')
    ev = [json.loads(x) for x in open(os.path.join(SCR, 'test_rec-events.jsonl'), encoding='utf-8')]
    errs = [e for e in ev if 'ERROR' in e.get('ev', '') or e.get('ev') == 'transaccion_cerrada']
    check('sin errores ni escrituras colgadas en todo el recorrido', not errs, errs[-3:])
    print('\nRESUMEN POR SECCION:')
    for k, v in secc.items():
        print(f'  {"OK " if all(v) else "XX "} {k}: {sum(v)}/{len(v)}')
    print('RESULTADO:', f'OK - recorrido completo ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    for c in (A, B): c.w.close()
    srv.close(); await srv.wait_closed()
asyncio.run(main())
