# Protocolo de Broker (39701) — DESCIFRADO Y CONFIRMADO

> Todas las direcciones como `Wolfteam.bin+RVA`, RVA = abs − 0x610000 (base del exe
> desempaquetado). En runtime la base varía por ASLR.
> Verdad de campo = emulación del binario REAL (`work/runtime-modules/Wolfteam-unpacked.exe`)
> con el contexto type-3 de la semilla embebida. Herramienta: `oracle_emu.py`.

## 1. Cifrado — RESUELTO

- **Capa de cifrado**: contexto **type-3** (Blowfish modificado del motor WON), seleccionado
  por `0x6e4150` con `push 3; call 0x6c7040`.
- **Clave FIJA por semilla embebida**: el contexto se deriva de la semilla en
  `Wolfteam.bin+0x229398`. **Es la misma en toda sesión.** `ctx-type3-seed.bin`
  descifra A1, A2, B1 y C1 con checksum válido en **todas** las direcciones.
  ⇒ No hay clave por-conexión ni encadenamiento entre mensajes (ECB sobre bloques de 8 B).
- **Validación de cabecera** tras el descifrado Blowfish de los 8 bytes (código real
  `0x6e41f0`–`0x6e424e`):
  1. **Transformada inversa** (byte a byte, de i=7 a i=1):
     ```
     for i in 7,6,5,4,3,2,1:  h[i] ^= (~(2*h[i-1])) & 0xff
     ```
  2. **Checksum**: `sum(h[0..6]) & 0xff == h[7]`  (el último byte es la suma de los 7 anteriores).
- La fórmula previa documentada `b0 == XOR(b1..b7) ^ 0x4C` era **incorrecta** (queda corregida).

## 2. Estructura de cabecera (8 bytes, post-descifrado+transformada) — CONFIRMADA

| byte | nombre | significado |
|------|--------|-------------|
| b0 | token | varía por sesión; el receptor solo exige que cuadre el checksum |
| b1 | opcode | **cliente par, servidor = par\|1** (respuesta = petición+1) |
| b2 | 0x11 | constante (marca/versión de protocolo) |
| b3 | secuencia | contador por dirección: 0,1,2,3,… |
| b4 | 0x00 | — |
| b5 | len_lo | longitud del cuerpo / 16 (bytes) |
| b6 | len_hi | byte alto de la longitud (0 en lo observado) |
| b7 | checksum | `sum(b0..b6) & 0xff` |

Longitud del cuerpo = `(b5 | b6<<8) * 16`. Mensaje completo = 8 (cabecera) + cuerpo.

## 3. Intercambio A1 completo (descifrado, checksums válidos 8/8)

Opcodes: **02/03 = LOGIN**, **00/01**, **06/07 = NOMBRES DE SERVIDOR**, **04/05 = SALAS**.

```
CLIENTE -> SERVIDOR
  seq0 op02 login   : 09 "CuentaA01"            (09 = longitud del apodo)
  seq1 op00         : (vacío)
  seq2 op06 select  : 13 00 f5 1a 4f ac 6f 00 25 00 00 00 50 39 e3 08
  seq3 op04         : (vacío)

SERVIDOR -> CLIENTE
  seq0 op03 ack     : 00 0e 00 ...                (ack de login)
  seq1 op01 canal   : ...9522325e... f401...      (entradas: IP/ID + puerto)
  seq2 op07 nombres : UTF-16LE "SERVER VETERANO", "BATALLA DE PRIDE"  (+marcas 1027c8c8)
  seq3 op05 salas   : ...9522325e... puertos      (info de salas/conexión)
```

Pareo petición→respuesta (orden observado por TCP):
`cli#0→srv#0 · cli#1→srv#1 · cli#2→srv#2 · cli#3→srv#3`.

## 4. Independencia de sesión (clave para el Broker local)

- El texto **cifrado** del servidor **difiere** entre sesiones (varía b0 y partes del
  cuerpo), pero el **mismo contexto fijo lo descifra** siempre a cabeceras válidas.
- Los cuerpos del servidor relevantes (nombres de servidor/sala) son **estáticos**, no
  dependen del contenido de la petición del cliente.
- ⇒ **Reproducir** los bytes cifrados del servidor de una captura es aceptado por el
  descifrador de un cliente NUEVO (misma clave fija, checksum válido). Base del
  `broker_service.py` (reproducción ordenada, sin cifrar en vivo).

## 5. Qué falta para "completo"

- Confirmar, con **cliente real en sesión NUEVA** contra el Broker local, que llega a la
  lista de salas y que **no hubo reenvío en línea** (evidencia de red). Ver `EJECUTAR.md`.
- (Opcional / mayor fidelidad) Reconstruir la función de **cifrado** type-3 para generar
  respuestas propias (b0/cuerpo a medida) en vez de reproducir; no es necesario para el
  objetivo si la reproducción es aceptada.
- Semántica fina de los cuerpos (campos de `9522325e`, `f401`, marcas `1027c8c8`) — no
  imprescindible para alcanzar la lista de salas.
