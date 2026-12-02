"""Piezas que comparten los lectores de tienda (spec 069): numeros, nombres, URLs, sellos, robots.txt y consola."""
import html
import math
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta, timezone
from lectores.red import PAUSA


for flujo in (sys.stdout, sys.stderr):
    try:
        flujo.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


AR = timezone(timedelta(hours=-3))  # Argentina no tiene horario de verano


TOPE_PAGINAS = 40     # paginas por listado antes de cortar


ESPERA_429 = 10              # segundos ante un 429 sin Retry-After (o con uno ilegible), antes del unico reintento


TOPE_RETRY_AFTER = 60        # un Retry-After mas largo no se espera entero: se espera esto y, si persiste, se sigue


def _soporta(t):
    try:
        t.encode(sys.stdout.encoding or "ascii")
        return True
    except (UnicodeEncodeError, LookupError):
        return False


OK, FALLA, PUNTO = ("ok", "x", "-") if not _soporta("✓✗·") else ("✓", "✗", "·")
_C = sys.stdout.isatty()
VERDE, ROJO, GRIS, AMAR, NEG, FIN = (
    ("[32m", "[31m", "[90m", "[33m", "[1m", "[0m")
    if _C else ("", "", "", "", "", ""))



def numero(texto):
    """'284.050' y '23.450,01' -> 284050 / 23450."""
    if texto is None:
        return None
    t = str(texto).strip().replace(".", "").split(",")[0]
    return int(t) if t.isdigit() else None


def _clave(texto):
    sin_acentos = unicodedata.normalize("NFD", str(texto).lower()).encode("ascii", "ignore").decode()
    return " " + re.sub(r"[^a-z0-9]+", " ", sin_acentos).strip() + " "


_SIN_MARCA = {"", "generico", "generica", "sin marca", "otro", "otra", "otros", "varios", "n a", "na"}


def _numero_razonable(x, minimo, maximo):
    """Un numero de verdad y en rango: el JSON de una API puede traer Infinity, NaN, un booleano o un texto."""
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and minimo <= x <= maximo


def nombre_enriquecido(titulo, marca=None, specs=None):
    """El titulo de un agregador con lo que sabe y el titulo no dice. ComparaYa publica la marca y las especificaciones
    en campos aparte, y muchas tiendas escriben el titulo sin la marca ("Monitor Gaming 25\" FHD 240Hz con panel IPS",
    marca Samsung) o sin los Hz: sin eso el aviso no aparece al buscar por marca, no se reconoce la marca para ordenarlo
    y los minimos de gama (Hz, pulgadas) no lo ven. Solo agrega lo que falta, al final; nunca cambia lo que el titulo ya dice."""
    nombre = limpio(titulo)
    if isinstance(marca, str) and _clave(marca).strip() not in _SIN_MARCA:
        primera = _clave(marca).split()[0]
        if " " + primera + " " not in _clave(nombre):
            # al final: en el medio partiria "Placa de Video", "Disco Solido" o "RTX 4060" y el rubro dejaria de reconocerse
            nombre = f"{nombre} {limpio(marca)}"
    specs = specs if isinstance(specs, dict) else {}
    hz = specs.get("refresh_rate_hz")
    if _numero_razonable(hz, 30, 1000) and not re.search(r"\d\s?hz", nombre, re.I):
        nombre += f" {int(hz)}Hz"
    pulgadas = specs.get("screen_inches")
    if _numero_razonable(pulgadas, 5, 120):
        cifra = format(float(pulgadas), "g")
        dicho = re.search(r"\d\s?(?:\"|''|\u2033|\u201d|pulg)", nombre, re.I) or re.search(
            r"\b" + re.escape(cifra).replace(r"\.", "[.,]") + r"\b", nombre)
        if not dicho:
            nombre += f' {cifra}"'
    return nombre


def url_valida(url):
    """Una URL http(s) sin comillas, espacios ni corchetes angulares: lo unico que puede ir a un enlace del sitio."""
    return isinstance(url, str) and re.fullmatch(r"https?://[^\s\"'<>`\\\x00-\x1f]+", url, re.I) is not None


def absoluta(base, ruta):
    return ruta if ruta.startswith("http") else urllib.parse.urljoin(base + "/", ruta.lstrip("/"))


def limpio(t):
    # Varias tiendas dejan entidades HTML en el alt o el title del producto
    # ('2.5&quot;', 'Memoria &amp; Disco'). Sin esto se veian crudas en la web.
    return re.sub(r"\s+", " ", html.unescape(t)).strip()


def espera_429(error):
    """Los segundos a esperar ante un 429: su Retry-After (en segundos) con tope TOPE_RETRY_AFTER, o ESPERA_429."""
    try:
        valor = (error.headers or {}).get("Retry-After")
        segundos = int(str(valor).strip()) if valor is not None else ESPERA_429
    except (ValueError, AttributeError, TypeError):
        segundos = ESPERA_429                    # una fecha HTTP o basura: lo de siempre
    return max(0, min(segundos, TOPE_RETRY_AFTER))


