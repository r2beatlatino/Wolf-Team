"""AZOTEA: terrado de noche con una pista baja en el centro, dos casetas en las que se entra y luces calidas en el muro.
Usa el generador de ventisca.py. Se escribe con los equipos a izquierda y derecha, igual para los dos (media vuelta), y al
final se gira un cuarto de vuelta: el rojo queda arriba y el azul abajo, cada uno en fila horizontal.

  python azotea.py      crea datos/mapas/azotea.dat y lo revisa
"""
import math, os, random, sys
import ventisca as V
from ventisca import caja, planta

SALIDA = os.path.join(V.RAIZ, 'datos', 'mapas', 'azotea.dat')
T = lambda r: 'wt_tex\\' + r + '.dtx'
SUELO, MURO, CASETA = T('02_bunker\\02_bunker_concretea01'), T('02_bunker\\02_bunker_concretea04'), T('02_bunker\\02_bunker_concretea05')
CHAPA, PERSIANA, CAJON, PISTA = T('street\\st_metalplate'), T('rose\\rose_steel11'), T('rose\\rose_steel13'), T('w_district\\concrete')
V.MX, V.MZ, V.CORTE, V.MURO = 2200.0, 1700.0, 0.0, 130.0
V.NIEVE, V.HIELO, V.LADRILLO, V.CAJA, V.MURETE = SUELO, MURO, CASETA, CAJON, '-'
V.TIPO = {SUELO: 11, MURO: 11, CASETA: 11, PISTA: 11, CHAPA: 20, PERSIANA: 20, CAJON: 20}
V.ESCALA = {SUELO: 420.0, MURO: 330.0, CASETA: 360.0, PISTA: 400.0, CHAPA: 240.0, PERSIANA: 250.0, CAJON: 110.0}
V.TINTE = {SUELO: (1.12, 1.06, 1.0), MURO: (1.4, 1.3, 1.15), CASETA: (1.5, 1.4, 1.25), PISTA: (.72, .72, .74), CHAPA: (1.1, 1.1, 1.1), PERSIANA: (1.3, 1.25, 1.15), CAJON: (1.2, 1.05, .9)}
V.ENTERAS = {CAJON}
V.TONO_CIELO, V.NIEBLA, V.AMBIENTE = (.16, .2, .34), (22, 28, 46), (88, 88, 94)
V.SALA = planta(-V.MX, V.MX, -V.MZ, V.MZ, (0,) * 4)
ALTA, TECHO_C, HUECO = 110.0, 300.0, 225.0                    # la pista; las casetas, por fuera y por dentro
PISTA_PL = planta(-480, 480, -480, 480, (0,) * 4)
lados = (1, -1); ST = [(s, t) for s in lados for t in lados]
orden = lambda a, b: (min(a, b), max(a, b))
V.PRISMAS = [(PISTA_PL, 0.0, ALTA, MURO, PISTA)] + [(planta(*orden(s * 750, s * 1500), *orden(s * 900, s * 1440), (0,) * 4), 0.0, TECHO_C, CASETA, SUELO) for s in lados]
V.BOCA = 260.0
# dentro de cada caseta: la sala y tres puertas (a la pista, a su equipo y a la del fondo)
V.CUEVAS = [(caja(s * 786, s * 1464, 0.0, HUECO, s * 936, s * 1404), CASETA, CHAPA) for s in lados] + \
           [(caja(s * 1000, s * 1180, 0.0, 212.0, s * 900, s * 936), CASETA, CHAPA) for s in lados] + \
           [(caja(s * 1464, s * 1500, 0.0, 212.0, s * 1180, s * 1350), CASETA, CHAPA) for s in lados] + \
           [(caja(s * 750, s * 786, 0.0, 212.0, s * 1180, s * 1350), CASETA, CHAPA) for s in lados]
V.PILARES = [caja(s * 1130, s * 1240, 0.0, 110.0, s * 1290, s * 1400) for s in lados]       # un bloque dentro, para cubrirse


def cuna(x0, x1, alto, z0, z1):
    """Rampa que sube de x0 (suelo) a x1 (alto)."""
    d = 1 if x1 > x0 else -1; l = math.hypot(x1 - x0, alto); n = (-d * alto / l, abs(x1 - x0) / l, 0.0)
    return caja(x0, x1, 0.0, alto, z0, z1) + [(n, n[0] * x0)]


def de_lado(q): return [((n[2], n[1], n[0]), d) for n, d in q]


