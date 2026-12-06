"""Spec 069: un lector por tipo de tienda, todos con la misma forma, y lo que leen no cambia al mudarlos de indexar.py."""
import ast
import gzip
import inspect
import json
import re
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import indexar
import lectores
from lectores import red

RAIZ = Path(__file__).resolve().parents[1]
FIX = RAIZ / "tests" / "fixtures" / "lectores"


def reproductor(casete):
    """bajar() que contesta desde el casete grabado (herramientas/grabar_lectores.py); lo que no esta es un corte."""
    def bajar(url):
        if url not in casete:
            raise OSError("sin casete: " + url)
        entrada = casete[url]
        if "error" in entrada:
            raise OSError(entrada["error"] + ": " + entrada["texto"])
        return entrada["texto"]
    return bajar


class _RelojFijo:
    """datetime.now() clavado a un dia: el lector juzga el feed «de hoy» sin importar la fecha real (E14)."""

    def __init__(self, dia):
        self._dia = dia

    def now(self, tz=None):
        return datetime.combine(self._dia, datetime.min.time(), tzinfo=tz)


class Referencia(unittest.TestCase):
    """Invariante de la spec 069: con las mismas respuestas de las tiendas, los lectores devuelven exactamente lo mismo
    que el indexar.py de antes de partirlo (referencia grabada el 01/12/2026 con el codigo de main 03881e7)."""

    @classmethod
    def setUpClass(cls):
        with gzip.open(FIX / "casete.json.gz", "rt", encoding="utf-8") as f:
            cls.casete = json.load(f)
        cls.ref = json.loads((FIX / "referencia.json").read_text(encoding="utf-8"))
        cls.dia_del_casete = cls._dia_del_feed_katech()

    @classmethod
    def _dia_del_feed_katech(cls):
        """Fecha del «Generado» del feed de katech en el casete; el reloj del test se clava ahi (E14)."""
        url = cls.ref["tiendas"]["katech"]["catalogo"]["url"]
        crudo = cls.casete[url]["texto"]
        m = re.search(r"<!--\s*Generado:\s*(\d{4}-\d{2}-\d{2})", crudo[:2000])
        if not m:
            raise AssertionError("el casete de katech no trae «Generado»: no se puede clavar el reloj")
        return date.fromisoformat(m.group(1))

    def test_cada_tienda_de_la_muestra_lee_lo_mismo_que_antes(self):
        with mock.patch.object(red, "bajar", reproductor(self.casete)), \
             mock.patch.object(indexar.time, "sleep"), \
             mock.patch("lectores.feed.datetime", _RelojFijo(self.dia_del_casete)):
            for clave, fuente in self.ref["tiendas"].items():
                with self.subTest(tienda=clave):
                    try:
                        leido = indexar.leer_catalogo(json.loads(json.dumps(fuente)), self.ref["paginas"])
                    except Exception as e:  # noqa: BLE001
                        leido = {"error": type(e).__name__}
                    self.assertEqual(json.loads(json.dumps(leido)), self.ref["leido"][clave])

    def test_la_muestra_cubre_todos_los_tipos_salvo_mercado_libre(self):
        tipos = {f["catalogo"]["tipo"] for f in self.ref["tiendas"].values()}
        self.assertEqual(tipos, set(lectores.POR_TIPO) - {"mercadolibre"})
        for clave, leido in self.ref["leido"].items():
            with self.subTest(tienda=clave):
                self.assertIsInstance(leido, list, "la referencia de " + clave + " es un error, no prueba nada")
                self.assertTrue(leido)


class RelojDeLaReferencia(unittest.TestCase):
    """E14: la referencia no puede depender del dia en que corre."""

    def test_la_referencia_clava_el_reloj_al_dia_del_casete(self):
        fuente = inspect.getsource(Referencia)
        self.assertIn("lectores.feed.datetime", fuente)
        self.assertIn("dia_del_casete", fuente)


class Forma(unittest.TestCase):
    def test_hay_un_lector_por_cada_tipo_de_tiendas_json(self):
        tiendas = json.loads((RAIZ / "tiendas.json").read_text(encoding="utf-8"))
        tipos = {v["catalogo"]["tipo"] for k, v in tiendas.items() if not k.startswith("_")}
        self.assertLessEqual(tipos, set(lectores.POR_TIPO))

    def test_todos_los_lectores_tienen_la_misma_forma(self):
        for tipo, leer in lectores.POR_TIPO.items():
            with self.subTest(tipo=tipo):
                params = list(inspect.signature(leer).parameters.values())
                self.assertEqual([p.name for p in params[:3]], ["tienda", "max_paginas", "desde_pc"])
                self.assertEqual(params[1].default, indexar.TOPE_PAGINAS)
                self.assertIs(params[2].default, False)
                self.assertTrue(all(p.default is not inspect.Parameter.empty for p in params[1:]))

    def test_leer_catalogo_solo_elige_y_llama(self):
        """main() no decide por tipo: el unico lugar que conoce los tipos es lectores.POR_TIPO."""
        fuente = inspect.getsource(indexar.leer_catalogo)
        self.assertNotIn('== "', fuente)
        self.assertIn("lectores.leer(", fuente)

    def test_leer_catalogo_pasa_por_el_registro(self):
        visto = []
        falso = lambda tienda, max_paginas=0, desde_pc=False: visto.append((tienda["catalogo"]["tipo"], max_paginas,  # noqa: E731
                                                                           desde_pc)) or []
        with mock.patch.dict(lectores.POR_TIPO, {"vtex": falso}):
            indexar.leer_catalogo({"catalogo": {"tipo": "vtex"}}, 3, desde_pc=True)
        self.assertEqual(visto, [("vtex", 3, True)])

    def test_solo_red_va_a_la_red_y_ningun_lector_importa_indexar(self):
        for archivo in sorted((RAIZ / "lectores").glob("*.py")):
            with self.subTest(archivo=archivo.name):
                texto = archivo.read_text(encoding="utf-8")
                arbol = ast.parse(texto)
                importa = {a.name for n in ast.walk(arbol) if isinstance(n, ast.Import) for a in n.names}
                importa |= {n.module for n in ast.walk(arbol) if isinstance(n, ast.ImportFrom)}
                self.assertNotIn("indexar", importa)
                if archivo.name != "red.py":
                    self.assertNotIn("urlopen", texto)

    def test_indexar_bajar_pasa_por_red(self):
        with mock.patch.object(red, "bajar", return_value="hola") as b:
            self.assertEqual(indexar.bajar("https://x.test/"), "hola")
        b.assert_called_once_with("https://x.test/")


if __name__ == "__main__":
    unittest.main()
