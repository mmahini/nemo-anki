"""Spot the German "Infinitiv mit zu" in a sentence, so an imported card can
name the structure on its back even when the text has no "(…)" hint:

- "Es ist wichtig, regelmäßig zu üben."      -> "zu + Infinitiv"
- "Ich habe vergessen, dich anzurufen."      -> "zu + Infinitiv" (an + zu + rufen)
- "Ich lerne, um in Berlin zu arbeiten."     -> "um … zu + Infinitiv"

Rule-based on purpose: it costs no AI call and works in the offline parser.
It would rather miss a rare sentence than label "zu den Kindern" or "zu
selten". The frontend links these patterns to the Learn topic "infinitive-zu"
(frontend/src/lib/hintTopics.ts).
"""
from __future__ import annotations

import re

_L = "a-zäöüß"

# Lowercase words ending like an infinitive that follow "zu" as something
# else: pronouns/determiners ("zu ihnen") and adjectives ("zu selten").
_NOT_VERBS = {
    "den", "denen", "ihnen", "einen", "keinen", "meinen", "deinen", "seinen", "ihren",
    "unseren", "unsren", "euren", "diesen", "jenen", "jeden", "allen", "vielen", "beiden",
    "anderen", "welchen", "manchen", "einigen", "wenigen", "mehreren",
    "selten", "trocken", "offen", "modern", "betrunken", "verschieden", "bescheiden",
    "zufrieden", "unzufrieden", "erwachsen", "verlegen", "eben", "eigen", "golden",
    "besoffen", "übertrieben", "gelegen", "abgelegen", "verschlossen", "extern", "intern",
}

_PREFIXES = (
    "zurück", "zusammen", "kennen", "spazieren", "vorbei", "weiter", "wieder", "hinzu", "herunter",
    "heraus", "herein", "hinaus", "hinein", "herum", "runter", "statt", "stehen", "sitzen", "liegen",
    "fern", "fest", "fort", "teil", "heim", "nach", "raus", "rein", "rauf", "durch", "über", "unter",
    "auf", "aus", "ein", "her", "hin", "hoch", "los", "mit", "vor", "weg", "an", "ab", "bei", "da",
    "um", "zu",
)
# Plain infinitives that only look like prefix + zu + verb.
_NOT_SPLIT = {"hinzufügen", "hinzukommen", "hinzuziehen", "hinzurechnen", "dazugehören", "dazukommen", "dazulernen"}

# The infinitive closes its clause: punctuation, the end, a coordination, or
# the main verb when the whole infinitive clause stands first ("… zu lernen ist
# schwer").
_CLOSES = r"(?=\s*(?:[.,;:!?…)\"“”»«–—]|$)|\s+(?:und|oder|aber|ist|war|wäre|macht|kostet|hilft|lohnt|fällt)\b)"
_VERB = rf"(?:[{_L}]{{2,}}(?:en|ern|eln)|tun|sein)"

_PLAIN_RE = re.compile(rf"(?<![{_L}A-ZÄÖÜ])zu\s+(?P<verb>{_VERB}){_CLOSES}")
_JOINED_RE = re.compile(
    rf"(?<![{_L}A-ZÄÖÜ])(?P<prefix>{'|'.join(_PREFIXES)})zu(?P<verb>{_VERB}){_CLOSES}"
)
_OPENERS = {"um": "um", "ohne": "ohne", "statt": "statt", "anstatt": "statt"}
_OPENER_RE = re.compile(r"\b(um|ohne|statt|anstatt)\b", re.IGNORECASE)

