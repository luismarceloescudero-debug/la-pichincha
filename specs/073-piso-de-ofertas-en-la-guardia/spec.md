# Spec 073: «sin ofertas hoy» con piso

Auditoria del 03/12/2026, mejora 2 de 3. Origen: issue #320 (guardia del indice).

## Problema

`guardia.js` da alarma si una categoria tenia ofertas ayer y hoy tiene 0. Con alarma, la corrida no publica el canal de
Telegram (D5). «PCs completas» oscila entre 0 y 2 ofertas por dia: el 03/12 dos corridas seguidas (47022208090 y
47043942007) se quedaron sin canal por «PCs completas: sin ofertas hoy (ayer 2)». La regla de E08 (alarma repetida no
frena) no alcanza porque el numero de «ayer» cambia y el texto de la alarma no se repite igual.

## Que se hace

- Constante `MIN_OFERTAS_AYER = 5` en `guardia.js`: «sin ofertas hoy» solo es alarma si ayer la categoria tenia al menos 5.
- El resto de las alarmas no cambia.

## Criterio de exito (medible)

- `tests/js/guardia.test.js`: con ayer 1, 2 o 4 y hoy 0 no hay alarma; con ayer 5 y hoy 0, si. Fallan sin el cambio.
- Con los datos de la corrida 47022208090 (PCs completas ayer 2 -> hoy 0, el resto sin alarmas) la guardia sale con 0.
- Suite JS en verde.

## Invariantes

- Una caida real (Smartphones 15 -> 0, Monitores 23 -> 0) sigue frenando Telegram.
- Fila E13 en `docs/errores-conocidos.md`.
