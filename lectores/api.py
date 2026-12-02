"""Lector de catalogos servidos por una API JSON paginada (catalogo.tipo = api, spec 069)."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import modelo
from lectores import red
from lectores.comun import PUNTO, TOPE_PAGINAS, imagen, nombre_enriquecido, sellos, valor
from lectores.red import PAUSA


def leer(tienda, max_paginas=TOPE_PAGINAS, desde_pc=False):
    """Catalogo servido por una API JSON paginada, categoria por categoria."""
    cfg = tienda["catalogo"]
    c = cfg["campos"]
    vistos, items = set(), []
    cats = cfg["categorias"]
    print("  " + str(len(cats)) + " categorias")
    for i, cat in enumerate(cats, 1):
        n = 1
        while n <= min(max_paginas, TOPE_PAGINAS):
            try:
                cuerpo = json.loads(red.bajar(cfg["plantilla"].format(categoria=cat, n=n)))
            except (urllib.error.URLError, OSError, ValueError):
                break
            filas = cuerpo.get(cfg["lista"]) or []
            nuevas = [f for f in filas if f.get(c["url"]) and f[c["url"]] not in vistos]
            if not nuevas:
                break
            sin_stock = cfg.get("sin_stock")   # lo que la propia fuente dice que no tiene stock no entra
            for f in nuevas:
                if not f.get(c["precio"]) or not f.get(c["nombre"]):
                    continue
                if sin_stock and f.get(sin_stock["campo"]) in sin_stock["valores"]:
                    continue
                vistos.add(f[c["url"]])
                items.append({"nombre": nombre_enriquecido(f[c["nombre"]], f.get(c.get("marca")), f.get(c.get("specs"))),
                              "precio": int(f[c["precio"]]),
                              "lista": f.get(c.get("lista")), "url": f[c["url"]],
                              "via": f.get(c.get("via")), "imagen": imagen(f, cfg),
                              "sellos": sellos(f, cfg),
                              "sku": modelo.modelo_de_api(valor(f, c["modelo"])) if c.get("modelo") else None})
            n += 1
            time.sleep(PAUSA)
        print("    " + str(i) + "/" + str(len(cats)) + " categorias " + PUNTO
              + " " + str(len(items)) + " productos")
    return items
