const PAGE = 40;
let items = [];
let shown = PAGE;
let onlyFavs = false;
let favs = new Set();
try { favs = new Set(JSON.parse(localStorage.getItem("favs") || "[]")); } catch (e) {}

const $ = s => document.querySelector(s);
const grid = $("#grid"), q = $("#q"), src = $("#src");
const favBtn = $("#favBtn"), more = $("#more"), status = $("#status");

function saveFavs() {
  try { localStorage.setItem("favs", JSON.stringify([...favs])); } catch (e) {}
}

function fmt(d) {
  return new Date(d).toLocaleDateString("it-IT", { day: "numeric", month: "short", year: "numeric" });
}

function filtered() {
  const t = q.value.trim().toLowerCase();
  return items.filter(i =>
    (!src.value || i.source === src.value) &&
    (!onlyFavs || favs.has(i.id)) &&
    (!t || (i.title + " " + i.summary + " " + i.source + " " + (i.tags || []).join(" ")).toLowerCase().includes(t))
  );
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

q.addEventListener("input", reset);
src.addEventListener("change", reset);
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
    [...new Set(items.map(i => i.source))].sort().forEach(n => {
      const o = document.createElement("option");
      o.value = n;
      o.textContent = n;
      src.append(o);
    });
    render();
  })
  .catch(() => { status.textContent = "Impossibile caricare i dati."; });

if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js");
