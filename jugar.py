"""JUGAR: abre el juego con una cuenta del servidor local, sin usuario ni contraseña, y las que quieras a la vez.

    python jugar.py                      ventana: estado del servidor, un boton "Jugar" por cuenta
    python jugar.py CuentaA01 CuentaB02  abre esas cuentas directo (sin ventana)

Como funciona (medido el 14/12):
  - El lanzador del Veterano abre  Wolfteam.bin {usuario} {contrasena} {canal}  (ver WolfVeterano.json de tu
    juego). El servidor LOCAL no comprueba la contrasena: aqui va un dato fijo y no se pide nada.
  - Una sola copia por PC: el juego crea el mutex "SoftnyxWolfTeam.gme". Apenas aparece, este programa lo
    cierra dentro del juego (DuplicateHandle con DUPLICATE_CLOSE_SOURCE), y se puede abrir otra cuenta.
  - El servidor local lo levanta servidor/launcher.py (pide permiso de administrador por WinDivert).
  - El d3d9.dll del Veterano ("wvmira") NO hace falta en local: por defecto se aparta (d3d9.dll ->
    d3d9.dll.veterano) antes de abrir el juego. Trae antitrampas que avisa a su web; lo que hace esta anotado en
    documentacion/d3d9_del_veterano.md.
  - Modo ventana 800x600 (opcional, apagado por defecto): el juego no lo tiene; lo da ese dll con
    [Pantalla] SinBordes=1 en wvmira.ini. Con la casilla, el dll vuelve a su lugar y cada ventana se acomoda
    en fila, con marco. Sin modo ventana, la segunda copia no puede crear su video (la primera ocupa la pantalla).
Lo que cada uno configura (carpeta del juego, cuentas extra) se guarda en datos/jugar.json (no va al repo).
"""
import ctypes as C
import ctypes.wintypes as W
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time

RAIZ = os.path.dirname(os.path.abspath(__file__))
SERVIDOR = os.path.join(RAIZ, 'servidor')
CONFIG = os.path.join(RAIZ, 'datos', 'jugar.json')
BASE = os.environ.get('WV_CUENTAS_DB') or os.path.join(SERVIDOR, 'datos', 'cuentas_local.db')
JUEGO_DEFECTO = os.environ.get('WV_JUEGO') or os.path.join(os.path.expanduser('~'), 'Desktop', 'wolfteam veterano', 'WolfVeterano')
EXE = 'Wolfteam.bin'
MUTEX = 'SoftnyxWolfTeam.gme'
CONTRASENA = 'local'          # el servidor local no la comprueba
CANAL = '1'
GRABACION_DEFECTO = 'proxy-game-20261117-123605-A1'


# ----------------------------------------------------------------- configuracion
def leer_config():
    try:
        with open(CONFIG, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def guardar_config(cfg):
    try:
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        with open(CONFIG, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, indent=1, ensure_ascii=False)
    except OSError:
        pass


def carpeta_juego(cfg):
    return cfg.get('juego') or JUEGO_DEFECTO


def cuentas(cfg):
    """Las de la base local (las que ya jugaron) y las que agregaste a mano."""
    nombres = []
    try:
        con = sqlite3.connect(f'file:{BASE}?mode=ro', uri=True)
        nombres = [r[0] for r in con.execute('SELECT nombre FROM cuentas ORDER BY partidas DESC, nombre')]
        con.close()
    except sqlite3.Error:
        pass
    for n in cfg.get('cuentas_extra', []):
        if n not in nombres:
            nombres.append(n)
    return nombres


# ----------------------------------------------------------------- servidor local
def servidor_arriba():
    try:
        with socket.create_connection(('127.0.0.1', 39701), timeout=0.5):
            return True
    except OSError:
        return False


def levantar_servidor(grabacion=None):
    """servidor/launcher.py sin juego (pide permiso de administrador: WinDivert)."""
    args = f'launcher.py --no-game --all-processes --seconds 86400 --capture {grabacion or GRABACION_DEFECTO}'
    r = C.windll.shell32.ShellExecuteW(None, 'runas', sys.executable, args, SERVIDOR, 1)
    return r > 32


# ----------------------------------------------------------------- mutex (varias copias)
ntdll = C.WinDLL('ntdll')
k32 = C.WinDLL('kernel32', use_last_error=True)
k32.OpenProcess.restype = C.c_void_p
k32.GetCurrentProcess.restype = C.c_void_p
k32.DuplicateHandle.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p, C.POINTER(C.c_void_p), W.DWORD, W.BOOL, W.DWORD]
k32.CloseHandle.argtypes = [C.c_void_p]
ntdll.NtQueryObject.argtypes = [C.c_void_p, W.ULONG, C.c_void_p, W.ULONG, C.POINTER(W.ULONG)]


