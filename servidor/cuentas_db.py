"""BLOQUE 6 - Cuentas propias: base de datos LOCAL (SQLite) de cuentas y partidas.

Cada cuenta se crea sola la primera vez que entra, con los mismos valores que da el servidor
Veterano a todas las cuentas (experiencia 1.000.000, dinero 5.000.000, nivel 0x3d) y los
contadores en cero. Al terminar cada partida se guardan sus resultados y se suman a la cuenta.

Campos del juego que salen de aqui (verificados con las capturas online):
  PERFIL 13/35 (128 B, llega tras el login):
    [1] [L][nombre UTF-16]   [26:30] experiencia   [30:34] [34:38] otras dos (no tocamos)
    [46:50] dinero   [51] nivel
    [64:68] derrotas  [68:72] victorias  [76:80] muertes  [80:84] kills  [84:88] [88:92] (sin identificar)  [92:96] partidas (*)
  RESULTADOS 16/33 (48 B):
    [1:5] experiencia  [9:13] puntos ganados  [13:17] dinero  [17] nivel
    [18:20] duracion de la partida (s)  [37:41] muertes  [41:45] kills
  RESULTADOS 16/1b (128 B): lo mismo corrido 1 byte ([2:6], [10:14], [14:18], [18], [19:21]).
(*) supuesto: los dos contadores sin identificar y 'partidas' no se pudieron confirmar.
"""
import os, sqlite3, time, threading
from pathlib import Path

# Los tests usan otra base (variable WV_CUENTAS_DB) para no ensuciar las cuentas reales.
DB_PATH = Path(os.environ.get('WV_CUENTAS_DB') or Path(__file__).resolve().parent / 'datos' / 'cuentas_local.db')

EXP_INICIAL = 1_000_000
DINERO_INICIAL = 5_000_000
NIVEL_INICIAL = 0x3d

# NIVELES = los 67 rangos del cliente Veterano (authgrademark.txt: 0 Recluta ... 56 Coronel Top, 57-61 generales,
# 62-66 "Superior"). El cliente no trae la experiencia: la sacamos de la pagina OFICIAL de Softnyx (GameInfo/Grade.aspx,
# coincide con otra lista de 2011). El Veterano no la usa (pone a todas las cuentas en 61); el servidor local SI.
#  - 0..56: por experiencia (tabla de abajo, numeros oficiales).
#  - 57..61 generales: desde 30.000.000 (oficial) y por PUESTO entre los generales (porcentajes, ver PORCENTAJES).
#  - 62..66 "Superior" = los "Martial" de Softnyx: desde 50.000.000, mismos porcentajes.
# Los rangos que Softnyx agrego despues (Coronel de Guerra Especial, Union, Imperial) no existen en este cliente.
EXP_RANGO = [0, 2000, 2500, 3500, 5000, 7000, 9500, 12500, 16000, 20000, 24500, 29500, 35000, 41000, 47500, 54500,
             62000, 70000, 79000, 89000, 101000, 116000, 135000, 159000, 189000, 226000, 271000, 325000, 389000,
             464000, 551000, 641000, 745000, 865000, 1010000, 1180000, 1375000, 1595000, 1845000, 2125000, 2435000,
             2775000, 3150000, 3560000, 4005000, 4485000, 5010000, 5580000, 6195000, 6855000, 7570000, 8340000,
             9165000, 10045000, 10990000, 12000000, 13075000]          # niveles 0..56
