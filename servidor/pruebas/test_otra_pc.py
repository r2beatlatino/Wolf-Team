"""JUGAR DESDE OTRA PC DE LA CASA: el servidor le da al otro juego la IP por la que entro (y a los de esta PC nada), y
jugar.py la escribe en su server.txt, la devuelve a su sitio y arma la carpeta para la otra PC.
    python pruebas/test_otra_pc.py
"""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os, tempfile, json
WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, WV); sys.path.insert(0, os.path.join(WV, 'broker')); sys.path.insert(0, os.path.dirname(WV))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
exec(open(os.path.join(WV, 'pruebas', 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
import jugar
IP = bytes([192, 168, 7, 10])


class Conexion:
    def __init__(s, lejos, aqui): s.d = {'peername': (lejos, 5000), 'sockname': (aqui, 39701)}
    def get_extra_info(s, k): return s.d[k]


check('otra PC: la IP por la que entro', ll.ip_para(Conexion('192.168.7.20', '192.168.7.10')) == IP)
check('esta PC (127.0.0.1 o su propia IP): nada', ll.ip_para(Conexion('127.0.0.1', '127.0.0.1')) is None
      and ll.ip_para(Conexion('192.168.7.10', '192.168.7.10')) is None)
ll.IP_LAN = IP
check('con IP_LAN, esta PC recibe la misma direccion que la otra (sin eso, C114)',
      ll.ip_para(Conexion('127.0.0.1', '127.0.0.1')) == ll.ip_para(Conexion('192.168.7.20', '192.168.7.10')) == IP)
ll.IP_LAN = None
check('solo se toca en los mensajes que llevan la IP del servidor', ll.con_ip(0x16, 0x05, ll.IP_VETERANO, IP) == ll.IP_VETERANO)


def mensajes(b):
    o = 0
    while o < len(b):
        m = t3.decrypt_message(b[o:]); yield m; o += m['total']


reales = b''.join(ll.recorded_server_bytes(A1, 39701))
nuevos = ll.cable_con_ip(reales, IP)
a, b = list(mensajes(reales)), list(mensajes(nuevos))
check('entrada: mismos mensajes y secuencia, con la IP cambiada en 4 sitios', [m['header'] for m in a] == [m['header'] for m in b]
      and [m['body'].replace(ll.IP_VETERANO, IP) for m in a] == [m['body'] for m in b]
      and sum(m['body'].count(IP) for m in b) == 4 and ll.cable_con_ip(reales, None) == reales)


async def login(otra):
    ll.ip_para = lambda w: IP if otra else None
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(39804, g, ns, rmap, ros, os.path.join(WV, 'pruebas'), 'test_otra', host='127.0.0.1')
    c = Cli(*await asyncio.open_connection('127.0.0.1', 39804)); await c.send(loginA); r = await c.rd()
    c.w.close(); srv.close(); await srv.wait_closed()
    return [x for op in ll.CON_IP for x in get(r, *op)], get(r, 0x13, 0x01)

(de_aqui, _), (de_otra, udp) = asyncio.run(login(False)), asyncio.run(login(True))
check('13/01 (UDP 39703) se queda como esta: aqui nadie contesta', any(ll.IP_VETERANO in x for x in udp) and not any(IP in x for x in udp))
check('principal, desde esta PC: la de siempre', any(ll.IP_VETERANO in x for x in de_aqui) and not any(IP in x for x in de_aqui))
check('principal, desde otra PC: la de esta PC', any(IP in x for x in de_otra) and not any(ll.IP_VETERANO in x for x in de_otra))


async def puente():
    """Dos juegos en IP distintas (127.0.0.1 y 127.0.0.2) se hablan por el servidor; dos en la misma, directo."""
    import socket
    ll.ip_para = lambda w: bytes([127, 0, 0, 1])
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    srv = await ll.principal_server(39805, g, ns, rmap, ros, os.path.join(WV, 'pruebas'), 'test_otra', host='127.0.0.1')
    async def entra(login, ip):
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind((ip, 0)); u.setblocking(False)
        dir_ = socket.inet_aton(ip) + u.getsockname()[1].to_bytes(2, 'big')
        c = Cli(*await asyncio.open_connection('127.0.0.1', 39805)); await c.send(login); await c.rd()
        await c.send(msg(0x12, 0x00, bytes(6) + dir_ + bytes(4))); await c.rd()
        return c, u, dir_
    A, ua, da = await entra(loginA, '127.0.0.1'); await A.send(createA); await A.rd()
    B, ub, db_ = await entra(loginB, '127.0.0.2'); await B.send(poll); await B.rd()
    await B.send(msg(0x16, 0x06, bytes([1]) + bytes(15))); rb = await B.rd(); ra = await A.rd()
    st, i7 = get(rb, 0x16, 0x05)[0], get(ra, 0x16, 0x07)[0]
    apoyo = lambda b: next((p for p in ll.PUENTE_PUERTOS if b.count((bytes([127, 0, 0, 1]) + p.to_bytes(2, 'big')) * 2)), None)
    pA, pB = apoyo(st), apoyo(i7)
    check('otra PC: cada uno recibe el puerto de apoyo del otro, y no su direccion', pA and pB and pA != pB
          and da not in st and db_ not in i7 and st.count(db_) == 2, (pA, pB))
    async def llega(u):
        try: return await asyncio.wait_for(asyncio.get_running_loop().sock_recvfrom(u, 2048), 1)
        except asyncio.TimeoutError: return None
    ub.sendto(b'hola A', ('127.0.0.1', pA)); r1 = await llega(ua)
    ua.sendto(b'hola B', ('127.0.0.1', pB)); r2 = await llega(ub)
    check('puente: llega en los dos sentidos, desde el puerto de apoyo de quien habla',
          r1 == (b'hola A', ('127.0.0.1', pB)) and r2 == (b'hola B', ('127.0.0.1', pA)), (r1, r2))
    x = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); x.bind(('127.0.0.3', 0)); x.sendto(b'intruso', ('127.0.0.1', pA))
    check('puente: lo de un desconocido no pasa', await llega(ua) is None)
    for c in (A, B): c.w.close()
    await asyncio.sleep(.3)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(('127.0.0.1', pA))
    check('puente: al salir se suelta el puerto', True); s.close()
    for u in (ua, ub, x): u.close()
    srv.close()

asyncio.run(puente())

# ---- jugar.py
juego = tempfile.mkdtemp(); p = os.path.join(juego, jugar.SERVER_TXT); os.makedirs(os.path.dirname(p))
original = b'[BrokerServer]\r\nIP = "149.34.50.94"\r\nPort = 39701\r\n\r\n[BuddyServer]\r\nIP = "149.34.50.94"\r\nPort = 39704\r\n'
leer = lambda: open(p, 'rb').read()
open(p, 'wb').write(original)
check('sin otra PC no toca el juego', jugar.preparar_servidor(juego, '') == '' and leer() == original and not os.path.exists(p + '.veterano'))
for ip in ('192.168.7.10', '192.168.7.11'):
    jugar.preparar_servidor(juego, ip)
check('server.txt con la IP de la otra PC', leer() == original.replace(b'149.34.50.94', b'192.168.7.11'))
check('una IP mal escrita no cambia nada', 'no es una IP' in jugar.preparar_servidor(juego, '192.168.7') and b'7.11' in leer())
check('al quitar la IP vuelve el original', jugar.preparar_servidor(juego, '') == '' and leer() == original)
d = os.path.join(tempfile.mkdtemp(), 'otra')
if os.path.isfile(jugar.DLL_NUESTRO):
    jugar.para_otra_pc(d, '192.168.7.10')
    dentro = {f for _r, _d, fs in os.walk(d) for f in fs}
    check('la carpeta para la otra PC tiene lo justo y ninguna base de datos ni cuenta',
          {'jugar.py', 'JUGAR.bat', 'LEEME.txt', 'd3d9.dll', 'python.exe'} <= dentro and not any(f.endswith(('.db', '.jsonl')) for f in dentro)
          and json.load(open(os.path.join(d, 'datos', 'jugar.json'))) == {'servidor': '192.168.7.10', 'ventana': False})
print('RESULTADO:', f'OK - otra PC ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
sys.exit(0 if all(res) else 1)
