"""PRUEBA de niveles desde la consola (lo mismo que los comandos /exp y /nivel del chat).

    python poner_nivel.py <cuenta>                 muestra nivel y experiencia
    python poner_nivel.py <cuenta> nivel <0-66>    pone la experiencia justa para ese nivel
    python poner_nivel.py <cuenta> exp <numero>    pone esa experiencia
    python poner_nivel.py todos                    lista todas las cuentas

Con el servidor abierto, el cambio se ve al volver a abrir el perfil o al refrescar la lista.
"""
import os
import sys

os.environ.setdefault('WV_NIVELES', '1')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cuentas_db as c

db = c.Cuentas()
args = sys.argv[1:]
if not args or args[0] == 'todos':
    for nm, exp, nv in db.db.execute('SELECT nombre, puntos, nivel FROM cuentas ORDER BY puntos DESC'):
        print(f'{nm:16} nivel {nv:2} {c.RANGOS[nv]:32} GP {exp:,}'.replace(',', '.'))
    sys.exit(0)
nombre = args[0]
if len(args) >= 3 and args[1] == 'nivel':
    n = max(0, min(c.NIVEL_MAX, int(args[2])))
    db.poner_experiencia(nombre, c.exp_para_nivel(n))
elif len(args) >= 3 and args[1] in ('exp', 'gp'):
    db.poner_experiencia(nombre, int(args[2].replace('.', '').replace(',', '')))
cu = db.cuenta(nombre)
print(f"{nombre}: nivel {cu['nivel']} ({c.RANGOS[cu['nivel']]}), GP {cu['puntos']:,}".replace(',', '.'))
