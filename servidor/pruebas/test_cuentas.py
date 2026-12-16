"""BLOQUE 6: cuentas locales. Formatos contra las capturas online + partida simulada que se
guarda en la base y se ve en el perfil al volver a entrar."""
import asyncio, sys, importlib.util, os, tempfile
DBT = os.path.join(tempfile.mkdtemp(), 'cuentas_test.db'); os.environ['WV_CUENTAS_DB'] = DBT
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
cdb = ll.cuentas_db
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
res=[]
def check(n,ok,det=''): res.append(ok); print(('OK   ' if ok else 'FALLA'), n, det)
check('base de prueba (no la real)', str(cdb.DB_PATH) == DBT, str(cdb.DB_PATH))
# ---- formatos: con los valores reales, lo generado es IDENTICO a lo grabado ----
P = '00124300750065006e007400610041003000310000000000000040420f0040420f0040420f000000000000000000404b4c00003d000000000000000000000000000000000000000000000000060000000500000004000000000000000200000000000000000000000000003d04000050040000cf040000000000000000000000'
base = bytes.fromhex(P); vacio = bytearray(base); vacio[76:96] = bytes(20)
cT = dict(experiencia=1000000, dinero=5000000, nivel=0x3d, muertes=6, kills=5, partidas=2)
gen = bytearray(cdb.make_profile_body(bytes(vacio), cT)); gen[84] = 4      # [84] sin identificar: se conserva
check('perfil 13/35 = real (CuentaA01 antes de FINAL)', bytes(gen) == base)
A_after = dict(experiencia=1000630, dinero=5000000, nivel=0x3d, muertes=16, kills=26)
B_after = dict(experiencia=1001519, dinero=5000000, nivel=0x3d, muertes=26, kills=0)
check('16/33 inicial A = real', cdb.make_result33(dict(A_after, experiencia=1000000)).hex() == '0040420f000000000000000000404b4c003d00000000000000000000000000000000000000100000001a000000000000')
check('16/33 final A = real', cdb.make_result33(A_after, 630, 1260, 611, final=True).hex() == '00b6440f0000000000ec040000404b4c003d63020000000000000000000000000000000000100000001a000000000000')
check('16/33 final B = real', cdb.make_result33(B_after, 1519, 3298, 611, final=True).hex() == '002f480f0000000000e20c0000404b4c003d630200000000000000000000000000000000001a00000000000000000000')
check('16/1b A = real', cdb.make_result1b(ll._MATCH_RES1B, A_after, 1260, 611) == ll._MATCH_RES1B)
check('16/1b B = real', cdb.make_result1b(ll._MATCH_RES1B, B_after, 3298, 611).hex().startswith('00002f480f0000000000e20c0000404b4c003d6302'))
ll.room_time_points = lambda rc: (600, 3)          # gana el primero que llega a 3
async def entrar(port, login):
    C = Cli(*await asyncio.open_connection('127.0.0.1', port)); await C.send(login); r = await C.rd(0.8)
    return C, r
