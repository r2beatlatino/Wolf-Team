"""CACERIA DE WOLF y VOTACION PARA EXPULSAR con 4 cuentas simuladas. Ninguna esta grabada: se comprueban los formatos
leidos del cliente y las reglas elegidas (ver "CACERIA" y "VOTACION" en local_lobby.py).
    python pruebas/test_votacion_caceria.py
"""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os, re, sqlite3
WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
exec(open(os.path.join(WV, 'pruebas', 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
import inventario
ll.PAUSA_RONDA, ll.PAUSA_CAMBIO, ll.VOTO_SEG, ll.VOTO_PAUSA_AVISO = 0.2, 0.1, 1.5, 0.2
SEG = [60]
ll.room_time_points = lambda rc: (SEG[0], 100)


def otro_login(letra):
    """El login de B con otra letra al final del nombre (mismo largo)."""
    b = loginB[4]; p = re.search(rb'[0-9A-Fa-f]{32}', b).end(); n = b[p]
    return loginB[:4] + (b[:p + n] + letra + b[p + 1 + n:],)


def en_caceria(m, rondas):
    """La sala grabada, en modo 0x80 y con esas rondas para ganar."""
    b = bytearray(m[4]); p = 1 + b[0]; r = p + 1 + b[p]
    b[r + 1] = 0x80; b[r + 5] = rondas
    return m[:4] + (bytes(b),)


h = lambda rs, b1, n: [x[:n].hex() for x in get(rs, 0x16, b1)]


async def main():
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(39803, g, ns, rmap, ros, os.path.join(WV, 'pruebas'), 'test_votacion', host='127.0.0.1')
    logins = [loginA, loginB, otro_login(b'X'), otro_login(b'Y')]
    nombres = [ll._parse_login_user(enc(x, 0), t3) for x in logins]
    J = []

    async def todos(dur=0.25):
        return list(await asyncio.gather(*(c.rd(dur) for c in J)))

    async def entrar(i):
        c = Cli(*await asyncio.open_connection('127.0.0.1', 39803)); await c.send(logins[i]); await c.rd()
        await c.send(msg(0x12, 0x00, bytes.fromhex('26ac82f070') + bytes([0x20 + i]) + bytes.fromhex('c0a8010370')
                         + bytes([0x20 + i]) + bytes(4))); await c.rd()
        return c

    async def pedir(i, b2, b1, body, dur=0.25):
        await J[i].send(msg(b2, b1, bytes(body).ljust(16, b'\x00'))); return await todos(dur)

    async def empezar():
        for i in range(1, len(J)):
            await pedir(i, 0x16, 0x3c, [1])
        await J[0].send(msg(0x16, 0x18, b'')); r = await todos()
        for c in J:
            await c.send(msg(0x16, 0x22, b''))
        return r, await todos()

    J.append(await entrar(0))
    crear = en_caceria(createA, 3)
    rc = ll.parse_room_cfg(crear[4])
    check('la sala es Caceria, a 3 rondas', ll.es_caceria(rc) and ll.rondas_para_ganar(rc) == 3)
    await J[0].send(crear); await todos()
    for i in (1, 2, 3):
        c = await entrar(i); await c.send(poll); await c.rd()
        J.append(c); await pedir(i, 0x16, 0x06, [1])
    r, rc_ = await empezar()
    check('con 4 listos empieza', all(bytes(16) in get(x, 0x16, 0x19) for x in r))
    lista = get(rc_[0], 0x16, 0x23)[0][6:]
    eq = {lista[1 + 2 * k]: lista[2 + 2 * k] for k in range(lista[0])}
    rojos, azules = ([n for n, e in eq.items() if e == x] for x in (1, 2))
    check('dos humanos y dos lobos', len(rojos) == 2 and len(azules) == 2, eq)

    async def muere(quien, mata):
        return await pedir(quien, 0x16, 0x34, [mata, quien])
    # ---- CACERIA: rondas por eliminacion
    r = await muere(azules[0], rojos[0])
    check('muere un lobo: marcador sin puntos y la ronda sigue', h(r[0], 0x35, 5) == ['0000000000'] and not h(r[0], 0x27, 1), ops(r[0]))
    r = await muere(azules[1], rojos[0])
    check('mueren los dos lobos: ganan los humanos (1-0)', h(r[0], 0x27, 5) == ['0002010100'], h(r[0], 0x27, 5))
    r2 = await todos(0.4)
    check('ronda 2 sin cambio de lado', bool(h(r[0] + r2[0], 0x25, 2)) and not h(r[0] + r2[0], 0x59, 1))
    await muere(rojos[0], azules[0]); r = await muere(rojos[1], azules[0]); r2 = await todos(0.6)
    t = r[0] + r2[0]
    check('ronda 2 para los lobos (1-1) y cambio de lado (16/59, 4 x 16/7d, 16/a9)',
          h(t, 0x27, 5) == ['0003020101'] and len(h(t, 0x59, 1)) == 1 and len(h(t, 0x7d, 3)) == 4 and len(h(t, 0xa9, 1)) == 1, ops(t))
    check('ronda 3: los jugadores van en el otro equipo', bool(h(t, 0x25, 1)) and get(t, 0x16, 0x25)[0][5:7] == bytes([0, 3 - eq[0]]),
          h(t, 0x25, 14))
    rojos, azules = azules, rojos
    # ---- VOTACION. Objetivo: el companero de equipo de J0
    mio = rojos if 0 in rojos else azules
    obj = next(n for n in mio if n != 0); rival = next(n for n in range(4) if n not in mio)
    con = sqlite3.connect(os.environ['WV_CUENTAS_DB'], timeout=10); con.row_factory = sqlite3.Row

    def unidades():
        x = con.execute('SELECT dias FROM inv_items WHERE nombre=? AND codigo=10039', (nombres[0],)).fetchone()
        return x[0] if x else 0
    r = await pedir(0, 0x16, 0x66, [obj, 2])
    check('sin el articulo 10039: error ce, solo al que pide', h(r[0], 0x67, 1) == ['ce'] and not h(r[1], 0x67, 1), h(r[0], 0x67, 4))
    inventario.agregar(con, nombres[0], 10039, 10); con.commit()
    u0 = unidades()
    r = await pedir(0, 0x16, 0x66, [rival, 2])
    check('votar a un rival: error ce y no gasta', h(r[0], 0x67, 1) == ['ce'] and unidades() == u0)
    r = await pedir(0, 0x16, 0x66, [obj, 2])
    check('empieza: 16/67 [0][pide][objetivo][motivo] a los 4 y gasta uno',
          all(h(x, 0x67, 4) == [bytes([0, 0, obj, 2]).hex()] for x in r) and unidades() == u0 - 1, (h(r[0], 0x67, 4), u0, unidades()))
    check('cuenta: 1 a favor', h(r[0], 0x69, 5) == [bytes([0, obj, 1, 0, 0]).hex()])
    r = await pedir(0, 0x16, 0x66, [obj, 2])
    check('otra a la vez: error cf', h(r[0], 0x67, 1) == ['cf'])
    r = await pedir(rival, 0x16, 0x68, [obj, 1])
    check('el voto de un rival no cuenta', not h(r[0], 0x69, 5))
    r = await pedir(0, 0x16, 0x68, [obj, 1])
    check('cambia su voto a en contra', h(r[0], 0x69, 5) == [bytes([0, obj, 0, 1, 0]).hex()], h(r[0], 0x69, 5))
    r = await todos(1.5)
    check('al acabar: 16/6b no expulsado', h(r[0], 0x6b, 6) == [bytes([0, obj, 0, 0, 1, 0]).hex()] and not h(r[0], 0x0b, 2), h(r[0], 0x6b, 6))
    r = await pedir(0, 0x16, 0x66, [obj, 2])
    check('a ese ya no se le puede votar en la partida: error d0', h(r[0], 0x67, 1) == ['d0'])
    r = await pedir(obj, 0x16, 0x66, [0, 4])
    check('motivo 4 (mala conexion) no pide articulo', h(r[0], 0x67, 4) == [bytes([0, obj, 0, 4]).hex()], h(r[0], 0x67, 4))
    r = await todos(2.2)
    check('expulsado: 16/6b 1 a todos, 16/0b, y el master pasa a otro',
          h(r[1], 0x6b, 6) == ['000001010000'] and h(r[1], 0x0b, 2) == ['0000'] and len(h(r[1], 0x0f, 2)) == 1, ops(r[1]))
    check('el expulsado vuelve al lobby (listas) y recibe el motivo (16/6d)',
          bool(get(r[0], 0x15, 0x03)) and bool(h(r[0], 0x01, 1)) and h(r[0], 0x6d, 2) == ['0004'], ops(r[0]))
    r = await pedir(0, 0x16, 0x06, [1])
    check('no puede volver a entrar a esa partida', h(r[0], 0x0b, 1) == ['00'] and bool(get(r[0], 0x13, 0x0f)), ops(r[0]))
    r = await pedir(obj, 0x16, 0x66, [rival, 1])
    check('con 3 jugadores ya no se puede votar: ce', h(r[obj], 0x67, 1) == ['ce'])
    # ---- se acaba el tiempo: gana el que tiene mas vivos
    SEG[0] = -4                                          # la proxima ronda dura 1 s
    r = await muere(obj, rival)
    ganan = 3 - eq[rival]                                # ya cambiados de lado
    check('muere el ultimo del equipo: ronda para el rival', [x[2] for x in get(r[1], 0x16, 0x27)] == [ganan], h(r[1], 0x27, 5))
    if not any(get(x, 0x16, 0x25) for x in r):
        r = await todos(0.5)
    r = await todos(1.6)
    check('se acaba el tiempo: gana el que tiene mas vivos (2 contra 1)', [x[2] for x in get(r[1], 0x16, 0x27)] == [ganan], h(r[1], 0x27, 5))
    print('RESULTADO:', f'OK - caceria y votacion ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    for c in J: c.w.close()
    srv.close(); await srv.wait_closed(); con.close()
asyncio.run(main())
sys.exit(0 if all(res) else 1)
