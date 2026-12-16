# Protocolo de AMIGOS, MENSAJES PRIVADOS y PRIDE (Wolf Veterano)

Fuentes:
- `proxy-game-20261118-204250-GUION` (A = CuentaA01 pid 10824, B = CuentaB02 pid 5528; pid 12756 = sesión previa de CuentaB02).
- `proxy-game-20261118-165925-PARTIDA` (17:07:43: **aceptación de amistad real**; pid 18732 = CuentaA01, pid 24648 = CuentaB02).
- `work/client/Buddy2.dll` (desensamblado con capstone: tabla de despacho de `CBuddy2::OnMsg`, funciones de envío y sus cadenas de log).
- Ejemplos crudos completos: `protocolo/amigos_pride_ejemplos.json` (150 mensajes con hora, sentido, op, hex y nota).

Niveles de confianza: **VERIFICADO** = visto en la captura y/o reproducido byte a byte por el generador;
**CÓDIGO** = deducido del desensamblado de Buddy2.dll sin muestra en captura; **PROBABLE** = interpretación coherente
con la evidencia pero no comprobada; **DESCONOCIDO** = solo se puede copiar el valor observado.

Los 17 generadores de pride/búsqueda y los 5 de buddy de la sección 6 se probaron contra los bytes reales:
**23/23 idénticos** (se comprobó con un script de prueba del análisis).

---

## 0. Resumen de qué es cada cosa

| Función del juego | Dónde viaja | Observado |
|---|---|---|
| Lista de amigos, agregar, aceptar, eliminar, estado conectado | **Puerto 39704 (Buddy)**, tramas `[u16 len][u16 op]` **en claro** tras el login | lista, aceptar/agregar y estado: sí. Eliminar: solo en código |
| Solicitud de amistad y respuesta (aviso al otro) | Buddy: "túnel" 0x2020 -> 0x2021 con subcódigos P2P (0xC041 / 0xC042) | aceptar (C042): sí. Solicitud (C041): solo código (probablemente fue directo P2P por UDP) |
| Mensaje privado / susurro | Buddy: túnel 0x2020 subcódigo **0xC011** -> 0x2021 al destino | sí (3 mensajes) |
| Buscar jugador por nick (antes de agregar) | 39702 `13/1c` -> `13/1d` | sí |
| Pride (clan): crear, intro, marca, buscar, ver, solicitar, aceptar, miembros, disolver | **39702, categoría b2 = 0x17** (+ `14/84-87` para la marca) | sí, salvo invitar/expulsar/salir |
| Pride visible para los amigos | Buddy `0x3104 SET_EXTUSER` + túnel subcódigo 0xC065 | sí |

**Causa probable de "no se puede agregar" en el servidor local:** `buddy_service.py` solo atiende `0x3150`; ante
cualquier otro opcode (`0x3010`, `0x3000`, `0x2020`, `0x3104`... e incluso el keepalive `0x0000` que el cliente manda a
los pocos minutos) hace `break` y **cierra la conexión Buddy**. Además devuelve la lista `0x1012` grabada (vacía) y no
guarda nada. Pride: `local_lobby.py` responde 17/xx reproduciendo ráfagas grabadas (`responder_mapa`), sin estado.

---

## 1. Puerto 39704 – servicio Buddy (amigos y mensajes privados)

### 1.1 Encuadre
`[u16 longitud_total_LE][u16 opcode_LE][cuerpo]` (longitud incluye los 4 bytes de cabecera). Tras el handshake
(0x1000/0x1001/0x1010, ya reconstruido en `buddy_service.py`) **todo va en claro**. Cadenas: ids en ASCII de tamaño
fijo 52 B (0x34) con ceros; nicks en UTF-16LE de tamaño fijo 40 B.

### 1.2 Tabla de opcodes (despacho de `CBuddy2::OnMsg` + envíos del cliente)

| Op cliente | Op servidor | Nombre (cadena en la DLL) | Estado |
|---|---|---|---|
| 0x1000 | 0x1001 | PRECREDENTIAL (reto) | VERIFICADO (ya implementado) |
| 0x1010 | 0x1012 + 0x1011 | LOGIN: 0x1012 = **lista de amigos**, 0x1011 = resultado (6×00) | VERIFICADO |
| — | 0x1013 | lista (máx 500) – probablemente lista de silenciados (MUTE) | CÓDIGO, no visto |
| 0x0000 | — | keepalive vacío (no se responde) | VERIFICADO |
| 0x2020 | 0x2021 (al destino) | TunnelPacket / NTF_TUNNEL_PACKET (reenvío entre usuarios) | VERIFICADO |
| — | 0x2010 | NTF_SAVE_PACKET (paquetes guardados para cuando estabas desconectado) | CÓDIGO |
| 0x3000 | 0x3001 | ADD_BUDDY / RET_ADD_BUDDY | VERIFICADO |
| 0x3002 | 0x3003 | REMOVE_BUDDY / RET_REMOVE_BUDDY | CÓDIGO |
| 0x3004 | 0x3005 | GROUP_BUDDY (mover amigo de grupo) | CÓDIGO (sin formato) |
| 0x3006 | 0x3007 | RENAME_GROUP | CÓDIGO (sin formato) |
| 0x3010 | 0x3fff | SVC_USER_STATE / NTF_USER_STATE (¿está conectado?) | VERIFICADO |
| 0x3100 | 0x3101 | SET_NICK | CÓDIGO |
| 0x3102 | 0x3103 | SET_GUILD | CÓDIGO |
| 0x3104 | 0x3105 | SET_EXTUSER (datos extra: pride + marca) | VERIFICADO |
| 0x3110 | 0x3111 | SET_EXTLIST | CÓDIGO |
| 0x3150 | 0x3151 | GROUP_GETLIST (grupos de amigos) | VERIFICADO (estático) |
| 0x3152/54/56 | 0x3153/55/57 | GROUP_ADD / DEL / CHG | CÓDIGO |
| — | 0x1ffe / 0x1fff / 0x101f / 0x2031 | NTF_NOTICE / NTF_CLOSE_CONNECTION / NTF_VIP_IPPORT / RET_SMS_SEND | CÓDIGO |

