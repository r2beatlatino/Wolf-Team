"""Iconos de articulos sacados de wolf.xfs (SOLO LECTURA) -> PNG.

Los iconos estan en Root/wt_interface/item/forge/<icono>.dtx (formato DTX de LithTech: cabecera de
164 bytes + imagen; los de 65.700 bytes son 128x128 BGRA de 32 bits sin comprimir). El nombre del
icono de cada articulo esta en datos_estaticos/articulos.json (campo 'icono').
Uso:  python iconos.py 0x4c91 0x36b7 ...   -> guarda datos_estaticos/iconos/<codigo>.png
"""
import json, mmap, os, struct, sys, zlib
from pathlib import Path

BASE = Path(__file__).resolve().parent
XFS = Path(((__import__('os').environ.get('WV_JUEGO') or __import__('os').path.expanduser(r'~\Desktop\wolfteam veterano\WolfVeterano')) + r"\wolf.xfs"))
SAL = BASE / 'datos_estaticos' / 'iconos'
_idx = None
_arts = None


def _abrir():
    f = open(XFS, 'rb')
    return mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)


def _indice(m):
    """{nombre_archivo_minusculas: [(ruta, offset, tam)]} solo de .dtx de la interfaz."""
    global _idx
    if _idx is not None:
        return _idx
    hp = struct.unpack_from('<I', m, 0)[0]
    n = m[hp]
    q = hp + 1 + n
    cs = int.from_bytes(m[q + 3:q + 6], 'little')
    d = zlib.decompress(m[q + 6:q + 6 + cs])
    pos = 0
    out = {}

    def nodo(ruta):
        nonlocal pos
        nch, ln = struct.unpack_from('<IB', d, pos); pos += 5
        nom = d[pos:pos + ln].decode('latin1'); pos += ln
        off = int.from_bytes(d[pos:pos + 6], 'little'); us = struct.unpack_from('<I', d, pos + 6)[0]; pos += 15
        full = ruta + '/' + nom if ruta else nom
        if nom.lower().endswith('.dtx') and '/wt_interface/' in full.lower():
            out.setdefault(nom.lower(), []).append((full, off, us))
        for _ in range(nch):
            nodo(full)
    nodo('')
    _idx = out
    return out


def _leer(m, off, us):
    pos = off; res = bytearray()
    while True:
        v = m[pos] | m[pos + 1] << 8 | m[pos + 2] << 16; fl = v >> 22
        if fl == 0: cs = v; hl = 5; st = False
        elif fl == 2: cs = m[pos + 3] | m[pos + 4] << 8 | m[pos + 5] << 16; hl = 8; st = False
        else: cs = v & 0x3fffff; hl = 5; st = True
        body = m[pos + hl:pos + hl + cs]
        res += body if st else zlib.decompress(body)
        pos += hl + cs
        if fl & 2:
            break
    return bytes(res)


def _png(w, h, rgba):
    def chunk(t, data):
        return struct.pack('>I', len(data)) + t + data + struct.pack('>I', zlib.crc32(t + data) & 0xffffffff)
    raw = b''.join(b'\x00' + rgba[y * w * 4:(y + 1) * w * 4] for y in range(h))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


def _dtx_a_png(dtx):
    """DTX 32 bits (BGRA) sin comprimir -> PNG. Devuelve None si el formato es otro."""
    if len(dtx) < 164:
        return None
    w, h = struct.unpack_from('<HH', dtx, 8)
    datos = dtx[164:164 + w * h * 4]
    if w == 0 or h == 0 or len(datos) != w * h * 4:
        return None
    rgba = bytearray(datos)
    rgba[0::4], rgba[2::4] = datos[2::4], datos[0::4]       # BGRA -> RGBA
    # Recorte al area con dibujo (el icono ocupa solo una parte de la textura)
    alfa = rgba[3::4]
    filas = [y for y in range(h) if any(alfa[y * w:(y + 1) * w])]
    cols = [x for x in range(w) if any(alfa[y * w + x] for y in filas)] if filas else []
    if filas and cols:
        x0, x1, y0, y1 = cols[0], cols[-1] + 1, filas[0], filas[-1] + 1
        rec = b''.join(bytes(rgba[(y * w + x0) * 4:(y * w + x1) * 4]) for y in range(y0, y1))
        return _png(x1 - x0, y1 - y0, rec)
    return _png(w, h, bytes(rgba))


def articulos():
    global _arts
    if _arts is None:
        _arts = json.loads((BASE / 'datos_estaticos' / 'articulos.json').read_text(encoding='utf-8'))['articulos']
    return _arts


def icono_png(codigo, m=None):
    """Ruta del PNG del icono del articulo (lo extrae la primera vez) o None si no hay icono."""
    SAL.mkdir(parents=True, exist_ok=True)
    dst = SAL / f'{codigo:04x}.png'
    if dst.exists():
        return dst
    a = articulos().get(str(codigo)) or {}
    nom = (a.get('icono') or '').lower()
    if not nom:
        return None
    m = m or _abrir()
    cands = _indice(m).get(nom + '.dtx', [])
    cands.sort(key=lambda c: (0 if '/item/forge/' in c[0].lower() else 1 if '/item/' in c[0].lower() else 2))
    for ruta, off, us in cands:
        png = _dtx_a_png(_leer(m, off, us))
        if png:
            dst.write_bytes(png)
            return dst
    return None


if __name__ == '__main__':
    m = _abrir()
    for x in sys.argv[1:]:
        c = int(x, 0)
        p = icono_png(c, m)
        print(hex(c), (articulos().get(str(c)) or {}).get('nombre'), '->', p)
