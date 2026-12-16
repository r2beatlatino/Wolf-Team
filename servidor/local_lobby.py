"""Servidor local del lobby (loopback). Emulacion hasta la lista de salas.
- Buddy (19704): servicio REAL reconstruido (buddy_service), genera retos nuevos. FUNCIONA con el cliente real.
- Broker (19701): reproduccion ORDENADA (una respuesta del servidor por cada mensaje del cliente).
  FUNDAMENTO: el cifrado de Broker usa clave FIJA por semilla embebida (ver broker/PROTOCOLO.md),
  por lo que los bytes cifrados del servidor grabados los acepta un cliente NUEVO (mismo contexto,
  checksum valido). Validacion con cliente real: PENDIENTE (broker/EJECUTAR.md).
- Principal (19702): reproduccion ordenada (misma base; aun por validar en detalle).
Uso: python local_lobby.py --capture <carpeta proxy-game-*>  [--session <dir salida>]
Solo loopback. No hace conexiones salientes.
"""
import asyncio, argparse, json, time, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import buddy_service
import cuentas_db
import reglas_sala
import modulos_ctx
import importlib

# MODULOS CON ESTADO (Bloques 3/7): inventario y tienda, regalos, pride. Cada uno expone
# OPS = {(b2,b1): handler(ctx, body)} y opcionalmente al_login(ctx) / crear_tablas(con).
# Si un modulo falta o falla al cargar, el servidor sigue como antes (respuestas grabadas).
MODULOS = []
for _nm in ('inventario', 'regalos', 'pride', 'usar_items', 'eventos', 'ruleta', 'retos', 'faccion'):
    try:
        MODULOS.append(importlib.import_module(_nm))
    except Exception as _e:          # no existe todavia o tiene un error: se avisa y se sigue
        print(f'[local_lobby] modulo {_nm} no cargado: {_e!r}')

def recorded_server_bytes(capture_dir, port):
    """Devuelve la lista de respuestas del servidor (en orden) para ese puerto, de una captura."""
    jsonl = Path(capture_dir) / 'private-streams.jsonl'
    out = []
    if jsonl.exists():
        for line in jsonl.read_text(encoding='utf-8', errors='ignore').splitlines():
            try: r = json.loads(line)
            except Exception: continue
            if r.get('kind') == 'data' and r.get('server_port') == port and r.get('direction') == 'server_to_client':
                out.append(bytes.fromhex(r['hex']))
    return out


def _load_type3():
    """Importa el cifrador type-3 (en broker/)."""
    bk = str(Path(__file__).resolve().parent / 'broker')
    if bk not in sys.path:
        sys.path.insert(0, bk)
    import type3_cipher
    return type3_cipher


def principal_resequenced(capture_dir, port=39702):
    """Principal local: usa los GRUPOS grabados originales (bytes idénticos, ya con seq
    contigua 0..N-1, los mismos que llegaban al lobby) y añade un generador de ACKs de
    latido que CONTINUA la secuencia (seq=N, N+1, ...). Devuelve (grupos, next_seq, ack_make).

    Importante: el conteo de mensajes se hace sobre el STREAM COMPLETO concatenado (no por
    trozo TCP), porque un mensaje grande (la lista de salas) se parte en varios trozos."""
    t3 = _load_type3()
    groups = server_groups(capture_dir, port)        # bytes originales (proven: llega al lobby)
    # stream completo del servidor para contar mensajes y hallar el ACK
    full = b''.join(bytes.fromhex(r['hex'])
                    for r in (json.loads(l) for l in
                              (Path(capture_dir) / 'private-streams.jsonl').read_text(
                                  encoding='utf-8', errors='ignore').splitlines())
                    if r.get('kind') == 'data' and r.get('server_port') == port
                    and r.get('direction') == 'server_to_client')
    ACK_BODY = bytes.fromhex('00000000001000000000000000000000')
    off = 0; seq = 0; ack_tpl = None
    pushes = []   # mensajes de actualizacion (empujones) para repetir periodicamente
    while off < len(full):
        m = t3.decrypt_message(full[off:])
        if m is None or m['total'] <= 0 or off + m['total'] > len(full): break
        h = m['header']; body = m['body']
        if body[:16] == ACK_BODY and ack_tpl is None:
            ack_tpl = (h[0], h[1], h[2])
        # pool de empujones: mensajes de actualizacion de tamano pequeno/medio (no la lista
        # de salas gigante, no los ACK constantes). El servidor real los empuja cada pocos s.
        if 0 < len(body) <= 2048 and body[:16] != ACK_BODY:
            pushes.append((h[0], h[1], h[2], body))
        seq += 1; off += m['total']
    if ack_tpl is None:
        ack_tpl = (0x00, 0x3f, 0x14)
    b0, b1, b2 = ack_tpl
    def ack_make(s):
        return t3.encrypt_message(b0, b1, b2, s, ACK_BODY)
    def make_push(idx, s):
        pb0, pb1, pb2, pbody = pushes[idx % len(pushes)]
        return t3.encrypt_message(pb0, pb1, pb2, s, pbody)
    return groups, seq, ack_make, (make_push if pushes else None)


import re as _re

def _frame_server_msgs(buf, t3):
    """Decodifica mensajes de servidor concatenados -> lista de dict(b0,b1,b2,body)."""
    out = []; off = 0
    while off < len(buf):
        m = t3.decrypt_message(buf[off:])
        if m is None or m['total'] <= 0 or off + m['total'] > len(buf): break
        h = m['header']
        out.append({'b0': h[0], 'b1': h[1], 'b2': h[2], 'body': m['body']})
        off += m['total']
    return out


def _roster_from(msgs):
    """Nombres de jugador/sala grabados (para reemplazarlos por el jugador real)."""
    roster = set()
    for m in msgs:
        if m['b2'] in (0x15, 0x13):
            b = m['body']; i = 0
            while i < len(b) - 1:
                L = b[i]
                if 3 <= L <= 16 and i + 1 + L <= len(b):
                    c = b[i + 1:i + 1 + L]
                    if _re.fullmatch(rb'[A-Za-z0-9_\- ]{%d}' % L, c):
                        roster.add(c.decode()); i += 1 + L; continue
                i += 1
    return roster


