"""Turn a pasted book section into structured draft cards.

Uses the Gemini REST API when GEMINI_API_KEY is configured; otherwise falls
back to a deterministic line parser so the Import flow works offline/in dev.
The output is a list of *draft* card dicts — never persisted here. The user
reviews/edits them on the Import page and then commits via /api/cards/bulk/.
"""
from __future__ import annotations

import base64
import json
import logging
import random
import re
from concurrent.futures import ThreadPoolExecutor

import requests
from django.conf import settings

from apps.cards.word_order import clean as clean_word_order
from apps.cards.word_order import parse_annotation as parse_connector_annotation

from .form_groups import extract_groups, group_card
from .separable_verbs import add_separable_hint
from .zu_infinitive import add_zu_hint

logger = logging.getLogger(__name__)


def _log_gemini_failure(where: str, exc: Exception) -> None:
    """Gemini failures degrade silently to fallbacks, so at least leave a trace
    in the server log (e.g. a revoked key returns 403 on every call)."""
    detail = ""
    resp = getattr(exc, "response", None)
    if resp is not None:
        try:
            err = resp.json().get("error", {})
            detail = f"{resp.status_code} {err.get('status', '')}: {str(err.get('message', ''))[:200]}"
        except Exception:  # noqa: BLE001
            detail = f"{resp.status_code}"
    logger.warning("Gemini %s failed: %s %s", where, exc.__class__.__name__, detail)

ALLOWED_TYPES = {
    "vocab", "sentence", "grammar", "verb", "adjective", "adverb", "preposition", "perfekt", "connector",
}

# The part-of-speech rules, shared by every prompt that has to classify a word,
# so the same wording drives bulk import, single-card enrich and the Telegram
# lookup. Kept verbatim in one place — the classification drifts when each
# prompt phrases it slightly differently.
_TYPE_RULES = """Single words: classify by part of speech — a verb (infinitive \
or conjugated) -> "verb"; an adjective, including one used adverbially like \
"kompliziert" or "schnell" -> "adjective"; a word that can ONLY be an adverb, \
never inflected before a noun, like "gestern" or "sehr" -> "adverb"; a \
preposition like "wegen", "trotz" or "mit" -> "preposition"; anything else \
(nouns above all) -> "vocab". Full example sentences -> "sentence"; \
rules/patterns -> "grammar". Pick the single most useful role when a word has \
more than one. A German verb given TOGETHER with its Perfekt form \
("kaufen — habe…gekauft", "gehen — bin … gegangen") -> "perfekt"."""
ALLOWED_ARTICLES = {"none", "der", "die", "das", "plural"}

_PROMPT = """You are a language-learning flashcard generator. Convert the text \
below (a section of a {language_name} coursebook or a word list) into \
spaced-repetition cards.

Return ONLY a JSON array. Each element has these keys:
{language_key}- "card_type": one of "vocab", "sentence", "grammar", "verb", "adjective", \
"adverb", "preposition", "perfekt", "connector". {type_rules}
- "front": the prompt shown first (the {language_name} term/sentence, or for \
grammar a cloze prompt using ___ for the gap). Copy it from the text in the \
language it is written in — NEVER translate the front into another language. \
{front_rule}
- "synonyms": array of {language_name} synonyms of the front term. In the text, \
"=" joins synonyms: "start = begin = commence" is ONE card with front "start" \
and synonyms ["begin", "commence"]. Never put a synonym in "back" and never \
split synonyms into separate cards. Empty array when there are none. \
{synonym_rule}
- "back": the answer, written in {back_language}: a concise translation of the \
front (or the form that fills the grammar gap). ALWAYS fill it — when the text \
gives only the word, translate it yourself; never leave "back" empty. If the \
text already gives a meaning after ":" or a dash, use it (translated into \
{back_language} if it is in another language). Keep alternative meanings \
separated by " / " or "=" together in "back", joined by ", ".
- "reading": phonetic transcription / pronunciation of the front (IPA-ish or \
simple), or "" if not applicable.
{noun_rules}
- "example": a short {language_name} example sentence using the item, or "".
- "notes": for grammar cards, a one-line rule explanation; else "".
- "tags": array of short topic tags (lowercase), may be empty.
- "grammar_hints": text in parentheses after an item is a grammar hint, e.g. \
"Ich komme zu dir. (zu + Person)". REMOVE it from "front" (and never translate \
it into "back"), and return one object per parenthetical: {{"pattern": the \
text inside the parentheses exactly as written, "explanation": ONE short, \
beginner-friendly line in {back_language} explaining the grammar it points \
to, e.g. "zu + a person: going to someone — zu always takes the Dativ (zu \
dir, zum Arzt)"}}. [] when the item has no parentheses.

"perfekt" cards drill a German verb's Perfekt form and override the rules \
above: "front" is the infinitive exactly as written (keep a "." that marks a \
separable prefix, e.g. "an.rufen"); "back" is the Perfekt form in GERMAN, never \
translated, as the ich-form auxiliary + " … " + Partizip II — "habe … gekauft", \
"bin … gegangen" (copy it from the text, only normalising the spacing); \
"example" is a short natural German sentence in the Perfekt using the verb \
("Ich habe gestern Brot gekauft."); "notes" is the verb's meaning in \
{back_language}; "reading" "", "article" "none", "plural" "".

"connector" cards drill the German word order a connector forces. Use it for \
a German sentence of two clauses joined by a connector (aber, denn, und, \
oder, sondern, deshalb, sonst, dann, danach, trotzdem, weil, wenn, dass, \
obwohl, …) when the text annotates its word order in parentheses — "(aber = \
Position 0, Verb gehe = Position 2)", "(weil = Nebensatz, Verb bin am Ende)" \
— or the text is plainly a list of connector examples. For these: "front" is \
the full sentence WITHOUT the parenthetical; "back" its translation into \
{back_language}; "grammar_hints" []; "example" ""; and add "word_order": \
{{"group": "pos0" (aber, denn, und, oder, sondern — the connector stands \
before the clause, normal word order follows), "pos1" (deshalb, sonst, dann, \
danach, trotzdem — the connector takes Position 1, so the verb comes before \
the subject) or "sub" (weil, wenn, dass, obwohl — subordinate clause, \
conjugated verb at the end); "connector": the connector as written; "verb": \
the conjugated verb whose position it controls, as written; "clause1": the \
OTHER clause as a standalone sentence in normal word order; "clause2": the \
connector's clause as a standalone main clause in normal word order WITHOUT \
the connector ("Ich gehe früh schlafen." for "Deshalb gehe ich früh \
schlafen", "Ich bin krank." for "weil ich krank bin")}}. Follow the \
annotation when there is one. Other cards have no "word_order".

In a word list every non-empty line is exactly one card, in the same order. \
"Programmierer/in" is one card (masculine/feminine forms), not two. Do not add \
cards for words that are not in the text. Output strictly valid JSON, no \
markdown fences, no commentary.

TEXT:
{text}
"""

# German-only noun handling (articles, plurals, sentence genders). Used as-is
# for German decks, gated per card when the language is unknown, and replaced
# by _NOUN_RULES_PLAIN for every other language — an English deck must never
# get der/die/das.
_NOUN_RULES_DE = """- "article": for a German noun one of "der","die","das","plural"; \
otherwise "none".
- "plural": for a German noun, its plural WITH the plural article (e.g. "die \
Besprechungen"). The text may give it in dictionary notation after a comma: \
"Besprechung,-en" -> "die Besprechungen", "Tisch, -e" -> "die Tische", \
"Haus, ¨-er" -> "die Häuser". "" if not a noun.
- "genders": ONLY for German "sentence" and "grammar" cards (else []): one \
object per noun in the front, in order of appearance, with "noun" (exactly as \
written), "gender" (its TRUE dictionary gender — one of "der","die","das",\
"plural" — NOT the case-inflected article; e.g. in "Ich gebe der Frau das \
Buch", Frau is "die"), "article" (the article/determiner as written before \
it, or ""), "case" ("Nominativ","Akkusativ","Dativ" or "Genitiv"), "reason" \
(a short beginner-friendly English explanation of why that case is used) and \
"trigger" (the exact word that forces the case — the preposition or governing \
verb — or "" for a plain subject)."""

_NOUN_RULES_PLAIN = """- "article": always "none" ({language_name} has no grammatical gender \
articles to learn here).
- "plural": "" (leave empty).
- "genders": [] (always empty)."""

_FRONT_RULE_DE = """For a single German noun, WITHOUT the article and without \
dictionary plural notation like ",-en" (that goes in "plural"). A phrase that \
shows a grammar point, like "die Tür der Klasse (Genitiv für Nomen)", is a \
"sentence" card, not a noun: keep every word of it, the first article too, \
with "article" "none"."""

_SYNONYM_RULE_DE = """German noun synonyms keep their OWN article (it may \
differ from the front's gender) and drop plural notation: "die Besprechung,-en \
= die Sitzung,-en = das Meeting" -> front "Besprechung", synonyms ["die \
Sitzung", "das Meeting"]. If a German noun synonym has no article, add it."""

_LANGUAGE_KEY_AUTO = """- "language": the language of the front: "de" for German, "en" for \
English, "" for anything else. Apply the German-only rules below ONLY to \
cards whose language is "de".
"""


def _parse_prompt(text: str, language: str, back_language: str) -> str:
    german = language == "de"
    unknown = language not in ("de", "en")
    rich = german or unknown  # German rules apply (gated per card if unknown)
    return _PROMPT.format(
        language_name=_LANG_NAMES.get(language, "the target language"),
        language_key=_LANGUAGE_KEY_AUTO if unknown else "",
        back_language=back_language,
        type_rules=_TYPE_RULES,
        front_rule=_FRONT_RULE_DE if rich else "",
        synonym_rule=_SYNONYM_RULE_DE if rich else "",
        noun_rules=_NOUN_RULES_DE if rich else _NOUN_RULES_PLAIN.replace(
            "{language_name}", _LANG_NAMES.get(language, "this language")
        ),
        text=text[:12000],
    )

_LANG_NAMES = {"de": "German", "en": "English", "": "the target language"}

