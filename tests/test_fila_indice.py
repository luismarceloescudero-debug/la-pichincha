"""Spec 070: el lector de filas del indice, en Python y en JS, y que los scripts no cuenten posiciones."""
import json
import re
import subprocess
import unittest
from pathlib import Path

import fila_indice as campo
import indexar

RAIZ = Path(__file__).resolve().parents[1]

# Los scripts que leen indice.json y ya no cuentan posiciones de una fila. Cada uno con los nombres que usa para una fila.
MIGRADOS = {
    "indexar.py": ("f", "fila"), "modelo.py": ("f",), "cobertura.py": ("f", "fila"), "filtrar_indice.py": ("f",),
    "generar_series.py": ("f",), "radar.py": ("f",), "diagnostico_enlaces.py": ("f",), "generar_ganadores.py": ("f",),
    "generar_feed.js": ("f",), "generar_info.js": ("f",), "generar_paginas.js": ("f", "mejor", "o"),
    "guardia.js": ("f",), "generar_consultas.js": ("f",),
    # codigo del navegador (fase 2), de a un archivo
    "js/buscadas.js": ("f",), "js/buscador.js": ("f", "x", "y", "fila", "cabeza"), "js/consulta.js": ("f", "g"),
    "js/exportar.js": ("f",), "js/historial.js": ("f", "mejor", "p"), "js/medicion.js": ("f",),
    "js/vista-historial.js": ("f",), "js/analisis.js": ("f", "x", "a", "b", "referencia"),
    "js/modos.js": ("f", "a", "b"),
    "js/categorias.js": ("f",), "js/especificaciones.js": ("f", "ref"),
    "js/novedades.js": ("f", "a", "z", "g"),
    "js/busqueda.js": ("f", "o", "mb"), "js/ofertas.js": ("f", "x", "a", "b", "otro"),
    "js/indice-ofertas.js": ("f",),
}


class Campos(unittest.TestCase):
    def test_mismo_orden_que_indexar(self):
        self.assertEqual(campo.CAMPOS, indexar.CAMPOS)

    def test_mismo_orden_que_js(self):
        js = subprocess.run(["node", "-e", "process.stdout.write(JSON.stringify(require('./js/fila.js').CAMPOS))"],
                            cwd=RAIZ, capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(js), campo.CAMPOS)

    def test_cada_lector_lee_su_posicion(self):
        fila = ["n%d" % i for i in range(len(campo.CAMPOS))]
        for i, nombre in enumerate(campo.CAMPOS):
            with self.subTest(campo=nombre):
                self.assertEqual(getattr(campo, nombre)(fila), fila[i])
                self.assertEqual(getattr(campo, nombre.upper()), i)

    def test_sellos(self):
        f = ["x", 1, "u", "t", "", 0, 0, "", "oi"]
        self.assertTrue(campo.es_internacional(f))
        self.assertTrue(campo.tiene_sello(f, "o"))
        self.assertFalse(campo.tiene_sello(f, "u"))
        self.assertFalse(campo.es_internacional(["x", 1, "u", "t"]))          # fila vieja, sin sellos
        self.assertFalse(campo.es_internacional(["x", 1, "u", "t", "", 0, 0, "", None]))

    def test_largo_ok(self):
        self.assertTrue(campo.largo_ok(["x", 1, "u", "t"], campo.TIENDA))
        self.assertFalse(campo.largo_ok(["x", 1, "u", "t"], campo.MODELO))


class SinPosiciones(unittest.TestCase):
    def test_los_scripts_migrados_no_cuentan_posiciones_de_una_fila(self):
        for archivo, nombres in MIGRADOS.items():
            texto = (RAIZ / archivo).read_text(encoding="utf-8")
            patron = r"(?<![\w.$])(?:%s)\[\d+\]|\.f\[\d+\]" % "|".join(nombres)
            with self.subTest(archivo=archivo):
                lineas = [str(n) + ": " + l.strip()[:90] for n, l in enumerate(texto.splitlines(), 1)
                          if re.search(patron, l) and not l.lstrip().startswith(("#", "//"))]
                self.assertEqual(lineas, [], "usar fila_indice / js/fila.js")


if __name__ == "__main__":
    unittest.main()
