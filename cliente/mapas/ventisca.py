"""VENTISCA: arena de hielo para el servidor local. La distribucion es la clasica de las arenas de hielo (cuatro bloques
grandes, pasillos en cruz y esquinas cortadas), hecha desde cero; las texturas son las que ya trae el juego (aqui solo
van sus nombres).

  python ventisca.py                  crea datos/mapas/ventisca.dat y lo revisa
  python ventisca.py --plano X.png    ademas dibuja el plano desde arriba

Parte de storage.dat (cielo, sol y propiedades) leido del wolf.xfs de TU juego: el .dat que sale no va al repo.
Arriba todo son prismas de paredes verticales: (planta, y0, y1, textura de los lados, textura de arriba). Abajo hay huecos
excavados en el suelo (CUEVAS): cuatro rampas, dos galerias y una sala.
"""
import math, os, random, struct, sys
RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.join(RAIZ, 'servidor')]
import formato as F

MX, MZ, CORTE, MURO, TECHO = 2350.0, 2100.0, 560.0, 460.0, 2048.0
SALIDA = os.path.join(RAIZ, 'datos', 'mapas', 'ventisca.dat')
NIEVE = 'wt_tex\\frozen\\fz_snowroad04.dtx'
HIELO = 'wt_tex\\covolt bridge\\cb_snow_lump_01.dtx'           # bloques y paredes: marmol helado
LADRILLO = 'wt_tex\\cage\\brick01.dtx'
MURETE = 'wt_tex\\topkapisarayi\\02_topkapisarayi_bricka01.dtx'  # muros bajos: ladrillo helado
CAJA = 'wt_tex\\covolt bridge\\cb_box01_snow.dtx'
CIELO = 'Default'
TIPO = {NIEVE: 71, HIELO: 71, LADRILLO: 11, MURETE: 11, CAJA: 20}                 # sonido y marca al pisar o disparar
ESCALA = {NIEVE: 270.0, HIELO: 460.0, LADRILLO: 230.0, MURETE: 250.0, CAJA: 96.0}      # unidades por repeticion
TINTE = {NIEVE: (1.14, 1.02, 1.0), HIELO: (1.06, 1.03, .93), LADRILLO: (1.5, 1.02, .84), MURETE: (1.0, 1.12, 1.3), CAJA: (1.25, 1.2, 1.15)}
CUADRO, EPS = 80.0, 0.01
FRENTE = 'x'                                                 # los equipos se enfrentan a lo largo de x (filas verticales) o de z
ENTERAS = {CAJA}                                             # texturas que van enteras en cada cara
NUBES, TONO_CIELO, NIEBLA, AMBIENTE = 'sn_sky_frozen01', (1.0, 1.0, 1.0), (176, 200, 214), (112, 124, 132)


def planta(x0, x1, z0, z1, cortes):
    """Rectangulo con cada esquina cortada lo suyo: (x0z0, x1z0, x1z1, x0z1). Sentido antihorario, x a la derecha y z arriba."""
    a, b, c, d = cortes
    p = [(x0 + a, z0), (x1 - b, z0), (x1, z0 + b), (x1, z1 - c), (x1 - c, z1), (x0 + d, z1), (x0, z1 - d), (x0, z0 + a)]
    return [(float(u), float(v)) for i, (u, v) in enumerate(p) if (u, v) != p[i - 1]]


def girar(pl):
    """La misma pieza en el otro lado (180 grados)."""
    return [(-x, -z) for x, z in pl]


SALA = planta(-MX, MX, -MZ, MZ, (CORTE,) * 4)
# Cada bloque: la esquina que da al cruce y las de los pasillos van cortadas; la de fuera, recta.
ALTO = 380.0
_B = [planta(230, 1560, 210, 1330, (170, 110, 0, 170)), planta(-1560, -230, 210, 1330, (110, 170, 170, 0))]
BLOQUES = [q for b in _B for q in (b, girar(b))]
CUNAS = [[(MX, 330.0), (MX - 400.0, 0.0), (MX, -330.0)]]
PRISMAS = [(b, 0.0, ALTO, HIELO, HIELO) for b in BLOQUES] + \
          [(q, 0.0, MURO, HIELO, NIEVE) for b in CUNAS for q in (b, girar(b))]
# En fila de arriba abajo, pegados a la pared de su lado: el equipo 1 (rojo) a la derecha, el 2 (azul) a la izquierda.
# Nadie aparece en la linea de los tuneles: desde dentro no se les ve.
APARICIONES = [(MX - 190, s * z) for s in (1, -1) for z in (420, 530, 1060, 1280)]

# El nivel de abajo. Cada hueco es un cuerpo convexo: [(normal, d)] con normal·p <= d, textura de paredes y de techo.
BOCA, PISO, BAJO, SALON, PIE = 260.0, -340.0, -80.0, -60.0, 930.0            # alto de la boca; suelo y techos; donde acaba la rampa
TUNEL_Z, MARCO = (600.0, 940.0), 34.0


def caja(x0, x1, y0, y1, z0, z1):
    x0, x1 = sorted((x0, x1)); z0, z1 = sorted((z0, z1))
    return [((1.0, 0.0, 0.0), x1), ((-1.0, 0.0, 0.0), -x0), ((0.0, 1.0, 0.0), y1), ((0.0, -1.0, 0.0), -y0), ((0.0, 0.0, 1.0), z1), ((0.0, 0.0, -1.0), -z0)]