_ENRICH_PROMPT = """For the {language_name} {card_type} below, return ONLY a JSON \
object (no markdown, no commentary) with these keys:
- "card_type": what the text actually is, which may differ from the label above \
— one of "vocab", "sentence", "grammar", "verb", "adjective", "adverb", \
"preposition". {type_rules}
- "back": a concise translation / meaning written in {back_language}.
- "reading": phonetic transcription (IPA) of the {language_name} text, or "".
- "article": for a {language_name} noun one of "der","die","das","plural"; \
otherwise "none".
- "plural": for a noun, its plural form WITH the plural article (e.g. \
"die Tische"); "" if not a noun or it has no plural.
- "example": one short, natural example sentence in {language_name}, or "".

TEXT: {front}
"""


_ENRICH_PERFEKT_PROMPT = """For the German verb below, return ONLY a JSON object \
(no markdown, no commentary) with these keys:
- "back": its Perfekt form in German as the ich-form auxiliary + " … " + \
Partizip II, e.g. "habe … gekauft", "bin … gegangen", "habe … angerufen". \
Never translate it.
- "example": one short, natural German sentence in the Perfekt using the verb.
- "notes": the verb's meaning in {back_language}.

VERB: {front}
"""


def _enrich_perfekt_with_gemini(front: str, back_language: str) -> dict:
    prompt = _ENRICH_PERFEKT_PROMPT.format(
        back_language=(back_language or "English").strip(), front=front[:200],
    )
    raw = _gemini_text(prompt, timeout=30, temperature=0.2)
    obj = _extract_json_object(raw)
    back = str(obj.get("back", "")).strip()
    return {
        "card_type": "perfekt",
        "back": format_perfekt(back) or back,
        "reading": "",
        "article": "none",
        "plural": "",
        "example": str(obj.get("example", "")).strip(),
        "notes": str(obj.get("notes", "")).strip(),
    }


_EXPLAIN_HINTS_PROMPT = """A language learner's flashcard shows the {language_name} text \
below, with grammar hints the learner wrote in parentheses. For each hint, write \
ONE short, beginner-friendly line in {back_language} explaining the grammar it \
points to, as used in the text. Return ONLY a JSON object: {{"explanations": \
["…", …]}} — one string per hint, in the same order.

TEXT: {front}
HINTS: {hints}
"""


def explain_grammar_hints(
    front: str, patterns: list[str], language: str = "", back_language: str = "English",
) -> list[dict]:
    """One-line explanations for "(zu + Person)"-style hints. Returns
    [{"pattern", "explanation"}]; explanations stay "" when the AI fails."""
    patterns = [str(p).strip()[:120] for p in patterns if str(p).strip()][:5]
    if not patterns:
        return []
    explanations: list = []
    if settings.GEMINI_API_KEY:
        try:
            raw = _gemini_text(
                _EXPLAIN_HINTS_PROMPT.format(
                    language_name=_LANG_NAMES.get(language, "the target language"),
                    back_language=(back_language or "English").strip(),
                    front=(front or "")[:500],
                    hints=json.dumps(patterns, ensure_ascii=False),
                ),
                timeout=30, temperature=0.2,
            )
            explanations = _extract_json_object(raw).get("explanations") or []
        except Exception as exc:  # noqa: BLE001
            _log_gemini_failure("explain-hints", exc)
    if not isinstance(explanations, list):
        explanations = []
    return [
        {"pattern": p, "explanation": str(explanations[i]).strip()[:300] if i < len(explanations) else ""}
        for i, p in enumerate(patterns)
    ]


def enrich_card(
    front: str, language: str = "", card_type: str = "vocab", back_language: str = "English",
    previous_proposal: dict | None = None,
) -> dict:
    """Translate + add reading/article/example for a single term (Translate button).

    `back_language` is the language the translation ("back") is written in.
    `previous_proposal` — the {back, reading, article, plural, example} the user
    already saw — is only passed by the Telegram bot's Regenerate button (see
    apps.notifications.management.commands.poll_telegram_updates); it asks
    Gemini to genuinely reconsider the whole card rather than just repeating
    itself, and is otherwise omitted so this call is unchanged for every other
    caller (EnrichView, WordToCardView).
    """
    front = (front or "").strip()
    if not front:
        return {}
    if card_type == "perfekt":
        # A Perfekt card's "translation" is the verb's own Perfekt form.
        if not settings.GEMINI_API_KEY:
            return {"card_type": "perfekt"}
        try:
            return _enrich_perfekt_with_gemini(front, back_language)
        except Exception as exc:  # noqa: BLE001
            _log_gemini_failure("enrich-perfekt", exc)
            return {"card_type": "perfekt"}
    if settings.GEMINI_API_KEY:
        try:
            return _enrich_with_gemini(front, language, card_type, back_language, previous_proposal)
        except Exception as exc:  # noqa: BLE001 — degrade to local detection
            _log_gemini_failure("enrich", exc)
            return _enrich_fallback(front)
    return _enrich_fallback(front)


def _enrich_with_gemini(
    front: str, language: str, card_type: str, back_language: str,
    previous_proposal: dict | None = None,
) -> dict:
    assumed_type = card_type if card_type in ALLOWED_TYPES else "vocab"
    prompt = _ENRICH_PROMPT.format(
        language_name=_LANG_NAMES.get(language, "the target language"),
        back_language=(back_language or "English").strip(),
        card_type=assumed_type,
        type_rules=_TYPE_RULES,
        front=front[:500],
    )
    if previous_proposal:
        prompt += (
            "\n\nThe user already saw this full proposal and tapped Regenerate:\n"
            f'- Translation: "{previous_proposal.get("back", "")}"\n'
            f'- Reading: "{previous_proposal.get("reading", "")}"\n'
            f'- Article: "{previous_proposal.get("article", "")}"\n'
            f'- Plural: "{previous_proposal.get("plural", "")}"\n'
            f'- Example: "{previous_proposal.get("example", "")}"\n'
            "Reconsider the whole card honestly, not just the translation — keep whatever is "
            "already correct, but genuinely rethink anything that could be better (a different "
            "nuance, a more natural reading, a clearer example). Never change something just to "
            "look different, and never make it worse."
        )
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.5 if previous_proposal else 0.2,
            "responseMimeType": "application/json",
        },
    }
    res = requests.post(url, json=payload, timeout=30)
    res.raise_for_status()
    raw = res.json()["candidates"][0]["content"]["parts"][0]["text"]
    obj = _extract_json_object(raw)
    article = obj.get("article") if obj.get("article") in ALLOWED_ARTICLES else _detect_article(front)
    return {
        # The detected part of speech, falling back to whatever the caller
        # assumed. Callers are free to ignore it.
        "card_type": obj.get("card_type") if obj.get("card_type") in ALLOWED_TYPES else assumed_type,
        "back": str(obj.get("back", "")).strip(),
        "reading": str(obj.get("reading", "")).strip(),
        "article": article,
        "plural": str(obj.get("plural", "")).strip(),
        "example": str(obj.get("example", "")).strip(),
    }


_ENRICH_OPTIONS_PROMPT = """For the {language_name} {card_type} below, return ONLY a JSON \
object (no markdown, no commentary) with these keys:
- "card_type": what the text actually is, which may differ from the label above \
— one of "vocab", "sentence", "grammar", "verb", "adjective", "adverb", \
"preposition". {type_rules}
- "translations": a JSON array of up to {n} DIFFERENT plausible translations \
into {back_language}, ranked by likely correctness, each a short string.
- "pronunciations": a JSON array of up to {n} DIFFERENT plausible phonetic \
transcriptions (IPA or a simple respelling) of the {language_name} text, each \
a short string, or [] if not applicable.
- "article": for a {language_name} noun one of "der","die","das","plural"; \
otherwise "none".
- "plural": for a noun, its plural form WITH the plural article (e.g. \
"die Tische"); "" if not a noun or it has no plural.
- "example": one short, natural example sentence in {language_name}, or "".

TEXT: {front}
"""


def enrich_card_options(
    front: str, language: str = "", card_type: str = "vocab", back_language: str = "English", n: int = 3
) -> dict:
    """Like enrich_card, but offers several ranked translation and
    pronunciation candidates instead of committing to one — backs the
    Telegram bot's pick-one-or-type-your-own word lookup (see
    apps.notifications.management.commands.poll_telegram_updates).
    """
    front = (front or "").strip()
    assumed_type = card_type if card_type in ALLOWED_TYPES else "vocab"
    if not front:
        return {
            "card_type": assumed_type, "translations": [], "pronunciations": [],
            "article": "none", "plural": "", "example": "",
        }
    if settings.GEMINI_API_KEY:
        try:
            return _enrich_options_with_gemini(front, language, card_type, back_language, n)
        except Exception:  # noqa: BLE001 — degrade to manual entry
            pass
    fallback = _enrich_fallback(front)
    return {
        "card_type": assumed_type, "translations": [], "pronunciations": [],
        "article": fallback["article"], "plural": fallback["plural"], "example": fallback["example"],
    }


def _enrich_options_with_gemini(front: str, language: str, card_type: str, back_language: str, n: int) -> dict:
    assumed_type = card_type if card_type in ALLOWED_TYPES else "vocab"
    prompt = _ENRICH_OPTIONS_PROMPT.format(
        language_name=_LANG_NAMES.get(language, "the target language"),
        back_language=(back_language or "English").strip(),
        card_type=assumed_type,
        type_rules=_TYPE_RULES,
        n=n,
        front=front[:500],
    )
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    res = requests.post(url, json=payload, timeout=30)
    res.raise_for_status()
    raw = res.json()["candidates"][0]["content"]["parts"][0]["text"]
    obj = _extract_json_object(raw)
    article = obj.get("article") if obj.get("article") in ALLOWED_ARTICLES else _detect_article(front)
    return {
        "card_type": obj.get("card_type") if obj.get("card_type") in ALLOWED_TYPES else assumed_type,
        "translations": _dedupe_strings(obj.get("translations"), n),
        "pronunciations": _dedupe_strings(obj.get("pronunciations"), n),
        "article": article,
        "plural": str(obj.get("plural", "")).strip(),
        "example": str(obj.get("example", "")).strip(),
    }


def _dedupe_strings(values, n: int) -> list[str]:
    if not isinstance(values, list):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for v in values:
        s = str(v).strip()
        if s and s not in seen:
            seen.add(s)
            out.append(s)
        if len(out) >= n:
            break
    return out


