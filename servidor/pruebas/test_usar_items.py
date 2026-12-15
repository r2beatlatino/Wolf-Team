"""Usar articulos (14/1a -> 14/1b): Reset Win/Lose, Reset Kill/Death y Change Call Sign (usar_items.py).
Contra la grabacion online ROPA2 (20/11):  python pruebas/test_usar_items.py"""
import _base_temporal  # base de cuentas temporal (nunca la real)
import os
import sys
import struct
import tempfile
import threading
import types

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WV)
import cuentas_db
import inventario as inv
import usar_items as ui

fallos = 0


def chk(ok, que):
    global fallos
    print(('OK   ' if ok else 'MAL  ') + que)
    fallos += not ok


REAL_RESET = '0046b60d00bb310200ec04000000000000404b4c003d1dbb357700001d270000000000d6170a00000000000000000000'
REAL_NOMBRE = ('0046b60d00bb310200ec04000000000000404b4c003d1bbb357700001b270000000010410070006f0064006f00410030003100'
               'd6170a00000000000000000000')
M = dict(gp=898630, saldo=143803, puntos=1260, campo17=0, dinero=5000000, nivel=61, millaje=661462)
chk(ui.cuerpo_ok(M, 0x7735bb1d, 0x271d).hex() == REAL_RESET, '14/1b Reset Win/Lose igual al real byte a byte (01:40:50)')
chk(ui.cuerpo_ok(M, 0x7735bb1b, 0x271b, 'ApodoA01').hex() == REAL_NOMBRE, '14/1b Change Call Sign igual al real (01:41:32)')
chk(ui.cuerpo_error() == bytes.fromhex('20' + '00' * 15), '14/1b rechazado = 20 + ceros (01:41:25)')


def pedido(codigo, nombre=''):
    u = nombre.encode('utf-16-le')
    return struct.pack('<IH', inv.BASE + codigo, codigo) + bytes(4) + bytes([len(u)]) + u


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    con = cuentas_db.abrir(os.path.join(t, 'c.db')); inv.crear_tablas(con); ui.crear_tablas(con)
    sal, avisos = [], []
    ctx = types.SimpleNamespace(con=con, nombre='cuentaA', lock=threading.RLock(), extra={},
                                push=lambda c, o, b: sal.append((c, o, b)), aviso=avisos.append)
    inv.monedas(con, 'cuentaA'); inv.monedas(con, 'cuentaB')          # crea las dos cuentas
    for c in (0x271d, 0x271c, 0x271b):
        inv.agregar(con, 'cuentaA', c, 1)
    con.execute("UPDATE cuentas SET victorias=7, derrotas=3, kills=40, muertes=12 WHERE nombre='cuentaA'"); con.commit()
    tiene = lambda c: con.execute("SELECT 1 FROM inv_items WHERE nombre='cuentaA' AND codigo=?", (c,)).fetchone() is not None
    fila = lambda: con.execute("SELECT victorias, derrotas, kills, muertes, apodo FROM cuentas WHERE nombre='cuentaA'").fetchone()

    def usar(codigo, nombre=''):
        sal.clear(); avisos.clear(); ui.h_usar(ctx, pedido(codigo, nombre))
        return sal[0][2][0] if sal else None

    chk(usar(0x271d) == 0 and tuple(fila())[:2] == (0, 0) and not tiene(0x271d), 'Reset Win/Lose: 0 y 0, y el articulo se gasta')
    chk(tuple(fila())[2:4] == (40, 12), 'reves: Reset Win/Lose no toca kills ni muertes')
    chk(usar(0x271d) == 0x20, 'reves: sin el articulo -> 14/1b rechazado')
    chk(usar(0x271c) == 0 and tuple(fila())[2:4] == (0, 0), 'Reset Kill/Death: 0 y 0')
    chk(usar(0x271b, 'cuentaB') == 0x20 and tiene(0x271b) and avisos ==
        ['Ese nombre ya lo usa otro jugador. Elige otro. No se gasto el item.'], 'nombre ocupado: rechazado, aviso real, no se gasta')
    r = usar(0x271b, 'ApodoA01')
    chk(r == 0 and fila()[4] == 'ApodoA01' and not tiene(0x271b), 'Change Call Sign: queda el apodo y se gasta')
    chk(avisos == ['Tu nuevo nombre es ApodoA01. Tu usuario para entrar no cambia. Proximo cambio en 15 dias.'], 'aviso igual al real')
    chk(sal[0][2][34] == 16 and sal[0][2][35:51].decode('utf-16-le') == 'ApodoA01', 'la respuesta lleva el nombre nuevo')
    chk(ui.visible(con, 'cuentaA') == 'ApodoA01' and ui.cuenta_de(con, 'ApodoA01') == 'cuentaA', 'se ve "ApodoA01", la cuenta sigue')
    chk(ui.visible(con, 'cuentaB') == 'cuentaB', 'reves: quien no cambio se ve igual')
    inv.agregar(con, 'cuentaA', 0x271b, 1)
    chk(usar(0x271b, 'Otro') == 0x20 and 'Faltan' in avisos[0] and tiene(0x271b), 'antes de 15 dias: rechazado y no se gasta')
    # articulos de partida (grabacion PERFILES): por cantidad se gastan y dicen cuantos quedan; por dias no
    REAL_STEAM = '00bea20d0035c20100ec04000000000000404b4c003d2de0357731002d4c00000000007abb0900000000000000000000'
    M2 = dict(gp=0x0da2be, saldo=0x01c235, puntos=1260, campo17=0, dinero=5000000, nivel=61, millaje=0x09bb7a)
    chk(ui.cuerpo_ok(M2, 0x7735e02d, 0x4c2d, '', 49).hex() == REAL_STEAM, '14/1b Steam Pack con 49 restantes igual al real (02:55:12)')
    inv.agregar(con, 'cuentaA', 0x4c2d, 50)          # Steam Pack (Gold) x50
    usar(0x4c2d)
    queda = struct.unpack_from('<H', sal[0][2], 26)[0]
    chk(queda == 49 and con.execute("SELECT dias FROM inv_items WHERE nombre='cuentaA' AND codigo=?", (0x4c2d,)).fetchone()[0] == 49,
        'Steam Pack x50: se gasta uno y la respuesta dice 49')
    inv.agregar(con, 'cuentaA', 0x2736, 1)           # Respawn Time Zero, 1 dia
    usar(0x2736)
    chk(tiene(0x2736) and struct.unpack_from('<H', sal[0][2], 26)[0] == 1, 'reves: Respawn Time Zero (por dias) no se gasta; dice 1')
    # el perfil propio (13/35) muestra victorias [68] y derrotas [64] (VERIFICADO con las dos cuentas reales)
    perfil = cuentas_db.make_profile_body(bytes(128), {'experiencia': 0, 'dinero': 0, 'nivel': 0, 'muertes': 0, 'kills': 0,
                                                     'partidas': 0, 'victorias': 7, 'derrotas': 3})
    chk(struct.unpack_from('<II', perfil, 64) == (3, 7), 'perfil 13/35: derrotas en [64], victorias en [68]')
    con.close()

print('RESULTADO:', 'OK - usar articulos' if not fallos else f'{fallos} FALLOS')
sys.exit(1 if fallos else 0)
