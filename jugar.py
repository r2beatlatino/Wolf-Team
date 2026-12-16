"""JUGAR: abre el juego con una cuenta del servidor local, sin usuario ni contraseña, y las que quieras a la vez.

    python jugar.py                      ventana: estado del servidor, un boton "Jugar" por cuenta
    python jugar.py CuentaA01 CuentaB02  abre esas cuentas directo (sin ventana)
    python jugar.py --captura            guarda una captura de la pantalla (y la deja copiada)
    python jugar.py --para-otra-pc DIR   arma en DIR lo que se copia a otra PC de la casa para jugar contra esta
                                         (documentacion/DOS_PC.md). Con --con-juego copia tambien el juego; las
                                         cuentas que escribas despues salen ya con su boton

CAPTURAS: con el juego al frente, Impr Pant y Win+Shift+S no responden (el juego se queda con el teclado;
la imagen no esta bloqueada: medido el 15/12, GetWindowDisplayAffinity = 0). Con la ventana de este
programa abierta, Ctrl+Alt+S (o el boton "Captura") guarda la pantalla en datos/capturas/ y la deja en el
portapapeles para pegarla donde quieras.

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
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.parse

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
PUERTO_RANKING = 19780
IP_VETERANO = '149.34.50.94'          # la que trae de fabrica el server.txt del juego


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
    junto = os.path.join(RAIZ, 'WolfVeterano')          # en la otra PC, el juego va dentro de esta carpeta
    return cfg.get('juego') or (junto if os.path.isfile(os.path.join(junto, EXE)) else JUEGO_DEFECTO)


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
def ip_valida(texto):
    return bool(re.fullmatch(r'(\d{1,3}\.){3}\d{1,3}', texto or '')) and all(int(x) < 256 for x in texto.split('.'))


def ip_de_esta_pc():
    """La IP de esta PC en la red de casa (no se envia nada: Windows solo elige por donde saldria), o None."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(('192.0.2.1', 9))
        ip = s.getsockname()[0]
        return None if ip.startswith(('127.', '0.')) else ip
    except OSError:
        return None
    finally:
        s.close()


def responde(ip):
    """¿Contesta el servidor de la otra PC? Se prueba el puerto del ranking: en los del juego contaria como un jugador."""
    try:
        socket.create_connection((ip, PUERTO_RANKING), timeout=1.5).close()
        return True
    except OSError:
        return False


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
                         text=True, errors='replace', creationflags=0x08000000).stdout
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


# Botones de la caja de regalos que programaba el dll del Veterano (RECLAMAR PAGINA, RECLAMAR MARCADOS, DESECHAR
# MARCADOS y sus casillas). Sin ese dll no hacen nada, asi que se quitan; queda reclamar de a uno.
REGALOS = os.path.join('Img', 'wt_interface', 'attributes', 'interface', 'giftbox.txt')
REGALOS_FUERA = ('PageUseButton', 'MarkedUseButton', 'MarkedDiscardButton', 'GiftCheck')


def sin_botones(texto):
    """El archivo de la ventana sin los bloques [Start]...[End] de REGALOS_FUERA."""
    def queda(m):
        n = re.search(r'^\s*Name\s+"([^"]*)"', m.group(0), re.M)
        return '' if n and n.group(1) in REGALOS_FUERA else m.group(0)
    return re.sub(r'\[Start\].*?\[End\][^\n]*\n?', queda, texto, flags=re.S)


def preparar_regalos(juego):
    """Quita los botones de arriba SOLO en el cliente local; el original queda en giftbox.txt.veterano."""
    p = os.path.join(juego, REGALOS)
    try:
        with open(p, 'rb') as f:
            actual = f.read()
        texto = actual.decode('utf-16')
        nuevo = sin_botones(texto)
        if nuevo == texto:
            return ''
        with open(p + '.veterano', 'wb') as f:             # si el lanzador lo volvio a bajar, queda el nuevo
            f.write(actual)
        with open(p, 'wb') as f:
            f.write(b'\xff\xfe' + nuevo.encode('utf-16-le'))
        return ''
    except FileNotFoundError:
        return ''                                          # otro cliente, sin esa ventana
    except (OSError, UnicodeError) as e:
        return f'No se pudo acomodar la caja de regalos ({e}).'


SERVER_TXT = os.path.join('Img', 'wt_interface', 'attributes', 'server', 'server.txt')


