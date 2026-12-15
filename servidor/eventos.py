"""VENTANA DE EVENTOS DEL DIA (dominio 13/64 y 13/6c) para el servidor principal local.

Grabado online (DESTRUCCION 20/11 23:05, cuenta B). Formato (VERIFICADO con 2 eventos):
  13/64 (vacio) -> 13/65 LISTA:
      00 00 00 00 0c [cantidad]
      por evento: [id 4B][35 01] 01 03 [L bytes][titulo UTF-16] 0c [inicio AAAAMMDDhhmm] 0c [fin ...]
                  00 00 00 00 04
  13/6c [id 4B][35 01] -> 13/6d DETALLE:
      00 00 00 [id 4B][35 01] 01 [progreso u32] [cantidad de metas]
      por meta: [meta u32] 00 [01 si hay premio] + (solo si hay premio) [codigo u16][dias u8] 00 00
El progreso de la grabacion era 0 (recien entrada). Aqui sale de la base local: kills de hoy o
minutos jugados hoy (tablas partidas / partida_jugadores).
NO grabado (pendiente): como entrega el servidor real el premio al llegar a una meta.
Los eventos son NUESTROS y se cambian en eventos.json.
"""
import json
import os
import struct
import time

from modulos_ctx import cuerpo16

AQUI = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(AQUI, 'eventos.json')
SUFIJO_ID = b'\x35\x01'          # los 2 bytes que siguen al id en la grabacion (constantes)


def cargar():
    try:
        with open(CONFIG, encoding='utf-8') as f:
            return [e for e in json.load(f).get('eventos', []) if e.get('activo', True)]
    except (OSError, ValueError):
        return []


def _id(e):
    return struct.pack('<I', int(str(e['id']), 0) & 0xffffffff) + SUFIJO_ID


def _hoy(hhmm):
    return time.strftime('%Y%m%d') + hhmm


def cuerpo_lista(eventos):
    b = bytearray(b'\x00\x00\x00\x00\x0c' + bytes([len(eventos) & 0xff]))
    for e in eventos:
        t = e['titulo'].encode('utf-16-le')[:254]
        b += _id(e) + b'\x01\x03' + bytes([len(t)]) + t
        for f in (e.get('inicio') or _hoy('0000'), e.get('fin') or _hoy('2359')):
            f = f.encode('ascii')[:12]
            b += bytes([len(f)]) + f
        b += b'\x00\x00\x00\x00\x04'
    return cuerpo16(bytes(b))


def cuerpo_detalle(e, progreso):
    b = bytearray(b'\x00\x00\x00' + _id(e) + b'\x01' + struct.pack('<I', max(0, int(progreso))))
    metas = e.get('metas', [])[:20]
    b.append(len(metas))
    for m in metas:
        cod = int(m.get('codigo', 0))
        b += struct.pack('<I', int(m['meta'])) + b'\x00' + bytes([1 if cod else 0])
        if cod:                                    # sin premio no van los 5 bytes (real: 80 bytes, no 96)
            b += struct.pack('<H', cod & 0xffff) + bytes([int(m.get('dias', 0)) & 0xff]) + b'\x00\x00'
    return cuerpo16(bytes(b))


def progreso(con, nombre, tipo):
    """Kills de hoy o minutos jugados hoy por `nombre` (desde la medianoche local)."""
    desde = time.mktime(time.strptime(time.strftime('%Y%m%d'), '%Y%m%d'))
    try:
        if tipo == 'kills':
            r = con.execute('SELECT COALESCE(SUM(j.kills),0) FROM partida_jugadores j JOIN partidas p '
                            'ON p.id=j.partida_id WHERE j.nombre=? AND p.inicio>=?', (nombre, desde)).fetchone()
            return int(r[0])
        if tipo == 'minutos':
            r = con.execute('SELECT COALESCE(SUM(p.duracion),0) FROM partida_jugadores j JOIN partidas p '
                            'ON p.id=j.partida_id WHERE j.nombre=? AND p.inicio>=?', (nombre, desde)).fetchone()
            return int(r[0]) // 60
    except Exception:
        return 0
    return 0


def h_lista(ctx, body):                            # 13/64 -> 13/65
    ctx.push(0x13, 0x65, cuerpo_lista(cargar()))


def h_detalle(ctx, body):                          # 13/6c -> 13/6d
    pedido = bytes(body[:6])
    e = next((x for x in cargar() if _id(x) == pedido), None)
    if e is None:                                  # evento que ya no existe: detalle vacio
        ctx.push(0x13, 0x6d, cuerpo16(b'\x00\x00\x00' + pedido + b'\x01' + bytes(5)))
        return
    with ctx.lock:
        n = progreso(ctx.con, ctx.nombre, e.get('tipo'))
    ctx.push(0x13, 0x6d, cuerpo_detalle(e, n))


OPS = {(0x13, 0x64): h_lista, (0x13, 0x6c): h_detalle}