### 1.3 Formatos

**Registro de amigo (180 B)** – usado en 0x1012 y 0x3001 (VERIFICADO por captura + lectura en `OnMsg`):

| Offset | Tamaño | Campo | Confianza |
|---|---|---|---|
| 0 | 52 | id de cuenta ASCII, relleno con 00 | VERIFICADO |
| 52 | 40 | nick UTF-16LE, relleno con 00 | VERIFICADO |
| 92 | 40 | segunda cadena UTF-16 (alias/memo; vacía) | CÓDIGO (lectura de 40 B), contenido DESCONOCIDO |
| 132 | 4×u32 | ceros | DESCONOCIDO |
| 148 | u16 | `1` (siempre visto 1, incluso con el amigo desconectado) – probable "amistad confirmada" | PROBABLE |
| 150 | u16 | grupo (0 Default, 1 Clan, 2 Rival; visto 2) | VERIFICADO valor / PROBABLE significado |
| 152 | 28 | ceros | — |

- **0x1012 lista de amigos**: `[u16 cantidad][cantidad × registro 180]`. Sin amigos: `0000`. Ej. (B, 182 B):
  `0100 4375656e746141303100…(52) 4300750065006e0074006100410030003100…(40) …(56 ceros) 0100 0200 …(28 ceros)`.
- **0x1011**: `000000000000` (estático).
- **0x3150 -> 0x3151 grupos** (estático, 136 B): `[u16 rtc=0][u16 n=3]` + 3 × `[u16 id][40 B nombre UTF-16][u16 id]`
  → Default(0), Clan(1), Rival(2).
- **0x3010 consulta estado**: `[52 B id]`. **0x3fff estado** (67 B): `[u16 1][52 B id][u8 estado][12×00]`;
  estado `01` = conectado (VERIFICADO); `00` = desconectado (PROBABLE, nunca visto).
- **0x3000 agregar**: `[52 B id][32×00][u16 grupo]` (86 B). VERIFICADO (los 32 B los copia la DLL de una constante de ceros).
- **0x3001 resultado**: `[u16 rtc=0][registro 180][u16 grupo]` (184 B). rtc≠0 = fallo (la DLL descarta). VERIFICADO.
- **0x3002 eliminar**: `[52 B id]`. **0x3003**: `[u16 rtc=0][52 B id]` (la DLL busca ese id y lo quita). CÓDIGO.
  Tras 0x3003 OK el cliente manda por túnel el subcódigo **0xC043** (P2P_SVC_REMOVEBUDDY) al ex-amigo. CÓDIGO.
- **0x3104 SET_EXTUSER** (16 B): `[u8 0x3d][u32 pride_id][u16 0][u16 m1][u16 m2][u16 m3][u16 m4][u8 0]`.
  Ej.: `3d 8d000000 0000 2303 2303 ab01 8a03 00` = pride 0x8d, marca 803-803-427-906. **0x3105**: `[u16 0]`.
  Inmediatamente después el cliente manda túnel 0xC065 con esos mismos 16 B a sus amigos (flag 0). VERIFICADO.
  El primer byte es el nivel. Al recibirlo, el cliente usa el u32 como número de marca (cshell+0x366cf0): el servidor
  local manda el 0xC065 de cada amigo al entrar, con su nivel y su marca.

**Túnel 0x2020 (cliente -> servidor)** – VERIFICADO + CÓDIGO (`CBuddy2::TunnelPacket`):

| Offset | Tamaño | Campo |
|---|---|---|
| 0 | u8 | flag (1 en mensajes y respuestas de amistad, 0 en C065). PROBABLE: 1 = guardar si el destino está desconectado (NTF_SAVE_PACKET) |
| 1 | u16 | subcódigo P2P |
| 3 | u16 | n = longitud de datos (máx 255) |
| 5 | n | datos |
| 5+n | u16 | cantidad de destinos (máx 650) |
| 7+n | 52×cant | ids destino ASCII |

**0x2021 (servidor -> cada destino)**: `[52 B id remitente][40 B nick remitente UTF-16][u16 subcódigo][u16 n][datos]`
(el flag y la lista de destinos NO se reenvían). VERIFICADO (4 casos, reproducido byte a byte).

**Subcódigos P2P** (de las funciones emisoras de la DLL):

