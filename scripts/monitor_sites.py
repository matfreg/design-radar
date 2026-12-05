import json, hashlib, re, html, gzip, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, urljoin, urldefrag
import xml.etree.ElementTree as ET
import feedparser
import requests
from topics import classify, TOPICS_VERSION

ROOT = Path(__file__).resolve().parent.parent
WATCH = ROOT / "watchlist.json"
META = ROOT / "watchlist_meta.json"
DISC = ROOT / "data" / "discovered.json"
ITEMS = ROOT / "data" / "items.json"
NEW = ROOT / "data" / "new_items.json"
STATE = ROOT / "data" / "site_state.json"
STUDIOS = ROOT / "data" / "studios.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DesignRadar/1.0; personal use)"}
MAX_PER_STUDIO = 40
MAX_TOTAL = 250
MAX_KNOWN = 8000
MAX_OTHER = 3000
MAG_FIRST = 20
MAX_RUN_SECONDS = 40 * 60
MAX_STUDIO_SECONDS = 150
UNDATED = "2000-01-01T00:00:00+00:00"

INCLUDE = re.compile(
    r"/(work|works|projects?|cases?|case-stud(?:y|ies)|portfolio|progett[io]|lavor[io]|stories|story|selected-work)/[^/]+",
    re.I)
EXCLUDE = re.compile(
    r"/(about|contact|contacts|careers?|jobs|privacy|cookies?|terms|legal|tags?|category|categories|page|search|login|cart|shop|press|team|people|info|imprint|impressum|author|feed)(/|$)|/wp-[a-z]+|\.(jpg|jpeg|png|gif|svg|webp|pdf|css|js|xml|zip|mp4)$",
    re.I)


def load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def get(url):
    try:
        return requests.get(url, headers=HEADERS, timeout=(8, 15))
    except Exception:
        return None


def host(u):
    return urlparse(u).netloc.lower().replace("www.", "")


def h10(u):
    return hashlib.sha1(u.encode()).hexdigest()[:10]


def item_id(u):
    return hashlib.sha1(u.encode()).hexdigest()[:16]


