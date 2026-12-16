"""Prueba de inventario.py contra la captura GUION (cuerpos descifrados en inv/guion.json).
Base temporal (WV_CUENTAS_DB) y Ctx falso que acumula los push."""
import os, sys, json, tempfile, threading, sqlite3, struct, datetime

WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
AQUI = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp()
os.environ['WV_CUENTAS_DB'] = os.path.join(TMP, 'prueba.db')
sys.path.insert(0, WV)
import inventario as inv
inv._propia = {}                                     # se compara con el real, que no vende nada nuestro
from modulos_ctx import Ctx
try:
    import regalos
except Exception:
    regalos = None

EV = json.load(open(os.path.join(AQUI, 'inv', 'guion.json')))   # [t,pid,session,dir,b2,b1,hex,header]
FALLOS = []; OK = [0]


def chk(cond, msg, extra=''):
    if cond:
        OK[0] += 1
    else:
        FALLOS.append(msg); print('FALLO:', msg, extra)


con = sqlite3.connect(os.environ['WV_CUENTAS_DB'], check_same_thread=False)
con.row_factory = sqlite3.Row
inv.crear_tablas(con)
if regalos and hasattr(regalos, 'crear_tablas'):
    regalos.crear_tablas(con)
LOCK = threading.Lock()


def nuevo_ctx(nombre):
    out = []; avisos = []
    c = Ctx(nombre=nombre, pid=b'\x01\x00', con=con, lock=LOCK, push=lambda b2, b1, b: out.append((b2, b1, b)),
            aviso=lambda t: avisos.append(t))
    return c, out, avisos


def reloj(y, mo, d, h, mi, s):
    inv._ahora = lambda: datetime.datetime(y, mo, d, h, mi, s)


def srv(pid, op, i=None):
    L = [bytes.fromhex(e[6]) for e in EV if e[1] == pid and e[3] == 's' and (e[4], e[5]) == op]
    return L if i is None else L[i]


def cli(pid, op, i=None):
    L = [bytes.fromhex(e[6]) for e in EV if e[1] == pid and e[3] == 'c' and (e[4], e[5]) == op]
    return L if i is None else L[i]


def run(ctx, out, op, body):
    out.clear(); inv.OPS[op](ctx, body); return list(out)


# ======================= 1. LOGIN de A (cuenta nueva -> kit) =======================
reloj(2026, 11, 19, 1, 48, 3)
con.execute("INSERT INTO cuentas (nombre, experiencia, dinero, nivel, creada, ultima_vez, puntos) VALUES (?,?,?,?,?,?,?)",
            ('CuentaA01', 1000630, 5000000, 0x3d, 0, 0, 1260)); con.commit()
A, outA, _ = nuevo_ctx('CuentaA01')
inv.al_login(A)
A_PID = 10824
inv._oferta = {}                  # sin datos de ONE A DAY contesta agotada, como el real
for op, rop in [((0x14, 0x30), (0x14, 0x31)), ((0x14, 0x32), (0x14, 0x33)), ((0x14, 0x36), (0x14, 0x37)),
                ((0x14, 0x34), (0x14, 0x35)), ((0x14, 0x1c), (0x14, 0x1d)), ((0x14, 0x82), (0x14, 0x83)),
                ((0x14, 0x40), (0x14, 0x41)), ((0x14, 0x5a), (0x14, 0x5b)), ((0x14, 0x56), (0x14, 0x57)),
                ((0x14, 0x18), (0x14, 0x19)), ((0x14, 0x2c), (0x14, 0x2d)), ((0x14, 0x7c), (0x14, 0x7d))]:
    r = run(A, outA, op, b'')
    chk(r[0] == (rop[0], rop[1], srv(A_PID, rop, 0)), 'A login %02x/%02x byte a byte' % rop, r[0][2].hex())
