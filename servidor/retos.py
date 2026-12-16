"""RETOS (INFORMACION PERSONAL -> RETOS -> DESAFIAR): se paga Gold y al llegar a la meta se cobra WC.

Formatos: 13/4d, 13/52, 13/53 y la cola de 16/33 estan en las grabaciones; 14/5f, 16/99 y 13/59 se leyeron del cliente.
  13/4c (al entrar) -> 13/4d [0][u16 0][e][e x emblema][u16 n] + n x [id u16][veces completado u16][1 activo] + si activo [progreso u32]
                       (el cliente AÑADE los activos a su lista: no se puede repetir en la misma conexion)
  13/52 [n][n x id u16] (solo los nuevos; n = 0 cancela todos)
                    -> 13/53 [0][u16 0][Gold que queda u32][n][n x (id u16, progreso u16)]
  13/4e [lugar u8][id u16] elegir el EMBLEMA de un reto cumplido (id 0 = quitarlo)
                    -> 13/4f [0][u16 0][e][e x (lugar u8, id u16)]
  13/58 [id u16]    -> 13/59 [0][u16 0][id u16] (quitar uno)
  16/99 [0][u16 0][n][n x (id u16, progreso u32)]   progreso en vivo; la misma cola va en 16/33 desde el byte 45
  14/5f [0][u16 0][WC que queda u32][id u16][veces completado u16]   reto cumplido (el juego muestra el premio)

Cuentan: headshot, bomba plantada y caja abierta. Los demas (snake attack, Wolf King, arrojar y regalar) no se
saben contar todavia: no se dejan comprar para no cobrar por nada.
"""
import json
import os
import struct

import inventario
from modulos_ctx import cuerpo16

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'retos.json')
MAXIMO = 3                                            # texto 12101 del juego
PRECIOS = (5000, 10000, 20000)
TXT_MAXIMO, TXT_SIN_GOLD = 12101, 12104


def _grupo(primero, tipo, metas, premios):
    return {primero + i: {'tipo': tipo, 'precio': PRECIOS[i], 'meta': metas[i], 'wc': premios[i]} for i in range(3)}


# Tabla leida del cliente. tipo None = todavia no se sabe contar.
RETOS = {
    **_grupo(1001, 'headshot', (100, 300, 500), (50, 200, 400)),
    **_grupo(1004, None, (100, 300, 500), (50, 200, 400)),       # Asesino: snake attack
    **_grupo(2001, 'bomba', (50, 150, 250), (50, 200, 400)),
    **_grupo(2004, None, (50, 150, 250), (100, 400, 800)),       # Wolfking
    **_grupo(3001, None, (50, 150, 200), (50, 200, 400)),        # Arrojar item
    **_grupo(3004, None, (10, 30, 50), (100, 400, 800)),         # Santa Claus: regalar un item Cash
    **_grupo(3007, 'caja', (10, 30, 50), (50, 200, 400)),
}


def crear_tablas(con):
    con.execute("""CREATE TABLE IF NOT EXISTS retos (
        nombre TEXT NOT NULL, id INTEGER NOT NULL, activo INTEGER NOT NULL DEFAULT 0,
        progreso INTEGER NOT NULL DEFAULT 0, veces INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (nombre, id))""")
    con.execute("""CREATE TABLE IF NOT EXISTS retos_emblemas (
        nombre TEXT NOT NULL, lugar INTEGER NOT NULL, id INTEGER NOT NULL, PRIMARY KEY (nombre, lugar))""")
    con.commit()


def minimo():
    try:
        with open(CONFIG, encoding='utf-8') as f:
            return max(1, int(json.load(f).get('minimo_por_equipo', 3)))
    except (OSError, ValueError, TypeError):
        return 3


def _activos(con, nombre):
    return con.execute('SELECT * FROM retos WHERE nombre=? AND activo=1 ORDER BY id', (nombre,)).fetchall()


def _emblemas(con, nombre):
    filas = con.execute('SELECT lugar, id FROM retos_emblemas WHERE nombre=? ORDER BY lugar', (nombre,)).fetchall()
    return bytes([len(filas)]) + b''.join(struct.pack('<BH', f[0], f[1]) for f in filas)


def cuerpo_lista(con, nombre):                        # 13/4d
    filas = con.execute('SELECT * FROM retos WHERE nombre=? AND (activo=1 OR veces>0) ORDER BY id', (nombre,)).fetchall()
    out = bytearray(bytes(3) + _emblemas(con, nombre) + struct.pack('<H', len(filas)))
    for f in filas:
        out += struct.pack('<HHB', f['id'], f['veces'], f['activo'])
        if f['activo']:
            out += struct.pack('<I', f['progreso'])
    return cuerpo16(bytes(out))


def cuerpo_aceptados(gold, filas):                    # 13/53
    return cuerpo16(struct.pack('<BHIB', 0, 0, gold, len(filas))
                    + b''.join(struct.pack('<HH', i, p) for i, p in filas))


def _progreso(filas):
    return bytes([len(filas)]) + b''.join(struct.pack('<HI', f['id'], f['progreso']) for f in filas)


NOMBRES = {'headshot': 'Headshot', 'bomba': 'Plantar bomba', 'caja': 'Abrir cajas'}


