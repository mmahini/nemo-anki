"""Spot a German separable verb on a card and say how its two halves build the
meaning, so the back can show it:

- "aufmachen"                    -> "auf + machen", auf = up, open: the lid goes up …
- "Mach bitte das Fenster auf."  -> the same
- "Er hat das Fenster aufgemacht." / "… aufzumachen." -> the same

Rule-based like zu_infinitive.py: no AI call, works in the offline parser and
for cards that already exist. The common verbs carry the explanation of the
Learn topic "separable-verbs" (separable_verbs.json, written by
frontend/scripts/export_separable_verbs.mjs). Any other prefix + known verb
gets the two meanings side by side. Prefixes that only sometimes split
(über, um, durch, unter, wieder, wider, voll) count only for listed verbs:
"übersetzen" and "wiederholen" must not be labelled.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_DATA = json.loads((Path(__file__).parent / "separable_verbs.json").read_text(encoding="utf-8"))
_PREFIX_MEANING: dict[str, dict] = dict(_DATA["prefixes"])
VERBS: dict[str, dict] = _DATA["verbs"]
for _long, _short in {
    "heraus": "raus", "hinaus": "raus", "herein": "rein", "hinein": "rein", "herauf": "rauf",
    "hinauf": "rauf", "herunter": "runter", "hinunter": "runter", "herüber": "rüber", "hinüber": "rüber",
}.items():
    _PREFIX_MEANING[_long] = _PREFIX_MEANING[_short]
# "um" splits or not depending on the verb; "da" is usually just "there".
_OPEN_PREFIXES = sorted(set(_PREFIX_MEANING) - {"um", "da", "fern"}, key=len, reverse=True)
# At the end of a sentence these are more often plain words than half a verb
# ("Wir essen zusammen."), so there only the listed verbs count.
_WORDLIKE = {"zusammen", "weiter", "fest", "hoch", "fort", "bei", "her", "vor"}

# Plain verb: English, Persian, participle, irregular finite stems/forms.
_BASES = {
    "arbeiten": ("work", "کار کردن", "gearbeitet", ""),
    "bauen": ("build", "ساختن", "gebaut", ""),
    "bieten": ("offer", "عرضه کردن", "geboten", "bot boten"),
    "bleiben": ("stay", "ماندن", "geblieben", "blieb blieben"),
    "brechen": ("break", "شکستن", "gebrochen", "bricht brichst brich brach brachen"),
    "brennen": ("burn", "سوختن", "gebrannt", "brannte brannten"),
    "bringen": ("bring", "آوردن", "gebracht", "brachte brachten"),
    "denken": ("think", "فکر کردن", "gedacht", "dachte dachten"),
    "drehen": ("turn", "چرخاندن", "gedreht", ""),
    "drucken": ("print", "چاپ کردن", "gedruckt", ""),
    "drücken": ("press", "فشار دادن", "gedrückt", ""),
    "essen": ("eat", "خوردن", "gegessen", "isst iss aß aßen"),
    "fahren": ("drive, go", "راندن، رفتن", "gefahren", "fährt fährst fuhr fuhren"),
    "fallen": ("fall", "افتادن", "gefallen", "fällt fällst fiel fielen"),
    "fangen": ("catch", "گرفتن", "gefangen", "fängt fängst fing fingen"),
    "fassen": ("grasp", "گرفتن", "gefasst", ""),
    "finden": ("find", "پیدا کردن", "gefunden", "fand fanden"),
    "fliegen": ("fly", "پرواز کردن", "geflogen", "flog flogen"),
    "fragen": ("ask", "پرسیدن", "gefragt", ""),
    "führen": ("lead", "هدایت کردن", "geführt", ""),
    "füllen": ("fill", "پر کردن", "gefüllt", ""),
    "geben": ("give", "دادن", "gegeben", "gibt gibst gib gab gaben"),
    "gehen": ("go", "رفتن", "gegangen", "ging gingen"),
    "haben": ("have", "داشتن", "gehabt", "hat hast hatte hatten"),
    "halten": ("hold", "نگه داشتن", "gehalten", "hält hältst hielt hielten"),
    "hängen": ("hang", "آویزان کردن", "gehängt", "hing hingen"),
    "heben": ("lift", "بلند کردن", "gehoben", "hob hoben"),
    "holen": ("fetch", "رفتن و آوردن", "geholt", ""),
    "hören": ("hear", "شنیدن", "gehört", ""),
    "kaufen": ("buy", "خریدن", "gekauft", ""),
    "klappen": ("fold", "تا کردن", "geklappt", ""),
    "kleben": ("stick", "چسباندن", "geklebt", ""),
    "klicken": ("click", "کلیک کردن", "geklickt", ""),
    "kochen": ("cook, boil", "پختن، جوشیدن", "gekocht", ""),
    "kommen": ("come", "آمدن", "gekommen", "kam kamen"),
    "kreuzen": ("cross", "ضربدر زدن", "gekreuzt", ""),
    "laden": ("load", "بار کردن", "geladen", "lädt lädst lud luden"),
    "lassen": ("let, leave", "گذاشتن", "gelassen", "lässt ließ ließen lass"),
    "laufen": ("run, walk", "دویدن، راه رفتن", "gelaufen", "läuft läufst lief liefen"),
    "legen": ("lay", "گذاشتن (خوابیده)", "gelegt", ""),
    "leihen": ("lend", "قرض دادن", "geliehen", "lieh liehen"),
    "lernen": ("learn", "یاد گرفتن", "gelernt", ""),
    "lesen": ("read", "خواندن", "gelesen", "liest lies las lasen"),
    "machen": ("make, do", "کردن، ساختن", "gemacht", ""),
    "melden": ("report", "گزارش دادن", "gemeldet", ""),
    "nehmen": ("take", "گرفتن", "genommen", "nimmt nimmst nimm nahm nahmen"),
    "ordnen": ("put in order", "مرتب کردن", "geordnet", ""),
    "packen": ("pack", "بستن، چیدن", "gepackt", ""),
    "passen": ("fit", "جور بودن", "gepasst", ""),
    "probieren": ("try", "امتحان کردن", "probiert", ""),
    "räumen": ("clear", "جمع کردن", "geräumt", ""),
    "rechnen": ("calculate", "حساب کردن", "gerechnet", ""),
    "reisen": ("travel", "سفر کردن", "gereist", ""),
    "reißen": ("tear", "پاره کردن", "gerissen", "riss rissen"),
    "richten": ("set up, direct", "تنظیم کردن", "gerichtet", ""),
    "rufen": ("call", "صدا زدن", "gerufen", "rief riefen"),
    "ruhen": ("rest", "آرام گرفتن", "geruht", ""),
    "sagen": ("say", "گفتن", "gesagt", ""),
    "schalten": ("switch", "کلید زدن", "geschaltet", ""),
    "schauen": ("look", "نگاه کردن", "geschaut", ""),
    "schicken": ("send", "فرستادن", "geschickt", ""),
    "schlafen": ("sleep", "خوابیدن", "geschlafen", "schläft schläfst schlief schliefen"),
    "schlagen": ("hit", "زدن", "geschlagen", "schlägt schlägst schlug schlugen"),
    "schließen": ("shut, lock", "بستن", "geschlossen", "schloss schlossen"),
    "schneiden": ("cut", "بریدن", "geschnitten", "schnitt schnitten"),
    "schreiben": ("write", "نوشتن", "geschrieben", "schrieb schrieben"),
    "sehen": ("see", "دیدن", "gesehen", "sieht siehst sieh sah sahen"),
    "setzen": ("set, put", "گذاشتن، نشاندن", "gesetzt", ""),
    "spielen": ("play", "بازی کردن", "gespielt", ""),
    "sprechen": ("speak", "حرف زدن", "gesprochen", "spricht sprichst sprich sprach sprachen"),
    "springen": ("jump", "پریدن", "gesprungen", "sprang sprangen"),
    "stecken": ("stick, put", "فرو کردن", "gesteckt", ""),
    "stehen": ("stand", "ایستادن", "gestanden", "stand standen"),
    "steigen": ("climb", "بالا رفتن، پا گذاشتن", "gestiegen", "stieg stiegen"),
    "stellen": ("put, stand", "گذاشتن (ایستاده)", "gestellt", ""),
    "suchen": ("search", "دنبال گشتن", "gesucht", ""),
    "tanken": ("get petrol", "بنزین زدن", "getankt", ""),
    "tauschen": ("swap", "عوض کردن", "getauscht", ""),
    "teilen": ("share, divide", "تقسیم کردن", "geteilt", ""),
    "tragen": ("carry", "حمل کردن", "getragen", "trägt trägst trug trugen"),
    "treffen": ("meet", "ملاقات کردن", "getroffen", "trifft triffst triff traf trafen"),
    "treten": ("step", "پا گذاشتن", "getreten", "tritt trittst trat traten"),
    "trinken": ("drink", "نوشیدن", "getrunken", "trank tranken"),
    "trocknen": ("dry", "خشک کردن", "getrocknet", ""),
    "tun": ("do", "انجام دادن", "getan", "tut tust tue tat taten"),
    "wachen": ("be awake", "بیدار بودن", "gewacht", ""),
    "warten": ("wait", "صبر کردن", "gewartet", ""),
    "waschen": ("wash", "شستن", "gewaschen", "wäscht wäschst wusch wuschen"),
    "wechseln": ("change", "عوض کردن", "gewechselt", "wechsle"),
    "weisen": ("point", "نشان دادن", "gewiesen", "wies wiesen"),
    "werfen": ("throw", "پرت کردن", "geworfen", "wirft wirfst wirf warf warfen"),
    "zahlen": ("pay", "پرداختن", "gezahlt", ""),
    "ziehen": ("pull, move", "کشیدن، نقل مکان", "gezogen", "zog zogen"),
    "gucken": ("look", "نگاه کردن", "geguckt", ""),
    "klären": ("clear", "روشن کردن (موضوع)", "geklärt", ""),
    "lehnen": ("lean", "تکیه دادن", "gelehnt", ""),
    "leiten": ("guide", "هدایت کردن", "geleitet", ""),
    "schaffen": ("create", "به وجود آوردن", "geschafft", "schuf schufen"),
    "stimmen": ("be right; vote", "درست بودن؛ رأی دادن", "gestimmt", ""),
    "wählen": ("choose", "انتخاب کردن", "gewählt", ""),
    "zeigen": ("show", "نشان دادن", "gezeigt", ""),
    # Only needed for listed verbs, whose explanation names the base itself.
    "bereiten": ("make ready", "آماده کردن", "bereitet", ""),
    "spiegeln": ("mirror", "بازتاب دادن", "gespiegelt", ""),
}
# Look like prefix + verb, but are something else.
_NOT_SEPARABLE = {"zufahren", "heranziehen"}


def _finite(base: str, irregular: str) -> set[str]:
    stem = base[:-2] if base.endswith("en") else base[:-1]
    forms = {base, stem, stem + "e", stem + "t", stem + "st", stem + "et", stem + "est",
             stem + "te", stem + "ten", stem + "ete", stem + "eten"}
    return forms | set(irregular.split())


_BASE_OF_FORM: dict[str, set[str]] = {}
for _b, (_en, _fa, _part, _irr) in _BASES.items():
    for _f in _finite(_b, _irr):
        _BASE_OF_FORM.setdefault(_f, set()).add(_b)
_BASE_OF_PARTICIPLE = {v[2]: b for b, v in _BASES.items()}
_LISTED = {(v["prefix"], v["base"]): name for name, v in VERBS.items()}
_ALL_PREFIXES = sorted(set(_OPEN_PREFIXES) | {v["prefix"] for v in VERBS.values()}, key=len, reverse=True)

_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüß]+")


def _known(prefix: str, base: str) -> bool:
    if (prefix, base) in _LISTED:
        return True
    return prefix in _OPEN_PREFIXES and base in _BASES and prefix + base not in _NOT_SEPARABLE


def _joined(word: str, forms: bool) -> tuple[str, str] | None:
    """The halves of a verb written as one word: the infinitive, and with
    *forms* also "aufgemacht", "aufzumachen" and "(dass er es) aufmacht"."""
    for prefix in _ALL_PREFIXES:
        rest = word[len(prefix):]
        if not word.startswith(prefix) or not rest:
            continue
        if _known(prefix, rest):
            return prefix, rest
        if not forms:
            continue
        if rest.startswith("zu") and _known(prefix, rest[2:]):
            return prefix, rest[2:]
        base = _BASE_OF_PARTICIPLE.get(rest)
        if base and _known(prefix, base):
            return prefix, base
        # A bare stem is too short to trust: "Vorstand", "Anfang", "Zufall".
        for base in sorted(_BASE_OF_FORM.get(rest, ())):
            if _known(prefix, base) and rest[-1:] in "te":
                return prefix, base
    return None


def find_separable_verb(text: str, sentence: bool = True) -> dict | None:
    """{"prefix", "base"} of the first separable verb in *text*, else None.
    With sentence=False *text* is a dictionary entry ("sich anziehen",
    "das Licht anmachen"), so only infinitives count."""
    text = re.sub(r"\([^()]*\)", " ", text or "").replace("|", "").replace("·", "")
    for clause in re.split(r"[,.;:!?–—\n/\"„“”»«]", text):
        words = _WORD_RE.findall(clause)
        if not words:
            continue
        # Split: the prefix closes the clause, its verb stands before it.
        last = words[-1]
        if sentence and len(words) > 1 and last in _ALL_PREFIXES:
            # Nearest verb first: "Er geht nach Hause und schläft ein."
            for word in reversed(words[:-1]):
                # A capital inside the sentence is a noun ("die Sage … vor").
                if word[0].isupper() and word is not words[0]:
                    continue
                for base in sorted(_BASE_OF_FORM.get(word.lower(), ())):
                    listed = (last, base) in _LISTED
                    if listed or (last not in _WORDLIKE and _known(last, base)):
                        return {"prefix": last, "base": base}
        for i, word in enumerate(words):
            if word[0].isupper() and not (i == 0 and (len(words) == 1 or sentence)):
                continue
            halves = _joined(word.lower(), forms=sentence)
            if halves:
                return {"prefix": halves[0], "base": halves[1]}
    return None


def _halves(prefix: str, base: str, lang: str) -> str:
    """The explanation of a verb the topic doesn't list: both meanings."""
    if prefix not in _PREFIX_MEANING or base not in _BASES:
        return ""
    meaning = _BASES[base][0 if lang == "English" else 1]
    return f"{prefix} = {_PREFIX_MEANING[prefix][lang]} + {base} = {meaning}"


