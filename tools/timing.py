#!/usr/bin/env python3
"""Arabic & multilingual word timings -> words.json + phrases.json."""
import json, re, subprocess, sys, os, functools

def syll(w):
    w = re.sub(r"[^\w\u0600-\u06FF]", "", w)
    if not w: return 1
    if w.isdigit(): return 2
    # Arabic words: approximate syllables by length / 2
    if re.search(r"[\u0600-\u06FF]", w):
        return max(1, (len(w) + 1) // 2)
    v = re.findall(r"[aeiouy]+", w.lower()); n = len(v)
    if w.lower().endswith("e") and n > 1 and not w.lower().endswith("le"): n -= 1
    return max(1, n)

def duration(path):
    return float(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True, check=True
    ).stdout)

def speech_segments(path, db=-35, mind=0.15):
    err = subprocess.run(
        ["ffmpeg", "-i", path, "-af", f"silencedetect=n={db}dB:d={mind}", "-f", "null", "-"],
        capture_output=True, text=True
    ).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    D = duration(path); segs = []; cur = 0.0
    for s, e in zip(starts, ends + [D] * (len(starts) - len(ends))):
        if s - cur > 0.08: segs.append([cur, s])
        cur = e
    if D - cur > 0.08: segs.append([cur, D])
    return segs, D

def whisper_words(path, prompt_text=""):
    model_name = os.environ.get("WHISPER_MODEL", "medium")
    lang = os.environ.get("WHISPER_LANG", "ar")
    try:
        from faster_whisper import WhisperModel
        m = WhisperModel(model_name, compute_type="int8")
        segs, _ = m.transcribe(
            path, language=lang, word_timestamps=True,
            initial_prompt=prompt_text[:500] if prompt_text else None
        )
        return [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3)} for s in segs for w in s.words if w.word.strip()]
    except Exception as e:
        print("faster-whisper fallback:", e, file=sys.stderr)
    try:
        import whisper
        r = whisper.load_model(model_name).transcribe(path, language=lang, word_timestamps=True, initial_prompt=prompt_text[:500] or None)
        return [{"w": w["word"].strip(), "s": round(w["start"], 3), "e": round(w["end"], 3)} for s in r["segments"] for w in s["words"] if w["word"].strip()]
    except Exception:
        return None

def align(script, segs):
    raw = re.findall(r"[^,.;:!?،؛؟]+[,.;:!?،؛؟\"”'«»]*", script.replace("\n", " "))
    phrases = [p.strip() for p in raw if p.strip()]
    P, S = len(phrases), len(segs)
    if P == 0 or S == 0:
        return [], []
    syl = [sum(syll(w) for w in p.split()) for p in phrases]
    tot_syl = max(1, sum(syl)); tot_dur = max(0.1, sum(e - s for s, e in segs)); rate = tot_syl / tot_dur
    INF = 1e9

    @functools.lru_cache(None)
    def best(i, j):
        if i == P and j == S: return (0.0, ())
        if i == P or j == S: return (INF, ())
        out = (INF, ())
        s_acc = 0
        for k in range(i + 1, min(P + 1, i + 8)):
            s_acc += syl[k - 1]
            d = segs[j][1] - segs[j][0]
            cost = ((s_acc / rate) - d) ** 2 + best(k, j + 1)[0]
            if cost < out[0]: out = (cost, ((i, k, j, j + 1),) + best(k, j + 1)[1])
        d_acc = 0.0
        for m in range(j + 1, min(S + 1, j + 6)):
            d_acc += segs[m - 1][1] - segs[m - 1][0]
            cost = ((syl[i] / rate) - d_acc) ** 2 + best(i + 1, m)[0]
            if cost < out[0]: out = (cost, ((i, i + 1, j, m),) + best(i + 1, m)[1])
        return out

    _, plan = best(0, 0)
    words, ph_out = [], []
    for i0, i1, j0, j1 in plan:
        t0, t1 = segs[j0][0], segs[j1 - 1][1]
        sub_p = phrases[i0:i1]
        sub_syl = sum(syl[i0:i1]) or 1
        cur_t = t0
        for p in sub_p:
            ws = p.split()
            ps = sum(syll(w) for w in ws) or 1
            pd = (t1 - t0) * (ps / sub_syl)
            ph_out.append({"text": p, "s": round(cur_t, 3), "e": round(cur_t + pd, 3)})
            wt = cur_t
            for w in ws:
                wd = pd * (syll(w) / ps)
                words.append({"w": w, "s": round(wt, 3), "e": round(wt + wd, 3)})
                wt += wd
            cur_t += pd
    return words, ph_out

if __name__ == "__main__":
    audio = sys.argv[1]
    script_path = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else None
    out_dir = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "work"
    os.makedirs(out_dir, exist_ok=True)
    script_txt = open(script_path, encoding="utf-8").read() if script_path and os.path.exists(script_path) else ""
    words = whisper_words(audio, script_txt)
    if not words and script_txt:
        segs, _ = speech_segments(audio)
        words, phrases = align(script_txt, segs)
    else:
        phrases = []
    open(os.path.join(out_dir, "words.json"), "w", encoding="utf-8").write(json.dumps(words or [], ensure_ascii=False, indent=2))
    open(os.path.join(out_dir, "phrases.json"), "w", encoding="utf-8").write(json.dumps(phrases, ensure_ascii=False, indent=2))
    print(f"Saved {len(words or [])} words -> {out_dir}/words.json")