def _extract_json_object(raw: str) -> dict:
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    try:
        val = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
        val = json.loads(match.group(0)) if match else {}
    return val if isinstance(val, dict) else {}


def _detect_article(front: str) -> str:
    m = re.match(r"\s*(der|die|das)\s+\S", front, flags=re.IGNORECASE)
    return m.group(1).lower() if m else "none"


def _enrich_fallback(front: str) -> dict:
    """No LLM: at least pull a leading der/die/das so the colour works."""
    return {"back": "", "reading": "", "article": _detect_article(front), "plural": "", "example": ""}


_IMAGE_QUERY_PROMPT = """A language-flashcard app wants to auto-attach a small \
illustrative photo to this {language_name} {card_type} card.
Front: "{front}"
Meaning: "{back}"

Decide whether a photo could unambiguously depict this specific meaning. Concrete \
objects, animals, places, foods, and physical actions usually can. Days of the \
week, numbers, abstract concepts, emotions, grammar/function words, and terms \
whose most common photos online are unrelated to this meaning (e.g. a proper \
noun that collides with an event or brand name) usually can NOT — be honest and \
default to false when unsure, rather than risking a misleading picture.

If depictable, phrase the query so the item itself is the obvious, sole subject \
— prefer "glass of milk" over "breakfast table with milk", "red apple" over \
"fruit basket" — since a busy multi-object scene is as misleading here as an \
unrelated picture.

Return ONLY JSON (no markdown, no commentary):
{{"depictable": true|false, "query": "<if depictable, a short unambiguous \
English image-search phrase naming this single item as the sole subject; \
otherwise \"\">"}}
"""


def image_search_query(front: str, back: str, language: str = "", card_type: str = "vocab") -> str:
    """Ask Gemini whether `front`/`back` is something a photo can reliably
    depict and, if so, for a short unambiguous English image-search phrase.
    Returns "" (skip the image) when it isn't depictable, no GEMINI_API_KEY is
    configured, or the call fails — auto-picture-suggestion is best-effort and
    must never block card creation. Backs apps.cards.image_search
    .find_and_attach_thumbnail, shared by the web "find image" button and the
    Telegram bot's word wizard.
    """
    front = (front or "").strip()
    if not front or not settings.GEMINI_API_KEY:
        return ""
    try:
        prompt = _IMAGE_QUERY_PROMPT.format(
            language_name=_LANG_NAMES.get(language, "the target language"),
            card_type=card_type if card_type in ALLOWED_TYPES else "vocab",
            front=front[:200],
            back=(back or "")[:200],
        )
        obj = _extract_json_object(_gemini_text(prompt, timeout=20, temperature=0.0))
        if not obj.get("depictable"):
            return ""
        return str(obj.get("query", "")).strip()
    except Exception:  # noqa: BLE001 — degrade to no image
        return ""


_MNEMONIC_PROMPT = """A language learner is stuck on this {language_name} {card_type} \
card and wants a memory aid to make it stick.
Front: "{front}"
Meaning: "{back}"

Give ONE short, vivid memory trick — a mnemonic association, a sound-alike, a \
vivid mini-scene, or a clever way to link the form to the meaning. Write it in \
English, 1-2 sentences, no preamble like "Here's a mnemonic:".

Return ONLY JSON (no markdown, no commentary): {{"mnemonic": "<the memory aid>"}}
"""


def mnemonic_for(front: str, back: str, language: str = "", card_type: str = "vocab") -> str:
    """Ask Gemini for a short memory aid specific to this card. Returns "" when
    no GEMINI_API_KEY is configured or the call fails — best-effort, callers
    cache a non-empty result and never re-ask for the same card (see
    apps.cards.views.CardMnemonicView)."""
    front = (front or "").strip()
    if not front or not settings.GEMINI_API_KEY:
        return ""
    try:
        prompt = _MNEMONIC_PROMPT.format(
            language_name=_LANG_NAMES.get(language, "the target language"),
            card_type=card_type if card_type in ALLOWED_TYPES else "vocab",
            front=front[:200],
            back=(back or "")[:200],
        )
        obj = _extract_json_object(_gemini_text(prompt, timeout=20, temperature=0.7))
        return str(obj.get("mnemonic", "")).strip()
    except Exception:  # noqa: BLE001 — best-effort, never block the request
        return ""


_CONJUGATE_PROMPT = """You are a language teacher. Conjugate the {language_name} \
verb below across the situations/tenses a learner needs. Return ONLY a JSON \
object (no markdown, no commentary):
- "back": a concise meaning of the verb written in {back_language} (e.g. \
"to make / to do"), or "".
- "conjugations": an ordered JSON array. Each element is an object:
  - "tense": the name of the situation/tense. Use EXACTLY one of these labels, \
with no additions, no pronouns and no parentheses — for German: "Infinitiv", \
"Präsens", "Präteritum", "Perfekt", "Futur I", "Imperativ", "Konjunktiv II"; \
for English: "base form", "present (3rd person)", "past simple", \
"past participle", "-ing form".
  - "form": the {language_name} conjugated form, using a natural example \
subject where helpful (e.g. "er macht", "er hat gemacht").
  - "meaning": the {back_language} equivalent of that exact form (e.g. \
"he makes", "he has made").
Cover the most useful forms for a learner (aim for 4-6), at most one row per \
label. Be accurate.

VERB: {front}
"""


def conjugate_verb(front: str, language: str = "", back_language: str = "English") -> dict:
    """Return conjugations for a verb card (the "Fill conjugations" button).

    ``{"back": str, "conjugations": [{"tense","form","meaning"}]}``. Degrades to
    an empty result if no key is configured or the call fails.
    """
    front = (front or "").strip()
    if not front or not settings.GEMINI_API_KEY:
        return {"back": "", "conjugations": []}
    try:
        prompt = _CONJUGATE_PROMPT.format(
            language_name=_LANG_NAMES.get(language, "the target language"),
            back_language=(back_language or "English").strip(),
            front=front[:200],
        )
        obj = _extract_json_object(_gemini_text(prompt, timeout=45))
    except Exception:  # noqa: BLE001 — degrade gracefully
        return {"back": "", "conjugations": []}
    return {
        "back": str(obj.get("back", "")).strip(),
        "conjugations": _clean_conjugations(obj.get("conjugations"), language),
    }


# Canonical German tense labels in the order a learner wants to read them. The
# prompt asks for these exact strings, but the model still drifts ("Präsens
# (er/sie/es)", "Perfekt / Partizip II", "present tense"), which makes every verb
# card look slightly different. Labels are normalised server-side instead.
_DE_TENSE_ORDER = [
    "Infinitiv",
    "Präsens",
    "Präteritum",
    "Perfekt",
    "Futur I",
    "Imperativ",
    "Konjunktiv II",
]

_DE_TENSE_ALIASES = {
    "infinitiv": "Infinitiv",
    "infinitive": "Infinitiv",
    "grundform": "Infinitiv",
    "prasens": "Präsens",
    "present": "Präsens",
    "gegenwart": "Präsens",
    "prateritum": "Präteritum",
    "imperfekt": "Präteritum",
    "vergangenheit": "Präteritum",
    "past": "Präteritum",
    "perfekt": "Perfekt",
    "partizip ii": "Perfekt",
    "partizip 2": "Perfekt",
    "partizip perfekt": "Perfekt",
    "futur": "Futur I",
    "futur i": "Futur I",
    "futur 1": "Futur I",
    "zukunft": "Futur I",
    "imperativ": "Imperativ",
    "befehlsform": "Imperativ",
    "konjunktiv": "Konjunktiv II",
    "konjunktiv ii": "Konjunktiv II",
    "konjunktiv 2": "Konjunktiv II",
}

# "Präsens (er/sie/es)" -> "Präsens"; also drops a trailing " - 3rd person".
_TENSE_SUFFIX_RE = re.compile(r"\s*[\(\[/–—-].*$")

_UMLAUT_FOLD = str.maketrans({"ä": "a", "ö": "o", "ü": "u", "ß": "s"})


def _canonical_tense(tense: str) -> str:
    """Map a free-form German tense label onto a canonical one.

    Unrecognised labels are returned unchanged so an unusual but correct tense is
    never silently dropped.
    """
    base = _TENSE_SUFFIX_RE.sub("", tense).strip()
    key = base.lower().translate(_UMLAUT_FOLD).strip(" .:")
    return _DE_TENSE_ALIASES.get(key, base or tense)


def _clean_conjugations(raw, language: str = "") -> list[dict]:
    """Coerce an LLM conjugation array into clean {tense, form, meaning} rows.

    For German the tense labels are normalised, de-duplicated and re-ordered so
    every verb card presents the same tidy ladder of forms.
    """
    out: list[dict] = []
    if not isinstance(raw, list):
        return out
    for it in raw:
        if not isinstance(it, dict):
            continue
        tense = str(it.get("tense", "")).strip()
        form = str(it.get("form", "")).strip()
        meaning = str(it.get("meaning", "")).strip()
        if not (tense or form or meaning):
            continue
        out.append({"tense": tense, "form": form, "meaning": meaning})
    if language != "de":
        return out

    deduped: dict[str, dict] = {}
    for row in out:
        row["tense"] = _canonical_tense(row["tense"])
        # First row wins: the model lists the most idiomatic form first.
        deduped.setdefault(row["tense"] or row["form"], row)
    order = {name: i for i, name in enumerate(_DE_TENSE_ORDER)}
    # Unknown labels keep their relative order and sort after the canonical ones.
    return sorted(deduped.values(), key=lambda r: order.get(r["tense"], len(order)))