def preparar_servidor(juego, ip):
    """A que IP se conecta el juego. Con `ip` (la otra PC) se escribe en su server.txt y el original queda en
    server.txt.veterano; sin ella se devuelve el original. En la PC del servidor no se toca: lo desvia WinDivert."""
    p = os.path.join(juego, SERVER_TXT)
    copia = p + '.veterano'
    try:
        if not ip:
            if os.path.isfile(copia):
                os.replace(copia, p)
            return ''
        if not ip_valida(ip):
            return f'"{ip}" no es una IP. Tiene que ser como 192.168.1.10.'
        with open(p, 'rb') as f:
            actual = f.read()
        nuevo = re.sub(rb'(?m)^(\s*IP\s*=\s*)"[^"]*"', lambda m: m.group(1) + b'"' + ip.encode() + b'"', actual)
        if nuevo != actual:
            if not os.path.isfile(copia):
                with open(copia, 'wb') as f:
                    f.write(actual)
            with open(p, 'wb') as f:
                f.write(nuevo)
        return ''
    except OSError as e:
        return f'No se pudo preparar la conexion ({e.strerror}).'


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


_RESERVADOS = {}                        # pid -> (x, y, hora): el lugar que se le dio a cada copia que abrio este programa


def hueco_libre(cfg, abiertos):
    """El primer lugar de la cuadricula sin ventana (si se cerro una del medio, la nueva va ahi)."""
    ancho, alto = cfg.get('tamano', [800, 600])
    ocupados = set()
    for pid in abiertos:
        # recien abierta: su ventana tarda unos segundos en existir y en ir a su lugar. Sin esto, varias cuentas
        # abiertas seguidas iban todas al primer lugar, una sobre otra (paso el 15/12).
        x, y, hora = _RESERVADOS.get(pid, (0, 0, None))
        if hora is not None and time.time() - hora < 60:
            ocupados.add((x, y))
            continue
        h = ventana_de(pid)
        r = W.RECT()
        if h and u32.GetWindowRect(h, C.byref(r)):
            ocupados.add((r.left, r.top))
    cerca = lambda x, y: any(abs(x - a) < 60 and abs(y - b) < 60 for a, b in ocupados)   # aunque la hayan movido un poco
    # primero, un lugar de los 4 que no tape a ninguna (aunque las hayan movido); si no hay, el primero sin ventana
    tapa = lambda x, y: any(abs(x - a) < ancho + 6 - 60 and abs(y - b) < alto + 29 - 60 for a, b in ocupados)
    for n in range(4):
        x, y = lugar(n, ancho, alto)
        if x + ancho <= u32.GetSystemMetrics(0) and y + alto <= u32.GetSystemMetrics(1) and not tapa(x, y):
            return n
    n = 0
    while cerca(*lugar(n, ancho, alto)):
        n += 1
    return n


def entorno_ventana(cfg, n, cuenta=''):
    """Lo que lee nuestro d3d9.dll (WT_*) para la copia numero n."""
    ancho, alto = cfg.get('tamano', [800, 600])
    x, y = lugar(n, ancho, alto)
    return {'WT_VENTANA': '1' if cfg.get('ventana', True) else '0', 'WT_ANCHO': str(ancho), 'WT_ALTO': str(alto),
            'WT_X': str(x), 'WT_Y': str(y), 'WT_MARCO': '1' if cfg.get('marco', True) else '0',
            'WT_SIEMPRE_ACTIVO': '1', 'WT_SIN_TUTORIAL': '0' if cfg.get('tutorial') else '1',
            'WT_RANKING': f"http://{cfg.get('servidor') or '127.0.0.1'}:{PUERTO_RANKING}/?" + urllib.parse.urlencode({'cuenta': cuenta})}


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
    if abiertos and not cfg.get('ventana', True):
        aviso('En pantalla completa solo cabe un juego. Cierra el que esta abierto o elige "En ventana".')
        return None
    for pid in abiertos:                               # por si alguna copia se abrio por otro lado
        cerrar_mutex(pid)
    problema = preparar_dll(juego) or preparar_regalos(juego) or preparar_servidor(juego, cfg.get('servidor'))
    if problema:
        aviso(problema)
    numero = hueco_libre(cfg, abiertos)
    extra = [str(a) for a in cfg.get('argumentos_extra', [])]
    p = abrir_sin_quedarse(exe, [cuenta, CONTRASENA, str(cfg.get('canal', CANAL))] + extra, juego,
                           entorno_ventana(cfg, numero, cuenta))
    if p is None:
        aviso(f'No se pudo abrir el juego ({C.get_last_error()}).')
        return None
    _RESERVADOS[p.pid] = (*lugar(numero, *cfg.get('tamano', [800, 600])), time.time())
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


