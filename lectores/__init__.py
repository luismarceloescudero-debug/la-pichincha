"""Lectores de tienda (spec 069): un modulo por catalogo.tipo de tiendas.json, todos con la misma forma.

    leer(tienda, max_paginas=TOPE_PAGINAS, desde_pc=False) -> [ {nombre, precio, url, lista, via, imagen, sellos, sku...} ]

Cada lector solo sabe leer su tipo de catalogo: no decide que se publica (eso es indexar.main()). Todo pedido a la red
sale por red.bajar(). Sumar un tipo nuevo es escribir su modulo y anotarlo en POR_TIPO.
"""
import mercadolibre
from lectores import api, catalogo_json, feed, listados, vtex, woocommerce
from lectores.comun import TOPE_PAGINAS, nombre_enriquecido


def _mercadolibre(tienda, max_paginas=TOPE_PAGINAS, desde_pc=False):
    """Mercado Libre tiene su propio modulo (mercadolibre.py); aca solo se le enriquece el nombre con la marca."""
    return [dict(it, nombre=nombre_enriquecido(it["nombre"], it.pop("marca", None)))
            for it in mercadolibre.indexar(tienda, max_paginas)]


POR_TIPO = {
    "listados": listados.leer,
    "api": api.leer,
    "woocommerce": woocommerce.leer,
    "vtex": vtex.leer,
    "json": catalogo_json.leer,
    "feed": feed.leer,
    "mercadolibre": _mercadolibre,
}


def leer(tienda, max_paginas=TOPE_PAGINAS, desde_pc=False):
    """Los productos de una tienda con el lector de su catalogo.tipo. Un tipo desconocido se lee como listados (asi era
    antes de la spec 069: las tiendas viejas no declaraban tipo)."""
    lector = POR_TIPO.get(tienda["catalogo"]["tipo"], listados.leer)
    return lector(tienda, max_paginas, desde_pc=desde_pc)
