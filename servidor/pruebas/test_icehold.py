"""ICE HOLD (0x20) y el aviso de CACERIA (0x80), contra la partida REAL de 3 jugadores (MODOS3 + amigo, 21/11).

1) Cuerpos iguales a los reales: 16/25 y 16/23 con 3 jugadores, 16/35 (repite [mata][muere]), 16/27, 16/63.
2) En el servidor, 1 contra 1 con la sala real: congelar, ronda por eliminacion, tiempo empatado que decide
   la siguiente baja, revivir (16/62 -> 16/63) y partida hasta el 5 (con resultados en la base).
3) Caceria con 2: no empieza; 16/19 a3 + 16/19 ab + el aviso real (con "hay 2").
Ronda de 1 s (+5) y pausas cortas para no esperar.
    python pruebas/test_icehold.py
"""
import asyncio
import os
import sqlite3
import sys
import tempfile
import importlib.util

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'icehold.db')
os.chdir(WV)
sys.path.insert(0, os.path.join(WV, 'broker'))
sys.path.insert(0, WV)
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ll)
import type3_cipher as t3

ll.PAUSA_RONDA = 0.3
ll.room_time_points = lambda rc: (1, 100)
fallos = 0


def chk(ok, que, det=''):
    global fallos
    print('✅' if ok else '❌', que, det if not ok else '')
    fallos += 0 if ok else 1


X = bytes.fromhex
TRES = [(0, 1), (1, 2), (2, 2)]
# ---- 1) cuerpos contra los bytes reales
chk(ll.make_new_round_body(2, 0x7d, TRES) == X('00027d00030001010202020000000000'), '16/25 con 3 jugadores = real (15:07:15)')
chk(ll.make_loaded_body(0x70, TRES) == X('00017000000003000101020202000000'), '16/23 con 3 jugadores = real (15:05:40)')
chk(ll.make_loaded_body(0x025d, [(0, 1), (1, 2)]) == ll._MATCH_LOADED23, '16/23 con 2 jugadores = el de siempre')
chk(ll.make_score_body(0, 0, 0, 2) == X('00000000000002000000000000000000'), '16/35 repite [mata][muere] = real (15:06:49)')
chk(ll.make_score_body(1, 2, 1, 0) == X('00010002000100000000000000000000'), '16/35 = real (15:08:21)')
chk(ll.make_round_end_body(2, 2, {1: 0, 2: 1}) == X('00020200010000010000000100000000'), '16/27 ronda 1 = real (15:07:05)')
chk(ll.make_round_end_body(8, 1, {1: 5, 2: 2}) == X('00080105020500020005000200000000'), '16/27 final 5-2 = real (15:13:02)')
crearI = None
if os.path.isdir('proxy-game-20261121-145804-MODOS3'):
    crearI = next((m for m in ll._decode_dir_msgs('proxy-game-20261121-145804-MODOS3', 'client_to_server', 39702, t3)
                   if (m[2], m[3]) == (0x16, 0x0c)), None)
if crearI is None:
    print('⬜ sin la grabacion MODOS3: no se prueba en el servidor')
    print('FALLOS', fallos); sys.exit(1 if fallos else 0)
rc = ll.parse_room_cfg(crearI[4])
chk(ll.es_icehold(rc) and ll.rondas_para_ganar(rc) == 5 and rc['tiempo'] == (120).to_bytes(2, 'little'), 'la sala grabada es Ice Hold, 5 rondas, 120 s')


def con_modo(m, modo):
    b = bytearray(m[4]); p = 1 + b[0]; lp = b[p]; b[p + 1 + lp + 1] = modo
    return (m[0], m[1], m[2], m[3], bytes(b))


# ---- 2) en el servidor
SALA = 'proxy-game-20261118-122955-SALA'; A1 = 'proxy-game-20261117-123605-A1'
dec = lambda d: ll._decode_dir_msgs(d, 'client_to_server', 39702, t3)
sc, ac = dec(SALA), dec(A1)
f = lambda m, b2, b1: next((x for x in m if x[2] == b2 and x[3] == b1), None)
loginA = f(sc, 0x13, 0x00); loginB = f(ac, 0x13, 0x00); poll = f(sc, 0x16, 0x00)
msg = lambda b2, b1, body: (0, 0, b2, b1, body)
enc = lambda m, s: t3.encrypt_message(m[1], m[3], m[2], s, m[4])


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
B_MUERE = msg(0x16, 0x34, X('0001000000000000b90b000020b87800'))   # lo manda B: [mata 0][muere 1]
A_MUERE = msg(0x16, 0x34, X('0100000000000000b90b000020b87800'))   # lo manda A: [mata 1][muere 0]


