"""DESTRUCCION (bomba) contra la partida REAL grabada (DESTRUCCION 20/11 23:09-23:18).

Repite la partida con 2 cuentas simuladas (A = jugador 0 en el equipo 1, B = jugador 1 en el equipo 2,
como el master 24924 y 8232 en la grabacion) y compara los 16/27 byte a byte:
  ronda 1: bomba plantada, explota a los 40 s      -> 00 02 01 01 00 01 00 00 00 01
  ronda 2: plantada y desactivada                   -> 00 03 02 01 01 01 00 01 00 01
  ronda 3: A mata a B (eliminacion)                 -> 00 04 02 01 02 01 00 02 00 01
  ronda 4: se acaba el tiempo sin plantar           -> 00 05 02 01 03 01 00 03 00 01
  cambio de lado: 16/59 00 01 03 00 03 01 00 01 + 16/7d + 16/a9, cola del 16/25 02 01 01
  rondas 5-9 por kills hasta el 5-3                  -> ... 00 09 01 05 03 (fin)
Para no esperar: ronda de 1 s (+5), bomba de 1 s, pausas cortas.
    python pruebas/test_destruccion.py
"""
import asyncio
import os
import sys
import tempfile
import importlib.util

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'destruccion.db')
os.chdir(WV)
sys.path.insert(0, os.path.join(WV, 'broker'))
sys.path.insert(0, WV)
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ll)
import type3_cipher as t3

ll.PAUSA_RONDA = 0.3
ll.PAUSA_CAMBIO = 0.2
ll.BOMBA_SEG = 1
ll.room_time_points = lambda rc: (1, 100)

SALA = 'proxy-game-20261118-122955-SALA'
A1 = 'proxy-game-20261117-123605-A1'
DES = 'proxy-game-20261120-230256-DESTRUCCION'
dec = lambda d: ll._decode_dir_msgs(d, 'client_to_server', 39702, t3)
sc, ac, dc = dec(SALA), dec(A1), dec(DES)
f = lambda m, b2, b1: next((x for x in m if x[2] == b2 and x[3] == b1), None)
loginA = f(sc, 0x13, 0x00); loginB = f(ac, 0x13, 0x00); poll = f(sc, 0x16, 0x00)
crearD = f(dc, 0x16, 0x0c)                      # la sala Destruccion REAL (modo 04, 05 rondas, 150 s)
msg = lambda b2, b1, body: (0, 0, b2, b1, body)
enc = lambda m, s: t3.encrypt_message(m[1], m[3], m[2], s, m[4])
UDP_A = bytes.fromhex('26ac82f0701fc0a80103701f00000000'); UDP_B = bytes.fromhex('26ac82f07020c0a80103702000000000')


class Cli:
    def __init__(s, r, w): s.r, s.w, s.seq, s.buf, s.log = r, w, 0, b'', []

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
        s.log += out
        return out


get = lambda rs, b2, b1: [x[2] for x in rs if (x[0], x[1]) == (b2, b1)]
h27 = lambda rs: [x.hex()[:20] for x in get(rs, 0x16, 0x27)]
fallos = 0


def chk(ok, que, det=''):
    global fallos
    print('✅' if ok else '❌', que, det if not ok else '')
    fallos += 0 if ok else 1


PLANTAR = msg(0x16, 0x38, bytes.fromhex('00140000d4c1de00fc1eb768061fb768'))
DESACTIVAR = msg(0x16, 0x3a, bytes.fromhex('02010000000000000000000000000000'))
A_MATA_B = msg(0x16, 0x34, bytes.fromhex('0100000000010000440000ff4baade00'))   # [muere 1][mata 0]
B_MATA_A = msg(0x16, 0x34, bytes.fromhex('00010000000100002c00000049dc0577'))   # [muere 0][mata 1]


