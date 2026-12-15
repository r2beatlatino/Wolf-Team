# Protocolo de REGALOS / BUZÓN / CAJAS (servidor principal, puerto 39702)

Fuente principal: `proxy-game-20261118-204250-GUION` (A = CuentaA01, pid 10824; B = CuentaB02, pid 5528).
Comparado con los 1a/0e-1a/0f de todas las capturas `proxy-game-2026111*` y las listas 1a/03 de LARGA y MASTER.
Ejemplos crudos: `protocolo/regalos_ejemplos.json`. Todo se descifró con `broker/type3_cipher.py`.

Convenciones:
- "cuerpo" = body descifrado sin cabecera. **Todos los cuerpos van rellenados con 0x00 hasta un múltiplo de 16.**
- Enteros little-endian. `[L][UTF-16]` = 1 byte con la longitud **en bytes** y luego el texto UTF-16LE sin terminador.
  `[L][ASCII]` = 1 byte de longitud y el texto ASCII.
- Opcode escrito `b2/b1` (categoría/opcode). Las respuestas usan b1+1.
- Confianza: **VERIFICADO** = el generador de abajo reproduce byte a byte los mensajes reales;
  **PROBABLE** = deducido de varias observaciones coherentes; **DESCONOCIDO** = sin pruebas, se copia lo grabado.

Hora del servidor: los textos de fecha del servidor van ~5 h por delante de la hora local de las capturas
(A aceptó a las 20:58:30 locales y el artículo caduca `20261126015832` = 2026-11-19 01:58:32 + 7 días).
El login también trae `17/03 ... '20261119'`. En el servidor local se usa la hora local del PC: el cliente solo la muestra.

---

## 1. Resumen de los opcodes

| Opcode | Dir | Qué hace | Respuesta |
|---|---|---|---|
| 1a/0e | C→S | (login) pide el resumen del buzón, cuerpo vacío | 1a/0f |
| 1a/0f | S→C | contador de regalos pendientes | — |
| 1a/0c | C→S | (login) cuerpo vacío | 1a/0d (16 ceros, siempre) |
| 1a/02 | C→S | pedir la lista de regalos (pestaña) | 1a/03 |
| 1a/04 | C→S | pedir el detalle de un regalo | 1a/05 |
| 1a/06 | C→S | aceptar UN regalo (botón del detalle) | 1a/07 |
| 1a/20 | C→S | aceptar VARIOS regalos ("aceptar todo/seleccionados") | **no hay 1a/21**: empujes de inventario 14/xx + aviso 13/0f "**" |
| 13/84 | C→S | cuerpo vacío, A lo mandó 3 s antes de abrir el buzón | ninguna respuesta (DESCONOCIDO) |
| 13/26 | C→S | consulta de perfil por nombre; tras 1a/20 el cliente pide el SUYO para refrescarse | 13/27 (dominio "perfil", Bloque 3) |
| 13/0f | S→C | chat; con nombre `**` = aviso del sistema | — |
| 14/22, 14/24 | C→S | consultar/abrir una caja del inventario | 14/23, 14/25 + aviso "Caja N de 10" |

---

## 2. Login: 1a/0e → 1a/0f y 1a/0c → 1a/0d

Cliente: `1a/0e` y `1a/0c` con cuerpo vacío, uno detrás del otro, justo tras 13/26 del login.

`1a/0f` (16 B) ej. A: `00640005000000000000000000000000`, B: `00640007...`

| Off | Tam | Valor | Significado | Confianza |
|---|---|---|---|---|
| 0 | 1 | 00 | resultado OK | VERIFICADO (constante) |
| 1 | 1 | 0x64 = 100 | capacidad del buzón | PROBABLE (siempre 100) |
| 2 | 1 | 00 | (¿byte alto de la capacidad?) | DESCONOCIDO |
| 3 | 1 | N | **nº de regalos pendientes** = nº de entradas que luego da 1a/03 | VERIFICADO (A=5/5, B=7/7, LARGA 6/6, MASTER 5/5) |

