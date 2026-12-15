# Parser de recepción de Broker — análisis estático

**Notación**: todas las direcciones como `Wolfteam.bin+RVA`. RVA = dirección − 0x610000 (base del exe desempaquetado `work/runtime-modules/Wolfteam-unpacked.exe`). En runtime la base **varía por ASLR**; resolver con `dump_module.module_base(pid,'Wolfteam.bin')` (vistas 0x410000 y 0x610000).

## 1. Pseudocódigo del parser (con instrucciones de respaldo)

### Lector de cabecera — `Wolfteam.bin+0x0FA920`
```
Wolfteam.bin+0x0FA930  mov eax,[ebp+0x14]          ; arg4 -> [ebp-0x18]
Wolfteam.bin+0x0FA93D  mov eax,[ecx+4]             ; estado del lector
Wolfteam.bin+0x0FA944  cmp eax,-1 ; je -> return 0 ; si no hay socket valido, falla
Wolfteam.bin+0x0FA95E  mov edi,[esi]               ; edi = handle/socket del lector
Wolfteam.bin+0x0FA96D  mov [ebp-0x1c],0x10         ; pide leer 0x10 (16) bytes
Wolfteam.bin+0x0FA975  call <WS2_32/mswsock recv>  ; (abs 0x7729b4a0, fuera del modulo)
Wolfteam.bin+0x0FA97A  mov [esi],eax               ; guarda bytes leidos/estado
Wolfteam.bin+0x0FA9C6  mov eax,[ebp-0x10]          ; dword @ (buf+4)
Wolfteam.bin+0x0FA9C9  mov cx, [ebp-0x12]          ; word  @ (buf+2)
Wolfteam.bin+0x0FA9D0  mov [ebx],eax               ; *arg3 = dword@+4
Wolfteam.bin+0x0FA9D2  mov [edx],cx                ; *arg4 = word @+2
```
Pseudocódigo:
```
bool leer_cabecera(socket_rdr, out dword_hi, out word_lo):
    si rdr.estado == -1: return false
    buf[0..16) = recv(rdr.socket, 16)       # lee hasta 16 bytes
    rdr.estado = bytes_leidos
    *dword_hi = u32_le(buf + 4)             # campo dword
    *word_lo  = u16_le(buf + 2)             # campo word
    return true
```

### Bucle de recepción — `Wolfteam.bin+0x0C5B60`
```
mientras leer_cabecera(...) == true:
    longitud = ...                          # [ebp-0x101c]
    si longitud != 0:
        conn.leer_payload(buf_payload, longitud)   # conn.vtable+0x18 (Wolfteam.bin+0x0C5BF1 llama [conn.vtable+0x18])
        encolar(conn.ring_recv, cabecera_y_payload)  # Wolfteam.bin+0x0031E0
```

### Encolar en ring — `Wolfteam.bin+0x0031E0`
```
Wolfteam.bin+0x00320E  imul eax, write_idx, 0x1014 ; indexa ranura (0x1014 bytes)
Wolfteam.bin+0x003219  mov [ring+4], write_idx+1   ; avanza indice de escritura
Wolfteam.bin+0x003229  call memcpy(ranura, msg, msg[0x1000])   ; copia payload
...                    copia campos +0x1000/+0x1008/+0x100c/+0x1010 (cabecera)
```

### Desencolar + descifrar — `Wolfteam.bin+0x0D4800` → `+0x0DE740`
La cabecera de 8 bytes = `word[ranura+0x1000] || dword[ranura+0x100c] || word[ranura+0x1010]`,
se descifra con el gestor **tipo 2** (`+0x0DE7F9: push 2; call +0x0C7040` → `+0x009AA0`) y se valida
`b0 == (b1^b2^b3^b4^b5^b6^b7) ^ 0x4C`.

## 2. Estructura del marco (OBSERVADO / LEÍDO / HIPÓTESIS)

- **Secuencia OBSERVADA de 8 intercambios** por tamaño: `C24, S24, C8, S40, C24, S88, C8, S40`. **OBSERVADO** (consistente en 9 capturas; se repite igual en reconexión). ESTO **NO** demuestra los límites internos de mensaje: es el patrón de los **envíos TCP capturados por el proxy**, no un encuadre derivado del código. Los tamaños no provienen de constantes fijas en el parser.
- **La longitud la determina el lector, no es fija**: `Wolfteam.bin+0x0C5B95` inicializa la longitud a `0x1000` (buffer máximo) y el lector `+0x0FA920` lee **cantidad variable**. Por tanto el protocolo SÍ usa un mecanismo de longitud (probablemente en la envoltura/cabecera que lee el lector); **no es que no haya longitud** (ver §4). `LEÍDO`.
- **¿S88 es uno o varios mensajes? NO DEMOSTRADO.** Un envío TCP de 88 bytes puede contener uno o varios mensajes de protocolo. Sin descifrar la(s) cabecera(s) no se puede afirmar.
- **Orden de bytes**: palabras Blowfish little-endian. **MEDIDO** (emulación 20/20).
- **Cabecera cifrada de 8 bytes**; cobertura del checksum = los 8 bytes (`b0 = XOR(b1..b7) ^ 0x4C`). **LEÍDO**.
- **Posición exacta de la cabecera dentro de cada mensaje**: HIPÓTESIS (primeros 8 bytes). No confirmada. **Bytes sin explicar**: el resto del payload, el mapeo exacto de los 16 bytes que lee `+0x0FA920` a los campos `+0x1000/+0x100c/+0x1010`, y si cada envío TCP es un mensaje o varios.

