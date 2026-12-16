"""Lo equipado (ropa, garras, tatuajes, personajes) llega a la sala igual que en las grabaciones."""
import _base_temporal                                   # noqa: F401  (primero: base temporal)
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cuentas_db, inventario as inv, local_lobby as ll

fallos = 0
def chk(ok, txt):
    global fallos
    fallos += not ok
    print('OK  ' if ok else 'MAL ', txt)

con = cuentas_db.Cuentas().db
inv.crear_tablas(con)
N = 'CuentaA01'
inv._asegurar(con, N)
def vestir(ropa):
    s = inv.parse_set(bytes(con.execute('SELECT datos FROM inv_sets WHERE nombre=? AND idx=0', (N,)).fetchone()[0]))
    s['c'] = [ropa.get(i, 0) for i in range(17)]
    con.execute('UPDATE inv_sets SET datos=? WHERE nombre=? AND idx=0', (inv.set_bytes(s), N))
def ranura(idx, cod, estado, aspecto=0, partes=()):
    p = struct.pack('<7I', *([inv.BASE + x for x in partes] + [0] * 7)[:7])
    con.execute('INSERT OR REPLACE INTO inv_ranuras (nombre, idx, codigo, estado, codigo2, partes) VALUES (?,?,?,?,?,?)',
                (N, idx, cod, estado, aspecto, p))
con.execute('DELETE FROM inv_ranuras WHERE nombre=?', (N,))
vestir({})
chk(inv.equipo_en_sala(con, N) == ll._EQUIPO_BASICO, 'sin nada puesto: igual que la plantilla')
vestir({2: 12150, 3: 13009, 4: 11004, 5: 18004, 6: 20026, 7: 21042}); ranura(4, 30071, 2, 30071); ranura(5, 30069, 1, 30069)
chk(inv.equipo_en_sala(con, N).hex() == '762fd132fc2a54463a4e3252' + '00' * 20 + '02757575750277757775', 'DESTRUCCION 23:09:45')
con.execute('DELETE FROM inv_ranuras WHERE nombre=?', (N,))
vestir({0: 9001, 2: 12218, 3: 13001, 4: 11002, 5: 19601, 6: 19001, 7: 19501, 8: 18001, 9: 19613, 10: 16015, 11: 20078, 12: 21094})
ranura(2, 30006, 1, 30006); ranura(5, 30015, 2, 31237, (32195, 33125))
e = inv.equipo_en_sala(con, N)
chk(e.hex() == 'ba2fc932fa2a914c394a2d4c51469d4c8f3e6e4e6652' + '00' * 10 + '0236753675043f75057ac37d6581', 'ROPA2 01:44:23 (personaje con ropa)')
ll._EQUIPO_DE = lambda nm: e
for b, txt in ((ll.make_room_state_body('sala', [(N, b'\1\x0b', 1, 0), ('CuentaB02', b'\2\x0b', 2, 0)]), '16/05'),
               (ll.make_room_info_body(N, b'\1\x0b', 1, 0, 0), '16/07')):
    chk(e + bytes.fromhex('00003300') in b and len(b) % 16 == 0, f'{txt} lo lleva en su sitio')
ll._EQUIPO_DE = lambda nm: None
chk(ll._EQUIPO_BASICO in ll.make_room_info_body(N, b'\1\x0b', 1, 0, 0), 'cuenta sin inventario: plantilla de siempre')
print('TODO BIEN' if not fallos else f'FALLOS {fallos}')
sys.exit(bool(fallos))
