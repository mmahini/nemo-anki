"""Word order for German "connector" cards.

A connector card drills the word order a connector forces on its clause:

- "pos0" — aber, denn, und, oder, sondern: the connector sits *before* the
  clause (Position 0) and normal word order follows ("…, aber ich gehe …").
- "pos1" — deshalb, sonst, dann, danach, trotzdem: the connector takes
  Position 1 itself, so the verb (Position 2) comes before the subject
  ("Deshalb gehe ich …").
- "sub" — weil, wenn, dass, obwohl: a subordinate clause, conjugated verb at
  the end ("…, weil ich krank bin").

A card stores this in ``Card.word_order``:
``{"group", "connector", "verb", "clause1", "clause2", "join"}`` — the two
clauses as plain standalone sentences (the card's front asks the learner to
join them with ``join``, usually just the connector).

The import text annotates sentences like
"Ich bin müde, aber ich gehe trotzdem ins Fitnessstudio. (aber = Position 0,
Verb gehe = Position 2)"; ``parse_annotation`` reads that parenthetical.
"""
from __future__ import annotations

import re

GROUPS = ("pos0", "pos1", "sub")

_W = r"A-Za-zÄÖÜäöüß"

# "aber = Position 0, Verb gehe = Position 2" / "weil = Nebensatz, Verb bin am Ende"
_ANNOTATION_RE = re.compile(
    rf"""^\s*
    (?P<conn>[{_W}][{_W} ]*?)\s*=\s*
    (?:(?:Position|Pos\.?)\s*(?P<pos>[01])\b|(?P<sub>Nebensatz|NS|subordinate\s+clause)\b)
    (?:\s*[,;]\s*(?:(?:das\s+)?Verb\s+)?(?P<verb>[{_W}]+)
       (?:\s*=\s*(?:Position|Pos\.?)\s*\d+|\s+am\s+Ende|\s+(?:at\s+the\s+)?end)?
    )?
    \s*\.?\s*$""",
    re.IGNORECASE | re.VERBOSE,
)

_GROUP_ALIASES = {
    "pos0": "pos0", "0": "pos0", "position 0": "pos0",
    "pos1": "pos1", "1": "pos1", "position 1": "pos1",
    "sub": "sub", "end": "sub", "nebensatz": "sub", "subordinate": "sub",
}

_PRONOUNS = {"ich", "du", "er", "sie", "es", "wir", "ihr", "man"}
_DETERMINERS = {
    "der", "die", "das", "den", "dem", "des", "ein", "eine", "einen", "einem",
    "einer", "mein", "meine", "dein", "deine", "sein", "seine", "ihre",
    "unser", "unsere", "euer", "eure", "kein", "keine", "dieser", "diese",
    "dieses",
}
# A Position-0 conjunction left at the end of clause 1 when the annotated
# connector is a Position-1 adverb: "Ich frühstücke und dann gehe ich …".
_LEAD_RE = re.compile(r"(?:^|\s)(und|aber|oder|denn|sondern)\s*$", re.IGNORECASE)


def parse_annotation(text: str) -> dict | None:
    """"aber = Position 0, Verb gehe = Position 2" ->
    {"group": "pos0", "connector": "aber", "verb": "gehe"}; None when *text*
    isn't a word-order annotation."""
    m = _ANNOTATION_RE.match(text or "")
    if not m:
        return None
    group = "sub" if m.group("sub") else ("pos0" if m.group("pos") == "0" else "pos1")
    return {
        "group": group,
        "connector": m.group("conn").strip().lower(),
        "verb": (m.group("verb") or "").strip(),
    }


def _find_word(sentence: str, word: str, start: int = 0) -> re.Match | None:
    if not word:
        return None
    return re.compile(rf"(?<![{_W}]){re.escape(word)}(?![{_W}])", re.IGNORECASE).search(sentence, start)


