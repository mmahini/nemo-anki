"""Grouped grammar cards: several forms of one rule on a single card.

In the import text a group opens with "-- <title>" and ends with a bare "--":

    -- Genitiv für Nomen
    die Tür der Klasse
    die Tür des Hauses — the door of the house
    --

It becomes one "grammar" card: the title on the front, the forms in
Card.table as {"kind": "forms", "headers": [], "rows": [[form, meaning,
note], …], "genders": [[…nouns of row 0], …]}. The forms always come from the
text; only meanings, notes and genders are filled in by the AI.
"""
from __future__ import annotations

import re

MAX_ROWS = 20
MAX_TITLE = 200
MAX_CELL = 300

# Phones turn "--" into a long dash, so those count too.
_OPEN = re.compile(r"^\s*(-{2,}|[—–])\s*([^\s—–-].*)$")
_BARE = re.compile(r"^\s*(?:-{2,}|[—–]+)\s*$")


def extract_groups(text: str) -> tuple[list[dict], str]:
    """([{"title", "lines"}], the text without them).

    A "--" group may also be ended by the next group or the end of the text.
    A long dash can just be a list bullet, so that needs its closing line."""
    lines = (text or "").splitlines()
    groups: list[dict] = []
    rest: list[str] = []
    i = 0
    while i < len(lines):
        m = _OPEN.match(lines[i])
        if not m:
            if not _BARE.match(lines[i]):
                rest.append(lines[i])
            i += 1
            continue
        end = i + 1
        while end < len(lines) and not _BARE.match(lines[end]) and not _OPEN.match(lines[end]):
            end += 1
        closed = end < len(lines) and bool(_BARE.match(lines[end]))
        body = [ln.strip() for ln in lines[i + 1:end] if ln.strip()]
        if not body or not (closed or m.group(1).startswith("--")):
            rest.append(lines[i])
            i += 1
            continue
        title = m.group(2).strip().rstrip("-—–").strip()[:MAX_TITLE]
        # A very long group becomes several cards rather than losing lines.
        for start in range(0, len(body), MAX_ROWS):
            groups.append({"title": title, "lines": body[start:start + MAX_ROWS]})
        i = end + 1 if closed else end
    return groups, "\n".join(rest).strip()


def is_forms(table) -> bool:
    return isinstance(table, dict) and table.get("kind") == "forms"


def form_rows(table) -> tuple[str, ...]:
    """The forms themselves, normalised for comparing two cards."""
    rows = table.get("rows") if is_forms(table) else None
    return tuple(
        " ".join(str(r[0]).split()).casefold()
        for r in (rows if isinstance(rows, list) else [])
        if isinstance(r, list) and r
    )


def group_card(title: str, rows: list[dict], language: str, rule: str = "") -> dict:
    """The draft card for one group; rows are {"form", "meaning", "note", "genders"}."""
    return {
        "card_type": "grammar", "language": language, "front": title, "synonyms": [],
        "back": rule, "reading": "", "article": "none", "plural": "", "example": "",
        "notes": "",
        "table": {
            "kind": "forms",
            "headers": [],
            "rows": [[r["form"][:MAX_CELL], r["meaning"][:MAX_CELL], r["note"][:MAX_CELL]] for r in rows],
            "genders": [r["genders"] for r in rows],
        },
        "genders": [], "conjugations": [], "tags": [], "grammar_hints": [], "word_order": {},
    }
