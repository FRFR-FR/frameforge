"""Fetch open-licensed media. Usage: fetch.py <shard> <nshards>. Writes media zips, a manifest and thumbnails."""
import os, io, re, csv, sys, time, hashlib, zipfile, subprocess, requests
from PIL import Image
SH, N = int(sys.argv[1]), int(sys.argv[2])
REPO = os.environ["GITHUB_REPOSITORY"]; TAG = "china-media"; KEY = os.environ.get("PIXABAY")
S = requests.Session(); S.headers["User-Agent"] = f"china-doc-media/1.0 (https://github.com/{REPO})"
os.makedirs("media", exist_ok=True); os.makedirs("thumbs", exist_ok=True)
Q = [l.strip().split(";") for l in open("queries.txt", encoding="utf-8") if l.strip() and l[0] != "#"]
BULK = ("china|chinese|shanghai|beijing|hong kong|shenzhen|chengdu|guangzhou|china temple|chinese new year|lantern festival|dragon dance|"
        "china market|china street|china night|china people|chinese food|great wall|forbidden city|china train|china factory|china port|money|"
        "cash counting|gold|coins|stock market|luxury|shopping|wedding china|incense|buddhist temple|asia city|skyscraper|bank|credit card|casino|jewelry|"
        "construction|container ship|tea china|calligraphy|kung fu|china village|china river|rice field|macau|taiwan temple|singapore chinatown|chinatown").split("|")
rows, seen, hashes, api_t = [], set(), set(), [0.0]

def get(url, wait=0.4, **kw):
    for i in range(4):
        try:
            r = S.get(url, timeout=60, **kw); time.sleep(wait)
            if r.status_code == 429 or r.status_code >= 500: time.sleep(25 * (i + 1)); continue
            return r if r.ok else None
        except requests.RequestException: time.sleep(5)
    return None
def js(url, wait, **kw):
    r = get(url, wait, **kw)
    try: return r.json() if r else {}
    except ValueError: return {}

def pixabay(q, kind, page=1):
    if not KEY: return []
    d = js("https://pixabay.com/api/" + ("videos/" if kind == "video" else ""), 5.5,
           params={"key": KEY, "q": q[:100], "per_page": 40, "page": page, "safesearch": "true", **({"orientation": "horizontal"} if kind == "image" else {})})
    out = []
    for x in d.get("hits", []):
        if kind == "video":
            v = x["videos"]; f = v.get("medium") or v.get("small")
            if v.get("small", {}).get("height", 0) >= 720: f = v["small"]
            if not f or f.get("width", 0) < f.get("height", 1): continue
            u = f["url"]
        else: u = x.get("largeImageURL")
        out.append((kind, u, x.get("pageURL"), "Pixabay Content License", x.get("user"), x.get("tags"), "pixabay"))
    return out

