"""OBSERVADOR, iniciar sin rival y 16/86 (grabacion con el grabador, 21/11 15:43-16:23).

Real: 16/06 [sala][00][00][02] = entrar como observador -> ficha 16/07 con numero 0x10, equipo 0, posicion ff
y la marca 0x10 en [16]. Si el master inicia sin rival: 16/19 a3 + 16/19 ab y no empieza. 16/86: sin respuesta.
    python pruebas/test_observador.py
"""
import asyncio
import os
import sys
import tempfile
import importlib.util

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'observador.db')
os.chdir(WV)
sys.path.insert(0, os.path.join(WV, 'broker'))
sys.path.insert(0, WV)
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ll)
import type3_cipher as t3

fallos = 0


def chk(ok, que, det=''):
    global fallos
    print('✅' if ok else '❌', que, det if not ok else '')
    fallos += 0 if ok else 1


SALA = 'proxy-game-20261118-122955-SALA'; A1 = 'proxy-game-20261117-123605-A1'
dec = lambda d: ll._decode_dir_msgs(d, 'client_to_server', 39702, t3)
sc, ac = dec(SALA), dec(A1)
f = lambda m, b2, b1: next((x for x in m if x[2] == b2 and x[3] == b1), None)
loginA = f(sc, 0x13, 0x00); loginB = f(ac, 0x13, 0x00); poll = f(sc, 0x16, 0x00); crear = f(sc, 0x16, 0x0c)
msg = lambda b2, b1, body: (0, 0, b2, b1, body)
enc = lambda m, s: t3.encrypt_message(m[1], m[3], m[2], s, m[4])
REAL07 = bytes.fromhex('00000000000000100000000000ff430810003d')   # ficha real del observador (15:49:15)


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


async def main():
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(39802, g, ns, rmap, ros, tempfile.mkdtemp(), 'test_observador', host='127.0.0.1')
    A = Cli(*await asyncio.open_connection('127.0.0.1', 39802)); await A.send(loginA); await A.rd()
    await A.send(crear); await A.rd()
    await A.send(msg(0x16, 0x18, b'')); ra = await A.rd()
    chk([x[0] for x in get(ra, 0x16, 0x19)] == [0xa3, 0xab] and not get(ra, 0x16, 0x17), 'iniciar solo: 16/19 a3 + ab y no empieza (real 16:09:21)')
    await A.send(msg(0x16, 0x86, b'')); ra = await A.rd(0.3)
    chk(not ra, '16/86: sin respuesta, como el real')
    B = Cli(*await asyncio.open_connection('127.0.0.1', 39802)); await B.send(loginB); await B.rd()
    await B.send(poll); await B.rd()
    await B.send(msg(0x16, 0x06, bytes([1, 0, 0, 2]) + bytes(12))); rb = await B.rd(); ra = await A.rd()
    f07 = get(rb, 0x16, 0x07)
    chk(bool(f07) and (f07[0][7], f07[0][12], f07[0][13], f07[0][16]) == (REAL07[7], REAL07[12], REAL07[13], REAL07[16]),
        'entrar como observador: ficha con numero 0x10, equipo 0, posicion ff y marca 0x10 (= real)', f07[0][:19].hex() if f07 else '')
    chk(bool(get(ra, 0x16, 0x07)), 'el master ve llegar al observador')
    await A.send(msg(0x16, 0x18, b'')); ra = await A.rd()
    chk([x[0] for x in get(ra, 0x16, 0x19)] == [0xa3, 0xab], 'con solo un observador tampoco empieza')
    await B.send(msg(0x16, 0x52, b'')); rb = await B.rd()
    chk(get(rb, 0x16, 0x53)[:1] and get(rb, 0x16, 0x53)[0][1] == 0x10, '16/52 -> 16/53 con el numero del observador (real 15:49:18)')
    # B sale y entra como jugador: ahora si empieza
    await B.send(msg(0x16, 0x0a, bytes(16))); await B.rd(); await A.rd()
    await B.send(poll); await B.rd()
    await B.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); rb = await B.rd(); await A.rd()
    chk(get(rb, 0x16, 0x07)[:1] and get(rb, 0x16, 0x07)[0][7] < 0x10, 'entrar normal: numero de jugador comun')
    await B.send(msg(0x16, 0x3c, bytes([1]) + bytes(15))); await B.rd(); await A.rd()   # Listo (sin Listo no entra)
    await A.send(msg(0x16, 0x18, b'')); ra = await A.rd()
    chk(0xa3 not in [x[0] for x in get(ra, 0x16, 0x19)] and bool(get(ra, 0x16, 0x17)), 'con un rival de verdad si empieza (16/17 y 16/19 con ceros)')
    # Un observador mira esa partida, el rival se va y la partida termina: los dos tienen que volver a la sala
    O = Cli(*await asyncio.open_connection('127.0.0.1', 39802)); await O.send(loginB); await O.rd()
    await O.send(poll); await O.rd()
    await O.send(msg(0x16, 0x06, bytes([1, 0, 0, 2]) + bytes(12))); await O.rd()
    await O.send(msg(0x16, 0x1c, b'')); await O.rd(); await O.send(msg(0x16, 0x22, b'')); await O.rd()
    await A.rd(); await B.send(msg(0x16, 0x0a, bytes(16))); await B.rd()
    ro = await O.rd()
    chk(bool(get(ro, 0x16, 0x27)), 'el observador ve el final de la partida (16/27)')
    chk(not get(ro, 0x16, 0x1b), 'los resultados no llegan antes de tiempo')
    ro = await O.rd(11)
    chk(len(get(ro, 0x16, 0x1b)) == 1, 'a los 10 s el observador recibe la vuelta a la sala (16/1b), sin pedirla',
        [f'{x[0]:02x}/{x[1]:02x}' for x in ro])
    r1b = get(ro, 0x16, 0x1b)[0]; niv = ll.db.cuenta('CuentaB02')['nivel'] if hasattr(ll, 'db') else None
    r33 = get(ro, 0x16, 0x33)[0]
    chk(r1b[2 + 18] == r33[2 + 17] != 61, 'y trae SU nivel, no el 61 de la grabacion (salia un ascenso falso)', (r1b[:24].hex(), r33[:22].hex(), niv))
    for c in (A, B, O):
        c.w.close()
    srv.close(); await srv.wait_closed()

asyncio.run(main())
print('FALLOS', fallos)
sys.exit(1 if fallos else 0)
