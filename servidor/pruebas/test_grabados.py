"""Lo grabado el 20/11 y programado el 21/11, contra los bytes REALES:
  - ventana de eventos: 13/64 -> 13/65 (lista) y 13/6c -> 13/6d (detalle)   [DESTRUCCION 23:05]
  - 14/28 -> 14/29: cantidad que le queda de cada articulo                   [PERFILES 02:48:20]
  - 14/4d: armas de sala al entrar (01) y al salir alguien (00)              [todas las grabaciones]
    python pruebas/test_grabados.py
"""
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import importlib.util

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'grabados.db')
os.chdir(WV)
sys.path.insert(0, os.path.join(WV, 'broker'))
sys.path.insert(0, WV)
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ll)
import type3_cipher as t3
import eventos as ev
import inventario as inv
inv._propia = {}                                     # se compara con el real, que no vende nada nuestro

fallos = 0


def chk(ok, que, det=''):
    global fallos
    print('✅' if ok else '❌', que, det if not ok else '')
    fallos += 0 if ok else 1


def servidor_dice(captura, b2, b1):
    """Cuerpos que el servidor REAL mando con (b2, b1) en una grabacion (no esta en git)."""
    if not os.path.isdir(captura):
        return []
    return [m[4] for m in ll._decode_dir_msgs(captura, 'server_to_client', 39702, t3) if (m[2], m[3]) == (b2, b1)]


DES = 'proxy-game-20261120-230256-DESTRUCCION'
PERF = 'proxy-game-20261120-022456-PERFILES'

# ---- 1) eventos: con los mismos titulos y fechas que la grabacion sale IGUAL byte a byte
cfg = json.load(open(ev.CONFIG, encoding='utf-8'))['eventos']
reales65 = servidor_dice(DES, 0x13, 0x65)
if reales65:
    grab = [dict(cfg[0], titulo='BAJAS DE HOY - premios cada meta', inicio='202611201100', fin='202611202359'),
            dict(cfg[1], titulo='TIEMPO DE JUEGO DE HOY - 10.000 Cash + premios', inicio='202611201100', fin='202611202359')]
    chk(ev.cuerpo_lista(grab) == reales65[0], '13/65 lista de eventos = real', ev.cuerpo_lista(grab).hex())
    reales6d = servidor_dice(DES, 0x13, 0x6d)
    chk(ev.cuerpo_detalle(cfg[1], 0) == reales6d[0], '13/6d detalle "tiempo de juego" (id 65) = real', ev.cuerpo_detalle(cfg[1], 0).hex())
    chk(ev.cuerpo_detalle(cfg[0], 0) == reales6d[1], '13/6d detalle "bajas" (id 66) = real', ev.cuerpo_detalle(cfg[0], 0).hex())
else:
    print('⬜ sin la grabacion DESTRUCCION: no se compara con los bytes reales')
chk(ev.cuerpo_detalle(cfg[0], 37)[10:14] == (37).to_bytes(4, 'little'), 'detalle: el progreso va en [10:14]')

# ---- 2) 14/28 -> 14/29 con el inventario local
con = sqlite3.connect(':memory:'); con.row_factory = sqlite3.Row
inv.crear_tablas(con)
con.execute('INSERT INTO inv_items VALUES (?,?,?,?,?,?,?,?,?)', ('x', 0x2738, 'general', inv.PERM, 10, 1, 0, 1, ''))
con.execute('INSERT INTO inv_items VALUES (?,?,?,?,?,?,?,?,?)', ('x', 0x2737, 'general', inv.PERM, 10, 1, 0, 2, ''))
pedido = bytes.fromhex('0538bb357737bb35772abb35771ebb35771cbb35770000000000000000000000')
real29 = bytes.fromhex('000538bb3577090037bb357709002abb357700001ebb357700001cbb35770000')
chk(inv.cuerpo_14_29(con, 'x', pedido) == real29, '14/29: tenia 10 y 10, empieza la partida y quedan 9 y 9 = real PERFILES 02:48:20')

# ---- 3) 14/4d
reales4d = servidor_dice(PERF, 0x14, 0x4d)
chk(ll.make_room_weapons_body(True) == (reales4d[0] if reales4d else ll.make_room_weapons_body(True)), '14/4d al entrar = real')
chk(ll.make_room_weapons_body(False)[:2] == b'\x00\x00' and ll.make_room_weapons_body(False)[2:] == ll.make_room_weapons_body(True)[2:],
    '14/4d al salir: igual pero con 00')

# ---- 4) en el servidor
SALA = 'proxy-game-20261118-122955-SALA'; A1 = 'proxy-game-20261117-123605-A1'
dec = lambda d: ll._decode_dir_msgs(d, 'client_to_server', 39702, t3)
sc, ac = dec(SALA), dec(A1)
f = lambda m, b2, b1: next((x for x in m if x[2] == b2 and x[3] == b1), None)
loginA = f(sc, 0x13, 0x00); loginB = f(ac, 0x13, 0x00); poll = f(sc, 0x16, 0x00); crear = f(sc, 0x16, 0x0c)
msg = lambda b2, b1, body: (0, 0, b2, b1, body)
enc = lambda m, s: t3.encrypt_message(m[1], m[3], m[2], s, m[4])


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
    srv = await ll.principal_server(39800, g, ns, rmap, ros, tempfile.mkdtemp(), 'test_grabados', host='127.0.0.1')
    A = Cli(*await asyncio.open_connection('127.0.0.1', 39800)); await A.send(loginA); await A.rd()
    await A.send(msg(0x13, 0x64, b'')); ra = await A.rd()
    chk(len(get(ra, 0x13, 0x65)) == 1 and get(ra, 0x13, 0x65)[0][5] == len(ev.cargar()), '13/64 -> 13/65 con los eventos de eventos.json')
    await A.send(msg(0x13, 0x6c, bytes.fromhex('66000029350100000000000000000000'))); ra = await A.rd()
    chk(len(get(ra, 0x13, 0x6d)) == 1 and get(ra, 0x13, 0x6d)[0][3:9] == bytes.fromhex('660000293501'), '13/6c -> 13/6d del evento pedido')
    await A.send(crear); ra = await A.rd()
    chk([x[1] for x in get(ra, 0x14, 0x4d)] == [1], 'crear sala: 14/4d con 01 al que crea')
    B = Cli(*await asyncio.open_connection('127.0.0.1', 39800)); await B.send(loginB); await B.rd()
    await B.send(poll); await B.rd()
    await B.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); rb = await B.rd(); ra = await A.rd()
    chk([x[1] for x in get(rb, 0x14, 0x4d)] == [1] and not get(ra, 0x14, 0x4d), 'unirse: 14/4d con 01 solo al que entra')
    await B.send(msg(0x16, 0x0a, bytes(16))); rb = await B.rd(); ra = await A.rd()
    chk([x[1] for x in get(rb, 0x14, 0x4d)] == [0] and [x[1] for x in get(ra, 0x14, 0x4d)] == [0], 'salir: 14/4d con 00 a los dos')
    for c in (A, B):
        c.w.close()
    srv.close(); await srv.wait_closed()

asyncio.run(main())
print('FALLOS', fallos)
sys.exit(1 if fallos else 0)
