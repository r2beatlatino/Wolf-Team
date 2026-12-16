# Mapa completo del juego (todo lo que el servidor local tiene que cubrir)

Sacado de las **291 ventanas** que define la interfaz del cliente Veterano (wt_interface/attributes), agrupadas por
área. Estado: ✅ grabado y programado (visto en el juego) · 🟡 programado, falta verlo en el juego · 📼 grabado sin
programar · ❌ ni grabado ni programado. Las reglas de cada modo: [modos_y_rangos.md](modos_y_rangos.md).

## 1. Entrada
| Qué (ventanas) | Estado |
|---|---|
| Título, login, lista de servidores, carga (title, serverlist, load, popupwndconnecting) | ✅ |
| Contraseña de sala (passwordmessagebox) | ✅ |

## 2. Lobby y canal
| Qué | Estado |
|---|---|
| Lista de salas, crear sala, lista de jugadores (fieldlistscreen, createfield, channeluserbutton) | ✅ |
| Perfil propio y ajeno, récord (userinfopropertypage, theotherspropertypage, userrecord) | ✅ |
| Menú del clic derecho sobre un jugador (usercontextmenu) | 🟡 parte (perfil, amigo, mensaje); falta revisar cada opción |
| Invitar a sala (gameinvitewindow, gameinvitemessagebox) | ❌ |
| Ranking general y personal (rankingpage, wolftotalrankingpage, wolfmyrankingbutton) | 🟡 es una página web: la sirve `ranking_web.py` |
| Eventos del día: lista y detalle (13/64 → 13/65, 13/6c → 13/6d), eventos.py + eventos.json | 🟡 programado (igual a la grabación); falta verlo en el juego y cómo se entrega el premio |
| Botín de evento, promociones (looteventdlg, wolfpromotiondialog) | ❌ |
| Cupones (wolfcouponsystem) | ➖ no aparece en el Veterano online (usuario, 21/11) |
| Campamentos / facciones con donaciones y ranking (wolfcamp*), faccion.py + faccion.json | 🟡 programado leyendo el cliente: el oficial no contesta 13/84, allí tampoco se abre |
| Retos y emblemas (13/4c, 13/52, 13/58, 13/4e), retos.py + retos.json | 🟡 igual a lo grabado; contados: headshot, bomba y caja |
| Escuelas / academias (schoolsearch, schoolbutton) | ❌ |
| Notas, publicidad, web (memotext, advertisementmessage, webpopup, snspopup) | ❌ (no imprescindible) |

## 3. Mensajería (buddy)
| Qué | Estado |
|---|---|
| Amigos: agregar, en línea, borrar, chat (buddychatbox, buddyuserbutton, buddymsg*) | ✅ |
| Perfil desde la mensajería | 🟡 |
| Reconexión del buddy, amigo en partida (buddyreconnect, gamebuddy) | ❌ |

## 4. Pride (clan)
| Qué | Estado |
|---|---|
| Crear, buscar, solicitar, aceptar, miembros, disolver (pridemakemessagebox, pridesearch, pridejoinrequest, pridememberspropertypage) | ✅ |
| Administración: expulsar, sub-master (prideadmin*) | 🟡 |
| Memo del pride, cambiar nombre (pridememo*, expridenamemessagebox) | ❌ / 📼 (comprado) |
| Logo: crear, comprar, menú (pridemark*) | ❌ |
| Escudos / emblemas: desafío, delegar, tener (crest*) | ❌ |
| Batallas, puntajes, gráficos de pride (pridebattle*, pridematch*, pridemoderate*) | ❌ |
| Cadena de pride (pridechain*) | 🟡 17/48 y 17/46 leídos del cliente |
| Ladder de pride, torneo, misiones (prideladder*, pridetournament*, pridemission) | ❌ |

## 5. Personaje e inventario
| Qué | Estado |
|---|---|
| Inventario, equipar armas, sets (inventory, equipmentpropertypage, myitem*) | ✅ |
| Personajes rojo/azul, ropa del personaje (charequipmentpage) | 🟡 (rojo/azul ✅) |
| Habilidades del lobo (abilityequipmentpage) | 🟡 (Wolf Special Ability se compra; falta equipar) |
| Usar artículos (Reset, Change Call Sign, de partida) | ✅ / 🟡 |
| Comparar, rendimiento, información de artículo (itemcompare, itemperformance, iteminfo) | ✅ (lo dibuja el cliente) |
| Cambiar a permanente (permanetitemchangeinfo), ampliar ranuras de personaje (characterslotextension) | 📼 ranura extra comprada / ❌ |
| Personajes permanentes NUESTROS (personajes_permanentes.json, hacer_permanente.py) | 🟡 |
| Mejorar arma (itemupgrade*) | ✅ |
| Forja ("Item Forge", WForgeSection): es la ventana de la ruleta, 14/50 a 14/61 (`ruleta.py`) | 🟡 programada; falta verla en el juego |
| Hitbox grande (bighitbox*) | ❌ |