_ANALYZE_PROMPT = """Analyse the German sentence below. For every noun, in order \
of appearance, return ONLY a JSON array; each element is an object with:
- "noun": the noun exactly as written in the sentence.
- "gender": the noun's TRUE dictionary gender — one of "der","die","das",\
"plural" — NOT the case-inflected article (e.g. in "Ich gebe der Frau das Buch", \
Frau is "die").
- "article": the article/determiner exactly as it appears before the noun \
(e.g. "der","den","dem","einen","das"), or "" if there is none.
- "case": the grammatical case of the noun phrase — one of "Nominativ",\
"Akkusativ","Dativ","Genitiv".
- "reason": a short, beginner-friendly English explanation of WHY that case is \
used (e.g. "subject of the sentence", "direct object of geben", "indirect \
object (to whom)", "after the preposition mit, which always takes Dativ").
- "trigger": the exact word, copied verbatim from the sentence, that FORCES \
this case — the preposition before the noun (e.g. "mit","für","in","aus") or \
the governing verb for an object; use "" for a plain subject (Nominativ).

Include only nouns. No markdown, no commentary.

SENTENCE: {text}
"""

_ANALYZE_ARTICLES = {"der", "die", "das", "plural"}
_ANALYZE_CASES = {"Nominativ", "Akkusativ", "Dativ", "Genitiv"}


def _clean_nouns(parsed) -> list[dict]:
    """Validate a model's per-noun analysis into the Card.genders shape."""
    nouns = []
    for it in parsed if isinstance(parsed, list) else []:
        if not isinstance(it, dict):
            continue
        noun = str(it.get("noun", "")).strip()
        if not noun or it.get("gender") not in _ANALYZE_ARTICLES:
            continue
        case = it.get("case") if it.get("case") in _ANALYZE_CASES else ""
        nouns.append(
            {
                "noun": noun,
                "gender": it.get("gender"),
                "article": str(it.get("article", "")).strip(),
                "case": case,
                "reason": str(it.get("reason", "")).strip(),
                "trigger": str(it.get("trigger", "")).strip(),
            }
        )
    return nouns


def analyze_german(text: str) -> dict:
    """Return each noun's true gender so a sentence can be coloured correctly,
    independent of grammatical case. {"nouns": [{"noun","gender"}], "source"}."""
    text = (text or "").strip()
    if not text:
        return {"nouns": [], "source": "empty"}
    if not settings.GEMINI_API_KEY:
        return {"nouns": [], "source": "no-key"}
    try:
        prompt = _ANALYZE_PROMPT.format(text=text[:1000])
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
        )
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
        }
        res = requests.post(url, json=payload, timeout=30)
        res.raise_for_status()
        raw = res.json()["candidates"][0]["content"]["parts"][0]["text"]
        parsed = _extract_json_array(raw)
        return {"nouns": _clean_nouns(parsed), "source": "gemini"}
    except Exception as exc:  # noqa: BLE001
        return {"nouns": [], "source": f"error:{exc.__class__.__name__}"}


# ---- Writing practice (topic suggestion + correction) ----
_WRITING_LANGS = {
    "de": "German", "en": "English", "fr": "French", "es": "Spanish",
    "it": "Italian", "fa": "Persian", "tr": "Turkish",
}


def _writing_lang_name(code: str) -> str:
    return _WRITING_LANGS.get(code, code or "the target language")


def _gemini_text(prompt: str, timeout: int = 30, temperature: float = 0.4) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature, "responseMimeType": "application/json"},
    }
    verify = getattr(settings, "GEMINI_VERIFY_SSL", True)
    res = requests.post(url, json=payload, timeout=timeout, verify=verify)
    res.raise_for_status()
    return res.json()["candidates"][0]["content"]["parts"][0]["text"]


_AUDIO_TRANSCRIBE_PROMPT = """Transcribe the {language_name} speech in this audio \
clip — it is a single word, phrase, or short sentence that a language learner \
said for a flashcard. Return ONLY JSON (no markdown, no commentary):
{{"text": "<the exact spoken word/phrase/sentence>", "kind": "word" or "sentence"}}
"kind" is "word" for a single word or short phrase, "sentence" for a full sentence.
"""


def transcribe_audio(audio_bytes: bytes, mime_type: str = "audio/ogg", language: str = "") -> dict:
    """Transcribe an audio clip (e.g. a Telegram voice message, OGG/Opus) into
    what was said, ready to drive the word/sentence card lookup. Returns
    {"text": str, "kind": "word"|"sentence"}; on failure (no API key, no audio,
    network/parse error) it degrades to {"text": "", "kind": "word"} so the
    caller can fall back to the typed-text path.

    The bytes are sent to Gemini directly via inline_data — the model ingests
    the audio natively, so there's no ffmpeg transcoding to install or run.
    mime_type must match the source container (audio/ogg for Telegram voices)."""
    if not audio_bytes or not settings.GEMINI_API_KEY:
        return {"text": "", "kind": "word"}
    prompt = _AUDIO_TRANSCRIBE_PROMPT.format(
        language_name=_LANG_NAMES.get(language, "the target language")
    )
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": mime_type or "audio/ogg",
                            "data": base64.b64encode(audio_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }
    verify = getattr(settings, "GEMINI_VERIFY_SSL", True)
    try:
        res = requests.post(url, json=payload, timeout=60, verify=verify)
        res.raise_for_status()
        raw = res.json()["candidates"][0]["content"]["parts"][0]["text"]
        obj = _extract_json_object(raw)
        text = str(obj.get("text", "")).strip()
        kind = "sentence" if obj.get("kind") == "sentence" else "word"
        return {"text": text, "kind": kind}
    except Exception:  # noqa: BLE001 — a Gemini hiccup degrades to the typed path
        logger.exception("Gemini audio transcription failed")
        return {"text": "", "kind": "word"}


_IMAGE_OCR_PROMPT = """Extract the {language_name} text visible in this photo — \
it is a single word, phrase, or short passage a language learner photographed \
(e.g. a book page, a label, a note). Return ONLY JSON (no markdown, no commentary):
{{"text": "<the exact text visible in the image>", "kind": "word" or "sentence"}}
"kind" is "word" for a single word or short phrase, "sentence" for a full \
sentence or passage. If the image contains no readable text, return \
{{"text": "", "kind": "word"}}.
"""


def extract_text_from_image(image_bytes: bytes, mime_type: str = "image/jpeg", language: str = "") -> dict:
    """Extract the text in a photo (e.g. a Telegram photo message) into what's
    written, ready to drive the word/sentence card lookup. Returns
    {"text": str, "kind": "word"|"sentence", "ok": bool, "status_code": int|None};
    on failure (no API key, no image, network/parse error) "text"/"kind"
    degrade to ""/"word" exactly as before, so the caller can fall back to
    the typed-text path — "ok"/"status_code" are additive, existing callers
    reading only "text"/"kind" (e.g. the Telegram bot) are unaffected.
    "ok" is True whenever Gemini was actually reached and answered, even if
    it reported no text; False when the call itself failed. "status_code" is
    the HTTP status when the failure was an HTTP error response (e.g. a
    caller may want to retry a 503 but not a 429), None otherwise.

    The bytes are sent to Gemini directly via inline_data — the same pattern
    transcribe_audio uses for voice, so there's no separate OCR service or
    image preprocessing step to install or run. mime_type must match the
    source container (image/jpeg for Telegram photos)."""
    if not image_bytes or not settings.GEMINI_API_KEY:
        return {"text": "", "kind": "word", "ok": False, "status_code": None}
    prompt = _IMAGE_OCR_PROMPT.format(
        language_name=_LANG_NAMES.get(language, "the target language")
    )
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {
                        "inline_data": {
                            "mime_type": mime_type or "image/jpeg",
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        }
                    },
                ]
            }
        ],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }
    verify = getattr(settings, "GEMINI_VERIFY_SSL", True)
    try:
        res = requests.post(url, json=payload, timeout=60, verify=verify)
        res.raise_for_status()
        raw = res.json()["candidates"][0]["content"]["parts"][0]["text"]
        obj = _extract_json_object(raw)
        text = str(obj.get("text", "")).strip()
        kind = "sentence" if obj.get("kind") == "sentence" else "word"
        return {"text": text, "kind": kind, "ok": True, "status_code": res.status_code}
    except requests.HTTPError as exc:
        logger.exception("Gemini image OCR failed")
        status_code = exc.response.status_code if exc.response is not None else None
        return {"text": "", "kind": "word", "ok": False, "status_code": status_code}
    except Exception:  # noqa: BLE001 — a Gemini hiccup degrades to the typed path
        logger.exception("Gemini image OCR failed")
        return {"text": "", "kind": "word", "ok": False, "status_code": None}


def writing_topic(language: str) -> dict:
    """Suggest one short writing-practice topic for a learner of `language`."""
    name = _writing_lang_name(language)
    if not settings.GEMINI_API_KEY:
        return {"topic": f"Schreibe über deinen Tag." if language == "de" else f"Write a short paragraph about your day.",
                "en": "Write a short paragraph about your day."}
    prompt = (
        f"Suggest ONE short, engaging writing-practice topic for a {name} learner "
        f"(about A2-B1 level). Return ONLY JSON: "
        f'{{"topic": "<the prompt written in {name}>", "en": "<English translation>"}}. '
        f"One concrete sentence. No markdown."
    )
    try:
        obj = _extract_json_object(_gemini_text(prompt))
        topic = str(obj.get("topic", "")).strip()
        if not topic:
            raise ValueError("empty")
        return {"topic": topic, "en": str(obj.get("en", "")).strip()}
    except Exception:  # noqa: BLE001
        return {"topic": f"Write a short paragraph in {name} about your weekend.", "en": ""}


_WRITING_TYPES = {
    "grammar", "spelling", "word order", "article", "case",
    "preposition", "vocabulary", "punctuation", "style", "agreement",
}


