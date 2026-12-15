"""Precompute meanings for an aligned episode: every word in context, and every sentence.

Runs on this Mac, once per episode, so the app never calls an AI service when someone
taps a word. Writes <ep>/gloss.json:
    {"v": 1, "model": str,
     "sentences": {"<i>": {"fa": str, "en": str, "w": [[token_index, lemma, fa, en, pos], ...]}}}
token_index points into the sentence's "w" list in timed.json.

Uses the app's Gemini key (GEMINI_API_KEY in .secrets/deploy.env) and model.

    ~/.venvs/nemo-podcasts/bin/python scripts/podcasts/gloss.py ~/nemo-podcasts/raw/<ep> [...]
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

import requests

from tg_login import SECRETS

MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.0-flash")
BATCH = 12  # sentences per request
POS = ["noun", "verb", "adjective", "adverb", "preposition", "conjunction", "pronoun",
       "article", "numeral", "particle", "interjection", "name", "other"]

PROMPT = """You are helping Persian speakers learn German. Below are numbered German sentences
from a podcast transcript; each word is tagged with its index like Wort[3].

For EVERY sentence return:
- "fa": a natural Persian translation of the whole sentence
- "en": a natural English translation
- "w": one entry per word index that is a real word (skip pure punctuation, dashes and numbers),
  as [index, lemma, fa, en, pos]:
  * lemma = dictionary form. Nouns WITH their article ("die Zwiebel", plural-only "die Leute").
    Verbs in the infinitive, re-attaching a separable prefix that appears elsewhere in the
    sentence ("rührt ... um" -> "umrühren"; give the same lemma for the prefix word "um").
    Reflexive verbs with "sich". Adjectives/adverbs in base form. Names as written.
  * fa / en = the meaning of this word IN THIS SENTENCE, short (1-4 words), as a learner's
    dictionary would give it.
  * pos = one of: {pos}

Return only JSON: {{"sentences": [{{"i": <sentence number>, "fa": "...", "en": "...", "w": [...]}}]}}

Sentences:
{body}
"""


def api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "")
    env = SECRETS / "deploy.env"
    if not key and env.exists():
        for line in env.read_text().splitlines():
            if line.startswith("GEMINI_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("GEMINI_API_KEY not found")
    return key


def is_word(tok: str) -> bool:
    core = re.sub(r"[^\wÄÖÜäöüß]", "", tok)
    return bool(core) and not core.isdigit() and not (tok.startswith("(") and tok.endswith(")"))


def ask(key: str, sentences: list[dict]) -> tuple[dict, dict]:
    body = "\n".join(
        f"{s['i']}: " + " ".join(f"{w[0]}[{ti}]" for ti, w in enumerate(s["w"]) if is_word(w[0]))
        for s in sentences
    )
    payload = {
        "contents": [{"parts": [{"text": PROMPT.format(pos=", ".join(POS), body=body)}]}],
        "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    for attempt in range(4):
        try:
            res = requests.post(url, params={"key": key}, json=payload, timeout=120)
            if res.status_code in (429, 500, 503):
                raise requests.HTTPError(f"{res.status_code}")
            res.raise_for_status()
            data = res.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text), data.get("usageMetadata", {})
        except (requests.RequestException, KeyError, json.JSONDecodeError) as exc:
            wait = 5 * (attempt + 1)
            print(f"  retry in {wait}s ({type(exc).__name__}: {str(exc)[:80]})", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError("Gemini kept failing")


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
        if 0 <= ti < n_tok:
            pos = str(w[4]).lower() if len(w) > 4 else "other"
            words.append([ti, str(w[1]).strip(), str(w[2]).strip(), str(w[3]).strip(), pos if pos in POS else "other"])
    return {"fa": str(out.get("fa", "")).strip(), "en": str(out.get("en", "")).strip(), "w": words}


def gloss_episode(key: str, ep: Path) -> dict:
    timed = json.loads((ep / "timed.json").read_text())
    sentences = [s for b in timed["blocks"] for s in b["s"]]
    result: dict[str, dict] = {}
    usage = {"in": 0, "out": 0}
    for start in range(0, len(sentences), BATCH):
        batch = sentences[start:start + BATCH]
        for _ in range(2):  # one retry for sentences the model skipped
            todo = [s for s in batch if str(s["i"]) not in result]
            if not todo:
                break
            data, meta = ask(key, todo)
            usage["in"] += meta.get("promptTokenCount", 0)
            usage["out"] += meta.get("candidatesTokenCount", 0)
            by_i = {int(o["i"]): o for o in data.get("sentences", []) if isinstance(o, dict) and "i" in o}
            for s in todo:
                if s["i"] in by_i:
                    result[str(s["i"])] = clean_entry(s, by_i[s["i"]])
    missing = [s["i"] for s in sentences if str(s["i"]) not in result]
    return {"v": 1, "model": MODEL, "sentences": result}, usage, missing


def main(paths: list[str]) -> None:
    key = api_key()
    total = {"in": 0, "out": 0}
    for p in paths:
        ep = Path(p).expanduser()
        if not (ep / "timed.json").exists():
            print(f"{ep.name}: not aligned yet, skipped")
            continue
        if (ep / "gloss.json").exists() and "--force" not in sys.argv:
            continue
        gloss, usage, missing = gloss_episode(key, ep)
        (ep / "gloss.json").write_text(json.dumps(gloss, ensure_ascii=False, separators=(",", ":")))
        total["in"] += usage["in"]
        total["out"] += usage["out"]
        print(f"{ep.name}: {len(gloss['sentences'])} sentences, missing {missing[:5]}, tokens {usage}", flush=True)
    print(f"total tokens {total}")


if __name__ == "__main__":
    main([a for a in sys.argv[1:] if not a.startswith("--")])
