# Wolf Team — servidor abierto (preservación)

Servidor para **WolfTeam** (el cliente del servidor privado *Wolf Veterano*), escrito desde cero en Python,
para que el juego se pueda seguir jugando en tu propia computadora cuando el servidor original ya no esté.

- **Qué se puede hacer hoy y qué falta:** [documentacion/protocolo/mapa_completo.md](documentacion/protocolo/mapa_completo.md)
- **Modos de juego y rangos:** [documentacion/protocolo/modos_y_rangos.md](documentacion/protocolo/modos_y_rangos.md)
- **Cómo grabar lo que falta en el online:** [documentacion/GUION_GRABACION.md](documentacion/GUION_GRABACION.md)
- **Para ayudar (ramas, PR, pruebas):** [CONTRIBUIR.md](CONTRIBUIR.md)
- **Aviso legal:** [AVISO-LEGAL.md](AVISO-LEGAL.md)
- **Licencia:** [AGPL-3.0](LICENSE)

## El cliente no está acá

Este repositorio contiene **solo el servidor y sus herramientas**. El cliente (`WolfVeterano.exe`,
`Wolfteam.bin`, `wolf.xfs`, `sound.xfs`), los gráficos, los sonidos y las tablas del juego son de
**Softnyx Co., Ltd.** y no se distribuyen acá. Cada uno usa **su propia copia** del juego.

## Qué tiene

| Parte | Qué hace | Estado |
|---|---|---|
| Entrada, lobby, salas, chat, perfiles, niveles por GP | El recorrido completo hasta la partida | ✅ |
| Deathmatch | Kills, reloj, puntos, muerte súbita, resultados, abandono | ✅ |
| Conquest, EX-Conquest, Destrucción, Ice Hold | Rondas, banderas, bomba, congelar/revivir, cambio de lado | 🟡 programados contra grabaciones reales; falta verlos jugando |
| Inventario, tienda, paquetes, cajas, regalos | Con base de datos local (SQLite) | ✅ |
| Amigos (mensajería) y pride | Agregar, chat privado, crear/buscar/solicitar/disolver pride | ✅ |
| Grabador | Programa para grabar una sesión online sin guardar la contraseña | ✅ |

✅ visto jugando · 🟡 programado, falta verlo en el juego · ⬜ falta. El detalle está en el mapa completo.

## Lo que pone cada uno (nunca se sube)

| Qué | Para qué | Dónde |
|---|---|---|
| El juego instalado | Conectarse al servidor local | variable `WV_JUEGO` (por defecto `~\Desktop\wolfteam veterano\WolfVeterano`) |
| Las tablas del juego | Nombres y precios de la tienda | `python servidor/extraer_datos.py` las saca de **tu** `wolf.xfs` |
| La semilla del cifrado | Hablar el cifrado del juego | `datos/ctx-type3-seed.bin` o variable `WV_SEMILLA` (ver [servidor/broker/SEMILLA.md](servidor/broker/SEMILLA.md)) |
| Una grabación propia | Las respuestas que todavía no están programadas se toman de ahí | carpetas `servidor/proxy-game-*` hechas con el grabador |

## Resumen rápido (Windows)

```bash
pip install -r requirements.txt
python servidor/extraer_datos.py
python jugar.py
```

`jugar.py` abre una ventana con el estado del servidor local (botón **Levantar servidor**) y un botón **Jugar**
por cada cuenta: el juego entra directo, **sin usuario ni contraseña**, y se pueden abrir **varias cuentas a la
vez** (cierra el mutex `SoftnyxWolfTeam.gme` que deja una sola copia). También desde la consola:
`python jugar.py CuentaA01 CuentaB02`. No necesita el lanzador ni la web del servidor original.

**Modo ventana 800×600 con nuestro propio `d3d9.dll`** ([cliente/d3d9/](cliente/d3d9/LEEME.md)): `jugar.py` lo pone en la
carpeta del juego y acomoda cada copia en fila, con marco. El juego no trae modo ventana, y sin él la segunda copia
no puede crear su video. El dll solo hace eso: sin antitrampas ni conexiones; Direct3D escala la imagen.

**Mapas propios** ([cliente/mapas/](cliente/mapas/LEEME.md)): cinco mapas más de Deathmatch (Ice Strike, Torre Tormenta, Helipuerto,
Azotea y Pirámide) que se añaden al menú con `python cliente/mapas/instalar.py`.

El `d3d9.dll` del servidor original ("wvmira") **no se usa** en local: `jugar.py` lo aparta (queda como
`d3d9.dll.veterano`). Lo que trae está anotado en [documentacion/d3d9_del_veterano.md](documentacion/d3d9_del_veterano.md).

**Sin la web del servidor original:** `servidor/firewall_local.ps1 activar` crea una regla de firewall que no deja a
`Wolfteam.bin` llegar a los puertos web (80/443) del servidor original, donde el `d3d9.dll` del Veterano manda los
latidos y avisos de su antitrampas. Los puertos del juego no se tocan. Para jugar **online**: `desactivar`.

Requiere **Python 3.10 o más nuevo** y permisos de administrador para el lanzador y el grabador, que usan
**WinDivert 2.2.2** (se baja de su página oficial y va en `servidor/tools/WinDivert-2.2.2-A/x64/`).

## Este proyecto no cobra

Nunca: ni artículos, ni VIP, ni ventajas pagas. Ver [AVISO-LEGAL.md](AVISO-LEGAL.md).