_EXPLAIN = {
    "english": {
        "": "The second verb has no subject of its own, so it goes to the end as an infinitive with zu.",
        "um": "um … zu = in order to. It gives the purpose; the subject is the same in both parts.",
        "ohne": "ohne … zu = without doing something. The subject is the same in both parts.",
        "statt": "statt … zu = instead of doing something. The subject is the same in both parts.",
        "sep": "Separable verb, so zu goes in the middle: {parts}.",
    },
    "persian": {
        "": "فعل دوم فاعل جدا ندارد، پس به شکل مصدر با zu به آخر جمله می‌رود.",
        "um": "um … zu یعنی «برای اینکه». هدف را می‌گوید و فاعل هر دو بخش یکی است.",
        "ohne": "ohne … zu یعنی «بدون اینکه». فاعل هر دو بخش یکی است.",
        "statt": "statt … zu یعنی «به‌جای اینکه». فاعل هر دو بخش یکی است.",
        "sep": "فعل جداشدنی است، پس zu وسط می‌آید: {parts}.",
    },
}


def find_zu_infinitive(sentence: str) -> dict | None:
    """{"opener": ""|"um"|"ohne"|"statt", "prefix", "verb"} for the first
    zu-infinitive in *sentence*, else None."""
    text = sentence or ""
    found = [m for m in _PLAIN_RE.finditer(text) if m.group("verb") not in _NOT_VERBS]
    found += [m for m in _JOINED_RE.finditer(text) if m.group() not in _NOT_SPLIT]
    if not found:
        return None
    match = min(found, key=lambda m: m.start())
    # um/ohne/statt opens the same clause: look back to the last comma or stop.
    clause = re.split(r"[,.;:!?–—]", text[: match.start()])[-1]
    first = _OPENER_RE.search(clause)
    opener = _OPENERS[first.group(1).lower()] if first else ""
    # "um acht Uhr aufzustehen", "ohne Auto zu leben": only an opener that
    # starts its clause makes the construction.
    if first and clause[: first.start()].strip().lower() not in ("", "und", "oder", "aber"):
        opener = ""
    if opener == "um" and re.match(
        r"\s+(?:\d+|halb|viertel|eins|zwei|drei|vier|fünf|sechs|sieben|acht|neun|zehn|elf|zwölf)\b"
        r"(?!\s+(?:Euro|Prozent|Kilo|Stunden|Minuten|Tage|Wochen|Monate|Jahre|Kinder|Leute))",
        clause[first.end():],
    ):
        opener = ""
    return {"opener": opener, "prefix": match.groupdict().get("prefix") or "", "verb": match.group("verb")}


def is_zu_infinitive_pattern(pattern: str) -> bool:
    """True for a hint that already names the structure, however the learner
    wrote it: "zu + Infinitiv", "vergessen + zu + Inf.", "um…zu"."""
    p = (pattern or "").lower()
    return bool(re.search(r"\bzu\b.*\binf|\binf\w*\.?\s*(?:mit|\+|with)\s*zu\b|\b(?:um|ohne|statt)\b\W*zu\b", p))


def zu_infinitive_hint(sentence: str, back_language: str = "English") -> dict | None:
    """The {"pattern", "explanation"} grammar hint for *sentence*. The
    explanation is "" for a back language we have no wording for."""
    found = find_zu_infinitive(sentence)
    if not found:
        return None
    opener = found["opener"]
    texts = _EXPLAIN.get((back_language or "English").strip().lower())
    explanation = ""
    if texts:
        explanation = texts[opener]
        if found["prefix"]:
            parts = f"{found['prefix']} + zu + {found['verb']}"
            explanation += " " + texts["sep"].format(parts=parts)
    return {"pattern": f"{opener} … zu + Infinitiv" if opener else "zu + Infinitiv", "explanation": explanation}


def add_zu_hint(hints: list[dict], sentence: str, back_language: str = "English") -> list[dict]:
    """*hints* plus the zu-infinitive hint. A hint the learner wrote for the
    structure wins; it only gets our explanation when it has none."""
    auto = zu_infinitive_hint(sentence, back_language)
    if not auto:
        return hints
    out, named = [], False
    for h in hints:
        if is_zu_infinitive_pattern(h.get("pattern", "")):
            named = True
            if not h.get("explanation"):
                h = {**h, "explanation": auto["explanation"]}
        out.append(h)
    return out if named else [*out, auto][:5]