# ----------------------------------------------------------------- otra PC de la casa
BAT = '@echo off\r\ncd /d "%~dp0"\r\nstart "" python\\pythonw.exe jugar.py\r\n'
PERMITIR = '''@echo off
net session >nul 2>&1 || (echo Haz clic derecho en este archivo y elige "Ejecutar como administrador". & pause & exit /b 1)
set "JUEGO=%~dp0WolfVeterano\\Wolfteam.bin"
if not exist "%JUEGO%" (echo No encuentro el juego: falta la carpeta WolfVeterano aqui al lado. & pause & exit /b 1)
netsh advfirewall firewall delete rule name="Wolf Team en casa" >nul
netsh advfirewall firewall add rule name="Wolf Team en casa" dir=in action=allow program="%JUEGO%" remoteip=localsubnet
pause
'''
# Registros y avisos de error del juego en esta PC: no hacen falta en la otra.
NO_COPIAR = ('*.log', 'log.txt', 'wvmira_log*', 'WolfTeam_error_report*', 'savedump', '*.bak*')
LEEME_OTRA = '''WOLF TEAM EN ESTA PC (el servidor esta en la otra)

1. Dentro de esta carpeta, al lado de JUGAR.bat, tiene que estar la del juego, WolfVeterano. Si no esta, copiala.
2. En la otra PC, levanta el servidor con "Levantar servidor".
3. Aqui, abre JUGAR.bat. Arriba tiene que decir "Servidor: funcionando".
   Si cambio la IP de la otra PC, escribela en la casilla "IP del servidor" y pulsa Guardar.
4. Elige "Pantalla completa" (una cuenta) o "En ventana" (varias a la vez). Pulsa Jugar en tu cuenta, o escribe otro nombre y pulsa "Jugar con otra cuenta". No uses la misma cuenta en las dos PC a la vez.
5. La primera vez, Windows pregunta si deja que el juego use la red: pulsa Permitir. Sin eso no se veran en la partida.
   Si no pregunto o pulsaste otra cosa: clic derecho en PERMITIR_RED.bat, Ejecutar como administrador.

Las dos PC tienen que estar en la misma red de casa. No conviertas esto en un servidor de internet: no comprueba
contrasenas.
'''


def para_otra_pc(destino, ip=None, juego=None, nombres=()):
    """Arma en `destino` lo que necesita la otra PC: este programa, su d3d9.dll, Python y la IP de esta PC. Con `juego` (su
    carpeta) lo copia tambien. `nombres`: cuentas que salen con su boton. No lleva base de datos ni grabaciones."""
    ip = ip or ip_de_esta_pc()
    if not ip:
        raise OSError('no encuentro la IP de esta PC: ¿esta conectada a la red de casa?')
    if os.path.exists(destino) and os.listdir(destino):
        raise OSError(f'la carpeta {destino} ya existe y no esta vacia')
    os.makedirs(os.path.join(destino, 'datos'), exist_ok=True)
    os.makedirs(os.path.join(destino, 'cliente', 'd3d9'))
    shutil.copy2(os.path.abspath(__file__), os.path.join(destino, 'jugar.py'))
    shutil.copy2(DLL_NUESTRO, os.path.join(destino, 'cliente', 'd3d9', 'd3d9.dll'))
    shutil.copytree(sys.base_prefix, os.path.join(destino, 'python'), ignore=shutil.ignore_patterns(
        'site-packages', 'test', '__pycache__', 'Doc', 'include', 'libs', 'Scripts', 'idlelib', 'ensurepip', '*.pdb'))
    with open(os.path.join(destino, 'datos', 'jugar.json'), 'w', encoding='utf-8') as f:
        json.dump({'servidor': ip, 'ventana': False, **({'cuentas_extra': list(nombres)} if nombres else {})}, f, indent=1)
    with open(os.path.join(destino, 'PERMITIR_RED.bat'), 'w', newline='\r\n') as f:
        f.write(PERMITIR)
    with open(os.path.join(destino, 'JUGAR.bat'), 'w', newline='') as f:
        f.write(BAT)
    with open(os.path.join(destino, 'LEEME.txt'), 'w', encoding='utf-8-sig') as f:
        f.write(LEEME_OTRA)
    if juego:
        copia = os.path.join(destino, 'WolfVeterano')
        shutil.copytree(juego, copia, ignore=shutil.ignore_patterns(*NO_COPIAR))
        problema = preparar_dll(copia) or preparar_regalos(copia) or preparar_servidor(copia, ip)
        if problema:
            raise OSError(problema)
    return ip