CAJAS = [(s * x, s * z, h) for s in lados for x, z, h in        # h: una caja o dos apiladas
         [(900, -330, 220), (1015, -345, 110), (685, 960, 220), (685, 1076, 110), (1560, 560, 110), (420, -1250, 110), (536, -1262, 110), (1700, -1400, 220)]]
AIRES = [(s * a, s * b, s * c, s * d) for s in lados for a, b, c, d in [(1190, 1430, 60, 220), (760, 1000, -760, -600), (1080, 1320, -1330, -1170), (180, 420, 1150, 1310), (180, 420, 1330, 1490), (1560, 1720, -640, -400)]]
BARRERAS = [(s * 1340, s * (250 + 200), 230) for s in lados] + [(s * 1330, -s * 560, 230) for s in lados]       # muros de obra: (x, z, medio largo)
V.MACIZOS = [(caja(x - 55, x + 55, 0.0, h, z - 55, z + 55), CAJON) for x, z, h in CAJAS] + \
            [(caja(a, b, 0.0, 130.0, c, d), PERSIANA) for a, b, c, d in AIRES] + \
            [(caja(x - 18, x + 18, 0.0, 185.0, z - m, z + m), MURO) for x, z, m in BARRERAS] + \
            [(cuna(s * 760, s * 480, ALTA, s * 120, s * 360), MURO) for s in lados] + \
            [(de_lado(cuna(s * 760, s * 480, ALTA, -s * 340, -s * 100)), MURO) for s in lados] + \
            [(caja(s * 1800, s * 1836, 0.0, 120.0, t * 260, t * 1000), MURO) for s, t in ST] + \
            [(caja(s * 1770, s * 1866, 0.0, 330.0, t * 1000, t * 1096), MURO) for s, t in ST] + \
            [(caja(s * 1000, s * 1400, TECHO_C, TECHO_C + 110, s * 1180, s * 1400), CASETA) for s in lados]
V.APARICIONES = [(V.MX - 190, z) for z in (-1120, -820, -500, -180, 180, 500, 820, 1120)]
V.CUNAS, V.MUROS = [], []

V.LUZ_SOL, V.LUZ_CIELO, V.LUZ_ABAJO = (12, 14, 24), (42, 46, 64), (40, 40, 42)
CALIDA, ROJA, AZUL = (245, 178, 92), (225, 62, 34), (58, 100, 235)
PARED = [(x, t * 1700.0, 0.0, -t) for t in lados for x in (-1500.0, -750.0, 0.0, 750.0, 1500.0)]       # faroles del muro: (x, z, hacia donde dan)
PISTA_F = [(x, z, n, m) for s in lados for x, z, n, m in ((s * 480.0, -s * 300.0, s, 0.0), (s * 420.0, s * 480.0, 0.0, s), (-s * 420.0, s * 480.0, 0.0, s))]
PUERTAS = [(s * 1090.0, s * 900.0, 0.0, -s) for s in lados] + [(s * 1500.0, s * 1265.0, s, 0.0) for s in lados] + [(s * 750.0, s * 1265.0, -s, 0.0) for s in lados]
COLUMNAS = [(s * 1770.0, t * 1048.0, -s, 0.0) for s, t in ST]
FAROLES = [(x, 96.0, z, n, m, 620.0) for x, z, n, m in PARED] + [(x, 78.0, z, n, m, 420.0) for x, z, n, m in PISTA_F] + [(x, 246.0, z, n, m, 720.0) for x, z, n, m in PUERTAS] + [(x, 265.0, z, n, m, 900.0) for x, z, n, m in COLUMNAS]
AVISOS = [((s * 2130.0, 270.0, t * 900.0), ROJA if s > 0 else AZUL, 1250.0) for s, t in ST]
BOCAS = []
V.LAMPARAS = [((x + n * 34, y, z + m * 34), CALIDA, r) for x, y, z, n, m, r in FAROLES] + AVISOS + [((s * 1125.0, 205.0, s * 1170.0), (205, 190, 130), 800.0) for s in lados]


