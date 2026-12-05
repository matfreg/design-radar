const PAGE = 40;
let items = [];
let studios = [];
let srcMeta = [];
let shown = PAGE;
let onlyFavs = false;
let relOnly = true;
let view = "feed";
let favs = new Set();
try { favs = new Set(JSON.parse(localStorage.getItem("favs") || "[]")); } catch (e) {}

const $ = s => document.querySelector(s);
const grid = $("#grid"), more = $("#more"), status = $("#status");
const q = $("#q"), cat = $("#cat"), cty = $("#cty"), src = $("#src"), std = $("#std");
const relBtn = $("#relBtn"), favBtn = $("#favBtn");
const eq = $("#eq"), ecat = $("#ecat"), ecty = $("#ecty"), ekind = $("#ekind");
const ctlFeed = $("#ctlFeed"), ctlEnt = $("#ctlEnt");
const tabs = { feed: $("#tabFeed"), studi: $("#tabStudi"), riviste: $("#tabRiviste"), scoperte: $("#tabScoperte") };
const views = { feed: $("#feedView"), studi: $("#studiView"), riviste: $("#rivView"), scoperte: $("#discView") };
const ORIGIN = { studi: "lista", riviste: "fonte", scoperte: "scoperta" };
const MODES = { feed: "feed RSS", sitemap: "sitemap", pagina: "pagina del sito", nessuno: "non monitorabile" };
const KINDS = { studio: "Studio", designer: "Designer", rivista: "Rivista" };
const TOPICS = {
  graphic: "Graphic design", type: "Type design", typography: "Typography", editorial: "Editorial design",
  branding: "Branding", uxui: "UX/UI", exhibition: "Exhibition design", adv: "Adv & communication", motion: "Motion design"
};
const ent = new Map();

function saveFavs() {
  try { localStorage.setItem("favs", JSON.stringify([...favs])); } catch (e) {}
}

function fmt(d) {
  if (!d || d.startsWith("2000-01-01")) return "senza data";
  return new Date(d).toLocaleDateString("it-IT", { day: "numeric", month: "short", year: "numeric" });
}

function fillSelect(sel, first, entries) {
  sel.replaceChildren();
  [["", first], ...entries].forEach(([v, l]) => {
    const o = document.createElement("option");
    o.value = v;
    o.textContent = l;
    sel.append(o);
  });
}

function buildEntities() {
  ent.clear();
  srcMeta.forEach(s => {
    let site = "";
    try { site = new URL(s.feed).origin; } catch (e) {}
    ent.set(s.name, { name: s.name, kind: "rivista", origin: "fonte", url: site, country: s.country || "", declared: s.topics || [], counts: {}, n: 0, latest: null });
  });
  studios.forEach(s => {
    ent.set(s.name, { ...s, kind: s.kind || "studio", origin: s.origin || "lista", declared: s.topics || [], counts: {}, n: 0, latest: null });
  });
  items.forEach(i => {
    const names = new Set(i.studios || []);
    names.add(i.source);
    names.forEach(n => {
      const e = ent.get(n);
      if (!e) return;
      e.n++;
      if (!e.latest) e.latest = i;
      (i.topics || []).forEach(t => { e.counts[t] = (e.counts[t] || 0) + 1; });
    });
    i._c = [...names].map(n => (ent.get(n) || {}).country).filter(Boolean);
  });
  ent.forEach(e => {
    const th = Math.max(2, Math.round(e.n * 0.1));
    const derived = Object.entries(e.counts).filter(([, c]) => c >= th).map(([t]) => t);
    e.topics = [...new Set([...e.declared, ...derived])];
  });
}

function relevant(i) {
  return (i.topics || []).length > 0 || ["studio", "graphic", "rivista"].includes(i.source_type) || (i.studios || []).length > 0;
}

function filtered() {
  const t = q.value.trim().toLowerCase();
  return items.filter(i => {
    const st = i.studios || [];
    if (relOnly && !relevant(i)) return false;
    if (cat.value && !(i.topics || []).includes(cat.value)) return false;
    if (cty.value && !(i._c || []).includes(cty.value)) return false;
    if (src.value && i.source !== src.value) return false;
    if (std.value === "__any" && !st.length) return false;
    if (std.value && std.value !== "__any" && !st.includes(std.value)) return false;
    if (onlyFavs && !favs.has(i.id)) return false;
    if (!t) return true;
    return (i.title + " " + i.summary + " " + i.source + " " + st.join(" ")).toLowerCase().includes(t);
  });
}

