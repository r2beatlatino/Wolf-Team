"""Ruleta navidena (pantalla "Item Forge" del cliente): 3 rondas, cobrar o arriesgar.

Nadie la jugo en las grabaciones (solo se abrio una vez, vacia), asi que el formato se LEYO DEL CLIENTE.
El primer byte de cada respuesta es el resultado (0 = bien; 0x61 lista no recibida, 0x62 sin dinero).

  14/50            -> 14/51 [0][1 hay][n mesas] por mesa: [id u32][1 activa][moneda u8: 0 CASH, 1 ORO, 2 WC]
                      [precio u32][limite u8][etiqueta u8 = moneda+1][n rondas] por ronda:
                      [ronda u8][n premios] + n x [codigo u16][dias u16]
  14/52 [id u32][1 girar / 0 cobrar]
                   -> 14/53 [0][1 giro / 0 cobro][0 gana / 2 falla][codigo u16][dias u16][0 dias / 1 unidades]
  14/60 [id u32]   -> 14/61 [0][n] + ganadores [Lu nick][codigo u16][dias u16][tipo u8][La fecha]
  14/54 al salir   -> 14/55 ceros

El juego cobra solo en la primera ronda y al ganar la ultima pide el cobro el mismo. El premio va a la caja
de regalos. Si se sale o se cae la conexion con un premio sin cobrar, se entrega igual.
"""
import json
import os
import random
import struct
import time

import inventario
import regalos
from modulos_ctx import cuerpo16

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ruleta.json')
MONEDAS = {'saldo': 0, 'gp': 1, 'millaje': 2}        # CASH, ORO, WC (leido del cliente: de que saldo resta)
ERR_LISTA, ERR_DINERO = 0x61, 0x62
REMITENTE = 'Ruleta'
GANADORES = 10