# ----------------------------------------------------------------- capturas
CAPTURAS = os.path.join(RAIZ, 'datos', 'capturas')     # datos/ no va al repo


class _BMPINFO(C.Structure):
    _fields_ = [('biSize', W.DWORD), ('biWidth', W.LONG), ('biHeight', W.LONG), ('biPlanes', W.WORD),
                ('biBitCount', W.WORD), ('biCompression', W.DWORD), ('biSizeImage', W.DWORD),
                ('biXPelsPerMeter', W.LONG), ('biYPelsPerMeter', W.LONG), ('biClrUsed', W.DWORD),
                ('biClrImportant', W.DWORD)]


def _png(ancho, alto, filas):
    import zlib
    import struct

    def trozo(tipo, datos):
        return struct.pack('>I', len(datos)) + tipo + datos + struct.pack('>I', zlib.crc32(tipo + datos) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + trozo(b'IHDR', struct.pack('>IIBBBBB', ancho, alto, 8, 2, 0, 0, 0))
            + trozo(b'IDAT', zlib.compress(b''.join(b'\x00' + f for f in filas), 6)) + trozo(b'IEND', b''))


def capturar():
    """Toda la pantalla (todos los monitores) -> PNG en datos/capturas/ + copia en el portapapeles.
    Solo GDI de Windows (sin librerias extra). Devuelve la ruta del archivo."""
    g32 = C.WinDLL('gdi32')
    for f in (u32.GetDC, g32.CreateCompatibleDC, g32.CreateCompatibleBitmap, g32.SelectObject):
        f.restype = C.c_void_p
    u32.ReleaseDC.argtypes = [C.c_void_p, C.c_void_p]
    for f in (g32.CreateCompatibleDC, g32.DeleteDC, g32.DeleteObject):
        f.argtypes = [C.c_void_p]
    g32.CreateCompatibleBitmap.argtypes = [C.c_void_p, C.c_int, C.c_int]
    g32.SelectObject.argtypes = [C.c_void_p, C.c_void_p]
    g32.BitBlt.argtypes = [C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_int, C.c_void_p, C.c_int, C.c_int, W.DWORD]
    g32.GetDIBits.argtypes = [C.c_void_p, C.c_void_p, W.UINT, W.UINT, C.c_void_p, C.c_void_p, W.UINT]
    try:
        viejo = u32.SetThreadDpiAwarenessContext(C.c_void_p(-4))   # pixeles de verdad aunque haya escalado
    except AttributeError:
        viejo = None
    try:
        x, y, ancho, alto = (u32.GetSystemMetrics(i) for i in (76, 77, 78, 79))   # pantalla virtual
        pantalla = u32.GetDC(None)
        dc = g32.CreateCompatibleDC(pantalla)
        bmp = g32.CreateCompatibleBitmap(pantalla, ancho, alto)
        g32.SelectObject(dc, bmp)
        g32.BitBlt(dc, 0, 0, ancho, alto, pantalla, x, y, 0x00CC0020 | 0x40000000)   # SRCCOPY | CAPTUREBLT
        info = _BMPINFO(C.sizeof(_BMPINFO), ancho, -alto, 1, 32, 0)                # de arriba abajo, BGRA
        crudo = C.create_string_buffer(ancho * alto * 4)
        g32.GetDIBits(dc, bmp, 0, alto, crudo, C.byref(info), 0)
        g32.DeleteObject(bmp); g32.DeleteDC(dc); u32.ReleaseDC(None, pantalla)
    finally:
        if viejo:
            u32.SetThreadDpiAwarenessContext(C.c_void_p(viejo))
    datos = crudo.raw
    filas = []
    for i in range(alto):                                    # BGRA -> RGB
        f = bytearray(datos[i * ancho * 4:(i + 1) * ancho * 4])
        rgb = bytearray(ancho * 3)
        rgb[0::3] = f[2::4]; rgb[1::3] = f[1::4]; rgb[2::3] = f[0::4]
        filas.append(bytes(rgb))
    os.makedirs(CAPTURAS, exist_ok=True)
    ruta = os.path.join(CAPTURAS, time.strftime('captura-%Y%m%d-%H%M%S.png'))
    with open(ruta, 'wb') as fh:
        fh.write(_png(ancho, alto, filas))
    _al_portapapeles(ancho, alto, datos)
    return ruta