function badge(text, extra) {
  const b = document.createElement("span");
  b.className = "badge" + (extra ? " " + extra : "");
  b.textContent = text;
  return b;
}

function line(text, cls) {
  const d = document.createElement("div");
  d.className = cls;
  d.textContent = text;
  return d;
}

function card(i) {
  const el = document.createElement("article");
  el.className = "card";
  const safe = /^https?:\/\//.test(i.link || "");

  if (i.image && /^https?:\/\//.test(i.image)) {
    const im = document.createElement("img");
    im.loading = "lazy";
    im.alt = "";
    im.src = i.image;
    im.onerror = () => im.remove();
    el.append(im);
  }

  const body = document.createElement("div");
  body.className = "body";

  const meta = document.createElement("div");
  meta.className = "meta";
  const s = document.createElement("span");
  s.textContent = i.source;
  const d = document.createElement("span");
  d.textContent = fmt(i.date);
  meta.append(s, d);

  const h = document.createElement("h2");
  const a = document.createElement("a");
  a.textContent = i.title;
  if (safe) { a.href = i.link; a.target = "_blank"; a.rel = "noopener"; }
  h.append(a);
  body.append(meta, h);

  const tags = [...(i.studios || []).map(n => badge("★ " + n)), ...(i.topics || []).map(t => badge(TOPICS[t] || t, "cat"))];
  if (tags.length) {
    const box = document.createElement("div");
    box.className = "studios";
    box.append(...tags);
    body.append(box);
  }

  if (i.summary) {
    const p = document.createElement("p");
    p.textContent = i.summary;
    body.append(p);
  }

  const b = document.createElement("button");
  b.className = "fav";
  b.textContent = favs.has(i.id) ? "♥ Salvato" : "♡ Salva";
  b.onclick = () => {
    favs.has(i.id) ? favs.delete(i.id) : favs.add(i.id);
    saveFavs();
    onlyFavs ? render() : (b.textContent = favs.has(i.id) ? "♥ Salvato" : "♡ Salva");
  };
  body.append(b);
  el.append(body);
  return el;
}

function render() {
  const list = filtered();
  grid.replaceChildren(...list.slice(0, shown).map(card));
  more.hidden = list.length <= shown;
  status.textContent = list.length ? list.length + " progetti" : "Nessun risultato";
}

