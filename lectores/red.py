"""La red de los lectores (spec 069): bajar() con el User-Agent, la pausa y el reconocimiento del desafio de Cloudflare.

Todo pedido de un lector pasa por red.bajar(): los tests lo reemplazan en un solo lugar."""
import http.client
import time
import urllib.error
import urllib.parse
import urllib.request


UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


PAUSA = 0.35          # segundos entre pedidos, para no castigar a las tiendas


BLOQUEOS = (403, 429, 503)   # un bloqueo no se esquiva: se corta y se retoma otro dia (principio III)


class BloqueoCloudflare(RuntimeError):
    """La tienda contesto con el desafio de Cloudflare («Just a moment...», FullH4rd desde el 08/10). No se esquiva (ni
    navegador automatizado ni proxies): la tienda se saltea hoy y se avisa al dueno (spec 061, error conocido E3)."""


def _desafio_cloudflare(e):
    """True si un HTTPError es el desafio de Cloudflare: la cabecera Cf-Mitigated: challenge o, sin ella, un 403/503 de un
    servidor cloudflare con la pagina «Just a moment»."""
    if not isinstance(e, urllib.error.HTTPError) or e.code not in (403, 429, 503):
        return False
    cabeceras = e.headers or {}
    if str(cabeceras.get("cf-mitigated") or "").lower() == "challenge":
        return True
    if "cloudflare" not in str(cabeceras.get("server") or "").lower():
        return False
    try:
        cuerpo = e.read(4000).decode("utf-8", "replace")
    except (OSError, AttributeError, ValueError, TypeError):
        return False
    return "Just a moment" in cuerpo or "cf-chl" in cuerpo or "challenge-platform" in cuerpo


def bajar(url):
    """Una pagina como texto. Un corte a mitad de respuesta (IncompleteRead) se reintenta una vez:
    es la red, no la tienda negandose; si se repite, sale como error de red (OSError) y la fuente
    lo maneja como cualquier caida. Un 403 o un 429 no se reintentan: son una respuesta. El desafio de
    Cloudflare sale como BloqueoCloudflare, para que la tienda se saltee entera y se avise el motivo."""
    pedido = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html,application/json,*/*",
        "Accept-Language": "es-AR,es;q=0.9"})
    for intento in (1, 2):
        try:
            with urllib.request.urlopen(pedido, timeout=45) as r:
                return r.read().decode("utf-8", "replace")
        except http.client.IncompleteRead as e:
            if intento == 2:
                raise OSError("respuesta cortada dos veces: " + url) from e
            time.sleep(PAUSA * 4)
        except urllib.error.HTTPError as e:
            if _desafio_cloudflare(e):
                raise BloqueoCloudflare("desafio de Cloudflare (HTTP " + str(e.code) + "): no se esquiva") from e
            raise
