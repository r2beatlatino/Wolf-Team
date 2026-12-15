"""El equipo (4 conjuntos de armas) se repone al del kit si falta o quedo vacio.
Paso el 15/12: vaciar_inventario.py borro los conjuntos de una cuenta que ya tenia monedas, el kit no se
recreaba, el juego guardo un conjunto vacio y en la partida esa cuenta tenia una sola arma."""
import os, sys, sqlite3, tempfile

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'prueba.db')
sys.path.insert(0, WV)
import inventario as inv

FALLOS = []


def chk(cond, msg):
    print(('ok    ' if cond else 'FALLO ') + msg)
    if not cond:
        FALLOS.append(msg)


con = sqlite3.connect(os.environ['WV_CUENTAS_DB']); con.row_factory = sqlite3.Row
inv.crear_tablas(con)


def armas(nombre):
    return {r['idx']: inv.parse_set(bytes(r['datos']))['w']
            for r in con.execute('SELECT idx, datos FROM inv_sets WHERE nombre=?', (nombre,))}


KIT = [(3001, 0), (0, 0), (1001, 0)]
inv.monedas(con, 'JugadorA01')                                  # cuenta nueva: kit completo
chk(armas('JugadorA01') == {i: KIT for i in range(4)}, 'cuenta nueva: 4 conjuntos con el kit')

# como lo dejaba vaciar_inventario.py + un guardado vacio del juego: un solo conjunto, todo en cero
con.execute("DELETE FROM inv_sets WHERE nombre='JugadorA01'")
con.execute("INSERT INTO inv_sets VALUES ('JugadorA01', 0, ?)", (bytes(87),))
con.commit()
inv.monedas(con, 'JugadorA01')
chk(armas('JugadorA01') == {i: KIT for i in range(4)}, 'conjunto vacio y faltantes: vuelven al kit')

# un conjunto propio (con otras armas) no se toca
propio = inv.set_bytes(dict(w=[(3054, 0), (3079, 0), (1001, 0)], c=[0] * 17, ch=2001, last=0))
con.execute("INSERT OR REPLACE INTO inv_sets VALUES ('JugadorA01', 1, ?)", (propio,))
con.commit()
inv.monedas(con, 'JugadorA01')
chk(armas('JugadorA01')[1] == [(3054, 0), (3079, 0), (1001, 0)], 'un conjunto elegido por el jugador se respeta')

print('FALLOS', len(FALLOS))
sys.exit(1 if FALLOS else 0)
