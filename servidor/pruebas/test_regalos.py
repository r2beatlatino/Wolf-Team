"""Pruebas de regalos.py con base temporal y Ctx falso. Si inventario.py no existe se usa un doble
con la API acordada (agregar, empujar_cambios, monedas)."""
import os, struct, sys, tempfile, threading, sqlite3, types, time, pickle
from datetime import datetime

WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
SP = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp()
os.environ['WV_CUENTAS_DB'] = os.path.join(tmp, 'test.db')
sys.path.insert(0, WV)

# ---- doble de inventario (siempre el doble: la prueba es del buzon, no del inventario)
INV = {}            # (nombre, codigo) -> dict
EMPUJES = []
PAQUETES = {0x3735: [(0x2f76, 30), (0x4e3a, 30), (0x5232, 30)]}
stub = types.ModuleType('inventario')
def agregar(con, nombre, codigo, dias):
    items = []
    for c, d in PAQUETES.get(codigo, [(codigo, dias)]):
        cad = '20991231235959' if d == 0xFFFF else '20261126015832'
        it = dict(uid=2_000_000_000 + c, codigo=c, caducidad=cad, dias=d)
        INV[(nombre, c)] = it; items.append(it)
    r = dict(items[0]); r['items'] = items if codigo in PAQUETES else None
    return r
stub.agregar = agregar
stub.empujar_cambios = lambda ctx: EMPUJES.extend([(0x14, 0x31), (0x14, 0x8b), (0x14, 0x37), (0x14, 0x35)])
stub.monedas = lambda con, nombre: dict(gp=970630, millaje=1000000, saldo=0)
sys.modules['inventario'] = stub

import regalos
from modulos_ctx import Ctx

# reloj fijo = momento de la captura (hora local)
NOW = datetime(2026, 11, 18, 21, 5, 26).timestamp()
ft = types.SimpleNamespace(time=lambda: NOW, strftime=time.strftime, localtime=time.localtime)
regalos.time = ft

con = sqlite3.connect(os.environ['WV_CUENTAS_DB'], check_same_thread=False)
con.row_factory = sqlite3.Row
regalos.crear_tablas(con)
regalos.crear_tablas(con)   # idempotente

def nuevo_ctx(nombre):
    out = []
    c = Ctx(nombre=nombre, pid=b'\x01\x02', con=con, lock=threading.Lock(),
            push=lambda b2, b1, body: out.append((b2, b1, bytes(body))))
    c.aviso = lambda t: out.append((0x13, 0x0f, regalos.cuerpo16(bytes(7) + regalos._s16('**') + b'\x00' + regalos._s16(t))))
    return c, out

def ins(nombre, gid, code, creado, flag=0, rem='GiftStore', dias=7, msg=''):
    con.execute("INSERT INTO regalos(gift_id,nombre,item_code,remitente,mensaje,dias_item,cantidad,flag,creado_en)"
                " VALUES (?,?,?,?,?,?,1,?,?)", (gid, nombre, code, rem, msg, dias, flag, creado))
    con.commit()

ev = pickle.load(open(os.path.join(SP, 'allev.pkl'), 'rb'))['proxy-game-20261118-204250-GUION']
def real(op, pid, i):
    return bytes.fromhex([e for e in ev if e['op'] == op and e['pid'] == pid and e['w'] == 's'][i]['body'])

fallos = 0
AV = [bytes.fromhex(e['body']) for e in ev if e['op'] == '13/0f' and e['pid'] == 5528 and e['w'] == 's' and e['body'][16:24] == '2a002a00']
def chk(cond, txt):
    global fallos
    print(('OK   ' if cond else 'FALLO') + ' ' + txt)
    if not cond: fallos += 1

# ---------- A (CuentaA01): 5 regalos del 16/11, lista, pestana 1, detalle, aceptar uno
t16 = datetime(2026, 11, 16, 21, 0).timestamp()
for gid, code, flag in [(0x16c88, 0x7575, 0), (0x16c89, 0x7577, 1), (0x16c8a, 0x3735, 0), (0x16c8c, 0x2f2e, 0), (0x16c8d, 0x4654, 0)]:
    ins('CuentaA01', gid, code, t16, flag, msg='Tatuaje por 30 dÃ\xadas' if code == 0x2f2e else '')
