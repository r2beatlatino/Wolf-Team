# Modos de juego y rangos (referencia para el servidor local)

Fuente: revisión de los datos del cliente WolfTeam **oficial** (Softnyx, instalado aparte, solo lectura) comparado
con el cliente del Veterano, más las grabaciones online. Resumido con nuestras palabras; ningún archivo del cliente
entra al repo (CONTRIBUIR.md). Estado: ✅ grabado/programado · 🟡 visto en datos, sin grabar · ❌ falta.

## Rangos

- El Veterano trae **67 rangos (0–66)**; el oficial **86 (0–85)**. Cada rango = insignia + fondo (4 fondos =
  Junior / normal / Senior / Top). El nivel lo manda el **servidor**; el cliente solo lo dibuja.
- Nombres del Veterano: 0 Recluta … 61 **General de la Armada** (nivel de todas las cuentas del Veterano) … 62–66
  "Superior" (en la wiki de Aeria: los 5 rangos más altos se dan por puesto en el ranking, con más de 14.215.000 GP).
- Solo en el oficial: 57–60 Coronel Especial de Batalla, y del 71 al 85 los generales **de Unión, Imperiales y
  Absolutos** (las insignias con **diamantes**). El cliente del Veterano no tiene esas imágenes: no se pueden mostrar.
- **Tabla de experiencia por nivel: no está en ningún cliente** (buscada en los datos, el exe desprotegido y
  CShell). En el servidor local usamos una tabla nuestra (`cuentas_db.exp_para_nivel`, SUPUESTO): 1.000.000 = nivel 61.
- Insignia **GM**: la elige el cliente si la cuenta tiene permiso de administrador ("Master"); el byte que lo marca
  no está grabado (no tenemos una cuenta GM).

## Modos (misión y regla de victoria)

| Modo | Cómo se gana | Opciones de la sala (oficial) | Estado |
|---|---|---|---|
| Deathmatch (y variantes cuchillo, pistola, francotirador, granada, armas pesadas, lobo vs lobo) | Más kills al acabar el tiempo o llegar a los puntos. Matar al **mejor del equipo que va ganando vale 2 puntos**. Empate al acabar: muerte súbita | 10–40 min; 40–160 puntos (100 por defecto) | ✅ (falta la regla de los 2 puntos) |
| **Conquest** (el de banderas grabado) | Capturar las 5 bases gana la ronda; al acabar el tiempo gana quien tenga más; empate → la siguiente captura **o la primera kill** decide (EX-Conquest 23:55:47). Primero en N rondas. Cada base capturada da **WP continuo** a todo el equipo | 3–4 min por ronda | 🟡 programado (falta verlo en el juego). Gana el primero en N rondas (opción de la sala) |
| EX-Conquest | Como Conquest, humanos y lobos mezclados. Mismos mensajes que Conquest (modo 0x41); ser lobo no pasa por el servidor | 3–4 min | 🟡 grabado (20/11 23:47) y programado; falta verlo en el juego |
| Wolf Conquest / WolfWar | Conquest con equipos humano/lobo o lobo/lobo | 3–4 min | 🟡 |
| Destrucción | Rojo planta la bomba en B1 o B2 y la defiende hasta que explota (40 s, la hace explotar el servidor); Azul lo evita, la desactiva o gana si se acaba el tiempo sin bomba. Primero en N rondas; cambio de lado tras la ronda N-1 | 1–3 min por ronda | 🟡 grabado (20/11) y programado; falta verlo en el juego |
| Ice Hold | Eliminar al equipo rival; los muertos quedan congelados y **los compañeros vivos pueden revivirlos**. Al acabar el tiempo gana el equipo con menos congelados. Primero en N rondas (modo 0x20) | 2–3 min | 🟡 grabado con 3 jugadores (21/11) y programado; falta verlo en el juego |
| Hero match | Cada equipo tiene **vidas limitadas**; al gastarlas, el de mejor puntaje pasa a ser **héroe**; gana quien elimine al héroe rival | 2–3 min | 🟡 |
| Capture the Flag | Robar la bandera rival y llevarla a la base propia; el que la lleva es más fuerte pero visible | 8–14 min; 20–50 puntos | 🟡 |
| WolfHunt (Revolt, Counter Attack, Dominate) | Lobos (rojo) convierten a todos los humanos; humanos (azul) eliminan a todos los lobos | — | 🟡 |
| Match Point (ladder) | Primero en 100 puntos; volar la gema rival da 70 | — | 🟡 |
| Celebrity Rescue | Dominar 5 sectores y rescatar a la celebridad | — | 🟡 |
| Wolf Rush / Boss / Infinity, AI, Survival, Tutorial | Cooperativos contra la IA (oleadas, jefe) | 15–30 min | 🟡 |

Configuración de sala (16/0c): resto[0] parece el **mapa**, resto[1] el **modo** (Conquest = 01, Deathmatch = 02,
Destrucción = 04, EX-Conquest = 0x41, Ice Hold = 0x20, Cacería de Wolf = 0x80) y resto[5] las **rondas para ganar** en los modos por rondas (05 por defecto).
Los identificadores internos de modo del oficial van por familias (1000 Deathmatch, 2000 Conquest, 3000
Destrucción, 4000 Ice Hold, 5000 Hero, 9000 CTF…); falta casarlos con el byte de la sala.

## El mensaje de kill (16/34)
Lo manda **el que muere**: [número del que mata][número del que muere][1 = vale doble]. El 16/35 repite esos
dos números al final. En todos los marcadores (16/35, 16/27) el lado "a" es el **equipo 1** (Ice Hold 21/11).

## Pendiente para el local
1. Ver Conquest y Destrucción en el juego local.
2. Grabar y programar Ice Hold y Cacería de Wolf. El Veterano online solo tiene 6 modos: Deathmatch, Conquest,
   EX-Conquest, Cacería de Wolf, Destrucción e Ice Hold (no hay CTF ni Hero).
3. Regla de los 2 puntos en Deathmatch.
4. Probar la cuenta GM buscando el byte en local.
