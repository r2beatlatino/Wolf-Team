"""TORRE TORMENTA: lo alto de una torre de telecomunicaciones en obras, de noche. Diseno original para Deathmatch.
Usa el generador de ventisca.py con otras piezas. Se escriben con los equipos a izquierda y derecha, iguales en lo que
cuenta para jugar, y al final se gira todo un cuarto de vuelta: el rojo queda arriba y el azul abajo, cada uno en fila horizontal.

  python torre.py      crea datos/mapas/torre.dat y lo revisa
"""
import math, os, random, sys
import ventisca as V
from ventisca import caja, planta

SALIDA = os.path.join(V.RAIZ, 'datos', 'mapas', 'torre.dat')
T = lambda r: 'wt_tex\\' + r + '.dtx'
SUELO, MURO, LOSA = T('02_bunker\\02_bunker_concretea01'), T('02_bunker\\02_bunker_concretea04'), T('01_gate03\\01_map_gate03_rooftilea02')
CHAPA, CONT, PERSIANA, CAJON = T('street\\st_metalplate'), T('factory\\contain002_b'), T('rose\\rose_steel11'), T('rose\\rose_steel13')
V.MX, V.MZ, V.CORTE, V.MURO = 2300.0, 1750.0, 420.0, 330.0
V.NIEVE, V.HIELO, V.LADRILLO, V.CAJA, V.MURETE = SUELO, MURO, LOSA, CAJON, '-'
V.TIPO = {SUELO: 11, MURO: 11, LOSA: 11, CHAPA: 20, CONT: 20, PERSIANA: 20, CAJON: 20}
V.ESCALA = {SUELO: 420.0, MURO: 330.0, LOSA: 360.0, CHAPA: 240.0, CONT: 240.0, PERSIANA: 250.0, CAJON: 120.0}
V.TINTE = {SUELO: (1.0, 1.04, 1.08), MURO: (1.1, 1.1, 1.08), LOSA: (.85, .92, 1.0), CHAPA: (1, 1, 1), CONT: (1.5, 1.5, 1.5), PERSIANA: (1.2, 1.2, 1.2), CAJON: (1.15, 1.1, 1.0)}
V.ENTERAS = {CAJON}
V.TONO_CIELO, V.NIEBLA, V.AMBIENTE = (.16, .2, .3), (22, 28, 40), (78, 84, 98)
V.SALA = planta(-V.MX, V.MX, -V.MZ, V.MZ, (V.CORTE,) * 4)
ALTA = 240.0                                                  # la terraza de arriba y la base de la antena
BASE = planta(-330, 330, -330, 330, (130,) * 4)


def cuna(x0, x1, alto, z0, z1):
    """Rampa que sube de x0 (suelo) a x1 (alto)."""
    d = 1 if x1 > x0 else -1; l = math.hypot(x1 - x0, alto); n = (-d * alto / l, abs(x1 - x0) / l, 0.0)
    return caja(x0, x1, 0.0, alto, z0, z1) + [(n, n[0] * x0)]


lados = (1, -1)
V.PRISMAS = [(planta(-900, 900, 800, V.MZ, (0,) * 4), 0.0, ALTA, MURO, LOSA), (BASE, 0.0, ALTA, MURO, LOSA)] + \
            [(planta(min(s * 1000, s * 1520), max(s * 1000, s * 1520), -1080, -620, (0,) * 4), 0.0, 340.0, PERSIANA, SUELO) for s in lados] + \
            [(planta(s * 700 - 115, s * 700 + 115, 60, 290, (67,) * 4), 0.0, 270.0, CHAPA, CHAPA) for s in lados] + \
            [(planta(min(s * 1000, s * 1520), max(s * 1000, s * 1520), 600, 1060, (0,) * 4), 0.0, 340.0, PERSIANA, SUELO) for s in lados] + \
            [(planta(1060, 1700, 40, 600, (0,) * 4), 0.0, 300.0, PERSIANA, LOSA)]                       # sala de maquinas (rojo)
V.BOCA = 260.0
V.CUEVAS = []
PISO, TECHO_B, PIE = V.PISO, V.BAJO, 890.0


