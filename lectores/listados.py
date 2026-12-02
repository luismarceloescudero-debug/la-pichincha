"""Lector de tiendas por paginas HTML de listado (catalogo.tipo = listados, spec 069)."""
import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from lectores import red
from lectores.comun import AMAR, FIN, PUNTO, TOPE_PAGINAS, absoluta, espera_429, limpio, numero, pausa_de
from lectores.red import BLOQUEOS, PAUSA


LISTADOS_429_SEGUIDOS = 3    # listados seguidos que terminan en 429 despues del reintento: la tienda no nos quiere hoy


ESPERA_403_PC = 120   # spec 067: desde la PC, un 403 en los listados es su limite de ritmo: se espera esto y se reintenta UNA vez


def listados(tienda):
    """Las URLs de listado que hay que recorrer, segun como declare la fuente."""
    o = tienda["catalogo"]["origen"]
    if o["tipo"] == "sitemap":
        urls = re.findall(r"<loc>(.*?)</loc>", red.bajar(o["url"]))
        urls = [u for u in urls if o["contiene"] in u and not any(x in u for x in o.get("excluye", []))]
        if o.get("hojas"):
            # Solo las categorias que no tienen subcategorias: la de arriba ya las lista a todas, repetidas.
            urls = [u for u in urls if not any(v.startswith(u.rstrip("/") + "/") for v in urls)]
        return urls
    if o["tipo"] == "enlaces":
        return sorted(set(re.findall(o["re"], red.bajar(o["url"]))))
    if o["tipo"] == "terminos":
        return [o["plantilla"].format(termino=urllib.parse.quote(t)) for t in o["terminos"]]
    raise ValueError("origen desconocido: " + o["tipo"])


def tarjetas(html, cfg):
    """Parte el HTML en tarjetas y saca url, nombre y precio de cada una.

    Un campo puede declarar varias alternativas: gana la primera que pegue. Hace
    falta porque muchas tiendas marcan distinto el producto en oferta.
    """
    salida = []
    for trozo in html.split(cfg["tarjeta"])[1:]:
        trozo = trozo[:6000]
        campos = {}
        for clave, patron in cfg["re"].items():
            alternativas = patron if isinstance(patron, list) else [patron]
            campos[clave] = None
            for alt in alternativas:
                m = re.search(alt, trozo)
                if m:
                    campos[clave] = m.group(1)
                    break
        precio = numero(campos.get("precio"))
        if not campos.get("url") or not campos.get("nombre") or precio is None:
            continue
        salida.append({"url": campos["url"], "nombre": limpio(campos["nombre"]),
                       "precio": precio, "lista": numero(campos.get("lista")),
                       "imagen": limpio(campos.get("imagen") or "")})
    return salida


def leer(tienda, max_paginas=TOPE_PAGINAS, desde_pc=False):
    cfg = tienda["catalogo"]
    vistos, items = set(), []
    fuentes = listados(tienda)
    robots = ""
    if desde_pc:                                 # el relevo de la PC mira el Crawl-delay; sin robots.txt, la pausa_s
        try:
            robots = red.bajar(tienda["base"] + "/robots.txt")
        except Exception:                        # noqa: BLE001 - sin robots legible manda la pausa configurada
            robots = ""
    pausa = pausa_de(tienda, robots)
    print("  " + str(len(fuentes)) + " listados" + (", " + format(pausa, "g") + " s entre pedidos" if pausa != PAUSA else ""))
    ultimo_429, seguidos_429 = None, 0
    esperado_403 = False
    for i, listado in enumerate(fuentes, 1):
        if i > 1:
            time.sleep(pausa)                    # tambien entre listados: el ultimo pedido del anterior no durmio
        n = cfg.get("desde", 1)
        paginas = 0
        reintentado = False
        while paginas < min(max_paginas, TOPE_PAGINAS):
            try:
                html = red.bajar(cfg["pagina"].format(listado=listado, n=n))
            except urllib.error.HTTPError as e:
                if e.code not in BLOQUEOS:
                    break                            # un 404 o un 500 de una pagina corta solo ese listado
                if e.code == 429:
                    # Un 429 es «mas despacio», no «no»: se respeta su Retry-After (con tope) y se reintenta una vez esa
                    # pagina; si persiste se deja ese listado y se sigue con los demas. Cortar toda la tienda por un 429
                    # transitorio en el listado 3 de 40 publicaba un catalogo parcial.
                    if not reintentado:
                        reintentado = True
                        time.sleep(espera_429(e))
                        continue
                    ultimo_429 = e
                    seguidos_429 += 1
                    print("  " + AMAR + "! HTTP 429 persistente: dejo el listado " + str(i) + FIN)
                    break
                if e.code == 403 and desde_pc and not esperado_403:
                    # Spec 067: desde la PC (conexion domiciliaria) el 403 de FullH4rd es su limite de ritmo, no la IP: el
                    # 18/11 un relevo cortado dio 200 a un pedido suelto enseguida. Se espera UNA vez y se reintenta esa
                    # pagina; si vuelve el 403, se corta como siempre. En el runner el 403 es de IP y no se espera.
                    esperado_403 = True
                    print("  " + AMAR + "! HTTP 403: espero " + str(ESPERA_403_PC) + " s y reintento una vez" + FIN)
                    time.sleep(ESPERA_403_PC)
                    continue
                # 403/503: la tienda dijo que no (17/11: FullH4rd contesta «Your request was blocked.» a la IP del
                # runner). No se insiste con el resto de los listados (principio III). Sin nada leido, sube como
                # error: el aviso dice «bloqueo» y no «0 productos», y relevar() no lo reintenta. Desde la PC, el 403
                # que vuelve tras el reintento sube aunque haya algo leido: un relevo cortado (18/11: FullH4rd ~50 de
                # ~1.500) no pisa al completo anterior en la rama `historial`.
                if not items or (desde_pc and e.code == 403):
                    raise
                print("  " + AMAR + "! la tienda bloqueo los listados (HTTP " + str(e.code) + "): me quedo con "
                      + str(len(items)) + " productos" + FIN)
                return items
            except (urllib.error.URLError, OSError):
                break
            seguidos_429 = 0
            nuevos = [t for t in tarjetas(html, cfg) if t["url"] not in vistos]
            if not nuevos:
                break
            for t in nuevos:
                vistos.add(t["url"])
                t["url"] = absoluta(tienda["base"], t["url"])
                if t["imagen"]:
                    t["imagen"] = absoluta(tienda["base"], t["imagen"])
                items.append(t)
            n += 1
            paginas += 1
            time.sleep(pausa)
        if i % 20 == 0 or i == len(fuentes):
            print("    " + str(i) + "/" + str(len(fuentes)) + " listados " + PUNTO
                  + " " + str(len(items)) + " productos")
        if seguidos_429 >= LISTADOS_429_SEGUIDOS:
            # Varios listados seguidos con 429 aun despues de esperar: la tienda no nos quiere hoy (principio III).
            if not items:
                raise ultimo_429
            print("  " + AMAR + "! " + str(seguidos_429) + " listados seguidos con HTTP 429: me quedo con "
                  + str(len(items)) + " productos" + FIN)
            return items
    if not items and ultimo_429 is not None:
        raise ultimo_429                         # sin nada leido y con 429: es un bloqueo, no «0 productos»
    return items
