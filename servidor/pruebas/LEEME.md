# Pruebas automáticas del servidor local

Copia de las pruebas (antes en la carpeta temporal de la sesión). Se corren con Python:

    python pruebas\test_recorrido.py

Cada prueba usa su propia base temporal: o pone `WV_CUENTAS_DB`, o empieza con `import _base_temporal`. Sin eso
escribiría en la base real (`servidor/datos/cuentas_local.db`); `probar_nada_prohibido.py` lo comprueba.

| Prueba | Qué cubre |
|---|---|
| test_bloque2.py | salas (crear, unirse, equipos, listo, opciones, expulsar, master) |
| test_bloque3.py | perfil ajeno, lista del lobby, chat del lobby, cambio de pantalla |
| test_partida.py / test_fin.py | partida, fin por tiempo/puntos/empate, resultados |
| test_cuentas.py | cuentas locales, perfil, resultados por jugador |
| test_cfg.py | config de sala contra las salas grabadas |
| test_inventario.py | inventario, tienda, WC, paquetes, cajas (contra GUION y GUION2) |
| test_regalos.py | buzón de regalos |
| test_amigos_pride.py | amigos (buddy) y pride (contra GUION, PARTIDA y GUION2) |
| test_comandos.py | comandos del chat: !reclamar, !desechar, !submaster, !quitarsub |
| test_master_pride.py | el MASTER se reconoce aunque su nombre no tenga 9 letras (botones Aceptar y Rechazar) |
| test_ventanas.py | 4 juegos abiertos seguidos: dos arriba y dos abajo, sin encimarse |
| test_listos.py | al iniciar entran solo el master y los Listo |
| test_integracion.py | módulos a través del servidor |
| test_recorrido.py | recorrido completo A y B a la vez |
| test_conquest.py | Conquest: banderas, 5 rondas, empate y abandono (contra PERFILES) |
| test_destruccion.py | Destrucción: bomba, desactivar, eliminación, tiempo, cambio de lado (contra DESTRUCCION) |
| test_grabados.py | eventos del día, cantidades 14/28 y armas de sala 14/4d (contra DESTRUCCION y PERFILES) |
| test_votacion_caceria.py | Cacería de Wolf (4 jugadores, rondas, cambio de lado, tiempo) y votación para expulsar |
| test_otra_pc.py | Jugar desde otra PC de la casa: IP del servidor, server.txt y carpeta de `--para-otra-pc` |
| test_icehold.py | Ice Hold (congelar, revivir, tiempo, 5 rondas) y aviso de Cacería (contra MODOS3, 3 jugadores) |
| test_observador.py | observador, iniciar sin rival y 16/86 (contra la grabación del 21/11 15:49) |
| test_reglas_permanentes.py | reglas propias de sala y personajes permanentes |
| test_grabador.py | grabador para un amigo: no guarda el login |
| test_lista_vivo.py / test_pride_listas.py / test_servidores.py | lista de salas en vivo, pride en listas, volver a la lista de servidores |

Los archivos de datos (inv/, *.pkl, *_ref.txt) son capturas descifradas: NO se suben a git. Para que las
comparaciones den igual, los nombres van cambiados por los de siempre (CuentaA01, CuentaB02; mismo largo).
La mayoría compara contra **grabaciones propias** (carpetas `proxy-game-*` en `servidor/`, hechas con el
grabador): sin ellas esas pruebas no corren. Las grabaciones tienen datos de tu cuenta y nunca se suben.
