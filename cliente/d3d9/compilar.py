#!/usr/bin/env python3
"""compilar — arma nuestro d3d9.dll (modo ventana) desde cliente/d3d9/fuente/.

    python cliente/d3d9/compilar.py           compila y dice si da IGUAL al cliente/d3d9/d3d9.dll del repo
    python cliente/d3d9/compilar.py --igual   lo mismo y sale con 2 si NO da igual (para GitHub)

Hace falta Zig 0.16.0 (https://ziglang.org/download/), el mismo que usa R2beat-2013: en el PATH o en la
variable ZIG. La receta es determinista: el mismo fuente da el mismo archivo, byte a byte.
La salida SE LLAMA d3d9.dll desde el principio: el enlazador escribe ese nombre adentro.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
FUENTE = os.path.join(AQUI, 'fuente')
PUBLICADA = os.path.join(AQUI, 'd3d9.dll')


def main():
    zig = os.environ.get('ZIG') or shutil.which('zig')
    if not zig:
        print('Falta Zig 0.16.0 (en el PATH o en la variable ZIG).')
        return 1
    with tempfile.TemporaryDirectory() as tmp:
        for f in os.listdir(FUENTE):
            shutil.copy(os.path.join(FUENTE, f), tmp)
        r = subprocess.run([zig, 'cc', '-target', 'x86-windows-gnu', '-shared', '-O2', '-s', '-o', 'd3d9.dll',
                            'wolf_d3d9.c', 'd3d9.def', '-luser32', '-lkernel32'], cwd=tmp, capture_output=True, text=True)
        dll = os.path.join(tmp, 'd3d9.dll')
        if r.returncode or not os.path.isfile(dll):
            print('No compilo:\n' + (r.stderr or r.stdout)[-3000:])
            return 1
        if r.stderr.strip():
            print(r.stderr.strip()[-2000:])
        datos = open(dll, 'rb').read()
    nuevo = hashlib.md5(datos).hexdigest()
    viejo = hashlib.md5(open(PUBLICADA, 'rb').read()).hexdigest() if os.path.isfile(PUBLICADA) else None
    if '--igual' in sys.argv:
        print('IGUAL' if nuevo == viejo else f'DISTINTO: el fuente da {nuevo}, el repo tiene {viejo}')
        return 0 if nuevo == viejo else 2
    open(PUBLICADA, 'wb').write(datos)
    print(f'{PUBLICADA}  {len(datos):,} bytes  md5 {nuevo}' + ('  (igual al anterior)' if nuevo == viejo else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