`1a/0d` (16 B): siempre 16 ceros en las 25 sesiones vistas. ESTÁTICO (probablemente "regalos enviados/no leídos" = 0).

## 3. Lista: 1a/02 → 1a/03

### Petición 1a/02 (16 B)
Ej.: `000c0001c0b53f011cb43f0100000000`, `000c0000000000000000000000000000`, `010c0000000000000000000000000000`

| Off | Tam | Significado | Confianza |
|---|---|---|---|
| 0 | 1 | pestaña: 0 = recibidos; 1 = otra pestaña (el servidor la devuelve vacía) | PROBABLE |
| 1 | 1 | 0x0c = 12, tamaño de página | PROBABLE |
| 2 | 1 | nº de página (siempre 0 visto) | PROBABLE |
| 3.. | | basura de pila del cliente (punteros `xx xx 3f 01`, `xx xx 93 00`) | ignorar |

### Respuesta 1a/03
Cabecera 7 B: `00 TT 00 PP NN 00 NN`

| Off | Tam | Significado | Confianza |
|---|---|---|---|
| 0 | 1 | 00 resultado | VERIFICADO |
| 1 | 1 | pestaña (eco de 1a/02[0]) | VERIFICADO (`0001000000...` para pestaña 1) |
| 2 | 1 | página actual (0) | PROBABLE |
| 3 | 1 | nº de páginas (1 si hay regalos, 0 si no) | VERIFICADO con los casos vistos |
| 4 | 1 | total de regalos | VERIFICADO |
| 5 | 1 | 00 (¿byte alto del total?) | PROBABLE |
| 6 | 1 | regalos en esta página | VERIFICADO |

Luego N entradas de longitud variable (37 B con remitente de 9 letras):

| Off rel | Tam | Campo | Ejemplo | Confianza |
|---|---|---|---|---|
| 0 | 4 | gift_id u32 (correlativo GLOBAL del servidor: 93320…95614) | `8c6c0100` = 93324 | VERIFICADO |
| 4 | 2 | código de artículo u16 (el mismo "code" del inventario 14/xx) | `2e2f` = 0x2f2e = 12078 | VERIFICADO |
| 6 | 2 | días que le quedan al regalo en el buzón (caducidad de 90 días) | `5800`=88, `5900`=89, `5a00`=90 | PROBABLE (baja 1 por día para el mismo regalo: 0x5a en LARGA → 0x59 en GUION) |
| 8 | 1+n | remitente `[L][UTF-16]` | `12`+"GiftStore", `12`+"Lucky Box" | VERIFICADO |
| | 1 | flag | 0 casi siempre; 1 en 0x16c89 y 0x1757e | DESCONOCIDO (¿"nuevo/leído"?) → poner 0 |
| | 1+8 | fecha de envío `[L][ASCII]` YYYYMMDD | `08`+"20261116" | VERIFICADO |

Ejemplo real (A, 5 regalos, 192 B):
```
00 00 00 01 05 00 05
8d6c0100 5446 5800 12 "GiftStore"(UTF-16) 00 08 "20261116"
8c6c0100 2e2f 5800 12 "GiftStore" 00 08 "20261116"
8a6c0100 3537 5800 ...  89 6c0100 7775 5800 ... 01 ...  886c0100 7575 5800 ...
+ relleno
```
Lista vacía (B tras aceptar todo): `00000000000000` + relleno (16 ceros).

Orden: gift_id descendente (más nuevo primero). VERIFICADO.

## 4. Detalle: 1a/04 → 1a/05

Cliente 1a/04 (16 B): `8c6c0100 + 12 ceros` = gift_id u32. VERIFICADO.

Respuesta 1a/05 (96 B): 
`0000 8c6c0100 2e2f 0700 01 12"GiftStore" 08"20261116" 28"Tatuaje por 30 dÃ­as" 00 + relleno`

