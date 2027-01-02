"""Render one section: render.py <section>. Needs marks.json, edit.json, assets/, fonts/."""
import json, math, os, subprocess, sys, random
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
from timeline import timed
W, H, FPS = 1280, 720, 30
SEC = sys.argv[1]
TITLES = {"origin": ("01", "The job title"), "pantheon": ("02", "Meet the management"), "rituals": ("03", "How to apply"),
          "youth": ("04", "The queue"), "gold": ("05", "Aunties vs Wall Street"), "marriage": ("06", "Love, itemised"),
          "kidney": ("07", "The price of looking rich"), "food": ("08", "Anything for a profit"), "ponzi": ("09", "Buried accounts"),
          "evergrande": ("10", "The builder"), "officials": ("11", "The envelopes"), "crackdown": ("12", "No showing off"),
          "success": ("13", "The engine"), "lesson": ("14", "The lesson")}
F = "fonts/"
def font(name, size, var=None):
    f = ImageFont.truetype(F + name, size)
    if var: f.set_variation_by_name(var)
    return f
# (file, variation, size for normal words, uppercase)
STYLES = [("Poppins-ExtraBold.ttf", None, 54, False), ("PlayfairDisplay-Italic.ttf", "Regular", 56, False),
          ("Anton-Regular.ttf", None, 62, True), ("EBGaramond.ttf", "Medium", 60, False), ("AbrilFatface-Regular.ttf", None, 56, False),
          ("Poppins-Medium.ttf", None, 40, False), ("BebasNeue-Regular.ttf", None, 72, True), ("DMSerifDisplay-Regular.ttf", None, 58, False)]
EMPH = [("Poppins-ExtraBold.ttf", None, 88, False), ("AbrilFatface-Regular.ttf", None, 92, False), ("Anton-Regular.ttf", None, 108, True),
        ("PlayfairDisplay.ttf", "Black", 90, False), ("DMSerifDisplay-Regular.ttf", None, 96, False)]
ACCENT = [(242, 186, 73), (240, 84, 45), (127, 209, 185), (242, 186, 73), (232, 60, 52)]
WHITE = (248, 244, 236)
SMALL = {"a", "an", "the", "of", "to", "and", "in", "on", "at", "is", "it", "he", "was", "for", "so", "that", "his", "with", "as", "or", "but", "by", "be"}

def sprite(text, f, colour):
    l, t, r, b = f.getbbox(text); asc, desc = f.getmetrics()
    pad = 14; im = Image.new("RGBA", (max(1, r) + pad * 2, asc + desc + pad * 2), (0, 0, 0, 0))
    sh = Image.new("L", im.size, 0); ImageDraw.Draw(sh).text((pad + 2, pad + 3), text, font=f, fill=190)
    sh = Image.fromarray(cv2.GaussianBlur(np.array(sh), (0, 0), 4))
    im.paste((0, 0, 0, 255), (0, 0), sh)
    top = Image.new("RGBA", im.size, (0, 0, 0, 0)); ImageDraw.Draw(top).text((pad, pad), text, font=f, fill=colour + (255,))
    im.alpha_composite(top)
    a = np.array(im).astype(np.float32); return a[..., 2::-1], a[..., 3:4] / 255.0, asc, f.getlength(text), pad

def put(frame, spr, x, y, alpha):
    rgb, a = spr[0], spr[1]; h, w = a.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return
    m = a[y0 - y:y1 - y, x0 - x:x1 - x] * alpha
    roi = frame[y0:y1, x0:x1]
    roi[:] = roi * (1 - m) + rgb[y0 - y:y1 - y, x0 - x:x1 - x] * m

def ease(p): p = min(1, max(0, p)); return p * p * (3 - 2 * p)

def layout(line, rnd, side, maxw):
    """Group the words in ones and twos, give each group its own face, flow into rows."""
    ws = line["words"]; groups, i = [], 0
    while i < len(ws):
        g = [ws[i]]
        if i + 1 < len(ws) and ws[i + 1][2] == ws[i][2] and (len(ws[i][0]) < 6 or rnd.random() < .35): g.append(ws[i + 1])
        groups.append(g); i += len(g)
    items, last = [], None
    accent = ACCENT[line["n"] % len(ACCENT)]; big = EMPH[line["n"] % len(EMPH)]
    for g in groups:
        emph = g[0][2]
        if emph: name, var, size, up = big; col = accent
        else:
            small = all(w[0].lower().strip(".,?!:") in SMALL for w in g)
            st = rnd.choice([s for s in STYLES if s[0] != last]); last = st[0]
            name, var, size, up = st; col = WHITE
            if small: size = int(size * .66)
        f = font(name, size, var)
        for w in g:
            t = w[0].upper() if up else w[0]
            t = t.rstrip(",").rstrip(".") if t.rstrip(",.") else t
            if f.getlength(t) > maxw: f = font(name, int(size * maxw / f.getlength(t)), var)
            items.append({"spr": sprite(t, f, col), "t": w[3], "g": id(g), "emph": emph})
    rows, row, rw = [], [], 0
    for it in items:
        adv = it["spr"][3]; sp = 16
        if row and (rw + sp + adv > maxw or (it["emph"] != row[-1]["emph"])): rows.append(row); row, rw = [], 0
        row.append(it); rw += adv + (sp if len(row) > 1 else 0)
    rows.append(row)
    heights = [max(r_["spr"][2] for r_ in r) * 1.04 for r in rows]
    scale_h = sum(heights)
    y = {"mid": (H - scale_h) / 2, "low": H - scale_h - 90, "top": 80}[rnd.choice(["mid", "mid", "low", "top"])]
    y = max(40, y)
    for r, hgt in zip(rows, heights):
        rw = sum(i_["spr"][3] for i_ in r) + 16 * (len(r) - 1)
        x = 70 if side == "left" else W - 70 - rw
        asc = max(i_["spr"][2] for i_ in r)
        for it in r:
            it["x"] = int(x - it["spr"][4]); it["y"] = int(y + asc - it["spr"][2] - it["spr"][4]); x += it["spr"][3] + 16
        y += hgt
    return items

