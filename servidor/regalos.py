"""Modulo REGALOS / BUZON (dominio 1a/xx) para el servidor principal local (puerto 39702).

Protocolo documentado en protocolo/regalos.md (captura proxy-game-20261118-204250-GUION).
Interfaz de modulos_ctx.py: OPS, al_login(ctx), crear_tablas(con).

Estado real en SQLite (tabla `regalos`, base comun ctx.con):
  1a/0e -> 1a/0f  contador de regalos pendientes          (VERIFICADO)
  1a/0c -> 1a/0d  16 ceros                                 (VERIFICADO, estatico)
  1a/02 -> 1a/03  lista paginada de 12                     (VERIFICADO el formato)
  1a/04 -> 1a/05  detalle de un regalo                     (VERIFICADO, 1 caso)
  1a/06 -> 1a/07  aceptar uno                              (VERIFICADO, 1 caso)
  1a/20           aceptar varios: [14/05] + inventario (14/31,14/8b,14/37,14/35) + aviso "**".
                  El servidor real NO tiene 1a/21: la lista nueva la pide el cliente con el 1a/02
                  que manda pegado al 1a/20 (se contesta con el manejador de 1a/02).
  13/84           sin respuesta (igual que el servidor real)

El articulo entra al inventario con la API del modulo inventario:
  inventario.agregar(con, nombre, codigo, dias) -> dict(uid, codigo, caducidad, dias[, items])
  inventario.empujar_cambios(ctx)
  inventario.monedas(con, nombre) -> dict(gp, millaje, saldo, ...)
"""
import struct
import time
from datetime import datetime, timedelta

from modulos_ctx import cuerpo16

try:                       # API acordada con el modulo de inventario (lo escribe otro companero)
    import inventario
except ImportError:        # sin inventario el buzon sigue funcionando (el articulo no se guarda)
    inventario = None

PAGINA = 12                # 1a/02[1] = 0x0c
CAPACIDAD = 100            # 1a/0f[1] = 0x64
RETENCION_DIAS = 90        # campo "dias restantes" de la lista (PROBABLE: 0x5a al llegar)
PERMANENTE = 0xFFFF        # dias de un articulo permanente (14/05/14/37: 20991231235959 + ffff)
GIFT_ID_INICIAL = 100000   # los ids reales eran ~93000-95000 (contador global u32)
ENVIAR_1A03_EN_1A20 = False  # el real no lo hace: responde al 1a/02 que llega pegado al 1a/20

# Lote de bienvenida "GiftStore" (PROBABLE: A y B lo tenian, fechado en su primer dia).
# (codigo, dias, mensaje)
LOTE_BIENVENIDA = [
    (0x7575, PERMANENTE, ''),
    (0x7577, PERMANENTE, ''),
    (0x3735, 30, ''),            # paquete -> 0x2f76, 0x4e3a, 0x5232 a 30 dias (lo expande inventario)
    (0x4270, PERMANENTE, ''),    # caja "Lucky Box" (se abre con 14/24)
    (0x2f2e, 7, 'Tatuaje por 30 días'),
    (0x4654, 7, ''),
]


# ------------------------------------------------------------------ base de datos
def crear_tablas(con):
    con.execute("""CREATE TABLE IF NOT EXISTS regalos (
        gift_id     INTEGER PRIMARY KEY AUTOINCREMENT,
        nombre      TEXT    NOT NULL COLLATE NOCASE,
        item_code   INTEGER NOT NULL,
        remitente   TEXT    NOT NULL DEFAULT 'GiftStore',
        mensaje     TEXT    NOT NULL DEFAULT '',
        dias_item   INTEGER NOT NULL DEFAULT 7,
        cantidad    INTEGER NOT NULL DEFAULT 1,
        flag        INTEGER NOT NULL DEFAULT 0,
        creado_en   REAL    NOT NULL,
        estado      TEXT    NOT NULL DEFAULT 'pendiente',
        aceptado_en REAL)""")
    con.execute("CREATE INDEX IF NOT EXISTS regalos_nombre ON regalos(nombre, estado)")
    con.execute("""INSERT INTO sqlite_sequence(name, seq) SELECT 'regalos', ?
                   WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name = 'regalos')""",
                (GIFT_ID_INICIAL - 1,))
    con.commit()


