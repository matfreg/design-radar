import json, re, os, sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import anthropic
import requests

ROOT = Path(__file__).resolve().parent.parent
WATCH = ROOT / "watchlist.json"
SOURCES = ROOT / "sources.json"
DISC = ROOT / "data" / "discovered.json"
MODEL = "claude-sonnet-5-5"
SEARCHES_PER_CALL = 6
AREA_CALLS = 3
MAGAZINE_CALLS = 1
MAX_DISCOVERED = 500
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; DesignRadar/1.0; personal use)"}
TOPIC_IDS = ["graphic", "type", "typography", "editorial", "branding", "uxui", "exhibition", "adv", "motion"]
KINDS = {"studio", "designer", "rivista"}
STOP = {"studio", "design", "designs", "agency", "associates", "partners", "creative", "the", "and", "magazine"}

AREAS = [
    ("graphic", "graphic design e identità visiva"),
    ("type", "type design: font, type foundry e type designer"),
    ("typography", "tipografia, lettering e tipografia sperimentale"),
    ("editorial", "editorial design: libri, riviste, pubblicazioni e zine"),
    ("branding", "branding e brand identity"),
    ("uxui", "UX/UI, interaction design e prodotti digitali con forte identità grafica"),
    ("exhibition", "exhibition design, allestimenti, scenografia espositiva e wayfinding"),
    ("adv", "pubblicità e comunicazione visiva, campagne creative"),
    ("motion", "motion design, animazione e motion graphics"),
]
REGIONS = [
    "Italia",
    "Europa (Italia esclusa)",
    "Nord America",
    "America Latina, Asia, Africa e Oceania",
]
TLD = {
    "it": "Italia", "de": "Germania", "nl": "Paesi Bassi", "uk": "Regno Unito", "fr": "Francia",
    "es": "Spagna", "pt": "Portogallo", "ch": "Svizzera", "at": "Austria", "be": "Belgio",
    "dk": "Danimarca", "se": "Svezia", "no": "Norvegia", "fi": "Finlandia", "pl": "Polonia",
    "cz": "Repubblica Ceca", "hu": "Ungheria", "ee": "Estonia", "lv": "Lettonia", "lt": "Lituania",
    "gr": "Grecia", "ie": "Irlanda", "jp": "Giappone", "kr": "Corea del Sud", "cn": "Cina",
    "in": "India", "br": "Brasile", "mx": "Messico", "ar": "Argentina", "cl": "Cile",
    "au": "Australia", "nz": "Nuova Zelanda", "ca": "Canada", "tr": "Turchia", "ru": "Russia",
    "ua": "Ucraina", "ro": "Romania", "bg": "Bulgaria", "hr": "Croazia", "si": "Slovenia",
    "sk": "Slovacchia", "rs": "Serbia", "is": "Islanda", "za": "Sudafrica", "il": "Israele",
    "ae": "Emirati Arabi Uniti", "sg": "Singapore", "hk": "Hong Kong", "tw": "Taiwan",
}
ALIASES = {
    "usa": "Stati Uniti", "us": "Stati Uniti", "united states": "Stati Uniti",
    "stati uniti d'america": "Stati Uniti", "uk": "Regno Unito", "united kingdom": "Regno Unito",
    "inghilterra": "Regno Unito", "gran bretagna": "Regno Unito", "olanda": "Paesi Bassi",
    "netherlands": "Paesi Bassi", "germany": "Germania", "italy": "Italia", "france": "Francia",
    "spain": "Spagna", "switzerland": "Svizzera", "denmark": "Danimarca", "sweden": "Svezia",
    "norway": "Norvegia", "finland": "Finlandia", "poland": "Polonia", "hungary": "Ungheria",
    "japan": "Giappone", "brazil": "Brasile", "mexico": "Messico", "portugal": "Portogallo",
    "belgium": "Belgio", "czech republic": "Repubblica Ceca", "czechia": "Repubblica Ceca",
}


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


def country_from_tld(url):
    h = urlparse(url).netloc.lower().split(":")[0]
    return TLD.get(h.rsplit(".", 1)[-1], "")


def normalize_country(c):
    c = (c or "").strip()
    return ALIASES.get(c.lower(), c)


def topics_line():
    return ", ".join(TOPIC_IDS)


def area_prompt(desc, known):
    return (
        "Cerca sul web studi di design e designer individuali nell'ambito: " + desc + ".\n"
        "Voglio realtà EMERGENTI o poco note, attive di recente, con sito proprio e portfolio visibile. "
        "Diversifica i paesi: almeno 4 paesi diversi nei risultati, includendo l'Italia se trovi nomi validi "
        "e non solo Europa e Nord America. Non includere i nomi già noti di questa lista: " + ", ".join(known) + ".\n"
        "Usa il sito ufficiale (non Behance, Instagram, articoli o directory) e includi solo realtà di cui hai visto il sito.\n"
        "Rispondi SOLO con un array JSON, senza altro testo, con al massimo 8 elementi, ciascuno così:\n"
        '{"name": "...", "kind": "studio", "url": "https://...", "city": "...", "country": "...", '
        '"topics": ["branding", "editorial"], "note": "una frase su cosa lo rende interessante"}\n'
        'kind è "studio" oppure "designer" (persona singola). country è il nome del paese in italiano. '
        "topics può contenere più valori tra: " + topics_line() + "."
    )