async def main():
    rc = ll.parse_room_cfg(crearD[4])
    chk(ll.es_destruccion(rc) and not ll.es_conquest(rc), 'la sala grabada se reconoce como Destruccion')
    chk(rc['tiempo'] == (150).to_bytes(2, 'little'), 'ronda de 150 s (antes se cambiaba a 600)')
    chk(ll.rondas_para_ganar(rc) == 5, 'rondas para ganar: 5')
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(39799, g, ns, rmap, ros, tempfile.mkdtemp(), 'test_destruccion', host='127.0.0.1')
    A = Cli(*await asyncio.open_connection('127.0.0.1', 39799)); await A.send(loginA); await A.rd()
    await A.send(msg(0x12, 0x00, UDP_A)); await A.rd()
    await A.send(crearD); await A.rd()
    B = Cli(*await asyncio.open_connection('127.0.0.1', 39799)); await B.send(loginB); await B.rd()
    await B.send(msg(0x12, 0x00, UDP_B)); await B.rd(); await B.send(poll); await B.rd()
    await B.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); await B.rd(); await A.rd()
    await B.send(msg(0x16, 0x3c, bytes([1]) + bytes(15))); await B.rd(); await A.rd()
    await A.send(msg(0x16, 0x18, b'')); await A.rd(); await B.rd()
    await B.send(msg(0x16, 0x22, b'')); rb = await B.rd()
    chk([x[4:11].hex() for x in get(rb, 0x16, 0x23)] == ['00000200010102'], '16/23 con la cola real 01 01 02', [x.hex() for x in get(rb, 0x16, 0x23)])
    await A.send(msg(0x16, 0x22, b'')); await A.rd(); await B.rd()

    async def esperar_ronda(cli, dur):
        r = await cli.rd(dur)
        return r

    # ronda 1: explota
    await A.send(PLANTAR); ra = await A.rd(0.3)
    chk(get(ra, 0x16, 0x39)[:1] == [bytes([0, ll.BOMBA_SEG]).ljust(16, b'\x00')] and ll.make_side_swap_body(1, 3)[:8].hex() == '0001030003010001',
        'plantar: 16/39 00 [segundos] a todos')
    rb = await B.rd(1.5)
    chk(bool(get(rb, 0x16, 0x3b)) and h27(rb) == ['00020101000100000001'], 'ronda 1: la bomba explota sola -> 16/3b + 16/27 real', str(h27(rb)))
    await A.send(msg(0x16, 0x32, bytes(16))); ra = await A.rd(0.6)
    chk(len(get(ra, 0x16, 0x33)) == 1 and not get(ra, 0x16, 0x1b), 'entre rondas: 16/32 -> 16/33')
    rb = await B.rd(0.4)
    chk([x[:2].hex() + x[4:9].hex() for x in get(B.log, 0x16, 0x25)] == ['00020200010102'], 'ronda 2: 16/25 como el real', [x.hex() for x in get(B.log, 0x16, 0x25)])
    # ronda 2: desactivada
    await A.send(PLANTAR); await A.rd(0.2)
    await A.send(DESACTIVAR); rb = await B.rd(0.4)
    chk(bool(get(rb, 0x16, 0x3b)) and h27(rb) == ['00030201010100010001'], 'ronda 2: desactivada -> 16/27 real', str(h27(rb)))
    await B.rd(0.5)
    # ronda 3: A elimina a B
    await A.send(A_MATA_B); rb = await B.rd(0.4)
    chk([x[:7].hex() for x in get(rb, 0x16, 0x35)] == ['00010002000100'] and h27(rb) == ['00040201020100020001'],
        'ronda 3: eliminacion -> 16/35 y 16/27 iguales a los reales', f'{[x.hex() for x in get(rb, 0x16, 0x35)]} {h27(rb)}')
    await B.rd(0.5)
    # ronda 4: tiempo sin plantar
    rb = await B.rd(6.5)
    chk(h27(rb) == ['00050201030100030001'], 'ronda 4: tiempo sin plantar -> gana el defensor (real)', str(h27(rb)))
    await B.rd(0.9); rb = B.log
    chk(get(rb, 0x16, 0x59)[:1] == [bytes.fromhex('00010300030100010000000000000000')], 'cambio de lado: 16/59 real', [x.hex() for x in get(rb, 0x16, 0x59)])
    chk([x[:3].hex() for x in get(rb, 0x16, 0x7d)] == ['000002', '000101'] and len(get(rb, 0x16, 0xa9)) == 1, 'cambio de lado: 16/7d de cada jugador + 16/a9')
    chk([x[:2].hex() + x[4:9].hex() for x in get(rb, 0x16, 0x25)][-1:] == ['00050200020101'], 'ronda 5: 16/25 con la cola cambiada 02 01 01', [x.hex() for x in get(rb, 0x16, 0x25)])
    # rondas 5-9 como la grabacion: B, B, A, A, A matan
    esperado = {5: '00060203020300020003', 6: '00070203030300030003', 7: '00080104030400030004', 8: '00090105030500030005'}
    seq = [(5, B_MATA_A), (6, B_MATA_A), (7, A_MATA_B), (8, A_MATA_B)]
    for n, k in seq:
        await (B if k is B_MATA_A else A).send(k); rb = await B.rd(0.4)
        chk(h27(rb) == [esperado[n]], f'ronda {n} = 16/27 real' + (' (FIN 5-3)' if n == 8 else ''), str(h27(rb)))
        await B.rd(0.5)
    await A.send(msg(0x16, 0x32, bytes(16))); await B.send(msg(0x16, 0x32, bytes(16)))
    ra = await A.rd(10.8)
    chk(bool(get(ra, 0x16, 0x1b)), 'fin: resultados 16/1b a los 10 s')
    import sqlite3
    hist = sorted(r[0] for r in sqlite3.connect(ll.cuentas_db.DB_PATH).execute(
        'select resultado from partida_jugadores order by rowid desc limit 2'))
    chk(hist == ['derrota', 'victoria'], 'base: un ganador y un perdedor', str(hist))
    for c in (A, B):
        c.w.close()
    srv.close(); await srv.wait_closed()

asyncio.run(main())
print('FALLOS', fallos)
sys.exit(1 if fallos else 0)
