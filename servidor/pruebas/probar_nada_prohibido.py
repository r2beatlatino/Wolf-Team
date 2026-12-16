#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""probar_nada_prohibido: que no se cuele al repo nada que no puede estar (ver CONTRIBUIR.md).

    python pruebas/probar_nada_prohibido.py            (los archivos que sigue git)
    python pruebas/probar_nada_prohibido.py --resumen  (solo cuantos hay por motivo)

Lo prohibido:
  · archivos del cliente del juego: wolf.xfs, .exe, .dll, texturas .dtx, iconos .png sacados de ahi;
  · datos del servidor y de partidas reales: bases (.db), capturas (.jsonl, .pcapng), la semilla del
    cifrado (*seed*.bin), ejemplos con datos reales (protocolo/*_ejemplos.json);
  · datos personales en el texto: emails, rutas con el usuario de Windows, IPs publicas, hash o claves.

Con su reves: antes de mirar el repo se comprueba que el detector SI caza cada cosa prohibida.
Termina con «→ TODO BIEN» o con la lista de problemas (y codigo de salida 1).
"""
import os
import re
import subprocess
import sys
import tempfile

RAIZ = subprocess.run(['git', 'rev-parse', '--show-toplevel'], capture_output=True, text=True,
                      cwd=os.path.dirname(os.path.abspath(__file__))).stdout.strip()

BINARIOS_PERMITIDOS = {'cliente/d3d9/d3d9.dll'}   # nuestro dll: sale de cliente/d3d9/fuente (GitHub lo comprueba)
TIPOS = ('.xfs', '.exe', '.dll', '.sys', '.dtx', '.png', '.jpg', '.jpeg', '.bmp', '.db', '.db-wal', '.db-shm',
         '.sqlite', '.bin', '.dat', '.pak', '.jsonl', '.pcapng', '.etl', '.pkl', '.zip', '.rar', '.7z', '.key', '.pem')
NOMBRES = re.compile(r'(?:^|/)(?:cuentas_local\.db|[^/]*seed[^/]*\.bin|[^/]*_ejemplos\.json)$', re.I)
# Tablas sacadas del cliente (wolf.xfs): nombres, paquetes, tienda. Deben generarse desde el juego de cada uno.
DEL_CLIENTE = re.compile(r'datos_estaticos/(?:articulos|paquetes|mejoras_armas|tienda_completa|tienda_pestanas)\.json$')
# IPs que SI pueden aparecer: locales, la de documentacion (192.0.2.x), el server original del juego (lo que
# redirige launcher.py) y numeros de version con forma de IP.
IPS_CONOCIDAS = {'127.0.0.1', '0.0.0.0', '192.0.2.1', '149.34.50.94', '1.1.0.1', '1.0.0.0', '8.8.8.8', '1.1.1.1'}
IP = re.compile(r'(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?![\d.])')
TEXTO = [
    ('un email', re.compile(r'[\w.+-]+@(?:gmail|hotmail|outlook|yahoo|live|icloud|proton(?:mail)?)\.\w+', re.I)),
    ('una ruta con usuario de Windows', re.compile(r'(?i)[A-Z]:[\\/]+Users[\\/]+(?!<|USUARIO|tu_usuario)[^\\/\s"\'`]+')),
    ('una ruta de Git Bash con usuario', re.compile(r'/[cd]/Users/[^/\s]+', re.I)),
    ('una clave privada', re.compile(r'BEGIN [A-Z ]*PRIVATE KEY')),
]


def privada(ip):
    a, b = int(ip[0]), int(ip[1])
    return a in (10, 127) or (a, b, int(ip[2])) == (192, 0, 2) or (a == 192 and b == 168) or (a == 172 and 16 <= b <= 31)


def problemas(raiz, archivos):
    malos = []
    for rel in archivos:
        ruta = os.path.join(raiz, *rel.split('/'))
        if rel in BINARIOS_PERMITIDOS or not os.path.isfile(ruta):
            continue
        if rel.lower().endswith(TIPOS) or NOMBRES.search(rel) or DEL_CLIENTE.search(rel):
            malos.append((rel, 'ese archivo no puede ir al repo'))
            continue
        try:
            texto = open(ruta, encoding='utf-8', errors='ignore').read()
        except OSError:
            continue
        for nombre, rx in TEXTO:
            if rx.search(texto):
                malos.append((rel, 'tiene ' + nombre))
        for m in IP.finditer(texto):
            ip = m.groups()
            if all(0 <= int(x) <= 255 for x in ip) and m.group(0) not in IPS_CONOCIDAS and not privada(ip):
                malos.append((rel, 'tiene una IP publica (' + m.group(0) + ')'))
                break
    return malos


def reves():
    """El detector TIENE que cazar cada cosa prohibida; si no, la prueba no sirve."""
    casos = {'wolf.xfs': b'x', 'datos/cuentas_local.db': b'x', 'cap/private-streams.jsonl': b'{}',
             'ctx-type3-seed.bin': b'x', 'protocolo/x_ejemplos.json': b'{}', 'iconos/1.png': b'x',
             # (armados por partes para que este mismo archivo no los contenga y no se denuncie a si mismo)
             'a.md': ('escribime a alguien' + '@' + 'hotmail.com').encode(),
             'b.py': ('P = "C:' + '\\Users\\Pepe\\juego"').encode(),
             'c.txt': ('server 45.33' + '.12.9 puerto 39702').encode(), 'datos_estaticos/paquetes.json': b'{}'}
    limpio = {'d.py': b'HOST = "127.0.0.1"  # la red local 192.168.1.5'}
    with tempfile.TemporaryDirectory() as t:
        for rel, dat in {**casos, **limpio}.items():
            p = os.path.join(t, *rel.split('/'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, 'wb').write(dat)
        cazados = {r for r, _ in problemas(t, list(casos) + list(limpio))}
    falta = set(casos) - cazados
    sobra = cazados & set(limpio)
    if falta or sobra:
        print('El detector esta roto. No caza:', sorted(falta), '| caza de mas:', sorted(sobra))
        sys.exit(2)


def pruebas_sin_base_temporal(raiz):
    """Cada test_*.py usa una base temporal. Sin eso escribe cuentas y partidas en la base real (paso el 15/12)."""
    d = os.path.join(raiz, 'servidor', 'pruebas')
    return [('servidor/pruebas/' + n, 'no usa base temporal (falta "import _base_temporal")')
            for n in sorted(os.listdir(d)) if n.startswith('test_') and n.endswith('.py') and n != 'test_pride2_part.py'
            and not re.search(r"^import _base_temporal|os\.environ\['WV_CUENTAS_DB'\]\s*=",
                              open(os.path.join(d, n), encoding='utf-8').read(), re.M)]


def main():
    reves()
    archivos = subprocess.run(['git', 'ls-files', '-z'], capture_output=True, cwd=RAIZ).stdout.decode('utf-8').split('\0')
    malos = problemas(RAIZ, [a for a in archivos if a]) + pruebas_sin_base_temporal(RAIZ)
    if not malos:
        print('→ TODO BIEN (', len(archivos) - 1, 'archivos revisados )')
        return
    if '--resumen' in sys.argv:
        from collections import Counter
        for motivo, n in Counter(m for _, m in malos).most_common():
            print(f'{n:4} {motivo}')
    else:
        for rel, motivo in malos:
            print(f'  {rel}: {motivo}')
    print(f'→ {len(malos)} PROBLEMAS')
    sys.exit(1)


if __name__ == '__main__':
    main()
