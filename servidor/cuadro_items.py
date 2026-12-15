"""Genera un cuadro HTML con IMAGEN de cada articulo + estado (funciona / no funciona / sin confirmar).
Uso: from cuadro_items import cuadro; cuadro('titulo', filas, 'salida.html')
  filas = [dict(codigo=0x4c91, hora='15:08', moneda='WC', precio=50000, estado='ok'|'mal'|'pend', nota='...')]
Los iconos salen de wolf.xfs (iconos.py) y van incrustados en el HTML."""
import base64, html, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import iconos

ESTADO = {'ok': ('Funciona', '#1D9E75', '#E1F5EE'), 'mal': ('No funciona', '#A32D2D', '#FCEBEB'),
          'pend': ('Sin confirmar', '#854F0B', '#FAEEDA')}


def _img(codigo):
    try:
        p = iconos.icono_png(codigo)
    except Exception:
        p = None
    if not p:
        return '<div class="noimg">sin imagen</div>'
    return f'<img src="data:image/png;base64,{base64.b64encode(Path(p).read_bytes()).decode()}" alt="">'


def cuadro(titulo, filas, salida, etiquetas=None):
    arts = iconos.articulos()
    paq = json.loads((iconos.BASE / 'datos_estaticos' / 'paquetes.json').read_text(encoding='utf-8'))
    tr = []
    for f in filas:
        c = f['codigo']; a = arts.get(str(c)) or {}
        nom = a.get('nombre') or '(sin nombre en el juego)'
        cont = paq['paquetes'].get(str(c))
        extra = ''
        if cont:
            extra = '<div class="cont">Trae: ' + ', '.join(html.escape((arts.get(str(x)) or {}).get('nombre') or hex(x)) for x, _v in cont) + '</div>'
        et, col, bg = ESTADO.get(f.get('estado', 'pend'), ESTADO['pend'])
        et = (etiquetas or {}).get(f.get('estado', 'pend'), et)
        precio = f'{f["precio"]:,}'.replace(',', '.') if isinstance(f.get('precio'), int) else html.escape(str(f.get('precio', '')))
        tr.append(f'''<tr><td class="ic">{_img(c)}</td>
<td><div class="nom">{html.escape(nom)}</div><div class="cod">0x{c:04X} · {html.escape(f.get("hora", ""))}</div>{extra}</td>
<td>{html.escape(f.get("moneda", ""))}</td><td class="num">{precio}</td>
<td><span class="est" style="color:{col};background:{bg}">{et}</span><div class="nota">{html.escape(f.get("nota", ""))}</div></td></tr>''')
    doc = f'''<!doctype html><html lang="es"><head><meta charset="utf-8"><title>{html.escape(titulo)}</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>
:root{{--bg:#fff;--fg:#1f1e1d;--mut:#6b6a66;--bd:#e3e1da;--ic:#2b2b2b}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1f1e1d;--fg:#f0eee6;--mut:#a3a19a;--bd:#3a3936;--ic:#2b2b2b}}}}
body{{background:var(--bg);color:var(--fg);font-family:system-ui,Segoe UI,sans-serif;margin:16px}}
h1{{font-size:18px;font-weight:500;margin:0 0 12px}} table{{border-collapse:collapse;width:100%;font-size:14px}}
td,th{{border-bottom:1px solid var(--bd);padding:8px;vertical-align:top;text-align:left}} th{{color:var(--mut);font-weight:500;font-size:12px}}
.ic{{width:140px}} .ic img{{max-width:140px;max-height:90px;background:var(--ic);border-radius:6px;padding:4px}}
.noimg{{width:120px;height:60px;border:1px dashed var(--bd);border-radius:6px;color:var(--mut);font-size:12px;display:flex;align-items:center;justify-content:center}}
.nom{{font-weight:500}} .cod,.nota,.cont{{color:var(--mut);font-size:12px;margin-top:2px}} .num{{text-align:right;white-space:nowrap}}
.est{{font-size:12px;padding:2px 8px;border-radius:6px;white-space:nowrap;font-weight:500}}
</style></head><body><h1>{html.escape(titulo)}</h1><table><tr><th>Imagen</th><th>Artículo</th><th>Moneda</th><th>Precio</th><th>Estado</th></tr>
{''.join(tr)}</table></body></html>'''
    Path(salida).write_text(doc, encoding='utf-8')
    return salida


if __name__ == '__main__':
    filas = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    print(cuadro(sys.argv[2], filas, sys.argv[3]))
