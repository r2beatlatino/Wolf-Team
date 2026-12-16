# Protocolo de INVENTARIO, EQUIPO, TIENDA, COMPRAS y PAQUETES (servidor principal 39702)

Fuente principal: `proxy-game-20261118-204250-GUION` (A = CuentaA01 pid 10824 / 12756; B = CuentaB02 pid 5528).
Comparado con los logins de las 22 capturas `proxy-game-2026111*` (26 logins de las 2 cuentas).
Ejemplos crudos y catálogo completo: `protocolo/inventario_tienda_ejemplos.json`.
Regalos (1a/xx) y cajas "Caja N de 10" están documentados en `protocolo/regalos.md` (otro análisis); aquí solo se
resume lo que toca al inventario.

Convenciones
- "cuerpo" = body descifrado (sin cabecera de 8 B). Enteros **little-endian**. Offsets en decimal desde el byte 0 del cuerpo.
- El servidor rellena con **0x00** hasta múltiplo de 16. El **cliente rellena con basura** (restos de pila): los bytes
  después del final real de la estructura NO significan nada (ej. `ee93db6e` al final de 14/22, `e50100000000` en 14/14).
- `[L]ASCII` = 1 byte de longitud + texto. `[L]UTF16` = 1 byte con la longitud **en bytes** + UTF-16LE.
- Respuesta = opcode + 1 (14/30 → 14/31, etc.).
- **VERIFICADO** = el generador de la sección 9 reproduce byte a byte TODOS los mensajes reales de ese tipo
  (prueba: 2251 mensajes de servidor de 23 capturas, 0 fallos). **PROBABLE** = coherente en varias observaciones pero
  sin prueba directa. **DESCONOCIDO** = no se puede saber con lo grabado (se copia el valor visto).

---

## 0. Conceptos clave (lo más importante)

1. **Clave de artículo ("uid") = 2 000 000 000 + código** (`0x77359400 + code`). VERIFICADO en todos los artículos de
   14/31, 14/33, 14/14, 14/35, 14/37, 14/05, 14/6a, 14/22. Ej.: código `0x0c06` → `06 a0 35 77` (0x7735a006).
   Consecuencia: **no hay número de serie único por copia**; un jugador tiene como mucho UNA entrada por código.
   Las listas de equipo guardan esta clave (0 = ranura vacía).
2. **Caducidad** = texto ASCII `YYYYMMDDhhmmss` en hora del servidor (= hora local de la captura **+5 h**, UTC).
   Comprar/recibir con N días → `ahora_utc + N días` (VERIFICADO: 21:07:22 local, 30 días → `20261219020722`).
   Permanente → `20991231235959`.
3. **Monedas** (¡ojo, corrige la hipótesis inicial!): las compras **NO** descuentan el 5 000 000 de 13/35 off 46
   / 16/33 off 13. Ese valor no cambió nunca (ni con 4 compras ni con partidas). Las compras descuentan otra moneda
   (`saldo`, 990 100 → 814 350) y suman un 3 % del precio a una tercera (`millaje`). Ver §5.
4. **Dos inventarios**: lista "general" 14/31 (armas, ropa, cajas, consumibles; códigos < 30000) y lista "personaje"
   14/37 (+ ranuras 14/35) para códigos ≥ 30000 (0x7534…0x7577). Una compra de un código ≥ 30000 actualiza ambas.
5. **Equipar no toca el inventario**: 14/31 no cambia al equipar. El equipo vive en 4 "sets" (14/33 servidor → cliente,
   14/14 cliente → servidor con el estado COMPLETO).

---

## 1. Tabla de opcodes del dominio

| Petición (C→S) | Respuesta / empuje (S→C) | Qué es | Estado |
|---|---|---|---|
| 14/30 (vacío) | 14/31 + 14/8b | inventario general | depende del jugador |
| 14/32 (vacío) | 14/33 | 4 sets de equipo | depende |
| 14/14 (sets) | 14/15 (16 ceros) | guardar equipo (estado completo) | guardar en BD |
| 14/36 (vacío) | 14/37 | lista "personaje" (códigos ≥ 30000) | depende |
| 14/34 (vacío) | 14/35 | ranuras de personaje con estado activo | depende |
| 14/38 (ranuras) | 14/39 (**cuerpo de 0 bytes**) | registrar ranuras de personaje | guardar / ignorar |
| 14/3a (idx, estado) | 14/3b (16 ceros) | activar una ranura de personaje | guardar en BD |
| 14/3e ×64 (códigos) | 14/3f ×79 | precios de tienda (login) | **ESTÁTICO** |
| 14/04 (compra) | 14/05, 14/31, 14/8b, 14/37, 14/35 | COMPRAR | generar |
| 14/1c (vacío) | 14/1d | saldo de monedas | depende |
| 14/6a (clic) | 14/6b (eco) | equipar/probar en la UI, por clic | eco (sin estado) |
| 14/22, 14/24 | 14/23, 14/25 + 13/0f | abrir caja 0x4270 | ver regalos.md §8 |
| 14/82 (vacío) | 14/83 | ¿tiene caja? | casi estático |
| 14/40 (vacío) | 14/41 `0000000000100000…` | ? (login) | ESTÁTICO |
| 14/5a (vacío) | 14/5b 16 ceros | ? (login) | ESTÁTICO |
| 14/18 (vacío) | 14/19 | artículos que acaban de caducar (sección 15) | generar |
| 14/56 (vacío) | 14/57 `00 36276727 …` | ? (constante en todas) | ESTÁTICO |
| 14/2c (vacío) | 14/2d `00 31750000` (0x7531) | ? (constante A y B) | ESTÁTICO |
| 14/7c (vacío) | 14/7d `00 01 …` | ? (constante A y B) | ESTÁTICO |
| 1a/20, 1a/06 | 14/05, 14/31, 14/8b, 14/37 / 1a/07 | aceptar regalos → entran al inventario | ver regalos.md |
| — | 13/0f nombre "**" | aviso de sistema ("Se enviaron N regalo(s)…", "Caja 3 de 10…") | generar |

Fuera de este dominio (vistos en la misma ventana): 13/26→13/27 (perfil por nombre; el cliente lo pide tras cada
compra), 15/1e, 16/xx (lobby), 14/84-87 (A, código "803803427906", no es inventario), 14/50/51 y 14/54/55 (LARGA,
tabla de recompensas por días, no analizada), 14/70-79 (en partida).

### Secuencias reales

