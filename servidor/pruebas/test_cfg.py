"""Verifica la config generada contra las 10 salas grabadas: room_cfg_bytes(parse(cliente)) == cfg del 16/05 real."""
import _base_temporal  # base de cuentas temporal (nunca la real)
import sys, os, json, importlib.util
WV = __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__)))
os.chdir(WV); sys.path.insert(0, os.path.join(WV, 'broker'))
spec = importlib.util.spec_from_file_location('local_lobby', 'local_lobby.py'); ll = importlib.util.module_from_spec(spec); spec.loader.exec_module(ll)
import type3_cipher as t3
ok = tot = 0
for d in sorted(x for x in os.listdir('.') if x.startswith('proxy-game-2026111') and os.path.isdir(x)):
    p = os.path.join(d, 'private-streams.jsonl')
    if not os.path.exists(p): continue
    rows = [json.loads(l) for l in open(p, encoding='utf-8', errors='ignore')]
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
                    h = m['header']; ev.append((r['time'], direc[0], h[2], h[1], m['body'])); buf = buf[m['total']:]
        ev.sort(); pend = None
        for t, w, b2, b1, b in ev:
            if w == 'c' and (b2, b1) in ((0x16, 0x06), (0x16, 0x0a)):
                pend = None          # entro/salio de otra sala: el proximo 16/05 no es de la suya
            if w == 'c' and (b2, b1) in ((0x16, 0x0c), (0x16, 0x14)):
                pend = ll.parse_room_cfg(b, es_opciones=(b1 == 0x14))
            if w == 's' and (b2, b1) == (0x16, 0x05) and pend:
                tl = b[5]; real = b[6 + tl:]
                cnt = real[len(pend['pw']) + 25]
                gen = ll.room_cfg_bytes(pend, cnt)
                tot += 1; good = real[:len(gen)] == gen; ok += good
                print('OK ' if good else 'MAL', d[-8:], gen.hex(), '' if good else '\n    real ' + real[:len(gen)].hex())
                pend = None
print('RESULTADO:', f'OK - config identica en {ok}/{tot} salas reales' if ok == tot and tot else f'revisar {ok}/{tot}')
