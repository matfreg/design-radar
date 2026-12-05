import json, re, os, sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import anthropic
import requests

ROOT = Path(__file__).resolve().parent.parent
WATCH = ROOT / "watchlist.json"
DISC = ROOT / "data" / "discovered.json"
MODEL = "claude-sonnet-5-5"
SEARCHES_PER_CALL = 6
CALLS_PER_RUN = 3
MAX_DISCOVERED = 400
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DesignRadar/1.0; personal use)"}
TOPIC_IDS = {"graphic", "branding", "editorial", "print", "uxui", "exhibition", "comunicazione"}
STOP = {"studio", "design", "designs", "agency", "associates", "partners", "creative", "the", "and"}

FOCUSES = [
    "studi di graphic design e identità visiva indipendenti ed emergenti in Italia",
    "studi di branding emergenti in Europa (Paesi Bassi, Germania, Regno Unito, Scandinavia)",
    "studi di editorial design, book design e riviste indipendenti",
    "studi di exhibition design, allestimenti museali e scenografia espositiva",
    "studi di UX/UI e interaction design con forte identità grafica",
    "studi di type design e tipografia sperimentale",
    "studi e collettivi di print design, risograph e poster design",
    "studi di comunicazione visiva e campagne creative indipendenti",
    "studi di design emergenti in America Latina, Asia e Medio Oriente",
    "studi di graphic design e branding emergenti in Nord America",
    "studi di motion design e identità visive dinamiche",
    "studi di wayfinding, segnaletica ed environmental graphic design",
]


def load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def host(u):
    return urlparse(u).netloc.lower().replace("www.", "")


def make_prompt(focus, known_names):
    return (
        "Cerca sul web studi di design e comunicazione. Ambito di questa ricerca: " + focus + ".\n"
        "Voglio studi o designer EMERGENTI o poco noti, attivi, con un sito proprio e un portfolio recente "
        "(lavori degli ultimi anni). Non includere i grandi nomi già conosciuti né quelli di questa lista: "
        + ", ".join(known_names) + ".\n"
        "Usa l'indirizzo del sito ufficiale dello studio (non Behance, Instagram, articoli o directory) "
        "e includi solo studi di cui hai visto il sito.\n"
        "Rispondi SOLO con un array JSON, senza altro testo, con al massimo 8 elementi, ciascuno così:\n"
        '{"name": "...", "url": "https://...", "city": "...", "country": "...", '
        '"focus": ["branding", "editorial"], "note": "una frase su cosa lo rende interessante"}\n'
        "I valori di focus vanno scelti tra: graphic, branding, editorial, print, uxui, exhibition, comunicazione."
    )


def ask(client, prompt):
    first = {"role": "user", "content": prompt}
    messages = [first]
    tools = [{"type": "web_search_20250305", "name": "web_search", "max_uses": SEARCHES_PER_CALL}]
    text = ""
    for _ in range(4):
        resp = client.messages.create(model=MODEL, max_tokens=4000, tools=tools, messages=messages)
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        if resp.stop_reason == "pause_turn":
            messages = [first, {"role": "assistant", "content": resp.content}]
            continue
        break
    return text


def parse_json(text):
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        return []
    try:
        data = json.loads(m.group(0))
    except Exception:
        return []
    return data if isinstance(data, list) else []


def verify(name, url):
    try:
        r = requests.get(url, headers=HEADERS, timeout=20)
    except Exception:
        return False, "", "sito non raggiungibile"
    if r.status_code != 200:
        return False, "", "HTTP " + str(r.status_code)
    low = r.text[:300000].lower()
    words = [w for w in re.findall(r"\w+", name.lower()) if len(w) >= 4 and w not in STOP]
    if words and not any(w in low for w in words):
        return False, "", "nome non trovato nel sito"
    p = urlparse(r.url)
    return True, p.scheme + "://" + p.netloc + "/", ""


def main():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERRORE: manca il secret ANTHROPIC_API_KEY.")
        sys.exit(1)
    client = anthropic.Anthropic()
    watch = load(WATCH, [])
    disc = load(DISC, [])
    known_hosts = {host(x["url"]) for x in watch + disc if x.get("url")}
    known_names = {x["name"].lower() for x in watch + disc if x.get("name")}
    names_for_prompt = [x["name"] for x in watch] + [x["name"] for x in disc][-120:]

    week = datetime.now(timezone.utc).isocalendar()[1]
    start = (week * CALLS_PER_RUN) % len(FOCUSES)
    focuses = [FOCUSES[(start + k) % len(FOCUSES)] for k in range(CALLS_PER_RUN)]
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    added, errors = 0, 0

    for focus in focuses:
        print("Ricerca: " + focus)
        try:
            text = ask(client, make_prompt(focus, names_for_prompt))
        except Exception as ex:
            errors += 1
            print("  ERRORE: " + str(ex)[:300])
            continue
        found = parse_json(text)
        if not found:
            print("  nessun risultato leggibile")
        for c in found:
            if not isinstance(c, dict):
                continue
            name = str(c.get("name", "")).strip()
            url = str(c.get("url", "")).strip()
            if not name or not url.startswith("http"):
                continue
            if host(url) in known_hosts or name.lower() in known_names:
                print("  = già noto: " + name)
                continue
            ok, final, reason = verify(name, url)
            if not ok:
                print("  - scartato " + name + ": " + reason)
                continue
            foc = c.get("focus", [])
            foc = [f for f in foc if f in TOPIC_IDS] if isinstance(foc, list) else []
            place = ", ".join([x for x in [str(c.get("city", "")).strip(), str(c.get("country", "")).strip()] if x])
            disc.append({
                "name": name, "url": final, "city": place, "focus": foc,
                "note": str(c.get("note", ""))[:200], "found": today, "query": focus,
            })
            known_hosts.add(host(final))
            known_hosts.add(host(url))
            known_names.add(name.lower())
            added += 1
            print("  + " + name + " (" + final + ")")

    save(DISC, disc[-MAX_DISCOVERED:])
    print("Studi aggiunti: " + str(added))
    if errors == len(focuses):
        sys.exit(1)


main()
