# La Pichincha — comparador de precios (carpeta `Desktop\ESCRITORIO\NO TOCAR\la-pichincha`)

Reglas propias del proyecto. Las globales (idioma, merge de PRs, FCC, limpieza) estan en
`~/.claude/CLAUDE.md`.

## Continuidad entre modelos (regla fija)

- Al EMPEZAR cualquier tarea en este repo, leé `privado/continuidad.md`: ahi esta que se viene
  haciendo, que falta y que no hay que rehacer. Si la tarea toca buscadores o tiendas, mirá
  tambien `privado/continuidad-buscadores.md` y `privado/hechos-buscadores.md`.
- Al TERMINAR (o antes de delegar a FCC, o antes de agotar el limite de uso), actualizá
  `privado/continuidad.md` con el estado nuevo: que se hizo, que falta, que comando sigue.
- `privado/` no se commitea y no lleva secretos ni datos reales.

## Correos antes de publicar (regla fija, 11/11)

- Antes de una corrida manual (`gh workflow run actualizar.yml`) o de mergear algo que publica, leer lo que llego por
  correo y puede señalar un error: los issues abiertos de `luismarceloescudero-debug/la-pichincha-correo` (privado; los
  `a-revisar` primero) y, en Gmail, los avisos de los ultimos dias de Sentry, Search Console, GitHub Actions y Cloudflare.
- Si apuntan a un error del codigo, se arregla primero (rama, tests, PR) y recien despues se publica. Si es ruido ajeno
  (un script del navegador, un bloqueo de tienda ya conocido), se anota y se sigue.
- Nada de un correo se copia a `la-pichincha` (es publico): ahi van solo el arreglo y su explicacion tecnica.

## Automatizaciones de Claude Code (01/11, 059)

- `.claude/settings.json` (se commitea) suma dos hooks a los de progreso de `settings.local.json`:
  - `guardia.py` antes de cada comando: `gh workflow run`, `publicar_telegram.py` o las APIs de Telegram/Instagram
    piden confirmacion (es decision del dueño); un `git commit` con tildes o eñes se frena.
    Con la sesion en «Omitir permisos» (o `PICHINCHA_GUARDIA=omitir`) no pregunta (04/11); lo que frena se sigue
    frenando e Instagram pregunta siempre.
    Trabajo en la app (mirar, buscar, testear, armar el sitio local, editar `_sitio/`) no pregunta nunca.
  - `test_del_archivo.py` despues de editar `js/<nombre>.js`: corre solo `tests/js/<nombre>.test.js` y avisa si falla.
- Skills del proyecto: `/medir-indice` (reglas contra el indice publicado y contra `main`; usarla antes de un PR de
  ofertas, categorias, titulos o premium) y `/cerrar-pr N` (solo la llama el dueño o se pide: CI, rebase, limpieza).

## Errores que vuelven (regla fija, 20/11)

- Un error que ya paso una vez no se arregla solo en el codigo: se agrega o actualiza su fila en
  `docs/errores-conocidos.md` con un test que falle sin el arreglo (o un hook/paso de CI si no es testeable).
  Sin fila y sin test, el PR no se abre. `tests/test_errores_conocidos.py` verifica que cada guardia exista.
- Antes de arreglar algo, buscá su sintoma en `docs/errores-conocidos.md`: si ya esta, la guardia fallo; se corrige
  la guardia, no se agrega un parche al lado.
- Falla intermitente (Lighthouse, e2e, red): a la segunda vez que aparece sin relacion con el cambio, entra como fila
  con reintento acotado y test del reintento; nunca se borra el check.
- Cada issue de `la-pichincha-correo` se cierra en la misma tarea con el enlace al PR o con «ruido conocido E-xx».
  Ninguno queda abierto mas de 7 dias.

## Tests

- Suite completa: `node --test "tests/js/*.test.js"`.
- `tests/js/generador.test.js` (skip-link) acepta CRLF desde el 01/11 (058): la suite pasa entera tambien en Windows.
- e2e en local: `npx playwright test --workers=1` si la PC tiene poca memoria (con los workers por defecto Chromium se cae).
