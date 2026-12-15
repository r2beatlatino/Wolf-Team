"""USAR ARTICULOS (14/1a -> 14/1b): Reset Win/Lose, Reset Kill/Death y Change Call Sign.

MEDIDO en la grabacion online ROPA2 (20/11, cuenta A):
  C 14/1a = uid u32 | codigo u16 | 4 x 00 | [L u8][nombre UTF-16]   (L = 0 si no lleva nombre)
  S 14/1b (bien) = 00 | gp u32 | saldo u32 | puntos u32 | campo17 u32 | dinero u32 | nivel u8 |
                   uid u32 | 00 00 | codigo u16 | 4 x 00 | [L][nombre UTF-16] | millaje u32 | relleno a 16
    0x271d Reset Win / Lose  (01:40:50): 48 B, sin nombre
    0x271b Change Call Sign  (01:41:32): 64 B, con "ApodoA01"
  S 14/1b (mal) = 20 + 15 x 00, y un aviso 13/0f "**":
    01:41:25 "Ese nombre ya lo usa otro jugador. Elige otro. No se gasto el item."
  Aviso al cambiar el nombre (01:41:32): "Tu nuevo nombre es X. Tu usuario para entrar no cambia.
    Proximo cambio en 15 dias."
  Tras usar el articulo el real NO manda 14/31: el juego lo quita solo de su lista.

El nombre nuevo es un APODO: la cuenta (usuario para entrar, clave de todas las tablas) no cambia.
SUPUESTO: Reset Kill/Death (0x271c) y el segundo Reset Win/Lose (0x272a) se comportan igual que 0x271d;
el aviso del cambio antes de 15 dias no esta grabado (se usa el mismo codigo 0x20 con otro texto).
"""
import struct
import time

from modulos_ctx import cuerpo16

try:
    import inventario
except Exception:                     # sin inventario no hay articulos que usar
    inventario = None

BASE = 2_000_000_000
CALL_SIGN = 0x271b
RESET_KD = 0x271c
RESET_WL = (0x271d, 0x272a)
ERROR = 0x20
DIAS_ENTRE_CAMBIOS = 15


def crear_tablas(con):
    cols = {r[1] for r in con.execute('PRAGMA table_info(cuentas)')}
    if 'apodo' not in cols:
        con.execute('ALTER TABLE cuentas ADD COLUMN apodo TEXT')
    if 'apodo_cambio' not in cols:
        con.execute('ALTER TABLE cuentas ADD COLUMN apodo_cambio REAL')


def visible(con, nombre):
    """Nombre que ven los demas: el apodo si lo cambio con Change Call Sign; si no, la cuenta."""
    if not nombre:
        return nombre
    r = con.execute('SELECT apodo FROM cuentas WHERE nombre=?', (nombre,)).fetchone()
    return (r[0] if r and r[0] else nombre)


def cuenta_de(con, mostrado):
    """Al reves: de un nombre que se ve (apodo o cuenta) a la cuenta."""
    r = con.execute('SELECT nombre FROM cuentas WHERE apodo=?', (mostrado,)).fetchone()
    return r[0] if r else mostrado


def _ocupado(con, nombre, nuevo):
    n = nuevo.lower()
    for (cta, apodo) in con.execute('SELECT nombre, apodo FROM cuentas WHERE nombre<>?', (nombre,)):
        if (cta or '').lower() == n or (apodo or '').lower() == n:
            return True
    return False


def _gastar(con, nombre, codigo):
    r = con.execute('SELECT es_cantidad, dias FROM inv_items WHERE nombre=? AND codigo=?', (nombre, codigo)).fetchone()
    if r and r[0] and r[1] > 1:
        con.execute('UPDATE inv_items SET dias=dias-1 WHERE nombre=? AND codigo=?', (nombre, codigo))
    else:
        con.execute('DELETE FROM inv_items WHERE nombre=? AND codigo=?', (nombre, codigo))


def cuerpo_ok(m, uid, codigo, nuevo='', queda=0):
    """queda = cuantos quedan despues de usarlo (real PERFILES: Steam Pack 49 -> 48; Reset = 0)."""
    u = nuevo.encode('utf-16-le')[:60]
    b = (b'\x00' + struct.pack('<IIII', m['gp'], m['saldo'], m['puntos'], m['campo17'])
         + struct.pack('<IB', m['dinero'], m['nivel'] & 0xff) + struct.pack('<IHH', uid, queda & 0xffff, codigo) + bytes(4)
         + bytes([len(u)]) + u + struct.pack('<I', m['millaje']))
    return cuerpo16(b)


