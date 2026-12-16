"""PRIDE (clan) con estado propio en la base comun (interfaz de modulos_ctx).

Protocolo reconstruido de las capturas GUION (20261118-204250) y GUION2 (20261119-011826); ver
protocolo/amigos_pride.md. VERIFICADO = reproduce lo grabado; SUPUESTO = no grabado.

Peticiones (b2/b1 del cliente -> respuesta):
  17/4e -> 17/4f ceros               17/30 -> 17/07 info de MI pride (16x00 si no tengo)
  17/00 -> solo nombre: 17/1d [00 libre | df nombre repetido | e2 + aviso limite 7 dias]
           nombre + texto: 17/01 creado (cobra 30.000 GP)
  17/02 -> 17/03 disolver (MASTER; se borra a los 10 min)
  17/04 -> 17/05 buscar              17/06 -> 17/07 ver por id
  17/0a -> 17/0b solicitar ingreso + EMPUJE 17/39 al MASTER (y SUB-MASTER: SUPUESTO)
  17/10 -> 17/11 solicitudes         17/0e -> 17/0f aceptar/rechazar (al que decide Y al solicitante)
  17/1e -> 17/1f miembros            17/34 -> 17/35 info + miembros
  17/20 -> 17/21 ceder MASTER        17/22 -> 17/23 expulsar (SUPUESTO: a uno mismo = salir)
  1a/30 -> avisos 13/0f "**" + 17/1f  dar(01)/quitar(00) SUB-MASTER (max 3)
  17/40 -> 17/41 conectados          17/12 -> 17/13 intro/aviso
  17/14 -> 17/15 + 17/19             17/3e -> 17/3f   17/32 (sin respuesta)
  17/48 -> 17/49 CADENA DE PRIDE      17/46 -> 17/47 mi grado en la cadena
  14/86 -> 14/87 marca (12 digitos)  13/1c -> 13/1d buscar jugador por nick
"""
import struct, time, sqlite3
from modulos_ctx import cuerpo16

