# Antes de lanzar: lista de todo lo que falta

Todo lo que hay que **comprobar, mapear, programar y preparar** antes de abrir el servidor a otros jugadores.
Estado: ✅ hecho · 🟡 hecho a medias o falta verlo en el juego · ❌ falta · ⬜ falta decidir.
El detalle de cada pantalla del juego está en [protocolo/mapa_completo.md](protocolo/mapa_completo.md).

**Orden recomendado:** 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9. Los puntos 2, 3 y 5 bloquean el lanzamiento:
sin ellos el servidor no puede funcionar fuera de la PC donde se desarrolla.

---

## 0. Decidir qué es "lanzar"

| Opción | Qué significa | Qué pide | Estado |
|---|---|---|---|
| A. Cada uno en su PC | Se publica el código y cada persona levanta su propio servidor local | Puntos 1–4 y 7–8 | ⬜ |
| B. Un servidor para todos | Una máquina siempre encendida a la que se conectan los jugadores | **Todos** los puntos | ⬜ |
| C. Primero A, después B | Publicar el código y luego abrir un servidor común | Escalonado | ⬜ |

---

## 1. Comprobar en el juego lo que ya está programado

Programado contra grabaciones reales, pero **nadie lo jugó todavía** en el servidor local.

| Qué | Cómo comprobarlo | Estado |
|---|---|---|
| Deathmatch completo (kills, reloj, fin, resultados) | 2 cuentas, partida entera | ✅ |
| Entrar a partida empezada con armas | 3 cuentas | ✅ |
| Solo entran el master y los Listo | 3 cuentas, una sin Listo | ✅ |
| Ratón dentro de la ventana en partida | Girar fuerte hacia los lados | 🟡 |
| Conquest y EX-Conquest (banderas, rondas, empate) | 2–4 cuentas, partida entera | 🟡 |
| Destrucción (bomba, desactivar, cambio de lado) | 2–4 cuentas | 🟡 |
| Ice Hold (congelar, revivir, entrar tarde congelado) | 3–4 cuentas | 🟡 |
| Cacería de Wolf: aviso con menos de 4 Listos | 3 cuentas | 🟡 |
| Cacería de Wolf: partida entera (rondas sin revivir, cambio de lado) | 4 cuentas, 2 contra 2 | 🟡 |
| Votación para expulsar | 4 cuentas en partida; la que pide necesita el artículo Kick Vote (10039) | 🟡 |
| ONE A DAY: ver la oferta y comprarla con Gold o con Cash | 1 cuenta | 🟡 |
| Dos PC en la misma casa ([DOS_PC.md](DOS_PC.md)) | 2 PC, una partida | ✅ 16/12 (Deathmatch de 4 min; falta verla terminar por tiempo o puntos) |
| Observador | Entra desde la lista de salas, mira la partida y vuelve a la sala al terminar (esto último, falta verlo jugando) | 🟡 |
| Reglas de sala en el título ([SE], [R10-30]) | Sala con etiqueta y una cuenta fuera de rango | 🟡 |
| Mensajería: conectar, agregar, chat privado, borrar | 2 cuentas | 🟡 (arreglada el 15/12; prueba automática ✅, falta verla en el juego) |
| Pride: administración (expulsar, sub-master) | 2–3 cuentas | 🟡 |
| Regalos: reclamar de a uno | 1 cuenta | ✅ |
| Regalos en lote: `!reclamar` y `!desechar` en el chat | 1 cuenta | 🟡 los botones son del `d3d9.dll` del Veterano, que en local no se usa |
| Pride: `!submaster` y `!quitarsub` en el chat | 2 cuentas en el mismo pride | 🟡 el botón también es de ese dll |
| Rehacer esos botones en nuestro `d3d9.dll` | — | ⬜ decidir |
| Chat de lobby, de sala y "global" | 2 cuentas, una en sala y otra en lobby | ⬜ falta definir qué es "global" |
| Eventos del día (lista y detalle) | 1 cuenta | 🟡 |
| Habilidades del lobo: equipar | 1 cuenta | 🟡 |
| Garras visibles en partida | 2 cuentas | ✅ 15/12 |
| Tatuajes, personaje y animación de Wolf Special Ability en partida | 2 cuentas | 🟡 |
| Inventario: caducados al entrar, comprar, descartar | 1 cuenta | ✅ 15/12 |
| Inventario: consumibles por partida, carrito | 1 cuenta | 🟡 |
| Mejorar armas: poner y quitar mira, láser, silenciador… | 1 cuenta con un arma comprada | ✅ 15/12 |
| Kit de mejora: comprarlo en la tienda y usarlo | 1 cuenta con un arma comprada | 🟡 |
| Retos: progreso, premio y emblemas (activar ✅) | 2 cuentas, un headshot con el reto activo | 🟡 |
| Ranking de facción: entrar, donar | 1 cuenta | ✅ 15/12 |
| Aviso al agregar a quien ya es amigo | 2 cuentas | ✅ 15/12 |
| Personajes permanentes propios | 1 cuenta | 🟡 |
| Sala llena de 16 | 4 cuentas reales + 12 simuladas (herramienta de relleno) | ❌ falta la herramienta |

