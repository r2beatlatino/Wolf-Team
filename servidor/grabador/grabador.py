"""Grabador Wolf: graba lo que el juego Wolf Veterano habla con el servidor, para estudiarlo despues.

Ventana sencilla para un amigo que juega online:
  - "Elegir carpeta"   donde se guardan las grabaciones.
  - "Iniciar"          empieza a grabar (sin limite de tiempo).
  - "Detener"          termina y deja un .zip listo para enviar.
  - "Abrir carpeta"    abre la carpeta en el Explorador.

Privacidad: NO guarda el mensaje de inicio de sesion (el primer envio del juego al servidor
principal, 136 bytes, que lleva la contrasena cifrada). No toca el juego ni sus archivos:
solo copia el trafico entre el juego (Wolfteam.bin) y el servidor oficial.
Necesita permisos de administrador (WinDivert).
"""
import json
import os
import re
import sys
import time
import threading
import zipfile
import subprocess
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import transparent_proxy as tp

SERVIDOR = '149.34.50.94'
PUERTOS = {39701: 31001, 39702: 31002, 39704: 31004}
JUEGO = ('wolfteam.bin',)
LOGIN = {39702: 136}          # primer mensaje al servidor principal = inicio de sesion
CONFIG = Path(os.environ.get('APPDATA', Path.home())) / 'GrabadorWolf' / 'config.json'
CARPETA_INICIAL = Path.home() / 'Documents' / 'GrabacionesWolf'


def nombre_seguro(texto):
    """Lo que el usuario escribe ('Destrucción 2') -> 'Destruccion_2' (solo letras, numeros, - y _)."""
    t = texto.strip().translate(str.maketrans('áéíóúÁÉÍÓÚñÑüÜ ', 'aeiouAEIOUnNuU_'))
    t = re.sub(r'[^A-Za-z0-9_-]', '', t)[:32]
    return t or 'grabacion'


def leer_config():
    try:
        return json.loads(CONFIG.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def guardar_config(datos):
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(datos), encoding='utf-8')
    except OSError:
        pass