def gradient(side):
    x = np.linspace(0, 1, W, dtype=np.float32)
    if side == "right": x = x[::-1]
    g = 1 - 0.68 * np.clip((0.75 - x) / 0.6, 0, 1)
    return np.tile(g[None, :, None], (H, 1, 1))
GRAD = {s: gradient(s) for s in ("left", "right")}
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
VIG = (1 - 0.28 * np.clip(((xx / W - .5) ** 2 + (yy / H - .5) ** 2) * 2.2 - .15, 0, 1))[..., None]

class Still:
    def __init__(self, path, rnd, side):
        im = cv2.imread(path)
        h, w = im.shape[:2]
        if w / h < 1.25:   # tall art and portraits: show whole, over a blurred copy of itself, opposite the text
            bg = cv2.resize(im, (W, int(W * h / w))); y = max(0, (bg.shape[0] - H) // 2); bg = cv2.resize(bg[y:y + H], (W, H))
            bg = (cv2.GaussianBlur(bg, (0, 0), 18) * .38).astype(np.uint8)
            s = min(660 / h, 620 / w); fg = cv2.resize(im, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
            x = W - fg.shape[1] - 110 if side == "left" else 110; y = (H - fg.shape[0]) // 2
            bg[y:y + fg.shape[0], x:x + fg.shape[1]] = fg; im = bg; h, w = H, W
        s = max(W / w, H / h) * 1.14
        self.im = cv2.resize(im, (int(w * s) + 1, int(h * s) + 1), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        self.move = rnd.choice(["in", "out", "left", "right", "up"])
    def frame(self, p):
        h, w = self.im.shape[:2]; p = p * .8 + ease(p) * .2
        base = max(W / w, H / h); z = base * 1.04; cx, cy = w / 2, h / 2
        if self.move == "in": z = base * (1.0 + .11 * p)
        elif self.move == "out": z = base * (1.11 - .11 * p)
        else:
            z = base * 1.08
            mx, my = (w - W / z) / 2, (h - H / z) / 2
            if self.move == "left": cx += mx * (.8 - 1.6 * p)
            if self.move == "right": cx -= mx * (.8 - 1.6 * p)
            if self.move == "up": cy += my * (.8 - 1.6 * p)
        M = np.float32([[z, 0, W / 2 - z * cx], [0, z, H / 2 - z * cy]])
        return cv2.warpAffine(self.im, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

class Clip:
    def __init__(self, path, dur):
        cap = cv2.VideoCapture(path); self.f = []
        while len(self.f) < int(dur * FPS) + 2:
            ok, fr = cap.read()
            if not ok: break
            self.f.append(fr)
        self.n = len(self.f); self.dur = dur
    def frame(self, p):
        need = p * self.dur * FPS
        if self.n < self.dur * FPS: need = p * (self.n - 1)   # short clip: play slightly slower, never loop
        return self.f[min(self.n - 1, int(need))]

class Headline:
    def __init__(self, path, box):
        im = cv2.imread(path); s = im.shape[1] / 1100.0
        bx, by, bw, bh = box
        # frame just the headline and a little context, so adverts and sidebars drop out
        cw = max(bw + 90, 640); cx = min(max(0, bx + bw / 2 - cw / 2), 1100 - cw)
        y0 = max(0, by - 70); y1 = min(im.shape[0] / s, by + bh + max(150, cw * .5 - bh - 70))
        crop = im[int(y0 * s):int(y1 * s), int(cx * s):int((cx + cw) * s)]
        k = min(1040 / cw, 580 / (y1 - y0))
        self.card = cv2.resize(crop, (int(cw * k), int((y1 - y0) * k)), interpolation=cv2.INTER_AREA)
        self.box = [int((bx - cx) * k), int((by - y0) * k), int(bw * k), int(bh * k)]
        bg = cv2.resize(self.card, (W, H)); self.bg = (cv2.GaussianBlur(bg, (0, 0), 22) * .28).astype(np.uint8)
    def frame(self, p, dur):
        card = self.card.copy(); x, y, w, h = self.box
        wipe = ease((p * dur - .45) / 1.1)
        if wipe > 0:   # highlighter pass over the real headline
            y1 = min(card.shape[0], y + h + 4); x1 = min(card.shape[1], x + int(w * wipe) + 4)
            roi = card[max(0, y - 2):y1, max(0, x - 6):x1]
            if roi.size: roi[:] = (roi.astype(np.float32) * np.array([.35, .88, 1.0])).astype(np.uint8)
        z = 1.0 + .07 * p; ch, cw = card.shape[:2]
        M = np.float32([[z, 0, W / 2 - z * cw / 2], [0, z, H / 2 - z * ch / 2]])
        out = self.bg.copy(); cv2.warpAffine(card, M, (W, H), dst=out, flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_TRANSPARENT)
        return out

def main():
    lines, total = timed()
    edit = json.load(open("edit.json"))
    mine = [l for l in lines if l["sec"] == SEC]
    t0, t1 = mine[0]["start"], mine[-1]["end"]
    f0, f1 = round(t0 * FPS), round(t1 * FPS)
    os.makedirs("out", exist_ok=True)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "22", "-maxrate", "3500k", "-bufsize", "7000k", "-pix_fmt", "yuv420p", f"out/{SEC}.mp4"], stdin=subprocess.PIPE)
    side = "left"
    for li, l in enumerate(mine):
        rnd = random.Random(1000 + l["n"])
        shots = edit[str(l["n"])]   # one or more assets for this line
        dur = l["end"] - l["start"]
        if li % 2 == 0 or rnd.random() < .3: side = rnd.choice(["left", "right"])
        head = shots[0]["kind"] == "headline"
        srcs = []
        for s in shots:
            if s["kind"] == "video": srcs.append(Clip(s["path"], dur / len(shots)))
            elif s["kind"] == "headline": srcs.append(Headline(s["path"], s["box"]))
            else: srcs.append(Still(s["path"], rnd, side))
        words = [] if head else layout(l, rnd, side, 600)
        call = None
        if l["callout"]:
            text = l["callout"]
            cjk = any(ord(c) > 0x2E7F for c in text)
            name, var = ("NotoSerifSC.ttf", "Black") if cjk or any(c in text for c in "≈→") else ("Anton-Regular.ttf", None)
            size = 96; fnt = font(name, size, var)
            while fnt.getlength(text) > (560 if not head else 900): size -= 4; fnt = font(name, size, var)
            spr = sprite(text, fnt, ACCENT[(l["n"] + 2) % len(ACCENT)])
            tw = [w[3] for w in l["words"] if any(c.isdigit() for c in w[0])]
            tc = tw[0] if tw else next((w[3] for w in l["words"] if w[2]), l["start"] + dur * .3)
            cx = (W - int(spr[3]) - 70) if side == "left" else 70
            call = (spr, tc, cx - spr[4], 44 if rnd.random() < .5 else H - spr[1].shape[0] - 30)
            if head: call = (spr, tc, (W - spr[1].shape[1]) // 2, H - spr[1].shape[0] - 6)
        title = None
        if li == 0 and SEC in TITLES:
            num, name = TITLES[SEC]
            title = (sprite(num, font("PlayfairDisplay-Italic.ttf", 84, "Regular"), ACCENT[0]), sprite(name.upper(), font("Poppins-Medium.ttf", 26), WHITE))
        a, b = round(l["start"] * FPS), round(l["end"] * FPS)
        for fi in range(max(a, f0), min(b, f1)):
            t = fi / FPS; p = (fi - a) / max(1, b - a - 1)
            k = min(len(srcs) - 1, int(p * len(srcs))); q = p * len(srcs) - k
            src = srcs[k]
            fr = src.frame(q, dur / len(srcs)) if head else src.frame(q)
            fr = fr.astype(np.float32)
            if not head:
                fr *= VIG
                if words: fr *= 1 - (1 - GRAD[side]) * ease((t - l["start"]) / .35 + .4)
                cur = None
                for it in words:
                    if t >= it["t"]: cur = it["g"]
                for it in words:
                    age = t - it["t"] + .05
                    if age <= 0: continue
                    al = ease(age / .16)
                    if it["g"] != cur and not it["emph"]: al *= .62      # earlier words settle back
                    put(fr, it["spr"], it["x"], it["y"] + int(7 * (1 - ease(age / .22))), al)
            if call and t >= call[1] - .05:
                age = t - call[1] + .05
                put(fr, call[0], int(call[2]), int(call[3] + 10 * (1 - ease(age / .35))), ease(age / .28))
            if title and t - l["start"] < 2.4:
                al = ease((t - l["start"]) / .3) * (1 - ease((t - l["start"] - 1.9) / .5))
                put(fr, title[0], W - title[0][1].shape[1] - 40 if side == "left" else 40, 14, al)
                put(fr, title[1], W - title[1][1].shape[1] - 40 if side == "left" else 40, 118, al)
            if li == 0: fr *= ease((t - l["start"]) / .3)
            ff.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes())
        print(SEC, li + 1, "/", len(mine), flush=True)
    ff.stdin.close(); assert ff.wait() == 0
main()
