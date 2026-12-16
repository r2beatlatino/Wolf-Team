#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""extraer_datos: genera las tablas del cliente que usa el servidor, desde TU wolf.xfs.

    python extraer_datos.py                  (busca el juego en WV_JUEGO o en ~\Desktop\wolfteam veterano\WolfVeterano)
    python extraer_datos.py --salida carpeta (por defecto: datos_estaticos/)

Genera (no van al repo: son datos del juego, ver CONTRIBUIR.md):
  articulos.json        codigo -> nombre, grupo, icono, si se compra por cantidad, opciones del catalogo 14/3f
  paquetes.json         paquete -> [[articulo, dias_o_cantidad], ...]           (setitemdata.dat)
  tienda_completa.json  codigo -> moneda (Cash/WC/0) y precios por 1/7/30 dias (shopdata.dat)
  mejoras_armas.json    arma -> sus 4 mejoras (mira, laser...), y mejora -> precios en Gold y WP (upgradedata.dat)
  tienda_pestanas.json  codigo -> pestana de la tienda y si se ve (shopdata.dat)

catalogo_14_3f.json NO sale del cliente (es la respuesta del servidor real) y debe estar ya en la carpeta.

Formato (medido, ver protocolo/xfs_formato.md): wolf.xfs no esta cifrado; bloques zlib + un indice comprimido.
"""
import collections
import json
import mmap
import os
import re
import struct
import sys
import zlib

WV = os.path.dirname(os.path.abspath(__file__))
JUEGO = os.environ.get('WV_JUEGO') or os.path.expanduser(os.path.join('~', 'Desktop', 'wolfteam veterano', 'WolfVeterano'))


# ------------------------------------------------------------------ lector de wolf.xfs

def _indice(m):
    hp = struct.unpack_from('<I', m, 0)[0]                 # offset de la ultima cabecera XFS
    n = m[hp]
    q = hp + 1 + n
    us = int.from_bytes(m[q:q + 3], 'little'); cs = int.from_bytes(m[q + 3:q + 6], 'little')
    d = zlib.decompress(m[q + 6:q + 6 + cs]); assert len(d) == us
    pos = 0; out = {}

    def nodo(ruta):
        nonlocal pos
        nch, ln = struct.unpack_from('<IB', d, pos); pos += 5
        nombre = d[pos:pos + ln].decode('latin1'); pos += ln
        off = int.from_bytes(d[pos:pos + 6], 'little'); us_, _cs = struct.unpack_from('<II', d, pos + 6); typ = d[pos + 14]; pos += 15
        full = ruta + '/' + nombre if ruta else nombre
        if typ == 1:
            out[full.lower()] = (off, us_)
        for _ in range(nch):
            nodo(full)
    nodo('')
    return out


def _leer(m, off, us):
    pos = off; res = bytearray()
    while True:
        v = m[pos] | m[pos + 1] << 8 | m[pos + 2] << 16; fl = v >> 22
        if fl == 0: cs = v; hl = 5; st = False                                     # bloque zlib (no final)
        elif fl == 2: cs = m[pos + 3] | m[pos + 4] << 8 | m[pos + 5] << 16; hl = 8; st = False   # ultimo bloque zlib
        else: cs = v & 0x3fffff; hl = 5; st = True                                  # bloque sin comprimir
        body = m[pos + hl:pos + hl + cs]
        res += body if st else zlib.decompress(body)
        pos += hl + cs
        if fl & 2:
            break
    assert len(res) == us, (len(res), us)
    return bytes(res)


def leer_atributos(xfs):
    f = open(xfs, 'rb'); m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    idx = _indice(m)
    nombres = ['weapontext.dat', 'exitemtext.dat', 'setitemdata.dat', 'exitemdata.dat', 'weapondata.dat', 'shopdata.dat',
               'upgradedata.dat', 'oneadayshop.dat']
    return {n: _leer(m, *idx['root/wt_attributes/' + n]) for n in nombres}


def textos(d, k):
    """weapontext/exitemtext: u16 codigo + k cadenas (u16 largo + utf-16le)."""
    p = 0; out = {}
    while p < len(d):
        code = struct.unpack_from('<H', d, p)[0]; p += 2; ss = []
        for _ in range(k):
            n = struct.unpack_from('<H', d, p)[0]; p += 2
            ss.append(d[p:p + 2 * n].decode('utf-16le')); p += 2 * n
        out[code] = ss
    return out


# ------------------------------------------------------------------ tablas

def grupo(c):
    if c < 10000:
        return 'arma'
    return {10: 'exitem_efecto', 11: 'exitem', 12: 'tatuaje_B', 13: 'pack_municion/clase', 14: 'paquete', 15: 'cupon',
            16: 'scratch/power', 17: 'caja', 20: 'tatuaje_L', 21: 'tatuaje_R', 30: 'personaje', 31: 'parte_cabeza',
            32: 'parte_torso', 33: 'parte_piernas'}.get(c // 1000, 'otro_%d' % (c // 1000))


# shopdata.dat byte 17 = subpestana, en el orden de las texturas is_store_list_tab_02*.dtx (15/19/20/21/22: PROBABLE)
PESTANAS = {1: 'ARMA > Primaria', 2: 'ARMA > Secundaria', 3: 'ARMA > Rango corto de arma', 4: 'ARMA > Arrojar de arma',
            5: 'POWER UP > Bolsa', 6: 'POWER UP > Tatuaje', 7: 'POWER UP > Etcetera', 18: 'POWER UP > Scratch',
            8: 'PERSONAJE > Rojo', 9: 'PERSONAJE > Azul', 10: 'PERSONAJE > Uso comun',
            11: 'EQUIPO DE PERSONAJE > Head', 12: 'EQUIPO DE PERSONAJE > Cuerpo superior', 13: 'EQUIPO DE PERSONAJE > Cuerpo inferior',
            14: 'EX ITEM > Jackpot box', 15: 'EX ITEM > CDW / Etcetera', 19: 'EX ITEM > Etcetera', 21: 'EX ITEM (cajas)',
            16: 'SETS > Set de arma', 17: 'SETS > Set total', 20: 'SETS > Personaje', 22: 'POWER UP > Bolsa (WC)'}
REG_TIENDA = 354             # shopdata.dat: registros de 354 B, [u32 idx][u32 codigo][u8 moneda 1=Cash 4=WC 0=nada]...
PRECIOS = {'Cash': 90, 'WC': 234, '0': 90}   # u32 por 1/7/30 dias desde ese offset (SUPUESTO para moneda 0)


def mejoras_armas(a):
    """weapondata: registro = [codigo u32][10 B][L nombre][4 B][L icono] y, 186 B despues, 4 x u32 con sus mejoras.
    upgradedata: [codigo u32][1 u32]...; en +207 cinco precios u32 (mas de 60 dias, 30, 7, 1 y el resto) y en +227 los WP.
    Comprobado con el juego abierto: 663 de 663 precios y las 185 armas."""
    y, u = a['weapondata.dat'], a['upgradedata.dat']
    armas = {}
    for m in re.finditer(re.escape(struct.pack('<H', 6) + 'normal'.encode('utf-16le')), y):
        o = m.end() + 4
        o += 2 + 2 * struct.unpack_from('<H', y, o)[0]
        for d in (186, 188):                         # 188 solo en 8601 y 8602
            v = struct.unpack_from('<4I', y, o + d)
            if all(0 < x < 0x10000 for x in v):      # las granadas llevan 1 0 0 0: no son mejoras
                armas[str(struct.unpack_from('<I', y, m.start() - 14)[0])] = list(v)
                break
    mejoras, o = {}, 0
    for c in sorted({x for v in armas.values() for x in v if x}):
        o = u.index(struct.pack('<II', c, 1), o)
        mejoras[str(c)] = {'precios': list(struct.unpack_from('<5I', u, o + 207)), 'wp': u[o + 227]}
        o += 200
    return armas, mejoras


def oferta_del_dia(a):
    """oneadayshop: registros de 16 B [codigo][desde][hasta][dia del mes], sorteo sobre 10000 (el juego no lo lee: lo
    usa el servidor). Precios de la oferta: shopdata +338 en Gold y +342 en Cash (leido del juego abierto)."""
    o, s = a['oneadayshop.dat'], a['shopdata.dat']
    precios = {struct.unpack_from('<I', s, i + 4)[0]: struct.unpack_from('<2I', s, i + 338) for i in range(0, len(s), REG_TIENDA)}
    dias = {}
    for i in range(0, len(o), 16):
        c, desde, hasta, dia = struct.unpack_from('<4I', o, i)
        if all(precios.get(c, (0, 0))) and hasta > desde:      # 14018-14020 no estan en la tienda de este juego
            dias.setdefault(str(dia), []).append([c, hasta - desde, *precios[c]])
    return dias


def generar(a, cat):
    w = textos(a['weapontext.dat'], 5); e = textos(a['exitemtext.dat'], 3)
    nombre = lambda c: (w.get(c) or e.get(c) or [None])[0]

    d = a['setitemdata.dat']; assert len(d) % 140 == 0
    paq, nombres = {}, {}
    for i in range(0, len(d), 140):
        c = struct.unpack_from('<I', d, i)[0]
        pr = [list(struct.unpack_from('<II', d, i + 4 + 8 * k)) for k in range(17)]
        paq[str(c)] = [p for p in pr if p[0]]
        nombres[str(c)] = nombre(c)

    x = a['exitemdata.dat']; uso, icono = {}, {}
    for mt in re.finditer(rb'(?s)(..)\x00\x00\xff{8}', x):
        c = struct.unpack_from('<I', x, mt.start())[0]
        if 10000 <= c < 40000:
            uso[c] = struct.unpack_from('<I', x, mt.start() + 12)[0]
            pm = re.search(rb'((?:[\x20-\x7e]\x00){4,}?)\.\x00d\x00t\x00x\x00', x[mt.start():mt.start() + 1200])
            if pm:
                icono[c] = pm.group(1).decode('utf-16le').split('\\')[-1]
    y = a['weapondata.dat']
    for mt in re.finditer(rb'(?s)(..)\x00\x00\xff\xff\xff\x7f', y):
        c = struct.unpack_from('<I', y, mt.start())[0]
        if 0 < c < 10000 and c not in icono:
            pm = re.search(rb'((?:[\x20-\x7e]\x00){4,}?)\.\x00d\x00t\x00x\x00', y[mt.start():mt.start() + 400])
            if pm:
                icono[c] = pm.group(1).decode('utf-16le').split('\\')[-1]

    art = {}
    for c in sorted(set(w) | set(e) | set(uso) | {i for v in paq.values() for i, _ in v}):
        if c == 0:
            continue
        it = {'nombre': nombre(c), 'tabla': 'weapontext' if c in w else ('exitemtext' if c in e else None), 'grupo': grupo(c)}
        if c in icono: it['icono'] = icono[c]
        if c in uso: it['exitemdata_uso'] = uso[c]
        it['consumible_por_cantidad'] = (c // 1000 == 17) or uso.get(c) in (25, 26)
        if str(c) in paq: it['es_paquete'] = True
        if str(c) in cat: it['catalogo'] = cat[str(c)]['opciones']
        art[str(c)] = it

    s = a['shopdata.dat']; assert len(s) % REG_TIENDA == 0
    tienda, pest = {}, {}
    for i in range(0, len(s), REG_TIENDA):
        r = s[i:i + REG_TIENDA]
        c = str(struct.unpack_from('<I', r, 4)[0])
        mon = {1: 'Cash', 4: 'WC'}.get(r[8], '0')
        precios = {dias: struct.unpack_from('<I', r, PRECIOS[mon] + 4 * k)[0] for k, dias in enumerate(('1', '7', '30'))}
        tienda[c] = {'moneda': mon, 'precios': {k: v for k, v in precios.items() if v}}
        pest[c] = {'pestana': PESTANAS.get(r[17], f'pestana {r[17]}'), 'b16': r[16], 'b17': r[17],
                   'tienda': 'WC' if r[8] == 4 else 'Cash', 'b9': r[9]}
    armas, mejoras = mejoras_armas(a)
    return dict(
        oferta_del_dia={'descripcion': 'ONE A DAY: dia del mes -> [[codigo, peso en el sorteo, precio en Gold, precio en Cash], ...]',
                        'articulos': oferta_del_dia(a)},
        mejoras_armas={'descripcion': 'arma -> 4 mejoras; mejora -> precios en Gold segun los dias del arma '
                                      '(>60, >30, >7, >1, resto) y WP', 'armas': armas, 'mejoras': mejoras},
        paquetes={'descripcion': 'paquete (decimal) -> [[codigo_item, dias_o_cantidad], ...] (setitemdata.dat); nombres = exitemtext.dat',
                  'fuente': 'wolf.xfs Root/wt_attributes/setitemdata.dat (extraer_datos.py)', 'paquetes': paq, 'nombres': nombres},
        articulos={'descripcion': 'codigo -> nombre (weapontext/exitemtext), grupo por rango de codigo (PROBABLE), icono, '
                                  'exitemdata_uso, consumible_por_cantidad (PROBABLE), catalogo = opciones de 14/3f',
                   'fuente': 'wolf.xfs Root/wt_attributes (extraer_datos.py)', 'articulos': art},
        tienda_completa={'descripcion': 'shopdata.dat: codigo -> moneda (1=Cash 4=WC) y precios por 1/7/30 dias '
                                        '(Cash en +90, WC en +234; medido contra compras reales)', 'articulos': tienda},
        tienda_pestanas={'descripcion': 'shopdata.dat byte 17 = subpestana (orden de las texturas is_store_list_tab_02*); '
                                        'b9 = 1: en WC se ve en la tienda (PROBABLE). En Cash se ve lo del catalogo 14/3f.',
                         'articulos': pest})


def main():
    salida = sys.argv[sys.argv.index('--salida') + 1] if '--salida' in sys.argv else os.path.join(WV, 'datos_estaticos')
    xfs = os.path.join(JUEGO, 'wolf.xfs')
    if not os.path.isfile(xfs):
        sys.exit(f'No encuentro wolf.xfs en {JUEGO}. Pon la carpeta del juego en la variable WV_JUEGO.')
    cat_p = os.path.join(salida, 'catalogo_14_3f.json')
    if not os.path.isfile(cat_p):
        cat_p = os.path.join(WV, 'datos_estaticos', 'catalogo_14_3f.json')
    cat = json.load(open(cat_p, encoding='utf-8'))['articulos']
    tablas = generar(leer_atributos(xfs), cat)
    os.makedirs(salida, exist_ok=True)
    for n, t in tablas.items():
        json.dump(t, open(os.path.join(salida, n + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('→ listo:', ', '.join(f'{n} ({len(t.get("articulos") or t.get("paquetes") or t.get("armas"))})' for n, t in tablas.items()))


if __name__ == '__main__':
    main()