A, outA = nuevo_ctx('CuentaA01')
regalos.OPS[(0x1a, 0x0e)](A, b''); regalos.OPS[(0x1a, 0x0c)](A, b'')
chk(outA[0] == (0x1a, 0x0f, real('1a/0f', 10824, 0)), '1a/0f de A (5) igual al real')
chk(outA[1] == (0x1a, 0x0d, real('1a/0d', 10824, 0)), '1a/0d igual al real')
outA.clear()
regalos.OPS[(0x1a, 0x02)](A, bytes.fromhex('000c0001c0b53f011cb43f0100000000'))
chk(outA[-1] == (0x1a, 0x03, real('1a/03', 10824, 0)), '1a/03 de A (5 regalos) byte a byte')
regalos.OPS[(0x1a, 0x02)](A, bytes.fromhex('010c0000000000000000000000000000'))
chk(outA[-1] == (0x1a, 0x03, real('1a/03', 10824, 1)), '1a/03 pestana 1 (vacia) byte a byte')
regalos.OPS[(0x1a, 0x04)](A, bytes.fromhex('8c6c0100000000000000000000000000'))
chk(outA[-1] == (0x1a, 0x05, real('1a/05', 10824, 0)), '1a/05 detalle byte a byte')
regalos.OPS[(0x1a, 0x06)](A, bytes.fromhex('8c6c0100000000000000000000000000'))
chk(outA[-1] == (0x1a, 0x07, real('1a/07', 10824, 0)), '1a/07 aceptar uno byte a byte (GP/caducidad del doble)')
chk(('CuentaA01', 0x2f2e) in INV, 'articulo 0x2f2e quedo en el inventario')
regalos.OPS[(0x1a, 0x02)](A, bytes.fromhex('000c0001b8b13f0138b53f0194b33f01'))
chk(outA[-1] == (0x1a, 0x03, real('1a/03', 10824, 3)), '1a/03 de A tras aceptar (4 regalos) byte a byte')
regalos.OPS[(0x1a, 0x0e)](A, b'')
chk(outA[-1][2][3] == 4, '1a/0f baja a 4')
n = len(outA); regalos.OPS[(0x13, 0x84)](A, b''); chk(len(outA) == n, '13/84 sin respuesta')
regalos.OPS[(0x1a, 0x06)](A, bytes.fromhex('8c6c0100' + '00' * 12))
chk(outA[-1] == (0x1a, 0x07, regalos.ERROR_1A07), 'aceptar dos veces el mismo -> error, no duplica')

# ---------- B (CuentaB02): 7 regalos, 1a/20 x2
t17 = datetime(2026, 11, 17, 20, 0).timestamp(); t18 = datetime(2026, 11, 18, 10, 0).timestamp()
for gid, code in [(0x170c5, 0x7575), (0x170c6, 0x7577), (0x170c7, 0x3735), (0x170c9, 0x2f2e), (0x170ca, 0x4654)]:
    ins('CuentaB02', gid, code, t17)
ins('CuentaB02', 0x17577, 0x3e8d, t18, 0, 'Lucky Box', 1); ins('CuentaB02', 0x1757e, 0x3e91, t18, 1, 'Lucky Box', 1)
B, outB = nuevo_ctx('CuentaB02')
regalos.OPS[(0x1a, 0x0e)](B, b'')
chk(outB[-1] == (0x1a, 0x0f, real('1a/0f', 5528, 0)), '1a/0f de B (7) igual al real')
regalos.OPS[(0x1a, 0x02)](B, bytes.fromhex('000c0000c8b4930024b3930000000000'))
chk(outB[-1] == (0x1a, 0x03, real('1a/03', 5528, 0)), '1a/03 de B (7, con Lucky Box) byte a byte')
outB.clear()
regalos.OPS[(0x1a, 0x20)](B, bytes.fromhex('027e7501007775010000000000000000'))
regalos.OPS[(0x1a, 0x02)](B, bytes.fromhex('000c0000000000000000000000000000'))
avisos = [o for o in outB if o[:2] == (0x13, 0x0f)]
chk(avisos and avisos[0][2] == AV[1], 'aviso "Se enviaron 2 regalo(s)..." byte a byte')
chk(outB[-1] == (0x1a, 0x03, real('1a/03', 5528, 1)), '1a/03 de B tras 1a/20 (5) byte a byte')
chk(EMPUJES[:4] == [(0x14, 0x31), (0x14, 0x8b), (0x14, 0x37), (0x14, 0x35)], 'inventario empujado tras 1a/20')
outB.clear()
regalos.OPS[(0x1a, 0x20)](B, bytes.fromhex('05ca700100c9700100c7700100c6700100c57001000000000000000000000000'))
regalos.OPS[(0x1a, 0x02)](B, bytes.fromhex('000c0000000000000000000000000000'))
avisos = [o for o in outB if o[:2] == (0x13, 0x0f)]
chk(avisos and avisos[0][2] == AV[2], 'aviso "Se enviaron 5 regalo(s)..." byte a byte')
chk(outB[-1] == (0x1a, 0x03, real('1a/03', 5528, 2)), '1a/03 vacia tras aceptar todo byte a byte')
chk(all(('CuentaB02', c) in INV for c in (0x3e91, 0x3e8d, 0x4654, 0x2f2e, 0x2f76, 0x4e3a, 0x5232, 0x7577, 0x7575)),
    'los 9 articulos (paquete 0x3735 expandido) estan en el inventario')