Login (B, 20:46:53):
```
C 13/34 14/5a 13/56 14/82        S 13/35 14/5b 13/57 14/83
C 13/4c 14/40                    S 13/4d 14/41
C 14/30                          S 14/31 (29 items) 14/8b
C 14/3e ×64                      S 14/3f ×79   (catálogo, idéntico siempre)
C 14/32                          S 14/33
C 14/14 (solo set 0) 14/36       S 14/15 14/37
C 14/34                          S 14/35
C 14/38 13/2a 13/2c 13/26        S 14/39(vacío) 13/2b 13/2d 13/27
C 16/70 16/ac 14/56 14/18 1a/0e 1a/0c   S 16/ad 14/57 14/19 1a/0f 1a/0d
```
(A no manda 14/14 al entrar; B sí, en todas las capturas.)

Compra (B, 21:07:20):
```
C 14/04 060c 1e00 00 01 b45f0000 …
S 14/05  (item nuevo + monedas nuevas)
S 14/31  (inventario completo, ya con el item)
S 14/8b  (16 ceros)
S 14/37  (lista personaje completa)
S 14/35  (ranuras personaje completas)
C 13/26 (su nombre) + 14/1c      S 13/27 + 14/1d (monedas nuevas)
```

Equipar y guardar (B, 21:05:42–21:07:02): 24× `14/6a`→`14/6b` (uno por clic), luego al cerrar la ventana:
```
C 14/14 (4 sets completos) + 14/38 (ranuras 4 y 5)   S 14/15 + 14/39(vacío)
C 14/3a 05 01                                        S 14/3b
C 14/1c 14/7c 14/2c                                  S 14/1d 14/7d 14/2d
```

---

## 2. Inventario general: 14/30 → 14/31 (+14/8b)

Petición 14/30: cuerpo vacío (0 B). Se pide al login y cada vez que se abre el inventario.
Respuesta 14/31 también se EMPUJA sin petición tras comprar y tras aceptar regalos. Siempre va seguida de 14/8b
(16 ceros, VERIFICADO 15/15).

Cuerpo 14/31:

| Off | Tam | Campo | Confianza |
|---|---|---|---|
| 0 | 1 | 00 resultado | VERIFICADO |
| 1 | 1 | N = nº de items (u8; máx. visto 38) | VERIFICADO |
| 2 | var | N entradas de longitud variable | VERIFICADO |

Entrada (33 B si tiene fecha; 19 B si la fecha está vacía):

| Off rel | Tam | Campo | Ejemplo | Confianza |
|---|---|---|---|---|
| 0 | 4 | uid = 2e9 + code | `06a03577` | VERIFICADO |
| 4 | 2 | code u16 | `060c` = 0x0c06 | VERIFICADO |
| 6 | 8 | ceros | siempre 0 en 37 listas | VERIFICADO (valor); significado DESCONOCIDO |
| 14 | 1+n | caducidad `[L]ASCII` (`0e` + 14 car.) o `00` (vacía) | `0e "20261219020722"` | VERIFICADO |
| +0 | 2 | **días de la compra** (1/7/30) o **cantidad** (consumibles) | `1e00` | VERIFICADO (valor), PROBABLE (semántica) |
| +2 | 1 | 00 | — | VERIFICADO (valor) |
| +3 | 1 | flag: 1 solo en 0x2742…0x274b (artículos "base" de toda cuenta) | `01` | VERIFICADO (valor); significado DESCONOCIDO |

Casos vistos del par (caducidad, u16):
- temporal: `20261219020722`, 30 (comprado/recibido con 30 días);
- permanente: `20991231235959`, 1;
- consumible por cantidad: A tiene la caja 0x4270 con caducidad **vacía** (`00`) y u16 = **3** (3 cajas);
  B compró 0x45f0 (opciones del catálogo 1 o 10 unidades) → `20991231235959`, 1.

Orden: orden de adquisición, con el bloque 0x2742…0x2750 siempre al final (PROBABLE). Al consumir/borrar un item se
quita de la lista (la caja 0x4270 de B desapareció tras abrirla).

Diferencias reales observadas en B (14/31 sucesivos):
```
20:46 inicial 29 items
21:05:34 +0x3e91 (1 d) +0x3e8d (1 d)                      aceptar 2 regalos (1a/20)
21:05:37 +0x4654 (7) +0x2f2e (7) +0x2f76 +0x4e3a +0x5232 (30)  aceptar 5 regalos (0x3735 = paquete → 3 items)
21:07:20 +0x0c06 (30)  −0x4270 (caja abierta)               compra 1
21:07:39 +0x0c08 (30)                                        compra 2
21:07:48 (sin cambio; el item 0x7544 va a la lista 14/37)    compra 3
21:07:59 +0x45f0 (2099, 1)                                   compra 4
```
Al equipar NO cambió ningún byte de 14/31.

Kit inicial de una cuenta nueva (A, sin compras, 19 items, igual en 13 logins de A):
`0x03e9 0x07d1 0x0bb9 0x2329` (permanentes, 1), `0x4270` (caja, fecha vacía, 3), `0x2742…0x274b` (permanentes, flag 1),
`0x274d 0x274e 0x274f 0x2750` (permanentes, flag 0). Lista 14/37: `0x7535, 0x7536` permanentes (ffff).

---

## 3. Equipo: 14/32 → 14/33 y 14/14 (guardar)

Hay 4 sets (pestañas de equipo). Cada set (88 B de datos):

| Off rel | Tam | Campo | Confianza |
|---|---|---|---|
| 0 | 5×3 | 3 ranuras de ARMA: `uid u32 + u8` (el u8 siempre 0) | VERIFICADO (formato) |
| 15 | 4×17 | 17 ranuras de ROPA/accesorio: `uid u32` (0 = vacía) | VERIFICADO (formato) |
| 83 | 4 | uid de 0x07d1 (siempre; ¿"lobo"/personaje base?) | VERIFICADO (valor) |
| 87 | 1 | 0x0a en el set 0 del servidor; 0x0a en los 4 sets que manda el cliente; 0 en sets 1-3 del servidor | DESCONOCIDO → guardar lo que mande el cliente |

Armas vistas: ranura 1 = principal (0x0bb9, 0x0c07, 0x0bee, 0x1d52), ranura 2 = secundaria (0x1d52, 0x0c07),
ranura 3 = 0x03e9 siempre (¿cuchillo?) — PROBABLE. Ropa: códigos 0x2329…0x5232.
Qué ranura de ropa es cuál lo decide el CLIENTE (el servidor solo guarda los 88 bytes).

**14/33** (S→C, 368 B):
```
00 | NN=04 | 4 × ( set_idx u8 | 00 u8 | 88 B del set )   + relleno
```
(el byte `00` tras set_idx solo existe en 14/33; VERIFICADO 26/26).

**14/14** (C→S, guardar):
```
NN | NN × ( set_idx u8 | 88 B del set )   + basura de relleno
```
NN = 1 al login (B reenvía solo el set 0) y 4 al cerrar la ventana de equipo. Respuesta 14/15 = 16 ceros.
El servidor debe guardar los sets recibidos y devolverlos en el próximo 14/33 (en el online no hubo re-login de B para
comprobarlo, PROBABLE).

