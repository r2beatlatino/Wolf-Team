"""El numero de secuencia de los mensajes son 2 bytes (cabecera b3 bajo, b4 alto).

Con un solo byte el cliente descartaba en silencio todo lo recibido desde el mensaje 256: la cuenta seguia
abierta y enviando, pero no veia empezar la partida ni podia salir de la sala.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _base_temporal                                # noqa: F401,E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'broker'))
import type3_cipher as t3

fallos = 0
for seq in (0, 1, 254, 255, 256, 257, 511, 512, 1500, 65535, 65536):
    m = t3.decrypt_message(t3.encrypt_message(0, 0x17, 0x16, seq, bytes(16)))
    h = m['header']
    ok = m['checksum_ok'] and h[3] | h[4] << 8 == seq & 0xffff and m['body'] == bytes(16) and m['total'] == 24
    fallos += not ok
    print('OK ' if ok else 'MAL', seq, h.hex())
print('RESULTADO:', 'OK - secuencia de 2 bytes' if not fallos else f'FALLOS {fallos}')
sys.exit(bool(fallos))
