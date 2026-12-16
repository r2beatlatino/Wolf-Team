# Mapas propios

Cinco mapas nuevos de Deathmatch para el servidor local. Se añaden al menú de "crear sala" y no sustituyen a ninguno.

| Mapa | Cómo es | Estado |
|---|---|---|
| **Ice Strike** | Arena de hielo: cuatro bloques, pasillos en cruz y galerías subterráneas. Azul a la izquierda, rojo a la derecha | 🟡 jugado; faltan por confirmar las rampas |
| **Torre Tormenta** | Azotea de noche con antena, terraza, andamio y sótano con cinco bajadas. Rojo arriba, azul abajo | 🟡 instalada; falta jugar esta versión |
| **Helipuerto** | Azotea de noche con la pista en alto, dos terrazas con pasarela y sótano con cuatro bajadas | 🟡 instalado; falta jugarlo |
| **Azotea** | Terrado con una pista baja, dos casetas en las que se entra, barreras y luces cálidas. Sin sótano | 🟡 instalado; falta jugarlo |
| **Pirámide** | Ruinas al atardecer: pirámide escalonada con cámara, cripta y galerías | 🟡 instalado; falta jugarlo |

Menos en Ice Strike, el rojo aparece arriba y el azul abajo, cada uno en fila horizontal.

## Ponerlos y quitarlos

Con el juego cerrado, desde la carpeta del proyecto:

```powershell
python cliente/mapas/instalar.py
```

```powershell
python cliente/mapas/instalar.py --quitar
```

- Hacen falta `numpy` y `Pillow`.
- Cada PC necesita los mapas instalados para jugar en ellos.
- `wolf.xfs` no se toca: los archivos van sueltos en la carpeta `Img` del juego.
- Solo se cambia un archivo que ya estaba, la lista de nombres (`stringtable.dat`). Se guarda antes una copia en
  `datos/mapas/respaldo`, y `--quitar` la devuelve a su sitio.

## Qué hace cada archivo

| Archivo | Para qué |
|---|---|
| `formato.py` | Lee y escribe el formato de mapa del juego (.dat, versión 85) |
| `ventisca.py` | Ice Strike, y el generador que usan todos: geometría, luz y revisión |
| `torre.py`, `helipuerto.py`, `azotea.py`, `piramide.py` | Un mapa cada uno |
| `vista.py` | Dibuja un mapa sin abrir el juego |
| `instalar.py` | Crea los mapas y sus imágenes y los pone en el menú |

Antes de instalar, cada mapa se revisa solo: que nadie aparezca dentro de una pared y que se quepa de pie por las bajadas
y el sótano. Eso no sustituye a jugarlo.

## Qué no está aquí

La distribución es nuestra. Las texturas, el cielo y las propiedades base se leen del juego que tengas instalado, así que
los `.dat` y las imágenes que salen llevan contenido del juego: se quedan en `datos/mapas`, que git ignora.
