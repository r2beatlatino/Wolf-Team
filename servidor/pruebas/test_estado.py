"""Prueba del servidor CON ESTADO sin el juego: dos clientes simulados.
A (CuentaB02) crea una sala; B (CuentaA01) pide la lista y debe VER la sala de A."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3

SALA = 'proxy-game-20261118-122955-SALA'
A1 = 'proxy-game-20261117-123605-A1'
sala_cli = ll._decode_dir_msgs(SALA, 'client_to_server', 39702, t3)
a1_cli = ll._decode_dir_msgs(A1, 'client_to_server', 39702, t3)
def find(msgs, b2, b1): return next((m for m in msgs if m[2] == b2 and m[3] == b1), None)
loginA  = find(sala_cli, 0x13, 0x00)   # CuentaB02
createA = find(sala_cli, 0x16, 0x0c)   # crea "¡Ven y unete!"
loginB  = find(a1_cli,   0x13, 0x00)   # CuentaA01
pollB   = find(sala_cli, 0x16, 0x00) or find(a1_cli, 0x16, 0x00)

def enc(m, seq):
    _, b0, b2, b1, body = m
    return t3.encrypt_message(b0, b1, b2, seq, body)

async def read_server(reader, dur=0.8):
    """Lee y descifra los mensajes del servidor durante `dur` segundos."""
    buf = b''; out = []
    end = asyncio.get_event_loop().time() + dur
    while asyncio.get_event_loop().time() < end:
        try:
            data = await asyncio.wait_for(reader.read(8192), timeout=0.2)
            if data == b'': break
            buf += data
        except asyncio.TimeoutError:
            pass
        while len(buf) >= 8:
            mm = t3.decrypt_message(buf)
            if not mm or mm['total'] > len(buf) or not mm['checksum_ok']: break
            out.append((mm['header'][2], mm['header'][1], mm['body'])); buf = buf[mm['total']:]
    return out

async def main():
    grupos, next_seq, rmap, roster = ll.principal_responder_data(A1)
    scratch = os.path.dirname(os.path.abspath(__file__))
    server = await ll.principal_server(39799, grupos, next_seq, rmap, roster, scratch, 'test_estado', host='127.0.0.1')

    # --- Cliente A: login CuentaB02 + crear sala ---
    ra, wa = await asyncio.open_connection('127.0.0.1', 39799)
    wa.write(enc(loginA, 0)); await wa.drain(); await read_server(ra, 0.6)
    wa.write(enc(createA, 1)); await wa.drain(); await read_server(ra, 0.6)
    print('A (CuentaB02) creo su sala.')

    # --- Cliente B: login CuentaA01 + pedir lista de salas ---
    rb, wb = await asyncio.open_connection('127.0.0.1', 39799)
    wb.write(enc(loginB, 0)); await wb.drain(); await read_server(rb, 0.6)
    wb.write(enc(pollB, 1)); await wb.drain()
    resp = await read_server(rb, 1.0)

    # Buscar un 16/01 (lista de salas) en lo que recibio B y leer los nombres
    import re
    vistos = []
    for (b2, b1, body) in resp:
        if (b2, b1) == (0x16, 0x01):
            for mt in re.finditer(rb'(?:[\x20-\x7e\xa1]\x00){3,}', body):
                try: vistos.append(mt.group().decode('utf-16-le'))
                except Exception: pass
    print('B (CuentaA01) ve en su lista de salas:', vistos or '(nada)')
    ok = any('Ven y unete' in v for v in vistos)
    print('RESULTADO:', 'OK - B VE la sala creada por A' if ok else 'FALLO - B no ve la sala de A')

    for w in (wa, wb):
        w.close()
    server.close(); await server.wait_closed()

asyncio.run(main())
