"""Ranking de faccion: los cuerpos se leen con los mismos pasos que el cliente (cshell+0x2485e0, 0x24d250, 0x260000)."""
import _base_temporal                                   # noqa: F401  (primero: base temporal)
import os, struct, sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cuentas_db, faccion, inventario
from modulos_ctx import Ctx

fallos = 0
def chk(ok, txt):
    global fallos
    fallos += not ok
    print('OK  ' if ok else 'MAL ', txt)

con = cuentas_db.Cuentas().db
for m in (inventario, faccion):
    m.crear_tablas(con)
sal, avisos, cfg = [], [], faccion.config()
def pedir(nombre, b1, body=b''):
    sal.clear(); avisos.clear()
    ctx = Ctx(nombre=nombre, pid=b'\1\2', con=con, lock=threading.Lock(), push=lambda a, b, c: sal.append(((a, b), c)),
              aviso=avisos.append)
    faccion.OPS[(0x13, b1)](ctx, body); return dict(sal)
def datos(b):
    f, puesto, niv, _ = struct.unpack_from('<BIHH', b, 3)
    pre = [struct.unpack_from('<IB', b, 12 + 5 * i) for i in range(3)]
    return f, puesto, niv, pre, [struct.unpack_from('<QII', b, 28 + 16 * i) for i in range(b[27])]
def gold(n): return inventario.monedas(con, n)['gp']
A, B = 'CuentaA01', 'CuentaB02'
for n in (A, B):
    inventario._asegurar(con, n); con.execute('UPDATE cuentas SET experiencia=200000 WHERE nombre=?', (n,))
con.commit()

r = pedir(A, 0x84)
chk([s[0] for s in sal] == [(0x13, 0x7b), (0x13, 0x85)], 'abrir: primero los datos y despues la ventana')
chk(datos(r[(0x13, 0x7b)]) == (0, 0, 0, [(10000, 1), (50000, 1), (10, 1)], [(0, 0, 0)] * 3), 'sin faccion: 3 vacias y los precios')
chk(not any(r[(0x13, 0x85)]), 'sin faccion: nivel 0')
pedir(A, 0x80, struct.pack('<IIB', 5, 50, 1)); chk(avisos and gold(A) == 200000, 'donar sin faccion: aviso, sin cobrar')
r = pedir(A, 0x7e, struct.pack('<BIB', 2, 1, 1))
chk(gold(A) == 190000 and r[(0x13, 0x7f)][3] == 2, 'entrar en la 2: cobra el precio del servidor, no el del mensaje')
chk(struct.unpack_from('<HIII', r[(0x13, 0x81)], 3) == (211, 0, 0, 100), 'empieza en el nivel 2 / 1-1')
pedir(A, 0x7e, struct.pack('<BIB', 2, 1, 1)); chk(avisos and gold(A) == 190000, 'la misma faccion no se cobra otra vez')
pedir(A, 0x7e, struct.pack('<BIB', 9, 1, 1)); chk(avisos and gold(A) == 190000, 'una faccion que no existe')
r = pedir(A, 0x80, struct.pack('<IIB', 650, 1, 1))
chk(gold(A) == 183500 and struct.unpack_from('<HIII', r[(0x13, 0x81)], 3) == (221, 600, 650, 1000), 'donar 650 CP: cobra 6500 y sube a 2-1')
pedir(A, 0x80, struct.pack('<IIB', 999999, 1, 1)); chk(avisos and gold(A) == 183500, 'sin Gold suficiente no se cobra nada')
pedir(A, 0x80, b''); chk(bool(avisos), 'cuerpo vacio no rompe')
pedir(B, 0x7e, struct.pack('<BIB', 2, 1, 1)); r = pedir(B, 0x84)
chk(datos(r[(0x13, 0x7b)])[:3] == (2, 2, 211) and datos(r[(0x13, 0x7b)])[4][1] == (650, 2, 2), 'el otro ve 650 CP, 2 miembros y queda 2o')
pedir(A, 0x7e, struct.pack('<BIB', 3, 1, 1)); f = datos(pedir(A, 0x84)[(0x13, 0x7b)])
chk(gold(A) == 133500 and f[0] == 3 and f[4][1] == (650, 1, 1) and f[4][2] == (0, 1, 1), 'cambiar cuesta 50000; los CP donados se quedan')
chk(faccion.nivel(1, 10 ** 9, cfg['niveles']) == (153, 30000, 30000), 'tope: nivel 5-3')
print('TODO BIEN' if not fallos else f'FALLOS {fallos}')
sys.exit(bool(fallos))
