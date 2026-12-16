"""PIRAMIDE: ruinas en el desierto al atardecer, con una piramide escalonada en la que se entra. Diseno original.
Usa el generador de ventisca.py. Se escribe con los equipos a izquierda y derecha, igual para los dos (media vuelta), y al
final se gira un cuarto de vuelta: el rojo queda arriba y el azul abajo, cada uno en fila horizontal.

  python piramide.py      crea datos/mapas/piramide.dat y lo revisa
"""
import math, os, random, sys
import ventisca as V
from ventisca import caja, planta

SALIDA = os.path.join(V.RAIZ, 'datos', 'mapas', 'piramide.dat')
T = lambda r: 'wt_tex\\' + r + '.dtx'
ARENA, ROCA, SILLAR, LOSA = T('petra\\pr_sand_1'), T('petra\\pr_stone_4'), T('petra\\pr_brick1'), T('deserttemple\\deserttemple_marblea01')
GRABADO, MADERA, CAJON, LISA = T('deserttemple\\deserttemple_walla09'), T('petra\\pr_wood_tiling'), T('twotemple\\twoodbox_a'), T('desertrim\\desertrim_bottom_02')
V.MX, V.MZ, V.CORTE, V.MURO = 2350.0, 2050.0, 500.0, 330.0
V.NIEVE, V.HIELO, V.LADRILLO, V.CAJA, V.MURETE = ARENA, ROCA, SILLAR, CAJON, '-'
V.TIPO = {ARENA: 71, ROCA: 11, SILLAR: 11, LOSA: 11, GRABADO: 11, CAJON: 20, LISA: 11}
V.ESCALA = {ARENA: 420.0, ROCA: 420.0, SILLAR: 300.0, LOSA: 320.0, GRABADO: 260.0, CAJON: 120.0, LISA: 300.0, MADERA: 120.0}
V.TINTE = {ARENA: (1.1, 1.06, 1.0), ROCA: (1.0, .94, .86), SILLAR: (1.12, 1.06, .98), LOSA: (1.15, 1.05, .9), GRABADO: (1.15, 1.05, .9), CAJON: (1.2, 1.1, 1.0), LISA: (1.25, 1.1, .8)}
V.ENTERAS = {CAJON}
V.NUBES, V.TONO_CIELO, V.NIEBLA, V.AMBIENTE = 'sn_sky_sunset05', (1.0, 1.0, 1.0), (206, 160, 118), (124, 110, 98)
V.SALA = planta(-V.MX, V.MX, -V.MZ, V.MZ, (V.CORTE,) * 4)
PASO, GRADAS = 110.0, (1000.0, 820.0, 640.0, 460.0); CIMA = PASO * len(GRADAS)
lados = (1, -1); ST = [(s, t) for s in lados for t in lados]
orden = lambda a, b: (min(a, b), max(a, b))
cuadro = lambda r: planta(-r, r, -r, r, (0,) * 4)
COLUMNAS = [(s * 1250, t * z, h) for s, t in ST for z, h in ((530, 300), (810, 300))] + [(s * 1570, t * z, h) for s, t in ST for z, h in ((530, 150), (810, 300))]
V.PRISMAS = [(cuadro(r), i * PASO, (i + 1) * PASO, SILLAR, LOSA) for i, r in enumerate(GRADAS)] + \
            [(planta(*orden(s * 1000, s * 1520), *orden(t * 1150, t * 1550), (0,) * 4), 0.0, 320.0, SILLAR, LOSA) for s, t in ST] + \
            [(planta(x - 46, x + 46, z - 46, z + 46, (27,) * 4), 0.0, float(h), LISA, LOSA) for x, z, h in COLUMNAS]
V.BOCA = 260.0
PISO, TECHO_B, PIE = V.PISO, V.BAJO, 890.0


def bajada(s, z0, z1):
    l = math.hypot(1520 - PIE, PISO); n = (s * PISO / l, (1520 - PIE) / l, 0.0); m = tuple(-x for x in n)
    return [q for q in caja(s * PIE, s * 1520, 0, 0, z0, z1) if not q[0][1]] + [(n, n[0] * s * 1520 + n[1] * V.BOCA), (m, m[0] * s * 1520)]