def resumen(con, nombre, tipo=None):
    """'Retos: Headshot 12/100 | Abrir cajas 3/10' ('' si no hay). El juego solo lo muestra en su ventana de RETOS."""
    filas = [(RETOS[f['id']], f['progreso']) for f in _activos(con, nombre) if f['id'] in RETOS]
    t = [f"{NOMBRES[r['tipo']]} {p}/{r['meta']}" for r, p in filas if r['tipo'] in NOMBRES and tipo in (None, r['tipo'])]
    return 'Retos: ' + ' | '.join(t) if t else ''


def en_resultado(con, nombre, body):
    """16/33 con el progreso de los retos activos al final (byte 45), como el real."""
    filas = _activos(con, nombre)
    return cuerpo16(bytes(body[:45]) + _progreso(filas)) if filas else body


def _error(texto):
    return cuerpo16(b'\xfa' + struct.pack('<H', texto))


def desafiar(con, nombre, ids):
    """Cobra y activa los retos pedidos. Devuelve (cuerpo de 13/53, aviso o None)."""
    gold = inventario.monedas(con, nombre)['gp']
    if not ids:
        con.execute('UPDATE retos SET activo=0, progreso=0 WHERE nombre=?', (nombre,))
        con.commit()
        return cuerpo_aceptados(gold, []), None
    ya = {f['id'] for f in _activos(con, nombre)}
    nuevos = [i for i in dict.fromkeys(ids) if i in RETOS and i not in ya]
    if any(RETOS[i]['tipo'] is None for i in nuevos):
        return cuerpo_aceptados(gold, []), 'Ese reto todavía no está disponible. No se te cobró nada.'
    if len(ya) + len(nuevos) > MAXIMO:
        return _error(TXT_MAXIMO), None
    if not inventario.cobrar(con, nombre, 'gp', sum(RETOS[i]['precio'] for i in nuevos)):
        return _error(TXT_SIN_GOLD), None
    for i in nuevos:
        con.execute('INSERT INTO retos (nombre, id, activo) VALUES (?,?,1) '
                    'ON CONFLICT(nombre, id) DO UPDATE SET activo=1, progreso=0', (nombre, i))
    con.commit()
    return cuerpo_aceptados(inventario.monedas(con, nombre)['gp'], [(i, 0) for i in nuevos]), resumen(con, nombre) or None


def sumar(con, nombre, tipo, n=1):
    """Suma n a los retos activos de ese tipo. Devuelve los mensajes (b2, b1, cuerpo) para esa cuenta."""
    filas = [f for f in _activos(con, nombre) if RETOS.get(f['id'], {}).get('tipo') == tipo]
    if not filas:
        return []
    listos = []
    for f in filas:
        r = RETOS[f['id']]
        p = min(f['progreso'] + n, r['meta'])
        if p < r['meta']:
            con.execute('UPDATE retos SET progreso=? WHERE nombre=? AND id=?', (p, nombre, f['id']))
            continue
        con.execute('UPDATE retos SET activo=0, progreso=0, veces=veces+1 WHERE nombre=? AND id=?', (nombre, f['id']))
        inventario.monedas(con, nombre)               # asegura que exista su fila de monedas
        con.execute('UPDATE inv_monedas SET millaje=millaje+? WHERE nombre=?', (r['wc'], nombre))
        listos.append(cuerpo16(struct.pack('<BHIHH', 0, 0, inventario.monedas(con, nombre)['millaje'],
                                           f['id'], f['veces'] + 1)))
    con.commit()
    quedan = _activos(con, nombre)
    return ([(0x16, 0x99, cuerpo16(bytes(3) + _progreso(quedan)))] if quedan else []) + [(0x14, 0x5f, b) for b in listos]


# ----------------------------------------------------------------- handlers

def h_lista(ctx, body):                               # 13/4c
    with ctx.lock:
        b = cuerpo_lista(ctx.con, ctx.nombre)
    ctx.push(0x13, 0x4d, b)


def h_desafiar(ctx, body):                            # 13/52
    n = min(body[0], (len(body) - 1) // 2) if body else 0
    with ctx.lock:
        b, aviso = desafiar(ctx.con, ctx.nombre, struct.unpack_from(f'<{n}H', body, 1) if n else ())
    ctx.push(0x13, 0x53, b)
    if aviso and ctx.aviso:
        ctx.aviso(aviso)


def h_emblema(ctx, body):                             # 13/4e
    lugar, i = struct.unpack_from('<BH', body) if len(body) >= 3 else (0, 0)
    with ctx.lock:
        con = ctx.con
        if not i:
            con.execute('DELETE FROM retos_emblemas WHERE nombre=? AND lugar=?', (ctx.nombre, lugar))
        elif lugar < 3 and con.execute('SELECT 1 FROM retos WHERE nombre=? AND id=? AND veces>0', (ctx.nombre, i)).fetchone():
            con.execute('INSERT OR REPLACE INTO retos_emblemas VALUES (?,?,?)', (ctx.nombre, lugar, i))
        con.commit()
        b = _emblemas(con, ctx.nombre)
    ctx.push(0x13, 0x4f, cuerpo16(bytes(3) + b))


def h_quitar(ctx, body):                              # 13/58
    i = struct.unpack_from('<H', body)[0] if len(body) >= 2 else 0
    with ctx.lock:
        ctx.con.execute('UPDATE retos SET activo=0, progreso=0 WHERE nombre=? AND id=?', (ctx.nombre, i))
        ctx.con.commit()
    ctx.push(0x13, 0x59, cuerpo16(struct.pack('<BHH', 0, 0, i)))


OPS = {(0x13, 0x4c): h_lista, (0x13, 0x52): h_desafiar, (0x13, 0x58): h_quitar,
       (0x13, 0x4e): h_emblema}
