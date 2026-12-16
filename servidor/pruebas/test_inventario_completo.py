"""Inventario: caducados, consumibles, descartar, mejorar, carrito y armas recogidas."""
import _base_temporal                                   # noqa: F401  (primero: base temporal)
import os, struct, sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cuentas_db, inventario as inv
from modulos_ctx import Ctx

fallos = 0
def chk(ok, txt):
    global fallos
    fallos += not ok
    print('OK  ' if ok else 'MAL ', txt)

con = cuentas_db.Cuentas().db
inv.crear_tablas(con)
N, B = 'CuentaA01', inv.BASE
inv._asegurar(con, N)
sal, avisos = [], []
def pedir(b1, body=b''):
    sal.clear(); avisos.clear()
    ctx = Ctx(nombre=N, pid=b'\1\2', con=con, lock=threading.Lock(), push=lambda a, b, c: sal.append(((a, b), c)), aviso=avisos.append)
    inv.OPS[(0x14, b1)](ctx, body); return sal[0][1]
def tiene(x):
    r = con.execute('SELECT dias FROM inv_items WHERE nombre=? AND codigo=?', (N, x)).fetchone(); return r and r[0]
def equipo(): return inv.parse_set(bytes(con.execute('SELECT datos FROM inv_sets WHERE nombre=? AND idx=0', (N,)).fetchone()[0]))
def uid(*x): return struct.pack('<%dI' % len(x), *[B + i for i in x])
u32 = lambda b, o: struct.unpack_from('<I', b, o)[0]

chk(pedir(0x18) == bytes(16), 'sin caducados: 14/19 en cero, como siempre')
for x in (16013, 16017, 30071, 12150):
    inv.agregar(con, N, x, 7)
s = equipo(); s['c'][2] = 12150; s['c'][5] = 16013; s['c'][8] = 16017
con.execute('UPDATE inv_sets SET datos=? WHERE nombre=? AND idx=0', (inv.set_bytes(s), N))
con.execute('UPDATE inv_ranuras SET estado=estado & ~1 WHERE nombre=?', (N,))
con.execute('UPDATE inv_ranuras SET estado=1 WHERE nombre=? AND codigo=30071', (N,))
con.execute("UPDATE inv_items SET caducidad='20200101000000' WHERE nombre=? AND codigo IN (16013,16017,30071)", (N,)); con.commit()
b = pedir(0x18)
chk(b[:14] == bytes([0, 3]) + uid(16013) + struct.pack('<H', 16013) + uid(16017) + struct.pack('<H', 16017), '14/19 con el formato grabado')
chk(not tiene(16013) and tiene(12150) and equipo()['c'][2] == 12150 and not equipo()['c'][5] and not equipo()['c'][8], 'lo caducado sale del inventario y del equipo; lo demas sigue puesto')
chk([tuple(r) for r in con.execute('SELECT codigo FROM inv_ranuras WHERE nombre=? AND estado & 1', (N,))] == [(30006,)], 'personaje rojo caducado: vuelve el basico')
chk(con.execute('SELECT COUNT(*) FROM inv_caducados').fetchone()[0] == 3 and pedir(0x18) == bytes(16), 'queda copia y solo se avisa una vez')

inv.agregar(con, N, 10040, 10); inv.agregar(con, N, 10039, 1)
b = pedir(0x28, bytes([3]) + uid(10040, 10039, 10014))
chk([struct.unpack_from('<IH', b, 2 + 6 * i)[1] for i in range(3)] == [9, 0, 0] and tiene(10040) == 9 and not tiene(10039), 'empezar partida gasta uno: 10 -> 9 (como el real)')

chk(pedir(0x74, bytes.fromhex('0000000329230f01'))[:5].hex() == '0000002923', '14/74: igual al grabado')

chk(pedir(0x1e, uid(12150))[:3] == b'\xfa' + struct.pack('<H', 3195) and tiene(12150), 'no se tira lo equipado')
chk(pedir(0x1e, uid(3001))[0] == 0xfa and tiene(3001), 'ni el arma basica')
chk(pedir(0x1e, uid(10040)) == bytes(16) and not tiene(10040), 'tirar un articulo')
chk(pedir(0x1e, uid(10040))[0] == 0xfa and pedir(0x1e)[0] == 0xfa, 'tirar algo que no tengo')

