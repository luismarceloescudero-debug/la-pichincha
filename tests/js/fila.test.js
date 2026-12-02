// Spec 070: el lector de filas del indice en JS.
const test = require("node:test");
const assert = require("node:assert");
const Fila = require("../../js/fila.js");

test("cada lector lee su posicion", () => {
  const f = Fila.CAMPOS.map((c, i) => "v" + i);
  Fila.CAMPOS.forEach((c, i) => {
    assert.strictEqual(Fila[c](f), f[i]);
    assert.strictEqual(Fila.POS[c.toUpperCase()], i);
  });
});

test("sellos e internacional", () => {
  const f = ["x", 1, "u", "t", "", 0, 0, "", "oi"];
  assert.ok(Fila.esInternacional(f));
  assert.ok(Fila.tieneSello(f, "o"));
  assert.ok(!Fila.tieneSello(f, "u"));
  assert.ok(!Fila.esInternacional(["x", 1, "u", "t"]));
  assert.ok(!Fila.esInternacional(["x", 1, "u", "t", "", 0, 0, "", null]));
});

test("el orden no se puede cambiar en tiempo de ejecucion", () => {
  assert.ok(Object.isFrozen(Fila.CAMPOS));
  assert.ok(Object.isFrozen(Fila.POS));
});