def writing_check(text: str, language: str) -> dict:
    """Return {feedback, issues:[{original, correction, type, explanation}]}."""
    text = (text or "").strip()
    if not text:
        return {"feedback": "", "issues": []}
    name = _writing_lang_name(language)
    if not settings.GEMINI_API_KEY:
        return {"feedback": "AI is not configured.", "issues": []}
    prompt = (
        f"You are a {name} writing tutor. Find the mistakes in the student's text below. "
        f"Return ONLY a JSON object:\n"
        f'{{"feedback": "<one short encouraging overall note in English>", '
        f'"issues": [{{"original": "<the exact problematic word/phrase/sentence copied from the text>", '
        f'"correction": "<the corrected {name} version>", '
        f'"type": "<one of: grammar, spelling, word order, article, case, preposition, vocabulary, punctuation, style, agreement>", '
        f'"explanation": "<one short English explanation of the mistake>"}}]}}\n'
        f"Only include real mistakes. If the text is correct, return an empty issues array. "
        f"No markdown, no commentary.\n\nTEXT:\n{text[:4000]}"
    )
    try:
        obj = _extract_json_object(_gemini_text(prompt, timeout=45))
    except Exception as exc:  # noqa: BLE001
        return {"feedback": "", "issues": [], "source": f"error:{exc.__class__.__name__}"}
    issues = []
    for it in obj.get("issues") or []:
        if not isinstance(it, dict):
            continue
        original = str(it.get("original", "")).strip()
        correction = str(it.get("correction", "")).strip()
        if not (original or correction):
            continue
        t = str(it.get("type", "")).strip().lower()
        issues.append(
            {
                "original": original,
                "correction": correction,
                "type": t if t in _WRITING_TYPES else "grammar",
                "explanation": str(it.get("explanation", "")).strip(),
            }
        )
    return {"feedback": str(obj.get("feedback", "")).strip(), "issues": issues}


_PROMPT_FALLBACKS = {
    "Persian": [
        "امروز صبح زود بیدار شدم. بعد از صبحانه به سر کار رفتم. عصر با یک دوست قهوه خوردیم و درباره تعطیلات تابستان صحبت کردیم.",
        "آخر هفته گذشته با خانواده‌ام به بازار رفتیم. میوه و سبزیجات تازه خریدیم. بعد از ناهار در پارک قدم زدیم.",
        "دیروز هوا خیلی خوب بود. دوستم زنگ زد و پیشنهاد داد که دوچرخه‌سواری برویم. یک ساعت در کنار رودخانه رکاب زدیم.",
        "این هفته کلاس زبان جدیدی شروع کردم. معلم خیلی صبور است و تمرین‌های جالبی می‌دهد. هر روز یک ساعت مطالعه می‌کنم.",
        "دیشب یک فیلم خوب دیدم. داستان درباره سفر یک خانواده به کوهستان بود. صحنه‌های طبیعت بسیار زیبا بودند.",
        "امروز در رستوران غذای جدیدی امتحان کردم. طعم آن خیلی متفاوت بود اما دوست داشتم. حتماً دوباره می‌روم.",
        "هفته پیش برای اولین بار آشپزی کردم. یک سوپ ساده با سبزیجات درست کردم. همه از آن تعریف کردند.",
        "دیروز با قطار به شهر دیگری رفتم. از پنجره منظره زیبای مزارع را تماشا کردم. شب دیروقت برگشتم.",
        "امروز صبح بارندگی شدیدی بود. یک فنجان چای دم کردم و کنار پنجره نشستم. کتابی که چند وقت بود شروع نکرده بودم را برداشتم.",
        "این ماه تصمیم گرفتم هر روز نیم ساعت پیاده‌روی کنم. دیروز از خیابان‌های قدیمی شهر گذشتم. منظره مغازه‌های کوچک خیلی دلنشین بود.",
        "دوستم تولدش بود و برایش سورپرایز کوچکی ترتیب دادیم. یک کیک خانگی پختم و چند نفر از دوستان مشترکمان را دعوت کردم. خیلی خوش گذشت.",
        "دیروز به کتابخانه رفتم تا کتاب جدیدی پیدا کنم. کتابدار یک رمان تاریخی پیشنهاد داد. همان شب شروع به خواندن آن کردم.",
        "آخر هفته در خانه ماندم و خانه را مرتب کردم. چند جعبه قدیمی را باز کردم و چیزهای جالبی پیدا کردم. از دیدن عکس‌های قدیمی خیلی خوشحال شدم.",
        "امروز با همکارانم در کافه‌ای نزدیک محل کار ناهار خوردیم. از پروژه‌های جدید حرف زدیم. فضای کافه خیلی دنج و آرام بود.",
        "دیروز اولین برف زمستان بارید. بچه‌های همسایه در حیاط آدم‌برفی درست می‌کردند. من هم یک کاکائوی گرم درست کردم و از پنجره تماشا کردم.",
    ],
    "French": [
        "Je me suis réveillé tôt ce matin. Après le petit-déjeuner, je suis allé au travail. Le soir, j'ai retrouvé un ami pour boire un café.",
        "Le week-end dernier, j'ai visité un musée avec ma famille. Les expositions étaient très intéressantes. Nous avons mangé dans un petit restaurant après.",
        "Hier, le temps était magnifique. J'ai décidé de me promener dans le parc. J'ai rencontré des voisins et nous avons parlé longtemps.",
        "Ce matin, il pleuvait fort. J'ai préparé un thé chaud et j'ai lu un livre près de la fenêtre. C'était une matinée très agréable.",
        "La semaine dernière, j'ai commencé à apprendre une nouvelle recette. J'ai fait une soupe de légumes simple mais délicieuse. Toute la famille a aimé.",
    ],
    "Spanish": [
        "Me desperté temprano esta mañana. Después del desayuno, fui al trabajo. Por la tarde, tomé un café con un amigo.",
        "El fin de semana pasado fui al mercado con mi familia. Compramos frutas y verduras frescas. Después almorzamos juntos en casa.",
        "Ayer hizo muy buen tiempo. Salí a caminar por el parque y me encontré con unos vecinos. Charlamos durante un buen rato.",
        "Esta mañana llovía mucho. Preparé un té caliente y leí un libro junto a la ventana. Fue una mañana muy agradable.",
        "La semana pasada empecé a aprender una nueva receta. Hice una sopa de verduras sencilla pero deliciosa. A toda la familia le encantó.",
    ],
    "Arabic": [
        "استيقظت مبكرًا هذا الصباح. بعد الفطور، ذهبت إلى العمل. في المساء، تناولت القهوة مع صديق.",
        "في عطلة نهاية الأسبوع، ذهبت مع عائلتي إلى السوق. اشترينا الخضروات والفواكه الطازجة. ثم تناولنا الغداء معًا.",
        "أمس كان الطقس جميلًا. قررت التنزه في الحديقة. التقيت بجيران لطيفين وتحدثنا طويلًا.",
        "في الصباح كانت الأمطار غزيرة. أعددت كوبًا من الشاي الساخن وقرأت كتابًا بجانب النافذة. كان صباحًا هادئًا جدًا.",
        "الأسبوع الماضي بدأت تعلم وصفة جديدة. صنعت حساء خضار بسيطًا ولذيذًا. أحب الجميع الطعم.",
    ],
    "Russian": [
        "Сегодня я проснулся рано утром. После завтрака я пошёл на работу. Вечером встретился с другом за кофе.",
        "В прошлые выходные мы ходили с семьёй на рынок. Купили свежие овощи и фрукты. Потом вместе пообедали дома.",
        "Вчера была отличная погода. Я решил погулять в парке. Встретил соседей и мы долго разговаривали.",
        "Утром шёл сильный дождь. Я заварил чай и читал книгу у окна. Это было очень приятное утро.",
        "На прошлой неделе я начал учить новый рецепт. Приготовил простой овощной суп. Всей семье очень понравилось.",
    ],
    "Turkish": [
        "Bu sabah erken uyandım. Kahvaltının ardından işe gittim. Akşam bir arkadaşımla kahve içtik.",
        "Geçen hafta sonu ailемle pazara gittik. Taze sebze ve meyve aldık. Sonra birlikte öğle yemeği yedik.",
        "Dün hava çok güzeldi. Parkta yürüyüş yapmaya karar verdim. Komşularımla karşılaştık ve uzun süre sohbet ettik.",
        "Sabah çok yağmur yağıyordu. Sıcak bir çay hazırladım ve pencere kenarında kitap okudum. Çok huzurlu bir sabah geçirdim.",
        "Geçen hafta yeni bir tarif öğrenmeye başladım. Basit ama lezzetli bir sebze çorbası yaptım. Ailем çok beğendi.",
    ],
}

_PROMPT_TOPICS = [
    "a morning routine or daily schedule",
    "a visit to a market, shop, or restaurant",
    "a walk in a park or a trip to nature",
    "meeting a friend or family gathering",
    "a hobby or leisure activity",
    "a recent journey or short trip",
    "the weather and outdoor plans",
    "learning something new or a school/work day",
    "cooking a meal or trying new food",
    "a favourite book, film, or song",
]


def writing_prompt(language: str, translation_language: str, lesson_info: dict | None) -> dict:
    """Generate a short passage in *translation_language* for the learner to
    translate into *language*.  If *lesson_info* is given (dict with
    ``lesson`` and ``vocab``), tries to build the text around those words."""
    target_lang = _writing_lang_name(language)
    native_lang = (translation_language or "English").strip()

    if not settings.GEMINI_API_KEY:
        pool = _PROMPT_FALLBACKS.get(native_lang)
        if pool:
            fallback = random.choice(pool)
        else:
            fallback = random.choice([
                "I woke up early this morning. After breakfast, I went to work. In the evening, I had coffee with a friend.",
                "Last weekend I visited a market with my family. We bought fresh vegetables and fruit. We had lunch together afterwards.",
                "Yesterday the weather was beautiful. I decided to take a walk in the park. I met some neighbours and we chatted for a while.",
                "This week I started a new language class. The teacher is very patient and gives interesting exercises. I study for an hour every day.",
                "Last night I watched a good film. The story was about a family travelling in the mountains. The nature scenes were stunning.",
            ])
        return {"text": fallback, "source": "auto"}

    try:
        if lesson_info:
            vocab_lines = "\n".join(
                f"- {v['front']}: {v['back']}"
                for v in (lesson_info.get("vocab") or [])
                if v.get("front") and v.get("back")
            )
            if vocab_lines:
                prompt = (
                    f"You are helping a {target_lang} learner practise translation. "
                    f"Using 4-6 of the vocabulary words below, write a short, natural paragraph "
                    f"(3-5 sentences) in {native_lang} about everyday life. "
                    f"Make it feel like a real text, not a word list. "
                    f'Return ONLY JSON: {{"text": "<paragraph in {native_lang}>"}}. No markdown.\n\n'
                    f"Vocabulary ({target_lang} → {native_lang}):\n{vocab_lines}"
                )
                obj = _extract_json_object(_gemini_text(prompt, timeout=30, temperature=0.9))
                text = str(obj.get("text", "")).strip()
                if text:
                    lesson = lesson_info["lesson"]
                    return {
                        "text": text,
                        "source": "books",
                        "book_title": lesson.book.title,
                        "lesson_title": lesson.title,
                    }

        topic = random.choice(_PROMPT_TOPICS)
        prompt = (
            f"You are helping a {target_lang} learner practise translation. "
            f"Write a short, natural paragraph (3-5 sentences) in {native_lang} about: {topic}. "
            f"Use A2-B1 vocabulary — accessible but not trivial. "
            f"Write something specific and vivid, not generic. "
            f'Return ONLY JSON: {{"text": "<paragraph in {native_lang}>"}}. No markdown.'
        )
        obj = _extract_json_object(_gemini_text(prompt, timeout=30, temperature=0.9))
        text = str(obj.get("text", "")).strip()
        if not text:
            raise ValueError("empty")
        return {"text": text, "source": "auto"}

    except Exception:  # noqa: BLE001
        pool = _PROMPT_FALLBACKS.get(native_lang)
        fallback = random.choice(pool) if pool else "I woke up early this morning. After breakfast, I went to work."
        return {"text": fallback, "source": "auto"}