| Sub | Significado | Datos | Confianza |
|---|---|---|---|
| 0xC011 | mensaje privado (P2P_SVC_SEND_MSG) | texto UTF-16 **"Remitente:mensaje"** sin L ni terminador | VERIFICADO |
| 0xC012/13/18/1A-1D/21 | otros mensajes (grupo, regalo, etc.) | — | DESCONOCIDO |
| 0xC041 | **solicitud de amistad** (P2P_SVC_ADDBUDDY) | ids/nick + mensaje UTF-16 (longitud 0x52 + 2·len) | CÓDIGO, sin muestra |
| 0xC042 | **respuesta a la solicitud** (P2P_RET_ADDBUDDY) | `[u8 acepta 1/0][u16 grupo]` p. ej. `01 0200` | VERIFICADO |
| 0xC043 | aviso de eliminación de amistad (P2P_SVC_REMOVEBUDDY) | — | CÓDIGO |
| 0xC044 | cambio de grupo (CHAGNEBAG) | — | CÓDIGO |
| 0xC061/63/65 | aviso tras SET_NICK / SET_GUILD / SET_EXTUSER | C065 = los 16 B de 0x3104 | C065 VERIFICADO |

Nota: la DLL tiene un canal P2P directo por UDP (`CCommP2P`), y usa el túnel del servidor cuando no hay ruta directa.
En la captura PARTIDA la solicitud C041 de CuentaB02 **no aparece** en el buddy: casi seguro viajó por UDP directo.
**En el servidor local hay que asumir que todo pasa por el túnel 0x2020** (si el P2P falla, la DLL cae al túnel).

---

## 2. Flujos de AMIGOS y MENSAJE PRIVADO

### 2.1 Login buddy (VERIFICADO, GUION 20:48:13)
1. Handshake 1000/1001/1010 (existente).
2. Servidor -> usuario: `0x1012` lista de amigos (desde BD), luego `0x1011` (6×00).
3. Servidor -> usuario: un `0x3fff [id amigo] 01` por **cada amigo conectado**.
4. Servidor -> **cada amigo conectado**: `0x3fff [id del que entra] 01` (mismo milisegundo).
5. Cliente: `0x3150` -> `0x3151` (estático).
6. Al cerrar la conexión: empujar `0x3fff [id] 00` a sus amigos conectados (PROBABLE, no capturado).

### 2.2 Agregar amigo (B = solicitante CuentaB02, A = CuentaA01)
1. A/B escribe un nick → 39702 `13/1c [Lu nick]+relleno` → `13/1d [00][Lu nick][La id]` (VERIFICADO; respuesta si no existe:
   DESCONOCIDO, propuesta: 16×00 o rtc≠0).
2. Solicitante → túnel `0x2020 flag=1 sub=0xC041 datos=… dest=[A]` → servidor entrega `0x2021` a A
   (o lo guarda si A está desconectado → `0x2010` al login de A; formato DESCONOCIDO). [CÓDIGO]
3. A acepta (PARTIDA 17:07:43, VERIFICADO):
   - A → `0x3010 [B]` → servidor `0x3fff [B] 01`.
   - A → `0x3000 [B][32×00][grupo=2]` → servidor `0x3001 [00 00][registro B][grupo]` y otro `0x3fff [B] 01`.
   - A → `0x2020 01 42c0 0300 010200 0100 [B]` → servidor empuja a B `0x2021 [A][nick A] 42c0 0300 010200`.
   - B (automático, 6 ms después) → `0x3000 [A][32×00][0200]` → `0x3001 [registro A]` + `0x3fff [A] 01`.
   Es decir: **la amistad la registra cada lado con su propio 0x3000**; el servidor solo guarda, responde y reenvía.
4. Rechazo: C042 con `[00][grupo]` y sin 0x3000 (CÓDIGO).

### 2.3 Eliminar amigo (CÓDIGO, sin captura)
`0x3002 [52 id]` → `0x3003 [u16 0][52 id]`; luego el cliente manda túnel C043 al otro. Propuesta: borrar la fila
(a,b) y además la (b,a) al recibir C043 o directamente en el servidor, y si el otro está conectado reenviarle el 0x2021 C043.

### 2.4 Mensaje privado (VERIFICADO, GUION 21:01)
A → `0x2020 01 11c0 2800 <"CuentaA01:hola amigo" UTF-16> 0100 <"CuentaB02" 52 B>`
→ servidor a B: `0x2021 <"CuentaA01" 52 B><"CuentaA01" UTF-16 40 B> 11c0 2800 <texto>`.
No hay acuse al emisor. Si el destino no está conectado: PROBABLE guardar (flag=1) y entregarlo con 0x2010 al login
(formato DESCONOCIDO → en local se puede simplemente descartar o reenviarlo como 0x2021 al conectarse).

---

## 3. Puerto 39702 – PRIDE (categoría b2 = 0x17)

Mensajes cifrados type3; el cuerpo va relleno con ceros a múltiplo de 16 (cuerpo vacío de respuesta = 16×00).
`[Lu x]` = `[u8 longitud en bytes][UTF-16LE]`; `[La x]` = `[u8 longitud][ASCII]`. Enteros little-endian.
Respuestas: op cliente `17/NN` → servidor `17/NN+1` salvo donde se indica.

### 3.1 Constantes y campos comunes
- **pride_id** u32 (visto 0x8d = 141). Lo asigna el servidor. VERIFICADO.
- **0x3d** (61): byte por jugador que aparece en 14/1d, 15/03, 16/05, 16/07, registros de miembros y en 3104.
  Otros jugadores muestran 0x3e → es un dato por jugador (**probable nivel/rango**). PROBABLE. Copiar el del jugador.
- **X** u32 tras 0x3d en registros de miembro: igual al campo de 14/1d (CuentaA01 = 0x04ec, CuentaB02 = 0x0ce2;
  probable experiencia/puntos). PROBABLE.
