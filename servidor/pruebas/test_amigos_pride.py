"""Pruebas de buddy_service.py (amigos) y pride.py con base temporal (WV_CUENTAS_DB)."""
import os, sys, tempfile, struct, asyncio, threading, sqlite3, time
TMP = tempfile.mkdtemp(prefix='wv_ap_')
os.environ['WV_CUENTAS_DB'] = os.path.join(TMP, 'cuentas.db')
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
sys.path.insert(0, WV); os.chdir(WV)
import cuentas_db, buddy_service, pride
from modulos_ctx import Ctx
from buddy_protocol import frame, fixed_key, derive_key, MAGIC
from Crypto.Cipher import AES

FALLOS = []
def check(nombre, cond, detalle=''):
    print(('OK  ' if cond else 'XX  ') + nombre + ('' if cond else '  ' + str(detalle)))
    if not cond: FALLOS.append(nombre)

# ======================= BUDDY =======================
def sobre_login(user, challenge):
    clear = user.encode().ljust(52, b'\0') + challenge + bytes(8)
    head = AES.new(fixed_key(), AES.MODE_ECB).encrypt(clear)
    cuerpo = struct.pack('<I', 27) + bytes(128)                     # 132 B, campo interno vacio
    bloques = b''.join(struct.pack('<I', MAGIC) + cuerpo[i:i + 12] for i in range(0, 132, 12))
    return frame(0x1010, head + AES.new(derive_key(user.encode(), b'', challenge), AES.MODE_ECB).encrypt(bloques))

class Cli:
    def __init__(s, nombre): s.nombre = nombre; s.ext = []     # ext: nivel y marca de los amigos (2021 + C065), aparte
    async def conectar(s, port):
        s.r, s.w = await asyncio.open_connection('127.0.0.1', port)
        s.w.write(frame(0x1000)); await s.w.drain()
        op, b = await s.leer(); assert op == 0x1001
        s.w.write(sobre_login(s.nombre, b[:4])); await s.w.drain()
    async def leer(s, t=2.0):
        h = await asyncio.wait_for(s.r.readexactly(4), t)
        n, op = struct.unpack('<HH', h)
        return op, await s.r.readexactly(n - 4)
    async def todos(s, t=0.3):
        out = []
        try:
            while True:
                m = await s.leer(t)
                if m[0] == 0x2021 and m[1][92:94] == b'\x65\xc0': s.ext.append((m[1][:52].rstrip(b'\0').decode(), m[1][96:]))
                else: out.append(m)
        except asyncio.TimeoutError:
            return out
    async def env(s, op, body=b''):
        s.w.write(frame(op, body)); await s.w.drain()

def hx(op, b): return struct.pack('<HH', len(b) + 4, op).hex() + b.hex()