## 3. ¿Qué hace `parser.py` exactamente?
`parser.py` **NO reconstruye el stream TCP ni identifica límites por campos del protocolo**. Lee los registros `data` del proxy (cada registro = un `send()` capturado) y **comprueba que coinciden con el patrón OBSERVADO** de tamaños. Es decir: impone los tamaños de las capturas y verifica consistencia. **No prueba** los límites internos de mensaje. Resultado:
```
A1/A2/B1/C1 y todas -> patron OBSERVADO consistente; BrokerKey2 -> 2 repeticiones
```
Expone `candidate_header(msg)` (primeros 8 bytes, HIPÓTESIS) para cuando haya contexto.

## 4. Independencia de fragmentación TCP vs límites internos
- Que el patrón sea consistente entre sesiones sugiere que los envíos están alineados a mensajes, pero **no lo demuestra**: dependería de que el servidor haga un `send()` por mensaje, no de un encuadre que yo haya decodificado.
- **Prueba pendiente**: reconstruir el stream completo por dirección y re-fragmentarlo de otra forma; el parser actual **no podría** recuperar los límites (porque depende del troceo del proxy). Eso evidenciaría la dependencia de los paquetes TCP. Mientras no haya un parser que derive límites de campos del protocolo, los límites internos quedan **sin demostrar**.
- **No afirmo que el protocolo no tenga longitud.** Lo correcto: **no se identificó un prefijo de longitud EN CLARO** en los primeros bytes (están cifrados). La longitud probablemente existe en la envoltura/cabecera que lee `+0x0FA920` (lee cantidad variable). Distinto de "el protocolo no tiene longitud".

## 5. Hipótesis clave IP+puerto (NO demostrada)
`Wolfteam.bin+0x0D25F0` arma una clave de 8 bytes a partir de sus parámetros: `word(func(param2)) || dword(param1) || word(param2)` (func en `+0x20C4C4`, un thunk a WS2_32, candidato `ntohs`). `Wolfteam.bin+0x0D8B80` guarda IP (dword) y puerto (word) de la conexión. **HIPÓTESIS**: la clave tipo-2 = f(IP, puerto). No está demostrado que el stream de Broker use esa clave (las pruebas dieron negativo, posiblemente por la posición de cabecera no confirmada o por sobreescritura del contexto global). **No presuponer** que un contexto funcione entre sesiones hasta probarlo.

## 5. ¿Hay evidencia NUEVA para identificar el contexto de Broker? NO
Honesto: **el bloqueo anterior NO desaparece por imponer los tamaños de las capturas.** No tengo evidencia nueva que permita (a) identificar de forma fiable el contexto tipo-2 de Broker frente al de otra conexión (se sobreescribe), ni (b) fijar la posición exacta de la cabecera de 8 bytes dentro del mensaje. Por eso **no propongo aún otra lectura**: una captura/lectura más, con lo que sé hoy, repetiría el resultado negativo.

Lo que SÍ habría que resolver primero, por análisis estático, antes de justificar cualquier lectura:
1. **Posición de la cabecera**: terminar de mapear cómo los 16 bytes que lee `+0x0FA920` (y la lectura de payload de `conn.vtable+0x18`) colocan los campos en `+0x1000/+0x100c/+0x1010`. Sin esto no sé qué bytes descifrar.
2. **Discriminación del contexto**: una regla para saber que el contexto leído es el de 39701 y no el de 39702 (p.ej. que la clave se derive del puerto 39701 — hoy HIPÓTESIS, §5 de PROTOCOLO).
Solo cuando (1) y (2) estén resueltos tendría sentido una lectura mínima (16 KB del contexto, base real por Toolhelp, en el instante de Broker), validada con: checksum en varios mensajes + encuadre coherente + prueba cruzada contra A1/A2/B1/C1. Hasta entonces, Broker **NO** está resuelto y no hay sesión nueva del cliente contra el servicio local.
