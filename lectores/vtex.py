"""Lector de tiendas VTEX por su API de catalogo publica (catalogo.tipo = vtex, spec 069)."""
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import modelo
from lectores import red
from lectores.comun import TOPE_PAGINAS, _numero_razonable, absoluta, nombre_enriquecido, robots_permite
from lectores.red import BLOQUEOS, PAUSA


# Las categorias de tecnologia de una tienda VTEX, por las palabras de su URL: cada tienda arma su arbol distinto, pero
# los nombres se repiten. Una hoja entra si nombra un rubro ("celulares-libres"); una categoria cuyo nombre es solo de
# rubros ("informatica", "pc-y-monitores") entra con todas sus hojas, y una que mezcla ("tv-y-celulares") no arrastra a
# las suyas. Las de AMBIGUOS_VTEX cuentan solo dentro de una rama de tecnologia (RAMA_VTEX): en Easy "almacenamiento"
# son frascos de cocina y en Compra Cierta "procesadores" son de alimentos. FUERA_VTEX saca la categoria y sus hijas;
# NO_TECNOLOGIA_VTEX, la hoja que la nombra y la madre que no nombra ademas un rubro: "celulares-telefonos-y-accesorios"
# (Coppel) sigue abriendo sus hojas, y "tecnologia/accesorios" no.
RUBROS_VTEX = ("celulares", "celular", "smartphones", "smartphone", "notebooks", "notebook", "computadoras",
               "computadora", "pc", "computacion", "informatica", "all-in-one", "tablets", "tablet", "monitores", "monitor",
               "perifericos", "placas-de-video", "motherboards")


AMBIGUOS_VTEX = ("componentes", "procesadores", "memorias", "almacenamiento", "discos", "ssd", "teclados", "teclado",
                 "mouse")


RAMA_VTEX = ("tecnolog", "computa", "informatica", "gaming", "gamer")


FUERA_VTEX = ("internacional", "fijos", "garantia", "seguros", "outlet", "muebles")


NO_TECNOLOGIA_VTEX = ("accesorios", "cargadores", "cables", "fundas", "insumos", "repuestos", "videojuegos", "e-books",
                      "impres")


_CONECTORES = {"", "y", "e", "de", "del", "para", "la", "las", "el", "los"}


API_VTEX = "/api/catalog_system/pub/"


POR_PEDIDO_VTEX = 50      # la API de busqueda devuelve como mucho 50 productos por pedido


def categorias_vtex(arbol, rubros=RUBROS_VTEX, ambiguos=AMBIGUOS_VTEX, fuera=FUERA_VTEX):
    """Las hojas de tecnologia del arbol de categorias (/category/tree/3) como filtro de la busqueda: "/14/100/481/"."""
    salida = []

    def recorrer(nodos, ruta, heredado, rama):
        for n in nodos if isinstance(nodos, list) else []:
            if not isinstance(n, dict) or "id" not in n:
                continue
            slug = str(n.get("url") or "").rstrip("/").rsplit("/", 1)[-1].lower()
            if any(x in slug for x in fuera):
                continue
            palabras = "-" + "-".join(re.findall(r"[a-z0-9]+", slug)) + "-"
            en_rama = rama or any(x in slug for x in RAMA_VTEX)
            buscadas = tuple(rubros) + (tuple(ambiguos) if en_rama else ())
            nombra = any("-" + r + "-" in palabras for r in buscadas)
            hijas = n.get("children") if isinstance(n.get("children"), list) else []
            if any(x in slug for x in NO_TECNOLOGIA_VTEX) and not (hijas and nombra):
                continue
            resto = palabras
            for r in buscadas:
                resto = resto.replace("-" + r + "-", "-")
            pura = nombra and not set(resto.split("-")) - _CONECTORES
            ids = ruta + [str(n["id"])]
            if hijas:
                recorrer(hijas, ids, heredado or pura, en_rama)
            elif heredado or nombra:
                salida.append("/" + "/".join(ids) + "/")
    recorrer(arbol, [], False, False)
    return list(dict.fromkeys(salida))


def _robots_vtex(base, pedir):
    """El robots.txt de la tienda; "" si no tiene (404). Si no se puede leer, no se sabe si se permite: no se lee."""
    try:
        return pedir(base + "/robots.txt")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return ""
        raise RuntimeError(f"robots.txt respondio {e.code}: no se lee la tienda") from e
    except (urllib.error.URLError, OSError) as e:
        raise RuntimeError("robots.txt no respondio: no se lee la tienda") from e


def json_vtex(texto):
    """El JSON de la API, aunque venga con BOM (algunas tiendas lo mandan, como en WooCommerce)."""
    return json.loads(texto.lstrip("\ufeff"))