def magazine_prompt(region, known):
    return (
        "Cerca sul web riviste, blog e portali di settore su graphic design, type design, tipografia, "
        "editorial design, branding, UX/UI, exhibition design, pubblicità e comunicazione, motion design, "
        "con sede o redazione in: " + region + ".\n"
        "Preferisci quelli con articoli recenti e, se possibile, un feed RSS. Non includere i nomi già noti: "
        + ", ".join(known) + ".\n"
        "Usa l'indirizzo del sito ufficiale e includi solo siti che hai visto.\n"
        "Rispondi SOLO con un array JSON, senza altro testo, con al massimo 8 elementi, ciascuno così:\n"
        '{"name": "...", "kind": "rivista", "url": "https://...", "city": "...", "country": "...", '
        '"topics": ["graphic", "branding"], "note": "una frase su di cosa tratta"}\n'
        "country è il nome del paese in italiano. topics può contenere più valori tra: " + topics_line() + "."
    )


def ask(client, prompt, searches):
    first = {"role": "user", "content": prompt}
    messages = [first]
    tools = [{"type": "web_search_20250305", "name": "web_search", "max_uses": searches}]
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
        r = requests.get(url, headers=HEADERS, timeout=(8, 15))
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


def enrich_countries(client, disc):
    for d in disc:
        if not d.get("country"):
            d["country"] = country_from_tld(d.get("url", ""))
    blank = [d for d in disc if not d.get("country")][:25]
    if not blank:
        return
    lines = "\n".join(d["name"] + " - " + d.get("url", "") for d in blank)
    prompt = (
        "Per ciascuno di questi studi, designer o riviste di design indica il paese in cui ha sede "
        "(e la città se la trovi), cercando sul web se serve:\n" + lines + "\n"
        'Rispondi SOLO con un array JSON di oggetti {"name": "...", "city": "...", "country": "..."} '
        "con il paese in italiano. Se non riesci a stabilirlo lascia country vuoto."
    )
    try:
        text = ask(client, prompt, 4)
    except Exception as ex:
        print("  Paesi: errore " + str(ex)[:200])
        return
    by_name = {d["name"].lower(): d for d in blank}
    for r in parse_json(text):
        if not isinstance(r, dict):
            continue
        d = by_name.get(str(r.get("name", "")).strip().lower())
        c = normalize_country(str(r.get("country", "")))
        if d and c:
            d["country"] = c
            if not d.get("city") and r.get("city"):
                d["city"] = str(r["city"]).strip()
            print("  paese: " + d["name"] + " -> " + c)


def main():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ERRORE: manca il secret ANTHROPIC_API_KEY.")
        sys.exit(1)
    client = anthropic.Anthropic()
    watch = load(WATCH, [])
    srcs = load(SOURCES, [])
    disc = load(DISC, [])
    known_hosts = {host(x["url"]) for x in watch + disc if x.get("url")}
    known_hosts |= {host(s["feed"]) for s in srcs if s.get("feed")}
    known_names = {x["name"].lower() for x in watch + disc + srcs if x.get("name")}
    names = [x["name"] for x in watch] + [s["name"] for s in srcs] + [x["name"] for x in disc][-120:]

    week = datetime.now(timezone.utc).isocalendar()[1]
    jobs = []
    a0 = (week * AREA_CALLS) % len(AREAS)
    for k in range(AREA_CALLS):
        tid, desc = AREAS[(a0 + k) % len(AREAS)]
        jobs.append(("studio", tid, desc, area_prompt(desc, names)))
    r0 = week % len(REGIONS)
    for k in range(MAGAZINE_CALLS):
        region = REGIONS[(r0 + k) % len(REGIONS)]
        jobs.append(("rivista", "", "riviste: " + region, magazine_prompt(region, names)))

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    added, errors = 0, 0

    for default_kind, tid, label, prompt in jobs:
        print("Ricerca: " + label)
        try:
            text = ask(client, prompt, SEARCHES_PER_CALL)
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
            kind = c.get("kind") if c.get("kind") in KINDS else default_kind
            topics = c.get("topics", [])
            topics = [t for t in topics if t in TOPIC_IDS] if isinstance(topics, list) else []
            if tid and tid not in topics:
                topics.append(tid)
            country = normalize_country(str(c.get("country", ""))) or country_from_tld(final)
            disc.append({
                "name": name, "kind": kind, "url": final,
                "city": str(c.get("city", "")).strip(), "country": country,
                "topics": topics, "note": str(c.get("note", ""))[:200],
                "found": today, "query": label,
            })
            known_hosts.add(host(final))
            known_hosts.add(host(url))
            known_names.add(name.lower())
            added += 1
            print("  + " + name + " [" + kind + "] (" + final + ")")
        save(DISC, disc[-MAX_DISCOVERED:])

    enrich_countries(client, disc)
    save(DISC, disc[-MAX_DISCOVERED:])
    print("Aggiunti: " + str(added))
    if errors == len(jobs):
        sys.exit(1)


main()
