import json, hashlib, re, html
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, urljoin
import feedparser
import requests
from topics import classify, TOPICS_VERSION

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "sources.json"
WATCH = ROOT / "watchlist.json"
DISC = ROOT / "data" / "discovered.json"
ITEMS = ROOT / "data" / "items.json"
NEW = ROOT / "data" / "new_items.json"
MAX_OTHER = 3000
UA = "Mozilla/5.0 (compatible; DesignRadar/1.0; personal use)"
HEADERS = {
    "User-Agent": UA,
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
}


def clean(text, limit=400):
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(re.sub(r"\s+", " ", text)).strip()
    return text[:limit]


def find_image(entry):
    for key in ("media_content", "media_thumbnail"):
        for m in entry.get(key, []) or []:
            if m.get("url"):
                return m["url"]
    for link in entry.get("links", []):
        if link.get("rel") == "enclosure" and "image" in link.get("type", ""):
            return link.get("href")
    blob = " ".join(c.get("value", "") for c in entry.get("content", []) or [])
    blob += entry.get("summary", "")
    m = re.search(r'<img[^>]+src=["\']([^"\']+)', blob)
    return m.group(1) if m else None


def entry_date(entry):
    t = entry.get("published_parsed") or entry.get("updated_parsed")
    if t:
        return datetime(*t[:6], tzinfo=timezone.utc).isoformat()
    return datetime.now(timezone.utc).isoformat()


def load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def get_feed(url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=(8, 25))
    except Exception as ex:
        return None, "errore di rete: " + str(ex)[:80]
    if r.status_code != 200:
        return None, "HTTP " + str(r.status_code)
    return feedparser.parse(r.content), None


def discover(url):
    p = urlparse(url)
    root = p.scheme + "://" + p.netloc + "/"
    try:
        r = requests.get(root, headers=HEADERS, timeout=(8, 25))
    except Exception:
        return []
    urls = []
    tags = re.findall(r'<link[^>]+type=["\']application/(?:rss|atom)\+xml["\'][^>]*>', r.text, re.I)
    for tag in tags:
        m = re.search(r'href=["\']([^"\']+)', tag)
        if m:
            urls.append(urljoin(root, html.unescape(m.group(1))))
    return urls


def compile_aliases(aliases):
    return [re.compile(r"(?<!\w)" + re.escape(a) + r"(?!\w)", re.I) for a in aliases]


def load_watchlist():
    result, seen = [], set()
    for w in load(WATCH, []):
        result.append((w["name"], compile_aliases(w.get("aliases") or [w["name"]])))
        seen.add(w["name"])
    for d in load(DISC, []):
        n = d.get("name")
        if n and n not in seen:
            result.append((n, compile_aliases([n])))
            seen.add(n)
    return result


def match_studios(text, watch):
    return [name for name, pats in watch if any(p.search(text) for p in pats)]


def full_text(entry):
    parts = [entry.get("title", ""), entry.get("summary", "")]
    parts += [c.get("value", "") for c in entry.get("content", []) or []]
    parts += [t.get("term", "") for t in entry.get("tags", []) or []]
    return clean(" ".join(parts), 30000)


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


def main():
    sources = load(SOURCES, [])
    watch = load_watchlist()
    if not sources:
        print("sources.json è vuoto: niente da raccogliere.")
        save(NEW, [])
        return
    types = {s["name"]: s.get("type", "") for s in sources}
    items = load(ITEMS, [])
    known = {i["id"] for i in items}
    new = []

    for src in sources:
        parsed, err = get_feed(src["feed"])
        if not parsed or not parsed.entries:
            print("ATTENZIONE: " + src["name"] + " non risponde (" + (err or "feed vuoto") + "). Cerco il feed in automatico...")
            parsed = None
            for alt in discover(src["feed"]):
                if alt == src["feed"]:
                    continue
                p2, e2 = get_feed(alt)
                if p2 and p2.entries:
                    print("   TROVATO feed alternativo per " + src["name"] + ": " + alt)
                    parsed = p2
                    break
        if not parsed or not parsed.entries:
            print("ATTENZIONE: nessun contenuto da " + src["name"])
            continue

        count = 0
        for e in parsed.entries:
            link = e.get("link")
            if not link:
                continue
            item_id = hashlib.sha1(link.encode()).hexdigest()[:16]
            if item_id in known:
                continue
            known.add(item_id)
            text = full_text(e)
            new.append({
                "id": item_id,
                "source": src["name"],
                "source_type": src.get("type", ""),
                "title": clean(e.get("title"), 200),
                "link": link,
                "date": entry_date(e),
                "summary": clean(e.get("summary") or "", 400),
                "image": find_image(e),
                "tags": [],
                "studios": match_studios(text, watch),
                "topics": classify(text),
                "tv": TOPICS_VERSION,
            })
            count += 1
        print(src["name"] + ": " + str(count) + " nuovi")

    for i in items:
        if i.get("source") in types and i.get("source_type") not in ("studio", "rivista"):
            i["source_type"] = types[i["source"]]
        if not i.get("studios"):
            i["studios"] = match_studios(i["title"] + " " + i.get("summary", ""), watch)
        if i.get("tv") != TOPICS_VERSION:
            i["topics"] = classify(i["title"] + " " + i.get("summary", ""))
            i["tv"] = TOPICS_VERSION

    items = trim(new + items)
    save(ITEMS, items)
    save(NEW, new)
    followed = [i for i in new if i["studios"]]
    print("Totale nuovi: " + str(len(new)) + " | Totale archivio: " + str(len(items)))
    print("Nuovi con studi seguiti: " + str(len(followed)))
    for i in followed:
        print("  * " + ", ".join(i["studios"]) + " -> " + i["title"][:70])


main()
