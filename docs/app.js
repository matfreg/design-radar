const PAGE = 40;
let items = [];
let shown = PAGE;
let onlyFavs = false;
let favs = new Set();
try { favs = new Set(JSON.parse(localStorage.getItem("favs") || "[]")); } catch (e) {}

const $ = s => document.querySelector(s);
const grid = $("#grid"), q = $("#q"), src = $("#src"), std = $("#std");
const favBtn = $("#favBtn"), more = $("#more"), status = $("#status");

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
favBtn.addEventListener("click", () => {
  onlyFavs = !onlyFavs;
  favBtn.classList.toggle("on", onlyFavs);
  reset();
});
more.addEventListener("click", () => { shown += PAGE; render(); });

fetch("data/items.json", { cache: "no-cache" })
  .then(r => r.json())
  .then(data => {
    items = data;
    [...new Set(items.map(i => i.source))].sort().forEach(n => addOption(src, n, n));
    addOption(std, "__any", "★ Solo studi seguiti");
    [...new Set(items.flatMap(i => i.studios || []))].sort().forEach(n => addOption(std, n, n));
    render();
  })
  .catch(() => { status.textContent = "Impossibile caricare i dati."; });

if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
