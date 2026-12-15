# Semántica del protocolo Principal (39702)

Decodificado de la captura A1 (lobby real poblado) usando el cifrado ya completo
(`type3_cipher.py`: cabecera Blowfish modificado + cuerpo AES-128 ECB clave `D‖P`).

## Cabecera (8 bytes, post-transformada)
`b0=token  b1=subtipo(opcode)  b2=categoria  b3=secuencia  b4=0  b5/b6=len/16  b7=checksum`

`b2` = **categoría** del mensaje; `b1` = subtipo. Mapa observado (servidor→cliente):

| b2 | significado | notas |
|----|-------------|-------|
| 0x13 | **registro de jugador / identidad** | p.ej. "CuentaA01" + stats (dinero, nivel) |
| 0x15 | **sala / canal** (con LISTA DE JUGADORES) | "Jugador14"/"ODIN"/"WolfVeterano" + jugadores |
| 0x14 | **listas / actualizaciones** | empujones grandes (lista completa) + updates 16B |
| 0x16 | **estados de presencia** (16B, 4×u32) | contadores por sala/jugador |
| 0x12/0x17/0x1a | control / handshake | mensajes pequeños de sesión |

Cliente→servidor: `b2=0x14 b1=0x3e` son las peticiones/latidos (16/112/1024 B);
`b2=0x13 b1=0x00` (128B) = login con token + usuario.

## Codificación de nombres
Cada nombre va con **prefijo de longitud de 1 byte**, y suele venir en DOS variantes
seguidas: ASCII y UTF-16LE.
```
[len:1][nombre ASCII (len bytes)]  [len:1][nombre UTF-16LE (len bytes = 2*n_chars)]
```
Ej.: `06 "Jugador05"  0c "k\0z\0a\0d\0o\0r\0"`  → ASCII "Jugador05" + UTF-16 "kzador".

## Registro de JUGADOR (b2=0x13 b1=0x35, 128 B)
```
+0   00 12            prefijo + len(0x12=18) del nombre
+2   54 00 68 00 ...  nombre UTF-16 "CuentaA01" (18 bytes)
+26  40 42 0f 00  x3  = 1.000.000 (×3) — dinero / GP / cash
+46  40 4b 4c 00      = 5.000.000 — otra moneda/experiencia
+107 .. enteros       IDs / nivel / rango
```
→ Modelo: **nombre + varios enteros de stats** (monedas, nivel, ids).

## SALA / CANAL (b2=0x15 b1=0x03, tamaño variable; ×44 en A1)
Contiene una cabecera de contadores y una **LISTA DE JUGADORES** presentes:
```
+0   00 00 03 01 02 08 00 00 42 ...  contadores / ids de sala
+17  05 "Jugador14"                       nombre interno (ASCII, len 5)
     ...  "ODIN" (UTF-16)             nombre visible
     ...  "WolfVeterano" (UTF-16)     servidor/grupo
+80  06 "Jugador05"  0c "kzador"(u16)    JUGADOR 1 + stats
+128 09 "CuentaA01" 12 "CuentaA01"(u16) JUGADOR 2 + stats
```
→ Una sala = metadatos + **secuencia de entradas de jugador** (nombre ASCII + nombre
UTF-16 + stats). **Así es como el servidor le dice a un cliente quién más está** — justo
lo que hace falta para que dos cuentas se vean.

## Updates de presencia (b2=0x16, 16 B = 4×u32)
Pequeños y frecuentes; contadores de estado por sala/jugador. Ejemplos:
`[512,3,0,0]`, `[256,0,0,0]`, `[768,196609,0,0]`, `[150995200,0,0,0]`
(196609=0x30001, 150995200=0x09000000 → ids/flags empaquetados). Probable "sala X
ahora tiene N jugadores" / cambios de estado.

## Roster real capturado (prueba de lobby poblado)
En A1 había estos jugadores reales conectados (de los mensajes b2=0x15/0x13):
`Jugador01, Jugador03, Jugador04, Jugador05, Jugador06, Jugador07, CuentaA01, Jugador08,
Jugador09, Jugador11, Jugador13, Jugador15, Jugador17` (+ sala "Jugador14").

**Implicación:** ya tenemos ejemplos reales de cómo se representan MUCHOS jugadores en
una sala. Para el servidor con estado (Fase B) construiremos mensajes `b2=0x15` con los
jugadores realmente conectados a nuestro servidor local.

## Patrón PETICIÓN–RESPUESTA (clave del flujo)
De la línea de tiempo intercalada de A1: el Principal es **petición→respuesta**, y la
**respuesta del servidor usa el opcode del cliente + 1** (mismo `b2`):
```
CLI b2=16 b1=00  →  SRV b2=16 b1=01 (208B)      (poll de estado)
CLI b2=14 b1=3e  →  SRV b2=14 b1=3f              (poll de lista / latido)
CLI b2=14 b1=30  →  SRV b2=14 b1=31 (624B)
CLI b2=13 b1=46  →  SRV b2=13 b1=47
CLI b2=13 b1=00  →  SRV b2=15 b1=03 + b2=13 b1=01 + b2=05 b1=0c   (login: respuesta multiple)
```
Reglas:
- La mayoría: `resp_b1 = req_b1 + 1`, mismo `b2`.
- El login (`b2=13 b1=00`) dispara una **ráfaga** de varios mensajes (no 1:1).
- El cliente **pipelinea** (manda una ráfaga de ~60 `b2=14 b1=3e` de golpe y el servidor
  devuelve la lista de salas repartida en ~60 respuestas `b2=14 b1=3f`).