Ejemplo (B, set 0 antes/después de equipar; códigos):
```
antes : armas [0x0c07, 0, 0x03e9]  ropa [0,0,0x2f02,0,0x2afc,0,…]                          ch 0x07d1, 0a
después: armas [0x0c07, 0, 0x03e9] ropa [0,0,0x2f76,0,0x2afc,0x3e91,0x4654,0x4e3a,0x5232,0…] ch 0x07d1, 0a
set 1: [0x0bee,0x1d52,0x03e9]  set 2: [0x1d52,0,0x03e9] ropa [0x2333,0x233f]  set 3: [0x1d52,0x0c07,0x03e9] ropa [0x2333,0x233f]
```
Lo que "cambia al equipar" = el uid en la ranura del set (14/14/14/33). Nada más.

### 14/6a → 14/6b (clic de equipar/probar en la UI)
Petición (16 B): `b0 b1 b2 | uid u32 | code u16 | basura`. Respuesta: `00 00 00 | uid | code` (eco). VERIFICADO 24/24.
- b0: 00 = arma (b1 = nº de set 0-3), 01 = ropa (b1 = 0), 02 = item de personaje (≥ 30000). PROBABLE.
- b2: posición/categoría (05, 07, 08, 09, 0b, 0c ropa; 01, 03, 04, 0x10 armas). DESCONOCIDO.
No hace falta guardar nada: el estado definitivo llega en 14/14.

---

## 4. Lista "personaje": 14/36 → 14/37, 14/34 → 14/35, 14/38, 14/3a

**14/37** (S→C):

| Off | Tam | Campo | Confianza |
|---|---|---|---|
| 0 | 1 | 00 | VERIFICADO |
| 1 | 4 | u32 = 1 (siempre) | VERIFICADO (valor) |
| 5 | 4 | N | VERIFICADO |
| 9 | 25×N | `uid u32, code u16, [0e]caducidad, u16 días (0xffff = permanente), u16 0` | VERIFICADO |

**14/35** (S→C): `00 | capacidad=0x0c (12) | N | N × 39 B`

| Off rel | Tam | Campo | Confianza |
|---|---|---|---|
| 0 | 1 | idx de ranura (1..N, orden de adquisición) | VERIFICADO |
| 1 | 1 | estado: 0 inactivo, 1 activo, 2 activo (otro tipo) | PROBABLE |
| 2 | 4 | uid | VERIFICADO |
| 6 | 1 | 00 | VERIFICADO (valor) |
| 7 | 4 | uid2: = uid en los items del kit/compra antigua (0x7534-0x7536); 0 en los añadidos hoy | DESCONOCIDO |
| 11 | 28 | ceros | VERIFICADO (valor) |

Cada item nuevo de 14/37 obtiene automáticamente una ranura nueva (compra de 0x7544 → ranura 6 sin que el cliente
pidiera nada). PROBABLE.

**14/38** (C→S): `N | N × 38 B (idx u8, uid u32, 01, uid2 u32, 28 ceros)`. Al login el cliente reenvía las ranuras;
tras recibir 0x7577/0x7575 mandó `02 | 04 uid(7577) 01 0 | 05 uid(7575) 01 0`. Respuesta 14/39 con **cuerpo vacío**
(0 B). El servidor puede ignorarlo (las ranuras ya existen). PROBABLE.

**14/3a** (C→S): `idx u8, estado u8` (`05 01`). Respuesta 14/3b = 16 ceros. Efecto observado en el 14/35 siguiente:
la ranura 5 pasa a estado 1 y la ranura 3 (que tenía estado 1) pasa a 0; la de estado 2 no cambia.
→ "activar la ranura idx con ese estado y quitárselo a la que lo tenía". PROBABLE (1 caso).

---

## 5. Monedas: 14/1c → 14/1d, y dónde están en 13/35 y 16/33

**14/1d** (32 B), VERIFICADO 16/16:

| Off | Tam | Campo (nombre propuesto) | Valores vistos | Confianza |
|---|---|---|---|---|
| 0 | 1 | 00 resultado | | VERIFICADO |
| 1 | 4 | **gp** — sube al jugar partidas; el clan costó 30 000 de aquí (regalos.md) | 1 000 000 → 1 001 519 | PROBABLE |
| 5 | 4 | **millaje** — sube exactamente `int(precio×0.03)` en cada compra | 1 000 297 → 1 001 032 → 1 005 382 → 1 005 562 → 1 005 569 | VERIFICADO |
| 9 | 4 | **saldo** — se DESCUENTA el precio de cada compra | 990 100 → 965 600 → 820 600 → 814 600 → 814 350 | VERIFICADO |
| 13 | 4 | exp? — sube al jugar (0 → 3298 / 1260) | | PROBABLE |
| 17 | 4 | 0 | | DESCONOCIDO |
| 21 | 4 | 5 000 000 constante | | VERIFICADO (valor), significado DESCONOCIDO |
| 25 | 4 | 0x3d = 61 constante | | DESCONOCIDO |

Comprobación de las 4 compras de B: 24 500 / 145 000 / 6 000 / 250 restados de `saldo` y 735 / 4 350 / 180 / 7
sumados a `millaje`, exactamente los precios y bonus del catálogo.

Mismos campos en otros mensajes (para que el servidor local los mantenga coherentes):
- **13/35** (perfil propio al login): `00 | [L]UTF16 nombre | 6 ceros | gp | millaje | saldo | 0 | exp | 5 000 000 | 00 | 3d000000 …`.
  Con nombre de 9 letras (L = 18) los offsets son: gp 26, millaje 30, **saldo 34**, exp 42, 5 000 000 **46**.
  Ambas cuentas tienen 9 letras: con otro largo de nombre los offsets se desplazan (PROBABLE).
- **16/33** (fin de partida): `00 | gp u32 (off 1) | 0 (5) | exp (9) | 5 000 000 (13) | 3d …`.
- **14/05** y **1a/07**: ver §6 / regalos.md.

Historia: B tenía 1 000 000/1 000 000/1 000 000 el 17/11 y el 18/11 por la mañana; entre 10:43 y 12:30 del 18/11
pasó a millaje 1 000 297 y saldo 990 100 = una compra de 9 900 que dio 11 items con la misma caducidad
`20261218162043` (ver §7, paquetes).

---

## 6. Compra: 14/04 → 14/05 (+14/31, 14/8b, 14/37, 14/35)

**14/04** (C→S, 32 B):