async def main():
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(39801, g, ns, rmap, ros, tempfile.mkdtemp(), 'test_icehold', host='127.0.0.1')
    A = Cli(*await asyncio.open_connection('127.0.0.1', 39801)); await A.send(loginA); await A.rd()
    await A.send(crearI); await A.rd()
    B = Cli(*await asyncio.open_connection('127.0.0.1', 39801)); await B.send(loginB); await B.rd()
    await B.send(poll); await B.rd()
    await B.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); await B.rd(); await A.rd()
    await B.send(msg(0x16, 0x3c, bytes([1]) + bytes(15))); await B.rd(); await A.rd()
    await A.send(msg(0x16, 0x18, b'')); await A.rd(); await B.rd()
    await A.send(msg(0x16, 0x22, b'')); await A.rd()
    await B.send(msg(0x16, 0x22, b'')); rb = await B.rd(); await A.rd()
    chk([x[4:11].hex() for x in get(rb, 0x16, 0x23)] == ['00000200010102'], '16/23 con la lista de jugadores (2)')
    # ronda 1: B queda congelado y su equipo no tiene a nadie mas -> gana el equipo 1
    await B.send(B_MUERE); ra = await A.rd(0.4)
    chk([x[:7].hex() for x in get(ra, 0x16, 0x35)] == ['00010000000001'] and h27(ra) == ['00020101000100000001'],
        'ronda 1: B congelado -> 16/35 (con la ronda) y 16/27 gana el equipo 1', f"{[x.hex() for x in get(ra, 0x16, 0x35)]} {h27(ra)}")
    await A.rd(0.5)
    # revivir: formato del 16/63 (lo manda el revivido)
    await B.send(msg(0x16, 0x62, X('00010000000000000000000000000000'))); ra = await A.rd(0.3)
    chk(get(ra, 0x16, 0x63)[:1] == [X('00010200000000000000000000000000')], '16/62 [revive][revivido] -> 16/63 00 [revivido][equipo][pos][revive]',
        [x.hex() for x in get(ra, 0x16, 0x63)])
    # ronda 2: se acaba el tiempo sin congelados -> empate; la siguiente baja decide (A muere -> gana el 2)
    ra = await A.rd(6.5)
    chk(not get(ra, 0x16, 0x27), 'ronda 2: tiempo sin congelados = empate, no termina')
    await A.send(A_MUERE); ra = await A.rd(0.4)
    chk(h27(ra) == ['00030201010100010001'], 'ronda 2: tras el empate, la baja de A da la ronda al equipo 2', str(h27(ra)))
    await A.rd(0.5)
    # rondas 3 a 6: el equipo 1 gana 4 mas -> 5-1, fin
    for n in range(3, 7):
        await B.send(B_MUERE); ra = await A.rd(0.4)
        await A.rd(0.5)
    chk(h27(A.log)[-1:] == ['00070105010500010005'], 'ronda 6: 5-1, fin de partida', str(h27(A.log)[-2:]))
    await A.send(msg(0x16, 0x32, bytes(16))); await B.send(msg(0x16, 0x32, bytes(16)))
    ra = await A.rd(10.8)
    chk(bool(get(ra, 0x16, 0x1b)), 'resultados 16/1b a los 10 s')
    hist = dict(sqlite3.connect(ll.cuentas_db.DB_PATH).execute(
        'select nombre, resultado from partida_jugadores order by rowid desc limit 2').fetchall())
    chk(sorted(hist.values()) == ['derrota', 'victoria'], 'base: un ganador y un perdedor', str(hist))
    fila = sqlite3.connect(ll.cuentas_db.DB_PATH).execute(
        "select kills, muertes from partida_jugadores where resultado='victoria' order by rowid desc limit 1").fetchone()
    chk(tuple(fila) == (5, 1), 'base: el ganador (A) tiene 5 kills y 1 muerte (la lectura nueva del 16/34)', str(fila))
    await B.rd(0.3)
    # ---- 3) Caceria con 2
    await A.send(con_modo(crearI, 0x80)[:2] + (0x16, 0x14) + (con_modo(crearI, 0x80)[4],)); await A.rd(); await B.rd()
    await A.send(msg(0x16, 0x18, b'')); ra = await A.rd(0.4)
    av = [x for x in get(ra, 0x13, 0x0f) if x[7] == 4]
    chk([x[0] for x in get(ra, 0x16, 0x19)] == [0xa3, 0xab] and len(av) == 1
        and av[0][14:14 + av[0][13]].decode('utf-16-le') == ll.AVISO_CACERIA.format(2) and not get(ra, 0x16, 0x17),
        'Caceria con 2: no empieza; 16/19 a3 + ab y el aviso real "hay 2"', f"{[x.hex()[:4] for x in get(ra, 0x16, 0x19)]}")
    for c in (A, B):
        c.w.close()
    srv.close(); await srv.wait_closed()

asyncio.run(main())
print('FALLOS', fallos)
sys.exit(1 if fallos else 0)