def rampa(s, t):
    """De la boca, en la cara de fuera del bloque, hasta el suelo de la galeria."""
    l = math.hypot(1560 - PIE, PISO); n = (-s * -PISO / l, (1560 - PIE) / l, 0.0); m = tuple(-x for x in n)
    return [q for q in caja(s * PIE, s * 1560, 0, 0, t * TUNEL_Z[0], t * TUNEL_Z[1]) if not q[0][1]] + [(n, n[0] * s * 1560 + n[1] * BOCA), (m, m[0] * s * 1560)]


def murete(x0, x1, z0, z1):
    """Muro bajo pegado al hielo en z0, con la punta (z1) en rampa."""
    d = 1 if z1 > z0 else -1; l = math.hypot(160, 140); n = (0.0, 160 / l, d * 140 / l)
    return caja(x0, x1, 0.0, 230.0, z0, z1) + [(n, n[1] * 90 + n[2] * z1)]


# Cuatro muretes en la esquina de fuera de los bloques, con una caja en el rincon, y dos al final del pasillo central.
MUROS = [(s * 1532 - 28, s * 1532 + 28, t * 1330, t * 1760) for s in (1, -1) for t in (1, -1)] + [(-28, 28, t * MZ, t * 1650) for t in (1, -1)]
CAJAS = [(s * 1456 - 48, s * 1456 + 48, t * 1378 - 48, t * 1378 + 48) for s in (1, -1) for t in (1, -1)]
MACIZOS = [(murete(*m), MURETE) for m in MUROS] + [(caja(x0, x1, 0.0, 96.0, z0, z1), CAJA) for x0, x1, z0, z1 in CAJAS]

CUEVAS = [(rampa(s, t), HIELO, HIELO) for s in (1, -1) for t in (1, -1)] + \
         [(caja(-PIE, PIE, PISO, BAJO, t * TUNEL_Z[0], t * TUNEL_Z[1]), HIELO, HIELO) for t in (1, -1)] + \
         [(caja(-160, 160, PISO, BAJO, t * 380, t * TUNEL_Z[0]), HIELO, HIELO) for t in (1, -1)] + \
         [(caja(-540, 540, PISO, SALON, -380, 380), LADRILLO, HIELO)]
# Parapetos de ladrillo: cortan la vista de punta a punta de cada galeria, y dos columnas en la sala.
PILARES = [caja(s * 400, s * 456, PISO, BAJO, t * z0, t * z1) for t in (1, -1) for s, z0, z1 in ((t, 600, 760), (-t, 780, 940))] + \
          [caja(s * 250, s * 340, PISO, SALON, -45, 45) for s in (1, -1)]

SOL = (0.45, 0.80, 0.38)                                         # de donde viene
LUZ_SOL, LUZ_CIELO, LUZ_ABAJO = (34, 35, 35), (70, 75, 78), (50, 58, 64)
_ESQ = (MX - CORTE / 2 - 45, 370.0, MZ - CORTE / 2 - 45)
LAMPARAS = [((s * _ESQ[0], _ESQ[1], t * _ESQ[2]), (95, 112, 215) if s < 0 else (225, 125, 112), 1900.0) for s in (1, -1) for t in (1, -1)] + \
           [((0.0, 380.0, t * (MZ - 40)), (190, 186, 112), 1500.0) for t in (1, -1)] + [((0.0, 520.0, 0.0), (205, 200, 100), 1650.0)]
FAROLES = [((x, BAJO - 16, t * 770), (78, 118, 138), 900.0) for t in (1, -1) for x in (-740.0, -190.0, 190.0, 740.0)] + \
          [((0.0, SALON - 16, z), (165, 122, 72), 950.0) for z in (-210.0, 210.0)]                        # en el techo del nivel de abajo
RAMPAS_LUZ = [((s * 1250.0, 66.0, t * 770.0), (105, 125, 145), 800.0) for s in (1, -1) for t in (1, -1)]
PAREDES_LUZ = LAMPARAS[:-1]
LAMPARAS = LAMPARAS + FAROLES + RAMPAS_LUZ


# ------------------------------------------------------------- geometria
def dentro(pl, x, z, m=0.0):
    return all((b[0] - a[0]) * (z - a[1]) - (b[1] - a[1]) * (x - a[0]) > m for a, b in zip(pl, pl[1:] + pl[:1]))


def en_cuerpo(q, p):
    return all(n[0] * p[0] + n[1] * p[1] + n[2] * p[2] < d for n, d in q)


def solido_en(p):
    if p[1] < BOCA:
        if any(en_cuerpo(q, p) for q in PILARES): return True
        if any(en_cuerpo(q[0], p) for q in CUEVAS): return False
    return not (0 < p[1] < TECHO and dentro(SALA, p[0], p[2])) or any(y0 < p[1] < y1 and dentro(pl, p[0], p[2]) for pl, y0, y1, _, _ in PRISMAS) \
        or any(en_cuerpo(q, p) for q, _ in MACIZOS)


def pared(a, b, y0, y1, fuera):
    """Rectangulo vertical sobre la arista a->b de una planta antihoraria; fuera=1 mira hacia fuera de la planta, -1 hacia dentro."""
    l = math.hypot(b[0] - a[0], b[1] - a[1]); n = ((b[1] - a[1]) / l * fuera, 0.0, -(b[0] - a[0]) / l * fuera)
    return [(a[0], y0, a[1]), (b[0], y0, b[1]), (b[0], y1, b[1]), (a[0], y1, a[1])], n


