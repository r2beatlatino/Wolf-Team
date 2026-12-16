"""Integracion: los modulos (inventario, regalos, pride) responden A TRAVES del servidor real,
sin errores, y el estado se guarda (regalo aceptado -> inventario; compra -> saldo baja)."""
import asyncio, sys, importlib.util, os, tempfile, json
DBT = os.path.join(tempfile.mkdtemp(), 'cuentas_int.db'); os.environ['WV_CUENTAS_DB'] = DBT
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
SCR = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(SCR, 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
res=[]
def check(n,ok,det=''): res.append(ok); print(('OK   ' if ok else 'FALLA'), n, det)
check('modulos cargados', sorted(m.__name__ for m in ll.MODULOS) == ['eventos','faccion','inventario','pride','regalos','retos','ruleta','usar_items'], str([m.__name__ for m in ll.MODULOS]))
inv = next(m for m in ll.MODULOS if m.__name__ == 'inventario')
async def main():
    g,ns,rmap,ros=ll.principal_responder_data(A1)
    srv=await ll.principal_server(39799,g,ns,rmap,ros,SCR,'test_int',host='127.0.0.1')
    A=Cli(*await asyncio.open_connection('127.0.0.1',39799)); await A.send(loginA); await A.rd(0.8)
    nA = ll._parse_login_user(enc(loginA, 0), t3)
    await A.send(msg(0x14,0x30,b'')); ra = await A.rd(0.6)
    check('inventario al entrar (14/31 generado)', bool(get(ra,0x14,0x31)), ops(ra))
    await A.send(msg(0x1a,0x0e,b'')); ra = await A.rd(0.4)
    f = get(ra,0x1a,0x0f); n0 = f[0][3] if f else -1
    check('regalos pendientes (lote de bienvenida)', n0 > 0, f'{n0}')
    await A.send(msg(0x1a,0x02,bytes([0,12,0]).ljust(16,b'\x00'))); ra = await A.rd(0.4)
    l = get(ra,0x1a,0x03)
    check('lista de regalos 1a/03', bool(l), ops(ra))
    import sqlite3
    con = sqlite3.connect(DBT); con.row_factory = sqlite3.Row
    ids = [r[0] for r in con.execute("select gift_id from regalos where nombre=? and estado='pendiente' order by gift_id", (nA,))]
    antes = con.execute('select count(*) from inv_items where nombre=?', (nA,)).fetchone()[0]
    await A.send(msg(0x1a,0x20,(bytes([1]) + ids[0].to_bytes(4,'little')).ljust(16,b'\x00'))); ra = await A.rd(0.6)
    despues = con.execute('select count(*) from inv_items where nombre=?', (nA,)).fetchone()[0]
    est = con.execute('select estado from regalos where gift_id=?', (ids[0],)).fetchone()[0]
    check('aceptar regalo: sale de la lista y entra al inventario', est != 'pendiente' and despues >= antes and bool(get(ra,0x14,0x31)), f'{est} {antes}->{despues} {ops(ra)}')
    avisos = [b for b in get(ra,0x13,0x0f) if '**'.encode('utf-16-le') in b]
    check('aviso "Se enviaron N regalo(s)"', bool(avisos))
    await A.send(msg(0x1a,0x0e,b'')); ra = await A.rd(0.4)
    check('contador de regalos baja', get(ra,0x1a,0x0f)[0][3] == n0 - 1)
    m0 = inv.monedas(con, nA)
    with open(os.path.join(WV, 'datos_estaticos', 'catalogo_14_3f.json'), encoding='utf-8') as fh:
        cat = json.load(fh)
    print('   (catalogo:', type(cat).__name__, ')')
    c = sqlite3.connect(DBT); c.row_factory = sqlite3.Row
    print('   monedas antes:', {k: m0[k] for k in ('gp','millaje','saldo')})
    # pride: crear (cobra 30.000 de GP)
    nombre = 'LOBOS'.encode('utf-16-le'); intro = 'hola'.encode('utf-16-le')
    await A.send(msg(0x17,0x00,(bytes([len(nombre)]) + nombre + bytes([len(intro)]) + intro).ljust(32,b'\x00'))); ra = await A.rd(0.5)
    m1 = inv.monedas(con, nA)
    check('crear pride responde 17/01 y cobra 30.000 GP', bool(get(ra,0x17,0x01)) and m0['gp'] - m1['gp'] == 30000, f"{ops(ra)} gp {m0['gp']}->{m1['gp']}")
    ev = [json.loads(x) for x in open(os.path.join(SCR, 'test_int-events.jsonl'), encoding='utf-8')]
    errs = [e for e in ev if 'ERROR' in e.get('ev','')]
    check('sin errores de modulos en el servidor', not errs, str(errs[-3:]))
    print('RESULTADO:', f'OK - integracion ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    A.w.close(); srv.close(); await srv.wait_closed()
asyncio.run(main())



