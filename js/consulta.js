/* --- Una busqueda arma su propia comparativa, ranking y veredicto -------
   Antes la busqueda era una lista y las otras pestañas mostraban siempre lo
   mismo. Ahora lo que buscas gobierna las tres: la comparativa sale de los
   resultados, el ranking de comercios sale de los resultados y el veredicto
   lo escribe la propia busqueda. Sin consulta, Comparativa y Veredicto usan la
   busqueda mas reciente (spec 021, js/historial.js): ya no vuelve el analisis
   curado del primer relevamiento. Tiendas es una seccion de la Comparativa. */
let CONSULTA = "", ANALISIS = null, REFERENCIA = null;   // REFERENCIA: la tarjeta desde la que se comparo (spec 017); una busqueda nueva la borra
const DINAMICAS = ["comparativa", "veredicto"];
let RECIENTE_DE_BUSCADAS = false;   // la consulta la puso el Veredicto con «Lo mas buscado», no la persona (js/historial.js)
const LETRAS = ["A", "B", "C", "D"];
const MARCAS_RE = Buscador.armarMarcasRe([...(MARCAS.primera || []), ...(MARCAS.conocida || [])]);

const comercioDe = f => Fila.via(f) || (IDX.tiendas[Fila.tienda(f)] || {}).nombre || Fila.tienda(f);
/* Un precio que no se pudo verificar en el ultimo relevamiento lo dice, en vez de
   pasar por uno de hoy: "precio del 7/10" en el indice, "sin verificar desde el
   8/10" en la comparativa curada. */
const viejoDe = f => IDX ? Pagina.precioDel((IDX.tiendas[Fila.tienda(f)] || {}).relevado, IDX.generado) : "";
const avisoDe = p => Pagina.sinVerificar(p.falla_desde, DATOS.verificado);
const selloOjo = txt => txt ? `<span class="sello ojo">${esc(txt)}</span>` : "";
const chipOjo = txt => txt ? `<span class="chip ojo">${esc(txt)}</span>` : "";
const colorDe = f => (IDX.tiendas[Fila.tienda(f)] || {}).color || "fh";

/* La marca es la que aparece primero en el nombre: "Notebook HP Intel Core" es HP. */
function marcaDe(nombre) { return Buscador.marcaDe(nombre, MARCAS_RE); }

/* La logica vive en js/analisis.js: la comparten esta pagina y las paginas por busqueda. */
function analizarConsulta(q) {
  return Analisis.analizarConsulta(q, { buscarTodo, colorDe, comercioDe, marcaDe, nivelMarca, pesos, otrasDe: f => OTRAS.get(f) || [],
    fechaDe: f => IDX ? Pagina.precioFecha((IDX.tiendas[Fila.tienda(f)] || {}).relevado, IDX.generado) : "", referencia: REFERENCIA });
}

/* `referencia` (opcional): la fila de la tarjeta desde la que se compara; la comparativa queda con sus mismas especificaciones. */
function fijarConsulta(q, referencia = null) {
  const t = q.trim();
  if (t.length < 2) return limpiarConsulta();
  CONSULTA = t;
  REFERENCIA = referencia;
  RECIENTE_DE_BUSCADAS = false;
  ANALISIS = analizarConsulta(t);
  if (!ANALISIS) { CONSULTA = ""; REFERENCIA = null; }
  marcarConsulta();
}
function limpiarConsulta() { CONSULTA = ""; ANALISIS = null; REFERENCIA = null; RECIENTE_DE_BUSCADAS = false; marcarConsulta(); }
function marcarConsulta() {
  const t = $(".tabs"); if (t) t.dataset.consulta = CONSULTA ? "1" : "0";
  sincronizarUrl();
}