| Off | Tam | Campo | Ejemplos (las 4 compras) | Confianza |
|---|---|---|---|---|
| 0 | 2 | code | 0x0c06, 0x0c08, 0x7544, 0x45f0 | VERIFICADO |
| 2 | 2 | días/cantidad de la opción elegida | 30, 30, 30, 1 | VERIFICADO (coinciden con el catálogo) |
| 4 | 1 | 00 (¿índice de opción? siempre 0) | | DESCONOCIDO |
| 5 | 1 | moneda = 01 (igual que el byte moneda del catálogo) | | PROBABLE |
| 6 | 4 | precio u32 | 24 500, 145 000, 6 000, 250 | VERIFICADO |
| 10 | 4 | 0, salvo 0x4b (=75) en la compra de 0x45f0 | | DESCONOCIDO (¿basura? 75 = bonus de la otra opción de 0x45f0) |
| 14.. | | relleno | | — |

El servidor debe validar `code` + `días` contra el catálogo (el precio lo manda el cliente; no fiarse).

**14/05** (S→C, 48 B), VERIFICADO 6/6:

| Off | Tam | Campo | Confianza |
|---|---|---|---|
| 0 | 1 | 00 resultado | VERIFICADO (solo éxitos vistos) |
| 1 | 2 | 00 00 | VERIFICADO (valor) |
| 3 | 4 | **millaje** NUEVO | VERIFICADO |
| 7 | 4 | gp (sin cambio) | VERIFICADO |
| 11 | 4 | **saldo** NUEVO | VERIFICADO |
| 15 | 4 | uid del item | VERIFICADO |
| 19 | 2 | code | VERIFICADO |
| 21 | 15 | `[0e]` caducidad = ahora_utc + días (o 20991231235959) | VERIFICADO |
| 36 | 2 | días (0x1e) / cantidad (1) / 0xffff (items ≥ 30000 permanentes) | VERIFICADO |
| 38 | 1 | 00 | VERIFICADO (valor) |
| 39 | 1 | 02 en compras y en 1a/07; 00 en los 14/05 que acompañan a 1a/20 | VERIFICADO (valor); ¿"origen"? PROBABLE |
| 40 | 1 | 01 solo en 0x45f0 (consumible por cantidad), 0 en el resto | PROBABLE |

Ejemplo (compra 0x0c06, 30 días, 24 500):
```
C 14/04  060c 1e00 00 01 b45f0000 00000000 …
S 14/05  00 0000 48460f00 2f480f00 e0bb0e00 06a03577 060c 0e"20261219020722" 1e00 00 02 00 + ceros
```
Después el servidor empuja 14/31 (lista completa con el nuevo item), 14/8b, 14/37 y 14/35 (aunque el item sea < 30000),
en el mismo paquete TCP. Si el item es ≥ 30000 (0x7544) va a 14/37 + una ranura nueva en 14/35 y NO a 14/31.

**Errores** (saldo insuficiente, ya lo tiene, inventario lleno): **no hay ningún caso grabado** → el byte 0 de 14/05
es casi seguro el código de resultado, pero los valores son DESCONOCIDOS. Propuesta segura: si falla, contestar 14/05
con resultado ≠ 0 (p. ej. 1) sin item, y además un aviso 13/0f "**" con el motivo; probar con el cliente real qué muestra.

**Comprar algo que ya tiene**: no grabado. Como el uid es único por código, el servidor online tiene que fusionar
(probablemente extender la caducidad / sumar cantidad). DESCONOCIDO → propuesta: `expira = max(expira, ahora) + días`,
cantidad += n.

---

## 7. Paquetes (una compra/regalo que da varios items)

- **Visto en directo** (regalo, 21:05:37): aceptar el regalo con código **0x3735** NO añade 0x3735; añade
  **0x2f76, 0x4e3a, 0x5232** con 30 días y la misma caducidad. El 13/0f cuenta "5 regalo(s)" (regalos, no items).
- **Deducido** (compra fuera de captura, 18/11 ~11:20 local): saldo −9 900, millaje +297 y aparecen a la vez 11 items con
  caducidad idéntica `20261218162043`: `0x0c07 0x1d52 0x0bee 0x233f 0x272b 0x2afc 0x2f02 0x2330 0x2333 0x2335` (lista
  general, 30 días) + `0x7534` (lista personaje, 30 días). En el catálogo, solo **0x36e9** y **0x3708** cuestan 9 900 / 30 días
  → uno de los dos es ese paquete (PROBABLE). La caja 0x4270 de B vino de un regalo (LARGA), no del paquete.
- El catálogo no incluye 0x3735 (los paquetes regalados no están a la venta). Los códigos 0x36b1…0x37xx parecen la
  zona de paquetes/sets (PROBABLE).
- **Formato de la respuesta a la compra de un paquete: NO grabado.** Lo razonable (PROBABLE, por analogía con 1a/20):
  un 14/05 por item resultante (o solo del primero), luego 14/31/14/8b/14/37/14/35 con todo, y saldo descontado una vez.
- El **contenido** de cada paquete no viaja por red: hay que sacarlo de los datos del cliente (archivos de items) o
  definirlo a mano en una tabla `paquetes`. Contenidos conocidos: 0x3735 → {0x2f76, 0x4e3a, 0x5232} 30 d;
  (0x36e9 ó 0x3708) → los 11 items de arriba, 30 d.

---

## 8. Catálogo de tienda: 14/3e → 14/3f (ESTÁTICO)

**14/3e** (C→S) ×64 al login: `8 ceros | count u16 | count × code u16 | basura`. 6 mensajes con 500/500/500/500/500/48
códigos (2 548 códigos distintos) y 58 con count 0. La lista de códigos es la misma en los 26 logins.

**14/3f** (S→C) ×79: `00 00000000 10 000000 | N u8 (off 9) | N entradas | ceros`. Las primeras 9 B son constantes
(iguales al "ACK" `0000000000100000…`). El servidor responde, en orden, 1 mensaje vacío por cada 14/3e vacío y
3-5 trozos (≤ 3 952 B de cuerpo) por cada 14/3e de 500 códigos, devolviendo solo los códigos que están a la venta
(2 256 de 2 548), en el mismo orden pedido.

Entrada: `code u16 | 0x81 u8 | 0 u32 | n u8 | n × (moneda u8, precio u32, bonus u32, días u16)`
- moneda = 01 siempre; bonus = `int(precio × 0.03)` en las 4 914 opciones (VERIFICADO); días ∈ {1, 7, 30, 90} o
  cantidades {10, 50, 100} en consumibles.
- Ej.: `060c 81 00000000 01 | 01 b45f0000 df020000 1e00` = 0x0c06: 24 500 por 30 días (bonus 735).

**Las 79 respuestas son byte-idénticas en 26 logins de 2 cuentas a lo largo de 2 días** → el servidor local puede
reproducirlas tal cual (están en el JSON, `catalogo_login.respuestas_14_3f_hex`) y usar `catalogo_decodificado`
para validar compras.

---

