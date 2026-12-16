"""Personaje equipado en ROJO y AZUL (14/3a -> 14/35), contra lo que hizo el servidor REAL.

14/3a = [ranura del personaje rojo] [ranura del personaje azul]. Medido en 3 grabaciones online:
  GUION  (cuenta B, 21:07:02): 05 01       -> 14/35: ranura 1 azul, ranura 5 roja, la 3 pierde el rojo
  ROPA2  (cuenta A, 20/11):    02 05, 02 03, 02 05 -> 14/35 01:43:22: 1 sin color, 2 roja, 5 azul;
                               la ranura 3 pierde su color pero CONSERVA su ropa.
En el juego (local 20/11): un estado 6 o 7 guardado hacia que el personaje saliera "sin equipar".
    python pruebas/test_colores.py
"""
import _base_temporal  # base de cuentas temporal (nunca la real)
import os
import sys
import tempfile
import threading
import types

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WV)
import cuentas_db
import inventario as inv

fallos = 0


def chk(ok, que):
    global fallos
    print(('OK   ' if ok else 'MAL  ') + que)
    fallos += not ok


ROPA = bytes.fromhex('ae0e3677ac0e3677641236776212367760123677fc163677fa163677')

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    con = cuentas_db.abrir(os.path.join(t, 'c.db')); inv.crear_tablas(con)
    sal = []
    ctx = types.SimpleNamespace(con=con, nombre='cuentaA', lock=threading.RLock(), extra={},
                                push=lambda c, o, b: sal.append((c, o, b)))
    inv.h_ranuras(ctx, b'')                                  # kit: 1 Blue Basic (azul), 2 Red Basic (rojo)
    for c in (0x7531, 0x7589, 0x753f):                       # como en ROPA2: ranuras 3, 4 y 5 (5 = Tomita)
        inv._agregar_uno(con, 'cuentaA', c, 0)
    con.commit()
    est = lambda: [e for _, e in con.execute("SELECT idx, estado FROM inv_ranuras WHERE nombre='cuentaA' ORDER BY idx")]
    chk(est() == [2, 1, 0, 0, 0], 'inicio como el real (ROPA2 01:36:57): 2 1 0 0 0')

    def a(b0, b1):
        sal.clear(); inv.h_activar_ranura(ctx, bytes([b0, b1]) + bytes(14))

    a(2, 5)
    chk(est() == [0, 1, 0, 0, 2], '02 05: Red Basic rojo, Tomita azul, Blue Basic sin color')
    chk([x[:2] for x in sal] == [(0x14, 0x3b)] and sal[0][2] == bytes(16), 'respuesta SOLO 14/3b con 16 ceros (como el real)')
    con.execute("UPDATE inv_ranuras SET partes=?, codigo2=? WHERE nombre='cuentaA' AND idx=3", (ROPA, 31402)); con.commit()
    a(2, 3)
    chk(est() == [0, 1, 2, 0, 0], '02 03: la ranura 3 pasa a azul y Tomita pierde el azul')
    a(2, 5)
    chk(est() == [0, 1, 0, 0, 2], '02 05: igual al 14/35 real de 01:43:22 (0 1 0 0 2)')
    p = con.execute("SELECT partes FROM inv_ranuras WHERE nombre='cuentaA' AND idx=3").fetchone()[0]
    chk(p is not None and bytes(p) == ROPA, 'la ranura 3 pierde el color pero CONSERVA su ropa (como el real)')

    # GUION (cuenta B): estado 2 0 1 y llega 05 01 -> 1 azul, 5 roja, la 3 pierde el rojo
    con.execute("UPDATE inv_ranuras SET estado=CASE idx WHEN 1 THEN 2 WHEN 3 THEN 1 ELSE 0 END WHERE nombre='cuentaA'")
    a(5, 1)
    chk(est() == [2, 0, 0, 0, 1], 'GUION 05 01: igual al 14/35 real de 21:07:20 (2 0 0 0 1)')
    # el reves: leido como "ranura, color" (lo de antes) daria otra cosa
    chk(est() != [2, 0, 0, 0, 5] and est()[1] == 0, 'reves: NO se lee como (ranura 5, color 1) ni deja colores raros')

    con.execute("UPDATE inv_ranuras SET estado=7 WHERE nombre='cuentaA' AND idx=4")     # un valor viejo y raro
    inv.h_ranuras(ctx, b'')
    b = sal[-1][2]
    chk(all(b[4 + 39 * i] <= 3 for i in range(b[2])), '14/35 nunca manda un estado mayor que 3')
    con.close()

print('RESULTADO:', 'OK - rojo y azul como el real' if not fallos else f'{fallos} FALLOS')
sys.exit(1 if fallos else 0)