def _al_portapapeles(ancho, alto, bgra):
    """La imagen como CF_DIB (32 bits, de abajo arriba): se pega con Ctrl+V en el chat, Paint, Discord..."""
    k32.GlobalAlloc.restype = C.c_void_p; k32.GlobalAlloc.argtypes = [W.UINT, C.c_size_t]
    k32.GlobalLock.restype = C.c_void_p; k32.GlobalLock.argtypes = [C.c_void_p]
    k32.GlobalUnlock.argtypes = [C.c_void_p]
    u32.SetClipboardData.argtypes = [W.UINT, C.c_void_p]; u32.SetClipboardData.restype = C.c_void_p
    cab = bytes(_BMPINFO(C.sizeof(_BMPINFO), ancho, alto, 1, 32, 0, ancho * alto * 4))
    filas = b''.join(bgra[i * ancho * 4:(i + 1) * ancho * 4] for i in range(alto - 1, -1, -1))
    todo = cab + filas
    h = k32.GlobalAlloc(0x0002, len(todo))                   # GMEM_MOVEABLE
    if not h:
        return False
    C.memmove(k32.GlobalLock(h), todo, len(todo)); k32.GlobalUnlock(h)
    if not u32.OpenClipboard(None):
        return False
    try:
        u32.EmptyClipboard()
        return bool(u32.SetClipboardData(8, h))              # CF_DIB (Windows se queda con la memoria)
    finally:
        u32.CloseClipboard()


