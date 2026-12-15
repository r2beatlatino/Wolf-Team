# Broker DESCIFRADO — confirmado por el código del propio juego

## Hecho (MEDIDO, verificado por emulación del código real)
Emulando la rutina de verificación **real** del cliente `Wolfteam.bin+0x0D4150` (0x6e4150) con el **contexto Blowfish tipo-3 derivado de la SEMILLA fija** (`Wolfteam.bin+0x229398`), el código **ACEPTA** (llega a la rama válida `0x6e4266`, el checksum pasa) en **8/8 mensajes** de las 4 capturas de referencia (A1/A2/B1/C1, cliente y servidor).

Herramienta: `work/f_emu_verify2.py` (Unicorn; coloca el stream en el ring buffer de la conexión y ejecuta el código real; stubs de memcpy/locks/cookie).

## Cabeceras descifradas (8 bytes, estructura de protocolo)
```
A1 srv f1 03 11 00 00 01 00 06   | A1 cli 57 02 11 00 00 01 00 6b
A2 srv 64 03 11 00 00 01 00 79   | A2 cli 39 02 11 00 00 01 00 4d
B1 srv 64 03 11 00 00 01 00 79   | B1 cli 24 02 11 00 00 01 00 38
C1 srv 36 03 11 00 00 01 00 4b   | C1 cli ff 02 11 00 00 01 00 13
```
Interpretación (LEÍDO del código + observación):
- **byte 1** = dirección/tipo: `03` servidor, `02` cliente.
- **bytes 2-6** = campos de cabecera (comunes: `11 00 00 01 00`).
- **bytes 5-6** (word) = longitud del cuerpo (`0x6e4266: movzx ecx,word[esi+5]; shl ecx,4` → ×16).
- **byte 7** = checksum (validado por el bucle en `0x6e4201..0x6e424b`).
- **byte 0** = secuencia/valor variable.
- A2 srv == B1 srv: coherente (misma respuesta del servidor en ese paso).

## Consecuencia
- **La semilla ES el cifrado de Broker.** El servidor privado funciona porque tiene esta semilla (embebida en el cliente, recuperable). CONFIRMADO.
- El cifrado se reproduce **offline desde el exe** (sin leer memoria): semilla → key-setup (`0x6ffd30`) → contexto → descifrado (`0x700360`).
- NOTA: la reimplementación en Python puro daba un resultado distinto (bug en mi Blowfish o en el layout); la **emulación del código real es la referencia correcta**. Pendiente: corregir el Python o usar la emulación como descifrador.

## Siguiente
1. Descifrar los **mensajes completos** (cuerpo, no solo la cabecera de 8 bytes) de las capturas.
2. Reconstruir la máquina de estados de Broker (8 mensajes) y construir el servicio local que responda a una sesión nueva.