## 9. Qué es estático y qué hay que generar

| Mensaje | Estático (copiar grabación) | Generar desde la BD |
|---|---|---|
| 14/3f ×79 | **todo** | — |
| 14/41, 14/5b, 14/19, 14/57, 14/2d, 14/7d, 14/15, 14/3b, 14/8b, 14/39 (vacío), 14/6b (eco) | todo | (14/6b = eco de la petición) |
| 14/83 | `00 01 70420000` si tiene la caja 0x4270; 16 ceros si no (B el 17/11) | PROBABLE |
| 14/31 | formato | lista de items |
| 14/33 | formato | 4 sets guardados |
| 14/37, 14/35 | formato, u32 = 1, capacidad 12 | items ≥ 30000 y sus ranuras/estado |
| 14/1d, 13/35 (monedas) | 5 000 000 y 0x3d | gp, millaje, saldo, exp |
| 14/05 | bytes fijos 0/02 | item + monedas |
| 13/0f "**" | nombre y formato | texto |

---

## 10. Propuesta SQLite (archivo nuevo, p. ej. `inventario_db.py`; NO tocar cuentas_db.py)

```sql
-- un registro por (cuenta, code): el uid es 2e9+code, no hay duplicados posibles
CREATE TABLE inv_items (
  cuenta_id    INTEGER NOT NULL,
  code         INTEGER NOT NULL,                -- u16
  lista        TEXT    NOT NULL DEFAULT 'general', -- 'general' (14/31) | 'personaje' (14/37, code >= 30000)
  expira       TEXT    NOT NULL DEFAULT '20991231235959', -- '' para consumibles sin fecha (caja de A)
  dias         INTEGER NOT NULL DEFAULT 1,      -- u16 de la entrada: días de la compra, cantidad o 0xffff
  es_cantidad  INTEGER NOT NULL DEFAULT 0,      -- consumible por unidades (byte 40 de 14/05)
  flag         INTEGER NOT NULL DEFAULT 0,      -- último byte de 14/31 (1 en 0x2742..0x274b)
  orden        INTEGER NOT NULL,                -- orden de aparición en 14/31
  adquirido_en TEXT    NOT NULL,
  PRIMARY KEY (cuenta_id, code)
);
CREATE TABLE inv_sets (                          -- los 88 bytes tal cual llegan en 14/14
  cuenta_id INTEGER NOT NULL, set_idx INTEGER NOT NULL, datos BLOB NOT NULL,
  PRIMARY KEY (cuenta_id, set_idx)
);
CREATE TABLE inv_ranuras (                       -- 14/35
  cuenta_id INTEGER NOT NULL, idx INTEGER NOT NULL, code INTEGER NOT NULL,
  estado INTEGER NOT NULL DEFAULT 0, code2 INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (cuenta_id, idx)
);
CREATE TABLE monedas (
  cuenta_id INTEGER PRIMARY KEY,
  gp INTEGER NOT NULL DEFAULT 1000000, millaje INTEGER NOT NULL DEFAULT 1000000,
  saldo INTEGER NOT NULL DEFAULT 1000000, exp INTEGER NOT NULL DEFAULT 0,
  campo17 INTEGER NOT NULL DEFAULT 0, cinco_m INTEGER NOT NULL DEFAULT 5000000, x3d INTEGER NOT NULL DEFAULT 61
);
CREATE TABLE catalogo (code INTEGER PRIMARY KEY, flag INTEGER, opciones TEXT);  -- JSON [(moneda,precio,dias)], cargado del JSON
CREATE TABLE paquetes (paquete_code INTEGER, item_code INTEGER, dias INTEGER);   -- 0x3735 -> 0x2f76,0x4e3a,0x5232 (30)
CREATE TABLE compras_log (id INTEGER PRIMARY KEY, cuenta_id INTEGER, code INTEGER, dias INTEGER,
  precio INTEGER, cuando TEXT, resultado INTEGER);
```
Si 13/35 ya se genera desde cuentas_db, que lea las monedas de esta tabla (o al revés) para que 13/35, 14/1d, 14/05 y
16/33 digan lo mismo.

Alta de cuenta nueva = kit de A (§2) + sets de A (14/33 de A: los 4 sets con armas `[0x0bb9, 0, 0x03e9]`, ropa vacía,
`0x07d1`, último byte 0x0a en el set 0) + 14/37 `0x7535, 0x7536` y ranuras `(1, estado 2, 0x7535, 0x7535)`,
`(2, estado 1, 0x7536, 0x7536)` + monedas 1 000 000/1 000 000/1 000 000/0/0/5 000 000/61.

### Lógica de manejadores
```
14/30 -> 14/31(items 'general' ORDER BY orden) + 14/8b
14/32 -> 14/33(sets)              14/14 -> guardar sets recibidos (n = body[0]) -> 14/15
14/36 -> 14/37(items 'personaje') 14/34 -> 14/35(ranuras)     14/38 -> 14/39 (b'')
14/3a -> ranura idx: estado=e; otra con estado e -> 0; -> 14/3b
14/1c -> 14/1d(monedas)           14/6a -> 14/6b(eco)
14/3e -> reproducir los 79 14/3f grabados (en el mismo orden, 1+ por petición; ver §8)
14/04 -> c = parse; opción = catálogo[c.code] con días == c.dias; si no existe o saldo < precio -> error (DESCONOCIDO)
         saldo -= precio; millaje += int(precio*0.03)
         items = paquetes[c.code] or [(c.code, c.dias)]
         por cada item: inv_agregar (nuevo: expira = ahora_utc + días; ya existe: extender — DESCONOCIDO)
         -> 14/05(último/cada item) + 14/31 + 14/8b + 14/37 + 14/35  (mismo envío)
```

---

## 11. Generadores (VERIFICADOS byte a byte: 2 251 mensajes de servidor de 23 capturas, 0 fallos)

Los cuerpos se cifran después con `type3_cipher.encrypt_message(b0, b1, b2, seq, cuerpo)` como el resto del servidor.