async def test_buddy():
    srv = await buddy_service.start_service(0, log_path=os.path.join(TMP, 'buddy.jsonl'))
    port = srv.sockets[0].getsockname()[1]
    T, F = Cli('CuentaA01'), Cli('CuentaB02')
    await F.conectar(port); m = await F.todos()
    check('login F: 1012 vacia + 1011', [o for o, _ in m] == [0x1012, 0x1011] and m[0][1] == b'\0\0', m)
    await T.conectar(port); await T.todos()
    await F.env(0x0000)                                   # keepalive: no debe cerrar
    await F.env(0x3150); m = await F.todos()
    check('keepalive no cierra + 3150->3151', [o for o, _ in m] == [0x3151], m)
    await F.env(0x7777, b'xx'); await F.env(0x3150); m = await F.todos()
    check('opcode desconocido no cierra', [o for o, _ in m] == [0x3151], m)
    # --- solicitud C041 de F a T (tunel) ---
    sol = bytes(range(20))
    await F.env(0x2020, b'\x01' + struct.pack('<HH', 0xc041, len(sol)) + sol + struct.pack('<H', 1) + b'CuentaA01'.ljust(52, b'\0'))
    m = await T.todos()
    check('C041 entregado a T como 2021', len(m) == 1 and m[0][0] == 0x2021 and m[0][1][:9] == b'CuentaB02'
          and m[0][1][92:96] == struct.pack('<HH', 0xc041, 20), m)
    # --- T acepta: secuencia real PARTIDA 17:07:43 ---
    await T.env(0x3010, b'CuentaB02'.ljust(52, b'\0')); m = await T.todos()
    real3fff = '4700ff3f01004375656e74614230320000000000000000000000000000000000000000000000000000000000000000000000000000000000000001000000000000000000000000'
    check('3010 -> 3fff (bytes PARTIDA)', len(m) == 1 and hx(*m[0]) == real3fff, m)
    await T.env(0x3000, b'CuentaB02'.ljust(52, b'\0') + bytes(32) + b'\x02\x00'); m = await T.todos()
    real3001 = 'bc000130' + '00004375656e7461423032000000000000000000000000000000000000000000000000000000000000000000000000000000000000004300750065006e007400610042003000320000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001000200000000000000000000000000000000000000000000000000000000000200'
    check('3000 -> 3001 + 3fff (bytes PARTIDA)', [hx(*x) for x in m] == [real3001, real3fff], [hx(*x) for x in m])
    await T.env(0x2020, bytes.fromhex('0142c0030001020001004375656e7461423032') + bytes(43))
    m = await F.todos()
    real2021 = '6700' + '2120' + '4375656e7461413031000000000000000000000000000000000000000000000000000000000000000000000000000000000000004300750065006e00740061004100300031000000000000000000000000000000000000000000000042c00300010200'
    check('C042 entregado a F (bytes PARTIDA)', len(m) == 1 and hx(*m[0]) == real2021, m)
    await F.env(0x3000, b'CuentaA01'.ljust(52, b'\0') + bytes(32) + b'\x02\x00'); m = await F.todos()
    check('F agrega a T: 3001 + 3fff(1)', [o for o, _ in m] == [0x3001, 0x3fff] and m[1][1][54] == 1, m)
    # --- susurro real GUION 21:01:22 ---
    await T.env(0x2020, bytes.fromhex('0111c028004300750065006e00740061004100300031003a0068006f006c006100200061006d00690067006f0001004375656e7461423032') + bytes(43))
    m = await F.todos()
    realw = '4375656e7461413031000000000000000000000000000000000000000000000000000000000000000000000000000000000000004300750065006e00740061004100300031000000000000000000000000000000000000000000000011c028004300750065006e00740061004100300031003a0068006f006c006100200061006d00690067006f00'
    check('susurro C011 entregado (bytes GUION)', len(m) == 1 and m[0][0] == 0x2021 and m[0][1].hex() == realw, m)
    # --- reconexion de F: lista con T y estado conectado; T recibe 3fff(0) y luego 3fff(1) ---
    F.w.close(); await asyncio.sleep(0.2); m = await T.todos()
    check('T recibe 3fff(0) al salir F', any(o == 0x3fff and b[2:11] == b'CuentaB02' and b[54] == 0 for o, b in m), m)
    F2 = Cli('CuentaB02'); await F2.conectar(port); m = await F2.todos()
    real1012 = 'ba001210' + '01004375656e7461413031000000000000000000000000000000000000000000000000000000000000000000000000000000000000004300750065006e00740061004100300031000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000100020000000000000000000000000000000000000000000000000000000000'
    check('login F: 1012 con T (bytes GUION) + 1011 + 3fff(T,1)',
          len(m) == 3 and hx(*m[0]) == real1012 and m[1][0] == 0x1011 and m[2][0] == 0x3fff and m[2][1][54] == 1, [hx(*x) for x in m])
    m = await T.todos()
    check('T recibe 3fff(F,1) al entrar F (bytes GUION)', len(m) == 1 and hx(*m[0]) == real3fff, m)
    # --- 3104 / 3105 ---
    await T.env(0x3104, bytes.fromhex('3d8d000000000023032303ab018a0300')); m = await T.todos()
    check('3104 -> 3105 0000', [hx(*x) for x in m] == ['06000531' + '0000'], m)
    # --- mensaje a desconectado y entrega al conectarse ---
    await T.env(0x2020, b'\x01' + struct.pack('<HH', 0xc011, 4) + b'h\0i\0' + struct.pack('<H', 1) + b'Nadie'.ljust(52, b'\0'))
    N = Cli('Nadie'); await N.conectar(port); m = await N.todos()
    check('pendiente entregado al conectarse', [o for o, _ in m][-1] == 0x2021 and m[-1][1].endswith(b'h\0i\0'), m)
    # --- nombre visible y nivel 0 (caso real: se veia la cuenta y el nivel de fabrica) ---
    import buddy_service as bs
    c9 = sqlite3.connect(':memory:'); c9.row_factory = sqlite3.Row
    c9.execute('CREATE TABLE cuentas (nombre TEXT, apodo TEXT, nivel INTEGER)')
    c9.executemany('INSERT INTO cuentas VALUES (?,?,?)', [('CuentaA01', 'ApodoA01', 0), ('CuentaB02', None, 20)])
    check('MENSAJERIA usa el apodo si lo hay', [bs.nick_de(c9, n) for n in ('CuentaA01', 'CuentaB02')] == ['ApodoA01', 'CuentaB02'])
    check('el nivel 0 se manda como 0', [pride._nivel(c9, n) for n in ('CuentaA01', 'CuentaB02')] == [0, 20])
    # --- nivel y marca de los amigos en MENSAJERIA (2021 + C065, 16 B como los reales de 3104) ---
    con = cuentas_db.compartida(os.environ['WV_CUENTAS_DB'])
    cuentas_db.Cuentas().cuenta('CuentaA01'); pride.crear_tablas(con)
    check('al entrar recibe nivel y marca del amigo', F2.ext and F2.ext[-1][0] == 'CuentaA01' and len(F2.ext[-1][1]) == 16, F2.ext)
    con.execute("INSERT INTO prides (id, nombre, lider, marca, creado) VALUES (9,'FULL','CuentaA01','803803427906',0)")
    con.execute("INSERT INTO pride_miembros VALUES (9,'CuentaA01',8,0)"); con.commit()
    F2.ext.clear(); buddy_service.avisar_ext(con, ['CuentaA01']); await F2.todos()
    x = F2.ext[-1][1] if F2.ext else bytes(16); num = pride.de(con, 'CuentaA01')['marca_num']
    check('marca nueva: llega al amigo sin reconectar', num and x[1:5] == struct.pack('<I', num)
          and x[5:] == bytes.fromhex('000023032303ab018a0300'), x.hex())
    for t in ('prides', 'pride_miembros', 'pride_marcas'): con.execute(f'DELETE FROM {t}')
    con.execute("DELETE FROM sqlite_sequence"); con.commit()
    # --- eliminar ---
    await T.env(0x3002, b'CuentaB02'.ljust(52, b'\0')); m = await T.todos()
    check('3002 -> 3003 [0000][id]', len(m) == 1 and m[0][0] == 0x3003 and m[0][1] == b'\0\0' + b'CuentaB02'.ljust(52, b'\0'), m)
    con = sqlite3.connect(os.environ['WV_CUENTAS_DB'])
    check('amistad borrada en la base', con.execute('SELECT COUNT(*) FROM amigos').fetchone()[0] == 0)
    for c in (T, F2, N): c.w.close()
    srv.close(); await srv.wait_closed()