COSTO_PRIDE = 30_000          # VERIFICADO (1.000.630 -> 970.630)
ESPERA_DISOLUCION = 600       # PROBABLE: 17/03 trae 0x0a y el pride desaparecio ~10 min despues
ESPERA_CREAR = 7 * 86400      # VERIFICADO (aviso del servidor: 1 pride cada 7 dias por cuenta)
HORA_PERU = -5 * 3600
MAX_SUB = 3
NIVEL_DEF = 0x3d
RANGO_MASTER, RANGO_SUB, RANGO_MIEMBRO = 8, 4, 0      # mismos valores que el byte de rol de la cola WVS
RANGO_LIDER = RANGO_MASTER
ERR_NOMBRE_REPETIDO, ERR_ESPERA = 0xdf, 0xe2          # VERIFICADOS (17/1d)
ERR_YA_EN_PRIDE, ERR_SIN_GP = 0xe0, 0xe1              # SUPUESTOS (no grabados)

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS prides (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    lider       TEXT NOT NULL,
    intro       TEXT NOT NULL DEFAULT '',
    aviso       TEXT NOT NULL DEFAULT '',
    marca       TEXT NOT NULL DEFAULT '',
    disolver_en REAL,
    disol_fecha TEXT,
    creado      REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS pride_miembros (
    pride_id INTEGER NOT NULL,
    cuenta   TEXT NOT NULL UNIQUE,
    rango    INTEGER NOT NULL DEFAULT 0,
    ingreso  REAL NOT NULL,
    PRIMARY KEY (pride_id, cuenta)
);
CREATE TABLE IF NOT EXISTS pride_solicitudes (
    pride_id INTEGER NOT NULL,
    cuenta   TEXT NOT NULL,
    fecha    TEXT NOT NULL,
    PRIMARY KEY (pride_id, cuenta)
);
CREATE TABLE IF NOT EXISTS pride_marcas (
    num   INTEGER PRIMARY KEY AUTOINCREMENT,
    marca TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS pride_creaciones (
    cuenta TEXT NOT NULL COLLATE NOCASE,
    creado REAL NOT NULL
);
"""


def crear_tablas(con):
    con.executescript(_ESQUEMA)
    cols = {r[1] for r in con.execute('PRAGMA table_info(prides)')}
    if 'lema' not in cols:      # 2a cadena de 17/00: se devuelve en 17/01 pero NO es la intro (GUION2)
        con.execute("ALTER TABLE prides ADD COLUMN lema TEXT NOT NULL DEFAULT ''")
    con.commit()


# ---------------- codificacion ----------------
def La(s):
    b = (s or '').encode('latin1', 'replace')[:255]; return bytes([len(b)]) + b
def Lu(s):
    b = (s or '').encode('utf-16-le')[:254]; return bytes([len(b)]) + b
def _pad(b):
    return cuerpo16(b) if b else bytes(16)
def _rd_lu(b, o):
    if o >= len(b): return '', o
    n = b[o]; return b[o + 1:o + 1 + n].decode('utf-16-le', 'ignore'), o + 1 + n
def _rd_la(b, o):
    if o >= len(b): return '', o
    n = b[o]; return b[o + 1:o + 1 + n].decode('latin1', 'ignore'), o + 1 + n
def _u32(b, o=0):
    return struct.unpack_from('<I', b, o)[0] if len(b) >= o + 4 else 0
def _fecha(t=None, corta=False):
    return time.strftime('%Y%m%d' if corta else '%Y%m%d%H%M%S', time.gmtime(t if t else time.time()))

def aviso_cuerpo(texto):
    """13/0f de sistema "**" (VERIFICADO GUION2): 7x00 + [04]"**" + 00 + [L][texto UTF-16], relleno a 16."""
    t = texto.encode('utf-16-le')[:250]
    return cuerpo16(bytes(7) + b'\x04' + '**'.encode('utf-16-le') + bytes([0, len(t)]) + t)


# ---------------- acceso a datos ----------------
def _q(con, sql, args=()):
    return con.execute(sql, args).fetchall()

def _limpiar(con):
    """Borra los prides cuya disolucion ya vencio."""
    for r in _q(con, 'SELECT id FROM prides WHERE disolver_en IS NOT NULL AND disolver_en<=?', (time.time(),)):
        _borrar_pride(con, r[0])

def _borrar_pride(con, pid):
    con.execute('DELETE FROM pride_miembros WHERE pride_id=?', (pid,))
    con.execute('DELETE FROM pride_solicitudes WHERE pride_id=?', (pid,))
    con.execute('DELETE FROM prides WHERE id=?', (pid,))
    con.commit()

def _pride(con, pid):
    r = con.execute('SELECT * FROM prides WHERE id=?', (pid,)).fetchone()
    return dict(r) if r else None

def _pride_de(con, nombre):
    r = con.execute('SELECT p.*, m.rango AS rango, m.cuenta AS cuenta FROM pride_miembros m JOIN prides p ON p.id=m.pride_id '
                    'WHERE m.cuenta=? COLLATE NOCASE', (nombre,)).fetchone()
    return dict(r) if r else None

def _miembros(con, pid):
    """Orden: MASTER primero, luego por ingreso (VERIFICADO: tras ceder el MASTER, el nuevo va primero)."""
    return [dict(r) for r in _q(con, 'SELECT * FROM pride_miembros WHERE pride_id=? '
                                     'ORDER BY (rango=8) DESC, ingreso', (pid,))]

def _num_marca(con, marca):
    """Numero de la marca (0 = sin marca). En el real cada marca tiene el suyo (803803427906 = 1254) y el juego guarda
    la imagen por ese numero: la misma marca lleva siempre el mismo y una nueva lleva otro."""
    if not marca:
        return 0
    r = con.execute('SELECT num FROM pride_marcas WHERE marca=?', (marca,)).fetchone()
    if r is None:
        con.execute('INSERT INTO pride_marcas (num, marca) SELECT MAX(2000, COALESCE(MAX(num), 0)) + 1, ? FROM pride_marcas', (marca,))
        con.commit()
        r = con.execute('SELECT num FROM pride_marcas WHERE marca=?', (marca,)).fetchone()
    return r[0]

def _subs(con, pid):
    return [r[0] for r in _q(con, 'SELECT cuenta FROM pride_miembros WHERE pride_id=? AND rango=? ORDER BY ingreso',
                             (pid, RANGO_SUB))]

def _es(a, b):
    return (a or '').lower() == (b or '').lower()

def _cuenta(con, nombre):
    try:
        r = con.execute('SELECT * FROM cuentas WHERE nombre=? COLLATE NOCASE', (nombre,)).fetchone()
        return dict(r) if r else None
    except Exception:
        return None

def _nombre_real(con, nombre):
    c = _cuenta(con, nombre)
    return c['nombre'] if c else nombre

def _nivel(con, nombre):
    c = _cuenta(con, nombre)
    n = c.get('nivel') if c else None            # el 0 es un nivel de verdad: no es "sin dato" (15/12)
    return NIVEL_DEF if n is None else int(n) & 0xff

def _x(con, nombre):
    """u32 tras el nivel en los registros (= 14/1d[13:17] en las capturas). SUPUESTO: puntos acumulados."""
    c = _cuenta(con, nombre)
    return int(c.get('puntos') or 0) & 0xffffffff if c else 0

def _ultima(con, nombre):
    c = _cuenta(con, nombre)
    return _fecha(c.get('ultima_vez') if c else None)

def _gp(con, nombre):
    c = _cuenta(con, nombre)
    return int(c['experiencia']) if c and c.get('experiencia') is not None else 0

def _cobrar(con, nombre, monto):
    """inventario.cobrar si existe; si no, directo de cuentas.experiencia (GP)."""
    try:
        import inventario
        f = getattr(inventario, 'cobrar', None)
    except Exception:
        f = None
    if f:
        try:
            return bool(f(con, nombre, 'gp', monto))
        except sqlite3.Error:            # inventario sin sus tablas: cobro directo
            pass
    cur = con.execute('UPDATE cuentas SET experiencia=experiencia-? WHERE nombre=? COLLATE NOCASE AND experiencia>=?',
                      (monto, nombre, monto))
    con.commit()
    return cur.rowcount == 1

def _espera_crear(con, nombre, ahora=None):
    """Segundos que faltan para poder crear otro pride (0 = puede)."""
    ahora = ahora or time.time()
    r = con.execute('SELECT MAX(creado) FROM pride_creaciones WHERE cuenta=?', (nombre,)).fetchone()
    return max(0.0, (r[0] + ESPERA_CREAR) - ahora) if r and r[0] else 0.0

def texto_espera(resta, ahora=None):
    """Aviso VERIFICADO (GUION2): 'Ya creaste un pride hace poco. Podras crear otro en 6 dias y 19 horas
    (el 25/11 20:56, hora Peru).'  La fecha es la de creacion + 7 dias en hora Peru (UTC-5)."""
    ahora = ahora or time.time()
    d, h = int(resta // 86400), int((resta % 86400) // 3600)
    cuando = time.strftime('%d/%m %H:%M', time.gmtime(ahora + resta + HORA_PERU))
    return f'Ya creaste un pride hace poco. Podras crear otro en {d} dias y {h} horas (el {cuando}, hora Peru).'


# ---------------- API para el lobby ----------------
def de(con, nombre):
    """{'id','nombre','marca','rango','rol','lider'} del pride de `nombre`, o None.
    rango 8 MASTER / 4 SUB-MASTER / 0 miembro.
    Listas: 15/03 -> [Lu nombre] tras el nick; 16/05 y 16/07 -> [Lu nombre][La marca] tras el nick."""
    try:
        _limpiar(con)
        p = _pride_de(con, nombre)
    except Exception:
        return None
    if not p:
        return None
    rol = {RANGO_MASTER: 'master', RANGO_SUB: 'sub'}.get(p['rango'], 'miembro')
    return {'id': p['id'], 'nombre': p['nombre'], 'marca': p['marca'] or '', 'marca_num': _num_marca(con, p['marca']),
            'rango': p['rango'], 'rol': rol,
            'lider': p['lider']}


def salir(con, nombre):
    """El jugador deja su pride (SUPUESTO: no se grabo un 'salir' propio). Si es el MASTER se disuelve."""
    p = _pride_de(con, nombre)
    if not p:
        return False
    if _es(p['lider'], nombre):
        _borrar_pride(con, p['id'])
    else:
        con.execute('DELETE FROM pride_miembros WHERE cuenta=? COLLATE NOCASE', (nombre,)); con.commit()
    return True


def expulsar(con, master, nombre):
    """El MASTER expulsa a un miembro (VERIFICADO GUION2 17/22). True si lo saco."""
    p = _pride_de(con, master)
    if not p or not _es(p['lider'], master) or _es(nombre, master):
        return False
    cur = con.execute('DELETE FROM pride_miembros WHERE pride_id=? AND cuenta=? COLLATE NOCASE', (p['id'], nombre))
    con.commit()
    return cur.rowcount == 1


def invitar(con, master, nombre):
    """SUPUESTO (no hay opcode grabado): la invitacion se registra como solicitud para aceptarla con 17/0e."""
    p = _pride_de(con, master)
    if not p or _pride_de(con, nombre):
        return False
    con.execute('INSERT OR REPLACE INTO pride_solicitudes VALUES (?,?,?)', (p['id'], nombre, _fecha()))
    con.commit()
    return True


# ---------------- cuerpos ----------------
def cuerpo_info(con, p):
    """17/07 (VERIFICADO)."""
    n = len(_miembros(con, p['id']))
    dmin = ESPERA_DISOLUCION // 60 if p.get('disolver_en') else 0
    core = (b'\0' + struct.pack('<I', p['id']) + Lu(p['nombre']) + Lu(_nick(con, p['lider'])) + bytes([n & 0xff]) + La(p['marca'])
            + b'\0\0' + Lu(p['intro']) + bytes(4) + bytes([dmin]) + La((p.get('disol_fecha') or '') if dmin else ''))
    return _pad(core + bytes(68))

def _nick(con, cuenta):
    """El nombre que se ve (apodo si tiene). En los mensajes, La = cuenta y Lu = nombre visible: el juego compara el Lu
    del MASTER con su propio nombre (13/35) para mostrar los botones de administrar."""
    try:
        r = con.execute('SELECT apodo FROM cuentas WHERE nombre=? COLLATE NOCASE', (cuenta,)).fetchone()
    except sqlite3.OperationalError:                 # base sin esa tabla o columna
        r = None
    return (r[0] if r else None) or cuenta

PERFIL_FIN_NOMBRE = 99            # 13/35: el pride empieza 99 bytes despues del nombre propio
# 13/35, bytes 87, 91 y 95 tras el nombre: las marcas que llevan la medalla 1, 2 y 3 (cshell+0x24b530), iguales para
# todos (real: 1085, 1104, 1231). NO es la marca propia: al ponerla ahi, el pride salia con la medalla "3" (15/12).
PERFIL_PODIO = 87

def _poner_num(body, tras_nombre, num):
    o = 2 + body[1] + tras_nombre
    return body[:o] + struct.pack('<I', num) + body[o + 4:]

def podio(con):
    """Numeros de marca de los 3 primeros prides, en el orden de la ventana RANK (0 = puesto vacio o pride sin marca:
    el juego reconoce al pride por ese numero). En el real salen del torneo; aqui, del ranking."""
    import ranking_web
    marcas = dict(_q(con, 'SELECT id, marca FROM prides'))
    n = [_num_marca(con, marcas.get(pid)) for pid, _nom, _n, exp in ranking_web.prides(con)[:3] if exp > 0]
    return n + [0] * (3 - len(n))

def perfil_con_podio(con, body):
    """13/35 con las medallas de prides. El juego solo lo pide al entrar: los cambios se ven al volver a entrar."""
    for i, num in enumerate(podio(con)):
        body = _poner_num(body, PERFIL_PODIO + 4 * i, num)
    return body

def perfil_con_pride(con, cuenta, body):
    """13/35 con el pride propio al final (VERIFICADO GUION2, MASTER y SUB-MASTER; 192 B). Sin esto, el que entra
    teniendo pride ve la pantalla de "crear pride" (paso el 15/12). Sin pride van ceros (128 B)."""
    p = _pride_de(con, cuenta)
    if not p:
        return body
    return _pad(body[:2 + body[1] + PERFIL_FIN_NOMBRE] + _bloque_pride(con, p, cuenta, p['aviso']))


OTRO_FIN_NOMBRE = 72              # 13/25: el pride empieza 72 bytes despues del nombre
OTRO_NUM_MARCA = 48               # 13/25: numero de la marca (real: 1255 en InfinityNS, 0 en un pride sin marca)


def otro_con_pride(con, cuenta, body):
    """13/25 (ver a otro jugador) con su pride (VERIFICADO con 3 fichas reales). Antes iba siempre sin pride (15/12).
    El aviso interno no se le manda a los de fuera: en el real va vacio."""
    p = _pride_de(con, cuenta)
    if not p:
        return body
    body = _poner_num(body, OTRO_NUM_MARCA, _num_marca(con, p['marca']))
    return _pad(body[:2 + body[1] + OTRO_FIN_NOMBRE] + _bloque_pride(con, p, cuenta, '') + bytes(18))


def _bloque_pride(con, p, cuenta, aviso):
    # Como lo lee el juego (cshell+0x21bff5): [u32][u8 miembros][La marca][u16][Lu aviso][Lu intro][estado][rango].
    # La intro es la segunda: en la ficha real es el mismo texto que en 17/07.
    # Estado: 0 = soy el MASTER, 8 = no lo soy (al ceder el mando, 17/21 pasa de uno a otro: cshell+0x24d3dc); de 10
    # para arriba se esta cerrando y sigue [La fecha]. Al miembro normal se le mandaba 0: se creia MASTER y le dejaba
    # registrar la marca (15/12).
    yo = _es(p['lider'], cuenta)
    if p.get('disolver_en'):
        estado = bytes([max(10, ESPERA_DISOLUCION // 60)]) + La(p.get('disol_fecha') or '')
    else:
        estado = bytes([0 if yo else 8])
    cola = (bytes(4) + bytes([len(_miembros(con, p['id'])) & 0xff]) + La(p['marca']) + bytes(2) + Lu(aviso or '') + Lu(p['intro'])
            + estado + bytes([8 if yo else 0]))      # VERIFICADO sin marca ni intro: MASTER 00 08, SUB-MASTER 08 00
    return struct.pack('<I', p['id']) + Lu(p['nombre']) + Lu(_nick(con, p['lider'])) + cola

# [u32 a][u32 b] de los registros: DESCONOCIDO. Visto (0,1) en el MASTER y casi siempre (1,0) en el resto
# (CuentaA01 tuvo (0,1) tambien como miembro/solicitante). Usamos MASTER (0,1), resto (1,0).
def _solicitante(con, uid, fecha_sol):
    a, b = (1, 0)
    return (La(uid) + Lu(_nick(con, uid)) + bytes([_nivel(con, uid)]) + struct.pack('<IIII', _x(con, uid), 0, a, b)
            + La(fecha_sol) + La(_ultima(con, uid)))

def _miembro(con, m, lider):
    a, b = (0, 1) if _es(m['cuenta'], lider) else (1, 0)
    rango = RANGO_MASTER if _es(m['cuenta'], lider) else 0      # VERIFICADO: el SUB-MASTER sigue con 00 aqui
    return (La(m['cuenta']) + Lu(_nick(con, m['cuenta'])) + bytes([_nivel(con, m['cuenta'])])
            + struct.pack('<IIII', _x(con, m['cuenta']), 0, a, b) + bytes([rango]) + La(_ultima(con, m['cuenta'])))

def _cola(con, p, quien):
    """Cola de 17/11 y 17/1f (VERIFICADO GUION2): 'WVS' 01 [rol de quien pide 08/04/00] [La MASTER]
    [u8 n SUB-MASTER] n x [La sub]."""
    yo = _pride_de(con, quien)
    rol = (yo['rango'] if yo and yo['id'] == p['id'] else 0) & 0xff
    subs = _subs(con, p['id'])
    return b'WVS\x01' + bytes([rol]) + La(p['lider']) + bytes([len(subs)]) + b''.join(La(s) for s in subs)

def cuerpo_miembros(con, quien):
    """17/1f para `quien` (16x00 si no tiene pride: VERIFICADO GUION2)."""
    p = _pride_de(con, quien)
    if not p:
        return bytes(16)
    ms = _miembros(con, p['id'])
    return _pad(b'\0' + bytes([len(ms)]) + b''.join(_miembro(con, m, p['lider']) for m in ms) + _cola(con, p, quien))


# ---------------- handlers ----------------
def _con(ctx):
    class _L:
        def __enter__(s): ctx.lock.acquire(); _limpiar(ctx.con); return ctx.con
        def __exit__(s, *a): ctx.lock.release()
    return _L()

def _ev(ctx, **d):
    if ctx.emit:
        try: ctx.emit({'t': time.time(), 'mod': 'pride', **d})
        except Exception: pass

def _aviso(ctx, texto):
    if ctx.aviso: ctx.aviso(texto)
    else: ctx.push(0x13, 0x0f, aviso_cuerpo(texto))

def _aviso_a(ctx, nombre, texto):
    if ctx.push_a: ctx.push_a(nombre, 0x13, 0x0f, aviso_cuerpo(texto))

def _ceros(b1):
    def h(ctx, body):
        ctx.push(0x17, b1, bytes(16))
    return h

def h_info_mio(ctx, body):                           # 17/30
    with _con(ctx) as con:
        p = _pride_de(con, ctx.nombre)
        out = cuerpo_info(con, p) if p else bytes(16)
    ctx.push(0x17, 0x07, out)

def h_ver(ctx, body):                                # 17/06
    with _con(ctx) as con:
        p = _pride(con, _u32(body))
        out = cuerpo_info(con, p) if p else bytes(16)
    ctx.push(0x17, 0x07, out)

def h_crear(ctx, body):                              # 17/00
    nombre, o = _rd_lu(body, 0)
    tiene_texto = o < len(body) and 0 < body[o] <= len(body) - o - 1 and body[o] % 2 == 0
    lema, _ = _rd_lu(body, o) if tiene_texto else ('', o)
    nombre = nombre.strip()
    with _con(ctx) as con:
        ahora = time.time()
        resta = _espera_crear(con, ctx.nombre, ahora)
        if resta > 0:                                # VERIFICADO: aviso + 17/1d e2 (se revisa primero)
            _aviso(ctx, texto_espera(resta, ahora))
            ctx.push(0x17, 0x1d, _pad(bytes([ERR_ESPERA]))); return
        ocupado = (not nombre) or con.execute('SELECT 1 FROM prides WHERE nombre=? COLLATE NOCASE', (nombre,)).fetchone()
        if ocupado:                                  # VERIFICADO: 17/1d df
            ctx.push(0x17, 0x1d, _pad(bytes([ERR_NOMBRE_REPETIDO]))); return
        if not tiene_texto:                          # comprobar nombre: libre (VERIFICADO)
            ctx.push(0x17, 0x1d, bytes(16)); return
        error = None
        if _pride_de(con, ctx.nombre): error = (ERR_YA_EN_PRIDE, 'Ya perteneces a un Pride.')
        elif _gp(con, ctx.nombre) < COSTO_PRIDE: error = (ERR_SIN_GP, 'No tienes 30.000 GP para crear un Pride.')
        elif not _cobrar(con, ctx.nombre, COSTO_PRIDE): error = (ERR_SIN_GP, 'No tienes 30.000 GP para crear un Pride.')
        if error:                                    # SUPUESTO (codigo y texto)
            _aviso(ctx, error[1]); ctx.push(0x17, 0x1d, _pad(bytes([error[0]])))
            _ev(ctx, ev='crear_error', motivo=error[1]); return
        cur = con.execute('INSERT INTO prides (nombre, lider, intro, lema, creado) VALUES (?,?,?,?,?)',
                          (nombre, ctx.nombre, '', lema, ahora))
        pid = cur.lastrowid
        con.execute('INSERT INTO pride_creaciones VALUES (?,?)', (ctx.nombre, ahora))
        con.execute('DELETE FROM pride_solicitudes WHERE cuenta=? COLLATE NOCASE', (ctx.nombre,))
        con.execute('INSERT INTO pride_miembros VALUES (?,?,?,?)', (pid, ctx.nombre, RANGO_MASTER, ahora))
        con.commit()
        resto = _gp(con, ctx.nombre)
        yo = _nick(con, ctx.nombre)
    out = (b'\0' + struct.pack('<I', pid) + Lu(nombre) + Lu(yo) + b'\0' + Lu(lema) + b'\x01'
           + struct.pack('<I', max(0, resto) & 0xffffffff))
    ctx.push(0x17, 0x01, _pad(out))
    _ev(ctx, ev='crear', pride=nombre, id=pid)

def h_disolver(ctx, body):                           # 17/02
    with _con(ctx) as con:
        p = _pride_de(con, ctx.nombre)
        if not p or not _es(p['lider'], ctx.nombre):  # SUPUESTO: solo el MASTER
            _aviso(ctx, 'Solo el MASTER puede disolver el Pride.')
            ctx.push(0x17, 0x03, _pad(b'\x01')); return
        fecha = p.get('disol_fecha') or _fecha(corta=True)
        if not p.get('disolver_en'):
            con.execute('UPDATE prides SET disolver_en=?, disol_fecha=? WHERE id=?',
                        (time.time() + ESPERA_DISOLUCION, fecha, p['id'])); con.commit()
    ctx.push(0x17, 0x03, _pad(b'\0' + bytes([ESPERA_DISOLUCION // 60]) + La(fecha)))
    _ev(ctx, ev='disolver', id=p['id'])

def h_buscar(ctx, body):                             # 17/04 (sin distinguir mayusculas: VERIFICADO)
    texto, _ = _rd_lu(body, 0)
    with _con(ctx) as con:
        rows = _q(con, "SELECT * FROM prides WHERE nombre LIKE ? ESCAPE '\\' ORDER BY id LIMIT 12",
                  ('%' + texto.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%',))
        rows = [{**dict(p), 'lider_nick': _nick(con, p['lider'])} for p in rows]
    out = b'\0' + bytes(4) + bytes([len(rows)])
    for p in rows:
        out += struct.pack('<I', p['id']) + Lu(p['nombre']) + Lu(p['lider_nick']) + Lu(p['intro'])
    ctx.push(0x17, 0x05, _pad(out))

def h_solicitar(ctx, body):                          # 17/0a
    pid = _u32(body)
    with _con(ctx) as con:
        p = _pride(con, pid)
        if not p or _pride_de(con, ctx.nombre) or p.get('disolver_en'):
            ctx.push(0x17, 0x0b, _pad(b'\x01')); return     # SUPUESTO: error
        fecha = _fecha()
        con.execute('INSERT OR REPLACE INTO pride_solicitudes VALUES (?,?,?)', (pid, ctx.nombre, fecha)); con.commit()
        aviso = _pad(b'\0\x01' + _solicitante(con, ctx.nombre, fecha))
        destinos = [p['lider']] + _subs(con, pid)          # subs: SUPUESTO
    ctx.push(0x17, 0x0b, _pad(b'\0' + struct.pack('<I', pid) + Lu(p['nombre'])))
    if ctx.push_a:
        for d in destinos:
            ctx.push_a(d, 0x17, 0x39, aviso)
    _ev(ctx, ev='solicitar', id=pid)

def h_solicitudes(ctx, body):                        # 17/10 (16x00 si no tiene pride: VERIFICADO)
    with _con(ctx) as con:
        p = _pride_de(con, ctx.nombre)
        if not p:
            ctx.push(0x17, 0x11, bytes(16)); return
        rows = _q(con, 'SELECT * FROM pride_solicitudes WHERE pride_id=? ORDER BY fecha', (p['id'],)) \
            if p['rango'] in (RANGO_MASTER, RANGO_SUB) else []
        items = b''.join(_solicitante(con, r['cuenta'], r['fecha']) for r in rows)
        out = _pad(b'\0' + bytes([len(rows)]) + items + _cola(con, p, ctx.nombre))
    ctx.push(0x17, 0x11, out)

def h_aceptar(ctx, body):                            # 17/0e  [La id][Lu nick][u8 1 acepta / 0 rechaza]
    uid, o = _rd_la(body, 0)
    nick, o = _rd_lu(body, o)
    acepta = body[o] if o < len(body) else 1
    with _con(ctx) as con:
        p = _pride_de(con, ctx.nombre)
        ok = (p and p['rango'] in (RANGO_MASTER, RANGO_SUB) and
              con.execute('SELECT 1 FROM pride_solicitudes WHERE pride_id=? AND cuenta=? COLLATE NOCASE',
                          (p['id'], uid)).fetchone())
        if not ok:
            ctx.push(0x17, 0x0f, _pad(b'\x01')); return      # SUPUESTO: error
        con.execute('DELETE FROM pride_solicitudes WHERE pride_id=? AND cuenta=? COLLATE NOCASE', (p['id'], uid))
        if acepta == 1:
            if _pride_de(con, uid):
                con.commit(); ctx.push(0x17, 0x0f, _pad(b'\x01')); return
            con.execute('DELETE FROM pride_solicitudes WHERE cuenta=? COLLATE NOCASE', (uid,))
            con.execute('INSERT INTO pride_miembros VALUES (?,?,?,?)', (p['id'], uid, RANGO_MIEMBRO, time.time()))
        con.commit()
        nivel = _nivel(con, uid)
    # VERIFICADO: aceptar [01][00], rechazar [00][00]; al que decide Y al solicitante
    out = _pad(b'\0' + La(uid) + Lu(nick or uid) + bytes([1 if acepta == 1 else 0]) + b'\0'
               + struct.pack('<I', p['id']) + bytes([nivel]) + Lu(p['nombre']))
    ctx.push(0x17, 0x0f, out)
    if ctx.push_a:
        ctx.push_a(uid, 0x17, 0x0f, out)
    _ev(ctx, ev='aceptar', id=p['id'], cuenta=uid, acepta=acepta)

def h_miembros(ctx, body):                           # 17/1e
    with _con(ctx) as con:
        out = cuerpo_miembros(con, ctx.nombre)
    ctx.push(0x17, 0x1f, out)

def h_info_miembros(ctx, body):                      # 17/34
    with _con(ctx) as con:
        p = _pride(con, _u32(body)) if len(body) >= 4 and _u32(body) else None
        p = p or _pride_de(con, ctx.nombre)
        if not p:
            ctx.push(0x17, 0x35, bytes(16)); return
        ms = _miembros(con, p['id'])
        nivel = _nivel(con, ctx.nombre)
        lider, nicks = _nick(con, p['lider']), [_nick(con, m['cuenta']) for m in ms]
    b = (b'\0' + struct.pack('<I', p['id']) + bytes([nivel]) + struct.pack('<I', p['id']) + Lu(p['nombre'])
         + Lu(lider) + bytes([len(ms)]) + La(p['marca']) + b'\0\0' + Lu(p['intro']) + bytes(75))
    b += bytes([len(ms)]) + b''.join(La(m['cuenta']) + Lu(n) for m, n in zip(ms, nicks))
    ctx.push(0x17, 0x35, _pad(b))

def h_ceder(ctx, body):                              # 17/20 [La nuevo MASTER] -> 17/21 (VERIFICADO GUION2)
    uid, _ = _rd_la(body, 0)
    with _con(ctx) as con:
        p = _pride_de(con, ctx.nombre)
        m = _pride_de(con, uid)
        if not p or not _es(p['lider'], ctx.nombre) or not m or m['id'] != p['id'] or _es(uid, ctx.nombre):
            ctx.push(0x17, 0x21, _pad(b'\x01')); return      # SUPUESTO: error
        uid = m['cuenta']
        con.execute('UPDATE pride_miembros SET rango=? WHERE cuenta=? COLLATE NOCASE', (RANGO_MIEMBRO, ctx.nombre))
        con.execute('UPDATE pride_miembros SET rango=? WHERE cuenta=? COLLATE NOCASE', (RANGO_MASTER, uid))
        con.execute('UPDATE prides SET lider=? WHERE id=?', (uid, p['id']))
        con.commit()
        nick = _nick(con, uid)
    ctx.push(0x17, 0x21, _pad(b'\0' + Lu(nick) + struct.pack('<I', p['id']) + b'\x01'))
    _ev(ctx, ev='ceder_master', id=p['id'], a=uid)

def h_expulsar(ctx, body):                           # 17/22 [La id] -> 17/23 (VERIFICADO GUION2)
    uid, _ = _rd_la(body, 0)
    with _con(ctx) as con:
        p = _pride_de(con, ctx.nombre)
        m = _pride_de(con, uid)
        if not p or not m or m['id'] != p['id']:
            ctx.push(0x17, 0x23, _pad(b'\x01')); return      # SUPUESTO: error
        uid = m['cuenta']
        if _es(uid, ctx.nombre):                     # SUPUESTO: expulsarse a uno mismo = salir
            if _es(p['lider'], ctx.nombre):
                _aviso(ctx, 'El MASTER no puede salir: cede el MASTER o disuelve el Pride.')
                ctx.push(0x17, 0x23, _pad(b'\x01')); return
            salir(con, uid)
        elif _es(p['lider'], ctx.nombre):
            expulsar(con, ctx.nombre, uid)
        else:                                        # SUPUESTO: solo el MASTER expulsa
            _aviso(ctx, 'Solo el MASTER puede expulsar miembros.')
            ctx.push(0x17, 0x23, _pad(b'\x01')); return
        nick = _nick(con, uid)
    ctx.push(0x17, 0x23, _pad(b'\0' + La(uid) + Lu(nick) + b'\0' + struct.pack('<I', p['id']) + b'\x01' + Lu(p['nombre'])))
    _ev(ctx, ev='expulsar', id=p['id'], cuenta=uid)

def h_submaster(ctx, body):                          # 1a/30 [u8 1 dar / 0 quitar][La id] (VERIFICADO GUION2)
    dar = body[0] if body else 0
    uid, _ = _rd_la(body, 1)
    avisos = []
    with _con(ctx) as con:
        p = _pride_de(con, ctx.nombre)
        m = _pride_de(con, uid)
        if not p or not _es(p['lider'], ctx.nombre):
            avisos.append((None, 'Solo el MASTER puede nombrar SUB-MASTER.'))           # SUPUESTO
        elif not m or m['id'] != p['id'] or _es(m['cuenta'], ctx.nombre):
            avisos.append((None, f'{uid} no es miembro de tu Pride.'))                  # SUPUESTO
        else:
            uid = m['cuenta']
            subs = _subs(con, p['id'])
            if dar == 1:
                if m['rango'] == RANGO_SUB:
                    avisos.append((None, f'{uid} ya es SUB-MASTER del Pride ({len(subs)}/{MAX_SUB}).'))   # SUPUESTO
                elif len(subs) >= MAX_SUB:
                    avisos.append((None, f'El Pride ya tiene {MAX_SUB} SUB-MASTER ({len(subs)}/{MAX_SUB}).'))  # SUPUESTO
                else:
                    con.execute('UPDATE pride_miembros SET rango=? WHERE cuenta=? COLLATE NOCASE', (RANGO_SUB, uid))
                    con.commit()
                    avisos.append((None, f'{uid} ahora es SUB-MASTER del Pride ({len(subs) + 1}/{MAX_SUB}).'))
                    avisos.append((uid, 'Ahora eres SUB-MASTER del Pride: puedes aceptar y rechazar solicitudes.'))
            else:
                if m['rango'] != RANGO_SUB:
                    avisos.append((None, f'{uid} no es SUB-MASTER del Pride ({len(subs)}/{MAX_SUB}).'))     # SUPUESTO
                else:
                    con.execute('UPDATE pride_miembros SET rango=? WHERE cuenta=? COLLATE NOCASE', (RANGO_MIEMBRO, uid))
                    con.commit()
                    avisos.append((None, f'{uid} ya no es SUB-MASTER del Pride ({len(subs) - 1}/{MAX_SUB}).'))
                    avisos.append((uid, 'Ya no eres SUB-MASTER del Pride.'))
        lista = cuerpo_miembros(con, ctx.nombre)
    for dest, texto in avisos:
        if dest is None: _aviso(ctx, texto)
        else: _aviso_a(ctx, dest, texto)
    ctx.push(0x17, 0x1f, lista)                      # VERIFICADO: la lista refrescada va al que actua
    _ev(ctx, ev='submaster', cuenta=uid, dar=dar)

def comando(ctx, texto):
    """!submaster ID / !quitarsub ID en el chat: el boton para nombrar SUB-MASTER es del d3d9.dll del Veterano, que
    en local no se usa. Llama al mismo manejador que 1a/30. True si era un comando."""
    partes = texto.split()
    cmd = partes[0][1:].lower() if partes and partes[0][:1] in ('!', '/') else ''
    if cmd not in ('submaster', 'quitarsub'):
        return False
    if len(partes) != 2 or not 1 <= len(partes[1].encode('latin1', 'ignore')) <= 51:
        _aviso(ctx, 'Pride: !submaster CUENTA (nombrar) o !quitarsub CUENTA (quitar).')
    else:
        with _con(ctx) as con:                       # se puede escribir la cuenta o el apodo
            m = next((m for m in _miembros(con, (_pride_de(con, ctx.nombre) or {'id': 0})['id'])
                      if partes[1].lower() in (m['cuenta'].lower(), _nick(con, m['cuenta']).lower())), None)
        uid = (m['cuenta'] if m else partes[1]).encode('latin1', 'ignore')
        h_submaster(ctx, bytes([1 if cmd == 'submaster' else 0, len(uid)]) + uid)
    return True

def h_conectados(ctx, body):                         # 17/40
    on = {n.lower() for n in (ctx.conectados() if ctx.conectados else [ctx.nombre])}
    with _con(ctx) as con:
        p = _pride_de(con, ctx.nombre)
        ms = [m['cuenta'] for m in _miembros(con, p['id'])] if p else []
    ids = [m for m in ms if m.lower() in on]
    ctx.push(0x17, 0x41, _pad(b'\0' + bytes([len(ids)]) + b''.join(La(i) for i in ids)))

# CADENA DE PRIDE. El juego reparte a los miembros CONECTADOS en filas de 5, 8, 10, 12 y 15 (cshell+0x3813f0): las
# primeras 5 plazas son grado 4 y las siguientes 3, 2 y 1. Con 5 o menos no hay grado (OFF) y con mas de 35 todos "Bingo".
FILAS_CADENA = ((5, 4), (8, 3), (10, 2), (12, 1))
CADENA_OFF, CADENA_BINGO, CADENA_MAX = 0, 100, 50

def _en_cadena(ctx, con):
    """Miembros conectados, de la ultima plaza del juego a la primera (SUPUESTO: quien entro antes tiene mejor grado)."""
    p = _pride_de(con, ctx.nombre)
    mios = {m['cuenta'].lower() for m in _miembros(con, p['id'])} if p else set()
    return [n for n in (ctx.conectados() if ctx.conectados else [ctx.nombre]) if n.lower() in mios][:CADENA_MAX]

def grado_cadena(puesto, total):
    """`puesto` desde 0 en el orden en que los pinta el juego."""
    if total <= 5: return CADENA_OFF
    if total > 35: return CADENA_BINGO
    for plazas, grado in FILAS_CADENA:
        if puesto < plazas: return grado
        puesto -= plazas
    return CADENA_OFF

def h_cadena(ctx, body):                             # 17/48 -> [0][n] x [La cuenta][Lu nick][orden u32, de mayor a menor]
    with _con(ctx) as con:
        filas = [La(n) + Lu(_nick(con, n)) + struct.pack('<I', i) for i, n in enumerate(_en_cadena(ctx, con))]
    ctx.push(0x17, 0x49, _pad(b'\0' + bytes([len(filas)]) + b''.join(filas)))

def h_mi_cadena(ctx, body):                          # 17/46 -> [0][?][grado][conectados]
    with _con(ctx) as con:
        ms = [n.lower() for n in _en_cadena(ctx, con)]
    yo = ctx.nombre.lower()
    grado = grado_cadena(len(ms) - 1 - ms.index(yo), len(ms)) if yo in ms else CADENA_OFF
    ctx.push(0x17, 0x47, _pad(bytes([0, 0, grado, len(ms)])))

def h_intro(ctx, body):                              # 17/12
    intro, o = _rd_lu(body, 0)
    aviso, _ = _rd_lu(body, o)
    with _con(ctx) as con:
        p = _pride_de(con, ctx.nombre)
        if p and p['rango'] == RANGO_MASTER:
            con.execute('UPDATE prides SET intro=?, aviso=? WHERE id=?', (intro, aviso, p['id'])); con.commit()
        else:
            intro = p['intro'] if p else ''
    ctx.push(0x17, 0x13, _pad(b'\0' + Lu(intro)))

def h_17_14(ctx, body):                              # 17/14 -> 17/15 + 17/19 (sentido DESCONOCIDO)
    ctx.push(0x17, 0x15, bytes(16))
    ctx.push(0x17, 0x19, _pad(b'\0' + struct.pack('<I', _u32(body))))

def h_17_32(ctx, body):                              # aviso sin respuesta (VERIFICADO: no hubo respuesta)
    pass

def h_marca(ctx, body):                              # 14/86
    marca, _ = _rd_la(body, 4)
    marca = ''.join(c for c in marca if c.isdigit())[:12]
    with _con(ctx) as con:
        p = _pride_de(con, ctx.nombre)
        if not p or p['rango'] != RANGO_MASTER or len(marca) != 12:
            # SUPUESTO: no hay un rechazo grabado. Con algo distinto de 0 el juego no da la marca por puesta.
            ctx.push(0x14, 0x87, _pad(b'\x01\x01'))
            _aviso(ctx, 'Solo el MASTER puede registrar la marca del Pride.')
            return
        con.execute('UPDATE prides SET marca=? WHERE id=?', (marca, p['id'])); con.commit()
    ctx.push(0x14, 0x87, bytes(16))

def h_buscar_jugador(ctx, body):                     # 13/1c
    nick, _ = _rd_lu(body, 0)
    with _con(ctx) as con:
        c = _cuenta(con, nick)
        if not c and 'apodo' in {x[1] for x in con.execute('PRAGMA table_info(cuentas)')}:
            r = con.execute('SELECT nombre FROM cuentas WHERE apodo=? COLLATE NOCASE', (nick,)).fetchone()
            c = _cuenta(con, r[0]) if r else None       # buscado por el APODO (Change Call Sign)
    on = {n.lower(): n for n in (ctx.conectados() if ctx.conectados else [])}
    real = (c['nombre'] if c else None) or on.get(nick.lower())
    visto = (c.get('apodo') if c else None) or real
    ya_amigo = False
    if real:
        with _con(ctx) as con:
            try:
                ya_amigo = con.execute('SELECT 1 FROM amigos WHERE cuenta=? COLLATE NOCASE AND amigo=? COLLATE NOCASE',
                                       (ctx.nombre, real)).fetchone() is not None
            except sqlite3.OperationalError:            # la tabla la crea el servicio de amigos
                pass
    # Encontrado: VERIFICADO. 13/1d = 00 [Lu nombre que se ve][La cuenta] (real PERFILES 02:26:35:
    # "ApodoA01" -> ApodoA01 / CuentaA01). No encontrado: SUPUESTO [01].
    ctx.push(0x13, 0x1d, _pad(b'\0' + Lu(visto) + La(real)) if real else _pad(b'\x01'))
    if ya_amigo:
        # El juego solo busca asi al AGREGAR (los susurros no pasan por aqui) y, si ya es amigo, no dice nada.
        _aviso(ctx, f'{visto} ya está en tu lista de amigos.')


OPS = {
    (0x17, 0x4e): _ceros(0x4f),
    (0x17, 0x30): h_info_mio,
    (0x17, 0x00): h_crear,
    (0x17, 0x02): h_disolver,
    (0x17, 0x04): h_buscar,
    (0x17, 0x06): h_ver,
    (0x17, 0x0a): h_solicitar,
    (0x17, 0x10): h_solicitudes,
    (0x17, 0x0e): h_aceptar,
    (0x17, 0x1e): h_miembros,
    (0x17, 0x34): h_info_miembros,
    (0x17, 0x20): h_ceder,
    (0x17, 0x22): h_expulsar,
    (0x1a, 0x30): h_submaster,
    (0x17, 0x40): h_conectados,
    (0x17, 0x12): h_intro,
    (0x17, 0x14): h_17_14,
    (0x17, 0x3e): _ceros(0x3f),
    (0x17, 0x48): h_cadena,
    (0x17, 0x46): h_mi_cadena,
    (0x17, 0x32): h_17_32,
    (0x14, 0x86): h_marca,
    (0x13, 0x1c): h_buscar_jugador,
}
