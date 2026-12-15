"""Lista de salas EN VIVO: 16/2f (creada), 16/2d (opciones), 16/29 (jugadores), 16/2b (estado),
16/31 (borrada) a los que estan en el lobby. Formato contra GUION (21:04:16)."""
import asyncio, sys, importlib.util, os, tempfile
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'lv.db')
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
SCR = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(SCR, 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
res = []
def check(n, ok, det=''): res.append(ok); print(('OK   ' if ok else 'FALLA'), n, '' if ok else det)
# formato: el 16/2f real de GUION 21:04:16 (sala 2, "¡Ven y unete!") a partir del 16/0c real
cli0c = bytes.fromhex('1aa100560065006e0020007900200075006e00650074006500210000690200000005059f2964000200c00010540000000000000042006400ecba3f01e001456c')
real2f = '0002001aa100560065006e0020007900200075006e0065007400650021000000690200000005580264000200c0001001000000420000000000000000'
rc = ll.parse_room_cfg(cli0c); campo = ll._room_field_from_config(rc, 1); nm = '¡Ven y unete!'.encode('utf-16-le')
gen = bytes([0]) + (2).to_bytes(2, 'little') + bytes([len(nm)]) + nm + bytes(campo[:23]) + b'\x00\x00'
gen += bytes(-len(gen) % 16)
check('16/2f generado = real (GUION 21:04:16)', gen.hex().startswith(real2f) and len(gen) == 64, gen.hex())
PORT = 39803
async def main():
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(PORT, g, ns, rmap, ros, SCR, 'test_lv', host='127.0.0.1')
    async def entrar(login):
        C = Cli(*await asyncio.open_connection('127.0.0.1', PORT)); await C.send(login); await C.rd(0.8); return C
    A = await entrar(loginA); B = await entrar(loginB); C = await entrar(loginA)     # C mira la lista
    await A.send(createA); await A.rd(0.4); rc_ = await C.rd(0.4); rb = await B.rd(0.3)
    f = get(rc_, 0x16, 0x2f)
    check('crear sala: los del lobby reciben 16/2f con la sala', bool(f) and f[0][1:3] == b'\x01\x00', ops(rc_))
    check('el que la creo (en la sala) no lo recibe', not get(await A.rd(0.2), 0x16, 0x2f))
    await B.send(poll); await B.rd(0.3)
    await B.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); await B.rd(0.4); await A.rd(0.3); rc_ = await C.rd(0.4)
    j = get(rc_, 0x16, 0x29)
    check('B entra: 16/29 = sala 1, 2 jugadores', j[:1] == [bytes([0, 1, 0, 2]).ljust(16, b'\x00')], [x.hex() for x in j])
    opc = bytes.fromhex('0a4d0069006300680069000632003100330002110000000505b4008c000204c0021024001100000000008c0000000000')
    await A.send(msg(0x16, 0x14, opc)); await A.rd(0.4); await B.rd(0.3); rc_ = await C.rd(0.4)
    check('cambio de opciones: 16/2d', bool(get(rc_, 0x16, 0x2d)), ops(rc_))
    d2 = get(rc_, 0x16, 0x2d)
    if d2:
        b = d2[0]; L = b[3]; cola = b[4 + L:]
        # real (KICK 16:04:17 / GUION 20:44:18): tras el titulo UN 00 + resto[0:6] + tiempo + 7 bytes, luego relleno
        check('16/2d con el formato real (un solo 00 tras el titulo, 16 bytes de config)',
              cola[0] == 0 and cola[1:7] == opc[1 + opc[0] + 1 + opc[1 + opc[0]]:][0:6] and not any(cola[16:]), cola.hex())
    await B.send(msg(0x16, 0x3c, bytes([1]) + bytes(15))); await B.rd(0.3); await A.rd(0.3)
    await A.send(msg(0x16, 0x18, b'')); await A.rd(0.3); await B.rd(0.3); rc_ = await C.rd(0.4)
    check('empieza la partida: 16/2b jugando', get(rc_, 0x16, 0x2b)[:1] == [bytes([0, 1, 0, 1]).ljust(16, b'\x00')], ops(rc_))
    await B.send(msg(0x16, 0x0a, bytes(16))); await B.rd(0.4); await A.rd(0.4); rc_ = await C.rd(0.4)
    check('B sale: 16/29 = 1 jugador', bytes([0, 1, 0, 1]).ljust(16, b'\x00') in get(rc_, 0x16, 0x29), ops(rc_))
    await A.send(msg(0x16, 0x0a, bytes(16))); await A.rd(0.4); rc_ = await C.rd(0.4)
    check('A sale y la sala se borra: 16/31', get(rc_, 0x16, 0x31)[:1] == [bytes([0, 1, 0]).ljust(16, b'\x00')], ops(rc_))
    print('RESULTADO:', f'OK - lista en vivo ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    for x in (A, B, C): x.w.close()
    srv.close(); await srv.wait_closed()
asyncio.run(main())
