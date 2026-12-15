# Aviso legal

Vale la pena ser claro sobre qué es de quién, porque la diferencia importa.

## Qué es nuestro

El **servidor**: el programa que responde del otro lado cuando el juego se conecta. Está en `servidor/`,
junto con sus herramientas, las pruebas y la documentación de `documentacion/`.

Se escribió desde cero. El método fue grabar **sesiones propias** en el servidor privado *Wolf Veterano*
(con permiso de su administración, que está de acuerdo con este objetivo de preservación), mirar qué
mensajes manda el cliente y qué espera recibir, y escribir un programa que conteste eso. **No hay código de
Softnyx adentro**, ni descompilado ni copiado.

Eso es lo único que licenciamos, y va bajo [AGPL-3.0](LICENSE).

## Qué no es nuestro

Todo el juego:

- el cliente y sus ejecutables (`WolfVeterano.exe`, `Wolfteam.bin`, las `.dll`)
- los archivos de contenido (`wolf.xfs`, `sound.xfs`) y todo lo que traen adentro
- los gráficos, modelos, sonidos, voces y mapas
- las tablas del juego (artículos, tienda, paquetes)
- la semilla del cifrado, que está dentro del cliente

Nada de eso está en este repositorio, ni lo va a estar. Pertenece a **Softnyx Co., Ltd.** Por eso
`servidor/extraer_datos.py` saca las tablas **de tu propia copia del juego** en vez de bajarlas de acá, y
la semilla y las grabaciones las pone cada uno.

La marca **sigue teniendo dueño activo**: WolfTeam sigue publicado por Softnyx. Esto es un proyecto de
preservación hecho por fans, no un juego sin dueño. Si el dueño pidiera bajarlo, tendría derecho a hacerlo.

## Datos de las personas

Las grabaciones del online tienen datos de las cuentas de quien graba (nombre de jugador, partidas, chat).
**Nunca entran al repo.** El grabador descarta el mensaje de inicio de sesión (la contraseña cifrada) antes
de guardar nada. En el código y la documentación, las cuentas de prueba se llaman `CuentaA01` y
`CuentaB02`, y los demás jugadores `JugadorNN`.

## Este proyecto no cobra

Nunca. Ni artículos, ni VIP, ni ventajas pagas, ni "apoyos" que den algo a cambio.

Cobrar por revivir el juego de otro es exactamente lo que convierte un proyecto de fans en algo
indefendible. Si levantas tu propio servidor con este código, la AGPL te deja hacer lo que quieras,
incluso cobrar; pero entonces tus jugadores tienen derecho a tu código.