- **Marca/emblema**: cadena ASCII de 12 dígitos "803803427906" = cuatro números de 3 cifras (803, 803, 427, 906), los
  mismos que van como 4×u16 en 0x3104. VERIFICADO.
- Fechas: ASCII `YYYYMMDDhhmmss` en hora UTC del servidor (20:48 local = 01:48 UTC) o `YYYYMMDD`. VERIFICADO.
- **Coste de crear pride: 30 000** (14/1d antes: 1 000 630 → 17/01: 970 630). VERIFICADO (1 muestra).

### 3.2 Tabla de opcodes

| Cliente | Servidor | Qué hace | Cuerpo cliente | Cuerpo servidor | Conf. |
|---|---|---|---|---|---|
| 17/4e | 17/4f | login | vacío | 16×00 | VERIFICADO, estático |
| 17/30 | 17/07 | info de MI pride | `[u8 modo][u32 ?]`: modo 0/2 al login, 1 = refrescar; bytes 1-4 0 = "mío" (con basura → vacío, PROBABLE) | info (§3.3) o 16×00 si no tiene | VERIFICADO |
| 17/00 | 17/01 | **crear pride** | `[Lu nombre][Lu intro]` (ej. `08 FULL 10 FULLEROS`) | `[00][u32 id][Lu nombre][Lu líder][u8 0][Lu intro][u8 1][u32 dinero_restante]` | VERIFICADO |
| 17/00 (solo nombre) | **17/1d** | comprobar nombre (probable) | `[Lu nombre]` | 16×00 = disponible | PROBABLE |
| 17/12 | 17/13 | editar intro/aviso | `[Lu intro][Lu aviso]` (ej. `04 gg 08 \n\n\n\n`) | `[00][Lu intro]` | VERIFICADO formato / PROBABLE nombres |
| 14/86 | 14/87 | **poner marca** | `[u32 0][La marca12]` | 16×00 | VERIFICADO |
| 14/84 | 14/85 | flags del jugador | vacío | `[00][u8 f][u32 0][u8 1]`; f=1 con pride, 3 con pride+marca | PROBABLE |
| 17/14 | 17/15 + **17/19** | (entrar/registrar en pride) | `[u32 pride_id]`+basura | 17/15 = 16×00; 17/19 = `[00][u32 pride_id]` | VERIFICADO bytes / DESCONOCIDO sentido |
| 17/3e | 17/3f | ? | `[u32 pride_id][u16 0x000e]`+basura | 16×00 | DESCONOCIDO, estático |
| 17/48 | 17/49 | CADENA DE PRIDE: miembros conectados | vacío | `[0][n]` × `[La cuenta][Lu nick][orden u32]`, máx. 50, de mayor a menor | CÓDIGO (cshell+0x317920) |
| 17/46 | 17/47 | mi grado en la cadena | vacío | `[0][?][grado: 0 OFF, 1–4, 100 Bingo][conectados]` | CÓDIGO (cshell+0x317770) |
| 17/32 | — | aviso sin respuesta | `[u32 pride_id][u8 0x3d]`+basura | — | DESCONOCIDO |
| 17/1e | 17/1f | **lista de miembros** | vacío | §3.4 | VERIFICADO |
| 17/40 | 17/41 | miembros conectados (sondeo cada 30-60 s) | vacío | `[00][u8 n][La id]×n` | VERIFICADO formato / PROBABLE "conectados" |
| 17/04 | 17/05 | **buscar pride** por nombre | `[Lu texto][u8 0][u32 0x0c]` (0x0c ¿tamaño de página?) | `[00][u32 0][u8 n]` + n×`[u32 id][Lu nombre][Lu líder][Lu intro]` | VERIFICADO |
| 17/06 | 17/07 | ver pride por id | `[u32 pride_id]`+basura | info (§3.3) | VERIFICADO |
| 17/0a | 17/0b + **empuje 17/39 al líder** | **solicitar ingreso** | `[u32 pride_id][u8 1]`+basura | 17/0b = `[00][u32 id][Lu nombre]` | VERIFICADO |
| 17/10 | 17/11 | **solicitudes pendientes** (líder) | vacío | §3.4 | VERIFICADO |
| 17/0e | 17/0f **al líder y al aceptado** | **aceptar solicitud** | `[La id][Lu nick][u8 1=aceptar][u8 0x3d][u32 1]`+basura | `[00][La id][Lu nick][01][00][u32 pride_id][u8 0x3d][Lu nombre_pride]` | VERIFICADO (u8 1 = aceptar: PROBABLE; rechazo no visto) |
| 17/34 | 17/35 | info + miembros (lo pide el miembro nuevo) | `[u32 pride_id][u8 0x3d][00][08]` | §3.3 | VERIFICADO |
| 17/02 | 17/03 | **disolver pride** (líder) | vacío | `[00][u8 0x0a][La YYYYMMDD]` | PROBABLE (ver §3.5) |
| 13/1c | 13/1d | buscar jugador | `[Lu nick]`+relleno | `[00][Lu nick][La id]` | VERIFICADO |

No capturado (sin opcode conocido): **invitar** a un jugador, **expulsar** miembro, **salir** del pride, rechazar
solicitud, cambiar líder/rangos. Candidatos libres de la categoría 0x17 no vistos: 08, 0c, 16, 18, 1a, 1c, 20-2e,
36-3c, 42-46, 4a, 4c. Para conocerlos hace falta otra grabación (o desensamblar el despachador de 0x17 en wolfteam.bin).