EXP_GENERAL = 30_000_000
EXP_SUPERIOR = 50_000_000
# Generales por PUESTO entre todos los que llegaron al minimo (pagina oficial de Softnyx): el 5 % de arriba
# = General de la Armada (+4), hasta el 15 % = General (+3), hasta el 35 % = Teniente General (+2), hasta el 60 % =
# Mayor General (+1), el resto General de Brigada. Redondeo hacia ARRIBA: con pocos jugadores el 1o llega arriba.
PORCENTAJES = [(0.05, 4), (0.15, 3), (0.35, 2), (0.60, 1)]
NIVEL_MAX = 66
# Nombres de los 67 rangos del Veterano (los muestra el juego; aqui solo para los avisos de los comandos de prueba).
RANGOS = ['Recluta', 'Soldado Junior', 'Soldado', 'Soldado Senior', 'Soldado Top', 'Soldado Primera Clase Junior',
          'Soldado Primera Clase', 'Soldado Primera Clase Senior', 'Soldado Primera Clase Top', 'Cabo Junior', 'Corporal',
          'Cabo', 'Cabo Top', 'Sargento Junior', 'Sargento', 'Sargento Senior', 'Sargento Top', 'Primer Sargento Junior',
          'Primer Sargento', 'Primer Sargento Senior', 'Primer Sargento Top', 'Sargento Primera Clase Junior',
          'Sargento Primera Clase', 'Sargento Primera Clase Senior', 'Sargento Primera Clase Top', 'Sargento Mayor Junior',
          'Sargento Mayor', 'Sargento Mayor Senior', 'Sargento Mayor Top', 'Primer Sargento Mayor Junior',
          'Primer Sargento Mayor', 'Primer Sargento Mayor Senior', 'Primer Sargento Mayor Top', 'Subteniente Junior',
          'Subteniente', 'Subteniente Senior', 'Subteniente Top', 'Teniente Junior', 'Teniente', 'Teniente Senior',
          'Teniente Top', 'Capitan Junior', 'Capitan', 'Capitan Senior', 'Capitan Top', 'Mayor Junior', 'Mayor',
          'Mayor Senior', 'Mayor Top', 'Teniente Coronel Junior', 'Teniente Coronel', 'Teniente Coronel Senior',
          'Teniente Coronel Top', 'Coronel Junior', 'Coronel', 'Coronel Senior', 'Coronel Top', 'Brigadier General',
          'Major General', 'Teniente General', 'General', 'General de la Armada', 'General de Brigada Superior',
          'General de Division Superior', 'Teniente General Superior', 'General Superior', 'General del Ejercito Superior']


def niveles_activos():
    """La tabla de Softnyx manda solo en el servidor de verdad (launcher.py pone WV_NIVELES=1). En las pruebas y
    al reproducir grabaciones se queda el nivel del Veterano real: 61 para todos."""
    import os
    return os.environ.get('WV_NIVELES') == '1'


def nivel_inicio():
    return 0 if niveles_activos() else NIVEL_INICIAL      # GP 0 = Recluta


def siguiente_gp(nivel):
    """GP que pide el rango siguiente: el juego lo muestra como "siguiente N" bajo la barra de GP (perfil [46])."""
    if nivel < 56:
        return exp_para_nivel(nivel + 1)
    return EXP_GENERAL if nivel == 56 else EXP_SUPERIOR if nivel < 62 else EXP_SUPERIOR


def exp_inicio():
    """ORO de una cuenta nueva (columna experiencia; 1.000.000 como el Veterano). El rango va por el GP (puntos)."""
    import os
    return int(os.environ.get('WV_EXP_INICIO', EXP_INICIAL))


def exp_para_nivel(n):
    """Experiencia minima del nivel n (los generales ademas dependen del puesto)."""
    n = max(0, min(NIVEL_MAX, int(n)))
    return EXP_RANGO[n] if n <= 56 else EXP_GENERAL if n <= 61 else EXP_SUPERIOR


def nivel_por_exp(exp):
    """Nivel solo por experiencia (sin ranking): 0..56, 57 o 62."""
    if exp >= EXP_SUPERIOR:
        return 62
    if exp >= EXP_GENERAL:
        return 57
    n = 0
    while n < 56 and exp >= EXP_RANGO[n + 1]:
        n += 1
    return n


