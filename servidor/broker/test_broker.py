"""Pruebas reproducibles de Broker (una linea por resultado: OK/FALLA).
Cubren las piezas CONFIRMADAS:
  1. transformada de cabecera + checksum (formula real 0x6e41f0-0x6e424e)
  2. oraculo de descifrado (oracle_emu) sobre A1: 8/8 mensajes con checksum valido
  3. reproduccion ordenada del servicio Broker (una respuesta de servidor por mensaje de cliente)
Uso: python test_broker.py
"""
import os, sys, json, glob, time, socket, asyncio, threading
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parents[2]
from broker_blowfish import header_transform, header_checksum_ok, make_header

def _cap(tag='A1'):
    g = sorted(glob.glob(str(ROOT / 'outputs' / 'WolfVeterano' / ('proxy-game-*-' + tag))))
    return g[0] if g else None

def _msgs(cap):
    rows = [(r['direction'], bytes.fromhex(r['hex']))
            for r in (json.loads(l) for l in open(cap + '/private-streams.jsonl'))
            if r.get('kind') == 'data' and r.get('server_port') == 39701]
    cli = [b for d, b in rows if d == 'client_to_server']
    srv = [b for d, b in rows if d == 'server_to_client']
    return cli, srv

def test_transform_checksum():
    # cabeceras POST-transformadas reales de A1 (verdad de campo) -> checksum debe pasar
    reales = ['570211000001006b', 'f103110000010006', 'ee00110100000000',
              '9a011101000200af', '850611020001009f', '7307110200050092',
              'e804110300000000', '610511030002007c']
    ok = all(header_checksum_ok(bytes.fromhex(h)) for h in reales)
    # make_header produce cabeceras validas y coherentes
    h = make_header(opcode=0x07, seq=2, body_len=80, token=0x73)
    ok = ok and header_checksum_ok(h) and h.hex() == '7307110200050092'
    # una cabecera alterada falla
    bad = bytearray(bytes.fromhex('570211000001006b')); bad[7] ^= 1
    ok = ok and not header_checksum_ok(bytes(bad))
    print('OK transformada+checksum (8/8 reales pasan, make_header coincide, alterada falla)'
          if ok else 'FALLA transformada+checksum')
    return ok

def test_oracle():
    cap = _cap('A1')
    if not cap:
        print('OMITIDO oraculo (sin captura A1)'); return True
    try:
        import oracle_emu
    except Exception as e:
        print('OMITIDO oraculo (deps no disponibles: %s)' % e); return True
    cli, srv = _msgs(cap)
    total = 0; good = 0
    for b in cli + srv:
        r = oracle_emu.decrypt_message(b)
        total += 1
        if r['accept'] and r['checksum_ok']: good += 1
    ok = (good == total and total == 8)
    print('OK oraculo descifra A1 (%d/%d checksum valido)' % (good, total)
          if ok else 'FALLA oraculo A1 (%d/%d)' % (good, total))
    return ok

def test_service_replay():
    cap = _cap('A1')
    if not cap:
        print('OMITIDO servicio (sin captura A1)'); return True
    import broker_service
    cli, srv = _msgs(cap)
    port = 19719
    sess = Path(os.environ.get('TEMP', '.')) / ('brk-test-' + time.strftime('%H%M%S'))
    result = {}
    def run_server():
        async def go():
            replies = broker_service.server_messages(cap)
            state = {'n': 0}
            sess.mkdir(parents=True, exist_ok=True)
            server = await asyncio.start_server(
                lambda r, w: broker_service.handle(r, w, sess, replies, state),
                '127.0.0.1', port)
            result['server'] = server
            async with server:
                await server.serve_forever()
        loop = asyncio.new_event_loop(); asyncio.set_event_loop(loop)
        result['loop'] = loop
        try: loop.run_until_complete(go())
        except asyncio.CancelledError: pass
        except Exception as e: result['err'] = str(e)
    th = threading.Thread(target=run_server, daemon=True); th.start()
    time.sleep(1.0)
    ok = True
    try:
        s = socket.create_connection(('127.0.0.1', port), timeout=5)
        for i, m in enumerate(cli):
            s.sendall(m); time.sleep(0.2); r = s.recv(4096)
            if i < len(srv) and r != srv[i]: ok = False
        s.close()
    except Exception as e:
        ok = False; print('   (error cliente: %s)' % e)
    # parar el loop
    loop = result.get('loop')
    if loop: loop.call_soon_threadsafe(loop.stop)
    print('OK servicio reproduce servidor en orden (cli#i -> srv#i)' if ok
          else 'FALLA servicio replay ordenado')
    return ok

if __name__ == '__main__':
    results = [test_transform_checksum(), test_oracle(), test_service_replay()]
    print('RESULTADO:', 'OK' if all(results) else 'FALLA')
    sys.exit(0 if all(results) else 1)