class _Handle(C.Structure):
    _fields_ = [('Object', C.c_void_p), ('UniqueProcessId', C.c_size_t), ('HandleValue', C.c_size_t),
                ('GrantedAccess', W.ULONG), ('CreatorBackTraceIndex', W.USHORT), ('ObjectTypeIndex', W.USHORT),
                ('HandleAttributes', W.ULONG), ('Reserved', W.ULONG)]


class _Texto(C.Structure):
    _fields_ = [('Length', W.USHORT), ('MaximumLength', W.USHORT), ('Buffer', C.c_wchar_p)]


def _handles(pid):
    n = 0x100000
    while True:
        buf = C.create_string_buffer(n); ret = W.ULONG()
        st = ntdll.NtQuerySystemInformation(64, buf, n, C.byref(ret)) & 0xffffffff   # SystemExtendedHandleInformation
        if st == 0xC0000004 and n < 0x10000000:
            n *= 2; continue
        if st:
            return []
        cnt = C.c_size_t.from_buffer(buf, 0).value
        return [e for e in (_Handle * cnt).from_buffer(buf, 2 * C.sizeof(C.c_size_t)) if e.UniqueProcessId == pid]


def _nombre(h, clase):
    buf = C.create_string_buffer(0x1000); ret = W.ULONG()
    if ntdll.NtQueryObject(h, clase, buf, 0x1000, C.byref(ret)) & 0xffffffff:
        return None
    t = _Texto.from_buffer(buf)
    return C.wstring_at(t.Buffer, t.Length // 2) if t.Buffer else ''


def cerrar_mutex(pid):
    """Cierra el mutex de una sola copia dentro del juego `pid`. Devuelve cuantos cerro."""
    hp = k32.OpenProcess(0x0040, False, pid)          # PROCESS_DUP_HANDLE
    if not hp:
        return 0
    cur = k32.GetCurrentProcess(); n = 0
    try:
        for e in _handles(pid):
            dup = C.c_void_p()
            if not k32.DuplicateHandle(hp, C.c_void_p(e.HandleValue), cur, C.byref(dup), 0, False, 2):
                continue
            es = _nombre(dup, 2) == 'Mutant' and (_nombre(dup, 1) or '').endswith(MUTEX)
            k32.CloseHandle(dup)
            if es and k32.DuplicateHandle(hp, C.c_void_p(e.HandleValue), None, None, 0, False, 1):
                n += 1                                     # DUPLICATE_CLOSE_SOURCE
    finally:
        k32.CloseHandle(hp)
    return n


def juegos_abiertos():
    out = subprocess.run(['tasklist', '/FI', f'IMAGENAME eq {EXE}', '/FO', 'CSV', '/NH'], capture_output=True,
                         text=True, creationflags=0x08000000).stdout
    return [int(l.split('","')[1]) for l in out.splitlines() if l.startswith(f'"{EXE}')]


# ----------------------------------------------------------------- modo ventana
u32 = C.WinDLL('user32')
try:
    u32.SetProcessDPIAware()
except (AttributeError, OSError):
    pass


def dll_veterano(juego, usar):
    """Pone (usar=True) o aparta (usar=False) el d3d9.dll del Veterano. Solo toca ese dll (lleva 'wvmira')."""
    dll, aparte = os.path.join(juego, 'd3d9.dll'), os.path.join(juego, 'd3d9.dll.veterano')
    try:
        if usar:
            if os.path.exists(aparte) and not os.path.exists(dll):
                os.replace(aparte, dll)
            return os.path.exists(dll)
        if os.path.exists(dll):
            with open(dll, 'rb') as f:
                es_del_veterano = b'wvmira' in f.read()
            if es_del_veterano:
                os.replace(dll, aparte)                # si el lanzador del Veterano lo volvio a bajar, queda el nuevo
        return True
    except OSError:
        return False


def poner_sin_bordes(juego, activo):
    """[Pantalla] SinBordes=1/0 en wvmira.ini del juego (guarda una copia del original en datos/)."""
    ini = os.path.join(juego, 'wvmira.ini')
    if not os.path.isfile(ini):
        return False
    copia = os.path.join(RAIZ, 'datos', 'wvmira.original.ini')
    if not os.path.exists(copia):
        try:
            os.makedirs(os.path.dirname(copia), exist_ok=True)
            with open(ini, 'rb') as a, open(copia, 'wb') as b:
                b.write(a.read())
        except OSError:
            pass
    with open(ini, encoding='latin-1') as f:
        lineas = f.read().splitlines()
    valor = f'SinBordes={1 if activo else 0}'
    sec = next((i for i, l in enumerate(lineas) if l.strip().lower() == '[pantalla]'), None)
    if sec is None:
        lineas += ['', '[Pantalla]', valor]
    else:
        fin = next((i for i in range(sec + 1, len(lineas)) if lineas[i].strip().startswith('[')), len(lineas))
        k = next((i for i in range(sec + 1, fin) if lineas[i].split('=')[0].strip().lower() == 'sinbordes'), None)
        if k is None:
            lineas.insert(sec + 1, valor)
        else:
            lineas[k] = valor
    with open(ini, 'w', encoding='latin-1', newline='\r\n') as f:
        f.write('\n'.join(lineas) + '\n')
    return True


def ventana_de(pid):
    """La ventana principal del juego (clase 'Softnyx') del proceso `pid`, o None."""
    res = []

    @C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def cb(h, _):
        p = W.DWORD(); u32.GetWindowThreadProcessId(h, C.byref(p))
        if p.value == pid and u32.IsWindowVisible(h):
            cl = C.create_unicode_buffer(64); u32.GetClassNameW(h, cl, 64)
            if cl.value == 'Softnyx':
                res.append(h)
        return True
    u32.EnumWindows(cb, 0)
    return res[0] if res else None


def lugar(n, ancho, alto):
    """Posicion de la ventana numero n: en fila, y si no entran, en la fila de abajo."""
    pantalla = u32.GetSystemMetrics(0)
    por_fila = max(1, (pantalla - 20) // (ancho + 20))
    return 20 + (n % por_fila) * (ancho + 20), 40 + (n // por_fila) * (alto + 40)


MARCO = 0x00C00000 | 0x00080000 | 0x00020000        # WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX
u32.GetWindowLongW.restype = C.c_long
u32.SetWindowLongW.argtypes = [W.HWND, C.c_int, C.c_long]
u32.AdjustWindowRectEx.argtypes = [C.POINTER(W.RECT), W.DWORD, W.BOOL, W.DWORD]


def ajustar(h, n, ancho, alto, marco=True, mover=False):
    """Area de juego de ancho x alto (con barra de titulo si marco=True). El d3d9.dll del Veterano deja la
    ventana sin bordes y la agranda al cambiar de pantalla: esto la devuelve. Sin mover=True respeta donde
    la dejaste."""
    if not h or u32.IsIconic(h):
        return
    estilo = u32.GetWindowLongW(h, -16) & 0xffffffff
    quiere = (estilo | MARCO) if marco else (estilo & ~MARCO)
    if quiere != estilo:
        u32.SetWindowLongW(h, -16, C.c_long(quiere if quiere < 2**31 else quiere - 2**32).value)
    cli = W.RECT(); u32.GetClientRect(h, C.byref(cli))
    r = W.RECT(); u32.GetWindowRect(h, C.byref(r))
    if quiere == estilo and (cli.right, cli.bottom) == (ancho, alto) and not mover:
        return
    afuera = W.RECT(0, 0, ancho, alto)
    u32.AdjustWindowRectEx(C.byref(afuera), quiere, False, u32.GetWindowLongW(h, -20) & 0xffffffff)
    x, y = lugar(n, afuera.right - afuera.left, afuera.bottom - afuera.top) if mover or r.left < -1000 else (r.left, r.top)
    w, hh = afuera.right - afuera.left, afuera.bottom - afuera.top
    u32.SetWindowPos(h, None, x, y, w, hh, 0x0004 | 0x0020 | 0x0040)   # NOZORDER | FRAMECHANGED | SHOWWINDOW
    cli = W.RECT(); u32.GetClientRect(h, C.byref(cli))         # el calculo de Windows puede errar el borde
    if (cli.right, cli.bottom) != (ancho, alto) and cli.right > 0:
        u32.SetWindowPos(h, None, x, y, w + ancho - cli.right, hh + alto - cli.bottom, 0x0004 | 0x0040)


def acomodar(pid, n, ancho, alto, marco=True, segundos=60):
    """Pone la ventana del juego en su lugar y tamano y la mantiene asi unos segundos (mientras carga)."""
    fin = time.time() + segundos; primera = True
    while time.time() < fin:
        h = ventana_de(pid)
        if h:
            ajustar(h, n, ancho, alto, marco, mover=primera); primera = False
        time.sleep(1)


def vigilar_ventanas(cfg):
    """Mientras la ventana del lanzador este abierta: cada copia del juego sigue con su marco y su tamano."""
    while True:
        if cfg.get('ventana', False):
            ancho, alto = cfg.get('tamano', [800, 600])
            for n, pid in enumerate(sorted(juegos_abiertos())):
                ajustar(ventana_de(pid), n, ancho, alto, cfg.get('marco', True))
        time.sleep(2)


# ----------------------------------------------------------------- abrir el juego sin quedarse con el proceso
class _STARTUPINFO(C.Structure):
    _fields_ = [('cb', W.DWORD), ('lpReserved', W.LPWSTR), ('lpDesktop', W.LPWSTR), ('lpTitle', W.LPWSTR),
                ('dwX', W.DWORD), ('dwY', W.DWORD), ('dwXSize', W.DWORD), ('dwYSize', W.DWORD),
                ('dwXCountChars', W.DWORD), ('dwYCountChars', W.DWORD), ('dwFillAttribute', W.DWORD),
                ('dwFlags', W.DWORD), ('wShowWindow', W.WORD), ('cbReserved2', W.WORD), ('lpReserved2', C.c_void_p),
                ('hStdInput', W.HANDLE), ('hStdOutput', W.HANDLE), ('hStdError', W.HANDLE)]


class _PROCINFO(C.Structure):
    _fields_ = [('hProcess', W.HANDLE), ('hThread', W.HANDLE), ('dwProcessId', W.DWORD), ('dwThreadId', W.DWORD)]


k32.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, C.c_void_p, C.c_void_p, W.BOOL, W.DWORD, C.c_void_p, W.LPCWSTR,
                               C.POINTER(_STARTUPINFO), C.POINTER(_PROCINFO)]


class Juego:
    """Solo el numero del proceso: este programa NO se queda con ningun acceso al juego. (El antitrampas del
    d3d9.dll del Veterano avisa a su web si un programa tiene el juego abierto con permiso de escritura, y eso
    es lo que deja subprocess.Popen: acceso completo 0x1fffff. Medido el 14/12 en wvmira_log.txt.)"""

    def __init__(self, pid):
        self.pid = pid

    def vivo(self):
        h = k32.OpenProcess(0x1000, False, self.pid)     # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = W.DWORD()
        k32.GetExitCodeProcess(C.c_void_p(h), C.byref(code))
        k32.CloseHandle(h)
        return code.value == 259                          # STILL_ACTIVE


def abrir_sin_quedarse(exe, args, carpeta):
    linea = subprocess.list2cmdline([exe] + list(args))
    si = _STARTUPINFO(); si.cb = C.sizeof(si); pi = _PROCINFO()
    if not k32.CreateProcessW(exe, C.create_unicode_buffer(linea), None, None, False, 0, None, carpeta,
                              C.byref(si), C.byref(pi)):
        return None
    k32.CloseHandle(C.c_void_p(pi.hThread))                 # se sueltan en el acto
    k32.CloseHandle(C.c_void_p(pi.hProcess))
    return Juego(pi.dwProcessId)


# ----------------------------------------------------------------- abrir una cuenta
def jugar(cuenta, cfg, aviso=print, esperar=False):
    """Abre el juego con `cuenta` y, cuando aparece su mutex, lo cierra (para poder abrir otra).
    esperar=True: vuelve recien cuando el mutex esta cerrado (modo consola, para abrir varias seguidas)."""
    juego = carpeta_juego(cfg)
    exe = os.path.join(juego, EXE)
    if not os.path.isfile(exe):
        aviso(f'No encuentro {EXE} en {juego}. Elige la carpeta del juego.')
        return None
    abiertos = juegos_abiertos()
    for pid in abiertos:                               # por si alguna copia se abrio por otro lado
        cerrar_mutex(pid)
    en_ventana = cfg.get('ventana', False)
    if not dll_veterano(juego, en_ventana):
        aviso('No se pudo mover el d3d9.dll del Veterano (¿un juego abierto?).' if not en_ventana else
              'El modo ventana necesita el d3d9.dll del Veterano y no esta: el juego abrira en pantalla completa.')
        en_ventana = False
    elif en_ventana and not poner_sin_bordes(juego, True):
        aviso('No encontre wvmira.ini: el juego abrira en pantalla completa.')
    numero = len(abiertos)
    extra = [str(a) for a in cfg.get('argumentos_extra', [])]
    p = abrir_sin_quedarse(exe, [cuenta, CONTRASENA, str(cfg.get('canal', CANAL))] + extra, juego)
    if p is None:
        aviso(f'No se pudo abrir el juego ({C.get_last_error()}).')
        return None
    aviso(f'Abriendo {cuenta}…')

    def vigilar():
        for _ in range(120):                           # hasta 60 s
            time.sleep(0.5)
            if not p.vivo():
                aviso(f'{cuenta}: el juego se cerro.')
                return
            if cerrar_mutex(p.pid):
                aviso(f'{cuenta}: abierto. Ya puedes abrir otra cuenta.')
                if en_ventana:
                    ancho, alto = cfg.get('tamano', [800, 600])
                    acomodar(p.pid, numero, ancho, alto, cfg.get('marco', True), segundos=10 if esperar else 20)
                return
        aviso(f'{cuenta}: abierto (no encontre el mutex; si no abre otra copia, espera a que cargue).')
    if esperar:
        vigilar()
    else:
        threading.Thread(target=vigilar, daemon=True).start()
    return p


# ----------------------------------------------------------------- ventana
def ventana():
    import tkinter as tk
    from tkinter import ttk, filedialog

    cfg = leer_config()
    raiz = tk.Tk(); raiz.title('Wolf Team — Jugar'); raiz.resizable(False, False)
    m = ttk.Frame(raiz, padding=14); m.grid()
    estado = tk.StringVar(); aviso_txt = tk.StringVar(value='Elige una cuenta y pulsa Jugar.')

    def aviso(t):
        raiz.after(0, aviso_txt.set, t)

    fila_srv = ttk.Frame(m); fila_srv.grid(row=0, column=0, sticky='we')
    lbl = ttk.Label(fila_srv, textvariable=estado, width=34); lbl.grid(row=0, column=0, sticky='w')
    b_srv = ttk.Button(fila_srv, text='Levantar servidor', command=lambda: levantar_servidor(cfg.get('grabacion')))
    b_srv.grid(row=0, column=1, padx=(8, 0))

    ttk.Label(m, text='Cuentas', font=('Segoe UI', 10, 'bold')).grid(row=1, column=0, sticky='w', pady=(12, 4))
    lista = ttk.Frame(m); lista.grid(row=2, column=0, sticky='we')

    def pintar_cuentas():
        for w in lista.winfo_children():
            w.destroy()
        for i, n in enumerate(cuentas(cfg)):
            ttk.Label(lista, text=n, width=24).grid(row=i, column=0, sticky='w', pady=2)
            ttk.Button(lista, text='Jugar', command=lambda n=n: jugar(n, cfg, aviso)).grid(row=i, column=1, padx=(8, 0))

    otra = tk.StringVar()
    fila = ttk.Frame(m); fila.grid(row=3, column=0, sticky='we', pady=(10, 0))
    ttk.Entry(fila, textvariable=otra, width=26).grid(row=0, column=0)

    def jugar_otra():
        n = otra.get().strip()
        if not n:
            aviso('Escribe el nombre de la cuenta.'); return
        if n not in cfg.setdefault('cuentas_extra', []):
            cfg['cuentas_extra'].append(n); guardar_config(cfg); pintar_cuentas()
        otra.set(''); jugar(n, cfg, aviso)
    ttk.Button(fila, text='Jugar con otra cuenta', command=jugar_otra).grid(row=0, column=1, padx=(8, 0))

    carpeta = tk.StringVar(value=carpeta_juego(cfg))

    def elegir():
        d = filedialog.askdirectory(initialdir=carpeta.get(), title='Carpeta del juego (donde esta Wolfteam.bin)')
        if d:
            cfg['juego'] = d; guardar_config(cfg); carpeta.set(d)
    fila2 = ttk.Frame(m); fila2.grid(row=4, column=0, sticky='we', pady=(12, 0))
    ttk.Label(fila2, text='Juego:', foreground='#666').grid(row=0, column=0, sticky='w')
    ttk.Label(fila2, textvariable=carpeta, foreground='#666', wraplength=300).grid(row=0, column=1, sticky='w', padx=4)
    ttk.Button(fila2, text='Cambiar…', command=elegir).grid(row=0, column=2)

    modo = tk.BooleanVar(value=cfg.get('ventana', False))

    def cambiar_modo():
        cfg['ventana'] = bool(modo.get()); guardar_config(cfg)
    ancho, alto = cfg.get('tamano', [800, 600])
    ttk.Checkbutton(m, text=f'Modo ventana {ancho}×{alto} (usa el d3d9.dll del Veterano; para varias cuentas)', variable=modo,
                    command=cambiar_modo).grid(row=5, column=0, sticky='w', pady=(10, 0))

    ttk.Label(m, textvariable=aviso_txt, foreground='#1a5fb4', wraplength=380).grid(row=6, column=0, sticky='w', pady=(12, 0))
    threading.Thread(target=vigilar_ventanas, args=(cfg,), daemon=True).start()

    def tic():
        arriba = servidor_arriba()
        estado.set('● Servidor local: funcionando' if arriba else '○ Servidor local: apagado')
        lbl.configure(foreground='#2e7d32' if arriba else '#b3261e')
        b_srv.state(['disabled'] if arriba else ['!disabled'])
        raiz.after(2000, tic)
    pintar_cuentas(); tic()
    raiz.mainloop()


def main():
    nombres = sys.argv[1:]
    if not nombres:
        return ventana()
    cfg = leer_config()
    if not servidor_arriba():
        print('El servidor local esta apagado: levantalo con "python jugar.py" (boton) o servidor/launcher.py --no-game.')
    for n in nombres:
        if jugar(n, cfg, esperar=True) is None:
            sys.exit(1)
    print('Listo.')


if __name__ == '__main__':
    main()