def cuna(x0, x1, alto, z0, z1, pie=0.0):
    """Rampa que sube de x0 (pie) a x1 (alto)."""
    d = 1 if x1 > x0 else -1; l = math.hypot(x1 - x0, alto - pie); n = (-d * (alto - pie) / l, abs(x1 - x0) / l, 0.0)
    return caja(x0, x1, pie, alto, z0, z1) + [(n, n[0] * x0 + n[1] * pie)]


def de_lado(q): return [((n[2], n[1], n[0]), d) for n, d in q]


def punta(x, z, r0, r1, y0, y1):
    """Cuerpo que se estrecha hacia arriba: la punta de la piramide y los obeliscos."""
    l = math.hypot(y1 - y0, r0 - r1); a, b = (y1 - y0) / l, (r0 - r1) / l
    return caja(x - r0, x + r0, y0, y1, z - r0, z + r0) + [((i * a, b, j * a), i * a * (x + i * r0) + b * y0 + j * a * (z + j * r0)) for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))]


V.CUEVAS = [(bajada(s, t * 1200, t * 1500), SILLAR, SILLAR) for s, t in ST] + \
           [(caja(-PIE, PIE, PISO, TECHO_B, t * 1200, t * 1500), SILLAR, LOSA) for t in lados] + \
           [(caja(-150, 150, PISO, TECHO_B, t * 420, t * 1200), SILLAR, LOSA) for t in lados] + \
           [(caja(-560, 560, PISO, TECHO_B, -420, 420), GRABADO, LOSA), (caja(-420, 420, 0.0, 250.0, -420, 420), GRABADO, LOSA)] + \
           [(caja(-110, 110, 0.0, 212.0, t * 420, t * 1000), SILLAR, LOSA) for t in lados] + \
           [(caja(s * 420, s * 1000, 0.0, 212.0, s * 250, s * 410), SILLAR, LOSA) for s in lados] + \
           [(caja(s * 240, s * 400, TECHO_B, 0.0, -s * 330, s * 190), SILLAR, LOSA) for s in lados]          # el hueco de cada escalera
V.PILARES = [de_lado(cuna(s * 310, -s * 330, 0.0, s * 240, s * 400, PISO)) for s in lados] + \
            [caja(-60, 60, PISO, PISO + 110, -130, 130), caja(-70, 70, 0.0, 115.0, -70, 70)] + \
            [caja(s * 620 - 40, s * 620 + 40, PISO, TECHO_B, t * 1350 - 40, t * 1350 + 40) for s, t in ST]
CAJAS = [(s * x, s * z, b) for s in lados for x, z, b in [(1820, 900, 0.0), (1690, -980, 0.0), (1160, -330, 0.0), (760, 1160, 0.0), (-330, 1240, 0.0), (350, -380, CIMA)]]
V.MACIZOS = [(caja(x - 60, x + 60, b, b + 120, z - 60, z + 60), CAJON) for x, z, b in CAJAS] + \
            [(cuna(s * 1460, s * 460, CIMA, -180, 180), LOSA) for s in lados] + \
            [(punta(0, 0, 290, 30, CIMA, 860), LISA)] + \
            [(punta(s * 1750, t * 330, 62, 36, 0.0, 600), GRABADO) for s, t in ST] + \
            [(caja(s * 1250 - 52, s * 1250 + 52, 300.0, 352.0, t * 470, t * 870), LOSA) for s, t in ST] + \
            [(caja(s * 1945 - 22, s * 1945 + 22, 0.0, 190.0, t * 450, t * 760), SILLAR) for s, t in ST] + \
            [(caja(-36, 36, 0.0, 210.0, t * 1500, t * 1830), SILLAR) for t in lados] + \
            [(caja(s * 520 - 110, s * 520 + 110, 0.0, 120.0, t * 1640, t * 1730), LOSA) for s, t in ST] + \
            [(caja(s * 1080, s * 1380, 0.0, 130.0, t * 1800, t * 1880), SILLAR) for s, t in ST]