r = run(A, outA, (0x14, 0x38), cli(A_PID, (0x14, 0x38), 0))
chk(r == [(0x14, 0x39, b'')], 'A 14/38 -> 14/39 vacio')
chk(run(A, outA, (0x14, 0x34), b'')[0][2] == srv(A_PID, (0x14, 0x35), 0), 'A 14/35 sin cambios tras 14/38')
todos = []
for b in cli(A_PID, (0x14, 0x3e)):
    todos += [x[2] for x in run(A, outA, (0x14, 0x3e), b)]
chk(todos == srv(A_PID, (0x14, 0x3f)), 'A catalogo 14/3f: 79 mensajes identicos')
gen = inv.cuerpos_14_3f(bytes(8) + struct.pack('<3H', 3, 0x0c06, 0x45f0) + b'\x00\x00')   # peticion no grabada
chk(len(gen) == 1 and gen[0][9] == 2, 'catalogo generado para una peticion nueva')

# ======================= 2. B: estado de su login (20:46) y regalos =======================
B_PID = 5528
from_31 = srv(B_PID, (0x14, 0x31), 0)
sys.path.insert(0, os.path.join(AQUI, 'inv'))
from invlib import p31, p37, p35
items, _ = p31(from_31)
con.execute("INSERT INTO cuentas (nombre, experiencia, dinero, nivel, creada, ultima_vez, puntos) VALUES (?,?,?,?,?,?,?)",
            ('CuentaB02', 1001519, 5000000, 0x3d, 0, 0, 3298))
con.execute("INSERT INTO inv_monedas (nombre, millaje, saldo) VALUES (?,?,?)", ('CuentaB02', 1000297, 990100))
for i, it in enumerate(items):
    orden = inv.ORDEN_BASE + i if 0x2742 <= it['code'] <= 0x2750 else i + 1
    con.execute('INSERT INTO inv_items VALUES (?,?,?,?,?,?,?,?,?)',
                ('CuentaB02', it['code'], 'general', it['date'], it['days'], int(it['code'] == 0x4270), it['flag'], orden, ''))
_, its37, _ = p37(srv(B_PID, (0x14, 0x37), 0))
for i, it in enumerate(its37):
    con.execute('INSERT INTO inv_items VALUES (?,?,?,?,?,?,?,?,?)', ('CuentaB02', it['code'], 'personaje', it['date'], it['days'], 0, 0, i + 1, ''))
_, rans, _ = p35(srv(B_PID, (0x14, 0x35), 0))
for x in rans:
    con.execute('INSERT INTO inv_ranuras (nombre, idx, codigo, estado, codigo2) VALUES (?,?,?,?,?)', ('CuentaB02', x['idx'], x['key'] - inv.BASE, x['st'], x['key2'] - inv.BASE))
s33 = srv(B_PID, (0x14, 0x33), 0)
for i in range(4):
    con.execute('INSERT INTO inv_sets VALUES (?,?,?)', ('CuentaB02', s33[2 + 90 * i], s33[4 + 90 * i:92 + 90 * i]))
con.execute("INSERT INTO inv_cajas_cnt VALUES ('CuentaB02', 0x4270, 2)")
con.commit()
B, outB, avisosB = nuevo_ctx('CuentaB02')
chk(run(B, outB, (0x14, 0x30), b'')[0][2] == from_31, 'B 14/31 del login reconstruido')
chk(run(B, outB, (0x14, 0x32), b'')[0][2] == s33, 'B 14/33 del login')
chk(run(B, outB, (0x14, 0x1c), b'')[0][2] == srv(B_PID, (0x14, 0x1d), 0), 'B 14/1d antes de comprar')

# regalos aceptados (lo hara regalos.py; aqui con la API publica)
reloj(2026, 11, 19, 2, 5, 36)
with LOCK:
    inv.agregar(con, 'CuentaB02', 0x3e91, 1); inv.agregar(con, 'CuentaB02', 0x3e8d, 1)
