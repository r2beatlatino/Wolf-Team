"""Launcher de PRUEBA del lobby local de Wolf Veterano (analisis autorizado, offline).

Objetivo: que el cliente REAL llegue a la lista de salas usando SOLO servicios locales,
sin reenvio en linea. Es un launcher "simple" para la prueba:

  1. AUTO-UAC: si no corre como administrador, se relanza elevado (ShellExecute 'runas').
     Lo pide cada vez que haga falta (WinDivert e invocar el juego requieren admin).
  2. Base de datos SQLite simple (launcher.db): config + sesiones + registro de conexiones.
  3. Arranca los servicios locales (Buddy REAL + Broker/Principal por reproduccion de clave fija)
     escuchando en 0.0.0.0 en los PUERTOS REALES (39701/39702/39704).
  4. Reescribe el server.txt del juego para que apunte primero a 127.0.0.1.
  5. Red de seguridad WinDivert: cualquier salida al servidor (149.34.50.94) se refleja a los
     servicios locales. Asi el salto "Principal" (39702, cuya IP viene en la respuesta del Broker)
     y cualquier conexion suelta NO salen a internet.
  6. Invoca el juego (WolfVeterano.exe). El LOGIN lo hace el usuario (no se tocan credenciales).
  7. Vigilante: si en una ventana de tiempo NO entra ninguna conexion a 127.0.0.1 (el juego puede
     rechazar loopback), cambia el server.txt a la IP LOCAL del adaptador fisico (WiFi o Ethernet)
     y avisa para reintentar. Los servicios ya escuchan en 0.0.0.0, asi que cubren ambas IPs.
  8. Al terminar restaura el server.txt original y cierra todo.

Uso (el propio script pide UAC):
    python launcher.py --capture proxy-game-20261117-123605-A1 --seconds 300
Opciones:
    --no-game      no lanza el juego (solo deja los servicios y el redirector listos)
    --no-divert    no usa WinDivert (prueba 100% directa por server.txt; sin red de seguridad)
    --host-first   IP a probar primero (por defecto 127.0.0.1)
Parada: Ctrl+C, o crear 'stop.request' en la carpeta de sesion.
"""
import os, sys, time, json, socket, sqlite3, argparse, threading, asyncio, subprocess, ctypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

SERVER_IP = '149.34.50.94'                       # servidor real (lo que el server.txt trae de fabrica)
REAL_PORTS = {'broker': 39701, 'main': 39702, 'buddy': 39704}
PROXY_PORTS = {39701: 31001, 39702: 31002, 39704: 31004}   # real -> puerto de escucha del reflector
GAME_DIR = Path((__import__('os').environ.get('WV_JUEGO') or __import__('os').path.expanduser(r'~\Desktop\wolfteam veterano\WolfVeterano')))
SERVER_TXT = GAME_DIR / 'Img' / 'wt_interface' / 'attributes' / 'server' / 'server.txt'
GAME_EXE = GAME_DIR / 'WolfVeterano.exe'
GAME_BIN_PATHS = [str(GAME_DIR / 'Wolfteam.bin'), str(ROOT.parent.parent / 'work/client/Wolfteam.bin')]
DB_PATH = ROOT / 'launcher.db'


# ----------------------------------------------------------------------------- UAC
def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False

def elevate():
    """Relanza este mismo script elevado (salta el UAC). Devuelve True si se relanzo."""
    if is_admin():
        return False
    params = ' '.join('"%s"' % a for a in sys.argv)
    print('Solicitando permisos de administrador (UAC)...', flush=True)
    rc = ctypes.windll.shell32.ShellExecuteW(None, 'runas', sys.executable, params, str(ROOT), 1)
    if rc <= 32:
        print('ERROR: el usuario no concedio el UAC (codigo %s). No se puede continuar.' % rc, flush=True)
        sys.exit(2)
    return True