### 3.3 Info del pride
**17/07** (VERIFICADO, reproducido byte a byte):
```
[00][u32 pride_id][Lu nombre][Lu nick_líder][u8 n_miembros][La marca][00][00][Lu intro]
[u32 0][u8 disol_min][La disol_fecha] + 68×00   -> relleno a 16 (128 B sin disolución, 144 B con ella)
```
Ej. 20:58:16: `00 8d000000 08 460055004c004c00 12 5400…3300 02 0c 383033383033343237393036 00 00 04 67006700 00000000 0a 08 3230323631313139 …`

**17/35** (respuesta a 17/34, VERIFICADO): `[00][u32 id][u8 0x3d][u32 id][Lu nombre][Lu líder][u8 n][La marca][00][00][Lu intro]`
+ 75×00 + `[u8 n]` + n×`[La id][Lu nick]` → relleno a 16 (208 B con 2 miembros).

### 3.4 Listas
Registro de **miembro** (17/1f): `[La id][Lu nick][u8 0x3d][u32 X][u32 0][u32 a][u32 b][u8 c][La última_conexión]`.
Visto: líder a=0,b=1,**c=8**; miembro a=1,b=0,**c=0** → c = rango dentro del pride (8 líder) PROBABLE; a,b DESCONOCIDOS.

Registro de **solicitante** (17/11, 17/39): `[La id][Lu nick][u8 0x3d][u32 X][u32 0][u32 1][u32 0][La fecha_solicitud][La última_conexión]`.

- **17/1f** = `[00][u8 n] + n×miembro + "WVS" 01 08 [La id_del_que_pide]` → relleno 16.
- **17/11** = `[00][u8 n] + n×solicitante + "WVS" 01 08 [La id_del_que_pide]` → relleno 16 (vacía: 32 B).
- **17/39** (empuje al líder) = `[00][01] + solicitante` → relleno 16 (sin cola WVS).
La cola `57 56 53 01 08 [La id]` aparece igual en las 5 listas: no es basura aleatoria pero su significado es
DESCONOCIDO; copiarla tal cual (el generador lo hace y coincide byte a byte).

### 3.5 Disolución (PROBABLE, evidencia indirecta)
A (líder) manda `17/02` a las 20:58:15 → `17/03 00 0a 08 "20261119"`; desde ahí 17/07 lleva `0a 08 20261119`.
No hay ningún otro mensaje 17/xx de ninguno de los dos, pero **entre 21:07:01 y 21:08:44** (≈10 min después) ambos
jugadores dejan de mostrar "FULL" en 16/05/16/07 y a las 21:09:16 `17/30` devuelve 16×00 (sin pride).
Lectura más probable: **17/02 = solicitar disolución, 0x0a = 10 minutos de espera, fecha = día de la solicitud**; el
servidor borra el pride al cumplirse el plazo **sin empujar ningún 17/xx** (o lo empuja de una forma no capturada).
Propuesta local: guardar `disolver_en = ahora + 10 min`; mientras tanto 17/07 incluye 0x0a + fecha; al vencer, borrar
pride y miembros y, a quien esté conectado, refrescar listas (15/03 / 16/05 sin clan).

### 3.6 Pride en otras pantallas (para que se vea el clan) – VERIFICADO, implementar en el lobby
- **15/03** (lista del lobby): tras el nick UTF-16 de cada jugador van `[Lu nombre_pride][La marca]` (vacío = `00`);
  el cliente lee los 12 dígitos aquí (cshell+0x224c40), así la ven todos. El u32 antes de la cuenta es el número de marca.
- **16/05 / 16/07** (sala): tras el nick van `[Lu nombre_pride][La marca]`; además el u32 que precede al nombre
  (`3d 00000000 [u32]`) vale 0x04e6 en ambos miembros de FULL y 0 sin pride (otros clanes: 0x04cf, 0x0409) → es el
  **número de la marca**: el cliente guarda la imagen por ese número (una marca nueva necesita otro); 0 = sin marca.
Esto lo genera `local_lobby.py` (no modificado aquí): `_PLIST_STATS21` / `_RINFO_*` hoy fijan "sin clan".

---

## 4. Estático vs. dependiente del estado, y empujes

**Estáticos** (bytes fijos): 0x1011, 0x3151, 0x3105 (`0000`), 17/4f, 17/15, 17/3f, 17/1d, 14/87 (16×00).
17/19 solo lleva el pride_id.

**Generados por estado**: 0x1012, 0x3001, 0x3003, 0x3fff, 0x2021, 13/1d, 14/85, 17/01, 17/03, 17/05, 17/07, 17/0b,
17/0f, 17/11, 17/13, 17/1f, 17/35, 17/39, 17/41; y 14/1d (dinero -30 000 tras crear).

**Empujes a OTRA conexión**:

| Disparador | A quién | Qué |
|---|---|---|
| login buddy de U | cada amigo conectado de U | 0x3fff [U] 01 |
| desconexión de U | cada amigo conectado | 0x3fff [U] 00 (PROBABLE) |
| 0x2020 de U | cada destino conectado | 0x2021 (remitente U) |
| 0x3000 de U con amigo F | (solo U) | 0x3001 + 0x3fff [F] estado |
| 17/0a (solicitud) | líder del pride (39702) | 17/39 |
| 17/0e (aceptar) | el aceptado (39702) | 17/0f (el mismo que recibe el líder) |
| crear/entrar/salir de pride | todos en el lobby/sala | 15/03, 16/05, 16/07 con el clan (ya los genera el lobby) |
| 0x3104 de U | (U mismo manda C065 por túnel) | el servidor solo reenvía 0x2021 |