def grupos_robots(texto):
    """Los grupos de un robots.txt como [(agentes en minusculas, [(regla en minusculas, valor)])]: la unica lectura que
    usan robots_permite y crawl_delay. Lineas `User-agent` seguidas abren un grupo; la primera regla lo cierra a nuevos
    agentes. Sitemap es global y no cuenta como regla de ningun grupo; los comentarios y el BOM se ignoran."""
    grupos = []
    for linea in (texto or "").lstrip("﻿").splitlines():
        clave, _, valor = linea.split("#", 1)[0].partition(":")
        clave, valor = clave.strip().lower(), valor.strip()
        if clave == "user-agent":
            if not grupos or grupos[-1][1]:
                grupos.append((set(), []))
            grupos[-1][0].add(valor.lower())
        elif clave and clave != "sitemap" and grupos:
            grupos[-1][1].append((clave, valor))
    return grupos


def crawl_delay(robots):
    """El Crawl-delay (segundos) del grupo `User-agent: *` de un robots.txt; 0 si no trae."""
    mayor = 0.0
    for agentes, reglas in grupos_robots(robots):
        for clave, valor in reglas:
            if clave == "crawl-delay" and "*" in agentes:
                try:
                    mayor = max(mayor, float(valor))
                except ValueError:
                    pass
    return mayor


def pausa_de(tienda, robots=""):
    """Segundos entre pedidos a una tienda de listados: su "pausa_s" de tiendas.json (o PAUSA) y, si su robots.txt pide
    un Crawl-delay mayor, ese (spec 067)."""
    return max(float(tienda.get("pausa_s", PAUSA)), crawl_delay(robots))


def imagen(fila, cfg):
    """URL de la primera foto del producto, o "" si la fuente no publica fotos.

    Las APIs suelen dar solo el nombre del archivo ([{"nombre": ..., "orden": 1}]):
    'imagen_url' de la fuente dice como convertirlo en una URL que se pueda mostrar.
    """
    campo = cfg["campos"].get("imagen")
    fotos = fila.get(campo) if campo else None
    if not fotos:
        return ""
    if isinstance(fotos, list):
        fotos = sorted(fotos, key=lambda x: x.get("orden", 0) if isinstance(x, dict) else 0)
        fotos = fotos[0]
    nombre = fotos.get("nombre") if isinstance(fotos, dict) else fotos
    if not nombre:
        return ""
    plantilla = cfg.get("imagen_url")
    return plantilla.format(nombre=nombre) if plantilla else str(nombre)


def valor(fila, ruta):
    """El valor de un campo anidado: valor(fila, "specifications.Modelo")."""
    for parte in ruta.split("."):
        fila = fila.get(parte) if isinstance(fila, dict) else None
    return fila


def sellos(fila, cfg):
    """Letras de las senales que publica la fuente: i internacional, o tienda
    oficial, e envio gratis. 'sellos' en tiendas.json dice donde esta cada una,
    con puntos para entrar en objetos ("specifications.is_international"). 'usados' dice en que campo
    viene la condicion y que valores cuentan como usado (u)."""
    salida = ""
    for letra, ruta in (cfg.get("sellos") or {}).items():
        dato = valor(fila, ruta)
        if dato and str(dato).lower() not in ("false", "no", "0"):
            salida += letra
    usados = cfg.get("usados")        # la condicion que publica la fuente: u = usado, reacondicionado o caja abierta
    if usados and fila.get(usados["campo"]) in usados["valores"]:
        salida += "u"
    return salida


def robots_permite(texto, ruta, agente=None):
    """Si robots.txt deja pedir `ruta`. Con `agente` (p. ej. FirecrawlAgent, el que usa el radar), si hay un grupo
    dirigido a ese nombre manda ese grupo, como dice el estandar; si no, el de cualquier robot (`User-agent: *`). Gana
    la regla mas larga que coincide y, a igual largo, Allow; entiende `*` y `$`. Los demas grupos con nombre
    (Googlebot, ClaudeBot) no cuentan: no nos presentamos con esos nombres. Sin grupo que aplique, todo permitido."""
    propio = (agente or "").strip().lower()
    grupos = grupos_robots(texto)
    hay_propio = bool(propio) and any(propio in agentes for agentes, _ in grupos)
    quien = propio if hay_propio else "*"
    reglas = [(clave == "allow", valor) for agentes, lineas in grupos if quien in agentes
              for clave, valor in lineas if clave in ("allow", "disallow") and valor]
    mejor = (-1, True)
    for permite, patron in reglas:
        rx = re.escape(patron).replace(r"\*", ".*")
        rx = rx[:-2] + "$" if rx.endswith(r"\$") else rx
        if re.match(rx, ruta) and (len(patron), permite) > mejor:
            mejor = (len(patron), permite)
    return mejor[1]