# ----------------------------------------------------------------------------- Limpieza
def free_ports(ports):
    """Cierra procesos que esten escuchando en esos puertos reales (instancias previas
    colgadas del launcher). Se llama ya elevado, asi que puede terminarlos."""
    import subprocess, re
    mine = os.getpid()
    try:
        out = subprocess.run('netstat -ano', shell=True, capture_output=True, text=True).stdout
    except Exception:
        return
    pids = set()
    for line in out.splitlines():
        if 'LISTENING' not in line:
            continue
        for p in ports:
            if (':%d ' % p) in line:
                m = re.search(r'(\d+)\s*$', line.strip())
                if m and int(m.group(1)) not in (0, mine):
                    pids.add(int(m.group(1)))
    for pid in pids:
        subprocess.run('taskkill /PID %d /F' % pid, shell=True, capture_output=True, text=True)
        print('Puerto liberado: terminado proceso previo PID %d' % pid, flush=True)
    if pids:
        time.sleep(1.5)


# ----------------------------------------------------------------------------- Red
def physical_adapter_ip():
    """IP IPv4 local del adaptador fisico activo (WiFi o Ethernet), sin enviar nada a la red.
    Usa el truco del socket UDP 'conectado': el SO elige la ruta de salida y revela la IP local."""
    for probe in ('8.8.8.8', '1.1.1.1', '192.168.1.1'):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((probe, 9))        # no envia paquetes; solo fija la ruta
            ip = s.getsockname()[0]
            s.close()
            if ip and not ip.startswith('127.'):
                return ip
        except OSError:
            continue
    # respaldo: primera IPv4 privada del hostname
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip.startswith(('10.', '192.168.')) or ip.startswith(tuple('172.%d.' % n for n in range(16, 32))):
                return ip
    except OSError:
        pass
    return None


# ----------------------------------------------------------------------------- SQLite
def db_init():
    con = sqlite3.connect(DB_PATH)
    con.executescript("""
        CREATE TABLE IF NOT EXISTS config   (clave TEXT PRIMARY KEY, valor TEXT);
        CREATE TABLE IF NOT EXISTS sesiones (id INTEGER PRIMARY KEY AUTOINCREMENT,
                        inicio TEXT, fin TEXT, host TEXT, captura TEXT, divert INTEGER,
                        conexiones INTEGER DEFAULT 0, resultado TEXT);
        CREATE TABLE IF NOT EXISTS eventos  (id INTEGER PRIMARY KEY AUTOINCREMENT,
                        sesion INTEGER, t TEXT, tipo TEXT, detalle TEXT);
    """)
    con.commit()
    return con

def cfg_set(con, clave, valor):
    con.execute('INSERT INTO config(clave,valor) VALUES(?,?) '
                'ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor', (clave, str(valor)))
    con.commit()

def cfg_get(con, clave, default=None):
    row = con.execute('SELECT valor FROM config WHERE clave=?', (clave,)).fetchone()
    return row[0] if row else default

def ev(con, sesion, tipo, detalle=''):
    con.execute('INSERT INTO eventos(sesion,t,tipo,detalle) VALUES(?,?,?,?)',
                (sesion, time.strftime('%Y-%m-%d %H:%M:%S'), tipo, str(detalle)))
    con.commit()
    print('[%s] %s %s' % (time.strftime('%H:%M:%S'), tipo, detalle), flush=True)


# ----------------------------------------------------------------------------- server.txt
def read_server_txt():
    return SERVER_TXT.read_text(encoding='utf-8', errors='ignore') if SERVER_TXT.exists() else None

def backup_server_txt():
    original = read_server_txt()
    if original is None:
        return None
    # IMPORTANTE: el respaldo va FUERA de la carpeta del juego. El launcher del juego tiene
    # un chequeo de integridad que rechaza archivos AGREGADOS dentro de su arbol (Img\...).
    bak = ROOT / 'server.txt.bak-launcher'
    if not bak.exists():                       # no pisar un respaldo previo
        bak.write_text(original, encoding='utf-8')
    return original

def write_server_txt(ip):
    """Apunta Broker y Buddy a 'ip', manteniendo los puertos reales."""
    txt = ('[BrokerServer]\nIP = "%s"\nPort = %d\n\n'
           '[BuddyServer]\nIP = "%s"\nPort = %d\n\n'
           '[GlobalSetting]\nWaitDBPopupTime = 7\n'
           % (ip, REAL_PORTS['broker'], ip, REAL_PORTS['buddy']))
    SERVER_TXT.write_text(txt, encoding='utf-8')

