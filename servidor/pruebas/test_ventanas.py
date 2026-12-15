"""Lugar de las ventanas de jugar.py: 4 cuentas abiertas seguidas van dos arriba y dos abajo, sin encimarse,
aunque las ventanas anteriores todavia no existan. No abre ningun juego."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import jugar
jugar.u32 = type('U', (), {'GetSystemMetrics': staticmethod(lambda i: (1920, 1080)[i])})()
jugar.ventana_de = lambda pid: None                   # ninguna ventana existe todavia
cfg = {'tamano': [640, 480]}; pids = []; pos = []; res = []
def check(n, ok, d=''):
    res.append(ok); print('OK   ' if ok else 'FALLA', n, d)
for pid in (101, 102, 103, 104):
    xy = jugar.lugar(jugar.hueco_libre(cfg, pids), 640, 480)
    jugar._RESERVADOS[pid] = (*xy, time.time()); pids.append(pid); pos.append(xy)
check('cuatro lugares distintos', len(set(pos)) == 4, pos)
check('dos arriba y dos abajo', len({y for _x, y in pos}) == 2 and len({x for x, _y in pos}) == 2)
check('entran en 1920x1080', all(x + 646 <= 1920 and y + 509 <= 1080 for x, y in pos))
check('no se enciman', all(abs(a[0] - b[0]) >= 646 or abs(a[1] - b[1]) >= 509 for a in pos for b in pos if a != b))
pids.remove(102)
check('si se cierra una, la nueva va a su hueco', jugar.lugar(jugar.hueco_libre(cfg, pids), 640, 480) == pos[1])
jugar._RESERVADOS.clear()                              # el usuario movio las dos de la derecha (15/12)
for pid, xy in zip((101, 102, 104), ((10, 10), (1230, 4), (1224, 526))):
    jugar._RESERVADOS[pid] = (*xy, time.time())
check('con ventanas movidas, va donde no tapa a ninguna', jugar.hueco_libre(cfg, [101, 102, 104]) == 2)
print('RESULTADO:', 'OK - ventanas' if all(res) else 'revisar', f'({sum(res)}/{len(res)})')
