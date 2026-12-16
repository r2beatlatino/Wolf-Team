"""Retos: cobro, limite, progreso, premio y los cuerpos iguales a los de las grabaciones."""
import _base_temporal                                   # noqa: F401  (primero: base temporal)
import os, struct, sys, threading
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cuentas_db, inventario, retos
from modulos_ctx import Ctx

fallos = 0
def chk(ok, txt):
    global fallos
    fallos += not ok
    print('OK  ' if ok else 'MAL ', txt)

con = cuentas_db.Cuentas().db
for m in (inventario, retos):
    m.crear_tablas(con)
N = 'CuentaA01'
inventario._asegurar(con, N)
GOLD = 0x0da2be + 5000                                  # para que al pagar 5000 quede el Gold grabado
con.execute('UPDATE cuentas SET experiencia=? WHERE nombre=?', (GOLD, N)); con.commit()
sal, avisos = [], []
ctx = Ctx(nombre=N, pid=b'\1\2', con=con, lock=threading.Lock(), push=lambda a, b, c: sal.append(((a, b), c)),
          aviso=avisos.append)

def pedir(b1, body=b''):
    sal.clear(); avisos.clear(); retos.OPS[(0x13, b1)](ctx, body); return dict(sal)
def desafiar(*ids):
    return pedir(0x52, inventario_pad(bytes([len(ids)]) + struct.pack(f'<{len(ids)}H', *ids)))[(0x13, 0x53)]
def inventario_pad(b): return b.ljust(16, b'\0')
def gold(): return inventario.monedas(con, N)['gp']
def wc(): return inventario.monedas(con, N)['millaje']

chk(pedir(0x4c)[(0x13, 0x4d)] == bytes(16), 'sin retos: 13/4d igual al grabado')
chk(desafiar(1001).hex() == '000000bea20d0001e903000000000000', 'aceptar 1001: 13/53 igual al grabado')
chk(gold() == GOLD - 5000, 'cobra 5000 de Gold')
chk(pedir(0x4c)[(0x13, 0x4d)].hex() == '000000000100e9030000010000000000', 'con 1001 activo: 13/4d igual al grabado')
real33 = bytes.fromhex('00bea20d0000000000ec040000404b4c003d6302000000000000000000000000000000000001000000000000000'
                       '1e90300000000000000000000000000000000')
chk(retos.en_resultado(con, N, real33[:45].ljust(48, b'\0'))[:52] == real33[:52], '16/33 lleva el reto como el grabado')
chk(retos.en_resultado(con, 'CuentaB02', bytes(48)) == bytes(48), 'quien no tiene retos recibe el 16/33 de siempre')

chk(retos.resumen(con, N) == 'Retos: Headshot 0/100' and retos.resumen(con, 'CuentaB02') == '', 'aviso con el progreso')
g = gold(); desafiar(1001)
chk(gold() == g, 'pedir uno ya activo no cobra otra vez')
b = desafiar(1004)
chk(gold() == g and b[7] == 0 and avisos, 'los que no se saben contar no se cobran y avisan')
desafiar(2001, 3007)
chk(gold() == g - 10000, 'dos mas: cobra los dos')
chk(desafiar(1002)[:3] == b'\xfa' + struct.pack('<H', 12101) and gold() == g - 10000, 'el cuarto: aviso de maximo, sin cobrar')

ms = retos.sumar(con, N, 'headshot')
chk([m[:2] for m in ms] == [(0x16, 0x99)] and ms[0][2][:10] == bytes([0, 0, 0, 3]) + struct.pack('<HI', 1001, 1),
    'un headshot: 16/99 con el progreso 1')
chk(retos.resumen(con, N, 'headshot') == 'Retos: Headshot 1/100' and 'Plantar bomba 0/50' in retos.resumen(con, N), 'el aviso avanza')
chk(retos.sumar(con, 'CuentaB02', 'headshot') == [], 'a quien no tiene retos no se le manda nada')
w = wc(); ms = retos.sumar(con, N, 'headshot', 99)
chk([m[:2] for m in ms] == [(0x16, 0x99), (0x14, 0x5f)] and ms[0][2][3] == 2, 'al llegar a 100 sale de los activos')
chk(struct.unpack_from('<BHIHH', ms[1][2]) == (0, 0, w + 50, 1001, 1) and wc() == w + 50, 'y paga 50 WC una vez')
chk(retos.sumar(con, N, 'headshot') == [], 'cumplido: ya no suma')
desafiar(1001)
chk([f['progreso'] for f in retos._activos(con, N) if f['id'] == 1001] == [0], 'se puede repetir desde cero')

chk(pedir(0x58, struct.pack('<H', 1001))[(0x13, 0x59)][3:5] == struct.pack('<H', 1001)
    and 1001 not in [f['id'] for f in retos._activos(con, N)], 'quitar uno')
b = pedir(0x4e, bytes([1]) + struct.pack('<H', 1001) + bytes(13))[(0x13, 0x4f)]
chk(b[:7] == bytes([0, 0, 0, 1, 1]) + struct.pack('<H', 1001), 'emblema de un reto cumplido')
b = pedir(0x4e, bytes([2]) + struct.pack('<H', 2001) + bytes(13))[(0x13, 0x4f)]
chk(b[3] == 1, 'sin cumplir el reto no hay emblema')
chk(pedir(0x4e, bytes([1]) + bytes(15))[(0x13, 0x4f)] == bytes(16), 'quitar el emblema: igual al grabado')
b = desafiar()
chk(b[7] == 0 and retos._activos(con, N) == [], 'cancelar todos')
con.execute('UPDATE cuentas SET experiencia=100 WHERE nombre=?', (N,)); con.commit()
chk(desafiar(1003)[:3] == b'\xfa' + struct.pack('<H', 12104) and gold() == 100 and not retos._activos(con, N),
    'sin Gold suficiente: aviso y nada activado')
chk(pedir(0x52, b'')[(0x13, 0x53)][7] == 0, 'cuerpo vacio no rompe')
print('TODO BIEN' if not fallos else f'FALLOS {fallos}')
sys.exit(bool(fallos))
