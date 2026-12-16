"""BLOQUE 5: fin NATURAL de la partida. Formatos contra la captura FINAL + reloj y puntos
(con tiempo/puntos acortados para no esperar 10 minutos)."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import asyncio, sys, importlib.util, os
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', os.path.join(WV, 'local_lobby.py'))
ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'test_partida.py'), encoding='utf-8').read().split('async def main')[0].split('import type3_cipher as t3')[1])
res=[]
def check(n,ok,det=''): res.append(ok); print(('OK   ' if ok else 'FALLA'), n, det)
# --- formatos contra lo grabado ---
check('16/27 fin natural = real (17 vs 21)', ll.make_end_body(0x11,0x15).hex()=='00020211151100150011001500000000')
check('16/27 abandono = real (10 vs 5)', ll.make_end_body(0x0a,0x05)==ll._MATCH_END27)
check('16/23 con 605 s = real A', ll.make_loaded_body(605).hex()=='00015d02000002000101020000000000')
check('16/23 con 604 s = real B', ll.make_loaded_body(604).hex()=='00015c02000002000101020000000000')
check('16/1b de 128 bytes', len(ll._MATCH_RES1B)==128)
rc=ll.parse_room_cfg(bytes.fromhex('26a100480061007a006c006f0020006f0020007400650020006d0075006500720065007300210008320031003200310007020000000500580228000200c0000206000200000000002800000000000000'), es_opciones=True)
check('config FINAL: 600 s y 40 puntos', ll.room_time_points(rc)==(600,40), ll.room_time_points(rc))
def _sala(nombre):
    t=nombre.encode('utf-16-le'); return bytes([len(t)])+t+bytes.fromhex('00'+'070200000005056900640002000c000100600000')
check('sala "Test empate" -> 60 s', ll.room_time_points(ll.parse_room_cfg(_sala('Test empate')))==(60,100))
check('sala "Mi TEST" (opciones) -> 60 s', ll.room_time_points(ll.parse_room_cfg(_sala('Mi TEST'), es_opciones=True))[0]==60)
check('sala normal -> 600 s', ll.room_time_points(ll.parse_room_cfg(_sala('Vamos lobos')))[0]==600)
ll.room_time_points=lambda rc: (1, 3)        # partida corta: 1 s (+5) y 3 puntos
async def main():
    g,ns,rmap,ros=ll.principal_responder_data(A1)
    srv=await ll.principal_server(39796,g,ns,rmap,ros,os.path.dirname(os.path.abspath(__file__)),'test_fin',host='127.0.0.1')
    A=Cli(*await asyncio.open_connection('127.0.0.1',39796)); await A.send(loginA); await A.rd()
    await A.send(msg(0x12,0x00,UDP_A)); await A.rd(); await A.send(createA); await A.rd()
    B=Cli(*await asyncio.open_connection('127.0.0.1',39796)); await B.send(loginB); await B.rd()
    await B.send(msg(0x12,0x00,UDP_B)); await B.rd(); await B.send(poll); await B.rd()
    await B.send(msg(0x16,0x06,bytes([1])+bytes(15))); await B.rd(); await A.rd()
    async def jugar():
        await B.send(msg(0x16,0x3c,bytes([1])+bytes(15))); await B.rd(); await A.rd()   # B: Listo (sin Listo no entra)
        await A.send(msg(0x16,0x18,b'')); await A.rd(); await B.rd()
        await A.send(msg(0x16,0x22,b'')); ra=await A.rd(); await B.rd()
        await B.send(msg(0x16,0x22,b'')); rb=await B.rd(); await A.rd()
        return ra,rb
    # 1) fin por PUNTOS
    ra,rb=await jugar()
    check('16/23 trae los segundos que faltan (6 s)', get(ra,0x16,0x23)[0][2:4]==(6).to_bytes(2,'little'), get(ra,0x16,0x23)[0].hex())
    for _ in range(3):
        await A.send(msg(0x16,0x34,bytes.fromhex('0100000100000100070c000000000000'))); ra=await A.rd(0.3); rb=await B.rd(0.3)
    check('3 puntos: 16/27 a ambos con ganador', get(ra,0x16,0x27)==[ll.make_end_body(0,3)] and get(rb,0x16,0x27)==[ll.make_end_body(0,3)], get(ra,0x16,0x27)[0].hex() if get(ra,0x16,0x27) else ops(ra))
    ra=await A.rd(6.5); rb=await B.rd(0.2)
    check('el reloj ya no manda otro 16/27', not get(ra,0x16,0x27) and not get(rb,0x16,0x27))
    await A.send(msg(0x16,0x32,bytes(16))); await B.send(msg(0x16,0x32,bytes(16)))
    ra=await A.rd(); rb=await B.rd()
    check('ambos 16/32 -> 16/33', len(get(ra,0x16,0x33))==1 and len(get(rb,0x16,0x33))==1)
    ra=await A.rd(10.8); rb=await B.rd(0.3)
    check('a los 10 s: UN solo 13/67+16/1b+16/33 a cada uno', [len(get(x,0x16,0x1b)) for x in (ra,rb)]==[1,1] and [len(get(x,0x13,0x67)) for x in (ra,rb)]==[1,1] and len(get(ra,0x16,0x33))==1 and len(get(ra,0x16,0x33)[0])==48, f'{ops(ra)} | {ops(rb)}')
    await A.send(msg(0x16,0x52,b'')); await B.send(msg(0x16,0x52,b'')); ra=await A.rd(); rb=await B.rd()
    check('vuelta a la sala: 16/53', bool(get(ra,0x16,0x53)) and bool(get(rb,0x16,0x53)))
    # 2) tiempo acabado EMPATADO 0 a 0 -> muerte subita, la siguiente kill gana
    await jugar()
    ra=await A.rd(6.8); rb=await B.rd(0.3)
    check('tiempo acabado 0 a 0: NO termina (muerte subita)', not get(ra,0x16,0x27) and not get(rb,0x16,0x27), ops(ra))
    await B.send(msg(0x16,0x34,bytes.fromhex('0001000100000100b90b000000000000'))); rb=await B.rd(); ra=await A.rd()
    check('primera kill tras el empate: termina y gana ese equipo', get(ra,0x16,0x27)==[ll.make_end_body(1,0)] and get(rb,0x16,0x27)==[ll.make_end_body(1,0)], get(ra,0x16,0x27)[0].hex() if get(ra,0x16,0x27) else ops(ra))
    await A.send(msg(0x16,0x32,bytes(16))); await B.send(msg(0x16,0x32,bytes(16))); await A.rd(); await B.rd()
    ra=await A.rd(10.8)
    check('vuelve a la sala', bool(get(ra,0x16,0x1b)))
    # 3) tiempo acabado con ventaja -> termina al instante
    await jugar()
    await A.send(msg(0x16,0x34,bytes.fromhex('0100000100000100070c000000000000'))); await A.rd(0.3); await B.rd(0.3)
    ra=await A.rd(6.8); rb=await B.rd(0.3)
    check('tiempo acabado 1 a 0: termina solo', get(ra,0x16,0x27)==[ll.make_end_body(0,1)] and get(rb,0x16,0x27)==[ll.make_end_body(0,1)], ops(ra))
    # 4) tirarse: el punto es del equipo contrario (regla contada por el usuario, 15/12) y tambien cierra la partida
    await A.send(msg(0x16,0x32,bytes(16))); await B.send(msg(0x16,0x32,bytes(16))); await A.rd(); await B.rd(); await A.rd(10.8); await B.rd(0.3)
    await jugar()
    seA, seB = bytes(16), bytes([1,1])+bytes(14)
    await B.send(msg(0x16,0x34,seB)); rb=await B.rd(0.3); ra=await A.rd(0.3)
    check('B se tira: 1 a 0 para A, a los dos', get(ra,0x16,0x35)==get(rb,0x16,0x35)==[ll.make_score_body(1,0,1,1)], ops(ra))
    await A.send(msg(0x16,0x34,seA)); ra=await A.rd(0.3); await B.rd(0.3)
    check('A se tira: 1 a 1', get(ra,0x16,0x35)==[ll.make_score_body(1,1,0,0)], ops(ra))
    for _ in range(2):
        await A.send(msg(0x16,0x34,seA)); ra=await A.rd(0.3); rb=await B.rd(0.3)
    check('A se tira dos veces mas: 1 a 3 y termina', get(ra,0x16,0x27)==get(rb,0x16,0x27)==[ll.make_end_body(1,3)], ops(ra))
    print('RESULTADO:', f'OK - fin de partida ({sum(res)}/{len(res)})' if all(res) else f'revisar ({sum(res)}/{len(res)})')
    for c in (A,B): c.w.close()
    srv.close(); await srv.wait_closed()
asyncio.run(main())
