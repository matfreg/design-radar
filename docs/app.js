const PAGE = 40;
let items = [];
let studios = [];
let shown = PAGE;
let onlyFavs = false;
let relOnly = true;
let favs = new Set();
try { favs = new Set(JSON.parse(localStorage.getItem("favs") || "[]")); } catch (e) {}

const $ = s => document.querySelector(s);
const grid = $("#grid"), q = $("#q"), cat = $("#cat"), src = $("#src"), std = $("#std");
const favBtn = $("#favBtn"), relBtn = $("#relBtn"), more = $("#more"), status = $("#status");
const controls = document.querySelector(".controls");
const tabs = { feed: $("#tabFeed"), studi: $("#tabStudi"), scoperte: $("#tabScoperte") };
const views = { feed: $("#feedView"), studi: $("#studiView"), scoperte: $("#discView") };
const MODES = { feed: "feed RSS", sitemap: "sitemap", pagina: "pagina del sito", nessuno: "non monitorabile" };
const TOPICS = {
  graphic: "Graphic design", branding: "Branding", editorial: "Editorial", print: "Print",
  uxui: "UX/UI", exhibition: "Exhibition", comunicazione: "Comunicazione"
};

function saveFavs() {
  try { localStorage.setItem("favs", JSON.stringify([...favs])); } catch (e) {}
}

function fmt(d) {
  if (!d || d.startsWith("2000-01-01")) return "senza data";
  return new Date(d).toLocaleDateString("it-IT", { day: "numeric", month: "short", year: "numeric" });
}

function relevant(i) {
  return (i.topics || []).length > 0 || i.source_type === "studio" || i.source_type === "graphic" || (i.studios || []).length > 0;
}

function filtered() {
  const t = q.value.trim().toLowerCase();
  return items.filter(i => {
    const st = i.studios || [];
    if (relOnly && !relevant(i)) return false;
    if (cat.value && !(i.topics || []).includes(cat.value)) return false;
    if (src.value && i.source !== src.value) return false;
    if (std.value === "__any" && !st.length) return false;
    if (std.value && std.value !== "__any" && !st.includes(std.value)) return false;
    if (onlyFavs && !favs.has(i.id)) return false;
    if (!t) return true;
    const hay = (i.title + " " + i.summary + " " + i.source + " " + st.join(" ")).toLowerCase();
    return hay.includes(t);
  });
}

function badge(text, extra) {
  const b = document.createElement("span");
  b.className = "badge" + (extra ? " " + extra : "");
  b.textContent = text;
  return b;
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

function studioCard(s, disc) {
  const mine = items.filter(i => (i.studios || []).includes(s.name));
  const el = document.createElement("article");
  el.className = "card";
  const body = document.createElement("div");
  body.className = "body";

  const h = document.createElement("h2");
  h.textContent = s.name;
  body.append(h);

  if (disc && s.city) {
    const c = document.createElement("div");
    c.className = "muted";
    c.textContent = s.city;
    body.append(c);
  }

  const meta = document.createElement("div");
  meta.className = "meta";
  const left = document.createElement("span");
  left.textContent = mine.length + (mine.length === 1 ? " progetto" : " progetti");
  const right = document.createElement("span");
  right.textContent = s.url ? (MODES[s.mode] || "") : "sito da inserire";
  meta.append(left, right);
  body.append(meta);

  if (disc && (s.focus || []).length) {
    const box = document.createElement("div");
    box.className = "studios";
    box.append(...s.focus.map(t => badge(TOPICS[t] || t, "cat")));
    body.append(box);
  }

  if (disc && s.note) {
    const p = document.createElement("p");
    p.textContent = s.note;
    body.append(p);
  }

  if (s.url && s.status !== 200) {
    const w = document.createElement("p");
    w.className = "warn";
    w.textContent = "Sito non raggiungibile dal monitoraggio (" + (s.status || "errore") + ")";
    body.append(w);
  }

  if (s.url && s.complete === false && s.pending > 0) {
    const p = document.createElement("div");
    p.className = "muted";
    p.textContent = "Catalogazione in corso: restano " + s.pending + " pagine";
    body.append(p);
  }

  if (mine.length) {
    const p = document.createElement("p");
    const a = document.createElement("a");
    a.textContent = "Ultimo: " + mine[0].title;
    if (/^https?:\/\//.test(mine[0].link || "")) { a.href = mine[0].link; a.target = "_blank"; a.rel = "noopener"; }
    p.append(a);
    body.append(p);
  }

  if (disc && s.found) {
    const f = document.createElement("div");
    f.className = "muted";
    f.textContent = "Scoperto il " + new Date(s.found).toLocaleDateString("it-IT", { day: "numeric", month: "short", year: "numeric" });
    body.append(f);
  }

  const row = document.createElement("div");
  row.className = "row";
  if (/^https?:\/\//.test(s.url || "")) {
    const a = document.createElement("a");
    a.textContent = "Apri sito ↗";
    a.href = s.url;
    a.target = "_blank";
    a.rel = "noopener";
    row.append(a);
  }
  if (mine.length) {
    const b = document.createElement("button");
    b.textContent = "Vedi progetti";
    b.onclick = () => { std.value = s.name; showView("feed"); };
    row.append(b);
  }
  body.append(row);

  el.append(body);
  return el;
}

function renderStudios() {
  const count = s => items.filter(i => (i.studios || []).includes(s.name)).length;
  const lista = studios.filter(s => s.origin !== "scoperta")
    .sort((a, b) => (count(b) - count(a)) || a.name.localeCompare(b.name));
  const scop = studios.filter(s => s.origin === "scoperta")
    .sort((a, b) => (b.found || "").localeCompare(a.found || "") || a.name.localeCompare(b.name));
  views.studi.replaceChildren(...lista.map(s => studioCard(s, false)));
  if (scop.length) {
    views.scoperte.replaceChildren(...scop.map(s => studioCard(s, true)));
  } else {
    const e = document.createElement("div");
    e.className = "empty";
    e.textContent = "Nessuno studio scoperto ancora. La ricerca parte ogni lunedì, oppure puoi lanciarla da Actions.";
    views.scoperte.replaceChildren(e);
  }
}

function showView(v) {
  Object.keys(views).forEach(k => {
    views[k].hidden = k !== v;
    tabs[k].classList.toggle("on", k === v);
  });
  controls.hidden = v !== "feed";
  v === "feed" ? reset() : renderStudios();
  window.scrollTo(0, 0);
}

function reset() { shown = PAGE; render(); }

function addOption(select, value, label) {
  const o = document.createElement("option");
  o.value = value;
  o.textContent = label;
  select.append(o);
}

q.addEventListener("input", reset);
cat.addEventListener("change", reset);
src.addEventListener("change", reset);
std.addEventListener("change", reset);
tabs.feed.addEventListener("click", () => showView("feed"));
tabs.studi.addEventListener("click", () => showView("studi"));
tabs.scoperte.addEventListener("click", () => showView("scoperte"));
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

Promise.all([getJson("data/items.json"), getJson("data/studios.json").catch(() => [])])
  .then(([data, st]) => {
    items = data;
    studios = st;
    [...new Set(items.map(i => i.source))].sort().forEach(n => addOption(src, n, n));
    addOption(std, "__any", "★ Solo studi seguiti");
    [...new Set(items.flatMap(i => i.studios || []))].sort().forEach(n => addOption(std, n, n));
    render();
  })
  .catch(() => { status.textContent = "Impossibile caricare i dati."; });

if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
