"""Verificador del PATRON OBSERVADO de Broker (OFFLINE). NO descifra y NO demuestra los limites
internos de mensaje: lee los registros `data` del proxy (cada uno = un send() capturado) y comprueba
que coinciden con el patron OBSERVADO de tamanos (C24,S24,C8,S40,C24,S88,C8,S40), consistente en las
capturas. Depende del troceo del proxy; no reconstruye TCP ni deriva limites de campos del protocolo.
El protocolo SI usa longitud (el lector Wolfteam.bin+0x0FA920 lee cantidad variable); lo unico medido
es que no hay prefijo de longitud EN CLARO en los primeros bytes (estan cifrados). Ver PARSER.md.

Direcciones como módulo+RVA (módulo Wolfteam.bin; base del exe desempacado usado para RVA = 0x610000):
  - lector de cabecera        : Wolfteam.bin+0x0FA920   (abs 0x70a920 en esa base)
  - bucle de recepción        : Wolfteam.bin+0x0C5B60   (0x6d5b60)
  - encolar en ring           : Wolfteam.bin+0x0031E0   (0x6131e0)
  - desencolar                : Wolfteam.bin+0x0D4800   (0x6e4800)
  - descifrar cabecera (tipo2): Wolfteam.bin+0x0DE740   (0x6e2740)
  - cifrado tipo-2 (bloque)   : Wolfteam.bin+0x009AA0   (0x619aa0)
  - key-setup tipo-2          : Wolfteam.bin+0x009F40   (0x619f40)
  - clave desde IP+puerto     : Wolfteam.bin+0x0D25F0   (0x6e25f0)  [HIPÓTESIS, ver PROTOCOLO]
  - contexto tipo-2 (datos)   : Wolfteam.bin+0x264440 (P)  / +0x264488 (S-boxes)
La base REAL en runtime varía por ASLR: resolver con dump_module.module_base(pid,'Wolfteam.bin').

El contenido de cada mensaje está CIFRADO; este parser NO descifra (falta el contexto, ver abajo).
Expone el encuadre y la cabecera-candidata de 8 bytes para cuando se disponga del contexto.
"""
import json, struct
from pathlib import Path

# Patron OBSERVADO del intercambio (direccion, tamano del send capturado). NO demuestra limites internos.
BROKER_SEQUENCE = [('c', 24), ('s', 24), ('c', 8), ('s', 40), ('c', 24), ('s', 88), ('c', 8), ('s', 40)]

def load_broker_messages(capture_dir):
    """Devuelve la lista [(dir, bytes)] de los mensajes de 39701 de una captura, en orden."""
    out = []
    p = Path(capture_dir) / 'private-streams.jsonl'
    for line in p.read_text(encoding='utf-8', errors='ignore').splitlines():
        try: r = json.loads(line)
        except Exception: continue
        if r.get('kind') == 'data' and r.get('server_port') == 39701:
            out.append((r['direction'][0], bytes.fromhex(r['hex'])))
    return out

def check_observed_pattern(messages):
    """Comprueba que los sends capturados coinciden con el patron OBSERVADO (1+ repeticiones).
    NO demuestra limites internos de mensaje (ver PARSER.md)."""
    n = len(BROKER_SEQUENCE)
    if len(messages) % n != 0:
        return False, 'n de sends (%d) no es multiplo de %d' % (len(messages), n)
    for i, (d, b) in enumerate(messages):
        exp_d, exp_len = BROKER_SEQUENCE[i % n]
        if d != exp_d or len(b) != exp_len:
            return False, 'send %d: %s/%d != patron %s/%d' % (i, d, len(b), exp_d, exp_len)
    return True, 'patron OBSERVADO consistente: %d repeticion(es)' % (len(messages) // n)

# alias compatible
check_framing = check_observed_pattern

def candidate_header(msg_bytes):
    """Cabecera-candidata de 8 bytes (cifrada) de un mensaje. HIPÓTESIS: primeros 8 bytes.
    Para confirmar hace falta descifrar con el contexto tipo-2 y validar el checksum del cliente
    (b0 == XOR(b1..b7) ^ 0x4C). Ver broker_blowfish.header_checksum_ok."""
    return msg_bytes[:8] if len(msg_bytes) >= 8 else None

if __name__ == '__main__':
    import sys, glob
    caps = sys.argv[1:] or sorted(glob.glob(str(Path(__file__).resolve().parents[1] / 'proxy-game-*')))
    for cap in caps:
        msgs = load_broker_messages(cap)
        if not msgs:
            continue
        ok, info = check_framing(msgs)
        print(Path(cap).name, '->', 'OK' if ok else 'FALLA', info)
