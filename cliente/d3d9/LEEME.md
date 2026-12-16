# cliente/d3d9 — nuestro `d3d9.dll`: modo ventana

WolfTeam no trae modo ventana, y en pantalla completa la segunda copia del juego no puede crear su video
("A hardware TnL device was unable to be created"). Este dll lo resuelve, y arregla lo que figura abajo, nada más: sin antitrampas,
sin conexiones a ninguna web, sin hilos ni revisiones periódicas.

- `fuente/wolf_d3d9.c` — todo el dll (comentado al principio: qué hace y cómo).
- `fuente/d3d9.def` — los nombres que exporta (las mismas 17 funciones que el `d3d9.dll` de Windows).
- `compilar.py` — lo arma con **Zig 0.16.0** (el mismo que usa R2beat-2013). Es determinista: el mismo fuente da
  el mismo archivo byte a byte; GitHub lo recompila en cada PR y comprueba que dé igual a `d3d9.dll`.
- `d3d9.dll` — el compilado. `jugar.py` lo copia a la carpeta del juego antes de abrirlo (y aparta el del
  servidor original, que queda como `d3d9.dll.veterano`).

## Qué hace

| Parte | Cómo | Estado |
|---|---|---|
| Ventana en vez de pantalla completa | En `CreateDevice` y `Reset` pone `Windowed=TRUE`; el juego sigue dibujando a su resolución (1024×768) | ✅ medido |
| Escalado a 800×600 | Lo hace Direct3D al presentar (`Present` estira la imagen a la ventana): sin cadena propia ni shaders | ✅ medido |
| Varias copias a la vez | Cada una crea su video sin pelear la pantalla | ✅ medido (2 copias) |
| Marco, tamaño y lugar | Barra de título (mover, minimizar); el juego no puede agrandarla, ponerla encima de todo ni minimizarla | ✅ medido |
| Ratón encerrado al jugar | Con la ventana al frente y el puntero dentro del área de dibujo, el ratón queda encerrado ahí (jugando, el juego deja de encerrarlo y se escapaba). **Manteniendo Alt** queda libre para ir a otra ventana; Alt+Tab también sirve. En el marco no se toca (para mover la ventana) | ⬜ ver jugando |
| La mira no gira sola | Si el juego prepara el ratón con su ventana detrás, el eje quedaba en 2147483648 y al volver la mira se iba al piso o giraba. Ahora empieza en cero . El 15/12 se agregaron dos casos: mover el ratón mientras carga el mapa, y que el foco cambie justo en ese momento. Cada vez queda anotado en `wolf_d3d9.log` (`pruebas/prueba_mira.c`) | 🟡 probado aparte, falta jugando |
| Sigue andando sin el foco | Ignora el "perdiste el foco" (`WM_ACTIVATEAPP`) | ⬜ ver jugando |
| Ratón | La pantalla se "estira" alrededor de la esquina del área de dibujo para que mida lo que la imagen (1024×768). El ejecutable está empaquetado y se salta la entrada de user32, así que el cursor y los mensajes del ratón se escalan en win32u (`NtUserGetCursorPos`, `NtUserPeekMessage`, `NtUserGetMessage`); en user32 quedan `SetCursorPos`, `ClipCursor`, `GetCursorInfo` y los rectángulos de la ventana | ✅ visto en el lobby (2 ventanas, también la de la derecha) |
| RANK | El cuadro web se pone a la escala de la ventana (sin eso tapaba la X) y la dirección del ranking real se cambia por `WT_RANKING`, la página del servidor local | 🟡 `pruebas/prueba_paginas.c`, falta en el juego |
| TUTORIAL | Con `WT_SIN_TUTORIAL=1` el botón no hace nada: se cambia un byte del juego **en memoria** (solo si los bytes son los esperados); los archivos no se tocan | ⬜ ver en el juego |

## Configuración

`jugar.py` la pasa a cada copia en el entorno; si se abre el juego a mano, se lee `wolf_d3d9.ini` junto al dll:

```ini
[Ventana]
Activo=1          ; 0 = pantalla completa como siempre
Ancho=800         ; 0 = el tamaño que dibuja el juego (sin escalar)
Alto=600
X=-1              ; -1 = centrada
Y=-1
Marco=1           ; barra de título
SiempreActivo=1   ; no se pausa al perder el foco
```

Variables equivalentes: `WT_VENTANA`, `WT_ANCHO`, `WT_ALTO`, `WT_X`, `WT_Y`, `WT_MARCO`, `WT_SIEMPRE_ACTIVO`.
`WT_RANKING` y `WT_SIN_TUTORIAL` las pone `jugar.py`; sin ellas el juego queda como siempre.
Lo que hace queda en `wolf_d3d9.log` (carpeta del juego).
