"""Vacia el inventario de una cuenta dejando SOLO el kit inicial (para mapear la tienda por tandas:
el JUEGO no deja comprar con 70 articulos en el inventario general). Reinicia el equipo al del kit.
Las compras ya quedaron registradas en cuadros/tienda_mapeo.json (desde el registro del servidor).
Uso: python vaciar_inventario.py [cuenta]"""
import sqlite3, sys
from pathlib import Path
cuenta = sys.argv[1] if len(sys.argv) > 1 else 'CuentaA01'
DB = Path(__file__).resolve().parent / 'datos' / 'cuentas_local.db'
KIT = [0x03e9, 0x07d1, 0x0bb9, 0x2329, 0x4270] + list(range(0x2742, 0x274c)) + [0x274d, 0x274e, 0x274f, 0x2750]
c = sqlite3.connect(DB, timeout=10)
antes = c.execute("select count(*) from inv_items where nombre=? and lista='general'", (cuenta,)).fetchone()[0]
n = c.execute(f"delete from inv_items where nombre=? and lista='general' and codigo not in ({','.join('?' * len(KIT))})",
              (cuenta, *KIT)).rowcount
c.execute('delete from inv_sets where nombre=?', (cuenta,))      # el servidor recrea el equipo del kit al entrar
c.commit()
despues = c.execute("select count(*) from inv_items where nombre=? and lista='general'", (cuenta,)).fetchone()[0]
print(f'{cuenta}: inventario {antes} -> {despues} (quitados {n}); equipo reiniciado al kit')