```python
import struct
BASE = 2_000_000_000
PERM = '20991231235959'
def pad16(b): return b + bytes((-len(b)) % 16)
def key(code): return BASE + code

# 14/31  (VERIFICADO 37/37)  items: (code, expira 'YYYYMMDDhhmmss' o '', dias_o_cant, flag)
def item31(code, fecha, dias, flag=0):
    f = fecha.encode('ascii')
    return struct.pack('<IH', key(code), code) + bytes(8) + bytes([len(f)]) + f + struct.pack('<HBB', dias, 0, flag)
def build_14_31(items):
    return pad16(bytes([0, len(items)]) + b''.join(item31(*i) for i in items))

# 14/37  (VERIFICADO 32/32)  items: (code, expira, dias o 0xffff)
def item37(code, fecha, dias):
    f = fecha.encode('ascii')
    return struct.pack('<IH', key(code), code) + bytes([len(f)]) + f + struct.pack('<HH', dias, 0)
def build_14_37(items):
    return pad16(b'\x00' + struct.pack('<II', 1, len(items)) + b''.join(item37(*i) for i in items))

# 14/35  (VERIFICADO 30/30)  entries: (idx, estado, code, code2 o 0)
def build_14_35(entries, capacidad=12):
    out = bytes([0, capacidad, len(entries)])
    for idx, st, code, code2 in entries:
        out += bytes([idx, st]) + struct.pack('<IBI', key(code), 0, key(code2) if code2 else 0) + bytes(28)
    return pad16(out)

# sets de equipo (88 B)  s = dict(w=[(code,u8)]*3, c=[code]*17, ch=code, last=u8)
def set_bytes(s):
    k = lambda c: key(c) if c else 0
    b = b''.join(struct.pack('<IB', k(c), u) for c, u in s['w'])
    b += struct.pack('<17I', *[k(c) for c in s['c']])
    return b + struct.pack('<IB', k(s['ch']), s['last'])
def parse_set(b):
    f = lambda v: v - BASE if v else 0
    w = [(f(struct.unpack_from('<I', b, 5 * i)[0]), b[5 * i + 4]) for i in range(3)]
    c = [f(v) for v in struct.unpack_from('<17I', b, 15)]
    ch, last = struct.unpack_from('<IB', b, 83)
    return dict(w=w, c=c, ch=f(ch), last=last)
def build_14_33(sets_raw):          # (VERIFICADO 26/26) sets_raw: [(idx, 88 bytes)] -> guardar los bytes crudos de 14/14
    return pad16(bytes([0, len(sets_raw)]) + b''.join(bytes([i, 0]) + raw for i, raw in sets_raw))
def parse_14_14(body):              # (VERIFICADO 9/9) -> [(idx, 88 bytes crudos)]
    return [(body[1 + 89 * i], body[2 + 89 * i: 1 + 89 * (i + 1)]) for i in range(body[0])]

# 14/1d  (VERIFICADO 16/16)
def build_14_1d(m):
    return pad16(b'\x00' + struct.pack('<7I', m['gp'], m['millaje'], m['saldo'], m['exp'],
                                       m['campo17'], m['cinco_m'], m['x3d']))

# 14/04 (cliente) y 14/05  (14/05 VERIFICADO 6/6)
def parse_14_04(body):
    code, dias, b4, moneda, precio = struct.unpack_from('<HHBBI', body, 0)
    return dict(code=code, dias=dias, b4=b4, moneda=moneda, precio=precio)
def build_14_05(m, code, expira, dias, origen=2, es_cantidad=0, resultado=0):
    f = expira.encode('ascii')
    item = struct.pack('<IH', key(code), code) + bytes([len(f)]) + f + struct.pack('<HBBB', dias, 0, origen, es_cantidad)
    return pad16(bytes([resultado, 0, 0]) + struct.pack('<III', m['millaje'], m['gp'], m['saldo']) + item)

# 14/6b  (VERIFICADO 24/24)
def build_14_6b(req): return pad16(b'\x00\x00\x00' + req[3:9])

# 14/3f  (VERIFICADO 2054/2054 trozos)  entries: (code, [(moneda, precio, dias)], flag=0x81)
def build_14_3f(entries):
    out = bytes(5) + b'\x10\x00\x00\x00' + bytes([len(entries)])
    for code, opciones, flag in entries:
        out += struct.pack('<HBIB', code, flag, 0, len(opciones))
        for moneda, precio, dias in opciones:
            out += struct.pack('<BIIH', moneda, precio, int(precio * 0.03), dias)
    return pad16(out)

# 13/0f aviso de sistema con nombre "**"  (VERIFICADO 8/8)
def build_13_0f_sistema(texto, nombre='**', color=bytes(7)):
    n = nombre.encode('utf-16-le'); t = texto.encode('utf-16-le')
    return pad16(color + bytes([len(n)]) + n + bytes([0, len(t)]) + t)

def expira_en(dias):                # caducidad como la pone el servidor online (UTC)
    import datetime
    return (datetime.datetime.utcnow() + datetime.timedelta(days=dias)).strftime('%Y%m%d%H%M%S')
```
(En la prueba, `build_14_33` se comprobó con sets reconstruidos desde `parse_set`; con los bytes crudos de 14/14 es
idéntico porque el set ocupa los mismos 88 B en ambos mensajes.)

---

## 12. Lo que NO se puede confirmar con lo grabado

- Códigos de error de 14/05 (sin saldo, ya lo tiene, inventario lleno, código inexistente): ningún caso.
- Qué pasa al comprar un código que ya se tiene (extender / sumar / error).
- Respuesta exacta a la compra de un paquete (solo se vio el regalo-paquete 0x3735 y una compra-paquete fuera de captura).
- Significado de: 8 ceros en la entrada de 14/31, byte flag de 0x2742..0x274b, byte final 0x0a de los sets, uid2 de
  14/35, estado 2 de 14/35, byte 39 (`02`) y 40 de 14/05, bytes b0/b2 de 14/6a, campo 0x4b de la 4.ª compra,
  campos 17/21/25 de 14/1d (0 / 5 000 000 / 61).
- Que `gp` sea la moneda de partidas y `exp` la experiencia (nombres por comportamiento, no confirmados).
- Que el servidor deba devolver en 14/33 exactamente lo último guardado con 14/14 (B no volvió a entrar en GUION).
- Si hay otra moneda de compra: todas las opciones del catálogo usan moneda 01.
- Si el cliente oculta items caducados comparando la fecha con su reloj (el servidor online usa UTC).
- Los opcodes 14/40, 14/5a, 14/18, 14/56, 14/7c (respuestas constantes): función desconocida; basta con copiarlas.

---

## 13. Actualización con GUION2 (`proxy-game-20261119-011826-GUION2`, A = 20596, B = 9012)

Verificado reproduciendo **todas** las peticiones 14/xx de A (100) y B (145) de GUION2, en orden, incluidos los
relogins: las 245 respuestas que genera `inventario.py` son **iguales byte a byte** a las reales
(prueba: `servidor/pruebas/test_inventario.py`, sección 7). Esto corrige lo siguiente de las secciones anteriores:

1. **Moneda 4 = WC** (lo que aquí se llamaba `millaje`, 13/35 off 30, 14/1d off 5). Las 4 compras de GUION2 son con
   moneda 4 (`14/04 … 00 04 <precio>`): A compra 0x4c91 "Wolf Special Ability" (50 000), B compra el paquete 0x37b8
   (50 000) y dos veces el arma 0x0c09 "SZ-550 GL" (24 500 cada vez). El WC baja **exactamente** el precio y
   **no hay bonus del 3 %** (ese bonus solo existe al pagar con Cash = moneda 1 = `saldo`). VERIFICADO.
   Ningún artículo de moneda 4 está en el catálogo 14/3f (todo el 14/3f es moneda 1, igual que en GUION): el precio en WC
   lo pone el cliente (datos del juego). No apareció ningún catálogo nuevo ni otra petición de precios.