---

## 5. Tablas SQLite propuestas

```sql
CREATE TABLE amigos (
  cuenta    TEXT NOT NULL,           -- id de cuenta (ASCII, el de la sesión buddy / login)
  amigo     TEXT NOT NULL,
  grupo     INTEGER NOT NULL DEFAULT 0,   -- 0 Default, 1 Clan, 2 Rival (u16 del 0x3000)
  creado    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (cuenta, amigo)
);                                   -- una fila por sentido: cada cliente manda su propio 0x3000
CREATE TABLE amigos_ext (            -- último 0x3104 de cada cuenta (para reenviar/consultar)
  cuenta TEXT PRIMARY KEY, ext BLOB NOT NULL);
CREATE TABLE mensajes_pendientes (   -- opcional (flag=1 y destino desconectado)
  id INTEGER PRIMARY KEY, destino TEXT NOT NULL, origen TEXT NOT NULL,
  sub INTEGER NOT NULL, datos BLOB NOT NULL, creado TEXT DEFAULT CURRENT_TIMESTAMP);

CREATE TABLE prides (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,   -- u32 pride_id (empezar en 1 o 141)
  nombre      TEXT NOT NULL UNIQUE COLLATE NOCASE,
  lider       TEXT NOT NULL,                       -- id de cuenta
  intro       TEXT NOT NULL DEFAULT '',
  aviso       TEXT NOT NULL DEFAULT '',
  marca       TEXT NOT NULL DEFAULT '',            -- 12 dígitos
  disolver_en INTEGER,                             -- epoch; NULL = activo
  disol_fecha TEXT,                                -- 'YYYYMMDD' enviado en 17/03/17/07
  creado      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE pride_miembros (
  pride_id INTEGER NOT NULL REFERENCES prides(id) ON DELETE CASCADE,
  cuenta   TEXT NOT NULL UNIQUE,                   -- un pride por jugador
  rango    INTEGER NOT NULL DEFAULT 0,             -- byte c: 8 líder, 0 miembro
  ingreso  TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (pride_id, cuenta));
CREATE TABLE pride_solicitudes (
  pride_id INTEGER NOT NULL REFERENCES prides(id) ON DELETE CASCADE,
  cuenta   TEXT NOT NULL,
  fecha    TEXT NOT NULL,                          -- 'YYYYMMDDhhmmss' UTC
  PRIMARY KEY (pride_id, cuenta));
```
El nick, nivel (0x3d), X, dinero y última conexión se leen de la tabla de cuentas existente (`cuentas_db.py`), y
el dinero se descuenta 30 000 al crear. Si la cuenta no tiene dinero suficiente: respuesta de error DESCONOCIDA (no vista).

---

## 6. Generadores Python (probados byte a byte contra la captura)

Cuerpos de 39702 sin cifrar (se envían con el `send_resp/push` existente con b2=0x17 y el b1 indicado). Buddy: trama completa.

