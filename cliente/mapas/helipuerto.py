"""HELIPUERTO: azotea de noche con una plataforma de aterrizaje en el centro. Diseno original para Deathmatch.
Usa el generador de ventisca.py. Se escribe con los equipos a izquierda y derecha, igual para los dos (media vuelta), y al
final se gira un cuarto de vuelta: el rojo queda arriba y el azul abajo, cada uno en fila horizontal.

  python helipuerto.py      crea datos/mapas/helipuerto.dat y lo revisa
"""
import math, os, random, sys
import ventisca as V
from ventisca import caja, planta

SALIDA = os.path.join(V.RAIZ, 'datos', 'mapas', 'helipuerto.dat')
T = lambda r: 'wt_tex\\' + r + '.dtx'
SUELO, MURO, BLANCO = T('02_bunker\\02_bunker_concretea01'), T('02_bunker\\02_bunker_concretea04'), T('02_bunker\\02_bunker_concretea05')
CHAPA, PERSIANA, CAJON, PISTA = T('street\\st_metalplate'), T('rose\\rose_steel11'), T('rose\\rose_steel13'), T('w_district\\concrete')
V.MX, V.MZ, V.CORTE, V.MURO = 2300.0, 1900.0, 520.0, 120.0
V.NIEVE, V.HIELO, V.LADRILLO, V.CAJA, V.MURETE = SUELO, MURO, BLANCO, CAJON, '-'
V.TIPO = {SUELO: 11, MURO: 11, BLANCO: 11, PISTA: 11, CHAPA: 20, PERSIANA: 20, CAJON: 20}
V.ESCALA = {SUELO: 420.0, MURO: 330.0, BLANCO: 360.0, PISTA: 400.0, CHAPA: 240.0, PERSIANA: 250.0, CAJON: 120.0}
V.TINTE = {SUELO: (.86, 1.02, 1.02), MURO: (1.1, 1.22, 1.2), BLANCO: (1.5, 1.62, 1.58), PISTA: (.6, .7, .7), CHAPA: (1.1, 1.2, 1.2), PERSIANA: (1.4, 1.5, 1.45), CAJON: (1.15, 1.1, 1.0)}
V.ENTERAS = {CAJON}
V.TONO_CIELO, V.NIEBLA, V.AMBIENTE = (.26, .42, .42), (30, 54, 54), (80, 96, 96)
V.SALA = planta(-V.MX, V.MX, -V.MZ, V.MZ, (V.CORTE,) * 4)
ALTA = 240.0                                                  # la plataforma y las dos terrazas
PISTA_PL = planta(-520, 520, -520, 520, (200,) * 4)
lados = (1, -1); ST = [(s, t) for s in lados for t in lados]
orden = lambda a, b: (min(a, b), max(a, b))
V.PRISMAS = [(PISTA_PL, 0.0, ALTA, MURO, PISTA)] + \
            [(planta(-450, 450, *orden(t * 1350, t * V.MZ), (0,) * 4), 0.0, ALTA, BLANCO, SUELO) for t in lados] + \
            [(planta(*orden(s * 1000, s * 1520), *orden(t * 900, t * 1300), (0,) * 4), 0.0, 330.0, BLANCO, SUELO) for s, t in ST] + \
            [(planta(*orden(s * 950, s * 1400), *orden(s * 330, s * 700), (0,) * 4), 0.0, 420.0, BLANCO, SUELO) for s in lados]
V.BOCA = 260.0
PISO, TECHO_B, PIE = V.PISO, V.BAJO, 890.0


def bajada(s, z0, z1):
    l = math.hypot(1520 - PIE, PISO); n = (s * PISO / l, (1520 - PIE) / l, 0.0); m = tuple(-x for x in n)
    return [q for q in caja(s * PIE, s * 1520, 0, 0, z0, z1) if not q[0][1]] + [(n, n[0] * s * 1520 + n[1] * V.BOCA), (m, m[0] * s * 1520)]


def cuna(x0, x1, alto, z0, z1):
    """Rampa que sube de x0 (suelo) a x1 (alto)."""
    d = 1 if x1 > x0 else -1; l = math.hypot(x1 - x0, alto); n = (-d * alto / l, abs(x1 - x0) / l, 0.0)
    return caja(x0, x1, 0.0, alto, z0, z1) + [(n, n[0] * x0)]


