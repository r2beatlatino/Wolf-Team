"""CONQUEST (banderas) contra la partida REAL grabada (PERFILES 02:47-03:00).

Repite las capturas de la grabacion con 2 cuentas simuladas y compara los 16/27 byte a byte:
  ronda 1: 4 banderas contra 1 al llegar a 0 s      -> 00 02 01 01 00 01 00 00 00 01
  ronda 2: el rojo junta las 5 (una pasa por neutral) -> 00 03 01 02 00 02 00 00 00 02
  rondas 3-5: las 5 banderas                          -> ... 00 06 01 05 00 05 00 00 00 05 (fin)
Despues, otra partida: empate de banderas en 0 s (no termina), la siguiente captura desempata,
y luego B abandona (el que queda gana la ronda en curso, partida no valida).
Para no esperar 3 minutos por ronda: tiempo de ronda 1 s (+5) y pausa entre rondas 0.3 s.
    python pruebas/test_conquest.py
"""
import asyncio
import os
import sys
import tempfile
import importlib.util

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'conquest.db')
os.chdir(WV)
sys.path.insert(0, os.path.join(WV, 'broker'))
sys.path.insert(0, WV)
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ll)
import type3_cipher as t3

ll.PAUSA_RONDA = 0.3
ll.room_time_points = lambda rc: (1, 100)

SALA = 'proxy-game-20261118-122955-SALA'
A1 = 'proxy-game-20261117-123605-A1'
PERF = 'proxy-game-20261120-022456-PERFILES'
dec = lambda d: ll._decode_dir_msgs(d, 'client_to_server', 39702, t3)
sc, ac, pc = dec(SALA), dec(A1), dec(PERF)
f = lambda m, b2, b1: next((x for x in m if x[2] == b2 and x[3] == b1), None)
loginA = f(sc, 0x13, 0x00); loginB = f(ac, 0x13, 0x00); poll = f(sc, 0x16, 0x00)
crearC = f(pc, 0x16, 0x0c)                      # la sala Conquest REAL ("Ven y unete!", modo 01)
msg = lambda b2, b1, body: (0, 0, b2, b1, body)
enc = lambda m, s: t3.encrypt_message(m[1], m[3], m[2], s, m[4])
UDP_A = bytes.fromhex('26ac82f0701fc0a80103701f00000000'); UDP_B = bytes.fromhex('26ac82f07020c0a80103702000000000')


class Cli:
    def __init__(s, r, w): s.r, s.w, s.seq, s.buf = r, w, 0, b''

    async def send(s, m):
        s.w.write(enc(m, s.seq)); s.seq += 1; await s.w.drain()

    async def rd(s, dur=0.4):
        out = []; end = asyncio.get_event_loop().time() + dur
        while asyncio.get_event_loop().time() < end:
            try:
                d = await asyncio.wait_for(s.r.read(8192), timeout=0.1)
                if d == b'':
                    break
                s.buf += d
            except asyncio.TimeoutError:
                pass
            while len(s.buf) >= 8:
                m = t3.decrypt_message(s.buf)
                if not m or m['total'] > len(s.buf) or not m['checksum_ok']:
                    break
                out.append((m['header'][2], m['header'][1], m['body'])); s.buf = s.buf[m['total']:]
        return out


get = lambda rs, b2, b1: [x[2] for x in rs if (x[0], x[1]) == (b2, b1)]
fallos = 0


def chk(ok, que, det=''):
    global fallos
    print('✅' if ok else '❌', que, det if not ok else '')
    fallos += 0 if ok else 1


REAL27 = {n: bytes.fromhex(h) for n, h in (
    (1, '00020101000100000001000000000000'), (2, '00030102000200000002000000000000'),
    (3, '00040103000300000003000000000000'), (4, '00050104000400000004000000000000'),
    (5, '00060105000500000005000000000000'))}
cap = lambda bandera, bando, extra=0: msg(0x16, 0x36, bytes([bandera, bando, extra]) + bytes(13))


