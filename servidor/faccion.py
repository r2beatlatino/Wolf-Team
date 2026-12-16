"""RANKING DE FACCION (3 facciones): elegir faccion, donar por CP y ver cual va ganando.

El servidor oficial NO contesta 13/84 (4 de 4 en las grabaciones): alli la ventana tampoco se abre. Los formatos se
leyeron del cliente; los precios y los CP por nivel son nuestros (faccion.json).
  13/84 (abrir)  -> 13/7b datos y 13/85 [0][u16 0][mi nivel]   (13/85 es lo que abre la ventana)
  13/7b [0][u16 0][mi faccion u8][mi puesto u32][nivel u16][u16 0][ingreso u32][moneda][cambio u32][moneda]
        [precio de 1 CP u32][moneda][n] + n x [CP u64][miembros u32][miembros u32]
  13/7e [faccion u8][precio u32][moneda] -> 13/7f [0][u16 0][faccion u8][mi puesto u32][nivel u16][0]
  13/80 [CP u32][total u32][moneda]      -> 13/81 [0][u16 0][mi nivel][0]
  [mi nivel] = [nivel u16][CP en que empieza u32][mis CP u32][CP del siguiente u32]
  nivel = faccion x 100 + grupo (1-5) x 10 + (1-3), como en la tabla del juego.
SUPUESTO: "mi puesto" y los dos campos de miembros (la ventana solo muestra numeros).
"""
import json
import os
import struct

import inventario
from modulos_ctx import cuerpo16

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'faccion.json')
FACCIONES = (1, 2, 3)
MAX_CP = 1_000_000                                    # por donacion
_MONEDA = {0: ('saldo', 'Cash'), 1: ('gp', 'Gold'), 2: ('millaje', 'WC')}