def comprimir(carpeta):
    """carpeta de la grabacion -> carpeta.zip (al lado). Devuelve la ruta del zip."""
    zip_ruta = carpeta.with_suffix('.zip')
    with zipfile.ZipFile(zip_ruta, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(carpeta.rglob('*')):
            if f.is_file():
                z.write(f, Path(carpeta.name) / f.relative_to(carpeta))
    return zip_ruta


def tamano(n):
    for u in ('B', 'KB', 'MB', 'GB'):
        if n < 1024:
            return f'{n:.0f} {u}' if u == 'B' else f'{n:.1f} {u}'
        n /= 1024
    return f'{n:.1f} TB'


class Ventana:
    def __init__(self, raiz):
        self.raiz = raiz
        self.proxy = None
        self.inicio = None
        cfg = leer_config()
        self.carpeta = Path(cfg.get('carpeta') or CARPETA_INICIAL)

        raiz.title('Grabador Wolf')
        raiz.resizable(False, False)
        marco = ttk.Frame(raiz, padding=14)
        marco.grid()

        ttk.Label(marco, wraplength=420, justify='left', text=(
            'Se graba TODO lo que el juego habla con el servidor (lobby, tienda, inventario, pride, amigos, '
            'salas, partidas). Nombre para la grabación (opcional, ej.: Todo, Destruccion, Tienda):')).grid(row=0, column=0, columnspan=3, sticky='w')
        self.etiqueta = tk.StringVar(value=cfg.get('etiqueta', ''))
        ttk.Entry(marco, textvariable=self.etiqueta, width=46).grid(row=1, column=0, columnspan=3, sticky='we', pady=(2, 10))

        ttk.Label(marco, text='Carpeta donde se guarda:').grid(row=2, column=0, columnspan=3, sticky='w')
        self.txt_carpeta = tk.StringVar(value=str(self.carpeta))
        ttk.Entry(marco, textvariable=self.txt_carpeta, width=46, state='readonly').grid(row=3, column=0, columnspan=2, sticky='we')
        self.b_elegir = ttk.Button(marco, text='Elegir carpeta…', command=self.elegir)
        self.b_elegir.grid(row=3, column=2, padx=(6, 0))

        botones = ttk.Frame(marco)
        botones.grid(row=4, column=0, columnspan=3, pady=12)
        self.b_iniciar = ttk.Button(botones, text='● Iniciar grabación', command=self.iniciar, width=20)
        self.b_iniciar.grid(row=0, column=0, padx=4)
        self.b_detener = ttk.Button(botones, text='■ Detener grabación', command=self.detener, width=20, state='disabled')
        self.b_detener.grid(row=0, column=1, padx=4)
        ttk.Button(botones, text='Abrir carpeta', command=self.abrir).grid(row=0, column=2, padx=4)

        self.estado = tk.StringVar(value='Listo. Pulsa "Iniciar grabación" ANTES de abrir el juego.')
        ttk.Label(marco, textvariable=self.estado, wraplength=420, foreground='#1a5fb4').grid(row=5, column=0, columnspan=3, sticky='w')
        self.detalle = tk.StringVar(value='')
        ttk.Label(marco, textvariable=self.detalle, wraplength=420).grid(row=6, column=0, columnspan=3, sticky='w', pady=(4, 0))
        ttk.Label(marco, foreground='#666', wraplength=420, justify='left', text=(
            'No se guarda tu contraseña. Detén la grabación DESPUÉS de cerrar el juego '
            '(si la detienes con el juego abierto, el juego se desconecta).')).grid(row=7, column=0, columnspan=3, sticky='w', pady=(10, 0))

        raiz.protocol('WM_DELETE_WINDOW', self.cerrar)
        self.tic()

    # ------------------------------------------------------------------ botones
    def elegir(self):
        nueva = filedialog.askdirectory(initialdir=str(self.carpeta), title='Carpeta para las grabaciones')
        if nueva:
            self.carpeta = Path(nueva)
            self.txt_carpeta.set(str(self.carpeta))
            guardar_config({'carpeta': str(self.carpeta), 'etiqueta': self.etiqueta.get()})

    def iniciar(self):
        if self.proxy:
            return
        etiqueta = nombre_seguro(self.etiqueta.get())
        guardar_config({'carpeta': str(self.carpeta), 'etiqueta': self.etiqueta.get()})
        sesion = self.carpeta / f'proxy-game-{time.strftime("%Y%m%d-%H%M%S")}-{etiqueta}'
        try:
            self.carpeta.mkdir(parents=True, exist_ok=True)
            proxy = tp.Proxy(SERVIDOR, PUERTOS, [], sesion, allowed_names=JUEGO, byte_limit=None, redact=LOGIN)
            proxy.start()
            proxy.log('capture_label', label=etiqueta, grabador='GrabadorWolf 1', login_quitado=LOGIN)
        except PermissionError:
            messagebox.showerror('Grabador Wolf', 'Hace falta abrir el grabador como administrador.')
            return
        except Exception as e:
            try:
                proxy.close()
            except Exception:
                pass
            messagebox.showerror('Grabador Wolf', f'No se pudo iniciar la grabación:\n{e}')
            return
        self.proxy, self.inicio = proxy, time.monotonic()
        self.b_iniciar.config(state='disabled')
        self.b_detener.config(state='normal')
        self.b_elegir.config(state='disabled')
        self.estado.set('● GRABANDO. Ahora abre el juego y juega normal.')

    def detener(self):
        if not self.proxy:
            return
        proxy, self.proxy = self.proxy, None
        self.estado.set('Deteniendo y comprimiendo…')
        self.b_detener.config(state='disabled')

        def fin():
            error = ''
            try:
                proxy.close()
                zip_ruta = comprimir(proxy.session)
                texto = f'Listo. Envía este archivo:\n{zip_ruta}'
            except Exception as e:
                texto, error = 'La grabación quedó guardada, pero no se pudo comprimir.', str(e)
            self.raiz.after(0, self.terminado, texto, error)
        threading.Thread(target=fin, daemon=True).start()

    def terminado(self, texto, error):
        self.estado.set(texto + (f'\n({error})' if error else ''))
        self.b_iniciar.config(state='normal')
        self.b_elegir.config(state='normal')
        self.inicio = None

    def abrir(self):
        self.carpeta.mkdir(parents=True, exist_ok=True)
        subprocess.Popen(['explorer', str(self.carpeta)])

    def cerrar(self):
        if self.proxy:
            if not messagebox.askyesno('Grabador Wolf', 'Se está grabando. ¿Detener la grabación y salir?'):
                return
            proxy, self.proxy = self.proxy, None
            proxy.close()
            try:
                comprimir(proxy.session)
            except Exception:
                pass
        self.raiz.destroy()

    # ------------------------------------------------------------------ estado
    def tic(self):
        p = self.proxy
        if p and self.inicio is not None:
            seg = int(time.monotonic() - self.inicio)
            archivo = p.session / 'private-streams.jsonl'
            peso = archivo.stat().st_size if archivo.exists() else 0
            with p.lock:
                conexiones = len(p.flows)
            self.detalle.set(f'Tiempo: {seg // 3600:d}:{seg // 60 % 60:02d}:{seg % 60:02d}   ·   '
                             f'Conexiones del juego: {conexiones}   ·   Tamaño: {tamano(peso)}')
            if p.stop.is_set() and p.errors:
                self.estado.set('Se detuvo por un error: ' + p.errors[-1])
                self.detener()
        self.raiz.after(1000, self.tic)


def main():
    raiz = tk.Tk()
    Ventana(raiz)
    raiz.mainloop()


if __name__ == '__main__':
    main()