def bajada(s, z0=-1000, z1=-700):
    l = math.hypot(1520 - PIE, PISO); n = (s * PISO / l, (1520 - PIE) / l, 0.0); m = tuple(-x for x in n)
    return [q for q in caja(s * PIE, s * 1520, 0, 0, z0, z1) if not q[0][1]] + [(n, n[0] * s * 1520 + n[1] * V.BOCA), (m, m[0] * s * 1520)]


def bajada_centro():
    """La tercera entrada: en la cara de la terraza, debajo de la pasarela."""
    l = math.hypot(540, PISO); n = (0.0, 540 / l, -PISO / l); m = tuple(-x for x in n)
    return [q for q in caja(-110, 110, 0, 0, 800, 1340) if not q[0][1]] + [(n, n[2] * 800 + n[1] * 212), (m, m[2] * 800)]


V.CUEVAS = [(bajada(s), MURO, MURO) for s in lados] + [(bajada(s, 680, 980), MURO, MURO) for s in lados] + \
           [(caja(s * 400, s * PIE, PISO, TECHO_B, 680, 980), MURO, CHAPA) for s in lados] + [(bajada_centro(), MURO, MURO), (caja(-400, 400, PISO, PISO + 212, 1340, 1600), MURO, CHAPA)] + \
           [(caja(s * 170, s * 400, PISO, PISO + 212, 420, 1340), MURO, CHAPA) for s in lados] + \
           [(caja(-PIE, PIE, PISO, TECHO_B, -1300, -560), MURO, CHAPA), (caja(-180, 180, PISO, TECHO_B, -560, -300), MURO, MURO), (caja(-620, 620, PISO, TECHO_B, -300, 420), MURO, CHAPA)] + \
           [(caja(1092, 1700, 0.0, 230.0, 230, 410), PERSIANA, CHAPA), (caja(1092, 1420, 0.0, 230.0, 410, 568), PERSIANA, CHAPA), (caja(1300, 1480, 0.0, 230.0, 40, 230), PERSIANA, CHAPA),
            (caja(1060, 1092, 0.0, 230.0, 230, 410), PERSIANA, CHAPA)]
V.PILARES = [caja(s * 430 - 45, s * 430 + 45, PISO, TECHO_B, z - 45, z + 45) for s in lados for z in (-1080, -780, 60)] + \
            [caja(-200, 200, PISO, PISO + 130, -980, -930), caja(-150, 150, PISO, PISO + 130, 60, 110)]      # obra a medio hacer, para cubrirse
CAJAS = [(x - m, x + m, z - m, z + m, h) for x, z, m, h in
         [(s * 700, -420, 60, 120) for s in lados] + [(s * 836, -404, 60, 120) for s in lados] + [(s * 520, 620, 60, 120) for s in lados] + [(s * 1900, -300, 60, 120) for s in lados] +
         [(0, -1180, 60, 120)]]
CAJAS += [(s * 560 - 60, s * 560 + 60, 1240, 1360, None) for s in lados]                                # arriba, en la terraza
CONTENEDORES = [(-1700, -1060, 40, 230), (-1700, -1060, 410, 600)]                                     # lado azul
V.MACIZOS = [(caja(a, b, ALTA if h is None else 0.0, ALTA + 120 if h is None else h, c, d), CAJON) for a, b, c, d, h in CAJAS] + \
            [(caja(a, b, 0.0, 250.0, c, d), CONT) for a, b, c, d in CONTENEDORES] + \
            [(cuna(s * 1480, s * 900, ALTA, 1060, 1380), LOSA) for s in lados] + \
            [(caja(-80, 80, ALTA - 26, ALTA, 330, 800), CHAPA)] + \
            [(caja(s * 490 - 390, s * 490 + 390, ALTA, ALTA + 105, 800, 826), MURO) for s in lados] + \
            [(caja(s * 190 - 45, s * 190 + 45, ALTA, ALTA + 110, t * 190 - 45, t * 190 + 45), MURO) for s in lados for t in lados] + \
            [(caja(s * 170 - 70, s * 170 + 70, 0.0, 150.0, -900, -640), PERSIANA) for s in lados] + \
            [(caja(s * 690 - 130, s * 690 + 130, 0.0, 150.0, 400, 520), PERSIANA) for s in lados] + \
            [(caja(s * 520 - 120, s * 520 + 120, 0.0, 130.0, -232, -206), MURO) for s in lados] + \
            [(caja(s * 1870 - 14, s * 1870 + 14, 0.0, 230.0, z, z + 240), MURO) for s in lados for z in (-760, 640)] + \
            [(caja(-1000, 1000, 232, 290, -560 - 130, -560 - 72), CHAPA), (caja(-1640, -1120, 250, 480, 414, 596), CONT), (caja(1250, 1560, 300, 450, 180, 440), PERSIANA)] + \
            [(caja(-500, 500, ALTA - 24, ALTA, -1560, -1380), CHAPA)] + [(cuna(s * 1000, s * 500, ALTA, -1560, -1380), CHAPA) for s in lados] + \
            [(caja(s * 1250 - 100, s * 1250 + 100, 0.0, 130.0, -1560, -1360), PERSIANA) for s in lados]
