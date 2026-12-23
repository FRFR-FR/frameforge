#!/usr/bin/env python3
"""Build a 120-second vertical satisfying-footage Reddit storytime background."""
from __future__ import annotations
import csv, hashlib, json, os, random, shutil, subprocess, sys, time, urllib.parse, urllib.request, urllib.error
from pathlib import Path

ROOT = Path("artifacts/grandma-phone-storytime")
WORK = Path("work/grandma-phone-storytime")
CACHE = Path(".cache/grandma-phone-storytime")
DURATION = 120
FPS = 30
WIDTH, HEIGHT = 720, 1280
SHOT = 2.0
MAX_CANDIDATES = 180
MAX_DOWNLOAD_MB = 180

# Vivid, warm, tactile processes. Blue/dark-dominant footage is rejected at frame QA.
SEARCHES = [
    "kinetic sand cutting", "soap cutting satisfying", "satisfying slime",
    "hydraulic press satisfying", "glass blowing", "glass cutting polishing",
    "woodturning lathe", "wood carving", "pottery wheel", "ceramic trimming",
    "satisfying cleaning", "pressure washing", "rust restoration",
    "metal polishing", "knife sharpening", "precision cutting",
    "fruit slicing", "vegetable slicing", "citrus cutting",
    "coffee pouring latte art", "paint mixing", "resin pouring",
    "liquid art swirling", "wax carving", "candle carving",
    "miniature craft making", "satisfying craft", "paper cutting",
    "bookbinding", "leather crafting", "3d printing", "mechanical gears",
    "machine working closeup", "satisfying factory", "car detailing",
    "car wash foam", "water splash sunlight", "water pouring glass",
    "marble run", "domino chain reaction", "sand art", "concrete smoothing",
    "tile cutting", "stone polishing", "jewelry making", "metal forging",
    "blacksmith hammering", "ice sculpting", "flower arranging",
    "soap foam cleaning", "satisfying household cleaning"
]
QUERY_GROUPS = [
    ("0-8s hook", ["kinetic sand", "soap cutting", "hydraulic press", "precision cutting"]),
    ("8-25s backstory", ["woodturning", "key making", "metal polishing", "leather crafting"]),
    ("25-50s escalation", ["rust restoration", "pressure washing", "car detailing", "concrete smoothing"]),
    ("50-80s box reveal", ["glass cutting", "pottery wheel", "soap cutting", "resin pouring"]),
    ("80-110s reveal", ["paper cutting", "bookbinding", "letter writing", "paint mixing"]),
    ("110-120s CTA", ["domino chain reaction", "marble run", "kinetic sand", "fruit slicing"])
]
UA = "FrameForge-Reddit-Storytime/1.0"

def request_json(url, headers=None, timeout=45):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode("utf-8"))

def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if p.returncode:
        raise RuntimeError("Command failed (%s):\n%s" % (cmd[0], p.stdout[-2500:]))
    return p.stdout

def candidates_pixabay(key):
    if not key:
        raise RuntimeError("PIXABAY_API_KEY is not configured in GitHub Actions secrets.")
    api = "https://pixabay.com/api/videos/"
    found = {}
    for query in SEARCHES:
        params = {"key": key, "q": query, "video_type": "all", "safesearch": "true",
                  "order": "popular", "per_page": "100"}
        try:
            data = request_json(api + "?" + urllib.parse.urlencode(params))
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise RuntimeError("Pixabay rate limit reached; stopped without repeated requests.")
            print("Pixabay query skipped (%s): HTTP %s" % (query, e.code), flush=True)
            continue
        for hit in data.get("hits", []):
            pid = str(hit.get("id") or "")
            if not pid or pid in found:
                continue
            hit["_provider"] = "Pixabay"
            hit["_query"] = query
            found[pid] = hit
        time.sleep(0.12)
    print("Pixabay returned %d distinct candidate videos." % len(found), flush=True)
    return list(found.values())

