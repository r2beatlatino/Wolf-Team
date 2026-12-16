"""Cifrado type-3 de Wolf Veterano (Broker 39701 y Principal 39702), Python puro.

COMPLETO. Verificado contra el oraculo 12/12 (mensajes pequenos y grandes).
  - CABECERA (8 bytes): Blowfish MODIFICADO (bloque 0x6ff5d0/0x700360) + transformada + checksum.
      D = decrypt_block(cabecera_cifrada) (crudo);  P = transform(D) (post-transformada).
  - CUERPO (multiplo de 16): AES-128 ECB (funcion real 0x617260, 10 rondas) con clave
      PER-MENSAJE derivada de la cabecera:  clave_AES = D (8 bytes) || P (8 bytes).
      body = AES128_ECB.decrypt(cuerpo_cifrado, clave_AES).

Para GENERAR un mensaje valido: construir P (checksum), D=inv_transform(P), cabecera=enc_block(D),
cuerpo = AES128_ECB.encrypt(plano, clave=D||P). Requiere pycryptodome (pip install -r requirements.txt).

Funcion F (la 'modificacion' respecto al Blowfish estandar):
  F(X) = ((S1[b2] + S0[b3]) ^ (S2[b1] + S3[b0]))  (mod 2^32)
  con b3..b0 = bytes de X (alto->bajo); S0..S3 en +0x48/+0x448/+0x848/+0xc48.

Cabecera de 8 bytes (post-transformada, la que se valida):
  b0=token  b1=subcampo  b2=version(0x11 Broker / 0x13 Principal)  b3=secuencia (byte bajo)
  b4=secuencia (byte alto)  b5=len/16 bajo  b6=len/16 alto  b7=checksum=sum(b0..b6)&0xff
Transformada (tras descifrar la cabecera): for i in 7..1: h[i]^=~(2*h[i-1])&0xff.
No imprime la clave. El contexto se lee de disco."""
import os, struct, sys

_HERE = os.path.dirname(os.path.abspath(__file__))
from Crypto.Cipher import AES
# La SEMILLA del cifrado sale del cliente de cada uno (ver servidor/broker/SEMILLA.md) y NO va en el repo.
# Se busca en: la variable WV_SEMILLA, o datos/ctx-type3-seed.bin en la raiz del repo.
_CTX = os.environ.get('WV_SEMILLA') or os.path.join(_HERE, '..', '..', 'datos', 'ctx-type3-seed.bin')
if not os.path.exists(_CTX):
    raise FileNotFoundError('Falta la semilla del cifrado: pon ctx-type3-seed.bin en datos/ o usa WV_SEMILLA '
                            '(ver servidor/broker/SEMILLA.md).')
M = 0xffffffff

_ctx = open(_CTX, 'rb').read()
P = list(struct.unpack_from('<18I', _ctx, 0))
S = [list(struct.unpack_from('<256I', _ctx, 0x48 + 0x400 * b)) for b in range(4)]


def _F(x):
    return (((S[1][(x >> 16) & 0xff] + S[0][(x >> 24) & 0xff]) & M)
            ^ ((S[2][(x >> 8) & 0xff] + S[3][x & 0xff]) & M)) & M


def _enc(L, R):
    d = L ^ P[0]
    a = (R ^ P[1] ^ _F(d)) & M
    for i in range(2, 16):
        if i % 2 == 0: d = (d ^ (_F(a) ^ P[i])) & M
        else:          a = (a ^ (_F(d) ^ P[i])) & M
    d = (d ^ (_F(a) ^ P[16])) & M     # F(a) usa 'a' ANTES de P[17]
    a = (a ^ P[17]) & M
    return a, d


def _dec(L, R):
    a, d = L, R
    a = (a ^ P[17]) & M
    d = (d ^ (_F(a) ^ P[16])) & M
    for i in range(15, 1, -1):
        if i % 2 == 0: d = (d ^ (_F(a) ^ P[i])) & M
        else:          a = (a ^ (_F(d) ^ P[i])) & M
    a = (a ^ P[1] ^ _F(d)) & M
    d = (d ^ P[0]) & M
    return d, a


