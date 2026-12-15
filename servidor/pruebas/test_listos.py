"""Al INICIAR entran solo el master y los que dieron Listo (15/12): con 3 en la sala y uno sin Listo, el
"empieza" (16/19 con ceros) llega al master y al Listo, no al otro, que se queda en la sala."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os, re
WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
# tercera cuenta: el login de B con otra letra al final del nombre (mismo largo)
_b = loginB[4]; _m = re.search(rb'[0-9A-Fa-f]{32}', _b); _p = _m.end(); _L = _b[_p]
_n = bytearray(_b[_p + 1:_p + 1 + _L]); _n[-1] = ord('X') if _n[-1] != ord('X') else ord('Y')
loginC = loginB[:4] + (_b[:_p + 1] + bytes(_n) + _b[_p + 1 + _L:],)
UDP_C = bytes.fromhex('26ac82f07021c0a80103702100000000')
inicio = lambda rs: bytes(16) in get(rs, 0x16, 0x19)
async def main():
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(39797, g, ns, rmap, ros, os.path.dirname(os.path.abspath(__file__)), 'test_listos', host='127.0.0.1')
    async def cli(login, udp):
        c = Cli(*await asyncio.open_connection('127.0.0.1', 39797)); await c.send(login); await c.rd()
        await c.send(msg(0x12, 0x00, udp)); await c.rd(); return c
    A = await cli(loginA, UDP_A); await A.send(createA); await A.rd()
    B = await cli(loginB, UDP_B); await B.send(poll); await B.rd()
    await B.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); await B.rd(); await A.rd()
    C = await cli(loginC, UDP_C); await C.send(poll); await C.rd()
    await C.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); await C.rd(); await A.rd(); await B.rd()
    # C queda en el otro equipo que B? no importa: A y B deben formar dos equipos para empezar
    await A.send(msg(0x16, 0x18, b'')); ra = await A.rd(); rb = await B.rd(); rc = await C.rd()
    check('sin ningun Listo no empieza (16/19 a3)', not inicio(ra) and not inicio(rc), ops(ra))
    await B.send(msg(0x16, 0x3c, bytes([1]) + bytes(15))); await B.rd(); await A.rd(); await C.rd()
    await A.send(msg(0x16, 0x18, b'')); ra = await A.rd(); rb = await B.rd(); rc = await C.rd()
    check('con B Listo: el master empieza', inicio(ra), ops(ra))
    check('con B Listo: B empieza', inicio(rb), ops(rb))
    check('C sin Listo NO empieza (se queda en la sala)', not inicio(rc), ops(rc))
    check('C ve a los que juegan (16/17)', len(get(rc, 0x16, 0x17)) == 2, ops(rc))
    print('RESULTADO:', f'OK - solo entran master y Listo ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    for c in (A, B, C): c.w.close()
    srv.close(); await srv.wait_closed()
asyncio.run(main())
