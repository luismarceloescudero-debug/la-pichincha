// Spec 072: el cargador de index.html no deja la pagina a medias (Sentry LA-PICHINCHA-5/6/8, fila E12).
// Corre el cargador real (el <script id="cargador"> de index.html) con un documento falso: cada <script> que se agrega
// «carga» o «falla» segun la lista de fallas del caso.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const HTML = fs.readFileSync(path.join(__dirname, "..", "..", "index.html"), "utf8");
const CODIGO = HTML.match(/<script id="cargador">([\s\S]*?)<\/script>/)[1];
const LISTA = JSON.parse(HTML.match(/<script id="modulos" type="application\/json">([\s\S]*?)<\/script>/)[1]);

function correr(fallas) {
  const pedidos = [], ejecutados = [], errores = [], cola = [], agregados = [];
  const quedan = { ...fallas };   // src -> cuantas veces falla
  class HTMLScriptElement {}
  const modulos = Object.assign(new HTMLScriptElement(), { id: "modulos", type: "application/json", textContent: JSON.stringify(LISTA) });
  const cargador = Object.assign(new HTMLScriptElement(), { id: "cargador", previousElementSibling: modulos });
  const elemento = tag => {
    const e = tag === "script" ? new HTMLScriptElement() : { };
    e.tagName = tag.toUpperCase(); e.hijos = []; e.style = {};
    e.appendChild = h => { e.hijos.push(h); return h; };
    e.setAttribute = (k, v) => { e[k] = v; };
    e.addEventListener = (k, fn) => { e["on" + k] = fn; };
    return e;
  };
  const alAgregar = e => {
    agregados.push(e);
    if (e.tagName !== "SCRIPT") return;
    pedidos.push(e.src);
    const base = e.src.replace(/\?.*$/, "");
    cola.push(() => {
      if (quedan[base] > 0) { quedan[base]--; e.onerror && e.onerror(new Error("red")); }
      else { ejecutados.push(base); e.onload && e.onload(); }
    });
  };
  const body = elemento("body"), head = elemento("head");
  body.appendChild = h => { body.hijos.push(h); alAgregar(h); return h; };
  head.appendChild = h => { head.hijos.push(h); alAgregar(h); return h; };
  const documento = { currentScript: cargador, readyState: "complete", body, head, createElement: elemento,
    getElementById: () => null };
  const ctx = {
    document: documento, HTMLScriptElement, location: { reload() {} },
    addEventListener() {}, JSON,
    setTimeout: fn => { cola.push(fn); return 0; },
  };
  ctx.window = ctx;
  vm.runInNewContext(CODIGO, ctx);
  for (let i = 0; i < 10000 && cola.length; i++) {
    try { cola.shift()(); } catch (e) { errores.push(e); }
  }
  const cartel = body.hijos.find(h => h.id === "carga-fallida");
  return { pedidos, ejecutados, errores, cartel, agregados };
}

test("todos cargan: se ejecutan los modulos en el orden de la lista", () => {
  const r = correr({});
  assert.deepStrictEqual(r.ejecutados, LISTA);
  assert.strictEqual(r.errores.length, 0);
  assert.strictEqual(r.cartel, undefined);
});

test("la descarga sigue en paralelo: un preload por modulo", () => {
  const r = correr({});
  const precargas = r.agregados.filter(e => e.tagName === "LINK" && e.rel === "preload" && e.as === "script").map(e => e.href);
  assert.deepStrictEqual(precargas, LISTA);
});

test("un modulo que falla una vez se reintenta con ?r=1 y la fila termina en orden", () => {
  const r = correr({ "js/titulo.js": 1 });
  assert.ok(r.pedidos.includes("js/titulo.js?r=1"), "falta el reintento");
  assert.deepStrictEqual(r.ejecutados, LISTA);
  assert.strictEqual(r.errores.length, 0);
});

test("si falla dos veces se frena la fila, sale el cartel y un solo error que lo nombra", () => {
  const r = correr({ "js/titulo.js": 2 });
  const i = LISTA.indexOf("js/titulo.js");
  assert.deepStrictEqual(r.ejecutados, LISTA.slice(0, i), "ningun modulo posterior se ejecuta");
  for (const x of LISTA.slice(i + 1)) assert.ok(!r.pedidos.includes(x), `no se tenia que agregar ${x}`);
  assert.strictEqual(r.pedidos.filter(p => p.startsWith("js/titulo.js")).length, 2, "nunca mas de 2 pedidos");
  assert.ok(r.cartel, "falta el cartel #carga-fallida");
  assert.strictEqual(r.cartel.role, "alert");
  assert.strictEqual(r.errores.length, 1);
  assert.match(String(r.errores[0].message), /Modulo sin cargar: js\/titulo\.js/);
});