**Por qué fallaban los intentos previos:** respondíamos siempre lo mismo (un ACK genérico) o
mandábamos empujones no solicitados; el cliente espera **la respuesta concreta de CADA
petición** y, si no llega (o llega algo que no pidió), abandona el lobby.

## REPLAY vs SERVIDOR REAL (importante)
Todo lo anterior **reproduce la grabación** (los 13 jugadores capturados). Para mostrar al
jugador REAL (solo tú, o tú + otra cuenta) hay que **GENERAR** los mensajes de lobby desde el
estado real de conectados (no reproducir). Eso = reconstruir cada campo de los mensajes
`b2=0x15`/`b2=0x13` lo bastante bien como para que el cliente los acepte, e **inyectar el nombre
real** del cliente (que viene en su login `b2=13 b1=00`). Es el núcleo del emulador de servidor
y es trabajo iterativo de ingeniería inversa.

## Captura D1 (segunda cuenta "CuentaB02" + crear sala)
Segunda captura de referencia (cuenta distinta a CuentaA01), con el usuario creando una sala.
Hallazgos:

- **Login (b2=13 b1=00):** tras `50 03 20` + token de 32 hex (CONSTANTE, no por cuenta) +
  nombre con prefijo de longitud. En D1 el usuario = **"CuentaB02"** (parser validado).
- **CREAR SALA:** el cliente manda **`b2=16 b1=0c`** con el **nombre de la sala en UTF-16**
  (visto: `"Trabajemos en equipo!"`). Acompañan `b2=14 b1=38` (config de sala, binario:
  mapa/modo/cupo) y `b2=13 b1=26` (el creador, con su nombre).
- **Anti-cheat:** `b2=16 b1=70` (112B) = el cliente **reporta una lista de archivos**
  (`Desinstalar.exe, Uninstall.exe, WolfVeterano.exe, ...`). Hay que responderlo "ok".
- **Dentro de la sala:** `b2=12 b1=02` (len 0) repetido = latido in-room.
- **Entradas de jugador** traen **nombre + clan** (ej.: `Jugador16`/`IBnet`,
  `Jugador02`, `Jugador12`/`ALPHA`, `Kaenji`).
- Jugadores reales en D1: `Jugador02, Jugador10, Jugador12, CuentaB02, Jugador16`.

> Dos capturas (A1=CuentaA01 13 jugadores, D1=CuentaB02 5 jugadores) permiten DIFERENCIAR lo
> por-cuenta (nombre, token de sesion, stats) de lo estructural (constante), base para GENERAR.

## ESPECIFICACION DE GENERACION: mensaje de sala/canal (b2=15)
Blueprint para GENERAR el lobby (no reproducir). Confirmado con A1 (3 entradas) y D1 (5).

```
b2=15 b1=03:
  cabecera (17 bytes):
     +0  00 00
     +2  [COUNT]        numero de entradas (A1=3, D1=5)
     +3  01
     +4  [2 bytes]      metadatos de canal/sala (varia)
     +6  00 00
     +8  [byte]         (A1=0x42, D1=0x3d...)
     +9  00 00 00 00
     +13 [3d xx 00 00]  id/flags
     +16 00
  entradas (COUNT):
     [Lascii][nombre ASCII (Lascii bytes)]
     [Lutf16][UTF-16: nombre propio (si no hay clan) o nombre de CLAN (si lo hay)]
     [stats ~ ceros + enteros]   (ej. '...38 08 00 00 3d 00 00 00...'; jugador sin
                                  actividad = casi todo ceros, como CuentaB02 en D1)
```

Para una SALA con UN SOLO jugador (tu): cabecera con COUNT=1 + una entrada
`[L][tu_nombre][2L][tu_nombre UTF-16][ceros]`. Clave AES per-mensaje se deriva de la
cabecera (ver type3_cipher), asi que basta construir el cuerpo y cifrar con encrypt_message.

> Esto permite generar el jugador real. Falta ensamblar el FLUJO completo (login -> canal ->
> lista con tu jugador -> responder polls) en un servidor con estado, e manejar crear sala
> (b2=16 b1=0c). Es el siguiente build.

## ESTRUCTURA de la LISTA DE SALAS (b2=16 b1=01) — mapeada A1 vs D1
Es el mensaje que el cliente MUESTRA como lista de salas (respuesta al poll b2=16 b1=00).
```
cabecera (6 bytes):  00 00 00 [COUNT] 00 00     (COUNT = nº de salas; A1=3, D1=2)
por sala:
   [namelen:1]                   longitud en bytes del nombre UTF-16
   [nombre UTF-16 (namelen B)]   p.ej. 'a1 00'='¡' + 'Hazlo o te mueres!'
   [bloque de campos: 25 bytes]  FIJO. Incluye max/actual jugadores, estado, mapa, modo, nº.
cuerpo rellenado a multiplo de 16 (AES).
```
Bloque de campos de ejemplo (sala "Espera 1/2", de A1):
`01 00 07 02 00 00 00 05 58 02 64 00 02 00 c0 00 02 01 00 00 00 42 00 01 00`
(los bytes `02 01` = max=2 / actual=1 → "1/2"). Para GENERAR una sala valida: cabecera con
COUNT=1 + `[namelen][nombre UTF-16]` + este bloque de 25 bytes. Lista vacia = `00 00 00 00 00 00`.

## Pendiente de afinar
- Offsets exactos de cada stat entero del jugador (nivel/rango/clan).
- Significado preciso de los contadores de sala (cupo, modo, mapa).
- Formato de "crear sala" / "unir sala" (peticiones cliente `b2=0x14 b1=0x3e` de 112/1024 B).
- Semántica fina de los updates b2=0x16.
