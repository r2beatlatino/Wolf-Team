"""Blowfish little-endian del cliente (igual que su funcion de bloque 0x6ff5d0/0x700360,
confirmado 20/20 por emulacion) + oraculo de checksum de cabecera de Broker.
Solo logica; sin efectos al importar. No imprime claves ni cuerpos descifrados."""
import struct

M = 0xffffffff

class Blowfish:
    """Opera sobre un contexto ya expandido (P[18] + 4 S-boxes[256]) leido de memoria.
    Palabras en little-endian (nativo), como el cliente."""
    def __init__(self, P, S):
        self.P = list(P); self.S = [list(s) for s in S]
    @classmethod
    def from_context_bytes(cls, cb):
        """cb: 0x1048 bytes. P en +0, S0..S3 en +0x48,+0x448,+0x848,+0xc48."""
        P = list(struct.unpack_from('<18I', cb, 0))
        S = [list(struct.unpack_from('<256I', cb, 0x48 + 0x400 * b)) for b in range(4)]
        return cls(P, S)
    def _F(self, x):
        S = self.S
        return (((S[0][(x >> 24) & 255] + S[1][(x >> 16) & 255]) & M) ^ S[2][(x >> 8) & 255]) + S[3][x & 255] & M
    def decrypt_block(self, L, R):
        P = self.P
        for i in range(17, 1, -1):
            L ^= P[i]; R ^= self._F(L); L, R = R, L
        L, R = R, L; R ^= P[1]; L ^= P[0]
        return L & M, R & M
    def encrypt_block(self, L, R):
        P = self.P
        for i in range(16):
            L ^= P[i]; R ^= self._F(L); L, R = R, L
        L, R = R, L; R ^= P[16]; L ^= P[17]
        return L & M, R & M
    def decrypt(self, data):
        o = bytearray()
        for i in range(0, len(data) - 7, 8):
            L, R = struct.unpack_from('<II', data, i)
            l, r = self.decrypt_block(L, R)
            o += struct.pack('<II', l, r)
        return bytes(o)
    def encrypt(self, data):
        o = bytearray()
        for i in range(0, len(data) - 7, 8):
            L, R = struct.unpack_from('<II', data, i)
            l, r = self.encrypt_block(L, R)
            o += struct.pack('<II', l, r)
        return bytes(o)

# NOTA: la clase Blowfish de arriba NO reproduce el cifrado type-3 real de Broker
# (es un Blowfish modificado; ninguna variante estandar coincide con la verdad de campo).
# Para descifrar de verdad usar oracle_emu.py (emulacion del codigo real). Lo de abajo
# (transformada + checksum) SI esta confirmado contra el binario (0x6e41f0-0x6e424e).

def header_transform(dec8):
    """Transformada que aplica el cliente tras el descifrado Blowfish de la cabecera
    (codigo real 0x6e4201-0x6e4220): for i in 7..1: h[i] ^= ~(2*h[i-1]) & 0xff.
    Devuelve la cabecera 'post-transformada' (sobre la que se valida el checksum)."""
    h = bytearray(dec8[:8])
    for i in range(7, 0, -1):
        h[i] ^= (~(2 * h[i - 1])) & 0xff
    return bytes(h)

def header_checksum_ok(post8):
    """Checksum del cliente (0x6e4222-0x6e424e), sobre la cabecera POST-transformada:
    sum(h[0..6]) & 0xff == h[7]."""
    if len(post8) < 8:
        return False
    return (sum(post8[:7]) & 0xff) == post8[7]

def make_header(opcode, seq, body_len, token=0x00):
    """Construye una cabecera POST-transformada valida (b2=0x11, checksum correcto).
    body_len en bytes (multiplo de 16)."""
    assert body_len % 16 == 0
    n = body_len // 16
    h = bytearray(8)
    h[0] = token & 0xff
    h[1] = opcode & 0xff
    h[2] = 0x11
    h[3] = seq & 0xff
    h[4] = 0x00
    h[5] = n & 0xff
    h[6] = (n >> 8) & 0xff
    h[7] = sum(h[:7]) & 0xff
    return bytes(h)

def read_module_base_offset(va_default_610000):
    """Dado un VA asumiendo base 0x610000, devuelve el offset relativo al modulo (para ASLR)."""
    return va_default_610000 - 0x610000