| Off | Tam | Campo | Confianza |
|---|---|---|---|
| 0 | 2 | 00 00 resultado | VERIFICADO (constante) |
| 2 | 4 | gift_id | VERIFICADO |
| 6 | 2 | código de artículo | VERIFICADO |
| 8 | 2 | **duración del artículo en días** (7) — coincide con la caducidad que da 1a/07 (+7 días) | PROBABLE-alto |
| 10 | 1 | 01 — ¿cantidad? | DESCONOCIDO |
| 11 | 1+n | remitente `[L][UTF-16]` | VERIFICADO |
| | 1+8 | fecha `[L][ASCII]` | VERIFICADO |
| | 1+n | mensaje del remitente `[L][UTF-16]` | VERIFICADO |
| | 1 | 00 — campo extra vacío (sin él el cuerpo no llega a 96 B) | DESCONOCIDO |

Nota: el mensaje real viene con la "í" en mojibake (UTF-8 `c3 ad` metido como dos caracteres UTF-16). El servidor
online lo guardó mal; en el local escribir UTF-16 normal. El texto dice "30 días" pero el artículo dura 7: el mensaje
es texto libre, no fuente de verdad.

## 5. Aceptar UNO: 1a/06 → 1a/07

Cliente 1a/06 (16 B): `8c6c0100 + 12 ceros` = gift_id. VERIFICADO.

Respuesta 1a/07 (48 B): `00 86cf0e00 40420f00 | 2ec33577 2e2f 0e"20261126015832" 0700 00 02 00 + relleno`

| Off | Tam | Campo | Confianza |
|---|---|---|---|
| 0 | 1 | 00 resultado | VERIFICADO (único caso) |
| 1 | 4 | 970 630 = GP actual de A (1 000 630 en 13/35/14/1d menos los 30 000 que pagó al crear el clan en 17/01 a las 20:56, que trae el mismo 86cf0e00) | PROBABLE-alto |
| 5 | 4 | 1 000 000 = 2ª moneda (= 2º valor de 14/1d de A) | PROBABLE |
| 9 | 4 | **uid de inventario = 2 000 000 000 + código** (0x77359400 + 0x2f2e = 0x7735c32e) | VERIFICADO (cumple en los 45 artículos distintos de 14/31, 14/37, 14/05 y 1a/07 de todas las capturas) |
| 13 | 2 | código de artículo | VERIFICADO |
| 15 | 1+14 | caducidad `[L][ASCII]` YYYYMMDDhhmmss = ahora + días | VERIFICADO |
| 30 | 2 | días (7) | VERIFICADO |
| 32 | 1 | 00 | DESCONOCIDO |
| 33 | 1 | 02 (¿tipo/ranura?) — igual que en 14/05 | DESCONOCIDO, copiar |
| 34 | 1 | 00 | DESCONOCIDO |

Después de 1a/07 el servidor NO manda 14/31 ni aviso 13/0f; el cliente vuelve a pedir 1a/02 y el regalo ya
no está (5 → 4). El artículo queda en el inventario (lo vuelve a listar el próximo 14/31).

## 6. Aceptar VARIOS: 1a/20 (sin respuesta propia)

Cliente 1a/20: `[n u8][n × gift_id u32]` + relleno. Ej.:
- `02 7e750100 77750100` (2 regalos "Lucky Box")
- `05 ca700100 c9700100 c7700100 c6700100 c5700100` (5 "GiftStore")

El cliente manda **en el mismo paquete** un `1a/02` (refresco de lista). Lo que respondió el servidor real, en este orden:

1. `14/05` por cada artículo que entra en la lista "especial" 14/37 (aquí 0x7577 y 0x7575; los demás no tienen 14/05).
2. `14/31` inventario completo (31 → 36 entradas), `14/8b` (16 ceros), `14/37` lista especial (3 → 5 entradas).
3. `13/0f` aviso del sistema: `"Se enviaron N regalo(s) directo a tu inventario."` (N = nº de gift_id aceptados, no de artículos).
4. `1a/03` (respuesta al 1a/02 que venía pegado) ya sin los regalos aceptados.