def pegada(a, b):
    """La arista que toca la pared de la sala: ahi no hay cara."""
    return any(abs((q[0] - p[0]) * (c[1] - p[1]) - (q[1] - p[1]) * (c[0] - p[0])) < 1 for p, q in zip(SALA, SALA[1:] + SALA[:1]) for c in (a,)
               if abs((q[0] - p[0]) * (b[1] - p[1]) - (q[1] - p[1]) * (b[0] - p[0])) < 1)


def ensanchar(pl, d):
    """La planta con los lados d unidades hacia fuera (d<0: hacia dentro)."""
    lin = [(a, b, k + (0 if d > 0 and pegada(p, q) else d)) for (a, b, k), p, q in zip(_medios(pl), pl, pl[1:] + pl[:1])]; out = []
    for (a, b, k), (c, e, m) in zip([lin[-1]] + lin[:-1], lin):
        det = a * e - b * c; out.append(((k * e - b * m) / det, (a * m - k * c) / det))
    return out


def adornos():
    """Lo que solo se ve (las balas y los pies pasan): nieve al pie de las paredes, canto blanco arriba y lamparas.
    [(puntos, normal, textura, tinte, cara solida de al lado)]"""
    out = []

    def poner(v, t, tinte, hacia):
        a, b, c_ = v[:3]; u, w = [b[i] - a[i] for i in range(3)], [c_[i] - a[i] for i in range(3)]
        n = _unidad((u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0]))
        if sum(x * y for x, y in zip(n, hacia)) < 0: n, v = tuple(-x for x in n), v[::-1]
        out.append((v, n, t, tinte))
    piezas = [(p[0], p[2], 1, *((26.0, 34.0) if p[3] == HIELO else (13.0, 16.0))) for p in PRISMAS]
    piezas += [(planta(x0, x1, *sorted((z0, z1)), (0,) * 4), 0, 1, 13.0, 16.0) for x0, x1, z0, z1 in MUROS + CAJAS]
    for pl, y1, s, alto, ancho in [(SALA, MURO, -1, 34.0, 46.0)] + piezas:
        pie, dentro_ = ensanchar(pl, s * ancho), ensanchar(pl, s * 0.6)
        for i in range(len(pl)):
            a, b = pl[i], pl[(i + 1) % len(pl)]
            if s > 0 and pegada(a, b): continue
            l = math.hypot(b[0] - a[0], b[1] - a[1]); n = ((b[1] - a[1]) / l * s, 0.0, -(b[0] - a[0]) / l * s); j = (i + 1) % len(pl)
            v = [(dentro_[i][0], alto, dentro_[i][1]), (dentro_[j][0], alto, dentro_[j][1]), (pie[j][0], 0.4, pie[j][1]), (pie[i][0], 0.4, pie[i][1])]
            partes = [v]
            if pl in BLOQUES and abs(a[0]) == abs(b[0]) == 1560:        # la nieve no tapa la boca de la rampa
                t = 1.0 if a[1] > 0 else -1.0; partes = [partir(v, (0.0, 0.0, t), TUNEL_Z[0])[0], partir(v, (0.0, 0.0, t), TUNEL_Z[1])[1]]
            for q in partes: poner(q, NIEVE, (1.22, 1.1, 1.08), (n[0], 1.0, n[2]))
            if y1 > 250:
                poner([(dentro_[i][0], y1 - 9, dentro_[i][1]), (dentro_[j][0], y1 - 9, dentro_[j][1]), (dentro_[j][0], y1, dentro_[j][1]), (dentro_[i][0], y1, dentro_[i][1])],
                      NIEVE, (1.9, 1.9, 1.9), n)
    for (x, y, z), tono, _ in PAREDES_LUZ:                # una barra de luz en la pared, junto a cada foco
        if x: f = _unidad((-x / abs(x), 0.0, -z / abs(z))); cx, cz = x - f[0] * 58, z - f[2] * 58
        else: f = (0.0, 0.0, -z / abs(z)); cx, cz = x, z - f[2] * 36
        t = (-f[2], 0.0, f[0]); e = lambda a, h, g: (cx + t[0] * a + f[0] * g, y + h, cz + t[2] * a + f[2] * g)
        k = tuple(3.2 + v / 70 for v in tono)
        for v, hacia in (([e(-70, -12, 10), e(70, -12, 10), e(70, 12, 10), e(-70, 12, 10)], f), ([e(-70, 12, -6), e(70, 12, -6), e(70, 12, 10), e(-70, 12, 10)], (0, 1, 0)),
                         ([e(-70, -12, -6), e(70, -12, -6), e(70, -12, 10), e(-70, -12, 10)], (0, -1, 0)),
                         ([e(-70, -12, -6), e(-70, 12, -6), e(-70, 12, 10), e(-70, -12, 10)], [-q for q in t]), ([e(70, -12, -6), e(70, 12, -6), e(70, 12, 10), e(70, -12, 10)], t)):
            poner(v, NIEVE, k, hacia)
    za, zb, m = *TUNEL_Z, MARCO
    for s in (1, -1):                                       # marco de ladrillo en las cuatro bocas
        for t in (1, -1):
            X = s * 1561.2
            for z0, z1, y0, y1 in ((za - m, za, 0.0, BOCA + m), (zb, zb + m, 0.0, BOCA + m), (za, zb, BOCA, BOCA + m)):
                poner([(X, y0, t * z0), (X, y0, t * z1), (X, y1, t * z1), (X, y1, t * z0)], LADRILLO, (1.9, 1.35, 1.1), (s, 0, 0))
    for (x, y, z), tono, _ in FAROLES:                      # placa de luz en el techo
        poner([(x - 60, y + 15, z - 14), (x + 60, y + 15, z - 14), (x + 60, y + 15, z + 14), (x - 60, y + 15, z + 14)], NIEVE, tuple(4 + v / 25 for v in tono), (0, -1, 0))
    return out


