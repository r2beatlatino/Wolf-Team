# Jugar con dos PC en la misma casa

Una PC hace de servidor (PC 1) y en las dos se juega. Hace falta que estén en la misma red de casa (cable o WiFi). La PC 2 no necesita instalar Python, ni permisos de administrador para el servidor, ni grabaciones.

| Paso | Dónde | Qué hacer |
|---|---|---|
| 1 | PC 1 | `python jugar.py --para-otra-pc C:\WolfOtraPC --con-juego CuentaA01` arma la carpeta con todo: el juego, Python, la IP de la PC 1 y un botón por cada cuenta que escribas |
| 2 | PC 1 → PC 2 | Copiar esa carpeta entera (unos 3 GB, por USB o red) |
| 3 | PC 1 | `python jugar.py` → **Levantar servidor** |
| 4 | PC 2 | Abrir `JUGAR.bat`: arriba debe decir "Servidor en … : funcionando" |
| 5 | PC 2 | Elegir **Pantalla completa** (una cuenta) o **En ventana** (varias). Escribir el nombre de la cuenta y **Jugar con otra cuenta** |
| 6 | PC 2 | Si Windows pregunta por la red, **Permitir** (o `PERMITIR_RED.bat` como administrador) |
| 7 | Las dos | Crear sala en una, entrar desde la otra y jugar una partida |

## Si algo falla
| Qué se ve | Por qué | Qué hacer |
|---|---|---|
| "no contesta" en la PC 2 | Servidor apagado, cambió la IP de la PC 1 o su firewall no deja entrar a `python.exe` | Levantar el servidor; poner la IP nueva (`ipconfig` en la PC 1); en el firewall de la PC 1, permitir `python.exe` en el tipo de red que se use |
| Entran a la sala pero en la partida no se ven | La partida va directa entre los dos juegos (UDP) y un firewall la corta | Permitir `Wolfteam.bin` en las dos PC |
| Al abrir el lanzador oficial en la PC 2 dice que un archivo cambió | `server.txt` apunta a la PC 1 | Borrar la IP en `jugar.py`, Guardar y abrir una vez el juego (vuelve el original), o dejar que el lanzador lo repare |

## Cómo funciona
- En la PC 1 no cambia nada: WinDivert desvía el juego al servidor local.
- En la PC 2, `jugar.py` escribe la IP de la PC 1 en `server.txt` (el original queda en `server.txt.veterano`).
- El servidor cambia su propia IP en los mensajes que dicen a dónde conectarse (11/01, 11/05, 13/01, 13/09, 05/0c), solo para las
  conexiones que vienen de otra PC.
- Cada juego avisa su IP de casa en 12/00, y con ella se encuentran entre sí en la partida.

**Solo para casa:** el servidor local no comprueba contraseñas. No abras sus puertos en el router.