Luego el cliente pide `13/26` con SU nombre + `14/1c` (2 veces) → `13/27` + `14/1d` (perfil y monedas/equipo).
Esos los resuelve el módulo de perfil/inventario.

### Qué artículo entra al inventario (diff de 14/31 de B)
| Regalo (código) | Remitente | Entra en el inventario | Días |
|---|---|---|---|
| 0x3e91 (16017) | Lucky Box | uid 0x7735d291, code 0x3e91 | 1 |
| 0x3e8d (16013) | Lucky Box | uid 0x7735d28d, code 0x3e8d | 1 |
| 0x4654 (18004) | GiftStore | 0x4654 | 7 |
| 0x2f2e (12078) | GiftStore | 0x2f2e | 7 (igual que A con 1a/06) |
| 0x3735 (14133) | GiftStore | **no aparece**; en su lugar entran 0x2f76, 0x4e3a, 0x5232 (30 días) → es un PAQUETE | PROBABLE |
| 0x7577, 0x7575 | GiftStore | uid 0x77360977/0x77360975, van a 14/37 con caducidad 20991231235959 y `ffff` (permanentes) + 14/05 | VERIFICADO |
| 0x4270 (17008) | GiftStore | (aceptado antes de GUION) es la CAJA que se abre con 14/24 | PROBABLE |

Formato de entrada de 14/31 (para el compañero de inventario): `uid u32, code u16, 8×00, [0e]YYYYMMDDhhmmss, u32 días`.

## 7. Avisos del sistema 13/0f con nombre "**"

`00×7 | 04 2a002a00 ("**") | 00 (tipo de chat) | [L][UTF-16 texto] | relleno` — VERIFICADO (mismo formato que
`make_chat_body` de local_lobby). Ej.:
`00000000000000042a002a000060 5300650020...` = "Se enviaron 2 regalo(s) directo a tu inventario." (0x60 = 96 B = 48 car.)

Textos vistos (todos los "**" del servidor online son de su lógica propia, en español):
- `Se enviaron N regalo(s) directo a tu inventario.` (tras 1a/20)
- `Caja N de 10: te faltan M para la caja BONUS.` (tras 14/24)
- (otros dominios: "Sala SIN GRANADAS…", "PARTIDA NO VALIDA…")

## 8. Cajas: "Caja N de 10 / caja BONUS"

Secuencia de B a las 21:06:
```
C 14/22 70d63577 7000 0000 00000000 ee93db6e      (uid de la caja 0x7735d670 = código 0x4270)
S 14/23 00 70d63577 913e 0100 000000000000 02 5802 00...   (0x3e91 = premio "Lucky Box", 0x0258 = 600 ¿?)
C 14/24 70d63577 5400 0000 00000000 08c29300      (abrir)
S 14/25 00 70d63577 0000 913e 0100 00...          (resultado: premio 0x3e91 ×1)
S 13/0f "**" "Caja 3 de 10: te faltan 7 para la caja BONUS."
```
En el 14/31 siguiente (21:07:20) la caja 0x4270 desaparece del inventario (consumida).

Interpretación (PROBABLE): el servidor lleva un **contador por jugador de cajas abiertas**. Cada caja da un premio
aleatorio que se **entrega al buzón como regalo con remitente "Lucky Box"** (por eso B tenía 2 regalos "Lucky Box"
fechados 20261118, gift_id 95607 y 95614 = cajas 1 y 2 → ésta es la 3). Al llegar a 10 se entrega una caja BONUS.
No se puede confirmar: (a) en la captura no hay un 1a/02 posterior que muestre el premio de la caja 3 en el buzón
(ni empuje 1a/0f); (b) no hay ninguna caja nº 10, así que el contenido del BONUS y si el contador se reinicia son
DESCONOCIDOS. Los campos de 14/22..14/25 los debería cerrar el compañero de inventario (son 14/xx).

## 9. Estático vs dependiente del estado