V.APARICIONES = [(V.MX - 190, z) for z in (-1120, -820, -500, -180, 180, 500, 820, 1120)]
V.CUNAS, V.MUROS = [], []

V.SOL = (.62, .52, .40); V.SOLES = [V._unidad([c + random.Random(i).uniform(-.05, .05) for c in V.SOL]) for i in range(5)]
V.LUZ_SOL, V.LUZ_CIELO, V.LUZ_ABAJO = (78, 60, 38), (74, 66, 66), (40, 34, 30)
FUEGO, ROJA, AZUL = (178, 112, 54), (190, 46, 30), (40, 78, 200)
AVISOS = [((s * 2280.0, 250.0, t * 900.0), ROJA if s > 0 else AZUL, 1100.0) for s, t in ST]
BOCAS = [((s * 1610.0, 300.0, t * 1350.0), (235, 70, 52) if s > 0 else (70, 110, 245), 700.0) for s, t in ST]
ANTORCHAS = [(s * 560.0, PISO + 150, t * 200.0, -s, 0) for s, t in ST] + [(s * 420.0, 150.0, -s * 200.0, -s, 0) for s in lados] + [(t * 250.0, 150.0, t * 420.0, 0, -t) for t in lados] + \
            [(s * 440.0, PISO + 150, t * 1500.0, 0, -t) for s, t in ST] + [(150.0, PISO + 150, t * 800.0, -1, 0) for t in lados] + [(110.0, 140.0, t * 700.0, -1, 0) for t in lados]
V.LAMPARAS = [((x + n * 40, y + 20, z + m * 40), FUEGO, 780.0) for x, y, z, n, m in ANTORCHAS] + AVISOS + BOCAS + [((s * 1230.0, 72.0, t * 1350.0), FUEGO, 620.0) for s, t in ST]