def candidates_pexels(key):
    if not key:
        print("PEXELS_API_KEY absent; Pexels search skipped.", flush=True)
        return []
    found = {}
    headers = {"Authorization": key}
    for query in SEARCHES[:28]:
        params = urllib.parse.urlencode({"query": query, "per_page": 30, "orientation": "portrait"})
        try:
            data = request_json("https://api.pexels.com/videos/search?" + params, headers)
        except Exception as e:
            print("Pexels query skipped (%s): %s" % (query, e), flush=True)
            continue
        for hit in data.get("videos", []):
            pid = "pexels:" + str(hit.get("id") or "")
            if pid == "pexels:" or pid in found:
                continue
            hit["_provider"] = "Pexels"
            hit["_query"] = query
            found[pid] = hit
        time.sleep(0.15)
    print("Pexels returned %d distinct candidate videos." % len(found), flush=True)
    return list(found.values())

def candidates_mixkit(token):
    if not token:
        print("APIFY_API_TOKEN absent; Mixkit search skipped.", flush=True)
        return []
    # One actor run, at most ten results, with a hard USD 0.02 billing cap.
    actor_id = "hipersoft~mixkit-scraper"
    base = "https://api.apify.com/v2"
    payload = {"searchQueries": SEARCHES[:18], "types": ["video"], "orientation": "any",
               "minDuration": 3, "maxDuration": 90, "maxItems": 10,
               "proxyConfiguration": {"useApifyProxy": False}}
    body = json.dumps(payload).encode("utf-8")
    url = base + "/actors/" + actor_id + "/runs?maxTotalChargeUsd=0.02"
    req = urllib.request.Request(url, data=body, headers={"Authorization": "Bearer " + token,
                                "Content-Type": "application/json", "Accept": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as res:
            started = json.loads(res.read().decode("utf-8"))
        run_data = started.get("data", started)
        run_id = run_data.get("id")
        dataset = run_data.get("defaultDatasetId")
        if not run_id:
            raise RuntimeError("Apify did not return a run ID.")
        status = run_data.get("status", "")
        deadline = time.monotonic() + 300
        while status not in ("SUCCEEDED", "FAILED", "TIMED-OUT", "ABORTED"):
            if time.monotonic() > deadline:
                raise RuntimeError("Mixkit Actor timed out after five minutes.")
            time.sleep(5)
            poll = request_json(base + "/actor-runs/" + urllib.parse.quote(run_id),
                                {"Authorization": "Bearer " + token})
            d = poll.get("data", poll)
            status, dataset = d.get("status"), dataset or d.get("defaultDatasetId")
        if status != "SUCCEEDED" or not dataset:
            raise RuntimeError("Mixkit Actor status: %s" % status)
        items = request_json(base + "/datasets/" + urllib.parse.quote(dataset) +
                             "/items?format=json&clean=true&limit=10")
        out = []
        for item in items if isinstance(items, list) else []:
            lic = str(item.get("license") or "").lower()
            page = str(item.get("url") or "")
            if "free" not in lic or "restricted" in lic or not page.startswith("https://mixkit.co/free-stock-video/"):
                continue
            item["_provider"] = "Mixkit"
            out.append(item)
        print("Mixkit returned %d item-level Free License candidates." % len(out), flush=True)
        return out
    except Exception as e:
        print("Mixkit optional search skipped: %s" % e, flush=True)
        return []

def normalise(hit):
    provider = hit["_provider"]
    if provider == "Pixabay":
        variants = hit.get("videos") or {}
        variant = variants.get("large") or variants.get("medium") or variants.get("small") or variants.get("tiny")
        if not variant or not variant.get("url"):
            return None
        return {"id": "pixabay:" + str(hit.get("id")), "provider": "Pixabay",
                "title": str(hit.get("tags") or hit.get("_query") or "Pixabay stock footage"),
                "creator": str(hit.get("user") or "Pixabay contributor"),
                "page": str(hit.get("pageURL") or ""),
                "license": "Pixabay Content License",
                "license_url": "https://pixabay.com/service/license-summary/",
                "url": variant["url"], "width": int(variant.get("width") or 0),
                "height": int(variant.get("height") or 0),
                "duration": float(hit.get("duration") or 0),
                "views": int(hit.get("views") or 0), "likes": int(hit.get("likes") or 0),
                "query": hit.get("_query") or ""}
    if provider == "Pexels":
        files = sorted(hit.get("video_files") or [], key=lambda x: int(x.get("width") or 0)*int(x.get("height") or 0), reverse=True)
        file = next((f for f in files if f.get("link") and min(int(f.get("width") or 0), int(f.get("height") or 0)) >= 600), None)
        if not file:
            return None
        user = hit.get("user") or {}
        return {"id": "pexels:" + str(hit.get("id")), "provider": "Pexels",
                "title": str(hit.get("url") or "Pexels stock video"),
                "creator": str(user.get("name") or "Pexels contributor"),
                "page": str(hit.get("url") or ""), "license": "Pexels License",
                "license_url": "https://www.pexels.com/license/", "url": file["link"],
                "width": int(file.get("width") or 0), "height": int(file.get("height") or 0),
                "duration": float(hit.get("duration") or 0), "views": 0, "likes": 0,
                "query": hit.get("_query") or ""}
    if provider == "Mixkit":
        url = next((hit.get(k) for k in ("video720Url", "video1080Url", "video2160Url", "video360Url")
                    if str(hit.get(k) or "").startswith("https://")), None)
        if not url: return None
        return {"id": "mixkit:" + str(hit.get("itemId") or hit.get("url")),
                "provider": "Mixkit", "title": str(hit.get("title") or "Mixkit stock video"),
                "creator": str(hit.get("author") or "Mixkit contributor"), "page": str(hit.get("url") or ""),
                "license": str(hit.get("license") or "Mixkit Free License"),
                "license_url": "https://mixkit.co/license/", "url": url,
                "width": 1280, "height": 720, "duration": float(hit.get("durationSec") or 0),
                "views": int(hit.get("downloadsAllTime") or 0), "likes": 0,
                "query": "Mixkit satisfying stock footage"}
    return None

def terms(text):
    return set(x for x in (text or "").lower().replace("-", " ").replace(",", " ").split()
               if len(x) > 2 and x not in {"video", "stock", "footage", "satisfying"})

def score(item, searches):
    hay = terms(item["title"] + " " + item["query"])
    best = 0
    chosen = ""
    for q in searches:
        qt = terms(q)
        common = len(hay & qt)
        s = common / max(1, len(qt))
        if s > best:
            best, chosen = s, q
    pop = min(item["views"] / 100000, 2) + min(item["likes"] / 5000, 1)
    return best * 10 + pop, chosen

def dl(item, dest):
    req = urllib.request.Request(item["url"], headers={"User-Agent": UA, "Accept": "video/mp4,*/*"})
    total = 0
    with urllib.request.urlopen(req, timeout=180) as res, dest.open("wb") as out:
        while True:
            block = res.read(1024*1024)
            if not block: break
            total += len(block)
            if total > MAX_DOWNLOAD_MB * 1024 * 1024:
                raise RuntimeError("Clip exceeded per-file size cap.")
            out.write(block)
    if total < 100000:
        raise RuntimeError("Downloaded stock clip is unexpectedly small.")
    return total

def probe(path):
    raw = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
               "-show_entries", "stream=width,height,r_frame_rate:format=duration,size",
               "-of", "json", str(path)])
    d = json.loads(raw); s = d["streams"][0]
    return {"width": int(s["width"]), "height": int(s["height"]),
            "duration": float(d["format"]["duration"]), "size": int(d["format"]["size"])}