_BATCH_PROMPT = """You are a German teacher. For each item in the INPUT JSON array \
decide the noun gender(s). Return ONLY a JSON array with exactly one object per \
input item, keeping the same "i" index:
- item "kind":"vocab" (a single word/term) -> {"i": <i>, "gender": its TRUE \
dictionary gender if it is a noun, one of "der","die","das","plural"; otherwise \
"none"}.
- item "kind":"phrase" (a sentence/clause) -> {"i": <i>, "nouns": [{"noun": the \
noun as written, "gender": its TRUE dictionary gender one of "der","die","das",\
"plural"}]} for every noun in order; [] if none.
Use the dictionary gender, NOT the case-inflected article. No markdown, no \
commentary — just the JSON array.

INPUT:
{items}
"""


def analyze_german_batch(items: list[dict]) -> dict[int, dict]:
    """Resolve genders for many cards in ONE Gemini call.

    `items`: ``[{"i": int, "kind": "vocab"|"phrase", "text": str}]``.
    Returns ``{i: {"gender": "der"|...}}`` for vocab and
    ``{i: {"nouns": [{"noun","gender"}]}}`` for phrases. Missing items are simply
    absent from the result (the caller retries them next round)."""
    if not items or not settings.GEMINI_API_KEY:
        return {}
    compact = [
        {"i": int(it["i"]), "kind": it["kind"], "text": (it["text"] or "")[:300]}
        for it in items
    ]
    # str.replace (not .format) — the prompt contains literal JSON braces.
    prompt = _BATCH_PROMPT.replace("{items}", json.dumps(compact, ensure_ascii=False))
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }
    res = requests.post(url, json=payload, timeout=90)
    res.raise_for_status()
    raw = res.json()["candidates"][0]["content"]["parts"][0]["text"]
    out: dict[int, dict] = {}
    for el in _extract_json_array(raw):
        if not isinstance(el, dict) or "i" not in el:
            continue
        try:
            i = int(el["i"])
        except (TypeError, ValueError):
            continue
        if isinstance(el.get("nouns"), list):
            nouns = [
                {"noun": str(n.get("noun", "")).strip(), "gender": n.get("gender")}
                for n in el["nouns"]
                if isinstance(n, dict)
                and str(n.get("noun", "")).strip()
                and n.get("gender") in _ANALYZE_ARTICLES
            ]
            out[i] = {"nouns": nouns}
        else:
            g = el.get("gender")
            out[i] = {"gender": g if g in _ANALYZE_ARTICLES else "none"}
    return out


_READING_FALLBACKS: dict[str, list[str]] = {
    "de": [
        "Heute Morgen bin ich früh aufgestanden. Nach dem Frühstück bin ich zur Arbeit gegangen. Am Abend habe ich mit einem Freund Kaffee getrunken.",
        "Das Wetter ist heute sehr schön. Ich gehe gerne in den Park und lese ein Buch. Die Vögel singen und die Sonne scheint hell.",
        "Letzte Woche habe ich einen neuen Film gesehen. Die Geschichte war sehr interessant. Ich empfehle ihn allen meinen Freunden.",
        "Jeden Morgen trinke ich eine Tasse Kaffee und lese die Nachrichten. Dann fahre ich mit dem Fahrrad zur Arbeit. Der Weg dauert ungefähr zwanzig Minuten.",
        "Am Wochenende bin ich mit meiner Familie in die Berge gefahren. Wir haben gewandert und frische Luft genossen. Abends haben wir in einer kleinen Hütte gegessen.",
    ],
    "en": [
        "This morning I woke up early. After breakfast, I went to work. In the evening, I had coffee with a friend.",
        "The weather is beautiful today. I like going to the park and reading a book. The birds are singing and the sun is shining.",
        "Last week I watched a new film. The story was very interesting. I recommend it to all my friends.",
        "Every morning I drink a cup of coffee and read the news. Then I cycle to work. The journey takes about twenty minutes.",
    ],
    "fr": [
        "Ce matin, je me suis réveillé tôt. Après le petit-déjeuner, je suis allé au travail. Le soir, j'ai pris un café avec un ami.",
        "Le temps est très beau aujourd'hui. J'aime me promener dans le parc et lire un livre. Les oiseaux chantent et le soleil brille.",
    ],
    "es": [
        "Esta mañana me desperté temprano. Después del desayuno, fui al trabajo. Por la tarde, tomé un café con un amigo.",
        "El tiempo está muy bonito hoy. Me gusta ir al parque y leer un libro. Los pájaros cantan y el sol brilla.",
    ],
    "it": [
        "Stamattina mi sono svegliato presto. Dopo colazione, sono andato al lavoro. La sera, ho preso un caffè con un amico.",
        "Il tempo è molto bello oggi. Mi piace andare al parco e leggere un libro. Gli uccelli cantano e il sole splende.",
    ],
}


def conversation_reply(language: str, user_text: str, history: list[dict]) -> dict:
    """Reply to a learner's spoken/typed message, returning corrections.

    Returns ``{"response": str, "corrections": [{"original","correction","explanation"}]}``.
    """
    name = _writing_lang_name(language)
    if not settings.GEMINI_API_KEY:
        return {
            "response": "Sehr gut! Kannst du mehr erzählen?" if language == "de" else "Good! Can you tell me more?",
            "corrections": [],
        }

    history_text = "\n".join(
        f"{'User' if m.get('role') == 'user' else 'Tutor'}: {m.get('text', '')}"
        for m in (history or [])[-6:]
    )
    prompt = (
        f"You are a friendly {name} language tutor having a short conversation with a learner.\n"
        + (f"Recent conversation:\n{history_text}\n\n" if history_text else "")
        + f'The learner just said (in {name}): "{user_text[:500]}"\n\n'
        f"1. Spot any grammar or vocabulary errors in what the learner said.\n"
        f"2. Write a short natural reply in {name} (1-2 sentences). Continue the conversation naturally.\n"
        f"Return ONLY JSON (no markdown):\n"
        f'{{"response": "<your {name} reply>", '
        f'"corrections": [{{"original": "<wrong phrase>", "correction": "<correct version>", "explanation": "<short English note>"}}]}}\n'
        f"If no errors, corrections must be []. Keep the reply short and encouraging."
    )
    try:
        obj = _extract_json_object(_gemini_text(prompt, timeout=30, temperature=0.7))
        corrections = []
        for c in obj.get("corrections") or []:
            if not isinstance(c, dict):
                continue
            orig = str(c.get("original", "")).strip()
            corr = str(c.get("correction", "")).strip()
            if orig or corr:
                corrections.append({
                    "original": orig,
                    "correction": corr,
                    "explanation": str(c.get("explanation", "")).strip(),
                })
        return {"response": str(obj.get("response", "")).strip(), "corrections": corrections}
    except Exception:  # noqa: BLE001
        fallback = "Interessant! Weiter so." if language == "de" else "Interesting! Keep going."
        return {"response": fallback, "corrections": []}


def conversation_text(language: str, lesson_info: dict | None = None) -> dict:
    """Generate a short passage in *language* for reading-aloud practice (A2-B1).

    If *lesson_info* is given (same shape as writing_prompt), builds the text
    around that lesson's vocabulary so the reader practises known words.
    Returns ``{"text": str, "source": "books"|"auto"|"fallback", ...}``.
    """
    name = _writing_lang_name(language)

    if lesson_info and settings.GEMINI_API_KEY:
        vocab_lines = "\n".join(
            f"- {v['front']}"
            for v in (lesson_info.get("vocab") or [])
            if v.get("front")
        )
        if vocab_lines:
            try:
                prompt = (
                    f"Write a short, natural paragraph (3-5 sentences) in {name} for a language learner to read aloud. "
                    f"Use 4-6 of the {name} words/phrases below naturally in the text. "
                    f"A2-B1 level — clear and flowing, not a word list. "
                    f'Return ONLY JSON: {{"text": "<paragraph in {name}>"}}. No markdown.\n\n'
                    f"Words to use:\n{vocab_lines}"
                )
                obj = _extract_json_object(_gemini_text(prompt, timeout=30, temperature=0.9))
                text = str(obj.get("text", "")).strip()
                if text:
                    lesson = lesson_info["lesson"]
                    return {
                        "text": text,
                        "source": "books",
                        "book_title": lesson.book.title,
                        "lesson_title": lesson.title,
                    }
            except Exception:  # noqa: BLE001
                pass  # fall through to auto

    if not settings.GEMINI_API_KEY:
        pool = _READING_FALLBACKS.get(language, _READING_FALLBACKS["en"])
        return {"text": random.choice(pool), "source": "fallback"}

    topic = random.choice(_PROMPT_TOPICS)
    prompt = (
        f"Write a short, natural paragraph (3-5 sentences) in {name} for a language learner to read aloud. "
        f"Use A2-B1 vocabulary — clear and natural, not overly simple. Topic: {topic}. "
        f"Write something specific and vivid. "
        f'Return ONLY JSON: {{"text": "<paragraph in {name}>"}}. No markdown.'
    )
    try:
        obj = _extract_json_object(_gemini_text(prompt, timeout=30, temperature=0.9))
        text = str(obj.get("text", "")).strip()
        if text:
            return {"text": text, "source": "auto"}
        raise ValueError("empty")
    except Exception:  # noqa: BLE001
        pool = _READING_FALLBACKS.get(language, _READING_FALLBACKS["en"])
        return {"text": random.choice(pool), "source": "fallback"}