def adornos():
    """Lo que solo se ve: la H, los faroles, los ventiladores, los pies de las barreras, las antenas y la ciudad."""
    out = []; A = (0.0, 1.0, 0.0); F = (1.3, 1.3, 1.35)

    def cara(v, n, t, k): out.append((V.orientar(v, n), tuple(map(float, n)), t, k))
    def alza(pts, y, t, k): cara([(x, y, z) for x, z in pts], A, t, k)

    def tabla(a, b, g, t, k):
        d = V._unidad([y - x for x, y in zip(a, b)]); u = V._unidad((d[2], 0.0, -d[0])) if abs(d[1]) < .95 else (1.0, 0.0, 0.0)
        w = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
        e = lambda p, i, j: tuple(p[q] + (u[q] * i + w[q] * j) * g for q in range(3))
        for (i, j), (m, l), n in (((1, -1), (1, 1), u), ((-1, 1), (-1, -1), [-x for x in u]), ((1, 1), (-1, 1), w), ((-1, -1), (1, -1), [-x for x in w])):
            cara([e(a, i, j), e(a, m, l), e(b, m, l), e(b, i, j)], n, t, k)

    def luz(p, r, tono, n):
        u = (1.0, 0.0, 0.0) if abs(n[0]) < .9 else (0.0, 0.0, 1.0); w = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
        cara([tuple(p[q] + (u[q] * i + w[q] * j) * r for q in range(3)) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], n, SUELO, tuple(8 + v / 4 for v in tono))
    aro = lambda r, i, n, cx=0.0, cz=0.0: (cx + r * math.cos(2 * math.pi * i / n), cz + r * math.sin(2 * math.pi * i / n))
    P = (2.6, 2.6, 2.5)
    for i in range(32): alza([aro(a, i + b, 32) for a, b in ((330, 0), (330, 1), (352, 1), (352, 0))], ALTA + .6, SUELO, P)
    for x0, x1, z0, z1 in ((-150, 150, 80, 125), (-150, 150, -125, -80), (-22, 22, -80, 80)): alza([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], ALTA + .6, SUELO, P)   # la H, de cara a los equipos
    for a, b in zip(PISTA_PL, PISTA_PL[1:] + PISTA_PL[:1]):              # canto claro de la pista
        l = math.hypot(b[0] - a[0], b[1] - a[1]); d = ((b[0] - a[0]) / l, (b[1] - a[1]) / l); en = lambda g, h: (a[0] + d[0] * g - d[1] * h, a[1] + d[1] * g + d[0] * h)
        alza([en(8, 8), en(l - 8, 8), en(l - 8, 22), en(8, 22)], ALTA + .6, SUELO, (2.0, 1.7, 1.1))
    for a, b, c, d in AIRES:                                            # ventiladores encima de las maquinas
        (a, b), (c, d) = orden(a, b), orden(c, d); largo = max(b - a, d - c); m = 2
        for i in range(m):
            cx, cz = ((a + b) / 2, c + (d - c) * (i + .5) / m) if d - c > b - a else (a + (b - a) * (i + .5) / m, (c + d) / 2)
            alza([aro(66, j, 12, cx, cz) for j in range(12)], 130.8, CHAPA, (1.2, 1.3, 1.3)); alza([aro(55, j, 12, cx, cz) for j in range(12)], 131.4, SUELO, (.2, .24, .24))
            for j in range(6): alza([aro(51, j * 2, 12, cx, cz), aro(51, j * 2 + .8, 12, cx, cz), (cx, cz)], 132.0, CHAPA, (.9, 1.0, 1.0))
    def bloque(x0, x1, y0, y1, z0, z1, t, k):
        for v, n in V.lados(caja(x0, x1, y0, y1, z0, z1)): cara(v, n, t, k)
    for a, b, c, d in AIRES:                                            # rejilla en los dos lados largos
        (a, b), (c, d) = orden(a, b), orden(c, d)
        for i in range(5):
            y = 28 + i * 17
            if b - a > d - c:
                for z, n in ((c - .7, -1), (d + .7, 1)): cara([(a + 70, y, z), (b - 70, y, z), (b - 70, y + 9, z), (a + 70, y + 9, z)], (0, 0, n), SUELO, (.18, .18, .2))
            else:
                for x, n in ((a - .7, -1), (b + .7, 1)): cara([(x, y, c + 70), (x, y, d - 70), (x, y + 9, d - 70), (x, y + 9, c + 70)], (n, 0, 0), SUELO, (.18, .18, .2))
    for x, y, z, n, m, _ in FAROLES:                                    # farol: caja y cristal encendido
        u = (m, n); e = lambda a, h, g: (x + u[0] * a + n * g, y + h, z + u[1] * a + m * g)
        x0, x1 = sorted((x + n * 1 - abs(u[0]) * 17, x + n * 9 + abs(u[0]) * 17)); z0, z1 = sorted((z + m * 1 - abs(u[1]) * 17, z + m * 9 + abs(u[1]) * 17))
        bloque(min(x0, x1), max(x0, x1), y - 12, y + 12, z0, z1, CHAPA, (1.2, 1.1, 1.0)); cara([e(-13, -9, 10), e(13, -9, 10), e(13, 9, 10), e(-13, 9, 10)], (n, 0, m), SUELO, (9, 6.5, 3.4))
    for x, z, m in BARRERAS:                                            # pies en cuna de las barreras
        for i in (-1, -.34, .34, 1):
            for s in lados:
                g = z + i * (m - 24); X = x + s * 18.5
                cara([(X, 42, g - 14), (X, 42, g + 14), (X + s * 34, 1, g + 14), (X + s * 34, 1, g - 14)], V._unidad((s * 41, 34, 0)), MURO, (1.5, 1.4, 1.25))
                for k in lados: cara([(X, 42, g + k * 14), (X + s * 34, 1, g + k * 14), (X, 1, g + k * 14)], (0, 0, k), MURO, (1.2, 1.1, 1.0))
    for s in lados:                                                     # alero de la caseta, rejillas, parabolica y mastiles
        (a, b), (c, d) = orden(s * 734, s * 1516), orden(s * 884, s * 1456)
        for x0, x1, z0, z1 in ((a, b, c, c + 16), (a, b, d - 16, d), (a, a + 16, c + 16, d - 16), (b - 16, b, c + 16, d - 16)): bloque(x0, x1, TECHO_C - 22, TECHO_C + 14, z0, z1, CASETA, (1.7, 1.6, 1.4))
        for x in (860, 1360):
            for i in range(5): y = 205 + i * 12; Z = s * 899.2; cara([(s * x - 38, y, Z), (s * x + 38, y, Z), (s * x + 38, y + 7, Z), (s * x - 38, y + 7, Z)], (0, 0, -s), SUELO, (.2, .2, .22))
        x, y, z = s * 1080.0, TECHO_C + 190, s * 1290.0; tabla((x, TECHO_C + 110, z), (x, y, z), 6, CHAPA, F); n = V._unidad((-s * .5, .5, -s)); u = V._unidad((n[2], 0.0, -n[0])); w = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
        r = [tuple((x, y, z)[q] + 60 * (u[q] * math.cos(j * math.pi / 6) + w[q] * math.sin(j * math.pi / 6)) + 22 * n[q] for q in range(3)) for j in range(12)]
        for j in range(12):
            k = [r[j], r[(j + 1) % 12], (x, y, z)]; p, q = [k[1][i] - k[0][i] for i in range(3)], [k[2][i] - k[0][i] for i in range(3)]; m = V._unidad((p[1] * q[2] - p[2] * q[1], p[2] * q[0] - p[0] * q[2], p[0] * q[1] - p[1] * q[0]))
            cara(k, m, CHAPA, (1.6, 1.6, 1.6)); cara(k, [-i for i in m], CHAPA, (1.3, 1.3, 1.3))
        for x, h in ((1240, 420), (1330, 560)): tabla((s * x, TECHO_C + 110, s * 1300), (s * x, TECHO_C + h, s * 1300), 4, CHAPA, F); luz((s * x, TECHO_C + h + 2, s * 1300), 9, ROJA, A)
        for x, h in ((1240, 300), (1330, 400)): tabla((s * x - 34, TECHO_C + h, s * 1300), (s * x + 34, TECHO_C + h, s * 1300), 2.5, CHAPA, F)
    for (x, y, z), tono, _ in AVISOS:                                   # barra del color del equipo en su muro
        s = 1 if x > 0 else -1; cara([(s * 2198.6, 92, z - 150), (s * 2198.6, 92, z + 150), (s * 2198.6, 108, z + 150), (s * 2198.6, 108, z - 150)], (-s, 0, 0), SUELO, tuple(3 + v / 22 for v in tono))
    az = random.Random(23)
    for a, b in zip(V_SALA, V_SALA[1:] + V_SALA[:1]):                   # la ciudad, en dos filas, y el remate del muro
        l = math.hypot(b[0] - a[0], b[1] - a[1]); d = ((b[0] - a[0]) / l, (b[1] - a[1]) / l); n = (-d[1], 0.0, d[0]); L = V.MURO
        en = lambda u, y, e: (a[0] + d[0] * u + n[0] * e, y, a[1] + d[1] * u + n[2] * e)
        for g, hs, hueco, k in ((.8, (60, 190), (0, 0, 40), .30), (2.6, (110, 430), (90, 170, 300), .42)):
            x = az.uniform(0, 60)
            while x < l - 60:
                w = min(az.uniform(150, 320) * (1 if az.random() < .8 else .6), l - x); h = L + az.uniform(*hs)
                cara([en(x, L, g), en(x + w, L, g), en(x + w, h, g), en(x, h, g)], n, MURO, (k, k * 1.08, k * 1.45))
                if g > 1 and az.random() < .6: cara([en(x + w * .25, h, g), en(x + w * .6, h, g), en(x + w * .6, h + 26, g), en(x + w * .25, h + 26, g)], n, MURO, (k, k * 1.08, k * 1.45))
                if g > 1 and h > L + 260: cara([en(x + w * .5 - 4, h + 28, g), en(x + w * .5 + 4, h + 28, g), en(x + w * .5 + 4, h + 36, g), en(x + w * .5 - 4, h + 36, g)], n, SUELO, (14, 1.5, 1))
                for j in range(int((h - L - 20) // 34)):
                    viva = az.random() < .55
                    for i in range(int((w - 16) // 24)):
                        if viva and az.random() < (.5 if g > 1 else .22):
                            u, y, q = x + 12 + i * 24, L + 14 + j * 34, az.uniform(1.8, 4.5); c = az.choice(((1, .84, .5), (1, .88, .62), (.8, .92, 1)))
                            cara([en(u, y, g + .8), en(u + 13, y, g + .8), en(u + 13, y + 12, g + .8), en(u, y + 12, g + .8)], n, SUELO, tuple(q * v for v in c))
                x += w + az.choice(hueco)
        cara([en(0, L - 14, 3.6), en(l, L - 14, 3.6), en(l, L, 3.6), en(0, L, 3.6)], n, MURO, (1.9, 1.75, 1.5))
    return out


V_SALA = V.SALA
_CAMINO = [(s * (760 - 28 * k), ALTA * k / 10, s * 240) for s in lados for k in range(1, 10)] + [(-s * 220, ALTA * k / 10, s * (760 - 28 * k)) for s in lados for k in range(1, 10)] + [(0, ALTA, 0)] + \
          [(s * x, 0, s * z) for s in lados for x, z in ((1090, 850), (1090, 918), (1090, 1000), (1300, 1265), (1482, 1265), (1600, 1265), (850, 1265), (768, 1265), (620, 1265), (2000, 0), (1800, 0), (1500, 0), (1000, 0), (0, 900), (1920, 1300))]


# ------------------------------------------------------------- el cuarto de vuelta
def g2(p): return (-p[1], p[0])
def g3(p): return (-p[2], p[1], p[0])
def gc(q): return [(g3(n), d) for n, d in q]


V.FRENTE, V.MX, V.MZ, V.SALA = 'z', V.MZ, V.MX, [g2(p) for p in V.SALA]
V.PRISMAS = [([g2(p) for p in q[0]], *q[1:]) for q in V.PRISMAS]
V.CUEVAS, V.PILARES, V.MACIZOS = [(gc(q), *r) for q, *r in V.CUEVAS], [gc(q) for q in V.PILARES], [(gc(q), t) for q, t in V.MACIZOS]
V.LAMPARAS, V.APARICIONES = [(g3(p), *r) for p, *r in V.LAMPARAS], [g2(p) for p in V.APARICIONES]
V._PR = [V.cuerpo(pl, y0, y1) for pl, y0, y1, _, _ in V.PRISMAS] + [q for q, _ in V.MACIZOS]
V._CU = [q for q, _, _ in V.CUEVAS]
V.adornos = lambda: [([g3(p) for p in v], g3(n), *r) for v, n, *r in adornos()]
V.camino = lambda: [g3(p) for p in _CAMINO]


def lee_del_juego():
    import mmap, extraer_datos as E
    sys.path.insert(0, V.RAIZ); import jugar
    f = open(os.path.join(jugar.carpeta_juego(jugar.leer_config()), 'wolf.xfs'), 'rb'); mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ); ind = E._indice(mm)
    return lambda k: E._leer(mm, *ind[k])


if __name__ == '__main__':
    datos = V.F.escribir(V.crear(lee_del_juego()('root/worlds/retailmultiplayer/storage.dat')))
    with open(SALIDA, 'wb') as f: f.write(datos)
    mal = V.revisar(datos); s = V.F.leer(datos); o = s['solidos'][-1]
    print(f"{len(datos)} bytes, {len(o['poligonos'])} caras, {len(o['nodos'])} nodos, vertices {[len(b['vertices']) for b in s['bloques']]}")
    if mal: sys.exit('MAL: ' + '; '.join(mal[:12]))
    print('OK', SALIDA)