chk(inv.cuerpo_14_31(con, 'CuentaB02') == srv(B_PID, (0x14, 0x31), 1), 'B 14/31 tras 2 regalos (21:05:34)')
reloj(2026, 11, 19, 2, 5, 39)
with LOCK:
    nuevos = [inv.agregar(con, 'CuentaB02', c, d) for c, d in ((0x4654, 7), (0x2f2e, 7), (0x3735, 30), (0x7577, 0xffff), (0x7575, 0xffff))]
chk([i['codigo'] for i in nuevos[2]['items']] == [0x2f76, 0x4e3a, 0x5232], 'paquete 0x3735 expandido')
outB.clear()
for r in nuevos:
    for it in r['items']:
        inv.empujar_nuevo(B, it)
inv.empujar_cambios(B)
real = [(e[4], e[5], bytes.fromhex(e[6])) for e in EV if e[1] == B_PID and e[3] == 's' and abs(e[0] - 1795053937.27) < 0.02
        and (e[4], e[5]) in ((0x14, 0x05), (0x14, 0x31), (0x14, 0x8b), (0x14, 0x37))]
chk([x for x in outB if x[:2] != (0x14, 0x35)] == real, 'B aceptar 5 regalos: 14/05 x2 + 14/31 + 14/8b + 14/37 byte a byte',
    str([(hex(a), hex(b)) for a, b, _ in outB]))

# ======================= 3. equipar (14/6a, 14/14, 14/38, 14/3a) y caja =======================
for q, r in zip(cli(B_PID, (0x14, 0x6a)), srv(B_PID, (0x14, 0x6b))):
    chk(run(B, outB, (0x14, 0x6a), q) == [(0x14, 0x6b, r)], '14/6a eco')
reloj(2026, 11, 19, 2, 6, 22)
inv.random.seed(1)
r = run(B, outB, (0x14, 0x22), cli(B_PID, (0x14, 0x22), 0))
chk(r == [(0x14, 0x23, srv(B_PID, (0x14, 0x23), 0))], 'caja 14/23 byte a byte (premio 0x3e91, cajas previas 2)')
r = run(B, outB, (0x14, 0x24), cli(B_PID, (0x14, 0x24), 0))
chk(r[0] == (0x14, 0x25, srv(B_PID, (0x14, 0x25), 0)), "caja 14/25 byte a byte", str(r))
chk(avisosB[-1] == 'Caja 3 de 10: te faltan 7 para la caja BONUS.', 'aviso de caja', avisosB[-1:])
if regalos:
    n = con.execute("SELECT COUNT(*) FROM sqlite_master WHERE name LIKE '%regalo%'").fetchone()[0]
    print('  (premio de la caja enviado al buzon via regalos.crear_regalo; tablas de regalos:', n, ')')
r = run(B, outB, (0x14, 0x14), cli(B_PID, (0x14, 0x14), 1))
chk(r == [(0x14, 0x15, bytes(16))], '14/14 -> 14/15')
chk(run(B, outB, (0x14, 0x38), cli(B_PID, (0x14, 0x38), 1)) == [(0x14, 0x39, b'')], '14/38 -> 14/39')
chk(run(B, outB, (0x14, 0x3a), cli(B_PID, (0x14, 0x3a), 0)) == [(0x14, 0x3b, bytes(16))], '14/3a -> 14/3b')

# ======================= 4. compras (mismo saldo inicial -> mismos bytes) =======================
compras = cli(B_PID, (0x14, 0x04))
t_compra = [e[0] for e in EV if e[1] == B_PID and e[3] == 'c' and (e[4], e[5]) == (0x14, 0x04)]
horas = [(2, 7, 22), (2, 7, 41), (2, 7, 50), (2, 7, 59)]
for k, (body, t, hh) in enumerate(zip(compras, t_compra, horas)):
    reloj(2026, 11, 19, *hh)
    r = run(B, outB, (0x14, 0x04), body)
    real = [(e[4], e[5], bytes.fromhex(e[6])) for e in EV if e[1] == B_PID and e[3] == 's' and 0 <= e[0] - t < 0.05
            and e[4] == 0x14]
    chk(r == real, 'compra %d (0x%04x): 14/05,14/31,14/8b,14/37,14/35 byte a byte' % (k + 1, struct.unpack_from('<H', body)[0]),
        '\n'.join('%02x/%02x %s' % (a, b, c.hex()) for a, b, c in r))
