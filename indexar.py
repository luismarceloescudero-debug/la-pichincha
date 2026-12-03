#!/usr/bin/env python3
"""Arma indice.json recorriendo los catalogos declarados en tiendas.json.

Uso:
    python indexar.py                   # indexa todas las fuentes activas
    python indexar.py --solo mexx       # una sola
    python indexar.py --tipo vtex       # solo las de un tipo de catalogo; las demas quedan como estaban
    python indexar.py --max-paginas 5   # corta antes, para probar
    python indexar.py --probar URL      # dice que extractor sirve para una fuente nueva

Las fuentes son configuracion, no codigo: viven en tiendas.json. Sumar una nueva
es agregar un bloque ahi; --probar te dice cual de los extractores genericos le
funciona sin que tengas que leer el HTML a mano. Hay tres formas de enumerar un
catalogo (json, api y listados) y cualquier tienda nueva cae en alguna.
"""

import argparse
import archivos
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime
from pathlib import Path

import estado_tiendas
import historial
import lectores
import modelo
import relevo_pc
import salud
import serie
from lectores import api, catalogo_json, feed, listados as _listados, red, vtex, woocommerce
# Lo que se mudo a lectores/ (spec 069) sigue a mano desde indexar: lo usan main(), los tests y otros scripts.
from lectores.comun import (AMAR, AR, ESPERA_429, FALLA, FIN, GRIS, NEG, OK, PUNTO, ROJO, TOPE_PAGINAS,  # noqa: F401
                            TOPE_RETRY_AFTER, VERDE, absoluta, crawl_delay, espera_429, grupos_robots, imagen, limpio,
                            nombre_enriquecido, numero, pausa_de, robots_permite, sellos, url_valida, valor)
from lectores.feed import FEED_VIEJO_DIAS, item_feed  # noqa: F401
from lectores.listados import ESPERA_403_PC, LISTADOS_429_SEGUIDOS, listados, tarjetas  # noqa: F401
from lectores.red import BLOQUEOS, PAUSA, UA, BloqueoCloudflare, _desafio_cloudflare  # noqa: F401
from lectores.vtex import (API_VTEX, POR_PEDIDO_VTEX, categorias_vtex, item_vtex, json_vtex,  # noqa: F401
                           oferta_vtex)
from lectores.woocommerce import _paginar_woocommerce  # noqa: F401
import fila_indice as campo  # spec 070: cada campo de una fila por su nombre

# Los nombres de antes de la spec 069, para los tests y scripts que los llaman asi.
indexar_listados = _listados.leer
indexar_api = api.leer
indexar_woocommerce = woocommerce.leer
indexar_vtex = vtex.leer


def indexar_json(tienda):
    return catalogo_json.leer(tienda)


def indexar_feed(tienda, pedir=None, ahora=None):
    return feed.leer(tienda, pedir=pedir, ahora=ahora)


def bajar(url):
    """Una pagina como texto: la pide red.bajar() (spec 069), el unico lugar que va a la red."""
    return red.bajar(url)


RAIZ = Path(__file__).resolve().parent
TIENDAS = RAIZ / "tiendas.json"
INDICE = RAIZ / "indice.json"
HISTORIAL = RAIZ / "historial"    # la rama `historial`: un CSV por mes con los cambios
FOTO = "foto.json"               # junto al historial: el indice de antes de hoy, de donde sale el "antes" sin historial
SALUD = RAIZ / "salud.json"       # cuanto trajo cada fuente, para avisar si se cae
# Valor por defecto de cada campo de una fila del indice, en orden: nombre, precio,
# url, tienda, via, lista, antes, imagen, sellos, modelo, desde, baja7, baja31, vendido. Completa filas de indices viejos.
FILA_VACIA = ["", 0, "", "", "", 0, 0, "", "", "", "", "", "", 0]
PAUSA_FICHA = 4       # segundos entre fichas de producto: son paginas pesadas, una por aviso nuevo
REINTENTO_DIAS = 30   # una ficha que no trajo codigo se vuelve a mirar pasado este tiempo
PODA_DIAS = 60        # lo guardado de un aviso que ya no se publica se descarta pasado este tiempo
FICHAS = "fichas.json"       # la cache de part numbers vive junto al historial, en su rama
MAX_BAJA_FOTO = 2     # sin historial, una foto del doble de precio ya no es el mismo producto (cambio de variante)
TOPE_VENDIDOS = 100   # puestos del orden «mas vendidos» de cada tienda que se guardan: mas abajo ya no dice nada (spec 019)
ESPERA_REINTENTO = 60   # spec 061: una tienda que trajo 0 o se corto la red se reintenta UNA vez, pasado este tiempo

# Columnas del indice, en orden. El workflow reusa un indice viejo de la cache solo si trae
# exactamente estas columnas. Regla: agregar o renombrar columnas, nunca cambiarle el sentido a una.
CAMPOS = ["nombre", "precio", "url", "tienda", "via", "lista", "antes", "imagen", "sellos", "modelo", "desde", "baja7", "baja31", "vendido"]


def motivo_de(error):
    """Por que fallo una fuente, en una palabra que entiende el aviso al dueno (spec 061): cloudflare (desafio antibots),
    bloqueo (403/429/503: la tienda dijo que no), red (corte, DNS, tiempo) o error (cualquier otra cosa)."""
    cadena, e = [], error
    while e is not None and all(e is not x for x in cadena):    # el error y sus causas (raise ... from e)
        cadena.append(e)
        e = e.__cause__ or e.__context__
    if any(isinstance(x, BloqueoCloudflare) or _desafio_cloudflare(x) for x in cadena):
        return "cloudflare"          # el desafio manda aunque un lector lo haya envuelto en otro error
    for error in cadena:
        if isinstance(error, urllib.error.HTTPError):
            return "bloqueo" if error.code in BLOQUEOS else "error"
        if isinstance(error, RuntimeError) and "no se insiste" in str(error):
            return "bloqueo"
        if isinstance(error, (urllib.error.URLError, OSError, TimeoutError)):
            return "red"
    return "error"