def _as_sentence(text: str, end: str = ".") -> str:
    text = text.strip().strip(",;:").strip()
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    return text if text[-1] in ".!?" else text + end


def _subject_len(tokens: list[str]) -> int:
    """How many leading tokens make up the subject: a pronoun or bare noun is
    one, "die Sonne" / "meine Frau" two."""
    if len(tokens) >= 2 and tokens[0].lower() in _DETERMINERS:
        return 2
    return 1


def _to_main_clause(text: str, group: str, verb: str) -> str:
    """Undo the connector's word order so clause 2 reads as a plain main
    clause: "gehe ich früh schlafen" -> "ich gehe früh schlafen",
    "ich krank bin" -> "ich bin krank". Leaves *text* alone when unsure."""
    tokens = text.split()
    if not verb or len(tokens) < 2:
        return text
    trail = ""
    if tokens[-1][-1:] in ".!?":
        trail, tokens[-1] = tokens[-1][-1], tokens[-1][:-1]
    low = [t.lower() for t in tokens]
    v = verb.lower()
    if group == "pos1" and low[0] == v:
        rest = tokens[1:]
        n = _subject_len(rest)
        tokens = [*rest[:n], tokens[0], *rest[n:]]
    elif group == "sub" and low[-1] == v:
        body = tokens[:-1]
        n = _subject_len(body)
        tokens = [*body[:n], tokens[-1], *body[n:]]
    return " ".join(tokens) + trail


def split_clauses(sentence: str, connector: str, group: str, verb: str = "") -> tuple[str, str, str]:
    """Best-effort ("clause1", "clause2", "join") for a connector sentence,
    used when the AI didn't supply the clauses. clause2 is the connector's
    clause in plain main-clause order."""
    m = _find_word(sentence, connector)
    if not m:
        return "", "", ""
    join = m.group(0).lower()
    before = sentence[: m.start()].strip()
    after = sentence[m.end():].strip()
    if not before:
        # Subordinate clause first: "Wenn ich Zeit habe, besuche ich meine Freunde."
        # The main clause after it starts with its verb ("besuche ich …"):
        # put the subject back in front.
        sub, _, main = after.partition(",")
        main_tokens = main.split()
        main_verb = main_tokens[0].strip(".!?") if main_tokens else ""
        clause1, clause2 = _to_main_clause(main.strip().rstrip(".!?"), "pos1", main_verb), sub
    else:
        before = before.rstrip(" ,;:")
        lead = _LEAD_RE.search(before)
        if lead and lead.group(1).lower() != join:
            join = f"{lead.group(1).lower()} {join}"
            before = before[: lead.start()].rstrip(" ,;:")
        clause1, clause2 = before, after
    end = "?" if sentence.rstrip().endswith("?") else "."
    clause2 = _to_main_clause(clause2.strip().rstrip(".!?"), group, verb)
    return _as_sentence(clause1, end), _as_sentence(clause2, end), join


def clean(raw, sentence: str = "") -> dict:
    """Validate a word_order dict ({} when it isn't one). Missing clauses are
    derived from *sentence* when given."""
    if not isinstance(raw, dict):
        return {}
    group = _GROUP_ALIASES.get(str(raw.get("group", "")).strip().lower(), "")
    connector = str(raw.get("connector", "")).strip()[:40]
    if not group or not connector:
        return {}
    out = {
        "group": group,
        "connector": connector,
        "verb": str(raw.get("verb", "")).strip()[:40],
        "clause1": str(raw.get("clause1", "")).strip()[:300],
        "clause2": str(raw.get("clause2", "")).strip()[:300],
        "join": str(raw.get("join", "")).strip()[:40],
    }
    if sentence and not (out["clause1"] and out["clause2"]):
        c1, c2, join = split_clauses(sentence, connector, group, out["verb"])
        out["clause1"] = out["clause1"] or c1
        out["clause2"] = out["clause2"] or c2
        out["join"] = out["join"] or join
    out["join"] = out["join"] or connector.lower()
    return out
