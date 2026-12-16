# El d3d9.dll del servidor Wolf Veterano ("wvmira")

El cliente del Veterano trae un `d3d9.dll` propio en la carpeta del juego ("wvmira v4.57", compilado con GCC 13).
Windows lo carga en lugar del Direct3D 9 del sistema y él llama al verdadero. Se configura con `wvmira.ini`
y escribe lo que hace en `wvmira_log.txt`.

**No hace falta para jugar en local** (medido el 14/12/2026): sin él, el juego arranca y se conecta igual a
nuestro servidor. No es un proxy de red: las conexiones del juego no pasan por él. Por eso **jugar.py lo aparta**
(`d3d9.dll` → `d3d9.dll.veterano`) antes de abrir el juego. Este documento solo anota lo que trae, por si más
adelante queremos rehacer alguna de esas mejoras en un dll propio (como el de R2beat-2013) o en el servidor.

Lo que sigue sale de los textos del propio dll y de su registro; se describe con palabras nuestras.
Estado: 🔧 mejora o arreglo de juego · 🎮 cambio de reglas o de equilibrio · 🛡️ seguridad del servidor original
(no aplica en local) · ⬜ falta ver si conviene rehacerlo.

## Pantalla y video
| Qué hace | Opción en wvmira.ini | Tipo | Estado |
|---|---|---|---|
| Convierte la pantalla completa en **ventana sin bordes** (no se pierde el video al minimizar; permite varias copias) | `[Pantalla] SinBordes` | 🔧 | ✅ rehecho en [cliente/d3d9](../cliente/d3d9/LEEME.md), con marco |
| **Escala** la imagen si la ventana mide distinto (filtro bicúbico), sin deformar | `[Pantalla] Escalado`, `Proporcion` | 🔧 | ✅ en el nuestro lo hace Direct3D al presentar (más liviano) |
| Una sola resolución (la del monitor) en sala y partida; "pantalla virtual" para el ratón | `ResolucionUnica`, `PantallaVirtual` | 🔧 | ⬜ |
| Hz máximo del monitor; un solo modo del monitor mientras el juego está abierto | `HzMaximo`, `ModoMonitor` | 🔧 | ⬜ |
| Sigue dibujando sin el foco; no se minimiza solo; otras ventanas pueden ponerse delante | `DibujarSinFoco`, `SoltarEncima` | 🔧 | ⬜ |
| Fija el ratón al monitor del juego | `FijarMonitor` | 🔧 | ⬜ |
| Brillo (rampa gamma) aplicado también en ventana; filtrado anisotrópico | — | 🔧 | ⬜ |
| Suelta las texturas de pantalla del motor antes de un `Reset` (evita cuelgues al cambiar de modo) | `[Memoria] Vivos` | 🔧 | ⬜ |
| Capturas de pantalla en BMP | — | 🔧 | ⬜ |

## Mira propia
| Qué hace | Opción | Tipo | Estado |
|---|---|---|---|
| Panel **CROSSHAIR** dentro de Opciones del juego: mira propia por tipo de arma (pistola, rifle, escopeta, francotirador…) y color | `[Miras]`, `[Mira]` | 🔧 | ⬜ |
| Guarda la apertura de la mira "de pie" por arma y por resolución | `[Reposo]` | 🔧 | ⬜ |
| Oculta la mira propia al terminar la ronda y la vuelve a mostrar en la siguiente | — | 🔧 | ⬜ |

## Parches de juego
| Qué hace | Opción | Tipo | Estado |
|---|---|---|---|
| **Ice Hold**: el congelado camina, trepa y hace dash como en el juego original; sin orden de moverse se queda quieto (no patina) | `[Hielo]` | 🔧 | ⬜ |
| **Anti-patinaje** general | `[AntiPatin] Activo` | 🔧 | ⬜ |
| **Círculo del lobo**: el poder sale desde su punto real, el aro aparece donde choca, y el rayo sale a la altura de la mano sin chocar con lo que no es sólido | — | 🔧 | ⬜ |
| **Dash**: borra una marca que quedaba pegada con el lobo en el suelo (el doble toque a veces no hacía dash) | `[Hielo] FrenoDash` | 🔧 | ⬜ |
| **Aguante**: tope al golpe del lobo según el casco y la máscara del set | `[Lobo] TopeGolpe` | 🎮 | ⬜ |
| Cálculo de daño anotado por arma (defensa, perforación, zona, distancia) | — | 🎮 | ⬜ |
| **Tablas de armas propias** leídas de `Img\wv_attributes` en vez de las del juego | `[Armas] TablasPropias` | 🎮 | ⬜ equilibrio propio del Veterano |
| La vida de la cuenta GM deja de cambiar con la "autoridad" 12/13 | `[GM] VidaPersonaje` | 🎮 | ⬜ |
| **Sala SIN GRANADAS**: si la sala no permite granadas, se las quita al jugador (y devuelve los poderes AB-3G al salir) | — | 🎮 | ⬜ se relaciona con nuestras reglas de sala |
| **Recarga automática** de armas desde la ventana de equipo (4 iconos; usa `myitempropertypage.txt` v4.50 de `Img`) | — | 🔧 | ⬜ |
| **Tecla B**: la ventana de armas se abre y cierra bien al pulsarla | — | 🔧 | ⬜ |
| Corta los sonidos en bucle del mapa al cerrarlo | `[Sonido] CortarBucles` | 🔧 | ⬜ |

## Interfaz
| Qué hace | Opción | Tipo | Estado |
|---|---|---|---|
| **Caja de regalos**: casillas para marcar, RECLAMAR PÁGINA, RECLAMAR MARCADOS, DESECHAR | `[Regalos] Activo` | 🔧 | ✅ sin ese dll no hacen nada: `jugar.py` los quita del cliente local (el original queda en `giftbox.txt.veterano`) y se reclama de a uno, o por el chat con `!reclamar`, `!reclamar 1 3`, `!desechar 2` |
| **Abrir 10EA**: abrir varias cajas iguales de una vez (ventana "uso múltiple de ítems") | `[Regalos] Activo` | 🔧 | ⬜ |
| **Ruleta**: nombres completos en la lista de ganadores | — | 🔧 | ⬜ |
| **Pride**: botón para nombrar SUB-MASTER (hasta 3) | — | 🔧 | 🟡 lo pide con 1a/30 (programado). En local, en el chat: `!submaster CUENTA` y `!quitarsub CUENTA` |

## Seguridad del servidor original (no aplica en local)
| Qué hace | Opción | Tipo |
|---|---|---|
| Antitrampas: módulos e hilos inyectados, ganchos en Direct3D, programas externos que abren el juego con permiso de escritura, programas prohibidos | `[AntiCheat] Activo` | 🛡️ |
| **Avisa a la web del Veterano** (`/api/ac/cliente`) con latidos y detecciones | `[AntiCheat] Reportar` | 🛡️ |
| Anti-macro: bloquea teclas y ratón "inyectados" con el juego al frente (en nuestras pruebas bloqueaba el ratón de verdad y se perdía parte del control) | — | 🛡️ |
| Integridad: baja un manifiesto de la web, revisa ~1500 archivos y cierra el juego si alguno cambió | `[Integridad] Modo` | 🛡️ |
| Mensaje "esta PC está bloqueada en el servidor por uso de trampas" | — | 🛡️ |

Para el modo online hace falta (lo pone el lanzador del Veterano). Para el local, `jugar.py` lo aparta y
`servidor/firewall_local.ps1` corta su conexión a la web por si queda en uso.