def parse_date(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    except Exception:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.astimezone(timezone.utc).isoformat()


def feed_from_home(text, base):
    tags = re.findall(r'<link[^>]+type=["\']application/(?:rss|atom)\+xml["\'][^>]*>', text, re.I)
    for tag in tags:
        m = re.search(r'href=(["\'])(.*?)\1', tag)
        if not m:
            continue
        u = urljoin(base, html.unescape(m.group(2)))
        if "comment" in u.lower():
            continue
        r = get(u)
        if not r or r.status_code != 200:
            continue
        p = feedparser.parse(r.content)
        if p.entries:
            out = []
            for e in p.entries:
                if e.get("link"):
                    t = e.get("published_parsed") or e.get("updated_parsed")
                    d = datetime(*t[:6], tzinfo=timezone.utc).isoformat() if t else None
                    out.append((e["link"], d))
            return out
    return []


def sitemap_urls(origin):
    candidates = [origin + "sitemap.xml", origin + "sitemap_index.xml", origin + "wp-sitemap.xml"]
    robots = get(origin + "robots.txt")
    if robots and robots.status_code == 200:
        for line in robots.text.splitlines():
            if line.lower().startswith("sitemap:"):
                candidates.insert(0, line.split(":", 1)[1].strip())
    seen = set()
    out = []

    def parse(u, depth):
        if u in seen or len(seen) > 15 or len(out) > 5000:
            return
        seen.add(u)
        r = get(u)
        if not r or r.status_code != 200:
            return
        data = r.content
        if u.endswith(".gz") or data[:2] == b"\x1f\x8b":
            try:
                data = gzip.decompress(data)
            except Exception:
                pass
        try:
            root_el = ET.fromstring(data)
        except Exception:
            return
        for child in root_el:
            ctag = child.tag.split("}")[-1]
            loc, lm = None, None
            for sub in child:
                stag = sub.tag.split("}")[-1]
                if stag == "loc":
                    loc = (sub.text or "").strip()
                elif stag == "lastmod":
                    lm = parse_date(sub.text or "")
            if not loc:
                continue
            if ctag == "sitemap" and depth < 2:
                parse(loc, depth + 1)
            elif ctag == "url":
                out.append((loc, lm))

    for c in candidates:
        parse(c, 0)
        if out:
            break
    return out


def page_candidates(base_url):
    out, seen = [], set()
    for p in ["", "work", "projects", "progetti", "portfolio", "lavori"]:
        u = urljoin(base_url, p)
        r = get(u)
        if not r or r.status_code != 200:
            continue
        for href in re.findall(r'href=["\']([^"\'#\s]+)', r.text):
            link = urldefrag(urljoin(u, html.unescape(href)))[0]
            if link not in seen:
                seen.add(link)
                out.append((link, None))
    return out


def pick(cands, base_host, from_feed):
    same = [(l, d) for l, d in cands if l.startswith("http") and host(l) == base_host]
    if from_feed:
        return same
    ok = []
    for l, d in same:
        path = urlparse(l).path or "/"
        if path.strip("/") and not EXCLUDE.search(path):
            ok.append((l, d))
    proj = [(l, d) for l, d in ok if INCLUDE.search(urlparse(l).path)]
    if proj:
        return proj
    return [(l, d) for l, d in ok if urlparse(l).path.strip("/").count("/") >= 1]


def meta(text, prop):
    p = re.escape(prop)
    pats = (
        r'<meta[^>]+(?:property|name)=["\']' + p + r'["\'][^>]*content=(["\'])(.*?)\1',
        r'<meta[^>]+content=(["\'])(.*?)\1[^>]*(?:property|name)=["\']' + p + r'["\']',
    )
    for pat in pats:
        m = re.search(pat, text, re.I | re.S)
        if m:
            return html.unescape(m.group(2)).strip()
    return ""


def page_info(url):
    r = get(url)
    if not r or r.status_code != 200:
        return None
    text = r.text[:400000]
    title = meta(text, "og:title") or meta(text, "twitter:title")
    if not title:
        m = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
        title = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
    desc = meta(text, "og:description") or meta(text, "description")
    img = meta(text, "og:image") or meta(text, "twitter:image")
    if img:
        img = urljoin(url, img)
    pub = meta(text, "article:published_time") or meta(text, "og:updated_time")
    if not pub:
        m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', text)
        pub = m.group(1) if m else ""
    return {"title": title[:200], "summary": desc[:400], "image": img or None, "date": parse_date(pub)}


def studio_list():
    meta_all = load(META, {})
    out, names = [], set()
    for w in load(WATCH, []):
        m = meta_all.get(w["name"], {})
        names.add(w["name"])
        out.append({
            "name": w["name"], "url": (w.get("url") or "").strip(), "origin": "lista",
            "kind": m.get("kind", "studio"), "country": m.get("country", ""),
            "topics": m.get("topics", []),
        })
    for d in load(DISC, []):
        n = d.get("name")
        if n and n not in names:
            names.add(n)
            out.append({
                "name": n, "url": (d.get("url") or "").strip(), "origin": "scoperta",
                "kind": d.get("kind", "studio"), "country": d.get("country", ""),
                "city": d.get("city", ""), "topics": d.get("topics", []),
                "note": d.get("note", ""), "found": d.get("found", ""),
            })
    return out


def trim(items):
    items = sorted(items, key=lambda i: i["date"], reverse=True)
    out, others = [], 0
    for i in items:
        if i.get("source_type") == "studio":
            out.append(i)
        elif others < MAX_OTHER:
            out.append(i)
            others += 1
    return out


def persist(items, created, base_new, state, infos):
    save(ITEMS, trim(created + items))
    save(NEW, base_new + created)
    save(STATE, state)
    save(STUDIOS, infos)


def main():
    state = load(STATE, {})
    items = load(ITEMS, [])
    base_new = load(NEW, [])
    previous = {s["name"]: s for s in load(STUDIOS, [])}
    known_ids = {i["id"] for i in items}
    created = []
    now = datetime.now(timezone.utc).isoformat()

    infos = []
    for w in studio_list():
        info = dict(previous.get(w["name"], {}))
        info.update(w)
        info.setdefault("status", None)
        info.setdefault("mode", "nessuno")
        info.setdefault("pages", 0)
        info.setdefault("complete", False)
        info.setdefault("pending", 0)
        infos.append(info)
    infos.sort(key=lambda i: state.get(i["name"], {}).get("last", ""))

    t0 = time.monotonic()
    for info in infos:
        if time.monotonic() - t0 > MAX_RUN_SECONDS:
            print("Tempo massimo raggiunto: gli studi rimanenti alla prossima esecuzione.")
            break
        if len(created) >= MAX_TOTAL:
            print("Limite di pagine per esecuzione raggiunto: si continua alla prossima.")
            break
        name = info["name"]
        url = (info.get("url") or "").strip()
        is_mag = info.get("kind") == "rivista"
        stype = "rivista" if is_mag else "studio"
        info["checked"] = now
        state.setdefault(name, {})["last"] = now
        if not url:
            print(name + ": sito non indicato")
            continue
        studio_start = time.monotonic()
        try:
            home = get(url)
            if not home:
                info["status"] = "errore"
                print(name + ": sito non raggiungibile")
                continue
            info["status"] = home.status_code
            if home.status_code != 200:
                print(name + ": HTTP " + str(home.status_code))
                continue

            p = urlparse(url)
            origin = p.scheme + "://" + p.netloc + "/"
            mode, from_feed, cands = "nessuno", False, []
            fc = feed_from_home(home.text, url)
            if fc:
                cands, mode, from_feed = fc, "feed", True
            else:
                sm = sitemap_urls(origin)
                if sm:
                    cands, mode = sm, "sitemap"
            selected = pick(cands, host(url), from_feed)
            if not selected:
                pg = page_candidates(url)
                selected = pick(pg, host(url), False)
                if selected:
                    mode = "pagina"
            info["mode"] = mode
            info["pages"] = len(selected)
            if not selected:
                print(name + ": nessuna pagina trovata (sito probabilmente in JavaScript)")
                continue

            st = state.get(name, {})
            first = "known" not in st
            old = list(st.get("known", []))
            old_set = set(old)
            fails = dict(st.get("fails", {}))
            catalog_mode = not st.get("complete", False)

            remaining = [c for c in selected if h10(c[0]) not in old_set]
            remaining.sort(key=lambda c: c[1] or "", reverse=True)
            mag_first = is_mag and first
            pool = remaining[:MAG_FIRST] if mag_first else remaining[:MAX_PER_STUDIO]
            fallback = UNDATED if (catalog_mode and not is_mag) else now

            processed, count = set(), 0
            for link, lm in pool:
                if len(created) >= MAX_TOTAL or time.monotonic() - studio_start > MAX_STUDIO_SECONDS:
                    break
                hh = h10(link)
                if item_id(link) in known_ids:
                    processed.add(hh)
                    continue
                pi = page_info(link)
                if not pi or not pi["title"]:
                    fails[hh] = fails.get(hh, 0) + 1
                    if fails[hh] >= 3:
                        processed.add(hh)
                    continue
                date = pi["date"] or parse_date(lm) or fallback
                text = pi["title"] + " " + pi["summary"] + " " + urlparse(link).path.replace("-", " ").replace("/", " ")
                item = {
                    "id": item_id(link),
                    "source": name,
                    "source_type": stype,
                    "title": pi["title"],
                    "link": link,
                    "date": date,
                    "summary": pi["summary"],
                    "image": pi["image"],
                    "tags": [],
                    "studios": [name],
                    "topics": classify(text),
                    "tv": TOPICS_VERSION,
                }
                created.append(item)
                known_ids.add(item["id"])
                processed.add(hh)
                count += 1
                time.sleep(0.3)

            if mag_first:
                processed |= {h10(c[0]) for c in remaining}
            left = [c for c in remaining if h10(c[0]) not in processed]
            complete = len(left) == 0
            fresh = [x for x in processed if x not in old_set]
            state[name] = {"known": (old + fresh)[-MAX_KNOWN:], "fails": fails,
                           "complete": complete, "mode": mode, "last": now}
            info["complete"] = complete
            info["pending"] = len(left)
            print(name + ": " + mode + " | " + str(len(selected)) + " pagine | nuovi: " + str(count)
                  + (" | restano " + str(len(left)) if left else " | catalogo completo"))
        except Exception as ex:
            print("ERRORE su " + name + ": " + str(ex)[:100])
        finally:
            persist(items, created, base_new, state, infos)

    persist(items, created, base_new, state, infos)
    print("Progetti nuovi dai siti degli studi: " + str(len(created)))


main()
