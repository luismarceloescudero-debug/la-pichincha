# Spec 072: el cargador de modulos no deja la pagina a medias

Auditoria del 03/12/2026, mejora 1 de 3. Origen: Sentry LA-PICHINCHA-5, 6 y 8 (30/11 y 01/12; issues #38, #39 y #40
del repo de correo).

## Problema

`index.html` agrega los 27 modulos de `js/` con `async=false` (orden de ejecucion fijo, descarga en paralelo). Si uno
no llega (red del celular que se corta), el navegador sigue con los siguientes: `ofertas.js` corre sin `Titulo`,
`indice-ofertas.js` sin `Ofertas`, `consulta.js` llama `Titulo.de`... Resultado en Sentry:
`Ofertas is not defined`, `Cannot access 'calcularOfertas' before initialization`, `reading 'mismaConfiguracion'`,
`Titulo is not defined`. La persona ve la pagina pintada pero con partes que no responden, sin ningun aviso.

## Que se hace

1. **Precarga en paralelo**: un `<link rel="preload" as="script">` por modulo, asi la descarga sigue siendo en paralelo.
2. **Ejecucion en fila**: cada modulo se agrega recien cuando el anterior cargo (`onload`). El orden es el de la lista.
3. **Un reintento**: si un modulo da `onerror`, se pide una vez mas con `?r=1` (saltea la copia fallida).
4. **Si igual falla**: se frena la fila (no se agrega ningun modulo siguiente), aparece un cartel fijo
   `#carga-fallida` con `role="alert"`, el texto «No se pudo cargar toda la pagina» y un boton «Recargar», y se lanza
   **un** error `Modulo sin cargar: js/<nombre>.js` (lo levanta `js/errores.js` y llega a Sentry como un solo evento claro).
5. Sigue igual: espera a la primera pintura (o a `load`), lee la lista del `<script id="modulos">` anterior (anti DOM
   clobbering) y el build del artifact lo saca (`actualizar.CARGADOR`).

## Criterio de exito (medible)

- `tests/js/cargador.test.js` corre el cargador real de `index.html` con un documento falso:
  - todos cargan -> se ejecutan los 27 en el orden de la lista;
  - `js/titulo.js` falla una vez -> se reintenta con `?r=1` y la fila termina completa y en orden;
  - `js/titulo.js` falla dos veces -> ningun modulo posterior se agrega, aparece `#carga-fallida` y se lanza un solo
    error que nombra `js/titulo.js`.
- Los tests fallan con el cargador de `main` (sin reintento ni freno).
- e2e `csp.spec.js` sigue verde (sin violaciones de CSP: el cargador nuevo lleva su hash, `python actualizar.py --build`).
- Suites de Python y JS en verde.

## Invariantes

- Nunca se ejecuta un modulo si uno anterior de la lista no cargo.
- Nunca se pide un modulo mas de 2 veces.
- Fila E12 en `docs/errores-conocidos.md` con guardia en `tests/js/cargador.test.js`.

## Casos borde

- Pestana de fondo sin evento de pintura: arranca en `load` (como antes).
- Navegador sin `PerformanceObserver`: idem.
- El cartel no depende de `sitio.css` (estilo en linea; `style-src` admite `'unsafe-inline'`).