/* ---- Vistas ---- */
/* Cuando se compara desde una tarjeta: contra que especificaciones se compara y, si hay pocos avisos, lo dice. */
function notaEspecificaciones(A) {
  const e = A.espec;
  if (!e) return "";
  if (!e.aplica) return ` <span class="nota-espec">No pudimos comparar por especificaciones: el título del aviso no las dice. Comparamos con toda la búsqueda.</span>`;
  const pocos = e.pocos ? ` Hay pocos avisos con esta configuración: esto es todo lo que hay con exactamente esas especificaciones.` : "";
  return ` <span class="nota-espec">Comparando solo con avisos de las mismas especificaciones: <b>${esc(e.resumen)}</b> (${e.comparables} ${e.comparables === 1 ? "aviso" : "avisos"}).${pocos}</span>`;
}

function bannerConsulta() {
  const A = ANALISIS, partes = Analisis.partesExclusion(A.excl);
  return `<div class="consulta-activa"><span class="txt">${icono("lupa")} ${RECIENTE_DE_BUSCADAS ? "Armado con lo más buscado" : "Armado para tu búsqueda"} <b>«${esc(CONSULTA)}»</b>:
    ${A.total} avisos, ${A.base.length} comparables en ${A.comercios.length} comercios.${partes.length ? ` Dejamos afuera ${partes.join(", ")}.` : ""}${notaEspecificaciones(A)}</span>
    <button class="acc" data-cambiar-consulta>${icono("lupa")} Cambiar búsqueda</button></div>`;
}

function cardPick(p, i) {
  const f = p.m.f, t = IDX.tiendas[Fila.tienda(f)] || { nombre: Fila.tienda(f), color: "fh" };
  const specs = Object.values(specsDe(Fila.nombre(f))).slice(0, 5);
  const sello = ["sin marca reconocida", "marca conocida", "primera línea"][p.m.niv];
  const antes = Fila.lista(f) && Fila.lista(f) > Fila.precio(f) ? `<span class="antes">${pesos(Fila.lista(f))}</span>` : "";
  const plus = Buscador.plusDe(Fila.sellos(f));          // lo que suma a favor, solo si la fuente lo informa: no cambia el orden
  return `<a class="dcard c-${t.color}${p.clave === "mejor" ? " mejor" : ""}" style="--i:${i}" href="${hrefTienda(Fila.url(f))}" target="_blank" rel="${relTienda(Fila.url(f))}">
    <span class="rol"><b class="letra">${LETRAS[i]}</b> ${icono(p.ico)} ${esc(p.rol)}</span>
    <h3>${esc(Fila.nombre(f))}</h3>
    <span class="tienda">${icono("store")} ${esc(comercioDe(f))}${Fila.via(f) ? ` · vía ${esc(t.nombre)}` : ""} ${selloAfiliado(Fila.url(f))}</span>
    <div><span class="precio">${pesos(Fila.precio(f))}</span>${antes}</div>
    <div class="chips">${chipOjo(viejoDe(f))}${specs.map(v => `<span class="chip">${esc(v)}</span>`).join("")}<span class="chip${p.m.niv === 2 ? " ok" : ""}">${sello}</span>${sellosDe(Fila.sellos(f)).filter(([, texto]) => !plus.includes(texto)).map(([clase, texto]) =>
      `<span class="chip${clase === "off2" ? " ok" : clase === "ojo" ? " ojo" : ""}">${texto}</span>`).join("")}</div>
    <p class="razon">${esc(p.razon)}</p>${plus.length ? `
    <p class="plus">＋ ${plus.join(" · ")}</p>` : ""}
    <span class="ver">Abrir en ${esc(comercioDe(f))} ${icono("fuera")}</span>
  </a>`;
}

