"""Interfaz comun para los modulos con estado (inventario/tienda, regalos, pride) que se
enchufan al servidor principal (local_lobby.principal_server, puerto 39702).

Cada modulo expone:
    OPS = {(b2, b1): handler, ...}          # peticiones del cliente que maneja
    def handler(ctx, body) -> None          # arma y empuja las respuestas con ctx.push(...)
    (opcional) def al_login(ctx) -> None    # se llama una vez cuando la cuenta ya tiene nombre
    (opcional) def crear_tablas(con) -> None  # CREATE TABLE IF NOT EXISTS ... sobre la base comun

El servidor llama al handler EN LUGAR de responder con la grabacion. Si el handler no puede
manejar un caso, debe igual responder algo valido (nunca dejar al cliente sin respuesta).

La base es UNA sola (cuentas_db.DB_PATH, SQLite). ctx.con es una conexion sqlite3 compartida
(row_factory = sqlite3.Row); hacer commit() despues de escribir. ctx.lock es un threading.Lock
que hay que usar alrededor de cada lectura/escritura.
"""
from dataclasses import dataclass, field
from typing import Callable, List, Optional


@dataclass
class Ctx:
    nombre: str                                   # cuenta conectada (login), p. ej. 'CuentaA01'
    pid: bytes                                    # ID de 2 bytes de esta conexion (make_pid)
    con: object                                   # sqlite3.Connection compartida
    lock: object                                  # threading.Lock
    push: Callable[[int, int, bytes], None]       # push(b2, b1, body) a ESTA conexion (cifra y envia)
    push_a: Callable[[str, int, int, bytes], bool] = None   # push_a(nombre, b2, b1, body) a otra cuenta conectada; False si no esta
    conectados: Callable[[], List[str]] = None    # nombres de las cuentas conectadas ahora
    aviso: Callable[[str], None] = None           # aviso de sistema por chat (13/0f con nombre "**") a esta conexion
    emit: Callable[[dict], None] = None           # registro de eventos (opcional)
    extra: dict = field(default_factory=dict)     # estado por conexion para el modulo (vive mientras dure la conexion)


def cuerpo16(b: bytes) -> bytes:
    """Rellena con ceros hasta multiplo de 16 (todos los cuerpos del juego van asi)."""
    return b + bytes(-len(b) % 16)