def _fit(n, username, utf16):
    u = (username.encode('utf-16-le') if utf16 else username.encode('latin1', 'ignore'))
    if len(u) >= n:
        return u[:n - (n % 2)] + (b'\0' * (n % 2)) if utf16 else u[:n]
    if utf16:
        return u + b' \0' * ((n - len(u)) // 2)
    return u + b' ' * (n - len(u))


def rewrite_names(body, username, roster):
    """Reemplaza cada nombre grabado (ASCII y UTF-16, con prefijo de longitud) por `username`,
    MANTENIENDO la longitud (relleno/truncado) para no romper la estructura. Asi el cliente
    muestra el jugador REAL en vez de la grabacion, y el mensaje sigue siendo valido."""
    if not username:
        return body
    b = bytearray(body)
    for nm in roster:
        for utf16 in (False, True):
            raw = nm.encode('utf-16-le') if utf16 else nm.encode('latin1', 'ignore')
            pat = bytes([len(raw)]) + raw
            j = b.find(pat)
            while j >= 0:
                b[j + 1:j + 1 + len(raw)] = _fit(len(raw), username, utf16)
                j = b.find(pat, j + 1 + len(raw))
    return bytes(b)


def principal_responder_data(capture_dir, port=39702):
    """Datos para el servidor PETICION-RESPUESTA, A NIVEL DE MENSAJE (para poder inyectar el
    jugador real):
      - groups_msgs: lista de grupos; cada grupo = lista de dict(b0,b1,b2,body) (linea de tiempo).
      - next_seq: numero total de mensajes de servidor.
      - rmap: {(b2,b1): [dict,...]} mensajes por OPCODE (respuesta = req_b1+1).
      - roster: nombres grabados (para reemplazar por el jugador real)."""
    t3 = _load_type3()
    jsonl = Path(capture_dir) / 'private-streams.jsonl'
    rows = [r for r in (json.loads(l) for l in jsonl.read_text(encoding='utf-8', errors='ignore').splitlines())
            if r.get('kind') == 'data' and r.get('server_port') == port]
    groups = []; pend = b''
    for r in rows:
        if r['direction'] == 'server_to_client':
            pend += bytes.fromhex(r['hex'])
        else:
            if pend:
                groups.append(_frame_server_msgs(pend, t3)); pend = b''
    if pend:
        groups.append(_frame_server_msgs(pend, t3))
    groups = [g for g in groups if g]
    seq = 0; allmsgs = []
    for g in groups:
        for m in g:
            allmsgs.append(m); seq += 1
    # rmap APRENDIDO: emparejamiento REAL peticion->respuesta (opcodes reales, no req_b1+1).
    # Se aprende de la captura LARGA (sesion sana de 350s, tiene el juego de peticiones completo)
    # y, de respaldo, de la propia captura. Clave = (req_b2,req_b1); valor = lista de OCURRENCIAS,
    # cada ocurrencia = lista de (resp_b0, resp_b1, resp_body) a devolver en ese turno.
    rmap = {}
    refs = _find_reference_captures(capture_dir)
    for cap in refs + [capture_dir]:
        learned = learn_rmap(cap, port)
        for k, occ in learned.items():
            rmap.setdefault(k, occ)   # 1a captura que define una clave gana; las demas rellenan
    return groups, seq, rmap, _roster_from(allmsgs)


def _find_reference_captures(capture_dir):
    """Capturas de referencia (hermanas) para aprender respuestas. SALA primero (tiene el flujo
    de crear/entrar a sala y el keep-alive en-sala), luego LARGA (lobby largo). Asi el servidor
    local sabe responder tanto el lobby como la creacion/estancia en sala."""
    p = Path(capture_dir)
    base = p.parent if p.name else p
    out = []
    for pat in ('proxy-game-*JOIN*', 'proxy-game-*SALA*', 'proxy-game-*LARGA*'):
        for d in sorted(base.glob(pat)):
            if (d / 'private-streams.jsonl').exists() and str(d) not in out:
                out.append(str(d))
    return out


def _decode_dir_msgs(capture_dir, direction, port, t3):
    """Descifra, en orden, los mensajes de una direccion (framing contiguo, valida checksum)."""
    jsonl = Path(capture_dir) / 'private-streams.jsonl'
    rows = [r for r in (json.loads(l) for l in jsonl.read_text(encoding='utf-8', errors='ignore').splitlines())
            if r.get('kind') == 'data' and r.get('server_port') == port and r.get('direction') == direction]
    buf = b''; out = []
    for r in rows:
        buf += bytes.fromhex(r['hex'])
        while len(buf) >= 8:
            m = t3.decrypt_message(buf)
            if not m or m['total'] > len(buf): break
            if not m['checksum_ok'] or m['body_len'] > 65536:
                buf = b''; break          # desalineado: cortamos esta direccion
            h = m['header']
            out.append((r['time'], h[0], h[2], h[1], m['body']))
            buf = buf[m['total']:]
    return out


def learn_rmap(capture_dir, port=39702):
    """Aprende el mapa REAL peticion->respuesta de una captura. Agrupa la linea de tiempo en
    rafagas (cliente / servidor) y, en cada par (rafaga_cliente -> rafaga_servidor), empareja
    las respuestas con las peticiones de la MISMA categoria (b2) por orden. Excluye el login
    (13/00, se entrega por 'groups') y el latido in-room (12/02, sin respuesta)."""
    from collections import defaultdict
    t3 = _load_type3()
    cli = [(t, 'C', b0, b2, b1, body) for (t, b0, b2, b1, body) in _decode_dir_msgs(capture_dir, 'client_to_server', port, t3)]
    srv = [(t, 'S', b0, b2, b1, body) for (t, b0, b2, b1, body) in _decode_dir_msgs(capture_dir, 'server_to_client', port, t3)]
    ev = sorted(cli + srv, key=lambda e: e[0])
    bursts = []; cur = None
    for e in ev:
        if cur and cur[0] == e[1]: cur[1].append(e)
        else: cur = (e[1], [e]); bursts.append(cur)
    EXCL = {(0x13, 0x00), (0x12, 0x02)}
    rmap = {}
    for i in range(len(bursts) - 1):
        if bursts[i][0] != 'C' or bursts[i + 1][0] != 'S': continue
        reqs = bursts[i][1]; resps = bursts[i + 1][1]
        order = defaultdict(list)              # b2 -> [(req_b2,req_b1), ...] en orden
        for (_, _, _, b2, b1, _) in reqs:
            order[b2].append((b2, b1))
        resp_by = defaultdict(list)            # b2 -> [(resp_b0,resp_b1,body), ...]
        for (_, _, b0, b2, b1, body) in resps:
            resp_by[b2].append((b0, b1, body))
        for b2, keys in order.items():
            bucket = [[] for _ in keys]
            for j, triple in enumerate(resp_by.get(b2, [])):
                bucket[min(j, len(keys) - 1)].append(triple)
            for key, resp in zip(keys, bucket):
                if key in EXCL or not resp: continue
                rmap.setdefault(key, []).append(resp)
    return rmap


def _frame_client(buf, t3):
    """Enmarca mensajes completos del cliente en buf. Devuelve (lista[(b2,b1,wire)], resto)."""
    out = []; off = 0
    while off + 8 <= len(buf):
        P = t3.transform(t3.decrypt_block(buf[off:off + 8]))
        if not ((sum(P[:7]) & 0xff) == P[7]):      # cabecera no valida -> esperar mas bytes
            break
        blen = (P[5] | (P[6] << 8)) * 16
        if off + 8 + blen > len(buf): break
        out.append((P[2], P[1], buf[off:off + 8 + blen])); off += 8 + blen
    return out, buf[off:]


# Cabecera de 17 bytes de un mensaje b2=15 (de D1), con byte[2]=COUNT puesto a 1.
_B15_HEAD1 = bytes.fromhex('000001015a0900003d0000000000000000')

def make_player_room_body(name):
    """GENERA el cuerpo de un mensaje b2=15 con UNA sola entrada: el jugador `name`
    (ASCII + UTF-16 + stats en cero). No reproduce la grabacion: lo fabrica."""
    nm = name.encode('latin1', 'ignore')[:16]
    u16 = name.encode('utf-16-le')
    entry = bytes([len(nm)]) + nm + bytes([len(u16)]) + u16 + b'\x00' * 20
    return _B15_HEAD1 + entry


def make_empty_roomlist_body():
    """Lista de salas VACIA (b2=16 b1=01): COUNT=0. Solo apareceran las que el jugador cree."""
    return b'\x00\x00\x00\x00\x00\x00'

# Bloque de campos REAL de una sala valida ("Espera 1/2", de A1): max=2/actual=1, etc.
_ROOM_FIELD = bytes.fromhex('0100070200000005580264000200c000020100000042000100')

def make_roomlist_body(roomname):
    """Lista de salas (b2=16 b1=01) con UNA sala valida de nombre `roomname`, reutilizando un
    bloque de campos REAL (estructura valida). Asi el lobby muestra TU sala, no las grabadas."""
    nm = roomname.encode('utf-16-le')[:120]
    return b'\x00\x00\x00\x01\x00\x00' + bytes([len(nm)]) + nm + _ROOM_FIELD


def _room_field_from_config(cfg, cur):
    """Deriva el bloque de campos de la LISTA (16/01) desde la config REAL del mensaje de
    crear-sala (16/0c, bytes tras el titulo). Validado byte a byte contra capturas: asi la
    lista muestra el mapa/modo/jugadores REALES de la sala, no un relleno grabado."""
    if isinstance(cfg, dict):          # config ya separada (parse_room_cfg): sirve con contraseña
        r = cfg['rest']
        return (bytes([0, 0]) + r[0:6] + cfg['tiempo'] + r[9:15] + bytes([r[15], cur & 0xff])
                + bytes([0, 0, 0]) + bytes.fromhex('4200') + bytes([cur & 0xff, 0]))
    if not cfg or len(cfg) < 17:
        return _ROOM_FIELD
    return (bytes([0, 0]) + cfg[1:7] + bytes.fromhex('58026400') + bytes.fromhex('0200c000')
            + bytes([cfg[16], cur & 0xff]) + bytes([0, 0, 0]) + bytes.fromhex('4200')
            + bytes([cur & 0xff, 0]))


def make_roomlist_body_multi(rooms_info):
    """Lista de salas (b2=16 b1=01). ESTRUCTURA REAL (KICK): el NUMERO de cada sala va ANTES
    de su nombre: el de la 1ra en la cabecera `00 00 00 [COUNT] [no 2B]`, y el de las
    siguientes en los 2 ultimos bytes del bloque de la sala anterior (la ultima lleva 00 00).
    El cliente manda ese numero al UNIRSE (16/06, byte 0).
    `rooms_info` = lista de (nombre, bloque25) o (nombre, bloque25, numero)."""
    info = [(x[0], x[1], x[2] if len(x) > 2 else 0) for x in list(rooms_info)[:255]]
    out = bytes([0, 0, 0, len(info) & 0xff]) + ((info[0][2] if info else 0) & 0xffff).to_bytes(2, 'little')
    for i, (name, field, _no) in enumerate(info):
        nm = name.encode('utf-16-le')[:120]
        nxt = info[i + 1][2] if i + 1 < len(info) else 0
        out += bytes([len(nm)]) + nm + bytes(field[:23]) + (nxt & 0xffff).to_bytes(2, 'little')
    return out


def _parse_room_title(create_body):
    """Extrae el titulo de la sala del cuerpo de crear-sala (b2=16 b1=0c): `[len][UTF-16]`."""
    if not create_body:
        return None
    L = create_body[0]
    if 2 <= L <= 120 and 1 + L <= len(create_body) and L % 2 == 0:
        try:
            return create_body[1:1 + L].decode('utf-16-le')
        except UnicodeDecodeError:
            return None
    return None

# Ping de presencia (b2=16 b1=5b, 16B) que el servidor REAL empuja cada pocos segundos para
# mantener viva la conexion (si el cliente no recibe nada en ~25-30s, se desconecta).
_PRESENCE_PING = bytes.fromhex('00010100000000000000000000000000')  # cuerpo REAL de un 16/5b de LARGA
_LEAVE_ACK = bytes.fromhex('00010000000000000000000000000000')      # cuerpo REAL de un 16/0b (salir de sala) de SALA
# Plantillas REALES (de la captura JOIN2) para GENERAR el estado de sala (16/05) con los
# jugadores reales: bloque de config de sala (48B) y stats por jugador (89B fijos).
_ROOM_CONFIG48 = bytes.fromhex('002d1200000001050000000000580264000200c00006000000000100000000000100006f0a00003d0000000000000000')
_PLAYER_STATS89 = bytes.fromhex('000000000000009522325e9b22c0a80103701f010100000000000000000000000000000000000000000000000000000000000000000002367536750235753575000033000200000000010101630a00003d0000000000000000')

# ID DE JUGADOR (2 bytes LE): el servidor real le da a cada cuenta un ID unico (CuentaA01 = 6f0a,
# Jugador18 = 5a0a...). Viaja en el login (13/01, offset 1) y junto a cada jugador en 16/05,
# 15/03 y 16/07, siempre seguido de `00 00 3d 00`. Si dos cuentas comparten ID, el cliente
# confunde al otro jugador consigo mismo (A veia a B como 'CuentaA01').
_REC_PID = b'\x6f\x0a'                      # ID grabado (CuentaA01) que reemplazamos por el real
_PID_TAIL = b'\x00\x00\x3d\x00'

def make_pid(cid):
    """ID unico por conexion (no choca con IDs grabados 0x09xx/0x0axx)."""
    return (0x0b00 + (cid & 0xff)).to_bytes(2, 'little')

def rewrite_pid(body, b2, b1, pid):
    """Cambia el ID grabado por el ID de ESTA conexion: en el login 13/01 (offset 1) y en
    cualquier `6f0a 0000 3d00` del cuerpo."""
    if not pid:
        return body
    b = bytearray(body)
    if b2 == 0x13 and b1 == 0x01 and len(b) >= 3:
        rec = bytes(b[1:3])          # ID grabado del login (p.ej. 0838 en A1)
        b[1:3] = pid
        _REC_PIDS.add(rec)
    out = bytes(b)
    for rec in _REC_PIDS:
        out = out.replace(rec + _PID_TAIL, pid + _PID_TAIL)
    return out

_REC_PIDS = {_REC_PID}   # IDs grabados conocidos (se agregan los que traiga el login)

def _pl(p, i=0):
    """Normaliza un jugador a (nombre, pid, equipo, posicion). Acepta 'nombre',
    ('nombre', pid) o ('nombre', pid, equipo, pos). Por defecto reparte alternando:
    i=0 rojo arriba, i=1 azul arriba, i=2 rojo 2do..."""
    if isinstance(p, str):
        p = (p,)
    nm = p[0]; pid = p[1] if len(p) > 1 else None
    team = p[2] if len(p) > 2 else (1 if i % 2 == 0 else 2)
    pos = p[3] if len(p) > 3 else i // 2
    return nm, pid, team, pos

def _pl_idx(p, i):
    """Numero de jugador: 5to elemento de la tupla si viene, si no la posicion en la lista."""
    return p[4] if (not isinstance(p, str) and len(p) > 4) else i

def _pl_udp(p):
    """Direccion UDP del jugador (12 bytes): 6to elemento de la tupla si viene."""
    return p[5] if (not isinstance(p, str) and len(p) > 5 and p[5]) else None

# ---- BLOQUE 4: la PARTIDA va por UDP directo entre los juegos (captura PARTIDA) ----
# Cada juego avisa su direccion UDP al entrar (12/00: ip_publica4 puerto2 ip_privada4 puerto2,
# puertos big-endian). El servidor la pone en la ficha de cada jugador como 12 bytes:
# [ip de apoyo 4][puerto 2][ip privada 4][puerto 2]. En local (misma PC/LAN) usamos la
# direccion PRIVADA en ambos lugares para que los juegos se encuentren directo.
# ---- OTRA PC DE LA CASA: sin WinDivert, su juego va directo a la IP de esta PC (la pone jugar.py en su server.txt).
# Los mensajes que le dicen a que servidor conectarse llevan la IP del Veterano en binario: 11/01 y 11/05 (entrada),
# 13/09 y 05/0c (principal). A una conexion de otra PC se le pone la IP por la que entro; a las de esta, nada.
# 13/01 NO se cambia: es el servicio UDP 39703, donde el juego pregunta su direccion antes de mandar 12/00. Aqui no hay
# nadie que conteste y el juego se quedaba cargando (visto con otra PC, 16/12). Va al original, como en esta PC.
# PENDIENTE: contestarlo aqui (pregunta de 20 bytes con cifrado propio, sin descifrar).
IP_VETERANO = bytes([149, 34, 50, 94])
CON_IP = {(0x11, 0x01), (0x11, 0x05), (0x13, 0x09), (0x05, 0x0c)}


# Las dos PC tienen que recibir la MISMA direccion del servidor: con 149.34.50.94 aqui y la de casa alla, el saludo UDP
# entre los juegos se rechazaba en los dos sentidos y salia C114. Con la misma, partida entera entre
# dos PC (16/12, medido). PROBABLE: entra en el cifrado del saludo. La pone launcher.py.
IP_LAN = None


def ip_para(writer):
    """IP de esta PC vista desde la conexion (4 bytes); para un juego de esta misma PC, IP_LAN."""
    try:
        lejos, aqui = (writer.get_extra_info(k)[0] for k in ('peername', 'sockname'))
        if lejos.startswith('127.') or lejos == aqui:
            return IP_LAN
        return bytes(int(x) for x in aqui.split('.'))
    except (TypeError, ValueError, AttributeError):
        return None


def con_ip(b2, b1, body, ip):
    return bytes(body).replace(IP_VETERANO, ip) if ip and (b2, b1) in CON_IP else body


def cable_con_ip(cable, ip):
    """Lo mismo con mensajes ya cifrados (la entrada contesta los grabados tal cual)."""
    if not ip:
        return cable
    t3 = _load_type3(); out, o = b'', 0
    while o < len(cable):
        m = t3.decrypt_message(cable[o:])
        if not m or not m['checksum_ok'] or o + m['total'] > len(cable):
            return out + cable[o:]
        h, trozo = m['header'], cable[o:o + m['total']]
        nuevo = con_ip(h[2], h[1], m['body'], ip)
        out += trozo if nuevo == m['body'] else t3.encrypt_message(h[0], h[1], h[2], h[3] | h[4] << 8, nuevo)
        o += m['total']
    return out


# ---- PUENTE DE PARTIDA: entre dos PC el camino directo fallaba (C114 a los 15-20 s de entrar a la sala, 16/12). El real
# da a cada jugador una direccion de apoyo suya (149.34.50.94:397xx en las fichas); aqui igual: un puerto UDP por jugador,
# y lo que llega a el se le reenvia desde el puerto de quien lo manda. Solo entre PC distintas.
PUENTE_PUERTOS = range(39710, 39810)


class Puente(asyncio.DatagramProtocol):
    """Puerto de apoyo del jugador `cid`."""
    def __init__(self, conns, cid, avisar):
        self.conns, self.cid, self.avisar, self.vistos = conns, cid, avisar, set()

    def connection_made(self, transport):
        self.transport = transport

    def error_received(self, exc):       # Windows avisa asi de un puerto cerrado al otro lado: se sigue
        pass

    def datagram_received(self, data, addr):
        de = next((c for c, k in self.conns.items() if udp_privada(k['user'].get('udp')) == addr[:2]), None)
        otro = self.conns.get(de, {}).get('puente')
        destino = udp_privada(self.conns.get(self.cid, {}).get('user', {}).get('udp'))
        if (addr if de is None else de) not in self.vistos and len(self.vistos) < 50:
            self.vistos.add(addr if de is None else de)
            self.avisar({'t': time.time(), 'ev': 'puente' if otro and destino else 'puente_DESCONOCIDO',
                         'de': de, 'a': self.cid, 'desde': f'{addr[0]}:{addr[1]}', 'bytes': len(data)})
        if otro and destino and de != self.cid:
            otro.transport.sendto(data, destino)
            self.n = getattr(self, 'n', 0) + 1
            if self.n <= 60:                # diagnostico: los primeros mensajes del saludo entre juegos
                self.avisar({'t': time.time(), 'ev': 'puente_msg', 'de': de, 'a': self.cid, 'bytes': len(data),
                             'hex': data[:48].hex()})


async def abrir_puente(conns, cid, avisar, host='0.0.0.0'):
    usados = {k['puente'].puerto for k in conns.values() if k.get('puente')}
    for puerto in PUENTE_PUERTOS:
        if puerto in usados:
            continue
        try:
            _, p = await asyncio.get_running_loop().create_datagram_endpoint(
                lambda: Puente(conns, cid, avisar), local_addr=(host, puerto))
        except OSError:
            continue
        p.puerto = puerto
        return p
    return None


def udp_privada(hello):
    """(ip, puerto) de casa que aviso el juego en 12/00, o None."""
    if not hello or len(hello) < 12:
        return None
    return '.'.join(map(str, hello[6:10])), int.from_bytes(hello[10:12], 'big')


def con_puente(body, conns, cid, ip, modo=''):
    """Cambia en las fichas la direccion de los jugadores de OTRA PC por su puerto de apoyo, para el que recibe (cid)."""
    yo = conns.get(cid, {}).get('user', {}).get('udp')
    if not yo or modo == 'directo':
        return body
    for c, k in list(conns.items()):
        el = k['user'].get('udp')
        if c == cid or not el or not k.get('puente') or (el[6:10] == yo[6:10] and modo != 'todos'):
            continue
        apoyo = (ip or yo[6:10]) + k['puente'].puerto.to_bytes(2, 'big')
        body = bytes(body).replace(udp_field_from_hello(el), apoyo + (el[6:12] if modo == 'real' else apoyo))
    return body


def udp_field_from_hello(hello):
    """12 bytes de direccion UDP para la ficha, desde el 12/00 del cliente."""
    if not hello or len(hello) < 12:
        return None
    priv = hello[6:12]
    return priv + priv

def _put_udp(stats, udp):
    """Escribe la direccion UDP en unas stats (busca la plantilla 95 22 32 5e = IP grabada)."""
    if not udp:
        return stats
    b = bytearray(stats); k = b.find(b'\x95\x22\x32\x5e')
    if k >= 0 and k + 12 <= len(b):
        b[k:k + 12] = udp
    return bytes(b)

AVISO_ABANDONO = 'PARTIDA NO VALIDA: termino por abandono del equipo rival. No se entregan GP, oro ni victoria.'
_MATCH_LOADED23 = bytes.fromhex('00015d02000002000101020000000000')   # 16/23 real
_MATCH_END27 = bytes.fromhex('0002010a050a0005000a000500000000')      # 16/27 real (fin por abandono)
_MATCH_RES33 = bytes.fromhex('0040420f000000000000000000404b4c003d000000000000000000000000000000000000000600000005000000000000')
# Resultados reales del FIN NATURAL (captura FINAL, partida terminada por tiempo):
#   16/33 al pedir resultados (16/32) y, ~10 s despues, 13/67 + 16/1b (128 B) + 16/33.
_MATCH_RES33_FIN = bytes.fromhex('00b6440f0000000000ec040000404b4c003d63020000000000000000000000000000000000100000001a000000000000')
_MATCH_RES1B = bytes.fromhex(
    '0000b6440f0000000000ec040000404b4c003d63020000000000000000000000000000000000000000000000000000000000000200d2000000a4010000a401000048030000200000000000000000000000000001b2010000640300003d0400007e09000024010000000000000000000000000000000000000000000000000000')

def make_end_body(score1, score2, ganador=None):
    """FIN DE PARTIDA (16/27), mismo formato en fin natural y por abandono:
    00 02 [ganador] [a][b] [a 2B][b 2B] [a 2B][b 2B] + 3x00. a = EQUIPO 1, b = EQUIPO 2 (igual que en
    Conquest, Destruccion e Ice Hold; ver la nota del 16/34). ganador: 1 si gana a, 2 si gana b
    (real: 0a/05 -> 01, 11/15 -> 02). Empate -> 0 (no grabado)."""
    a, b = score1 & 0xffff, score2 & 0xffff
    w = 1 if a > b else 2 if b > a else 0
    if ganador in (1, 2):                 # abandono: gana el equipo que se queda
        w = ganador
    par = a.to_bytes(2, 'little') + b.to_bytes(2, 'little')
    return (bytes([0, 2, w, a & 0xff, b & 0xff]) + par + par).ljust(16, b'\x00')

# ---------------------------------------------------------------- CONQUEST (banderas)
# Grabado online (PERFILES 02:47-03:00). Modo = resto[1] & 0x0f == 1 (Deathmatch = 2).
#   16/36 [bandera 0-4][bando] lo manda el host de la sala al capturar; bando 1/2, 0 (+ff) = neutral.
#         Respuesta: 16/37 con 16 ceros a TODOS. Bando = equipo. En Conquest el lado "a" del 16/27 y el
#         primer numero del 16/35 son el EQUIPO 1 (al reves que en Deathmatch): en la grabacion el master
#         (equipo 1, segun la marca de la kill de 02:48:52) gano las 5 rondas como "a" y gano el abandono.
#   Ronda: la gana quien tiene las 5 banderas, o mas banderas al llegar a 0 s. Empate en 0 s: sigue
#         hasta la siguiente captura que desempate O la primera kill (EX-Conquest 23:55:47). Fuera de eso
#         las kills no cuentan (16/35 lleva las RONDAS).
#   16/27 fin de ronda: 00 [ronda siguiente][ganador de la ronda 1=a 2=b][a][b][a 2B][b 2B][a 2B][b 2B].
#   16/25 ronda nueva, 10 s despues: 00 [ronda][segundos+5 2B] 02 00 01 01 02.
#   Gana la partida el PRIMERO en ganar N rondas, N = resto[5] (05 en la grabacion). Lo confirmo la
#   grabacion DESTRUCCION: con 05 termino 5-3 en la ronda 9, y con 03 el cambio de lado fue tras la ronda 2.
#   Abandono: el equipo que queda gana la ronda en curso y la partida termina (real 03:00:34).
BANDERAS = 5
EQUIPO_DE_BANDO = {1: 1, 2: 2}


# ---------------------------------------------------------------- DESTRUCCION (bomba)
# Grabado online (DESTRUCCION 20/11 23:09-23:22). Modo = resto[1] == 4. Ronda de 150 s (+5).
#   16/38 [sitio 00/01]... lo manda el master al PLANTAR -> 16/39 [00][28 = 40 s] a todos.
#         El SERVIDOR hace explotar la bomba a los 40 s: 16/3b (16 ceros) + 16/27, gana el atacante.
#   16/3a [02][01] = DESACTIVADA -> 16/3b + 16/27, gana el defensor.
#   Se acaba el tiempo sin plantar: gana el defensor. Si mueren todos los de un equipo la ronda termina
#   (con la bomba plantada y los defensores muertos gana el atacante al instante, 23:20:14).
#   Atacante = equipo 2 = lado "a" del 16/27 y primer numero del 16/35 (kill de 23:13:17).
#   CAMBIO DE LADO tras la ronda N-1 (N = rondas para ganar): a los 10 s 16/59 [00][a][b][00][b][a][00][01],
#   un 16/7d [00][jugador][equipo nuevo] por jugador y 16/a9 (ceros); 5 s despues el 16/25. Los equipos se
#   intercambian (y quedan asi en la sala) y los marcadores van con los jugadores. La cola del 16/25/16/23
#   pasa de 01 01 02 a 02 01 01 (sigue al equipo del primer jugador).
#   SUPUESTO (no grabado): si mueren todos los atacantes con la bomba plantada, la ronda sigue hasta que
#   explote o la desactiven; el abandono se trata como en Conquest.
BOMBA_SEG = 40


def modo_sala(rc):
    r = (rc or {}).get('rest') or b''
    # 0x41 = EX-Conquest (grabado MODO2 20/11 23:47): mismos mensajes que Conquest; ser lobo no pasa por el servidor.
    # 0x20 = Ice Hold y 0x80 = Caceria de Wolf (MODOS3 21/11).
    return {1: 'conquest', 0x41: 'conquest', 4: 'destruccion', 0x20: 'icehold',
            0x80: 'caceria'}.get(r[1] if len(r) > 1 else None, 'deathmatch')


def es_conquest(rc):
    return modo_sala(rc) == 'conquest'


def es_destruccion(rc):
    return modo_sala(rc) == 'destruccion'


def es_icehold(rc):
    return modo_sala(rc) == 'icehold'


def es_caceria(rc):
    return modo_sala(rc) == 'caceria'


# ---------------------------------------------------------------- ICE HOLD
# Grabado online con 3 jugadores (MODOS3 + grabacion del amigo, 21/11 15:05-15:13). Modo 0x20, ronda 120 s.
#   16/34 lo manda EL QUE MUERE: [numero del que mata][numero del que muere] (vale para todos los modos).
#         En Ice Hold el que muere queda CONGELADO. Si todos los de un equipo estan congelados, gana el otro.
#   16/62 lo manda el REVIVIDO: [numero del que revive][numero del revivido]
#         -> 16/63 a todos: 00 [revivido][equipo][posicion][el que revive].
#   Se acaba el tiempo: gana el equipo con menos congelados (15:10:37: 1 contra 1 vivos, el otro equipo
#         tenia uno congelado -> gana el equipo 1). SUPUESTO si empatan: sigue hasta la siguiente baja.
#   Rondas para ganar = resto[5] (05: termino 5-2). Sin cambio de lado.
#   El que entra a la partida empezada (16/1c) entra congelado hasta que lo revivan (B, 15:05:37 -> 15:06:43).
# CACERIA DE WOLF (0x80): con menos de 4 listos (contando al master) el 16/18 responde 16/19 a3, 16/19 ab
#   y el aviso real "Caceria: se necesitan al menos 4 jugadores LISTOS para iniciar (hay N)." (MODOS3 15:14:42).
#   La partida NO esta grabada. Del juego (0x3278b0): un equipo es humano y el otro lobo, "(Red)humanos vs(Blue)lobo".
#   Es por rondas sin revivir: gana el que elimina al otro. SUPUESTO: al acabar el tiempo gana el equipo con mas
#   vivos y, si empatan, los humanos; los lados se cambian tras la ronda N-1 como en Destruccion (si no, los
#   mismos serian lobos toda la partida).
CACERIA_MINIMO = 4
CACERIA_HUMANOS = 1                  # equipo rojo; el azul (2) es el lobo
AVISO_CACERIA = 'Caceria: se necesitan al menos 4 jugadores LISTOS para iniciar (hay {}).'


# ---------------------------------------------------------------- VOTACION PARA EXPULSAR
# Leido del cliente (nunca grabada). Numeros = los de los jugadores en la partida.
#   16/66 [objetivo][motivo]  pedir (motivo 4 = el juego solo, por mala conexion)
#   16/67 [0][quien pide][objetivo][motivo] a todos: empieza, 10 s. Error: 16/67 [codigo] solo al que pide.
#   16/68 [objetivo][0 a favor / 1 en contra / 2 abstencion]  ->  16/69 [0][objetivo][favor][contra][abst] a todos
#   16/6b [0][objetivo][1 expulsado / 0 no][favor][contra][abst] a todos; 16/6d [0][motivo] al expulsado, ya en el lobby.
# El juego exige 4 jugadores y el articulo 10039 ("Kick Vote", gasta 1) y solo deja votar al equipo del objetivo.
# SUPUESTO: el que pide cuenta como voto a favor y hace falta mas de la mitad de los companeros del objetivo.
VOTO_SEG = 10.0
VOTO_MINIMO = 4
VOTO_ARTICULO = 10039
VOTO_AUTOMATICO = 4
VOTO_NO, VOTO_EN_CURSO, VOTO_YA_RECHAZADO, VOTO_FALTA_GENTE = 0xce, 0xcf, 0xd0, 0xd1
VOTO_PAUSA_AVISO = 3.0               # SUPUESTO: lo que tarda el juego en volver al lobby


def rondas_para_ganar(rc):
    r = (rc or {}).get('rest') or b''
    return r[5] if len(r) > 5 and 1 <= r[5] <= 9 else 5


rondas_conquest = rondas_para_ganar


def make_round_end_body(siguiente, ganador, score, lado_a=1):
    """16/27 por rondas. score = {equipo: rondas}; ganador = equipo (1/2) de ESTA ronda, o None.
    lado_a = equipo que va como "a" (Conquest 1, Destruccion 2 = atacante)."""
    lado_b = 3 - lado_a
    a, b = score.get(lado_a, 0) & 0xffff, score.get(lado_b, 0) & 0xffff
    w = 1 if ganador == lado_a else 2 if ganador == lado_b else 0
    par = a.to_bytes(2, 'little') + b.to_bytes(2, 'little')
    return (bytes([0, siguiente & 0xff, w, a & 0xff, b & 0xff]) + par + par).ljust(16, b'\x00')


# Final del 16/23 y del 16/25: [cantidad de jugadores] + (numero, equipo) de cada uno. Con 2 jugadores es
# 02 00 01 01 02 (o 02 00 02 01 01 tras el cambio de lado); con 3, 03 00 01 01 02 02 02 (Ice Hold 21/11).
PARES_2 = ((0, 1), (1, 2))


def lista_equipos(pares):
    pares = list(pares)[:16]
    return bytes([len(pares)]) + b''.join(bytes([i & 0xff, e & 0xff]) for i, e in pares)


def make_new_round_body(ronda, segundos, pares=PARES_2):
    return (bytes([0, ronda & 0xff]) + (segundos & 0xffff).to_bytes(2, 'little')
            + lista_equipos(pares)).ljust(16, b'\x00')


def make_side_swap_body(a, b):
    """16/59 del cambio de lado: a/b = rondas de cada lado ANTES del cambio."""
    return bytes([0, a & 0xff, b & 0xff, 0, b & 0xff, a & 0xff, 0, 1]).ljust(16, b'\x00')


def make_loaded_body(restante, pares=None):
    """16/23 al que cargo el mapa: 00 01 [segundos que faltan 2B] 00 00 + lista de jugadores
    (real: A cargo con 0x025d=605 s, B 1.6 s despues con 0x025c=604)."""
    resto = _MATCH_LOADED23[4:] if pares is None else (b'\x00\x00' + lista_equipos(pares)).ljust(12, b'\x00')
    return bytes([0, 1]) + (max(0, int(restante)) & 0xffff).to_bytes(2, 'little') + resto

def room_time_points(rc):
    """(segundos, puntos para ganar) de la config: tiempo = rc['tiempo'], puntos = resto[9:11]
    (verificado: 64 00 = 100 al crear, 28 00 = 40 en la sala de la captura FINAL)."""
    seg, pts = 600, 100
    if rc:
        if len(rc.get('tiempo') or b'') == 2:
            seg = int.from_bytes(rc['tiempo'], 'little') or 600
        r = rc.get('rest') or b''
        if len(r) >= 11:
            pts = int.from_bytes(r[9:11], 'little') or 100
    return seg, pts

def make_score_body(score1, score2, quien_mata, quien_muere):
    """Marcador (16/35): 00 + [equipo 1 2B] + [equipo 2 2B] + [numero del que mata][numero del que muere].
    Los dos ultimos bytes REPITEN el 16/34 (Ice Hold con 3 jugadores, 21/11: 00 02, 00 01, 01 00...).
    En Deathmatch son puntos; en los modos por rondas, rondas ganadas."""
    return (bytes([0]) + (score1 & 0xffff).to_bytes(2, 'little') + (score2 & 0xffff).to_bytes(2, 'little')
            + bytes([quien_mata & 0xff, quien_muere & 0xff])).ljust(16, b'\x00')

# NOMBRE QUE SE VE (Change Call Sign, usar_items.py): la cuenta sigue siendo la clave de todo; solo al
# escribir el nombre en un mensaje se cambia por el apodo. _VISIBLE(cuenta) -> nombre a mostrar.
_VISIBLE = None
# NIVEL de cada cuenta para las listas: va justo despues del ID ([ID 2B][00 00][nivel]) en 15/03, 16/05 y 16/07.
# Real: todas las cuentas del Veterano 0x3d (61); aqui sale de la experiencia (cuentas_db.niveles_con_ranking).
_NIVEL = None

def _nivel(nm):
    try:
        return int(_NIVEL(nm)) & 0xff if (_NIVEL and nm) else 0x3d
    except Exception:
        return 0x3d

def _visible(nm):
    try:
        return (_VISIBLE(nm) or nm) if (_VISIBLE and nm) else nm
    except Exception:
        return nm

def _name_field(nm):
    # Real (PERFILES): el ASCII lleva la CUENTA ("CuentaA01") y el UTF-16 el nombre que se ve ("ApodoA01").
    a = nm.encode('latin1', 'ignore')[:16]; u = _visible(nm).encode('utf-16-le')
    return bytes([len(a)]) + a + bytes([len(u)]) + u

# PRIDE JUNTO AL JUGADOR (protocolo/amigos_pride.md 3.6, VERIFICADO en GUION): justo despues del
# nick va el pride. 15/03: [Lu nombre_pride] (vacio = 00). 16/05 y 16/07: [Lu nombre_pride][La marca]
# (vacio = 00 00). _PRIDE_DE(nombre) -> (nombre_pride, marca, numero) o None; lo fija principal_server.
# MARCA: ademas de los 12 digitos, cada una tiene un NUMERO (u32 justo antes de [La cuenta]; 0 = sin marca). El juego
# guarda la imagen por ese numero: con uno fijo para todos pintaba la marca de un pride en otro jugador (15/12).
# El 15/03 tambien lleva los digitos tras el nombre del pride (leido del cliente: cshell+0x224c40): sin ellos, quien
# no es de ese pride no puede dibujarla.
_PRIDE_DE = None
# EQUIPO que se ve en la sala y en la partida (ropa, garras y personajes): inventario.equipo_en_sala(cuenta) o None.
_EQUIPO_DE = None
_EQUIPO_BASICO = bytes(32) + bytes.fromhex('02367536750235753575')

def _con_equipo(stats, nm):
    """`stats` (plantilla de 16/05 o 16/07) con el equipo de la cuenta en lugar del basico."""
    try:
        e = _EQUIPO_DE(nm) if (_EQUIPO_DE and nm) else None
    except Exception:
        e = None
    return stats.replace(_EQUIPO_BASICO, e, 1) if e else stats

def _pride_de(nm):
    try:
        return _PRIDE_DE(nm) if (_PRIDE_DE and nm) else None
    except Exception:
        return None

def _marca_num(nm):
    p = _pride_de(nm)
    return (p[2] if p and len(p) > 2 and p[1] else 0).to_bytes(4, 'little')

def _pride_sala(nm):                      # 15/03, 16/05 y 16/07
    p = _pride_de(nm)
    if not p:
        return b'\x00\x00'
    u = (p[0] or '').encode('utf-16-le')[:60]; m = (p[1] or '').encode('latin1', 'ignore')[:12]
    return bytes([len(u)]) + u + bytes([len(m)]) + m

# ESTRUCTURA REAL del 16/05 (verificada con los 5 estados de sala de JOIN2):
#   cabecera(5) + [len][titulo] + config(32B) + por jugador:
#     BLOQUE 16B = [equipo 1=rojo/2=azul][posicion 0=arriba][flag][ID 2B][00 00 3d 00][7 x 00]
#     + [Lascii][ascii][Lutf16][UTF-16] + stats(73B)
# OJO: el bloque (equipo/slot/ID) va ANTES del nombre. Antes lo armaba corrido un jugador
# -> el juego ponia el nombre de uno con el slot/ID de otro (A veia 'CuentaA01' en azul slot 3).
_PLAYER_STATS73 = _PLAYER_STATS89[:73]

def _slot_block(team, pos, pid, nivel=0x3d, marca=bytes(4)):
    return bytes([team & 0xff, pos & 0xff, 0]) + (pid or _REC_PID) + b'\x00\x00' + bytes([nivel & 0xff]) + bytes(4) + marca

# CONFIG REAL DE LA SALA (mapa, modo, tiempo...). El cliente la manda al crear (16/0c) o al
# cambiar opciones (16/14) como: [Ltitulo][titulo][Lclave][clave UTF-16][resto]. El servidor
# real la devuelve en el 16/05 (verificado con las 10 salas grabadas) como:
#   [Lclave][clave] + resto[0:6] + 05 + 5x00 + [tiempo 2B] + resto[9:16] + 4x00 + [cantidad] + 5x00
# tiempo = resto[7:9] si vino de 16/14; al crear el real pone 58 02 (600 s).
def parse_room_cfg(body, es_opciones=False):
    if not body:
        return None
    p = 1 + body[0]
    if p >= len(body):
        return None
    lp = body[p]
    pw = body[p:p + 1 + lp]
    rest = body[p + 1 + lp:]
    if len(rest) < 16:
        return None
    tiempo = rest[7:9]
    seg = int.from_bytes(tiempo, 'little')
    if not es_opciones and not (seg % 30 == 0 and 60 <= seg <= 3600):   # 150 s en Destruccion
        tiempo = b'\x58\x02'      # al crear: si no es un tiempo valido (minutos enteros) el real pone 600 s
                                  # (captura GUION: crear con b4 00 = 180 s -> el real usa 180)
    # SOLO PARA PROBAR: si el nombre de la sala contiene "test", la partida dura 1 minuto.
    titulo = body[1:p].decode('utf-16-le', 'ignore')
    if 'test' in titulo.lower():
        tiempo = TIEMPO_TEST.to_bytes(2, 'little')
    return {'pw': pw, 'rest': rest, 'tiempo': tiempo}

TIEMPO_TEST = 60
PAUSA_RONDA = 10.0   # Conquest: segundos entre el fin de una ronda y la siguiente (real 10 s)
PAUSA_CAMBIO = 5.0   # Destruccion: del cambio de lado (16/59) a la ronda nueva (real 5 s)   # segundos de partida en salas de prueba ("test" en el nombre)

def room_cfg_bytes(rc, cantidad):
    r = rc['rest']
    return (rc['pw'] + r[0:6] + b'\x05' + bytes(5) + rc['tiempo'] + r[9:16] + bytes(4)
            + bytes([cantidad & 0xff]) + bytes(5))

def _lu(t):
    u = t.encode('utf-16-le')
    return bytes([len(u)]) + u

def _relleno16(b):
    return b + bytes(-len(b) % 16)

def make_invitables_body(jugs):
    """15/23: 00 [cantidad] + por jugador [rango][id u32][Lu nick][7 ceros] (real DESTRUCCION 23:10:07)."""
    jugs = jugs[:10]
    return _relleno16(bytes([0, len(jugs)]) + b''.join(
        bytes([_nivel(nm)]) + pid + bytes(2) + _lu(_visible(nm)) + bytes(7) for nm, pid in jugs))

def parse_invitacion(b):
    """15/24: [n][Lu nick x n][Lu mensaje][sala u16][modo u32][mapa u16] -> (nicks, del mensaje en adelante).
    Ese resto llega IGUAL al invitado en el 15/27."""
    nicks, p = [], 1
    for _ in range(b[0] if b else 0):
        if p >= len(b) or p + 1 + b[p] > len(b):
            return [], b''
        nicks.append(b[p + 1:p + 1 + b[p]].decode('utf-16-le', 'ignore')); p += 1 + b[p]
    fin = p + 1 + b[p] + 8 if p < len(b) else 0
    return (nicks, b[p:fin]) if fin and fin <= len(b) else ([], b'')

def tipo_de_entrada(b):
    """16/06: [sala u16][Lu clave][tipo]. Tipo 2 = observador. La clave corre el tipo de lugar."""
    p = 3 + b[2] if b and len(b) > 2 else 0
    return b[p] if 0 < p < len(b) else 0

def sala_para_entrar(rooms, cid):
    """INICIO RAPIDO (16/08): (titulo, sala) sin contraseña y con lugar. Primero las que esperan, y de esas la mas
    llena. None si no hay. Que sala elige el real no se sabe: solo hay una grabada (27/11 01:44:07)."""
    def sirve(r):
        rc = r.get('rc') or {}
        tope = rc['rest'][15] if len(rc.get('rest') or b'') > 15 else 16
        jug = len(r.get('members', {})) - len(r.get('observadores', ()))
        return cid not in r.get('members', {}) and len(rc.get('pw') or b'\0') <= 1 and 0 < jug < (tope or 16)
    libres = [(t, r) for t, r in rooms.items() if sirve(r)]
    return min(libres, key=lambda x: (bool(x[1].get('jugando')), -len(x[1]['members'])), default=None)

def make_room_state_body(roomname, names, master_idx=0, room_no=1, room_cfg=None, jugando=False):
    """GENERA el estado de una sala (b2=16 b1=05) con los jugadores REALES, en orden de
    numero de jugador. Cabecera: `00 [estado 01=esperando] [nro del MASTER] [nro de SALA] 00`.
    `names`: lista de 'nombre' | ('nombre', pid) | ('nombre', pid, equipo, pos)."""
    title = roomname.encode('utf-16-le')[:120]
    players = [_pl(p, i) for i, p in enumerate(names)]
    if room_cfg is not None:        # config REAL de la sala (mapa/modo/clave elegidos por el master)
        cfg = bytearray(room_cfg_bytes(room_cfg, len(players)))
    else:
        cfg = bytearray(_ROOM_CONFIG48[:32])
        cfg[26] = len(players) & 0xff   # CANTIDAD de jugadores (real: 1,2,7,8,9). Con 1 fijo, el
                                        # que entraba no se encontraba a si mismo.
    # byte[1] = ESTADO de la sala: 01 = esperando (MASTER/KICK), 02 = en partida (la sala de
    # JOIN2 estaba jugando: el que entra veia "Iniciar juego" en vez de "Listo").
    # (15/12) Con la partida EMPEZADA va 02, como en JOIN2: el que entra tarde ve "Iniciar juego" y se une
    # (16/1c). Con 01 le salia "Listo" y no podia entrar a la partida.
    body = bytes([0, 2 if jugando else 1, master_idx & 0xff, room_no & 0xff, 0]) + bytes([len(title)]) + title + bytes(cfg)
    # stats[68] = numero del SIGUIENTE jugador de la lista; el ultimo lleva 0x42 (fin).
    # (real: 1,2,3...,7 y 0x42 al final). Con 02 fijo, el que entraba se creia 'jugador 2':
    # pedia cambio de equipo como 02, se perdia a si mismo y el boton Listo quedaba bloqueado.
    idxs = [_pl_idx(p, i) for i, p in enumerate(names)]
    udps = [_pl_udp(p) for p in names]
    for k, (nm, pid, team, pos) in enumerate(players):
        st = bytearray(_put_udp(_PLAYER_STATS73, udps[k]))   # direccion UDP de ESTE jugador
        st[68] = (idxs[k + 1] & 0xff) if k + 1 < len(players) else 0x42
        body += _slot_block(team, pos, pid, _nivel(nm), _marca_num(nm)) + _name_field(nm) + _pride_sala(nm) \
            + _con_equipo(bytes(st[2:]), nm)
    while len(body) % 16:
        body += b'\x00'
    return body


# Plantillas REALES (JOIN2) para GENERAR la lista de jugadores en sala (15/03): cabecera 17B
# (byte[2]=COUNT) y stats 21B de un jugador SIN clan. Asi la sala muestra los nombres REALES.
_PLIST_HEADER17 = bytes.fromhex('00000500360a00003d0000000000000000')
_PLIST_STATS21 = bytes.fromhex('00000000000000046f0a00003d0000000000000000')

def make_player_list_body_multi(names):
    """GENERA la lista de jugadores de una sala (b2=15 b1=03) con `names` (sin clan).
    Cabecera con COUNT + por jugador [Lascii][ascii][Lutf16][UTF-16] + stats(21B)."""
    # Igual que el 16/05: el ID de cada jugador va ANTES de su nombre. El del 1ro en la
    # cabecera [4:6]; el de los siguientes en los 14B finales del registro anterior.
    players = [_pl(p, i) for i, p in enumerate(names)]
    out = bytearray(_PLIST_HEADER17); out[2] = len(players) & 0xff
    if players and players[0][1]:
        out[4:6] = players[0][1]
    if players:
        out[8] = _nivel(players[0][0])
        out[13:17] = _marca_num(players[0][0])
    for i, (nm, pid, _t, _p) in enumerate(players):
        out += _name_field(nm) + _pride_sala(nm) + _PLIST_STATS21[2:7]
        if i + 1 < len(players):
            nxt = players[i + 1][1] or _REC_PID
            out += _PLIST_STATS21[7:8] + nxt + _PLIST_STATS21[10:12] + bytes([_nivel(players[i + 1][0])]) + bytes(4) + _marca_num(players[i + 1][0])
    while len(out) % 16:
        out += b'\x00'
    return bytes(out)


# Plantillas REALES (JOIN2) para GENERAR la info de un jugador en sala (16/07): header 27B +
# [Lascii][ascii][Lutf16][UTF-16] + stats 72B. Es info de UN jugador (el que actua/entra).
_RINFO_HEADER27 = bytes.fromhex('00000000000000070000000002026f0a00003d0000000000000000')
_RINFO_STATS72 = bytes.fromhex('00000000000000010000000000000000000000000000000000000000000000000000000000000000000236753675023575357500003300009522325e9b25c0a80103701f00000000')

def make_room_info_body(name, pid=None, team=None, pos=None, index=None, udp=None, observador=False):
    """GENERA la info de sala (b2=16 b1=07) de UN jugador `name` (el que entra).
    Cabecera real: [7]=indice del jugador en la sala, [12]=equipo (1 rojo/2 azul),
    [13]=posicion (0=arriba), [14:16]=ID. (La grabacion traia azul/posicion 2 -> slot 3.)"""
    a = name.encode('latin1', 'ignore')[:16]; u = _visible(name).encode('utf-16-le')   # cuenta / nombre que se ve
    hdr = bytearray(_RINFO_HEADER27)
    if pid:
        hdr[14:16] = pid
    if team is not None:
        hdr[12] = team & 0xff
    if pos is not None:
        hdr[13] = pos & 0xff
    if index is not None:
        hdr[7] = index & 0xff
    hdr[18] = _nivel(name)
    hdr[23:27] = _marca_num(name)
    if observador:                       # real GRABADOR 15:49:15: numero 0x10, equipo 0, pos ff, [16] = 10
        hdr[16] = 0x10
    out = (bytes(hdr) + bytes([len(a)]) + a + bytes([len(u)]) + u + _pride_sala(name)
           + _con_equipo(bytes(_put_udp(_RINFO_STATS72, udp)[2:]), name))
    while len(out) % 16:
        out += b'\x00'
    return out


# ---- BLOQUE 2: acciones dentro de la sala (grabaciones SALA2b / MASTER / KICK) ----
def _b16(*vals):
    """Cuerpo de 16 bytes: `00` + valores + ceros (formato de todos los avisos cortos)."""
    return (bytes([0]) + bytes(v & 0xff for v in vals)).ljust(16, b'\x00')

def make_chat_body(sender, client_body):
    """Chat (13/0f) que el servidor reenvia: 7x00 + [Lnombre][nombre UTF-16] + el mensaje tal
    como lo mando el cliente en 13/0e desde el byte 5 (`[tipo][Lmsg][msg UTF-16]`)."""
    nm = (_visible(sender) or '?').encode('utf-16-le')[:40]
    msg = client_body[5:]
    if len(msg) >= 2 and 2 + msg[1] <= len(msg):   # sin el relleno del cliente (real: 48 B, no 64)
        msg = msg[:2 + msg[1]]
    out = bytes(7) + bytes([len(nm)]) + nm + msg
    while len(out) % 16:
        out += b'\x00'
    return out

# 14/4d al entrar a una sala (01, solo al que entra o crea) y al salir alguien (00, a todos los de la sala
# y al que sale). Lista FIJA de 7 armas, igual para todas las cuentas en todas las grabaciones
# (GUION2, ROPA2, PERFILES, DESTRUCCION, MODO2): [00][01/00][07] + 7 x [uid 4B][codigo 2B][ff ff].
_ARMAS_SALA = bytes.fromhex('07bd9f3577bd0bffffbf9f3577bf0bffffd69f3577d60bffffd99f3577d90bffff'
                            'cd9f3577cd0bffff75ab35777517ffff2cb735772c23ffff')


def make_room_weapons_body(entra):
    return (bytes([0, 1 if entra else 0]) + _ARMAS_SALA).ljust(64, b'\x00')


def make_system_notice(texto):
    """Aviso de sistema por chat (13/0f) con nombre "**", como los del servidor real
    ("Se enviaron N regalo(s) directo a tu inventario.")."""
    t = texto.encode('utf-16-le')[:250]
    nm = '**'.encode('utf-16-le')
    out = bytes(7) + bytes([len(nm)]) + nm + bytes([0, len(t)]) + t
    return out + bytes(-len(out) % 16)

def make_options_ack(req_body):
    """Respuesta a cambiar opciones (16/15): `00` + [Ltitulo][titulo] + config[0:17] + 00 + config[25:27]
    (formato real de SALA2b)."""
    L = req_body[0] if req_body else 0
    cfg = req_body[1 + L:]
    out = bytes([0]) + req_body[:1 + L] + cfg[:17] + b'\x00' + cfg[25:27]
    while len(out) % 16:
        out += b'\x00'
    return out


def _parse_login_user(wire, t3):
    """Extrae el nombre de usuario del login del cliente (b2=13 b1=00): va tras el token de
    32 hex, con prefijo de longitud."""
    m = t3.decrypt_message(wire)
    if not m: return None
    b = m['body']
    mm = _re.search(rb'[0-9A-Fa-f]{32}', b)
    if mm and mm.end() < len(b):
        p = mm.end(); L = b[p]
        if 1 <= L <= 16 and p + 1 + L <= len(b):
            c = b[p + 1:p + 1 + L]
            if _re.fullmatch(rb'[A-Za-z0-9_\-]{%d}' % L, c):
                return c.decode()
    return None


async def principal_server(port, groups, next_seq, rmap, roster, session_dir, name,
                           host='0.0.0.0', idle=0.6):
    """Servidor Principal PETICION-RESPUESTA (lobby + salas), 100% local.
    - Login: entrega el grupo 0 grabado (con TU nombre e ID unico).
    - Peticiones: responde con el mapa aprendido de capturas reales (rmap), pero GENERA todo lo
      que depende de quien esta conectado: lista de salas, estado de sala, fichas de jugador.
    - BLOQUE 2 (salas): crear, unirse (por numero de sala), cargado, cambiar de equipo, Listo,
      chat, opciones, salir, pase de master al salir y expulsar. Formatos de SALA2b/MASTER/KICK."""
    t3 = _load_type3()
    meta = (Path(session_dir) / f'{name}-events.jsonl').open('a', encoding='utf-8')
    def emit(d): meta.write(json.dumps(d) + '\n'); meta.flush()
    # ESTADO COMPARTIDO entre TODAS las conexiones:
    #   rooms[titulo] = {'cid': cid del MASTER, 'no': numero de sala, 'config': bytes,
    #                    'members': {cid: nombre}, 'slots': {cid: (equipo, pos)},
    #                    'idx': {cid: numero de jugador}, 'ready': {cid: 0/1}}
    #   conns[cid]    = {'push': fn, 'user': {'name','room'}}
    rooms = {}
    conns = {}

    def puente_modo():
        """Para probar sin reiniciar, puente.modo en la carpeta de sesion: todos (tambien los de una misma PC), real
        (apoyo + direccion de casa, como el original) o directo (sin puente)."""
        try:
            return (Path(session_dir) / 'puente.modo').read_text().strip()
        except OSError:
            return ''
    _cid = {'n': 0}
    db = cuentas_db.Cuentas(cuentas_db.DB_PATH)   # BLOQUE 6: cuentas y partidas locales
    MOD_OPS = {}
    for _m in MODULOS:
        try:
            if hasattr(_m, 'crear_tablas'):
                with db._lock:
                    _m.crear_tablas(db.db); db.db.commit()
            for _op, _h in getattr(_m, 'OPS', {}).items():
                MOD_OPS[_op] = (_m.__name__, _h)
        except Exception as _e:
            emit({'t': time.time(), 'ev': 'modulo_ERROR', 'modulo': _m.__name__, 'error': repr(_e)})

    global _PRIDE_DE, _VISIBLE, _NIVEL, _EQUIPO_DE

    def _NIVEL(nm):
        with db._lock:
            r = db.db.execute('SELECT nivel FROM cuentas WHERE nombre=?', (nm,)).fetchone()
        return r[0] if r else 0x3d
    _uim = next((m for m in MODULOS if m.__name__ == 'usar_items'), None)
    if _uim is not None:
        def _VISIBLE(nm, _uim=_uim):
            with db._lock:
                return _uim.visible(db.db, nm)
    _inv = next((m for m in MODULOS if m.__name__ == 'inventario'), None)
    if _inv is not None:
        def _EQUIPO_DE(nm, _inv=_inv):
            with db._lock:
                return _inv.equipo_en_sala(db.db, nm)
    _prm = next((m for m in MODULOS if m.__name__ == 'pride'), None)
    if _prm is not None and hasattr(_prm, 'de'):
        def _PRIDE_DE(nm, _prm=_prm):
            with db._lock:
                p = _prm.de(db.db, nm)
            return (p.get('nombre'), p.get('marca'), p.get('marca_num') or 0) if p else None

    def _companeros(nombre):
        """La cuenta y los miembros de su pride."""
        if _prm is None:
            return {nombre}
        with db._lock:
            p = _prm.de(db.db, nombre)
            return {nombre} | ({m['cuenta'] for m in _prm._miembros(db.db, p['id'])} if p else set())

    _retos = next((m for m in MODULOS if m.__name__ == 'retos'), None)

    def reto(rm, c, tipo):
        """Suma 1 a los retos de ese tipo del jugador c, si la partida tiene el minimo por equipo."""
        nombre = (rm.get('members') or {}).get(c)
        if _retos is None or not nombre or c not in conns or es_obs(rm, c):
            return
        eq = [asignar_slot(rm, o)[0] for o in (rm.get('part') or {}) if o in rm['members']]
        if min(eq.count(1), eq.count(2)) < _retos.minimo():
            return
        try:
            with db._lock:
                msgs = _retos.sumar(db.db, nombre, tipo)
            for b2, b1, body in msgs:
                conns[c]['push'](0x00, b2, b1, body)
        except Exception as e:
            emit({'t': time.time(), 'ev': 'reto_ERROR', 'error': repr(e)})

    retos_avisado = {}

    def resultado33(nombre, *a, **k):
        """16/33 de la cuenta (cuentas_db.make_result33) con el progreso de sus retos."""
        body = cuentas_db.make_result33(*a, **k)
        if _retos is None:
            return body
        with db._lock:
            texto = _retos.resumen(db.db, nombre)
            body = _retos.en_resultado(db.db, nombre, body)
        if texto and time.time() - retos_avisado.get(nombre, 0) > 20:     # el 16/33 puede ir dos veces por partida
            retos_avisado[nombre] = time.time()
            asyncio.get_event_loop().call_later(3, push_a_nombre, nombre, 0x13, 0x0f, make_system_notice(texto))
        return body

    def push_a_nombre(nombre, b2, b1, body):
        for _c, cn in sorted(conns.items(), reverse=True):     # la conexion mas reciente
            if cn.get('user', {}).get('name') == nombre:
                cn['push'](0x00, b2, b1, body)
                return True
        return False

    def guardar_resultados(tit, rm, motivo):
        """Al terminar: kills/muertes de cada jugador (contadas en 16/34) + ganador -> base."""
        part = rm.get('part') or {}
        if not part:
            return
        sc = rm.get('score') or {}
        js = []
        for c, p in part.items():
            mio, otro = sc.get(p['equipo'], 0), sc.get(3 - p['equipo'], 0)
            g = rm.get('ganador')
            res = ('abandono' if p.get('abandono')
                   else 'invalida' if motivo == 'abandono'      # real (PERFILES 03:00:44): partida no valida
                   else ('victoria' if p['equipo'] == g else 'derrota') if g in (1, 2)
                   else 'victoria' if mio > otro else 'derrota' if mio < otro else 'empate')
            js.append({'nombre': p['nombre'], 'equipo': p['equipo'], 'kills': p['kills'],
                       'muertes': p['muertes'], 'resultado': res})
        try:
            rm['resultados'] = db.guardar_partida(tit, rm.get('inicio'), time.time(), motivo, sc, js)
            emit({'t': time.time(), 'ev': 'partida_guardada', 'sala': tit,
                  'jugadores': [(j['nombre'], j['kills'], j['muertes'], j['resultado']) for j in js]})
        except Exception as e:
            emit({'t': time.time(), 'ev': 'partida_guardada_ERROR', 'error': repr(e)})

    def nuevo_numero_sala():
        usados = {rm.get('no') for rm in rooms.values()}
        return next(n for n in range(1, 256) if n not in usados)

    def asignar_slot(rm, c):
        """SLOT del jugador c: equipo con MENOS jugadores (empate -> rojo) y, dentro de el, el
        primer lugar libre de ARRIBA hacia abajo. Fijo mientras siga en la sala."""
        slots = rm.setdefault('slots', {})
        if c in slots:
            return slots[c]
        n = {1: 0, 2: 0}
        for (t, _p) in slots.values():
            n[t] = n.get(t, 0) + 1
        team = 1 if n[1] <= n[2] else 2
        usados = {p for (t, p) in slots.values() if t == team}
        pos = next(i for i in range(16) if i not in usados)
        slots[c] = (team, pos)
        return slots[c]

    def asignar_idx(rm, c):
        """NUMERO de jugador (0,1,2...): el mas bajo libre al entrar; fijo mientras siga.
        Los avisos de salir/Listo/equipo/master/expulsar usan este numero."""
        ix = rm.setdefault('idx', {})
        if c not in ix:
            usados = set(ix.values())
            ix[c] = next(i for i in range(32) if i not in usados)
        return ix[c]

    def orden(rm):
        mem = rm.get('members', {})
        return sorted(mem, key=lambda c: asignar_idx(rm, c))

    def jugadores(rm):   # [(nombre, ID, equipo, pos)] en orden de numero de jugador
        mem = rm.get('members', {})
        return [(mem[c] or f'jugador{c}', make_pid(c)) + asignar_slot(rm, c) + (asignar_idx(rm, c), udp_de(c))
                for c in orden(rm)]

    def conectados():     # [(nombre, ID)] de las cuentas conectadas, en orden de llegada
        # Una cuenta UNA sola vez (al volver de la lista de servidores el juego abre una conexion
        # nueva antes de cerrar la vieja): vale la conexion mas reciente.
        ult = {}
        for c, cn in sorted(conns.items()):
            nm = cn.get('user', {}).get('name')
            if nm:
                ult[nm] = c
        return [(nm, make_pid(c)) for nm, c in sorted(ult.items(), key=lambda x: x[1])]

    def comando_prueba(nombre, texto):
        """Comandos de PRUEBA en el chat (solo el servidor local con niveles: launcher.py). No se reenvian al chat.
        /rango  /exp N  /nivel N  /subir  /bajar   (tambien con ! en vez de /). Los generales (57-61) y los
        "Superior" (62-66) dependen del PUESTO en el ranking: con una sola cuenta general, es la mas alta."""
        partes = texto.split()
        cmd = '/' + partes[0][1:].lower()          # sirve con / o con ! (por si el juego usa / para otra cosa)
        c = db.cuenta(nombre)
        nv = c['nivel']
        try:
            if cmd in ('/exp', '/gp') and len(partes) > 1:
                nv = db.poner_experiencia(nombre, int(partes[1].replace('.', '').replace(',', '')))
            elif cmd == '/nivel' and len(partes) > 1:
                n = max(0, min(cuentas_db.NIVEL_MAX, int(partes[1])))
                extra = (n - 57) * 1_000_000 if 57 <= n <= 61 else (n - 62) * 1_000_000 if n >= 62 else 0
                nv = db.poner_experiencia(nombre, cuentas_db.exp_para_nivel(n) + extra)
            elif cmd == '/subir':
                nv = db.poner_experiencia(nombre, cuentas_db.exp_para_nivel(min(cuentas_db.NIVEL_MAX, nv + 1)))
            elif cmd == '/bajar':
                nv = db.poner_experiencia(nombre, cuentas_db.exp_para_nivel(max(0, nv - 1)))
            elif cmd != '/rango':
                return 'Comandos de prueba: /rango, /gp N, /nivel N (0-66), /subir, /bajar'
        except ValueError:
            return 'Numero no valido. Ejemplo: /nivel 40   o   /gp 5000000'
        exp = db.cuenta(nombre)['puntos']
        sig = cuentas_db.exp_para_nivel(nv + 1) if nv < 56 else None
        return (f'Nivel {nv}: {cuentas_db.RANGOS[nv]} - GP {exp:,}'.replace(',', '.')
                + (f' (siguiente rango con {sig:,})'.replace(',', '.') if sig else ' (generales: por puesto en el ranking)')
                + '. Abre tu perfil o la lista para ver la insignia.')

    def refrescar_lobby(excepto=None):
        """Real (GUION2): cuando alguien entra o sale, el servidor empuja la lista de jugadores
        (15/03) a los demas que estan en el lobby."""
        lista = make_player_list_body_multi(conectados())
        for c, cn in list(conns.items()):
            u = cn.get('user') or {}
            if c != excepto and u.get('name') and not u.get('room'):
                cn['push'](0x00, 0x15, 0x03, lista)

    def udp_de(c):        # direccion UDP (12 bytes para la ficha) que aviso el jugador c
        return udp_field_from_hello(conns.get(c, {}).get('user', {}).get('udp'))

    def estado(tit, rm):  # 16/05 completo de la sala
        m = rm.get('cid')
        midx = rm.get('idx', {}).get(m, 0)
        return make_room_state_body(tit, jugadores(rm), master_idx=midx, room_no=rm.get('no', 1),
                                    room_cfg=rm.get('rc'),   # mapa/modo REALES elegidos por el master
                                    jugando=bool(rm.get('jugando') and not rm.get('terminada')))

    def info_de(rm, c):   # 16/07 (ficha) del jugador c con SU numero, slot e ID
        team, pos = asignar_slot(rm, c)
        return make_room_info_body(rm['members'][c] or f'jugador{c}', make_pid(c), team, pos,
                                   asignar_idx(rm, c), udp_de(c), observador=es_obs(rm, c))

    def es_obs(rm, c):
        return c in rm.get('observadores', ())

    def jugando_de(rm):
        """Miembros que JUEGAN (sin los observadores)."""
        return [o for o in rm.get('members', {}) if not es_obs(rm, o)]

    def listos_de(rm):
        """Los que entran al iniciar: el master y los que dieron Listo (sin observadores). Los demas se quedan
        en la sala y pueden unirse despues con "Iniciar juego" (15/12: antes entraban todos)."""
        return [o for o in jugando_de(rm) if o == rm.get('cid') or (rm.get('ready') or {}).get(o)]

    def en_partida(rm):
        """Los que estan en la partida en curso (los que arrancaron y los que entraron despues). El que se fue
        (abandono) queda en 'part' para los resultados, pero ya no juega aunque vuelva a la sala (15/12: los
        demas lo seguian viendo "en JUEGO")."""
        part = rm.get('part') or {}
        return [o for o in jugando_de(rm) if o in part and not part[o].get('abandono')]

    def hacer_observador(rm, c):
        """OBSERVADOR (16/06 con 02 en el byte 3): numero desde 0x10, equipo 0, posicion ff."""
        rm.setdefault('observadores', set()).add(c)
        ix = rm.setdefault('idx', {})
        usados = set(v for k, v in ix.items() if k != c)
        ix[c] = next(i for i in range(0x10, 0x40) if i not in usados)
        rm.setdefault('slots', {})[c] = (0, 0xff)

    def a_todos(rm, b2, b1, body, excepto=None):
        for oc in list(rm.get('members', {})):
            if oc != excepto and oc in conns:
                conns[oc]['push'](0x00, b2, b1, body)

    # ---- LISTA DE SALAS EN VIVO (real GUION/KICK/FINAL): a los que estan en el LOBBY (no en una sala)
    #   16/2f creada y 16/2d cambio de opciones: 00 + [nro 2B] + [L][titulo UTF-16] + bloque de lista
    #   16/29 jugadores: 00 [nro 2B] [cantidad]   16/2b estado: 00 [nro 2B] [1 jugando / 0 esperando]
    #   16/31 borrada: 00 [nro 2B]
    def a_lobby(b2, b1, body):
        for cn in list(conns.values()):
            u = cn.get('user') or {}
            if u.get('name') and not u.get('room'):
                cn['push'](0x00, b2, b1, body)

    def _nro(rm):
        return (rm.get('no', 0) & 0xffff).to_bytes(2, 'little')

    def aviso_sala(tit, rm, b1):          # 16/2f (creada) o 16/2d (cambio)
        nm = tit.encode('utf-16-le')[:120]
        campo = _room_field_from_config(rm.get('rc') or rm.get('config'), len(rm.get('members', {})) or 1)
        if b1 == 0x2d:
            # 16/2d (cambio de opciones) es MAS CORTO que 16/2f: tras el titulo va UN solo 00 y
            # termina en el byte de modo (real KICK 16:04:17, GUION 20:44:18 y 20:47:27). Con el
            # formato de 16/2f el juego lo descartaba y habia que apretar "actualizar".
            cuerpo_ = bytes([0]) + _nro(rm) + bytes([len(nm)]) + nm + bytes(campo[1:17])
        else:
            cuerpo_ = bytes([0]) + _nro(rm) + bytes([len(nm)]) + nm + bytes(campo[:23]) + b'\x00\x00'
        a_lobby(0x16, b1, cuerpo_ + bytes(-len(cuerpo_) % 16))

    def aviso_jugadores(rm):              # 16/29
        a_lobby(0x16, 0x29, (bytes([0]) + _nro(rm) + bytes([len(rm.get('members', {})) & 0xff])).ljust(16, b'\x00'))

    def aviso_estado(rm, jugando):        # 16/2b
        a_lobby(0x16, 0x2b, (bytes([0]) + _nro(rm) + bytes([1 if jugando else 0])).ljust(16, b'\x00'))

    def sala_de(c):
        u = conns.get(c, {}).get('user') or {}
        t = u.get('room')
        return (t, rooms[t]) if t in rooms else (None, None)

    def programar_volver(rm):
        """Fin de partida: a los 10 s todos reciben resultados y vuelven a la sala (una sola vez por partida).
        El observador tambien: el juego no pide resultados si solo mira, y sin el 16/1b se quedaba en el mapa (15/12).
        En la unica grabacion de un observador el real tampoco se lo mando y tuvo que salir a mano: aca se mejora."""
        if rm.get('volver_prog'):
            return
        rm['volver_prog'] = True

        def _volver():                            # ~10 s despues: todos a la sala
            rm['jugando'] = False; rm['fin_at'] = None
            aviso_estado(rm, False)            # en la lista: "esperando" (16/2b)
            part = rm.get('part') or {}
            for oc in list(rm.get('members', {})):
                if oc not in conns:
                    continue
                if part and not es_obs(rm, oc) and (oc not in part or part[oc].get('abandono')):
                    continue   # el que abandono (y volvio a entrar) no recibe resultados
                p = conns[oc]['push']
                ro = (rm.get('resultados') or {}).get(rm['members'][oc])
                p(0x00, 0x13, 0x67, bytes(16))
                if ro:
                    p(0x00, 0x16, 0x1b, cuentas_db.make_result1b(
                        _MATCH_RES1B, ro['despues'], ro['puntos'], ro['duracion']))
                    p(0x00, 0x16, 0x33, resultado33(
                        rm['members'][oc], ro['despues'], ro['exp'], ro['puntos'], ro['duracion'], final=True))
                elif rm['members'][oc]:
                    # Observador: SUS datos de siempre. La plantilla grabada trae nivel 61 y el juego
                    # le mostraba un ascenso a 5 estrellas (15/12).
                    c0 = db.cuenta(rm['members'][oc])
                    p(0x00, 0x16, 0x1b, cuentas_db.make_result1b(_MATCH_RES1B, c0, 0, 0))
                    p(0x00, 0x16, 0x33, resultado33(rm['members'][oc], c0, final=True))
                else:
                    p(0x00, 0x16, 0x1b, _MATCH_RES1B)
                    p(0x00, 0x16, 0x33, _MATCH_RES33_FIN)
                if rm.get('motivo') == 'abandono':
                    # Real (grabacion PERFILES 03:00:44): el rival se fue -> partida no valida.
                    p(0x00, 0x13, 0x0f, make_system_notice(AVISO_ABANDONO))

        asyncio.get_event_loop().call_later(10.0, _volver)

    def terminar_partida(tit, rm, motivo):
        """Fin de partida (una sola vez): a todos 16/27 con el marcador. El servidor real lo
        manda solo, sin peticion del cliente, al acabarse el tiempo, al llegar a los puntos o
        si un equipo queda vacio. Despues cada juego pide resultados con 16/32."""
        if not rm.get('jugando') or rm.get('terminada'):
            return
        rm['terminada'] = True
        h = rm.pop('reloj', None)
        if h is not None:
            h.cancel()
        sc = rm.get('score') or {}
        rm['ganador'] = None
        rm['motivo'] = motivo
        if motivo == 'abandono':          # el equipo que queda en la sala gana
            quedan = {rm['slots'][o][0] for o in en_partida(rm) if o in rm.get('slots', {})} & {1, 2}
            if len(quedan) == 1:
                rm['ganador'] = quedan.pop()
        b_ = rm.pop('bomba', None)
        if b_ is not None:
            b_.cancel()
        if rm.get('por_rondas'):
            ganador_ronda = rm.pop('ganador_ronda', None)
            if motivo == 'abandono' and rm['ganador'] in (1, 2):   # gana la ronda en curso
                ganador_ronda = rm['ganador']
                rm['score'] = sc = rm.get('score') or {1: 0, 2: 0}
                sc[ganador_ronda] = sc.get(ganador_ronda, 0) + 1
            elif rm['ganador'] is None and sc.get(1, 0) != sc.get(2, 0):
                rm['ganador'] = 1 if sc.get(1, 0) > sc.get(2, 0) else 2
            a_todos(rm, 0x16, 0x27, make_round_end_body(rm.get('ronda', 1) + 1, ganador_ronda, sc, lado_a(rm)))
        else:
            a_todos(rm, 0x16, 0x27, make_end_body(sc.get(1, 0), sc.get(2, 0), rm['ganador']))
        emit({'t': time.time(), 'ev': 'partida_fin_' + motivo, 'sala': tit, 'marcador': dict(sc)})
        guardar_resultados(tit, rm, motivo)
        if rm.get('observadores'):
            programar_volver(rm)          # si ya no queda nadie jugando, nadie manda 16/32

    def fin_de_tiempo(tit, rm):
        """Se acabo el tiempo. Si van EMPATADOS la partida NO termina: el reloj queda en cero
        y la siguiente kill que desempate gana (regla del juego, contada por el usuario)."""
        rm.pop('reloj', None)
        if rm.get('conquest'):
            gan = lider_banderas(rm)
            if gan is None:                    # empate de banderas: sigue hasta la siguiente captura
                rm['muerte_subita'] = True
                emit({'t': time.time(), 'ev': 'ronda_empate', 'sala': tit, 'ronda': rm.get('ronda')})
            else:
                fin_de_ronda(tit, rm, gan)
            return
        if rm.get('destruccion'):
            if rm.get('bomba') is None:        # sin bomba plantada: gana el defensor
                fin_de_ronda(tit, rm, 3 - lado_a(rm))
            return
        if rm.get('caceria'):                  # SUPUESTO: mas vivos; si empatan, los humanos
            v = vivos_por_equipo(rm)
            hum = humanos_de(rm)
            fin_de_ronda(tit, rm, hum if v[hum] >= v[3 - hum] else 3 - hum)
            return
        if rm.get('icehold'):                  # gana el equipo con menos congelados
            cong = rm.setdefault('congelados', set())
            n1 = sum(1 for o in congelados_de(rm, 1) if o in cong)
            n2 = sum(1 for o in congelados_de(rm, 2) if o in cong)
            if n1 == n2:
                rm['muerte_subita'] = True     # SUPUESTO: sigue hasta la siguiente baja
                emit({'t': time.time(), 'ev': 'ronda_empate', 'sala': tit, 'ronda': rm.get('ronda')})
            else:
                fin_de_ronda(tit, rm, 1 if n1 < n2 else 2)
            return
        sc = rm.get('score') or {}
        if sc.get(1, 0) == sc.get(2, 0):
            rm['muerte_subita'] = True
            emit({'t': time.time(), 'ev': 'partida_empate_muerte_subita', 'sala': tit, 'marcador': dict(sc)})
            return
        terminar_partida(tit, rm, 'tiempo')

    def lider_banderas(rm):
        """Equipo con mas banderas (o None si empatan)."""
        cuenta = {1: 0, 2: 0}
        for eq in (rm.get('banderas') or {}).values():
            cuenta[eq] = cuenta.get(eq, 0) + 1
        return None if cuenta[1] == cuenta[2] else (1 if cuenta[1] > cuenta[2] else 2)

    def lado_a(rm):
        """Equipo que va como "a" en 16/27 y el que ATACA en Destruccion: siempre el 1 (ver 16/34)."""
        return 1

    def cola_de(rm):
        """Lista (numero, equipo) de los jugadores de la sala para el 16/23 y el 16/25."""
        return [(asignar_idx(rm, o), asignar_slot(rm, o)[0]) for o in orden(rm) if not es_obs(rm, o)]

    def humanos_de(rm):
        """Caceria: el rojo es siempre el humano; en el cambio de lado los que cambian son los jugadores."""
        return CACERIA_HUMANOS

    def vivos_por_equipo(rm):
        v = {1: 0, 2: 0}
        for o in rm.get('vivos') or ():
            if o in rm.get('members', {}) and not es_obs(rm, o):
                eq = asignar_slot(rm, o)[0]
                v[eq] = v.get(eq, 0) + 1
        return v

    def ganador_por_bajas(rm):
        """Destruccion y Caceria: equipo que gana la ronda porque el otro ya no tiene vivos, o None."""
        if rm.get('entre_rondas') or rm.get('terminada') or not rm.get('jugando'):
            return None
        v = vivos_por_equipo(rm)
        if rm.get('destruccion'):
            atq = lado_a(rm)
            if not v[3 - atq]:
                return atq                     # defensores eliminados
            return 3 - atq if not v[atq] and rm.get('bomba') is None else None   # atacantes, sin bomba
        if rm.get('caceria'):
            return 2 if not v[1] else 1 if not v[2] else None
        return None

    # ---- VOTACION PARA EXPULSAR (formato arriba, junto a VOTO_SEG)
    def votantes(rm, objetivo):
        eq = asignar_slot(rm, objetivo)[0]
        return [o for o in en_partida(rm) if o != objetivo and asignar_slot(rm, o)[0] == eq]

    def voto_error(rm, quien, objetivo, motivo):
        """Codigo de error del 16/67, o None si se puede votar."""
        dentro = en_partida(rm)
        if (not rm.get('jugando') or rm.get('terminada') or quien not in dentro or objetivo not in dentro
                or quien == objetivo or motivo > 5 or len(dentro) < VOTO_MINIMO
                or asignar_slot(rm, quien)[0] != asignar_slot(rm, objetivo)[0]):
            return VOTO_NO
        if rm.get('voto'):
            return VOTO_EN_CURSO
        if rm['members'][objetivo] in rm.get('votos_rechazados', ()):
            return VOTO_YA_RECHAZADO
        mios = len(votantes(rm, objetivo)) + 1
        if len(dentro) - 2 * mios >= 2:        # el juego tampoco deja si ya son 2 menos que el rival
            return VOTO_FALTA_GENTE
        return None

    def voto_cuenta(v):
        c = list(v['votos'].values())
        return bytes([c.count(0), c.count(1), c.count(2)])

    def voto_empezar(tit, rm, quien, objetivo, motivo):
        v = {'objetivo': objetivo, 'nro': asignar_idx(rm, objetivo), 'motivo': motivo, 'votos': {quien: 0}}
        rm['voto'] = v
        a_todos(rm, 0x16, 0x67, bytes([0, asignar_idx(rm, quien), v['nro'], motivo]).ljust(16, b'\x00'))
        a_todos(rm, 0x16, 0x69, (bytes([0, v['nro']]) + voto_cuenta(v)).ljust(16, b'\x00'))
        v['reloj'] = asyncio.get_event_loop().call_later(VOTO_SEG, voto_cerrar, tit, rm)
        emit({'t': time.time(), 'ev': 'voto_inicio', 'sala': tit, 'objetivo': v['nro'], 'motivo': motivo})

    def voto_poner(rm, quien, nro, voto):
        v = rm.get('voto')
        if not v or nro != v['nro'] or voto > 2 or quien not in votantes(rm, v['objetivo']):
            return
        v['votos'][quien] = voto
        a_todos(rm, 0x16, 0x69, (bytes([0, nro]) + voto_cuenta(v)).ljust(16, b'\x00'))

    def voto_cerrar(tit, rm):
        """A los 10 s: resultado a todos y, si salio a favor, el objetivo vuelve al lobby."""
        v = rm.pop('voto', None)
        if v is None:
            return
        obj = v['objetivo']
        sigue = obj in en_partida(rm) and rm.get('jugando') and not rm.get('terminada')
        cuenta = voto_cuenta(v)
        fuera = bool(sigue and cuenta[0] * 2 > len(votantes(rm, obj)) and cuenta[0] > cuenta[1])
        a_todos(rm, 0x16, 0x6b, (bytes([0, v['nro'], 1 if fuera else 0]) + cuenta).ljust(16, b'\x00'))
        emit({'t': time.time(), 'ev': 'voto_fin', 'sala': tit, 'objetivo': v['nro'], 'expulsado': fuera,
              'votos': list(cuenta)})
        if not sigue:
            return
        nombre = rm['members'][obj]
        if not fuera:
            rm.setdefault('votos_rechazados', set()).add(nombre)
            return
        rm.setdefault('expulsados', set()).add(nombre)          # no vuelve a entrar mientras dure la partida
        quitar_de_sala(obj, avisar_al_que_sale=True)
        c = conns.get(obj)
        if c:
            c['al_lobby']()
            asyncio.get_event_loop().call_later(
                VOTO_PAUSA_AVISO, c['push'], 0x00, 0x16, 0x6d, bytes([0, v['motivo']]).ljust(16, b'\x00'))

    def congelados_de(rm, equipo):
        return [o for o in rm.get('members', {}) if asignar_slot(rm, o)[0] == equipo]

    def ice_ganador(rm):
        """Ice Hold: equipo que gana si el otro esta todo congelado, o None."""
        cong = rm.setdefault('congelados', set())
        for eq in (1, 2):
            mios = congelados_de(rm, eq)
            if mios and all(o in cong for o in mios):
                return 3 - eq
        return None

    def fin_de_ronda(tit, rm, ganador, previo=None):
        """Por rondas (Conquest, Destruccion): el equipo `ganador` se lleva la ronda. Si llega a las
        rondas para ganar -> fin de partida; si no, 16/27 y a los 10 s ronda nueva (16/25).
        `previo`: lo que hay que mandar ANTES del 16/27 (el 16/35 de la kill que cerro la ronda)."""
        if not rm.get('jugando') or rm.get('terminada') or rm.get('entre_rondas'):
            return
        for k in ('reloj', 'bomba'):
            h = rm.pop(k, None)
            if h is not None:
                h.cancel()
        rm['muerte_subita'] = False
        sc = rm.setdefault('score', {1: 0, 2: 0})
        sc[ganador] = sc.get(ganador, 0) + 1
        if previo:
            previo()
        emit({'t': time.time(), 'ev': 'ronda_fin', 'sala': tit, 'ronda': rm.get('ronda'),
              'ganador': ganador, 'rondas': dict(sc)})
        if sc[ganador] >= rm.get('rondas', 5):
            rm['ganador_ronda'] = ganador
            rm['ganador'] = ganador
            terminar_partida(tit, rm, 'rondas')
            return
        rm['entre_rondas'] = True
        a_todos(rm, 0x16, 0x27, make_round_end_body(rm['ronda'] + 1, ganador, sc, lado_a(rm)))
        cambia = ((rm.get('destruccion') or rm.get('caceria')) and not rm.get('cambiado')
                  and rm['ronda'] == rm.get('rondas', 5) - 1)

        def arrancar():
            if rm.get('terminada') or not rm.get('jugando'):
                return
            rm['entre_rondas'] = False
            rm['ronda'] = rm.get('ronda', 1) + 1
            rm['banderas'] = {}
            rm['vivos'] = set(en_partida(rm))      # nueva ronda: solo los que estan en la partida
            rm['congelados'] = set()
            seg, _pts = room_time_points(rm.get('rc'))
            rm['fin_at'] = time.time() + seg + 5
            rm['reloj'] = asyncio.get_event_loop().call_later(seg + 5, fin_de_tiempo, tit, rm)
            a_todos(rm, 0x16, 0x25, make_new_round_body(rm['ronda'], seg + 5, cola_de(rm)))
            emit({'t': time.time(), 'ev': 'ronda_inicio', 'sala': tit, 'ronda': rm['ronda']})

        def nueva():
            if rm.get('terminada') or not rm.get('jugando'):
                return
            if cambia:
                cambio_de_lado(tit, rm)
                asyncio.get_event_loop().call_later(PAUSA_CAMBIO, arrancar)
            else:
                arrancar()
        asyncio.get_event_loop().call_later(PAUSA_RONDA, nueva)

    def cambio_de_lado(tit, rm):
        """Destruccion y Caceria: rojo y azul se intercambian (real en Destruccion, 23:16:12 y 23:20:57)."""
        sc = rm.setdefault('score', {1: 0, 2: 0})
        a_todos(rm, 0x16, 0x59, make_side_swap_body(sc.get(1, 0), sc.get(2, 0)))
        part = rm.get('part') or {}
        for oc in orden(rm):
            eq, pos = asignar_slot(rm, oc)
            rm['slots'][oc] = (3 - eq, pos)
            if oc in part:
                part[oc]['equipo'] = 3 - eq
            a_todos(rm, 0x16, 0x7d, bytes([0, asignar_idx(rm, oc), 3 - eq]).ljust(16, b'\x00'))
        a_todos(rm, 0x16, 0xa9, bytes(16))
        sc[1], sc[2] = sc.get(2, 0), sc.get(1, 0)
        rm['cambiado'] = True
        emit({'t': time.time(), 'ev': 'cambio_de_lado', 'sala': tit, 'rondas': dict(sc)})

    def bomba_explota(tit, rm):
        rm.pop('bomba', None)
        if rm.get('terminada') or rm.get('entre_rondas') or not rm.get('jugando'):
            return
        a_todos(rm, 0x16, 0x3b, bytes(16))
        emit({'t': time.time(), 'ev': 'bomba_explota', 'sala': tit})
        fin_de_ronda(tit, rm, lado_a(rm))

    def captura(tit, rm, bandera, bando):
        """16/36: bandera capturada (bando 1/2) o neutral (0)."""
        if rm.get('terminada') or rm.get('entre_rondas'):
            return
        ban = rm.setdefault('banderas', {})
        eq = EQUIPO_DE_BANDO.get(bando)
        if eq:
            ban[bandera] = eq
        else:
            ban.pop(bandera, None)
        emit({'t': time.time(), 'ev': 'captura', 'sala': tit, 'bandera': bandera, 'equipo': eq})
        if eq and len(ban) == BANDERAS and set(ban.values()) == {eq}:
            fin_de_ronda(tit, rm, eq)                  # todas las banderas
        elif rm.get('muerte_subita'):
            gan = lider_banderas(rm)
            if gan is not None:
                fin_de_ronda(tit, rm, gan)             # desempate tras llegar a 0 s

    def motivo_regla(tit, nombre):
        """Aviso si `nombre` no cumple las reglas del titulo de la sala ([SE], [R10-30]...), o None."""
        if not nombre or '[' not in (tit or ''):
            return None
        try:
            with db._lock:
                nivel = int((db.cuenta(nombre) or {}).get('nivel', 0))
                puestos = reglas_sala.personajes_equipados(db.db, nombre)
            return reglas_sala.motivo_rechazo(tit, nivel, puestos, rangos=cuentas_db.RANGOS)
        except Exception as e:
            emit({'t': time.time(), 'ev': 'regla_error', 'error': str(e)})
            return None

    def quitar_de_sala(c, avisar_al_que_sale=False):
        """Saca al jugador c de su sala. Avisa a todos 16/0b [nro]; si era el MASTER pasa el
        master al de numero mas bajo (16/0f [nro nuevo]); si la sala queda vacia, se borra."""
        tit, rm = sala_de(c)
        if rm is None or c not in rm.get('members', {}):
            return None
        ix = asignar_idx(rm, c)
        rm.get('observadores', set()).discard(c)
        if rm.get('jugando') and not rm.get('terminada') and c in (rm.get('part') or {}):
            rm['part'][c]['abandono'] = True        # se va a mitad de partida: cuenta como abandono
        a_todos(rm, 0x16, 0x0b, _b16(ix), excepto=None if avisar_al_que_sale else c)
        a_todos(rm, 0x14, 0x4d, make_room_weapons_body(False))     # real: a todos, tambien al que sale
        rm['members'].pop(c, None); rm.get('slots', {}).pop(c, None)
        rm.get('idx', {}).pop(c, None); rm.get('ready', {}).pop(c, None)
        if rm.get('jugando') and rm['members']:
            # En partida: si un equipo quedo vacio, la partida termina (real: 16/27 al que queda)
            # (cuentan solo los que estan EN la partida: los que esperan en la sala no la sostienen)
            equipos = {rm['slots'][o][0] for o in en_partida(rm) if o in rm.get('slots', {})} & {1, 2}
            if len(equipos) < 2:
                terminar_partida(tit, rm, 'abandono')
            elif c in (rm.get('vivos') or ()):           # se fue el ultimo vivo de su equipo: la ronda acaba
                rm['vivos'].discard(c)
                gan = ganador_por_bajas(rm)
                if gan:
                    fin_de_ronda(tit, rm, gan)
        u = conns.get(c, {}).get('user')
        if u is not None:
            u['room'] = None
        if not rm['members']:
            a_lobby(0x16, 0x31, (bytes([0]) + _nro(rm)).ljust(16, b'\x00'))   # sala borrada (real 16/31)
        else:
            aviso_jugadores(rm)                                               # cambia la cantidad (16/29)
        if not rm['members']:
            rooms.pop(tit, None)
            emit({'t': time.time(), 'ev': 'sala_borrada', 'sala': tit})
        elif rm.get('cid') == c:
            nuevo = orden(rm)[0]
            rm['cid'] = nuevo; rm['master'] = rm['members'][nuevo]
            a_todos(rm, 0x16, 0x0f, _b16(asignar_idx(rm, nuevo)))
            emit({'t': time.time(), 'ev': 'pase_master', 'sala': tit, 'nuevo': rm['master']})
        return ix

    async def client(reader, writer):
        _cid['n'] += 1; cid = _cid['n']
        pid = make_pid(cid)   # ID UNICO de esta cuenta
        emit({'t': time.time(), 'ev': 'connect', 'cid': cid, 'peer': str(writer.get_extra_info('peername'))})
        seq = 0; buf = b''; en_grupos = True; idx = {}; respuestas = 0; latidos = 0
        last_push = time.time()
        user = {'name': None, 'room': None}
        ip = ip_para(writer)                     # None: se dejan las direcciones grabadas

        def send_resp(b0, b2, b1, body):
            nonlocal seq
            if b2 == 0x16 and b1 == 0x01:          # lista de salas desde el ESTADO
                info = [(tit, _room_field_from_config(rm.get('rc') or rm.get('config'), len(rm.get('members', {})) or 1),
                         rm.get('no', 0)) for tit, rm in sorted(rooms.items(), key=lambda x: x[1].get('no', 0))]
                body = make_roomlist_body_multi(info) if info else make_empty_roomlist_body()
            elif b2 == 0x15 and b1 == 0x03 and user.get('room') in rooms:
                body = make_player_list_body_multi(jugadores(rooms[user['room']]))
            elif b2 == 0x15 and b1 == 0x03:          # LOBBY: solo los conectados de verdad (Bloque 3)
                body = make_player_list_body_multi(conectados())
            elif user['name']:
                body = rewrite_names(body, _visible(user['name']), roster)
                if b2 == 0x13 and b1 == 0x35:        # PERFIL desde la base local (Bloque 6)
                    body = cuentas_db.make_profile_body(body, db.cuenta(user['name']))
                    inv = next((m for m in MODULOS if m.__name__ == 'inventario'), None)
                    if inv is not None and hasattr(inv, 'monedas'):   # millaje [30] y saldo [34] reales
                        try:
                            with db._lock:
                                mo = inv.monedas(db.db, user['name'])
                            bb = bytearray(body)
                            bb[30:34] = int(mo.get('millaje', 0)).to_bytes(4, 'little')
                            bb[34:38] = int(mo.get('saldo', 0)).to_bytes(4, 'little')
                            body = bytes(bb)
                        except Exception as e:
                            emit({'t': time.time(), 'ev': 'perfil_monedas_ERROR', 'error': repr(e)})
                    body = cuentas_db.perfil_con_nombre(body, _visible(user['name']))
                    pr = next((m for m in MODULOS if m.__name__ == 'pride'), None)
                    if pr is not None:                   # el pride propio va en el mismo mensaje
                        try:
                            with db._lock:
                                body = pr.perfil_con_podio(db.db, pr.perfil_con_pride(db.db, user['name'], body))
                        except Exception as e:
                            emit({'t': time.time(), 'ev': 'perfil_pride_ERROR', 'error': repr(e)})
            body = con_puente(con_ip(b2, b1, rewrite_pid(body, b2, b1, pid), ip), conns, cid, ip, puente_modo())
            writer.write(t3.encrypt_message(b0, b1, b2, seq, body)); seq += 1
            if b2 == 0x16 and b1 == 0x01:          # y cuales de esas salas estan jugando (16/2b, como en vivo)
                # (15/12) El aviso "jugando" solo les llegaba a los que ya estaban en el lobby cuando empezo
                # la partida: el que iniciaba sesion despues veia la sala "esperando", al entrar le salia
                # "Listo" en vez de "Iniciar juego" y no podia unirse a la partida empezada.
                for _rm in rooms.values():
                    if _rm.get('jugando') and not _rm.get('terminada'):
                        writer.write(t3.encrypt_message(0x00, 0x2b, 0x16, seq,
                                                        (bytes([0]) + _nro(_rm) + b'\x01').ljust(16, b'\x00')))
                        seq += 1

        def push(b0, b2, b1, body):   # empuje CRUDO; usable desde otra conexion
            nonlocal seq
            try:
                writer.write(t3.encrypt_message(b0, b1, b2, seq,
                                                con_puente(con_ip(b2, b1, body, ip), conns, cid, ip, puente_modo()))); seq += 1
            except Exception:
                pass
        def al_lobby():                          # listas que pide el juego al volver de una sala
            send_resp(0x00, 0x15, 0x03, b'')
            send_resp(0x00, 0x16, 0x01, b'')

        conns[cid] = {'push': push, 'user': user, 'al_lobby': al_lobby}
        _ctx = {}

        def ctx():
            """Contexto de esta conexion para los modulos (se crea al conocer el nombre)."""
            if 'c' not in _ctx and user['name']:
                _ctx['c'] = modulos_ctx.Ctx(
                    nombre=user['name'], pid=pid, con=db.db, lock=db._lock,
                    push=lambda b2, b1, body: push(0x00, b2, b1, body),
                    push_a=push_a_nombre,
                    conectados=lambda: [n for n, _p in conectados()],
                    aviso=lambda txt: push(0x00, 0x13, 0x0f, make_system_notice(txt)),
                    emit=emit)
            return _ctx.get('c')

        def cuerpo(wire):
            mm = t3.decrypt_message(wire)
            return mm['body'] if mm else b''

        def responder_mapa(b2, b1, sustituir=None):
            """Responde con la rafaga real aprendida; `sustituir(rb1, rbody)` puede cambiar
            cuerpos (devuelve None para dejar el grabado)."""
            nonlocal respuestas
            occs = rmap.get((b2, b1))
            if not occs:
                emit({'t': time.time(), 'ev': 'req_SIN_MAPA', 'req': f'{b2:02x}/{b1:02x}'})
                return False
            oi = idx.get((b2, b1), 0)
            occ = occs[min(oi, len(occs) - 1)]
            idx[(b2, b1)] = oi + 1
            for (rb0, rb1, rbody) in occ:
                if b2 == 0x16 and rb1 in (0x29, 0x2b, 0x2d, 0x2f, 0x31):
                    # Avisos EN VIVO de la lista de salas que en la grabacion eran de OTROS
                    # jugadores del online (p. ej. "sala 1 con 6 jugadores"): no se copian.
                    # Los reales de este servidor los manda aviso_sala/aviso_jugadores/...
                    continue
                nb = sustituir(rb1, rbody) if sustituir else None
                if nb is not None:
                    push(rb0, b2, rb1, nb)
                    continue
                if b2 == 0x16 and rb1 == 0x05 and user.get('room') in rooms:
                    push(rb0, b2, rb1, estado(user['room'], rooms[user['room']])); continue
                if b2 == 0x16 and rb1 == 0x07 and user.get('room') in rooms and user['name']:
                    push(rb0, b2, rb1, info_de(rooms[user['room']], cid)); continue
                send_resp(rb0, b2, rb1, rbody)
            respuestas += 1
            emit({'t': time.time(), 'ev': 'resp', 'req': f'{b2:02x}/{b1:02x}', 'n': len(occ), 'seq': seq & 0xff})
            return True

        try:
            while True:
                try:
                    data = await asyncio.wait_for(reader.read(8192), timeout=idle)
                    if data == b'': break
                except asyncio.TimeoutError:
                    data = None
                msgs = []
                if data:
                    buf += data
                    msgs, buf = _frame_client(buf, t3)
                    for (b2, b1, wire) in msgs:
                        if b2 == 0x13 and b1 == 0x00 and user['name'] is None:
                            user['name'] = _parse_login_user(wire, t3)
                            emit({'t': time.time(), 'ev': 'login_user', 'cid': cid, 'user': user['name']})
                            if user['name']:
                                db.tocar(user['name'])     # crea la cuenta local si es nueva
                        elif b2 == 0x12 and b1 == 0x00:         # direccion UDP del juego
                            hb = cuerpo(wire)
                            if len(hb) >= 12:
                                user['udp'] = hb[:12]
                                if not conns[cid].get('puente'):
                                    conns[cid]['puente'] = await abrir_puente(conns, cid, emit, host)
                                emit({'t': time.time(), 'ev': 'udp', 'cid': cid,
                                      'privada': f'{hb[6]}.{hb[7]}.{hb[8]}.{hb[9]}:{int.from_bytes(hb[10:12], "big")}'})
                if en_grupos:
                    # Al loguear, responder SOLO el grupo 0 (login). El resto, una a una.
                    if msgs:
                        for m in (groups[0] if groups else []):
                            send_resp(m['b0'], m['b2'], m['b1'], m['body'])
                        await writer.drain()
                        en_grupos = False
                        emit({'t': time.time(), 'ev': 'login_resp',
                              'n': len(groups[0]) if groups else 0, 'user': user['name']})
                        refrescar_lobby(excepto=cid)          # los demas ven que entro (15/03)
                        if ctx() is not None:
                            for _m in MODULOS:
                                if hasattr(_m, 'al_login'):
                                    try:
                                        _m.al_login(ctx())
                                    except Exception as e:
                                        emit({'t': time.time(), 'ev': 'modulo_login_ERROR',
                                              'modulo': _m.__name__, 'error': repr(e)})
                            await writer.drain()
                    continue
                for (b2, b1, wire) in msgs:
                    op = (b2, b1)
                    tit, rm = sala_de(cid)
                    if op in MOD_OPS and ctx() is not None:    # MODULOS con estado (inventario, regalos, pride)
                        modn, h = MOD_OPS[op]
                        cambia_pride = op in ((0x17, 0x00), (0x17, 0x02), (0x17, 0x0e), (0x17, 0x22), (0x14, 0x86))
                        try:
                            antes = _companeros(user['name']) if cambia_pride else set()
                            h(ctx(), cuerpo(wire))
                            if cambia_pride:                     # la marca que ven sus amigos en MENSAJERIA
                                with db._lock:
                                    buddy_service.avisar_ext(db.db, antes | _companeros(user['name']))
                            emit({'t': time.time(), 'ev': 'modulo', 'modulo': modn, 'req': f'{b2:02x}/{b1:02x}'})
                            if rm is not None and op in ((0x14, 0x14), (0x14, 0x38), (0x14, 0x3a)):
                                # Real (GUION 21:07:01, PERFILES 02:59:04): quien cambia su equipo dentro de una
                                # sala se reenvia (16/07) a todos, tambien a el mismo.
                                a_todos(rm, 0x16, 0x07, info_de(rm, cid))
                            if modn == 'pride' and rm is not None and op in ((0x17, 0x00), (0x17, 0x02), (0x17, 0x0e),
                                                                            (0x17, 0x20), (0x17, 0x22), (0x1a, 0x30)):
                                # Real (GUION2): al cambiar el pride de alguien que esta en una sala,
                                # el servidor reenvia el estado de la sala (16/05) a sus miembros.
                                a_todos(rm, 0x16, 0x05, estado(tit, rm))
                        except Exception as e:
                            emit({'t': time.time(), 'ev': 'modulo_ERROR', 'modulo': modn,
                                  'req': f'{b2:02x}/{b1:02x}', 'error': repr(e)})
                            responder_mapa(b2, b1)               # nunca dejar al juego sin respuesta
                        finally:
                            if db.db.in_transaction:             # nunca dejar una escritura abierta
                                try:
                                    db.db.commit()
                                except Exception:
                                    db.db.rollback()
                                emit({'t': time.time(), 'ev': 'transaccion_cerrada', 'modulo': modn})
                        continue

                    prm = next((m for m in MODULOS if m.__name__ == 'pride'), None)
                    if op == (0x14, 0x84) and prm is not None and ctx() is not None:   # banderas de pride
                        with db._lock:
                            pd = prm.de(db.db, user['name'])
                        if pd:   # real (GUION): [00][1 con pride / 3 con marca][u32 0][01]
                            push(0x00, 0x14, 0x85, (bytes([0, 3 if pd.get('marca') else 1]) + bytes(4) + b'\x01').ljust(16, b'\x00'))
                        else:
                            responder_mapa(b2, b1)
                        continue

                    if op == (0x13, 0x30):                     # VOLVER A LA LISTA DE SERVIDORES
                        # Real (GUION2 01:32:54): 13/31 = 16x00; luego el juego abre conexiones
                        # nuevas y repite el login completo.
                        push(0x00, 0x13, 0x31, bytes(16))
                        quitar_de_sala(cid)
                        user['saliendo'] = True
                        emit({'t': time.time(), 'ev': 'lista_servidores', 'cid': cid, 'user': user['name']})
                        continue

                    if op == (0x15, 0x1e):                     # CAMBIO DE PANTALLA (0 lobby, 1 salas, 3 inventario, 4 tienda...)
                        # Real (GUION): 15/1f = 00 + la MISMA pantalla pedida. Antes se copiaba una
                        # respuesta grabada con pantalla 1 -> al abrir el inventario desde una sala
                        # el juego saltaba a la lista de salas.
                        pant = (cuerpo(wire) or b'\x00')[0]
                        push(0x00, 0x15, 0x1f, bytes([0, pant]).ljust(16, b'\x00'))
                        if pant == 0:
                            send_resp(0x00, 0x15, 0x03, b'')          # lista de jugadores (generada)
                        elif pant == 1:
                            send_resp(0x00, 0x16, 0x01, b'')          # lista de salas (generada)
                        emit({'t': time.time(), 'ev': 'pantalla', 'cid': cid, 'n': pant})
                        continue

                    if op == (0x13, 0x24):                     # VER PERFIL de un jugador (Bloque 3)
                        cpo = cuerpo(wire)
                        if cpo[:1] == bytes(1):
                            # Sin la cuenta (lo manda la mensajeria): el real NO responde (PERFILES 02:26:52, x2).
                            emit({'t': time.time(), 'ev': 'ver_perfil_sin_cuenta', 'cid': cid})
                            continue
                        quien = cuentas_db.parse_profile_request(cpo) or user['name'] or ''
                        if _uim is not None:                   # pueden pedirlo por el apodo nuevo
                            with db._lock:
                                quien = _uim.cuenta_de(db.db, quien)
                        ficha = cuentas_db.make_other_profile_body(_visible(quien), db.ver(quien))
                        pr = next((m for m in MODULOS if m.__name__ == 'pride'), None)
                        if pr is not None:
                            with db._lock:
                                ficha = pr.otro_con_pride(db.db, quien, ficha)
                        push(0x00, 0x13, 0x25, ficha)
                        emit({'t': time.time(), 'ev': 'ver_perfil', 'cid': cid, 'de': quien})
                        continue

                    if op == (0x12, 0x02):                     # latido: el real no responde
                        latidos += 1
                        emit({'t': time.time(), 'ev': 'latido_cli', 'n': latidos})
                        continue

                    if op == (0x16, 0x0c):                     # CREAR sala
                        if rm is not None:
                            quitar_de_sala(cid)
                        body = cuerpo(wire)
                        titulo = _parse_room_title(body) or ('Sala de ' + (user['name'] or f'jugador{cid}'))
                        cfg = body[1 + body[0]:] if (body and 1 + body[0] <= len(body)) else b''
                        base = titulo; k = 2
                        while titulo in rooms:
                            titulo = f'{base} ({k})'; k += 1
                        no = nuevo_numero_sala()
                        rooms[titulo] = {'master': user['name'], 'cid': cid, 'no': no, 'config': cfg,
                                         'rc': parse_room_cfg(body, es_opciones=False),
                                         'members': {cid: user['name']}, 'slots': {}, 'idx': {}, 'ready': {}}
                        asignar_idx(rooms[titulo], cid); asignar_slot(rooms[titulo], cid)
                        user['room'] = titulo
                        emit({'t': time.time(), 'ev': 'crear_sala', 'cid': cid, 'titulo': titulo,
                              'no': no, 'salas_totales': len(rooms)})
                        responder_mapa(b2, b1, lambda rb1, rbody:
                                       (rbody[:5] + bytes([no]) + rbody[6:]) if rb1 == 0x0d and len(rbody) > 6 else None)
                        aviso_sala(titulo, rooms[titulo], 0x2f)   # los del lobby la ven aparecer (16/2f)
                        push(0x00, 0x14, 0x4d, make_room_weapons_body(True))
                        continue

                    if op == (0x15, 0x22):                     # INVITAR: a quien se puede (real DESTRUCCION 23:10:07)
                        libres = [(nm, pid) for nm, pid in conectados() if nm != user['name']
                                  and not any(nm in r.get('members', {}).values() for r in rooms.values())]
                        push(0x00, 0x15, 0x23, make_invitables_body(libres))
                        emit({'t': time.time(), 'ev': 'invitables', 'cid': cid, 'n': len(libres)})
                        continue

                    if op == (0x15, 0x24):                     # INVITAR a los elegidos (real 23:10:09)
                        nicks, resto = parse_invitacion(cuerpo(wire) or b'')
                        for nick in nicks:
                            destino = next((c for c in sorted(conns, reverse=True)
                                            if (conns[c].get('user') or {}).get('name')
                                            and _visible(conns[c]['user']['name']) == nick), None)
                            if destino is None or destino == cid or conns[destino]['user'].get('room'):
                                continue                       # ya no esta, o entro a una sala
                            push(0x00, 0x15, 0x25, _relleno16(b'\0' + _lu(nick)))
                            conns[destino]['push'](0x00, 0x15, 0x27,
                                                   _relleno16(b'\0' + _lu(_visible(user['name'])) + resto))
                            emit({'t': time.time(), 'ev': 'invitacion', 'cid': cid, 'a': destino})
                        continue

                    rapido = op == (0x16, 0x08)                # INICIO RAPIDO: igual que unirse, elige el servidor
                    if rapido and sala_para_entrar(rooms, cid) is None:
                        push(0x00, 0x13, 0x0f, make_system_notice('No hay ninguna sala con lugar. Crea una.'))
                        emit({'t': time.time(), 'ev': 'rapido_sin_sala', 'cid': cid})
                        continue
                    if op == (0x16, 0x06) or rapido:           # UNIRSE (byte 0 = numero de sala)
                        body = b'' if rapido else cuerpo(wire)
                        want = body[0] if body else None
                        target = sala_para_entrar(rooms, cid) if rapido else next(((t, r) for t, r in rooms.items() if r.get('no') == want
                                       and cid not in r.get('members', {})), None)
                        if target is None:   # respaldo: cualquier sala donde no este
                            target = next(((t, r) for t, r in rooms.items()
                                           if cid not in r.get('members', {})), None)
                        if target is None:
                            emit({'t': time.time(), 'ev': 'unir_sin_sala', 'cid': cid, 'pedido': want})
                            continue
                        if rm is not None:
                            quitar_de_sala(cid)
                        tit, rm = target
                        rm['members'][cid] = user['name']
                        if tipo_de_entrada(body) == 2:            # entra como OBSERVADOR (real 15:49:15)
                            hacer_observador(rm, cid)
                        asignar_idx(rm, cid); asignar_slot(rm, cid)
                        user['room'] = tit
                        mi_info = info_de(rm, cid); st = estado(tit, rm)
                        if rapido:                               # en el inicio rapido la ficha va primero (real)
                            push(0x00, 0x16, 0x07, mi_info)
                        push(0x00, 0x16, 0x05, st)               # al que entra: la sala + su ficha
                        if not rapido:
                            push(0x00, 0x16, 0x07, mi_info)      # (mismo orden que el real en KICK)
                        push(0x00, 0x14, 0x4d, make_room_weapons_body(True))
                        for oc in orden(rm):                     # y como estan los demas (Listo)
                            if oc != cid and rm.get('ready', {}).get(oc):
                                push(0x00, 0x16, 0x3d, _b16(asignar_idx(rm, oc), 1))
                        if rm.get('jugando') and not rm.get('terminada'):
                            # Partida EN CURSO: quienes estan jugando (16/17, como en JOIN2). Sin esto el que
                            # entraba a la sala los veia como "Listo"/"no listo" de la sala en espera (15/12).
                            for oc in en_partida(rm):
                                if oc != cid:
                                    push(0x00, 0x16, 0x17, _b16(asignar_idx(rm, oc), 3 if oc in rm.get('entrando', ()) else 4))
                        # A los que ya estaban: SOLO la ficha del que entra (como el real en
                        # MASTER/KICK). Reenviarles el 16/05 completo les rehacia la lista y, al
                        # cambiar B de equipo, A dejaba de verlo.
                        a_todos(rm, 0x16, 0x07, mi_info, excepto=cid)
                        respuestas += 1
                        emit({'t': time.time(), 'ev': 'unir_sala', 'cid': cid, 'sala': tit, 'no': rm.get('no'),
                              'nro': asignar_idx(rm, cid), 'miembros': [j[0] for j in jugadores(rm)]})
                        aviso_jugadores(rm)                      # los del lobby ven +1 jugador (16/29)
                        motivo = motivo_regla(tit, user['name'])  # REGLAS PROPIAS (reglas_sala.py)
                        if rm.get('jugando') and user['name'] in rm.get('expulsados', ()):
                            motivo = 'Te expulsaron por votacion: podras entrar cuando termine esta partida.'
                        if motivo:
                            quitar_de_sala(cid, avisar_al_que_sale=True)   # como la expulsion real (KICK)
                            push(0x00, 0x13, 0x0f, make_system_notice(motivo))
                            emit({'t': time.time(), 'ev': 'regla_sala', 'cid': cid, 'sala': tit, 'motivo': motivo})
                        continue

                    if op == (0x16, 0x5c) and rm is not None:  # pedido al entrar: solo 16/5d
                        # (la grabacion JOIN2 agregaba 16/17 y 16/35 = eventos de PARTIDA EN CURSO;
                        # en salas en espera el real solo responde 16/5d)
                        push(0x00, 0x16, 0x5d, bytes(16))
                        continue

                    if op == (0x16, 0x52) and rm is not None:  # CARGADO en la sala
                        yo = asignar_idx(rm, cid)
                        push(0x00, 0x16, 0x53, _b16(yo))
                        for oc in orden(rm):
                            if oc != cid:
                                push(0x00, 0x16, 0x53, _b16(asignar_idx(rm, oc)))
                        a_todos(rm, 0x16, 0x53, _b16(yo), excepto=cid)
                        # (NO reenviar su propia ficha aqui: llegaba DESPUES del 'cargado' y el
                        # juego lo volvia a tratar como 'cargando' -> boton Listo desactivado.
                        # El real, tras 16/52, solo manda los 16/53.)
                        emit({'t': time.time(), 'ev': 'cargado', 'cid': cid, 'nro': yo})
                        continue

                    if op == (0x16, 0x12) and rm is not None:  # CAMBIAR DE EQUIPO
                        team, _pos = asignar_slot(rm, cid)
                        nuevo = 2 if team == 1 else 1
                        usados = {p for (t, p) in [rm['slots'][o] for o in rm['slots'] if o != cid] if t == nuevo}
                        pos = next(i for i in range(16) if i not in usados)
                        rm['slots'][cid] = (nuevo, pos)
                        a_todos(rm, 0x16, 0x13, _b16(asignar_idx(rm, cid), nuevo, pos))
                        emit({'t': time.time(), 'ev': 'cambio_equipo', 'cid': cid, 'equipo': nuevo, 'pos': pos})
                        continue

                    if op == (0x16, 0x3c) and rm is not None:  # LISTO / quitar Listo
                        b = cuerpo(wire); v = 1 if (b and b[0]) else 0
                        rm.setdefault('ready', {})[cid] = v
                        a_todos(rm, 0x16, 0x3d, _b16(asignar_idx(rm, cid), v))
                        emit({'t': time.time(), 'ev': 'listo', 'cid': cid, 'valor': v})
                        continue

                    if op == (0x13, 0x0e):                     # CHAT
                        b = cuerpo(wire)
                        texto = b[7:7 + b[6]].decode('utf-16-le', 'ignore').strip() if len(b) > 7 else ''
                        if texto[:1] in ('/', '!') and ctx() is not None and any(
                                m.comando(ctx(), texto) for m in MODULOS if hasattr(m, 'comando')):
                            emit({'t': time.time(), 'ev': 'comando', 'cid': cid, 'texto': texto})
                            continue
                        if texto[:1] in ('/', '!') and cuentas_db.niveles_activos() and user['name']:
                            r = comando_prueba(user['name'], texto)
                            if r:
                                push(0x00, 0x13, 0x0f, make_system_notice(r))
                                refrescar_lobby()                  # que se vea la insignia nueva en la lista
                                emit({'t': time.time(), 'ev': 'comando', 'cid': cid, 'texto': texto})
                                continue
                        msg = make_chat_body(user['name'], b)
                        if rm is not None:
                            a_todos(rm, 0x13, 0x0f, msg)
                        else:                                  # en el lobby: a los del lobby
                            for oc, c in list(conns.items()):
                                if not c['user'].get('room'):
                                    c['push'](0x00, 0x13, 0x0f, msg)
                        emit({'t': time.time(), 'ev': 'chat', 'cid': cid, 'en_sala': rm is not None})
                        continue

                    if op == (0x16, 0x14) and rm is not None:  # CAMBIAR OPCIONES (master)
                        b = cuerpo(wire)
                        nt = _parse_room_title(b)
                        if b and 1 + b[0] <= len(b):
                            rm['config'] = b[1 + b[0]:]
                            rm['rc'] = parse_room_cfg(b, es_opciones=True) or rm.get('rc')
                        if nt and nt != tit and nt not in rooms:
                            rooms[nt] = rooms.pop(tit)
                            for oc in rm['members']:
                                if oc in conns:
                                    conns[oc]['user']['room'] = nt
                            tit = nt
                        ack = make_options_ack(b)
                        a_todos(rm, 0x16, 0x15, ack)
                        for oc in orden(rm):
                            a_todos(rm, 0x16, 0x07, info_de(rm, oc))
                        emit({'t': time.time(), 'ev': 'opciones', 'cid': cid, 'sala': tit})
                        t_act = next((t for t, r in rooms.items() if r is rm), tit)
                        aviso_sala(t_act, rm, 0x2d)              # los del lobby ven el cambio (16/2d)
                        continue

                    if op == (0x16, 0x50) and rm is not None:  # EXPULSAR (byte 0 = numero)
                        b = cuerpo(wire); objetivo = b[0] if b else None
                        victima = next((oc for oc in rm['members'] if asignar_idx(rm, oc) == objetivo
                                        and oc != cid), None)
                        push(0x00, 0x16, 0x51, _b16())
                        if victima is not None and rm.get('cid') == cid:
                            quitar_de_sala(victima, avisar_al_que_sale=True)
                            emit({'t': time.time(), 'ev': 'expulsar', 'cid': cid, 'nro': objetivo,
                                  'expulsado': conns.get(victima, {}).get('user', {}).get('name')})
                        continue

                    if op == (0x16, 0x0a):                     # SALIR de la sala
                        ix = quitar_de_sala(cid) if rm is not None else None
                        # Real (GUION): el que sale recibe 16/0b [SU numero] + lista del lobby
                        # (15/03) + lista de salas (16/01). Antes dependia de la grabacion y a
                        # veces no le llegaba la confirmacion.
                        push(0x00, 0x16, 0x0b, _b16(ix or 0))
                        send_resp(0x00, 0x15, 0x03, b'')
                        send_resp(0x00, 0x16, 0x01, b'')
                        emit({'t': time.time(), 'ev': 'salir_sala', 'cid': cid, 'nro': ix,
                              'salas_totales': len(rooms)})
                        continue

                    # ---------------- BLOQUE 4: PARTIDA ----------------
                    if op == (0x12, 0x00):                     # direccion UDP -> eco (12/01 real)
                        hb = cuerpo(wire)
                        push(0x00, 0x12, 0x01, (bytes([0]) + hb[:15]).ljust(16, b'\x00'))
                        continue

                    if op in ((0x12, 0x0a), (0x16, 0x64), (0x16, 0xa2), (0x16, 0x86)):   # sin respuesta (real)
                        continue

                    if op in ((0x14, 0x70), (0x14, 0x78)):     # eventos de partida -> ack vacio
                        push(0x00, 0x14, b1 + 1, bytes(16))
                        continue

                    if op == (0x16, 0x18) and rm is not None and es_caceria(rm.get('rc')):
                        listos = 1 + sum(1 for o, v in (rm.get('ready') or {}).items()
                                         if v and o in rm.get('members', {}) and o != rm.get('cid'))
                        if listos < CACERIA_MINIMO:            # real MODOS3 15:14:42
                            push(0x00, 0x16, 0x19, bytes([0xa3]).ljust(16, b'\x00'))
                            push(0x00, 0x16, 0x19, bytes([0xab]).ljust(16, b'\x00'))
                            push(0x00, 0x13, 0x0f, make_system_notice(AVISO_CACERIA.format(listos)))
                            emit({'t': time.time(), 'ev': 'caceria_faltan', 'sala': tit, 'listos': listos})
                            continue

                    if op == (0x16, 0x18) and rm is not None and len(
                            {asignar_slot(rm, o)[0] for o in listos_de(rm)} & {1, 2}) < 2:
                        push(0x00, 0x16, 0x19, bytes([0xa3]).ljust(16, b'\x00'))   # sin rival: real GRABADOR 16:09:21
                        push(0x00, 0x16, 0x19, bytes([0xab]).ljust(16, b'\x00'))
                        emit({'t': time.time(), 'ev': 'iniciar_sin_rival', 'sala': tit})
                        continue

                    if op == (0x16, 0x18) and rm is not None:  # INICIAR JUEGO (master)
                        rm['jugando'] = True; rm['score'] = {1: 0, 2: 0}
                        rm['terminada'] = False; rm['fin_at'] = None; rm['volver_prog'] = False
                        rm['muerte_subita'] = False
                        rm['conquest'] = es_conquest(rm.get('rc'))
                        rm['destruccion'] = es_destruccion(rm.get('rc'))
                        rm['icehold'] = es_icehold(rm.get('rc'))
                        rm['caceria'] = es_caceria(rm.get('rc'))
                        rm['por_rondas'] = rm['conquest'] or rm['destruccion'] or rm['icehold'] or rm['caceria']
                        for k in ('votos_rechazados', 'expulsados'):
                            rm.pop(k, None)
                        v_ = rm.pop('voto', None)
                        if v_ is not None:
                            v_['reloj'].cancel()
                        rm['congelados'] = set(); rm['entrando'] = set()
                        rm['ronda'] = 1; rm['rondas'] = rondas_para_ganar(rm.get('rc'))
                        rm['banderas'] = {}; rm['entre_rondas'] = False; rm.pop('ganador_ronda', None)
                        rm['cambiado'] = False; rm['vivos'] = set(listos_de(rm))
                        b_ = rm.pop('bomba', None)
                        if b_ is not None:
                            b_.cancel()
                        rm['inicio'] = time.time(); rm.pop('resultados', None)
                        rm['part'] = {oc: {'nombre': rm['members'][oc] or f'jugador{oc}',
                                           'equipo': asignar_slot(rm, oc)[0], 'kills': 0, 'muertes': 0}
                                      for oc in listos_de(rm)}
                        h = rm.pop('reloj', None)
                        if h is not None:
                            h.cancel()
                        for oc in orden(rm):                   # a todos: "jugador X cargando"
                            if oc in rm['part'] or es_obs(rm, oc):  # solo los que entran (y los observadores)
                                a_todos(rm, 0x16, 0x17, _b16(asignar_idx(rm, oc), 3))
                        # "empieza" (16/19) solo a los que entran: el que no dio Listo lo recibia y su juego
                        # cargaba la partida igual (15/12). Se queda en la sala viendo a los demas "en JUEGO".
                        for oc in orden(rm):
                            if (oc in rm['part'] or es_obs(rm, oc)) and oc in conns:
                                conns[oc]['push'](0x00, 0x16, 0x19, bytes(16))
                        aviso_estado(rm, True)                   # en la lista: "jugando" (16/2b)
                        emit({'t': time.time(), 'ev': 'partida_inicio', 'sala': tit,
                              'jugadores': [j[0] for j in jugadores(rm)]})
                        continue

                    if op == (0x16, 0x22) and rm is not None:  # MAPA CARGADO
                        # El que entra con la partida empezada queda "cargando" (3) solo en ICE HOLD, donde llega
                        # congelado hasta que lo revivan (real 15:05:37). En los demas modos juega ya (4): con 3
                        # quedaba sin aparecer bien y sin armas (Deathmatch, 15/12).
                        if cid in rm.get('entrando', ()) and not rm.get('icehold'):
                            rm['entrando'].discard(cid)
                        a_todos(rm, 0x16, 0x17, _b16(asignar_idx(rm, cid), 3 if (cid in rm.get('entrando', ()) or es_obs(rm, cid)) else 4))
                        # RELOJ: arranca con el primero que carga (real: fin = 1a carga + tiempo + 5 s)
                        ahora = time.time()
                        if not rm.get('fin_at'):
                            seg, _pts = room_time_points(rm.get('rc'))
                            rm['fin_at'] = ahora + seg + 5
                            rm['reloj'] = asyncio.get_event_loop().call_later(
                                seg + 5, fin_de_tiempo, tit, rm)
                        restante = rm['fin_at'] - ahora
                        push(0x00, 0x16, 0x23, make_loaded_body(-(-restante // 1),
                                                                cola_de(rm)))
                        emit({'t': time.time(), 'ev': 'partida_cargado', 'cid': cid})
                        continue

                    if op == (0x16, 0x34) and rm is not None:  # ELIMINACION
                        # 16/34 lo manda EL QUE MUERE: [numero del que mata][numero del que muere][1 = vale doble]
                        # (Ice Hold con 3 jugadores, 21/11: solo asi cuadran las rondas). Antes se leia al reves:
                        # el marcador salia igual, pero las kills y la victoria de la base quedaban cambiadas.
                        b = cuerpo(wire)
                        n_mata = b[0] if b else 0
                        n_muere = b[1] if len(b) > 1 else n_mata
                        kc = next((o for o in rm['members'] if asignar_idx(rm, o) == n_mata), None)
                        vc = next((o for o in rm['members'] if asignar_idx(rm, o) == n_muere), None)
                        team = asignar_slot(rm, kc)[0] if kc is not None else None
                        vteam = asignar_slot(rm, vc)[0] if vc is not None else None
                        propia = kc is None or kc == vc            # se mato solo (caida, granada propia)
                        sc = rm.setdefault('score', {1: 0, 2: 0})
                        if not rm.get('por_rondas') and not propia and team:
                            sc[team] = sc.get(team, 0) + 1 + (b[2] if len(b) > 2 and b[2] in (0, 1) else 0)
                        elif modo_sala(rm.get('rc')) == 'deathmatch' and propia and vteam in (1, 2) and not es_obs(rm, vc):
                            # Tirarse o matarse solo: el punto es del equipo contrario. Regla contada por el usuario
                            # (15/12); no hay ninguna grabada en Deathmatch. Nadie suma la baja, solo la muerte.
                            sc[3 - vteam] = sc.get(3 - vteam, 0) + 1
                        marcador = lambda: a_todos(rm, 0x16, 0x35, make_score_body(sc.get(1, 0), sc.get(2, 0), n_mata, n_muere))
                        part = rm.get('part') or {}
                        if not rm.get('terminada'):
                            if kc in part and not propia:
                                part[kc]['kills'] += 1
                                if len(b) > 3 and b[3] == 1:       # headshot (nunca viene en bajas de lobo)
                                    reto(rm, kc, 'headshot')
                            if vc in part:
                                part[vc]['muertes'] += 1
                        emit({'t': time.time(), 'ev': 'eliminacion', 'cid': cid, 'mata': n_mata, 'muere': n_muere,
                              'marcador': dict(sc), 'marcas': b[2:11].hex()})
                        _seg, pts = room_time_points(rm.get('rc'))
                        activa = not rm.get('entre_rondas') and not rm.get('terminada')
                        if rm.get('destruccion') or rm.get('caceria'):
                            if vc is not None and activa:
                                rm.setdefault('vivos', set(rm['members'])).discard(vc)
                            gan = ganador_por_bajas(rm)
                            if gan:
                                fin_de_ronda(tit, rm, gan, previo=marcador)
                            else:
                                marcador()
                        elif rm.get('icehold'):
                            if vc is not None and activa:
                                rm.setdefault('congelados', set()).add(vc)
                            gan = ice_ganador(rm) if activa else None
                            if gan is None and activa and rm.get('muerte_subita') and vteam:
                                gan = 3 - vteam                # SUPUESTO: empate a 0 s, decide la baja
                            if gan:
                                fin_de_ronda(tit, rm, gan, previo=marcador)
                            else:
                                marcador()
                        elif rm.get('conquest'):
                            marcador()
                            # Las kills no suman, PERO empatados en 0 s una baja decide la ronda. Grabado
                            # (EX-Conquest 23:55:47): murio el jugador del equipo 2 y la ronda fue para el
                            # equipo 2. No se entiende por que; se copia tal cual.
                            if rm.get('muerte_subita') and vteam and activa:
                                fin_de_ronda(tit, rm, vteam)
                        else:
                            marcador()
                            if max(sc.get(1, 0), sc.get(2, 0)) >= pts:   # llego a los puntos -> fin
                                terminar_partida(tit, rm, 'puntos')
                            elif rm.get('muerte_subita') and sc.get(1, 0) != sc.get(2, 0):
                                terminar_partida(tit, rm, 'muerte_subita')   # desempate -> gana
                        continue

                    if op == (0x16, 0x66) and rm is not None:  # VOTACION PARA EXPULSAR: pedirla
                        b = cuerpo(wire)
                        nro, motivo = (b[0], b[1]) if len(b) > 1 else (0xff, 0xff)
                        obj = next((o for o in rm['members'] if asignar_idx(rm, o) == nro), None)
                        err = voto_error(rm, cid, obj, motivo)
                        if err is None and motivo != VOTO_AUTOMATICO:
                            inv = next((m for m in MODULOS if m.__name__ == 'inventario'), None)
                            if inv is not None and user['name']:
                                with db._lock:
                                    if not inv.quitar(db.db, user['name'], VOTO_ARTICULO, 1):
                                        err = VOTO_NO              # no tiene el articulo
                        if err is not None:
                            push(0x00, 0x16, 0x67, bytes([err]).ljust(16, b'\x00'))
                            emit({'t': time.time(), 'ev': 'voto_rechazado', 'cid': cid, 'codigo': err})
                        else:
                            voto_empezar(tit, rm, cid, obj, motivo)
                        continue

                    if op == (0x16, 0x68) and rm is not None:  # VOTACION: un voto
                        b = cuerpo(wire)
                        if len(b) > 1:
                            voto_poner(rm, cid, b[0], b[1])
                        continue

                    if op == (0x16, 0x62) and rm is not None:  # ICE HOLD: revivir
                        b = cuerpo(wire)
                        n_revive = b[0] if b else 0
                        n_revivido = b[1] if len(b) > 1 else 0
                        oc = next((o for o in rm['members'] if asignar_idx(rm, o) == n_revivido), None)
                        eq, pos = asignar_slot(rm, oc) if oc is not None else (0, 0)
                        a_todos(rm, 0x16, 0x63, bytes([0, n_revivido, eq, pos, n_revive]).ljust(16, b'\x00'))
                        if oc is not None:
                            rm.setdefault('congelados', set()).discard(oc)
                            if oc in rm.get('entrando', set()):        # el que entro empezada ya juega
                                rm['entrando'].discard(oc)
                                a_todos(rm, 0x16, 0x17, _b16(n_revivido, 4))
                        emit({'t': time.time(), 'ev': 'revivir', 'sala': tit, 'revive': n_revive, 'revivido': n_revivido})
                        continue

                    if op == (0x16, 0x1c) and rm is not None:  # ENTRAR A UNA PARTIDA EMPEZADA
                        ix = asignar_idx(rm, cid)
                        a_todos(rm, 0x16, 0x17, _b16(ix, 3))
                        a_todos(rm, 0x16, 0x1d, _b16(ix, 3))
                        if rm.get('jugando') and not rm.get('terminada') and not es_obs(rm, cid):
                            part = rm.setdefault('part', {})
                            part.setdefault(cid, {'nombre': rm['members'].get(cid) or f'jugador{cid}',
                                                  'equipo': asignar_slot(rm, cid)[0], 'kills': 0, 'muertes': 0})
                            part[cid]['abandono'] = False          # se habia ido y vuelve a la partida
                            rm.setdefault('entrando', set()).add(cid)
                            rm.setdefault('vivos', set()).add(cid)
                            if rm.get('icehold'):
                                rm.setdefault('congelados', set()).add(cid)   # entra congelado (real 15:05:37)
                        emit({'t': time.time(), 'ev': 'entrar_empezada', 'sala': tit, 'nro': ix})
                        continue

                    if op == (0x16, 0x36) and rm is not None:  # CONQUEST: bandera capturada
                        b = cuerpo(wire)
                        a_todos(rm, 0x16, 0x37, bytes(16))
                        if rm.get('jugando') and rm.get('conquest') and len(b) >= 2 and b[0] < BANDERAS:
                            captura(tit, rm, b[0], b[1])
                        continue

                    if op == (0x16, 0x38) and rm is not None and rm.get('destruccion'):   # BOMBA PLANTADA
                        a_todos(rm, 0x16, 0x39, bytes([0, BOMBA_SEG]).ljust(16, b'\x00'))
                        if rm.get('jugando') and not rm.get('entre_rondas') and rm.get('bomba') is None:
                            h = rm.pop('reloj', None)          # SUPUESTO: con la bomba puesta manda su reloj
                            if h is not None:
                                h.cancel()
                            rm['bomba'] = asyncio.get_event_loop().call_later(BOMBA_SEG, bomba_explota, tit, rm)
                            emit({'t': time.time(), 'ev': 'bomba_plantada', 'sala': tit})
                            reto(rm, cid, 'bomba')
                        continue

                    if op == (0x16, 0x3a) and rm is not None and rm.get('destruccion'):   # BOMBA DESACTIVADA
                        if rm.get('bomba') is not None and not rm.get('entre_rondas'):
                            rm.pop('bomba').cancel()
                            a_todos(rm, 0x16, 0x3b, bytes(16))
                            emit({'t': time.time(), 'ev': 'bomba_desactivada', 'sala': tit})
                            fin_de_ronda(tit, rm, 3 - lado_a(rm))
                        continue

                    if op == (0x16, 0x32) and rm is not None and rm.get('por_rondas') and not rm.get('terminada'):
                        # Fin de una ronda que no es la ultima: el real contesta con la cuenta de antes.
                        push(0x00, 0x16, 0x33, resultado33(user['name'], db.cuenta(user['name']))
                             if user['name'] else _MATCH_RES33)
                        continue

                    if op == (0x16, 0x72):                     # resultado del jugador -> ack
                        push(0x00, 0x16, 0x73, bytes(16))
                        continue

                    if op == (0x16, 0x32) and rm is not None:  # fin de partida -> resultados
                        # Resultados DESDE LA BASE (Bloque 6). Real: primero experiencia de antes
                        # con los contadores nuevos; ~10 s despues la experiencia nueva + ganado.
                        r = (rm.get('resultados') or {}).get(user['name'])
                        if r:
                            c0 = dict(r['despues'], experiencia=r['antes']['experiencia'])
                            push(0x00, 0x16, 0x33, resultado33(user['name'], c0))
                        else:
                            push(0x00, 0x16, 0x33, resultado33(user['name'], db.cuenta(user['name']))
                                 if user['name'] else _MATCH_RES33)
                        programar_volver(rm)                   # una sola vez por sala (cada juego manda 16/32)
                        emit({'t': time.time(), 'ev': 'partida_fin', 'cid': cid})
                        continue

                    responder_mapa(b2, b1)
                await writer.drain()
                # KEEP-ALIVE: ping de presencia (16/5b real) cada ~10 s.
                if not en_grupos and (time.time() - last_push) >= 10.0:
                    writer.write(t3.encrypt_message(0x00, 0x5b, 0x16, seq, _PRESENCE_PING)); seq += 1
                    await writer.drain(); last_push = time.time()
                    emit({'t': time.time(), 'ev': 'presencia', 'seq': seq & 0xff})
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            # Al desconectarse: salir de la sala como si apretara "salir" (pasa master si toca).
            try:
                quitar_de_sala(cid)
            except Exception:
                pass
            puente = (conns.pop(cid, None) or {}).get('puente')
            if puente:
                puente.transport.close()
            emit({'t': time.time(), 'ev': 'cierre', 'cid': cid, 'respuestas': respuestas,
                  'user': user['name'], 'salas_totales': len(rooms)})
            try:
                if user['name']:
                    refrescar_lobby()                   # los demas ven que se fue (15/03)
            except Exception:
                pass
            writer.close()
            try: await writer.wait_closed()
            except OSError: pass
    return await asyncio.start_server(client, host, port)


def server_groups(capture_dir, port):
    """Agrupa los bytes del servidor segun la LINEA DE TIEMPO real: cada grupo son los
    bytes que el servidor envio tras un mensaje del cliente (hasta el siguiente). La
    concatenacion de los grupos == stream original exacto (clave fija => valido para un
    cliente nuevo). Se descartan los grupos vacios. Esto reproduce los 'empujones' del
    servidor (p.ej. la lista de salas), que el replay 1-por-recv no entregaba."""
    jsonl = Path(capture_dir) / 'private-streams.jsonl'
    groups = []; pend = b''
    if jsonl.exists():
        for line in jsonl.read_text(encoding='utf-8', errors='ignore').splitlines():
            try: r = json.loads(line)
            except Exception: continue
            if r.get('kind') != 'data' or r.get('server_port') != port:
                continue
            if r.get('direction') == 'server_to_client':
                pend += bytes.fromhex(r['hex'])
            else:  # client_to_server: cierra el grupo actual
                groups.append(pend); pend = b''
        groups.append(pend)
    return [g for g in groups if g]


async def group_service(port, groups, session_dir, name, host='0.0.0.0', idle=0.8, keepalive=None, ka_seq=0, pushes=None, push_interval=8.0):
    """Sirve `groups` (lista de blobs del servidor) en orden, entregando el siguiente
    grupo cada vez que el cliente envia algo O tras `idle` segundos sin actividad
    (drenado). Asi se entrega TODO el stream del servidor, incluidos los empujones
    grandes, sin trocear mensajes. Clave fija => el cliente lo acepta."""
    meta = (Path(session_dir) / f'{name}-events.jsonl').open('a', encoding='utf-8')
    def emit(d): meta.write(json.dumps(d) + '\n'); meta.flush()
    async def client(reader, writer):
        peer = writer.get_extra_info('peername')
        emit({'t': time.time(), 'ev': 'connect', 'peer': str(peer), 'grupos': len(groups)})
        gi = 0
        try:
            while gi < len(groups):
                trigger = 'recv'
                try:
                    data = await asyncio.wait_for(reader.read(8192), timeout=idle)
                    if data == b'':
                        emit({'t': time.time(), 'ev': 'cierre_cliente', 'grupo_idx': gi}); break
                    emit({'t': time.time(), 'ev': 'recv', 'bytes': len(data)})
                except asyncio.TimeoutError:
                    trigger = 'idle'
                writer.write(groups[gi]); await writer.drain()
                emit({'t': time.time(), 'ev': 'grupo', 'idx': gi, 'bytes': len(groups[gi]), 'trigger': trigger})
                gi += 1
            emit({'t': time.time(), 'ev': 'todos_los_grupos_enviados', 'n': gi})
            # tras los grupos: responder a cada latido del cliente con un ACK grabado
            # (clave fija => valido). Si el cliente no valida la secuencia estrictamente,
            # esto sostiene el lobby indefinidamente ciclando los ACK.
            es_gen = callable(keepalive)
            srv_seq = ka_seq        # contador UNICO de seq del servidor (ACKs y empujones)
            push_idx = 0
            last_push = time.time()
            while True:
                try:
                    data = await asyncio.wait_for(reader.read(8192), timeout=1.0)
                    if data == b'': break
                    if keepalive:
                        ack = keepalive(srv_seq) if es_gen else keepalive[srv_seq % len(keepalive)]
                        writer.write(ack); await writer.drain()
                        emit({'t': time.time(), 'ev': 'ack_latido', 'seq': srv_seq & 0xff, 'bytes': len(ack)})
                        srv_seq += 1
                except asyncio.TimeoutError:
                    pass
                # empujon periodico del servidor (actualizaciones), para que el cliente no
                # de la conexion por muerta (~28s sin empujon => reconecta)
                if pushes and (time.time() - last_push) >= push_interval:
                    msg = pushes(push_idx, srv_seq)
                    writer.write(msg); await writer.drain()
                    emit({'t': time.time(), 'ev': 'empujon', 'seq': srv_seq & 0xff, 'idx': push_idx, 'bytes': len(msg)})
                    srv_seq += 1; push_idx += 1; last_push = time.time()
        except (ConnectionError, asyncio.CancelledError):
            pass
        finally:
            writer.close()
            try: await writer.wait_closed()
            except OSError: pass
    return await asyncio.start_server(client, host, port)

async def stub_service(port, replies, session_dir, name, ordered=True, host='127.0.0.1'):
    """Reproduce el lado servidor. ordered=True: una respuesta por cada mensaje del
    cliente (fiel al intercambio real, clave fija => el cliente la acepta)."""
    log = (Path(session_dir) / f'client-{port}.bin').open('ab')
    meta = (Path(session_dir) / f'{name}-events.jsonl').open('a', encoding='utf-8')
    def emit(d): meta.write(json.dumps(d) + '\n'); meta.flush()
    async def client(reader, writer):
        peer = writer.get_extra_info('peername')
        emit({'t': time.time(), 'ev': 'connect', 'peer': str(peer)})
        if ordered:
            idx = 0
            try:
                while True:
                    data = await reader.read(4096)
                    if not data: break
                    log.write(data); log.flush()
                    emit({'t': time.time(), 'ev': 'recv', 'bytes': len(data), 'hex': data.hex()})
                    if idx < len(replies):
                        writer.write(cable_con_ip(replies[idx], ip_para(writer))); await writer.drain()
                        emit({'t': time.time(), 'ev': 'reply', 'idx': idx, 'bytes': len(replies[idx])})
                        idx += 1
                    else:
                        emit({'t': time.time(), 'ev': 'sin_mas_respuestas', 'recv_idx': idx})
            except (ConnectionError, asyncio.CancelledError): pass
            finally:
                writer.close()
                try: await writer.wait_closed()
                except OSError: pass
            return
        # modo ráfaga (compatibilidad)
        async def pump_in():
            try:
                while True:
                    data = await reader.read(4096)
                    if not data: break
                    log.write(data); log.flush()
                    emit({'t': time.time(), 'ev': 'recv', 'bytes': len(data)})
            except (ConnectionError, asyncio.CancelledError): pass
        task = asyncio.ensure_future(pump_in())
        try:
            for i, rep in enumerate(replies):
                await asyncio.sleep(0.05)
                writer.write(rep); await writer.drain()
                emit({'t': time.time(), 'ev': 'reply', 'idx': i, 'bytes': len(rep)})
        except (ConnectionError, asyncio.CancelledError): pass
        finally:
            await asyncio.sleep(1.0)
            task.cancel()
            writer.close()
            try: await writer.wait_closed()
            except OSError: pass
    return await asyncio.start_server(client, host, port)

async def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capture', required=True, help='carpeta proxy-game-* con las respuestas grabadas')
    p.add_argument('--session', default=None)
    args = p.parse_args()
    sess = Path(args.session or ('local-lobby-' + time.strftime('%Y%m%d-%H%M%S')))
    sess.mkdir(parents=True, exist_ok=True)
    buddy = await buddy_service.start_service(19704, log_path=str(sess / 'buddy-events.jsonl'))
    broker = await stub_service(19701, recorded_server_bytes(args.capture, 39701), sess, 'broker')
    main_ch = await stub_service(19702, recorded_server_bytes(args.capture, 39702), sess, 'main')
    print(f'LOBBY LOCAL listo en 127.0.0.1: Buddy 19704 (REAL), Broker 19701 (replay clave-fija ordenado), Principal 19702 (replay). Sesion: {sess}', flush=True)
    async with buddy, broker, main_ch:
        await asyncio.gather(buddy.serve_forever(), broker.serve_forever(), main_ch.serve_forever())

if __name__ == '__main__':
    try: asyncio.run(main())
    except KeyboardInterrupt: pass
