import csv
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

import indexar


def setUpModule():
    # spec 061: el reintento unico de una fuente espera ESPERA_REINTENTO segundos; en los tests no se espera
    parche = mock.patch.object(indexar, "ESPERA_REINTENTO", 0)
    parche.start()
    unittest.addModuleCleanup(parche.stop)

BASE = "https://tienda.test"


def fuente(nombre, catalogo):
    return {"nombre": nombre, "color": "cg", "activa": True, "base": BASE,
            "catalogo": {"tipo": "json", "url": catalogo, "ruta": "p/{slug}_{id}",
                         "campos": {"id": "id", "nombre": "nombre", "precio": "precio", "lista": "lista"}}}


def url(i):
    return f"{BASE}/p/Producto_{i}_{i}"


class Corrida(unittest.TestCase):
    """Corre indexar.main() entero contra dos fuentes JSON de mentira."""

    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.hist = self.dir / "historial"
        tiendas = {"_nota": "prueba", "uno": fuente("Uno", "https://uno.test/cat"),
                   "dos": fuente("Dos", "https://dos.test/cat")}
        (self.dir / "tiendas.json").write_text(json.dumps(tiendas), encoding="utf-8")
        for nombre, archivo in (("TIENDAS", "tiendas.json"), ("INDICE", "indice.json"), ("SALUD", "salud.json")):
            p = mock.patch.object(indexar, nombre, self.dir / archivo)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(indexar.red, "bajar", self.bajar)
        p.start()
        self.addCleanup(p.stop)
        self.catalogos = {}

    def bajar(self, u):
        if u not in self.catalogos:
            raise OSError("sin conexion: " + u)
        return json.dumps(self.catalogos[u])

    def correr(self, uno, dos):
        """uno y dos: listas de (id, precio), o None para que esa fuente falle."""
        self.catalogos = {}
        for u, filas in (("https://uno.test/cat", uno), ("https://dos.test/cat", dos)):
            if filas is not None:
                self.catalogos[u] = [{"id": i, "nombre": f"Producto {i}", "precio": p} for i, p in filas]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(indexar.main(["--historial", str(self.hist)]), 0)
        indice = json.loads((self.dir / "indice.json").read_text(encoding="utf-8"))
        salud = json.loads((self.dir / "salud.json").read_text(encoding="utf-8"))
        return indice, salud

    def test_un_tachado_cuenta_con_una_semana_de_seguimiento_y_en_su_precio_mas_bajo(self):
        # Spec 035, 24/10: 8 de las 10 ofertas eran tachados de Mercado Libre de productos que seguiamos hacia 2 o 3 dias.
        cfg = json.loads((self.dir / "tiendas.json").read_text(encoding="utf-8"))
        cfg["uno"]["lista_es_oferta"] = True
        (self.dir / "tiendas.json").write_text(json.dumps(cfg), encoding="utf-8")
        def con_tachado(filas):
            self.catalogos = {"https://uno.test/cat": [{"id": i, "nombre": f"Producto {i}", "precio": p, "lista": l} for i, p, l in filas],
                              "https://dos.test/cat": [{"id": 101, "nombre": "Producto 101", "precio": 500}]}
            with redirect_stdout(io.StringIO()):
                self.assertEqual(indexar.main(["--historial", str(self.hist)]), 0)
            return json.loads((self.dir / "indice.json").read_text(encoding="utf-8"))
        indice = con_tachado([(1, 600, 1300), (2, 1000, 1500), (3, 1000, 1500)])
        self.assertEqual(self.fila(indice, "uno", 1)[5], 0, "recien aparecido: el tachado no cuenta")
        self.pasar_a_ayer(8)
        indice = con_tachado([(1, 600, 1300), (2, 1100, 1500), (3, 1000, 1500)])
        self.assertEqual(self.fila(indice, "uno", 1)[5], 1300, "una semana despues y en su precio mas bajo: cuenta")
        self.assertEqual(self.fila(indice, "uno", 2)[5], 0, "hace una semana valia menos: el tachado no es rebaja")
        self.assertEqual(self.fila(indice, "uno", 3)[5], 1500)

    def test_con_un_dia_de_seguimiento_la_baja_va_en_seguimiento_y_no_como_baja_de_30_dias(self):
        # Spec 034 y 038: un dia no alcanza para decir que bajo contra el mes (24/10, webcam Microsoft Studio «−53%»), pero hoy
        # esta mas barata que ayer: se guarda con el sello k, y el tope de 40 % lo pone js/ofertas.js.
        self.correr([(1, 1000)], [(101, 500)])
        self.pasar_a_ayer()
        indice, _ = self.correr([(1, 470)], [(101, 500)])
        fila = self.fila(indice, "uno", 1)
        self.assertEqual(fila[6], 1000)
        self.assertIn("k", fila[8])

    def test_un_producto_nuevo_no_tiene_baja_ni_sello_k(self):
        indice, _ = self.correr([(1, 1000)], [(101, 500)])
        fila = self.fila(indice, "uno", 1)
        self.assertEqual(fila[6], 0)
        self.assertNotIn("k", fila[8])

    def test_con_entre_tres_y_seis_dias_la_baja_va_en_seguimiento_con_el_sello_k(self):
        # Spec 038: no se inventa una semana, se cuenta lo que se midio y se dice que es poco.
        self.correr([(1, 1000), (2, 1000)], [(101, 500)])
        self.pasar_a_ayer(4)
        indice, _ = self.correr([(1, 800), (2, 1000)], [(101, 500)])
        baja, quieto = self.fila(indice, "uno", 1), self.fila(indice, "uno", 2)
        self.assertIn("k", baja[8])
        self.assertEqual((quieto[6], "k" in quieto[8]), (0, False))

    def test_con_una_semana_la_baja_es_de_verdad_y_no_lleva_el_sello_k(self):
        self.correr([(1, 1000)], [(101, 500)])
        self.pasar_a_ayer(8)
        indice, _ = self.correr([(1, 800)], [(101, 500)])
        fila = self.fila(indice, "uno", 1)
        self.assertEqual(fila[6], 1000)
        self.assertNotIn("k", fila[8])

    def pasar_a_ayer(self, dias=1):
        """Lo que se relevo hoy pasa a ser de ayer (o de hace `dias` dias): la proxima corrida es la del dia siguiente."""
        hoy = datetime.now(indexar.AR).date()
        for ruta in self.hist.glob("*.csv"):
            texto = ruta.read_text(encoding="utf-8")
            ruta.write_text(texto.replace(hoy.isoformat() + ",", (hoy - timedelta(days=dias)).isoformat() + ","),
                            encoding="utf-8")

    def filas(self):
        salida = []
        for ruta in sorted(self.hist.glob("*.csv")):
            with ruta.open(encoding="utf-8", newline="") as f:
                salida += [(r["tienda"], r["id"], r["precio"]) for r in csv.DictReader(f)]
        return salida

    def fila(self, indice, tienda, i):
        return next(f for f in indice["productos"] if f[3] == tienda and f[2] == url(i))

    def test_primera_corrida_escribe_la_foto_completa(self):
        indice, salud = self.correr([(1, 1000), (2, 2000)], [(101, 500)])
        self.assertEqual(sorted(self.filas()), [("dos", url(101), "500"), ("uno", url(1), "1000"),
                                                ("uno", url(2), "2000")])
        self.assertRegex(indice["generado"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}-03:00$")
        self.assertEqual(salud["fecha"], indice["generado"])
        self.assertEqual(salud["fuentes"]["uno"], {"nombre": "Uno", "previo": 0, "ahora": 2, "estado": "ok"})
        self.assertTrue(all(f[6] == 0 for f in indice["productos"]))

    def test_una_baja_de_precio_queda_en_antes_y_en_el_csv(self):
        self.correr([(1, 1000), (2, 2000)], [(101, 500)])
        self.pasar_a_ayer(8)
        indice, _ = self.correr([(1, 900), (2, 2000)], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 1)[6], 1000)
        self.assertEqual(self.fila(indice, "uno", 2)[6], 0)
        self.assertEqual(self.filas()[-1], ("uno", url(1), "900"))

    def test_producto_que_desaparece_de_una_fuente_sana_queda_como_baja(self):
        diez = [(i, 1000) for i in range(1, 11)]
        self.correr(diez, [(101, 500)])
        self.correr(diez[:9], [(101, 500)])                     # 90%: sana
        self.assertIn(("uno", url(10), ""), self.filas())
        indice, _ = self.correr(diez[:9] + [(10, 800)], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 10)[6], 0)     # vuelve como nuevo: no es una baja
        self.assertEqual(self.filas()[-1], ("uno", url(10), "800"))

    def test_fuente_bajo_el_umbral_no_borra_su_catalogo(self):
        diez = [(i, 1000) for i in range(1, 11)]
        self.correr(diez, [(101, 500)])
        antes = len(self.filas())
        _, salud = self.correr([(1, 700)] + diez[1:6], [(101, 500)])  # 6 de 10: 60%
        self.assertEqual(salud["fuentes"]["uno"]["estado"], "baja")
        nuevas = self.filas()[antes:]
        self.assertEqual(nuevas, [("uno", url(1), "700")])       # registra el precio, no las bajas

    def test_una_tienda_que_cae_el_70_por_ciento_conserva_sus_productos_anteriores(self):
        # D1: 3 de 10 (cae 70 %) publica el catalogo de la corrida anterior completo, no el recortado.
        diez = [(i, 1000) for i in range(1, 11)]
        self.correr(diez, [(101, 500)])
        indice, salud = self.correr([(1, 700), (2, 1000), (3, 1000)], [(101, 500)])
        self.assertEqual(salud["fuentes"]["uno"]["estado"], "baja")
        precios = sorted(f[1] for f in indice["productos"] if f[3] == "uno")
        self.assertEqual(precios, [1000] * 10)                    # los 10 anteriores, con su precio de antes

    def test_sin_historial_los_vivos_se_cuentan_del_indice_anterior(self):
        # D2: sin historial, los vivos salen del indice de la corrida anterior. 10 de 1.000 cae el umbral: "baja".
        mil = [["Producto %d" % i, 1000, url(i), "uno", "", 0, 0, "", ""] for i in range(1, 1001)]
        viejo = {"generado": "2026-10-07T15:25-03:00",
                 "tiendas": {"uno": {"nombre": "Uno", "color": "cg", "relevado": "2026-10-07T15:25-03:00"}},
                 "productos": mil}
        (self.dir / "indice.json").write_text(json.dumps(viejo), encoding="utf-8")
        diez = [(i, 1000) for i in range(1, 11)]
        _, salud = self.sin_historial(diez, [(101, 500)])
        self.assertEqual(salud["fuentes"]["uno"]["estado"], "baja")
        self.assertEqual(salud["fuentes"]["uno"]["previo"], 1000)
        self.assertEqual(salud["fuentes"]["uno"]["ahora"], 10)

    def test_fuente_que_falla_cuenta_cero_y_conserva_el_indice_anterior(self):
        self.correr([(1, 1000)], [(101, 500)])
        antes = len(self.filas())
        indice, salud = self.correr(None, [(101, 500)])
        # spec 061: el corte de red se reintento una vez y el informe dice el motivo
        self.assertEqual(salud["fuentes"]["uno"], {"nombre": "Uno", "previo": 1, "ahora": 0, "estado": "fallo",
                                                   "motivo": "red", "reintentada": True,
                                                   "detalle": "OSError: sin conexion: https://uno.test/cat"})
        self.assertEqual(self.fila(indice, "uno", 1)[1], 1000)   # publica lo que ya tenia
        self.assertEqual(len(self.filas()), antes)

    def test_fuente_que_trae_cero_sin_excepcion_conserva_el_indice_anterior(self):
        # Asi se ve un bloqueo en los listados: cada pagina falla y se corta sin
        # excepcion. Sin esto la fuente desaparecia del sitio publicado.
        self.correr([(1, 1000), (2, 2000)], [(101, 500)])
        antes = len(self.filas())
        indice, salud = self.correr([], [(101, 500)])
        self.assertEqual(salud["fuentes"]["uno"]["estado"], "fallo")
        self.assertEqual(sorted(f[1] for f in indice["productos"] if f[3] == "uno"), [1000, 2000])
        self.assertEqual(len(self.filas()), antes)

    def test_e1_una_tienda_en_cero_se_reintenta_y_si_vuelve_entra_como_de_hoy(self):
        # spec 061, E1 (Katech el 04/11: «0 productos fallo»): el primer intento trae 0, el reintento trae el catalogo.
        self.correr([(1, 1000)], [(101, 500)])
        pedidos = {"n": 0}
        original = self.bajar

        def una_vez_vacia(u):
            if u == "https://uno.test/cat":
                pedidos["n"] += 1
                if pedidos["n"] == 1:
                    return "[]"
            return original(u)
        self.catalogos = {"https://uno.test/cat": [{"id": 1, "nombre": "Producto 1", "precio": 900}],
                          "https://dos.test/cat": [{"id": 101, "nombre": "Producto 101", "precio": 500}]}
        with mock.patch.object(indexar.red, "bajar", una_vez_vacia), redirect_stdout(io.StringIO()):
            self.assertEqual(indexar.main(["--historial", str(self.hist)]), 0)
        indice = json.loads((self.dir / "indice.json").read_text(encoding="utf-8"))
        salud = json.loads((self.dir / "salud.json").read_text(encoding="utf-8"))
        self.assertEqual(pedidos["n"], 2)
        self.assertEqual(self.fila(indice, "uno", 1)[1], 900)
        self.assertEqual(salud["fuentes"]["uno"]["estado"], "ok")
        self.assertEqual(salud["fuentes"]["uno"]["motivo"], "recuperada")
        self.assertEqual(indice["tiendas"]["uno"]["relevado"], indice["generado"])

    def test_e1_una_tienda_en_cero_dos_veces_usa_lo_anterior_con_su_fecha_vieja(self):
        # Principio II: un precio viejo nunca sin decirlo. El relevado de la tienda queda en la fecha de antes y el sitio
        # la muestra como «sin relevar hoy» (js/busqueda.js) y /estado/ como atrasada.
        self.correr([(1, 1000)], [(101, 500)])
        indice = json.loads((self.dir / "indice.json").read_text(encoding="utf-8"))
        indice["tiendas"]["uno"]["relevado"] = "2026-11-01T10:00-03:00"
        (self.dir / "indice.json").write_text(json.dumps(indice), encoding="utf-8")
        indice, salud = self.correr([], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 1)[1], 1000)
        self.assertEqual(indice["tiendas"]["uno"]["relevado"], "2026-11-01T10:00-03:00")
        self.assertEqual(salud["fuentes"]["uno"]["motivo"], "sin productos")
        self.assertTrue(salud["fuentes"]["uno"]["reintentada"])

    def test_las_filas_reusadas_conservan_la_foto_y_los_sellos(self):
        cfg = json.loads((self.dir / "tiendas.json").read_text(encoding="utf-8"))
        cfg["uno"]["catalogo"]["campos"]["imagen"] = "foto"
        cfg["uno"]["catalogo"]["sellos"] = {"i": "afuera"}
        (self.dir / "tiendas.json").write_text(json.dumps(cfg), encoding="utf-8")
        self.catalogos = {"https://uno.test/cat": [{"id": 1, "nombre": "Producto 1", "precio": 1000,
                                                    "foto": "https://img.test/1.jpg", "afuera": True}],
                          "https://dos.test/cat": [{"id": 101, "nombre": "Producto 101", "precio": 500}]}
        with redirect_stdout(io.StringIO()):
            indexar.main(["--historial", str(self.hist)])
            self.catalogos.pop("https://uno.test/cat")            # al dia siguiente uno se cae
            indexar.main(["--historial", str(self.hist)])
        indice = json.loads((self.dir / "indice.json").read_text(encoding="utf-8"))
        # Las bajas de 7 y 31 dias van vacias: el historial de la prueba no tiene dias suficientes (principio II).
        self.assertEqual(self.fila(indice, "uno", 1)[7:], ["https://img.test/1.jpg", "i", "", "", "", "", 0])
        self.assertEqual(self.fila(indice, "dos", 101)[8], "")
        self.assertTrue(all(len(f) == 14 for f in indice["productos"]))
        self.assertEqual(indice["campos"][-6:], ["sellos", "modelo", "desde", "baja7", "baja31", "vendido"])

    def test_el_puesto_en_lo_mas_vendido_va_en_la_ultima_columna(self):
        # Spec 019: el puesto de cada aviso en el orden «mas vendidos» de su tienda (0: sin puesto). Si el orden no se
        # puede leer, la tienda entra igual, sin puestos.
        self.catalogos = {"https://uno.test/cat": [{"id": 1, "nombre": "Producto 1", "precio": 1000},
                                                   {"id": 2, "nombre": "Producto 2", "precio": 2000}],
                          "https://dos.test/cat": [{"id": 101, "nombre": "Producto 101", "precio": 500}]}

        def vendidos(fuente):
            if fuente["nombre"] == "Dos":
                raise OSError("sin conexion")
            return {url(2): 1}

        with redirect_stdout(io.StringIO()), mock.patch.object(indexar, "vendidos", side_effect=vendidos):
            indexar.main(["--historial", str(self.hist)])
        indice = json.loads((self.dir / "indice.json").read_text(encoding="utf-8"))
        self.assertEqual(self.fila(indice, "uno", 2)[13], 1)
        self.assertEqual(self.fila(indice, "uno", 1)[13], 0)
        self.assertEqual(self.fila(indice, "dos", 101)[13], 0)
        self.assertEqual(indice["campos"][13], "vendido")

    def test_el_codigo_de_modelo_se_guarda_en_la_ultima_columna_tambien_en_filas_reusadas(self):
        nombre = "Disco Ssd 480Gb Kingston Sedc600M/480G"
        self.catalogos = {"https://uno.test/cat": [{"id": 1, "nombre": nombre, "precio": 1000},
                                                   {"id": 2, "nombre": "Producto 2", "precio": 1}],
                          "https://dos.test/cat": [{"id": 101, "nombre": "Producto 101", "precio": 500}]}
        with redirect_stdout(io.StringIO()):
            indexar.main(["--historial", str(self.hist)])
            self.catalogos.pop("https://uno.test/cat")            # uno se cae: sus filas se reusan
            indexar.main(["--historial", str(self.hist)])
        indice = json.loads((self.dir / "indice.json").read_text(encoding="utf-8"))
        modelos = {f[0]: f[9] for f in indice["productos"] if f[3] == "uno"}
        self.assertEqual(modelos, {nombre: "SEDC600M/480G", "Producto 2": ""})

    def test_el_sku_del_catalogo_agrupa_con_otra_tienda_que_lo_nombra(self):
        cfg = json.loads((self.dir / "tiendas.json").read_text(encoding="utf-8"))
        cfg["uno"]["catalogo"]["campos"]["sku"] = "codigo_principal"
        (self.dir / "tiendas.json").write_text(json.dumps(cfg), encoding="utf-8")
        self.catalogos = {
            "https://uno.test/cat": [{"id": 1, "nombre": "Disco Solido SSD Kingston 480GB A400 SATA", "precio": 1000,
                                      "codigo_principal": ["SKU: SA400S37/480G"]}],
            "https://dos.test/cat": [{"id": 101, "nombre": "HD SSD 480GB KINGSTON A400 SA400S37/480G", "precio": 900},
                                     {"id": 102, "nombre": "HD SSD 480GB KINGSTON A400 SA400S37/240G", "precio": 800}]}
        with redirect_stdout(io.StringIO()):
            indexar.main(["--historial", str(self.hist)])
        indice = json.loads((self.dir / "indice.json").read_text(encoding="utf-8"))
        self.assertEqual({f[3] + str(f[1]): f[9] for f in indice["productos"]},
                         {"uno1000": "SA400S37/480G", "dos900": "SA400S37/480G", "dos800": "SA400S37/240G"})

    def test_la_serie_de_precios_suma_sus_sellos_a_los_del_catalogo(self):
        from datetime import timedelta
        hoy = indexar.datetime.now(indexar.AR).date()
        self.hist.mkdir(parents=True, exist_ok=True)
        filas = [("uno", url(1), 1200, hoy - timedelta(days=45)), ("uno", url(1), 1000, hoy - timedelta(days=20)),
                 ("uno", url(2), 500, hoy - timedelta(days=5))]
        por_mes = {}
        for tienda, u, precio, dia in filas:
            por_mes.setdefault(dia.strftime("%Y-%m"), []).append(f"{dia.isoformat()},{tienda},{u},{precio}")
        for mes, lineas in por_mes.items():
            cuerpo = chr(10).join(["fecha,tienda,id,precio"] + lineas) + chr(10)
            (self.hist / f"{mes}.csv").write_text(cuerpo, encoding="utf-8")
        indice, _ = self.correr([(1, 950), (2, 500)], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 1)[8], "m")      # 45 dias de historia y hoy es su piso
        self.assertEqual(self.fila(indice, "uno", 2)[8], "")       # 5 dias de historia: no afirma nada
        self.assertEqual(self.fila(indice, "dos", 101)[8], "")     # sin historia

    def test_cada_aviso_dice_desde_cuando_tiene_su_precio_y_el_indice_cuando_empezo_el_seguimiento(self):
        from datetime import timedelta
        hoy = indexar.datetime.now(indexar.AR).date()
        self.hist.mkdir(parents=True, exist_ok=True)
        filas = [("uno", url(1), 1200, hoy - timedelta(days=45)), ("uno", url(1), 1000, hoy - timedelta(days=20)),
                 ("uno", url(2), 500, hoy - timedelta(days=13)), ("uno", url(3), 700, hoy - timedelta(days=13))]
        por_mes = {}
        for tienda, u, precio, dia in filas:
            por_mes.setdefault(dia.strftime("%Y-%m"), []).append(f"{dia.isoformat()},{tienda},{u},{precio}")
        for mes, lineas in por_mes.items():
            (self.hist / f"{mes}.csv").write_text(chr(10).join(["fecha,tienda,id,precio"] + lineas) + chr(10), encoding="utf-8")
        indice, _ = self.correr([(1, 1000), (2, 500), (3, 650), (4, 300)], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 1)[10], (hoy - timedelta(days=20)).isoformat())     # bajo hace 20 dias y sigue igual
        self.assertEqual(self.fila(indice, "uno", 2)[10], (hoy - timedelta(days=13)).isoformat())     # nunca cambio: desde que se lo sigue
        self.assertEqual(self.fila(indice, "uno", 3)[10], hoy.isoformat())                            # cambio hoy
        self.assertEqual(self.fila(indice, "uno", 4)[10], "")                                         # nuevo: todavia no se afirma nada
        self.assertEqual(indice["historial"]["inicio"], (hoy - timedelta(days=45)).isoformat())

    def sin_historial(self, uno, dos):
        """El checkout de la rama `historial` que no vino: el indexador corre sin series."""
        p = mock.patch.object(indexar.serie, "cargar", lambda carpeta: {})
        p.start()
        self.addCleanup(p.stop)
        return self.correr(uno, dos)

    def test_sin_historial_la_baja_se_mide_contra_el_indice_anterior(self):
        # 03/11: el checkout de `historial` no vino, el indice salio con 0 bajas propias en todos los rubros y la guardia
        # se despertó con «PCs completas: sin ofertas». El indice anterior es el precio de ayer: se cuenta igual.
        self.correr([(1, 1000), (2, 900)], [(101, 500)])
        self.pasar_a_ayer()
        indice, _ = self.sin_historial([(1, 900), (2, 900)], [(101, 500)])
        baja, quieto = self.fila(indice, "uno", 1), self.fila(indice, "uno", 2)
        self.assertEqual(baja[6], 1000)
        self.assertIn("k", baja[8])
        self.assertEqual((quieto[6], "k" in quieto[8]), (0, False))
        self.assertEqual(baja[10], (datetime.now(indexar.AR).date()).isoformat())   # el dia del indice contra el que comparo

    def test_sin_historial_una_foto_con_el_doble_de_precio_no_es_una_baja(self):
        # Una caja de RGB de $8.000 que ayer decia $5.000 por la variante, no un producto que bajo de precio.
        self.correr([(1, 3000)], [(101, 500)])
        self.pasar_a_ayer()
        indice, _ = self.sin_historial([(1, 1000)], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 1)[6], 0)

    def test_sin_historial_dos_veces_el_mismo_dia_inventa_una_sola_baja(self):
        # La foto es el indice de la corrida anterior: si es de hoy, comparar contra el es comparar contra hoy mismo (18/10).
        tiendas = json.loads((self.dir / "tiendas.json").read_text(encoding="utf-8"))
        tiendas["dos"]["activa"] = False
        (self.dir / "tiendas.json").write_text(json.dumps(tiendas), encoding="utf-8")
        self.correr([(1, 1000)], None)                       # el indice de hoy, con el precio de hoy
        self.sin_historial([(1, 900)], None)                 # sin indice de antes: no hay contra que comparar
        indice, _ = self.sin_historial([(1, 800)], None)     # la foto es de hoy: no se compara contra ella
        self.assertNotIn("k", self.fila(indice, "uno", 1)[8])

    def test_con_historial_manda_el_historial_y_no_la_foto(self):
        self.correr([(1, 900)], [(101, 500)])
        self.pasar_a_ayer()
        self.sin_historial([(1, 800)], [(101, 500)])         # sin historial: guarda la foto del indice de ayer
        self.assertTrue((self.hist / "foto.json").exists())
        indice, _ = self.correr([(1, 700)], [(101, 500)])    # vuelve el historial: manda la serie, no la foto
        self.assertEqual(self.fila(indice, "uno", 1)[6], 0)  # la foto no agrega una baja que la serie no tiene

    def test_sin_historial_el_indice_no_inventa_fechas(self):
        indice, _ = self.correr([(1, 1000)], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 1)[10], "")
        self.assertEqual(indice["historial"]["inicio"], "")

    def test_se_descartan_al_relevar_y_al_reusar_un_indice_viejo(self):
        viejo = {"productos": [["Viejo malo", 1000, "javascript:alert(1)", "uno", "", 0, 0, "", "", "", ""],
                               ["Viejo bueno", 1000, url(5), "uno", "", 0, 0, "", "", "", ""]]}
        (self.dir / "indice.json").write_text(json.dumps(viejo), encoding="utf-8")
        indice, _ = self.correr(None, [(101, 500)])              # uno se cae: se reusa lo viejo, sin la URL mala
        urls = [f[2] for f in indice["productos"]]
        self.assertNotIn("javascript:alert(1)", urls)
        self.assertIn(url(5), urls)

    def test_filas_viejas_se_completan_con_el_tipo_de_cada_campo(self):
        # Un indice anterior a las fotos tiene filas de 7 campos: cada faltante
        # tiene que quedar con su valor por defecto, no corrido de lugar.
        viejo = {"productos": [["Producto 1", 1000, url(1), "uno", "", 0, 900],
                               ["Producto 2", 2000, url(2), "uno", "", 0]]}
        (self.dir / "indice.json").write_text(json.dumps(viejo), encoding="utf-8")
        indice, _ = self.correr(None, [(101, 500)])              # uno se cae y se reusa lo viejo
        self.assertEqual(self.fila(indice, "uno", 1)[4:], ["", 0, 900, "", "", "", "", "", "", 0])
        self.assertEqual(self.fila(indice, "uno", 2)[4:], ["", 0, 0, "", "", "", "", "", "", 0])

    def previo(self, tiendas, generado="2026-10-07T15:25-03:00"):
        """Un indice anterior con un producto de uno, como lo dejo otra corrida."""
        viejo = {"generado": generado, "tiendas": tiendas,
                 "productos": [["Producto 1", 1000, url(1), "uno", "", 0, 0, "", ""]]}
        (self.dir / "indice.json").write_text(json.dumps(viejo), encoding="utf-8")

    def test_cada_fuente_lleva_la_hora_de_su_ultimo_relevamiento(self):
        indice, _ = self.correr([(1, 1000)], [(101, 500)])
        self.assertEqual(indice["tiendas"]["uno"]["relevado"], indice["generado"])
        self.assertEqual(indice["tiendas"]["dos"]["relevado"], indice["generado"])

    def test_fuente_que_falla_conserva_la_hora_de_su_ultimo_relevamiento(self):
        # Lo reusado no puede salir con la hora de hoy: es un precio viejo.
        self.previo({"uno": {"nombre": "Uno", "color": "cg", "relevado": "2026-10-06T09:10-03:00"}})
        indice, _ = self.correr(None, [(101, 500)])
        self.assertEqual(indice["tiendas"]["uno"]["relevado"], "2026-10-06T09:10-03:00")
        self.assertEqual(indice["tiendas"]["dos"]["relevado"], indice["generado"])

    def test_fuente_que_trae_cero_conserva_la_hora_de_su_ultimo_relevamiento(self):
        self.previo({"uno": {"nombre": "Uno", "color": "cg", "relevado": "2026-10-06T09:10-03:00"}})
        indice, _ = self.correr([], [(101, 500)])
        self.assertEqual(indice["tiendas"]["uno"]["relevado"], "2026-10-06T09:10-03:00")

    def test_indice_anterior_sin_relevado_usa_su_fecha_de_generado(self):
        self.previo({"uno": {"nombre": "Uno", "color": "cg"}})
        indice, _ = self.correr(None, [(101, 500)])
        self.assertEqual(indice["tiendas"]["uno"]["relevado"], "2026-10-07T15:25-03:00")

    def test_fuente_inactiva_conserva_la_hora_de_su_ultimo_relevamiento(self):
        cfg = json.loads((self.dir / "tiendas.json").read_text(encoding="utf-8"))
        cfg["uno"]["activa"] = False
        (self.dir / "tiendas.json").write_text(json.dumps(cfg), encoding="utf-8")
        self.previo({"uno": {"nombre": "Uno", "color": "cg", "relevado": "2026-10-06T09:10-03:00"}})
        indice, _ = self.correr([(1, 900)], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 1)[1], 1000)
        self.assertEqual(indice["tiendas"]["uno"]["relevado"], "2026-10-06T09:10-03:00")

    def test_fuente_que_falla_sin_indice_anterior_no_lleva_relevado(self):
        indice, _ = self.correr(None, [(101, 500)])
        self.assertNotIn("relevado", indice["tiendas"]["uno"])
        self.assertEqual(indice["tiendas"]["dos"]["relevado"], indice["generado"])

    def test_la_misma_url_en_dos_fuentes_tiene_su_propio_antes(self):
        self.correr([(1, 1000)], [(1, 1200)])
        self.pasar_a_ayer(8)
        indice, _ = self.correr([(1, 900)], [(1, 1200)])
        self.assertEqual(self.fila(indice, "uno", 1)[6], 1000)
        self.assertEqual(self.fila(indice, "dos", 1)[6], 0)

    def test_volver_a_correr_el_mismo_dia_no_borra_las_bajas_del_dia(self):
        # 18/10: la corrida manual de la tarde comparo contra el precio que la de la mañana ya habia guardado
        # y el indice publicado quedo con 0 bajas propias aunque el historial tenia 29.
        self.correr([(1, 1000), (2, 2000)], [(101, 500)])
        self.pasar_a_ayer(8)
        self.correr([(1, 900), (2, 2000)], [(101, 500)])
        indice, _ = self.correr([(1, 900), (2, 2000)], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 1)[6], 1000)
        self.assertEqual(self.filas().count(("uno", url(1), "900")), 1)     # el historial no repite la fila

    def test_una_baja_entre_dos_corridas_del_mismo_dia_tambien_cuenta(self):
        self.correr([(1, 1000)], [(101, 500)])
        self.pasar_a_ayer(8)
        self.correr([(1, 1000)], [(101, 500)])
        indice, _ = self.correr([(1, 800)], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 1)[6], 1000)

    def test_volver_al_precio_de_siempre_despues_de_una_suba_no_es_una_baja(self):
        # Spec 029, 23/10: la MSI Z790-P de SCP valia $362.801, el 22/10 $621.600 y el 23/10 $363.975: salio «−41%».
        self.correr([(1, 1000), (2, 1000)], [(101, 500)])
        self.pasar_a_ayer(9)
        self.correr([(1, 1700), (2, 1700)], [(101, 500)])
        self.pasar_a_ayer()
        indice, _ = self.correr([(1, 1010), (2, 900)], [(101, 500)])
        self.assertEqual(self.fila(indice, "uno", 1)[6], 0)
        self.assertEqual(self.fila(indice, "uno", 2)[6], 1000)    # la baja se mide contra el piso, no contra la suba



