"""Valida el flujo de UNIRSE sin el juego: A crea sala; B pide lista, VE la sala de A,
y manda 16/06 (unirse). Comprueba que el servidor responde 16/07+16/05 (unirse aceptado)."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3

SALA = 'proxy-game-20261118-122955-SALA'; A1 = 'proxy-game-20261117-123605-A1'
JOIN = next((d for d in sorted(os.listdir('.')) if 'JOIN2' in d), None)
sala_cli = ll._decode_dir_msgs(SALA, 'client_to_server', 39702, t3)
a1_cli = ll._decode_dir_msgs(A1, 'client_to_server', 39702, t3)
join_cli = ll._decode_dir_msgs(JOIN, 'client_to_server', 39702, t3)
def find(msgs, b2, b1): return next((m for m in msgs if m[2] == b2 and m[3] == b1), None)
loginA = find(sala_cli, 0x13, 0x00); createA = find(sala_cli, 0x16, 0x0c)
loginB = find(a1_cli, 0x13, 0x00); pollB = find(sala_cli, 0x16, 0x00)
joinB = find(join_cli, 0x16, 0x06)   # el mensaje de UNIRSE capturado
def enc(m, seq): _, b0, b2, b1, body = m; return t3.encrypt_message(b0, b1, b2, seq, body)

async def read_server(reader, dur=0.8):
    buf = b''; out = []; end = asyncio.get_event_loop().time() + dur
    while asyncio.get_event_loop().time() < end:
        try:
            data = await asyncio.wait_for(reader.read(8192), timeout=0.2)
            if data == b'': break
            buf += data
        except asyncio.TimeoutError: pass
        while len(buf) >= 8:
            mm = t3.decrypt_message(buf)
            if not mm or mm['total'] > len(buf) or not mm['checksum_ok']: break
            out.append((mm['header'][2], mm['header'][1], mm['body'])); buf = buf[mm['total']:]
    return out

async def main():
    g, ns, rmap, ros = ll.principal_responder_data(A1)
    scratch = os.path.dirname(os.path.abspath(__file__))
    server = await ll.principal_server(39799, g, ns, rmap, ros, scratch, 'test_join', host='127.0.0.1')
    ra, wa = await asyncio.open_connection('127.0.0.1', 39799)
    wa.write(enc(loginA, 0)); await wa.drain(); await read_server(ra, 0.5)
    wa.write(enc(createA, 1)); await wa.drain(); await read_server(ra, 0.5)
    print('A creo su sala.')
    rb, wb = await asyncio.open_connection('127.0.0.1', 39799)
    wb.write(enc(loginB, 0)); await wb.drain(); await read_server(rb, 0.5)
    wb.write(enc(pollB, 1)); await wb.drain(); resp = await read_server(rb, 0.8)
    import re
    vistos = [mt.group().decode('utf-16-le') for (b2,b1,body) in resp if (b2,b1)==(0x16,0x01)
              for mt in re.finditer(rb'(?:[\x20-\x7e\xa1]\x00){3,}', body)]
    print('B ve en la lista:', vistos or '(nada)')
    # B se UNE
    if joinB:
        wb.write(enc(joinB, 2)); await wb.drain(); r2 = await read_server(rb, 1.0)
        ops = [f'{b2:02x}/{b1:02x}' for (b2,b1,body) in r2]
        print('respuesta del servidor al UNIRSE (16/06):', ops)
        ok = any(o == '16/07' for o in ops) and any(o == '16/05' for o in ops)
        # A cambia sus personajes dentro de la sala: 14/3b para el y 16/07 para TODOS (real GUION 21:07:01)
        await read_server(ra, 0.3)
        wa.write(t3.encrypt_message(0, 0x3a, 0x14, 2, bytes([2, 1]) + bytes(14))); await wa.drain()
        a, b = await read_server(ra, 0.8), await read_server(rb, 0.8)
        a7, b7 = ([x[2] for x in m if x[:2] == (0x16, 0x07)] for m in (a, b))
        ok2 = any(x[:2] == (0x14, 0x3b) for x in a) and len(a7) == 1 and a7 == b7
        print('RESULTADO:', 'OK - cambio de equipo reenviado a toda la sala' if ok2 else f'MAL {a} {b}')
        ok = ok and ok2
        print('RESULTADO:', 'OK - el servidor ACEPTA el unirse (16/07+16/05)' if ok else 'revisar: '+str(ops))
    else:
        print('no halle un 16/06 de ejemplo en la captura JOIN2')
    for w in (wa, wb): w.close()
    server.close(); await server.wait_closed()

asyncio.run(main())
