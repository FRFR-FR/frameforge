# Commons images of the actual gods, with licence info
import requests, json, os, re
S = requests.Session(); S.headers["User-Agent"] = "china-wealth-doc/1.0 (github.com/FRFR-FR/frameforge)"
os.makedirs("gods", exist_ok=True); out = []; seen = set()
Q = [("zhao", "Zhao Gongming"), ("zhao", "趙公明"), ("zhao", "玄壇元帥"), ("caishen", "Caishen statue"), ("caishen", "財神"), ("caishen", "財神爺 神像"),
     ("caishen", "God of Wealth China"), ("guanyu", "Guan Yu statue"), ("guanyu", "關公像"), ("guanyu", "Jingzhou Guan Yu giant statue")]
count = {}
for tag, q in Q:
    r = S.get("https://commons.wikimedia.org/w/api.php", params={"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": q + " filetype:bitmap", "gsrlimit": 30, "prop": "imageinfo", "iiprop": "url|extmetadata|size", "iiurlwidth": 1600}, timeout=60).json()
    for p in sorted(r.get("query", {}).get("pages", {}).values(), key=lambda p: p["index"]):
        i = p["imageinfo"][0]; m = i.get("extmetadata", {}); lic = m.get("LicenseShortName", {}).get("value", "")
        if p["title"] in seen or not re.match(r"(CC0|CC BY|Public domain|No restrictions)", lic) or i["width"] < 600 or count.get(tag, 0) >= 24: continue
        d = S.get(i["thumburl"], timeout=90)
        if d.status_code != 200: continue
        seen.add(p["title"]); n = count.get(tag, 0); count[tag] = n + 1; f = f"{tag}_{n:02d}.jpg"
        open("gods/" + f, "wb").write(d.content)
        out.append({"file": f, "title": p["title"], "licence": lic, "author": re.sub("<.*?>", "", m.get("Artist", {}).get("value", "")).strip()[:100], "page": i["descriptionurl"]})
json.dump(out, open("gods/info.json", "w"), ensure_ascii=False, indent=1); print(count)