2. **Respuesta a una compra con WC = idéntica a la de Cash**: `14/05` + `14/31` + `14/8b` + `14/37` + `14/35` en el mismo
   envío, y luego el cliente pide `14/1c` (B además `13/26`). Sin mensajes extra. VERIFICADO (4 casos).
3. **Comprar lo que ya se tiene** (0x0c09 dos veces con WC): se acepta y **se extiende**:
   caducidad = caducidad anterior + días (`20261219062858` → `20270118062858`) y el u16 de días = suma (30 → **60**).
   Mismo comportamiento con 0x272b, que ya tenía y venía dentro del paquete 0x37b8 (`20261218162043` 30 →
   `20270117162043` 60). VERIFICADO. (Si ya hubiera caducado: SUPUESTO ahora + días.)
4. **Compra de PAQUETE**: el real manda **un solo 14/05 con el código y el uid del paquete** (0x37b8, uid 0x7735cbb8,
   caducidad ahora + 30, días 30), y en el 14/31 aparecen los artículos del contenido (0x0c36, 0x177e, 0x276e, 0x276c,
   0x2af9, 0x2f75 nuevos; 0x272b extendido); el código del paquete no aparece en 14/31. VERIFICADO. Antes el local
   mandaba un 14/05 por artículo (11 en el Majestic Package) y el cliente contestaba **cada uno** con 14/1c (+13/26):
   11 ráfagas seguidas (`launcher-session-20261119-000035`, 00:36:52).
5. **Errores**: en GUION2 **no hay ningún 14/04 fallido**: las compras imposibles (carísima con Cash, más WC del que hay)
   el propio cliente no las envía. Comprar un arma que ya se tiene NO es error (punto 3). El código de error de 14/05
   sigue sin conocerse; ningún aviso 13/0f "**" relacionado con compras.
6. **Cajas**: B abrió la caja 0x45f0 (consumible comprado en GUION, `grupo caja`):
   `14/23 = 00 | uid | premio 0x7d23 | 07 | 7×00 | 00 | c8000000`, `14/25 = 00 | uid | 0000 | 7d23 | 07`,
   aviso "Caja 1 de 10: te faltan 9 para la caja BONUS.".
   - el byte 7 de 14/23 / byte 9 de 14/25 son los **días del premio** (0x3e91 = 1, 0x7d23 = 7). PROBABLE-alto.
   - el byte 15 es **cuántas cajas de ESE tipo** se abrieron antes (0x4270: 2 → "Caja 3"; 0x45f0: 0 → "Caja 1"):
     el contador es **por tipo de caja**. VERIFICADO con 2 casos.
   - el u32 del offset 16 depende de la caja: 600 (0x4270), 200 (0x45f0). DESCONOCIDO, se copia.
   - el premio **va al buzón** como regalo de "Lucky Box": el 0x3e91 de la caja de GUION aparece en el 1a/03 de B
     con remitente "Lucky Box", y 1a/0f de B pasa de 1 a 2 regalos tras abrir la 0x45f0. VERIFICADO.
   - la caja abierta desaparece del 14/31 siguiente.
7. **14/83** = `00 01 <código de la primera caja del inventario>`: A `00017042` (0x4270), B `0001f045` (0x45f0),
   B después de abrirla: 16 ceros. VERIFICADO.
8. **14/58 → 14/59**: 16 ceros (10/10). Se pide junto a 14/82 y 1a/0e al volver al lobby.
9. Otros mensajes nuevos que NO son de inventario: `1a/30` (nombrar sub-master del pride, avisos 13/0f "**"),
   `14/84 → 14/85` (`0001000000000100…`) y el empuje `14/4d` (lista de 7 uids con `ffff`, byte 1 = 01/00) coinciden con
   las acciones de pride: quedan para `pride.py`.

### Wolf Special Ability (0x4C91) y la congelación del cliente local
El real (A, 01:25:49) y el local (B, `launcher-session-20261119-000035` 00:39:08) mandan para 0x4c91 **la misma
estructura**: `14/05 000000 <WC> <gp> <Cash> 91e03577 914c 0e<caducidad> 1e00 00 02 00` + 14/31 + 14/8b + 14/37 + 14/35.
0x4c91 es un artículo normal de la lista general (30 días, sin cantidad, sin ranura) y A luego lo equipó con 14/6a
(`01 00 08 …`) y 14/14 (ranura de ropa 5). Diferencias del local en ese momento:
- el 14/31 local llevaba la caja 0x4270 con **cantidad 65 533** (error ya corregido en hito-29b);
- el **13/27** del local era 32 ceros, y el real responde `00 01 000000 b8 00… 1f 00…` (byte 1 = 01, byte 5 = 0xb8, byte 14 = 0x1f);
  el cliente pide 13/26 + 14/1c justo después de cada compra, y con 13/27 en cero el byte 1 = 0 podría ser "no
  encontrado". Esto es de `local_lobby.py` (no lo toqué);
- tras la compra, el cliente local repitió `15/1e 03` 4 veces sin pasar a `15/20`, mientras que el real tras `15/1e 03`
  manda `15/20` + `14/30` (también fuera de inventario).
La compra en sí ya no tiene ninguna diferencia con el real en los bytes de inventario.

## 14. Actualización con ROPA2 (`proxy-game-20261120-013606-ROPA2`, cuenta A, 20/11)

### 14/3a = [ranura del personaje ROJO] [ranura del personaje AZUL]  (corrige la sección 4)
Lo manda el cliente **al salir del inventario** (no al cerrar la ventana) y solo si cambió algo.
Respuesta: SOLO `14/3b` con 16 ceros. VERIFICADO con 3 grabaciones:
- GUION `05 01` → 14/35 real: ranura 5 roja (1), ranura 1 azul (2), la ranura 3 pierde el rojo.
- ROPA2 `02 05`, `02 03`, `02 05` → 14/35 real (01:43:22): `0 1 0 0 2` (Red Basic rojo, Tomita azul, Blue Basic sin color).
- Local: `08 07` = Ates rojo, Barut azul (antes se leía "ranura 8, color 7": de ahí los estados 6/7 que el juego no acepta).
El estado de 14/35 es bit 1 = rojo, bit 2 = azul. **La ropa no se toca**: la ranura 3 perdió el color y conservó su ropa.

