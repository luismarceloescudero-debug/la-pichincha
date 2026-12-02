"""Lector de un catalogo entero servido como un unico JSON estatico (catalogo.tipo = json, spec 069)."""
import json
import re
import modelo
from lectores import red
from lectores.comun import TOPE_PAGINAS, absoluta, imagen, limpio, sellos


def leer(tienda, max_paginas=TOPE_PAGINAS, desde_pc=False):
    """Catalogo entero servido como un unico JSON estatico."""
    cfg = tienda["catalogo"]
    c = cfg["campos"]
    items = []
    for fila in json.loads(red.bajar(cfg["url"])):
        precio = fila.get(c["precio"]) or fila.get(c["lista"])
        nombre = fila.get(c["nombre"])
        if not precio or not nombre:
            continue
        slug = re.sub(r"[^A-Za-z0-9]+", "_", nombre).strip("_")
        items.append({"nombre": limpio(nombre), "precio": int(precio),
                      "lista": fila.get(c["lista"]),
                      "url": absoluta(tienda["base"], cfg["ruta"].format(slug=slug, id=fila[c["id"]])),
                      "imagen": imagen(fila, cfg), "sellos": sellos(fila, cfg),
                      "sku": modelo.sku_de(fila.get(c["sku"])) if c.get("sku") else None})
    return items