def crear_regalo(con, nombre, codigo, remitente='GiftStore', dias=7, mensaje='', cantidad=1,
                 creado_en=None, flag=0):
    """Mete un regalo pendiente en el buzon de `nombre`. Devuelve el gift_id.
    (Lo usa inventario para el premio de la caja: remitente='Lucky Box'.)
    El que llama sostiene ctx.lock si comparte la conexion; aqui solo se hace commit."""
    cur = con.execute(
        "INSERT INTO regalos(nombre, item_code, remitente, mensaje, dias_item, cantidad, flag, creado_en)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (nombre, int(codigo) & 0xFFFF, remitente, mensaje or '', int(dias), int(cantidad), int(flag),
         time.time() if creado_en is None else float(creado_en)))
    con.commit()
    return cur.lastrowid


def _dias_rest(creado_en, ahora=None):
    ahora = time.time() if ahora is None else ahora
    return max(0, RETENCION_DIAS - int((ahora - creado_en) // 86400))


def _caducar(con, nombre, ahora=None):
    ahora = time.time() if ahora is None else ahora
    cur = con.execute("UPDATE regalos SET estado='caducado' WHERE nombre=? AND estado='pendiente' AND creado_en <= ?",
                      (nombre, ahora - RETENCION_DIAS * 86400))
    if cur.rowcount:
        con.commit()


def pendientes(con, nombre):
    _caducar(con, nombre)
    return con.execute("SELECT * FROM regalos WHERE nombre=? AND estado='pendiente' ORDER BY gift_id DESC",
                       (nombre,)).fetchall()


def _regalo(con, nombre, gid):
    return con.execute("SELECT * FROM regalos WHERE gift_id=? AND nombre=? AND estado='pendiente'",
                       (gid, nombre)).fetchone()


def _marcar_aceptado(con, gid):
    con.execute("UPDATE regalos SET estado='aceptado', aceptado_en=? WHERE gift_id=?", (time.time(), gid))


# ------------------------------------------------------------------ cuerpos (verificados contra GUION)
def _s16(s):
    u = (s or '').encode('utf-16-le')[:254]
    return bytes([len(u)]) + u


def _sa(s):
    a = s.encode('ascii')
    return bytes([len(a)]) + a


def body_1a0f(n):
    return cuerpo16(bytes([0, CAPACIDAD & 0xFF, 0, min(n, 255)]))


def body_1a03(filas, pestana=0, pagina=0, ahora=None):
    """filas: TODAS las pendientes (ORDER BY gift_id DESC); se corta la pagina aqui."""
    total = len(filas)
    if pestana != 0 or total == 0:
        return cuerpo16(bytes([0, pestana & 0xFF, 0, 0, 0, 0, 0]))
    paginas = (total + PAGINA - 1) // PAGINA
    pagina = min(pagina, paginas - 1)
    trozo = filas[pagina * PAGINA:(pagina + 1) * PAGINA]
    out = bytes([0, 0, pagina & 0xFF, paginas & 0xFF, total & 0xFF, (total >> 8) & 0xFF, len(trozo)])
    for r in trozo:
        out += struct.pack('<IHH', r['gift_id'], r['item_code'], _dias_rest(r['creado_en'], ahora)) \
               + _s16(r['remitente']) + bytes([r['flag'] & 0xFF]) \
               + _sa(time.strftime('%Y%m%d', time.localtime(r['creado_en'])))
    return cuerpo16(out)


CAMBIO_PARTE = 0.10       # NUESTRO (el real: DESCONOCIDO): CAMBIAR paga en WC el 10 % del precio de la tienda


def valor_cambio(r):
    """WC que da CAMBIAR por este regalo. 0 = el juego apaga el boton (el unico 1a/05 real, 0x2f2e, trae 0 y 0).
    Sin estos dos numeros el juego leia lo que hubiera en memoria y encendia el boton al azar (15/12)."""
    if inventario is None or not hasattr(inventario, 'catalogo'):
        return 0
    ops = (inventario.catalogo()['articulos'].get(r['item_code']) or {}).get('opciones') or []
    if not ops:
        return 0
    op = next((o for o in ops if o[2] == r['dias_item']), ops[-1])
    return int(op[1] * CAMBIO_PARTE)


def body_1a05(r):
    out = bytes([0, 0]) + struct.pack('<IHH', r['gift_id'], r['item_code'], r['dias_item'] & 0xFFFF) \
          + bytes([r['cantidad'] & 0xFF]) + _s16(r['remitente']) \
          + _sa(time.strftime('%Y%m%d', time.localtime(r['creado_en']))) + _s16(r['mensaje']) + bytes(1) \
          + struct.pack('<II', valor_cambio(r), 0)
    return cuerpo16(out)


def body_1a07(gp, moneda2, uid, codigo, caducidad, dias, tipo=2):
    return cuerpo16(bytes([0]) + struct.pack('<II', gp & 0xFFFFFFFF, moneda2 & 0xFFFFFFFF)
                    + struct.pack('<IH', uid & 0xFFFFFFFF, codigo & 0xFFFF) + _sa(caducidad)
                    + struct.pack('<H', dias & 0xFFFF) + bytes([0, tipo, 0]))


ERROR_1A05 = cuerpo16(b'\x01')   # DESCONOCIDO: no hay casos de error en las capturas
ERROR_1A07 = cuerpo16(b'\x01')


# ------------------------------------------------------------------ inventario
def _agregar_inventario(con, nombre, codigo, dias):
    """Llama a inventario.agregar; si no hay modulo, fabrica el resultado (uid = 2e9 + codigo)."""
    if inventario is not None and hasattr(inventario, 'agregar'):
        return inventario.agregar(con, nombre, codigo, dias)
    perm = dias in (0, PERMANENTE)
    cad = '20991231235959' if perm else (datetime.now() + timedelta(days=dias)).strftime('%Y%m%d%H%M%S')
    return dict(uid=2_000_000_000 + codigo, codigo=codigo, caducidad=cad, dias=dias)


def _monedas(con, nombre):
    if inventario is not None and hasattr(inventario, 'monedas'):
        try:
            m = inventario.monedas(con, nombre) or {}
            return int(m.get('gp', 0)), int(m.get('moneda2', m.get('millaje', 0)))
        except Exception:
            pass
    return 0, 0


def _aceptar(ctx, gids):
    """Acepta los regalos (dentro del lock). Devuelve [(regalo, resultado_inventario)]."""
    hechos = []
    with ctx.lock:
        for gid in gids:
            r = _regalo(ctx.con, ctx.nombre, gid)
            if r is None:
                continue
            res = _agregar_inventario(ctx.con, ctx.nombre, r['item_code'], r['dias_item'])
            _marcar_aceptado(ctx.con, gid)
            hechos.append((r, res))
        ctx.con.commit()
    return hechos


def _empujar_inventario(ctx, hechos):
    if inventario is None:
        return
    # 14/05 "articulo nuevo": en el real solo para los articulos de la lista 14/37 (0x75xx).
    # Lo arma el modulo inventario si expone empujar_nuevo(ctx, item); si no, basta 14/31+14/37.
    if hasattr(inventario, 'empujar_nuevo'):
        for _r, res in hechos:
            for it in (res.get('items') or [res]):
                try:
                    inventario.empujar_nuevo(ctx, it)
                except Exception as e:
                    _log(ctx, f'regalos: empujar_nuevo fallo: {e}')
    if hasattr(inventario, 'empujar_cambios'):
        inventario.empujar_cambios(ctx)


def _log(ctx, txt):
    if ctx.emit:
        try:
            ctx.emit({'modulo': 'regalos', 'msg': txt})
        except Exception:
            pass


# ------------------------------------------------------------------ manejadores
def h_resumen(ctx, body):            # 1a/0e
    with ctx.lock:
        n = len(pendientes(ctx.con, ctx.nombre))
        ctx.con.commit()
    ctx.push(0x1a, 0x0f, body_1a0f(n))


def h_resumen2(ctx, body):           # 1a/0c
    ctx.push(0x1a, 0x0d, bytes(16))


def h_lista(ctx, body):              # 1a/02
    pestana = body[0] if len(body) > 0 else 0
    pagina = body[2] if len(body) > 2 else 0
    with ctx.lock:
        filas = pendientes(ctx.con, ctx.nombre)
    ctx.push(0x1a, 0x03, body_1a03(filas, pestana, pagina))


def h_detalle(ctx, body):            # 1a/04
    gid = struct.unpack_from('<I', body)[0] if len(body) >= 4 else 0
    with ctx.lock:
        r = _regalo(ctx.con, ctx.nombre, gid)
    ctx.push(0x1a, 0x05, body_1a05(r) if r else ERROR_1A05)


def h_aceptar_uno(ctx, body):        # 1a/06
    gid = struct.unpack_from('<I', body)[0] if len(body) >= 4 else 0
    hechos = _aceptar(ctx, [gid])
    if not hechos:
        ctx.push(0x1a, 0x07, ERROR_1A07)
        return
    _r, res = hechos[0]
    it = (res.get('items') or [res])[0]
    with ctx.lock:
        gp, m2 = _monedas(ctx.con, ctx.nombre)
    ctx.push(0x1a, 0x07, body_1a07(gp, m2, it['uid'], it['codigo'], it['caducidad'], it['dias']))
    _log(ctx, f'aceptado regalo {gid} -> item {it["codigo"]:#06x}')


def h_aceptar_varios(ctx, body):     # 1a/20 (sin 1a/21 en el real)
    n = body[0] if body else 0
    gids = [struct.unpack_from('<I', body, 1 + 4 * i)[0] for i in range(n) if 1 + 4 * i + 4 <= len(body)]
    hechos = _aceptar(ctx, gids)
    _empujar_inventario(ctx, hechos)
    if ctx.aviso:
        ctx.aviso(f'Se enviaron {len(hechos)} regalo(s) directo a tu inventario.')
    if ENVIAR_1A03_EN_1A20:
        h_lista(ctx, b'')
    _log(ctx, f'aceptados {len(hechos)}/{len(gids)} regalos')


def h_sin_respuesta(ctx, body):      # 13/84 (PROBABLE: boton de la caja de regalos; en 3 grabaciones va
    return None                      # 1-3 s antes del 1a/02 y el real nunca responde)


# --- Grabacion online PERFILES (20/11): comprobar destinatario, enviar (desactivado) y desechar ---
AVISO_ENVIO = 'El envio de regalos esta desactivado. Solo la administracion puede enviar regalos.'
ERROR_ENVIO = 0x52


def _existe(con, nombre):
    cols = {r[1] for r in con.execute('PRAGMA table_info(cuentas)')}
    q = 'SELECT 1 FROM cuentas WHERE nombre=? COLLATE NOCASE' + (' OR apodo=? COLLATE NOCASE' if 'apodo' in cols else '')
    return con.execute(q, (nombre, nombre) if 'apodo' in cols else (nombre,)).fetchone() is not None


def h_comprobar_nombre(ctx, body):   # 1a/0a [Lu nombre] -> 1a/0b 00 01 (real: "CuentaA" -> 0001)
    L = body[0] if body else 0
    nombre = body[1:1 + L].decode('utf-16-le', 'ignore')
    with ctx.lock:
        ok = bool(nombre) and _existe(ctx.con, nombre)
    ctx.push(0x1a, 0x0b, cuerpo16(bytes([0, 1 if ok else 0])))   # no existe -> 00 00 (SUPUESTO)


def h_enviar(ctx, body):             # 1a/00 -> 1a/01 rechazado + aviso (real PERFILES 02:35:27)
    """1a/00 = codigo u16 | ? | [Lu destinatario] | ... El real lo rechaza siempre: 1a/01 = 52 | gp u32 |
    saldo u32 (medido: 52 ffd20e00 0e6d0c00 = gp y saldo de la cuenta) y el aviso de abajo."""
    gp = saldo = 0
    if inventario is not None:
        with ctx.lock:
            m = inventario.monedas(ctx.con, ctx.nombre)
        gp, saldo = m['gp'], m['saldo']
    ctx.push(0x1a, 0x01, cuerpo16(bytes([ERROR_ENVIO]) + struct.pack('<II', gp, saldo)))
    if ctx.aviso:
        ctx.aviso(AVISO_ENVIO)


def h_desechar(ctx, body):           # 1a/22 [n][n x id u32] -> sin respuesta directa + aviso (real 02:35:47)
    n = body[0] if body else 0
    gids = [struct.unpack_from('<I', body, 1 + 4 * i)[0] for i in range(n) if 1 + 4 * i + 4 <= len(body)]
    with ctx.lock:
        k = 0
        for g in gids:
            k += ctx.con.execute("UPDATE regalos SET estado='desechado' WHERE gift_id=? AND nombre=? AND estado='pendiente'",
                                 (g, ctx.nombre)).rowcount
        ctx.con.commit()
    if ctx.aviso:
        ctx.aviso(f'Se desecharon {k} regalo(s) de tu caja de regalos.')
    _log(ctx, f'desechados {k}/{len(gids)} regalos')


def h_cambiar(ctx, body):            # 1a/10 [id u32] -> 1a/11 [0][WC ganado u32][Gold ganado u32] (leido del cliente)
    gid = struct.unpack_from('<I', body)[0] if len(body) >= 4 else 0
    with ctx.lock:
        r = _regalo(ctx.con, ctx.nombre, gid)
        wc = valor_cambio(r) if r else 0
        if wc:
            ctx.con.execute("UPDATE regalos SET estado='cambiado', aceptado_en=? WHERE gift_id=?", (time.time(), gid))
            inventario._sumar(ctx.con, ctx.nombre, 'millaje', wc)
            ctx.con.commit()
    ctx.push(0x1a, 0x11, cuerpo16(struct.pack('<BII', 0, wc, 0)))     # el cliente pide despues el saldo (14/1c)
    if not wc and ctx.aviso:
        ctx.aviso('Este regalo no se puede cambiar.')
    _log(ctx, f'cambiado regalo {gid} por {wc} WC')


AYUDA = ('Regalos: !reclamar (todos), !reclamar 1 3 (solo esos), !desechar 2 (tira ese). '
         'El numero es el lugar en la caja: de izquierda a derecha y de arriba abajo.')


def comando(ctx, texto):
    """!reclamar [n...] / !desechar n... en el chat. RECLAMAR PAGINA / MARCADOS y DESECHAR MARCADOS no son del
    juego: los atiende el d3d9.dll del Veterano, que en local no se usa (documentacion/d3d9_del_veterano.md), asi
    que el cliente nunca manda 1a/20 ni 1a/22. Esto llama a los mismos manejadores. True si era un comando."""
    partes = texto.split()
    cmd = partes[0][1:].lower() if partes and partes[0][:1] in ('!', '/') else ''
    if cmd not in ('reclamar', 'desechar', 'regalos'):
        return False
    with ctx.lock:
        ids = [r['gift_id'] for r in pendientes(ctx.con, ctx.nombre)]      # el mismo orden que la caja (1a/03)
    nums = partes[1:]
    if cmd == 'regalos' or (cmd == 'desechar' and not nums):               # desechar nunca va sin decir cual
        ctx.aviso(AYUDA)
    elif not ids:
        ctx.aviso('No tienes regalos pendientes.')
    elif not all(n.isdecimal() and 1 <= int(n) <= len(ids) for n in nums):
        ctx.aviso(f'Numero no valido: tienes {len(ids)} regalo(s), del 1 al {len(ids)}.')
    else:
        elegidos = list(dict.fromkeys(ids[int(n) - 1] for n in nums)) if nums else ids
        h = h_aceptar_varios if cmd == 'reclamar' else h_desechar
        h(ctx, bytes([len(elegidos)]) + b''.join(struct.pack('<I', g) for g in elegidos))
    return True


OPS = {
    (0x1a, 0x0e): h_resumen,
    (0x1a, 0x0c): h_resumen2,
    (0x1a, 0x02): h_lista,
    (0x1a, 0x04): h_detalle,
    (0x1a, 0x06): h_aceptar_uno,
    (0x1a, 0x20): h_aceptar_varios,
    (0x13, 0x84): h_sin_respuesta,
    (0x1a, 0x0a): h_comprobar_nombre,
    (0x1a, 0x00): h_enviar,
    (0x1a, 0x22): h_desechar,
    (0x1a, 0x10): h_cambiar,
}


def al_login(ctx):
    """Cuenta que nunca tuvo regalos -> lote de bienvenida GiftStore (PROBABLE)."""
    with ctx.lock:
        ya = ctx.con.execute("SELECT COUNT(*) FROM regalos WHERE nombre=?", (ctx.nombre,)).fetchone()[0]
        if ya:
            return
        t = time.time()
        for codigo, dias, msg in LOTE_BIENVENIDA:     # en orden: el ultimo queda arriba (id mayor)
            crear_regalo(ctx.con, ctx.nombre, codigo, 'GiftStore', dias, msg, creado_en=t)
    _log(ctx, f'lote de bienvenida para {ctx.nombre}')