def adornos():
    """Lo que solo se ve: antorchas, estandartes, filos de las gradas y, detras del muro, dunas y piramides lejanas."""
    out = []; A = (0.0, 1.0, 0.0); F = (1.3, 1.2, 1.0)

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
    def bloque(x0, x1, y0, y1, z0, z1, t, k):
        for v, n in V.lados(caja(x0, x1, y0, y1, z0, z1)): cara(v, n, t, k)
    for x, y, z, n, m in ANTORCHAS:                                     # palo y llama
        p = (x + n * 4, y - 34, z + m * 4); q = (x + n * 22, y + 6, z + m * 22); tabla(p, q, 4, MADERA, F)
        for g, h, k in ((9, 34, (14, 6, 1.4)), (5, 22, (18, 13, 5))):
            for u, v in ((1, 0), (0, 1)):
                for s in lados: cara([(q[0] - u * g, q[1], q[2] - v * g), (q[0] + u * g, q[1], q[2] + v * g), (q[0] + u * g * .3, q[1] + h, q[2] + v * g * .3), (q[0] - u * g * .3, q[1] + h, q[2] - v * g * .3)], (v * s, 0, u * s), ARENA, k)
    for i, r in enumerate(GRADAS):                                      # filo claro de cada grada, sin tapar rampas ni pasillos
        y = (i + 1) * PASO
        for s in lados:
            for a, b in ((-r, -182), (182, r)):
                for c, d in (((a, b),) if y > 212 else ((a, b),) if (s > 0) != (a > 0) else ((182, 250), (410, b)) if a > 0 else ((a, -410), (-250, -182))):
                    cara([(s * (r + .7), y - 20, c), (s * (r + .7), y - 20, d), (s * (r + .7), y, d), (s * (r + .7), y, c)], (s, 0, 0), LISA, (1.5, 1.3, .95))
            for c, d in (((-r, r),) if y > 212 else ((-r, -110), (110, r))):
                cara([(c, y - 20, s * (r + .7)), (d, y - 20, s * (r + .7)), (d, y, s * (r + .7)), (c, y, s * (r + .7))], (0, 0, s), LISA, (1.5, 1.3, .95))
    for x, z, h in COLUMNAS: bloque(x - 56, x + 56, 0.0, 18.0, z - 56, z + 56, LOSA, (1.2, 1.1, .95))            # basas
    for s in lados:                                                     # estandartes del equipo en su muro y en los obeliscos
        k = (3.0, .5, .35) if s > 0 else (.4, .8, 3.0)
        for z in (-1200, -600, 0, 600, 1200): cara([(s * 2349, 120, z - 55), (s * 2349, 120, z + 55), (s * 2349, 300, z + 55), (s * 2349, 300, z - 55)], (-s, 0, 0), LISA, k); tabla((s * 2344, 304, z - 70), (s * 2344, 304, z + 70), 5, MADERA, F)
    for (x, _, z), tono, _ in BOCAS:                                    # marco del color del equipo en cada tumba
        s = 1.0 if x > 0 else -1.0; X = s * 1522.0; k = tuple((v / 130) ** 2 for v in tono)
        for z0, z1, y0, y1 in ((z - 172, z - 150, 0, 282), (z + 150, z + 172, 0, 282), (z - 150, z + 150, 260, 282)): cara([(X, y0, z0), (X, y0, z1), (X, y1, z1), (X, y1, z0)], (s, 0, 0), LISA, k)
    az = random.Random(5)
    for a, b in zip(V_SALA, V_SALA[1:] + V_SALA[:1]):                   # dunas y piramides a lo lejos, y el remate del muro
        l = math.hypot(b[0] - a[0], b[1] - a[1]); d = ((b[0] - a[0]) / l, (b[1] - a[1]) / l); n = (-d[1], 0.0, d[0]); L = V.MURO
        en = lambda u, y, e: (a[0] + d[0] * u + n[0] * e, y, a[1] + d[1] * u + n[2] * e)
        if l > 2000:
            for f, w, h in ((.24, 420, 330), (.40, 250, 190), (.78, 330, 250)):
                u = l * f; cara([en(u - w, L, .8), en(u + w * .15, L, .8), en(u, L + h, .8)], n, ARENA, (1.25, 1.0, .75)); cara([en(u + w * .15, L, .8), en(u + w, L, .8), en(u, L + h, .8)], n, ARENA, (.8, .62, .5))
        m = int(l // 100) + 1; duna = lambda u: L + (lambda g: 62 + 30 * math.sin(5 * g) + 18 * math.sin(11 * g + 1))(math.atan2(en(u, 0, 0)[2], en(u, 0, 0)[0]))
        for i in range(m):
            u, v = l * i / m, l * (i + 1) / m; cara([en(u, L, 1.8), en(v, L, 1.8), en(v, duna(v), 1.8), en(u, duna(u), 1.8)], n, ARENA, (1.15, .92, .68))
        cara([en(0, L - 22, 2.6), en(l, L - 22, 2.6), en(l, L, 2.6), en(0, L, 2.6)], n, LISA, (1.3, 1.15, .9))
    return out


V_SALA = V.SALA
_CAMINO = [(s * (1520 - k * 63), PISO * k / 10, t * 1350) for s, t in ST for k in range(11)] + [(0, PISO, t * z) for t in lados for z in (1350, 1100, 800, 500, 300)] + \
          [(s * 310, PISO * k / 10, -s * 330 + s * 64 * k) for s in lados for k in range(1, 10)] + [(s * 310, 0, -s * 375) for s in lados] + [(s * 310, PISO, s * 365) for s in lados] + \
          [(0, 0, t * z) for t in lados for z in (1100, 910, 700, 500, 300)] + [(s * x, 0, s * 330) for s in lados for x in (1080, 910, 730, 500, 380, 200)] + \
          [(s * (1460 - k * 100), CIMA * k / 10, z) for s in lados for k in range(1, 10) for z in (-120, 120)] + [(s * 385, CIMA, 0) for s in lados] + [(0, CIMA, t * 385) for t in lados] + [(s * 1700, 0, 0) for s in lados]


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