function entityCard(e) {
  const el = document.createElement("article");
  el.className = "card";
  const body = document.createElement("div");
  body.className = "body";

  const h = document.createElement("h2");
  h.textContent = e.name;
  body.append(h);

  const place = [e.city, e.country].filter(Boolean).join(", ");
  const sub = [KINDS[e.kind] || "", place].filter(Boolean).join(" · ");
  if (sub) body.append(line(sub, "muted"));

  const meta = document.createElement("div");
  meta.className = "meta";
  const left = document.createElement("span");
  left.textContent = e.n + (e.kind === "rivista" ? " articoli" : " progetti");
  const right = document.createElement("span");
  right.textContent = e.origin === "fonte" ? "" : (e.url ? (MODES[e.mode] || "") : "sito da inserire");
  meta.append(left, right);
  body.append(meta);

  if ((e.topics || []).length) {
    const box = document.createElement("div");
    box.className = "studios";
    box.append(...e.topics.map(t => badge(TOPICS[t] || t, "cat")));
    body.append(box);
  }

  if (e.note) {
    const p = document.createElement("p");
    p.textContent = e.note;
    body.append(p);
  }

  if (e.origin !== "fonte" && e.url && e.status !== 200 && e.status !== undefined && e.status !== null) {
    const w = document.createElement("p");
    w.className = "warn";
    w.textContent = "Sito non raggiungibile dal monitoraggio (" + e.status + ")";
    body.append(w);
  }

  if (e.url && e.complete === false && e.pending > 0) {
    body.append(line("Catalogazione in corso: restano " + e.pending + " pagine", "muted"));
  }

  if (e.latest) {
    const p = document.createElement("p");
    const a = document.createElement("a");
    a.textContent = "Ultimo: " + e.latest.title;
    if (/^https?:\/\//.test(e.latest.link || "")) { a.href = e.latest.link; a.target = "_blank"; a.rel = "noopener"; }
    p.append(a);
    body.append(p);
  }

  if (e.found) {
    body.append(line("Scoperto il " + new Date(e.found).toLocaleDateString("it-IT", { day: "numeric", month: "short", year: "numeric" }), "muted"));
  }

  const row = document.createElement("div");
  row.className = "row";
  if (/^https?:\/\//.test(e.url || "")) {
    const a = document.createElement("a");
    a.textContent = "Apri sito ↗";
    a.href = e.url;
    a.target = "_blank";
    a.rel = "noopener";
    row.append(a);
  }
  if (e.n > 0) {
    const b = document.createElement("button");
    b.textContent = "Vedi progetti";
    b.onclick = () => {
      src.value = "";
      std.value = "";
      (e.origin === "fonte" ? src : std).value = e.name;
      relOnly = false;
      relBtn.classList.remove("on");
      showView("feed");
    };
    row.append(b);
  }
  body.append(row);
  el.append(body);
  return el;
}

function renderEntities() {
  const origin = ORIGIN[view];
  const t = eq.value.trim().toLowerCase();
  const list = [...ent.values()].filter(e => {
    if (e.origin !== origin) return false;
    if (ecat.value && !(e.topics || []).includes(ecat.value)) return false;
    if (ecty.value && e.country !== ecty.value) return false;
    if (view === "scoperte" && ekind.value && e.kind !== ekind.value) return false;
    if (t && !((e.name + " " + (e.city || "") + " " + (e.note || "")).toLowerCase().includes(t))) return false;
    return true;
  });
  list.sort(origin === "scoperta"
    ? (a, b) => (b.found || "").localeCompare(a.found || "") || a.name.localeCompare(b.name)
    : (a, b) => (b.n - a.n) || a.name.localeCompare(b.name));
  if (!list.length) {
    const d = line(view === "scoperte" ? "Nessuno studio scoperto con questi filtri. La ricerca parte ogni lunedì, oppure puoi lanciarla da Actions." : "Nessun risultato.", "empty");
    views[view].replaceChildren(d);
  } else {
    views[view].replaceChildren(...list.map(entityCard));
  }
}

function showView(v) {
  view = v;
  Object.keys(views).forEach(k => {
    views[k].hidden = k !== v;
    tabs[k].classList.toggle("on", k === v);
  });
  ctlFeed.hidden = v !== "feed";
  ctlEnt.hidden = v === "feed";
  ekind.hidden = v !== "scoperte";
  v === "feed" ? reset() : renderEntities();
  window.scrollTo(0, 0);
}

function reset() { shown = PAGE; render(); }

q.addEventListener("input", reset);
[cat, cty, src, std].forEach(s => s.addEventListener("change", reset));
[eq].forEach(s => s.addEventListener("input", renderEntities));
[ecat, ecty, ekind].forEach(s => s.addEventListener("change", renderEntities));
Object.keys(tabs).forEach(k => tabs[k].addEventListener("click", () => showView(k)));
relBtn.addEventListener("click", () => {
  relOnly = !relOnly;
  relBtn.classList.toggle("on", relOnly);
  reset();
});
favBtn.addEventListener("click", () => {
  onlyFavs = !onlyFavs;
  favBtn.classList.toggle("on", onlyFavs);
  reset();
});
more.addEventListener("click", () => { shown += PAGE; render(); });

const getJson = u => fetch(u, { cache: "no-cache" }).then(r => r.json());

Promise.all([
  getJson("data/items.json"),
  getJson("data/studios.json").catch(() => []),
  getJson("data/sources.json").catch(() => [])
]).then(([data, st, sm]) => {
  items = data;
  studios = st;
  srcMeta = sm;
  buildEntities();

  const topicOpts = Object.entries(TOPICS);
  const countries = [...new Set([...ent.values()].map(e => e.country).filter(Boolean))].sort((a, b) => a.localeCompare(b)).map(c => [c, c]);
  fillSelect(cat, "Tutte le categorie", topicOpts);
  fillSelect(ecat, "Tutte le categorie", topicOpts);
  fillSelect(cty, "Tutti i paesi", countries);
  fillSelect(ecty, "Tutti i paesi", countries);
  const sources = [...new Set(items.map(i => i.source))].sort().map(n => [n, n]);
  fillSelect(src, "Tutte le fonti", sources);
  const stud = [...new Set(items.flatMap(i => i.studios || []))].sort().map(n => [n, n]);
  fillSelect(std, "Tutti gli studi", [["__any", "★ Solo studi seguiti"], ...stud]);
  render();
}).catch(() => { status.textContent = "Impossibile caricare i dati."; });

if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
