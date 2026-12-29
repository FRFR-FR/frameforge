import pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
def load():
    out = []
    for raw in (ROOT / "script.txt").read_text(encoding="utf-8").splitlines():
        s = raw.strip()
        if not s: continue
        if s.startswith("## "):
            i, card, q, disc = [x.strip() for x in s[3:].split("|")]
            qs = [tuple(x.strip().split("@")) for x in q.split(";")]
            out.append(dict(id=i, card=card, queries=qs, disclaimer=disc, lines=[]))
        else:
            out[-1]["lines"].append(s)
    return out
