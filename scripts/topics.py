import re

TOPICS = {
    "graphic": [r"graphic design\w*", r"graphic designer", r"grafica", r"typograph\w*", r"typeface",
                r"type design", r"lettering", r"\bposters?\b", r"visual design", r"\bfonts?\b"],
    "branding": [r"branding", r"brand identity", r"visual identity", r"rebrand\w*",
                 r"\blogo(?:s|type|types)?\b", r"identit[àa] visiva", r"brand design", r"naming"],
    "editorial": [r"editorial", r"book design", r"book cover", r"publication design",
                  r"\bzines?\b", r"impaginazione", r"magazine design"],
    "print": [r"\bprints?\b", r"printing", r"printed", r"risograph", r"letterpress",
              r"screen[- ]?print\w*", r"stampa"],
    "uxui": [r"\bUX\b", r"\bUI\b", r"user interface", r"user experience", r"interaction design",
             r"app design", r"web design", r"website design", r"interface design", r"digital product"],
    "exhibition": [r"exhibition design", r"exhibition", r"\bmostra\b", r"allestiment\w*",
                   r"museograph\w*", r"scenograph\w*", r"scenografi\w*", r"wayfinding", r"signage"],
    "comunicazione": [r"communication design", r"visual communication", r"campaign",
                      r"advertising", r"comunicazione", r"pubblicit[àa]"],
}

COMPILED = {k: [re.compile(p, re.I) for p in v] for k, v in TOPICS.items()}


def classify(text):
    text = text or ""
    return [k for k, pats in COMPILED.items() if any(p.search(text) for p in pats)]
