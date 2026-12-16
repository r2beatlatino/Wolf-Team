"""Pone nuestros mapas (la lista MAPAS) en el menu de TU juego, sin tocar los que ya hay.

  python instalar.py            crea los mapas y sus imagenes y los pone en el juego
  python instalar.py --quitar   lo deja todo como estaba

El juego lee primero los archivos sueltos de su carpeta Img y despues los de wolf.xfs (que aqui solo se lee). Son
todos archivos nuevos menos uno, la lista de nombres en espanol (Img/servernotice/stringtable.dat): de esa se guarda
una copia en datos/mapas/respaldo. Nada de lo que sale de aqui va al repo: se hace con los archivos de tu juego.
Hace falta cerrar y abrir el juego. En la otra PC hay que instalarlo igual.
"""
import importlib, mmap, os, re, shutil, struct, subprocess, sys
import formato as F, ventisca as V
import extraer_datos as E

# orden: sitio en la lista del menu. Camaras: (ojo, mira, angulo) de la imagen del menu y de la de carga. cielo: niebla, arriba y horizonte.
MAPAS = [dict(clave='ice_strike', nombre='Ice Strike', modulo='ventisca', id=106, texto=11054, orden=2, cielo=None,
              menu=((0, 1050, -2030), (0, 60, 320), 92), carga=((-1450, 4650, -4800), (-90, -240, -90), 50)),
         dict(clave='torre_tormenta', nombre='Torre Tormenta', modulo='torre', id=107, texto=11055, orden=3, cielo=((22, 28, 40), (10, 14, 24), (44, 56, 76)),
              menu=((1620, 560, -560), (-300, 330, 60), 88), carga=((-1500, 4300, -4600), (-60, -200, -60), 50)),
         dict(clave='helipuerto', nombre='Helipuerto', modulo='helipuerto', id=108, texto=11056, orden=4, cielo=((30, 54, 54), (20, 36, 38), (96, 140, 138)),
              menu=((-1250, 620, -1250), (150, 120, 150), 80), carga=((-1500, 4300, -4600), (-60, -200, -60), 50)),
         dict(clave='azotea', nombre='Azotea', modulo='azotea', id=109, texto=11057, orden=5, cielo=((22, 28, 46), (10, 13, 26), (40, 52, 88)),
              menu=((-1300, 420, -1500), (150, 60, 200), 80), carga=((-1500, 4300, -4600), (-60, -200, -60), 50)),
         dict(clave='piramide', nombre='Pirámide', modulo='piramide', id=110, texto=11058, orden=6, cielo=((206, 160, 118), (96, 104, 136), (240, 176, 112)),
              menu=((-1150, 560, -2100), (60, 330, 0), 82), carga=((-1500, 4300, -4600), (-60, -200, -60), 50))]
CARPETA = os.path.join(V.RAIZ, 'datos', 'mapas'); RESPALDO = os.path.join(CARPETA, 'respaldo', 'stringtable.dat')
ATR, CARGA, TEXTOS = 'wt_interface/attributes/map/mapattribute.txt', 'wt_interface/attributes/map/maploadattributes.txt', 'servernotice/stringtable.dat'
IMAGENES = dict(menu='map/{}', sala='map/br_map_death/{}', mini='map/mini/mini_{}', carga='loading/ld_map_{}', titulo='loading/ld_title_{}')
LADO = 2650.0                                                 # medio lado del minimapa, en unidades del mapa
_w = lambda r: r.replace('/', '\\\\')
mundo = lambda m: f"worlds/retailmultiplayer/{m['clave']}.dat"
img = lambda m, k: f"wt_interface/{IMAGENES[k].format(m['clave'])}.dtx"
hecho = lambda m, k: os.path.join(CARPETA, f"{m['clave']}{k}")

ficha = lambda m: f'''
[START]
MapIdentity		{m['id']}
MapType			FM_BATTLE
MapName			{m['texto']}
Description		{m['texto']}
MapTexture		"{_w(img(m, 'menu'))}"
FieldMiniMapTexture	"{_w(img(m, 'sala'))}"
RedLoadingMapTexture	"{_w(img(m, 'carga'))}"
BlueLoadingMapTexture	"{_w(img(m, 'carga'))}"
MiniMapTexture		"{_w(img(m, 'mini'))}"
MiniMapRect		{-LADO}f, {LADO}f, {LADO}f, {-LADO}f
MapFileName		"{_w(mundo(m))}"
RespawnWaitTimeBlue     5000
RespawnWaitTimeRed      5000
MapSortID               {m['orden']}
[END]
'''
ficha_carga = lambda m: f'''
[START]
MapID		{m['id']}			
MapNameRect	0,0,511,69	
MapNameTexture 	"{_w(img(m, 'titulo'))}"
MiniMapNameRect	180, {63 + 21 * MAPAS.index(m)}, 360, {83 + 21 * MAPAS.index(m)}
MapAreaText	""
MapAirView	"{_w(img(m, 'carga'))}"
MapAirViewPos   0,0
[END]
'''


