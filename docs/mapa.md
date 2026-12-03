# Mapa del repo

Para que una sesion nueva entienda La Pichincha sin perder el hilo: **que corre, en que orden, que archivo
es dueño de que y que tocar para cada cambio comun**. Verificado contra el codigo el 16/10/2026; las
referencias `archivo:linea` son de esa fecha. El **por que** de cada pieza esta en el [README](../README.md)
y el **como se trabaja** en [proceso-de-trabajo.md](proceso-de-trabajo.md): aca solo se enlazan.

Este mapa existe porque el grafo de codigo no ve el pegamento de este repo (workflow YAML, JSON de
configuracion, llamadas por `subprocess`): ver [proceso-de-trabajo.md, seccion 3.2](proceso-de-trabajo.md#32-graphify-medido-el-16102026-no-se-adopta).

## 1. El flujo de una publicacion

`.github/workflows/actualizar.yml` corre todos los dias a las 03:23 UTC, con respaldo a las 05:47 UTC (L14-15), a mano (`workflow_dispatch`,
L10) y en cada push a `main` que no sea solo `.md` (L19). Los pasos van en este orden; los que terminan
en `|| echo "::warning::..."` no voltean la publicacion si fallan.

```mermaid
flowchart TD
    subgraph WF["actualizar.yml"]
        T["tests (tests.yml, L37)"] --> H["checkout rama historial (L47)"]
        H --> A["python actualizar.py (L62)"]
        A --> AC["commit datos.json + index.html si cambio un precio (L66, no en push)"]
        AC --> CA["cache de indice.json, clave hash de indexar.py + lectores/ + tiendas.json (L143)"]
        CA --> IX["python indexar.py --historial historial (L99, continue-on-error)"]
        IX --> HC["commit en la rama historial (L104, solo con 12 paginas)"]
        HC --> SA["python salud.py salud.json (L122, solo schedule)"]
        SA --> PS["armar _sitio: index.html, img, js, css, indice.json (L124)"]
        PS --> PO["node generar_portada.js (L139)"]
        PO --> GP["python generar_paginas.py (L142)"]
        GP --> ER["python enlaces_rotos.py: lo que da 404/410 sale del indice (filtrar_indice.py) y se rearman las paginas"]
        ER --> GS["python generar_series.py (L185): _sitio/series/NN.json"]
        GS --> PA["python publicar_app.py (L190)"]
        PA --> FE["node generar_feed.js (L200)"]
        FE --> VO["python verificar_ofertas.py (ML por su API, WooCommerce por su API, agregador por la tienda)"]
        VO --> FI["python fiabilidad.py (historial/verificacion + _sitio/fiabilidad.json, no en push)"]
        FI --> IN["node generar_info.js (L164)"]
        IN --> GU["node guardia.js (alarma: issue 'guardia' y sin Telegram; si la previa tuvo alarma compara contra previa_valida)"]
        GU --> TG["python publicar_telegram.py (schedule o manual manda; push solo corrige el mensaje del mismo indice; no sale con alarma de la guardia, con la guardia caida, con el indexado fallido (D5) ni en el respaldo de un dia con alarma)"]
        TG --> CB["python cobertura.py (L183)"]
        CB --> UP["upload-pages-artifact _sitio"]
        UP --> DP["job publicar: deploy-pages"]
    end

    DJ[("datos.json")] --> A
    A -- "reinyecta entre los marcadores DATOS" --> IH["index.html"]
    TJ[("tiendas.json")] --> IX
    IX -- "import" --> MOD["historial.py, serie.py, modelo.py, salud.py"]
    IX --> IJ[("indice.json")]
    IX --> SJ[("salud.json")]
    IX --> FJ[("fichas.json y CSV por mes, en la rama historial")]
    SJ --> SA
    SA -- "subprocess gh (salud.py:86)" --> IS["issue salud-fuente"]
    CJ[("consultas.json")] --> GP
    GP -- "subprocess node generar_paginas.js (generar_paginas.py:89)" --> GPJ["generar_paginas.js"]
    IJ --> GPJ
    DJ --> GPJ
    GPJ --> PR["_sitio/precios/ (index.html y feed.xml por pagina, fechas.json con la huella y el lastmod de cada una), sitemap.xml, robots.txt"]
    PA -- "subprocess git rev-parse (publicar_app.py:34)" --> SW["_sitio/sw.js con __VERSION__ estampada"]
    IJ --> GS
    HC --> GS
    IJ --> FE
    FE --> OF["_sitio/ofertas.xml, ofertas.json, hoy/"]
    OF --> TG
    TG --> TEL["canal de Telegram"]
    IJ --> IN
    SJ --> IN
    IN --> EL["_sitio/estado/, legal/"]
    IJ --> CB
    CB --> CJS["_sitio/cobertura.json"]
    ST[("sitio.json")] --> GPJ
    ST --> FE
    ST --> CB
```

Puntos que no se ven en el codigo Python ni JS:

- **`indice.json` no esta en git.** Lo arma `indexar.py` (escribe en `indexar.py:520`) y viaja directo a
  `_sitio/`. Si la fuente falla, se publica el de la cache (L84-91). En un push a `main` solo se rearma
  si no hay cache (L95-98).
- **El historial vive en la rama huerfana `historial`**: un CSV por mes y `fichas.json` (`indexar.py:50`).
  Se trae con un segundo checkout (L47) y se commitea desde ese directorio (L104). Ahi tambien
  `verificacion/AAAA-MM.csv`: una fila por comercio y dia con lo que reviso la verificacion de ofertas
  (`fiabilidad.py`), que se commitea en su propio paso despues de la segunda verificacion.
- **Las series del grafico (D2) no viajan en el indice**: `generar_series.py` (L182) lee el historial ya commiteado y el
  indice final, y deja `_sitio/series/NN.json` en 64 fragmentos; la pagina baja solo el de un aviso cuando se abre su
  historial (`js/vista-historial.js`).
- **JSON-LD (spec 052)**: `nodosDelSitio`/`idsDelSitio` en `generar_paginas.js` definen `Organization` y `Service`; los usan
  `renderAcerca` (`generar_info.js`) y la portada (`index.html`, escrito a mano y vigilado por `tests/js/marcado.test.js`).
  `/precios/` lleva `CollectionPage` + `ItemList` + migas y los referencia por `@id`.
- **Tres llamadas por `subprocess`**: `generar_paginas.py:89` corre `node generar_paginas.js`,
  `publicar_app.py:34` pide el commit con `git rev-parse` y `salud.py:86` abre issues con `gh`.
- **Los generadores de Node reusan los modulos del navegador** con `require`: `generar_paginas.js:14-16`
  carga `js/buscador.js`, `js/analisis.js` y `js/pagina.js`; `generar_feed.js:12` carga `js/ofertas.js`;
  `generar_portada.js` corre los scripts de la pagina en `vm`. Cambiar uno de esos modulos cambia el sitio
  **y** las paginas generadas.
- **`tests.yml` corre dos veces**: en cada PR y como primer job de cada publicacion (L37). Su job
  `lighthouse` arma un `_sitio` propio con el indice publicado y los mismos generadores; su job `e2e` (spec 051)
  arma otro con el indice de prueba de `tests/fixtures/e2e/` (`tests/e2e/armar-sitio.sh`) y corre Playwright.
  Su job `tests` empieza con `actionlint` (version fija y suma verificada) sobre todos los workflows; un workflow
  invalido corta ahi. `tests/test_workflows.py` falla ademas con una clave repetida en un mismo mapa YAML (F0).

## 2. Que archivo es dueño de que

| Tema | Dueño | Lo usan | Tests |
| --- | --- | --- | --- |
| **Fuentes** (tiendas) | `tiendas.json` (una clave por fuente; `catalogo.tipo` elige el lector de `lectores/` (spec 069: `lectores.POR_TIPO`, todos con `leer(tienda, max_paginas, desde_pc)`): `listados`, `json`, `api`, `woocommerce`, `vtex`, `feed` (`indexar_feed`/`item_feed`: el feed de Google Merchant que da la propia tienda con permiso, un solo pedido; Katech desde el 04/11; solo `in_stock` y `new`, en ARS, `g:sale_price` manda, el `g:mpn` de Katech es interno y no se usa; un feed con «Generado» de mas de `FEED_VIEJO_DIAS` falla como fuente; `tests/test_indexar_feed.py`, fixture `tests/fixtures/katech/feed.xml`) o `mercadolibre` (`mercadolibre.py`, spec 026: catalogo de la API oficial por rubro y dominio, vendedor mas barato de `/products/{id}/items`; `indexar.clave_aviso` reconoce el mismo `/p/MLA...` de ComparaYa); `indexar_woocommerce` sirve para cualquier tienda WooCommerce cuyo `robots.txt` no prohiba `/wp-json/wc/`, y con `"paginacion": "categorias"` recorre las categorias de la Store API cuando la tienda corta la paginacion plana, y una categoria cortada otra vez por precio desde cada punta — The Gamer Shop, `indexar_woocommerce_categorias` y `_paginar_woocommerce`; e `indexar_vtex` para cualquier tienda VTEX cuyo `robots.txt` no prohiba `/api/` (`robots_permite`, `categorias_vtex`, `item_vtex`); `python indexar.py --tipo vtex` releva solo esas) | `lectores/` (`listados.py`, `api.py`, `woocommerce.py`, `vtex.py`, `catalogo_json.py`, `feed.py`; `red.py` es el unico que pide a la red: los tests reemplazan `red.bajar`; `comun.py` lo compartido), `indexar.py` (`leer_catalogo` solo delega; reexporta los nombres de antes), `tests/capturar.py`, la clave de la cache del workflow (L143, suma `lectores/**`) | `tests/test_lectores.py` (misma lectura que antes contra el casete `tests/fixtures/lectores/`; regrabar con `herramientas/grabar_lectores.py`), `tests/test_indexar.py`, `tests/test_indexar_corrida.py`, `tests/test_mercadolibre.py`, fixtures en `tests/fixtures/<tienda>/` |
| **Precios seguidos** (Comparativa curada; desde la spec 021 no se muestra en la portada, solo en los enlaces viejos a cada producto) | `datos.json` (productos, veredicto, marcas) | `actualizar.py` (extractores en `actualizar.py:140`), que lo reinyecta en `index.html` (`actualizar.py:285`) | `tests/test_actualizar.py`, `tests/test_build.py` (el `index.html` construido, el enlace a `precios/` fuera de los `<script>` y que `css/` y `tests/` no tengan bytes de control) |
| **Indice del buscador** | `indexar.py` (spec 070: cada campo de una fila se lee por su nombre con `fila_indice.py` / `js/fila.js`, nunca `f[i]` en los scripts de servidor; `tests/test_fila_indice.py`; `sin_repetir_agregador`: lo de ComparaYa que repite la URL de una tienda directa no entra) | `js/buscador.js`, `js/indice-ofertas.js`, los generadores de Node. Con `?q=`, `#buscar` u `#ofertas` en la URL lo pide temprano una linea inline de `index.html` (`INDICE_TEMPRANO`, N-CAL1; los modulos de `js/` los agrega en orden un cargador inline despues de la primera pintura, con la lista en `<script id="modulos">`; spec 072: precarga en paralelo, ejecuta en fila, 1 reintento `?r=1` y si igual falla frena la fila y muestra `#carga-fallida`; `tests/js/cargador.test.js`, `tests/e2e/cargador.spec.js`) y `pedirIndice` reusa ese pedido una sola vez. Desde una oferta, `consultaDeOferta` conserva categoria y specs comparables (monitor: pulgadas/resolucion/Hz; memoria: DDR/capacidad/velocidad; SSD: capacidad/formato; placa de video: chip/memoria; procesador: familia/modelo; notebook: gama de CPU/RAM/disco). | `tests/test_indexar*.py`, `tests/js/buscador.test.js`, `tests/js/submarcas.test.js`, `tests/js/indice-temprano.test.js` |
| **Modos de busqueda** (Recomendacion, Super Oferta, Primera Linea; orden Precio, Novedades, Premium) | `js/modos.js` (`filtrar`, `ordenar`, `preparar`, `notaDe`; ordenes Mejor oferta, Mayor baja, Precio, Novedades, Premium), `js/ofertas.js` (`contraModelo`, `cruceGen`, `textoContraModelo`, `textoCruceGen`: Super Oferta), `js/premium.js` (`puntaje`, `UMBRAL`, `ganadorDe`: Primera Linea y orden Premium; lee `datos/ganadores.json`, que `publicar_app.py` publica), `specs/013-filtros-de-busqueda/spec.md`, `specs/014-ofertas-y-premium/spec.md`, tablero `docs/plan-buscador.md` | `js/busqueda.js` (`elegirOrden`, `ordenesHtml`, `vacioHtml`), `js/arranque.js`, `generar_paginas.js`; usa `js/categorias.js` (`evaluar().puntos`, `generacionesDe`, `aniosDe`) y `js/ofertas.js` | `tests/js/buscador.test.js`, `tests/js/premium.test.js`, `tests/js/filtros-ui.test.js` |
| **Historial y sellos de serie** | `historial.py`, `serie.py` (rama `historial`; `piso_previo`: la baja propia se mide contra el precio mas bajo de los 30 dias anteriores, spec 029) | `indexar.py:424-425`, `cobertura.py` | `tests/test_historial.py`, `tests/test_serie.py` |
| **Grafico del historial de un aviso** (D2) | `generar_series.py` (deja `_sitio/series/NN.json`: 64 fragmentos por `clave(tienda, url)`) + `js/serie-precios.js` (puro: serie, cifras, SVG, tabla, panel; la clave y el fragmento, iguales que en Python) + `js/vista-historial.js` (el boton y la descarga del fragmento) | el boton `historialHtml` en las filas de la busqueda (`js/busqueda.js`) y en las tarjetas de ofertas (`js/indice-ofertas.js`); el paso "Armar las series de precio" del workflow | `tests/test_generar_series.py`, `tests/js/serie-precios.test.js` |
| **Identidad por codigo** | `modelo.py` (`RUBROS` L14, `_FORMAS` L32, `mpn_de_ficha` L116) | `indexar.py`, `cobertura.py`, `js/buscador.js` (`agruparPorModelo`) | `tests/test_modelo.py`, `tests/test_cobertura.py`, `tests/js/agrupado.test.js` |
| **Radar de cobertura** (Tavily + Firecrawl, 17/11) | `radar.py` (`clasificar`: ficha, listado o no tienda; `comparar`: huecos de tiendas conocidas y candidatas nuevas; `buscar` con tope de creditos; `confirmar`: JSON-LD Product por Firecrawl con proxy basic y robots.txt). No es fuente de precios: no toca el indice ni publica. `radar_pulso.py`: pulso diario de las claves por los endpoints de uso, sin gastar creditos | `.github/workflows/radar.yml` (radar los lunes y a mano, job `pulso` diario o con `-f solo_pulso=true`; artefacto `radar-cobertura`, secrets `TAVILY_API_KEY` y `FIRECRAWL_API_KEY`); por que y creditos en `docs/radar-cobertura.md` | `tests/test_radar.py`, `tests/test_radar_pulso.py`, fixtures `tests/fixtures/radar/` |
| **Ganadores por pruebas de laboratorio** | `datos/ganadores.json`, `docs/ganadores-referencia.md` | `generar_ganadores.py` (valida el esquema y mide cobertura contra el indice; no lee sitios) | `tests/test_ganadores.py` |
| **Fichas** (part number de Venex y Mexx) | `ficha` en `tiendas.json` + `modelo.mpn_de_ficha`; cache en `fichas.json` de la rama `historial` | `indexar.py:276-340` | `tests/test_fichas.py`, fixtures `venex/ficha.html`, `mexx/ficha-pn.html` |
| **Salud de las fuentes** | `salud.py` | `indexar.py:505` escribe `salud.json`; el workflow abre el issue (L122); `generar_info.js` lo muestra en `/estado/` | `tests/test_salud.py`, `tests/js/info.test.js` |
| **Guardia del indice** | `guardia.js` (`medir`, `alarmas`, `repetidas`: dos ofertas de `ofertas.json` de la misma familia son alarma, spec 028) | el workflow la corre antes de Telegram, publica `_sitio/guardia.json` (con `alarma` y, si la hubo, `previa_valida`: la ultima medicion sin alarma, contra la que compara la corrida siguiente) y con alarma (o si `guardia.js` falla) abre el issue `guardia` y no manda Telegram; `decidir` frena el Telegram del respaldo si la guardia de hoy dio alarma | `tests/js/guardia.test.js` |
| **Verificacion en la fuente** | `verificar_ofertas.py` (`revisar_ml`, `revisar_woo`, `revisar_vtex` para las tiendas VTEX directas y las de ComparaYa, `revisar_agregador`; `--telemetria` anota el veredicto de cada enlace) | los dos pasos de verificacion del workflow; `diagnostico_enlaces.py` la corre sobre las candidatas publicadas, mide el catalogo de las tiendas VTEX (`--vtex-catalogo`) y, a mano, las indexa sobre el indice publicado y le pasa la guardia | `tests/test_verificar_ofertas.py`, `tests/test_diagnostico_enlaces.py` |
| **Enlaces rotos de /precios/** (057) | `enlaces_rotos.py` (`enlaces`: los `<a ... data-rubro>` de las paginas, sin Mercado Libre; `intercalar` reparte las tiendas; `revisar`: 4 a la vez por tienda, tope de 5 min, solo 404/410 es roto) | el paso «Sacar los enlaces rotos de /precios/» de `actualizar.yml`, despues de generar las paginas; `filtrar_indice.py` saca las filas y se rearman | `tests/test_enlaces_rotos.py` |
| **Fiabilidad por comercio** (spec 016, D4) | `fiabilidad.py` (`clasificar`: caida probada contra sin comprobar; `contar`, `escribir`, `resumen` de 30 dias con minimo de 30) | lee la `telemetria.json` de `verificar_ofertas.py`; escribe `historial/verificacion/AAAA-MM.csv` (rama `historial`) y `_sitio/fiabilidad.json`; `generar_info.js` (`fiabilidadComercios`, seccion «Ofertas que ya no estaban en pie») lo muestra en `/estado/` | `tests/test_fiabilidad.py`, `tests/js/fiabilidad-estado.test.js` |
| **Nombre legible** (spec 044) | `js/titulo.js` (puro: `de` → tipo, TITULO, chips y `completo`; `html` con el icono SVG, `linea` en texto con emoji, `pulgadas`; desde el 11/11 la capacidad se lee entera aunque venga con decimales —«SAS HPE MSA PACK 6X2.4TB» da el chip «2.4 TB» y no «4 TB», y premium sigue siendo 1 TB o mas—, con la misma regla en `capacidadMemoria`, `memoriaDe` y la VRAM de `js/categorias.js` y en `ramRomDe`, `specsDe` y `capacidadGB` de `js/buscador.js`) | filas de Buscar (`js/busqueda.js`), tarjetas de Ofertas (`js/indice-ofertas.js`), `generar_feed.js` (`/hoy/`, RSS y `titulo`/`chips`/`icono`/`emoji` en `ofertas.json`), `publicar_telegram.py`; estilos `.tit*` en `css/sitio.css` | `tests/js/titulo.test.js`, `tests/js/feed.test.js`, `tests/test_publicar_telegram.py` |
| **Jerarquia de las ofertas** (spec 055) | `js/indice-ofertas.js` (`cortesDe`, `nivelOferta`, `bandaTramo`: heroe / fuerte / normal por descuento relativo y bandas cada 8 tarjetas), `generar_feed.js` (`.h-super` en /hoy/, spec 059), `publicar_telegram.py` (`_heroe`, `_compacta`, `BARRA`) | pestaña Ofertas, /hoy/ y el mensaje de Telegram; estilos al final de `css/sitio.css`. Desde el 13/11 la foto es un `img.o-img` con su `src` (la URL pasa por `fondo()`); sin foto no hay bloque y la tarjeta lleva `sin-foto`. El precio pesa mas que el % en fuerte y heroe (medido a 320/375/428 px). Sin foto en la fuente (maxtecno devuelve `images: []`) no se inventa nada. | `tests/js/ofertas-ui.test.js`, `tests/test_publicar_telegram.py` |
| **Ofertas confiables** (spec 056) | `js/ofertas.js` (`ficha` con datos aunque falte el codigo, `familia` sin colores, `LOTE_MIN`/`enLote`: 10+ bajas iguales de una tienda el mismo dia no son oferta propia, pero si siguen valiendo contra el mismo modelo; Mercado Libre topa en 40 %; `noTecnologia`), `js/categorias.js` (`esTecnologia`: lista blanca para «otro»), `js/titulo.js` (CPU corta R7-/U5-, marca por linea), `js/premium.js` (fuentes por eficiencia, NPU y RTX profesional) | pestaña Ofertas (un solo orden), `ofertas.json`, Telegram, `guardia.js` | `tests/js/ofertas.test.js`, `tests/js/categorias.test.js`, `tests/js/titulo.test.js`, `tests/js/premium.test.js`, fixtures `tests/fixtures/ofertas/*-2026-10-31.json` |
| **Ofertas** (que es una) | `js/ofertas.js` (`destacadas` deja un lugar por `familia`: codigo de modelo o nombre sin sistema operativo ni color, spec 028; y por `ficha` legible, quedando la mas barata, spec 047) | la pestaña Ofertas, `generar_feed.js`, `publicar_telegram.py` | `tests/js/ofertas.test.js`, `tests/js/feed.test.js` |
| **Ofertas en un Web Worker** (spec 054) | `js/ofertas-worker.js` baja `indice.json`, corre `calcularOfertas` y devuelve el resultado por posicion (`Ofertas.codificar`/`decodificar`); una baja propia de mas de 60 % (40 % via ComparaYa) cuenta como `sospechosas`, no como oferta; la pestaña usa `Ofertas.unico` como el resumen del dia | `js/indice-ofertas.js` (`programarOfertas`, con vuelta al hilo principal si no hay Worker), `js/modos.js` (`ofertasYa`: ordenar no espera las ofertas) | `tests/js/ofertas.test.js`, `tests/js/buscador.test.js` |
| **Afuera en vivo** (specs 022, 023 y 039) | `worker/` (Cloudflare Worker: `src/index.js` con `/buscar` y `/enlace`, validacion, CORS, cache versionada, tope por IP y `paginaPermitida`; `src/fuentes/` eBay, AliExpress y Amazon por API, Tiendamia y Loquieroaca por su HTML dentro del robots.txt, y `comun.js` con `aviso` y `relevantes`; spec 039: `parsearFichaTiendamia` extrae el precio base de Amazon (`merchant_price`) y calcula el porcentaje del recargo, y un link de Amazon sin su API cruza a la ficha de Tiendamia del mismo ASIN) + `js/afuera.js` (puro: lo que pinta la pagina) | `pintarAfuera` en `js/busqueda.js` (lee `<meta name="afuera-url">`, que repite `afuera_url` de `sitio.json`); `.github/workflows/worker.yml` lo despliega si hay cuenta de Cloudflare | `tests/js/worker.test.js` (fixtures en `tests/fixtures/worker/`), `tests/js/afuera.test.js`, `tests/test_sitio.py` |
| **Boton de copiado de carritos** | `herramientas/copiar-detalle.js` (marcador del navegador que copia el detalle de la compra; lo corre el dueno, no recorre la tienda) | instalacion y uso: `docs/copiar-detalle.md` | `tests/js/copiar-detalle.test.js` |
| **Contacto** (spec 046) | `POST /contacto` en `worker/src/index.js` (`validarContacto`, `armarCorreo`, campo trampa `sitio`, `espera` minima, tope de 5 cada 10 min por IP, binding `send_email` `CORREO` con `CONTACTO_DESTINO` y `CONTACTO_REMITENTE`; 503 sin configurar; spec 053: `acusar` y `armarAcuse` mandan el acuse fijo por Resend con `RESEND_API_KEY`, un acuse por direccion por hora, `acuse: true/false` en la respuesta) + `renderContacto`, `renderAcerca` y `securityTxt` en `generar_info.js` | `/contacto/`, `/acerca/` y `/.well-known/security.txt` (los arma el paso de `generar_info.js` de `actualizar.yml`, que sube el sitio con `include-hidden-files`); enlace «Contacto» en todos los pies; activarlo: `docs/pendientes-del-dueno.md` item 1 | `tests/js/worker.test.js`, `tests/js/info.test.js` |
| **Vigia del sitio** (spec 065, plan v4 F0) | `worker/src/vigia.js` (`revisar`: portada, `/hoy/`, `/precios/placa-de-video/`, fecha de `indice.json` leyendo solo 512 bytes y, con `APP_PUBLICADA=si`, `assetlinks.json`; cada chequeo se reintenta una vez; `vigilar`: aviso por Telegram PRIVADO una sola vez por problema y otro al volver; estado en KV `VIGIA_KV` o, sin el, 6 horas en la cache) | `scheduled` y `GET /vigia` (solo mira, recuerda 30 s) en `worker/src/index.js`; cron `*/5` en `worker/wrangler.toml`; secretos `TELEGRAM_*` que carga `worker.yml` | `tests/js/vigia.test.js` |
| **Copias de respaldo** (25/11) | `herramientas/respaldo.ps1` (bundle del repo, repo e issues de correos, `privado/` en zip, `indice.json`; guarda 5 copias; `-Probar` restaura y corre los tests; `-Extra` copia a pendrive/Drive) | tarea semanal de Windows «Pichincha respaldo» | prueba mensual: `-Probar`, resultado en `respaldo.log` |
| **Vuelta atras** (25/11) | `docs/vuelta-atras.md` (sitio, indice, Worker, proxy de Cloudflare y correo: sintoma, pasos y tiempos) | revertir por PR, `wrangler rollback`, nube gris | prueba de la alarma del vigia hecha el 25/11 |
| **Bajas de tiendas** (25/11) | `docs/politica-tiendas.md` (bloqueo 1, reincidente 2, pausa a los 14 dias, propuesta de baja a los 30 sin historial) | `estado_tiendas.py` (`DIAS_PAUSA`) y los issues «Fuente con pocos productos» | seguimiento de Katech y Mercado Libre en el mismo doc |
| **Pagina 404** (057) | `render404` en `generar_info.js` (rutas desde la raiz, `noindex`, sin canonica, buscador que va a `/#buscar`) | `_sitio/404.html`, que GitHub Pages sirve en cualquier URL que no existe | `tests/test_integracion.py`, `tests/e2e/diseno.spec.js` (375 y 1440 px; `tests/e2e/servidor.js` la sirve con 404 como Pages) |
| **Comprar afuera: fuentes, buscar afuera y pegar un link** (specs 015, 020, 023, 039, 040 y 041: `amazonDeRuta`, `urlLeerEnlace`, `leidoDeEnlace` con el precio de Amazon que cita la ficha de Tiendamia, sin porcentaje; `parsearDetalleTiendamia` y `referenciaCarrito` para el detalle del carrito pegado; spec 042: `parsearDetalle` con un parser por proveedor, `filasDetalle` y `detalleHtml`, las mismas filas en los cuatro; spec 043: `js/monedas.js` con el monitor de DolarApi y la `cotizacion` que pasa a pesos) | `js/importar.js` (puro: `FUENTES` con la busqueda de cada tienda, `OFICIALES` verificadas, `urlBusqueda`, `buscarAfueraHtml`, `parsearEnlace`, `datosDeEnlace`, `pegarLinkHtml`, `fichaEnlaceHtml`, `lineaLeida`) + `js/vista-afuera.js` (pegamento: escucha `#pl-link` y `#pl-carrito` desde el documento, pide `/enlace` al Worker con `pedirPrecioEnlace` y pinta el carrito con `pintarCarrito`) + `datos/tiendamia-cargos.json` (carritos reales, spec 041) | el bloque «Buscalo afuera» (`buscarAfueraHtml`, sin resultados o como respaldo de `pintarAfuera` en `js/busqueda.js`) trae el campo «Pegá el link»; con avisos en vivo, `afueraHtml` lo pone al pie (`pegarLink`). Spec 040: sin calculadora local ni couriers | `tests/js/importar.test.js`, `tests/js/detalle.test.js`, `tests/js/monedas.test.js`, `tests/js/afuera.test.js`, `tests/js/tiendamia-cargos.test.js` |
| **Portada** | `index.html` (estructura) + `js/` (modulos) + `css/sitio.css`; categorias curadas en `js/base.js:17` (ya sin uso en la portada); tus ultimas busquedas, la comparativa de la mas reciente y el borrado animado en `js/historial.js` (`consultaReciente`, `recienteHtml`, `COMILONES`, spec 021); Tiendas como seccion de la Comparativa (`seccionComercios` en `js/consulta.js`); Comparativa en el celular como carrusel de una tarjeta por pantalla (`js/carrusel.js`, que `js/consulta.js` baja la primera vez que lo muestra; estilos `.car-*` con tokens `--n-*` en `css/sitio.css`); paneles de lo mas buscado, lo mas vendido (`masVendidosPorCategoria`, columna `vendido` del indice que llena `indexar.vendidos`, spec 019) y lo ultimo en `js/novedades.js` | `generar_portada.js` la pre-renderiza en `_sitio/` | `tests/js/portada.test.js`, `tests/js/pestanas-recientes.test.js`, `tests/js/app.test.js`, `tests/test_sitio.py`, `tests/test_contraste.py` |
| **Paginas por busqueda** | `generar_consultas.js` (descubre consultas en el indice), `consultas.json` + `generar_paginas.py` (valida y orquesta) + `generar_paginas.js` (escribe; `huella` por pagina, y `fechas_de_las_paginas` en el .py da el `lastmod` del sitemap: el dia en que cambio, con `--fechas-previas` = `/precios/fechas.json` publicado) | `js/analisis.js` (analisis y tabla "Precio por tienda": `precioPorTienda`, `tablaTiendasHtml`), compartido con la Comparativa (`js/consulta.js`) | `tests/test_generar_paginas.py`, `tests/js/generador.test.js`, `tests/js/consultas-auto.test.js`, `tests/js/pagina.test.js` |
| **PWA** | `sw.js` (marcador `__VERSION__`), `manifest.webmanifest`, `sin-red.html`, `js/app.js`, `publicar_app.py` | el workflow (L153) | `tests/js/sw.test.js`, `tests/test_publicar_app.py` |
| **App Android** (plan v4 F3) | `app-android/twa-manifest.json` (Bubblewrap: mismos atajos y orientacion que `manifest.webmanifest`), `app-android/README.md` (pasos del dueno), `.github/workflows/app.yml` (a mano o tag `app-v*`: tests, AAB firmado, huella; nunca sube a Play) | `publicar_app.py` (`escribir_assetlinks`: `/.well-known/assetlinks.json` desde `app_android` de `sitio.json`, y `.nojekyll`) | `tests/test_app_android.py`, `tests/test_publicar_app.py` |
| **Pichinchas del dia con el diseño del Reel** (spec 059) | `generar_feed.js` (`renderHoy`: el cartel de /hoy/ en paleta «neon», súper oferta = la mayor de toda la lista con 20 % o mas, `nombreReel`, `chipsReel`, `pctReel`), `generar_vista_hoy.js` (hoy/og.png 1200x630 con Chrome sin ventana; `conVista` apunta el og:image de /hoy/ a `hoy/og.png?v=<version>`), `publicar_telegram.py` (cinta «★ SÚPER OFERTA ★», `--vista`: ya desplegado el sitio, edita el mismo mensaje para mostrar arriba la imagen de `/hoy/?v=<version>`), `js/titulo.js` (`prefijo`/`conTipo`: «Teclado VSG ALNILAM» si el titulo tiene 3 palabras o menos; `premium` de una chip) | pasos «Armar la imagen de /hoy/» (job construir) y «Poner la imagen del dia en el mensaje de Telegram» (job publicar) de `actualizar.yml`; `prefijo` e `imagen` en `ofertas.json` | `tests/js/feed.test.js`, `tests/js/vista-hoy.test.js`, `tests/js/titulo.test.js`, `tests/test_publicar_telegram.py` (clase `Reel`) |
| **Lenguaje del Reel en todo el sitio** (spec 060) | `css/sitio.css` (tokens `--n-*` de `:root` y del tema oscuro; capa «Lenguaje del Reel v4» al final: color por rol, celeste solo para marca y tienda, grupos de Comparativa alternados rosa/celeste; desde el 10/11 la pastilla de la tienda toma `var(--c)` —el color que `js/busqueda.js` y `js/indice-ofertas.js` ya emitian por fila y por tarjeta— y el borde va en `color-mix` al 62 % de ese color, asi que no hay ciclo de tres por posicion; el nombre del resultado va en rosa, `--n-borde-control` marca el borde de los controles y `.tit-nom` es lo que distingue un resultado de otro; desde el 10/11, un solo celeste: el relleno fijo `--f-cel` se fue y un relleno no puede repetir un `--n-celeste`), `js/titulo.js` (`html`: `.tit-marca`, chip premium `.pr` con ✦), `js/indice-ofertas.js` (`− 52 %` en tres colores), `generar_feed.js` (lista completa de /hoy/ con las tarjetas del cartel), `js/al-ver.js` (animaciones al scrollear: clase `en-vista`; CSS «Al ver») | toda la portada, /hoy/, /precios/, /estado/, /legal/, /contacto/, /acerca/, 404 y `sin-red.html`; `theme-color` y `manifest.webmanifest`; el pie (`p.nota` en `index.html`), con enlaces de 24 px de alto desde el 10/11 | `tests/test_contraste.py` (los `--n-*` como texto, los `--f-*` con `--f-tinta`, la pastilla de cada tienda, el borde de control y que el celeste sea uno solo), `tests/js/feed.test.js`, `tests/js/al-ver.test.js`, `tests/e2e/diseno.spec.js` (sin desborde y las áreas táctiles del pie) |
| **Telegram y RSS** | `publicar_telegram.py` (lee `_sitio/ofertas.json`; `pedir` reintenta 3 veces una falla de red al conectar, `ESPERAS`, pero no un corte por tiempo ni un rechazo HTTP; la vista previa al mandar es la del inicio del sitio y `--vista` la cambia por la de /hoy/ despues del despliegue, spec 059), `generar_feed.js` (`ofertas.xml`); el feed por busqueda (`/precios/<slug>/feed.xml`) lo arma `renderFeedPagina` en `generar_paginas.js` | secretos `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID` (L169-175) | `tests/test_publicar_telegram.py`, `tests/test_canal.py`, `tests/js/feed.test.js` |
| **Afiliados** (Amazon, E1) | `Pagina.enlaceAmazon` y `AMAZON_TAG` (`js/pagina.js`), `amazonHtml` (`js/vistas.js`) con el rotulo «enlace de afiliado» y `rel="sponsored"`; aviso en `/legal/#afiliados` (`generar_info.js`) | la busqueda sin resultados y el analisis de cada producto curado; el clic se mide como `clic_saliente/amazon.com` | `tests/js/pagina.test.js`, `tests/js/plus-ui.test.js` |
| **Privacidad y Google Play** (25/11) | `docs/google-play-datos.md` (respuestas propuestas para «Seguridad de los datos», pasos y decisiones del dueño); `/legal/` nombra GitHub Pages y Cloudflare | `generar_info.js` (`renderLegal`, ancla `#infraestructura`) | `tests/js/info.test.js` |
| **Afiliados** (Mercado Libre, spec 027) | `Pagina.enlaceTienda` y `MERCADO_LIBRE_AFILIADO` (`js/pagina.js`): suma `matt_word` y `matt_tool` a un link de mercadolibre.com.ar | `generar_feed.js` (RSS, `/hoy/` con rotulo y `rel=sponsored`, `enlace` en `ofertas.json`), `publicar_telegram.py`; aviso en `/legal/#afiliados` | `tests/js/pagina.test.js`, `tests/js/feed.test.js`, `tests/test_publicar_telegram.py` |
| **Herramientas contra errores que vuelven** | `herramientas/ci_diagnostico.py`, `herramientas/verificar_publicacion.py`, skills `.claude/skills/{verificar-publicacion,registrar-error,cerrar-pr}`, reglas nuevas de `.claude/hooks/guardia.py` (merge con checks sin verde, `--watch` con tuberia, `.mcp.json` sin version fija, workflows) | `docs/errores-conocidos.md` | `tests/test_ci_diagnostico.py`, `tests/test_verificar_publicacion.py`, `tests/test_hooks_claude.py` |
| **Cloudflare delante del sitio** (proxy para las cabeceras de seguridad, 25/11) | `docs/cloudflare-proxy.md` (que quedo configurado, como comprobarlo y como volver atras) | `herramientas/verificar_publicacion.py` avisa si faltan HSTS, X-Frame-Options o nosniff | `tests/test_verificar_publicacion.py` |
| **Registro de errores conocidos** | `docs/errores-conocidos.md` (una fila por error con su guardia: ciclo error -> causa raiz -> test -> fila) | regla «Errores que vuelven» de `CLAUDE.md` | `tests/test_errores_conocidos.py` |
| **Errores del navegador con Sentry** (spec 062) | `js/errores.js` (solo en el dominio publicado y con DSN; SDK 11.8.0 del CDN con integridad despues del load; `limpiar` saca usuario, cookies y busquedas) + `sentry_dsn` de `sitio.json` | `<meta name="sentry-dsn">` y `<script src="js/errores.js">` en `index.html` y en `cabeza` de `generar_paginas.js`; CSP con `browser.sentry-cdn.com` y el origen del DSN; `/legal/#errores` | `tests/js/errores.test.js`, `tests/test_sitio.py` |
| **Direccion publica y CSP** | `sitio.json`; hashes de los scripts en linea en `csp.js` (`conHashes`) y `con_hashes` de `actualizar.py` (script-src sin `'unsafe-inline'`, auditoria B1) | todos los generadores y `index.html` (`generar_portada.js`, `generar_paginas.js`, `generar_info.js` y `generar_feed.js` le ponen los hashes al escribir cada pagina) | `tests/test_sitio.py`, `tests/js/csp.test.js`, `tests/e2e/csp.spec.js` |
| **Umbrales de calidad** | `CONSTRAINTS.md` | `tests.yml` (cobertura 85% Python; 90/85/85 JS; Lighthouse 90) | `.github/lighthouse.js`, `tests/js/lighthouse.test.js`, `tests/test_rendimiento.py` |
| **Tests** | `tests/` (Python, `unittest`) y `tests/js/` (`node --test`) | `tests.yml` | `tests/test_integracion.py` arma el sitio entero y revisa los enlaces |
| **Pruebas e2e** (Playwright, solo CI, spec 051) | `tests/e2e/*.spec.js`, `tests/e2e/base.js` (terceros simulados), `playwright.config.js` (reintentos de `tests/e2e/reintentos.js`: 0 en PR, 1 en la publicacion), `package.json` (solo `devDependencies`) | job `e2e` de `tests.yml`; `tests/e2e/armar-sitio.sh` arma `_sitio` con `tests/fixtures/e2e/indice.json` | las propias pruebas; no tocan `tests/js` |
| **Automatizaciones de Claude Code** (059) | `.claude/settings.json` (hooks del repo), `.claude/hooks/guardia.py` (freno a publicar y a commits con tildes), `.claude/hooks/test_del_archivo.py` (test del `js/` editado), `.claude/skills/medir-indice/` (`medir.js`: reglas contra el indice publicado y contra otra rama), `.claude/skills/cerrar-pr/` | Claude Code en cada sesion; `.claude/settings.local.json` (no se commitea) sigue con los hooks de progreso | `tests/test_hooks_claude.py` |
| **Avisos y arreglos automaticos** (spec 061) | `avisar_dueno.py` (aviso PRIVADO al dueno por Telegram: fuentes en 0 o bajas con su motivo, indexado que no termino, alarma de la guardia, corrida fallida; nunca al canal), `indexar.py` (`relevar`: reintento unico de una tienda en 0 o sin red, E1; `BloqueoCloudflare` y `_desafio_cloudflare`, E3; `motivo_de`; `indexar_listados`: un 429 respeta Retry-After con tope de 60 s, reintenta una vez y si persiste deja ese listado; solo 403/503 cortan la tienda), `mercadolibre.py` (`espera_429`: Retry-After o 30 s y 90 s, E2), `salud.py` (`motivo`, `detalle`, `reintentada`), `.github/workflows/arreglar-con-claude.yml` (etapa 2, APAGADA) | paso «Avisar al dueno por Telegram (privado)» y job `avisar-falla` de `actualizar.yml`; secretos `TELEGRAM_CHAT_DUENO` y `CLAUDE_CODE_OAUTH_TOKEN`, variable `ARREGLO_CLAUDE` | `tests/test_avisos_y_arreglos.py`, `tests/test_indexar_corrida.py` (`test_e1_*`), |
| **Alta, pausa y baja automaticas de tiendas** (spec 066) | `estado_tiendas.py` (`clasificar`: ok/vacia/bloqueo/muerta; `es_muerta`: solo NXDOMAIN y 521/522/523/530, confirmado por `sondeo`; `es_red`; `frenar`: freno global con 30 % de caidas; `normalizar`/`leer`: registros rotos se re-siembran; `observar`: `CORRIDAS_BAJA` 3, `DIAS_PAUSA` 14 (no en la corrida de siembra), `DIAS_PING_BAJA` 7; `sembrar`), `indexar.py` (`ultimo_ok_de`, `observar_falla`, freno global; baja fuera del indice y del relevamiento, pausa sin precios viejos), `salud.py` (`acciones`: un issue por tienda, un comentario por cambio, cierra en baja y alta), `avisar_dueno.py` (`CAMBIOS`), `generar_info.js` y `js/busqueda.js` (pausa) | estado en `historial/tiendas-salud.json` (rama `historial`, lo commitea «Guardar el historial de precios»); `salud.json` suma `tiendas` y `cambios` | `tests/test_estado_tiendas.py`, `tests/test_estado_tiendas_corrida.py`, `tests/test_salud.py` (`Acciones`), `tests/js/info.test.js` |
| **Relevo desde la PC** (spec 067) | `relevo_pc.py` (`tiendas_con_relevo`, `relevar` con `indexar.leer_catalogo`, `armar`/`escribir`: `relevo-pc/<tienda>.json` un producto por linea; `leer_vigente`: menos de `VIGENCIA_HORAS` 36 y cada producto rearmado con lista blanca por `producto_limpio` (url del host de `base`); `relevar` no escribe con menos de `MINIMO_CONTRA_ANTERIOR` 70 % del anterior; `publicar`: clon superficial de `historial` en `%USERPROFILE%\.la-pichincha\relevo-historial`, pull --rebase, push sin --force con 3 intentos; `reciente`), `indexar.py` (`leer_catalogo`; en `main`, `por_pc`: si una tienda con `"relevo": "pc"` falla o trae 0 usa el relevo vigente, `relevado` con su hora real, historial solo si es del dia; `reusable`: el reuso E1 de una tienda con relevo pc vale solo con menos de 36 h; `pausa_de`: `pausa_s` de la tienda y el `Crawl-delay` de `robots.txt`, el mayor; `grupos_robots`: el unico parser de `robots.txt`, para `robots_permite` y `crawl_delay`), `salud.py` (copia `via`), `herramientas/relevo-pc.ps1` (lo que corre la tarea, log en `%USERPROFILE%\.la-pichincha\relevo-pc.log`), `herramientas/instalar-relevo-pc.ps1` (tarea «La Pichincha relevo PC»: diaria 05:30 y al iniciar sesion, solo con red; corre desde un clon propio en `%USERPROFILE%\.la-pichincha\relevo-codigo` fijo en el ultimo tag `relevo-pc-vN`: sin tag no corre; el tag se mueve a mano a un commit revisado) | `tiendas.json` (`relevo`, `pausa_s`); los relevos en `historial/relevo-pc/` (rama `historial`) | `tests/test_relevo_pc.py` |
| **Specs** | `specs/NNN-nombre/` (spec-kit: `spec.md`, `plan.md`, `tasks.md`) y la constitucion en `.specify/memory/constitution.md` | cada fase nueva arranca ahi | se cuentan las `- [ ]` de cada `tasks.md` |
| **Planes** | `docs/plan-de-escalado.md`, `docs/plan-v2.md`, `docs/plan-v3.md` el `docs/plan-v4-tiendas-de-apps.md` (detalle de la app) y, como orden de ejecucion y criterio de desbloqueo de Google Play, `docs/plan-definitivo.md` (13/11; hallazgos en `docs/auditoria-2026-11-13.md`, skills en `docs/prueba-de-skills.md`) (auditoria previa, app en Google Play con TWA, iOS con gatillo, captacion, contacto, promocion, despliegue por etapas y correcciones 24/7). **Plan de accion vigente (18/11): `docs/auditorias/2026-11-18.md`** | cada fase arranca con su spec | - |

## 3. Recetas

Cada receta termina corriendo las dos suites como la CI (con cobertura, ver `tests.yml`):

```bash
python -m unittest discover -s tests -t . -v
```

```bash
node --test "tests/js/*.test.js"
```

### Agregar una fuente

1. `python indexar.py --probar URL` con un producto de la tienda: dice que extractor generico sirve
   (`indexar.py:346`, `SONDAS`) y que poner en la configuracion. Antes, mirar su `robots.txt`.
2. Una clave nueva en `tiendas.json`, copiando la forma de una fuente del mismo `catalogo.tipo`
   (`json`, `api`, `woocommerce`, `vtex`, `feed` o listados). Si la tienda da un feed de Google Merchant, alcanza con
   `"tipo": "feed"` y su `url`: es la salida legitima cuando bloquea al indexador (Katech). Si la tienda es WooCommerce y su `robots.txt` no prohibe
   `/wp-json/wc/`, alcanza con `"tipo": "woocommerce"` y su `base`: no hace falta ninguna regex. Si la tienda
   corta la paginacion plana (400 propio desde la pagina 11, como The Gamer Shop con su plugin), sumar
   `"paginacion": "categorias"`: se recorre `/products/categories` y se pagina dentro de cada categoria. Si es VTEX, con
   `"tipo": "vtex"` y su `base` (y el `nombre` que le da ComparaYa); antes, medirla con
   `python diagnostico_enlaces.py --vtex-catalogo indice.json <host> --crudos carpeta`, que deja los fixtures. Si publica el part number en la ficha, `ficha` con `rubros` y `tope`.
3. `python tests/capturar.py <clave>` guarda su HTML en `tests/fixtures/<clave>/`; sumar el caso a
   `tests/test_indexar.py` (y a `tests/test_fichas.py` si tiene `ficha`).
4. Si tambien va a seguir productos curados de `datos.json`, su extractor de precio vive en
   `actualizar.py:140` y su test en `tests/test_actualizar.py`.
5. Nada del workflow: la cache del indice se invalida sola porque su clave incluye el hash de
   `tiendas.json` (L88). Actualizar la tabla de fuentes del README.

### Agregar un rubro

"Rubro" quiere decir tres cosas distintas en este repo; elegir cual:

- **Una categoria curada en la Comparativa** (desde la spec 021 la portada no las muestra; solo sirve para los enlaces a cada producto): una entrada en `CATEGORIAS` (`js/base.js:17`) y sus
  productos en `datos.json` con su `tipo`; despues `python actualizar.py --build`. Tests:
  `tests/test_build.py`, `tests/js/app.test.js`, `tests/js/portada.test.js`.
- **Un rubro con identidad por codigo de modelo**: sumarlo a `RUBROS` (`modelo.py:14`), a
  `_RUBRO_POR_INICIO` (L21) y su forma de part number a `_FORMAS` (L32), con nombres reales en
  `tests/test_modelo.py`. `cobertura.py` lo empieza a medir solo. Precision antes que cobertura.
- **Una pagina por busqueda** (`/precios/<slug>/`): una entrada en `consultas.json`; ver
  "Agregar una busqueda" en el README. Cada pagina indexable publica tambien su `feed.xml` (RSS, `renderFeedPagina`
  en `generar_paginas.js`; sin cambios extra al sumar la consulta). Tests: `tests/test_generar_paginas.py`, `tests/js/feed-pagina.test.js`.

Rubros nuevos del catalogo (B5, spec 011) todavia esperan decisiones del dueño.

### Cambiar «Pegá el link» (referencia del costo importado, spec 040)

- **Una tienda nueva para «Pegá el link»**: su host en `HOSTS` y su forma de link en `parsearEnlace`, y su nombre y a
  donde abrirlo en `datosDeEnlace` (`js/importar.js`), con sus casos en `tests/js/importar.test.js`. El precio lo lee el
  Worker (`/enlace`, spec 023) solo si la tienda lo permite; el navegador no lee la pagina.
- **Una tienda oficial que envia a Argentina**: una entrada en `OFICIALES` (`js/importar.js`) con la pagina
  de envios que lo dice y la fecha en que se leyo. Sin eso no se muestra.
- No hay calculadora local (spec 040): la referencia es el precio final que publican Tiendamia y Loquieroaca.
  Probarlo en el navegador con una busqueda sin resultados y un link de Tiendamia pegado en «Buscalo afuera».
- El envio internacional y los servicios de importacion de Tiendamia solo estan en su carrito, que el robots.txt prohibe
  leer (spec 041): la persona pega el detalle; no se lee desde el Worker.
- **El detalle pegado de otra tienda** (spec 042): su parser en `PARSERS` y su ayuda en `AYUDA_DETALLE`
  (`js/importar.js`). Las filas son fijas (`filasDetalle`); un rotulo nuevo va a una fila por las palabras clave de
  `CLASES`. Cada pegado real que llegue se guarda en `tests/fixtures/detalle/` con su test en `tests/js/detalle.test.js`.
- **El dolar para pasar a pesos** (spec 043): `TIPOS` y `POR_DEFECTO` en `js/monedas.js` (tarjeta por defecto). La
  fuente es DolarApi (en la CSP de `sitio.json` e `index.html`); si no responde, no se convierte.

### Cambiar que cuenta la fiabilidad por comercio

- **Que se cuenta** (pie, caida probada, sin comprobar): `clasificar` y `NO_COMPROBADO` en `fiabilidad.py`. Una
  frase nueva de `verificar_ofertas.revisar` que descarte sin probar nada tiene que sumarse ahi, o se le cuenta
  como caida a la tienda; `tests/test_fiabilidad.py` fija las que hay hoy.
- **Ventana y minimo de muestras**: `DIAS` y `MINIMO` en `fiabilidad.py`; la pagina toma los dos del JSON, asi que
  no hay nada mas que tocar. La serie no se reescribe: cambiar la ventana cambia el resumen, no el historial.
- **Como se ve**: `seccionFiabilidad` en `generar_info.js`. Tests: `tests/js/fiabilidad-estado.test.js`.

## 4. Regla de mantenimiento

**Este mapa se actualiza en el mismo PR que cambie el flujo**: un paso nuevo o movido en
`actualizar.yml` o `tests.yml`, un script o JSON nuevo, una llamada por `subprocess`, un archivo que cambia
de dueño o una receta que deja de ser cierta. Los numeros de linea se corrigen cuando se toca ese archivo;
un PR que cambia el flujo sin tocar este mapa no se mergea.

## Hooks y permisos de Claude Code (02/11)
- `guardia.py` ahora tambien pide confirmacion para `git push --force/-f`, `git reset --hard` y editar `.env*` / `.dev.vars`.
- `aviso_cierre.py` (hook Stop) avisa si quedan archivos sin commitear. `test_del_archivo.py` avisa si un `.json` editado queda invalido.
- `.claude/settings.json` suma `permissions`: permite tests y `git status/diff/log`, niega leer `.env*` y `.dev.vars`.
