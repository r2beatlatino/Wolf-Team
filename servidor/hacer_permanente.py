"""Vuelve PERMANENTES personajes que una cuenta ya tiene (servidor local).

    python hacer_permanente.py <cuenta>                 lista sus personajes y cuanto les queda
    python hacer_permanente.py <cuenta> <codigo>        ese personaje pasa a permanente
    python hacer_permanente.py <cuenta> todos           todos sus personajes pasan a permanentes

Para que los NUEVOS salgan permanentes: personajes_permanentes.json.
Con el juego abierto, el cambio se ve al volver a entrar al inventario o al reconectar.
"""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cuentas_db
import inventario as inv

args = sys.argv[1:]
if not args:
    print(__doc__)
    sys.exit(0)
con = sqlite3.connect(cuentas_db.DB_PATH)
con.row_factory = sqlite3.Row
nombre = args[0]
filas = con.execute("SELECT codigo, caducidad, dias FROM inv_items WHERE nombre=? AND lista='personaje' "
                    "AND codigo IN (SELECT codigo FROM inv_ranuras WHERE nombre=?) ORDER BY orden",
                    (nombre, nombre)).fetchall()
if not filas:
    print(f'{nombre}: no tiene personajes (o la cuenta no existe).')
    sys.exit(1)
if len(args) >= 2:
    quiero = None if args[1] == 'todos' else int(args[1], 0)
    n = 0
    for f in filas:
        if quiero is None or f['codigo'] == quiero:
            con.execute('UPDATE inv_items SET caducidad=?, dias=? WHERE nombre=? AND codigo=?',
                        (inv.PERM, 0xffff, nombre, f['codigo']))
            n += 1
    con.commit()
    print(f'{n} personaje(s) de {nombre} ahora son permanentes.')
    filas = con.execute("SELECT codigo, caducidad, dias FROM inv_items WHERE nombre=? AND lista='personaje' "
                        "AND codigo IN (SELECT codigo FROM inv_ranuras WHERE nombre=?) ORDER BY orden",
                        (nombre, nombre)).fetchall()
for f in filas:
    estado = 'permanente' if f['caducidad'] == inv.PERM else f"hasta {f['caducidad'][:8]}"
    print(f"  {f['codigo']:6}  (0x{f['codigo']:04x})  {estado}")
