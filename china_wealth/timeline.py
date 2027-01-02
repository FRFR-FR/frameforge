"""Script lines + narration word timings -> one timed shot per line."""
import difflib, json, re

def parse(path="script.txt"):
    lines, sec = [], None
    for raw in open(path, encoding="utf-8"):
        raw = raw.strip()
        if raw.startswith("## "): sec = raw[3:]; continue
        if not raw or raw.startswith("#"): continue
        p = [x.strip() for x in raw.split("||")]
        words, emph = [], False
        # each token: shown word, spoken words, emphasised
        for m in re.finditer(r"(\*?)\{([^|}]*)\|([^}]*)\}(\*?)([^\s{}]*)|([^\s{}]+)", p[0]):
            if m.group(6):
                t = m.group(6); start = t.startswith("*"); end = "*" in t[1:] or (t == "*")
                e = emph or start
                if start: emph = True
                if end: emph = False
                shown = t.replace("*", ""); words.append([shown, shown, e])
            else:
                e = emph or bool(m.group(1)); tail = m.group(5)
                if m.group(1) and "*" not in m.group(4) + tail: emph = True
                if "*" in m.group(4) + tail: emph = False
                words.append([m.group(2) + tail.replace("*", ""), m.group(3) + tail.replace("*", ""), e])
        lines.append({"n": len(lines), "sec": sec, "words": words, "tag": p[1], "callout": p[2] if len(p) > 2 else ""})
    return lines

def norm(s): return re.sub(r"[^a-z0-9]", "", s.lower())

def timed(marks_path="marks.json", script="script.txt"):
    lines = parse(script); marks = json.load(open(marks_path))
    for c in marks:
        ref = []   # (line, token, normalised spoken sub-word)
        for ln in c["lines"]:
            for i, w in enumerate(lines[ln]["words"]):
                for part in w[1].replace("-", " ").split():
                    ref.append((ln, i, norm(part)))
        hyp = [(norm(w), s, e) for w, s, e in c["words"]]
        t = [None] * len(ref)
        for a, b, n in difflib.SequenceMatcher(None, [r[2] for r in ref], [h[0] for h in hyp], autojunk=False).get_matching_blocks():
            for k in range(n): t[a + k] = hyp[b + k][1]
        # interpolate words the recogniser spelled differently, by letter count
        anchors = [(-1, c["start"])] + [(i, x) for i, x in enumerate(t) if x is not None] + [(len(ref), c["end"])]
        for (i0, t0), (i1, t1) in zip(anchors, anchors[1:]):
            gap = range(i0 + 1, i1)
            if not gap: continue
            L = [len(ref[k][2]) + 1 for k in ([i0] if i0 >= 0 else []) + list(gap)]
            acc = L[0] if i0 >= 0 else 0
            for k in gap:
                t[k] = t0 + (t1 - t0) * acc / sum(L); acc += len(ref[k][2]) + 1
        for (ln, i, _), x in zip(ref, t):
            w = lines[ln]["words"][i]
            if len(w) == 3: w.append(x)
    prev = 0.0
    for l in lines:
        for w in l["words"]:
            if len(w) == 3: w.append(prev)
            w[3] = max(w[3], prev); prev = w[3]
    for l in lines: l["start"] = max(0.0, l["words"][0][3] - 0.08)
    lines[0]["start"] = 0.0
    total = marks[-1]["end"] + 2.0
    for a, b in zip(lines, lines[1:]): a["end"] = b["start"]
    lines[-1]["end"] = total
    return lines, total
