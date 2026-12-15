"""Word and sentence meanings for an aligned episode, written by Claude (no API calls here).

Translation is done in a Claude Code session on this Mac: Claude (or its subagents) reads
small chunk files and writes a JSON answer per chunk. This script only prepares those
chunks and merges the answers, so the work is checkpointed per chunk and can resume.

    gloss.py prep  ~/nemo-podcasts/raw/*/    # writes <ep>/gloss_parts/in-NN.txt (skips existing)
    gloss.py todo  ~/nemo-podcasts/raw/*/    # lists chunks that still have no out-NN.json
    gloss.py merge ~/nemo-podcasts/raw/*/    # validates out-NN.json files -> <ep>/gloss.json

An in-NN.txt has one German sentence per line, each word tagged with its index
(numbers and punctuation appear untagged: translate them, but give them no "w" entry):
    12: Jemand[0] brät[1] Zwiebeln[2] an[3] …[4]
The matching out-NN.json must be:
    {"sentences": [{"i": 12, "fa": "<Persian sentence>", "en": "<English sentence>",
                    "w": [[1, "anbraten", "تفت دادن", "to fry lightly", "verb"], ...]}]}
with one "w" entry per real word (not punctuation or bare numbers): [index, lemma, fa, en, pos].
See INSTRUCTIONS below for the rules the translator follows.

gloss.json (what the app ships):
    {"v": 1, "by": "claude", "sentences": {"<i>": {"fa", "en", "w": [[index, lemma, fa, en, pos]]}}}
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CHUNK = 20  # sentences per chunk
POS = ["noun", "verb", "adjective", "adverb", "preposition", "conjunction", "pronoun",
       "article", "numeral", "particle", "interjection", "name", "other"]

INSTRUCTIONS = """You are translating a German podcast transcript for Persian speakers learning German.
For every numbered sentence in the input, produce:
- "fa": a natural, fluent Persian translation of the whole sentence (Persian script, no transliteration).
- "en": a natural English translation.
- "w": one entry for every tagged word that is a real word (skip pure punctuation, dashes,
  ellipses and bare numbers), as [index, lemma, fa, en, pos]:
  * lemma = German dictionary form. Nouns WITH article ("die Zwiebel"; plural-only "die Leute").
    Verbs in the infinitive; re-attach a separable prefix found elsewhere in the sentence
    ("brät ... an" -> "anbraten" for BOTH "brät" and "an"). Reflexive verbs with "sich" when used
    reflexively. Adjectives/adverbs in base form ("gute" -> "gut"). Names as written.
  * fa / en = what this word means IN THIS SENTENCE, short (1-4 words), the way a learner's
    dictionary would put it. For articles/pronouns give the brief grammatical meaning
    (e.g. "der" -> fa "(حرف تعریف مذکر)", en "the (masc.)").
  * pos = one of: """ + ", ".join(POS) + """
Output ONLY the JSON object {"sentences": [...]} covering every sentence number in the input.
"""


def is_word(tok: str) -> bool:
    core = re.sub(r"[^\wÄÖÜäöüß]", "", tok)
    return bool(core) and not core.isdigit() and not (tok.startswith("(") and tok.endswith(")"))


def sentences_of(ep: Path) -> list[dict]:
    timed = json.loads((ep / "timed.json").read_text())
    return [s for b in timed["blocks"] for s in b["s"]]


def prep(ep: Path) -> int:
    parts = ep / "gloss_parts"
    parts.mkdir(exist_ok=True)
    sents = sentences_of(ep)
    n = 0
    for k, start in enumerate(range(0, len(sents), CHUNK)):
        path = parts / f"in-{k:02d}.txt"
        if not path.exists():
            lines = [
                f"{s['i']}: " + " ".join(f"{w[0]}[{ti}]" if is_word(w[0]) else w[0] for ti, w in enumerate(s["w"]))
                for s in sents[start:start + CHUNK]
            ]
            path.write_text("\n".join(lines) + "\n")
        n += 1
    (parts / "INSTRUCTIONS.txt").write_text(INSTRUCTIONS)
    return n


def todo(ep: Path) -> list[Path]:
    parts = ep / "gloss_parts"
    return [p for p in sorted(parts.glob("in-*.txt")) if not (parts / p.name.replace("in-", "out-").replace(".txt", ".json")).exists()]


def clean_entry(s: dict, out: dict) -> dict:
    n_tok = len(s["w"])
    words = []
    for w in out.get("w") or []:
        if not isinstance(w, list) or len(w) < 4:
            continue
        try:
            ti = int(w[0])
        except (TypeError, ValueError):
            continue
        if 0 <= ti < n_tok and is_word(s["w"][ti][0]):
            pos = str(w[4]).lower() if len(w) > 4 else "other"
            words.append([ti, str(w[1]).strip(), str(w[2]).strip(), str(w[3]).strip(), pos if pos in POS else "other"])
    return {"fa": str(out.get("fa", "")).strip(), "en": str(out.get("en", "")).strip(), "w": words}


def merge(ep: Path) -> tuple[int, list[int], int]:
    by_i = {s["i"]: s for s in sentences_of(ep)}
    result: dict[str, dict] = {}
    for out in sorted((ep / "gloss_parts").glob("out-*.json")):
        try:
            data = json.loads(out.read_text())
        except json.JSONDecodeError as exc:
            print(f"  {ep.name}/{out.name}: bad JSON ({exc}); delete it to redo", file=sys.stderr)
            continue
        for o in data.get("sentences", []):
            try:
                i = int(o["i"])
            except (KeyError, TypeError, ValueError):
                continue
            if i in by_i:
                result[str(i)] = clean_entry(by_i[i], o)
    missing = [i for i in by_i if str(i) not in result]
    # Words that should have a gloss but don't.
    gaps = sum(
        1 for i, s in by_i.items() if str(i) in result
        for ti, w in enumerate(s["w"]) if is_word(w[0]) and ti not in {g[0] for g in result[str(i)]["w"]}
    )
    (ep / "gloss.json").write_text(json.dumps({"v": 1, "by": "claude", "sentences": result},
                                              ensure_ascii=False, separators=(",", ":")))
    return len(result), missing, gaps


def main(cmd: str, paths: list[str]) -> None:
    eps = [Path(p).expanduser() for p in paths if (Path(p).expanduser() / "timed.json").exists()]
    for ep in eps:
        if cmd == "prep":
            print(f"{ep.name}: {prep(ep)} chunks")
        elif cmd == "todo":
            for p in todo(ep):
                print(p)
        elif cmd == "merge":
            n, missing, gaps = merge(ep)
            print(f"{ep.name}: {n} sentences, missing {missing[:8]}{'…' if len(missing) > 8 else ''}, unglossed words {gaps}")
        else:
            sys.exit(f"unknown command {cmd}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