| Mensaje | Estático | Depende del jugador |
|---|---|---|
| 1a/0d | todo (16 ceros) | — |
| 1a/0f | byte0, capacidad 100 | nº de regalos pendientes |
| 1a/03 | cabecera, formato | lista completa (ids, códigos, días restantes, remitente, fecha) |
| 1a/05 | formato | datos del regalo + mensaje |
| 1a/07 | 0x02 de cola | GP/2ª moneda actuales, uid/código/caducidad/días |
| 1a/20 | — | 14/31, 14/37, 14/05 (inventario), aviso con N |
| 13/0f "**" | nombre, formato | texto (N, número de caja) |
| 13/84 | sin respuesta | — |

**Por qué falla hoy el local:** contesta 1a/02 con la lista grabada y no maneja 1a/04, 1a/06, 1a/20; nunca borra
el regalo ni lo mete en el inventario, y 1a/0f sigue contando lo grabado.

## 10. Propuesta SQLite (tablas nuevas, no tocar cuentas_db.py: usar otro archivo, p.ej. `regalos_db.py`)

```sql
CREATE TABLE regalos (
  gift_id     INTEGER PRIMARY KEY AUTOINCREMENT,   -- sembrar con 100000 (u32)
  cuenta_id   INTEGER NOT NULL,
  item_code   INTEGER NOT NULL,                    -- u16
  remitente   TEXT    NOT NULL DEFAULT 'GiftStore',
  mensaje     TEXT    NOT NULL DEFAULT '',
  dias_item   INTEGER NOT NULL DEFAULT 7,          -- duración del artículo (0xffff = permanente)
  cantidad    INTEGER NOT NULL DEFAULT 1,
  flag        INTEGER NOT NULL DEFAULT 0,
  creado_en   TEXT    NOT NULL,                    -- ISO, hora servidor
  estado      TEXT    NOT NULL DEFAULT 'pendiente',-- pendiente|aceptado|caducado
  aceptado_en TEXT
);
CREATE INDEX regalos_cuenta ON regalos(cuenta_id, estado);
CREATE TABLE paquetes (paquete_code INTEGER, item_code INTEGER, dias INTEGER);   -- 0x3735 -> 0x2f76,0x4e3a,0x5232 (30)
CREATE TABLE cajas_premios (caja_code INTEGER, premio_code INTEGER, dias INTEGER, peso INTEGER);
CREATE TABLE cajas_contador (cuenta_id INTEGER PRIMARY KEY, abiertas INTEGER NOT NULL DEFAULT 0);
```
El alta en inventario (uid = 2 000 000 000 + código, caducidad = ahora + días; si ya existe, extender) es del módulo
de inventario: exponer `inventario_agregar(cuenta, code, dias) -> (uid, expira)`.

Al crear cuenta: insertar el paquete de bienvenida "GiftStore" visto en A y B (mismo set, 6 regalos):
0x4654, 0x2f2e, 0x4270 (caja), 0x3735 (paquete), 0x7577, 0x7575 (PROBABLE: A y B lo tienen con fecha de su
primer día; a A le falta el gift_id 0x16c8b que encaja con la caja ya aceptada).

## 11. Generadores (verificados byte a byte contra GUION)