# mejoras: datos inventados (los del juego no van al repo)
inv._mejoras = {'armas': {'3008': [1, 5, 8, 11], '3007': [0, 5, 0, 0]}, 'mejoras': {str(k): {'precios': [p * x for x in (50, 30, 20, 5, 1)]} for k, p in ((1, 540), (5, 2160), (8, 270), (11, 1080))}}
def puestas(x):
    b = inv.cuerpo_14_31(con, N); i = b.find(struct.pack('<IH', B + x, x)); return struct.unpack_from('<4H', b, i + 6)
for x in (3007, 3008): inv.agregar(con, N, x, 30)
g = lambda: inv.monedas(con, N)['gp']
con.execute('UPDATE cuentas SET experiencia=100000 WHERE nombre=?', (N,)); m = inv.monedas(con, N)
b = pedir(0x0c, uid(3008) + bytes([1, 5, 0]))
chk(b[:14] == b'\0' + struct.pack('<IIIB', 100000 - 43200, m['saldo'], B + 3008, 1) and g() == 56800, 'poner mira a un arma de 30 dias: 43.200 de Gold')
chk(puestas(3008) == (0, 5, 0, 0), 'la mira sale en el inventario (14/31)')
chk(pedir(0x0c, uid(3008) + bytes([1, 5, 0]))[0] == 0xfa and g() == 56800, 'la misma mejora no se cobra dos veces')
chk(pedir(0x0c, uid(3007) + bytes(3))[0] == 0xfa and pedir(0x0c, uid(3001) + bytes(3))[0] == 0xfa and pedir(0x0c, uid(3008) + bytes([9, 0, 0]))[0] == 0xfa and g() == 56800, 'casilla o arma que no admite mejoras: nada')
chk(pedir(0x0c, uid(3007) + bytes([1, 5, 0]))[0] == 0 and pedir(0x0c, uid(3008) + bytes([3, 11, 0]))[:3] == b'\xfa' + struct.pack('<H', 340) and g() == 13600, 'sin Gold suficiente: aviso y sin cobrar')
chk(pedir(0x0e, uid(3008) + b'\1')[:6] == b'\0' + uid(3008) + b'\1' and puestas(3008) == (0, 0, 0, 0) and g() == 13600, 'quitar la mira (no devuelve Gold)')
chk(pedir(0x0e, uid(3008) + b'\1')[0] == 0xfa, 'quitar lo que no hay')
chk([inv.precio_mejora(1, d) for d in (90, 60, 30, 7, 1, 0xffff)] == [27000, 16200, 10800, 2700, 540, 540], 'precio segun los dias, como el juego')
inv.agregar(con, N, 10040, 2)
antes = con.execute('SELECT caducidad FROM inv_items WHERE nombre=? AND codigo=3008', (N,)).fetchone()[0]
b = pedir(0x20, uid(3008) + bytes(8) + uid(10040) + struct.pack('<H', 10040))
cad = b[6:20].decode()
chk(b[0] == 0 and u32(b, 1) == B + 3008 and puestas(3008) == (1, 5, 8, 11) and (inv._parse_fecha(cad) - inv._parse_fecha(antes)).days == 7 and struct.unpack_from('<HIH', b, 20) == (37, B + 10040, 1), 'kit: las 4 mejoras, 7 dias mas y gasta un kit')
chk(pedir(0x20, uid(3001) + bytes(8) + uid(10040) + bytes(2))[0] == 0xfa and tiene(10040) == 1, 'lo permanente no se mejora ni gasta kit')

