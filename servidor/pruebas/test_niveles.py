"""Niveles por experiencia (tabla oficial de Softnyx en los 67 rangos del Veterano) y nivel de cada jugador
en las listas (15/03, 16/05, 16/07).   python pruebas/test_niveles.py"""
import _base_temporal  # base de cuentas temporal (nunca la real)
import os
import sys

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WV)
import cuentas_db as c
import local_lobby as ll

fallos = 0


def chk(ok, que):
    global fallos
    print(('OK   ' if ok else 'MAL  ') + que)
    fallos += not ok


chk(len(c.EXP_RANGO) == 57 and c.EXP_RANGO[0] == 0 and c.EXP_RANGO[-1] == 13_075_000, 'tabla 0..56: Recluta 0 ... Coronel Top 13.075.000')
chk(all(a < b for a, b in zip(c.EXP_RANGO, c.EXP_RANGO[1:])), 'la tabla siempre sube')
chk((c.nivel_por_exp(0), c.nivel_por_exp(1999), c.nivel_por_exp(2000)) == (0, 0, 1), 'Recluta hasta 1.999; 2.000 = Soldado Junior')
chk(c.nivel_por_exp(47_500) == 14 and c.nivel_por_exp(1_000_000) == 33, 'Sargento 47.500; 1.000.000 = Subteniente Junior (33)')
chk(c.nivel_por_exp(29_999_999) == 56 and c.nivel_por_exp(30_000_000) == 57, 'general desde 30.000.000')
r = c.niveles_con_ranking([('a', 31e6), ('b', 35e6), ('c', 40e6), ('d', 1e6), ('e', 60e6)])
chk(r == {'a': 57, 'b': 59, 'c': 61, 'd': 33, 'e': 66}, '3 generales: el 1o = 61, el 2o = 59, el 3o = 57; Superior 1o = 66')
import collections
cien = collections.Counter(c.niveles_con_ranking([(f'g{i}', 30e6 + i) for i in range(100)]).values())
chk(sorted(cien.items()) == [(57, 40), (58, 25), (59, 20), (60, 10), (61, 5)], '100 generales: 5 / 10 / 20 / 25 / 40 (porcentajes oficiales)')
chk(c.niveles_con_ranking([('x', 31e6)] + [(f'g{i}', 40e6 + i) for i in range(30)])['x'] == 57,
    'reves: sin plaza libre se queda en General de Brigada (57)')
chk(not c.niveles_activos() and c.nivel_inicio() == 0x3d, 'pruebas y grabaciones: niveles apagados, todos 61 como el Veterano')
os.environ['WV_NIVELES'] = '1'
chk(c.niveles_activos(), 'launcher: niveles por experiencia encendidos')
os.environ.pop('WV_NIVELES', None)
os.environ.pop('WV_EXP_INICIO', None)
chk(c.exp_inicio() == c.EXP_INICIAL, 'pruebas y grabaciones: cuenta nueva con 1.000.000 (como el Veterano)')
os.environ['WV_EXP_INICIO'] = '0'
chk(c.exp_inicio() == 0, 'servidor de verdad (launcher): cuenta nueva = Recluta')
os.environ.pop('WV_EXP_INICIO', None)

# comandos de prueba: poner_experiencia recalcula el nivel
import tempfile
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    os.environ['WV_NIVELES'] = '1'
    db = c.Cuentas(os.path.join(t, 'n.db'))
    chk(db.poner_experiencia('cuentaA', c.exp_para_nivel(40)) == 40, 'poner la experiencia del nivel 40 -> Teniente Top (40)')
    chk(db.poner_experiencia('cuentaA', 47_499) == 13, 'reves: 47.499 se queda en Sargento Junior (13)')
    chk(db.poner_experiencia('cuentaA', 31_000_000) == 61, 'unico general -> General de la Armada (61)')
    cu = db.cuenta('cuentaA'); perfil = c.make_profile_body(bytes(128), cu)
    import struct as _s
    chk(_s.unpack_from('<I', perfil, 42)[0] == 31_000_000 and _s.unpack_from('<I', perfil, 46)[0] == c.EXP_SUPERIOR,
        'perfil: [42] = GP (barra) y [46] = siguiente rango (50.000.000 para un general)')
    db.poner_experiencia('cuentaA', 2_000)
    perfil = c.make_profile_body(bytes(128), db.cuenta('cuentaA'))
    chk(perfil[51] == 1 and _s.unpack_from('<I', perfil, 46)[0] == 2_500, 'GP 2.000 = Soldado Junior; siguiente 2.500 (Soldado)')
    chk(len(c.RANGOS) == 67 and c.RANGOS[33] == 'Subteniente Junior', 'nombres de los 67 rangos')
    db.db.close()
    os.environ.pop('WV_NIVELES', None)

# nivel en las listas: va despues del ID
ll._NIVEL = lambda nm: {'cuentaA': 7, 'cuentaB': 61}.get(nm, 0x3d)
lst = ll.make_player_list_body_multi([('cuentaA', b'\x01\x0b'), ('cuentaB', b'\x02\x0b')])
chk(lst[8] == 7, '15/03: nivel del primero en la cabecera [8]')
k = lst.find(b'\x02\x0b\x00\x00')
chk(k > 0 and lst[k + 4] == 61, '15/03: nivel del segundo despues de su ID')
info = ll.make_room_info_body('cuentaA', b'\x01\x0b')
chk(info[18] == 7, '16/07: nivel en [18]')
chk(ll._slot_block(1, 0, b'\x01\x0b', 7)[7] == 7 and ll._slot_block(1, 0, b'\x01\x0b')[7] == 0x3d,
    '16/05: nivel tras el ID; sin dato, 61 como las grabaciones')
ll._NIVEL = None

print('RESULTADO:', 'OK - niveles' if not fallos else f'{fallos} FALLOS')
sys.exit(1 if fallos else 0)
