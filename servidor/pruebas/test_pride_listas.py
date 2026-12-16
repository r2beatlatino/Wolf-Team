"""Pride junto al jugador en 15/03 (lobby), 16/05 (sala) y 16/07 (ficha). Formato real (GUION):
tras el nick 15/03 lleva [Lu nombre_pride]; 16/05/16/07 [Lu nombre_pride][La marca]."""
import sys, importlib.util, os, tempfile
os.environ['WV_CUENTAS_DB'] = os.path.join(tempfile.mkdtemp(), 'pl.db')
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
res = []
def check(n, ok, det=''): res.append(ok); print(('OK   ' if ok else 'FALLA'), n, '' if ok else det)
sin = ll.make_room_state_body('sala', [('CuentaA01', b'\x01\x0b', 1, 0)]); sin7 = ll.make_room_info_body('CuentaA01', b'\x01\x0b', 1, 0, 0)
sin3 = ll.make_player_list_body_multi([('CuentaA01', b'\x01\x0b')])
ll._PRIDE_DE = lambda nm: ('FULL', '803803427906', 1254) if nm == 'CuentaA01' else None
con = ll.make_room_state_body('sala', [('CuentaA01', b'\x01\x0b', 1, 0), ('CuentaB02', b'\x02\x0b', 2, 0)])
nick = bytes([18]) + 'CuentaA01'.encode('utf-16-le')
real_tras_nick = bytes.fromhex('08460055004c004c000c383033383033343237393036')   # ejemplo real GUION
check('16/05: tras el nick va [FULL][803803427906] como el real', (nick + real_tras_nick) in con)
nick_f = bytes([18]) + 'CuentaB02'.encode('utf-16-le')
check('16/05: el que no tiene pride lleva 00 00', (nick_f + b'\x00\x00') in con)
c7 = ll.make_room_info_body('CuentaA01', b'\x01\x0b', 1, 0, 0)
check('16/07: tras el nick va el pride y la marca', (nick + real_tras_nick) in c7)
check('16/07: crece exactamente lo que ocupa el pride', len(c7.rstrip(b'\x00')) - len(sin7.rstrip(b'\x00')) == len(real_tras_nick) - 2)
c3 = ll.make_player_list_body_multi([('CuentaA01', b'\x01\x0b'), ('CuentaB02', b'\x02\x0b')])
def leer_1503(b):
    """Los mismos pasos que el cliente (cshell+0x224c40): cuenta, nivel, numero de marca, pride y marca."""
    o, out = 3, []
    def tira():
        nonlocal o
        n = b[o]; t = b[o + 1:o + 1 + n]; o += 1 + n; return t
    for _ in range(b[2]):
        nivel, num = b[o + 5], int.from_bytes(b[o + 10:o + 14], 'little'); o += 14
        cu = tira().decode(); tira(); pr = tira().decode('utf-16-le'); ma = tira().decode(); o += 5
        out.append((cu, nivel, num, pr, ma))
    return out, b[o:]
l3, resto = leer_1503(c3)
check('15/03: marca y numero del que tiene pride, nada en el otro', [x[:1] + x[2:] for x in l3] ==
      [('CuentaA01', 1254, 'FULL', '803803427906'), ('CuentaB02', 0, '', '')] and not any(resto), l3)
c3 = ll.make_player_list_body_multi([('CuentaB02', b'\x02\x0b'), ('CuentaA01', b'\x01\x0b')])
check('15/03: igual si va segundo en la lista', [x[2] for x in leer_1503(c3)[0]] == [0, 1254], leer_1503(c3))
n4 = (1254).to_bytes(4, 'little')
check('16/05 y 16/07: numero de marca justo antes de la cuenta (real 23 21:03)', n4 + b'\x09CuentaA01' in con and c7[23:27] == n4)
ll._PRIDE_DE = None
check('sin pride: 16/05 igual que antes', ll.make_room_state_body('sala', [('CuentaA01', b'\x01\x0b', 1, 0)]) == sin)
check('sin pride: 16/07 y 15/03 igual que antes', ll.make_room_info_body('CuentaA01', b'\x01\x0b', 1, 0, 0) == sin7 and ll.make_player_list_body_multi([('CuentaA01', b'\x01\x0b')]) == sin3)
print('RESULTADO:', f'OK - pride en listas ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
