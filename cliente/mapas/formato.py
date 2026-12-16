"""Mapas .dat del juego (LithTech Jupiter, version 85): leer y escribir. Comprobado con los 80 mapas de wolf.xfs: se
leen hasta el ultimo byte.

  [u32 85][u32 x6 posiciones: objetos, ciegos, rejilla de luz, colisiones sueltas, particulas, dibujo][32 bytes a 0]
  [u32 largo][texto: 'ambientlight R G B'][min 3f][max 3f][desplazamiento 3f]
  arbol del mundo: [min 3f][max 3f][u32 nodos][u32 0][bits]
  [u32 modelos], y por modelo [u32 0][solido][u32 0]. El ultimo es 'PhysicsBSP': las paredes y el suelo
  [u32 objetos], y por objeto [u16 largo][clase][u32 propiedades]([nombre][u8 tipo][u32 marcas][u16 largo][valor])
  ciegos [u32 0] - rejilla [min 3f][bloque 3f][dim 3u32][u32 largo][u8 0x80|n-1, r, g, b ...] - colisiones [u32 n]
  particulas [u32 0][u32 0] - dibujo [u32 bloques]... [u32 modelos]([nombre][u32 bloques]...[u32 0]) [u32 0]
"""
import re, struct

PARTES = 'puntos planos superficies portales poligonos hojas vertices vis listas nodos'.split()


class Lector:
    def __init__(self, d, p=0):
        self.d, self.p = d, p

    def f(self, fmt):
        v = struct.unpack_from('<' + fmt, self.d, self.p); self.p += struct.calcsize('<' + fmt)
        return v if len(v) > 1 else v[0]

    def bytes(self, n):
        v = self.d[self.p:self.p + n]; self.p += n
        if len(v) != n:
            raise ValueError('el mapa se acaba antes de tiempo')
        return v

    def texto(self):
        return self.bytes(self.f('H')).decode('latin1')


def texto(s):
    b = s.encode('latin1'); return struct.pack('<H', len(b)) + b


# ------------------------------------------------------------- solido (paredes y suelo)
def leer_solido(x):
    o = {'marcas': x.f('I'), 'nombre': x.texto()}
    c = dict(zip(PARTES, x.f('10I'))); o['min'], o['max'], o['centro'] = x.f('3f'), x.f('3f'), x.f('3f')
    largo, n = x.f('2I'); o['texturas'] = [t.decode('latin1') for t in x.bytes(largo).split(b'\0')[:n]]
    lados = list(x.bytes(c['poligonos']))
    if sum(lados) != c['vertices'] or c['hojas'] or c['portales'] or c['vis'] or c['listas']:
        raise ValueError('solido con partes que no conozco')
    o['planos'] = [x.f('4f') for _ in range(c['planos'])]
    o['superficies'] = [x.f('IHH') for _ in range(c['superficies'])]       # marcas, textura, tipo (71 nieve, 11 pared, 110 cielo)
    o['poligonos'] = [(x.f('I'), x.f('I'), [x.f('I') for _ in range(n)]) for n in lados]     # superficie, plano, puntos
    o['nodos'] = [x.f('IHii') for _ in range(c['nodos'])]                  # poligono, 0, detras, delante (-1 aire, -2 solido)
    o['puntos'] = [x.f('3f') for _ in range(c['puntos'])]
    o['raiz'] = x.f('i')
    if x.f('I'):
        raise ValueError('solido con secciones que no conozco')
    return o


def escribir_solido(o):
    nom = b''.join(t.encode('latin1') + b'\0' for t in o['texturas'])
    c = dict.fromkeys(PARTES, 0)
    c.update(puntos=len(o['puntos']), planos=len(o['planos']), superficies=len(o['superficies']), poligonos=len(o['poligonos']),
             nodos=len(o['nodos']), vertices=sum(len(p[2]) for p in o['poligonos']))
    s = [struct.pack('<I', o['marcas']), texto(o['nombre']), struct.pack('<10I', *(c[k] for k in PARTES)),
         struct.pack('<9f', *o['min'], *o['max'], *o['centro']), struct.pack('<2I', len(nom), len(o['texturas'])), nom,
         bytes(len(p[2]) for p in o['poligonos'])]
    s += [struct.pack('<4f', *p) for p in o['planos']] + [struct.pack('<IHH', *p) for p in o['superficies']]
    s += [struct.pack('<%dI' % (2 + len(v)), su, pl, *v) for su, pl, v in o['poligonos']]
    s += [struct.pack('<IHii', *n) for n in o['nodos']] + [struct.pack('<3f', *p) for p in o['puntos']]
    return b''.join(s) + struct.pack('<iI', o['raiz'], 0)


# ------------------------------------------------------------- objetos
def leer_objetos(x):
    out = []
    for _ in range(x.f('I')):
        largo = x.f('H'); fin = x.p + largo; clase = x.texto(); pr = {}
        for _ in range(x.f('I')):
            n = x.texto(); tipo, marcas, tam = x.f('BIH'); pr[n] = [tipo, marcas, x.bytes(tam)]
        if x.p != fin:
            raise ValueError('objeto mal leido')
        out.append((clase, pr))
    return out