def niveles_con_ranking(cuentas):
    """cuentas = [(nombre, experiencia)] -> {nombre: nivel}, con los porcentajes de generales y de "Superior"."""
    import math
    out = {nm: nivel_por_exp(e) for nm, e in cuentas}
    for base, minimo in ((57, EXP_GENERAL), (62, EXP_SUPERIOR)):
        grupo = [nm for e, nm in sorted([(e, nm) for nm, e in cuentas if out[nm] == base and e >= minimo], reverse=True)]
        n = len(grupo)
        for i, nm in enumerate(grupo):
            for frac, sube in PORCENTAJES:
                if i < math.ceil(n * frac):
                    out[nm] = base + sube
                    break
    return out

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS cuentas (
    nombre      TEXT PRIMARY KEY,
    experiencia INTEGER NOT NULL,
    dinero      INTEGER NOT NULL,
    nivel       INTEGER NOT NULL,
    kills       INTEGER NOT NULL DEFAULT 0,
    muertes     INTEGER NOT NULL DEFAULT 0,
    partidas    INTEGER NOT NULL DEFAULT 0,
    victorias   INTEGER NOT NULL DEFAULT 0,
    derrotas    INTEGER NOT NULL DEFAULT 0,
    empates     INTEGER NOT NULL DEFAULT 0,
    creada      REAL NOT NULL,
    ultima_vez  REAL
);
CREATE TABLE IF NOT EXISTS partidas (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    sala      TEXT,
    inicio    REAL,
    fin       REAL,
    duracion  INTEGER,
    motivo    TEXT,
    puntos_rojo INTEGER,
    puntos_azul INTEGER
);
CREATE TABLE IF NOT EXISTS partida_jugadores (
    partida_id  INTEGER REFERENCES partidas(id),
    nombre      TEXT,
    equipo      INTEGER,
    kills       INTEGER,
    muertes     INTEGER,
    resultado   TEXT,          -- 'victoria' / 'derrota' / 'empate' / 'abandono'
    exp_ganada  INTEGER,
    puntos_ganados INTEGER
);
"""


def exp_por_partida(kills, resultado, duracion):
    """FORMULA PROVISIONAL NUESTRA (la real no se puede deducir con una sola partida grabada):
    20 por minuto jugado + 20 por kill + 100 si gana (abandono: nada)."""
    if resultado in ('abandono', 'invalida'):   # invalida: el rival abandono (real: "No se entregan GP, oro ni victoria")
        return 0
    return 20 * (max(0, int(duracion)) // 60) + 20 * max(0, kills) + (100 if resultado == 'victoria' else 0)


def _bonificacion(con, nombre):
    """EX-Items (GP Plus, Gold Plus, Penalty Zero...). Sin tablas de inventario: nada extra."""
    import inventario
    try:
        return inventario.bonificacion(con, nombre)
    except sqlite3.OperationalError:
        return 0, 0, False


def abrir(path):
    """Conexion a la base comun, sin bloqueos colgados (en el juego hubo 'database is locked':
    una escritura quedo abierta y el servidor principal y el de amigos se trabaron):
      - isolation_level=None (AUTOCOMMIT): cada cambio se guarda al instante; el commit()
        de los modulos no hace nada y nunca queda una transaccion abierta.
      - WAL: leer y escribir a la vez desde dos conexiones no se bloquean.
      - busy_timeout: si otra conexion esta escribiendo, espera en vez de fallar."""
    con = sqlite3.connect(str(path), check_same_thread=False, timeout=15, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        con.execute('PRAGMA journal_mode=WAL')
    except sqlite3.OperationalError:
        pass
    con.execute('PRAGMA busy_timeout=15000')
    return con


_COMPARTIDAS = {}

def compartida(path=None):
    """UNA sola conexion por base en todo el proceso (principal + amigos + modulos corren en el
    mismo hilo asyncio). Con dos conexiones, una lectura a medias en una bloqueaba las
    escrituras de la otra ('database is locked')."""
    k = str(Path(path or DB_PATH).resolve())
    if k not in _COMPARTIDAS:
        Path(k).parent.mkdir(parents=True, exist_ok=True)
        _COMPARTIDAS[k] = abrir(k)
    return _COMPARTIDAS[k]


class Cuentas:
    def __init__(self, path=None):
        self.path = Path(path or DB_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()        # reentrante: un modulo con el lock puede llamar a cuenta()
        self.db = compartida(self.path)
        self.db.executescript(_ESQUEMA)
        cols = {r[1] for r in self.db.execute('PRAGMA table_info(cuentas)')}
        if 'puntos' not in cols:          # agregado despues (bases ya creadas): puntos acumulados
            self.db.execute('ALTER TABLE cuentas ADD COLUMN puntos INTEGER NOT NULL DEFAULT 0')
            self.db.execute('UPDATE cuentas SET puntos=(SELECT COALESCE(SUM(puntos_ganados),0) '
                            'FROM partida_jugadores j WHERE j.nombre=cuentas.nombre)')
        self._ajustar_niveles()
        self.db.commit()

    def _ajustar_niveles(self, nombre=None):
        """El nivel sale de la experiencia y, para los generales, del puesto en el ranking (todas las cuentas)."""
        if not niveles_activos():
            return
        # El RANGO va por el GP (columna puntos), no por el oro (columna experiencia): perfil real de ApodoA01 en el
        # online = oro 898.630 [26] y GP 1.260 [42]; el juego dibuja la barra "GP" con [42].
        todas = self.db.execute('SELECT nombre, puntos FROM cuentas').fetchall()
        for nm, nv in niveles_con_ranking([(r[0], r[1]) for r in todas]).items():
            self.db.execute('UPDATE cuentas SET nivel=? WHERE nombre=? AND nivel<>?', (nv, nm, nv))

    def cuenta(self, nombre):
        """Devuelve la cuenta (dict); si no existe la crea con los valores iniciales."""
        with self._lock:
            r = self.db.execute('SELECT * FROM cuentas WHERE nombre=?', (nombre,)).fetchone()
            if r is None:
                ahora = time.time()
                self.db.execute('INSERT INTO cuentas (nombre, experiencia, dinero, nivel, creada, ultima_vez) '
                                'VALUES (?,?,?,?,?,?)', (nombre, exp_inicio(), DINERO_INICIAL, nivel_inicio(), ahora, ahora))
                self.db.commit()
                r = self.db.execute('SELECT * FROM cuentas WHERE nombre=?', (nombre,)).fetchone()
            return dict(r)

    def ver(self, nombre):
        """Como cuenta() pero SIN crearla (para ver el perfil de otro que no existe aqui)."""
        with self._lock:
            r = self.db.execute('SELECT * FROM cuentas WHERE nombre=?', (nombre,)).fetchone()
            if r is not None:
                return dict(r)
        return {'nombre': nombre, 'experiencia': EXP_INICIAL, 'dinero': DINERO_INICIAL, 'nivel': NIVEL_INICIAL,
                'kills': 0, 'muertes': 0, 'partidas': 0, 'victorias': 0, 'derrotas': 0, 'empates': 0, 'puntos': 0}

    def tocar(self, nombre):
        self.cuenta(nombre)
        with self._lock:
            self.db.execute('UPDATE cuentas SET ultima_vez=? WHERE nombre=?', (time.time(), nombre))
            self.db.commit()

    def guardar_partida(self, sala, inicio, fin, motivo, puntos, jugadores):
        """jugadores = [{'nombre','equipo','kills','muertes','resultado'}]. Suma a cada cuenta y
        devuelve {nombre: {'antes': cuenta, 'despues': cuenta, 'exp', 'puntos', 'duracion'}}."""
        duracion = max(0, int(round(fin - inicio))) if inicio else 0
        antes = {j['nombre']: self.cuenta(j['nombre']) for j in jugadores}
        ganado = {}
        with self._lock:
            cur = self.db.execute('INSERT INTO partidas (sala, inicio, fin, duracion, motivo, puntos_rojo, puntos_azul) '
                                  'VALUES (?,?,?,?,?,?,?)', (sala, inicio, fin, duracion, motivo,
                                                             puntos.get(1, 0), puntos.get(2, 0)))
            pid = cur.lastrowid
            for j in jugadores:
                exp = exp_por_partida(j['kills'], j['resultado'], duracion)
                mas_gp, mas_oro, sin_castigo = _bonificacion(self.db, j['nombre'])
                exp, pts = exp * (100 + mas_oro) // 100, 2 * exp * (100 + mas_gp) // 100
                ganado[j['nombre']] = exp, pts
                self.db.execute('INSERT INTO partida_jugadores VALUES (?,?,?,?,?,?,?,?)',
                                (pid, j['nombre'], j['equipo'], j['kills'], j['muertes'], j['resultado'], exp, pts))
                self.db.execute(
                    'UPDATE cuentas SET experiencia=experiencia+?, puntos=puntos+?, kills=kills+?, muertes=muertes+?, '
                    'partidas=partidas+1, victorias=victorias+?, derrotas=derrotas+?, empates=empates+? '
                    'WHERE nombre=?',
                    (exp, pts, j['kills'], j['muertes'], int(j['resultado'] == 'victoria'),   # 'invalida': ni victoria ni derrota
                     int(j['resultado'] == 'derrota' or (j['resultado'] == 'abandono' and not sin_castigo)), int(j['resultado'] == 'empate'), j['nombre']))
                self._ajustar_niveles(j['nombre'])          # sube de nivel con la experiencia ganada
            self.db.commit()
        out = {}
        for j in jugadores:
            exp, pts = ganado[j['nombre']]
            out[j['nombre']] = {'antes': antes[j['nombre']], 'despues': self.cuenta(j['nombre']),
                                'exp': exp, 'puntos': pts, 'duracion': duracion}
        return out

    def poner_experiencia(self, nombre, exp):
        """COMANDOS DE PRUEBA (/gp, /nivel...): fija el GP y recalcula los niveles. Devuelve el nivel."""
        with self._lock:
            self.cuenta(nombre)
            self.db.execute('UPDATE cuentas SET puntos=? WHERE nombre=?', (max(0, int(exp)), nombre))
            self._ajustar_niveles()
            self.db.commit()
            return self.db.execute('SELECT nivel FROM cuentas WHERE nombre=?', (nombre,)).fetchone()[0]

    def historial(self, nombre, n=10):
        with self._lock:
            return [dict(r) for r in self.db.execute(
                'SELECT p.*, j.equipo, j.kills, j.muertes, j.resultado, j.exp_ganada FROM partida_jugadores j '
                'JOIN partidas p ON p.id=j.partida_id WHERE j.nombre=? ORDER BY p.id DESC LIMIT ?', (nombre, n))]


# ---------------- cuerpos del juego generados desde la cuenta ----------------

def _u32(v):
    return (max(0, int(v)) & 0xffffffff).to_bytes(4, 'little')


def make_profile_body(plantilla, c):
    """PERFIL 13/35: la plantilla grabada con los datos de la cuenta encima. El nombre lo pone
    rewrite_names (igual que antes); aqui solo los numeros."""
    b = bytearray(plantilla.ljust(128, b'\x00'))
    b[26:30] = _u32(c['experiencia'])
    b[46:50] = _u32(c['dinero'])
    if niveles_activos():                     # [42] GP (barra del perfil) y [46] "siguiente": GP del rango siguiente
        b[42:46] = _u32(c.get('puntos', 0))
        b[46:50] = _u32(siguiente_gp(c['nivel']))
    b[51] = c['nivel'] & 0xff
    b[64:68] = _u32(c.get('derrotas', 0))     # VERIFICADO: CuentaB02 1 derrota, CuentaA01 0 (GUION2/ROPA2)
    b[68:72] = _u32(c.get('victorias', 0))    # VERIFICADO: CuentaA01 1 victoria, CuentaB02 0
    b[76:80] = _u32(c['muertes'])
    b[80:84] = _u32(c['kills'])
    b[92:96] = _u32(c['partidas'])
    return bytes(b)


def perfil_con_nombre(body, nombre):
    """13/35 con el nombre en su largo real (VERIFICADO: PERFILES y AMIGO, apodos de 8 letras: [10]+16 bytes y lo demas
    corrido, 128 B). Rellenarlo con espacios hasta las 9 letras de la grabacion hacia que el juego no se reconociera
    como MASTER de su pride ("CuentaA01 " != "CuentaA01") y escondiera Aceptar, Rechazar, Ceder y Expulsar."""
    u = nombre.encode('utf-16-le')[:60]
    out = body[:1] + bytes([len(u)]) + u + body[2 + body[1]:]
    if len(out) > 128 and not any(out[128:]):
        out = out[:128]
    return out.ljust(max(128, (len(out) + 15) // 16 * 16), b'\x00')


# PERFIL DE OTRO JUGADOR (13/24 -> 13/25), captura GUION. Cuerpo = 00 [L][nombre UTF-16] + cola
# fija; offsets RELATIVOS al fin del nombre (+6 exp, +10 exp2, +18 puntos, +22 dinero,
# +27 nivel, +40 derrotas, +44 victorias, +52 muertes, +56 kills, +68 (?) ).
# Verificado: CuentaA01 (exp 1.000.630, puntos 1260, 16 muertes, 26 kills, 1 victoria) y
# CuentaB02 (1.001.519, 3298, 26 muertes, 0 kills, 1 derrota) = sus resultados de la partida FINAL.
_PERFIL25_COLA = bytes.fromhex(
    '000000000000b6440f0040420f0000000000ec040000404b4c00003d0000000000000000000000000000000001'
    '00000000000000100000001a0000000c000000000000000300000000000000000000000000000000000000000000')


def make_other_profile_body(nombre, c):
    u = nombre.encode('utf-16-le')[:60]
    cola = bytearray(_PERFIL25_COLA)
    cola[6:10] = _u32(c['experiencia'])
    cola[10:14] = _u32(EXP_INICIAL)      # segundo valor (sin identificar; real 1.000.000 / 990.100)
    cola[18:22] = _u32(c.get('puntos', 0))
    cola[22:26] = _u32(siguiente_gp(c['nivel']) if niveles_activos() else c['dinero'])
    cola[27] = c['nivel'] & 0xff
    cola[40:44] = _u32(c.get('derrotas', 0))
    cola[44:48] = _u32(c.get('victorias', 0))
    cola[52:56] = _u32(c['muertes'])
    cola[56:60] = _u32(c['kills'])
    cola[60:64] = _u32(0)
    cola[68:72] = _u32(c.get('partidas', 0))
    out = bytes([0, len(u)]) + u + bytes(cola[:80])   # cola real de 77-82 B (112 B con 9 letras, 96 con 6)
    return out + bytes(-len(out) % 16)


def parse_profile_request(body):
    """13/24: [Lascii][ascii][Lutf16][UTF-16]. Devuelve el nombre pedido."""
    if not body:
        return None
    la = body[0]
    try:
        return body[1:1 + la].decode('latin1') or None
    except Exception:
        return None


def make_result33(c, exp_ganada=0, puntos=0, duracion=0, final=False):
    """16/33. Al pedir resultados (final=False): experiencia de ANTES y contadores nuevos.
    ~10 s despues (final=True): experiencia nueva + puntos ganados + duracion."""
    b = bytearray(48)
    b[1:5] = _u32(c['experiencia'])
    b[13:17] = _u32(c['dinero'])
    b[17] = c['nivel'] & 0xff
    if final:
        b[9:13] = _u32(puntos)
        b[18:20] = (max(0, int(duracion)) & 0xffff).to_bytes(2, 'little')
    if niveles_activos():                     # real (PERFILES): [9] = GP TOTAL (1.260 -> 4.802), [13] = "siguiente"
        b[9:13] = _u32(c.get('puntos', 0))
        b[13:17] = _u32(siguiente_gp(c['nivel']))
    b[37:41] = _u32(c['muertes'])
    b[41:45] = _u32(c['kills'])
    return bytes(b)


def make_result1b(plantilla, c, puntos, duracion):
    """16/1b (pantalla de resultados): la plantilla real con los datos del jugador."""
    b = bytearray(plantilla.ljust(128, b'\x00'))
    b[2:6] = _u32(c['experiencia'])
    b[10:14] = _u32(puntos)
    b[14:18] = _u32(c['dinero'])
    if niveles_activos():
        b[10:14] = _u32(c.get('puntos', 0))
        b[14:18] = _u32(siguiente_gp(c['nivel']))
    b[18] = c['nivel'] & 0xff
    b[19:21] = (max(0, int(duracion)) & 0xffff).to_bytes(2, 'little')
    return bytes(b)
