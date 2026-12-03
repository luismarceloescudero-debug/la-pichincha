// Spec 072 (E12): si un modulo de js/ no llega ni con el reintento, la pagina lo dice en vez de quedar a medias.
const { test, expect } = require("@playwright/test");

test("un modulo que no llega dos veces: cartel «Recargar» y ningun ReferenceError en cascada", async ({ page }) => {
  const pedidos = [], errores = [];
  await page.route(/\/js\/titulo\.js(\?r=1)?$/, ruta => { pedidos.push(ruta.request().url()); return ruta.abort(); });
  page.on("pageerror", e => errores.push(e.message));
  await page.goto("/");
  const cartel = page.locator("#carga-fallida");
  await expect(cartel).toBeVisible();
  await expect(cartel).toHaveAttribute("role", "alert");
  await expect(cartel.getByRole("button", { name: "Recargar" })).toBeVisible();
  expect(pedidos.length).toBe(2);
  expect(errores).toEqual(["Modulo sin cargar: js/titulo.js"]);
});

test("un modulo que falla una vez se reintenta y la pagina anda sin cartel", async ({ page }) => {
  let veces = 0;
  await page.route(/\/js\/titulo\.js$/, ruta => (veces++ === 0 ? ruta.abort() : ruta.continue()));
  const errores = [];
  page.on("pageerror", e => errores.push(e.message));
  await page.goto("/");
  await expect(page.locator("#carga-fallida")).toHaveCount(0);
  await page.waitForFunction(() => typeof window.Ofertas === "object" && typeof window.Titulo === "object");
  expect(errores).toEqual([]);
});