V.CUEVAS = [(bajada(s, t * 950, t * 1250), MURO, MURO) for s, t in ST] + \
           [(caja(-PIE, PIE, PISO, TECHO_B, t * 880, t * 1300), MURO, CHAPA) for t in lados] + \
           [(caja(-190, 190, PISO, TECHO_B, t * 450, t * 880), MURO, MURO) for t in lados] + \
           [(caja(-640, 640, PISO, TECHO_B, -450, 450), MURO, CHAPA), (caja(-120, 120, 0.0, 212.0, -520, 520), PERSIANA, CHAPA)]
V.PILARES = [caja(s * 420 - 45, s * 420 + 45, PISO, TECHO_B, t * 1090 - 45, t * 1090 + 45) for s, t in ST] + \
            [caja(s * 300 - 50, s * 300 + 50, PISO, TECHO_B, t * 210 - 50, t * 210 + 50) for s, t in ST]
CAJAS = [(s * x, s * z, b) for s in lados for x, z, b in
         [(640, 690, 0.0), (760, 640, 0.0), (1750, -240, 0.0), (1690, 1480, 0.0), (250, 330, ALTA), (-250, 1560, ALTA), (640, -1180, 0.0)]]
AIRES = [(s * 1300, s * 1540, -s * 170, s * 170) for s in lados] + [(s * 900, s * 1330, -s * 440, -s * 690) for s in lados]        # maquinas de aire
V.MACIZOS = [(caja(x - 60, x + 60, b, b + 120, z - 60, z + 60), CAJON) for x, z, b in CAJAS] + \
            [(caja(a, b, 0.0, 160.0, c, d), PERSIANA) for a, b, c, d in AIRES] + \
            [(cuna(s * 1080, s * 520, ALTA, -s * 60, -s * 300), CHAPA) for s in lados] + \
            [(cuna(s * 1010, s * 450, ALTA, t * 1500, t * 1740), BLANCO) for s, t in ST] + \
            [(caja(-85, 85, ALTA - 26, ALTA, t * 520, t * 1350), CHAPA) for t in lados] + \
            [(caja(s * 110, s * 440, ALTA, ALTA + 105, t * 1350, t * 1376), MURO) for s, t in ST] + \
            [(caja(-130, 130, ALTA, ALTA + 190, t * 1690, t * 1850), BLANCO) for t in lados] + \
            [(caja(s * 1870 - 14, s * 1870 + 14, 0.0, 200.0, t * 420, t * 700), MURO) for s, t in ST] + \
            [(caja(s * 560, s * 860, 0.0, 110.0, -s * 850, -s * 930), PERSIANA) for s in lados]
V.APARICIONES = [(V.MX - 190, z) for z in (-1120, -820, -500, -180, 180, 500, 820, 1120)]
V.CUNAS, V.MUROS = [], []

V.LUZ_SOL, V.LUZ_CIELO, V.LUZ_ABAJO = (16, 24, 25), (44, 62, 62), (38, 42, 42)
CALIDA, ROJA, AZUL, FRIA, VERDE = (235, 190, 125), (225, 62, 34), (58, 100, 235), (120, 165, 165), (105, 165, 130)
PISTA_LUZ = [((s * a, ALTA + 60.0, t * b), FRIA, 620.0) for s, t in ST for a, b in ((400, 400),)]
FOCOS = [((s * 1175.0, 520.0, s * 250.0), CALIDA, 1300.0) for s in lados] + [((t * 350.0, 560.0, t * 1820.0), FRIA, 1500.0) for t in lados]
AVISOS = [((s * 2230.0, 260.0, t * 1250.0), ROJA if s > 0 else AZUL, 1600.0) for s, t in ST] + [((s * 2230.0, 260.0, 0.0), ROJA if s > 0 else AZUL, 1300.0) for s in lados]
BOCAS = [((s * 1610.0, 300.0, t * 1100.0), (235, 70, 52) if s > 0 else (70, 110, 245), 800.0) for s, t in ST]
DENTRO = [((x, TECHO_B - 16, z), k, 900.0) for x, z, k in [(s * 620., t * 1090., CALIDA) for s, t in ST] + [(0., 1090., VERDE), (0., -1090., VERDE), (0., 0., FRIA), (470., 0., ROJA), (-470., 0., AZUL)]] + \
         [((s * 1230.0, 72.0, t * 1100.0), CALIDA, 620.0) for s, t in ST] + [((0.0, 196.0, t * 300.0), VERDE, 600.0) for t in lados]
