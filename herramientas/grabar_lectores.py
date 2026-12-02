"""Graba la referencia de los lectores de tienda (spec 069).

Dos pasos:
  1. `python herramientas/grabar_lectores.py grabar CASETE.json.gz`: lee con la red UNA pagina de una tienda por cada
     tipo de catalogo y guarda cada URL pedida con su respuesta (pesa ~20 MB: no va al repo).
  2. `python herramientas/grabar_lectores.py reducir CASETE.json.gz`: sin red, achica ese casete (listas JSON a TOPE
     elementos, feeds a TOPE items, sitemaps a LISTADOS listados), vuelve a correr los lectores contra el y guarda en
     tests/fixtures/lectores/ el casete chico (solo las URL que se pidieron) y referencia.json (lo que devolvio cada
     lector).
tests/test_lectores_referencia.py reproduce el casete chico y exige que los lectores devuelvan EXACTAMENTE la
referencia. Se graba antes de mover codigo; regrabar solo si cambia a proposito lo que lee un lector.
"""
import gzip
import json
import re
import sys
import urllib.parse
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))

import indexar  # noqa: E402
try:                                             # antes de la spec 069 bajar() vivia en indexar
    from lectores import red  # noqa: E402
except ImportError:
    red = indexar

DESTINO = RAIZ / "tests" / "fixtures" / "lectores"
# Una tienda por tipo (FullH4rd y Mercado Libre quedan fuera: una esta bloqueada, la otra tiene su propio modulo).
MUESTRA = {"compragamer": "json", "comparaya": "api", "scphardstore": "woocommerce", "motorola": "vtex",
           "katech": "feed", "gamingcity": "listados", "maximus": "listados"}
PAGINAS = 1
TOPE = 15          # elementos por lista JSON y items por feed en el casete chico
LISTADOS = 2       # listados por sitemap en el casete chico


def correr(bajar):
    """Corre el lector de cada tienda de la muestra con `bajar` en lugar de la red y devuelve lo que leyo cada una."""
    tiendas = json.loads((RAIZ / "tiendas.json").read_text(encoding="utf-8"))
    original, dormir = red.bajar, indexar.time.sleep
    red.bajar = bajar
    indexar.time.sleep = lambda s: None
    referencia = {}
    try:
        for clave, tipo in MUESTRA.items():
            fuente = tiendas[clave]
            assert fuente["catalogo"]["tipo"] == tipo, clave
            try:
                referencia[clave] = indexar.leer_catalogo(fuente, PAGINAS)
            except Exception as e:                   # noqa: BLE001 - el error tambien es parte de la referencia
                referencia[clave] = {"error": type(e).__name__}
    finally:
        red.bajar, indexar.time.sleep = original, dormir
    return {k: tiendas[k] for k in MUESTRA}, referencia


def grabador(casete, pedir):
    def bajar(url):
        try:
            texto = pedir(url)
        except Exception as e:
            casete[url] = {"error": type(e).__name__, "texto": str(e)}
            raise
        casete[url] = {"texto": texto}
        return texto
    return bajar


def reproductor(casete):
    """bajar() que contesta desde el casete; una URL que no esta es un corte de red."""
    def bajar(url):
        if url not in casete:
            raise OSError("sin casete: " + url)
        entrada = casete[url]
        if "error" in entrada:
            raise OSError(entrada["error"] + ": " + entrada["texto"])
        return entrada["texto"]
    return bajar


def _recortar(x):
    if isinstance(x, list):
        return [_recortar(v) for v in x[:TOPE]]
    if isinstance(x, dict):
        return {k: _recortar(v) for k, v in x.items()}
    return x


def achicar(url, texto, contiene):
    """La misma respuesta con menos productos, para que el casete del repo pese poco."""
    try:
        return json.dumps(_recortar(json.loads(texto.lstrip("﻿"))), ensure_ascii=False)
    except ValueError:
        pass
    if "<item" in texto:
        partes = re.split(r"(?=<item[ >])", texto)
        cola = partes[-1][partes[-1].find("</channel>"):] if "</channel>" in partes[-1] else ""
        return "".join(partes[:TOPE + 1]) + ("" if len(partes) <= TOPE + 1 else cola)
    host = urllib.parse.urlsplit(url).netloc
    if url.endswith(".xml") and host in contiene:
        locs = [u for u in re.findall(r"<loc>(.*?)</loc>", texto) if contiene[host] in u][:LISTADOS]
        return "<urlset>" + "".join("<url><loc>" + u + "</loc></url>" for u in locs) + "</urlset>"
    return texto


def grabar(ruta):
    casete = {}
    correr(grabador(casete, red.bajar))
    with gzip.open(ruta, "wt", encoding="utf-8") as f:
        json.dump(casete, f, ensure_ascii=False)


def reducir(ruta):
    with gzip.open(ruta, "rt", encoding="utf-8") as f:
        grande = json.load(f)
    tiendas = json.loads((RAIZ / "tiendas.json").read_text(encoding="utf-8"))
    contiene = {urllib.parse.urlsplit(t["catalogo"]["origen"]["url"]).netloc: t["catalogo"]["origen"]["contiene"]
                for k, t in tiendas.items() if k in MUESTRA and t["catalogo"].get("origen", {}).get("tipo") == "sitemap"}
    chico = {u: (dict(e, texto=achicar(u, e["texto"], contiene)) if "error" not in e else e) for u, e in grande.items()}
    usado = {}
    fuentes, referencia = correr(grabador(usado, reproductor(chico)))
    DESTINO.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(DESTINO / "casete.json.gz", "wb", mtime=0) as f:       # mtime fijo: mismo casete, mismos bytes
        f.write(json.dumps(usado, ensure_ascii=False, sort_keys=True).encode("utf-8"))
    (DESTINO / "referencia.json").write_text(
        json.dumps({"tiendas": fuentes, "paginas": PAGINAS, "leido": referencia}, ensure_ascii=False, indent=0)
        + "\n", encoding="utf-8")   # sin ordenar las claves: el orden de "sellos" en tiendas.json cambia lo leido
    for k, v in referencia.items():
        print(k, v if isinstance(v, dict) else len(v))


if __name__ == "__main__":
    {"grabar": grabar, "reducir": reducir}[sys.argv[1]](Path(sys.argv[2]))
