"""INVENTARIO / EQUIPO / TIENDA / COMPRAS / PAQUETES / CAJA 0x4270  (servidor principal 39702).

Modulo con estado propio en la base SQLite comun (interfaz de modulos_ctx.py).
Protocolo documentado en protocolo/inventario_tienda.md (byte a byte, con niveles de confianza).

API PUBLICA (para otros modulos; reciben la conexion sqlite `con`, NO toman ctx.lock: si hay
concurrencia, el que llama debe tener el lock tomado):
    agregar(con, nombre, codigo, dias)      -> dict(uid, codigo, caducidad, dias, items=[...])
    monedas(con, nombre)                    -> dict(gp, millaje, saldo, puntos, campo17, dinero, nivel)
    cobrar(con, nombre, moneda, monto)      -> bool   (moneda 'saldo' | 'gp' | 'millaje')
    empujar_cambios(ctx)                    -> empuja 14/31, 14/8b, 14/37, 14/35 (toma ctx.lock: llamar SIN el lock)
    empujar_nuevo(ctx, item, origen=0)      -> 14/05 de un item recien agregado (solo codigos >= 30000; SIN el lock)
    cuerpo_14_05(con, nombre, item, origen=2) -> cuerpo de "item nuevo + monedas" (para regalos.py)
    aplicar_monedas_13_35(body, con, nombre) -> 13/35 con millaje/saldo reales (para el perfil del login)

Monedas (ver inventario_tienda.md §5):
    gp       = cuentas.experiencia (13/35 off 26, 14/1d off 1; sube con partidas, el pride se paga de aqui)
    millaje  = inv_monedas.millaje = WC (moneda 4; 13/35 off 30, 14/1d off 5): paga las compras con
               moneda 4 SIN bonus, y recibe +int(precio*0.03) de cada compra con Cash      VERIFICADO
    saldo    = inv_monedas.saldo = Cash (moneda 1; 13/35 off 34, 14/1d off 9)            VERIFICADO
    puntos   = cuentas.puntos      (14/1d off 13; 16/33 off 9)                                  PROBABLE
    dinero   = cuentas.dinero      (5.000.000 constante, 14/1d off 21)                          valor VERIFICADO
    nivel    = cuentas.nivel       (0x3d, 14/1d off 25)                                         valor VERIFICADO

SUPUESTOS (no grabados en el servidor online):
  * Error de compra: 14/05 con resultado != 0 (1 = saldo insuficiente, 2 = articulo/opcion no existe)
    y el resto en cero, mas un aviso de sistema. El codigo real es DESCONOCIDO.
  * (VERIFICADO en GUION2) Comprar algo que ya se tiene: caducidad_vieja + dias y dias = suma;
    paquete: UN solo 14/05 con el codigo del paquete. SUPUESTO: si ya habia caducado, ahora + dias.
  * Comprar/recibir algo que ya se tiene: se EXTIENDE la caducidad (max(caducidad, ahora) + dias)
    o se SUMA la cantidad. DESCONOCIDO en el online.
  * Paquetes: el contenido no viaja por red. Tabla inv_paquetes editable (valores PROBABLES).
  * Caja 0x4270: premio aleatorio de inv_caja_premios (solo se vio 0x3e91 x1 dia). El premio va al
    buzon con regalos.crear_regalo(...) si existe ese modulo; si no, directo al inventario.
    Byte 15 de 14/23 = cajas abiertas antes (supuesto), u32 600 en 14/23 copiado (DESCONOCIDO).
"""
import datetime
import hashlib
import json
import random
import struct
from pathlib import Path

from modulos_ctx import cuerpo16

BASE = 2_000_000_000                 # uid = BASE + codigo (VERIFICADO)
PERM = '20991231235959'              # caducidad de los permanentes
CODIGO_PERSONAJE = 30000             # codigos >= 30000 van a la lista 14/37 + ranuras 14/35
CAJA = 0x4270
ORDEN_BASE = 1_000_000               # bloque 0x2742..0x2750 siempre al final de 14/31
MAX_TROZO_3F = 3952                  # mayor cuerpo 14/3f visto

_DATOS = Path(__file__).resolve().parent / 'datos_estaticos' / 'catalogo_14_3f.json'
_catalogo = None

# ----------------------------------------------------------------- reloj (UTC, como el online)

def _ahora():
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


def _fmt(dt):
    return dt.strftime('%Y%m%d%H%M%S')


def _parse_fecha(s):
    try:
        return datetime.datetime.strptime(s, '%Y%m%d%H%M%S')
    except Exception:
        return None


