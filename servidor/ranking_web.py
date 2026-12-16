"""RANK: la pagina que el juego muestra dentro de su ventana de ranking (el real es wolfrank.softnyx.com).

El juego abre ahi un Internet Explorer incrustado. Nuestro d3d9.dll (cliente/d3d9) cambia esa direccion por la de
este servicio, que solo escucha en esta PC y saca los puestos de la base local. La pagina del real no conoce
nuestras cuentas, y lo que manda el juego (?id=1967&pride=N) tampoco sirve para saber quien mira: ese id es el mismo
para todos, tambien en las grabaciones. Por eso jugar.py agrega la cuenta a la direccion.

  GET /?cuenta=CuentaA01            jugadores por experiencia (14/1d)
  GET /?cuenta=CuentaA01&t=prides   prides por la experiencia sumada de sus miembros (SUPUESTO: orden nuestro)
"""
import asyncio, html, sqlite3
from urllib.parse import urlsplit, parse_qs, urlencode

PUERTO = 19780
MAX = 100

_CSS = """*{box-sizing:border-box}body{margin:0;background:#10151d;color:#d7dee8;font:12px Tahoma,Arial,sans-serif}
.b{background:#1b2431;border-bottom:2px solid #c9922e;padding:6px 8px}
.b a{display:inline-block;padding:4px 12px;margin-right:4px;color:#aebaca;text-decoration:none;background:#263345}
.b a.s{background:#c9922e;color:#10151d;font-weight:bold}
table{width:100%;border-collapse:collapse}th{background:#18202b;color:#8d9bb0;font-weight:normal;text-align:right;padding:5px 6px}
td{padding:5px 6px;border-bottom:1px solid #1d2734;text-align:right;white-space:nowrap}
.i{text-align:left}td.n{max-width:120px;overflow:hidden;text-overflow:ellipsis}
tr.yo td{background:#3a2f17;color:#ffd98a}.v{padding:24px;text-align:center;color:#8d9bb0}"""


def _num(n):
    return f'{int(n or 0):,}'.replace(',', '.')


def _tablas(con):
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def jugadores(con):
    """[(cuenta, nick, nivel, pride, exp, victorias, derrotas, kills, muertes)] de las cuentas que ya jugaron."""
    columnas = {r[1] for r in con.execute('PRAGMA table_info(cuentas)')}
    nick = "COALESCE(NULLIF(c.apodo,''), c.nombre)" if 'apodo' in columnas else 'c.nombre'
    pride = ('(SELECT p.nombre FROM pride_miembros m JOIN prides p ON p.id=m.pride_id WHERE m.cuenta=c.nombre COLLATE NOCASE)'
             if 'pride_miembros' in _tablas(con) else 'NULL')
    return [tuple(r) for r in con.execute(
        f'SELECT c.nombre, {nick}, c.nivel, {pride}, c.puntos, c.victorias, c.derrotas, c.kills, c.muertes FROM cuentas c '
        'WHERE c.puntos > 0 OR c.kills > 0 OR c.victorias > 0 OR c.derrotas > 0 '
        f'ORDER BY c.puntos DESC, c.kills DESC, c.nombre LIMIT {MAX}')]


def prides(con):
    """[(id, nombre, miembros, exp sumada)]"""
    if 'pride_miembros' not in _tablas(con):
        return []
    return [tuple(r) for r in con.execute(
        'SELECT p.id, p.nombre, COUNT(m.cuenta), COALESCE(SUM(c.puntos), 0) AS e FROM prides p '
        'LEFT JOIN pride_miembros m ON m.pride_id=p.id LEFT JOIN cuentas c ON c.nombre=m.cuenta COLLATE NOCASE '
        f'GROUP BY p.id ORDER BY e DESC, p.nombre LIMIT {MAX}')]


def pagina(con, cuenta='', que='jugadores'):
    e = html.escape
    yo = (cuenta or '').lower()
    if que == 'prides':
        mio = None
        if 'pride_miembros' in _tablas(con):
            r = con.execute('SELECT pride_id FROM pride_miembros WHERE cuenta=? COLLATE NOCASE', (cuenta,)).fetchone()
            mio = r[0] if r else None
        cab = '<th class=i>#</th><th class=i>Pride</th><th>Miembros</th><th>Experiencia</th>'
        filas = [(pid == mio, f'<td class=i>{i}</td><td class="i n">{e(nom)}</td><td>{n}</td><td>{_num(x)}</td>')
                 for i, (pid, nom, n, x) in enumerate(prides(con), 1)]
    else:
        cab = ('<th class=i>#</th><th class=i>Jugador</th><th>Nivel</th><th class=i>Pride</th><th>Experiencia</th>'
               '<th>G / P</th><th>Bajas / Muertes</th>')
        filas = [(cu.lower() == yo, f'<td class=i>{i}</td><td class="i n">{e(nick)}</td><td>{nivel or 0}</td>'
                  f'<td class="i n">{e(pr or "-")}</td><td>{_num(x)}</td><td>{v} / {d}</td><td>{k} / {m}</td>')
                 for i, (cu, nick, nivel, pr, x, v, d, k, m) in enumerate(jugadores(con), 1)]
    menu = ''.join(f'<a href="/?{e(urlencode({"cuenta": cuenta, "t": t}))}"{" class=s" if t == que else ""}>{txt}</a>'
                   for t, txt in (('jugadores', 'Jugadores'), ('prides', 'Prides')))
    cuerpo = ''.join(f'<tr{" class=yo" if mia else ""}>{f}</tr>' for mia, f in filas)
    cuerpo = (f'<table><tr>{cab}</tr>{cuerpo}</table>' if filas else '<div class=v>Todavía no hay nadie en esta lista.</div>')
    return ('<!DOCTYPE html><html><head><meta http-equiv="X-UA-Compatible" content="IE=edge"><meta charset="utf-8">'
            f'<title>Ranking</title><style>{_CSS}</style></head><body><div class=b>{menu}</div>{cuerpo}</body></html>')


async def start_service(puerto=PUERTO, host='127.0.0.1', db_path=None):
    import buddy_service
    con = buddy_service.abrir_base(db_path)

    async def atender(r, w):
        try:
            pedido = (await asyncio.wait_for(r.readuntil(b'\r\n\r\n'), 10)).split(b'\r\n', 1)[0].decode('latin1').split(' ')
            u = urlsplit(pedido[1]) if len(pedido) == 3 else None
            if not u or pedido[0] != 'GET' or u.path != '/':
                estado, datos = '404 Not Found', b''
            else:
                q = parse_qs(u.query)
                try:
                    texto, estado = pagina(con, q.get('cuenta', [''])[0], q.get('t', ['jugadores'])[0]), '200 OK'
                except sqlite3.Error:
                    texto, estado = 'No se pudo leer el ranking.', '500 Internal Server Error'
                datos = texto.encode('utf-8')
            w.write(f'HTTP/1.1 {estado}\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: {len(datos)}\r\n'
                    'Cache-Control: no-store\r\nConnection: close\r\n\r\n'.encode() + datos)
            await w.drain()
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError, OSError):
            pass
        finally:
            w.close()
    return await asyncio.start_server(atender, host, puerto)