---

## 2. Que el servidor no dependa de grabaciones privadas (bloquea el lanzamiento)

Hoy el servidor contesta algunos pedidos **copiando respuestas de una grabación propia**. Las grabaciones
tienen datos personales y no se pueden repartir, así que **cada uno de estos pedidos hay que programarlo**.

| Pedido | Cuándo lo manda el juego | Estado |
|---|---|---|
| 13/46, 13/34, 13/56, 13/4c | Al entrar (datos de la cuenta) | ❌ se copia de la grabación |
| 13/2a, 13/2c, 13/26, 13/08 | Al entrar al lobby | ❌ se copia de la grabación |
| 15/20 | Al cambiar de pantalla (siempre ceros en lo grabado) | ❌ se copia de la grabación |
| 16/00, 16/70, 16/ac | Lista de salas y canal | ❌ se copia de la grabación |
| 16/0c (crear sala), 13/12 | Crear sala y otros | ❌ se copia de la grabación |
| 15/22 (invitar) y 16/08 (inicio rápido) | Contestados como el real | ✅ |
| 16/78, 13/6e | Sin respuesta (el real tampoco aparece contestando 16/78) | ⬜ |
| Broker (puerto 39701) | Primer paso del login | ❌ responde con lo grabado, en orden |
| Prueba: arrancar el servidor **sin ninguna carpeta `proxy-game-*`** y jugar | — | ❌ |

---

## 3. Mapear o grabar lo que falta del juego

Hay que decidir qué es **imprescindible** para lanzar y qué puede venir después.

| Qué | ¿Imprescindible? | Cómo se consigue | Estado |
|---|---|---|---|
| Invitar a sala | Sí | Programado y probado en el juego (15/12) | ✅ |
| Votación para expulsar | Sí | Leída del cliente y programada; la mayoría que hace falta es SUPUESTO | 🟡 probada aparte, falta verla en el juego |
| Ranking general y personal | Sí | Página local propia (`ranking_web.py`) | 🟡 probado aparte, falta verlo en el juego |
| Ruleta navideña (14/50 a 14/61) | Sí | Leída del cliente; premios y precios reales, probabilidades nuestras (`ruleta.json`) | 🟡 probada aparte, falta verla en el juego |
| Cacería de Wolf jugada (4 o más) | Sí (es uno de los 6 modos) | Programada con lo que dice el cliente; tiempo agotado y cambio de lado son SUPUESTOS | 🟡 probada aparte, falta verla en el juego |
| Mochila y caja de suministros en partida | Revisar si se usa en el Veterano | Grabar | ❌ |
| Mejorar arma | Sí (existe en el Veterano) | Leído del cliente y probado en el juego | ✅ |
| Forja ("Item Forge") | Sí (existe en el Veterano) | Es la misma ventana que la ruleta (`ruleta.py`): el cliente no tiene otra | 🟡 probada aparte, falta verla en el juego |
| Retos que aún no se cuentan: Asesino, Wolfking, Arrojar, Santa Claus | No | Saber qué avisa el juego | ❌ |
| ONE A DAY | Sí (existe en el Veterano) | Leída del cliente; duración y unidades son SUPUESTOS | 🟡 probada aparte, falta verla en el juego |
| Premio de los eventos (cómo se entrega) | Sí si hay eventos | Grabar | ❌ |
| Cuenta GM (insignia y comandos) | Sí, para moderar | Grabar o inventar comandos propios | ❌ |
| Pride: logo, memo, escudos, batallas, ladder | Después | Grabar | ❌ |
| Ladder 1 contra 1, modos contra la IA, tutorial | Después | Grabar | ❌ |
| Campamentos, escuelas, publicidad | No | — | ➖ |

---

## 4. Pruebas automáticas

| Qué | Estado |
|---|---|
| Pruebas de sala, partida y modos (test_partida, test_fin, test_conquest, test_destruccion, test_icehold, test_observador, test_join, test_listos) | ✅ pasan |
| Pruebas con capturas propias (test_regalos, test_inventario, test_amigos_pride) | ✅ recuperadas el 15/12 (los datos no se suben) |
| Que ninguna prueba escriba en la base real (`_base_temporal.py`; lo vigila probar_nada_prohibido) | ✅ |
| Que todas corran en GitHub **sin grabaciones** (depende del punto 2) | ❌ |
| Prueba de carga: 16 jugadores simulados por sala y varias salas a la vez | 🟡 (una sala de 16 probada el 15/12) |

---

