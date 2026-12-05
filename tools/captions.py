#!/usr/bin/env python3
"""Arabic phrase-chunked captions (2-4 words) as .ass file."""
import json, sys

src, dst = sys.argv[1], sys.argv[2]
fixes = {}
if "--fix" in sys.argv:
    for pair in sys.argv[sys.argv.index("--fix") + 1].split(","):
        if "=" in pair:
            a, b = pair.split("=", 1)
            fixes[a.strip()] = b.strip()

W = json.load(open(src, encoding="utf-8"))
for w in W:
    core = w["w"].strip(".,!?،؛؟\"'«»")
    if core in fixes:
        w["w"] = w["w"].replace(core, fixes[core])

# Group into 2-4 word chunks (break on punctuation or >0.35s gap)
chunks = []
buf = []
for i, w in enumerate(W):
    buf.append(w)
    gap_next = (W[i + 1]["s"] - w["e"]) if i + 1 < len(W) else 999
    has_punct = any(w["w"].endswith(p) for p in ("،", "؛", "؟", ".", "!", ","))
    if len(buf) >= 3 or has_punct or gap_next > 0.35:
        chunks.append({
            "t": " ".join(x["w"] for x in buf),
            "s": buf[0]["s"],
            "e": buf[-1]["e"]
        })
        buf = []
if buf:
    chunks.append({"t": " ".join(x["w"] for x in buf), "s": buf[0]["s"], "e": buf[-1]["e"]})

ts = lambda t: f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"
head = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: W,Cairo,74,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,8,3,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
lines = []
for k, c in enumerate(chunks):
    end = chunks[k + 1]["s"] if k + 1 < len(chunks) and chunks[k + 1]["s"] - c["e"] < 0.35 else c["e"] + 0.12
    lines.append(f"Dialogue: 0,{ts(c['s'])},{ts(end)},W,,0,0,0,,{{\\pos(540,1280)\\fscx92\\fscy92\\t(0,70,\\fscx100\\fscy100)}}{c['t']}")

open(dst, "w", encoding="utf-8").write(head + "\n".join(lines) + "\n")
print(f"{len(lines)} caption chunks -> {dst}")