m0 = inv.monedas(con, N)
art = lambda c, d, p: struct.pack('<HHBBIIIB', c, d, 0, 1, p, 0, 0, 0)
b = pedir(0x4a, bytes([0, 2]) + art(60001, 30, 500) + art(60002, 30, 10 ** 9)); m1 = inv.monedas(con, N)
chk(b[:5] == bytes([0, 2, 0, 0, 1]) and struct.unpack_from('<HI', b, 5) == (60001, B + 60001), 'carrito: el primero comprado')
o = 5 + 6 + 15 + 3
chk(b[o] == 1 and struct.unpack_from('<III', b, o + 1) == (m1['gp'], m1['millaje'], m1['saldo']), 'el que no alcanza va marcado y al final los contadores')
chk(m0['saldo'] - m1['saldo'] == 500 and tiene(60001) and not tiene(60002) and bool(avisos), 'solo se cobra lo comprado')
inv.quitar(con, N, 3008); inv.agregar(con, N, 3008, 7)
chk(puestas(3008) == (0, 0, 0, 0), 'un arma nueva llega sin mejoras')
for op in (0x08,):
    chk(pedir(op, uid(12150) + bytes(8))[0] == 0xfa and inv.monedas(con, N) == m1 and tiene(12150), f'14/{op:02x}: aviso, sin cobrar ni quitar')
db = cuentas_db.Cuentas(); M = 'CuentaB02'
def partida(res='victoria'):
    r = db.guardar_partida('sala', 1000, 1600, 'fin', {1: 1, 2: 0}, [dict(nombre=M, equipo=1, kills=5, muertes=0, resultado=res)])[M]
    return r['exp'], r['puntos'], r['despues']['derrotas'] - r['antes']['derrotas']