def orientar(v, n):
    a, b, c = v[:3]; u, w = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    g = (u[1] * w[2] - u[2] * w[1], u[2] * w[0] - u[0] * w[2], u[0] * w[1] - u[1] * w[0])
    return v if sum(x * y for x, y in zip(g, n)) > 0 else v[::-1]


def caras():
    """[(puntos, normal, textura)]: las puntas en el orden del juego, (b-a)x(c-a) hacia donde mira la cara."""
    s = [([(x, 0.0, z) for x, z in SALA], (0.0, 1.0, 0.0), NIEVE), ([(x, TECHO, z) for x, z in SALA], (0.0, -1.0, 0.0), CIELO)]
    for a, b in zip(SALA, SALA[1:] + SALA[:1]):
        s += [(*pared(a, b, 0.0, MURO, -1), HIELO), (*pared(a, b, MURO, TECHO, -1), CIELO)]
    for pl, y0, y1, lado, arriba in PRISMAS:
        s.append(([(x, y1, z) for x, z in pl], (0.0, 1.0, 0.0), arriba))
        s += [(*pared(a, b, y0, y1, 1), lado) for a, b in zip(pl, pl[1:] + pl[:1]) if not pegada(a, b)]
    fijas = 2 + 2 * len(SALA)
    cuevas = [q for q, _, _ in CUEVAS]; todo = [cuerpo(pl, y0, y1) for pl, y0, y1, _, _ in PRISMAS] + cuevas + PILARES + [q for q, _ in MACIZOS]
    suelo, s, libres = s[0], s[1:fijas], s[fijas:]
    s += [(v, suelo[1], suelo[2]) for v in separar(suelo[0], cuevas, lambda c: solido_en((c[0], -.5, c[2])))]
    for q, lado, techo in CUEVAS:
        libres += [(v, tuple(-x for x in n), NIEVE if n[1] < -.5 else techo if n[1] > .5 else lado) for v, n in lados(q)
                   if any(abs(x[1]) > .1 for x in v)]           # si el suelo del hueco es el de la sala, ya esta puesto
    for q in PILARES: libres += [(v, n, LADRILLO) for v, n in lados(q)]
    for q, t in MACIZOS: libres += [(v, n, NIEVE if n[1] > .5 and t == MURETE else t) for v, n in lados(q)]
    for v, n, t in libres:
        ve = lambda c: not solido_en([a + b * .5 for a, b in zip(c, n)]) and solido_en([a - b * .5 for a, b in zip(c, n)])
        s += [(q, n, t) for q in separar(v, todo, ve)]
    return [(orientar([tuple(round(x, 3) + 0.0 for x in p) for p in v], n), n, t) for v, n, t in s]


def cuerpo(pl, y0, y1):
    """Un prisma como cuerpo convexo."""
    return [((a, 0.0, b), k) for a, b, k in _medios(pl)] + [((0.0, 1.0, 0.0), y1), ((0.0, -1.0, 0.0), -y0)]


