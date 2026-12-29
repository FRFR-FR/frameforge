"""Real footage: your own files/links first, then openly licensed Wikimedia Commons video and photos."""
import json, re, subprocess, sys, time, requests
from common import ROOT, load

API = "https://commons.wikimedia.org/w/api.php"
S = requests.Session()
S.headers["User-Agent"] = "billionaire-video-builder/1.0 (GitHub Actions; personal video project)"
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
    p = dict(action="query", format="json", generator="search", gsrnamespace=6, gsrlimit=25,
             gsrsearch=f"filetype:{kind} {q}")
    if video:
        p.update(prop="videoinfo", viprop="url|extmetadata|derivatives|size")
    else:
        p.update(prop="imageinfo", iiprop="url|extmetadata|size", iiurlwidth=1920)
    pages = get(API, params=p).json().get("query", {}).get("pages", {}).values()
    found = []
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
    for sec in load():
        out = media / sec["id"]
        out.mkdir(parents=True, exist_ok=True)
        count = 0
        for q, must in sec["queries"]:
            for kind, limit in (("video", 2), ("bitmap", 4)):
                try:
                    hits = search(q, must, kind, limit)
                except Exception as e:
                    print(f"::warning::search failed for {q}: {e}"); continue
                for h in hits:
                    if h["url"] in seen: continue
                    ext = h["url"].split("?")[0].rsplit(".", 1)[-1].lower()
                    if ext not in ("webm", "ogv", "mp4", "jpg", "jpeg", "png"): continue
                    try:
                        with get(h["url"], stream=True) as r:
                            if int(r.headers.get("content-length", 0)) > 250e6: continue
                            f = out / f"{count:02d}.{ext}"
                            with open(f, "wb") as fh:
                                for chunk in r.iter_content(1 << 20): fh.write(chunk)
                    except Exception as e:
                        print(f"::warning::download failed {h['title']}: {e}"); continue
                    seen.add(h["url"]); credits.append(h); count += 1
                    time.sleep(1)
        for name in {"one": "Elon Musk", "two": "Jeff Bezos", "three": "Mark Zuckerberg", "beast": "MrBeast"}.items():
            if name[0] == sec["id"] and not any(name[1].lower() in c["title"].lower() for c in credits):
                print(f"::warning::no openly licensed footage of {name[1]}; add your own to media/manual/{name[0]}/")
        manual = list((media / "manual" / sec["id"]).glob("*"))
        print(f"{sec['id']}: {count} fetched, {len(manual)} manual")
        if count + len(manual) == 0: missing.append(sec["id"])
    (media / "credits.json").write_text(json.dumps(credits, indent=1))
    if missing:
        sys.exit(f"No real footage for: {missing}. Add links to footage_urls.txt or files to media/manual/<section>/")

if __name__ == "__main__":
    main()