```python
import struct
def La(s): b = s.encode('latin1'); return bytes([len(b)]) + b
def Lu(s): b = s.encode('utf-16-le'); return bytes([len(b)]) + b
def pad16(b): return b + bytes(-len(b) % 16) if b else bytes(16)
def fixa(s, n): return s.encode('latin1')[:n-1].ljust(n, b'\0')
def fixu(s, n): return s.encode('utf-16-le')[:n-2].ljust(n, b'\0')

# ---------- BUDDY 39704 ----------
def bframe(op, body=b''): return struct.pack('<HH', len(body) + 4, op) + body
def buddy_entry(fid, nick, group, flag=1):                      # 180 B
    return fixa(fid, 52) + fixu(nick, 40) + bytes(56) + struct.pack('<HH', flag, group) + bytes(28)
def b_1012_lista(amigos):                                       # [(id, nick, grupo)]   VERIFICADO
    return bframe(0x1012, struct.pack('<H', len(amigos)) + b''.join(buddy_entry(*a) for a in amigos))
def b_3fff_estado(fid, online):                                 # VERIFICADO (online); offline PROBABLE
    return bframe(0x3fff, struct.pack('<H', 1) + fixa(fid, 52) + bytes([1 if online else 0]) + bytes(12))
def b_3001_agregado(fid, nick, group, rtc=0):                   # VERIFICADO
    return bframe(0x3001, struct.pack('<H', rtc) + buddy_entry(fid, nick, group) + struct.pack('<H', group))
def b_3003_eliminado(fid, rtc=0):                               # CÓDIGO
    return bframe(0x3003, struct.pack('<H', rtc) + fixa(fid, 52))
def b_3105_ok(rtc=0): return bframe(0x3105, struct.pack('<H', rtc))   # VERIFICADO
def parse_2020(body):                                           # -> flag, sub, datos, [destinos]
    flag = body[0]; sub, n = struct.unpack_from('<HH', body, 1); data = body[5:5+n]; o = 5 + n
    cnt = struct.unpack_from('<H', body, o)[0]; o += 2
    return flag, sub, data, [body[o+52*k:o+52*k+52].split(b'\0')[0].decode('latin1') for k in range(cnt)]
def b_2021_tunel(sender_id, sender_nick, sub, data):            # VERIFICADO
    return bframe(0x2021, fixa(sender_id, 52) + fixu(sender_nick, 40) + struct.pack('<HH', sub, len(data)) + data)

# ---------- PRIDE 39702 b2=0x17 ----------
def p_17_01_creado(pid, nombre, lider, intro, dinero):          # VERIFICADO
    return pad16(b'\0' + struct.pack('<I', pid) + Lu(nombre) + Lu(lider) + b'\0' + Lu(intro) + b'\x01' + struct.pack('<I', dinero))
def p_17_07_info(pid, nombre, lider, n, marca, intro, disol_min=0, disol_fecha=''):   # VERIFICADO
    core = (b'\0' + struct.pack('<I', pid) + Lu(nombre) + Lu(lider) + bytes([n]) + La(marca)
            + b'\0\0' + Lu(intro) + bytes(4) + bytes([disol_min]) + La(disol_fecha))
    return pad16(core + bytes(68))
def p_17_07_vacio(): return bytes(16)
def p_17_05_busqueda(prides):                                   # [(id, nombre, lider, intro)] VERIFICADO
    b = b'\0' + bytes(4) + bytes([len(prides)])
    for pid, nom, lid, intro in prides: b += struct.pack('<I', pid) + Lu(nom) + Lu(lid) + Lu(intro)
    return pad16(b)
def p_17_0b_solicitud_ok(pid, nombre): return pad16(b'\0' + struct.pack('<I', pid) + Lu(nombre))
def _solicitante(uid, nick, nivel, x, fecha_sol, fecha_login):
    return La(uid) + Lu(nick) + bytes([nivel]) + struct.pack('<IIII', x, 0, 1, 0) + La(fecha_sol) + La(fecha_login)
def p_17_39_aviso_solicitud(*sol): return pad16(b'\0\x01' + _solicitante(*sol))
def p_17_11_solicitudes(lista, quien):
    return pad16(b'\0' + bytes([len(lista)]) + b''.join(_solicitante(*s) for s in lista) + b'WVS\x01\x08' + La(quien))
def _miembro(uid, nick, nivel, x, a, b, rango, fecha_login):   # líder: a=0,b=1,rango=8; miembro: a=1,b=0,rango=0
    return La(uid) + Lu(nick) + bytes([nivel]) + struct.pack('<IIII', x, 0, a, b) + bytes([rango]) + La(fecha_login)
def p_17_1f_miembros(lista, quien):
    return pad16(b'\0' + bytes([len(lista)]) + b''.join(_miembro(*m) for m in lista) + b'WVS\x01\x08' + La(quien))
def p_17_0f_aceptado(uid, nick, pid, nivel, nombre_pride):
    return pad16(b'\0' + La(uid) + Lu(nick) + b'\x01\x00' + struct.pack('<I', pid) + bytes([nivel]) + Lu(nombre_pride))
def p_17_35_info_miembros(pid, nivel, nombre, lider, marca, intro, miembros):   # miembros [(id, nick)]
    b = (b'\0' + struct.pack('<I', pid) + bytes([nivel]) + struct.pack('<I', pid) + Lu(nombre) + Lu(lider)
         + bytes([len(miembros)]) + La(marca) + b'\0\0' + Lu(intro) + bytes(75))
    return pad16(b + bytes([len(miembros)]) + b''.join(La(i) + Lu(n) for i, n in miembros))
def p_17_41_conectados(ids): return pad16(b'\0' + bytes([len(ids)]) + b''.join(La(i) for i in ids))
def p_17_03_disolucion(minutos, fecha): return pad16(b'\0' + bytes([minutos]) + La(fecha))
def p_17_13_intro(intro): return pad16(b'\0' + Lu(intro))
def p_17_19(pid): return pad16(b'\0' + struct.pack('<I', pid))
def p_13_1d_buscar(nick, uid): return pad16(b'\0' + Lu(nick) + La(uid))
def p_14_85(flags): return pad16(b'\0' + bytes([flags]) + bytes(4) + b'\x01')
# Estáticos: 17/4f, 17/15, 17/3f, 17/49, 17/1d, 14/87 -> bytes(16)
```

Parsers de peticiones del cliente (cuidado: tras el último campo útil el cliente deja **basura de pila**, no ceros;
leer siempre por longitudes):
- 17/00: `nombre = Lu@0`, `intro = Lu@siguiente` (si no hay segunda cadena → comprobación de nombre → 17/1d).
- 17/04: `texto = Lu@0`. 17/06, 17/0a, 17/14, 17/34, 17/3e: `pride_id = u32@0`.
- 17/0e: `id = La@0`, `nick = Lu@sig`, `acepta = u8@sig` (1).
- 17/12: `intro = Lu@0`, `aviso = Lu@sig`. 14/86: `marca = La@4`. 13/1c: `nick = Lu@0`.

---

## 6b. Actualización con GUION2 (`proxy-game-20261119-011826-GUION2`)

pid 20596 = CuentaA01 (A), 9012 = CuentaB02 (B); reconectan con otros pids. Implementado en `pride.py` y probado
contra estos bytes en `servidor/pruebas/test_amigos_pride.py` (75/75 OK).

