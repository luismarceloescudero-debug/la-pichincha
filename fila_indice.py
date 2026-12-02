"""Lector de una fila de indice.json (spec 070): cada campo por su nombre, no por su posicion.

Uso: `import fila_indice as campo` y despues `campo.precio(f)`, `campo.es_internacional(f)`; para escribir,
`f[campo.MODELO] = codigo`. El formato de indice.json NO cambia: cada producto sigue siendo una lista en el orden de
CAMPOS (el mismo de indexar.CAMPOS y de js/fila.js; tests/test_fila_indice.py lo verifica).

Los lectores devuelven el valor tal cual esta en la fila (sin valores por defecto): reemplazan a `f[1]` sin cambiar lo
que hace el codigo. Una fila vieja mas corta tira IndexError igual que antes; quien lee filas viejas usa `largo_ok`.
"""

CAMPOS = ["nombre", "precio", "url", "tienda", "via", "lista", "antes", "imagen", "sellos", "modelo", "desde", "baja7",
          "baja31", "vendido"]
(NOMBRE, PRECIO, URL, TIENDA, VIA, LISTA, ANTES, IMAGEN, SELLOS, MODELO, DESDE, BAJA7, BAJA31,
 VENDIDO) = range(len(CAMPOS))


def nombre(f):
    return f[NOMBRE]


def precio(f):
    return f[PRECIO]


def url(f):
    return f[URL]


def tienda(f):
    """La clave de la tienda en tiendas.json (cg, venex...), no su nombre."""
    return f[TIENDA]


def via(f):
    """Por donde se vende cuando la fila viene de un agregador (Mercado Libre, la tienda directa...)."""
    return f[VIA]


def lista(f):
    """El precio tachado que se acepto como rebaja real (0 si no hay)."""
    return f[LISTA]


def antes(f):
    """La baja propia: el piso de los 30 dias anteriores si hoy esta mas barato (0 si no bajo)."""
    return f[ANTES]


def imagen(f):
    return f[IMAGEN]


def sellos(f):
    return f[SELLOS]


def modelo(f):
    return f[MODELO]


def desde(f):
    return f[DESDE]


def baja7(f):
    return f[BAJA7]


def baja31(f):
    return f[BAJA31]


def vendido(f):
    return f[VENDIDO]


def tiene_sello(f, letra):
    """Si la fila trae ese sello (i internacional, o oficial, e envio gratis, u usado, k en seguimiento...)."""
    return len(f) > SELLOS and isinstance(f[SELLOS], str) and letra in f[SELLOS]


def es_internacional(f):
    return tiene_sello(f, "i")


def largo_ok(f, campo):
    """Si la fila (quizas de un indice viejo, mas corto) llega hasta ese campo."""
    return len(f) > campo
