# Spec 069: un lector por tipo de tienda

Mejora 1 de las 3 del plan de organizacion decidido el 01/12/2026 (las otras: 070 lector del indice, 071 reglas en un
solo lugar).

## Problema

`indexar.py` tenia 1.523 lineas: la forma de leer cada tipo de catalogo (paginas HTML, API JSON, WooCommerce, VTEX, JSON
estatico, feed de Google) estaba mezclada con lo que decide que se publica (reintentos, historial, bajas, salud, freno
global). Para tocar como se lee una tienda VTEX habia que navegar el archivo entero, y `leer_catalogo` elegia el lector
con una cadena de `if tipo == ...`.

## Que se hace

1. **Carpeta `lectores/`**, un modulo por `catalogo.tipo` de `tiendas.json`:
   `listados.py` (HTML), `api.py`, `woocommerce.py`, `vtex.py`, `catalogo_json.py` (tipo `json`; no se llama
   `json.py` para no tapar a la biblioteca estandar) y `feed.py`. Mercado Libre sigue en `mercadolibre.py`.
2. **Misma forma para todos**: `leer(tienda, max_paginas=TOPE_PAGINAS, desde_pc=False) -> [productos]`. VTEX y feed
   aceptan ademas `pedir=` (y feed `ahora=`) por nombre, para el diagnostico y los tests.
3. **`lectores.POR_TIPO`** es el unico lugar que conoce los tipos; `lectores.leer(tienda, ...)` elige y llama.
   `indexar.leer_catalogo` solo delega en el.
4. **`lectores/red.py`** es el unico que va a la red (`bajar`, `UA`, `PAUSA`, `BLOQUEOS`, `BloqueoCloudflare`).
   Los lectores llaman `red.bajar(...)`, asi un test lo reemplaza en un solo lugar (`mock.patch.object(red, "bajar")`).
   `indexar.bajar` queda como un pase a `red.bajar`.
5. **`lectores/comun.py`**: lo que comparten (numeros, nombres enriquecidos, URLs, imagen, sellos, robots.txt, pausas,
   colores de consola).
6. **Nombres de antes**: `indexar` sigue exponiendo `indexar_listados`, `indexar_vtex`, `tarjetas`, `robots_permite`,
   etc. (los usan tests, `relevo_pc.py`, `diagnostico_enlaces.py`, `radar.py`, `tests/capturar.py`).
7. **CI**: la clave de la cache de `indice.json` suma `lectores/**` (un cambio en un lector invalida el indice guardado
   igual que antes lo hacia un cambio en `indexar.py`).

## Criterio de exito (medible)

- **Mismo indice**: con las mismas respuestas de las tiendas, los lectores devuelven **exactamente** lo mismo que el
  `indexar.py` de `main` (03881e7). Prueba: `tests/fixtures/lectores/casete.json.gz` (respuestas reales del 01/12 de
  7 tiendas, una por tipo, achicadas a 15 productos por lista) y `referencia.json` (lo que devolvio el codigo de main);
  `tests/test_lectores.py::Referencia`. Si sale distinto, el PR no se mergea.
- `indexar.py` baja de 1.523 a menos de 900 lineas.
- Suites de Python (952) y JS (868) en verde; cobertura de Python >= 85 %.

## Invariantes (como tests, `tests/test_lectores.py`)

- Hay un lector por cada `catalogo.tipo` de `tiendas.json`.
- Todos los lectores tienen la forma `(tienda, max_paginas, desde_pc, ...)` con valores por defecto.
- `leer_catalogo` no compara tipos (`== "..."`): pasa por `lectores.leer`.
- Ningun modulo de `lectores/` importa `indexar` (sin ciclos) y solo `red.py` llama a `urlopen`.
- `indexar.bajar` pasa por `red.bajar`.

## Casos borde

- `python indexar.py` corre como `__main__`: por eso los lectores no importan `indexar` (cargaria una segunda copia).
- El orden de `"sellos"` en `tiendas.json` cambia las letras de un producto («oe» o «eo»): la referencia guarda la
  configuracion sin ordenar claves.
- Un tipo desconocido se sigue leyendo como `listados`, como antes.
- El relevo de la PC corre desde un clon fijo en el tag `relevo-pc-vN`: toma este cambio recien cuando se mueva el tag.

## Regrabar la referencia

Solo si cambia **a proposito** lo que lee un lector: `python herramientas/grabar_lectores.py grabar CASETE.json.gz`
(con red, ~6 minutos, ~20 MB fuera del repo) y despues `python herramientas/grabar_lectores.py reducir CASETE.json.gz`.

## Fuera de alcance

- Cambiar como lee una tienda, sumar tiendas, tocar FullH4rd, Mercado Libre, Instagram o Telegram.
- El formato de `indice.json` (no cambia).