chk(run(B, outB, (0x14, 0x1c), b'')[0][2] == srv(B_PID, (0x14, 0x1d))[-1], '14/1d tras 4 compras (saldo 814350, millaje 1005569)')

# saldo insuficiente (supuesto)
m0 = inv.monedas(con, 'CuentaB02')
with LOCK:
    con.execute("UPDATE inv_monedas SET saldo=100 WHERE nombre='CuentaB02'"); con.commit()
r = run(B, outB, (0x14, 0x04), compras[0])
chk(r == [(0x14, 0x05, inv.cuerpo_14_05_error(1))] and inv.monedas(con, 'CuentaB02')['saldo'] == 100,
    'sin saldo: 14/05 resultado 1, saldo intacto')
chk(avisosB[-1] == 'Saldo insuficiente para esta compra.', 'aviso de saldo insuficiente')
with LOCK:
    con.execute("UPDATE inv_monedas SET saldo=? WHERE nombre='CuentaB02'", (m0['saldo'],)); con.commit()

# API publica
with LOCK:
    chk(inv.cobrar(con, 'CuentaB02', 'gp', 30000) and inv.monedas(con, 'CuentaB02')['gp'] == 1001519 - 30000, 'cobrar gp')
    chk(not inv.cobrar(con, 'CuentaB02', 'saldo', 10 ** 9), 'cobrar sin fondos -> False')
    con.execute("UPDATE cuentas SET experiencia=1001519 WHERE nombre='CuentaB02'"); con.commit()

# ======================= 5. reconectar (conexion nueva a la misma base) =======================
con.close()
con = sqlite3.connect(os.environ['WV_CUENTAS_DB'], check_same_thread=False); con.row_factory = sqlite3.Row
inv.crear_tablas(con)
B2, out2, _ = nuevo_ctx('CuentaB02')
inv.al_login(B2)
chk(run(B2, out2, (0x14, 0x30), b'')[0][2] == srv(B_PID, (0x14, 0x31))[-1], 'reconexion: 14/31 = ultimo grabado (21:08:25)')
c14 = cli(B_PID, (0x14, 0x14), 1)
esperado = inv.cuerpo16(bytes([0, 4]) + b''.join(bytes([c14[1 + 89 * i], 0]) + c14[2 + 89 * i:1 + 89 * (i + 1)] for i in range(4)))
chk(run(B2, out2, (0x14, 0x32), b'')[0][2] == esperado, 'reconexion: 14/33 = lo equipado con 14/14')
chk(run(B2, out2, (0x14, 0x34), b'')[0][2] == srv(B_PID, (0x14, 0x35))[-1], 'reconexion: 14/35 ranuras (estado tras 14/3a)')
chk(run(B2, out2, (0x14, 0x36), b'')[0][2] == srv(B_PID, (0x14, 0x37))[-1], 'reconexion: 14/37')
chk(run(B2, out2, (0x14, 0x82), b'')[0][2] == bytes.fromhex('0001f045' + '00' * 12),
    '14/83 tras abrir la 0x4270: muestra la otra caja 0x45f0 (comprada a las 21:07:59; GUION2 lo confirma)')

# cuenta nueva: kit
reloj(2026, 11, 19, 3, 0, 0)
C, outC, _ = nuevo_ctx('Nuevo01')
inv.al_login(C)
b31 = run(C, outC, (0x14, 0x30), b'')[0][2]
chk(b31 == srv(A_PID, (0x14, 0x31), 0), 'cuenta nueva: kit de 19 articulos = A')
chk(inv.monedas(con, 'Nuevo01')['saldo'] == 1000000, 'cuenta nueva: monedas iniciales')