inv.crear_tablas(db.db); inv._asegurar(db.db, M)
g, p, _ = partida()
for items, gp, oro in (((10001,), 30, 0), ((10015,), 60, 0), ((10003,), 60, 30), ((10025,), 160, 130), ((10027,), 210, 180)):
    for x in items: inv.agregar(db.db, M, x, 7)
    chk(partida()[:2] == (g * (100 + oro) // 100, p * (100 + gp) // 100), f'bonificacion al sumar {items}: GP +{gp} %, Gold +{oro} %')
chk(partida('abandono')[2] == 1, 'abandonar cuenta como derrota'); inv.agregar(db.db, M, 10016, 7)
chk(partida('abandono')[2] == 0, 'con Penalty Zero no')
db.db.execute("UPDATE inv_items SET caducidad='20200101000000' WHERE nombre=? AND codigo BETWEEN 10001 AND 10029", (M,))
chk(partida()[:2] == (g, p), 'caducados: sin bonificacion')
# kit de mejora: en venta aunque el real no lo venda, y con otra version para que el juego vuelva a pedir los precios
ver = struct.pack('<I', inv.version_precios()); lista = [3008, 10020, 10040]
def precios(codigos):
    out = {}
    for b in inv.cuerpos_14_3f(bytes(8) + struct.pack(f'<H{len(codigos)}H', len(codigos), *codigos)):
        chk(b[:9] == bytes(5) + ver, 'version de precios en 14/3f'); o = 10
        for _ in range(b[9]):
            c, _f, _z, k = struct.unpack_from('<HBIB', b, o); o += 8
            out[c] = [struct.unpack_from('<BIIH', b, o + 11 * j)[1::2] for j in range(k)]; o += 11 * k
    return out
import hashlib
KIT = [(p, n) for n, p in inv.tienda_propia()[10020]]
chk(ver != struct.pack('<I', 0x10) and pedir(0x40, b'')[5:9] == ver, '14/41 anuncia la version nueva')
chk(precios(lista)[10020] == KIT, 'el kit sale con sus precios')
inv.catalogo()['grabadas'][hashlib.md5(struct.pack('<3H', *lista)).hexdigest()] = [(bytes(5) + bytes([0x10, 0, 0, 0, 0])).ljust(16, b'\0').hex()]
chk(precios(lista) == {10020: KIT}, 'a una respuesta grabada se le suma el kit')
inv.quitar(con, N, 10020, 99); con.execute('UPDATE inv_monedas SET saldo=5000 WHERE nombre=?', (N,))
b = pedir(0x04, art(10020, 3, 2700)); r = con.execute('SELECT dias, es_cantidad FROM inv_items WHERE nombre=? AND codigo=10020', (N,)).fetchone()
chk(b[0] == 0 and tuple(r) == (3, 1) and inv.monedas(con, N)['saldo'] == 2300, 'comprar 3 kits: 3 unidades por 2.700 de Cash')
kits = lambda: con.execute('SELECT dias FROM inv_items WHERE nombre=? AND codigo=10020', (N,)).fetchone()[0]
avisos.clear(); ctx = Ctx(nombre=N, pid=b'\1\2', con=con, lock=threading.Lock(), push=lambda a, b, c: sal.append(((a, b), c)), aviso=avisos.append); s0 = inv.monedas(con, N)['saldo']
chk(inv.comando(ctx, '!kit') and '!kit 3 (2700 Cash)' in avisos[-1] and inv.comando(ctx, '!kit 2') and kits() == 3 and inv.monedas(con, N)['saldo'] == s0, '!kit sin una cantidad valida: precios y no cobra')
chk(inv.comando(ctx, '!kit 1') and kits() == 4 and inv.monedas(con, N)['saldo'] == s0 - 1000, '!kit 1: compra directa')
chk(inv.comando(ctx, '!kit 5') and kits() == 4 and 'suficiente' in avisos[-1] and not inv.comando(ctx, 'hola kit'), 'sin Cash: aviso y no cobra')
inv.quitar(con, N, 10020, 1)
inv.agregar(con, N, 3007, 7)
inv._mejoras['armas']['3007'] = [1, 5, 8, 11]
b = pedir(0x20, uid(3007) + bytes(8) + uid(10020) + struct.pack('<H', 10020))
chk(b[0] == 0 and puestas(3007) == (1, 5, 8, 11) and con.execute('SELECT dias FROM inv_items WHERE nombre=? AND codigo=10020', (N,)).fetchone()[0] == 2, 'usar un kit comprado: 4 mejoras y quedan 2')
# ---- ONE A DAY (oferta inventada: todos los dias el arma 3040 a 18900 Gold / 185 Cash)
inv._oferta = {str(d): [[3040, 1, 18900, 185]] for d in range(1, 32)}; inv.OFERTA_UNIDADES = 2
b = pedir(0x2c); ms = u32(b, 3)
chk(b[0] == 0 and struct.unpack_from('<H', b, 1)[0] == 3040 and 0 < ms <= 86400000 and (u32(b, 7), u32(b, 11)) == (2, 2), 'oferta: 14/2d con codigo, tiempo y unidades')
oferta = lambda op, c=3040: pedir(0x2a, struct.pack('<HBII', c, op, 1, 0))     # el precio que manda el cliente no cuenta
con.execute('UPDATE cuentas SET experiencia=20000 WHERE nombre=?', (N,)); con.commit()
m0 = inv.monedas(con, N); b = oferta(1); m1 = inv.monedas(con, N); n = b[15]
chk(b[0] == 0 and (u32(b, 1), u32(b, 5)) == (1100, m0['saldo']) == (m1['gp'], m1['saldo']) and (u32(b, 9), struct.unpack_from('<H', b, 13)[0]) == (B + 3040, 3040)
    and struct.unpack_from('<HBBB', b, 16 + n) == (30, 0, 2, 0) and tiene(3040) == 30, 'oferta en Gold: 14/2b, cobra 18900 y entrega 30 dias')
chk(oferta(1)[0] == 0xfa and bool(avisos) and inv.monedas(con, N) == m1, 'sin Gold suficiente: aviso y no cobra')
oferta(2); oferta(2); m2 = inv.monedas(con, N)
chk(m1['saldo'] - m2['saldo'] == 370 and m2['gp'] == m1['gp'] and tiene(3040) == 90, 'oferta en Cash: 185 cada una')
chk(oferta(2)[0] == 0xfa and inv.monedas(con, N) == m2 and (u32(pedir(0x2c), 7), u32(sal[0][1], 11)) == (1, 0), 'agotada la de Cash, queda una de Gold')
chk(oferta(2, 3042)[0] == 0xfa and tiene(3042) is None, 'otro articulo que no es el del dia: no')
print('TODO BIEN' if not fallos else f'FALLOS {fallos}')
sys.exit(bool(fallos))