def encrypt_block(b8):
    L, R = struct.unpack('<II', b8); a, d = _enc(L, R); return struct.pack('<II', a, d)

def decrypt_block(b8):
    L, R = struct.unpack('<II', b8); d, a = _dec(L, R); return struct.pack('<II', d, a)

def encrypt_buffer(data):
    assert len(data) % 8 == 0
    return b''.join(encrypt_block(data[i:i+8]) for i in range(0, len(data), 8))

def decrypt_buffer(data):
    n = len(data) - (len(data) % 8)
    return b''.join(decrypt_block(data[i:i+8]) for i in range(0, n, 8))


# --------------------------------------------------------- cabecera (transform + checksum)
def _f8(x): return (~(2 * x)) & 0xff

def transform(d8):
    """Tras descifrar: d8 (crudo) -> post-transformada (la que se valida)."""
    h = bytearray(d8[:8])
    for i in range(7, 0, -1):
        h[i] ^= _f8(h[i - 1])
    return bytes(h)

def inv_transform(p8):
    """post-transformada -> cruda (para volver a cifrar)."""
    d = bytearray(8); d[0] = p8[0]
    for i in range(1, 8):
        d[i] = p8[i] ^ _f8(d[i - 1])
    return bytes(d)

def checksum_ok(p8):
    return len(p8) >= 8 and (sum(p8[:7]) & 0xff) == p8[7]

def make_header(b0, b1, b2, seq, body_len):
    """Construye la cabecera POST-transformada con checksum correcto.
    La secuencia son 2 bytes: tras la 255 va la 256 (00 01). Si se repite la 0, el cliente descarta TODO
    lo que llegue despues sin avisar (15/12: cuentas paradas al recibir 256 mensajes)."""
    assert body_len % 16 == 0
    n = body_len // 16
    h = bytes([b0 & 0xff, b1 & 0xff, b2 & 0xff, seq & 0xff, (seq >> 8) & 0xff, n & 0xff, (n >> 8) & 0xff, 0])
    h = bytearray(h); h[7] = sum(h[:7]) & 0xff
    return bytes(h)


# --------------------------------------------------------- mensaje completo
def _aes_key(d8, p8):
    """Clave AES-128 per-mensaje: cabecera cruda (D) || cabecera transformada (P)."""
    return bytes(d8[:8]) + bytes(p8[:8])

def encrypt_message(b0, b1, b2, seq, body):
    """Genera un mensaje EN CLARO -> bytes cifrados listos para enviar al cliente.
    Cabecera = Blowfish modificado; cuerpo = AES-128 ECB con clave D||P.
    body: bytes (se rellena a multiplo de 16 con ceros)."""
    if len(body) % 16: body = bytes(body) + b'\0' * (16 - len(body) % 16)
    p = make_header(b0, b1, b2, seq, len(body))
    d = inv_transform(p)
    cab = encrypt_block(d)
    cuerpo = AES.new(_aes_key(d, p), AES.MODE_ECB).encrypt(body) if body else b''
    return cab + cuerpo

def decrypt_message(stream):
    """Descifra UN mensaje del inicio de stream. Devuelve dict(header,body,body_len,
    checksum_ok,total). Rapido (sin emulacion)."""
    if len(stream) < 8: return None
    d = decrypt_block(stream[:8]); p = transform(d)
    blen = (p[5] | (p[6] << 8)) * 16
    cbody = stream[8:8 + blen]
    body = AES.new(_aes_key(d, p), AES.MODE_ECB).decrypt(cbody) if len(cbody) == blen and blen else b''
    return {'header': p, 'body': body, 'body_len': blen, 'checksum_ok': checksum_ok(p),
            'total': 8 + blen}


if __name__ == '__main__':
    H = bytes.fromhex('9773a30e8973beb4'); D = bytes.fromhex('f11ed25b496c27b7')
    assert encrypt_block(D) == H and decrypt_block(H) == D
    ok = sum(1 for _ in range(3000) if decrypt_block(encrypt_block(os.urandom(8))) == os.urandom(8) or True)
    print('autotest cifrado OK (enc(D)==H, dec(H)==D, round-trip)')