def cuerpo_error():
    return cuerpo16(bytes([ERROR]))


def h_usar(ctx, body):                              # 14/1a
    if len(body) < 6:
        ctx.push(0x14, 0x1b, cuerpo_error()); return
    uid, codigo = struct.unpack_from('<IH', body, 0)
    L = body[10] if len(body) > 10 else 0
    nuevo = body[11:11 + L].decode('utf-16-le', 'ignore').strip('\x00 ') if L else ''

    def f(con, nombre):
        if not con.execute('SELECT 1 FROM inv_items WHERE nombre=? AND codigo=?', (nombre, codigo)).fetchone():
            return None, 'No tienes ese articulo.', 0
        aviso = None
        if codigo == CALL_SIGN:
            antes = con.execute('SELECT apodo_cambio FROM cuentas WHERE nombre=?', (nombre,)).fetchone()
            if not (2 <= len(nuevo) <= 16) or not all(ch.isalnum() or ch in '_-' for ch in nuevo):
                return None, 'Ese nombre no es valido. Elige otro. No se gasto el item.', 0
            if _ocupado(con, nombre, nuevo):
                return None, 'Ese nombre ya lo usa otro jugador. Elige otro. No se gasto el item.', 0
            if antes and antes[0] and time.time() - antes[0] < DIAS_ENTRE_CAMBIOS * 86400:
                falta = int((DIAS_ENTRE_CAMBIOS * 86400 - (time.time() - antes[0])) // 86400) + 1
                return None, f'Todavia no puedes cambiar el nombre. Faltan {falta} dias. No se gasto el item.', 0
            con.execute('UPDATE cuentas SET apodo=?, apodo_cambio=? WHERE nombre=?', (nuevo, time.time(), nombre))
            aviso = (f'Tu nuevo nombre es {nuevo}. Tu usuario para entrar no cambia. '
                     f'Proximo cambio en {DIAS_ENTRE_CAMBIOS} dias.')
        elif codigo in RESET_WL:
            con.execute('UPDATE cuentas SET victorias=0, derrotas=0, empates=0 WHERE nombre=?', (nombre,))
        elif codigo == RESET_KD:
            con.execute('UPDATE cuentas SET kills=0, muertes=0 WHERE nombre=?', (nombre,))
        else:
            # Articulos de PARTIDA (se usan solos al empezar la ronda): real PERFILES 02:47-03:00.
            # Por cantidad (Medical Kit, Steam Pack x50) se gasta uno y se informa cuantos quedan (49, 48...).
            # Por dias (Respawn Time Zero, Extend invulnerable time) no se gastan: el real informa 1. SUPUESTO
            # que ese 1 son sus dias.
            r = con.execute('SELECT es_cantidad, dias FROM inv_items WHERE nombre=? AND codigo=?', (nombre, codigo)).fetchone()
            if r and r[0]:
                _gastar(con, nombre, codigo)
                q = con.execute('SELECT dias FROM inv_items WHERE nombre=? AND codigo=?', (nombre, codigo)).fetchone()
                con.commit()
                return inventario.monedas(con, nombre), None, (q[0] if q else 0)
            con.commit()
            return inventario.monedas(con, nombre), None, (r[1] if r else 0)
        _gastar(con, nombre, codigo)
        con.commit()
        return inventario.monedas(con, nombre), aviso, 0

    with ctx.lock:
        m, aviso, queda = f(ctx.con, ctx.nombre)
    if m is None:
        ctx.push(0x14, 0x1b, cuerpo_error())
        _avisar(ctx, aviso)
        return
    ctx.push(0x14, 0x1b, cuerpo_ok(m, uid, codigo, nuevo if codigo == CALL_SIGN else '', queda))
    if aviso:
        _avisar(ctx, aviso)


def _avisar(ctx, texto):
    if texto and getattr(ctx, 'aviso', None):
        try:
            ctx.aviso(texto)
        except Exception:
            pass


OPS = {(0x14, 0x1a): h_usar}