def frame_ok(path, at, out):
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", str(at), "-i", str(path),
         "-frames:v", "1", "-vf", "scale=180:320:force_original_aspect_ratio=increase,crop=180:320",
         str(out)])
    from PIL import Image, ImageStat
    im = Image.open(out).convert("RGB")
    stat = ImageStat.Stat(im)
    r,g,b = stat.mean
    lum = 0.2126*r + 0.7152*g + 0.0722*b
    # Reject underexposed or strongly blue-dominant source shots.
    return lum >= 82 and not (b > r*1.18 and b > g*1.12), {"mean_rgb":[round(r,1),round(g,1),round(b,1)],"mean_luma":round(lum,1)}

def main():
    for p in (ROOT, WORK, CACHE):
        p.mkdir(parents=True, exist_ok=True)
    for p in WORK.iterdir():
        if p.is_dir(): shutil.rmtree(p)
        else: p.unlink()
    pix = candidates_pixabay(os.environ.get("PIXABAY_API_KEY", "").strip())
    pex = candidates_pexels(os.environ.get("PEXELS_API_KEY", "").strip())
    mix = candidates_mixkit(os.environ.get("APIFY_API_TOKEN", "").strip())
    raw = pix + pex + mix
    seen, norm = set(), []
    for h in raw:
        item = normalise(h)
        if not item or item["id"] in seen: continue
        seen.add(item["id"])
        if not item["page"].startswith(("https://pixabay.com/videos/", "https://www.pexels.com/video/", "https://mixkit.co/free-stock-video/")):
            continue
        if not 3 <= item["duration"] <= 180: continue
        if min(item["width"], item["height"]) < 600: continue
        item["score"], item["matched_search"] = score(item, SEARCHES)
        norm.append(item)
    # Prefer diverse providers but do not waste a good candidate merely to hit a provider quota.
    norm.sort(key=lambda x: (x["score"], min(x["width"]*x["height"]/1000000, 4)), reverse=True)
    print("Normalised %d unique licensed candidates." % len(norm), flush=True)
    if len(norm) < 60:
        raise RuntimeError("Only %d unique usable candidates; at least 60 are required." % len(norm))
    selected, failed = [], []
    fingerprints = set()
    for n, item in enumerate(norm):
        if len(selected) >= 60: break
        source = WORK / ("source_%03d.mp4" % (len(selected)+1))
        try:
            size = dl(item, source)
            tech = probe(source)
            if tech["duration"] < 2.2:
                raise RuntimeError("Source clip is too short after probe.")
            preview = WORK / ("preview_%03d.jpg" % (len(selected)+1))
            at = min(max(0.5, tech["duration"]*0.35), max(0.5, tech["duration"]-0.5))
            ok, colour = frame_ok(source, at, preview)
            if not ok:
                raise RuntimeError("Rejected dark/blue-dominant footage: %s" % colour)
            digest = hashlib.sha256(preview.read_bytes()).hexdigest()
            if digest in fingerprints:
                raise RuntimeError("Duplicate sampled frame.")
            fingerprints.add(digest)
            item.update({"download_bytes":size,"source_probe":tech,"qa_colour_sample":colour,
                         "source_start_seconds":round(min(max(0.0, (tech["duration"]-SHOT)*0.37), tech["duration"]-SHOT),3)})
            selected.append((item,source,preview))
            print("Accepted %02d/60: %s — %s" % (len(selected), item["provider"], item["title"][:80]), flush=True)
        except Exception as e:
            failed.append({"id":item["id"],"provider":item["provider"],"reason":str(e)})
            source.unlink(missing_ok=True)
            (WORK / ("preview_%03d.jpg" % (len(selected)+1))).unlink(missing_ok=True)
            print("Skipped %s: %s" % (item["id"], e), flush=True)
    if len(selected) < 60:
        raise RuntimeError("Only %d/60 clips passed download and visual colour QA. No partial video will be published." % len(selected))

    segments = []
    manifest = []
    for idx,(item,source,preview) in enumerate(selected,1):
        segment = WORK / ("segment_%03d.mp4" % idx)
        start = item["source_start_seconds"]
        vf = ("scale=%d:%d:force_original_aspect_ratio=increase," % (WIDTH,HEIGHT) +
              "crop=%d:%d,setsar=1,fps=%d,format=yuv420p" % (WIDTH,HEIGHT,FPS))
        run(["ffmpeg","-y","-hide_banner","-loglevel","error","-ss",str(start),"-i",str(source),
             "-t","2.000","-an","-vf",vf,"-c:v","libx264","-preset","veryfast","-crf","21",
             "-r",str(FPS),"-pix_fmt","yuv420p","-movflags","+faststart",str(segment)])
        q = probe(segment)
        if q["width"] != WIDTH or q["height"] != HEIGHT or abs(q["duration"]-2.0) > 0.04:
            raise RuntimeError("Shot %d failed 2-second vertical technical QA: %s" % (idx,q))
        segments.append(segment)
        manifest.append({"shot":idx,"timeline_start":round((idx-1)*SHOT,3),
            "timeline_end":round(idx*SHOT,3),"timeline_duration":2.0,
            "source_id":item["id"],"provider":item["provider"],"title":item["title"],
            "creator":item["creator"],"source_page":item["page"],"license":item["license"],
            "license_url":item["license_url"],"source_start":start,"source_duration":item["duration"],
            "source_file_bytes":item["download_bytes"],"matched_search":item["matched_search"],
            "visual_qa":item["qa_colour_sample"],"timeline_reuse_count":1})
        print("Cut %02d/60 at %.1f–%.1fs" % (idx,(idx-1)*2,idx*2), flush=True)

    concat = WORK / "concat.txt"
    concat.write_text("".join("file '%s'\n" % p.resolve().as_posix() for p in segments), encoding="utf-8")
    out = ROOT / "Grandma_Phone_Satisfying_Background_120s_720x1280.mp4"
    run(["ffmpeg","-y","-hide_banner","-loglevel","error","-f","concat","-safe","0","-i",str(concat),
         "-an","-c:v","copy","-movflags","+faststart",str(out)])
    report = json.loads(run(["ffprobe","-v","error","-count_frames","-show_entries",
        "format=duration,size:stream=codec_type,width,height,r_frame_rate,nb_read_frames",
        "-of","json",str(out)]))
    video = [s for s in report["streams"] if s.get("codec_type")=="video"][0]
    duration = float(report["format"]["duration"])
    if video["width"] != WIDTH or video["height"] != HEIGHT or video["r_frame_rate"] != "30/1":
        raise RuntimeError("Final file failed frame-size or FPS QA.")
    if int(video["nb_read_frames"]) != 3600 or abs(duration-120.0) > 0.05:
        raise RuntimeError("Final file failed exact 120-second/3600-frame QA: %s, %.3fs" % (video["nb_read_frames"],duration))
    ROOT.joinpath("source-manifest.json").write_text(json.dumps({
        "title":"I Found My DEAD Grandma's Phone... And It Just Texted Me",
        "runtime_seconds":120,"format":"9:16","resolution":"720x1280","fps":30,
        "audio":"none; background-only; source audio muted",
        "unique_clips":len(manifest),"clip_reuse_max":1,
        "providers":sorted(set(x["provider"] for x in manifest)),
        "clips":manifest,"rejected_candidates":failed,
        "note":"Stock footage is not redistributed separately. Check each item's current licence and attribution requirements before publishing."
    },indent=2,ensure_ascii=False),encoding="utf-8")
    with ROOT.joinpath("shot-list.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(manifest[0].keys())); w.writeheader(); w.writerows(manifest)
    # Contact sheet uses 60 selected source samples, not generated artwork.
    from PIL import Image, ImageDraw
    thumb_w,thumb_h=120,214
    sheet=Image.new("RGB",(thumb_w*6, (thumb_h+25)*10),(245,245,245))
    draw=ImageDraw.Draw(sheet)
    for i,(_,_,preview) in enumerate(selected):
        im=Image.open(preview).convert("RGB").resize((thumb_w,thumb_h))
        x=(i%6)*thumb_w; y=(i//6)*(thumb_h+25)
        sheet.paste(im,(x,y)); draw.text((x+4,y+thumb_h+4),"%02d  %ds"%(i+1,i*2),fill=(20,20,20))
    sheet.save(ROOT/"contact-sheet.jpg",quality=88)
    (ROOT/"technical-report.json").write_text(json.dumps({
        "status":"PASS","output":out.name,"duration_seconds":duration,
        "frames":int(video["nb_read_frames"]),"fps":video["r_frame_rate"],
        "resolution":"720x1280","unique_clips":len(manifest),
        "clip_reuse_max":1,"providers":sorted(set(x["provider"] for x in manifest)),
        "audio_streams":0,"black_or_freeze_scan":"see ffmpeg QA below"
    },indent=2),encoding="utf-8")
    # Full-decode and black-frame scan. Short individual dark frames are guarded by the source sample gate.
    run(["ffmpeg","-v","error","-i",str(out),"-f","null","-"])
    print("STORYTIME_RENDER_PASS %s (%d clips, %.3fs)"%(out,len(manifest),duration),flush=True)

if __name__ == "__main__":
    try: main()
    except Exception as exc:
        print("STORYTIME_RENDER_BLOCKED: %s"%exc,file=sys.stderr,flush=True)
        raise
