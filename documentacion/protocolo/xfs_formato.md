# Formato de wolf.xfs (Xenesis File System 1.0.0.0) y extracción de la tabla de paquetes

Estado: **RESUELTO**. Sin cifrado: solo zlib por bloques + índice comprimido. Todo lo de abajo está VERIFICADO
recorriendo el archivo real (2.094.189.737 bytes) en modo solo lectura.

## 1. Estructura general

```
+0        u32  offset de la ÚLTIMA cabecera XFS (aquí 0x7CC8F5D0 = 2093544912)
+4        u16  0
+6        ... datos de los archivos (secuencias de bloques, ver §2), uno tras otro
...       [cabecera XFS #1 + índice #1]   (2092848917)  <- versión anterior (parche)
...       archivos añadidos por el parche (p. ej. un shopdata.dat nuevo)
...       [cabecera XFS #2 + índice #2]   (2093544912)  <- la vigente; llega hasta el final del archivo
```

El parcheador añade archivos nuevos al final y escribe una nueva cabecera+índice; el u32 del byte 0 apunta a la última.
**Hay que usar siempre el índice apuntado por el byte 0** (p. ej. shopdata.dat tiene dos versiones; setitemdata.dat no cambió).

### Cabecera XFS
`u8 n` + `n` bytes zlib → 62/66 bytes:
`"XFS "`, u32 versión (0x350 = 848; la anterior 0x34F), u32 nº de entradas (52921), u32 (0 / hash), u32 offset de esta
misma cabecera, u32 0, u32 tamaño de bloque (0x10000), texto `"Xenesis File System version 1.0.0.0"`.

### Índice
Justo detrás: `u24 tamaño_descomprimido` + `u24 tamaño_comprimido` + zlib (1.834.532 bytes descomprimidos).
Árbol en preorden, cada nodo:
```
u32 nº_hijos | u8 len | nombre (latin1, sin \0) | u48 offset | u32 tamaño_real | u32 tamaño_en_xfs | u8 tipo (0=carpeta, 1=archivo)
```
Raíz = `Root` (33 hijos). 52.922 nodos; ~47.900 .dtx, 2.669 .ltb, 386 .txt, 150 .dat...
Las tablas de juego están en `Root/wt_attributes/*.dat` (77 entradas).

## 2. Datos de un archivo: bloques
Desde `offset`, bloques consecutivos hasta uno con el bit 0x80:
```
u24 v ; flags = v >> 22
 flags 0 (0x00): bloque zlib intermedio. comp = v, + u16 (checksum?) -> 5 bytes de cabecera, descomprime a 65536
 flags 2 (0x80): ÚLTIMO bloque zlib. real = v & 0x3FFFFF, + u24 comp + u16 -> 8 bytes de cabecera
 flags 1/3 (0x40/0xC0): bloque ALMACENADO (sin comprimir) de v & 0x3FFFFF bytes, + u16 -> 5 bytes; 0xC0 = último
```
Cada bloque zlib empieza por `78 9c`. Concatenar los bloques da exactamente `tamaño_real`.

## 3. Tabla de paquetes: `Root/wt_attributes/setitemdata.dat`
73.920 bytes = **528 registros de 140 bytes**:
```
u32 código_paquete
17 × { u32 código_item, u32 valor }     (pares a 0 = hueco)
```
`valor` = días (30 / 7 / 1 → "One day ... Set") o cantidad para consumibles (cupones 15xxx, cajas 17xxx con 10).
Valores vistos: 30 (1963), 7 (393), 1 (86), 10 (16).
Validación: 0x3735 (14133, "Tattoo (Phoenix GL) Set") → 0x2F76, 0x4E3A, 0x5232 × 30 ✔;
0x36E9 (14057, "Majestic Package") → 11 artículos ✔; 0x3708 → 6; 0x36F1 (14065, "One day Weapon Set") → 5 armas × 1.
11 códigos (14260, 14901…14910) no tienen artículos. 410 de los 528 paquetes están en el catálogo 14/3f.

## 4. Otras tablas útiles (mismo directorio)
- `weapontext.dat`: registros `u16 código` + 5 cadenas (`u16 nº_chars` + UTF‑16LE): nombre, descripción, … (297 armas).
- `exitemtext.dat`: `u16 código` + 3 cadenas (nombre, descripción, …) (1094 artículos 10001…33124, incl. paquetes).
- `exitemdata.dat`: registros variables `u32 código, ffffffff, ffffffff, u32 uso, …` + rutas .dtx de icono (2974 códigos).
  `uso` (+12) = 25/26 en las cajas 17xxx, 5…113 en cupones 15xxx, 0 en casi todo lo demás (semántica PROBABLE).
- `weapondata.dat`: registros `u32 código, ffffff7f, …` + ruta .dtx (4005 registros).
- `shopdata.dat`, `upgradedata.dat` y `oneadayshop.dat`: los lee `servidor/extraer_datos.py` (formato en sus comentarios).
- `buynowdata.dat`, `forge.dat`… no decodificados.

## 5. Reproducir (solo lectura del xfs; ~5 MB en disco)
En el repo, `servidor/extraer_datos.py` hace lo mismo con **tu** wolf.xfs (variable `WV_JUEGO` con la carpeta del juego):
```
cd servidor
python extraer_datos.py   # genera datos_estaticos/articulos.json, paquetes.json, tienda_completa.json, tienda_pestanas.json, mejoras_armas.json
```
`xfs.py` expone `open_xfs()`, `read_header(m)`, `parse_index(idx)` y `read_chunks(m, offset, tamaño_real)` para
extraer cualquier otro archivo por nombre sin descomprimir el resto.

## 6. Salidas
- `datos_estaticos/paquetes.json`: `paquetes` {código decimal → [[item, días_o_cantidad], …]} + `nombres`.
- `datos_estaticos/articulos.json`: código → nombre (si existe texto), icono, grupo por rango, `exitemdata_uso`,
  `consumible_por_cantidad` (PROBABLE: cajas 17xxx), `es_paquete`, opciones del catálogo.
  1937 de 3328 códigos no tienen nombre en los .dat de texto (se da el nombre del icono; 42 sin nada).
