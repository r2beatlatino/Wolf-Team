"""JUGAR: abre el juego con una cuenta del servidor local, sin usuario ni contraseña, y las que quieras a la vez.

    python jugar.py                      ventana: estado del servidor, un boton "Jugar" por cuenta
    python jugar.py CuentaA01 CuentaB02  abre esas cuentas directo (sin ventana)

Como funciona (medido el 14/12):
  - El lanzador del Veterano abre  Wolfteam.bin {usuario} {contrasena} {canal}  (ver WolfVeterano.json de tu
    juego). El servidor LOCAL no comprueba la contrasena: aqui va un dato fijo y no se pide nada.
  - Una sola copia por PC: el juego crea el mutex "SoftnyxWolfTeam.gme". Apenas aparece, este programa lo
    cierra dentro del juego (DuplicateHandle con DUPLICATE_CLOSE_SOURCE), y se puede abrir otra cuenta.
  - El servidor local lo levanta servidor/launcher.py (pide permiso de administrador por WinDivert).
  - El d3d9.dll del Veterano ("wvmira") NO se usa en local: se aparta (d3d9.dll -> d3d9.dll.veterano). Trae
    antitrampas que avisa a su web; lo que hace esta anotado en documentacion/d3d9_del_veterano.md.
  - MODO VENTANA con NUESTRO d3d9.dll (cliente/d3d9/): este programa lo copia a la carpeta del juego y le
    pasa a cada copia su tamano y su lugar en fila (variables WT_*). Ventana con marco, imagen escalada por
    Direct3D. Sin modo ventana, la segunda copia no puede crear su video (la primera ocupa la pantalla).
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
CANAL = '0'          # 0 = el primer servidor de la lista (el que desvia el servidor local); 1 = BATALLA DE PRUEBA (puerto 40715)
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
    """¿Alguien escucha en el puerto 39701? Se mira la tabla de Windows (sin conectarse: cada conexion de
    prueba le llegaba a la entrada del servidor como un jugador mas)."""
    ip = C.WinDLL('iphlpapi')
    n = W.DWORD(0)
    ip.GetExtendedTcpTable(None, C.byref(n), False, 2, 3, 0)         # AF_INET, TCP_TABLE_OWNER_PID_LISTENER
    buf = C.create_string_buffer(n.value)
    if ip.GetExtendedTcpTable(buf, C.byref(n), False, 2, 3, 0):
        return False
    filas = C.c_uint32.from_buffer(buf, 0).value
    for i in range(filas):
        puerto = C.c_uint32.from_buffer(buf, 4 + i * 24 + 8).value   # MIB_TCPROW_OWNER_PID.dwLocalPort
        if socket.ntohs(puerto & 0xffff) == 39701:
            return True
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


DLL_NUESTRO = os.path.join(RAIZ, 'cliente', 'd3d9', 'd3d9.dll')


def preparar_dll(juego):
    """Aparta el d3d9.dll del Veterano (lleva 'wvmira') y pone el nuestro si falta o cambio. Devuelve un aviso o ''."""
    dll, aparte = os.path.join(juego, 'd3d9.dll'), os.path.join(juego, 'd3d9.dll.veterano')
    try:
        if os.path.exists(dll):
            with open(dll, 'rb') as f:
                actual = f.read()
            if b'wvmira' in actual:
                os.replace(dll, aparte)                # si el lanzador del Veterano lo volvio a bajar, queda el nuevo
                actual = b''
        else:
            actual = b''
        if not os.path.isfile(DLL_NUESTRO):
            return 'Falta cliente/d3d9/d3d9.dll (compilalo con cliente/d3d9/compilar.py): sin modo ventana.'
        with open(DLL_NUESTRO, 'rb') as f:
            nuestro = f.read()
        if actual != nuestro:
            with open(dll, 'wb') as f:
                f.write(nuestro)
        return ''
    except OSError as e:
        return f'No se pudo preparar el d3d9.dll ({e.strerror}; ¿un juego abierto con el dll viejo?).'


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


TAMANOS = [(800, 600), (640, 480)]      # 800x600: 2 en fila; 640x480: 4 (2x2) en una pantalla de 1920x1080


def lugar(n, ancho, alto):
    """Posicion de la ventana numero n (contando el marco): en fila, y si no entran, en la fila de abajo."""
    w, h = ancho + 6, alto + 29
    pantalla, alto_pantalla = u32.GetSystemMetrics(0), u32.GetSystemMetrics(1)
    por_fila = max(1, (pantalla - 20) // (w + 10))
    fila = n // por_fila
    y = 10 + fila * (h + 10)
    if y + h > alto_pantalla - 40:                     # no entra la fila: se encima, dejando ver las barras de titulo
        y = min(10 + fila * 40, max(10, alto_pantalla - 40 - h))
    return 10 + (n % por_fila) * (w + 10) + (fila * 20 if y < 10 + fila * (h + 10) else 0), y


def hueco_libre(cfg, abiertos):
    """El primer lugar de la cuadricula sin ventana (si se cerro una del medio, la nueva va ahi)."""
    ancho, alto = cfg.get('tamano', [800, 600])
    ocupados = set()
    for pid in abiertos:
        h = ventana_de(pid)
        r = W.RECT()
        if h and u32.GetWindowRect(h, C.byref(r)):
            ocupados.add((r.left, r.top))
    cerca = lambda x, y: any(abs(x - a) < 60 and abs(y - b) < 60 for a, b in ocupados)   # aunque la hayan movido un poco
    n = 0
    while cerca(*lugar(n, ancho, alto)):
        n += 1
    return n


def entorno_ventana(cfg, n):
    """Lo que lee nuestro d3d9.dll (WT_*) para la copia numero n."""
    ancho, alto = cfg.get('tamano', [800, 600])
    x, y = lugar(n, ancho, alto)
    return {'WT_VENTANA': '1' if cfg.get('ventana', True) else '0', 'WT_ANCHO': str(ancho), 'WT_ALTO': str(alto),
            'WT_X': str(x), 'WT_Y': str(y), 'WT_MARCO': '1' if cfg.get('marco', True) else '0',
            'WT_SIEMPRE_ACTIVO': '1'}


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


def abrir_sin_quedarse(exe, args, carpeta, entorno=None):
    linea = subprocess.list2cmdline([exe] + list(args))
    si = _STARTUPINFO(); si.cb = C.sizeof(si); pi = _PROCINFO()
    bloque = None
    if entorno:                                        # el entorno de este programa + lo de esta copia
        todo = dict(os.environ); todo.update(entorno)
        bloque = C.create_unicode_buffer(''.join(f'{k}={v}\0' for k, v in sorted(todo.items())) + '\0')
    if not k32.CreateProcessW(exe, C.create_unicode_buffer(linea), None, None, False, 0x400 if bloque else 0,
                              bloque, carpeta, C.byref(si), C.byref(pi)):   # 0x400 = CREATE_UNICODE_ENVIRONMENT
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
    problema = preparar_dll(juego)
    if problema:
        aviso(problema)
    numero = hueco_libre(cfg, abiertos)
    extra = [str(a) for a in cfg.get('argumentos_extra', [])]
    p = abrir_sin_quedarse(exe, [cuenta, CONTRASENA, str(cfg.get('canal', CANAL))] + extra, juego,
                           entorno_ventana(cfg, numero))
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

    modo = tk.BooleanVar(value=cfg.get('ventana', True))

    def cambiar_modo():
        cfg['ventana'] = bool(modo.get()); guardar_config(cfg)
    fila3 = ttk.Frame(m); fila3.grid(row=5, column=0, sticky='w', pady=(10, 0))
    ttk.Checkbutton(fila3, text='Modo ventana (para abrir varias cuentas):', variable=modo,
                    command=cambiar_modo).grid(row=0, column=0, sticky='w')
    tam = tk.StringVar(value='{}×{}'.format(*cfg.get('tamano', [800, 600])))

    def cambiar_tamano(_=None):
        cfg['tamano'] = [int(v) for v in tam.get().split('×')]; guardar_config(cfg)
    caja = ttk.Combobox(fila3, textvariable=tam, values=[f'{a}×{b}' for a, b in TAMANOS], width=9, state='readonly')
    caja.grid(row=0, column=1, padx=(6, 0)); caja.bind('<<ComboboxSelected>>', cambiar_tamano)
    ttk.Label(fila3, text='(640×480: caben 4)', foreground='#666').grid(row=0, column=2, padx=(6, 0))

    ttk.Label(m, textvariable=aviso_txt, foreground='#1a5fb4', wraplength=380).grid(row=6, column=0, sticky='w', pady=(12, 0))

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
    if 'tamano' not in cfg and len(nombres) + len(juegos_abiertos()) > 2:
        cfg['tamano'] = [640, 480]                     # con mas de 2 cuentas: 4 en cuadricula sin encimarse
    if not servidor_arriba():
        print('El servidor local esta apagado: levantalo con "python jugar.py" (boton) o servidor/launcher.py --no-game.')
    for n in nombres:
        if jugar(n, cfg, esperar=True) is None:
            sys.exit(1)
    print('Listo.')


if __name__ == '__main__':
    main()