V.APARICIONES = [(V.MX - 190, z) for z in (-1120, -820, -500, -180, 180, 500, 820, 1120)]
V.CUNAS, V.MUROS = [], []

V.LUZ_SOL, V.LUZ_CIELO, V.LUZ_ABAJO = (12, 15, 24), (40, 46, 62), (38, 40, 44)
CALIDA, ROJA, FRIA, VERDE = (235, 190, 125), (215, 48, 34), (110, 140, 190), (105, 165, 120)
FOCOS = [((s * 1240.0, 470.0, 800.0), CALIDA, 1750.0) for s in lados] + [((s * 760.0, 480.0, -1250.0), CALIDA, 1750.0) for s in lados] + [((0.0, 520.0, 1500.0), FRIA, 1500.0), ((0.0, 420.0, 600.0), CALIDA, 900.0)]
AVISOS = [((s * 2240.0, 300.0, t * 1250.0), ROJA if s > 0 else (60, 95, 225), 1500.0) for s in lados for t in lados] + [((0.0, 620.0, 0.0), ROJA, 800.0)]
BOCAS = [((s * 1610.0, 300.0, z), (235, 70, 52) if s > 0 else (70, 110, 245), 800.0) for s in lados for z in (-850.0, 830.0)]    # encima de cada bajada
DENTRO = [((x, TECHO_B - 16, z), k, 850.0) for x, z, k in [(-560., -930., CALIDA), (560., -930., CALIDA), (0., -430., VERDE), (-330., 200., FRIA), (330., 200., FRIA)]] + \
         [((1250.0, 212.0, 320.0), VERDE, 650.0)] + [((s * 1230.0, 72.0, z), CALIDA, 620.0) for s in lados for z in (-850.0, 830.0)] + [((s * 640.0, TECHO_B - 16, 830.0), FRIA, 700.0) for s in lados]
DENTRO += [((0.0, PISO + 196, 1480.0), ROJA, 700.0)] + [((s * 285.0, PISO + 196, 820.0), CALIDA, 620.0) for s in lados]
LETREROS = [((s * 690.0, 250.0, 620.0), VERDE if s < 0 else ROJA, 620.0) for s in lados] + [((0.0, 205.0, -1470.0), FRIA, 620.0)]
V.LAMPARAS = LETREROS + BOCAS + FOCOS + AVISOS + DENTRO
_SALA, _MZ = V.SALA, V.MZ
V._PR = [V.cuerpo(pl, y0, y1) for pl, y0, y1, _, _ in V.PRISMAS] + [q for q, _ in V.MACIZOS]
V._CU = [q for q, _, _ in V.CUEVAS]