def crear_tablas(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS ruleta_pendiente (
        nombre TEXT PRIMARY KEY, mesa INTEGER NOT NULL, ronda INTEGER NOT NULL,
        codigo INTEGER NOT NULL, cantidad INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS ruleta_ganadores (
        id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, mesa INTEGER NOT NULL,
        codigo INTEGER NOT NULL, cantidad INTEGER NOT NULL, cuando REAL NOT NULL);
    """)
    con.commit()


def cargar():
    try:
        with open(CONFIG, encoding='utf-8') as f:
            c = json.load(f)
        return c if c.get('mesas') and c.get('rondas') else None
    except (OSError, ValueError):
        return None


def _tipo(codigo):
    return 1 if inventario.es_cantidad(codigo) else 0


def cuerpo_mesas(conf):                               # 14/51
    if not conf:
        return bytes(16)
    out = bytearray([0, 1, len(conf['mesas'])])
    for m in conf['mesas']:
        mon = MONEDAS[m['moneda']]
        out += struct.pack('<IBBIBBB', m['id'], 1, mon, m['precio'], 0, mon + 1, len(conf['rondas']))
        for i, r in enumerate(conf['rondas']):
            out += bytes([i, len(r['premios'])])
            for p in r['premios']:
                out += struct.pack('<HH', p['codigo'], p['cantidad'])
    return cuerpo16(bytes(out))


def cuerpo_jugada(giro, falla, codigo, cantidad):     # 14/53
    return cuerpo16(struct.pack('<BBBHHB', 0, 1 if giro else 0, 2 if falla else 0, codigo, cantidad, _tipo(codigo)))


def cuerpo_ganadores(con, mesa):                      # 14/61
    filas = con.execute('SELECT g.*, c.apodo FROM ruleta_ganadores g LEFT JOIN cuentas c ON c.nombre=g.nombre '
                        'WHERE mesa=? ORDER BY id DESC LIMIT ?', (mesa, GANADORES)).fetchall()
    out = bytearray([0, len(filas)])
    for f in filas:
        nick = (f['apodo'] or f['nombre'])[:20].encode('utf-16-le')
        fecha = time.strftime('%Y-%m-%d %H:%M', time.localtime(f['cuando'])).encode()
        out += bytes([len(nick)]) + nick + struct.pack('<HHB', f['codigo'], f['cantidad'], _tipo(f['codigo']))
        out += bytes([len(fecha)]) + fecha
    return cuerpo16(bytes(out))


def _pendiente(con, nombre):
    return con.execute('SELECT * FROM ruleta_pendiente WHERE nombre=?', (nombre,)).fetchone()


def _entregar(con, nombre):
    """Manda a la caja de regalos el premio ganado y sin cobrar. Devuelve la fila, o None si no hay."""
    p = _pendiente(con, nombre)
    if p is None:
        return None
    con.execute('DELETE FROM ruleta_pendiente WHERE nombre=?', (nombre,))
    con.execute('INSERT INTO ruleta_ganadores (nombre, mesa, codigo, cantidad, cuando) VALUES (?,?,?,?,?)',
                (nombre, p['mesa'], p['codigo'], p['cantidad'], time.time()))
    regalos.crear_regalo(con, nombre, p['codigo'], REMITENTE, p['cantidad'])      # hace commit de todo
    return p


def _girar(con, nombre, conf, mesa):
    p = _pendiente(con, nombre)
    if p is not None and p['mesa'] != mesa['id']:     # quedo de otra mesa: se le entrega y empieza de nuevo
        _entregar(con, nombre)
        p = None
    ronda = p['ronda'] + 1 if p is not None else 0
    if ronda >= len(conf['rondas']):                  # ya gano la ultima: solo queda cobrar
        _entregar(con, nombre)
        return cuerpo_jugada(False, False, p['codigo'], p['cantidad'])
    if ronda == 0 and not inventario.cobrar(con, nombre, mesa['moneda'], mesa['precio']):
        return cuerpo16(bytes([ERR_DINERO]))
    r = conf['rondas'][ronda]
    if random.random() < r.get('fallo', 0):
        c = conf['consuelo']
        con.execute('DELETE FROM ruleta_pendiente WHERE nombre=?', (nombre,))
        regalos.crear_regalo(con, nombre, c['codigo'], REMITENTE, c['cantidad'])
        return cuerpo_jugada(True, True, c['codigo'], c['cantidad'])
    g = random.choices(r['premios'], weights=[max(1, x.get('peso', 1)) for x in r['premios']])[0]
    con.execute('INSERT OR REPLACE INTO ruleta_pendiente (nombre, mesa, ronda, codigo, cantidad) VALUES (?,?,?,?,?)',
                (nombre, mesa['id'], ronda, g['codigo'], g['cantidad']))
    con.commit()
    return cuerpo_jugada(True, False, g['codigo'], g['cantidad'])


# ----------------------------------------------------------------- handlers

def _u32(body):
    return struct.unpack_from('<I', body)[0] if len(body) >= 4 else 0


def h_mesas(ctx, body):                               # 14/50
    ctx.push(0x14, 0x51, cuerpo_mesas(cargar()))


def h_jugar(ctx, body):                               # 14/52
    conf = cargar()
    mesa = next((m for m in (conf or {}).get('mesas', []) if m['id'] == _u32(body)), None)
    with ctx.lock:
        if len(body) > 4 and body[4]:
            res = _girar(ctx.con, ctx.nombre, conf, mesa) if mesa else cuerpo16(bytes([ERR_LISTA]))
        else:
            p = _entregar(ctx.con, ctx.nombre)
            res = cuerpo_jugada(False, False, p['codigo'], p['cantidad']) if p else cuerpo16(bytes([ERR_LISTA]))
    ctx.push(0x14, 0x53, res)


def h_ganadores(ctx, body):                           # 14/60
    with ctx.lock:
        b = cuerpo_ganadores(ctx.con, _u32(body))
    ctx.push(0x14, 0x61, b)


def h_salir(ctx, body):                               # 14/54
    with ctx.lock:
        _entregar(ctx.con, ctx.nombre)
        saldo = inventario.cuerpo_14_1d(ctx.con, ctx.nombre)
    ctx.push(0x14, 0x55, bytes(16))
    ctx.push(0x14, 0x1d, saldo)                       # el saldo de verdad, por si la pantalla se quedo atras


OPS = {(0x14, 0x50): h_mesas, (0x14, 0x52): h_jugar, (0x14, 0x54): h_salir, (0x14, 0x60): h_ganadores}


def al_login(ctx):
    with ctx.lock:
        _entregar(ctx.con, ctx.nombre)