class CorridaConAgregador(unittest.TestCase):
    """La fuente "dos" es un agregador (segunda_opinion) que publica las mismas URLs que "uno"."""

    bajar, correr = Corrida.bajar, Corrida.correr

    def setUp(self):
        Corrida.setUp(self)
        tiendas = json.loads((self.dir / "tiendas.json").read_text(encoding="utf-8"))
        tiendas["dos"]["segunda_opinion"] = True
        (self.dir / "tiendas.json").write_text(json.dumps(tiendas), encoding="utf-8")

    def test_el_aviso_que_llega_directo_y_por_el_agregador_va_una_vez(self):
        indice, salud = self.correr([(1, 100), (2, 200)], [(2, 250), (3, 300)])
        filas = sorted((f[3], f[2].rsplit("/", 1)[1], f[1]) for f in indice["productos"])
        self.assertEqual(filas, [("dos", "Producto_3_3", 300), ("uno", "Producto_1_1", 100), ("uno", "Producto_2_2", 200)])
        self.assertEqual(salud["fuentes"]["dos"]["ahora"], 2, "la salud del agregador cuenta lo que trajo, no lo que quedo")
        with redirect_stdout(io.StringIO()) as salida:
            indexar.main(["--historial", str(self.hist)])
        self.assertIn("1 avisos del agregador repetian el de una tienda directa", salida.getvalue())

    def test_tipo_releva_solo_las_fuentes_de_ese_tipo(self):
        self.correr([(1, 100)], [(3, 300)])
        self.catalogos = {}                                   # si se pidiera algo, fallaria
        with redirect_stdout(io.StringIO()) as salida:
            self.assertEqual(indexar.main(["--historial", str(self.hist), "--tipo", "vtex"]), 0)
        self.assertIn("sin tocar", salida.getvalue())
        indice = json.loads((self.dir / "indice.json").read_text(encoding="utf-8"))
        self.assertEqual(len(indice["productos"]), 2)