function franja(picks) {
  const ps = ANALISIS.base.map(m => Fila.precio(m.f)).sort((a, b) => a - b);
  const lo = ps[0], hi = ps[Math.floor(0.95 * (ps.length - 1))], span = Math.max(1, hi - lo);
  const x = v => Math.min(97, Math.max(3, (v - lo) / span * 100)).toFixed(1);
  const marcas = picks.map((p, i) => `<span class="mk c-${colorDe(p.m.f)}" style="left:${x(Fila.precio(p.m.f))}%"
    title="${esc(p.rol)}: ${pesos(Fila.precio(p.m.f))}">${LETRAS[i]}</span>`).join("");
  return `<div class="franja"><h3>Dónde cae cada opción en el rango de precios</h3>
    <div class="pista"><span class="med" style="left:${x(ANALISIS.med)}%"></span>${marcas}</div>
    <div class="extremos"><span>${pesos(lo)} · el más barato</span><span>${pesos(hi)} · hasta acá llega el 95%</span></div></div>`;
}

function tablaPicks(picks) {
  const A = ANALISIS, med = A.med;
  const specs = picks.map(p => specsDe(Fila.nombre(p.m.f)));
  const claves = [...new Set(specs.flatMap(s => Object.keys(s)))];
  const precios = picks.map(p => Fila.precio(p.m.f)), minP = Math.min(...precios);
  const maxNiv = Math.max(...picks.map(p => p.m.niv));
  const bajo = picks.map(p => Math.round((1 - Fila.precio(p.m.f) / med) * 100)), maxBajo = Math.max(...bajo);
  const fila = (nombre, vals, mejor) => `<tr><th>${esc(nombre)}</th>${vals.map((v, i) =>
    `<td class="${mejor && mejor[i] ? "mejor" : ""}">${v}</td>`).join("")}</tr>`;
  let h = `<div class="scroll"><table><thead><tr><th>&nbsp;</th>${picks.map((p, i) =>
    `<th>${LETRAS[i]} · ${esc(p.rolCorto)}</th>`).join("")}</tr></thead><tbody>`;
  h += fila("Precio", picks.map(p => pesos(Fila.precio(p.m.f))), precios.map(v => v === minP));
  h += fila("Comercio", picks.map(p => esc(comercioDe(p.m.f))));
  h += fila("Marca", picks.map(p => `${esc(marcaDe(Fila.nombre(p.m.f)) || "—")} <span class="tenue">(${["sin reconocer", "conocida", "primera línea"][p.m.niv]})</span>`),
    picks.map(p => p.m.niv === maxNiv && maxNiv > 0));
  h += fila("Contra la mediana", bajo.map(x => x === 0 ? "igual" : `${Math.abs(x)}% ${x > 0 ? "menos" : "más"}`), bajo.map(x => x === maxBajo));
  h += fila("Movimiento", picks.map(p => {
    const f = p.m.f;
    return Fila.antes(f) > Fila.precio(f) ? `bajó ${Math.round((1 - Fila.precio(f) / Fila.antes(f)) * 100)}%`
         : Fila.lista(f) > Fila.precio(f) ? `${Math.round((1 - Fila.precio(f) / Fila.lista(f)) * 100)}% OFF publicado` : "—";
  }));
  const plus = picks.map(p => Buscador.plusDe(Fila.sellos(p.m.f))), maxPlus = Math.max(...plus.map(x => x.length));
  if (maxPlus > 0) h += fila("Plus", plus.map(x => x.join(" · ") || "—"), plus.map(x => x.length === maxPlus));
  claves.forEach(k => { h += fila(k, specs.map(s => esc(s[k] || "—"))); });
  return h + "</tbody></table></div>" + (maxPlus > 0
    ? `<p class="sub">«—» no es que no lo tenga: la fuente no lo informa (envío y cuotas por aviso solo los publican ComparaYa y sus comercios).</p>` : "");
}

/* Precio por tienda de cada opcion (js/analisis.js): el mismo modelo en cada comercio, con el porcentaje contra la mas
   barata y lo que se ahorra contra la mas cara. El orden es el de las opciones, nunca el de una comision. */
