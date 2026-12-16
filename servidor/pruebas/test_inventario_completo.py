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

inv.agregar(con, N, 10040, 2)
antes = con.execute('SELECT caducidad FROM inv_items WHERE nombre=? AND codigo=12150', (N,)).fetchone()[0]
b = pedir(0x20, uid(12150) + bytes(8) + uid(10040) + struct.pack('<H', 10040))
cad = b[6:20].decode()
chk(b[0] == 0 and u32(b, 1) == B + 12150 and (inv._parse_fecha(cad) - inv._parse_fecha(antes)).days == 7 and struct.unpack_from('<HIH', b, 20) == (14, B + 10040, 1), 'mejorar: 7 dias mas y gasta un kit')
chk(pedir(0x20, uid(3001) + bytes(8) + uid(10040) + bytes(2))[0] == 0xfa and tiene(10040) == 1, 'lo permanente no se mejora ni gasta kit')

m0 = inv.monedas(con, N)
art = lambda c, d, p: struct.pack('<HHBBIIIB', c, d, 0, 1, p, 0, 0, 0)
b = pedir(0x4a, bytes([0, 2]) + art(60001, 30, 500) + art(60002, 30, 10 ** 9)); m1 = inv.monedas(con, N)
chk(b[:5] == bytes([0, 2, 0, 0, 1]) and struct.unpack_from('<HI', b, 5) == (60001, B + 60001), 'carrito: el primero comprado')
o = 5 + 6 + 15 + 3
chk(b[o] == 1 and struct.unpack_from('<III', b, o + 1) == (m1['gp'], m1['millaje'], m1['saldo']), 'el que no alcanza va marcado y al final los contadores')
chk(m0['saldo'] - m1['saldo'] == 500 and tiene(60001) and not tiene(60002) and bool(avisos), 'solo se cobra lo comprado')
for op in (0x08, 0x0c, 0x0e, 0x2a):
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
print('TODO BIEN' if not fallos else f'FALLOS {fallos}')
sys.exit(bool(fallos))