async def main():
    g,ns,rmap,ros=ll.principal_responder_data(A1)
    srv=await ll.principal_server(39797,g,ns,rmap,ros,os.path.dirname(os.path.abspath(__file__)),'test_cuentas',host='127.0.0.1')
    A, ra = await entrar(39797, loginA)
    nA = ll._parse_login_user(enc(loginA, 0), t3)
    perfil = get(ra, 0x13, 0x35)
    check(f'cuenta nueva creada al entrar ({nA})', cdb.Cuentas(DBT).cuenta(nA)['partidas'] == 0)
    await A.send(msg(0x12,0x00,UDP_A)); await A.rd(); await A.send(createA); await A.rd()
    B, rb = await entrar(39797, loginB); nB = ll._parse_login_user(enc(loginB, 0), t3)
    await B.send(msg(0x12,0x00,UDP_B)); await B.rd(); await B.send(poll); await B.rd()
    await B.send(msg(0x16,0x06,bytes([1])+bytes(15))); await B.rd(); await A.rd()
    await B.send(msg(0x16,0x3c,bytes([1])+bytes(15))); await B.rd(); await A.rd()   # B: Listo (sin Listo no entra)
    await A.send(msg(0x16,0x18,b'')); await A.rd(); await B.rd()
    await A.send(msg(0x16,0x22,b'')); await B.send(msg(0x16,0x22,b'')); await A.rd(); await B.rd()
    # 16/34 lo manda EL QUE MUERE: [numero del que mata][numero del que muere] (Ice Hold 21/11)
    MATA_A = bytes.fromhex('0001000100000100b90b000000000000')   # A (0) mata a B (1): lo manda B
    MATA_B = bytes.fromhex('0100000100000100070c000000000000')   # B (1) mata a A (0): lo manda A
    await B.send(msg(0x16,0x34,MATA_A)); await B.rd(0.3); await A.rd(0.3)
    await A.send(msg(0x16,0x34,MATA_B)); await A.rd(0.3); await B.rd(0.3)
    await B.send(msg(0x16,0x34,MATA_A)); await B.rd(0.3); await A.rd(0.3)
    await B.send(msg(0x16,0x34,MATA_A)); rb = await B.rd(0.4); ra = await A.rd(0.3)
    check('A llega a 3: fin de partida', bool(get(ra,0x16,0x27)))
    db = cdb.Cuentas(DBT); ca, cb = db.cuenta(nA), db.cuenta(nB)
    check('base: A 3 kills, 1 muerte, 1 victoria', (ca['kills'], ca['muertes'], ca['victorias'], ca['partidas']) == (3, 1, 1, 1), str(ca))
    check('base: B 1 kill, 3 muertes, 1 derrota', (cb['kills'], cb['muertes'], cb['derrotas'], cb['partidas']) == (1, 3, 1, 1), str(cb))
    check('base: experiencia sumada (A gana mas)', ca['experiencia'] > cb['experiencia'] > cdb.EXP_INICIAL - 1, f"{ca['experiencia']} {cb['experiencia']}")
    check('base: partida en el historial', len(db.historial(nA)) == 1 and db.historial(nA)[0]['resultado'] == 'victoria')
    await A.send(msg(0x16,0x32,bytes(16))); await B.send(msg(0x16,0x32,bytes(16))); ra = await A.rd(); rb = await B.rd()
    r33 = get(ra,0x16,0x33)[0]
    check('16/33 de A: exp de antes + kills/muertes nuevas', int.from_bytes(r33[1:5],'little') == cdb.EXP_INICIAL and r33[41] == 3 and r33[37] == 1, r33.hex())
    ra = await A.rd(10.8); rb = await B.rd(0.3)
    f1b = get(ra,0x16,0x1b); f33 = get(ra,0x16,0x33)
    check('16/1b y 16/33 finales de A con la exp nueva', bool(f1b) and int.from_bytes(f1b[0][2:6],'little') == ca['experiencia'] and int.from_bytes(f33[0][1:5],'little') == ca['experiencia'])
    g1b = get(rb,0x16,0x1b)
    check('16/1b de B con SU exp (distinta a la de A)', bool(g1b) and int.from_bytes(g1b[0][2:6],'little') == cb['experiencia'])
    # volver a entrar: el perfil muestra lo acumulado
    A.w.close(); await asyncio.sleep(0.3)
    A2, ra2 = await entrar(39797, loginA)
    await A2.send(msg(0x13,0x34,b'')); ra2 = await A2.rd(0.6)    # el juego pide su perfil (13/34 -> 13/35)
    p2 = get(ra2, 0x13, 0x35)
    if p2:
        p = p2[0]
        check('perfil al volver a entrar: exp, kills y muertes de la base',
              int.from_bytes(p[26:30],'little') == ca['experiencia'] and int.from_bytes(p[80:84],'little') == 3 and int.from_bytes(p[76:80],'little') == 1, p.hex())
    else:
        check('perfil 13/35 llega en el login', False, ops(ra2))
    check('16/27 abandono 0 a 0 con ganador equipo 1 -> byte 01 (a = equipo 1, como Conquest 03:00:34)', ll.make_end_body(0,0,1)[2] == 1 and ll.make_end_body(0,0,2)[2] == 2)
    print('RESULTADO:', f'OK - cuentas locales ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    for c in (A2, B): c.w.close()
    srv.close(); await srv.wait_closed()
asyncio.run(main())
