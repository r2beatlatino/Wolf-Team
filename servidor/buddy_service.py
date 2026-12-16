"""Local Buddy service (puerto 39704 del juego): handshake con retos nuevos + AMIGOS con estado.

Handshake 0x1000/0x1001/0x1010 igual que antes (sin autenticar cuentas online). Tras el login todo va
en claro como [u16 len][u16 op][cuerpo]. Protocolo: protocolo/amigos_pride.md (Buddy2.dll + capturas).

  0x0000            keepalive (se ignora; ANTES cerraba la conexion)
  0x3150 -> 0x3151  grupos (grabado, estatico)
  0x3010 -> 0x3fff  estado de un usuario
  0x3000 -> 0x3001  agregar amigo (+0x3fff con su estado)
  0x3002 -> 0x3003  eliminar amigo
  0x3004 -> 0x3005  mover de grupo (SUPUESTO formato [52 id][u16 grupo])
  0x3100/02/04/10 -> +1 con rtc 0 (0x3104 = datos de pride, se guardan)
  0x2020 -> 0x2021  tunel a los destinatarios conectados (susurro C011, solicitud C041, respuesta C042,
                    eliminar C043, pride C065...). flag=1 y destino desconectado: se guarda y se
                    entrega al conectarse (SUPUESTO: como 0x2021, no como 0x2010).
Login: 0x1012 lista desde la base, 0x1011, 0x3fff de cada amigo conectado y 0x3fff(1) del que entra a
quienes lo tienen como amigo. Al salir: 0x3fff(0) (PROBABLE, no grabado).
Base: cuentas_db.DB_PATH (respeta WV_CUENTAS_DB), tablas amigos / amigos_ext / buddy_pendientes.
"""
from pathlib import Path
import asyncio, json, os, struct, argparse, uuid, sqlite3, time
from buddy_protocol import frame, parse_frame, open_envelope, decode_body, derive_key, captured_frames
ROOT = Path(__file__).resolve().parent