def escribir_objetos(objs):
    s = [struct.pack('<I', len(objs))]
    for clase, pr in objs:
        b = texto(clase) + struct.pack('<I', len(pr)) + b''.join(
            texto(n) + struct.pack('<BIH', t, m, len(v)) + v for n, (t, m, v) in pr.items())
        s.append(struct.pack('<H', len(b)) + b)
    return b''.join(s)


# ------------------------------------------------------------- dibujo
def leer_bloque(x):
    b = {'centro': x.f('3f'), 'medio': x.f('3f'), 'secciones': []}
    for _ in range(x.f('I')):
        t1, t2, sombreador, n, efecto = x.texto(), x.texto(), x.f('B'), x.f('I'), x.texto()
        an, al, tam = x.f('3I'); b['secciones'].append([t1, t2, sombreador, n, efecto, an, al, x.bytes(tam)])
    b['vertices'] = [x.f('7fI9f') for _ in range(x.f('I'))]        # pos, uv, uv2, color ARGB, normal, tangente, binormal
    b['triangulos'] = [x.f('4I') for _ in range(x.f('I'))]         # 3 vertices y el poligono del solido
    b['cielo'] = []
    for _ in range(x.f('I')):
        n = x.f('B'); b['cielo'].append(([x.f('3f') for _ in range(n)], x.f('4f')))
    if x.f('I') or x.f('I'):
        raise ValueError('bloque con tapas o grupos de luz')
    b['hijos'] = (x.f('B'), x.f('2I'))
    return b


def escribir_bloque(b):
    s = [struct.pack('<6fI', *b['centro'], *b['medio'], len(b['secciones']))]
    for t1, t2, so, n, ef, an, al, luz in b['secciones']:
        s.append(texto(t1) + texto(t2) + struct.pack('<BI', so, n) + texto(ef) + struct.pack('<3I', an, al, len(luz)) + luz)
    s.append(struct.pack('<I', len(b['vertices']))); s += [struct.pack('<7fI9f', *v) for v in b['vertices']]
    s.append(struct.pack('<I', len(b['triangulos']))); s += [struct.pack('<4I', *t) for t in b['triangulos']]
    s.append(struct.pack('<I', len(b['cielo'])))
    s += [struct.pack('<B', len(v)) + b''.join(struct.pack('<3f', *p) for p in v) + struct.pack('<4f', *pl) for v, pl in b['cielo']]
    return b''.join(s) + struct.pack('<2IB2I', 0, 0, b['hijos'][0], *b['hijos'][1])


# ------------------------------------------------------------- el mapa entero
def leer(d):
    if struct.unpack_from('<I', d)[0] != 85:
        raise ValueError('no es un mapa version 85')
    pos = struct.unpack_from('<6I', d, 4); x = Lector(d, 0x3c); m = {'info': x.bytes(x.f('I')), 'limites': x.f('9f')}
    ini = x.p; x.f('6f'); n, _ = x.f('2I'); x.bytes((n + 7) // 8); m['arbol'] = d[ini:x.p]
    m['solidos'] = []
    for _ in range(x.f('I')):
        x.f('I'); m['solidos'].append(leer_solido(x))
    if x.p != pos[0]:
        raise ValueError('los solidos no acaban donde empiezan los objetos')
    m['objetos'] = leer_objetos(x)
    m['ciegos'], m['rejilla'], m['colisiones'], m['particulas'] = (d[a:b] for a, b in zip(pos[1:5], pos[2:6]))
    x.p = pos[5]; m['bloques'] = [leer_bloque(x) for _ in range(x.f('I'))]; m['modelos'] = []
    for _ in range(x.f('I')):
        n = x.texto(); bl = [leer_bloque(x) for _ in range(x.f('I'))]; m['modelos'].append((n, bl))
        if x.f('I'):
            raise ValueError('modelo con grupos de luz')
    m['cola'] = d[x.p:]
    return m


def escribir(m):
    cab = struct.pack('<I', len(m['info'])) + m['info'] + struct.pack('<9f', *m['limites']) + m['arbol']
    cab += struct.pack('<I', len(m['solidos'])) + b''.join(struct.pack('<I', 0) + escribir_solido(s) for s in m['solidos'])
    dib = struct.pack('<I', len(m['bloques'])) + b''.join(map(escribir_bloque, m['bloques'])) + struct.pack('<I', len(m['modelos']))
    for n, bl in m['modelos']:
        dib += texto(n) + struct.pack('<I', len(bl)) + b''.join(map(escribir_bloque, bl)) + struct.pack('<I', 0)
    partes = [escribir_objetos(m['objetos']), m['ciegos'], m['rejilla'], m['colisiones'], m['particulas'], dib + m['cola']]
    pos, p = [], 0x3c + len(cab)
    for b in partes:
        pos.append(p); p += len(b)
    return struct.pack('<7I', 85, *pos) + bytes(32) + cab + b''.join(partes)
