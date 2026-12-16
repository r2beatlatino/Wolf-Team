"""La pagina de RANK: orden, cuenta propia marcada, prides, nombres con simbolos y pedidos raros."""
import asyncio, os, struct, sys, tempfile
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
    # medallas 1, 2 y 3 de prides (13/35): el mismo orden de la ventana RANK, igual para todas las cuentas
    for i, (n, x) in enumerate((('CuentaD04', 100), ('CuentaE05', 700), ('CuentaF06', 50), ('CuentaG07', 0)), 2):
        cu.cuenta(n); con.execute('UPDATE cuentas SET puntos=? WHERE nombre=?', (x, n))
        con.execute('INSERT INTO prides (id, nombre, lider, marca, creado) VALUES (?,?,?,?,0)', (i, f'P{i}', n, f'10{i}10{i}10{i}10{i}'))
        con.execute('INSERT INTO pride_miembros VALUES (?,?,8,0)', (i, n))
    con.execute("UPDATE prides SET marca='101101101101' WHERE id=1"); con.commit()
    num = lambda i: pride._num_marca(con, f'10{i}10{i}10{i}10{i}')
    check('podio: por experiencia', pride.podio(con) == [num(1), num(3), num(2)], pride.podio(con))
    base = cuentas_db.perfil_con_nombre(bytes(128), 'ApodoA01')
    sal = {pride.perfil_con_podio(con, pride.perfil_con_pride(con, n, base))[2 + base[1] + 87:][:12]
           for n in ('CuentaA01', 'CuentaB02', 'CuentaD04', 'CuentaF06')}
    check('podio: el mismo con pride, sin pride y fuera del podio', sal == {struct.pack('<3I', *pride.podio(con))}, sal)
    con.execute('DELETE FROM pride_miembros WHERE pride_id IN (1,2,3)'); con.commit()
    check('podio: sin experiencia no hay medalla', pride.podio(con) == [num(4), 0, 0], pride.podio(con))
    srv.close()
    print('RESULTADO:', 'OK - ranking' if all(res) else 'revisar', f'({sum(res)}/{len(res)})')
asyncio.run(main())