def restore_server_txt(original):
    if original is not None:
        SERVER_TXT.write_text(original, encoding='utf-8')


# ----------------------------------------------------------------------------- Servicios locales
class LocalServices:
    """Buddy REAL + Broker/Principal (replay clave-fija), en 0.0.0.0 y PUERTOS REALES.
    Corre en su propio hilo con un bucle asyncio. Registra eventos en session_dir."""
    def __init__(self, capture_dir, session_dir, host='0.0.0.0'):
        self.capture_dir = capture_dir
        self.session_dir = Path(session_dir)
        self.host = host
        self.loop = None
        self.thread = None
        self.ready = threading.Event()

    def _run(self):
        os.environ.setdefault('WV_NIVELES', '1')        # niveles por experiencia (tabla de Softnyx)
        import local_lobby, buddy_service
        lan = physical_adapter_ip()
        local_lobby.IP_LAN = bytes(int(x) for x in lan.split('.')) if lan else None
        loop = asyncio.new_event_loop(); asyncio.set_event_loop(loop); self.loop = loop
        async def go():
            self.session_dir.mkdir(parents=True, exist_ok=True)
            buddy = await buddy_service.start_service(
                REAL_PORTS['buddy'], log_path=self.session_dir / 'buddy-events.jsonl', host=self.host)
            broker = await local_lobby.stub_service(
                REAL_PORTS['broker'], local_lobby.recorded_server_bytes(self.capture_dir, 39701),
                self.session_dir, 'broker', ordered=True, host=self.host)
            # Principal PETICION-RESPUESTA: entrega la rafaga inicial (login + lista de salas)
            # y luego responde a cada peticion del cliente con el opcode emparejado.
            grupos, next_seq, rmap, roster = local_lobby.principal_responder_data(self.capture_dir, 39702)
            main = await local_lobby.principal_server(
                REAL_PORTS['main'], grupos, next_seq, rmap, roster, self.session_dir, 'main', host=self.host)
            try:                                        # la ventana RANK del juego; sin ella todo lo demas anda
                import ranking_web
                await ranking_web.start_service(host=self.host)
            except OSError as e:
                print('Ranking apagado:', e, flush=True)
            self.ready.set()
            async with buddy, broker, main:
                await asyncio.gather(buddy.serve_forever(), broker.serve_forever(), main.serve_forever())
        try:
            loop.run_until_complete(go())
        except (asyncio.CancelledError, RuntimeError):
            pass

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.ready.wait(10)

    def stop(self):
        if self.loop:
            self.loop.call_soon_threadsafe(self.loop.stop)


def sin_seleccion():
    """Quita la "edicion rapida" de la consola: con un clic dentro, Windows congela el programa en su siguiente print
    y el servidor dejaba de ver stop.request (16/12)."""
    if os.name != 'nt':
        return
    import ctypes
    k = ctypes.WinDLL('kernel32'); k.GetStdHandle.restype = ctypes.c_void_p
    h = ctypes.c_void_p(k.GetStdHandle(-10)); modo = ctypes.c_uint32()
    if k.GetConsoleMode(h, ctypes.byref(modo)):
        k.SetConsoleMode(h, (modo.value & ~0x40) | 0x80)      # sin QUICK_EDIT; EXTENDED_FLAGS para que valga


def count_connections(session_dir):
    """Cuenta conexiones entrantes vistas por los servicios locales (eventos connect/recv/challenge)."""
    total = 0
    for name in ('broker-events.jsonl', 'buddy-events.jsonl', 'main-events.jsonl'):
        f = Path(session_dir) / name
        if not f.exists():
            continue
        for line in f.read_text(encoding='utf-8', errors='ignore').splitlines():
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get('ev') in ('connect', 'recv') or r.get('event') in ('challenge_issued', 'buddy_exchange_validated'):
                total += 1
    return total


