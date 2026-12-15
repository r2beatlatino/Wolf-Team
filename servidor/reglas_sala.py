"""REGLAS PROPIAS DE SALA (nuestras, no existen en el servidor real).

El master las pone en el NOMBRE de la sala (la ventana de crear sala es del cliente y no se puede
agregar un boton sin modificar el juego):
    [SE]        sin personajes especiales (los de reglas_sala.json)
    [R10-30]    solo niveles 10 a 30            [R20+]  nivel 20 o mas
Se pueden juntar: "Pro [SE][R40+]".
Si alguien entra sin cumplirlas, el servidor lo saca enseguida (igual que la expulsion grabada en KICK)
y le manda un aviso con el motivo (13/0f, como los avisos reales).
"""
import json
import os
import re

AQUI = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(AQUI, 'reglas_sala.json')


def especiales():
    """Codigos de los personajes 'especiales' (reglas_sala.json -> personajes_especiales)."""
    try:
        with open(CONFIG, encoding='utf-8') as f:
            return {int(c) for c in json.load(f).get('personajes_especiales', [])}
    except (OSError, ValueError):
        return set()


def reglas(titulo):
    """'Sala [SE][R10-30]' -> {'sin_especiales': True, 'nivel': (10, 30)}."""
    t = (titulo or '').upper()
    r = {'sin_especiales': '[SE]' in t, 'nivel': None}
    m = re.search(r'\[R(\d{1,2})-(\d{1,2})\]', t)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        r['nivel'] = (min(a, b), max(a, b))
    else:
        m = re.search(r'\[R(\d{1,2})\+\]', t)
        if m:
            r['nivel'] = (int(m.group(1)), 99)
    return r


def personajes_equipados(con, nombre):
    """Codigos de los personajes puestos en rojo o azul (inv_ranuras.estado & 3)."""
    try:
        return {c for c, st in con.execute('SELECT codigo, estado FROM inv_ranuras WHERE nombre=?', (nombre,))
                if st & 3}
    except Exception:
        return set()


def motivo_rechazo(titulo, nivel, equipados, lista_especiales=None, rangos=None):
    """Texto del aviso si el jugador NO cumple las reglas de la sala, o None si puede quedarse."""
    r = reglas(titulo)
    if r['nivel'] is not None:
        a, b = r['nivel']
        if not a <= nivel <= b:
            nombre = lambda n: (rangos[n] if rangos and 0 <= n < len(rangos) else f'nivel {n}')
            hasta = 'en adelante' if b >= 99 else f'a {nombre(min(b, len(rangos) - 1 if rangos else b))}'
            return (f'** Esta sala es solo para {nombre(a)} {hasta}. '
                    f'Tu rango es {nombre(nivel)}.')
    if r['sin_especiales']:
        prohibidos = equipados & (especiales() if lista_especiales is None else lista_especiales)
        if prohibidos:
            return ('** Esta sala no permite personajes especiales. '
                    'Quita el personaje especial de rojo o azul y vuelve a entrar.')
    return None