# Registro compartido de conexiones buddy del proceso: nombre(minusculas) -> {'nombre', 'writer'}
CONEXIONES = {}

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS amigos (
    cuenta TEXT NOT NULL COLLATE NOCASE,
    amigo  TEXT NOT NULL COLLATE NOCASE,
    grupo  INTEGER NOT NULL DEFAULT 0,
    creado REAL NOT NULL,
    PRIMARY KEY (cuenta, amigo)
);
CREATE TABLE IF NOT EXISTS amigos_ext (cuenta TEXT PRIMARY KEY COLLATE NOCASE, ext BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS buddy_pendientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, destino TEXT NOT NULL COLLATE NOCASE, origen TEXT NOT NULL,
    sub INTEGER NOT NULL, datos BLOB NOT NULL, creado REAL NOT NULL
);
"""


def templates():
    sources = [ROOT / name for name in ('proxy-game-20261117-123605-A1', 'proxy-game-20261117-124154-A2', 'proxy-game-20261117-125319-B1')]
    packets = [captured_frames(source)['server_to_client'] for source in sources]
    for opcode in (0x1012, 0x1011, 0x3151):
        if len({p[opcode] for p in packets}) != 1: raise ValueError('Reply differs by sample; generic template not justified')
    tails = {parse_frame(p[0x1001], 0x1001)[4:] for p in packets}
    if len(tails) != 1: raise ValueError('Challenge suffix differs across samples')
    return next(iter(tails)), {opcode: packets[0][opcode] for opcode in (0x1012, 0x1011, 0x3151)}


# ---------------- formatos ----------------
def fixa(s, n): return (s or '').encode('latin1', 'replace')[:n - 1].ljust(n, b'\0')
def fixu(s, n): return (s or '').encode('utf-16-le')[:n - 2].ljust(n, b'\0')
def rd_id(b, o=0): return b[o:o + 52].split(b'\0', 1)[0].decode('latin1', 'ignore')

def buddy_entry(fid, nick, group, flag=1):
    """Registro de amigo (180 B) de 0x1012 / 0x3001 (VERIFICADO)."""
    return fixa(fid, 52) + fixu(nick, 40) + bytes(56) + struct.pack('<HH', flag, group & 0xffff) + bytes(28)

def lista_1012(amigos):                     # [(id, nick, grupo)]
    return frame(0x1012, struct.pack('<H', len(amigos)) + b''.join(buddy_entry(*a) for a in amigos))

def estado_3fff(fid, online):
    return frame(0x3fff, struct.pack('<H', 1) + fixa(fid, 52) + bytes([1 if online else 0]) + bytes(12))

def agregado_3001(fid, nick, group, rtc=0):
    return frame(0x3001, struct.pack('<H', rtc) + buddy_entry(fid, nick, group) + struct.pack('<H', group & 0xffff))

def eliminado_3003(fid, rtc=0):
    return frame(0x3003, struct.pack('<H', rtc) + fixa(fid, 52))

def rtc_frame(op, rtc=0):
    return frame(op, struct.pack('<H', rtc))

def parse_2020(body):
    flag = body[0]; sub, n = struct.unpack_from('<HH', body, 1)
    data = body[5:5 + n]; o = 5 + n
    cnt = struct.unpack_from('<H', body, o)[0] if len(body) >= o + 2 else 0; o += 2
    dest = [rd_id(body, o + 52 * k) for k in range(cnt) if o + 52 * k + 1 <= len(body)]
    return flag, sub, data, dest

def tunel_2021(sender_id, sender_nick, sub, data):
    return frame(0x2021, fixa(sender_id, 52) + fixu(sender_nick, 40) + struct.pack('<HH', sub, len(data)) + bytes(data))


# ---------------- base ----------------
def abrir_base(path=None):
    if path is None:
        import cuentas_db
        path = os.environ.get('WV_CUENTAS_DB') or cuentas_db.DB_PATH
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    import cuentas_db
    con = cuentas_db.compartida(path)     # LA MISMA conexion que el principal (evita 'database is locked')
    con.executescript(_ESQUEMA); con.commit()
    return con

def amigos_de(con, nombre):
    return [(r[0], r[1]) for r in con.execute('SELECT amigo, grupo FROM amigos WHERE cuenta=? ORDER BY creado', (nombre,))]

def quienes_me_tienen(con, nombre):
    return [r[0] for r in con.execute('SELECT cuenta FROM amigos WHERE amigo=?', (nombre,))]

def conectado(nombre):
    return (nombre or '').lower() in CONEXIONES

def enviar_a(nombre, data):
    c = CONEXIONES.get((nombre or '').lower())
    if not c: return False
    try:
        c['writer'].write(data); return True
    except Exception:
        return False


EXT = 0xC065          # subcodigo del tunel con los 16 B de 0x3104: nivel y marca que se ven en MENSAJERIA

def ext_de(con, nombre):
    """[nivel u8][numero de marca u32][u16 0][4 x u16 de la marca][0], como lo lee el juego (cshell+0x366cf0). El propio
    juego solo lo manda al registrar la marca, y por eso los amigos se veian todos con el nivel y la marca de fabrica."""
    import pride
    try:
        p = pride.de(con, nombre) or {}
        nivel = pride._nivel(con, nombre)
    except sqlite3.Error:
        return None
    m = p.get('marca') or ''
    num = p.get('marca_num', 0) if len(m) == 12 else 0
    return struct.pack('<BIH4HB', nivel, num, 0, *([int(m[i:i + 3]) for i in (0, 3, 6, 9)] if num else [0] * 4), 0)

def nick_de(con, cuenta):
    """El nombre que se ve. La MENSAJERIA mostraba la cuenta a quien tiene otro apodo (15/12)."""
    import pride
    try:
        return pride._nick(con, cuenta)
    except sqlite3.Error:
        return cuenta

def enviar_ext(con, destino, de_quien):
    ext = ext_de(con, de_quien)
    if ext:
        enviar_a(destino, tunel_2021(de_quien, nick_de(con, de_quien), EXT, ext))

def avisar_ext(con, nombres):
    """Nivel y marca nuevos de `nombres` a los amigos que los tienen y estan conectados."""
    if not CONEXIONES:
        return
    for n in nombres:
        for quien in quienes_me_tienen(con, n):
            if conectado(quien):
                enviar_ext(con, quien, n)


async def start_service(port=19704, log_path=None, host='127.0.0.1', db_path=None):
    suffix, replies = templates()
    log_path = Path(log_path) if log_path else None
    con = abrir_base(db_path)

    def log(session, event, **fields):
        if log_path:
            with log_path.open('a', encoding='utf-8') as file: file.write(json.dumps({'session': session, 'event': event, 't': time.time(), **fields}) + '\n')

    async def receive(reader, timeout=300):
        header = await asyncio.wait_for(reader.readexactly(4), timeout)
        length, opcode = struct.unpack('<HH', header)
        if length < 4 or length > 8192: raise ValueError('Invalid frame length')
        return opcode, header + await asyncio.wait_for(reader.readexactly(length - 4), 30)

    def al_entrar(me, writer):
        amigos = amigos_de(con, me)
        writer.write(lista_1012([(a, nick_de(con, a), g) for a, g in amigos]) + replies[0x1011])
        for a, _g in amigos:                                  # estado de mis amigos conectados
            if conectado(a): writer.write(estado_3fff(CONEXIONES[a.lower()]['nombre'], True))
        for quien in quienes_me_tienen(con, me):              # aviso a quienes me tienen
            enviar_a(quien, estado_3fff(me, True))
        for a, _g in amigos:
            enviar_ext(con, me, a)
        avisar_ext(con, [me])
        pend = con.execute('SELECT id, origen, sub, datos FROM buddy_pendientes WHERE destino=? ORDER BY id', (me,)).fetchall()
        for _i, origen, sub, datos in pend:
            writer.write(tunel_2021(origen, nick_de(con, origen), sub, datos))
        if pend:
            con.execute('DELETE FROM buddy_pendientes WHERE destino=?', (me,)); con.commit()

    def manejar(me, opcode, body, writer, session):
        if opcode == 0x0000: return                            # keepalive
        if opcode == 0x3150:
            writer.write(replies[0x3151]); return
        if opcode == 0x3010:
            fid = rd_id(body); writer.write(estado_3fff(fid, conectado(fid))); return
        if opcode == 0x3000:
            fid = rd_id(body); grupo = struct.unpack_from('<H', body, 84)[0] if len(body) >= 86 else 0
            if not fid or fid.lower() == me.lower():
                writer.write(agregado_3001(fid, fid, grupo, rtc=1)); return
            con.execute('INSERT OR REPLACE INTO amigos VALUES (?,?,?,?)', (me, fid, grupo, time.time())); con.commit()
            writer.write(agregado_3001(fid, nick_de(con, fid), grupo) + estado_3fff(fid, conectado(fid)))
            enviar_ext(con, me, fid)
            log(session, 'amigo_agregado', amigo=fid, grupo=grupo); return
        if opcode == 0x3002:
            fid = rd_id(body)
            # SUPUESTO: la amistad se borra en los dos sentidos
            con.execute('DELETE FROM amigos WHERE (cuenta=? AND amigo=?) OR (cuenta=? AND amigo=?)', (me, fid, fid, me)); con.commit()
            writer.write(eliminado_3003(fid)); log(session, 'amigo_eliminado', amigo=fid); return
        if opcode == 0x3004:                                   # SUPUESTO formato
            fid = rd_id(body)
            if len(body) >= 54:
                con.execute('UPDATE amigos SET grupo=? WHERE cuenta=? AND amigo=?', (struct.unpack_from('<H', body, 52)[0], me, fid)); con.commit()
            writer.write(rtc_frame(0x3005)); return
        if opcode == 0x3104:
            con.execute('INSERT OR REPLACE INTO amigos_ext VALUES (?,?)', (me, bytes(body))); con.commit()
            writer.write(rtc_frame(0x3105)); return
        if opcode in (0x3100, 0x3102, 0x3110):
            writer.write(rtc_frame(opcode + 1)); return
        if opcode == 0x2020:
            flag, sub, data, dest = parse_2020(body)
            if sub == EXT:                                     # el juego pone el id del pride, no el numero de la marca
                data = ext_de(con, me) or data
            for d in dest:
                if not enviar_a(d, tunel_2021(me, nick_de(con, me), sub, data)) and flag == 1:
                    con.execute('INSERT INTO buddy_pendientes (destino, origen, sub, datos, creado) VALUES (?,?,?,?,?)',
                                (d, me, sub, bytes(data), time.time())); con.commit()
            log(session, 'tunel', sub=hex(sub), destinos=dest); return
        log(session, 'unsupported_message', opcode=hex(opcode), bytes=len(body))   # se ignora, NO se cierra

    async def client(reader, writer):
        session = uuid.uuid4().hex; me = None
        try:
            opcode, message = await receive(reader)
            if opcode != 0x1000 or len(message) != 4: raise ValueError('Unexpected greeting')
            challenge = os.urandom(4); writer.write(frame(0x1001, challenge + suffix)); await writer.drain(); log(session, 'challenge_issued')
            opcode, message = await receive(reader)
            if opcode != 0x1010: raise ValueError('Unexpected request')
            identity, ciphertext = open_envelope(message, challenge)
            body = None
            for clave in (b'', b'local'):              # sin contrasena (grabado) o la que pasa jugar.py
                try:
                    body = decode_body(ciphertext, derive_key(identity, clave, challenge)); break
                except ValueError:
                    pass
            if body is None: raise ValueError('Body validation failed')
            if len(body) != 132 or struct.unpack_from('<I', body)[0] != 27 or body[4:24].split(b'\0', 1)[0] != b'': raise ValueError('Unsupported internal access body')
            # This proves protocol envelope validity only, NOT account authentication.
            me = identity.decode('latin1', 'ignore'); identity = b''; body = b''
            viejo = CONEXIONES.get(me.lower())
            CONEXIONES[me.lower()] = {'nombre': me, 'writer': writer}
            if viejo and viejo['writer'] is not writer:
                try: viejo['writer'].close()
                except Exception: pass
            al_entrar(me, writer); await writer.drain()
            log(session, 'buddy_exchange_validated', account_authentication=False, cuenta=me)
            while True:
                opcode, message = await receive(reader, timeout=3600)
                manejar(me, opcode, message[4:], writer, session)
                await writer.drain()
        except (ValueError, asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError, OSError) as e:
            # el motivo (sin datos de la cuenta): antes no se anotaba y no se veia por que fallaba el login
            log(session, 'connection_closed', motivo=type(e).__name__, detalle=str(e)[:120], cuenta=me)
        finally:
            if me and CONEXIONES.get(me.lower(), {}).get('writer') is writer:
                del CONEXIONES[me.lower()]
                for quien in quienes_me_tienen(con, me):
                    enviar_a(quien, estado_3fff(me, False))
            writer.close()
            try: await writer.wait_closed()
            except OSError: pass
    return await asyncio.start_server(client, host, port)


async def main(port):
    server = await start_service(port, ROOT / 'buddy-service-events.jsonl')
    print(f'Local Buddy service on 127.0.0.1:{port}; amigos con base local, sin autenticacion online.', flush=True)
    async with server: await server.serve_forever()

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__); p.add_argument('--port', type=int, default=19704)
    try: asyncio.run(main(p.parse_args().port))
    except KeyboardInterrupt: pass