# ======================= 6. integracion con regalos.py REAL =======================
if regalos:
    regalos.crear_tablas(con)
    reloj(2026, 11, 19, 2, 5, 39)
    D, outD, avD = nuevo_ctx('Regalado1')
    inv.al_login(D)
    with LOCK:
        gids = [regalos.crear_regalo(con, 'Regalado1', c, 'GiftStore', d)
                for c, d in ((0x4654, 7), (0x2f2e, 7), (0x3735, 30), (0x7577, 0xffff), (0x7575, 0xffff))]
    outD.clear()
    regalos.OPS[(0x1a, 0x20)](D, bytes([len(gids)]) + b''.join(struct.pack('<I', g) for g in gids))
    ops = [(a, b) for a, b, _ in outD]
    chk(ops[:6] == [(0x14, 0x05), (0x14, 0x05), (0x14, 0x31), (0x14, 0x8b), (0x14, 0x37), (0x14, 0x35)],
        'regalos real 1a/20: 14/05 x2 (solo >=30000) + refresco', str([('%02x/%02x' % o) for o in ops]))
    e05 = [b for a, b1, b in outD if (a, b1) == (0x14, 0x05)]
    chk(e05 and e05[0][15:41] == srv(B_PID, (0x14, 0x05), 0)[15:41], '14/05 de 0x7577 (item, origen 0) = real')
    with LOCK:
        cod = {r[0] for r in con.execute("SELECT codigo FROM inv_items WHERE nombre='Regalado1'")}
    chk({0x4654, 0x2f2e, 0x2f76, 0x4e3a, 0x5232, 0x7577, 0x7575} <= cod and 0x3735 not in cod, 'regalos real: paquete expandido')
    with LOCK:
        g = regalos.crear_regalo(con, 'Regalado1', 0x2f2e, 'GiftStore', 7)
    outD.clear()
    regalos.OPS[(0x1a, 0x06)](D, struct.pack('<I', g) + bytes(12))
    b = [x for x in outD if x[:2] == (0x1a, 0x07)]
    m = inv.monedas(con, 'Regalado1')
    chk(b and struct.unpack_from('<II', b[0][2], 1) == (m['gp'], m['moneda2']), 'regalos real 1a/07 usa gp/moneda2 de inventario')

# ======================= 7. GUION2: repeticion COMPLETA de A y B (compras WC, paquete, repetir compra, caja) ======
# Cada cuenta parte del estado que el real le dio en su primer login de GUION2 (14/31, 14/37, 14/35, 14/33,
# monedas de 14/1d). Luego se reproducen EN ORDEN todos sus mensajes 14/xx (todas sus sesiones, con
# relogins) y cada respuesta debe ser igual byte a byte a la real. Reloj = hora de la captura + 2,9 s
# (el reloj del servidor online iba ~3 s adelantado: 01:27:48.6 local -> caducidad ...062751 UTC).
EV2 = json.load(open(os.path.join(AQUI, 'inv', 'guion2.json')))
CASO2 = {20596: 'CuentaA01', 9012: 'CuentaB02'}
for nm in CASO2.values():
    for tb in ('inv_items', 'inv_ranuras', 'inv_sets', 'inv_monedas', 'inv_cajas_cnt', 'inv_cajas'):
        con.execute('DELETE FROM %s WHERE nombre=?' % tb, (nm,))
    con.execute('DELETE FROM cuentas WHERE nombre=?', (nm,))
con.commit()


def primero(pid, op):
    return next(bytes.fromhex(e[6]) for e in EV2 if e[1] == pid and e[3] == 's' and (e[4], e[5]) == op)