V.LAMPARAS = PISTA_LUZ + BOCAS + FOCOS + AVISOS + DENTRO


def adornos():
    """Lo que solo se ve: la H, las luces de la pista, los ventiladores, las antenas y, detras del muro, montes y ciudad."""
    out = []; A = (0.0, 1.0, 0.0); F = (1.4, 1.5, 1.5)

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
    P = (2.6, 2.8, 2.6)
    for i in range(32): alza([aro(a, i + b, 32) for a, b in ((330, 0), (330, 1), (362, 1), (362, 0))], ALTA + .6, SUELO, P)
    for x0, x1, z0, z1 in ((-150, 150, 80, 130), (-150, 150, -130, -80), (-24, 24, -80, 80)): alza([(x0, z0), (x1, z0), (x1, z1), (x0, z1)], ALTA + .6, SUELO, P)   # la H, de cara a los equipos
    for a, b in zip(PISTA_PL, PISTA_PL[1:] + PISTA_PL[:1]):              # borde rayado y lucecitas
        l = math.hypot(b[0] - a[0], b[1] - a[1]); d = ((b[0] - a[0]) / l, (b[1] - a[1]) / l); q = int(l // 45)
        for i in range(0, q, 2):
            u, v = l * i / q, l * (i + 1) / q; en = lambda g, h: (a[0] + d[0] * g - d[1] * h, a[1] + d[1] * g + d[0] * h)
            alza([en(u, 6), en(v, 6), en(v, 24), en(u, 24)], ALTA + .6, SUELO, (3.0, 2.1, .4))
    for i in range(8): x, z = aro(440, i + .5, 8); luz((x, ALTA + 1.2, z), 12, (235, 250, 240), A)
    for a, b, c, d in AIRES:                                            # ventiladores encima de las maquinas
        (a, b), (c, d) = orden(a, b), orden(c, d); largo = max(b - a, d - c); m = 2
        for i in range(m):
            cx, cz = ((a + b) / 2, c + (d - c) * (i + .5) / m) if d - c > b - a else (a + (b - a) * (i + .5) / m, (c + d) / 2)
            alza([aro(74, j, 12, cx, cz) for j in range(12)], 160.8, CHAPA, (1.2, 1.3, 1.3)); alza([aro(62, j, 12, cx, cz) for j in range(12)], 161.4, SUELO, (.2, .24, .24))
            for j in range(6): alza([aro(58, j * 2, 12, cx, cz), aro(58, j * 2 + .8, 12, cx, cz), (cx, cz)], 162.0, CHAPA, (.9, 1.0, 1.0))
    for (x, y, z), tono, _ in FOCOS[:2]:
        tabla((x, 420, z), (x, y + 24, z), 8, CHAPA, F); s = 1 if x > 0 else -1; luz((x - s * 10, y + 18, z), 16, tono, (-float(s), 0.0, 0.0))
    for t in lados:                                                     # parabolica y mastil en cada terraza
        x, y, z = t * 60.0, ALTA + 290, t * 1770.0; tabla((x, ALTA + 190, z), (x, y, z), 7, CHAPA, F); n = V._unidad((-.35 * t, .55, -t)); u = V._unidad((n[2], 0.0, -n[0])); w = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
        r = [tuple((x, y, z)[q] + 70 * (u[q] * math.cos(j * math.pi / 6) + w[q] * math.sin(j * math.pi / 6)) + 26 * n[q] for q in range(3)) for j in range(12)]
        for j in range(12):
            k = [r[j], r[(j + 1) % 12], (x, y, z)]; m = V._unidad([(k[1][(q + 1) % 3] - k[0][(q + 1) % 3]) * (k[2][(q + 2) % 3] - k[0][(q + 2) % 3]) - (k[1][(q + 2) % 3] - k[0][(q + 2) % 3]) * (k[2][(q + 1) % 3] - k[0][(q + 1) % 3]) for q in range(3)])
            cara(k, m, CHAPA, (1.8, 1.9, 1.9)); cara(k, [-q for q in m], CHAPA, (1.5, 1.6, 1.6))
        tabla((-t * 80, ALTA + 190, z), (-t * 80, ALTA + 560, z), 5, CHAPA, F); luz((-t * 80, ALTA + 562, z), 9, ROJA, A)
        for s in lados:                                                 # barandilla de las pasarelas
            for y in (ALTA + 45, ALTA + 90): tabla((s * 81, y, t * 520), (s * 81, y, t * 1350), 3, CHAPA, F)
            for z0 in range(540, 1350, 110): tabla((s * 81, ALTA, t * z0), (s * 81, ALTA + 90, t * z0), 3, CHAPA, F)
    for (x, y, z), tono, _ in AVISOS:                                   # balizas sobre el muro
        s = 1 if x > 0 else -1; X = s * (2296.0 if z == 0 else 2040.0); Z = z if z == 0 else (1 if z > 0 else -1) * 1640.0
        n = (-float(s), 0.0, 0.0) if z == 0 else V._unidad((-s, 0.0, -1 if z > 0 else 1)); X, Z = X + n[0] * 6, Z + n[2] * 6; w = (-n[2], 0.0, n[0])
        cara([(X + w[0] * g, h, Z + w[2] * g) for g, h in ((-120, 88), (120, 88), (120, 112), (-120, 112))], n, SUELO, tuple(3 + v / 22 for v in tono))
    for (x, _, z), tono, _ in BOCAS:                                    # marco del color del equipo en cada bajada
        s = 1.0 if x > 0 else -1.0; X = s * 1522.0; k = tuple((v / 130) ** 2 for v in tono)
        for z0, z1, y0, y1 in ((z - 172, z - 150, 0, 282), (z + 150, z + 172, 0, 282), (z - 150, z + 150, 260, 282)): cara([(X, y0, z0), (X, y0, z1), (X, y1, z1), (X, y1, z0)], (s, 0, 0), SUELO, k)
    for (x, y, z), tono, _ in [q for q in DENTRO if q[0][1] < 0 or q[0][1] > 100]: luz((x, y + 14, z), 22, tono, (0.0, -1.0, 0.0))
    az = random.Random(11); alto = lambda x, z: (lambda g: 390 + 70 * math.sin(3 * g + 1) + 42 * math.sin(7 * g) + 20 * math.sin(17 * g + 2))(math.atan2(z, x))
    for a, b in zip(V_SALA, V_SALA[1:] + V_SALA[:1]):                   # montes y ciudad a lo lejos
        l = math.hypot(b[0] - a[0], b[1] - a[1]); d = ((b[0] - a[0]) / l, (b[1] - a[1]) / l); n = (-d[1], 0.0, d[0]); L = V.MURO
        en = lambda u, y, e: (a[0] + d[0] * u + n[0] * e, y, a[1] + d[1] * u + n[2] * e); m = int(l // 110) + 1
        for i in range(m):
            u, v = l * i / m, l * (i + 1) / m; h = [alto(*en(q, 0, 0)[::2]) for q in (u, v)]
            cara([en(u, L, 1.4), en(v, L, 1.4), en(v, h[1], 1.4), en(u, h[0], 1.4)], n, MURO, (.30, .46, .46))
        for _ in range(int(l / 16)):
            u, y = az.uniform(20, l - 20), L + 8 + 150 * az.random() ** 1.6; g = 2.0 + 3 * (1 - (y - L) / 170); z = az.uniform(2, 5); k = az.choice(((1, .85, .5), (1, .9, .65), (.8, 1, .95)))
            cara([en(u, y, 2.6), en(u + g * 2, y, 2.6), en(u + g * 2, y + g, 2.6), en(u, y + g, 2.6)], n, SUELO, tuple(z * q for q in k))
        cara([en(0, L - 16, 1), en(l, L - 16, 1), en(l, L, 1), en(0, L, 1)], n, CHAPA, (1.5, 1.6, 1.6))
    return out


V_SALA = V.SALA
_CAMINO = [(s * (1520 - k * 63), PISO * k / 10, t * 1100) for s, t in ST for k in range(11)] + [(s * 600, PISO, t * 1000) for s, t in ST] + [(0, PISO, t * z) for t in lados for z in (1100, 660, 300)] + [(0, PISO, 0), (560, PISO, 0), (-560, PISO, 0)] + \
          [(s * (1080 - k * 56), ALTA * k / 10, -s * 180) for s in lados for k in range(1, 10)] + [(s * (1010 - k * 56), ALTA * k / 10, t * 1620) for s, t in ST for k in range(1, 10)] + \
          [(0, ALTA, t * z) for t in lados for z in (0, 300, 560, 900, 1300, 1450, 1600)] + [(0, 0, t * z) for t in lados for z in (0, 250, 480, 700)] + [(s * 1700, 0, t * 900) for s, t in ST] + [(s * 1180, 0, 0) for s in lados]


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
