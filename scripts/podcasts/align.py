"""Align a parsed transcript to its audio, word by word. Local-only (runs Whisper on this Mac).

Writes <ep>/timed.json, the transcript the app ships:
    {"v": 1, "title": str, "duration": float,
     "blocks": [{"k": "h"|"p", "sp": str|null,
                 "s": [{"i": int, "a": start, "b": end, "w": [[word, start, end] | [word]]}]}]}
"i" numbers sentences across the episode, so precomputed translations can refer to them.
Words with no timing (stage directions, lone dashes) have just [word].

    ~/.venvs/nemo-podcasts/bin/python scripts/podcasts/align.py ~/nemo-podcasts/raw/<ep> [...]
"""
from __future__ import annotations

import difflib
import json
import re
import sys
import time
from pathlib import Path

import stable_whisper

from parse_pdf import parse

SPEAKABLE = re.compile(r"[0-9A-Za-zÄÖÜäöüß]")


def norm(w: str) -> str:
    return re.sub(r"[^0-9a-zäöüß]", "", w.lower())


def speakable(tok: str) -> bool:
    return bool(SPEAKABLE.search(tok)) and not (tok.startswith("(") and tok.endswith(")") and " " not in tok and tok[1:2].islower())


def interpolate(words: list[str], times: dict[int, tuple[float, float]], total: float) -> None:
    """Give unmatched words times between their matched neighbours, shared by length."""
    i, n = 0, len(words)
    while i < n:
        if i in times:
            i += 1
            continue
        j = i
        while j < n and j not in times:
            j += 1
        lo = times[i - 1][1] if i > 0 else (times[j][0] if j < n else 0.0)
        hi = times[j][0] if j < n else max(lo, total)
        span = max(hi - lo, 0.0)
        lens = [max(len(norm(w)), 1) for w in words[i:j]]
        acc = lo
        for k, L in zip(range(i, j), lens):
            d = span * L / sum(lens)
            times[k] = (acc, acc + d)
            acc += d
        i = j


MLX_MODEL = "mlx-community/whisper-large-v3-turbo"


def heard_words(model, audio: str, prompt: str) -> tuple[list[tuple[str, float, float]], float]:
    """What Whisper hears, word by word: [(word, start, end)], plus the end of speech.

    model None means mlx-whisper on the Apple GPU (fast); otherwise a stable-ts model on CPU.
    """
    if model is None:
        import mlx_whisper

        r = mlx_whisper.transcribe(audio, path_or_hf_repo=MLX_MODEL, language="de",
                                   word_timestamps=True, initial_prompt=prompt, verbose=None)
        words = [(w["word"].strip(), float(w["start"]), float(w["end"]))
                 for seg in r["segments"] for w in seg.get("words", [])]
        return words, (float(r["segments"][-1]["end"]) if r["segments"] else 0.0)
    result = model.transcribe(audio, language="de", verbose=None, vad=True, initial_prompt=prompt)
    words = [(w.word.strip(), float(w.start), float(w.end)) for w in result.all_words()]
    return words, (float(result.segments[-1].end) if result.segments else 0.0)


def align_episode(model, ep: Path) -> dict:
    doc = parse(str(ep / "transcript.pdf"))
    slots = []  # (block, sentence, token) for every speakable token
    for bi, b in enumerate(doc["blocks"]):
        for si, sent in enumerate(b["sentences"]):
            for ti, tok in enumerate(sent):
                if speakable(tok):
                    slots.append((bi, si, ti))
    words = [doc["blocks"][bi]["sentences"][si][ti] for bi, si, ti in slots]
    # Transcribe (rather than force-align) and match the PDF words onto what Whisper heard:
    # forced alignment squeezes words into music and sound effects, matching doesn't.
    aligned, total = heard_words(model, str(ep / "audio.mp3"), " ".join(words[:60]))

    times: dict[int, tuple[float, float]] = {}
    sm = difflib.SequenceMatcher(a=[norm(w) for w in words], b=[norm(a[0]) for a in aligned], autojunk=False)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            a = aligned[blk.b + k]
            times[blk.a + k] = (a[1], a[2])
    matched = len(times)
    interpolate(words, times, total)
    slot_time = {slots[i]: t for i, t in times.items()}

    out_blocks, n = [], 0
    for bi, b in enumerate(doc["blocks"]):
        sents = []
        for si, sent in enumerate(b["sentences"]):
            w = []
            for ti, tok in enumerate(sent):
                t = slot_time.get((bi, si, ti))
                w.append([tok, round(t[0], 2), round(t[1], 2)] if t else [tok])
            timed = [x for x in w if len(x) == 3]
            sents.append({
                "i": n,
                "a": timed[0][1] if timed else None,
                "b": timed[-1][2] if timed else None,
                "w": w,
            })
            n += 1
        out_blocks.append({"k": "h" if b["kind"] == "heading" else "p", "sp": b["speaker"], "s": sents})
    tiny = sum(1 for s, e in times.values() if e - s < 0.03)
    stats = {"words": len(words), "heard": len(aligned), "matched": matched, "tiny": tiny}
    return {"v": 1, "title": doc["title"], "duration": round(total, 2),
            "blocks": out_blocks}, stats


def main(paths: list[str]) -> None:
    model = None if "--cpu" not in sys.argv else stable_whisper.load_model("turbo")
    for p in paths:
        ep = Path(p).expanduser()
        if (ep / "timed.json").exists() and "--force" not in sys.argv:
            print(f"{ep.name}: already aligned")
            continue
        t0 = time.time()
        timed, stats = align_episode(model, ep)
        (ep / "timed.json").write_text(json.dumps(timed, ensure_ascii=False, separators=(",", ":")))
        print(f"{ep.name}: {stats} in {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main([a for a in sys.argv[1:] if not a.startswith("--")])
