# Semilla / clave fija — hallazgo confirmado

**Origen de direcciones**: volcado desempaquetado `Wolfteam-live-8436.bin`, base `Wolfteam.bin`=0x610000. RVA=abs-0x610000.

## CONFIRMADO (EVIDENCIA ESTÁTICA + emulación)
- Existe una **clave fija embebida** de 8 bytes en `Wolfteam.bin+0x229398` (abs 0x839398). Es el parámetro del cifrado **tipo 3** (`0x61e590` la pasa a `0x6c6f90`). (No se transcribe su valor.)
- **Emulando el key-setup REAL del cliente** (`0x6ffd30`, Unicorn, con un stub para la `memcpy` en el thunk `0x81b558`) **con esa semilla**, el contexto Blowfish resultante tiene `P[0]=dafa46bf 1f232d63 e6ae5e27`, que **COINCIDE exactamente** con el contexto tipo-3 leído en memoria viva (sesiones previas). ⇒ **La semilla es correcta y el cifrado tipo-3 se reproduce OFFLINE desde el exe, sin leer memoria.**
- Esto valida la hipótesis: el servidor privado funciona porque dispone de esta misma semilla (embebida y recuperable del cliente). Herramienta: `work/f_seed_test2.py`.

## MEDIDO (negativo) — importante
- Con ese contexto tipo-3 confirmado, un **escaneo exhaustivo** (todos los offsets de byte, ambos órdenes) sobre las 4 capturas A1/A2/B1/C1 **NO valida ninguna ventana de 8 bytes** con el checksum del cliente (`b0==XOR(b1..b7)^0x4C`). 0 posiciones coherentes en ≥2 sesiones.

## Interpretación (HIPÓTESIS, encaja con "firman desde el otro lado")
- El tipo 3 (semilla fija) NO cifra los datos del stream: el descifrado `0x6e4150` opera sobre **8 bytes ensamblados de campos de la conexión**, no sobre los bytes del cable. Lo más probable: el tipo-3 es la **FIRMA/autenticación del handshake** (un token de 8 bytes firmado con la semilla y verificado por checksum), no el cifrado de los datos.
- Los **datos** de Broker usarían otra clave (posiblemente de sesión, establecida en el handshake autenticado con la semilla). Eso explica que la semilla sea correcta pero no descifre el stream.

## Qué queda (acotado)
1. Decodificar el **framing TCP real** (`xTCPManager`/`WTCPPacket`: `0x6e43a0`→`0x6e4150`) para saber qué bytes del cable forman la firma de 8 bytes y qué bytes son datos.
2. Determinar el cifrado de los **datos** (¿misma semilla con otra derivación? ¿clave de sesión?).
Con la semilla ya confirmada, (1) y (2) son el trabajo restante; no requieren leer memoria para el tipo-3.

## Estructura de mensaje confirmada (builder 0x710bf0)
El emisor `0x710bf0` (RVA 0x100bf0) arma un mensaje: escribe campos (byte/word/dword) en un búfer, calcula un **checksum con constante 0x4C** (`mov dl,0x4C; loop: mov cl,[buf+i]; xor dl,cl`), y luego cifra con **tipo 2** (`0x6c6fd0`). Confirma: **[campos + checksum 0x4C] → cifrar(tipo 2)**. El **tipo 3 (semilla)** solo se usa para **verificar la firma del servidor** (`0x6e4150` descifra 8 bytes tipo 3), no para los datos.

## Estado de las dos llaves
- **Llave 1 (firma/handshake, tipo 3 = semilla fija 0x839398):** CONFIRMADA, reproducible offline.
- **Llave 2 (datos, tipo 2):** identificada como el cifrado de datos, pero NO confirmada: ni la semilla (tipo 3) ni claves IP+puerto (tipo 2) validan el checksum en el stream con escaneo exhaustivo. Falta el **framing TCP exacto** (qué bytes del cable forman el bloque cifrado vs. campos ensamblados), que está en código ofuscado de `xTCPManager`.
