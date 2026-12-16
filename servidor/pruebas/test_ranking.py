"""La pagina de RANK: orden, cuenta propia marcada, prides, nombres con simbolos y pedidos raros."""
import asyncio, os, sys, tempfile
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'rk.db')
WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, WV)
import cuentas_db, pride, ranking_web
res = []
def check(n, ok, det=''): res.append(bool(ok)); print('OK   ' if ok else 'FALLA', n, '' if ok else det)

async def pedir(puerto, linea):
    r, w = await asyncio.open_connection('127.0.0.1', puerto)
    w.write(linea.encode() + b'\r\nHost: x\r\n\r\n'); await w.drain()
    d = (await asyncio.wait_for(r.read(), 5)).decode(); w.close(); return d

async def main():
    cu = cuentas_db.Cuentas(); con = cu.db; pride.crear_tablas(con)
    srv = await ranking_web.start_service(0); p = srv.sockets[0].getsockname()[1]
    check('sin jugadores: lo dice', 'Todavía no hay nadie' in await pedir(p, 'GET /?cuenta=CuentaA01 HTTP/1.1'))
    for n, x, v in (('CuentaA01', 500, 2), ('CuentaB02', 9000, 1), ('CuentaC03', 0, 0)):
        cu.cuenta(n); con.execute('UPDATE cuentas SET puntos=?, victorias=? WHERE nombre=?', (x, v, n))
    con.execute("INSERT INTO prides (id, nombre, lider, creado) VALUES (1,'A<b>&','CuentaB02',0)")
    con.execute("INSERT INTO pride_miembros VALUES (1,'CuentaB02',8,0)"); con.commit()
    d = await pedir(p, 'GET /?cuenta=cuentaa01 HTTP/1.1')
    check('200 y primero el de mas experiencia', d.startswith('HTTP/1.1 200') and 0 < d.find('CuentaB02<') < d.find('CuentaA01<'))
    check('mi fila marcada', 'class=yo><td class=i>2</td>' in d, d[-900:])
    check('quien nunca jugo no sale', 'CuentaC03' not in d)
    check('los simbolos no rompen la pagina', 'A&lt;b&gt;&amp;' in d and 'A<b>' not in d)
    d = await pedir(p, 'GET /?cuenta=CuentaB02&t=prides HTTP/1.1')
    check('prides: el mio marcado, miembros y suma', 'class=yo><td class=i>1</td>' in d and '<td>1</td><td>9.000</td>' in d, d[-500:])
    d = await pedir(p, 'GET /?cuenta=%3Cscript%3E HTTP/1.1')
    check('la cuenta de la direccion no se mete en la pagina', '<script' not in d)
    check('otra ruta: 404', (await pedir(p, 'GET /../x HTTP/1.1')).startswith('HTTP/1.1 404'))
    srv.close()
    print('RESULTADO:', 'OK - ranking' if all(res) else 'revisar', f'({sum(res)}/{len(res)})')
asyncio.run(main())