# ----------------------------------------------------------------- tablas

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS inv_monedas (
    nombre   TEXT PRIMARY KEY,
    millaje  INTEGER NOT NULL DEFAULT 1000000,
    saldo    INTEGER NOT NULL DEFAULT 1000000,
    campo17  INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS inv_items (
    nombre      TEXT NOT NULL,
    codigo      INTEGER NOT NULL,
    lista       TEXT NOT NULL,              -- 'general' (14/31) | 'personaje' (14/37)
    caducidad   TEXT NOT NULL,              -- YYYYMMDDhhmmss UTC, PERM, o '' (consumible sin fecha)
    dias        INTEGER NOT NULL,           -- u16 de la entrada: dias, cantidad o 0xffff
    es_cantidad INTEGER NOT NULL DEFAULT 0,
    flag        INTEGER NOT NULL DEFAULT 0,
    orden       INTEGER NOT NULL,
    adquirido   TEXT,
    PRIMARY KEY (nombre, codigo)
);
CREATE TABLE IF NOT EXISTS inv_sets (
    nombre TEXT NOT NULL,
    idx    INTEGER NOT NULL,
    datos  BLOB NOT NULL,                   -- los 88 bytes tal cual llegan en 14/14
    PRIMARY KEY (nombre, idx)
);
CREATE TABLE IF NOT EXISTS inv_ranuras (
    nombre TEXT NOT NULL,
    idx    INTEGER NOT NULL,
    codigo INTEGER NOT NULL,
    estado INTEGER NOT NULL DEFAULT 0,
    codigo2 INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (nombre, idx)
);
CREATE TABLE IF NOT EXISTS inv_paquetes (
    paquete INTEGER NOT NULL,
    codigo  INTEGER NOT NULL,
    dias    INTEGER NOT NULL,
    nota    TEXT
);
CREATE TABLE IF NOT EXISTS inv_cajas (
    nombre   TEXT PRIMARY KEY,
    abiertas INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS inv_cajas_cnt (      -- cajas abiertas por jugador Y por tipo de caja
    nombre   TEXT NOT NULL,
    caja     INTEGER NOT NULL,
    abiertas INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (nombre, caja)
);
CREATE TABLE IF NOT EXISTS inv_caja_premios (
    caja   INTEGER NOT NULL,
    premio INTEGER NOT NULL,
    dias   INTEGER NOT NULL,
    peso   INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS inv_mejoras (        -- mejoras puestas en las armas (mira, laser...)
    nombre TEXT NOT NULL, codigo INTEGER NOT NULL, casilla INTEGER NOT NULL, mejora INTEGER NOT NULL,
    PRIMARY KEY (nombre, codigo, casilla)
);
CREATE TABLE IF NOT EXISTS inv_caducados (      -- lo que se quito por caducar (copia, por si hay que devolverlo)
    nombre TEXT NOT NULL, codigo INTEGER NOT NULL, caducidad TEXT, cuando TEXT
);
CREATE TABLE IF NOT EXISTS inv_oferta (         -- ONE A DAY: unidades vendidas por dia y opcion (1 Gold, 2 Cash)
  dia TEXT NOT NULL, opcion INTEGER NOT NULL, vendidas INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (dia, opcion));
CREATE TABLE IF NOT EXISTS inv_compras (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT, codigo INTEGER, dias INTEGER, precio INTEGER, resultado INTEGER, cuando TEXT
);
"""

# Paquetes deducidos (PROBABLE). Editables en la tabla inv_paquetes.
_PAQUETES_INICIALES = [
    (0x3735, c, 30, 'PROBABLE: regalo 0x3735 entro como estos 3 (GUION 21:05:37)') for c in (0x2f76, 0x4e3a, 0x5232)
] + [
    (p, c, 30, 'PROBABLE: compra de 9900 fuera de captura dio estos 11 items; el paquete es 0x36e9 o 0x3708')
    for p in (0x36e9, 0x3708)
    for c in (0x0c07, 0x1d52, 0x0bee, 0x233f, 0x272b, 0x2afc, 0x2f02, 0x2330, 0x2333, 0x2335, 0x7534)
]
# Premios vistos (caja, premio, dias, peso). GUION: 0x4270 -> 0x3e91 1 dia; GUION2: 0x45f0 -> 0x7d23 7 dias.
# SUPUESTO que sean los unicos premios posibles de cada caja.
_PREMIOS_CAJA = [(CAJA, 0x3e91, 1, 1), (0x45f0, 0x7d23, 7, 1)]
# u32 de 14/23 off 16: 600 en 0x4270 (GUION), 200 en 0x45f0 (GUION2). Significado DESCONOCIDO.
_CAJA_U32 = {CAJA: 600, 0x45f0: 200}

# Kit de cuenta nueva = estado de CuentaA01 sin compras (13 logins identicos). VERIFICADO.
_KIT_GENERAL = ([(c, PERM, 1, 0, 0) for c in (0x03e9, 0x07d1, 0x0bb9, 0x2329)]
                + [(CAJA, '', 3, 1, 0)])
_KIT_BASE = ([(c, PERM, 1, 0, 1) for c in range(0x2742, 0x274c)]
             + [(c, PERM, 1, 0, 0) for c in (0x274d, 0x274e, 0x274f, 0x2750)])
_KIT_PERSONAJE = [(0x7535, PERM, 0xffff), (0x7536, PERM, 0xffff)]
_BASICOS = {f[0] for f in _KIT_GENERAL + _KIT_BASE + _KIT_PERSONAJE} - {CAJA}      # no se pueden tirar
_KIT_RANURAS = [(1, 0x7535, 2, 0x7535), (2, 0x7536, 1, 0x7536)]


def crear_tablas(con):
    import cuentas_db
    con.executescript(cuentas_db._ESQUEMA)          # mismo esquema de cuentas_db (no se modifica)
    cols = {r[1] for r in con.execute('PRAGMA table_info(cuentas)')}
    if 'puntos' not in cols:                         # igual que cuentas_db.Cuentas.__init__
        con.execute('ALTER TABLE cuentas ADD COLUMN puntos INTEGER NOT NULL DEFAULT 0')
    con.executescript(_ESQUEMA)
    if 'partes' not in {r[1] for r in con.execute('PRAGMA table_info(inv_ranuras)')}:
        # ropa equipada en el personaje: los 28 bytes finales de la ranura en 14/38 / 14/35 (7 uids u32)
        con.execute('ALTER TABLE inv_ranuras ADD COLUMN partes BLOB')
    if con.execute('SELECT COUNT(*) FROM inv_paquetes').fetchone()[0] == 0:
        con.executemany('INSERT INTO inv_paquetes VALUES (?,?,?,?)', _PAQUETES_INICIALES)
    cargar_paquetes_cliente(con)


_PAQUETES_JSON = Path(__file__).resolve().parent / 'datos_estaticos' / 'paquetes.json'


def cargar_paquetes_cliente(con):
    """TABLA REAL DE PAQUETES del cliente (wolf.xfs: Root/wt_attributes/setitemdata.dat, 528
    paquetes; ver protocolo/xfs_formato.md). Reemplaza los paquetes PROBABLES deducidos de la red
    (0x3735 coincide; 0x36e9 = Majestic Package con 11; 0x3708 tenia solo 6). Los paquetes que
    se hayan editado a mano (nota sin 'PROBABLE'/'CLIENTE') no se tocan."""
    if not _PAQUETES_JSON.exists():
        return
    d = json.loads(_PAQUETES_JSON.read_text(encoding='utf-8'))
    nombres = d.get('nombres', {})
    con.execute("DELETE FROM inv_paquetes WHERE nota LIKE 'PROBABLE%' OR nota LIKE 'CLIENTE%'")
    propios = {r[0] for r in con.execute('SELECT DISTINCT paquete FROM inv_paquetes')}
    filas = [(int(p), int(c), int(v), 'CLIENTE setitemdata.dat: ' + str(nombres.get(p, '')))
             for p, cont in d.get('paquetes', {}).items() if int(p) not in propios
             for c, v in cont]
    con.executemany('INSERT INTO inv_paquetes VALUES (?,?,?,?)', filas)
    # Arreglo: consumibles con cantidad absurda por el error de arriba (caja con 65.533):
    # se dejan como el kit inicial + 1 del regalo (3 + 1) menos las cajas ya abiertas.
    for r in con.execute('SELECT nombre, codigo, dias FROM inv_items WHERE es_cantidad=1 AND dias>=60000').fetchall():
        ab = con.execute('SELECT abiertas FROM inv_cajas WHERE nombre=?', (r[0],)).fetchone()
        con.execute('UPDATE inv_items SET dias=? WHERE nombre=? AND codigo=?',
                    (max(1, 4 - (ab[0] if ab else 0)), r[0], r[1]))
    # Arreglo: paquetes comprados ANTES de tener la tabla quedaron como un solo articulo
    # (p. ej. 0x36f1 "One day Weapon Set" de CuentaA01): se abren en su contenido.
    paq = {r[0] for r in con.execute('SELECT DISTINCT paquete FROM inv_paquetes')}
    for r in con.execute('SELECT nombre, codigo FROM inv_items').fetchall():
        if r[1] in paq:
            con.execute('DELETE FROM inv_items WHERE nombre=? AND codigo=?', (r[0], r[1]))
            agregar(con, r[0], r[1], 0)
    for caja, premio, dias, peso in _PREMIOS_CAJA:          # premios nuevos (sin pisar lo editado)
        if not con.execute('SELECT 1 FROM inv_caja_premios WHERE caja=?', (caja,)).fetchone():
            con.execute('INSERT INTO inv_caja_premios VALUES (?,?,?,?)', (caja, premio, dias, peso))
    # migracion: el contador viejo (uno por jugador) era el de la caja 0x4270
    con.execute('INSERT OR IGNORE INTO inv_cajas_cnt (nombre, caja, abiertas) SELECT nombre, ?, abiertas FROM inv_cajas', (CAJA,))
    con.commit()


# ----------------------------------------------------------------- catalogo (estatico)

_propia = None


def tienda_propia():
    """tienda_propia.json: lo que vendemos nosotros y el real no (el kit de mejora). {codigo: [[unidades, precio Cash]]}"""
    global _propia
    if _propia is None:
        try:
            d = json.loads((Path(__file__).resolve().parent / 'tienda_propia.json').read_text(encoding='utf-8'))
            _propia = {int(k): v for k, v in d.items() if k.isdigit()}
        except (OSError, ValueError):
            _propia = {}
    return _propia


def version_precios():
    """El juego guarda los precios en IP_KSG.dat con la version que llega en 14/3f y en 14/41: si no cambia, no los vuelve
    a pedir (leido del cliente, 0x252860). Real: 0x10 y 0x11. Con articulos propios la version sale de su contenido."""
    p = tienda_propia()
    return 0x1000000 + int(hashlib.md5(json.dumps(sorted(p.items())).encode()).hexdigest()[:5], 16) if p else 0x10


def catalogo():
    global _catalogo
    if _catalogo is None:
        d = json.loads(_DATOS.read_text(encoding='utf-8'))
        _catalogo = dict(articulos={int(k): v for k, v in d['articulos'].items()},
                         grabadas={g['md5']: g['respuestas_hex'] for g in d['grabadas']})
        for c, ops in tienda_propia().items():
            _catalogo['articulos'][c] = {'flag': 129, 'opciones': [[1, precio, n] for n, precio in ops]}
    return _catalogo


_mejoras = None


def mejoras_de_armas():
    """datos_estaticos/mejoras_armas.json (lo genera extraer_datos.py desde el juego)."""
    global _mejoras
    if _mejoras is None:
        try:
            _mejoras = json.loads((_DATOS.parent / 'mejoras_armas.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _mejoras = {'armas': {}, 'mejoras': {}}
    return _mejoras


# ---- ONE A DAY (la oferta del dia). En el Veterano sale siempre agotada (14/2d con el 30001 y 0 unidades en todas las
# grabaciones); el formato se leyo del juego y los articulos y precios salen de sus datos (oneadayshop.dat y shopdata.dat).
OFERTA_DIAS = 30             # SUPUESTO: los datos no dicen la duracion; el precio es ~3/4 del de 30 dias del catalogo
OFERTA_UNIDADES = 20         # SUPUESTO: unidades al dia de cada opcion, para todo el servidor
_oferta = None


def oferta_de_hoy():
    """(codigo, precio en Gold, precio en Cash, milisegundos que le quedan) o None si faltan los datos. Se sortea por
    fecha: todo el dia sale la misma aunque se reinicie el servidor."""
    global _oferta
    if _oferta is None:
        try:
            _oferta = json.loads((_DATOS.parent / 'oferta_del_dia.json').read_text(encoding='utf-8'))['articulos']
        except (OSError, ValueError, KeyError):
            _oferta = {}
    ya = datetime.datetime.now()
    filas = _oferta.get(str(ya.day))
    if not filas:
        return None
    c, _peso, gold, cash = random.Random(ya.date().isoformat()).choices(filas, weights=[f[1] for f in filas])[0]
    fin = datetime.datetime.combine(ya.date() + datetime.timedelta(days=1), datetime.time())
    return c, gold, cash, int((fin - ya).total_seconds() * 1000)


def _oferta_quedan(con, opcion):
    r = con.execute('SELECT vendidas FROM inv_oferta WHERE dia=? AND opcion=?',
                    (datetime.date.today().isoformat(), opcion)).fetchone()
    return max(0, OFERTA_UNIDADES - (r[0] if r else 0))


_ARTICULOS_JSON = Path(__file__).resolve().parent / 'datos_estaticos' / 'articulos.json'
_articulos = None


def _articulo(codigo):
    global _articulos
    if _articulos is None:
        try:
            _articulos = {int(k): v for k, v in json.loads(_ARTICULOS_JSON.read_text(encoding='utf-8'))['articulos'].items()}
        except Exception:
            _articulos = {}
    return _articulos.get(codigo) or {}


def _grupo(codigo):
    return _articulo(codigo).get('grupo')


def es_caja(codigo):
    return codigo == CAJA or _grupo(codigo) == 'caja'


def es_cantidad(codigo):
    """Consumible por unidades: la caja, o si el catalogo ofrece 10/50/100 (PROBABLE)."""
    if codigo == CAJA or codigo in _KITS_MEJORA:
        return True
    art = catalogo()['articulos'].get(codigo)
    if art and any(o[2] in (10, 50, 100) for o in art['opciones']):
        return True
    # Medical Kit / Steam Pack (Gold) no estan en el catalogo grabado el 18/11, pero el real los da POR UNIDADES:
    # COMPRAS 23:48:16/18 -> 14/05 con 2099, 50 unidades y la marca de cantidad (VERIFICADO).
    nom = (_articulo(codigo) or {}).get('nombre') or ''
    return nom.startswith(('Medical Kit', 'Steam Pack'))


# ----------------------------------------------------------------- cuenta / kit / monedas

def _asegurar(con, nombre):
    """Crea fila en cuentas (valores de cuentas_db) y el kit inicial si la cuenta es nueva aqui."""
    import cuentas_db
    if con.execute('SELECT 1 FROM cuentas WHERE nombre=?', (nombre,)).fetchone() is None:
        import time
        t = time.time()
        con.execute('INSERT INTO cuentas (nombre, experiencia, dinero, nivel, creada, ultima_vez) VALUES (?,?,?,?,?,?)',
                    (nombre, cuentas_db.exp_inicio(), cuentas_db.DINERO_INICIAL, cuentas_db.nivel_inicio(), t, t))
    _reponer_sets(con, nombre)
    if con.execute('SELECT 1 FROM inv_monedas WHERE nombre=?', (nombre,)).fetchone() is not None:
        return
    con.execute('INSERT INTO inv_monedas (nombre) VALUES (?)', (nombre,))
    if con.execute('SELECT 1 FROM inv_items WHERE nombre=?', (nombre,)).fetchone() is None:
        hoy = _fmt(_ahora())
        for i, (c, f, d, cant, fl) in enumerate(_KIT_GENERAL):
            con.execute('INSERT INTO inv_items VALUES (?,?,?,?,?,?,?,?,?)', (nombre, c, 'general', f, d, cant, fl, i + 1, hoy))
        for i, (c, f, d, cant, fl) in enumerate(_KIT_BASE):
            con.execute('INSERT INTO inv_items VALUES (?,?,?,?,?,?,?,?,?)', (nombre, c, 'general', f, d, cant, fl, ORDEN_BASE + i, hoy))
        for i, (c, f, d) in enumerate(_KIT_PERSONAJE):
            con.execute('INSERT INTO inv_items VALUES (?,?,?,?,?,?,?,?,?)', (nombre, c, 'personaje', f, d, 0, 0, i + 1, hoy))
    if con.execute('SELECT 1 FROM inv_ranuras WHERE nombre=?', (nombre,)).fetchone() is None:
        for idx, c, st, c2 in _KIT_RANURAS:
            con.execute('INSERT INTO inv_ranuras (nombre, idx, codigo, estado, codigo2) VALUES (?,?,?,?,?)', (nombre, idx, c, st, c2))
    _reponer_sets(con, nombre)
    con.commit()


def _reponer_sets(con, nombre):
    """Los 4 conjuntos de equipo: el que falte o este del todo vacio (sin armas ni personaje) vuelve al del kit.
    Pasaba (15/12) tras vaciar_inventario.py, que borra los conjuntos: la cuenta ya tenia monedas, el kit no se
    recreaba y el juego guardaba un conjunto vacio; en la partida quedaba con una sola arma."""
    hay = {r[0]: bytes(r[1]) for r in con.execute('SELECT idx, datos FROM inv_sets WHERE nombre=?', (nombre,))}
    for idx in range(4):
        if idx not in hay or not any(hay[idx]):
            s = dict(w=[(0x0bb9, 0), (0, 0), (0x03e9, 0)], c=[0] * 17, ch=0x07d1, last=0x0a if idx == 0 else 0)
            con.execute('INSERT OR REPLACE INTO inv_sets VALUES (?,?,?)', (nombre, idx, set_bytes(s)))
            con.commit()


def monedas(con, nombre):
    _asegurar(con, nombre)
    c = con.execute('SELECT * FROM cuentas WHERE nombre=?', (nombre,)).fetchone()
    m = con.execute('SELECT * FROM inv_monedas WHERE nombre=?', (nombre,)).fetchone()
    c = dict(c); m = dict(m)
    # moneda2 = 2o u32 de 1a/07. Un solo caso (A: 1.000.000, igual a millaje Y a saldo): se elige
    # 'saldo' por analogia con 14/05 (gp va seguido de saldo). SUPUESTO.
    return dict(gp=c['experiencia'], millaje=m['millaje'], saldo=m['saldo'], moneda2=m['saldo'],
                puntos=c.get('puntos', 0) or 0, campo17=m['campo17'], dinero=c['dinero'], nivel=c['nivel'])


def cobrar(con, nombre, moneda, monto):
    """Descuenta `monto` de 'saldo', 'millaje' o 'gp' (cuentas.experiencia). False si no alcanza."""
    monto = int(monto)
    if monto < 0:
        return False
    m = monedas(con, nombre)
    if moneda not in ('saldo', 'gp', 'millaje') or m[moneda] < monto:
        return False
    if moneda == 'gp':
        con.execute('UPDATE cuentas SET experiencia=experiencia-? WHERE nombre=?', (monto, nombre))
    else:
        con.execute('UPDATE inv_monedas SET %s=%s-? WHERE nombre=?' % (moneda, moneda), (monto, nombre))
    con.commit()
    return True


def bonificacion(con, nombre):
    """(% extra de GP, % extra de Gold, sin penalizacion por abandonar) segun los EX-Items sin caducar.
    Porcentajes de la descripcion del propio juego: GP Plus 30, GP Plusx2 60, Gold Plus 30, Plus Combo 30 de los dos
    (estos no se suman entre si), Plus Combo Ultimate 100, Power User Ticket 50 y Power Plus Combo 50 (si se suman)."""
    tiene = {r[0] for r in con.execute("SELECT codigo FROM inv_items WHERE nombre=? AND codigo BETWEEN 10001 AND 10029 "
                                       "AND (caducidad='' OR caducidad>=?)", (nombre, _fmt(_ahora())))}
    mayor = lambda d: max([v for k, v in d.items() if k in tiene], default=0)
    suma = 100 * (10025 in tiene) + 50 * (10027 in tiene) + 50 * (10029 in tiene)
    return (mayor({10001: 30, 10003: 30, 10015: 60}) + suma, mayor({10002: 30, 10003: 30}) + suma,
            bool(tiene & {10004, 10016}))


def _sumar(con, nombre, moneda, monto):
    con.execute('UPDATE inv_monedas SET %s=%s+? WHERE nombre=?' % (moneda, moneda), (int(monto), nombre))


# ----------------------------------------------------------------- agregar

def es_permanente_siempre(codigo):
    """personajes_permanentes.json: {'todos': bool, 'codigos': [...]} (nuestro, no del servidor real)."""
    try:
        with open(Path(__file__).resolve().parent / 'personajes_permanentes.json', encoding='utf-8') as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return False
    return bool(cfg.get('todos')) or codigo in {int(c) for c in cfg.get('codigos', [])}


def _agregar_uno(con, nombre, codigo, dias):
    """dias: 0/None/>=0xffff = permanente; para consumibles = cantidad."""
    personaje = codigo >= CODIGO_PERSONAJE
    lista = 'personaje' if personaje else 'general'
    # Partes de personaje (cabeza/torso/piernas 0x7919..0x8328, p. ej. el premio 0x7d23 de la caja
    # 0x45f0) van a 14/37 pero SIN ranura propia en 14/35 (las ranuras son de personajes).
    # Nunca se vio una parte en las listas reales: DESCONOCIDO.
    con_ranura = personaje and _grupo(codigo) in ('personaje', None)
    if con_ranura and es_permanente_siempre(codigo):
        dias = 0                                     # personajes_permanentes.json: siempre permanente
    perm = not dias or dias >= 0xffff
    cant = es_cantidad(codigo) and not personaje
    if cant and perm:
        # Consumible que llega "permanente" (p. ej. la caja 0x4270 del regalo de bienvenida viene
        # con dias=0xFFFF): es UNA unidad, no 65.535 (en el juego la caja figuraba con 65.533).
        dias = 1
    ahora = _ahora()
    r = con.execute('SELECT * FROM inv_items WHERE nombre=? AND codigo=?', (nombre, codigo)).fetchone()
    if r is None:
        con.execute('DELETE FROM inv_mejoras WHERE nombre=? AND codigo=?', (nombre, codigo))   # arma nueva: sin mejoras
        if cant:
            cad, d = PERM, max(1, int(dias or 1))
        elif perm:
            cad, d = PERM, (0xffff if personaje else 1)
        else:
            cad, d = _fmt(ahora + datetime.timedelta(days=int(dias))), int(dias)
        orden = con.execute('SELECT COALESCE(MAX(orden),0)+1 FROM inv_items WHERE nombre=? AND lista=? AND orden<?',
                            (nombre, lista, ORDEN_BASE)).fetchone()[0]
        con.execute('INSERT INTO inv_items VALUES (?,?,?,?,?,?,?,?,?)',
                    (nombre, codigo, lista, cad, d, int(cant), 0, orden, _fmt(ahora)))
        if con_ranura:
            idx = con.execute('SELECT COALESCE(MAX(idx),0)+1 FROM inv_ranuras WHERE nombre=?', (nombre,)).fetchone()[0]
            con.execute('INSERT INTO inv_ranuras (nombre, idx, codigo, estado, codigo2) VALUES (?,?,?,?,?)', (nombre, idx, codigo, 0, 0))
    else:                                            # ya lo tiene: SUPUESTO extender / sumar
        cad, d = r['caducidad'], r['dias']
        if cant or r['es_cantidad']:
            d = min(0xfffe, d + max(1, int(dias or 1)))
        elif perm:
            cad, d = PERM, (0xffff if personaje else 1)
        elif cad != PERM:
            # VERIFICADO (GUION2: 0x0c09 comprado 2 veces con WC, 0x272b repetido en el paquete 0x37b8):
            # caducidad = caducidad_vieja + dias y el u16 = dias_viejos + dias (30 -> 60).
            # Si ya habia caducado: ahora + dias y el u16 = dias (SUPUESTO, no grabado).
            vieja = _parse_fecha(cad)
            if vieja and vieja > ahora:
                cad, d = _fmt(vieja + datetime.timedelta(days=int(dias))), min(0xfffe, d + int(dias))
            else:
                cad, d = _fmt(ahora + datetime.timedelta(days=int(dias))), int(dias)
        con.execute('UPDATE inv_items SET caducidad=?, dias=? WHERE nombre=? AND codigo=?', (cad, d, nombre, codigo))
    return dict(uid=BASE + codigo, codigo=codigo, caducidad=cad, dias=d, es_cantidad=int(cant))


def agregar(con, nombre, codigo, dias):
    """Agrega o extiende un articulo. Si `codigo` es un paquete (inv_paquetes) agrega su contenido.
    Devuelve el primer item (uid, codigo, caducidad, dias) y la lista completa en 'items'."""
    _asegurar(con, nombre)
    cont = con.execute('SELECT codigo, dias FROM inv_paquetes WHERE paquete=? ORDER BY rowid', (codigo,)).fetchall()
    pares = [(r['codigo'], r['dias']) for r in cont] if cont else [(codigo, dias)]
    items = [_agregar_uno(con, nombre, c, d) for c, d in pares]
    con.commit()
    out = dict(items[0]); out['items'] = items
    return out


def quitar(con, nombre, codigo, cantidad=1):
    """Consume `cantidad` (consumibles) o borra el articulo. True si existia."""
    r = con.execute('SELECT * FROM inv_items WHERE nombre=? AND codigo=?', (nombre, codigo)).fetchone()
    if r is None:
        return False
    if r['es_cantidad'] and r['dias'] > cantidad:
        con.execute('UPDATE inv_items SET dias=dias-? WHERE nombre=? AND codigo=?', (cantidad, nombre, codigo))
    else:
        con.execute('DELETE FROM inv_items WHERE nombre=? AND codigo=?', (nombre, codigo))
    con.commit()
    return True


def _quitar_del_equipo(con, nombre, codigos):
    """Saca `codigos` de los 4 sets y de las ranuras: no puede quedar puesto algo que ya no se tiene."""
    for r in con.execute('SELECT idx, datos FROM inv_sets WHERE nombre=?', (nombre,)).fetchall():
        s = parse_set(bytes(r['datos']))
        s['w'] = [(0 if x in codigos else x, u) for x, u in s['w']]
        s['c'] = [0 if x in codigos else x for x in s['c']]
        s['ch'] = 0 if s['ch'] in codigos else s['ch']
        if set_bytes(s) != bytes(r['datos']):
            con.execute('UPDATE inv_sets SET datos=? WHERE nombre=? AND idx=?', (set_bytes(s), nombre, r['idx']))
    for r in con.execute('SELECT idx, codigo, estado, codigo2, partes FROM inv_ranuras WHERE nombre=?', (nombre,)).fetchall():
        if r['codigo'] in codigos:                   # se va el personaje: vuelve el basico de ese color
            con.execute('DELETE FROM inv_ranuras WHERE nombre=? AND idx=?', (nombre, r['idx']))
            for bit, basico in ((1, 0x7536), (2, 0x7535)):
                if r['estado'] & bit:
                    con.execute('UPDATE inv_ranuras SET estado=estado | ? WHERE nombre=? AND codigo=?', (bit, nombre, basico))
            continue
        partes = [p for p in struct.unpack('<7I', bytes(r['partes'] or b'').ljust(28, b'\0')[:28])]
        nuevas = [0 if p and p - BASE in codigos else p for p in partes]
        aspecto = r['codigo'] if r['codigo2'] in codigos else r['codigo2']
        if nuevas != partes or aspecto != r['codigo2']:
            con.execute('UPDATE inv_ranuras SET codigo2=?, partes=? WHERE nombre=? AND idx=?',
                        (aspecto, struct.pack('<7I', *nuevas), nombre, r['idx']))


def retirar_caducados(con, nombre):
    """Quita lo caducado del inventario y del equipo. Devuelve los codigos (para 14/19)."""
    ahora = _fmt(_ahora())
    filas = con.execute("SELECT codigo, caducidad FROM inv_items WHERE nombre=? AND caducidad<>'' AND caducidad<? "
                        "ORDER BY codigo", (nombre, ahora)).fetchall()
    for r in filas:
        con.execute('INSERT INTO inv_caducados VALUES (?,?,?,?)', (nombre, r['codigo'], r['caducidad'], ahora))
        con.execute('DELETE FROM inv_items WHERE nombre=? AND codigo=?', (nombre, r['codigo']))
    if filas:
        _quitar_del_equipo(con, nombre, {r['codigo'] for r in filas})
        con.commit()
    return [r['codigo'] for r in filas]


# ----------------------------------------------------------------- cuerpos (generadores verificados)

def _sa(s):
    b = s.encode('ascii')
    return bytes([len(b)]) + b


def set_bytes(s):
    k = lambda c: BASE + c if c else 0
    b = b''.join(struct.pack('<IB', k(c), u) for c, u in s['w'])
    b += struct.pack('<17I', *[k(c) for c in s['c']])
    return b + struct.pack('<IB', k(s['ch']), s['last'])


def parse_set(b):
    f = lambda v: v - BASE if v else 0
    w = [(f(struct.unpack_from('<I', b, 5 * i)[0]), b[5 * i + 4]) for i in range(3)]
    c = [f(v) for v in struct.unpack_from('<17I', b, 15)]
    ch, last = struct.unpack_from('<IB', b, 83)
    return dict(w=w, c=c, ch=f(ch), last=last)


POR_PAGINA_31 = 250     # la cantidad de 14/31 es UN byte (max 255): inventarios grandes van en partes


def cuerpos_14_31(con, nombre):
    """Inventario general en PARTES de hasta 250 articulos (SUPUESTO: el real nunca paso de 62;
    el 14/8b que va despues de la lista parece ser la marca de fin). Con <= 250 es identico al real."""
    rows = con.execute("SELECT * FROM inv_items WHERE nombre=? AND lista='general' ORDER BY orden", (nombre,)).fetchall()
    mej = {}
    for m in con.execute('SELECT codigo, casilla, mejora FROM inv_mejoras WHERE nombre=?', (nombre,)):
        mej.setdefault(m[0], [0] * 4)[m[1]] = m[2]
    paginas = [rows[i:i + POR_PAGINA_31] for i in range(0, len(rows), POR_PAGINA_31)] or [[]]
    out = []
    for pg in paginas:
        b = bytes([0, len(pg) & 0xff])
        for r in pg:
            b += struct.pack('<IH', BASE + r['codigo'], r['codigo']) + struct.pack('<4H', *mej.get(r['codigo'], (0,) * 4)) + _sa(r['caducidad']) \
                + struct.pack('<HBB', r['dias'] & 0xffff, 0, r['flag'])
        out.append(cuerpo16(b))
    return out


def cuerpo_14_31(con, nombre):
    return cuerpos_14_31(con, nombre)[0]


def cuerpo_14_37(con, nombre):
    rows = con.execute("SELECT * FROM inv_items WHERE nombre=? AND lista='personaje' ORDER BY orden", (nombre,)).fetchall()
    out = b'\x00' + struct.pack('<II', 1, len(rows))
    for r in rows:
        out += struct.pack('<IH', BASE + r['codigo'], r['codigo']) + _sa(r['caducidad']) + struct.pack('<HH', r['dias'] & 0xffff, 0)
    return cuerpo16(out)


def cuerpo_14_35(con, nombre):
    rows = con.execute('SELECT * FROM inv_ranuras WHERE nombre=? ORDER BY idx', (nombre,)).fetchall()
    out = bytes([0, 12, len(rows)])
    for r in rows:
        out += bytes([r['idx'], _color(r['estado'])]) + struct.pack('<IBI', BASE + r['codigo'], 0,
                                                             BASE + r['codigo2'] if r['codigo2'] else 0) \
            + (bytes(r['partes']) if r['partes'] else bytes(28))
    return cuerpo16(out)


def bloque_equipo(ropa, rojo, azul):
    """EQUIPO de un jugador dentro de 16/05 y 16/07 (comprobado con las grabaciones):
    [16 x codigo u16: piezas 2 a 16 del set (ropa, garras...) y un 0] + personaje ROJO + personaje AZUL,
    y cada personaje = [n][n x u16: codigo, aspecto, ropa del personaje sin huecos]."""
    out = struct.pack('<16H', *(list(ropa[2:17]) + [0] * 16)[:16])
    for codigo, aspecto, partes in (rojo, azul):
        v = [codigo, aspecto or codigo] + [p for p in partes if p]
        out += bytes([len(v)]) + struct.pack(f'<{len(v)}H', *v)
    return out


def equipo_en_sala(con, nombre):
    """bloque_equipo de la cuenta segun su set 0 y sus ranuras roja y azul; None si no tiene inventario."""
    r = con.execute('SELECT datos FROM inv_sets WHERE nombre=? AND idx=0', (nombre,)).fetchone()
    if not r:
        return None
    pers = {1: (30006, 30006, ()), 2: (30005, 30005, ())}          # basicos: rojo 30006, azul 30005
    for f in con.execute('SELECT * FROM inv_ranuras WHERE nombre=?', (nombre,)):
        p = [x - BASE for x in struct.unpack('<7I', bytes(f['partes'] or b'').ljust(28, b'\0')[:28]) if x >= BASE]
        for bit in (1, 2):
            if f['estado'] & bit:
                pers[bit] = (f['codigo'], f['codigo2'], p)
    return bloque_equipo(parse_set(bytes(r['datos']))['c'], pers[1], pers[2])


def cuerpo_14_33(con, nombre):
    rows = con.execute('SELECT * FROM inv_sets WHERE nombre=? ORDER BY idx', (nombre,)).fetchall()
    return cuerpo16(bytes([0, len(rows)]) + b''.join(bytes([r['idx'], 0]) + bytes(r['datos']) for r in rows))


def cuerpo_14_1d(con, nombre):
    m = monedas(con, nombre)
    return cuerpo16(b'\x00' + struct.pack('<7I', m['gp'], m['millaje'], m['saldo'], m['puntos'],
                                         m['campo17'], m['dinero'], m['nivel']))


def cuerpo_14_05(con, nombre, item, origen=2, resultado=0):
    """item = dict de agregar() (uid, codigo, caducidad, dias, es_cantidad). origen: 2 compra/1a/07, 0 en 1a/20."""
    m = monedas(con, nombre)
    it = struct.pack('<IH', BASE + item['codigo'], item['codigo']) + _sa(item['caducidad']) \
        + struct.pack('<HBBB', item['dias'] & 0xffff, 0, origen, item.get('es_cantidad', 0))
    return cuerpo16(bytes([resultado, 0, 0]) + struct.pack('<III', m['millaje'], m['gp'], m['saldo']) + it)


def cuerpo_14_05_error(codigo_error):
    return cuerpo16(bytes([codigo_error]))


def cuerpo_14_83(con, nombre):
    """`00 01 <codigo de caja u32>` con la primera caja del inventario; 16 ceros si no tiene.
    VERIFICADO: A (0x4270) -> 00017042, B (0x45f0) -> 0001f045, B tras abrirla -> ceros."""
    for r in con.execute("SELECT codigo FROM inv_items WHERE nombre=? AND lista='general' ORDER BY orden", (nombre,)):
        if es_caja(r[0]):
            return cuerpo16(b'\x00\x01' + struct.pack('<I', r[0]))
    return bytes(16)


def cuerpo_13_0f(texto, nombre='**'):
    n = nombre.encode('utf-16-le'); t = texto.encode('utf-16-le')
    return cuerpo16(bytes(7) + bytes([len(n)]) + n + bytes([0, len(t) & 0xff]) + t)


def aplicar_monedas_13_35(body, con, nombre):
    """Escribe gp/millaje/saldo reales en un 13/35 (offsets relativos al largo del nombre)."""
    b = bytearray(body); base = 2 + b[1]
    m = monedas(con, nombre)
    struct.pack_into('<III', b, base + 6, m['gp'], m['millaje'], m['saldo'])
    return bytes(b)


def cuerpos_14_3f(body):
    """Respuestas a UN 14/3e: las grabadas si la peticion es identica a la del login; si no, se generan."""
    n = struct.unpack_from('<H', body, 8)[0] if len(body) >= 10 else 0
    codigos = list(struct.unpack_from('<%dH' % n, body, 10)) if n and len(body) >= 10 + 2 * n else []
    cat = catalogo()
    h = hashlib.md5(struct.pack('<%dH' % len(codigos), *codigos)).hexdigest()
    ver = struct.pack('<I', version_precios())
    cab = bytes(5) + ver
    grab = []
    if h in cat['grabadas']:
        grab = [b[:5] + ver + b[9:] for b in map(bytes.fromhex, cat['grabadas'][h])]
        codigos = [c for c in codigos if c in tienda_propia()]       # lo propio va en un trozo mas
        if not codigos:
            return grab
    trozos, cur, cnt = [], b'', 0
    for c in codigos:
        a = cat['articulos'].get(c)
        if not a:
            continue
        e = struct.pack('<HBIB', c, a['flag'], 0, len(a['opciones'])) + b''.join(
            struct.pack('<BIIH', mo, p, int(p * 0.03), d) for mo, p, d in a['opciones'])
        if cnt and (10 + len(cur) + len(e) > MAX_TROZO_3F or cnt == 255):
            trozos.append(cuerpo16(cab + bytes([cnt]) + cur)); cur, cnt = b'', 0
        cur += e; cnt += 1
    if cnt or not trozos:
        trozos.append(cuerpo16(cab + bytes([cnt]) + cur))
    return grab + trozos


# ----------------------------------------------------------------- empujes

def _cuerpos_refresco(con, nombre):
    return [(0x14, 0x31, b) for b in cuerpos_14_31(con, nombre)] + [(0x14, 0x8b, bytes(16)),
            (0x14, 0x37, cuerpo_14_37(con, nombre)), (0x14, 0x35, cuerpo_14_35(con, nombre))]


def empujar_cambios(ctx):
    with ctx.lock:
        _asegurar(ctx.con, ctx.nombre)
        msgs = _cuerpos_refresco(ctx.con, ctx.nombre)
    for b2, b1, body in msgs:
        ctx.push(b2, b1, body)


def empujar_nuevo(ctx, item, origen=0):
    """14/05 de un articulo recien agregado (lo usa regalos.py en 1a/20). En el online solo se vio
    para los articulos de la lista 14/37 (codigo >= 30000), con origen 0: los demas se ignoran.
    Toma ctx.lock: llamar SIN el lock."""
    if not item or item.get('codigo', 0) < CODIGO_PERSONAJE:
        return
    with ctx.lock:
        body = cuerpo_14_05(ctx.con, ctx.nombre, item, origen)
    ctx.push(0x14, 0x05, body)


def _aviso(ctx, texto):
    if ctx.aviso:
        ctx.aviso(texto)
    else:
        ctx.push(0x13, 0x0f, cuerpo_13_0f(texto))


# ----------------------------------------------------------------- handlers

def _con_lock(ctx, fn):
    with ctx.lock:
        _asegurar(ctx.con, ctx.nombre)
        return fn(ctx.con, ctx.nombre)


def h_inventario(ctx, body):                       # 14/30
    for b in _con_lock(ctx, cuerpos_14_31):
        ctx.push(0x14, 0x31, b)
    ctx.push(0x14, 0x8b, bytes(16))


def h_sets(ctx, body):                             # 14/32
    ctx.push(0x14, 0x33, _con_lock(ctx, cuerpo_14_33))


def h_guardar_sets(ctx, body):                     # 14/14
    def f(con, nombre):
        n = body[0] if body else 0
        vistos = set()
        for i in range(min(n, 4)):
            seg = body[1 + 89 * i: 1 + 89 * (i + 1)]
            # Si el cliente conoce menos de 4 sets manda los que faltan VACIOS y con idx 0 repetido:
            # no deben pisar el set 0 bueno (se perdia el equipo). Un idx repetido y vacio se ignora.
            if len(seg) == 89 and seg[0] < 4 and not (seg[0] in vistos and not any(seg[1:])):
                vistos.add(seg[0])
                con.execute('INSERT OR REPLACE INTO inv_sets VALUES (?,?,?)', (nombre, seg[0], seg[1:]))
        con.commit()
    _con_lock(ctx, f)
    ctx.push(0x14, 0x15, bytes(16))


def h_personaje(ctx, body):                        # 14/36
    ctx.push(0x14, 0x37, _con_lock(ctx, cuerpo_14_37))


def h_ranuras(ctx, body):                          # 14/34
    ctx.push(0x14, 0x35, _con_lock(ctx, cuerpo_14_35))


def h_registrar_ranuras(ctx, body):                # 14/38 -> 14/39 (cuerpo vacio)
    def f(con, nombre):
        n = body[0] if body else 0
        for i in range(min(n, 12)):
            e = body[1 + 38 * i: 1 + 38 * (i + 1)]
            if len(e) < 10:
                break
            idx = e[0]; uid, _, uid2 = struct.unpack_from('<IBI', e, 1)
            if not idx or uid < BASE:
                continue
            code, code2 = uid - BASE, (uid2 - BASE if uid2 >= BASE else 0)
            partes = bytes(e[10:38]).ljust(28, b'\0')   # ropa equipada (casco/guantes/botas...): se guarda tal cual
            if not con.execute('SELECT 1 FROM inv_items WHERE nombre=? AND codigo=?', (nombre, code)).fetchone():
                continue                          # no registrar items que no tiene
            if con.execute('SELECT 1 FROM inv_ranuras WHERE nombre=? AND idx=?', (nombre, idx)).fetchone():
                con.execute('UPDATE inv_ranuras SET codigo=?, codigo2=?, partes=? WHERE nombre=? AND idx=?',
                            (code, code2, partes, nombre, idx))
            else:
                con.execute('INSERT INTO inv_ranuras (nombre, idx, codigo, estado, codigo2, partes) VALUES (?,?,?,?,?,?)',
                            (nombre, idx, code, 0, code2, partes))
        con.commit()
    _con_lock(ctx, f)
    ctx.push(0x14, 0x39, b'')


def _color(st):
    """Estado de una ranura en 14/35: bit 1 = equipado en ROJO, bit 2 = equipado en AZUL (3 = en los dos)."""
    return st & 3


def h_activar_ranura(ctx, body):                   # 14/3a
    """14/3a = [ranura del personaje ROJO] [ranura del personaje AZUL]  (MEDIDO en 3 grabaciones reales:
    GUION 05 01 -> ranura 5 roja, 1 azul; ROPA2 02 05 -> 2 roja, 5 azul y Blue Basic (1) sin color; 02 03 / 02 05).
    Todos los demas quedan sin color. La ropa NO se toca: en el real (ROPA2 01:43:22) la ranura 3 perdio su color
    y conservo su ropa. Respuesta: SOLO 14/3b con 16 ceros (GUION 21:07:02, ROPA2)."""
    def f(con, nombre):
        if len(body) >= 2:
            rojo, azul = body[0], body[1]
            con.execute('UPDATE inv_ranuras SET estado=0 WHERE nombre=?', (nombre,))
            if rojo:
                con.execute('UPDATE inv_ranuras SET estado=(estado | 1) WHERE nombre=? AND idx=?', (nombre, rojo))
            if azul:
                con.execute('UPDATE inv_ranuras SET estado=(estado | 2) WHERE nombre=? AND idx=?', (nombre, azul))
            con.commit()
    _con_lock(ctx, f)
    ctx.push(0x14, 0x3b, bytes(16))


def h_catalogo(ctx, body):                         # 14/3e
    for b in cuerpos_14_3f(body):
        ctx.push(0x14, 0x3f, b)


def h_saldo(ctx, body):                            # 14/1c
    ctx.push(0x14, 0x1d, _con_lock(ctx, cuerpo_14_1d))


def h_eco_6a(ctx, body):                           # 14/6a
    ctx.push(0x14, 0x6b, cuerpo16(b'\x00\x00\x00' + bytes(body[3:9]).ljust(6, b'\x00')))


def _caducidad(dias):
    return _fmt(_ahora() + datetime.timedelta(days=dias)) if 0 < dias < 0xffff else PERM


def _comprar(con, nombre, code, dias, moneda, precio_cli):
    """Cobra y entrega un articulo. Devuelve lo de agregar(), o None si no alcanza (sin cobrar nada)."""
    op = next((o for o in (catalogo()['articulos'].get(code) or {}).get('opciones', []) if o[2] == dias), None)
    # Moneda: 1 = saldo (todo el catalogo 14/3f, VERIFICADO); 4 = millaje (tienda de millaje:
    # articulos que NO estan en el catalogo; SUPUESTO). En el juego, un 14/05 de error
    # ("no esta a la venta") hizo que el cliente de B cerrara sesion: por eso, si el articulo
    # no esta en el catalogo, se vende al precio que muestra el propio juego (servidor local).
    bolsa = 'millaje' if moneda == 4 else 'saldo'
    precio = op[1] if op is not None else precio_cli
    ok = cobrar(con, nombre, bolsa, precio)
    con.execute('INSERT INTO inv_compras (nombre,codigo,dias,precio,resultado,cuando) VALUES (?,?,?,?,?,?)',
                (nombre, code, dias, precio, int(not ok), _fmt(_ahora())))
    con.commit()
    if not ok:
        return None
    if bolsa == 'saldo':                             # el 3 % de millaje solo al pagar con saldo
        _sumar(con, nombre, 'millaje', int(precio * 0.03))
    return agregar(con, nombre, code, dias)


def h_comprar(ctx, body):                          # 14/04
    if len(body) < 10:
        ctx.push(0x14, 0x05, cuerpo_14_05_error(2)); return
    code, dias, _b4, moneda, precio_cli = struct.unpack_from('<HHBBI', body, 0)
    texto_error = None

    def f(con, nombre):
        nonlocal texto_error
        tenia = {r[0] for r in con.execute('SELECT codigo FROM inv_items WHERE nombre=?', (nombre,))}
        res = _comprar(con, nombre, code, dias, moneda, precio_cli)
        if res is None:
            texto_error = 'Saldo insuficiente para esta compra.'
            return [(0x14, 0x05, cuerpo_14_05_error(1))]
        if res['items'] and res['items'][0]['codigo'] != code:
            # PAQUETE: el real manda UN solo 14/05 con el codigo/uid DEL PAQUETE, caducidad ahora+dias
            # y los dias pedidos (VERIFICADO GUION2 0x37b8). Antes mandabamos un 14/05 por articulo y el
            # cliente respondia cada uno con 14/1c (+13/26): 11 rafagas seguidas.
            item = dict(uid=BASE + code, codigo=code, dias=dias, es_cantidad=0,
                        caducidad=_caducidad(dias))
            # Y despues UN 14/05 (origen 0) por cada articulo NUEVO de la lista 14/37 (codigo >= 30000):
            # VERIFICADO PERFILES 02:28:22 (Character Package 0x36fa -> 0x7532/33/34; 0x7531 ya lo tenia y
            # no va) y 02:29:11 (0x3765 -> sus 8 piezas de ropa). Sin articulos >= 30000 (0x37b8): solo uno.
            nuevos = [it for it in res['items'] if it['codigo'] >= CODIGO_PERSONAJE and it['codigo'] not in tenia]
            return ([(0x14, 0x05, cuerpo_14_05(con, nombre, item, 2))]
                    + [(0x14, 0x05, cuerpo_14_05(con, nombre, it, 0)) for it in nuevos] + _cuerpos_refresco(con, nombre))
        return [(0x14, 0x05, cuerpo_14_05(con, nombre, res['items'][0], 2))] + _cuerpos_refresco(con, nombre)
    msgs = _con_lock(ctx, f)
    for b2, b1, b in msgs:
        ctx.push(b2, b1, b)
    if texto_error:
        _aviso(ctx, texto_error)


def h_caja_abrir(ctx, body):                       # 14/22 -> 14/23 (sortea el premio)
    uid = struct.unpack_from('<I', body, 0)[0] if len(body) >= 4 else 0
    code = uid - BASE if uid >= BASE else 0

    def f(con, nombre):
        if not con.execute('SELECT 1 FROM inv_items WHERE nombre=? AND codigo=?', (nombre, code)).fetchone():
            return None
        prem = con.execute('SELECT premio, dias, peso FROM inv_caja_premios WHERE caja=?', (code,)).fetchall()
        if not prem:
            return None
        p = random.choices(prem, weights=[max(1, r['peso']) for r in prem])[0]
        r = con.execute('SELECT abiertas FROM inv_cajas_cnt WHERE nombre=? AND caja=?', (nombre, code)).fetchone()
        return (p['premio'], p['dias'], r['abiertas'] if r else 0)
    res = _con_lock(ctx, f)
    if res is None:
        ctx.push(0x14, 0x23, cuerpo16(b'\x01' + struct.pack('<I', uid))); return    # SUPUESTO error
    ctx.extra['caja'] = (uid, code) + res
    premio, dias, abiertas = res
    # 14/23 (32 B), VERIFICADO con 2 cajas: 00 | uid | premio u16 | dias del premio u8 (1 / 7) | 7 ceros |
    # cajas de ESE tipo ya abiertas u8 (2 -> "Caja 3", 0 -> "Caja 1") | u32 propio de la caja (600 / 200)
    ctx.push(0x14, 0x23, cuerpo16(b'\x00' + struct.pack('<IHB', uid, premio, dias & 0xff) + bytes(7)
                                  + bytes([abiertas % 256]) + struct.pack('<I', _CAJA_U32.get(code, 0))))


def h_caja_confirmar(ctx, body):                   # 14/24 -> 14/25 + aviso
    uid = struct.unpack_from('<I', body, 0)[0] if len(body) >= 4 else 0
    pend = ctx.extra.pop('caja', None)
    if not pend or pend[0] != uid:
        ctx.push(0x14, 0x25, cuerpo16(b'\x01' + struct.pack('<I', uid))); return    # SUPUESTO error
    _, code, premio, dias, _ = pend
    al_buzon = False

    def f(con, nombre):
        nonlocal al_buzon
        if not quitar(con, nombre, code, 1):
            return None
        con.execute('INSERT INTO inv_cajas_cnt (nombre, caja, abiertas) VALUES (?,?,1) '
                    'ON CONFLICT(nombre, caja) DO UPDATE SET abiertas=abiertas+1', (nombre, code))
        con.commit()
        try:
            import regalos
            regalos.crear_regalo(con, nombre, premio, 'Lucky Box', dias)
            al_buzon = True
        except Exception:
            agregar(con, nombre, premio, dias)
        return con.execute('SELECT abiertas FROM inv_cajas_cnt WHERE nombre=? AND caja=?', (nombre, code)).fetchone()[0]
    k = _con_lock(ctx, f)
    if k is None:
        ctx.push(0x14, 0x25, cuerpo16(b'\x01' + struct.pack('<I', uid))); return
    # el real mide 32 B (estructura > 16 B, resto en cero): se rellena igual
    # El premio va al BUZON con remitente "Lucky Box": VERIFICADO en GUION2 (el 0x3e91 de la caja de
    # GUION aparece como regalo "Lucky Box"; 1a/0f de B pasa de 1 a 2 tras abrir la 0x45f0).
    ctx.push(0x14, 0x25, (b'\x00' + struct.pack('<IHHB', uid, 0, premio, dias & 0xff)).ljust(32, b'\x00'))
    n = k % 10 or 10
    _aviso(ctx, 'Caja %d de 10: te faltan %d para la caja BONUS.' % (n, 10 - n))
    if not al_buzon:
        empujar_cambios(ctx)
    try:                                           # reto "Jackpot" (abrir cajas)
        import retos
        msgs = _con_lock(ctx, lambda con, nombre: retos.sumar(con, nombre, 'caja'))
    except Exception:
        msgs = []
    for b2, b1, b in msgs:
        ctx.push(b2, b1, b)
    if msgs:
        _aviso(ctx, _con_lock(ctx, lambda con, nombre: retos.resumen(con, nombre, 'caja')) or 'Retos: Abrir cajas cumplido')


def h_estado_caja(ctx, body):                      # 14/82
    ctx.push(0x14, 0x83, _con_lock(ctx, cuerpo_14_83))


def cuerpo_14_29(con, nombre, body):
    """14/28 [n][uid x n] (al EMPEZAR la partida) -> 14/29 00 [n] + por articulo [uid][cantidad u16] (lo que queda).
    GASTA una unidad de cada uno ANTES de contestar: real 10 comprados -> 9, 8, 7, 6... una por partida (12 de 12:
    PERFILES, DESTRUCCION, MODO2, MODOS3, GRABADOR). Los que no son de cantidad (o no tiene) van con 0."""
    n = min(body[0] if body else 0, (len(body) - 1) // 4, 20)
    out = bytearray([0, n])
    for i in range(n):
        uid = struct.unpack_from('<I', body, 1 + 4 * i)[0]
        r = con.execute('SELECT dias, es_cantidad FROM inv_items WHERE nombre=? AND codigo=?',
                        (nombre, uid - BASE)).fetchone() if uid >= BASE else None
        if r is not None and r['es_cantidad']:
            quitar(con, nombre, uid - BASE, 1)
        cant = int(r['dias']) - 1 if r is not None and r['es_cantidad'] else 0
        out += struct.pack('<IH', uid, cant & 0xffff)
    return cuerpo16(bytes(out))


def h_cantidades(ctx, body):                       # 14/28 -> 14/29
    ctx.push(0x14, 0x29, _con_lock(ctx, lambda con, nombre: cuerpo_14_29(con, nombre, body)))


def _constante(b1, cuerpo):
    def h(ctx, body):
        ctx.push(0x14, b1, cuerpo)
    return h


def h_caducados(ctx, body):                        # 14/18 (al entrar) -> 14/19
    """14/19 = 00 [n] + n x [uid u32][codigo u16]: lo que acaba de caducar. Real (PERFILES 02:30:54, MODOS3 15:01:17,
    GRABADOR 15:44:32): esos articulos ya no vuelven a salir en 14/31."""
    lista = _con_lock(ctx, retirar_caducados)
    ctx.push(0x14, 0x19, cuerpo16(bytes([0, min(len(lista), 255)])
                                  + b''.join(struct.pack('<IH', BASE + x, x) for x in lista[:255])))


def h_arma_recogida(ctx, body):                    # 14/74 -> 14/75 (real: 00 00 00 + el codigo, 6 de 6)
    ctx.push(0x14, 0x75, cuerpo16(bytes(3) + bytes(body[4:6])))


def _error(texto):
    """Error que el cliente sabe mostrar: FA + numero de texto del propio juego."""
    return cuerpo16(b'\xfa' + struct.pack('<H', texto))


def h_descartar(ctx, body):                        # 14/1e [uid] -> 14/1f (00 = borrado)
    """Formato leido del cliente; nunca se grabo. No deja tirar lo basico ni lo que esta puesto."""
    code = struct.unpack_from('<I', body)[0] - BASE if len(body) >= 4 else 0

    def f(con, nombre):
        if code in _BASICOS or not con.execute('SELECT 1 FROM inv_items WHERE nombre=? AND codigo=?',
                                               (nombre, code)).fetchone():
            return 3197                            # "Fallo en descartar item"
        if code in _puestos(con, nombre):
            return 3195                            # "No se puede descartar el item equipado"
        con.execute('DELETE FROM inv_ranuras WHERE nombre=? AND codigo=?', (nombre, code))
        con.execute('DELETE FROM inv_items WHERE nombre=? AND codigo=?', (nombre, code)); con.commit()
    error = _con_lock(ctx, f)
    ctx.push(0x14, 0x1f, _error(error) if error else bytes(16))


def _puestos(con, nombre):
    out = set()
    for r in con.execute('SELECT datos FROM inv_sets WHERE nombre=?', (nombre,)):
        s = parse_set(bytes(r['datos'])); out |= {x for x, _ in s['w']} | set(s['c']) | {s['ch']}
    for r in con.execute('SELECT codigo, estado, codigo2, partes FROM inv_ranuras WHERE nombre=?', (nombre,)):
        if r['estado']:
            out.add(r['codigo'])
        if r['codigo2'] != r['codigo']:
            out.add(r['codigo2'])
        out |= {p - BASE for p in struct.unpack('<7I', bytes(r['partes'] or b'').ljust(28, b'\0')[:28]) if p}
    return out - {0}


def precio_mejora(mejora, dias):
    """Gold que muestra el juego: depende de los dias del arma (0x2ab7a8 del cliente)."""
    p = mejoras_de_armas()['mejoras'][str(mejora)]['precios']
    dias = dias - 0x10000 if dias > 0x7fff else dias
    return p[0 if dias > 60 else 1 if dias > 30 else 2 if dias > 7 else 3 if dias > 1 else 4]


def _pedido_mejora(con, nombre, body):
    """[uid u32][casilla u8] -> (fila del arma, casilla, mejora que admite, mejora puesta) o None."""
    if len(body) < 5 or body[4] > 3:
        return None
    code = struct.unpack_from('<I', body)[0] - BASE
    r = con.execute('SELECT * FROM inv_items WHERE nombre=? AND codigo=?', (nombre, code)).fetchone()
    admite = mejoras_de_armas()['armas'].get(str(code), [0] * 4)[body[4]]
    if r is None or not admite:
        return None
    p = con.execute('SELECT mejora FROM inv_mejoras WHERE nombre=? AND codigo=? AND casilla=?', (nombre, code, body[4])).fetchone()
    return r, body[4], admite, p[0] if p else 0


def h_poner_mejora(ctx, body):                     # 14/0c [uid][casilla][u16] -> 14/0d 00 [gold][cash][uid][casilla]
    """Pone una mejora del arma (mira, laser, silenciador...) pagando con Gold. Formato y precios leidos del cliente."""
    def f(con, nombre):
        q = _pedido_mejora(con, nombre, body)
        if q is None or q[3]:
            return _error(3206 if q is None else 3203)       # "No existe mejora alguna" / "ya esta mejorado"
        r, casilla, mejora, _ = q
        if not cobrar(con, nombre, 'gp', precio_mejora(mejora, r['dias'])):
            return _error(340)                               # "No tienes suficiente gold."
        con.execute('INSERT INTO inv_mejoras VALUES (?,?,?,?)', (nombre, r['codigo'], casilla, mejora)); con.commit()
        m = monedas(con, nombre)
        return cuerpo16(b'\0' + struct.pack('<IIIB', m['gp'], m['saldo'], BASE + r['codigo'], casilla))
    ctx.push(0x14, 0x0d, _con_lock(ctx, f))


def h_quitar_mejora(ctx, body):                    # 14/0e [uid][casilla] -> 14/0f 00 [uid][casilla]  (no devuelve Gold)
    def f(con, nombre):
        q = _pedido_mejora(con, nombre, body)
        if q is None or not q[3]:
            return _error(3206)
        con.execute('DELETE FROM inv_mejoras WHERE nombre=? AND codigo=? AND casilla=?', (nombre, q[0]['codigo'], q[1])); con.commit()
        return cuerpo16(b'\0' + struct.pack('<IB', BASE + q[0]['codigo'], q[1]))
    ctx.push(0x14, 0x0f, _con_lock(ctx, f))


_KITS_MEJORA = (10020, 10021, 10022)               # Full up kit (1, 3 y 5 veces)


def h_mejorar(ctx, body):                          # 14/20 -> 14/21
    """Kit de mejora: pone las 4 mejoras de golpe y alarga el arma.
    [uid][4 x mejora u16][uid del kit][codigo del kit u16] -> 00 [uid][caducidad][dias u16][uid kit][kits que quedan u16].
    Formato leido del cliente; suma 7 dias, como dice su propio texto ("extendida por 7 dias")."""
    uid, kit = struct.unpack_from('<I8xI', body) if len(body) >= 16 else (0, 0)

    def f(con, nombre):
        q = 'SELECT * FROM inv_items WHERE nombre=? AND codigo=?'
        a, b = (con.execute(q, (nombre, x - BASE)).fetchone() for x in (uid, kit))
        if a is None or b is None or uid == kit or not (b['es_cantidad'] or kit - BASE in _KITS_MEJORA) or a['es_cantidad'] or a['caducidad'] in ('', PERM) \
                or str(uid - BASE) not in mejoras_de_armas()['armas']:
            return None
        quitar(con, nombre, kit - BASE, 1)
        n = _agregar_uno(con, nombre, uid - BASE, 7)
        for i, x in enumerate(mejoras_de_armas()['armas'][str(uid - BASE)]):
            if x:
                con.execute('INSERT OR REPLACE INTO inv_mejoras VALUES (?,?,?,?)', (nombre, uid - BASE, i, x))
        con.commit()
        return b'\0' + struct.pack('<I', uid) + _sa(n['caducidad']) + struct.pack('<HIH', n['dias'], kit, b['dias'] - 1 if b['es_cantidad'] else 0)
    r = _con_lock(ctx, f)
    ctx.push(0x14, 0x21, cuerpo16(r) if r else _error(3208))


def _leer_carrito(body):
    """14/4a [?][n] + n x [codigo u16][dias u16][0][moneda][precio u32][? u32][paquete u32][k] + k x 5 bytes."""
    out, o = [], 2
    for _ in range(body[1] if len(body) > 1 else 0):
        if len(body) < o + 19:
            break
        code, dias, _b, moneda, precio = struct.unpack_from('<HHBBI', body, o)
        out.append((code, dias, moneda, precio)); o += 19 + 5 * body[o + 18]
    return out


def h_carrito(ctx, body):                          # 14/4a (comprar varios) -> 14/4b
    """14/4b = 00 [n] + n x ([estado] y, si es 0, [tipo: 2 paquete][m] + m x [codigo u16][uid][caducidad][dias u16][cantidad])
    + [gold][WC][cash]. Formato leido del cliente; cada articulo se cobra como en 14/04."""
    def f(con, nombre):
        filas, avisos = b'', []
        pedido = _leer_carrito(body)
        for code, dias, moneda, precio in pedido:
            res = _comprar(con, nombre, code, dias, moneda, precio)
            if res is None:
                filas += b'\1'; avisos.append(code); continue
            paquete = res['items'][0]['codigo'] != code
            lista = ([dict(codigo=code, dias=dias, es_cantidad=0, caducidad=_caducidad(dias))] if paquete else []) + res['items']
            filas += bytes([0, 2 if paquete else 0, len(lista)]) + b''.join(
                struct.pack('<HI', i['codigo'], BASE + i['codigo']) + _sa(i['caducidad'])
                + struct.pack('<HB', i['dias'] & 0xffff, i.get('es_cantidad', 0)) for i in lista)
        m = monedas(con, nombre)
        return (cuerpo16(bytes([0, len(pedido)]) + filas + struct.pack('<III', m['gp'], m['millaje'], m['saldo'])),
                avisos, _cuerpos_refresco(con, nombre))
    b, avisos, refresco = _con_lock(ctx, f)
    ctx.push(0x14, 0x4b, b)
    for x in refresco:
        ctx.push(*x)
    if avisos:
        _aviso(ctx, f'Saldo insuficiente: {len(avisos)} artículo(s) no se compraron ni se cobraron.')


def h_oferta(ctx, body):                           # 14/2c -> 14/2d 00 [codigo][ms que quedan][unidades en Gold][en Cash]
    o = oferta_de_hoy()
    if o is None:
        ctx.push(0x14, 0x2d, bytes.fromhex('00317500000000000000000000000000')); return     # agotada, como el real
    q = _con_lock(ctx, lambda con, nombre: [_oferta_quedan(con, 1), _oferta_quedan(con, 2)])
    ctx.push(0x14, 0x2d, cuerpo16(b'\0' + struct.pack('<H3I', o[0], o[3], *q)))


def h_oferta_comprar(ctx, body):                   # 14/2a [codigo][opcion 1 Gold / 2 Cash][precio][0] -> 14/2b
    """14/2b = 00 [Gold][Cash] + el articulo como en 14/05 (leido del juego). Se cobra el precio del servidor."""
    code, opcion = struct.unpack_from('<HB', body) if len(body) >= 3 else (0, 0)
    o = oferta_de_hoy()

    def f(con, nombre):
        if o is None or code != o[0] or opcion not in (1, 2):
            return 'La oferta del dia ya cambio.'
        if not _oferta_quedan(con, opcion):
            return 'La oferta del dia esta agotada.'
        bolsa, visible = (('gp', 'Gold'), ('saldo', 'Cash'))[opcion - 1]
        precio = o[opcion]
        if not cobrar(con, nombre, bolsa, precio):
            return f'No tienes {visible} suficiente: hacen falta {precio}.'
        con.execute('INSERT INTO inv_oferta VALUES (?,?,1) ON CONFLICT (dia, opcion) DO UPDATE SET vendidas=vendidas+1',
                    (datetime.date.today().isoformat(), opcion))
        con.execute('INSERT INTO inv_compras (nombre,codigo,dias,precio,resultado,cuando) VALUES (?,?,?,?,0,?)',
                    (nombre, code, OFERTA_DIAS, precio, _fmt(_ahora())))
        it = agregar(con, nombre, code, OFERTA_DIAS)
        if it['codigo'] != code:                   # paquete: se muestra el paquete, como en 14/05
            it = dict(codigo=code, dias=OFERTA_DIAS, es_cantidad=0, caducidad=_caducidad(OFERTA_DIAS))
        m = monedas(con, nombre)
        return [(0x14, 0x2b, cuerpo16(b'\0' + struct.pack('<IIIH', m['gp'], m['saldo'], BASE + code, code)
                                      + _sa(it['caducidad']) + struct.pack('<HBBB', it['dias'] & 0xffff, 0, 2,
                                                                           it.get('es_cantidad', 0))))] \
            + _cuerpos_refresco(con, nombre)
    r = _con_lock(ctx, f)
    if isinstance(r, str):
        ctx.push(0x14, 0x2b, _error(331))          # "No es posible su compra"
        _aviso(ctx, r); return
    for x in r:
        ctx.push(*x)


def _no_disponible(b1):
    """Botones que el Veterano no usa (reventa): error claro y no se cobra ni se quita nada."""
    def h(ctx, body):
        ctx.push(0x14, b1, _error(331))            # "No es posible su compra"
    return h


def comando(ctx, texto):
    """!kit 1 / 3 / 5 en el chat: compra el kit de mejora sin pasar por la tienda. El boton TIENDA del aviso "No hay
    ningun kit de mejora" solo abre la tienda (cliente, 0x23f4ad) y no manda nada que diga que se busca un kit."""
    partes = texto.lower().split()
    if not partes or partes[0] not in ('!kit', '/kit'):
        return False
    precios = {n: p for n, p in tienda_propia().get(10020, [])}
    n = int(partes[1]) if len(partes) == 2 and partes[1].isdecimal() else 0
    if n not in precios:
        _aviso(ctx, 'Kit de mejora: ' + ', '.join(f'!kit {k} ({p} Cash)' for k, p in precios.items()) if precios
               else 'El kit de mejora no esta a la venta.')
        return True

    def f(con, nombre):
        r = _comprar(con, nombre, 10020, n, 1, precios[n])
        return (r['items'][0]['dias'], _cuerpos_refresco(con, nombre)) if r else None
    r = _con_lock(ctx, f)
    if r is None:
        _aviso(ctx, f'No tienes Cash suficiente: hacen falta {precios[n]}.')
        return True
    for x in r[1]:
        ctx.push(*x)
    _aviso(ctx, f'Compraste {n} kit(s) de mejora por {precios[n]} Cash. Tienes {r[0]}.')
    return True


OPS = {
    (0x14, 0x18): h_caducados,
    (0x14, 0x74): h_arma_recogida,
    (0x14, 0x1e): h_descartar,
    (0x14, 0x20): h_mejorar,
    (0x14, 0x4a): h_carrito,
    (0x14, 0x08): _no_disponible(0x09),
    (0x14, 0x0c): h_poner_mejora,
    (0x14, 0x0e): h_quitar_mejora,
    (0x14, 0x2a): h_oferta_comprar,
    (0x14, 0x28): h_cantidades,
    (0x14, 0x30): h_inventario,
    (0x14, 0x32): h_sets,
    (0x14, 0x14): h_guardar_sets,
    (0x14, 0x36): h_personaje,
    (0x14, 0x34): h_ranuras,
    (0x14, 0x38): h_registrar_ranuras,
    (0x14, 0x3a): h_activar_ranura,
    (0x14, 0x3e): h_catalogo,
    (0x14, 0x1c): h_saldo,
    (0x14, 0x6a): h_eco_6a,
    (0x14, 0x04): h_comprar,
    (0x14, 0x22): h_caja_abrir,
    (0x14, 0x24): h_caja_confirmar,
    (0x14, 0x82): h_estado_caja,
    # respuestas constantes en las 26 sesiones grabadas (funcion desconocida)
    (0x14, 0x40): lambda ctx, body: ctx.push(0x14, 0x41, cuerpo16(bytes(5) + struct.pack('<I', version_precios()))),
    (0x14, 0x5a): _constante(0x5b, bytes(16)),
    (0x14, 0x56): _constante(0x57, bytes.fromhex('00362767270000000000000000000000')),
    (0x14, 0x2c): h_oferta,
    (0x14, 0x7c): _constante(0x7d, bytes.fromhex('00010000000000000000000000000000')),
    (0x14, 0x58): _constante(0x59, bytes(16)),     # GUION2: 10/10 respuestas en cero (funcion desconocida)
}


def al_login(ctx):
    """Crea el kit inicial si la cuenta es nueva para este modulo (no empuja nada: el cliente pide)."""
    with ctx.lock:
        _asegurar(ctx.con, ctx.nombre)