```python
import struct
def _pad16(b): return b + bytes(-len(b) % 16)
def _s16(s):   u = s.encode('utf-16-le'); return bytes([len(u)]) + u
def _sa(s):    a = s.encode('ascii');     return bytes([len(a)]) + a

def body_1a0f_resumen(n_regalos, capacidad=100):            # VERIFICADO
    return _pad16(bytes([0, capacidad & 0xff, 0, n_regalos & 0xff]))
def body_1a0d():                                            # VERIFICADO
    return bytes(16)
def body_1a03_lista(regalos, pestana=0):                    # VERIFICADO (5, 4, 7, vacía, pestaña 1)
    """regalos: dicts gift_id, item_code, dias_rest, remitente, flag, fecha('YYYYMMDD'); máx 12 (página)"""
    if pestana != 0 or not regalos:
        return _pad16(bytes([0, pestana, 0, 0, 0, 0, 0]))
    n = len(regalos)
    out = bytes([0, 0, 0, 1, n, 0, n])
    for g in regalos:
        out += struct.pack('<IHH', g['gift_id'], g['item_code'], g['dias_rest']) + _s16(g['remitente']) \
               + bytes([g.get('flag', 0)]) + _sa(g['fecha'])
    return _pad16(out)
def body_1a05_detalle(g):                                   # VERIFICADO (1 caso)
    out = bytes([0, 0]) + struct.pack('<IHH', g['gift_id'], g['item_code'], g['dias_item']) \
          + bytes([g.get('cantidad', 1)]) + _s16(g['remitente']) + _sa(g['fecha']) \
          + _s16(g.get('mensaje', '')) + bytes(1)
    return _pad16(out)
def item_entry(uid, code, expira, dias, b1=0, tipo=2, b3=0):
    return struct.pack('<IH', uid, code) + _sa(expira) + struct.pack('<H', dias) + bytes([b1, tipo, b3])
def body_1a07_aceptado(gp, moneda2, uid, code, expira, dias, tipo=2):   # VERIFICADO (1 caso)
    return _pad16(bytes([0]) + struct.pack('<II', gp, moneda2) + item_entry(uid, code, expira, dias, 0, tipo, 0))
def body_130f_sistema(texto, nombre='**', tipo=0):          # VERIFICADO (3 avisos)
    return _pad16(bytes(7) + _s16(nombre) + bytes([tipo]) + _s16(texto))
```
Ayudas:
- `dias_rest = max(0, 90 - (ahora - creado_en).days)` (PROBABLE; el servidor parece usar la hora exacta del envío).
- `fecha = creado_en.strftime('%Y%m%d')`, `expira = (ahora + timedelta(days=dias)).strftime('%Y%m%d%H%M%S')`;
  para permanentes `'20991231235959'` y días `0xffff`.
- `uid = 2_000_000_000 + item_code`.

### Manejadores propuestos (lógica)
```
1a/0e -> 1a/0f(contar pendientes)          1a/0c -> 1a/0d
1a/02 -> 1a/03(pendientes ORDER BY gift_id DESC LIMIT 12, pestana=body[0])
1a/04 -> 1a/05(regalo)                      (si no existe: DESCONOCIDO el código de error; no responder)
1a/06 -> aceptar(gid) -> 1a/07(GP, moneda2, item)
1a/20 -> ids = body[1:1+4n]; aceptar cada uno (paquetes expandidos);
         enviar [14/05 por artículo "especial"], 14/31, 14/8b, 14/37  (módulo inventario)
         13/0f("Se enviaron %d regalo(s) directo a tu inventario." % len(ids))
         (el 1a/02 que viene pegado se contesta después con la lista ya actualizada)
13/84 -> no responder
14/24 (caja) -> 14/25 + consumir caja + INSERT regalo(remitente='Lucky Box', premio)
         + abiertas += 1; 13/0f("Caja %d de 10: te faltan %d para la caja BONUS." % (k, 10-k))
         (k = abiertas % 10, si k==0 -> caja BONUS: contenido DESCONOCIDO)
```

## 12. Lo que NO se puede confirmar
- Código de error de 1a/05/1a/07 (regalo inexistente, buzón o inventario lleno): no hay casos.
- Significado del `flag` de la lista y del `01` de 1a/05 (cantidad?).
- Paginación con más de 12 regalos (nunca hubo más de 7).
- 13/84: no tiene respuesta visible; su función es desconocida.
- Pestaña 1 de 1a/02 (¿regalos enviados?): siempre vacía.
- Que el premio de la caja vaya al buzón (indicio fuerte, no visto en directo), y el contenido/regla de la caja BONUS.
- Que 0x3735 sea un paquete de 0x2f76+0x4e3a+0x5232 se deduce del diff de 5 regalos aceptados a la vez.
- Los dos u32 de 1a/07 (GP y 2ª moneda) se apoyan en un único caso.
