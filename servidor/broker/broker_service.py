"""Broker local de Wolfteam Veterano (loopback).

FUNDAMENTO (confirmado por emulacion del binario real):
  - El cifrado de Broker usa el contexto type-3, con clave FIJA derivada de la
    SEMILLA EMBEBIDA en el cliente (Wolfteam.bin+0x229398). Es la MISMA para toda
    sesion: el contexto ctx-type3-seed.bin descifra A1/A2/B1/C1 con checksum valido.
  - Por tanto, los bytes CIFRADOS del servidor capturados en una sesion previa
    se descifran correctamente en CUALQUIER sesion nueva del cliente (mismo
    contexto, mismo checksum). => Un Broker de REPRODUCCION ordenada es aceptado
    por el descifrador del cliente, sin necesidad de re-cifrar en vivo.
  - Estructura de mensaje (post-descifrado+transformada):
      b0=token  b1=opcode  b2=0x11  b3=secuencia  b4=0  b5=len/16  b6=0  b7=checksum
      opcode: cliente par, servidor = par|1  (02/03 login, 00/01, 06/07 nombres, 04/05 salas)

ESTRATEGIA: por cada mensaje del cliente se envia el siguiente mensaje del
servidor (de la captura A1), respetando el pareo peticion->respuesta observado:
  cli#0(login) -> srv#0(ack) ; cli#1 -> srv#1 ; cli#2(selecciona) -> srv#2(nombres) ; cli#3 -> srv#3(salas)

El servicio NO cifra en vivo (no hace falta): reenvia los bytes grabados. Registra
todo lo que el cliente envia y lo DESCIFRA offline (oracle_emu) para evidencia.

VALIDACION: solo se declara exito si el CLIENTE REAL completa una sesion NUEVA
contra este servicio local y llega a la lista de salas, con evidencia de que no
hubo reenvio al servidor en linea. Hasta esa prueba: FUNCIONAL POR DISENO, PENDIENTE
DE VALIDACION CON CLIENTE REAL.
Solo loopback. No realiza conexiones salientes.
"""
import asyncio, argparse, json, time
from pathlib import Path

def server_messages(capture_dir):
    """Mensajes del servidor (39701) en orden, de una captura proxy-game-*."""
    out = []
    p = Path(capture_dir) / 'private-streams.jsonl'
    for line in p.read_text(encoding='utf-8', errors='ignore').splitlines():
        try: r = json.loads(line)
        except Exception: continue
        if r.get('kind') == 'data' and r.get('server_port') == 39701 and r.get('direction') == 'server_to_client':
            out.append(bytes.fromhex(r['hex']))
    return out

async def handle(reader, writer, sess, replies, state):
    sid = 'c%d' % state['n']; state['n'] += 1
    peer = writer.get_extra_info('peername')
    rawlog = (sess / ('broker-%s-client.bin' % sid)).open('ab')
    ev = (sess / 'broker-events.jsonl').open('a', encoding='utf-8')
    def emit(d): ev.write(json.dumps(d) + '\n'); ev.flush()
    emit({'t': time.time(), 'ev': 'connect', 'sid': sid, 'peer': str(peer)})
    idx = 0
    try:
        while True:
            data = await reader.read(4096)
            if not data:
                emit({'t': time.time(), 'ev': 'client_closed', 'sid': sid}); break
            rawlog.write(data); rawlog.flush()
            emit({'t': time.time(), 'ev': 'recv', 'sid': sid, 'len': len(data), 'hex': data.hex()})
            # responder con el siguiente mensaje del servidor
            if idx < len(replies):
                writer.write(replies[idx])
                await writer.drain()
                emit({'t': time.time(), 'ev': 'send', 'sid': sid, 'idx': idx, 'len': len(replies[idx])})
                idx += 1
            else:
                emit({'t': time.time(), 'ev': 'no_more_replies', 'sid': sid, 'recv_idx': idx})
    except Exception as e:
        emit({'t': time.time(), 'ev': 'error', 'sid': sid, 'err': str(e)})
    finally:
        try: writer.close()
        except Exception: pass

async def main_async(args):
    sess = Path(args.session); sess.mkdir(parents=True, exist_ok=True)
    replies = server_messages(args.replay)
    print('Broker local: %d mensajes de servidor cargados de %s' % (len(replies), args.replay), flush=True)
    state = {'n': 0}
    server = await asyncio.start_server(
        lambda r, w: handle(r, w, sess, replies, state), '127.0.0.1', args.port)
    print('BROKER LOCAL escuchando en 127.0.0.1:%d (solo loopback)' % args.port, flush=True)
    async with server:
        await server.serve_forever()

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--session', required=True, help='carpeta de salida para registros')
    ap.add_argument('--replay', required=True, help='carpeta proxy-game-* con los mensajes del servidor')
    ap.add_argument('--port', type=int, default=19701)
    args = ap.parse_args()
    try:
        asyncio.run(main_async(args))
    except KeyboardInterrupt:
        pass
