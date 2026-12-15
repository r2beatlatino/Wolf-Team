"""Compara lo COMPRADO (cuadros/tienda_mapeo.json, de mapeo_tienda.py) con la TIENDA COMPLETA del juego
(datos_estaticos/tienda_completa.json, de shopdata.dat). Lo que esta en la tienda y nunca llego como compra
= el juego no lo dejo comprar o no se intento. Genera cuadros/no_comprados_<moneda>.html con imagen.
Uso: python comparar_tienda.py [Cash|WC|todas]"""
import json, sys
from pathlib import Path
WV = Path(__file__).resolve().parent
sys.path.insert(0, str(WV))
import cuadro_items

quien = sys.argv[1] if len(sys.argv) > 1 else 'todas'
tienda = json.loads((WV / 'datos_estaticos' / 'tienda_completa.json').read_text(encoding='utf-8'))['articulos']
mapeo = json.loads((WV / 'cuadros' / 'tienda_mapeo.json').read_text(encoding='utf-8'))
ok = {x['codigo'] for x in mapeo if x['estado'] == 'ok'}
mal = {x['codigo'] for x in mapeo if x['estado'] == 'mal'}
for mon in (['Cash', 'WC'] if quien == 'todas' else [quien]):
    cods = sorted(int(c) for c, a in tienda.items() if a['moneda'] == mon)
    comprados = [c for c in cods if c in ok]
    faltan = [c for c in cods if c not in ok]
    print(f'{mon}: en la tienda {len(cods)} | comprados {len(comprados)} | NO comprados {len(faltan)}'
          f' | rechazados por el servidor {len([c for c in cods if c in mal])}')
    filas = []
    for c in faltan:
        pr = tienda[str(c)]['precios']
        p = min(pr.items()) if pr else (0, 0)
        filas.append(dict(codigo=c, hora='', moneda=mon, precio=p[1], estado='mal' if c in mal else 'pend',
                          nota=('Rechazado por el servidor' if c in mal else 'No llego ninguna compra (bloqueado por el juego o no intentado)')
                               + (f' - {p[0]} dias' if p[0] else '')))
    if filas:
        cuadro_items.cuadro(f'Tienda {mon}: {len(faltan)} de {len(cods)} sin comprar', filas,
                            str(WV / 'cuadros' / f'no_comprados_{mon}.html'))
