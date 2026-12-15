"""Mapeo de la tienda DESDE EL REGISTRO del servidor local (fuente segura): todas las compras (14/04)
y compras de personaje (14/2a) de la sesion actual, con el resultado del servidor, y las veces que el
juego consulto el saldo sin mandar la compra (bloqueo del juego). Genera cuadros/tienda_mapeo.json y
el cuadro HTML con imagen. Uso: python mapeo_tienda.py [desde HH:MM:SS] [titulo]"""
import sys, os, json, glob, time
from pathlib import Path
WV = Path(__file__).resolve().parent
os.chdir(WV); sys.path.insert(0, str(WV / 'broker')); sys.path.insert(0, str(WV))
import type3_cipher as t3
import cuadro_items

desde = sys.argv[1] if len(sys.argv) > 1 else '00:00:00'
titulo = sys.argv[2] if len(sys.argv) > 2 else 'Mapeo de la tienda'
cat = json.load(open('datos_estaticos/catalogo_14_3f.json', encoding='utf-8'))['articulos']
ses = sorted(d for d in glob.glob('launcher-session-2*') if os.path.isdir(d))[-1]
rows = [json.loads(l) for l in open(os.path.join(ses, 'divert', 'private-streams.jsonl'), encoding='utf-8', errors='ignore')]
filas = []
for f in [r for r in rows if r.get('kind') == 'flow' and r.get('server_port') == 39702]:
    ev = []
    for direc in ('client_to_server', 'server_to_client'):
        buf = b''
        for r in rows:
            if r.get('kind') != 'data' or r.get('session') != f['session'] or r.get('direction') != direc: continue
            buf += bytes.fromhex(r['hex'])
            while len(buf) >= 8:
                m = t3.decrypt_message(buf)
                if not m or m['total'] > len(buf): break
                if not m['checksum_ok']: buf = b''; break
                h = m['header']; ev.append((r['time'], direc[0], (h[2], h[1]), m['body'])); buf = buf[m['total']:]
    ev.sort()
    ult_saldo = None
    for i, (t, w, op, b) in enumerate(ev):
        hh = time.strftime('%H:%M:%S', time.localtime(t))
        if hh < desde or w != 'c':
            continue
        if op in ((0x14, 0x04), (0x14, 0x2a)):
            ult_saldo = None
            c = int.from_bytes(b[:2], 'little')
            if op == (0x14, 0x04):
                dias, mon, precio = int.from_bytes(b[2:4], 'little'), b[5], int.from_bytes(b[6:10], 'little')
            else:
                dias, mon, precio = 0, b[2], int.from_bytes(b[3:7], 'little')
            res = next((b2 for t2, w2, op2, b2 in ev[i + 1:i + 30] if w2 == 's' and op2 == (0x14, 0x05) and t2 - t < 3), None)
            if res is None:
                est, nota = 'mal', f'Sin respuesta del servidor ({op[0]:02x}/{op[1]:02x}: no programado)'
            elif res[0] == 0:
                est, nota = 'ok', f'Compra completada ({dias} dias)' if dias else 'Compra completada'
            else:
                est, nota = 'mal', f'El servidor la rechazo (codigo {res[0]})'
            if str(c) not in cat:
                nota += ' - fuera del catalogo'
            filas.append(dict(codigo=c, hora=hh, moneda={1: 'Cash', 4: 'WC'}.get(mon, str(mon)), precio=precio, estado=est, nota=nota, pid=f['pid']))
        elif op == (0x14, 0x1c):
            ult_saldo = ult_saldo or (t, hh)
        elif op in ((0x14, 0x7c), (0x14, 0x2c), (0x14, 0x30), (0x15, 0x1e), (0x15, 0x20)):
            ult_saldo = None
        # (No se detectan "bloqueos del juego": el juego consulta el saldo 14/1c ANTES y DESPUES de cada
        #  compra, asi que una consulta sin compra no prueba nada. Un bloqueo solo lo ve el jugador.)
filas.sort(key=lambda x: x['hora'])
(WV / 'cuadros').mkdir(exist_ok=True)
json.dump(filas, open(WV / 'cuadros' / 'tienda_mapeo.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
ok = sum(1 for x in filas if x['estado'] == 'ok'); mal = sum(1 for x in filas if x['estado'] == 'mal')
salida = cuadro_items.cuadro(f'{titulo} - {ok} completadas, {mal} con problema', filas, str(WV / 'cuadros' / 'tienda_mapeo.html'))
print(f'compras: {len(filas)} | completadas: {ok} | con problema: {mal} | cuadro: {salida}')