def crear_tablas(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS facciones (nombre TEXT PRIMARY KEY, faccion INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS facciones_cp (nombre TEXT NOT NULL, faccion INTEGER NOT NULL,
        cp INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (nombre, faccion));""")
    con.commit()


def config():
    with open(CONFIG, encoding='utf-8') as f:
        return json.load(f)


def faccion_de(con, nombre):
    r = con.execute('SELECT faccion FROM facciones WHERE nombre=?', (nombre,)).fetchone()
    return r[0] if r else 0


def _cp(con, nombre, f):
    r = con.execute('SELECT cp FROM facciones_cp WHERE nombre=? AND faccion=?', (nombre, f)).fetchone()
    return r[0] if r else 0


def _puesto(con, nombre, f):
    """Puesto por CP entre los miembros actuales de la faccion (0 = sin faccion)."""
    if not f:
        return 0
    return 1 + con.execute(
        'SELECT COUNT(*) FROM facciones m JOIN facciones_cp c ON c.nombre=m.nombre AND c.faccion=m.faccion '
        'WHERE m.faccion=? AND c.cp>?', (f, _cp(con, nombre, f))).fetchone()[0]


def nivel(f, cp, niveles):
    """(codigo del nivel, CP en que empieza, CP del siguiente)."""
    if not f:
        return 0, 0, 0
    niveles = niveles[:15]
    i = max(k for k, v in enumerate(niveles) if cp >= v)
    return f * 100 + (i // 3 + 1) * 10 + i % 3 + 1, niveles[i], niveles[min(i + 1, len(niveles) - 1)]


def _mi_nivel(con, nombre, cfg):
    f = faccion_de(con, nombre)
    cp = _cp(con, nombre, f)
    cod, desde, hasta = nivel(f, cp, cfg['niveles'])
    return struct.pack('<HIII', cod, desde, cp, hasta)


def cuerpo_datos(con, nombre, cfg):                   # 13/7b
    f = faccion_de(con, nombre)
    out = struct.pack('<BHBIHH', 0, 0, f, _puesto(con, nombre, f), nivel(f, _cp(con, nombre, f), cfg['niveles'])[0], 0)
    for k in ('ingreso', 'cambio', 'cp'):
        out += struct.pack('<IB', cfg[k]['precio'], cfg[k]['moneda'])
    out += bytes([len(FACCIONES)])
    for i in FACCIONES:
        cp = con.execute('SELECT COALESCE(SUM(cp),0) FROM facciones_cp WHERE faccion=?', (i,)).fetchone()[0]
        n = con.execute('SELECT COUNT(*) FROM facciones WHERE faccion=?', (i,)).fetchone()[0]
        out += struct.pack('<QII', cp, n, n)
    return cuerpo16(out)


def cuerpo_abrir(con, nombre, cfg):                   # 13/85
    return cuerpo16(bytes(3) + _mi_nivel(con, nombre, cfg))


def _cobrar(con, nombre, precio, moneda):
    """None si se cobro; si no, el texto del aviso."""
    clave, visible = _MONEDA[moneda]
    return None if inventario.cobrar(con, nombre, clave, precio) else f'No tienes {visible} suficiente: hacen falta {precio}.'


def elegir(con, nombre, f, cfg):
    """Entra o cambia de faccion, cobrando el precio de la configuracion (no el que diga el juego)."""
    actual = faccion_de(con, nombre)
    if f not in FACCIONES or f == actual:
        return 'Ya estás en esa facción.' if f == actual else 'Esa facción no existe.'
    p = cfg['cambio' if actual else 'ingreso']
    error = _cobrar(con, nombre, p['precio'], p['moneda'])
    if not error:
        con.execute('INSERT OR REPLACE INTO facciones VALUES (?,?)', (nombre, f))
        con.execute('INSERT OR IGNORE INTO facciones_cp VALUES (?,?,0)', (nombre, f))
        con.commit()
    return error


def donar(con, nombre, cantidad, cfg):
    f = faccion_de(con, nombre)
    if not f:
        return 'Primero elige una facción.'
    if not 0 < cantidad <= MAX_CP:
        return f'La cantidad debe estar entre 1 y {MAX_CP}.'
    error = _cobrar(con, nombre, cantidad * cfg['cp']['precio'], cfg['cp']['moneda'])
    if not error:
        con.execute('UPDATE facciones_cp SET cp=cp+? WHERE nombre=? AND faccion=?', (cantidad, nombre, f))
        con.commit()
    return error


# ----------------------------------------------------------------- handlers

def h_abrir(ctx, body):                               # 13/84
    with ctx.lock:
        cfg = config()
        a, b = cuerpo_datos(ctx.con, ctx.nombre, cfg), cuerpo_abrir(ctx.con, ctx.nombre, cfg)
    ctx.push(0x13, 0x7b, a)
    ctx.push(0x13, 0x85, b)


def _responder(ctx, accion, elegida=False):
    with ctx.lock:
        cfg = config()
        error = accion(ctx.con, ctx.nombre, cfg)
        datos, mio = cuerpo_datos(ctx.con, ctx.nombre, cfg), _mi_nivel(ctx.con, ctx.nombre, cfg)
        f = faccion_de(ctx.con, ctx.nombre)
        puesto = _puesto(ctx.con, ctx.nombre, f)
        saldo = inventario.cuerpo_14_1d(ctx.con, ctx.nombre)
    if error:
        if ctx.aviso:
            ctx.aviso(error)
        return
    ctx.push(0x14, 0x1d, saldo)
    ctx.push(0x13, 0x7b, datos)                       # pone a cero "mi nivel": por eso va antes que 13/81
    if elegida:
        ctx.push(0x13, 0x7f, cuerpo16(struct.pack('<BHBI', 0, 0, f, puesto) + mio[:2] + b'\0'))
    ctx.push(0x13, 0x81, cuerpo16(bytes(3) + mio + b'\0'))


def h_elegir(ctx, body):                              # 13/7e
    f = body[0] if body else 0
    _responder(ctx, lambda con, nombre, cfg: elegir(con, nombre, f, cfg), elegida=True)


def h_donar(ctx, body):                               # 13/80
    n = struct.unpack_from('<I', body)[0] if len(body) >= 4 else 0
    _responder(ctx, lambda con, nombre, cfg: donar(con, nombre, n, cfg))


OPS = {(0x13, 0x84): h_abrir, (0x13, 0x7e): h_elegir, (0x13, 0x80): h_donar}