### 14/38: la ropa del personaje
Cada entrada de 38 B = `idx | uid | 01 | 8 × u32` (uid de cada pieza: 3 cabeza, 3 torso, 2 piernas; la primera es el
propio personaje si no lleva casco). El servidor la guarda tal cual y la devuelve en los 28 B finales de 14/35.

### 14/1a → 14/1b: USAR un artículo (nuevo)
`C 14/1a` = `uid u32 | código u16 | 4×00 | [L u8][nombre UTF-16]` (L = 0 si no lleva nombre).
`S 14/1b` bien = `00 | gp | saldo | puntos | campo17 | dinero (u32) | nivel u8 | uid | 00 00 | código u16 | 4×00 |
[L][nombre] | millaje u32`, relleno a 16. Mal = `20` + ceros, con aviso 13/0f "**". VERIFICADO byte a byte:
- 0x271d Reset Win / Lose (48 B); 0x271b Change Call Sign con nombre (64 B).
- Nombre ocupado: `20…` + "Ese nombre ya lo usa otro jugador. Elige otro. No se gasto el item."
- Nombre cambiado: "Tu nuevo nombre es X. Tu usuario para entrar no cambia. Proximo cambio en 15 dias."
- No hay 14/31 después: el juego quita el artículo solo. El nombre nuevo es un apodo; la cuenta no cambia.
SUPUESTO: 0x271c Reset Kill/Death y 0x272a (otro Reset Win/Lose) igual; aviso antes de los 15 días no grabado.

### Otros mensajes nuevos de ROPA2 (sin programar)
`12/14 → 12/15` (16 ceros), `13/52 → 13/53` (`01 e903…` → `000000 bea20d00 01 e903…`), `16/08` y `16/86` (sala).

## 15. Revisión completa del inventario (15/12)

| Mensaje | Formato | De dónde sale | Estado |
|---|---|---|---|
| 16/05 y 16/07, bloque de equipo | 16 × u16 (piezas 2..16 del set 0 y un 0) + personaje rojo + personaje azul; cada uno `[n][n × u16]` = código, aspecto y ropa | 32 de 32 iguales a las grabaciones | ✅ |
| 16/07 a toda la sala tras 14/14, 14/38 y 14/3a | el registro del que cambió, también para él | GUION 21:07:01, PERFILES 02:59:04 | ✅ |
| 14/18 → 14/19 | `00 [n] + n × [uid u32][código u16]`: lo caducado, que ya no vuelve en 14/31 | PERFILES, MODOS3, GRABADOR | ✅ |
| 14/28 → 14/29 | gasta 1 de cada consumible **antes** de contestar (10 → 9 → 8…), una vez por partida | 12 de 12 | ✅ |
| 14/74 → 14/75 | `00 00 00 [código u16]` (bytes 4-5 de la petición) | 6 de 6 | ✅ |
| 14/1e → 14/1f | `[uid]` → `00`: descartar | cliente; nunca grabado | 🟡 |
| 14/31, 8 bytes tras el código | 4 × u16: mejora puesta en cada casilla (0 = ninguna) | cliente; en las grabaciones nadie tenía mejoras | 🟡 |
| 14/0c → 14/0d | poner mejora: `[uid][casilla 0-3][u16]` → `00 [gold][cash][uid][casilla]` | cliente; nunca grabado | 🟡 |
| 14/0e → 14/0f | quitar mejora: `[uid][casilla]` → `00 [uid][casilla]` | cliente; nunca grabado | 🟡 |
| 14/20 → 14/21 | kit, las 4 mejoras de golpe: `[uid][4 × u16][uid kit][código kit]` → `00 [uid][caducidad][días][uid kit][kits que quedan]` | cliente; nunca grabado | 🟡 |
| 14/4a → 14/4b | carrito: `[?][n] + n × [código][días][0][moneda][precio u32][u32][paquete u32][k][k × 5 bytes]` | cliente; nunca grabado | 🟡 |
| 14/08 | revender: se contesta error `FA` + texto 331, sin cobrar | sin datos del real | ❌ |
| 14/2c → 14/2d | ONE A DAY, la oferta: vacío → `00 [código u16][ms que quedan u32][unidades en Gold u32][unidades en Cash u32]` | cliente; el real siempre contestó agotada (30001, ceros) | 🟡 |
| 14/2a → 14/2b | ONE A DAY, comprar: `[código u16][1 Gold / 2 Cash][precio u32][0 u32]` → `00 [gold u32][cash u32][uid][código][caducidad][días u16][0][origen][es cantidad]` | cliente; nunca grabado | 🟡 |
| 14/42, 14/44, 14/4e, 14/64, 14/6c, 14/72, 14/7e | nadie los envió en las grabaciones ni en local | sin datos del real | ⬜ |

Errores: primer byte `FA` + u16 = número de texto del propio juego.

ONE A DAY: `oneadayshop.dat` (registros de 16 B: código, desde, hasta, día del mes; sorteo sobre 10000) dice qué puede salir
cada día y `shopdata.dat` a qué precio (+338 Gold, +342 Cash). `extraer_datos.py` lo saca a `oferta_del_dia.json` (no va al
repo; sin él la pestaña sale agotada, como en el Veterano). SUPUESTOS en `inventario.py`: 30 días por compra
(`OFERTA_DIAS`) y 20 unidades al día de cada opción para todo el servidor (`OFERTA_UNIDADES`).

Mejoras de armas (mira, láser, silenciador…): 185 armas admiten 4. `extraer_datos.py` saca la tabla del juego de cada uno
(`mejoras_armas.json`, no va al repo). Se pagan con Gold y el precio depende de los días del arma: más de 60, más de 30, más
de 7, más de 1, o menos. Quitarlas no devuelve Gold. Suben los WP del arma.

**Kit de mejora (Full up kit, 10020).** El juego pide su precio, pero el real nunca lo contesta: sin precio no aparece en la
tienda. Lo vendemos nosotros, en Cash, con los precios de `servidor/tienda_propia.json`. El juego guarda los precios en
`IP_KSG.dat` con la versión (u32 en el byte 5 de 14/3f y de 14/41) y solo los vuelve a pedir si cambia: por eso la versión
sale del contenido de ese archivo. El botón TIENDA del aviso solo abre la tienda (EX ITEM), sin decir al
servidor qué se busca; para comprarlo directamente está `!kit 1`, `!kit 3` o `!kit 5` en el chat.

EX-Items que aplica el servidor al acabar la partida (porcentajes de la descripción del juego): GP Plus 30 %, GP Plusx2 60 %,
Gold Plus 30 %, Plus Combo 30 % de los dos, Plus Combo Ultimate 100 %, Power User Ticket y Power Plus Combo 50 %.
Penalty Zero: abandonar no cuenta como derrota. Los de efecto dentro de la partida (reaparición, invulnerabilidad, lobos)
los aplica el propio juego. SUPUESTO.