**Correcciones a lo anterior**
- **17/1d es el resultado de 17/00** (comprobar y también errores): `[u8 código]` + 15×00. `00` = libre,
  **`df` = nombre repetido** (B probó "ALPHA", que existe), **`e2` = límite de creación** (va con el aviso de abajo).
  El límite se revisa ANTES que el nombre. VERIFICADO. (Errores "ya en pride" / "sin GP": no grabados → `e0`/`e1` SUPUESTOS.)
- **Límite: 1 pride cada 7 días por cuenta**, contado desde la creación (aunque el pride ya no exista). Aviso 13/0f "**":
  `Ya creaste un pride hace poco. Podras crear otro en {d} dias y {h} horas (el {dd/mm HH:MM}, hora Peru).`
  (fecha = creación + 7 días en UTC-5; d y h truncados). VERIFICADO con 3 casos.
- La 2.ª cadena de 17/00 **no es la intro**: 17/01 la devuelve, pero 17/07/17/05 muestran la intro vacía. Se guarda como `lema`.
- **Cola "WVS" de 17/11 y 17/1f**: `57 56 53 01 [u8 rol de quien pide: 08 MASTER / 04 SUB-MASTER / 00 miembro]
  [La id MASTER] [u8 n SUB-MASTER] n×[La id]`. VERIFICADO (6 variantes). (Antes la llamé "id de quien pide": era el MASTER.)
- Sin pride: **17/1f y 17/11 = 16×00**. VERIFICADO.
- Registro de miembro: el byte de rango es `08` solo para el MASTER; un SUB-MASTER sigue con `00` (el SUB solo aparece en la cola).
- 17/0e con `[u8 0]` = **rechazar** → 17/0f con `[00][00]` en lugar de `[01][00]`, al que decide y al solicitante. VERIFICADO.
- Un SUB-MASTER puede ver (17/10) y aceptar/rechazar solicitudes ("puedes aceptar y rechazar solicitudes").

- **Botones de administrar** (Aceptar, Rechazar, Ceder, Expulsar; medido en el cliente el 15/12): solo salen si el nombre
  propio (13/35) es IGUAL al nombre del MASTER del pride (17/01, 17/07). `La` = cuenta, `Lu` = apodo. El 13/35 lleva el
  nombre con su largo real, sin rellenar con espacios.

**Opcodes nuevos**

| Cliente | Servidor | Qué hace | Formato | Conf. |
|---|---|---|---|---|
| 17/20 | 17/21 (solo al que actúa) | **ceder MASTER** | `[La id nuevo]`+basura → `[00][Lu nick nuevo][u32 pride_id][01]` | VERIFICADO |
| 17/22 | 17/23 (solo al que actúa) | **expulsar** | `[La id]`+basura → `[00][La id][Lu nick][00][u32 pride_id][01][Lu nombre pride]` | VERIFICADO |
| 1a/30 | sin 1a/31: avisos 13/0f + **17/1f al que actúa** | **dar/quitar SUB-MASTER** (máx 3) | `[u8 1 dar / 0 quitar][La id]` | VERIFICADO |
| 13/30 | 13/31 (16×00) | **volver a la lista de servidores** (después el cliente reconecta 39701/39702) | vacío | VERIFICADO, no es de pride |

Avisos de 1a/30 (13/0f "**", formato `7×00 [04]"**" 00 [L][texto UTF-16]`, relleno a 16):
- al que actúa: `{id} ahora es SUB-MASTER del Pride ({n}/3).` / `{id} ya no es SUB-MASTER del Pride ({n}/3).`
- al afectado: `Ahora eres SUB-MASTER del Pride: puedes aceptar y rechazar solicitudes.` / `Ya no eres SUB-MASTER del Pride.`
Orden real: aviso al que actúa, aviso al afectado, 17/1f al que actúa.

**Empujes observados**: ceder MASTER y expulsar **no empujan nada al otro jugador** por 17/xx ni 13/0f; tras expulsar,
el servidor reenvió **16/05** (estado de sala) a los dos porque estaban en una sala (el clan desaparece de la ficha).
Después de crear/aceptar/expulsar los clientes mandan solos 17/14, 17/3e y 17/32 (17/32 lleva `[u32 id][u8 01 ó 3d]`).

**No grabado** (en `pride.py` como SUPUESTO): invitar / aceptar invitación (no hay opcode; `pride.invitar()` registra
una solicitud), salir (17/22 con el id propio = salir), textos de error de SUB-MASTER (ya es SUB, máx 3 alcanzado,
no es miembro), quién recibe 17/39 además del MASTER (se manda también a los SUB-MASTER).

## 7. Pendiente / no confirmable con esta captura
- Opcodes de **invitar**, **expulsar**, **salir del pride**, **rechazar** solicitud, cambio de rango: no aparecen.
- Error de crear pride (nombre repetido / sin dinero), error de 13/1d (nick inexistente): sin muestra.
- Formato de C041 (solicitud de amistad) y de 0x2010 (mensajes guardados): solo por código, sin bytes reales.
- 3fff con estado 0 (desconexión): no capturado.
- Significado de 0x3d, X, a/b, 0x0e de 17/3e, 17/32, 17/48, cola "WVS": DESCONOCIDOS (se copian).
- Disolución a los 10 min: inferida por tiempos, sin mensaje directo.
Para cerrar estos huecos: grabar una sesión con dos cuentas haciendo (1) enviar solicitud de amistad estando ambos
conectados, rechazar una y aceptar otra, (2) eliminar amigo, (3) mensaje a amigo desconectado y luego conectarlo,
(4) invitar a pride, expulsar, salir, (5) crear pride con nombre repetido.