def commons(q, kind):
    prop = "videoinfo" if kind == "video" else "imageinfo"; k = "vi" if kind == "video" else "ii"
    par = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": 30,
           "gsrsearch": f"filetype:{'video' if kind == 'video' else 'bitmap|drawing'} {q}", "prop": prop,
           k + "prop": "url|extmetadata|size" + ("|derivatives" if kind == "video" else "")}
    if kind == "image": par["iiurlwidth"] = 1600
    d = js("https://commons.wikimedia.org/w/api.php", 1.0, params=par); out = []
    for pg in sorted(d.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        i = (pg.get(prop) or [{}])[0]; m = i.get("extmetadata", {})
        lic = m.get("LicenseShortName", {}).get("value", ""); l = lic.lower()
        if "nc" in l.split("-") or "nd" in l.split("-") or not any(x in l for x in ("public domain", "cc0", "cc by", "pd")): continue
        if kind == "video":
            ds = [x for x in i.get("derivatives", []) if 360 <= int(x.get("height") or 0) <= 720]
            url = max(ds, key=lambda x: int(x["height"]))["src"] if ds else i.get("url")
        else: url = i.get("thumburl") or i.get("url")
        who = re.sub("<[^>]+>", "", m.get("Artist", {}).get("value", "")).strip()[:80]
        out.append((kind, url, i.get("descriptionurl"), lic, who, pg.get("title", "")[5:], "commons"))
    return out

def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration", "-of", "csv=p=0", p], capture_output=True, text=True).stdout.split()
    try: w, h = map(int, r[0].split(",")[:2]); return w, h, float(r[1])
    except Exception: return 0, 0, 0.0

def save(tag, rank, item, clip_start=0.0):
    kind, url, page, lic, who, title, src = item
    if not url or (url, clip_start) in seen: return 0
    seen.add((url, clip_start))
    r = get(url, 0.3, stream=True)
    if not r: return 0
    data = b""
    try:
        buf = io.BytesIO()
        for c in r.iter_content(1 << 20):
            buf.write(c)
            if buf.tell() > 80 * 1024 * 1024: return 0
        data = buf.getvalue()
    except requests.RequestException: return 0
    h = hashlib.sha1(data).hexdigest()
    if h in hashes: return 0
    hashes.add(h); base = f"{tag}__{src}_{h[:10]}"
    if kind == "image":
        try:
            im = Image.open(io.BytesIO(data))
            if im.width < 600 or im.height < 380: return 0
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA"); bg = Image.new("RGBA", im.size, (245, 242, 235, 255)); bg.alpha_composite(im); im = bg
            im = im.convert("RGB"); im.thumbnail((1600, 1600)); name = base + ".jpg"; im.save("media/" + name, quality=88)
            im.thumbnail((240, 160)); im.save(f"thumbs/{name}", quality=75)
        except Exception: return 0
        rows.append([name, tag, rank, kind, src, lic, who, title, page, url, 0]); return 1
    open("tmp.bin", "wb").write(data)
    w, ht, dur = probe("tmp.bin")
    if w < 480 or dur < 2.5: return 0
    # long footage is cut into several separate, non-overlapping clips
    starts = [0.0] if dur <= 16 else [dur * f for f in (0.12, 0.42, 0.72)][: max(1, min(3, int(dur // 10)))]
    made = 0
    for n, s in enumerate(starts):
        name = f"{base}_{n}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{s:.2f}", "-i", "tmp.bin", "-t", "7", "-an", "-vf",
                        "scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,fps=30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", "media/" + name], timeout=300)
        if os.path.exists("media/" + name) and os.path.getsize("media/" + name) > 30000:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "1", "-i", "media/" + name, "-frames:v", "1", "-vf", "scale=240:135", "thumbs/" + name + ".jpg"])
            rows.append([name, tag, rank, kind, src, lic, who, title, page, url, round(s, 2)]); made += 1
    return made

def take(tag, items, want):
    got = 0
    for rank, it in enumerate(items):
        if got >= want: break
        got += save(tag, rank, it)
    return got

def broaden(q, kind):
    words = q.split(); r = pixabay(q, kind)
    while len(r) < 3 and len(words) > 1: words = words[:-1]; r = pixabay(" ".join(words), kind)
    return r

start = time.time()
for j, row in enumerate(Q):
    if j % N != SH: continue
    tag, q = row[0], row[1]; cq = row[2] if len(row) > 2 else ""
    if q == "x": continue
    try:
        if cq: take(tag, commons(cq, "image"), 7); take(tag, commons(cq, "video"), 2)
        take(tag, broaden(q, "video"), 5)
        take(tag, broaden(q, "image"), 6)
    except Exception as e: print("ERR", tag, e)
    print(tag, len(rows), sum(r[3] == "video" for r in rows), flush=True)
# bulk China and money footage so the library clears 1000 videos and 2000 images
for j, q in enumerate(BULK):
    if j % N != SH or time.time() - start > 250 * 60: continue
    tag = "bulk_" + q.replace(" ", "_")
    try:
        take(tag, pixabay(q, "video") + pixabay(q, "video", 2), 35); take(tag, pixabay(q, "image"), 30); take(tag, commons(q, "video"), 6)
    except Exception as e: print("ERR", tag, e)
    print(tag, len(rows), sum(r[3] == "video" for r in rows), flush=True)

def gh(*a): subprocess.run(["gh", "release", *a, "-R", REPO], check=True)
with open(f"manifest-{SH:02d}.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow("file tag rank kind source licence author title page url clip_start".split()); w.writerows(rows)
with zipfile.ZipFile(f"media-{SH:02d}.zip", "w", zipfile.ZIP_STORED) as z:
    for r in rows: z.write("media/" + r[0], r[0])
with zipfile.ZipFile(f"thumbs-{SH:02d}.zip", "w") as z:
    for r in rows: z.write("thumbs/" + (r[0] + ".jpg" if r[3] == "video" else r[0]), r[0])
gh("upload", TAG, f"media-{SH:02d}.zip", f"manifest-{SH:02d}.csv", f"thumbs-{SH:02d}.zip", "--clobber")