# ------------------------------------------------------------------------------------------ textos
def leer_textos(b):
    p, out = 0, []
    while p < len(b):
        i, n = struct.unpack_from('<HH', b, p); out.append((i, b[p + 4:p + 4 + 2 * n])); p += 4 + 2 * n
    return out


def con_nombres(b):
    """La lista de nombres con los nuestros detras del ultimo mapa."""
    mios = {m['texto'] for m in MAPAS}; t = [x for x in leer_textos(b) if x[0] not in mios]
    k = max((i for i, x in enumerate(t) if 11000 <= x[0] < min(mios)), default=len(t) - 1) + 1
    t[k:k] = [(m['texto'], m['nombre'].encode('utf-16-le')) for m in MAPAS]
    return b''.join(struct.pack('<HH', i, len(s) // 2) + s for i, s in t)


def con_fichas(b, ficha, clave):
    """El archivo de fichas (UTF-16) con las nuestras detras de la ultima."""
    t = b.decode('utf-16')
    for m in MAPAS:
        if re.search(rf"(?im)^\s*{clave}\s+{m['id']}\b", t): raise SystemExit(f"El numero {m['id']} ya lo usa otro mapa: cambialo en MAPAS")
    k = [x.end() for x in re.finditer(r'(?im)^\s*\[END\]', t)][-1]; mias = '\n'.join(ficha(m) for m in MAPAS)
    return b'\xff\xfe' + (t[:k] + '\r\n' + mias.replace('\n', '\r\n') + t[k:].lstrip('\r\n')).encode('utf-16-le')


# ------------------------------------------------------------------------------------------ imagenes
def dtx(im):
    """Imagen RGBA -> .dtx de 32 bits sin comprimir, con la misma cabecera que las del menu."""
    r, g, b, a = im.convert('RGBA').split(); from PIL import Image
    cab = struct.pack('<IiHHHHII', 0, -5, im.width, im.height, 1, 0, 8, 0) + bytes([0, 1, 3])
    return cab.ljust(164, b'\0') + Image.merge('RGBA', (b, g, r, a)).tobytes()


def letra(n):
    from PIL import ImageFont
    for f in ('ariblk.ttf', 'arialbd.ttf', 'DejaVuSans-Bold.ttf'):
        try: return ImageFont.truetype(f, n)
        except OSError: pass
    return ImageFont.load_default()


def rotulo(texto, n, arriba=(255, 255, 255), abajo=(120, 190, 235)):
    """El nombre con degradado de hielo y borde oscuro."""
    from PIL import Image, ImageDraw, ImageFilter
    f = letra(n); c = ImageDraw.Draw(Image.new('L', (1, 1))).textbbox((0, 0), texto, font=f); b = max(2, n // 12); m = 3 * b
    tam = (c[2] - c[0] + 2 * m, c[3] - c[1] + 2 * m); pos = (m - c[0], m - c[1])
    cara, borde = Image.new('L', tam), Image.new('L', tam)
    ImageDraw.Draw(cara).text(pos, texto, font=f, fill=255); ImageDraw.Draw(borde).text(pos, texto, font=f, fill=255, stroke_width=b)
    g = Image.new('RGBA', (1, tam[1]))
    for y in range(tam[1]): k = y / (tam[1] - 1); g.putpixel((0, y), tuple(int(p + (q - p) * k) for p, q in zip(arriba, abajo)) + (255,))
    im = Image.new('RGBA', tam); im.paste((8, 24, 44, 255), mask=borde.filter(ImageFilter.GaussianBlur(b / 2)).point(lambda v: min(255, v * 2)))
    im.paste(g.resize(tam), mask=cara); return im


def planta(lado, rosa):
    """El mapa desde arriba, cuadrado de 2*LADO: para el minimapa (gris) y la sala (rojizo)."""
    from PIL import Image, ImageDraw, ImageFilter
    e = 3; n = lado * e; P = lambda q: [((x + LADO) / (2 * LADO) * n, (LADO - z) / (2 * LADO) * n) for x, z in q]
    suelo, muro, borde, ladr = ((188, 140, 132), (104, 62, 58), (236, 205, 198), (70, 34, 32)) if rosa else ((150, 168, 180), (74, 90, 104), (225, 238, 246), (110, 62, 46))
    im = Image.new('RGBA', (n, n)); d = ImageDraw.Draw(im); d.polygon(P(V.SALA), fill=suelo + (235,))
    s = Image.new('RGBA', (n, n)); ds = ImageDraw.Draw(s)
    recto = lambda q: (lambda k: [(-k[(-1., 0., 0.)], -k[(0., 0., -1.)]), (k[(1., 0., 0.)], -k[(0., 0., -1.)]), (k[(1., 0., 0.)], k[(0., 0., 1.)]), (-k[(-1., 0., 0.)], k[(0., 0., 1.)])])(dict(q))
    bajo = lambda q: -dict(q).get((0., -1., 0.), 0.0)                             # a que altura empieza la pieza
    for p in V.PRISMAS: ds.polygon(P(V.ensanchar(p[0], 18)), fill=(20, 28, 36, 150))
    s = s.filter(ImageFilter.GaussianBlur(4 * e))
    hueco = Image.new('L', (n, n)); ImageDraw.Draw(hueco).polygon(P(V.SALA), fill=255)
    im = Image.composite(Image.alpha_composite(im, s), im, hueco); d = ImageDraw.Draw(im)
    piezas = [(P(p[0]), muro) for p in V.PRISMAS] + [(P(recto(q)), suelo) for q, _, _ in V.CUEVAS if bajo(q) == 0 and (0., 1., 0.) in dict(q)] + \
             [(P(recto(q)), ladr if t == V.CAJA else borde if t == V.MURETE else muro) for q, t in V.MACIZOS if bajo(q) < 230]
    for q, tono in piezas: d.polygon(q, fill=tono + (255,)); d.line(q + q[:1], fill=borde + (255,), width=e)
    abajo = Image.new('RGBA', (n, n)); da = ImageDraw.Draw(abajo)              # el nivel de abajo, por encima y transparente
    for q, _, _ in V.CUEVAS:
        if bajo(q) < 0 or (0., 1., 0.) not in dict(q): da.polygon(P(recto(q)), fill=(90, 190, 235, 95))
    im = Image.alpha_composite(im, abajo); d = ImageDraw.Draw(im)
    q = P(V.SALA); d.line(q + q[:1], fill=borde + (255,), width=2 * e, joint='curve')
    return im.resize((lado, lado), Image.LANCZOS)


def imagenes(c, m, lee):
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
    import vista
    out = {}; nombre = c['nombre'].upper()
    if c['cielo']: vista.NB, vista.CIELO = vista.np.array(c['cielo'][0], float), c['cielo'][1:]
    # La del menu: solo se ve la esquina de 406 x 119. Sin letras, como las demas: el nombre lo pone el juego
    f = vista.render(m, lee, *c['menu'], 812, 238, False).convert('RGBA')
    f = ImageEnhance.Contrast(ImageEnhance.Color(f).enhance(1.5)).enhance(1.15)
    im = Image.new('RGBA', (512, 128)); im.paste(f.resize((406, 119), Image.LANCZOS), (0, 0)); out['menu'] = im
    # La de la sala: 285 x 246 sobre fondo oscuro, con los dos equipos
    im = Image.new('RGBA', (512, 256)); d = ImageDraw.Draw(im); d.rectangle([0, 0, 284, 245], fill=(38, 8, 10, 255)); im.alpha_composite(planta(232, True), (26, 7))
    for t, x, tono in (('Blue', 46, (96, 176, 255, 255)), ('Red', 239, (255, 96, 88, 255))): d.text((x, 123) if V.FRENTE == 'x' else (142, 222 if t == 'Blue' else 22), t, font=letra(12), fill=tono, anchor='mm', stroke_width=2, stroke_fill=(20, 4, 6, 255))
    out['sala'] = im; out['mini'] = planta(512, False)
    # La de carga: 1024 x 768, el mapa entero sobre su plano oscurecido
    im = Image.new('RGBA', (1024, 1024), (0, 0, 0, 255)); fondo = planta(900, False); fondo.putalpha(fondo.getchannel('A').point(lambda v: v // 7)); im.alpha_composite(fondo, (320, -0))
    ImageDraw.Draw(im).rectangle([0, 768, 1024, 1024], fill=(0, 0, 0, 255)); ImageDraw.Draw(im).rectangle([0, 284, 1023, 424], fill=(10, 13, 16, 255))
    a = vista.render(m, lee, *c['carga'], 660, 500, False, 2, False); im.alpha_composite(a.crop(a.getbbox()), (20, 120))
    out['carga'] = im
    im = Image.new('RGBA', (1024, 1024)); r = rotulo(nombre, 50 if len(nombre) < 12 else 44, abajo=(170, 190, 205)); im.alpha_composite(r, (0, max(0, (69 - r.height) // 2))); out['titulo'] = im
    return out


# ------------------------------------------------------------------------------------------ instalar
def preparar(clave):
    """Crea el .dat y las imagenes de un mapa en datos/mapas. Cada uno en su proceso, porque comparten el generador."""
    c = next(m for m in MAPAS if m['clave'] == clave); importlib.import_module(c['modulo'])
    sys.path.insert(0, V.RAIZ); import jugar
    with open(os.path.join(jugar.carpeta_juego(jugar.leer_config()), 'wolf.xfs'), 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        ind = E._indice(mm); lee = lambda k: E._leer(mm, *ind[k])
        datos = F.escribir(V.crear(lee('root/worlds/retailmultiplayer/storage.dat'))); mal = V.revisar(datos)
        if mal: sys.exit(f"{c['nombre']} MAL: " + '; '.join(mal[:8]))
        with open(hecho(c, '.dat'), 'wb') as f2: f2.write(datos)
        for k, im in imagenes(c, F.leer(datos), lee).items(): im.save(hecho(c, f'_{k}.png'))


def main():
    sys.path.insert(0, V.RAIZ); import jugar; from PIL import Image
    juego = jugar.carpeta_juego(jugar.leer_config()); ruta = lambda r: os.path.join(juego, 'Img', *r.split('/'))
    nuestros = [ATR, CARGA] + [mundo(m) for m in MAPAS] + [img(m, k) for m in MAPAS for k in IMAGENES]; marca = os.path.join(CARPETA, 'respaldo', 'instalado.txt')
    if sys.argv[1:] == ['--quitar']:
        if not os.path.exists(marca): sys.exit('Nuestros mapas no estan instalados.')
        for r in nuestros:
            if os.path.exists(ruta(r)): os.remove(ruta(r))
        shutil.copyfile(RESPALDO, ruta(TEXTOS)); os.remove(marca); print('Mapas quitados: el juego queda como estaba.'); return
    if len(sys.argv) == 3 and sys.argv[1] == '--preparar': return preparar(sys.argv[2])
    if sys.argv[1:]: sys.exit(__doc__)
    if not os.path.exists(marca):
        otros = [r for r in nuestros if os.path.exists(ruta(r))]
        if otros: sys.exit('Ya habia archivos sueltos con estos nombres y no los toco: ' + ', '.join(otros))
        os.makedirs(os.path.dirname(RESPALDO), exist_ok=True); shutil.copyfile(ruta(TEXTOS), RESPALDO)
    for p in [subprocess.Popen([sys.executable, os.path.abspath(__file__), '--preparar', m['clave']]) for m in MAPAS]:
        if p.wait(): sys.exit('No se ha instalado nada.')
    with open(os.path.join(juego, 'wolf.xfs'), 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        ind = E._indice(mm); lee = lambda k: E._leer(mm, *ind[k])
        sale = {ATR: con_fichas(lee('root/' + ATR), ficha, 'MapIdentity'), CARGA: con_fichas(lee('root/' + CARGA), ficha_carga, 'MapID')}
    for m in MAPAS:
        with open(hecho(m, '.dat'), 'rb') as f: sale[mundo(m)] = f.read()
        for k in IMAGENES: sale[img(m, k)] = dtx(Image.open(hecho(m, f'_{k}.png')))
    with open(ruta(TEXTOS), 'rb') as f: sale[TEXTOS] = con_nombres(f.read())
    with open(marca, 'w') as f: f.write('\n'.join(m['nombre'] for m in MAPAS))
    for r, b in sale.items():
        os.makedirs(os.path.dirname(ruta(r)), exist_ok=True)
        with open(ruta(r), 'wb') as f: f.write(b)
    print(', '.join(m['nombre'] for m in MAPAS) + f' instalados ({len(sale)} archivos). Cierra y abre el juego: salen en Deathmatch.')


if __name__ == '__main__': main()
