# Spec 070: el lector del indice (cada campo por su nombre)

Mejora 2 de 3 del plan de organizacion del 01/12/2026 (ver spec 069); terminada en la auditoria del 03/12.

## Problema

Cada producto de `indice.json` es una lista de 14 campos y 13 scripts los leian por posicion (`f[1]` precio, `f[6]`
baja propia, `f[8]` sellos...). Un numero equivocado no da error: muestra un dato en el lugar de otro.

## Que se hace

- `fila_indice.py` (Python) y `js/fila.js` (Node y navegador, global `Fila`): un lector por campo (`nombre`, `precio`,
  `url`, `tienda`, `via`, `lista`, `antes`, `imagen`, `sellos`, `modelo`, `desde`, `baja7`, `baja31`, `vendido`) y
  `tieneSello`/`esInternacional`. Devuelven el valor tal cual (sin defaults): reemplazan `f[i]` sin cambiar conducta.
- Migrados los scripts de servidor: cobertura, diagnostico_enlaces, filtrar_indice, generar_consultas, generar_feed,
  generar_ganadores, generar_info, generar_paginas, generar_series, guardia, indexar, modelo, radar.
- **El formato de `indice.json` NO cambia.** El codigo del navegador (`js/*.js`) se migra despues, de a un archivo.

## Criterio de exito

- `tests/test_fila_indice.py`: el orden de `CAMPOS` es el mismo en `indexar.CAMPOS`, `fila_indice.py` y `js/fila.js`;
  cada lector lee su posicion; los 13 scripts migrados no cuentan posiciones de una fila (guardia que fallaba antes).
- Suites JS y Python en verde, sin cambiar ningun test de comportamiento.
