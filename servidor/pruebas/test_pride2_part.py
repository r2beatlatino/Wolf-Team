

def test_pride2():
    """Flujo de GUION2 (20261119-011826): nombre repetido, limite de 7 dias, SUB-MASTER, ceder MASTER,
    expulsar, rechazar y disolver, comparando con los bytes reales."""
    REF = {}
    for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'g2_ref.txt'), encoding='utf-8'):
        t, w, op, h = l.split(); REF[(t, w, op)] = h
    def ref(t, w, op): return REF[(t, w, op)]
    cu = cuentas_db.Cuentas(os.path.join(TMP, 'cuentas2.db'))
    con = cu.db; lock = threading.RLock()
    for n in ('CuentaA01', 'CuentaB02', 'Jugador12'): cu.cuenta(n)
    con.execute('UPDATE cuentas SET experiencia=1001519 WHERE nombre=?', ('CuentaB02',)); con.commit()
    pride.crear_tablas(con)
    try:
        import inventario; inventario.crear_tablas(con)
    except ImportError:
        pass
    con.execute("INSERT INTO prides (id, nombre, lider, creado) VALUES (85, 'ALPHA', 'Jugador12', 0)")
    con.execute("INSERT INTO pride_miembros VALUES (85, 'Jugador12', 8, 0)")
    con.execute("DELETE FROM sqlite_sequence WHERE name='prides'")
    con.execute("INSERT INTO sqlite_sequence(name, seq) VALUES ('prides', 141)")    # siguiente = 0x8e
    t_full = time.mktime((2026, 11, 18, 20, 56, 23, 0, 0, -1))                      # A creo FULL (hora local Peru)
    con.execute('INSERT INTO pride_creaciones VALUES (?,?)', ('CuentaA01', t_full)); con.commit()
    salida, avisos = {}, {}
    def mk(nombre):
        salida[nombre] = []; avisos[nombre] = []
        return Ctx(nombre=nombre, pid=b'\0\0', con=con, lock=lock,
                   push=lambda b2, b1, body, n=nombre: salida[n].append((b2, b1, body)),
                   push_a=lambda dest, b2, b1, body: (salida[dest].append((b2, b1, body)) or True) if dest in salida else False,
                   conectados=lambda: list(salida), aviso=lambda t, n=nombre: avisos[n].append(t), emit=None)
    A, B = mk('CuentaA01'), mk('CuentaB02')
    def run(ctx, b2, b1, body=b''):
        for o in salida.values(): o.clear()
        for o in avisos.values(): o.clear()
        pride.OPS[(b2, b1)](ctx, body)
        return [(f'{x:02x}/{y:02x}', z.hex()) for x, y, z in salida[ctx.nombre]]
    def otros(n): return [(f'{x:02x}/{y:02x}', z.hex()) for x, y, z in salida[n]]
    # --- textos de aviso: formato y cuerpo 13/0f identicos ---
    ahora = time.mktime((2026, 11, 19, 1, 30, 50, 0, 0, -1))
    txt = pride.texto_espera(t_full + pride.ESPERA_CREAR - ahora, ahora)
    check('texto limite 7 dias == GUION2', txt == 'Ya creaste un pride hace poco. Podras crear otro en 6 dias y 19 horas (el 25/11 20:56, hora Peru).', txt)
    check('cuerpo 13/0f "**" == GUION2 (224 B)', pride.aviso_cuerpo(txt).hex() == ref('01:30:50.347', 'A', '13/0f'))
    t_prov = time.mktime((2026, 11, 19, 1, 30, 32, 0, 0, -1)); ahora2 = time.mktime((2026, 11, 19, 1, 36, 40, 0, 0, -1))
    check('texto limite (B) == GUION2', pride.texto_espera(t_prov + pride.ESPERA_CREAR - ahora2, ahora2) ==
          'Ya creaste un pride hace poco. Podras crear otro en 6 dias y 23 horas (el 26/11 01:30, hora Peru).')
    # --- nombre repetido / crear ---
    r = run(B, 0x17, 0x04, bytes.fromhex('0a61006c00700068006100000c000000'))
    check('buscar "alpha" encuentra ALPHA', r[0][0] == '17/05' and r[0][1].startswith('000000000001550000000a41004c00500048004100'), r)
    r = run(B, 0x17, 0x00, bytes.fromhex('0a41004c005000480041000000000000'))
    check('nombre repetido -> 17/1d df (GUION2)', r == [('17/1d', ref('01:29:52.411', 'B', '17/1d'))], r)
    check('nombre libre -> 17/1d 00', run(B, 0x17, 0x00, bytes.fromhex('18500052004f00560049004e004300490041004e004f00530000000000000000')) == [('17/1d', '00' * 16)])
    r = run(B, 0x17, 0x00, bytes.fromhex('18500052004f00560049004e004300490041004e004f00530006500052004f00'))
    check('crear PROVINCIANOS -> 17/01 (GUION2)', r == [('17/01', ref('01:30:32.855', 'B', '17/01'))], r)
    con.execute('UPDATE pride_creaciones SET creado=? WHERE cuenta=?', (time.time() - 3600, 'CuentaA01')); con.commit()   # hace 1 h (con la fecha de la grabacion la espera de 7 dias ya vencio)
    r = run(A, 0x17, 0x00, bytes.fromhex('16700052004f00560049004e004300490041004e004f00000000000000000000'))
    check('A en espera -> aviso + 17/1d e2 (GUION2)', r == [('17/1d', ref('01:30:50.347', 'A', '17/1d'))]
          and len(avisos['CuentaA01']) == 1 and avisos['CuentaA01'][0].startswith('Ya creaste un pride hace poco. Podras crear otro en '), (r, avisos))
    r = run(A, 0x17, 0x04, bytes.fromhex('18700052004f00560049004e004300490041004e004f005300000c0000000000'))
    check('buscar sin mayusculas (GUION2)', r == [('17/05', ref('01:31:18.115', 'A', '17/05'))], r)
    r = run(A, 0x17, 0x06, bytes.fromhex('8e000000000000000000000000000000'))
    check('17/07 tras crear: intro vacia (GUION2)', r == [('17/07', ref('01:31:20.031', 'A', '17/07'))], r)
    # --- solicitar / aceptar ---
    r = run(A, 0x17, 0x0a, bytes.fromhex('8e000000000000000000000000000000'))
    check('solicitar -> 17/0b (GUION2)', r == [('17/0b', ref('01:31:22.747', 'A', '17/0b'))], r)
    o = otros('CuentaB02')
    check('MASTER recibe 17/39 (estructura GUION2)', len(o) == 1 and o[0][0] == '17/39' and len(o[0][1]) == 160
          and o[0][1][:62] == ref('01:31:22.746', 'B', '17/39')[:62], o)
    r = run(B, 0x17, 0x0e, bytes.fromhex('094375656e7461413031124300750065006e0074006100410030003100013d0000000000000000000000000000000000'))
    check('aceptar -> 17/0f a ambos (GUION2)', r == [('17/0f', ref('01:31:33.680', 'A', '17/0f'))] and otros('CuentaA01') == r, r)
    r = run(A, 0x17, 0x34, bytes.fromhex('8e0000003d0000000c40ac0e00000000'))
    check('17/34 -> 17/35 (GUION2)', r == [('17/35', ref('01:31:33.862', 'A', '17/35'))], r)
    # --- SUB-MASTER ---
    r = run(B, 0x1a, 0x30, bytes.fromhex('01094375656e74614130310000000000'))
    real1f = ref('01:31:37.905', 'B', '17/1f')
    check('dar SUB-MASTER: aviso al MASTER (texto GUION2)', avisos['CuentaB02'] == ['CuentaA01 ahora es SUB-MASTER del Pride (1/3).'], avisos)
    check('dar SUB-MASTER: 13/0f al nuevo SUB (GUION2)', otros('CuentaA01') == [('13/0f', ref('01:31:37.904', 'A', '13/0f'))], otros('CuentaA01'))
    check('dar SUB-MASTER: 17/1f al MASTER (cola GUION2)', len(r) == 1 and r[0][0] == '17/1f' and len(r[0][1]) == 320
          and r[0][1].endswith('5756530108094375656e746142303201094375656e74614130310000000000000000'), (r, real1f))
    check('pride.de sub', pride.de(con, 'CuentaA01')['rol'] == 'sub' and pride.de(con, 'CuentaA01')['rango'] == 4)
    r = run(A, 0x17, 0x10)
    check('SUB ve solicitudes: 17/11 (GUION2)', r == [('17/11', ref('01:31:43.939', 'A', '17/11'))], r)
    r = run(B, 0x1a, 0x30, bytes.fromhex('00094375656e74614130310000000000'))
    check('quitar SUB-MASTER: avisos (GUION2)', avisos['CuentaB02'] == ['CuentaA01 ya no es SUB-MASTER del Pride (0/3).']
          and otros('CuentaA01') == [('13/0f', ref('01:32:12.307', 'A', '13/0f'))] and r[0][0] == '17/1f', (avisos, otros('CuentaA01')))
    run(B, 0x1a, 0x30, bytes.fromhex('01094375656e74614130310000000000'))
    # --- ceder MASTER ---
    r = run(B, 0x17, 0x20, bytes.fromhex('094375656e7461413031000000bd7a00'))
    check('ceder MASTER -> 17/21 (GUION2)', r == [('17/21', ref('01:32:27.905', 'B', '17/21'))], r)
    r = run(B, 0x17, 0x1e)
    real = ref('01:32:28.105', 'B', '17/1f')
    check('17/1f tras ceder: nuevo MASTER primero, cola rol 00 (GUION2)', len(r[0][1]) == len(real) and r[0][1][:40] == real[:40]
          and '5756530100094375656e746141303100' in r[0][1], (r, real))
    r = run(A, 0x1a, 0x30, bytes.fromhex('01094375656e74614230320000000000'))
    check('nuevo MASTER da SUB (GUION2)', avisos['CuentaA01'] == ['CuentaB02 ahora es SUB-MASTER del Pride (1/3).']
          and otros('CuentaB02') == [('13/0f', ref('01:32:36.271', 'B', '13/0f'))], (avisos, otros('CuentaB02')))
    r = run(B, 0x17, 0x10)
    check('17/11 del SUB (GUION2)', r == [('17/11', ref('01:32:44.098', 'B', '17/11'))], r)
    # --- maximo 3 SUB-MASTER (texto SUPUESTO) ---
    for n in ('s2', 's3', 's4'):
        cu.cuenta(n); con.execute('INSERT INTO pride_miembros VALUES (142, ?, 0, ?)', (n, time.time()))
    con.commit()
    for n in ('s2', 's3', 's4'):
        run(A, 0x1a, 0x30, b'\x01' + bytes([2]) + n.encode())
    check('maximo 3 SUB-MASTER', 's4' not in pride._subs(con, 142) and len(pride._subs(con, 142)) == 3
          and avisos['CuentaA01'][0].startswith('El Pride ya tiene 3'), avisos)
    con.execute("DELETE FROM pride_miembros WHERE cuenta IN ('s2','s3','s4')"); con.commit()
    # --- expulsar ---
    r = run(A, 0x17, 0x22, bytes.fromhex('094375656e7461423032740fec8dac0e'))
    check('expulsar -> 17/23 (GUION2)', r == [('17/23', ref('01:33:38.123', 'A', '17/23'))], r)
    check('expulsado: 17/1f y 17/11 vacios (GUION2)', run(B, 0x17, 0x1e) == [('17/1f', '00' * 16)] and run(B, 0x17, 0x10) == [('17/11', '00' * 16)])
    # --- volver a pedir y RECHAZAR ---
    run(B, 0x17, 0x0a, bytes.fromhex('8e000000010000000000000000bd7a00'))
    r = run(A, 0x17, 0x0e, bytes.fromhex('094375656e7461423032124300750065006e0074006100420030003200003d010000000f14001b2c88c0b700f03c4d6c'))
    check('rechazar -> 17/0f [00][00] a ambos (GUION2)', r == [('17/0f', ref('01:35:28.660', 'A', '17/0f'))] and otros('CuentaB02') == r, r)
    check('rechazado sin pride', run(B, 0x17, 0x30, bytes(16)) == [('17/07', '00' * 16)])
    # --- salir (SUPUESTO: 17/22 con uno mismo) ---
    con.execute('INSERT INTO pride_miembros VALUES (142, ?, 0, ?)', ('CuentaB02', time.time())); con.commit()
    r = run(B, 0x17, 0x22, bytes([9]) + b'CuentaB02')
    check('salir (SUPUESTO) -> 17/23 y sin pride', r[0][0] == '17/23' and r[0][1][:2] == '00' and pride.de(con, 'CuentaB02') is None, r)
    # --- disolver ---
    r = run(A, 0x17, 0x02)
    fecha = time.strftime('%Y%m%d', time.gmtime())
    check('disolver -> 17/03', r == [('17/03', ('000a08' + fecha.encode().hex()).ljust(32, '0'))], r)
    r = run(A, 0x17, 0x30, bytes(16))
    check('17/07 disolucion pendiente (GUION2, fecha de hoy)',
          r == [('17/07', ref('01:35:47.063', 'A', '17/07').replace('3230323631313139', fecha.encode().hex()))], r)
    r = run(B, 0x17, 0x00, bytes.fromhex('18700052004f00560049004e004300490041004e004f00530000000000000000'))
    check('B creo hace poco -> e2 + aviso', r == [('17/1d', 'e2' + '00' * 15)] and avisos['CuentaB02'][0].startswith('Ya creaste'), (r, avisos))
