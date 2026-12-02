const PAGE = 40;
let items = [];
let studios = [];
let shown = PAGE;
let onlyFavs = false;
let favs = new Set();
try { favs = new Set(JSON.parse(localStorage.getItem("favs") || "[]")); } catch (e) {}

const $ = s => document.querySelector(s);
const grid = $("#grid"), q = $("#q"), src = $("#src"), std = $("#std");
const favBtn = $("#favBtn"), more = $("#more"), status = $("#status");
const tabFeed = $("#tabFeed"), tabStudi = $("#tabStudi");
const feedView = $("#feedView"), studiView = $("#studiView"), controls = document.querySelector(".controls");
const MODES = { feed: "feed RSS", sitemap: "sitemap", pagina: "pagina del sito", nessuno: "non monitorabile" };

function saveFavs() {
  try { localStorage.setItem("favs", JSON.stringify([...favs])); } catch (e) {}
}

function fmt(d) {
  return new Date(d).toLocaleDateString("it-IT", { day: "numeric", month: "short", year: "numeric" });
}

function filtered() {
  const t = q.value.trim().toLowerCase();
  return items.filter(i => {
    const st = i.studios || [];
    if (src.value && i.source !== src.value) return false;
    if (std.value === "__any" && !st.length) return false;
    if (std.value && std.value !== "__any" && !st.includes(std.value)) return false;
    if (onlyFavs && !favs.has(i.id)) return false;
    if (!t) return true;
    const hay = (i.title + " " + i.summary + " " + i.source + " " + st.join(" ") + " " + (i.tags || []).join(" ")).toLowerCase();
    return hay.includes(t);
  });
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

  if ((i.studios || []).length) {
    const st = document.createElement("div");
    st.className = "studios";
    i.studios.forEach(n => {
      const b = document.createElement("span");
      b.className = "badge";
      b.textContent = "★ " + n;
      st.append(b);
    });
    body.append(st);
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

function studioCard(s) {
  const mine = items.filter(i => (i.studios || []).includes(s.name));
  const el = document.createElement("article");
  el.className = "card";
  const body = document.createElement("div");
  body.className = "body";

  const h = document.createElement("h2");
  h.textContent = s.name;
  body.append(h);

  const meta = document.createElement("div");
  meta.className = "meta";
  const left = document.createElement("span");
  left.textContent = mine.length + (mine.length === 1 ? " progetto" : " progetti");
  const right = document.createElement("span");
  right.textContent = s.url ? (MODES[s.mode] || "") : "sito da inserire";
  meta.append(left, right);
  body.append(meta);

  if (s.url && s.status !== 200) {
    const w = document.createElement("p");
    w.className = "warn";
    w.textContent = "Sito non raggiungibile dal monitoraggio (" + (s.status || "errore") + ")";
    body.append(w);
  }

  if (mine.length) {
    const p = document.createElement("p");
    const a = document.createElement("a");
    a.textContent = "Ultimo: " + mine[0].title;
    if (/^https?:\/\//.test(mine[0].link || "")) { a.href = mine[0].link; a.target = "_blank"; a.rel = "noopener"; }
    p.append(a);
    body.append(p);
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
  const list = [...studios].sort((a, b) => (count(b) - count(a)) || a.name.localeCompare(b.name));
  studiView.replaceChildren(...list.map(studioCard));
}

function showView(v) {
  const feed = v === "feed";
  feedView.hidden = !feed;
  controls.hidden = !feed;
  studiView.hidden = feed;
  tabFeed.classList.toggle("on", feed);
  tabStudi.classList.toggle("on", !feed);
  feed ? reset() : renderStudios();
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
src.addEventListener("change", reset);
std.addEventListener("change", reset);
tabFeed.addEventListener("click", () => showView("feed"));
tabStudi.addEventListener("click", () => showView("studi"));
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