def adornos():
    """Lo que solo se ve: la antena, los postes de los focos, las barandillas y las luces."""
    out = []

    def tabla(a, b, g, t, tinte):
        """Una barra cuadrada de a a b, de grosor g."""
        d = V._unidad([y - x for x, y in zip(a, b)]); u = V._unidad((d[2], 0.0, -d[0])) if abs(d[1]) < .95 else (1.0, 0.0, 0.0)
        w = (d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0])
        e = lambda p, i, j: tuple(p[k] + (u[k] * i + w[k] * j) * g for k in range(3))
        for (i, j), (k, l), n in (((1, -1), (1, 1), u), ((-1, 1), (-1, -1), [-x for x in u]), ((1, 1), (-1, 1), w), ((-1, -1), (1, -1), [-x for x in w])):
            out.append((V.orientar([e(a, i, j), e(a, k, l), e(b, k, l), e(b, i, j)], n), tuple(n), t, tinte))

    def luz(p, r, tono, n):
        u = (1.0, 0.0, 0.0) if abs(n[0]) < .9 else (0.0, 0.0, 1.0); w = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
        out.append((V.orientar([tuple(p[k] + (u[k] * i + w[k] * j) * r for k in range(3)) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))], n), n, SUELO, tuple(8 + v / 4 for v in tono)))
    F = (1.5, 1.5, 1.6); R = (3.2, .7, .55)
    h0, h1 = ALTA + 110, 1500.0; an = lambda y: 190 - 160 * (y - h0) / (h1 - h0)          # la antena se estrecha
    ys = [h0 + (h1 - h0) * k / 7 for k in range(8)]; esq = ((1, 1), (-1, 1), (-1, -1), (1, -1))
    for k, (a, b) in enumerate(zip(ys, ys[1:])):
        for (p, q), (x, z) in zip(esq, esq[1:] + esq[:1]):
            c = R if k % 2 else F
            tabla((p * an(a), a, q * an(a)), (p * an(b), b, q * an(b)), 9, CHAPA, c)
            tabla((p * an(b), b, q * an(b)), (x * an(b), b, z * an(b)), 5, CHAPA, c); tabla((p * an(a), a, q * an(a)), (x * an(b), b, z * an(b)), 5, CHAPA, c)
    for (x, y, z), tono, _ in FOCOS[:-1]:
        tabla((x, ALTA if z > 1400 else 340.0 if z == 800 else 0.0, z), (x, y + 30, z), 8, CHAPA, F); d = -1 if z > 0 else 1
        tabla((x - 60, y + 22, z + d * 14), (x + 60, y + 22, z + d * 14), 16, CHAPA, F); luz((x - 30, y + 22, z + d * 31), 14, tono, (0.0, 0.0, float(d))); luz((x + 30, y + 22, z + d * 31), 14, tono, (0.0, 0.0, float(d)))
    for (x, y, z), tono, _ in AVISOS[:-1]: luz((x + (58 if x > 0 else -58), y, z), 22, tono, (-1.0 if x > 0 else 1.0, 0.0, 0.0))
    for (x, _, z), tono, _ in BOCAS:                        # marco encendido del color del equipo en cada bajada
        s = 1.0 if x > 0 else -1.0; X = s * 1522.0; k = tuple((v / 130) ** 2 for v in tono)
        for z0, z1, y0, y1 in ((z - 172, z - 150, 0, 282), (z + 150, z + 172, 0, 282), (z - 150, z + 150, 260, 282)):
            out.append((V.orientar([(X, y0, z0), (X, y0, z1), (X, y1, z1), (X, y1, z0)], (s, 0, 0)), (s, 0.0, 0.0), SUELO, k))
    for s in (1, -1): luz((s * 9.5 + 0, 1440, 0), 26, ROJA, (float(s), 0.0, 0.0))
    for (x, y, z), tono, _ in [q for q in DENTRO if not 0 < q[0][1] < 100]: luz((x, y + 14, z), 22, tono, (0.0, -1.0, 0.0))
    for s in (1, -1):                                       # barandilla de la pasarela
        for y in (ALTA + 45, ALTA + 90): tabla((s * 76, y, 330), (s * 76, y, 800), 3, CHAPA, F)
        for z in range(340, 800, 112): tabla((s * 76, ALTA, z), (s * 76, ALTA + 90, z), 3, CHAPA, F)
    for s in (1, -1):                                       # andamio: patas y barandilla de fuera
        for x in (480, 240): 
            for z in (-1550, -1390): tabla((s * x, 0.0, z), (s * x, ALTA - 24, z), 5, CHAPA, F)
        for y in (ALTA + 45, ALTA + 90): tabla((0.0, y, -1556), (s * 500, y, -1556), 3, CHAPA, F)
        for x in range(0, 501, 125): tabla((s * x, ALTA, -1556), (s * x, ALTA + 90, -1556), 3, CHAPA, F)
        for z in (90, 260): tabla((s * 700 - 60, 285, z), (s * 700 + 60, 285, z), 8, CHAPA, F)                  # tuberias de los tanques
        tabla((s * 700, 285, 90), (s * 700, 285, 260), 8, CHAPA, F); tabla((s * 815, 210, 175), (s * 1060, 210, 175), 14, CHAPA, F)
    az = random.Random(4)                                   # la ciudad, detras del muro
    for a, b in zip(_SALA, _SALA[1:] + _SALA[:1]):
        l = math.hypot(b[0] - a[0], b[1] - a[1]); d = ((b[0] - a[0]) / l, (b[1] - a[1]) / l); n = (-d[1], 0.0, d[0]); x = 0.0; capa = 0
        while x < l - 40:
            w = min(az.uniform(110, 290), l - x); h = V.MURO + az.uniform(90, 480); g = 1.0 + capa % 3 * 1.5; capa += 1
            en = lambda u, y, e: (a[0] + d[0] * u + n[0] * e, y, a[1] + d[1] * u + n[2] * e)
            k = az.uniform(.32, .55); out.append((V.orientar([en(x, V.MURO, g), en(x + w, V.MURO, g), en(x + w, h, g), en(x, h, g)], n), n, MURO, (k, k * 1.05, k * 1.2)))
            for i in range(int(w // 34)):
                for j in range(int((h - V.MURO - 30) // 40)):
                    if az.random() < .24:
                        u, y = x + 14 + i * 34, V.MURO + 24 + j * 40; z = az.uniform(2.2, 5.5); tono = az.choice(((1, .84, .5), (1, .84, .5), (.75, .9, 1)))
                        out.append((V.orientar([en(u, y, g + .7), en(u + 13, y, g + .7), en(u + 13, y + 17, g + .7), en(u, y + 17, g + .7)], n), n, SUELO, tuple(z * q for q in tono)))
            x += w + az.choice((0, 0, 30, 70))
    p = (-900.0, 2000.0)                                    # un relampago al fondo
    while p[1] > 820:
        q = (p[0] + az.uniform(-95, 120), p[1] - az.uniform(70, 150)); m = 5 + (p[1] - 800) / 220; z = _MZ - 6
        out.append((V.orientar([(p[0] - m, p[1], z), (p[0] + m, p[1], z), (q[0] + m * .8, q[1], z), (q[0] - m * .8, q[1], z)], (0, 0, -1)), (0.0, 0.0, -1.0), SUELO, (9, 10, 13)))
        if az.random() < .45:
            r = (q[0] + az.choice((-1, 1)) * az.uniform(120, 220), q[1] - az.uniform(90, 170)); out.append((V.orientar([(q[0] - 3, q[1], z), (q[0] + 3, q[1], z), (r[0] + 1, r[1], z), (r[0] - 1, r[1], z)], (0, 0, -1)), (0.0, 0.0, -1.0), SUELO, (6, 7, 10)))
        p = q
    L = V.MURO                                              # borde metalico de los muros
    for a, b in zip(_SALA, _SALA[1:] + _SALA[:1]):
        l = math.hypot(b[0] - a[0], b[1] - a[1]); n = (-(b[1] - a[1]) / l, 0.0, (b[0] - a[0]) / l)
        out.append((V.orientar([(a[0] + n[0], L - 26, a[1] + n[2]), (b[0] + n[0], L - 26, b[1] + n[2]), (b[0] + n[0], L, b[1] + n[2]), (a[0] + n[0], L, a[1] + n[2])], n), n, CHAPA, (1.5, 1.2, .8)))
    return out


_CAMINO = [(s * (1520 - k * 63), PISO * k / 10, z) for s in lados for z in (-850, 830) for k in range(11)] + [(s * 600, PISO, 830) for s in lados] + [(0, PISO, -1150), (0, PISO, -780), (0, PISO, -430), (0, PISO, 200), (300, PISO, 300), (1600, 0, 320), (1390, 0, 130), (1250, 0, 480), (1075, 0, 320)] + \
                   [(s * (1470 - k * 57), ALTA * (10 + k * 57) / 580, 1220) for s in lados for k in range(1, 10)] + [*[(0, PISO * k / 10, 800 + 54 * k) for k in range(10)], (0, PISO, 1450), (285, PISO, 1000), (-285, PISO, 600), (0, ALTA, -1470), (300, 0, -1470), (0, 0, -760), (0, ALTA, 1000), (0, ALTA, 700), (0, ALTA, 400), (0, ALTA, 250), (-1380, 0, 320)]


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