# ----------------------------------------------------------------------------- WinDivert (red de seguridad)
def start_divert(host, session_dir, all_processes=False):
    """Refleja cualquier salida a 149.34.50.94:{39701,39702,39704} hacia los servicios locales.
    Garantia de 'sin reenvio en linea'. Requiere admin. Devuelve el objeto Proxy o None.
    all_processes=True: redirige TODO proceso que vaya a esa IP (incluye el juego en Sandboxie,
    cuya ruta de ejecutable es virtual y no coincide con la lista blanca normal)."""
    import transparent_proxy as tp
    allowed = GAME_BIN_PATHS + (['*'] if all_processes else [])
    proxy = tp.Proxy(SERVER_IP, dict(PROXY_PORTS), allowed, Path(session_dir) / 'divert',
                     upstreams={39701: (host, 39701), 39702: (host, 39702), 39704: (host, 39704)})
    proxy.start()
    return proxy

def divert_flows(proxy):
    try:
        return len(proxy.flows)
    except Exception:
        return 0


# ----------------------------------------------------------------------------- Juego
def launch_game(no_game, instances=1):
    if no_game:
        print('(--no-game) No se lanza el juego. Inicialo tu cuando quieras.', flush=True)
        return None
    exe = GAME_EXE if GAME_EXE.exists() else None
    if not exe:
        print('AVISO: no encuentro WolfVeterano.exe; lanzalo tu manualmente.', flush=True)
        return None
    # cwd en la carpeta del juego para que encuentre sus recursos y el server.txt
    procs = []
    for k in range(max(1, instances)):
        procs.append(subprocess.Popen([str(exe)], cwd=str(GAME_DIR)))
        if k + 1 < instances:
            print('Instancia %d lanzada; esperando antes de la siguiente...' % (k + 1), flush=True)
            time.sleep(3)
    return procs