# ======================= PRIDE =======================
def test_pride():
    cu = cuentas_db.Cuentas()
    con = cu.db; lock = threading.Lock()
    for n in ('CuentaA01', 'CuentaB02'): cu.cuenta(n)
    con.execute('UPDATE cuentas SET experiencia=1000630 WHERE nombre=?', ('CuentaA01',)); con.commit()
    pride.crear_tablas(con)
    try:
        import inventario; inventario.crear_tablas(con)
    except ImportError:
        pass
    con.execute("INSERT INTO sqlite_sequence(name, seq) VALUES ('prides', 140)"); con.commit()   # id 0x8d como en GUION
    salida = {}; ctxs = {}
    def mk(nombre):
        salida[nombre] = []
        c = Ctx(nombre=nombre, pid=b'\0\0', con=con, lock=lock,
                push=lambda b2, b1, body, n=nombre: salida[n].append((b2, b1, body)),
                push_a=lambda dest, b2, b1, body: (salida[dest].append((b2, b1, body)) or True) if dest in salida else False,
                conectados=lambda: list(salida), aviso=lambda t: None, emit=None)
        ctxs[nombre] = c; return c
    A, B = mk('CuentaA01'), mk('CuentaB02')
    def run(ctx, b2, b1, body=b''):
        salida[ctx.nombre].clear()
        for o in salida.values(): o.clear()
        pride.OPS[(b2, b1)](ctx, body)
        return [(f'{x:02x}/{y:02x}', z.hex()) for x, y, z in salida[ctx.nombre]]
    def otros(n): return [(f'{x:02x}/{y:02x}', z.hex()) for x, y, z in salida[n]]
    check('17/30 sin pride -> 17/07 16x00', run(A, 0x17, 0x30, bytes(16)) == [('17/07', '00' * 16)])
    r = run(A, 0x17, 0x00, bytes.fromhex('08460055004c004c0000000000000000'))
    check('17/00 solo nombre -> 17/1d ceros (GUION)', r == [('17/1d', '00' * 16)], r)
    r = run(A, 0x17, 0x00, bytes.fromhex('08460055004c004c0010460055004c004c00450052004f005300000000000000'))
    check('crear: 17/01 identico a GUION (id 0x8d, dinero 970630)',
          r == [('17/01', '008d00000008460055004c004c00124300750065006e00740061004100300031000010460055004c004c00450052004f0053000186cf0e000000000000000000')], r)
    check('crear cobra 30.000 GP', cu.ver('CuentaA01')['experiencia'] == 970630)
    run(A, 0x17, 0x12, bytes.fromhex('0467006700080a000a000a000a000000'))
    check('17/12 -> 17/13 (GUION)', run(A, 0x17, 0x12, bytes.fromhex('0467006700080a000a000a000a000000')) == [('17/13', '00046700670000000000000000000000')])
    check('14/86 marca -> 14/87', run(A, 0x14, 0x86, bytes.fromhex('000000000c3830333830333432373930360000000cf0a61c0cf0a61c3cf7ff0e')) == [('14/87', '00' * 16)])
    # CADENA DE PRIDE: leida con los pasos del cliente (cshell+0x317920)
    b = bytes.fromhex(dict(run(A, 0x17, 0x48))['17/49']); o = 2; filas = []
    for _ in range(b[1]):
        n = b[o]; c_ = b[o + 1:o + 1 + n].decode(); o += 1 + n; n = b[o]; k = b[o + 1:o + 1 + n].decode('utf-16-le'); o += 1 + n + 4
        filas.append((c_, k))
    check('17/48 -> 17/49: el miembro conectado', b[0] == 0 and filas == [('CuentaA01', 'CuentaA01')] and not any(b[o:]), filas)
    check('17/46 -> 17/47: OFF con 1 conectado', run(A, 0x17, 0x46) == [('17/47', '00000001' + '00' * 12)], run(A, 0x17, 0x46))
    check('cadena sin pride: vacia', run(B, 0x17, 0x48) == [('17/49', '00' * 16)])
    check('grados de la cadena como los pinta el juego', [pride.grado_cadena(0, 5), pride.grado_cadena(0, 6), pride.grado_cadena(5, 6),
          pride.grado_cadena(34, 35), pride.grado_cadena(0, 36)] == [0, 4, 3, 1, 100])
    check('pride.de lider', pride.de(con, 'CuentaA01') == {'id': 0x8d, 'nombre': 'FULL', 'marca': '803803427906', 'marca_num': 2001, 'rango': 8, 'rol': 'master', 'lider': 'CuentaA01'}, pride.de(con, 'CuentaA01'))
    r = run(A, 0x17, 0x14, bytes.fromhex('8d00000074ba3f01a2720569f0da5769'))
    check('17/14 -> 17/15 + 17/19 (GUION)', r == [('17/15', '00' * 16), ('17/19', '008d0000000000000000000000000000')], r)
    r = run(B, 0x17, 0x04, bytes.fromhex('08660075006c006c00000c0000000000'))
    check('buscar "full" -> 17/05 (GUION)', r == [('17/05', '0000000000018d00000008460055004c004c00124300750065006e007400610041003000310004670067000000000000')], r)
    r = run(B, 0x17, 0x06, bytes.fromhex('8d000000000000000094300020000000'))
    real0707 = '008d00000008460055004c004c00124300750065006e0074006100410030003100010c383033383033343237393036000004670067' + '00' * 75
    check('ver pride -> 17/07 (GUION 20:57:41)', r == [('17/07', real0707)], r)
    r = run(B, 0x17, 0x0a, bytes.fromhex('8d000000010000000c40a00f01000000'))
    check('solicitar -> 17/0b (GUION)', r == [('17/0b', '008d00000008460055004c004c000000')], r)
    a = otros('CuentaA01')
    check('lider recibe 17/39 (formato GUION)', len(a) == 1 and a[0][0] == '17/39' and len(bytes.fromhex(a[0][1])) == 80
          and a[0][1].startswith('0001094375656e7461423032124300750065006e00740061004200300032003d'), a)
    r = run(A, 0x17, 0x10)
    check('17/10 -> 17/11 con 1 solicitud + cola WVS', len(r) == 1 and r[0][0] == '17/11' and len(bytes.fromhex(r[0][1])) == 96
          and r[0][1][4:22] == '094375656e74614230' and '5756530108094375656e7461413031' in r[0][1], r)
    r = run(A, 0x17, 0x0e, bytes.fromhex('094375656e7461423032124300750065006e0074006100420030003200013d0100000014d4f10c14f4a30c147c7bff0e'))
    real0f = '00094375656e7461423032124300750065006e007400610042003000320001008d0000003d08460055004c004c000000'
    check('aceptar -> 17/0f al lider (GUION)', r == [('17/0f', real0f)], r)
    check('aceptar -> 17/0f al aceptado (GUION)', otros('CuentaB02') == [('17/0f', real0f)], otros('CuentaB02'))
    r = run(A, 0x17, 0x1e)
    b = bytes.fromhex(r[0][1]) if r else b''
    check('17/1e -> 17/1f 2 miembros (estructura GUION, 144 B)', r and r[0][0] == '17/1f' and len(b) == 144 and b[:2] == b'\0\x02'
          and b[2:12] == b'\x09CuentaA01' and b[48] == 8 and b'\x09CuentaB02' in b, r)
    r = run(B, 0x17, 0x34, bytes.fromhex('8d0000003d0008000000000000000000'))
    real35 = '008d0000003d8d00000008460055004c004c00124300750065006e0074006100410030003100020c38303338303334323739303600000467006700' + '00' * 75 + '02094375656e7461413031124300750065006e0074006100410030003100094375656e7461423032124300750065006e0074006100420030003200'
    real35 += '00' * (208 - len(real35) // 2)
    check('17/34 -> 17/35 (GUION)', r == [('17/35', real35)], r)
    check('17/40 -> 17/41 (GUION)', run(A, 0x17, 0x40) == [('17/41', '0002094375656e7461413031094375656e746142303200000000000000000000')])
    r = run(A, 0x13, 0x1c, bytes.fromhex('124300750065006e007400610042003000320000000000000000000000000000'))
    check('13/1c -> 13/1d (GUION)', r == [('13/1d', '00124300750065006e0074006100420030003200094375656e74614230320000')], r)
    avisos = []; A.aviso = avisos.append
    busca = lambda: run(A, 0x13, 0x1c, bytes.fromhex('124300750065006e007400610042003000320000000000000000000000000000'))
    con.execute('DELETE FROM amigos WHERE cuenta=? AND amigo=?', ('CuentaA01', 'CuentaB02')); busca()
    check('agregar a quien no es amigo: sin aviso', avisos == [], avisos)
    con.execute('INSERT INTO amigos (cuenta, amigo, creado) VALUES (?,?,?)', ('CuentaA01', 'CuentaB02', 0)); r = busca()
    check('agregar a quien ya es amigo: aviso (y 13/1d igual)', len(avisos) == 1 and 'ya está en tu lista' in avisos[0] and r[0][0] == '13/1d', avisos)
    con.execute('DELETE FROM amigos WHERE cuenta=? AND amigo=?', ('CuentaA01', 'CuentaB02')); A.aviso = lambda t: None
    check('pride.de miembro', pride.de(con, 'CuentaB02')['rango'] == 0 and pride.de(con, 'CuentaB02')['nombre'] == 'FULL')
    r = run(A, 0x17, 0x02)
    fecha = time.strftime('%Y%m%d', time.gmtime())
    check('disolver -> 17/03 [00][0a][fecha]', r == [('17/03', ('000a08' + fecha.encode().hex()).ljust(32, '0'))], r)
    r = run(A, 0x17, 0x30, bytes(16))
    check('17/07 con disolucion pendiente (formato GUION 144 B)', len(bytes.fromhex(r[0][1])) == 144 and ('0a08' + fecha.encode().hex()) in r[0][1], r)
    con.execute('UPDATE prides SET disolver_en=?', (time.time() - 1,)); con.commit()
    check('al vencer: sin pride', pride.de(con, 'CuentaA01') is None and pride.de(con, 'CuentaB02') is None
          and run(A, 0x17, 0x30, bytes(16)) == [('17/07', '00' * 16)])
    r = run(B, 0x17, 0x00, bytes.fromhex('08460055004c004c0010460055004c004c00450052004f005300'))
    check('se puede volver a crear el nombre', r[0][0] == '17/01' and r[0][1][:2] == '00', r)
    r = run(A, 0x17, 0x00, bytes.fromhex('0841004200430044000441004200'))
    check('A ya creo hace poco -> 17/1d e2 (GUION2)', r == [('17/1d', 'e2' + '00' * 15)], r)
    T = mk('Tercero'); cu.cuenta('Tercero')
    con.execute('UPDATE cuentas SET experiencia=100 WHERE nombre=?', ('Tercero',)); con.commit()
    r = run(T, 0x17, 0x00, bytes.fromhex('0841004200430044000441004200'))
    check('sin GP -> 17/1d e1 (SUPUESTO), sin crear', r == [('17/1d', 'e1' + '00' * 15)] and pride.de(con, 'Tercero') is None, r)

exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_pride2_part.py'), encoding='utf-8').read())

if __name__ == '__main__':
    asyncio.run(test_buddy())
    test_pride()
    test_pride2()
    print('FALLOS:', FALLOS or 'ninguno')
    sys.exit(1 if FALLOS else 0)
