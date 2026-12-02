// Lector de una fila de indice.json (spec 070): cada campo por su nombre, no por su posicion.
// Uso: Fila.precio(f), Fila.esInternacional(f). El formato de indice.json NO cambia: cada producto sigue siendo una
// lista en el orden de CAMPOS (el mismo de indexar.CAMPOS y fila_indice.py; tests/test_fila_indice.py lo verifica).
// Los lectores devuelven el valor tal cual esta en la fila (sin valores por defecto): reemplazan a f[1] sin cambiar
// lo que hace el codigo. Sirve en Node (require) y en el navegador (global Fila).
(function (raiz) {
  "use strict";
  const CAMPOS = Object.freeze(["nombre", "precio", "url", "tienda", "via", "lista", "antes", "imagen", "sellos",
    "modelo", "desde", "baja7", "baja31", "vendido"]);
  const POS = Object.freeze(Object.fromEntries(CAMPOS.map((c, i) => [c.toUpperCase(), i])));

  const nombre = f => f[POS.NOMBRE];
  const precio = f => f[POS.PRECIO];
  const url = f => f[POS.URL];
  const tienda = f => f[POS.TIENDA];        // la clave de tiendas.json, no el nombre
  const via = f => f[POS.VIA];
  const lista = f => f[POS.LISTA];          // tachado aceptado como rebaja real (0 si no hay)
  const antes = f => f[POS.ANTES];          // baja propia: piso de 30 dias si hoy esta mas barato (0 si no bajo)
  const imagen = f => f[POS.IMAGEN];
  const sellos = f => f[POS.SELLOS];
  const modelo = f => f[POS.MODELO];
  const desde = f => f[POS.DESDE];
  const baja7 = f => f[POS.BAJA7];
  const baja31 = f => f[POS.BAJA31];
  const vendido = f => f[POS.VENDIDO];
  const tieneSello = (f, letra) => typeof f[POS.SELLOS] === "string" && f[POS.SELLOS].includes(letra);
  const esInternacional = f => tieneSello(f, "i");

  const api = { CAMPOS, POS, nombre, precio, url, tienda, via, lista, antes, imagen, sellos, modelo, desde, baja7,
    baja31, vendido, tieneSello, esInternacional };
  if (typeof module === "object" && module.exports) module.exports = api;
  else raiz.Fila = api;
})(this);