def relevar(leer, espera=None, dormir=None):
    """Corre la lectura de una fuente con la regla fija de la spec 061 (error conocido E1): si trae 0 productos o se corta
    la red, se espera `espera` segundos y se reintenta UNA vez. Un bloqueo (Cloudflare, 403, 429, 503) no se reintenta: es
    una respuesta de la tienda (principio III). Devuelve (items, error, reintentada); con error, items es []."""
    espera = ESPERA_REINTENTO if espera is None else espera
    dormir = dormir or time.sleep
    reintentada = False
    for intento in (1, 2):
        try:
            items = leer()
        except Exception as e:                       # una fuente caida no voltea el indice
            if intento == 1 and motivo_de(e) == "red":
                print("  " + AMAR + "! " + type(e).__name__ + ": se reintenta en " + str(espera) + " s" + FIN)
                reintentada = True
                dormir(espera)
                continue
            return [], e, reintentada
        if items or intento == 2:
            return items, None, reintentada
        print("  " + AMAR + "! trajo 0 productos: se reintenta en " + str(espera) + " s" + FIN)
        reintentada = True
        dormir(espera)
    return [], None, reintentada   # no se llega: el segundo intento siempre vuelve


# --- Enumeracion de listados ------------------------------------------------


def vendidos(tienda):
    """{url: puesto} de lo mas vendido segun el orden que publica la propia tienda (spec 019): en WooCommerce, el de su
    Store API por ventas totales (orderby=popularity), de toda la tienda; en VTEX, el de su busqueda (OrderByTopSaleDESC),
    por categoria, y un aviso en dos categorias se queda con su mejor puesto. Son puestos, no cantidades: la tienda no
    dice cuanto vendio. Otros catalogos no publican ese orden: nada."""
    cfg, base = tienda["catalogo"], tienda["base"].rstrip("/")
    if cfg["tipo"] == "woocommerce":
        por_pagina = min(cfg.get("por_pagina", 100), 100)
        plantilla = f"{base}/wp-json/wc/store/v1/products?orderby=popularity&per_page={por_pagina}&page={{n}}"
        filas = []
        for n in range(1, TOPE_PAGINAS + 1):
            try:
                pagina = json.loads(bajar(plantilla.format(n=n)).lstrip("\ufeff"))
            except (urllib.error.URLError, OSError, ValueError):
                break
            filas += pagina if isinstance(pagina, list) else []
            if not pagina or len(filas) >= TOPE_VENDIDOS:
                break
            time.sleep(PAUSA)
        puestos = {}
        for f in filas[:TOPE_VENDIDOS]:
            if f.get("permalink"):
                puestos.setdefault(f["permalink"], len(puestos) + 1)
        return puestos
    if cfg["tipo"] == "vtex":
        arbol = json_vtex(bajar(base + API_VTEX + "category/tree/3"))
        puestos = {}
        for cat in categorias_vtex(arbol, tuple(cfg["rubros"]), ()) if cfg.get("rubros") else categorias_vtex(arbol):
            url = f"{base}{API_VTEX}products/search?fq=C:{cat}&O=OrderByTopSaleDESC&_from=0&_to={POR_PEDIDO_VTEX - 1}"
            try:
                filas = json_vtex(bajar(url))
            except (urllib.error.URLError, OSError, ValueError):
                continue
            links = [p.get("link") for p in (filas if isinstance(filas, list) else []) if isinstance(p, dict)]
            for n, link in enumerate([l for l in links if isinstance(l, str)][:TOPE_VENDIDOS], 1):
                u = absoluta(base, link)
                puestos[u] = min(puestos.get(u, n), n)
            time.sleep(PAUSA)
        return puestos
    return {}


# --- Un aviso, una vez ---------------------------------------------------------------------------------------------

_SEGUIMIENTO = re.compile(r"^(utm_|gclid|fbclid|msclkid|ref=|source=|mc_|_hs)", re.I)


def url_clave(url):
    """La misma direccion escrita distinto: sin esquema ni "www", sin barra final ni parametros de seguimiento. Es la
    misma regla que urlClave() de js/buscador.js: un parametro que identifica al producto (?variante=2) se conserva."""
    m = re.match(r"^https?://(?:www\.)?([^/?#]*)([^?#]*)(?:\?([^#]*))?", str(url), re.I)
    if not m:
        return str(url)
    params = sorted(p for p in (m.group(3) or "").split("&") if p and not _SEGUIMIENTO.match(p))
    return m.group(1).lower() + re.sub(r"/+$", "", m.group(2)) + ("?" + "&".join(params) if params else "")


_PRODUCTO_ML = re.compile(r"^https?://(?:www\.)?mercadolibre\.com\.ar/(?:[^/?#]*/)?p/(MLA\d+)", re.I)


def clave_aviso(url):
    """url_clave, salvo un producto de catalogo de Mercado Libre: lo identifica su numero (/p/MLA...), no el texto de la
    direccion, que cambia entre quien lo publica (ComparaYa, la API)."""
    m = _PRODUCTO_ML.match(str(url))
    return "mercadolibre.com.ar/p/" + m.group(1).upper() if m else url_clave(url)


def sin_repetir_agregador(filas, agregadores):
    """Las filas del indice sin las de un agregador (ComparaYa) que repiten un aviso que llega directo de la tienda
    (Mercado Libre por su API incluido): el directo trae el precio y el stock del dia; el del agregador puede ser viejo.
    Conserva el orden."""
    directas = {clave_aviso(campo.url(f)) for f in filas if campo.tienda(f) not in agregadores}
    return [f for f in filas if campo.tienda(f) not in agregadores or clave_aviso(campo.url(f)) not in directas]


