"""Ruleta: las respuestas se leen con los mismos pasos que el cliente (cshell+0x25e980, 0x31b200, 0x25ef80)."""
import _base_temporal                                   # noqa: F401  (primero: base temporal)
import os, struct, sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cuentas_db, inventario, regalos, ruleta, usar_items
from modulos_ctx import Ctx

fallos = 0
def chk(ok, txt):
    global fallos
    fallos += not ok
    print('OK  ' if ok else 'MAL ', txt)

con = cuentas_db.Cuentas().db
for m in (inventario, regalos, usar_items, ruleta):
    m.crear_tablas(con)
N = 'CuentaA01'
inventario._asegurar(con, N)
con.execute('UPDATE cuentas SET apodo=?, experiencia=200000 WHERE nombre=?', ('ApodoA01', N)); con.commit()
sal = []
ctx = Ctx(nombre=N, pid=b'\1\2', con=con, lock=threading.Lock(), push=lambda a, b, c: sal.append(((a, b), c)))

def pedir(op, body=b''):
    sal.clear(); ruleta.OPS[op](ctx, body); return dict(sal)
def girar(m): return pedir((0x14, 0x52), struct.pack('<IB', m, 1))[(0x14, 0x53)]
def cobrar(m): return pedir((0x14, 0x52), struct.pack('<IB', m, 0))[(0x14, 0x53)]
def buzon(): return [(r['item_code'], r['dias_item']) for r in regalos.pendientes(con, N) if r['remitente'] == 'Ruleta']

# --- tablero
b = pedir((0x14, 0x50))[(0x14, 0x51)]
o = 3; mesas = []
for _ in range(b[2]):
    i, act, mon, precio, lim, tag, n = struct.unpack_from('<IBBIBBB', b, o); o += 13
    rondas = []
    for _ in range(n):
        s, k = b[o], b[o + 1]; o += 2
        rondas.append((s, [struct.unpack_from('<HH', b, o + 4 * j) for j in range(k)])); o += 4 * k
    mesas.append((i, act, mon, precio, tag, rondas))
chk(b[:3] == b'\0\1\3' and len(b) - o < 16 and not any(b[o:]), '14/51 se lee entero y sin sobras')
chk([(m[2], m[3], m[4]) for m in mesas] == [(0, 100000, 1), (1, 85000, 2), (2, 100000, 3)], 'precios e insignias: CASH, ORO y WC')
chk(all([r[0] for r in m[5]] == [0, 1, 2] for m in mesas), '3 rondas')
tabla = [[c for c, _ in r[1]] for r in mesas[0][5]]

# --- ganar y cobrar en la ronda 1
az = ruleta.random.random
ruleta.random.random = lambda: 0.99
antes = inventario.monedas(con, N)
g = struct.unpack_from('<BBBHHB', girar(1))
chk(g[:3] == (0, 1, 0) and g[3] in tabla[0], 'ronda 1 gana un premio que esta en su lista')
chk(inventario.monedas(con, N)['saldo'] == antes['saldo'] - 100000, 'cobra 100.000 CASH una vez')
chk(buzon() == [], 'el premio no llega antes de cobrar')
c = struct.unpack_from('<BBBHHB', cobrar(1))
chk(c == (0, 0, 0) + g[3:] and buzon() == [g[3:5]], 'cobrar lo manda a la caja de regalos')
chk(cobrar(1)[0] == ruleta.ERR_LISTA and len(buzon()) == 1, 'cobrar dos veces no da otro')

# --- las 3 rondas, pagando una sola vez
antes = inventario.monedas(con, N); n = len(buzon())
rs = [struct.unpack_from('<BBBHHB', girar(2)) for _ in range(3)]
chk(all(r[3] in tabla[i] for i, r in enumerate(rs)), 'cada ronda da un premio de su ronda')
chk(inventario.monedas(con, N)['gp'] == antes['gp'] - 85000, 'las 3 rondas cuestan 85.000 ORO en total')
cobrar(2)
chk(len(buzon()) == n + 1 and rs[2][3:5] in buzon(), 'solo se cobra el premio de la ultima ronda')

# --- fallar
girar(3); ruleta.random.random = lambda: 0.0
f = struct.unpack_from('<BBBHHB', girar(3)); n2 = len(buzon())
chk(f[:5] == (0, 1, 2, 9003, 1) and n2 == n + 2, 'al fallar pierde el premio y recibe el de consuelo')
girar(3)
chk(ruleta._pendiente(con, N)['ronda'] == 0, 'la ronda 1 nunca falla')

# --- salir, desconexion y sin dinero
r = pedir((0x14, 0x54))
chk((0x14, 0x55) in r and (0x14, 0x1d) in r and len(buzon()) == n2 + 1, 'al salir se entrega lo ganado')
girar(1); ruleta.al_login(ctx)
chk(len(buzon()) == n2 + 2, 'tras una desconexion se entrega al volver a entrar')
con.execute('UPDATE inv_monedas SET saldo=99999 WHERE nombre=?', (N,)); con.commit()
chk(girar(1)[0] == ruleta.ERR_DINERO and inventario.monedas(con, N)['saldo'] == 99999, 'sin dinero: aviso y no cobra')
chk(girar(77)[0] == ruleta.ERR_LISTA, 'mesa que no existe: aviso')

# --- ganadores
b = pedir((0x14, 0x60), struct.pack('<I', 1))[(0x14, 0x61)]
o = 2; gs = []
for _ in range(b[1]):
    L = b[o]; nick = b[o + 1:o + 1 + L].decode('utf-16-le'); o += 1 + L
    cod, d, t = struct.unpack_from('<HHB', b, o); o += 5
    L = b[o]; fecha = b[o + 1:o + 1 + L]; o += 1 + L
    gs.append((nick, cod, L))
chk(len(gs) == 2 and all(x[0] == 'ApodoA01' and x[2] < 20 for x in gs), '14/61 lista de ganadores con apodo y fecha')

ruleta.random.random = az
print('FALLOS', fallos)
sys.exit(bool(fallos))
