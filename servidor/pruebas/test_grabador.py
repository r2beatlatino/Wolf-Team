"""Grabador Wolf (grabador/grabador.py): que NO guarde el inicio de sesion y que lo demas se siga leyendo.

En todas las grabaciones online (18 al 20/11) el primer envio del juego al servidor principal (39702) mide
136 bytes y es el 13/00 (inicio de sesion, con la contrasena cifrada). El grabador quita esos 136 bytes.
Esta prueba repite una grabacion real trozo a trozo con ese recorte y comprueba:
  - que ya no queda ningun 13/00,
  - que todos los demas mensajes se siguen descifrando igual.
    python pruebas/test_grabador.py
"""
import _base_temporal  # base de cuentas temporal (nunca la real)
import glob
import json
import os
import sys
import tempfile
from pathlib import Path

WV = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WV)
sys.path.insert(0, os.path.join(WV, 'grabador'))
import transparent_proxy as tp
import grabador

fallos = 0


def chk(ok, que):
    global fallos
    print('✅' if ok else '❌', que)
    fallos += 0 if ok else 1


# 1) partir: cuanto se quita de cada trozo
chk(tp.partir(0, b'x' * 136, 136) == (136, b''), 'trozo justo de 136: se quita entero')
chk(tp.partir(0, b'x' * 200, 136) == (136, b'x' * 64), 'trozo de 200: se quitan 136 y quedan 64')
chk(tp.partir(100, b'x' * 50, 136) == (36, b'x' * 14), 'login partido en dos trozos: se quita lo que falta')
chk(tp.partir(136, b'abc', 136) == (0, b'abc'), 'despues del login no se quita nada')
chk(tp.partir(0, b'abc', 0) == (0, b'abc'), 'otro puerto (sin recorte): se guarda todo')

# 2) nombres de carpeta seguros
chk(grabador.nombre_seguro('Destrucción 2') == 'Destruccion_2', 'etiqueta con tilde y espacio')
chk(grabador.nombre_seguro('../../x') == 'x', 'etiqueta sin rutas')
chk(grabador.nombre_seguro('') == 'grabacion', 'etiqueta vacia')

# 3) grabacion real con el recorte
caps = sorted(glob.glob(os.path.join(WV, 'proxy-game-*', 'private-streams.jsonl')))
caps = [c for c in caps if 'PERFILES' in c] or caps[-1:]
if not caps:
    print('⬜ no hay grabaciones locales para la prueba 3 (no van en git)')
else:
    sys.path.insert(0, os.path.join(WV, 'broker'))
    import type3_cipher as t3

    def mensajes(trozos):
        buf, out = b'', []
        for t in trozos:
            buf += t
            while len(buf) >= 8:
                m = t3.decrypt_message(buf)
                if not m or m['total'] > len(buf):
                    break
                if not m['checksum_ok']:
                    return out, False
                out.append((m['header'][2], m['header'][1], m['body']))
                buf = buf[m['total']:]
        return out, True

    filas = [json.loads(l) for l in open(caps[0], encoding='utf-8', errors='ignore')]
    flujos = [r for r in filas if r.get('kind') == 'flow' and r['server_port'] == 39702]
    for fl in flujos:
        datos = [bytes.fromhex(r['hex']) for r in filas if r.get('kind') == 'data' and r['session'] == fl['session']
                 and r['direction'] == 'client_to_server']
        antes, ok1 = mensajes(datos)
        recortados, off = [], 0
        for d in datos:
            _, resto = tp.partir(off, d, grabador.LOGIN[39702])
            recortados.append(resto)
            off += len(d)
        despues, ok2 = mensajes(recortados)
        chk(antes[0][:2] == (0x13, 0x00), f'{Path(caps[0]).parent.name}: el original empieza con el login 13/00')
        chk(ok2 and not any(m[:2] == (0x13, 0x00) for m in despues), 'con el recorte ya no hay ningun 13/00')
        chk(despues == antes[1:], f'los otros {len(despues)} mensajes se leen igual')

# 4) comprimir deja un zip con la carpeta dentro
with tempfile.TemporaryDirectory() as tmp:
    carpeta = Path(tmp) / 'proxy-game-prueba'
    carpeta.mkdir()
    (carpeta / 'private-streams.jsonl').write_text('{}\n')
    z = grabador.comprimir(carpeta)
    import zipfile
    chk(zipfile.ZipFile(z).namelist() == ['proxy-game-prueba/private-streams.jsonl'], 'el zip trae la grabacion')

print('FALLOS', fallos)
sys.exit(1 if fallos else 0)
