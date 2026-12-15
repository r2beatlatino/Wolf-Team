# Contribuir

Servidor abierto de Wolf Team. Lo más útil es **arreglar algo que se ve jugando**: una compra que no llega,
un personaje que no queda equipado, una sala que no se actualiza, un modo que no termina bien.

## Las ramas

```
  tu rama  ──PR──▶  develop  ──(cuando anduvo bien jugando)──▶  main
```

- **`develop`** es lo próximo, y ahí van **todos los PR**.
- **`main`** es lo estable: lo que ya se probó jugando. Solo se fusiona ahí desde `develop`.
- **Cada tarea** va en una rama propia (`ropa-personaje`, `modo-icehold`…) que sale de `develop`.

## Paso a paso

0. La primera vez: `pip install -r requirements.txt` y las tablas del juego desde tu cliente
   (no están en el repo):

   ```bash
   python servidor/extraer_datos.py
   ```

   Busca el juego en `%USERPROFILE%\Desktop\wolfteam veterano\WolfVeterano`; si está en otro lado,
   pon la carpeta en la variable `WV_JUEGO`. La semilla del cifrado va en `datos/` (ver `datos/LEEME.md`).

1. Una rama desde `develop`:

   ```bash
   git checkout develop
   git checkout -b mi-arreglo
   ```

2. Cambia lo que haga falta y **corre las pruebas** (desde `servidor/`):

   ```bash
   python pruebas/test_inventario.py
   python pruebas/probar_nada_prohibido.py
   ```

   La mayoría compara contra **tus grabaciones** (`servidor/proxy-game-*`, hechas con el grabador).

3. **Pruébalo jugando**: el servidor local con `launcher.py` y una segunda cuenta en Sandboxie.
4. `git push` y abre el **PR contra `develop`**. Cuenta qué arregla y cómo lo probaste.

## Cómo se escriben los commits

- Primera línea: **`Área: qué cambia, dicho como se ve`**. Ejemplos: `Inventario: la ropa del personaje
  queda puesta al volver a entrar`, `Tienda: …`, `Pride: …`, `Pruebas: …`.
- Debajo, si hace falta, una lista con `-`: qué se midió, qué se cambió, qué queda sin confirmar.
- Una suposición se dice como suposición (PROBABLE / SUPUESTO); lo medido, como medido.
- Firma tus commits con el correo **noreply** de GitHub (Settings → Emails), no con tu correo real.

## Las reglas

- **Medir antes que deducir.** Si un campo de un mensaje es una suposición, dilo en el comentario.
- **Toda prueba lleva su revés**: el caso que TIENE que fallar. Una prueba que nunca puede fallar no
  prueba nada.
- **Toda tabla de pruebas lleva su estado**: ✅ funciona (visto en el juego), ❌ no funciona,
  ⬜ sin confirmar. «Sin error en el servidor» es ⬜.
- ⛔ **Nada del cliente del juego entra al repo**: ni `wolf.xfs`, ni `.exe`/`.dll`, ni texturas
  (`.dtx`), ni sonidos, ni los iconos que se sacan de ahí, ni las tablas extraídas del cliente.
- ⛔ **Nada de datos personales ni de partidas reales**: ni bases (`*.db`), ni grabaciones
  (`proxy-game-*`, `*.jsonl`), ni la semilla del cifrado, ni contraseñas, ni emails, ni rutas con el
  usuario de Windows, ni **nombres de jugadores reales**: las cuentas son `CuentaA01`, `CuentaB02` y los
  demás `JugadorNN`.
- `servidor/pruebas/probar_nada_prohibido.py` revisa las dos últimas (y corre solo en cada PR). Si salta,
  no es para molestar: un dato que entra al historial de git no sale más.