def tecla_captura(al_capturar):
    """Ctrl+Alt+S en todo Windows (aunque el juego este al frente) -> capturar(). Hilo con su cola de mensajes."""
    def hilo():
        if not u32.RegisterHotKey(None, 1, 0x0001 | 0x0002 | 0x4000, ord('S')):   # ALT|CTRL|NOREPEAT
            al_capturar(None, 'No se pudo tomar Ctrl+Alt+S (lo usa otro programa). Usa el boton "Captura".')
            return
        msg = W.MSG()
        while u32.GetMessageW(C.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:                        # WM_HOTKEY
                try:
                    al_capturar(capturar(), None)
                except Exception as e:
                    al_capturar(None, f'No se pudo capturar: {e}')
    threading.Thread(target=hilo, daemon=True).start()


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
    ip = tk.StringVar(value=cfg.get('servidor', ''))

    def guardar_ip():
        v = ip.get().strip()
        if v and not ip_valida(v):
            aviso('Esa IP no es valida. Tiene que ser como 192.168.1.10.'); return
        cfg['servidor'] = v; guardar_config(cfg)
        aviso(f'Se juega en el servidor de {v}.' if v else 'Se juega en el servidor de esta PC.')
    fila_ip = ttk.Frame(fila_srv); fila_ip.grid(row=1, column=0, columnspan=2, sticky='w', pady=(6, 0))
    ttk.Label(fila_ip, text='IP del servidor (vacio = esta PC):', foreground='#666').grid(row=0, column=0)
    ttk.Entry(fila_ip, textvariable=ip, width=15).grid(row=0, column=1, padx=6)
    ttk.Button(fila_ip, text='Guardar', command=guardar_ip).grid(row=0, column=2)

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
        caja.configure(state='readonly' if cfg['ventana'] else 'disabled')
    fila3 = ttk.Frame(m); fila3.grid(row=5, column=0, sticky='w', pady=(10, 0))
    ttk.Radiobutton(fila3, text='Pantalla completa (una sola cuenta)', variable=modo, value=False,
                    command=cambiar_modo).grid(row=0, column=0, columnspan=3, sticky='w')
    ttk.Radiobutton(fila3, text='En ventana (una o varias cuentas):', variable=modo, value=True,
                    command=cambiar_modo).grid(row=1, column=0, sticky='w')
    tam = tk.StringVar(value='{}×{}'.format(*cfg.get('tamano', [800, 600])))

    def cambiar_tamano(_=None):
        cfg['tamano'] = [int(v) for v in tam.get().split('×')]; guardar_config(cfg)
    caja = ttk.Combobox(fila3, textvariable=tam, values=[f'{a}×{b}' for a, b in TAMANOS], width=9, state='readonly')
    caja.configure(state='readonly' if modo.get() else 'disabled')
    caja.grid(row=1, column=1, padx=(6, 0)); caja.bind('<<ComboboxSelected>>', cambiar_tamano)
    ttk.Label(fila3, text='(640×480: caben 4)', foreground='#666').grid(row=1, column=2, padx=(6, 0))

    def capturado(ruta, error):
        aviso(error or f'Captura guardada y copiada (pégala con Ctrl+V): {os.path.basename(ruta)}')

    def captura_boton():
        raiz.iconify()                                   # que no salga esta ventana en la foto
        raiz.after(400, lambda: (capturado(capturar(), None), raiz.deiconify()))
    fila4 = ttk.Frame(m); fila4.grid(row=6, column=0, sticky='w', pady=(10, 0))
    ttk.Button(fila4, text='Captura', command=captura_boton).grid(row=0, column=0)
    ttk.Button(fila4, text='Abrir carpeta', command=lambda: (os.makedirs(CAPTURAS, exist_ok=True),
                                                             os.startfile(CAPTURAS))).grid(row=0, column=1, padx=(6, 0))
    ttk.Label(fila4, text='o Ctrl+Alt+S con el juego al frente', foreground='#666').grid(row=0, column=2, padx=(8, 0))
    tecla_captura(capturado)

    ttk.Label(m, textvariable=aviso_txt, foreground='#1a5fb4', wraplength=380).grid(row=7, column=0, sticky='w', pady=(12, 0))

    def pintar_estado(otra, arriba):
        if otra != (cfg.get('servidor') or ''):
            return                                       # la IP cambio mientras se probaba
        donde = f'Servidor en {otra}' if otra else 'Servidor local'
        estado.set(f'● {donde}: funcionando' if arriba else f'○ {donde}: ' + ('no contesta' if otra else 'apagado'))
        lbl.configure(foreground='#2e7d32' if arriba else '#b3261e')
        b_srv.state(['disabled'] if arriba or otra else ['!disabled'])

    def tic():
        otra = cfg.get('servidor') or ''
        if otra:                                         # puede tardar: en otro hilo, para no congelar la ventana
            threading.Thread(target=lambda: raiz.after(0, pintar_estado, otra, responde(otra)), daemon=True).start()
        else:
            pintar_estado('', servidor_arriba())
        raiz.after(5000 if otra else 2000, tic)
    pintar_cuentas(); tic()
    raiz.mainloop()


def main():
    nombres = sys.argv[1:]
    if not nombres:
        return ventana()
    if nombres == ['--captura']:
        print('Captura:', capturar()); return
    if nombres[0] == '--para-otra-pc':
        if len(nombres) < 2:
            sys.exit('Falta la carpeta: python jugar.py --para-otra-pc C:\\WolfOtraPC')
        try:
            resto = [n for n in nombres[2:] if n != '--con-juego']
            ip = para_otra_pc(nombres[1], nombres=resto,
                              juego=carpeta_juego(leer_config()) if '--con-juego' in nombres else None)
        except OSError as e:
            sys.exit(f'No se pudo armar: {e}')
        print(f'Listo: {nombres[1]} (servidor en {ip}). Copiala a la otra PC' + ('' if '--con-juego' in nombres else ' junto con la carpeta del juego')
              + '; mira su LEEME.txt.')
        return
    cfg = leer_config()
    if 'tamano' not in cfg and len(nombres) + len(juegos_abiertos()) > 2:
        cfg['tamano'] = [640, 480]                     # con mas de 2 cuentas: 4 en cuadricula sin encimarse
    if cfg.get('servidor') and not responde(cfg['servidor']):
        print(f"El servidor de {cfg['servidor']} no contesta: levantalo en la otra PC.")
    elif not cfg.get('servidor') and not servidor_arriba():
        print('El servidor local esta apagado: levantalo con "python jugar.py" (boton) o servidor/launcher.py --no-game.')
    for n in nombres:
        if jugar(n, cfg, esperar=True) is None:
            sys.exit(1)
    print('Listo.')


if __name__ == '__main__':
    main()