async def main():
    chk(crearC is not None and ll.es_conquest(ll.parse_room_cfg(crearC[4])), 'la sala grabada se reconoce como Conquest')
    chk(ll.rondas_conquest(ll.parse_room_cfg(crearC[4])) == 5, 'la sala grabada tiene 5 rondas')
    ex = f(dec('proxy-game-20261120-232600-MODO2'), 0x16, 0x0c) if os.path.isdir('proxy-game-20261120-232600-MODO2') else None
    if ex:
        rcx = ll.parse_room_cfg(ex[4])
        chk(ll.es_conquest(rcx) and ll.rondas_para_ganar(rcx) == 3, 'la sala EX-Conquest grabada (modo 0x41, 3 rondas) va como Conquest')
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(39796, g, ns, rmap, ros, tempfile.mkdtemp(), 'test_conquest', host='127.0.0.1')
    A = Cli(*await asyncio.open_connection('127.0.0.1', 39796)); await A.send(loginA); await A.rd()
    await A.send(msg(0x12, 0x00, UDP_A)); await A.rd()
    await A.send(crearC); await A.rd()
    B = Cli(*await asyncio.open_connection('127.0.0.1', 39796)); await B.send(loginB); await B.rd()
    await B.send(msg(0x12, 0x00, UDP_B)); await B.rd(); await B.send(poll); await B.rd()
    await B.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); await B.rd(); await A.rd()

    async def empezar():
        await B.send(msg(0x16, 0x3c, bytes([1]) + bytes(15))); await B.rd(); await A.rd()
        await A.send(msg(0x16, 0x18, b'')); await A.rd(); await B.rd()
        await A.send(msg(0x16, 0x22, b'')); await A.rd()
        await B.send(msg(0x16, 0x22, b'')); await B.rd(); await A.rd()

    await empezar()
    # ---- ronda 1: como la grabacion, 4 contra 1 y se acaba el tiempo
    todo = []
    for b, t in ((4, 2), (0, 1), (1, 1), (2, 1), (3, 1)):
        await A.send(cap(b, t)); todo += await A.rd(0.2)
    chk(len(get(todo, 0x16, 0x37)) == 5 and not get(todo, 0x16, 0x27), 'capturas: 16/37 con ceros y la ronda sigue')
    rb = await B.rd(6.5)
    chk(get(rb, 0x16, 0x27) == [REAL27[1]], 'ronda 1 por tiempo (4 contra 1) = 16/27 real', [x.hex() for x in get(rb, 0x16, 0x27)])
    chk([x[:2].hex() + x[4:9].hex() for x in get(rb, 0x16, 0x25)] == ['00020200010102'], 'ronda 2 empieza: 16/25 [00 02][tiempo] 02 00 01 01 02', [x.hex() for x in get(rb, 0x16, 0x25)])
    await A.send(msg(0x16, 0x32, bytes(16))); ra = await A.rd()
    chk(len(get(ra, 0x16, 0x33)) == 1 and not get(ra, 0x16, 0x1b), 'entre rondas: 16/32 -> 16/33 (sin terminar)')
    # ---- ronda 2: todas, pasando la 4 por neutral
    for b, t, x in ((4, 2, 0), (0, 1, 0), (1, 1, 0), (2, 1, 0), (3, 1, 0), (4, 0, 0xff), (4, 1, 0)):
        await A.send(cap(b, t, x)); rb = await B.rd(0.15)
    rb += await B.rd(0.2)
    chk(get(rb, 0x16, 0x27) == [REAL27[2]], 'ronda 2 con las 5 banderas = 16/27 real', [x.hex() for x in get(rb, 0x16, 0x27)])
    await B.rd(0.5)
    await B.send(msg(0x16, 0x34, bytes.fromhex('0001000100000100b90b000020b82001'))); rb = await B.rd()
    chk([x[1:5].hex() for x in get(rb, 0x16, 0x35)] == ['02000000'], 'una kill en Conquest: 16/35 muestra las rondas (2-0), no suma', [x.hex() for x in get(rb, 0x16, 0x35)])
    # ---- rondas 3 a 5
    for n in (3, 4, 5):
        for b in range(5):
            await A.send(cap(b, 1)); rb = await B.rd(0.15)
        rb += await B.rd(0.2)
        chk(get(rb, 0x16, 0x27) == [REAL27[n]], f'ronda {n} = 16/27 real' + (' (FIN: 5-0)' if n == 5 else ''), [x.hex() for x in get(rb, 0x16, 0x27)])
        await B.rd(0.5)
    await A.send(msg(0x16, 0x32, bytes(16))); await B.send(msg(0x16, 0x32, bytes(16)))
    ra = await A.rd(10.8)
    chk(bool(get(ra, 0x16, 0x1b)) and bool(get(ra, 0x13, 0x67)), 'fin: a los 10 s resultados 16/1b y vuelta a la sala')
    import sqlite3
    hist = sorted(r[0] for r in sqlite3.connect(ll.cuentas_db.DB_PATH).execute(
        'select resultado from partida_jugadores order by rowid desc limit 2'))
    chk(hist == ['derrota', 'victoria'], 'base: un ganador y un perdedor', str(hist))
    await B.rd(0.3)

    # ---- otra partida: empate en 0 s, desempate y abandono
    await empezar()
    await A.send(cap(0, 1)); await A.rd(0.2)
    await A.send(cap(4, 2)); await A.rd(0.2)
    rb = await B.rd(6.5)
    chk(not get(rb, 0x16, 0x27), 'empate 1 a 1 al llegar a 0 s: la ronda NO termina')
    await A.send(cap(1, 1)); rb = await B.rd(0.4)
    chk(get(rb, 0x16, 0x27) == [REAL27[1]], 'la siguiente captura desempata y gana la ronda', [x.hex() for x in get(rb, 0x16, 0x27)])
    await B.rd(0.5); await A.rd(0.2)
    # ronda 2: empate en 0 s y la primera KILL decide (EX-Conquest 23:55:47)
    await A.send(cap(0, 1)); await A.rd(0.2)
    await A.send(cap(4, 2)); await A.rd(0.2)
    await B.rd(6.5)
    await B.send(msg(0x16, 0x34, bytes.fromhex('00010000000100000f00000020b88800'))); rb = await B.rd(0.4)
    orden_ops = [(x[0], x[1]) for x in rb if (x[0], x[1]) in ((0x16, 0x35), (0x16, 0x27))]
    chk(orden_ops == [(0x16, 0x35), (0x16, 0x27)] and get(rb, 0x16, 0x35)[0][1:5].hex() == '01000000'
        and get(rb, 0x16, 0x27) == [bytes.fromhex('00030201010100010001000100000000')],
        'empate en 0 s: la primera kill gana la ronda (16/35 con las rondas de antes, luego 16/27)',
        f'{orden_ops} {[x[2].hex() for x in rb if x[0] == 0x16 and x[1] in (0x35, 0x27)]}')
    await B.rd(0.5); await A.rd(0.2)
    await B.send(msg(0x16, 0x0a, bytes(16))); await B.rd(); ra = await A.rd()
    chk(get(ra, 0x16, 0x27) == [bytes.fromhex('00040102010200010002000100000000')],
        'B abandona en la ronda 3: A gana la ronda en curso y termina (como 03:00:34)', [x.hex() for x in get(ra, 0x16, 0x27)])
    hist = sorted(r[0] for r in sqlite3.connect(ll.cuentas_db.DB_PATH).execute(
        'select resultado from partida_jugadores order by rowid desc limit 2'))
    chk(hist == ['abandono', 'invalida'], 'base: abandono = partida no valida', str(hist))
    for c in (A, B):
        c.w.close()
    srv.close(); await srv.wait_closed()

asyncio.run(main())
print('FALLOS', fallos)
sys.exit(1 if fallos else 0)