def parse_text(text: str, language: str = "", back_language: str = "English") -> dict:
    """Turn pasted text into draft cards. The card type is detected per item;
    *language* is the target deck's language and *back_language* the language
    its card backs are written in. "=" joins synonyms (see _PROMPT)."""
    text = (text or "").strip()
    if not text:
        return {"cards": [], "source": "empty"}
    back_language = (back_language or "English").strip()[:40]

    groups, text = extract_groups(text)
    if groups:
        # Side by side: each is a Gemini call of its own.
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(_parse_groups, groups, language, back_language)
            result = parse_text(text, language, back_language)
            cards, source = pending.result()
        if result["source"] != "empty" and not source.startswith("fallback"):
            source = result["source"]
        return {"cards": [*result["cards"], *cards], "source": source}
    if not text:
        return {"cards": [], "source": "empty"}

    annotations = _connector_annotations(text) if language in ("de", "") else {}

    def finish(cards: list[dict]) -> list[dict]:
        return _apply_structure_hints(_apply_connectors(cards, annotations), back_language)

    if settings.GEMINI_API_KEY:
        try:
            cards = _parse_with_gemini(text, language, back_language)
            return {"cards": finish(cards), "source": "gemini"}
        except Exception as exc:  # noqa: BLE001 — fall back gracefully
            _log_gemini_failure("parse", exc)
            cards = finish(_parse_fallback(text, language))
            return {"cards": cards, "source": f"fallback:{exc.__class__.__name__}"}
    return {"cards": finish(_parse_fallback(text, language)), "source": "fallback"}


_GROUPS_PROMPT = """Each group below is one {language_name} grammar flashcard: a \
title naming the rule, and several forms that show it. Return ONLY a JSON \
array with one object per group, in the same order:
- "language": "de" if the forms are German, "en" if English, else "".
- "rule": ONE short, beginner-friendly line in {back_language} stating the rule \
the forms show.
- "items": one object per form, in the same order, with "meaning" (its \
translation into {back_language}), "note" (a few words in {back_language} on \
what is special about THIS form compared with the others, e.g. "feminine: die \
-> der", "masculine: der -> des, noun + s"; "" if nothing) and "genders": for \
German forms one object per noun, in order, with "noun" (exactly as written) \
and "gender" (its TRUE dictionary gender, "der", "die" or "das", or "plural" \
when it is plural here — not the article as inflected by the case); else [].

GROUPS: {groups}
"""


def _parse_groups(groups: list[dict], language: str, back_language: str) -> tuple[list[dict], str]:
    """(one grammar card per group, source). Without the AI the cards still
    hold every form, with only the meanings written in the text."""
    parsed = []
    for g in groups:
        rows = []
        for line in g["lines"]:
            form, meaning = _split_line(line)
            form, hints = split_grammar_hints(form)
            if form:
                rows.append({"form": form, "meaning": meaning, "note": ", ".join(hints), "genders": []})
        if rows:
            parsed.append({"title": g["title"], "rows": rows})
    answers: list = []
    source = "fallback"
    if settings.GEMINI_API_KEY and parsed:
        try:
            raw = _gemini_text(
                _GROUPS_PROMPT.format(
                    language_name=_LANG_NAMES.get(language, "foreign-language"),
                    back_language=back_language,
                    groups=json.dumps(
                        [{"title": g["title"], "forms": [r["form"] for r in g["rows"]]} for g in parsed],
                        ensure_ascii=False,
                    ),
                ),
                timeout=45, temperature=0.2,
            )
            answers, source = _extract_json_array(raw), "gemini"
        except Exception as exc:  # noqa: BLE001 — keep the forms without it
            _log_gemini_failure("parse-groups", exc)
            source = f"fallback:{exc.__class__.__name__}"
    cards = []
    for i, g in enumerate(parsed):
        answer = answers[i] if i < len(answers) and isinstance(answers[i], dict) else {}
        card_language = language
        if language not in ("de", "en"):
            card_language = answer.get("language") if answer.get("language") in ("de", "en") else ""
        items = answer.get("items") if isinstance(answer.get("items"), list) else []
        # A different number of items can't be matched to the forms.
        for row, item in zip(g["rows"], items if len(items) == len(g["rows"]) else []):
            if not isinstance(item, dict):
                continue
            row["meaning"] = row["meaning"] or str(item.get("meaning") or "").strip()
            row["note"] = row["note"] or str(item.get("note") or "").strip()
            if card_language == "de":
                row["genders"] = _clean_nouns(item.get("genders"))
        cards.append(group_card(g["title"], g["rows"], card_language, str(answer.get("rule") or "").strip()))
    return cards, source


def _apply_structure_hints(cards: list[dict], back_language: str) -> list[dict]:
    """Name the structures a Learn topic explains on the back of German cards,
    with or without a "(…)" hint in the text: "zu + Infinitiv" in sentences,
    and the two halves of a separable verb ("auf + machen"). An undetected
    language ("") counts too: the patterns themselves are unmistakably German."""
    for card in cards:
        if card.get("language") in ("de", "") and card.get("card_type") in ("sentence", "connector"):
            card["grammar_hints"] = add_zu_hint(card.get("grammar_hints") or [], card["front"], back_language)
        if card.get("language") in ("de", ""):
            card["grammar_hints"] = add_separable_hint(
                card.get("grammar_hints") or [], card["front"], card.get("card_type", ""), back_language
            )
    return cards


def _sentence_key(text: str) -> str:
    return " ".join(re.findall(r"[\wäöüß]+", (text or "").lower()))


def _connector_annotations(text: str) -> dict[str, dict]:
    """Sentence -> word-order annotation, read straight from the pasted text
    ("… (aber = Position 0, Verb gehe = Position 2)"), so a connector card
    never depends on the AI copying the parenthetical back faithfully."""
    out: dict[str, dict] = {}
    for line in (text or "").splitlines():
        front, patterns = split_grammar_hints(line.strip())
        for p in patterns:
            ann = parse_connector_annotation(p)
            if ann and front:
                out[_sentence_key(front)] = ann
                break
    return out


def _apply_connectors(cards: list[dict], annotations: dict[str, dict]) -> list[dict]:
    """Turn annotated sentences into "connector" cards: the annotation (from
    the text, or left in grammar_hints) fixes group/connector/verb, the AI's
    clauses are kept, and anything missing is derived from the sentence."""
    for card in cards:
        ann, hints = None, []
        for h in card.get("grammar_hints") or []:
            parsed = parse_connector_annotation(h.get("pattern", ""))
            if parsed and ann is None:
                ann = parsed
            else:
                hints.append(h)
        ann = ann or annotations.get(_sentence_key(card.get("front", "")))
        if not ann:
            continue
        current = card.get("word_order") or {}
        # The clauses only fit when the AI agreed on the connector.
        same = str(current.get("connector", "")).lower() == ann["connector"]
        merged = {**(current if same else {}), **{k: v for k, v in ann.items() if v}}
        word_order = clean_word_order(merged, card.get("front", ""))
        if not word_order:
            continue
        card.update(
            card_type="connector", word_order=word_order, grammar_hints=hints,
            article="none", plural="", synonyms=[], example="",
        )
    return cards


def _parse_with_gemini(text: str, language: str, back_language: str) -> list[dict]:
    prompt = _parse_prompt(text, language, back_language)
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.GEMINI_MODEL}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }
    res = requests.post(url, json=payload, timeout=45)
    res.raise_for_status()
    data = res.json()
    raw = data["candidates"][0]["content"]["parts"][0]["text"]
    parsed = _extract_json_array(raw)
    return [_normalise(item, language) for item in parsed if isinstance(item, dict)]


def _extract_json_array(raw: str) -> list:
    raw = raw.strip()
    # Strip accidental ```json fences.
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.MULTILINE).strip()
    try:
        val = json.loads(raw)
    except json.JSONDecodeError:
        match = re.search(r"\[.*\]", raw, flags=re.DOTALL)
        if not match:
            return []
        val = json.loads(match.group(0))
    if isinstance(val, dict) and "cards" in val:
        val = val["cards"]
    return val if isinstance(val, list) else []


_ARTICLE_PREFIX = re.compile(r"^(der|die|das)\s+", re.IGNORECASE)
# Dictionary plural notation after a noun: "Besprechung,-en", "Tisch, -e",
# "Haus, ¨-er", "Lehrer,-" (no change).
_PLURAL_NOTATION = re.compile(r"\s*,\s*(¨?-[a-zäöüß]*|¨)\s*$", re.IGNORECASE)
_UMLAUT = {"a": "ä", "o": "ö", "u": "ü", "A": "Ä", "O": "Ö", "U": "Ü"}


def split_plural_notation(term: str) -> tuple[str, str]:
    """"Besprechung,-en" -> ("Besprechung", "Besprechungen"); "Haus,¨-er" ->
    ("Haus", "Häuser"). Returns (term, "") when there's no notation."""
    m = _PLURAL_NOTATION.search(term or "")
    if not m:
        return (term or "").strip(), ""
    word = term[: m.start()].strip()
    note = m.group(1)
    stem = word
    if note.startswith("¨"):
        # Umlaut the last a/o/u (au -> äu).
        for i in range(len(stem) - 1, -1, -1):
            if stem[i] in _UMLAUT:
                if stem[i] in "uU" and i > 0 and stem[i - 1] in "aA":
                    i -= 1  # "au" umlauts as "äu" (Haus -> Häuser)
                stem = stem[:i] + _UMLAUT[stem[i]] + stem[i + 1:]
                break
    suffix = note.lstrip("¨").lstrip("-")
    return word, stem + suffix