regalos.OPS[(0x1a, 0x0e)](B, b''); chk(outB[-1][2][3] == 0, '1a/0f de B en 0')

# ---------- crear_regalo (premio de caja), paginacion, bienvenida
gid = regalos.crear_regalo(con, 'CuentaB02', 0x3e91, 'Lucky Box', 1)
chk(gid >= regalos.GIFT_ID_INICIAL or gid > 0x1757e, f'crear_regalo devuelve id {gid}')
regalos.OPS[(0x1a, 0x02)](B, bytes.fromhex('000c' + '00' * 14))
chk(outB[-1][2][:7] == bytes([0, 0, 0, 1, 1, 0, 1]) and 'Lucky Box'.encode('utf-16-le') in outB[-1][2], 'premio Lucky Box aparece en la lista')
for i in range(14):
    regalos.crear_regalo(con, 'Pagina', 0x1000 + i)
P, outP = nuevo_ctx('Pagina')
regalos.OPS[(0x1a, 0x02)](P, bytes.fromhex('000c00' + '00' * 13)); h0 = outP[-1][2][:7]
regalos.OPS[(0x1a, 0x02)](P, bytes.fromhex('000c01' + '00' * 13)); h1 = outP[-1][2][:7]
chk(h0 == bytes([0, 0, 0, 2, 14, 0, 12]) and h1 == bytes([0, 0, 1, 2, 14, 0, 2]), f'paginacion 12+2 ({h0.hex()} / {h1.hex()})')
# ---------- CAMBIAR (1a/10 -> 1a/11)
SUMAS = []
stub.catalogo = lambda: {'articulos': {0x4654: {'opciones': [[1, 600, 1], [1, 1800, 7], [1, 3600, 30]]}}}
stub._sumar = lambda con, nombre, moneda, monto: SUMAS.append((nombre, moneda, monto))
g1 = regalos.crear_regalo(con, 'Cambia', 0x4654); g2 = regalos.crear_regalo(con, 'Cambia', 0x2f2e)
X, outX = nuevo_ctx('Cambia')
def cola(g):
    regalos.OPS[(0x1a, 0x04)](X, struct.pack('<I', g) + bytes(12)); b = outX[-1][2]; i = 11
    for _ in range(3): i += 1 + b[i]
    return struct.unpack_from('<II', b, i + 1)
dias = con.execute('SELECT dias_item FROM regalos WHERE gift_id=?', (g1,)).fetchone()[0]
vale = {1: 60, 7: 180}.get(dias, 360)
chk(cola(g1) == (vale, 0) and cola(g2) == (0, 0), f'el detalle dice cuanto WC vale ({cola(g1)}) y 0 si no se puede cambiar')
regalos.OPS[(0x1a, 0x10)](X, struct.pack('<I', g1) + bytes(12))
chk((0x1a, 0x11, struct.pack('<BII', 0, vale, 0).ljust(16, b'\0')) in outX and SUMAS == [('Cambia', 'millaje', vale)], 'CAMBIAR contesta y suma el WC')
regalos.OPS[(0x1a, 0x10)](X, struct.pack('<I', g1) + bytes(12)); regalos.OPS[(0x1a, 0x10)](X, struct.pack('<I', g2) + bytes(12))
chk(len(SUMAS) == 1 and [r['gift_id'] for r in regalos.pendientes(con, 'Cambia')] == [g2], 'no se cobra dos veces ni se pierde el que no vale nada')
del stub.catalogo
N, outN = nuevo_ctx('Nuevo1')
regalos.al_login(N); regalos.al_login(N)
regalos.OPS[(0x1a, 0x0e)](N, b'')
chk(outN[-1][2][3] == 6, 'cuenta nueva recibe el lote de bienvenida (6) una sola vez')
regalos.OPS[(0x1a, 0x0e)](A, b'')
regalos.al_login(A); regalos.OPS[(0x1a, 0x0e)](A, b'')
chk(outA[-1][2][3] == 4, 'cuenta con historial no recibe el lote')

print('\nRESULTADO:', 'TODO OK' if fallos == 0 else f'{fallos} FALLOS')
sys.exit(1 if fallos else 0)
