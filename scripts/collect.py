import json, hashlib, re, html
from datetime import datetime, timezone
from pathlib import Path
import feedparser

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / "sources.json"
ITEMS = ROOT / "data" / "items.json"
NEW = ROOT / "data" / "new_items.json"
MAX_ITEMS = 3000
AGENT = "design-radar/1.0 (uso personale)"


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


def main():
    sources = load(SOURCES, [])
    if not sources:
        print("sources.json è vuoto: niente da raccogliere.")
        save(NEW, [])
        return
    items = load(ITEMS, [])
    known = {i["id"] for i in items}
    new = []

    for src in sources:
        feed = feedparser.parse(src["feed"], agent=AGENT)
        if not feed.entries:
            print(f"ATTENZIONE: nessun contenuto da {src['name']} ({src['feed']})")
            continue
        count = 0
        for e in feed.entries:
            link = e.get("link")
            if not link:
                continue
            item_id = hashlib.sha1(link.encode()).hexdigest()[:16]
            if item_id in known:
                continue
            known.add(item_id)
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
            })
            count += 1
        print(f"{src['name']}: {count} nuovi")

    items = sorted(new + items, key=lambda i: i["date"], reverse=True)[:MAX_ITEMS]
    save(ITEMS, items)
    save(NEW, new)
    print(f"Totale nuovi: {len(new)} | Totale archivio: {len(items)}")


main()
