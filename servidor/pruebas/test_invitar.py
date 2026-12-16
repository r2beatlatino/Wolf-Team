"""INVITAR a la sala (real DESTRUCCION 21/11 23:10 y GRABADOR 15:46:37).

15/22 vacio -> 15/23 con los conectados que no estan en una sala. 15/24 [n][nicks][mensaje][sala][modo][mapa] ->
15/25 [00][nick] por invitado al que invita, y 15/27 [00][nick del que invita][el resto igual] al invitado.
    python pruebas/test_invitar.py
"""
import asyncio
import os
import sys
import tempfile
import importlib.util

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'invitar.db')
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
lu = lambda t: bytes([len(t) * 2]) + t.encode('utf-16-le')
COLA = lu('!Ayudad Por favor!!') + bytes.fromhex('0100020000000700')   # mensaje + sala, modo, mapa (forma real)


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
    srv = await ll.principal_server(39803, g, ns, rmap, ros, tempfile.mkdtemp(), 'test_invitar', host='127.0.0.1')
    A = Cli(*await asyncio.open_connection('127.0.0.1', 39803)); await A.send(loginA); await A.rd()
    await A.send(crear); await A.rd()
    await A.send(msg(0x15, 0x22, b'')); ra = await A.rd()
    chk([x[1] for x in get(ra, 0x15, 0x23)] == [0], 'sin nadie mas: lista vacia, pero contesta')
    B = Cli(*await asyncio.open_connection('127.0.0.1', 39803)); await B.send(loginB); await B.rd()
    await B.send(poll); await B.rd(); await A.rd()
    await A.send(msg(0x15, 0x22, b'')); ra = await A.rd()
    f = get(ra, 0x15, 0x23)
    chk(bool(f) and f[0][1] == 1 and len(f[0]) % 16 == 0, 'lista con el que esta libre', f and f[0].hex())
    n = f[0][7]; nick = f[0][8:8 + n].decode('utf-16-le')
    chk(f[0][5:7] == bytes(2) and f[0][8 + n:15 + n] == bytes(7), 'rango, id, nick y 7 ceros (= real)', f[0].hex())
    await A.send(msg(0x15, 0x24, (bytes([2]) + lu('NoExiste') + lu(nick) + COLA).ljust(96, b'\x55')))
    ra = await A.rd(); rb = await B.rd()
    chk([x.rstrip(b'\0') for x in get(ra, 0x15, 0x25)] == [(b'\0' + lu(nick)).rstrip(b'\0')], 'al que invita: 15/25 solo con el que si esta')
    inv = get(rb, 0x15, 0x27)
    chk(len(inv) == 1 and inv[0][2 + inv[0][1]:][:len(COLA)] == COLA and len(inv[0]) % 16 == 0,
        'al invitado: 15/27 con el mensaje, la sala, el modo y el mapa', inv and inv[0].hex())
    await B.send(msg(0x16, 0x06, bytes([1, 0, 0, 1]) + bytes(12))); rb = await B.rd(); await A.rd()
    chk(get(rb, 0x16, 0x07)[:1] and get(rb, 0x16, 0x07)[0][7] < 0x10, 'el invitado acepta y entra como jugador')
    await A.send(msg(0x15, 0x22, b'')); ra = await A.rd()
    chk([x[1] for x in get(ra, 0x15, 0x23)] == [0], 'el que ya esta en la sala no sale en la lista')
    for basura in (b'', bytes([3]), bytes([1, 200, 1, 2]), bytes([1]) + lu(nick)):
        await A.send(msg(0x15, 0x24, basura.ljust(16, b'\xff') if basura else b''))
    await A.send(msg(0x15, 0x22, b'')); ra = await A.rd()
    chk(bool(get(ra, 0x15, 0x23)) and not get(await B.rd(), 0x15, 0x27), 'un pedido roto no invita a nadie ni rompe nada')
    chk(ll.tipo_de_entrada(bytes([1, 0, 6]) + '123'.encode('utf-16-le') + bytes([2])) == 2, 'observar una sala con clave')
    # INICIO RAPIDO (16/08): real 27/11 01:44:07 = 16/07 + 16/05 + 14/4d
    await B.send(msg(0x16, 0x0a, bytes(16))); await B.rd(); await A.rd()
    await B.send(msg(0x16, 0x08, b'')); rb = await B.rd(); ra = await A.rd()
    chk([(x[0], x[1]) for x in rb][:3] == [(0x16, 0x07), (0x16, 0x05), (0x14, 0x4d)], 'inicio rapido: entra, en el orden del real',
        [f'{x[0]:02x}/{x[1]:02x}' for x in rb])
    chk(bool(get(ra, 0x16, 0x07)), 'el que estaba ve llegar al del inicio rapido')
    await B.send(msg(0x16, 0x0a, bytes(16))); await A.send(msg(0x16, 0x0a, bytes(16))); await A.rd(); await B.rd()
    await B.send(msg(0x16, 0x08, b'')); rb = await B.rd()
    chk(bool(get(rb, 0x13, 0x0f)) and not get(rb, 0x16, 0x05), 'inicio rapido sin salas: avisa')
    s1 = {'members': {1: 'a'}, 'rc': {'pw': bytes([2, 49, 0]), 'rest': bytes(15) + b'\x10'}}
    s2 = {'members': {1: 'a', 2: 'b'}, 'rc': {'pw': b'\0', 'rest': bytes(15) + b'\x02'}}
    s3 = {'members': {1: 'a'}, 'rc': {'pw': b'\0', 'rest': bytes(15) + b'\x10'}, 'jugando': True}
    chk(ll.sala_para_entrar({'clave': s1, 'llena': s2}, 9) is None and ll.sala_para_entrar({'clave': s1, 'x': s3}, 9)[0] == 'x',
        'inicio rapido: ni salas con clave ni llenas')
    for c in (A, B):
        c.w.close()
    srv.close(); await srv.wait_closed()

asyncio.run(main())
print('FALLOS', fallos)
sys.exit(1 if fallos else 0)
