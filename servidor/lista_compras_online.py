"""Lista de compras para el servidor ONLINE: un articulo por cada TIPO de compra (moneda x pestana x
dias/cantidad), SOLO de articulos VISIBLES en la tienda:
  - Cash: los que el servidor real vende (catalogo 14/3f, con sus opciones reales de dias/cantidad).
  - WC: shopdata byte 9 = 1 (PROBABLE; los 30 WC comprados por el usuario lo cumplen).
Elige el mas barato con imagen. Marca 'Ya grabado online' lo que ya esta en las capturas GUION/GUION2.
Uso: python lista_compras_online.py"""
import json, sys
from pathlib import Path
WV = Path(__file__).resolve().parent
sys.path.insert(0, str(WV))
import cuadro_items, iconos
E = WV / 'datos_estaticos'
A = json.loads((E / 'articulos.json').read_text(encoding='utf-8'))['articulos']
C = json.loads((E / 'catalogo_14_3f.json').read_text(encoding='utf-8'))['articulos']
T = json.loads((E / 'tienda_completa.json').read_text(encoding='utf-8'))['articulos']
PEST = json.loads((E / 'tienda_pestanas.json').read_text(encoding='utf-8'))['articulos']
loc = set()
for f in ['tienda_mapeo_tanda1.json', 'compras_19nov.json', 'compras_19nov_b.json']:
    q = WV / 'cuadros' / f
    if q.exists():
        loc |= {x['codigo'] for x in json.loads(q.read_text(encoding='utf-8')) if x.get('estado') == 'ok'}
# compras ya grabadas online (moneda, codigo, dias)
GRABADAS = {('Cash', 0x0c06, 30), ('Cash', 0x0c08, 30), ('Cash', 0x7544, 30), ('Cash', 0x45f0, 1),
            ('WC', 0x4c91, 30), ('WC', 0x37b8, 30), ('WC', 0x0c09, 30)}
CANT = {'caja', 'cupon'}          # grupos que se compran por cantidad


def con_imagen(c):
    try:
        return bool(iconos.icono_png(int(c)))
    except Exception:
        return False


ofertas = []                     # (moneda, pestana, clase, precio, codigo, dias)
for c, v in C.items():           # Cash visible
    pe = PEST.get(c, {}).get('pestana', '?')
    for _m, precio, dias in v['opciones']:
        clase = f'x{dias} unidades' if (dias in (10, 50, 100) or A.get(c, {}).get('grupo') in CANT and dias > 1) else f'{dias} dias'
        if A.get(c, {}).get('grupo') in CANT and dias == 1:
            clase = '1 unidad'
        ofertas.append(('Cash', pe, clase, precio, int(c), dias))
for c, v in T.items():           # WC visible
    if v['moneda'] != 'WC' or PEST.get(c, {}).get('b9') != 1:
        continue
    pe = PEST.get(c, {}).get('pestana', '?')
    for dias, precio in v['precios'].items():
        ofertas.append(('WC', pe, f'{dias} dias', precio, int(c), int(dias)))

CARO = 1_000_000                 # mas caro que esto no se propone (Medical Kit x50/x100 = 5 y 10 millones)
caros = [o for o in ofertas if o[3] > CARO]
ofertas = [o for o in ofertas if o[3] <= CARO]


def tipo(o):                     # los dias (1/7/30) solo cambian un numero: un tipo por pestana, aparte "por cantidad"
    pe = 'PERSONAJE' if o[1].startswith('PERSONAJE >') else o[1]     # rojo/azul = el mismo tipo (solo cambia el equipo)
    return (o[0], pe, 'por cantidad' if 'unidad' in o[2] else 'por dias')


tipos = {}
for o in sorted(ofertas, key=lambda o: o[3]):
    k = tipo(o)
    if k in tipos:
        tipos[k]['n'] += 1
        continue
    tipos[k] = dict(o=None, n=1, grabada=None)
for o in sorted(ofertas, key=lambda o: o[3]):
    k = tipo(o)
    if (o[0], o[4], o[5]) in GRABADAS:
        tipos[k]['grabada'] = o
    if tipos[k]['o'] is None and con_imagen(o[4]):
        tipos[k]['o'] = o
filas = []
for k, t in tipos.items():
    o = t['grabada'] or t['o']
    if o is None:
        continue
    mon, pe, clase, precio, c, dias = o
    filas.append(dict(codigo=c, hora=f'{"Tienda WC" if mon == "WC" else "Tienda"} > {pe}  |  {clase}', moneda=mon, precio=precio,
                      estado='ok' if t['grabada'] else 'pend',
                      nota=f'{t["n"]} articulos visibles de este tipo | probado en local: {"si" if c in loc else "no"}'))
# los dias: 30 ya grabado; probar 7 dias una vez por moneda (con el mismo articulo del tipo mas barato)
for mon in ('Cash', 'WC'):
    o = min((o for o in ofertas if o[0] == mon and o[5] == 7 and con_imagen(o[4])), key=lambda o: o[3])
    filas.append(dict(codigo=o[4], hora=f'{"Tienda WC" if mon == "WC" else "Tienda"} > {o[1]}  |  7 dias (prueba de 7 dias)', moneda=mon,
                      precio=o[3], estado='pend', nota='Una sola vez basta para ver la respuesta con 7 dias'))
# extras que no salen del catalogo
filas.append(dict(codigo=0x0c09, hora='Recomprar lo que ya se tiene (con WC)', moneda='WC', precio=24500, estado='ok', nota='Se suman los dias'))
filas.append(dict(codigo=0x7531, hora='Personaje PERMANENTE (mensaje 14/2a)', moneda='Cash', precio='el del juego', estado='mal',
                  nota='No esta en el catalogo de la tienda: se compra desde la pantalla del personaje; no programado'))
filas.sort(key=lambda f: (f['estado'] != 'ok', f['moneda'] != 'WC', f['precio'] if isinstance(f['precio'], int) else 1e12))
falta = [f for f in filas if f['estado'] == 'pend']
tot = {m: sum(f['precio'] for f in falta if f['moneda'] == m) for m in ('Cash', 'WC')}
titulo = (f"Compras para el online (solo visibles): {len(falta)} por hacer, "
          f"Cash {tot['Cash']:,} + WC {tot['WC']:,}").replace(',', '.')
json.dump(filas, open(WV / 'cuadros' / 'lista_compras_online.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
print(cuadro_items.cuadro(titulo, filas, str(WV / 'cuadros' / 'lista_compras_online.html'),
                          etiquetas={'ok': 'Ya grabado online', 'pend': 'Falta comprar', 'mal': 'Falta (no programado)'}))
print(titulo)
print('no propuestos por caros:', sorted({(hex(o[4]), o[2], o[3]) for o in caros}))
for f in filas:
    print(f['estado'], hex(f['codigo']), f['moneda'], f['precio'], f['hora'], '|', (A.get(str(f['codigo'])) or {}).get('nombre'))