def lados(q):
    """[(puntos, normal hacia fuera)] de un cuerpo convexo."""
    out = []
    for n, d in q:
        u = _unidad((n[2], 0.0, -n[0])) if abs(n[1]) < .9 else _unidad((n[1], -n[0], 0.0))
        w = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0]); g = 9000.0
        v = [tuple(n[i] * d + u[i] * a * g + w[i] * b * g for i in range(3)) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        for m, e in q:
            if m is not n and v: v = partir(v, m, e)[0]
        if len(v) > 2 and area(v) > 1: out.append((v, n))       # sin caras de grosor cero
    return out


def area(v):
    t = [0.0, 0.0, 0.0]
    for p, q in zip(v[1:], v[2:]):
        a, b = [x - y for x, y in zip(p, v[0])], [x - y for x, y in zip(q, v[0])]
        t = [t[0] + a[1] * b[2] - a[2] * b[1], t[1] + a[2] * b[0] - a[0] * b[2], t[2] + a[0] * b[1] - a[1] * b[0]]
    return math.sqrt(sum(x * x for x in t)) / 2


def separar(v, cuerpos, vale):
    """Parte la cara por los cuerpos que la tocan y deja solo los trozos que valen (los que separan aire de solido)."""
    medio = lambda q: [sum(p[i] for p in q) / len(q) for i in range(3)]
    partes = [v]
    for q in cuerpos:
        nuevo = []
        for p in partes:
            d, fuera = p, []
            for m, e in q:
                k = lado_de(d, m, e)
                if k == 'delante': d = None; break
                if k == 'corta': d, f = partir(d, m, e); fuera.append(f)
            nuevo += fuera + [d] if d and fuera and not vale(medio(d)) else [p]
        partes = nuevo
    return [p for p in partes if vale(medio(p))]


def partir(v, n, d):
    """(detras, delante) de un poligono por el plano n·p = d."""
    s = [sum(a * b for a, b in zip(n, p)) - d for p in v]; at, de = [], []
    for i, p in enumerate(v):
        q, a, b = v[i - 1], s[i - 1], s[i]
        if (a > EPS and b < -EPS) or (a < -EPS and b > EPS):
            k = a / (a - b); c = tuple(x + (y - x) * k for x, y in zip(q, p)); at.append(c); de.append(c)
        if b <= EPS: at.append(p)
        if b >= -EPS: de.append(p)
    return at, de


def lado_de(v, n, d):
    s = [sum(a * b for a, b in zip(n, p)) - d for p in v]; a, b = min(s), max(s)
    return 'plano' if a >= -EPS and b <= EPS else 'delante' if a >= -EPS else 'detras' if b <= EPS else 'corta'


def arbol(cs):
    """Parte el espacio por los planos de las caras. Cada celda es un poliedro convexo (sus caras) y se mira si su centro es solido."""
    nodos = []; planos = [(n, sum(a * b for a, b in zip(n, v[0]))) for v, n, _ in cs]

    def recortar(celda, n, d):
        """(detras, delante); [] si de ese lado no queda nada."""
        s = [sum(a * b for a, b in zip(n, p)) - d for v in celda for p in v]
        if not s or max(s) <= EPS * 3: return celda, []
        if min(s) >= -EPS * 3: return [], celda
        dos = ([], []); tapa = {}
        for v in celda:
            for k, q in enumerate(partir(v, n, d)):
                if len(q) < 3: continue
                h = [sum(a * b for a, b in zip(n, p)) - d for p in q]
                if max(map(abs, h)) > EPS: dos[k].append(q)
                for p, x in zip(q, h):
                    if abs(x) <= EPS: tapa[tuple(round(c, 2) for c in p)] = p
        t = list(tapa.values())
        if len(t) > 2:
            o = [sum(p[i] for p in t) / len(t) for i in range(3)]; u = _unidad([a - b for a, b in zip(t[0], o)])
            w = (n[1] * u[2] - n[2] * u[1], n[2] * u[0] - n[0] * u[2], n[0] * u[1] - n[1] * u[0])
            t.sort(key=lambda p: math.atan2(*(sum((a - b) * c for a, b, c in zip(p, o, e)) for e in (w, u))))
            for l in dos: l.append(t)
        return dos

    def hacer(trozos, celda):
        if not trozos:
            p = {tuple(round(c, 2) for c in p) for v in celda for p in v}
            return -2 if len(p) < 4 or solido_en([sum(q[i] for q in p) / len(p) for i in range(3)]) else -1

        def coste(t):
            c = [lado_de(v, *planos[t[0]]) for _, v in trozos]
            return c.count('corta') * 4 + abs(c.count('delante') - c.count('detras'))
        mejor = min(trozos, key=coste); n, d = planos[mejor[0]]; at, de = [], []
        for t in trozos:
            if t is mejor:
                continue
            k = lado_de(t[1], n, d)
            if k == 'corta':
                a, b = partir(t[1], n, d); at.append((t[0], a)); de.append((t[0], b))
            else:
                (at if k == 'detras' else de).append(t)             # mismo plano: delante, como en los mapas del juego
        i = len(nodos); nodos.append(None); ca, cd = recortar(celda, n, d)
        x, y = hacer(at, ca), hacer(de, cd); nodos[i] = (mejor[0], 0, x, y)
        return i
    g = 64.0; todo = cuerpo(planta(-MX - g, MX + g, -MZ - g, MZ + g, (0,) * 4), PISO - g, TECHO + g)
    return nodos, hacer([(i, c[0]) for i, c in enumerate(cs)], [v for v, _ in lados(todo)])


def solido(cs, cielo):
    o = {'marcas': 20, 'nombre': 'PhysicsBSP', 'texturas': [CIELO, *TIPO]}
    o['superficies'] = [cielo] + [(0x67001081, i + 1, t) for i, t in enumerate(TIPO.values())]
    puntos, planos, pol = {}, {}, []
    for v, n, t in cs:
        pl = (*n, sum(a * b for a, b in zip(n, v[0])))
        pol.append((o['texturas'].index(t), planos.setdefault(pl, len(planos)), [puntos.setdefault(p, len(puntos)) for p in v]))
    o['puntos'], o['planos'], o['poligonos'] = list(puntos), list(planos), pol
    o['min'], o['max'] = (tuple(f(p[i] for p in puntos) for i in range(3)) for f in (min, max))
    # El centro de la caja, como en todos los mapas del juego. Con 0,0,0 los jugadores caian al vacio (16/12).
    o['centro'] = tuple((a + b) / 2 for a, b in zip(o['min'], o['max']))
    o['nodos'], o['raiz'] = arbol(cs)
    return o


# ------------------------------------------------------------- luz
def _medios(pl):
    out = []
    for a, b in zip(pl, pl[1:] + pl[:1]):
        l = math.hypot(b[0] - a[0], b[1] - a[1]); n = ((b[1] - a[1]) / l, -(b[0] - a[0]) / l); out.append((*n, n[0] * a[0] + n[1] * a[1]))
    return out


_PR = [cuerpo(pl, y0, y1) for pl, y0, y1, _, _ in PRISMAS] + [q for q, _ in MACIZOS]
_CU = [q for q, _, _ in CUEVAS]


def _paso(q, p, d, lejos):
    """El tramo (t0, t1) del rayo que va por dentro del cuerpo, o None."""
    t0, t1 = 0.0, lejos
    for n, k in q:
        s, v = n[0] * p[0] + n[1] * p[1] + n[2] * p[2] - k, n[0] * d[0] + n[1] * d[1] + n[2] * d[2]
        if abs(v) < 1e-9:
            if s >= 0: return None
        elif v > 0: t1 = min(t1, -s / v)
        else: t0 = max(t0, -s / v)
        if t0 >= t1: return None
    return t0, t1


def tapado(p, d, lejos):
    """Si algo corta el rayo. El aire es lo de arriba menos los prismas, mas las cuevas menos los pilares."""
    fin = p[1] + d[1] * lejos; malos = [t for t in (_paso(q, p, d, lejos) for q in _PR) if t] if max(p[1], fin) > 0 else []
    if p[1] >= 0 and fin >= 0 and not malos: return False
    if min(p[1], fin) < 0 and any(_paso(q, p, d, lejos) for q in PILARES): return True
    if p[1] < 0 or fin < 0:                                     # el tramo bajo el suelo
        t = -p[1] / d[1] if abs(d[1]) > 1e-9 else 0.0
        malos.append((0.0, lejos) if p[1] < 0 and fin < 0 else (0.0, t) if p[1] < 0 else (t, lejos))
    aire = sorted(t for t in (_paso(q, p, d, lejos) for q in _CU) if t)
    for a, b in malos:
        for x, y in aire:
            if x <= a + .5: a = max(a, y)
        if a < b - .5: return True
    return False


_az = random.Random(7)
def _unidad(v):
    n = math.sqrt(sum(x * x for x in v)); return tuple(x / n for x in v)
SOLES = [_unidad([c + _az.uniform(-.06, .06) for c in SOL]) for _ in range(5)]
BOLA = [_unidad([_az.gauss(0, 1) for _ in range(3)]) for _ in range(40)]


def color(p, n):
    q = [a + b * 2.0 for a, b in zip(p, n)]; punto = lambda a, b: sum(x * y for x, y in zip(a, b))
    ns = punto(_unidad(SOL), n); sol = ns * sum(not tapado(q, d, 4000.0) for d in SOLES) / len(SOLES) if ns > 0 else 0.0
    abierto = total = 0; abajo = p[1] < -.5; largo = 180.0 if abajo else 500.0
    for d in BOLA:
        if punto(d, n) < 0: d = tuple(-x for x in d)
        peso = punto(d, n); total += peso; baja = not abajo and q[1] + d[1] * 500 <= 0 and not (abs(q[0]) < 1561 and p[1] < BOCA and any(en_cuerpo(k, q) for k in _CU[:4]))
        if baja or not tapado(q, d, largo): abierto += peso * (0.55 if baja else 1)      # la nieve del suelo refleja
    c = [LUZ_SOL[i] * 1.25 * sol + (LUZ_ABAJO if abajo else LUZ_CIELO)[i] * (0.25 + 0.75 * abierto / total) for i in range(3)]
    for w, tono, alcance in LAMPARAS:
        v = [a - b for a, b in zip(w, q)]; l = math.sqrt(punto(v, v)) or 1.0; de_cara = punto(v, n) / l
        if l < alcance and de_cara > 0:
            # cinco puntos de la barra: el borde de la sombra queda suave
            f = sum(not tapado(q, _unidad([a - b for a, b in zip((w[0] + ax, w[1], w[2] + az), q)]), l - 4) for ax, az in ((0, 0), (36, 0), (-36, 0), (0, 36), (0, -36))) / 5
            k = f * (1 - l / alcance) ** 1.6 * (0.3 + 0.7 * de_cara); blanco = f * 190 * max(0.0, 1 - l / (240 if w[1] > 300 else 70)) ** 1.5
            c = [x + t * k + blanco for x, t in zip(c, tono)]
    return c


def rgb(c, tinte):
    r, g, b = (min(255, int(a * t)) for a, t in zip(c, tinte)); return 0xff000000 | r << 16 | g << 8 | b


def trozos(v, n):
    """Corta la cara en cuadros de CUADRO unidades para que las sombras se noten."""
    ejes = [(1.0, 0.0, 0.0), (0.0, 0.0, 1.0)] if abs(n[1]) > .95 else [(0.0, 1.0, 0.0), _unidad((n[2], 0.0, -n[0]))]
    partes = [v]
    for e in ejes:
        s = [sum(a * b for a, b in zip(e, p)) for p in v]; k = max(1, math.ceil((max(s) - min(s)) / CUADRO - .01)); paso = (max(s) - min(s)) / k
        for i in range(1, k):
            nuevo = []
            for p in partes:
                corte = min(s) + paso * i
                if lado_de(p, e, corte) == 'corta': nuevo += partir(p, e, corte)
                else: nuevo.append(p)
            partes = nuevo
    return partes


def dibujo(cs):
    """Dos bloques, z<0 y z>0."""
    mitades = ({}, {}); luz = {}
    for k, (v, n, t, tinte) in enumerate([(v, n, t, TINTE.get(t)) for v, n, t in cs] + adornos()):
        if t == CIELO: continue
        plana = abs(n[1]) > .7; tg = (1.0, 0.0, 0.0) if plana else _unidad((-n[2], 0.0, n[0])); bn = (0.0, 0.0, -1.0) if plana else (0.0, -1.0, 0.0)
        o = [min(sum(x * y for x, y in zip(e, q)) for q in v) if t in ENTERAS else 0.0 for e in (tg, bn)]     # la caja, con su dibujo entero
        for p in trozos(v, n):
            vs, ts, ya = mitades[sum(q[2] for q in p) > 0].setdefault(t, ([], [], {})); ix = []
            for q in p:
                c = (tuple(round(x, 1) for x in q), tuple(round(x, 3) for x in n))
                if c not in luz: luz[c] = color(q, n)
                if (c, tinte) not in ya:
                    ya[c, tinte] = len(vs)
                    vs.append((*q, (sum(x * y for x, y in zip(tg, q)) - o[0]) / ESCALA[t], (sum(x * y for x, y in zip(bn, q)) - o[1]) / ESCALA[t], 0.0, 0.0, rgb(luz[c], tinte), *n, *tg, *bn))
                ix.append(ya[c, tinte])
            ts += [(ix[0], ix[i], ix[i + 1], k if k < len(cs) else 0) for i in range(1, len(p) - 1)]
    out = []
    for por_tex in mitades:
        b = {'secciones': [], 'vertices': [], 'triangulos': [], 'cielo': [], 'hijos': (0, (0, 0))}
        for t, (vs, ts, _) in por_tex.items():
            d = len(b['vertices']); b['vertices'] += vs; b['triangulos'] += [(x + d, y + d, z + d, k) for x, y, z, k in ts]
            b['secciones'].append([t, '', 1, len(ts), '', 0, 0, b''])
        lim = [(min(v[i] for v in b['vertices']), max(v[i] for v in b['vertices'])) for i in range(3)]
        b['centro'], b['medio'] = tuple((a + c) / 2 for a, c in lim), tuple((c - a) / 2 for a, c in lim); out.append(b)
    return out


def vec(*v):
    return struct.pack('<%df' % len(v), *v)


def crear(base):
    m = F.leer(base); cs = caras(); cielo = next(s for s in m['solidos'][-1]['superficies'] if s[2] == 110)
    fis = solido(cs, (cielo[0], 0, 110)); caja = fis['min'] + fis['max']
    m['solidos'] = [s for s in m['solidos'] if s['nombre'].startswith('DemoSky')] + [fis]
    m['limites'] = caja + (0.0, 0.0, 0.0); m['arbol'] = vec(*caja) + m['arbol'][24:]        # la misma caja en los tres sitios
    m['modelos'] = [x for x in m['modelos'] if x[0].startswith('DemoSky')]
    for _, bl in m['modelos']:                                  # el cielo nublado de las montañas heladas
        for b in bl:
            for s in b['secciones']:
                s[0] = 'wt_tex\\wt_env\\wt_sky\\' + NUBES + '_' + s[0][-6:]
    if TONO_CIELO != (1.0, 1.0, 1.0):
        for _, bl in m['modelos']:
            for b in bl: b['vertices'] = [(*v[:7], rgb([(v[7] >> k) & 255 for k in (16, 8, 0)], TONO_CIELO), *v[8:]) for v in b['vertices']]
    raiz = {'centro': fis['centro'], 'medio': tuple((b - a) / 2 for a, b in zip(fis['min'], fis['max'])), 'secciones': [], 'vertices': [],
            'triangulos': [], 'cielo': [(v, (*n, sum(a * b for a, b in zip(n, v[0])))) for v, n, t in cs if t == CIELO], 'hijos': (3, (1, 2))}
    m['bloques'] = [raiz] + dibujo(cs)
    equipos, objs = {}, []
    for clase, pr in m['objetos']:
        if clase in ('Light', 'WorldModel'):
            continue
        if clase == 'GameStartPoint':
            eq = pr['Team'][2]; n = equipos.setdefault(eq, 0); equipos[eq] += 1
            x, z = APARICIONES[n]; signo = 1 if eq[2:] == b'Team1' else -1
            pr['Pos'][2] = vec(signo * x, 177.0, signo * z)                  # mirando al centro
            pr['Rotation'][2] = vec(0.0, -signo * math.pi / 2 if FRENTE == 'x' else math.pi if signo > 0 else 0.0, 0.0, 0.0)
        if clase == 'WorldProperties':
            pr['Pos'][2] = vec(0.0, 600.0, 0.0)
            for k, v in (('FogColor', NIEBLA), ('FogNearZ', (1500,)), ('FogFarZ', (9000,))):
                pr[k][2] = vec(*map(float, v))
        if clase == 'StaticSunLight':
            pr['Pos'][2] = vec(0.0, 1500.0, 0.0); pr['InnerColor'][2] = vec(235.0, 245.0, 255.0); pr['BrightScale'][2] = vec(0.65)
        objs.append((clase, pr))
    m['objetos'] = objs
    if sorted(equipos.values()) != [8, 8]:
        raise ValueError(f'esperaba 8 apariciones por equipo: {equipos}')
    m['info'] = b'ambientlight 40 52 58'
    dim = [math.ceil((b - a) / 250) for a, b in zip(fis['min'], fis['max'])]     # luz de los personajes: la misma en todo el mapa
    fila = b''; q = dim[0]
    while q:
        n = min(q, 128); fila += bytes((0x80 | n - 1, *AMBIENTE)); q -= n
    luz = fila * (dim[1] * dim[2])
    m['rejilla'] = vec(*fis['min'], 250.0, 250.0, 250.0) + struct.pack('<4I', *dim, len(luz)) + luz
    m['ciegos'], m['colisiones'] = bytes(4), bytes(4)
    return m


# ------------------------------------------------------------- revision
def donde(o, p):
    n = o['raiz']
    while n >= 0:
        k, _, atras, frente = o['nodos'][n]; a = o['planos'][o['poligonos'][k][1]]
        n = frente if a[0] * p[0] + a[1] * p[1] + a[2] * p[2] - a[3] >= 0 else atras
    return n


def camino():
    return [(x * s, y, z * t) for s in (1, -1) for t in (1, -1) for x, y, z in [(1560 - k * 63, PISO * k / 10, 770) for k in range(11)] +
            [(600, PISO, 770), (428, PISO, 850 if s == t else 690), (0, PISO, 770), (0, PISO, 500), (0, PISO, 200), (400, PISO, 150)]]


def revisar(d):
    """Lo que tiene que cumplir el mapa. Devuelve la lista de fallos."""
    m = F.leer(d); o = m['solidos'][-1]; mal = []; az = random.Random(1)
    if F.escribir(m) != d: mal.append('al leerlo y escribirlo cambia')
    f = 0
    for _ in range(40000):
        p = [az.uniform(-MX - 20, MX + 20), az.uniform(PISO - 20, 600), az.uniform(-MZ - 20, MZ + 20)]
        f += (donde(o, p) == -2) != solido_en(p)
    if f: mal.append(f'{f} puntos con el solido equivocado')
    if {n[0] for n in o['nodos']} != set(range(len(o['poligonos']))): mal.append('hay caras sin nodo')
    for s in m['solidos']:
        if any(abs(c - (a + b) / 2) > .01 for a, b, c in zip(s['min'], s['max'], s['centro'])): mal.append('centro mal puesto en ' + s['nombre'])
    if m['limites'][:6] != o['min'] + o['max'] or m['arbol'][:24] != vec(*m['limites'][:6]): mal.append('las cajas no coinciden')
    for x, y, z in camino():                                    # por donde se tiene que poder andar: se cabe de pie y hay suelo
        if any(donde(o, (x + a, y + h, z + b)) != -1 for a in (-30, 30) for b in (-30, 30) for h in (50, 120, 180)) or donde(o, (x, y - 14, z)) != -2: mal.append(f'no se pasa por {x, y, z}')
    punto = lambda a, b: sum(x * y for x, y in zip(a, b))
    for _, pl, v in o['poligonos']:
        P = [o['puntos'][i] for i in v]; a = o['planos'][pl]
        if orientar(P, a[:3]) is not P or any(abs(punto(a[:3], q) - a[3]) > .05 for q in P):
            mal.append('una cara mira al reves o se sale de su plano'); break
    for b in m['bloques']:
        if sum(s[3] for s in b['secciones']) != len(b['triangulos']): mal.append('secciones y triangulos no cuadran')
        for t in b['triangulos']:
            P = [b['vertices'][i][:3] for i in t[:3]]
            if orientar(P, b['vertices'][t[0]][8:11]) is not P: mal.append('un triangulo mira al reves'); break
    for clase, pr in m['objetos']:
        if clase == 'GameStartPoint':
            x, y, z = struct.unpack('<3f', pr['Pos'][2])
            if any(donde(o, (x + a, y + h, z + b)) != -1 for a in (-40, 0, 40) for b in (-40, 0, 40) for h in (-170, 0, 60)):
                mal.append(f'aparicion dentro de algo: {x, y, z}')
    return mal


def plano(ruta):
    from PIL import Image, ImageDraw
    k = 0.2; g = 20; im = Image.new('RGB', (int(2 * MX * k) + 2 * g, int(2 * MZ * k) + 2 * g), '#3b5a73'); d = ImageDraw.Draw(im)
    P = lambda x, z: ((x + MX) * k + g, (MZ - z) * k + g)
    d.polygon([P(*p) for p in SALA], fill='#e8f1f6')
    for pl, _, y1, lado, _ in PRISMAS:
        d.polygon([P(*p) for p in pl], fill={HIELO: '#9fb3b8', LADRILLO: '#5a3a30'}[lado], outline='#333')
    for i, (x0, x1, z0, z1) in enumerate(MUROS + CAJAS): d.polygon([P(x0, z0), P(x1, z0), P(x1, z1), P(x0, z1)], fill='#6d8796' if i < len(MUROS) else '#8a6a3c', outline='#333')
    for q, _, _ in CUEVAS:
        e = dict(q); x0, x1, z0, z1 = -e[(-1., 0., 0.)], e[(1., 0., 0.)], -e[(0., 0., -1.)], e[(0., 0., 1.)]
        d.line([P(x0, z0), P(x1, z0), P(x1, z1), P(x0, z1), P(x0, z0)], fill='#2a6fb0', width=2)
    for s, c in ((1, '#c0392b'), (-1, '#2a5db0')):
        for x, z in APARICIONES:
            X, Z = P(s * x, s * z); d.ellipse([X - 5, Z - 5, X + 5, Z + 5], fill=c)
    im.save(ruta)


if __name__ == '__main__':
    import mmap
    import extraer_datos as E
    sys.path.insert(0, RAIZ); import jugar
    with open(os.path.join(jugar.carpeta_juego(jugar.leer_config()), 'wolf.xfs'), 'rb') as f, \
            mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        base = E._leer(mm, *E._indice(mm)['root/worlds/retailmultiplayer/storage.dat'])
    datos = F.escribir(crear(base)); fallos = revisar(datos)
    if fallos: sys.exit('MAL: ' + '; '.join(fallos))
    os.makedirs(os.path.dirname(SALIDA), exist_ok=True)
    with open(SALIDA, 'wb') as f: f.write(datos)
    s = F.leer(datos); o = s['solidos'][-1]
    print(f"OK {SALIDA}: {len(datos)} bytes, {len(o['poligonos'])} caras, {len(o['nodos'])} nodos, vertices {[len(b['vertices']) for b in s['bloques']]}")
    if len(sys.argv) == 3 and sys.argv[1] == '--plano': plano(sys.argv[2])
