"""Real footage: your own files/links first, then openly licensed Wikimedia Commons video and photos."""
import json, math, os, re, subprocess, sys, time, requests
from common import ROOT, load

API = "https://commons.wikimedia.org/w/api.php"
S = requests.Session()
S.headers["User-Agent"] = "billionaire-video-builder/1.0 (GitHub Actions; personal video project)"
MAX_VIDEOS = int(os.environ.get("MAX_VIDEOS", 400))
MAX_IMAGES = int(os.environ.get("MAX_IMAGES", 2000))
MAX_GB = float(os.environ.get("MAX_TOTAL_GB", 8))      # the runner's disk is limited
MAX_FILE_MB = int(os.environ.get("MAX_FILE_MB", 80))
MAX_MINUTES = int(os.environ.get("MAX_MINUTES", 240))  # stop early and keep what we have
OK = re.compile(r"^(cc0|cc[ -]by([ -]sa)?([ -]\d.*)?|public domain|pd)", re.I)

def get(url, **kw):
    for n in range(4):
        r = S.get(url, timeout=120, **kw)
        if r.status_code not in (429, 500, 502, 503): break
        time.sleep(10 * (n + 1))
    r.raise_for_status()
    return r

def search(q, must, kind, limit):
    video = kind == "video"
    p = dict(action="query", format="json", generator="search", gsrnamespace=6, gsrlimit=50,
             gsrsearch=f"filetype:{kind} {q}")
    if video:
        p.update(prop="videoinfo", viprop="url|extmetadata|derivatives|size")
    else:
        p.update(prop="imageinfo", iiprop="url|extmetadata|size", iiurlwidth=1920)
    found, offset = [], 0
    while offset is not None and len(found) < limit:
        data = get(API, params={**p, "gsroffset": offset}).json()
        pages = data.get("query", {}).get("pages", {}).values()
        offset = data.get("continue", {}).get("gsroffset")
        for pg in sorted(pages, key=lambda x: x["index"]):
            info = pg.get("videoinfo" if video else "imageinfo", [{}])[0]
            meta = info.get("extmetadata", {})
            lic = meta.get("LicenseShortName", {}).get("value", "")
            if must.lower() not in pg["title"].lower() or not OK.match(lic): continue
            if video:
                d = [x for x in info.get("derivatives", []) if 360 <= x.get("height", 0) <= 1080]
                url = max(d, key=lambda x: x["height"])["src"] if d else info.get("url")
            else:
                if info.get("width", 0) < 800: continue
                url = info.get("thumburl") or info.get("url")
            if not url: continue
            artist = re.sub("<[^>]+>", "", meta.get("Artist", {}).get("value", "unknown")).strip()
            found.append(dict(url=url, title=pg["title"], artist=artist[:80], license=lic,
                              page=info.get("descriptionurl", ""), video=video))
            if len(found) >= limit: break
    return found

def main():
    media, credits, seen, missing = ROOT / "media", [], set(), []
    links = ROOT / "footage_urls.txt"
    if links.exists():
        for n, line in enumerate(links.read_text().splitlines()):
            if not line.strip() or line.startswith("#"): continue
            sec, url = line.split(maxsplit=1)
            out = media / "manual" / sec
            out.mkdir(parents=True, exist_ok=True)
            rc = subprocess.run(["yt-dlp", "-f", "bv*[height<=1080]+ba/b[height<=1080]",
                                 "--download-sections", "*0-90", "-o", str(out / f"link{n}.%(ext)s"), url]).returncode
            if rc: print(f"::warning::could not download {url}")
            else: credits.append(dict(title=url, artist="supplied by channel owner", license="see source", page=url))
    secs, start, size = load(), time.time(), 0
    total = {"video": 0, "bitmap": 0}
    caps = {"video": MAX_VIDEOS, "bitmap": MAX_IMAGES}
    jobs = [(sec, q, must, kind) for sec in secs for q, must in sec["queries"] for kind in caps]
    left = {k: sum(j[3] == k for j in jobs) for k in caps}
    counts = {sec["id"]: 0 for sec in secs}
    # first pass guarantees every section something, second pass fills up to the maximums
    for first in (True, False):
        todo = dict(left)
        for sec, q, must, kind in jobs:
            share = math.ceil((caps[kind] - total[kind]) / max(1, todo[kind]))
            todo[kind] -= 1
            want = min(share, 2 if first else share)
            if want <= 0 or time.time() - start > MAX_MINUTES * 60 or size > MAX_GB * 1e9: continue
            out = media / sec["id"]
            out.mkdir(parents=True, exist_ok=True)
            try:
                hits = search(q, must, kind, want + sum(counts.values()))
            except Exception as e:
                print(f"::warning::search failed for {q}: {e}"); continue
            got = 0
            for h in hits:
                if got >= want or size > MAX_GB * 1e9 or time.time() - start > MAX_MINUTES * 60: break
                if h["url"] in seen: continue
                ext = h["url"].split("?")[0].rsplit(".", 1)[-1].lower()
                if ext not in ("webm", "ogv", "mp4", "jpg", "jpeg", "png"): continue
                f = out / f"{counts[sec['id']]:04d}.{ext}"
                try:
                    with get(h["url"], stream=True) as r:
                        if int(r.headers.get("content-length", 0)) > MAX_FILE_MB * 1e6: continue
                        with open(f, "wb") as fh:
                            for chunk in r.iter_content(1 << 20): fh.write(chunk)
                except Exception as e:
                    f.unlink(missing_ok=True)
                    print(f"::warning::download failed {h['title']}: {e}"); continue
                seen.add(h["url"]); size += f.stat().st_size
                h["file"] = f"{sec['id']}/{f.name}"; credits.append(h)
                counts[sec["id"]] += 1; total[kind] += 1; got += 1
                time.sleep(0.5)
            print(f"{sec['id']} | {q} | {kind}: +{got} (videos {total['video']}, images {total['bitmap']}, {size/1e9:.1f} GB)", flush=True)
    for sec in secs:
        for name in {"one": "Elon Musk", "two": "Jeff Bezos", "three": "Mark Zuckerberg", "beast": "MrBeast"}.items():
            if name[0] == sec["id"] and not any(name[1].lower() in c["title"].lower() for c in credits):
                print(f"::warning::no openly licensed footage of {name[1]}; add your own to media/manual/{name[0]}/")
        manual = list((media / "manual" / sec["id"]).glob("*"))
        count = counts[sec["id"]]
        print(f"{sec['id']}: {count} fetched, {len(manual)} manual")
        if count + len(manual) == 0: missing.append(sec["id"])
    (media / "credits.json").write_text(json.dumps(credits, indent=1))
    if missing:
        sys.exit(f"No real footage for: {missing}. Add links to footage_urls.txt or files to media/manual/<section>/")

if __name__ == "__main__":
    main()