# Un precio de nueve cifras es el relleno que algunas tiendas dejan en avisos sin precio real (OnCity: $999.999.999). El mas
# caro del indice es un TV de $46.000.000; con ocho cifras nada es creible, asi que a partir de $100.000.000 no entra.
PRECIO_RELLENO = 100_000_000


def sin_precio_de_relleno(filas):
    """Las filas del indice sin las de precio de relleno (>= $100.000.000), que torcian medianas y busquedas. Conserva el orden."""
    return [f for f in filas if campo.precio(f) < PRECIO_RELLENO]


# --- Part number desde la ficha del producto (B3-bis) ----------------------------------------------------------

def _dias(entrada, hoy):
    try:
        return (hoy - date.fromisoformat(entrada["dia"])).days
    except (KeyError, TypeError, ValueError):
        return 10 ** 6          # una entrada ilegible cuenta como vieja


def leer_fichas(carpeta):
    """La cache {url: {"mpn": codigo o None, "dia": fecha}} que dejo la corrida anterior; vacia si falta o esta rota."""
    try:
        datos = json.loads((Path(carpeta) / FICHAS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return datos if isinstance(datos, dict) else {}


def escribir_fichas(carpeta, cache):
    """Guarda la cache ordenada (diffs chicos en la rama `historial`) y no toca el archivo si no cambio nada."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / FICHAS
    texto = json.dumps(cache, ensure_ascii=False, sort_keys=True, indent=0)
    try:
        if ruta.read_text(encoding="utf-8") == texto:
            return
    except OSError:
        pass
    archivos.escribir_atomico(ruta, texto)


def completar_con_fichas(tienda, items, cache, hoy, pedir=None, dormir=time.sleep):
    """Las tiendas que no publican el part number en el listado lo traen en la ficha de cada producto. Esto pide
    la ficha de los avisos de los rubros de `tienda["ficha"]["rubros"]` que todavia no la tienen y completa
    `it["sku"]`, que es lo que despues agrupa el mismo modelo entre tiendas.

    Cuesta un pedido por aviso, una sola vez: el resultado (tambien "sin codigo") queda en `cache` y se reintenta a
    los REINTENTO_DIAS. Se piden como mucho `tope` fichas por corrida, con pausa; si la tienda bloquea (403, 429,
    503) no se insiste esa corrida. Devuelve {"pedidas", "pendientes", "bloqueada"}."""
    resumen = {"pedidas": 0, "pendientes": 0, "bloqueada": False}
    cfg = tienda.get("ficha")
    if not cfg:
        return resumen
    pedir = pedir or bajar
    rubros, tope = set(cfg.get("rubros", ())), cfg.get("tope", 40)
    for it in items:
        if it.get("sku") or modelo.rubro_de(it["nombre"]) not in rubros or modelo.bloqueado_para_agrupar(it["nombre"]):
            continue
        guardada = cache.get(it["url"])
        if guardada and (guardada.get("mpn") or _dias(guardada, hoy) < REINTENTO_DIAS):
            if guardada.get("mpn"):
                it["sku"] = guardada["mpn"]
            continue
        if resumen["bloqueada"] or resumen["pedidas"] >= tope:
            resumen["pendientes"] += 1
            continue
        try:
            pagina = pedir(it["url"])
        except urllib.error.HTTPError as e:
            if e.code in BLOQUEOS:
                resumen["bloqueada"] = True
                resumen["pendientes"] += 1
            continue            # un 404 u otro error: no se guarda, se prueba en la proxima
        except (urllib.error.URLError, OSError):
            continue
        mpn = modelo.mpn_de_ficha(pagina, cfg["extractor"])
        cache[it["url"]] = {"mpn": mpn, "dia": hoy.isoformat()}
        if mpn:
            it["sku"] = mpn
        resumen["pedidas"] += 1
        dormir(PAUSA_FICHA)
    vivas = {it["url"] for it in items}
    for url in [u for u, e in cache.items() if u.startswith(tienda["base"]) and u not in vivas and _dias(e, hoy) > PODA_DIAS]:
        del cache[url]
    return resumen


# --- Diagnostico de una fuente nueva ---------------------------------------

SONDAS = {
    "og": (r'property="og:price:amount"\s+content="([\d.]+)"', "Open Graph"),
    "meta": (r'name="product:price:amount"\s+content="([\d.]+)"', "meta product:price"),
    "itemprop": (r'itemprop="price"\s+content="([\d.]+)"', "microdatos schema.org"),
    "jsonld": (r'"@type"\s*:\s*"Offer"[\s\S]{0,300}?"price"\s*:\s*"?([\d.]+)"?', "JSON-LD"),
    "twitter": (r'name="twitter:data1"\s+content="[^\d]*([\d.,]+)"', "Twitter card"),
}


def probar(url):
    print("\n" + NEG + "Probando" + FIN + " " + url + "\n")
    try:
        html = bajar(url)
    except (urllib.error.URLError, OSError) as e:
        print("  " + ROJO + FALLA + " no pude bajarla: " + str(e) + FIN)
        return 1
    print("  " + format(len(html), ",") + " bytes\n")
    sirve = []
    for clave, (patron, desc) in SONDAS.items():
        m = re.search(patron, html)
        if m:
            print("  " + VERDE + OK + FIN + " " + clave.ljust(10) + desc.ljust(24)
                  + NEG + "$" + m.group(1) + FIN)
            sirve.append(clave)
        else:
            print("  " + GRIS + FALLA + " " + clave.ljust(10) + desc + FIN)
    print()
    if sirve:
        print("  " + VERDE + "Usa" + FIN + '  "extractor": "' + sirve[0] + '"  en tiendas.json')
        print("  " + GRIS + "Falta solo declarar como enumerar el catalogo: "
              "sitemap, enlaces, terminos o api." + FIN)
    else:
        print("  " + AMAR + "Ningun extractor generico funciona: la fuente arma el precio con")
        print("  JavaScript. Fijate si publica un catalogo o una API JSON, como CompraGamer")
        print("  y ComparaYa, y usa \"tipo\": \"json\" o \"api\"." + FIN)
    return 0


# --- Principal --------------------------------------------------------------

def leer_foto(carpeta):
    """El indice de antes de hoy que dejo la ultima corrida sin historial: {"generado", "precios": {(tienda, url): (nombre, precio)}}."""
    try:
        with (carpeta / FOTO).open(encoding="utf-8") as f:
            datos = json.load(f)
    except OSError:
        return None
    except ValueError:
        (carpeta / FOTO).unlink(missing_ok=True)
        return None
    return {"generado": str(datos.get("generado", "")),
            "precios": {(campo.tienda(f), campo.url(f)): (campo.nombre(f), campo.precio(f)) for f in datos.get("productos", []) if len(f) >= 4}}


def guardar_foto(carpeta, anterior):
    """Deja el indice anterior como foto, para que la proxima corrida sin historial tenga contra que comparar."""
    carpeta.mkdir(parents=True, exist_ok=True)
    if not anterior:
        return None
    archivos.escribir_atomico(carpeta / FOTO, json.dumps({"generado": anterior.get("generado", ""), "productos": [
        [campo.nombre(f), campo.precio(f), campo.url(f), campo.tienda(f)] for f in anterior.get("productos", []) if len(f) >= 4]},
        ensure_ascii=False, separators=(",", ":")))
    return leer_foto(carpeta)


def ultimo_ok_de(anterior, series):
    """{tienda: date} el ultimo dia con productos que se conoce de cada tienda, para sembrar el estado de la spec 066:
    el `relevado` del indice anterior (la ultima vez que entro fresca) o, si es mas nuevo, su ultimo precio en el
    historial (que solo anota cambios: es una cota por abajo)."""
    ultimo = {}
    for clave, t in ((anterior or {}).get("tiendas") or {}).items():
        try:
            ultimo[clave] = date.fromisoformat(str((t or {}).get("relevado") or "")[:10])
        except ValueError:
            pass
    for (clave, _), eventos in series.items():
        fechas = [f for f, precio in eventos if precio]
        if fechas and (clave not in ultimo or max(fechas) > ultimo[clave]):
            ultimo[clave] = max(fechas)
    return ultimo


def leer_catalogo(fuente, max_paginas, desde_pc=False):
    """Los productos de una fuente segun su catalogo.tipo, con el extractor que le toca. Lo usan main() y relevo_pc.py
    (spec 067): la PC lee con los mismos extractores, el mismo User-Agent y el mismo ritmo que el runner. `desde_pc`
    (solo listados) mira el Crawl-delay de robots.txt y ante el primer 403 espera ESPERA_403_PC y reintenta una vez."""
    return lectores.leer(fuente, max_paginas, desde_pc=desde_pc)


def observar_falla(fuente, motivo, error, observar):
    """Clasifica una fuente que no trajo productos (spec 066) con `observar(clase, caida)` y devuelve su estado. Si no
    fue un bloqueo, SIEMPRE se confirma con un ping a la portada: muerta solo si el ping da NXDOMAIN o 52x (aunque el
    catalogo haya dado el mismo error, se puede haber caido el DNS del runner un momento). `caida` dice si fue por la
    red o por muerte, lo que mide el freno global."""
    if motivo in ("bloqueo", "cloudflare"):
        return observar(estado_tiendas.BLOQUEO, False)
    ping = estado_tiendas.sondeo(bajar, fuente.get("base"))
    muerta = ping == estado_tiendas.MUERTA
    red = not muerta and (estado_tiendas.es_red(error) or ping == estado_tiendas.RED)
    return observar(estado_tiendas.clasificar(0, motivo, muerta), muerta or red)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Arma el indice de busqueda.")
    ap.add_argument("--solo", metavar="FUENTE")
    ap.add_argument("--tipo", metavar="TIPO", help="releva solo las fuentes de ese catalogo.tipo (vtex, woocommerce...)")
    ap.add_argument("--max-paginas", type=int, default=TOPE_PAGINAS)
    ap.add_argument("--probar", metavar="URL", help="diagnostica una fuente nueva")
    ap.add_argument("--historial", metavar="DIR", default=str(HISTORIAL),
                    help="carpeta del historial de precios")
    args = ap.parse_args(argv)

    if args.probar:
        return probar(args.probar)

    fuentes = {k: v for k, v in json.loads(TIENDAS.read_text(encoding="utf-8")).items()
               if not k.startswith("_")}
    if args.solo and args.solo not in fuentes:
        print(ROJO + "Fuente desconocida: " + args.solo + FIN)
        print("Opciones: " + ", ".join(fuentes))
        return 1

    def filas_de(datos):
        """Las filas de un indice o de la foto, ya completas y sin las URL que hoy no pasan."""
        for fila in datos.get("productos", []):
            fila = list(fila)[:14] + FILA_VACIA[len(fila):]   # filas viejas: cada faltante con su valor (las bajas, vacias)
            if url_valida(campo.url(fila)):                           # un indice viejo no reintroduce una URL que hoy no pasa
                fila[campo.MODELO] = campo.modelo(fila) or modelo.modelo_de(campo.nombre(fila))    # lo que vino de un catalogo se conserva
                yield fila

    previo, relevado = {}, {}
    anterior = None
    if INDICE.exists():
        anterior = json.loads(INDICE.read_text(encoding="utf-8"))
        for fila in filas_de(anterior):
            previo.setdefault(campo.tienda(fila), []).append(fila)
        # Cuando se relevo por ultima vez cada fuente. Lo que se reusa de una
        # fuente caida conserva esa hora: no es un precio de hoy. Un indice
        # anterior a este campo usa la fecha en que se genero.
        for clave in previo:
            relevado[clave] = ((anterior.get("tiendas") or {}).get(clave, {}).get("relevado")
                               or anterior.get("generado"))

    # El historial vive en su propia rama y no en la cache de Actions. La clave
    # es (tienda, url): CompraGamer y ComparaYa publican las mismas URLs con
    # precios distintos, y con la URL sola una pisaba a la otra.
    carpeta = Path(args.historial)
    estado = historial.leer(carpeta)
    series = serie.cargar(carpeta)               # para la baja propia y los sellos de minimo y de rebaja inflada
    if not series:
        estado = {}                              # sin series no hay historial: el estado suelto no alcanza para medir bajas
    hoy = datetime.now(AR).date()

    # Sin historial (el checkout de la rama `historial` se cae, o es la primera vez) no hay de donde sacar las bajas, los
    # tachados ni el "desde": el indice sale con 0 bajas en todos los rubros. Pero el indice de la corrida anterior es el
    # precio que se conocia: la baja contra el se cuenta igual («ayer $X», como el sello k de la spec 038). Ese indice se
    # guarda como foto junto al historial, y una foto de un dia anterior se usa hasta que una corrida la reemplace. Si es de
    # hoy no se toca: la segunda corrida del dia no inventa bajas contra la primera (18/10).
    if series:
        (carpeta / FOTO).unlink(missing_ok=True)           # volvio el historial: la foto no se usa mas
        foto = None
    else:
        foto = leer_foto(carpeta)
        if foto and foto["generado"][:10] >= hoy.isoformat():
            foto = None                                  # la foto es de hoy: comparar contra ella es comparar contra hoy mismo
        elif not foto:
            foto = guardar_foto(carpeta, anterior)
        if foto:
            print("  " + GRIS + "sin historial: las bajas se miden contra el indice del " + foto["generado"][:10] + FIN)
    precios_antes = foto["precios"] if foto else None

    # La baja propia se mide contra los precios de antes de hoy (serie.piso_previo): si el indexador corre dos veces en
    # el dia, la segunda no compara contra lo que guardo la primera (18/10: 29 bajas en el historial, 0 en el indice).
    vivos = historial.vivos_por_tienda(estado)
    if not vivos:
        # D2: sin historial no hay de donde contar los vivos, pero el indice de la
        # corrida anterior los tiene: si una tienda publica una fraccion de lo que
        # tenia, salud la marca "baja" (y D1 conserva el catalogo anterior) igual.
        vivos = {clave: len(filas) for clave, filas in previo.items()}

    def reusable(fuente, clave):
        """Si lo de la corrida anterior se puede reusar (E1). Para una tienda con relevo desde la PC, solo si ese relevo tiene
        menos de VIGENCIA_HORAS: a las 36 h sus precios dejan de publicarse (spec 067), no se estiran hasta la pausa."""
        if clave not in previo:
            return False
        if fuente.get("relevo") != relevo_pc.VIA or relevo_pc.vigente(relevado.get(clave), datetime.now(AR)):
            return True
        print("  " + GRIS + "lo anterior es del " + str(relevado.get(clave)) + ": mas de " + str(relevo_pc.VIGENCIA_HORAS)
              + " h, no se publica" + FIN)
        return False

    salida, resumen, relevados, actuales, frescas = [], {}, {}, {}, set()
    por_confirmar, notas = [], {}
    por_pc = {}                                  # spec 067: {tienda: relevado} de las servidas por el relevo de la PC                # notas: por que fallo cada fuente y si se reintento (spec 061)
    # spec 066: estado de salud de cada tienda entre corridas (activa, pausa, baja), en la carpeta del historial. La
    # primera vez se siembra con lo que ya se sabe: el ultimo relevamiento del indice anterior o el ultimo precio del
    # historial. Una tienda en baja ni se releva (salvo el ping semanal) y una en pausa no reusa sus precios viejos.
    rotas = set()
    estados = estado_tiendas.leer(carpeta, rotas)
    sembradas = set(fuentes) if estados is None else {k for k in rotas if k in fuentes}
    if sembradas:                                # la primera vez, o un registro roto que se descarto al leer
        estados = dict(estados or {}, **estado_tiendas.sembrar(sembradas, ultimo_ok_de(anterior, series),
                                                               serie.inicio(series), hoy))
    cambios = []
    # Freno global: lo que habia antes de cada falla de hoy, que tiendas se midieron y cuales cayeron por red o muerte.
    previos, medidas, caidas = {}, set(), set()

    def observar(clave, clase, detalle="", caida=False):
        medidas.add(clave)
        if caida:
            caidas.add(clave)
        if clase != estado_tiendas.OK and clave not in previos:
            previos[clave] = dict(estados.get(clave) or estado_tiendas.registro_nuevo())
        estados[clave], cambio = estado_tiendas.observar(estados.get(clave), clase, hoy, detalle,
                                                         puede_pausar=clave not in sembradas)
        if cambio:
            cambios.append(dict(cambio, clave=clave, nombre=fuentes[clave]["nombre"]))
            print("  " + AMAR + "! estado: " + cambio["de"] + " -> " + cambio["a"] + FIN)
        return estados[clave]["estado"]

    fichas = leer_fichas(carpeta)                # part numbers ya leidos de las fichas (B3-bis)
    for clave, fuente in fuentes.items():
        if (not fuente.get("activa", True) or (args.solo and clave != args.solo)
                or (args.tipo and fuente["catalogo"]["tipo"] != args.tipo)):
            if clave in previo:                      # conservo lo que ya tenia indexado
                salida.extend(previo[clave])
                resumen[clave] = (len(previo[clave]), "sin tocar")
            continue
        print("\n" + NEG + fuente["nombre"] + FIN)
        t0 = time.time()
        tipo = fuente["catalogo"]["tipo"]
        registro = estados.get(clave) or estado_tiendas.registro_nuevo()
        if registro["estado"] == estado_tiendas.BAJA and not args.solo:
            if not estado_tiendas.toca_ping(registro, hoy):
                print("  " + GRIS + "dada de baja: se sondea una vez por semana" + FIN)
                resumen[clave] = (0, "dada de baja")
                continue
            ping = estado_tiendas.sondeo(bajar, fuente.get("base"))
            if ping == estado_tiendas.RED:           # no se pudo saber (puede ser el runner): se reintenta manana
                medidas.add(clave)
                caidas.add(clave)
                print("  " + GRIS + "dada de baja: el ping no llego (red), se reintenta manana" + FIN)
                resumen[clave] = (0, "dada de baja, ping sin respuesta")
                continue
            estados[clave] = dict(registro, ultimo_ping=hoy.isoformat())
            if ping == estado_tiendas.MUERTA:
                observar(clave, estado_tiendas.MUERTA, "sigue sin responder", caida=True)
                print("  " + GRIS + "dada de baja: sigue sin responder" + FIN)
                resumen[clave] = (0, "dada de baja, sigue muerta")
                continue
            print("  " + VERDE + "dada de baja pero responde: se releva entera" + FIN)

        def leer(fuente=fuente):
            return leer_catalogo(fuente, args.max_paginas)

        # spec 061: reintento unico ante 0 productos o un corte de red; un bloqueo no se reintenta. Si sigue sin productos,
        # se usan los de la corrida anterior con su fecha de relevado vieja (principio II: /estado/ y el sitio la muestran).
        items, error, reintentada = relevar(leer)
        # spec 067: una tienda que bloquea la IP del runner se lee desde la PC del dueno y el resultado llega por la rama
        # `historial` (relevo-pc/<tienda>.json). Si el relevo directo da bloqueo o 0 y el de la PC tiene menos de 36 h, se
        # usan esos productos con su fecha real; uno mas viejo no se publica (sigue el camino de siempre).
        if fuente.get("relevo") == relevo_pc.VIA and (error is not None or not any(url_valida(it.get("url"))
                                                                                   for it in items)):
            pc = relevo_pc.leer_vigente(carpeta, clave, datetime.now(AR), base=fuente.get("base"))
            directo = motivo_de(error) if error is not None else "0 productos"
            if pc:
                print("  " + AMAR + "! directo: " + directo + "; uso el relevo de la PC del " + pc["relevado"]
                      + " (" + str(pc["cantidad"]) + " productos)" + FIN)
                notas[clave] = {"motivo": "relevo pc", "via": relevo_pc.VIA, "reintentada": reintentada,
                                "detalle": "directo: " + directo + "; relevo de la PC del " + pc["relevado"]}
                items, error = pc["productos"], None
                por_pc[clave] = pc["relevado"]
            else:
                print("  " + GRIS + "sin relevo de la PC de menos de " + str(relevo_pc.VIGENCIA_HORAS) + " h" + FIN)
        if error is not None:
            motivo = motivo_de(error)
            print("  " + ROJO + FALLA + " " + type(error).__name__ + ": " + str(error)[:70] + FIN)
            notas[clave] = {"motivo": motivo, "detalle": (type(error).__name__ + ": " + str(error))[:160],
                            "reintentada": reintentada}
            if observar_falla(fuente, motivo, error,
                              lambda c, r, d=notas[clave]["detalle"], k=clave: observar(k, c, d, r)) \
                    != estado_tiendas.ACTIVA:
                resumen[clave] = (0, "fallo (" + motivo + "), " + estados[clave]["estado"] + ": no se publica")
            elif reusable(fuente, clave):
                salida.extend(previo[clave])
                resumen[clave] = (len(previo[clave]), "fallo (" + motivo + "), uso el anterior")
            else:
                resumen[clave] = (0, "fallo (" + motivo + ")")
            relevados[clave] = 0
            continue
        # Ni "javascript:" ni comillas: la URL va a un href del sitio. Se filtra antes de contar, asi la salud de la fuente
        # mide lo que de verdad entra al indice, y se avisa cuanto se descarto.
        validos = [it for it in items if url_valida(it.get("url"))]
        if len(validos) < len(items):
            print("  " + AMAR + "! " + str(len(items) - len(validos)) + " avisos con una URL invalida, descartados" + FIN)
        items = validos
        if not items:
            # Un bloqueo en los listados no tira excepcion: cada pagina falla y se
            # corta. Cero productos es una fuente caida, no un catalogo vacio.
            print("  " + ROJO + FALLA + " no trajo ningun producto" + FIN)
            notas[clave] = {"motivo": "sin productos", "reintentada": reintentada,
                            "detalle": "0 productos" + (", tambien en el reintento" if reintentada else "")}
            if observar_falla(fuente, "sin productos", None,
                              lambda c, r, d=notas[clave]["detalle"], k=clave: observar(k, c, d, r)) \
                    != estado_tiendas.ACTIVA:
                resumen[clave] = (0, "sin productos, " + estados[clave]["estado"] + ": no se publica")
            elif reusable(fuente, clave):
                salida.extend(previo[clave])
                resumen[clave] = (len(previo[clave]), "sin productos, uso el anterior")
            else:
                resumen[clave] = (0, "sin productos")
            relevados[clave] = 0
            continue
        if fuente.get("ficha"):
            f = completar_con_fichas(fuente, items, fichas, hoy)
            print("  " + VERDE + OK + FIN + " fichas " + PUNTO + " " + str(f["pedidas"]) + " pedidas, "
                  + str(f["pendientes"]) + " pendientes para otra corrida")
            if f["bloqueada"]:
                print("  " + AMAR + "! la tienda bloqueo las fichas: no se insiste hoy" + FIN)
        try:
            puestos = vendidos(fuente)
        except Exception as e:                       # sin el orden de la tienda, la tienda entra igual, sin puestos
            print("  " + AMAR + "! sin lo mas vendido: " + type(e).__name__ + FIN)
            puestos = {}
        if puestos:
            print("  " + VERDE + OK + FIN + " lo mas vendido " + PUNTO + " " + str(len(puestos)) + " puestos")
        rebaja_real = bool(fuente.get("lista_es_oferta"))
        if reintentada and clave not in por_pc:
            notas[clave] = {"motivo": "recuperada", "detalle": "anduvo en el reintento", "reintentada": True}
        relevados[clave] = len(items)
        # D1: si trajo menos del umbral de los que tenia vivos en el historial, conserva el catalogo de la corrida
        # anterior y queda "baja" en salud (una tienda que bloquea a medias no recorta su catalogo publicado). Se
        # anotan igual los precios de hoy: el historial no registra las bajas de una tienda bajo el umbral, pero si
        # sus cambios de precio.
        if vivos.get(clave) and clave in previo and len(items) < salud.UMBRAL * vivos[clave]:
            observar(clave, estado_tiendas.OK)
            for it in items:
                if clave not in por_pc or por_pc[clave][:10] == hoy.isoformat():
                    actuales[(clave, it["url"])] = it["precio"]
            salida.extend(previo[clave])
            resumen[clave] = (len(previo[clave]), "baja, uso el anterior")
            print("  " + AMAR + "! trajo " + str(len(items)) + " de " + str(vivos[clave])
                  + " productos: conservo el anterior" + FIN)
            continue
        frescas.add(clave)
        observar(clave, estado_tiendas.OK)
        bajaron = 0
        for it in items:
            # Baja propia: lo que valia segun el historial. Este dato no depende
            # de lo que publique la tienda, asi que vale para todas. Se mide contra
            # el precio mas bajo de los 30 dias anteriores (como la directiva Omnibus),
            # no contra el de ayer: volver al precio de siempre despues de una suba no
            # es una baja (23/10: la MSI Z790-P de SCP paso de $362.801 a $621.600 por
            # un dia y al volver a $363.975 se publico como «−41%»).
            eventos = series.get((clave, it["url"]), [])
            piso = serie.piso_previo(eventos, hoy)
            propia = piso if piso and piso > it["precio"] else 0
            # Con entre 3 y 6 dias de seguimiento no hay baja de 30 dias, pero si lo que se midio: se guarda la baja contra el
            # menor precio registrado y el sello «k» (en seguimiento) para decirlo asi y no como una baja verificada (spec 038).
            corto = False
            if not piso:
                piso_c = serie.piso_corto(eventos, hoy)
                if piso_c and piso_c > it["precio"]:
                    propia, corto = piso_c, True
            lista = it.get("lista") or 0
            # Solo guardo el tachado si es una rebaja de verdad: en varias tiendas
            # el "precio de lista" es apenas el precio sin transferencia. Y, como
            # pide Omnibus para anunciar una rebaja, solo si seguimos el producto hace
            # una semana y hoy esta en su precio mas bajo de los 30 dias anteriores
            # (spec 035, 24/10: 8 de las 10 ofertas eran tachados de Mercado Libre de
            # 33% a 58% de productos que seguiamos hacia 2 o 3 dias).
            if not rebaja_real or not lista or lista <= it["precio"] or not piso or it["precio"] > piso:
                lista = 0
            if clave not in por_pc or por_pc[clave][:10] == hoy.isoformat():
                actuales[(clave, it["url"])] = it["precio"]   # un relevo de la PC de ayer no se anota como precio de hoy
            desde = serie.desde_cuando(eventos, hoy, it["precio"])
            # Sin historial, lo unico que se sabe es el precio de la foto de ayer: cuenta como baja en seguimiento si los dos
            # precios son del mismo orden (una caja de RGB de $8.000 «ayer $5.000» no dice nada) y se cuenta como «ayer $X».
            if precios_antes is not None and not propia:
                antes = precios_antes.get((clave, it["url"]))
                if antes and antes[1] > it["precio"] and antes[1] <= it["precio"] * MAX_BAJA_FOTO:
                    propia, corto = antes[1], True
                    desde = date.fromisoformat(foto["generado"][:10]) if foto["generado"] else desde
            if propia:
                bajaron += 1
            # Bajas de 7 y 31 dias (%): vacias si el historial no llega; 0 si no bajo. Van al final: el sitio lee por posicion.
            b7 = serie.baja_en(eventos, hoy, it["precio"], 7)
            b31 = serie.baja_en(eventos, hoy, it["precio"], 31)
            fila = [it["nombre"], it["precio"], it["url"], clave,
                    str(it.get("via") or ""), lista, propia,
                    it.get("imagen") if url_valida(it.get("imagen")) else "",   # la foto va a un CSS del sitio
                    (it.get("sellos") or "")
                    + serie.sellos_de(eventos, hoy, it["precio"]) + ("k" if corto else ""),
                    modelo.modelo_de(it["nombre"], it.get("sku")),
                    desde.isoformat() if desde else "",
                    "" if b7 is None else b7,
                    "" if b31 is None else b31,
                    puestos.get(it["url"], 0)]
            salida.append(fila)
            if it.get("sku_tienda") and not campo.modelo(fila):
                por_confirmar.append((fila, it["sku_tienda"]))
        if bajaron:
            print("  " + VERDE + str(bajaron) + " bajaron de precio" + FIN)
        resumen[clave] = (len(items), format(time.time() - t0, ".0f") + "s")
        print("  " + VERDE + OK + FIN + " " + str(len(items)) + " productos")

    # Freno global (spec 066): con 30 % o mas de las tiendas medidas caidas por red o muerte, el problema es el runner o
    # un bug, no ellas. La corrida no suma contadores: cada tienda que fallo vuelve a su registro de antes, sin cambios
    # de estado, y si hoy se la saco del indice por un pase a pausa que no cuenta, entra con lo anterior.
    freno = {"activo": estado_tiendas.frenar(len(medidas), len(caidas)), "relevadas": len(medidas),
             "caidas": len(caidas), "proporcion": round(len(caidas) / len(medidas), 2) if medidas else 0}
    if freno["activo"]:
        print("\n" + AMAR + "! freno global: " + str(len(caidas)) + " de " + str(len(medidas))
              + " tiendas cayeron por la red o muertas. Esta corrida no suma contadores de pausa ni de baja." + FIN)
        for clave, antes in previos.items():
            provisional = estados[clave]["estado"]
            estados[clave] = antes
            if (provisional != estado_tiendas.ACTIVA and antes["estado"] == estado_tiendas.ACTIVA
                    and clave in previo and clave not in frescas):
                salida.extend(previo[clave])
                resumen[clave] = (len(previo[clave]), "fallo, freno global: uso el anterior")
        cambios = [c for c in cambios if c["clave"] not in previos]

    # Antes de confirmar codigos: la copia del agregador no cuenta como "otra tienda" que nombra el mismo codigo.
    antes_de_sacar = len(salida)
    salida = sin_repetir_agregador(salida, {k for k, v in fuentes.items() if v.get("segunda_opinion")})
    repetidos = antes_de_sacar - len(salida)
    antes_de_relleno = len(salida)
    salida = sin_precio_de_relleno(salida)
    if antes_de_relleno != len(salida):
        print("  " + str(antes_de_relleno - len(salida)) + " avisos con precio de relleno (>= $100.000.000) descartados")
    modelo.confirmar_codigos_de_tienda(salida, por_confirmar)   # el sku de WooCommerce, si otra tienda lo nombra
    modelo.completar_con_conocidos(salida)     # los avisos que nombran un codigo ya conocido
    if fichas or (carpeta / FICHAS).exists():
        escribir_fichas(carpeta, fichas)
    generado = datetime.now(AR).isoformat(timespec="minutes")
    relevado.update(dict.fromkeys(frescas, generado))
    relevado.update(por_pc)                      # lo que vino de la PC lleva la hora en que se leyo, no la de ahora
    informe = salud.evaluar(vivos, relevados, {k: v["nombre"] for k, v in fuentes.items()}, generado, notas=notas)
    estados = {k: r for k, r in estados.items() if k in fuentes}
    estado_tiendas.escribir(carpeta, estados, hoy)
    informe["tiendas"] = {k: {"nombre": fuentes[k]["nombre"], "estado": r["estado"], "ultima": r["ultima"],
                              "sin_productos_desde": r["sin_productos_desde"]} for k, r in estados.items()}
    informe["cambios"] = cambios
    informe["freno"] = freno
    de_baja = {k for k, r in estados.items() if r["estado"] == estado_tiendas.BAJA}
    sanas = {k for k, f in informe["fuentes"].items() if f["estado"] == "ok"
             and (k not in por_pc or por_pc[k][:10] == generado[:10])}   # sin precios de hoy no se anotan bajas
    filas = historial.cambios(estado, actuales, sanas, generado[:10])
    ruta_csv = historial.escribir(carpeta, generado[:10], filas)
    archivos.escribir_atomico(SALUD, json.dumps(informe, ensure_ascii=False, indent=1))

    datos = {
        "generado": generado,
        # spec 066: una tienda dada de baja no se lista; una en pausa se lista con su estado (y sin productos)
        "tiendas": {k: dict({"nombre": v["nombre"], "color": v["color"],
                             "segunda": bool(v.get("segunda_opinion"))},
                            **({"relevado": relevado[k]} if relevado.get(k) else {}),
                            **({"estado": estado_tiendas.PAUSA} if estados.get(k, {}).get("estado") == estado_tiendas.PAUSA else {}))
                    for k, v in fuentes.items() if k not in de_baja},
        "campos": CAMPOS,
        # desde cuando se siguen los precios: "sin cambios desde" no puede ir mas atras que esta fecha
        "historial": {"inicio": (serie.inicio(series) or date.min).isoformat() if series else ""},
        "productos": salida,
    }
    archivos.escribir_atomico(INDICE, json.dumps(datos, ensure_ascii=False, separators=(",", ":")))
    print("\n" + NEG + "Resumen" + FIN)
    for clave, (n, nota) in resumen.items():
        print("  " + fuentes[clave]["nombre"].ljust(14) + str(n).rjust(6)
              + " productos  " + GRIS + nota + FIN)
    kb = INDICE.stat().st_size / 1024
    bajaron = sum(1 for f in salida if len(f) > 6 and campo.antes(f))
    print("\n  " + VERDE + OK + FIN + " indice.json " + PUNTO + " " + str(len(salida))
          + " productos " + PUNTO + " " + format(kb, ".0f") + " KB")
    if repetidos:
        print("  " + VERDE + OK + FIN + " " + str(repetidos) + " avisos del agregador repetian el de una tienda directa: "
              "queda el de la tienda")
    if estado:
        print("  " + VERDE + OK + FIN + " " + str(bajaron) + " bajaron de precio segun el historial")
    elif foto:
        print("  " + VERDE + OK + FIN + " sin historial: " + str(bajaron) + " mas baratas que el indice del "
              + foto["generado"][:10])
    else:
        print("  " + GRIS + "historial vacio: las bajas propias empiezan a contar "
              "desde la proxima corrida" + FIN)
    if ruta_csv:
        print("  " + VERDE + OK + FIN + " historial " + PUNTO + " " + str(len(filas))
              + " filas nuevas en " + ruta_csv.name)
    for clave, f in informe["fuentes"].items():
        if f["estado"] != "ok":
            print("  " + AMAR + "! " + f["nombre"] + ": " + str(f["ahora"]) + " productos contra "
                  + str(f["previo"]) + " (" + f["estado"] + ")" + FIN)
    return 0


if __name__ == "__main__":
    sys.exit(main())