def separable_hint(text: str, back_language: str = "English", sentence: bool = True) -> dict | None:
    """The {"pattern", "explanation"} grammar hint for *text*. The explanation
    is "" for a back language we have no wording for."""
    found = find_separable_verb(text, sentence)
    if not found:
        return None
    prefix, base = found["prefix"], found["base"]
    lang = (back_language or "English").strip().capitalize()
    explanation = ""
    if lang in ("English", "Persian"):
        name = _LISTED.get((prefix, base))
        explanation = VERBS[name][lang] if name else _halves(prefix, base, lang)
    return {"pattern": f"{prefix} + {base}", "explanation": explanation[:300]}


def add_separable_hint(
    hints: list[dict], text: str, card_type: str, back_language: str = "English",
) -> list[dict]:
    """*hints* plus the separable-verb hint. When the learner already wrote
    the same split, theirs stays and only gets our explanation if it has none.
    Our own side-by-side text gives way once the topic explains the verb."""
    if card_type in ("grammar", "adjective", "adverb", "preposition"):
        return hints
    auto = separable_hint(text, back_language, sentence=card_type in ("sentence", "connector"))
    if not auto:
        return hints

    def key(pattern: str) -> str:
        return re.sub(r"[^a-zäöüß]", "", (pattern or "").lower())

    ours = {""} | {_halves(*auto["pattern"].split(" + "), lang) for lang in ("English", "Persian")}
    out, named = [], False
    for h in hints:
        if key(h.get("pattern", "")) == key(auto["pattern"]):
            named = True
            if auto["explanation"] and (h.get("explanation") or "") in ours:
                h = {**h, "explanation": auto["explanation"]}
        out.append(h)
    return out if named or len(out) >= 5 else [*out, auto]


def backfill(Card, dry_run: bool = False) -> int:
    """Add the hint to every existing German card that lacks it, and the
    topic's explanation where only the side-by-side text stood; returns how
    many changed. Only grammar_hints is written: no scheduling, no edit time.
    Used by a data migration, so *Card* may be the historical model."""
    from apps.decks.views import guess_back_language

    changed = 0
    cards = Card.objects.filter(language="de") | Card.objects.filter(language="", deck__language="de")
    for deck_id in sorted(set(cards.values_list("deck_id", flat=True))):
        rows = list(cards.filter(deck_id=deck_id).only("id", "front", "back", "card_type", "grammar_hints"))
        back_language = guess_back_language([c.back for c in rows], "de") or "English"
        todo = []
        for card in rows:
            hints = add_separable_hint(card.grammar_hints or [], card.front, card.card_type, back_language)
            if hints != (card.grammar_hints or []):
                card.grammar_hints = hints
                todo.append(card)
        if todo and not dry_run:
            Card.objects.bulk_update(todo, ["grammar_hints"], batch_size=200)
        changed += len(todo)
    return changed