## 6. Tienda
| Qué | Estado |
|---|---|
| Tienda Cash y WC, paquetes, recomprar (shop, shoppropertypage, wolfpackage*) | ✅ |
| EX ITEM, cajas Lucky/Jackpot (exitemshoppropertypage) | ✅ |
| ONE A DAY (onedayshoppropertypage) | 🟡 programada (leída del cliente); falta verla en el juego |
| Premium / VIP lounge / mejores compradores (premiumshoppage, viplounge/*) | ➖ el cliente trae las pantallas, pero no aparece en el Veterano online (visto por el usuario 21/11): no se mapea |
| Carrito y "comprar ya" (basket*, buynow*) | ➖ no aparece en el Veterano online (usuario, 21/11) |
| Regalar desde la tienda (giftreceiverinputbox, giftreceiverconfirmbox) | 🟡 (el Veterano lo tiene desactivado) |
| Caja de regalos: ver, aceptar, desechar (giftbox, giftdetailbox) | ✅ / 🟡 |
| Errores de compra | ❌ al final |

## 7. Sala y partida
| Qué | Estado |
|---|---|
| Sala, listo, equipos, expulsar, master (game section, kickwindow) | ✅ |
| Votación para expulsar (kickprocesswindow) | 🟡 programada (leída del cliente); falta verla en el juego |
| Partida Deathmatch: marcador, reloj, kills, fin, resultados (hudscore, hudtimer, gameresultwindowdlg) | ✅ |
| Conquest: banderas, rondas, empate, abandono (hudstartround, hudwinloss) | 🟡 programado (igual a la grabación byte a byte); falta verlo en el juego |
| Destrucción: bomba, rondas, cambio de lado | 🟡 grabado y programado; falta verlo en el juego |
| EX-Conquest (igual que Conquest, modo 0x41) | 🟡 grabado y programado; falta verlo en el juego |
| Ice Hold: congelar, revivir, eliminación, tiempo; entrar a partida empezada | 🟡 grabado (3 jugadores) y programado; falta verlo en el juego |
| Cacería de Wolf: aviso "se necesitan al menos 4 listos" | 🟡 programado |
| Cacería de Wolf jugada (4 o más) | 🟡 programada (leída del cliente); falta verla en el juego. Hero y CTF no existen en el Veterano online |
| Mochila y caja de suministros (hudbackpack, hud_supplybox), Power Master (hudpowermaster) | ❌ |
| Espectador / observador (hudobserve, hudcontestobserver): entrar como observador, mirar la partida | 🟡 grabado (21/11 15:49) y programado; falta verlo en el juego |
| Iniciar sin rival: 16/19 a3 + ab (no empieza) | 🟡 grabado y programado |
| Opciones del juego (gameoption, *propertypage) | ✅ (son locales del cliente) |
| Tutorial (hudtutorial*, tutorialresult) | ❌ el botón queda sin función en local (`WT_SIN_TUTORIAL`) |
| Reglas propias de sala en el nombre: [SE] sin especiales, [R10-30] / [R20+] rango (reglas_sala.py) | 🟡 (falta la lista de especiales) |

## 8. Ladder, IA y otros
| Qué | Estado |
|---|---|
| Ladder 1 contra 1 / por equipos (ladder/*) | ❌ |
| Modos contra la IA, Wolf Rush, recompensas (pvemode*, aisquadbonus, wolfairewardbox*) | ❌ |
| Ascenso de rango (wolfpromotiondialog) y niveles | 🟡 (tabla de Softnyx programada) |
| Cuenta GM (insignia) | ❌ |

## Prioridad sugerida
1. Ver Conquest en el juego → 2. grabar Destrucción, Ice Hold, Hero y CTF → 3. invitar a sala y votación de expulsión
→ 4. pride: logo, memo, escudos → 5. ranking → 6. ladder e IA.
