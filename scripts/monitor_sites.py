import json, hashlib, re, html, gzip, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, urljoin, urldefrag
import xml.etree.ElementTree as ET
import feedparser
import requests

ROOT = Path(__file__).resolve().parent.parent
WATCH = ROOT / "watchlist.json"
ITEMS = ROOT / "data" / "items.json"
NEW = ROOT / "data" / "new_items.json"
STATE = ROOT / "data" / "site_state.json"
STUDIOS = ROOT / "data" / "studios.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DesignRadar/1.0; personal use)"}
BASELINE = 5
MAX_PER_STUDIO = 8
MAX_TOTAL = 60
MAX_KNOWN = 6000
MAX_ITEMS = 3000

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
        return requests.get(url, headers=HEADERS, timeout=20)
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
        if u in seen or len(seen) > 25 or len(out) > 5000:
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
    return {"title": title[:200], "summary": desc[:400], "image": img or None}


def main():
    watch = load(WATCH, [])
    state = load(STATE, {})
    items = load(ITEMS, [])
    known_ids = {i["id"] for i in items}
    created = []
    studios = []
    now = datetime.now(timezone.utc).isoformat()

    for w in watch:
        name = w["name"]
        url = (w.get("url") or "").strip()
        info = {"name": name, "url": url, "status": None, "mode": "nessuno", "pages": 0, "checked": now}
        studios.append(info)
        if not url:
            print(name + ": sito non indicato")
            continue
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

            st = state.get(name)
            first = st is None
            old = list(st["known"]) if st else []
            old_set = set(old)
            if first:
                pool = sorted(selected, key=lambda c: c[1] or "", reverse=True)[:BASELINE]
            else:
                pool = [c for c in selected if h10(c[0]) not in old_set][:MAX_PER_STUDIO]

            failed, count = set(), 0
            for link, lm in pool:
                if len(created) >= MAX_TOTAL:
                    break
                if item_id(link) in known_ids:
                    continue
                pi = page_info(link)
                if not pi or not pi["title"]:
                    failed.add(h10(link))
                    continue
                item = {
                    "id": item_id(link),
                    "source": name,
                    "source_type": "studio",
                    "title": pi["title"],
                    "link": link,
                    "date": parse_date(lm) or now,
                    "summary": pi["summary"],
                    "image": pi["image"],
                    "tags": [],
                    "studios": [name],
                }
                created.append(item)
                known_ids.add(item["id"])
                count += 1
                time.sleep(0.3)

            marked = selected if first else pool
            fresh = [h10(l) for l, _ in marked if h10(l) not in failed and h10(l) not in old_set]
            state[name] = {"known": (old + fresh)[-MAX_KNOWN:], "mode": mode}
            print(name + ": " + mode + " | " + str(len(selected)) + " pagine | nuovi: " + str(count)
                  + (" (prima esecuzione)" if first else ""))
        except Exception as ex:
            print("ERRORE su " + name + ": " + str(ex)[:100])

    items = sorted(created + items, key=lambda i: i["date"], reverse=True)[:MAX_ITEMS]
    save(ITEMS, items)
    save(NEW, load(NEW, []) + created)
    save(STATE, state)
    save(STUDIOS, studios)
    print("Progetti nuovi dai siti degli studi: " + str(len(created)))


main()