def _normalise_synonym(syn: str, language: str) -> str:
    """Keep a German noun synonym's own article (lower-cased: "Die Sitzung"
    -> "die Sitzung") and drop plural notation ("die Sitzung,-en")."""
    syn = syn.strip()
    if language != "de":
        return syn
    m = _ARTICLE_PREFIX.match(syn)
    article, rest = (m.group(1).lower(), syn[m.end():]) if m else ("", syn)
    rest, _ = split_plural_notation(rest)
    return f"{article} {rest}".strip() if article else rest


def split_synonyms(text: str) -> list[str]:
    """"a = b = c" -> ["a", "b", "c"] (blank parts dropped, order kept)."""
    out: list[str] = []
    for part in (text or "").split("="):
        part = part.strip()
        if part and part not in out:
            out.append(part)
    return out


def _clean_synonyms(raw, front: str, language: str) -> list[str]:
    items = raw if isinstance(raw, list) else []
    out: list[str] = []
    bare = lambda v: _ARTICLE_PREFIX.sub("", v).lower()  # noqa: E731
    for it in items:
        for syn in split_synonyms(str(it)):
            syn = _normalise_synonym(syn, language)
            if syn and bare(syn) != bare(front) and all(bare(syn) != bare(o) for o in out):
                out.append(syn[:120])
    return out[:10]


# A German Perfekt form as written in a word list: the conjugated auxiliary,
# an optional "…"/"..." gap, then the Partizip II — "habe…getrunken",
# "bin ... gegangen", "habe ferngesehen".
_PERFEKT_AUX = r"(?:habe|hast|hat|haben|habt|bin|bist|ist|sind|seid)"
_PERFEKT_RE = re.compile(
    rf"^\s*({_PERFEKT_AUX})\s*(?:…|\.{{2,}})?\s*([a-zäöüß][\wäöüß-]*)\s*[.!]?\s*$",
    re.IGNORECASE,
)


def format_perfekt(text: str) -> str:
    """"habe…getrunken" -> "habe … getrunken"; "" when *text* isn't a bare
    auxiliary + Partizip II (so an English translation never matches)."""
    m = _PERFEKT_RE.match(text or "")
    if not m:
        return ""
    aux, participle = m.group(1).lower(), m.group(2)
    if aux == participle.lower():
        return ""
    return f"{aux} … {participle}"


# A grammar hint in parentheses after an item: "Ich komme zu dir. (zu + Person)".
# Needs whitespace before the "(" so "Programmierer(in)" is left alone.
_HINT_RE = re.compile(r"\s+\(([^()]+)\)")


def split_grammar_hints(front: str) -> tuple[str, list[str]]:
    """"Ich komme zu dir. (zu + Person)" -> ("Ich komme zu dir.", ["zu + Person"])."""
    patterns = [m.strip() for m in _HINT_RE.findall(" " + (front or "")) if m.strip()]
    if not patterns:
        return (front or "").strip(), []
    return _HINT_RE.sub("", " " + front).strip(), patterns


# A second article inside the phrase: "die Tür des Hauses".
_INNER_ARTICLE = re.compile(r"\s(der|die|das|des|dem|den|ein|eine|eines|einer|einem|einen)\s", re.IGNORECASE)


def _is_grammar_phrase(front: str, hints: list) -> bool:
    """"die Tür des Hauses (Genitiv für Nomen)" teaches a structure, so it is
    studied whole instead of as the noun "Tür" with its article."""
    return bool(hints) and bool(_INNER_ARTICLE.search(front))


def _clean_grammar_hints(raw, extra_patterns: list[str]) -> list[dict]:
    """The model's hints, plus any pattern still left in the front (with an
    empty explanation), deduplicated by pattern."""
    out: list[dict] = []
    seen: set[str] = set()
    items = raw if isinstance(raw, list) else []
    items = [*items, *({"pattern": p, "explanation": ""} for p in extra_patterns)]
    for it in items:
        if not isinstance(it, dict):
            continue
        pattern = str(it.get("pattern", "")).strip().strip("()").strip()[:120]
        explanation = str(it.get("explanation", "")).strip()[:300]
        key = pattern.lower()
        if not pattern or key in seen:
            continue
        seen.add(key)
        out.append({"pattern": pattern, "explanation": explanation})
    return out[:5]


def _normalise(item: dict, language: str) -> dict:
    # The deck's language wins; when it's unknown the model reports one per card.
    if language not in ("de", "en"):
        language = item.get("language") if item.get("language") in ("de", "en") else ""
    card_type = item.get("card_type") if item.get("card_type") in ALLOWED_TYPES else "vocab"
    # Articles / plurals / noun genders are German-only — never on other languages.
    german = language == "de"
    article = item.get("article") if german and item.get("article") in ALLOWED_ARTICLES else "none"
    tags = item.get("tags")
    if not isinstance(tags, list):
        tags = []
    # Safety net: a "(…)" grammar hint the model left in the front moves to
    # grammar_hints; "a = b" left in the front is split into synonyms.
    raw_front, left_patterns = split_grammar_hints(str(item.get("front", "")))
    front_parts = split_synonyms(raw_front)
    front = front_parts[0] if front_parts else ""
    plural = str(item.get("plural", "")).strip() if german else ""
    hints = _clean_grammar_hints(item.get("grammar_hints"), left_patterns)
    if german and card_type == "vocab" and _is_grammar_phrase(front, hints):
        card_type = "sentence"
        # The model may already have moved the first article out of the front.
        if article != "none" and not _ARTICLE_PREFIX.match(front):
            front = f"{'die' if article == 'plural' else article} {front}"
    if card_type in ("sentence", "grammar", "connector"):
        article, plural = "none", ""  # "Die Tür ist offen." keeps its "Die"
    elif german:
        m = _ARTICLE_PREFIX.match(front)
        if m and article == "none":
            article = m.group(1).lower()
        if m:
            front = front[m.end():].strip()
        front, derived = split_plural_notation(front)
        if derived and not plural:
            plural = f"die {derived}"
    synonyms = _clean_synonyms(
        [*front_parts[1:], *(item.get("synonyms") or [] if isinstance(item.get("synonyms"), list) else [])],
        front, language,
    )
    back_parts = split_synonyms(str(item.get("back", "")))
    back = ", ".join(back_parts)
    notes = str(item.get("notes", "")).strip()
    # "kaufen — habe…gekauft": a verb + its Perfekt form is a Perfekt card
    # even if the model typed it as a plain verb.
    perfekt = format_perfekt(back) if language in ("de", "") else ""
    if perfekt and card_type in ("verb", "vocab", "perfekt"):
        card_type, back = "perfekt", perfekt
    if card_type == "perfekt":
        article, plural, synonyms = "none", "", []
    word_order = clean_word_order(item.get("word_order"), front) if card_type == "connector" else {}
    if card_type == "connector":
        if not word_order:
            card_type = "sentence"
        article, plural, synonyms = "none", "", []
    return {
        "card_type": card_type,
        "language": language,
        "front": front,
        "synonyms": synonyms,
        "back": back,
        "reading": "" if card_type == "perfekt" else str(item.get("reading", "")).strip(),
        "article": article,
        "plural": plural,
        "example": str(item.get("example", "")).strip(),
        "notes": notes,
        "table": item.get("table") if isinstance(item.get("table"), dict) else None,
        "genders": (
            _clean_nouns(item.get("genders"))
            if language == "de" and card_type in ("sentence", "grammar")
            else []
        ),
        "conjugations": _clean_conjugations(item.get("conjugations"), language),
        "tags": [str(t).strip() for t in tags if str(t).strip()],
        "grammar_hints": hints,
        "word_order": word_order,
    }


# Front/back separators for the offline parser. "=" is deliberately absent:
# it joins synonyms ("anfangen = beginnen — to begin").
_SEPARATORS = [" — ", " – ", " - ", "\t", ":", ";"]


def _split_line(line: str) -> tuple[str, str]:
    """"front — back" -> (front, back); back is "" when there is none."""
    # Find the separator outside parentheses — "(Dativ: zu + Person)"
    # must not split at its ":".
    masked = re.sub(r"\([^()]*\)", lambda m: "(" + "_" * (len(m.group()) - 2) + ")", line)
    for sep in _SEPARATORS:
        idx = masked.find(sep)
        if idx >= 0:
            return line[:idx].strip(), line[idx + len(sep):].strip()
    return line.strip(), ""


def _parse_fallback(text: str, language: str = "") -> list[dict]:
    cards: list[dict] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        front, back = _split_line(line)
        front, patterns = split_grammar_hints(front)
        hints = _clean_grammar_hints([], patterns)
        front_parts = split_synonyms(front)
        if not front_parts:
            continue
        front = front_parts[0]
        perfekt = format_perfekt(back) if language in ("de", "") else ""
        if perfekt:
            cards.append({**_perfekt_draft(front, perfekt), "grammar_hints": hints})
            continue
        n_words = len(front.split())
        card_type = "sentence" if n_words > 4 or (n_words >= 2 and front[-1:] in ".!?") else "vocab"
        if language in ("de", "") and _is_grammar_phrase(front, hints):
            card_type = "sentence"
        article, plural = "none", ""
        m = _ARTICLE_PREFIX.match(front) if language == "de" and card_type == "vocab" else None
        if m:
            article, front = m.group(1).lower(), front[m.end():].strip()
        if language == "de" and card_type == "vocab":
            front, derived = split_plural_notation(front)
            plural = f"die {derived}" if derived else ""
        cards.append(
            {
                "card_type": card_type,
                "language": language,
                "front": front,
                "synonyms": _clean_synonyms(front_parts[1:], front, language),
                "back": ", ".join(split_synonyms(back)),
                "reading": "",
                "article": article,
                "plural": plural,
                "example": "",
                "notes": "",
                "table": None,
                "genders": [],
                "conjugations": [],
                "tags": [],
                "grammar_hints": hints,
                "word_order": {},
            }
        )
    return cards


def _perfekt_draft(front: str, back: str) -> dict:
    """An offline-parsed Perfekt card ("kaufen — habe…gekauft"); the example
    is left for the editor's Translate button to fill."""
    return {
        "card_type": "perfekt", "language": "de", "front": front, "synonyms": [],
        "back": back, "reading": "", "article": "none", "plural": "", "example": "",
        "notes": "", "table": None, "genders": [], "conjugations": [], "tags": [],
        "grammar_hints": [], "word_order": {},
    }