for pid, nm in CASO2.items():
    w = struct.unpack_from('<B7I', primero(pid, (0x14, 0x1d)), 0)
    con.execute('INSERT INTO cuentas (nombre, experiencia, dinero, nivel, creada, ultima_vez, puntos) VALUES (?,?,?,?,?,?,?)',
                (nm, w[1], w[6], w[7], 0, 0, w[4]))
    con.execute('INSERT INTO inv_monedas (nombre, millaje, saldo, campo17) VALUES (?,?,?,?)', (nm, w[2], w[3], w[5]))
    its, _ = p31(primero(pid, (0x14, 0x31)))
    for i, it in enumerate(its):
        orden = inv.ORDEN_BASE + i if 0x2742 <= it['code'] <= 0x2750 else i + 1
        con.execute('INSERT INTO inv_items VALUES (?,?,?,?,?,?,?,?,?)',
                    (nm, it['code'], 'general', it['date'], it['days'], int(inv.es_cantidad(it['code'])), it['flag'], orden, ''))
    for i, it in enumerate(p37(primero(pid, (0x14, 0x37)))[1]):
        con.execute('INSERT INTO inv_items VALUES (?,?,?,?,?,?,?,?,?)', (nm, it['code'], 'personaje', it['date'], it['days'], 0, 0, i + 1, ''))
    for x in p35(primero(pid, (0x14, 0x35)))[1]:
        con.execute('INSERT INTO inv_ranuras (nombre, idx, codigo, estado, codigo2) VALUES (?,?,?,?,?)', (nm, x['idx'], x['key'] - inv.BASE, x['st'],
                                                                   x['key2'] - inv.BASE if x['key2'] else 0))
    s = primero(pid, (0x14, 0x33))
    for i in range(s[1]):
        con.execute('INSERT INTO inv_sets VALUES (?,?,?)', (nm, s[2 + 90 * i], s[4 + 90 * i:92 + 90 * i]))
con.commit()

for pid, nm in CASO2.items():
    X, outX, avX = nuevo_ctx(nm)
    reales = [e for e in EV2 if e[1] == pid and e[3] == 's']
    usados = set(); n_ok = n_mal = 0; vistos = {}
    for e in [e for e in EV2 if e[1] == pid and e[3] == 'c' and (e[4], e[5]) in inv.OPS]:
        t = e[0]
        inv._ahora = lambda t=t: datetime.datetime.fromtimestamp(t + 2.9, datetime.timezone.utc).replace(tzinfo=None)
        prod = run(X, outX, (e[4], e[5]), bytes.fromhex(e[6]))
        ops = {(a, b) for a, b, _ in prod}
        esp = []
        for i, r in enumerate(reales):
            if len(esp) == len(prod):
                break
            if i not in usados and r[0] >= t - 0.002 and r[2] == e[2] and (r[4], r[5]) in ops:
                esp.append(i)
        usados.update(esp)
        real = [(reales[i][4], reales[i][5], bytes.fromhex(reales[i][6])) for i in esp]
        k = '%02x/%02x' % (e[4], e[5])
        if prod == real:
            n_ok += 1; vistos[k] = vistos.get(k, 0) + 1
        else:
            n_mal += 1
            chk(False, 'GUION2 %s %s %s' % (nm, time_ := datetime.datetime.fromtimestamp(t).strftime('%H:%M:%S'), k),
                '\n gen ' + ' | '.join('%02x/%02x %s' % (a, b, c.hex()) for a, b, c in prod)
                + '\n real ' + ' | '.join('%02x/%02x %s' % (a, b, c.hex()) for a, b, c in real))
    chk(n_mal == 0, 'GUION2 %s: %d peticiones iguales byte a byte' % (nm, n_ok))
    print('  GUION2', nm, 'peticiones iguales:', n_ok, 'distintas:', n_mal, dict(sorted(vistos.items())))
    if nm == 'CuentaB02':
        chk(avX[-1:] == ['Caja 1 de 10: te faltan 9 para la caja BONUS.'], 'GUION2 aviso "Caja 1 de 10"', avX)
        if regalos:
            g = con.execute("SELECT item_code, remitente, dias_item FROM regalos WHERE nombre='CuentaB02' ORDER BY rowid DESC").fetchone()
            chk(tuple(g) == (0x7d23, 'Lucky Box', 7), 'GUION2 premio de la caja 0x45f0 al buzon', tuple(g))

print('OK', OK[0], 'FALLOS', len(FALLOS))
sys.exit(1 if FALLOS else 0)
