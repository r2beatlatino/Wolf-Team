"""REGLAS PROPIAS DE SALA ([SE], [R10-30], [R20+]) y PERSONAJES PERMANENTES (nuestros, no del servidor real).

  - reglas_sala.reglas / motivo_rechazo: lectura de las etiquetas y el aviso.
  - En el servidor: B (nivel bajo) entra a una sala "[R50+]" -> lo saca como la expulsion real (16/0b) + aviso 13/0f.
    A una sala normal entra sin problema.
  - inventario: con personajes_permanentes.json un personaje comprado por 30 dias queda PERMANENTE.
    python pruebas/test_reglas_permanentes.py
"""
import asyncio
import json
import os
import sqlite3
import sys
import tempfile
import importlib.util

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'reglas.db')
os.environ['WV_NIVELES'] = '1'
os.chdir(WV)
sys.path.insert(0, os.path.join(WV, 'broker'))
sys.path.insert(0, WV)
import reglas_sala as rs

fallos = 0


def chk(ok, que, det=''):
    global fallos
    print('✅' if ok else '❌', que, det if not ok else '')
    fallos += 0 if ok else 1


# ---- 1) etiquetas
chk(rs.reglas('Pro [SE][R40+]') == {'sin_especiales': True, 'nivel': (40, 99)}, 'etiquetas [SE][R40+]')
chk(rs.reglas('novatos [r0-10]') == {'sin_especiales': False, 'nivel': (0, 10)}, 'etiqueta en minusculas [r0-10]')
chk(rs.reglas('Ven y unete!') == {'sin_especiales': False, 'nivel': None}, 'sala normal: sin reglas')
R = ['Recluta'] + [f'R{i}' for i in range(1, 67)]
chk(rs.motivo_rechazo('x [R10-30]', 20, set(), rangos=R) is None, 'nivel 20 en [R10-30]: puede entrar')
m = rs.motivo_rechazo('x [R10-30]', 5, set(), rangos=R)
chk(m is not None and 'R10' in m and 'R30' in m and 'R5' in m, 'nivel 5 en [R10-30]: aviso con los rangos', m)
chk(rs.motivo_rechazo('x [SE]', 0, {40001}, lista_especiales={40001}) is not None, '[SE] con un especial puesto: aviso')
chk(rs.motivo_rechazo('x [SE]', 0, {40002}, lista_especiales={40001}) is None, '[SE] con un personaje normal: entra')

# ---- 2) en el servidor
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ll)
import type3_cipher as t3

SALA = 'proxy-game-20261118-122955-SALA'; A1 = 'proxy-game-20261117-123605-A1'
dec = lambda d: ll._decode_dir_msgs(d, 'client_to_server', 39702, t3)
sc, ac = dec(SALA), dec(A1)
f = lambda m, b2, b1: next((x for x in m if x[2] == b2 and x[3] == b1), None)
loginA = f(sc, 0x13, 0x00); loginB = f(ac, 0x13, 0x00); poll = f(sc, 0x16, 0x00); crear = f(sc, 0x16, 0x0c)
msg = lambda b2, b1, body: (0, 0, b2, b1, body)
enc = lambda m, s: t3.encrypt_message(m[1], m[3], m[2], s, m[4])


def con_titulo(m, titulo):
    b = m[4]; t = titulo.encode('utf-16-le')
    return (m[0], m[1], m[2], m[3], bytes([len(t)]) + t + b[1 + b[0]:])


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


get = lambda rs_, b2, b1: [x[2] for x in rs_ if (x[0], x[1]) == (b2, b1)]


async def servidor(titulo, puerto):
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(puerto, g, ns, rmap, ros, tempfile.mkdtemp(), 'test_reglas', host='127.0.0.1')
    A = Cli(*await asyncio.open_connection('127.0.0.1', puerto)); await A.send(loginA); await A.rd()
    await A.send(con_titulo(crear, titulo)); await A.rd()
    B = Cli(*await asyncio.open_connection('127.0.0.1', puerto)); await B.send(loginB); await B.rd()
    await B.send(poll); await B.rd()
    await B.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); rb = await B.rd(); ra = await A.rd()
    for c in (A, B):
        c.w.close()
    srv.close(); await srv.wait_closed()
    return ra, rb


async def main():
    ra, rb = await servidor('Pros [R50+]', 39797)
    avisos = [x for x in get(rb, 0x13, 0x0f) if x[7] == 4]
    chk(bool(get(rb, 0x16, 0x0b)) and len(avisos) == 1 and 'solo para' in avisos[0][14:14 + avisos[0][13]].decode('utf-16-le'),
        'B (nivel bajo) entra a "[R50+]": lo saca (16/0b) con el aviso del rango')
    chk(bool(get(ra, 0x16, 0x0b)), 'el master ve que B sale de la sala')
    ra, rb = await servidor('Ven y unete!', 39798)
    chk(bool(get(rb, 0x16, 0x05)) and not get(rb, 0x16, 0x0b), 'sala normal: B entra y se queda')

asyncio.run(main())

# ---- 3) personajes permanentes
import inventario as inv
cfg = os.path.join(WV, 'personajes_permanentes.json')
original = open(cfg, encoding='utf-8').read()
con = sqlite3.connect(':memory:'); con.row_factory = sqlite3.Row
inv.crear_tablas(con) if hasattr(inv, 'crear_tablas') else con.executescript(inv.ESQUEMA)
codigo = inv.CODIGO_PERSONAJE + 7
try:
    datos = json.loads(original); datos['codigos'] = [codigo]
    open(cfg, 'w', encoding='utf-8').write(json.dumps(datos))
    it = inv._agregar_uno(con, 'prueba', codigo, 30)
    chk(it['caducidad'] == inv.PERM and it['dias'] == 0xffff, 'personaje en la lista: comprado por 30 dias -> PERMANENTE', str(it))
    it2 = inv._agregar_uno(con, 'prueba', codigo + 1, 30)
    chk(it2['caducidad'] != inv.PERM and it2['dias'] == 30, 'otro personaje: sigue con sus 30 dias', str(it2))
finally:
    open(cfg, 'w', encoding='utf-8').write(original)

print('FALLOS', fallos)
sys.exit(1 if fallos else 0)