function seccionPrecioPorTienda(picks) {
  const h = { esc, pesos, enlace: (f, texto, etiqueta) =>
    `<a href="${hrefTienda(Fila.url(f))}" target="_blank" rel="${relTienda(Fila.url(f))}" aria-label="${esc(etiqueta)}">${texto}</a>${selloAfiliado(Fila.url(f))}` };
  return picks.filter(p => p.porTienda).map((p, i) => `<h3 class="pt-titulo">${LETRAS[i]} · ${esc(p.rolCorto)}: ${esc(Fila.nombre(p.m.f))}</h3>`
    + Analisis.tablaTiendasHtml(p.porTienda, { ...h, titulo: `${p.rolCorto}: ${Fila.nombre(p.m.f)}` })).join("");
}

/* --- Comparativa en el celular: una tarjeta grande por pantalla (js/carrusel.js, 14/11) ---
   Mismas opciones y mismos datos que la grilla: solo cambia como se muestran. */
function cardGrande(p, i, picks) {
  const f = p.m.f, t = IDX.tiendas[Fila.tienda(f)] || { nombre: Fila.tienda(f), color: "fh" }, ti = Titulo.de(Fila.nombre(f));
  const bajo = Fila.antes(f) > Fila.precio(f) ? Math.round((1 - Fila.precio(f) / Fila.antes(f)) * 100) : Fila.lista(f) > Fila.precio(f) ? Math.round((1 - Fila.precio(f) / Fila.lista(f)) * 100) : 0;
  const bajoMed = !bajo && ANALISIS.med > Fila.precio(f) ? Math.round((1 - Fila.precio(f) / ANALISIS.med) * 100) : 0;
  const pct = bajo || bajoMed, pctTxt = bajo ? (Fila.antes(f) > Fila.precio(f) ? "bajó en 30 días" : "OFF publicado") : "bajo la mediana";
  const corte = ti.titulo.indexOf(" "), marca = corte < 0 ? ti.titulo : ti.titulo.slice(0, corte), resto = corte < 0 ? "" : ti.titulo.slice(corte);
  const chips = (ti.chips.length ? ti.chips : Object.values(specsDe(Fila.nombre(f)))).slice(0, 4);
  const dif = i === 0 ? p.rol : Analisis.diferenciaTexto(Fila.precio(f), Fila.precio(picks[0].m.f), LETRAS[0], pesos);
  const antes = Fila.lista(f) && Fila.lista(f) > Fila.precio(f) ? `<s class="car-antes">${pesos(Fila.lista(f))}</s>` : "";
  const plus = Buscador.plusDe(Fila.sellos(f));
  const specs = Object.entries(specsDe(Fila.nombre(f)));
  const porTienda = p.porTienda ? Analisis.tablaTiendasHtml(p.porTienda, { esc, pesos, titulo: `${p.rolCorto}: ${Fila.nombre(f)}`,
    enlace: (g, texto, etiqueta) => `<a href="${hrefTienda(Fila.url(g))}" target="_blank" rel="${relTienda(Fila.url(g))}" aria-label="${esc(etiqueta)}">${texto}</a>` }) : "";
  return `<li class="car-card c-${t.color}${i === 0 ? " mejor" : ""}" data-car-card data-id="${esc(Fila.url(f))}" data-nombre="${esc(Fila.nombre(f).slice(0, 90))}" data-tienda="${esc(comercioDe(f))}"
      data-precio="${Fila.precio(f)}" data-url="${hrefTienda(Fila.url(f))}" tabindex="0" aria-label="${LETRAS[i]}: ${esc(p.rol)} de ${picks.length}">
    <p class="car-cinta"><b>${LETRAS[i]}</b> ${icono(p.ico)} ${esc(p.rol)}</p>
    <div class="car-fila1">
      ${pct ? `<p class="car-pct"><span class="sig">−</span><span class="num">${pct}</span><span class="por">%</span><small>${pctTxt}</small></p>` : `<p class="car-pct sin"></p>`}
      <div class="car-mini" aria-hidden="true">${Titulo.svg(ti.tipo, "ico")}</div>
    </div>
    <h3 class="car-tit"><span class="car-marca">${esc(marca)}</span>${esc(resto)}</h3>
    <div class="car-chips">${chipOjo(viejoDe(f))}${chips.map(c => `<span class="car-chip${Titulo.premium(c) ? " pr" : ""}">${Titulo.premium(c) ? "✦ " : ""}${esc(c)}</span>`).join("")}</div>
    <p class="car-precio"><span class="sig">$</span>${pesos(Fila.precio(f)).replace("$", "")}</p>
    <p class="car-sub">${antes}<span class="car-en">en <b class="car-tienda">${esc(comercioDe(f))}</b></span> ${selloAfiliado(Fila.url(f))}</p>
    <p class="car-dif">${esc(dif)}</p>
    <div class="car-botones">
      <button type="button" class="car-btn" data-car-seguir aria-pressed="false"><span data-car-corazon aria-hidden="true">♡</span> <span data-car-seguir-txt>Seguir</span></button>
      <button type="button" class="car-btn" data-car-ficha>↑ Ficha</button>
      <a class="car-btn car-abrir" href="${hrefTienda(Fila.url(f))}" target="_blank" rel="${relTienda(Fila.url(f))}">Abrir ${icono("fuera")}</a>
    </div>
    <div data-car-ficha-datos hidden>
      <h3>${esc(Fila.nombre(f))}</h3>
      <p class="car-razon">${esc(p.razon)}</p>${plus.length ? `<p class="plus">＋ ${plus.join(" · ")}</p>` : ""}
      ${specs.length ? `<dl class="car-specs">${specs.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>` : ""}
      ${porTienda}
    </div>
  </li>`;
}

function vistaComparativaCarrusel() {
  const A = ANALISIS, picks = A.picks;
  setTimeout(() => cargarCarrusel().then(C => { const c = document.querySelector("[data-car]"); if (c) C.armar(c, { esc, pesos }); }).catch(() => {}), 0);
  const nav = [["tarjetas", "Tarjetas"], ["diferencias", "Diferencias"], ["tiendas", "Tiendas"], ["seguidos", "Seguidos"]];
  return `<div class="panel car-panel" data-car data-seccion="tarjetas" role="region" aria-roledescription="carrusel" aria-label="Comparativa: ${esc(CONSULTA)}">
    <header class="car-cab">
      <div><p class="car-kicker">Comparativa</p><h2 class="car-h">${esc(CONSULTA)}</h2></div>
      <div class="car-estado"><span class="car-seg" data-car-seguidos aria-label="Productos que seguís">♡ 0</span> <span class="car-pos" data-car-pos aria-live="polite">1 / ${picks.length}</span></div>
    </header>
    <div class="car-vista" data-car-vista="tarjetas">
      <ol class="car-pista" data-car-pista tabindex="-1" aria-label="Opciones, deslizá hacia los costados">${picks.map((p, i) => cardGrande(p, i, picks)).join("")}</ol>
      <div class="car-puntos">${picks.map((p, i) => `<button type="button" class="car-punto" data-car-punto="${i}" aria-label="Ir a la opción ${LETRAS[i]}"></button>`).join("")}</div>
      <p class="car-ayuda">← deslizá · ↑ ficha · mantené = seguir</p>
    </div>
    <div class="car-vista car-largo" data-car-vista="diferencias" hidden>
      <div class="panel-head"><h2>${icono("chip")} En qué se diferencian</h2></div>${barraAcciones("comparativa")}${tablaPicks(picks)}${franja(picks)}</div>
    <div class="car-vista car-largo" data-car-vista="tiendas" hidden>
      <div class="panel-head"><h2>${icono("store")} Precio por tienda</h2></div>${seccionPrecioPorTienda(picks)}${seccionComercios()}</div>
    <div class="car-vista car-largo" data-car-vista="seguidos" hidden>
      <div class="panel-head"><h2>${icono("trofeo")} Seguidos</h2><p class="sub">Se guardan solo en este celular. No hay avisos de baja: el precio es el de cuando los seguiste.</p></div>
      <ul class="car-seg-lista" data-car-lista-seguidos></ul></div>
    <nav class="car-flota" aria-label="Secciones de la comparativa">${nav.map(([id, eti]) => `<button type="button" data-car-ir="${id}" aria-pressed="${id === "tarjetas"}">${eti}</button>`).join("")}</nav>
    <div class="car-aviso" data-car-aviso role="status" aria-live="polite"></div>
    <div class="car-ficha" data-car-hoja role="dialog" aria-modal="true" aria-label="Ficha de la opción" hidden>
      <div class="car-ficha-caja"><button type="button" class="car-cerrar" data-car-cerrar>Cerrar ✕</button><div data-car-ficha-cuerpo></div></div>
    </div>
  </div>`;
}

/* El comportamiento del carrusel no esta en index.html: se baja la primera vez que se muestra (no suma un script sincrono a la
   portada, que ya esta al borde del umbral de rendimiento de la CI). El service worker lo precarga. */
let CARRUSEL = null;
const cargarCarrusel = () => CARRUSEL || (CARRUSEL = typeof Carrusel !== "undefined" ? Promise.resolve(Carrusel)
  : new Promise((ok, no) => { const s = document.createElement("script"); s.src = "js/carrusel.js"; s.onload = () => ok(Carrusel); s.onerror = no; document.head.appendChild(s); }));
const esMovil = () => { try { return !!(matchMedia && matchMedia("(max-width: 820px), (max-height: 500px) and (max-width: 950px)").matches); } catch (e) { return false; } };

function vistaComparativaDin() {
  if (esMovil() && ANALISIS.picks.length) return vistaComparativaCarrusel();
  return vistaComparativaGrilla();
}

function vistaComparativaGrilla() {
  const A = ANALISIS;
  setTimeout(pintarTira, 0);
  return `<div class="panel"><div class="ultimas" id="ultimas">${tiraHtml(true)}</div>${bannerConsulta()}
    <div class="panel-head"><h2>${icono("balanza")} Comparativa: ${esc(CONSULTA)}</h2>
      <p class="sub">De ${A.total} avisos que coinciden, ${A.base.length} son comparables entre sí. Estas son las opciones que valen la pena y en qué se diferencian.</p></div>
    ${barraAcciones("comparativa")}
    <div class="dgrid">${A.picks.map(cardPick).join("")}</div>
    ${franja(A.picks)}
    <div class="panel-head" style="margin-top:26px"><h2>${icono("chip")} En qué se diferencian</h2>
      <p class="sub">Las especificaciones se leen del texto del aviso, así que algunas pueden faltar: abrí la ficha para confirmarlas.</p></div>
    ${tablaPicks(A.picks)}
    <div class="panel-head" style="margin-top:26px"><h2>${icono("store")} Precio por tienda</h2>
      <p class="sub">El mismo modelo en cada tienda, con cuánto más cuesta contra la más barata y la fecha de cada precio. Solo se comparan avisos del mismo modelo y la misma variante; varios avisos de una tienda cuentan como una.</p></div>
    ${seccionPrecioPorTienda(A.picks)}
    ${seccionComercios()}</div>`;
}

/* Donde conviene comprar: el ranking de comercios de la busqueda. Era la pestaña Tiendas; ahora cierra la Comparativa
   (el enlace viejo #tiendas sigue andando: js/arranque.js lo lleva hasta aca). */
function seccionComercios() {
  const A = ANALISIS, top = A.comercios.slice(0, 6), resto = A.comercios.length - top.length;
  const cards = top.map((c, i) => `<a class="dcard c-${c.color}${i === 0 ? " mejor" : ""}" style="--i:${i}" href="${hrefTienda(Fila.url(c.mejorItem.f))}" target="_blank" rel="${relTienda(Fila.url(c.mejorItem.f))}">
    <span class="rol"><b class="letra">${i + 1}</b> ${icono("store")} ${i === 0 ? "Más barata en primera línea" : "Comercio"}</span>
    <h3>${esc(c.nom)} ${selloAfiliado(Fila.url(c.mejorItem.f))}</h3>
    <div><span class="precio">${pesos(Fila.precio(c.mejorItem.f))}</span> ${selloOjo(viejoDe(c.mejorItem.f))}</div>
    <p class="razon">${c.conPrimera ? "Su opción de primera línea más barata" : "Sin marca de primera línea acá: su opción más barata"}: ${esc(Fila.nombre(c.mejorItem.f).slice(0, 80))}</p>
    <dl><dt>Avisos comparables</dt><dd>${c.n}</dd><dt>Precio típico</dt><dd>${pesos(c.med)}</dd>
      <dt>De primera línea</dt><dd>${Math.round(c.pctPrimera * 100)}%</dd><dt>Bajaron de precio</dt><dd>${c.bajas}</dd></dl>
    <span class="ver">Abrir ${icono("fuera")}</span></a>`).join("");
  return `<div class="panel-head" id="donde-comprar" style="margin-top:26px"><h2>${icono("store")} Dónde conviene comprar</h2>
      <p class="sub">Ranking de comercios con lo que realmente vende cada uno de esta búsqueda. Gana quien tiene la marca más confiable al menor precio; el precio típico y la cantidad de avisos muestran cuánto margen de elección da.${resto > 0 ? ` Hay ${resto} comercio${resto > 1 ? "s" : ""} más con menos opciones.` : ""}</p></div>
    <div class="dgrid">${cards}</div>`;
}

function vistaVeredictoDin() {
  const A = ANALISIS, mejor = A.picks[0], f = mejor.m.f;
  const barato = A.picks.find(p => p.clave === "barato"), alt = A.picks.find(p => p.clave === "alt");
  const x = Math.round((1 - Fila.precio(f) / A.med) * 100);
  const c0 = A.comercios[0], c1 = A.comercios[1];
  const items = [];

  items.push({ t: `Comprá ${Fila.nombre(f).slice(0, 72)}.`,
    d: `${mejor.razon} Sale ${pesos(Fila.precio(f))} en ${comercioDe(f)}${viejoDe(f) ? `, ${viejoDe(f)}: hoy no lo pudimos verificar` : ""}.` + (Fila.antes(f) > Fila.precio(f) ? ` Además bajó ${Math.round((1 - Fila.precio(f) / Fila.antes(f)) * 100)}% contra su precio más bajo de los 30 días anteriores.` : "") });
  if (barato) items.push({ t: "Si el precio es lo único que importa.",
    d: `${Fila.nombre(barato.m.f).slice(0, 72)} a ${pesos(Fila.precio(barato.m.f))}. ${barato.razon}` });
  if (alt) items.push({ t: "Una alternativa de otra marca.",
    d: `${Fila.nombre(alt.m.f).slice(0, 72)} a ${pesos(Fila.precio(alt.m.f))}. ${alt.razon}` });
  items.push({ t: "Dónde conviene comprar.",
    d: `${c0.nom} tiene la opción ${c0.conPrimera ? "de primera línea" : "de menor precio"} más barata: ${pesos(Fila.precio(c0.mejorItem.f))}.`
      + (c1 ? ` Le sigue ${c1.nom} con ${pesos(Fila.precio(c1.mejorItem.f))}, ${Math.round((Fila.precio(c1.mejorItem.f) / Fila.precio(c0.mejorItem.f) - 1) * 100)}% más.` : "")
      + ` Hay ${A.comercios.length} comercio${A.comercios.length > 1 ? "s" : ""} con opciones comparables.` });

  const descartar = [];
  if (A.excl.raros) descartar.push(`${A.excl.raros} avisos cuestan menos del 45% de lo habitual y no son de una marca que reconozcamos: suelen ser otro producto, un accesorio o una variante inferior.`);
  if (A.excl.caros) descartar.push(`${A.excl.caros} avisos cuestan más del triple de lo habitual: casi siempre son equipos completos que solo mencionan el componente en el nombre.`);
  if (A.excl.similares) descartar.push(`${A.excl.similares} avisos dicen «simil» o «similar»: no son lo que buscaste, por más parecido que sea.`);
  const caras = A.primeras.map(m => Fila.precio(m.f));
  if (caras.length > 1) {
    const sobre = Math.round((Math.max(...caras) / Fila.precio(f) - 1) * 100);
    if (sobre >= 25) descartar.push(`Entre las marcas de primera línea, la más cara cuesta ${sobre}% más que la mejor compra: antes de pagar esa diferencia, fijate si trae mejores especificaciones.`);
  }
  if (descartar.length) items.push({ t: "Lo que descartaría.", d: descartar.join(" ") });
  items.push({ t: "Lo que esta lectura no sabe.",
    d: "Sale del nombre y el precio de cada aviso. No ve garantía, reseñas ni especificaciones finas, y las especificaciones las lee del texto. Sirve para decidir a quién mirar primero, no para cerrar la compra sin abrir la ficha." });

  const tiles = [
    { k: "Mejor compra", v: pesos(Fila.precio(f)), d: comercioDe(f) + (viejoDe(f) ? ` · ${viejoDe(f)}` : ""), ok: true },
    { k: "Mediana de la búsqueda", v: pesos(A.med), d: `${A.base.length} avisos comparables` },
    { k: "Contra la mediana", v: `${x >= 0 ? "−" : "+"}${Math.abs(x)}%`, d: "la mejor compra frente a lo típico", ok: x > 0 },
    { k: "Comercios", v: String(A.comercios.length), d: "con opciones comparables" },
  ];
  return `<div class="panel">${bannerConsulta()}
    <div class="panel-head"><h2>${icono("trofeo")} Veredicto: ${esc(CONSULTA)}</h2>
      <p class="sub">Escrito a partir de los resultados de tu búsqueda, con los precios de hoy.</p></div>
    ${barraAcciones("veredicto")}
    <div class="tiles">${tiles.map((t, i) => `<div class="tile${t.ok ? " ok" : ""}" style="--i:${i}">
      <div class="k">${esc(t.k)}</div><div class="v">${t.v}</div><div class="d">${esc(t.d)}</div></div>`).join("")}</div>
    ${items.map((v, i) => `<div class="ver-item" style="--i:${i}"><b>${esc(v.t)}</b><p>${esc(v.d)}</p></div>`).join("")}
    <p class="mas-reciente"><button class="acc" data-ir-vista="tiendas">${icono("store")} Ver dónde conviene comprar y el precio por tienda</button></p></div>`;
}

function vistaDinamica(id) {
  return id === "comparativa" ? vistaComparativaDin() : vistaVeredictoDin();
}

/* --- La busqueda va a la URL ---------------------------------------------
   ?q= guarda la consulta activa y el hash la pestaña: un link copiado
   reproduce la vista. replaceState para no llenar el historial al tipear. */
const TITULO_SITIO = document.title;
function sincronizarUrl() {
  // El titulo dice lo que se busca: es lo que muestran la pestaña, el historial y un link compartido.
  const titulo = CONSULTA.trim() ? `${CONSULTA.trim()}: precios en Argentina | La Pichincha` : TITULO_SITIO;
  if (document.title !== titulo) document.title = titulo;
  const destino = Pagina.armarUrl(location.pathname, CONSULTA, location.hash.slice(1));
  if (destino === location.pathname + location.search + location.hash) return;
  try { history.replaceState(history.state, "", destino); } catch (e) { /* Safari limita las llamadas */ }
}

/* El link de lo que estas mirando: en Buscar vale lo que esta escrito. */
function enlaceActual() {
  const q = CONSULTA || ($("#q") || {}).value || "";
  return location.origin + Pagina.armarUrl(location.pathname, q, location.hash.slice(1));
}
