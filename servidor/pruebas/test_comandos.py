"""Comandos de chat que reemplazan botones del d3d9.dll del Veterano (en local no se usa): !reclamar, !desechar y
!submaster. Por el servidor entero: login, chat 13/0e y lo que queda en la base."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os, sqlite3
WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
exec(open(os.path.join(WV, 'pruebas', 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
NA, NB = (ll._parse_login_user(enc(l, 0), t3) for l in (loginA, loginB))
con = sqlite3.connect(os.environ['WV_CUENTAS_DB'], timeout=10)
def q(sql, *a):
    r = con.execute(sql, a).fetchall(); con.commit(); return r
pend = lambda n: [r[0] for r in q("SELECT gift_id FROM regalos WHERE nombre=? AND estado='pendiente' ORDER BY gift_id DESC", n)]
est = lambda g: q('SELECT estado FROM regalos WHERE gift_id=?', g)[0][0]
nitems = lambda n: q('SELECT COUNT(*) FROM inv_items WHERE nombre=?', n)[0][0]
def chat(t):
    b = t.encode('utf-16-le'); b = bytes(6) + bytes([len(b)]) + b
    return msg(0x13, 0x0e, b.ljust((len(b) + 15) // 16 * 16, b'\x00'))
dice = lambda rs, t: any(t.encode('utf-16-le') in b for b in get(rs, 0x13, 0x0f))

async def main():
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(39797, g, ns, rmap, ros, os.path.join(WV, 'pruebas'), 'test_comandos', host='127.0.0.1')
    async def cli(login):
        c = Cli(*await asyncio.open_connection('127.0.0.1', 39797)); await c.send(login); await c.rd(); return c
    A = await cli(loginA); B = await cli(loginB); await A.rd()
    async def di(c, t): await c.send(chat(t)); return await c.rd()
    p = pend(NA); n0 = nitems(NA); pb = pend(NB)
    check('la cuenta nueva trae regalos de bienvenida', len(p) >= 5, p)
    r = await di(A, '!desechar')
    check('!desechar sin numero: explica y no tira nada', pend(NA) == p and dice(r, '!desechar 2'))
    r = await di(A, f'!reclamar 1 {len(p) + 1}')
    check('numero fuera de la caja: avisa y no toca nada', pend(NA) == p and dice(r, 'Numero no valido'))
    r = await di(A, '!desechar 2')
    check('!desechar 2: tira solo el segundo de la caja', est(p[1]) == 'desechado' and pend(NA) == [x for x in p if x != p[1]])
    q2 = pend(NA); r = await di(A, '!reclamar 1 3 1')
    check('!reclamar 1 3: solo esos dos, sin repetir', [x for x in q2 if x not in pend(NA)] == [q2[0], q2[2]]
          and dice(r, 'Se enviaron 2 regalo(s)'), pend(NA))
    check('  y empuja el inventario (14/31)', bool(get(r, 0x14, 0x31)), ops(r))
    r = await di(A, '!RECLAMAR')
    check('!reclamar: todos', pend(NA) == [] and nitems(NA) > n0, (n0, nitems(NA)))
    check('sin regalos: avisa', dice(await di(A, '!reclamar'), 'No tienes regalos'))
    check('la otra cuenta no pierde nada', pend(NB) == pb)
    rb = await B.rd(); check('los comandos no salen al chat de los demas', not get(rb, 0x13, 0x0f), ops(rb))
    await di(A, 'hola'); check('el chat normal sigue llegando', dice(await B.rd(), 'hola'))
    q("INSERT INTO prides (id, nombre, lider, creado) VALUES (900, 'PRUEBA', ?, 0)", NA)
    for n, rango in ((NA, 8), (NB, 1)): q('INSERT INTO pride_miembros VALUES (900, ?, ?, 0)', n, rango)
    rango = lambda: q('SELECT rango FROM pride_miembros WHERE cuenta=?', NB)[0][0]
    antes = rango(); await di(B, f'!submaster {NB}')
    check('!submaster de quien no es MASTER: no cambia nada', rango() == antes)
    r = await di(A, f'!submaster {NB}')
    check('!submaster: lo nombra y refresca la lista (17/1f)', rango() != antes and bool(get(r, 0x17, 0x1f)), ops(r))
    await di(A, f'!quitarsub {NB}'); check('!quitarsub: lo quita', rango() != 4, rango())
    print('RESULTADO:', f'OK - comandos ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    for c in (A, B): c.w.close()
    srv.close(); await srv.wait_closed(); con.close()
asyncio.run(main())