## 5. Red: que se conecten jugadores desde otras PCs (bloquea la opción B)

| Qué | Estado |
|---|---|
| El servidor escucha en todas las interfaces (0.0.0.0) en 39701/39702/39704 | ✅ |
| Cómo apunta el juego de cada jugador al servidor (`server.txt` con la IP del servidor, sin WinDivert) | ❌ falta herramienta para el jugador |
| Abrir puertos en el router o en el servidor (TCP 39701, 39702, 39704) | ❌ |
| Partidas entre PCs distintas: el juego manda movimiento y disparos **directo entre jugadores (UDP)**; comprobar que funciona detrás de routers distintos | ❌ probar con 2 PCs en casas distintas |
| Si el UDP directo falla: ver si hace falta un relevo (relay) | ⬜ |
| Probar en la misma red local (2 PCs en tu casa) | ❌ |
| Probar desde internet con 1 amigo, luego 4, luego 16 | ❌ |

---

## 6. Cuentas y seguridad (bloquea la opción B)

| Qué | Por qué | Estado |
|---|---|---|
| **Contraseña real**: hoy entra cualquier nombre sin contraseña | Cualquiera podría usar la cuenta de otro | ❌ |
| Registro de cuentas (web o comando) y guardar contraseñas cifradas (hash) | No guardar contraseñas legibles | ❌ |
| Mensajería: comprobar que la cuenta que se conecta es la del login | Hoy acepta el nombre que venga | ❌ |
| Límite de conexiones por IP y por segundo | Que nadie tumbe el servidor | ❌ |
| Comprobaciones del servidor contra trampas (kills imposibles, monedas, compras) | El juego confía en lo que manda el cliente | ❌ |
| Expulsar y bloquear cuentas (GM) | Moderar | ❌ |
| Copias de seguridad de la base (cuentas.db) | No perder cuentas ni inventarios | ❌ |
| Que los registros no guarden datos sensibles | Privacidad | 🟡 (la mensajería ya no anota datos de la cuenta) |
| El servidor no corre como administrador | Menos riesgo si alguien encuentra un fallo | ⬜ |

---

## 7. Lo que necesita cada jugador

| Qué | Estado |
|---|---|
| Su **propia copia** del juego (no se reparte: es de Softnyx) | ✅ explicado en el README |
| Programa para conectarse: pone nuestro `d3d9.dll`, aparta el del Veterano y apunta `server.txt` | 🟡 jugar.py lo hace en local; falta la versión para conectarse a otro servidor |
| Que no necesite instalar Python (ejecutable listo) | ❌ |
| Guía paso a paso con capturas | ❌ |
| Cómo volver a jugar en el online del Veterano (deshacer los cambios) | 🟡 (firewall `desactivar`) |
| Requisitos de PC: con gráfica integrada, unos 5–6 juegos abiertos a la vez; un jugador normal abre uno | ✅ medido el 15/12 |

---

## 8. Legal y comunidad

| Qué | Estado |
|---|---|
| Permiso de la administración del Wolf Veterano para preservar | ✅ |
| Aviso legal: el juego es de Softnyx, no se reparte, no se cobra | ✅ |
| Código publicado bajo AGPL-3.0 (si hay servidor común, su código debe estar disponible) | ✅ |
| Hablar con la administración del Veterano **antes** de abrir un servidor común (opción B) | ⬜ |
| Política de privacidad si se guardan cuentas de otras personas | ❌ |
| Reglas de la comunidad y un lugar para reportar problemas (Discord o GitHub) | ❌ |

---

## 9. Operación (solo opción B)

| Qué | Estado |
|---|---|
| Dónde corre: PC propia encendida o servidor alquilado | ⬜ |
| Arrancar los 3 servicios sin WinDivert ni el lanzador (en el servidor no hace falta desviar nada) | ❌ |
| Que se reinicie solo si se cae | ❌ |
| Registros que se borren o compriman solos | ❌ |
| Cómo actualizar el servidor sin perder la base | ❌ |
| Aviso de mantenimiento a los jugadores (13/0f del sistema) | 🟡 el mensaje existe; falta el comando |

---

## Plan por etapas

| Etapa | Qué incluye | Para quién | Estado |
|---|---|---|---|
| 1. Cerrar lo local | Puntos 1 y 4 en verde | Solo nosotros | 🟡 |
| 2. Sin grabaciones | Punto 2 completo | Solo nosotros | ❌ |
| 3. Red local | Punto 5 con 2 PCs en casa | Nosotros | ❌ |
| 4. Beta cerrada | Puntos 5–7 lo mínimo, 4 a 16 amigos | Amigos | ❌ |
| 5. Lo que falta del juego | Punto 3, lo imprescindible | Amigos | ❌ |
| 6. Lanzamiento | Puntos 6, 8 y 9 completos | Todos | ❌ |