def _lista(x):
    return [e for e in x if isinstance(e, dict)] if isinstance(x, list) else []


def oferta_vtex(p):
    """(precio, lista o None, variante) de un producto de la API de busqueda, o None si ninguna variante tiene stock y
    precio. Es lo que muestra la pagina: el vendedor por defecto de la primera variante con stock; el precio de lista,
    solo si es mas alto. La misma eleccion vale para el indice y para la verificacion antes de publicar."""
    for variante in _lista(p.get("items") if isinstance(p, dict) else None):
        vendedores = _lista(variante.get("sellers"))
        vendedor = next((s for s in vendedores if s.get("sellerDefault")), vendedores[0] if vendedores else {})
        oferta = vendedor.get("commertialOffer")
        oferta = oferta if isinstance(oferta, dict) else {}
        precio, lista = oferta.get("Price"), oferta.get("ListPrice")
        if _numero_razonable(precio, 1, 10 ** 10) and _numero_razonable(oferta.get("AvailableQuantity"), 1, 10 ** 9):
            return int(precio), (int(lista) if _numero_razonable(lista, precio + 1, 10 ** 10) else None), variante
    return None


def item_vtex(p, base):
    """Un producto de la API de busqueda como aviso, o None si no tiene stock ni precio (ver oferta_vtex)."""
    elegida = oferta_vtex(p)
    url, nombre = p.get("link"), p.get("productName")
    if not elegida or not isinstance(url, str) or not isinstance(nombre, str) or not nombre.strip():
        return None
    precio, lista, variante = elegida
    foto = next((i.get("imageUrl") for i in _lista(variante.get("images"))), "") or ""
    refid = next((r.get("Value") for r in _lista(variante.get("referenceId"))), None)
    return {"nombre": nombre_enriquecido(nombre, p.get("brand")), "precio": precio, "lista": lista,
            "url": absoluta(base, url), "imagen": foto if isinstance(foto, str) else "", "sellos": "", "sku": None,
            # el RefId es el codigo que la tienda le da al producto: vale como part number solo si otra tienda lo nombra
            "sku_tienda": modelo.modelo_de_api(refid)}


def leer(tienda, max_paginas=TOPE_PAGINAS, desde_pc=False, pedir=None):
    """Tienda VTEX por su API publica de catalogo, la misma que usa su propio sitio: el arbol de categorias
    (/category/tree/3) y la busqueda por categoria (/products/search?fq=C:/id/id/), de a 50 y en orden, hasta que vuelve
    corta. Una sola lectura para todas: sumar una tienda es configuracion. Solo si robots.txt no prohibe la API; un
    bloqueo (403, 429, 503) hace fallar la tienda sin insistir: un catalogo a medias no entra como el del dia (main reusa
    lo anterior y el historial no ve como bajas lo que no se llego a leer). 'rubros' (opcional) cambia las categorias que se leen.
    `pedir` reemplaza a red.bajar() (el diagnostico la usa para guardar lo que responde la API)."""
    cfg = tienda["catalogo"]
    base = tienda["base"].rstrip("/")
    pedir = pedir or red.bajar
    if not robots_permite(_robots_vtex(base, pedir), API_VTEX + "products/search"):
        raise RuntimeError("robots.txt no permite " + API_VTEX + ": no se lee la tienda")
    # Como en WooCommerce, --max-paginas (paginas por categoria de los listados) no se usa: el tope es el de la tienda.
    limite = cfg.get("tope_paginas", TOPE_PAGINAS)
    arbol = json_vtex(pedir(base + API_VTEX + "category/tree/3"))
    cats = categorias_vtex(arbol, tuple(cfg["rubros"]), ()) if cfg.get("rubros") else categorias_vtex(arbol)
    print("  " + str(len(cats)) + " categorias")
    vistos, items = set(), []
    for cat in cats:
        for n in range(limite):
            desde = n * POR_PEDIDO_VTEX
            url = f"{base}{API_VTEX}products/search?fq=C:{cat}&_from={desde}&_to={desde + POR_PEDIDO_VTEX - 1}"
            try:
                filas = json_vtex(pedir(url))
            except urllib.error.HTTPError as e:
                if e.code in BLOQUEOS:
                    raise RuntimeError(f"la tienda respondio {e.code} en {cat}: no se insiste hoy") from e
                break
            except (urllib.error.URLError, OSError, ValueError):
                break
            filas = filas if isinstance(filas, list) else []
            for p in filas:
                it = item_vtex(p, base) if isinstance(p, dict) else None
                if it and it["url"] not in vistos:
                    vistos.add(it["url"])
                    items.append(it)
            time.sleep(PAUSA)
            if len(filas) < POR_PEDIDO_VTEX:
                break
    return items