# ----------------------------------------------------------------------------- Principal
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--capture', default='proxy-game-20261117-123605-A1',
                    help='carpeta proxy-game-* con las respuestas grabadas del servidor')
    ap.add_argument('--seconds', type=int, default=300)
    ap.add_argument('--host-first', default='127.0.0.1', help='IP a probar primero')
    ap.add_argument('--watchdog', type=int, default=45, help='segundos sin conexion antes de cambiar a IP LAN')
    ap.add_argument('--no-game', action='store_true')
    ap.add_argument('--no-divert', action='store_true')
    ap.add_argument('--instances', type=int, default=1, help='cuantas instancias del juego lanzar')
    ap.add_argument('--all-processes', action='store_true', help='WinDivert redirige TODO proceso (incluye el juego en Sandboxie)')
    args = ap.parse_args()

    # 1) UAC: relanzarse elevado si hace falta.
    if elevate():
        return 0                      # esta instancia (no elevada) termina; sigue la elevada

    cap = (ROOT / args.capture) if not os.path.isabs(args.capture) else Path(args.capture)
    if not cap.exists():
        print('ERROR: no existe la captura %s' % cap, flush=True)
        return 1

    free_ports(list(REAL_PORTS.values()))     # liberar puertos de instancias previas colgadas
    con = db_init()
    session_dir = ROOT / ('launcher-session-' + time.strftime('%Y%m%d-%H%M%S'))
    session_dir.mkdir(parents=True, exist_ok=True)
    lan_ip = physical_adapter_ip()
    cur = con.execute('INSERT INTO sesiones(inicio,host,captura,divert) VALUES(?,?,?,?)',
                      (time.strftime('%Y-%m-%d %H:%M:%S'), args.host_first, str(cap), 0 if args.no_divert else 1))
    con.commit(); sid = cur.lastrowid
    cfg_set(con, 'ultima_captura', str(cap))
    cfg_set(con, 'ip_lan_detectada', lan_ip or '(no detectada)')
    ev(con, sid, 'inicio', 'host_first=%s  lan=%s  captura=%s' % (args.host_first, lan_ip, cap.name))

    # IMPORTANTE: con WinDivert NO se toca server.txt. El juego usa la IP original
    # (149.34.50.94) y WinDivert la refleja a los servicios locales. Modificar server.txt
    # dispara el chequeo de integridad del launcher ("archivo cambiado"). Solo el modo
    # directo (--no-divert) necesita reescribir server.txt.
    touch_txt = args.no_divert
    original_server_txt = backup_server_txt() if touch_txt else None

    services = None; proxy = None; game = None; current_host = args.host_first
    try:
        sin_seleccion()
        # 2) Servicios locales en 0.0.0.0 (cubren 127.0.0.1 y la IP LAN a la vez).
        services = LocalServices(str(cap), session_dir, host='0.0.0.0')
        services.start()
        ev(con, sid, 'servicios', 'Buddy/Broker/Principal escuchando en 0.0.0.0:%s' % list(REAL_PORTS.values()))

        # 3) server.txt: SOLO en modo directo. Con WinDivert se deja INTACTO.
        if touch_txt and original_server_txt is not None:
            write_server_txt(current_host)
            ev(con, sid, 'server_txt', 'apuntado a %s (modo directo)' % current_host)
        else:
            ev(con, sid, 'server_txt', 'intacto (WinDivert redirige sin tocarlo)')

        # 4) Red de seguridad WinDivert (salida al servidor real -> local).
        if not args.no_divert:
            try:
                proxy = start_divert('127.0.0.1', session_dir, all_processes=args.all_processes)
                ev(con, sid, 'windivert', 'activo%s: %s:* -> servicios locales' % (' (todo proceso)' if args.all_processes else '', SERVER_IP))
            except Exception as e:
                ev(con, sid, 'windivert_error', str(e))
                proxy = None

        # 5) Lanzar el juego (el login lo hace el usuario).
        game = launch_game(args.no_game, instances=args.instances)
        ev(con, sid, 'juego', ('lanzado x%d' % args.instances) if game else 'no lanzado (hazlo tu)')
        print('\n>>> Inicia sesion en el juego. Observando conexiones locales... <<<\n', flush=True)

        # 6) Vigilante: esperar la primera conexion; si no llega, cambiar a IP LAN.
        switched = False
        deadline = time.monotonic() + min(max(args.seconds, 1), 36000)  # tope ampliado (10h) para pruebas largas
        t_watch = time.monotonic() + args.watchdog
        stop_file = session_dir / 'stop.request'
        while time.monotonic() < deadline:
            if stop_file.exists():
                ev(con, sid, 'parada', 'stop.request'); break
            conns = count_connections(session_dir) + (divert_flows(proxy) if proxy else 0)
            con.execute('UPDATE sesiones SET conexiones=? WHERE id=?', (conns, sid)); con.commit()
            # cambio a IP LAN si no hubo conexiones en la ventana y probamos loopback
            if (not switched and touch_txt and conns == 0 and current_host.startswith('127.')
                    and time.monotonic() > t_watch and original_server_txt is not None):
                if lan_ip:
                    current_host = lan_ip
                    write_server_txt(lan_ip)
                    con.execute('UPDATE sesiones SET host=? WHERE id=?', (lan_ip, sid)); con.commit()
                    ev(con, sid, 'fallback_lan',
                       'sin conexiones en %ss; el juego pudo rechazar 127.0.0.1. server.txt -> %s. '
                       'CIERRA y vuelve a abrir el juego para reconectar.' % (args.watchdog, lan_ip))
                else:
                    ev(con, sid, 'fallback_lan_fallido', 'no se detecto IP de adaptador fisico')
                switched = True
            elif conns > 0 and not switched:
                ev(con, sid, 'conexion', '%d conexion(es) local(es) vistas en %s' % (conns, current_host))
                switched = True            # ya conecto; no cambiar
            time.sleep(1.0)

        final_conns = count_connections(session_dir) + (divert_flows(proxy) if proxy else 0)
        resultado = 'conexiones=%d host=%s' % (final_conns, current_host)
        con.execute('UPDATE sesiones SET fin=?, conexiones=?, resultado=? WHERE id=?',
                    (time.strftime('%Y-%m-%d %H:%M:%S'), final_conns, resultado, sid)); con.commit()
        ev(con, sid, 'fin', resultado)

    except KeyboardInterrupt:
        ev(con, sid, 'interrumpido', 'Ctrl+C')
    finally:
        # 7) Restaurar y cerrar.
        if touch_txt and original_server_txt is not None:
            restore_server_txt(original_server_txt)
            ev(con, sid, 'server_txt', 'restaurado al original')
        if proxy:
            try: proxy.close()
            except Exception: pass
        if services:
            services.stop()
        print('\nFIN. Sesion: %s | BD: %s' % (session_dir, DB_PATH), flush=True)
        print('Revisa evidencia de NO reenvio en linea con:  netstat -ano | findstr "149.34.50.94"', flush=True)
        con.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
