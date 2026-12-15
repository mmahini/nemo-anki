"""Turn a podcast transcript PDF into clean, structured text. Local-only.

Output (JSON): {"title": str, "blocks": [{"kind": "heading"|"line", "speaker": str|None,
"sentences": [[token, ...], ...]}]}. A token is one whitespace-separated word with its
punctuation attached; stage directions such as "(ironisch)" are kept as tokens wrapped in
parentheses. align.py adds timings and leaves them untimed, because nobody speaks them.

    ~/.venvs/nemo-podcasts/bin/python scripts/podcasts/parse_pdf.py raw/<ep>/transcript.pdf
"""
from __future__ import annotations

import json
import re
import sys

import pymupdf

SKIP = [
    re.compile(r"^DhD\s*l\s*\d+$"),
    re.compile(r"^(www\.)?learngerman\.dw\.com$", re.I),
    re.compile(r"^@?dhochd$", re.I),
    re.compile(r"^\d{1,2}$"),  # page numbers
    re.compile(r"^GR(Ü|UE)SSE AUS DEUTSCHLAND$", re.I),
]
FOLGE = re.compile(r"^Folge\s+\d+\s*[–-]\s*(.+)$")
SPEAKER = re.compile(r"^([A-ZÄÖÜ][\wäöüß]{1,20}):\s*(.*)$")
SENT_END = re.compile(r"[.!?…]+[“”\"'»«)]*$")
NO_SPLIT = re.compile(r"^(?:[IVXLC]+\.|\d+\.|[a-zä]\.|z\.B\.|u\.a\.|bzw\.|ca\.|Dr\.|Nr\.|St\.)$")


def raw_lines(path: str) -> list[dict]:
    out = []
    for page in pymupdf.open(path):
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                spans = [s for s in line["spans"] if s["text"].strip()]
                if not spans:
                    continue
                text = ""
                for s in line["spans"]:
                    t = s["text"]
                    # Italic spans are stage directions: mark them so they survive as one token.
                    if s["flags"] & 2 and re.search(r"[A-Za-zÄÖÜäöüß]", t):
                        t = "(" + t.strip().strip("()") + ") "
                    text += t
                text = re.sub(r"\s+", " ", text).strip()
                text = re.sub(r"\(\s*\(([^()]*)\)\s*\)", r"(\1)", text)
                bold = all(s["flags"] & 16 for s in spans)
                out.append({"text": text, "bold": bold, "x": line["bbox"][0]})
    return out


def join_wrapped(prev: str, nxt: str) -> str:
    if prev.endswith("-") and nxt[:1].isalpha():
        # "Le-" + "ben" -> "Leben"; "EU-" + "Volkswirtschaft" keeps its hyphen.
        return prev[:-1] + nxt if nxt[:1].islower() else prev + nxt
    return f"{prev} {nxt}"


def parse(path: str) -> dict:
    title = ""
    blocks: list[dict] = []
    margin = None
    for ln in raw_lines(path):
        text = ln["text"]
        if any(p.match(text) for p in SKIP):
            continue
        m = FOLGE.match(text)
        if m:
            title = title or m.group(1).strip()
            continue
        if margin is None or ln["x"] < margin:
            margin = ln["x"]
        sp = SPEAKER.match(text)
        if sp and ln["x"] <= margin + 2:
            blocks.append({"kind": "line", "speaker": sp.group(1), "text": sp.group(2)})
        elif (
            not ln["bold"] and ln["x"] <= margin + 2 and len(text) < 45 and not SENT_END.search(text)
            and blocks and blocks[-1]["speaker"] and re.search(r"[.!?…:]\W*$", blocks[-1]["text"])
        ):
            # A section title inside a dialogue ("Aufgabe", "Wiederholung mit Nachsprechpausen").
            blocks.append({"kind": "heading", "speaker": None, "text": text, "_open": False})
        elif ln["bold"]:
            if blocks and blocks[-1]["kind"] == "heading" and blocks[-1].get("_open"):
                blocks[-1]["text"] = join_wrapped(blocks[-1]["text"], text)
            else:
                blocks.append({"kind": "heading", "speaker": None, "text": text, "_open": True})
        else:
            last = blocks[-1] if blocks else None
            if last and last["kind"] == "line" and not (
                last["speaker"] is None and SENT_END.search(last["text"]) and ln["x"] <= margin + 2
                and last.get("_para_end")
            ):
                last["text"] = join_wrapped(last["text"], text) if last["text"] else text
            else:
                blocks.append({"kind": "line", "speaker": None, "text": text})
        if blocks and blocks[-1]["kind"] == "heading" and not ln["bold"]:
            blocks[-1]["_open"] = False
        # A heading closes the paragraph before it.
        if ln["bold"] and len(blocks) >= 2:
            blocks[-2]["_para_end"] = True

    out = []
    for b in blocks:
        tokens = b["text"].split()
        if not tokens:
            continue
        sentences, cur = [], []
        for i, tok in enumerate(tokens):
            cur.append(tok)
            nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
            if SENT_END.search(tok) and not NO_SPLIT.match(tok) and (not nxt or not nxt[:1].islower()):
                sentences.append(cur)
                cur = []
        if cur:
            sentences.append(cur)
        out.append({"kind": b["kind"], "speaker": b["speaker"], "sentences": sentences})
    return {"title": title, "blocks": out}


if __name__ == "__main__":
    print(json.dumps(parse(sys.argv[1]), ensure_ascii=False, indent=1))
