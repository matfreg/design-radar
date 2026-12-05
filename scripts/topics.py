import re

TOPICS_VERSION = 2

TOPICS = {
    "graphic": [r"graphic design\w*", r"graphic designer", r"grafica", r"\bposters?\b", r"visual design"],
    "type": [r"type design\w*", r"typefaces?", r"type foundr\w*", r"\bfoundry\b", r"\bfonts?\b", r"variable font"],
    "typography": [r"typograph\w*", r"lettering", r"calligraph\w*", r"tipografi\w*"],
    "editorial": [r"editorial", r"book design", r"book cover", r"publication design",
                  r"magazine design", r"\bzines?\b", r"impaginazione"],
    "branding": [r"branding", r"brand identity", r"visual identity", r"rebrand\w*",
                 r"\blogo(?:s|type|types)?\b", r"identit[àa] visiva", r"brand design", r"naming"],
    "uxui": [r"\bUX\b", r"\bUI\b", r"user interface", r"user experience", r"interaction design",
             r"app design", r"web design", r"website design", r"interface design", r"digital product"],
    "exhibition": [r"exhibition design", r"exhibition", r"\bmostra\b", r"allestiment\w*",
                   r"museograph\w*", r"scenograph\w*", r"scenografi\w*", r"wayfinding", r"signage"],
    "adv": [r"advertising", r"ad campaign", r"campaign", r"communication design",
            r"visual communication", r"comunicazione", r"pubblicit[àa]"],
    "motion": [r"motion design", r"motion graphics?", r"animation", r"animated",
               r"animazion\w*", r"title sequence", r"kinetic"],
}

COMPILED = {k: [re.compile(p, re.I) for p in v] for k, v in TOPICS.items()}


def classify(text):
    text = text or ""
    return [k for k, pats in COMPILED.items() if any(p.search(text) for p in pats)]
