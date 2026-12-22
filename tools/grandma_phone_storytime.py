#!/usr/bin/env python3
"""Build a 120-second vertical satisfying-footage background from distinct licensed stock clips."""
from __future__ import annotations
import concurrent.futures, hashlib, json, os, random, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

API = "https://pixabay.com/api/videos/"
LICENSE_URL = "https://pixabay.com/service/license-summary/"
UA = "FrameForge-Reddit-Storytime/1.0"
ROOT = Path("artifacts/grandma-phone-storytime")
RAW = ROOT / "source"
CUTS = ROOT / "cuts"
TARGET = 60
SEGMENT_SECONDS = 2
WIDTH, HEIGHT, FPS = 1080, 1920, 30
MAX_DOWNLOAD_BYTES = 85 * 1024 * 1024
QUERIES = [
    ("kinetic sand cutting", "Kinetic sand cutting and sculpting"),
    ("soap cutting asmr", "Soap cutting and carving"),
    ("slime mixing asmr", "Slime stretching and mixing"),
    ("pottery wheel throwing", "Pottery wheel and clay shaping"),
    ("woodturning lathe", "Woodturning and woodworking"),
    ("glass blowing molten glass", "Glass blowing and glass shaping"),
    ("pressure washer cleaning", "Pressure washing and surface cleaning"),
    ("fruit slicing knife", "Fruit slicing and food preparation"),
    ("vegetable chopping knife", "Vegetable chopping and precision cutting"),
    ("paint mixing swirling", "Paint mixing and liquid pigments"),
    ("car detailing polishing", "Car detailing and polishing"),
    ("metal polishing grinding", "Metal polishing and restoration"),
    ("wood sanding woodworking", "Sanding and finishing wood"),
    ("ceramic glazing pottery", "Ceramic glazing and craft"),
    ("coffee pouring latte art", "Coffee pouring and latte art"),
    ("hydraulic press crushing", "Hydraulic press satisfying crushing"),
    ("bread slicing knife", "Bread slicing and cutting"),
    ("satisfying pressure washing", "Satisfying deep cleaning"),
    ("liquid paint mixing swirl", "Colorful liquid and paint mixing"),
    ("satisfying window cleaning", "Satisfying window cleaning and squeegee"),
]
# Each entry is a set of tag groups; every group must match at least one tag.
REQUIRED = {
    "kinetic sand cutting": (("kinetic sand", "sand"), ("cutting", "slicing", "sculpting", "carving", "molding", "moulding")),
    "soap cutting asmr": (("soap",), ("cutting", "slicing", "carving", "shaving", "knife")),
    "slime mixing asmr": (("slime",), ("stretching", "squishing", "mixing", "pouring", "pulling")),
    "pottery wheel throwing": (("pottery", "clay", "ceramic"), ("wheel", "throwing", "shaping", "smoothing")),
    "woodturning lathe": (("wood", "woodworking"), ("lathe", "turning", "sanding", "carpentry")),
    "glass blowing molten glass": (("glass",), ("blowing", "melting", "shaping", "grinding", "polishing")),
    "pressure washer cleaning": (("pressure washer", "power washer"), ("washing", "cleaning", "jet", "spray")),
    "fruit slicing knife": (("fruit", "vegetable"), ("slicing", "cutting", "knife", "chopping")),
    "vegetable chopping knife": (("vegetable",), ("chopping", "slicing", "knife", "cutting")),
    "paint mixing swirling": (("paint", "ink", "pigment"), ("mixing", "swirl", "pouring", "splash")),
    "car detailing polishing": (("car", "vehicle", "automobile"), ("detailing", "washing", "polishing", "cleaning")),
    "metal polishing grinding": (("metal",), ("polishing", "grinding", "buffing", "sanding")),
    "wood sanding woodworking": (("wood", "woodworking"), ("sanding", "carpentry", "lathe", "turning")),
    "ceramic glazing pottery": (("ceramic", "pottery"), ("glazing", "glaze", "painting", "shaping")),
    "coffee pouring latte art": (("coffee",), ("pouring", "latte art", "coffee stream")),
    "hydraulic press crushing": (("hydraulic",), ("press",), ("crushing", "squashing", "compression")),
    "bread slicing knife": (("bread",), ("carving", "cutting", "slicing", "knife")),
    "satisfying pressure washing": (("pressure", "cleaning", "washing"), ("jet", "scrubbing", "spraying", "power washing")),
    "liquid paint mixing swirl": (("liquid", "paint", "ink", "pigment"), ("mixing", "swirling", "pouring", "swirl")),
    "satisfying window cleaning": (("window", "glass"), ("squeegee", "cleaning", "washing", "wiping")),
}
NEGATIVE = {
    "snail", "cat", "kitten", "dog", "animal", "wildlife", "bird", "insect",
    "shell", "nature", "garden", "plant", "flower", "forest", "landscape",
    "living room", "interior", "house", "home", "furniture", "decor", "sofa",
    "fireplace", "candle", "lantern", "clock", "pendulum", "physics", "science",
    "experiment", "road", "city", "traffic", "highway", "driving", "travel",
    "sunrise", "sunset", "portrait", "model", "woman", "man", "people", "person",
    "human", "black background", "black", "night", "dark", "blue", "neon", "cartoon",
    "animation", "logo", "medical", "weapon", "firearm", "blood",
}
def request_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 3:
                time.sleep(5 * (attempt + 1)); continue
            detail=e.read(1200).decode("utf-8",errors="replace")
            raise RuntimeError(f"Pixabay API returned HTTP {e.code}: {detail}") from None
        except (urllib.error.URLError, TimeoutError):
            if attempt == 3: raise
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("Pixabay search retries exhausted")
def probe(path: Path) -> dict:
    p = subprocess.run(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=width,height,duration","-show_entries","format=duration,size","-of","json",str(path)],capture_output=True,text=True)
    if p.returncode: raise RuntimeError("ffprobe rejected downloaded video")
    d=json.loads(p.stdout); s=d["streams"][0]
    return {"width":int(s["width"]),"height":int(s["height"]),"duration":float(d["format"].get("duration") or s.get("duration") or 0),"bytes":int(d["format"].get("size") or path.stat().st_size)}
def search_pixabay(key: str) -> list[dict]:
    candidates=[]; seen=set()
    for query, category in QUERIES:
        params={"key":key,"q":query,"video_type":"all","orientation":"horizontal","safesearch":"true","order":"popular","per_page":"100"}
        data=request_json(API+"?"+urllib.parse.urlencode(params))
        hits=data.get("hits",[])
        ranked=[]
        for h in hits:
            ident=str(h.get("id",""))
            tag_list=[t.strip().lower().replace("-", " ").replace("_", " ") for t in str(h.get("tags") or "").split(",") if t.strip()]
            tags=" | ".join(tag_list)
            page=str(h.get("pageURL") or "")
            if not ident or ident in seen or not page.startswith("https://pixabay.com/videos/"): continue
            if any(n in tag_list for n in NEGATIVE): continue
            if category != "Car detailing and polishing" and any(n in tag_list for n in ("car", "vehicle", "automobile", "driving")): continue
            if not all(any(re.search(r"\b" + re.escape(term) + r"\b", tag) for tag in tag_list for term in group) for group in REQUIRED[query]): continue
            duration=float(h.get("duration") or 0)
            variants=h.get("videos") or {}
            v=variants.get("large") or variants.get("medium")
            if not isinstance(v,dict) or not str(v.get("url","")).startswith("https://"): continue
            w=int(v.get("width") or 0); ht=int(v.get("height") or 0)
            if min(w,ht)<600 or duration<4: continue
            ranked.append((int(h.get("views") or 0)+int(h.get("likes") or 0)*25,h,v,category,query))
        ranked.sort(key=lambda x:x[0],reverse=True)
        # Round-robin category contribution prevents one topic dominating the reel.
        for _,h,v,cat,q in ranked[:7]:
            ident=str(h["id"])
            if ident in seen: continue
            seen.add(ident)
            candidates.append({"id":ident,"title":str(h.get("tags") or cat).replace(","," • "),"creator":str(h.get("user") or "Pixabay contributor"),"creator_id":str(h.get("user_id") or ""),"page_url":h["pageURL"],"license":"Pixabay Content License","license_url":LICENSE_URL,"category":cat,"query":q,"duration":float(h.get("duration") or 0),"width":int(v.get("width") or 0),"height":int(v.get("height") or 0),"download_url":v["url"]})
        print(f"Pixabay query '{query}': {len(ranked)} eligible; shortlisted {min(7,len(ranked))}",flush=True)
        time.sleep(1.0)
    return candidates
def download(item: dict, idx: int) -> tuple[dict,Path]:
    dest=RAW/f"{idx:03d}_{item['id']}.mp4"; dest.parent.mkdir(parents=True,exist_ok=True)
    req=urllib.request.Request(item["download_url"],headers={"User-Agent":UA,"Accept":"video/mp4,*/*","Referer":"https://pixabay.com/"})
    try:
        with urllib.request.urlopen(req,timeout=180) as r,dest.open("wb") as out:
            total=0
            while True:
                b=r.read(1024*1024)
                if not b: break
                total+=len(b)
                if total>MAX_DOWNLOAD_BYTES: raise RuntimeError("clip exceeds 85 MB download cap")
                out.write(b)
        if total<80_000: raise RuntimeError("download too small to be a valid stock clip")
        tech=probe(dest)
        if min(tech["width"],tech["height"])<600 or tech["duration"]<3.5: raise RuntimeError("downloaded clip failed resolution/duration QA")
        item.update({"downloaded_bytes":total,"technical":tech,"downloaded_file":dest.name})
        return item,dest
    except Exception:
        dest.unlink(missing_ok=True); raise
def encode_segment(src: Path, dest: Path, idx: int):
    # Center crop-to-fill preserves a true 9:16 canvas without stretching.
    vf=f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=increase,crop={WIDTH}:{HEIGHT},setsar=1,fps={FPS},format=yuv420p"
    cmd=["ffmpeg","-y","-hide_banner","-loglevel","error","-i",str(src),"-ss","0","-t",str(SEGMENT_SECONDS),"-an","-vf",vf,"-c:v","libx264","-preset","veryfast","-crf","22","-r",str(FPS),"-frames:v",str(SEGMENT_SECONDS*FPS),"-movflags","+faststart",str(dest)]
    subprocess.run(cmd,check=True)
def main():
    key=os.environ.get("PIXABAY_API_KEY","").strip()
    if not key: raise RuntimeError("PIXABAY_API_KEY GitHub Actions secret is missing.")
    ROOT.mkdir(parents=True,exist_ok=True); RAW.mkdir(parents=True,exist_ok=True); CUTS.mkdir(parents=True,exist_ok=True)
    candidates=search_pixabay(key)
    if len(candidates)<TARGET: raise RuntimeError(f"Only {len(candidates)} unique eligible Pixabay videos found; need {TARGET}. No duplicate footage will be substituted.")
    # Keep a broad reserve so oversized or unavailable downloads can be replaced without reusing footage.
    chosen=[]; counts={}
    for c in candidates:
        if counts.get(c["category"],0)>=5: continue
        chosen.append(c); counts[c["category"]]=counts.get(c["category"],0)+1
    if len(chosen)<TARGET:
        for c in candidates:
            if c not in chosen: chosen.append(c)
    downloaded=[]; errors=[]; attempt=0
    # Download sequentially, stopping only after 60 different assets pass technical QA.
    for item in chosen:
        if len(downloaded)>=TARGET: break
        attempt+=1
        try:
            got,src=download(item,attempt); downloaded.append((got,src))
            print(f"Downloaded {len(downloaded)}/{TARGET}: {got['title']} ({got['technical']['width']}x{got['technical']['height']})",flush=True)
        except Exception as e:
            errors.append({"id":item["id"],"reason":str(e)})
            print(f"Rejected {item['id']}: {e}",flush=True)
    if len(downloaded)<TARGET:
        raise RuntimeError(f"Only {len(downloaded)} of {TARGET} clips passed download QA after trying {attempt} unique candidates. Refusing to repeat footage.")
    # The ordered 60-shot timeline is 120 seconds exactly, one source per shot.
    timeline=[]
    for i,(item,src) in enumerate(downloaded[:TARGET]):
        cut=CUTS/f"shot_{i+1:03d}.mp4"
        encode_segment(src,cut,i)
        timeline.append({"shot":i+1,"start_seconds":i*2,"end_seconds":(i+1)*2,"duration_seconds":2,"asset_id":item["id"],"title":item["title"],"creator":item["creator"],"source_page":item["page_url"],"license":item["license"],"category":item["category"],"file":cut.name})
    concat=ROOT/"concat.txt"
    concat.write_text("".join(f"file '{(CUTS/f'shot_{i:03d}.mp4').resolve()}'\n" for i in range(1,TARGET+1)),encoding="utf-8")
    output=ROOT/"Grandmas_Phone_Satisfying_Background_120s_1080x1920.mp4"
    subprocess.run(["ffmpeg","-y","-hide_banner","-loglevel","error","-f","concat","-safe","0","-i",str(concat),"-c","copy","-movflags","+faststart",str(output)],check=True)
    # Add a readable, non-glowing warm end card in the final two seconds.
    endcard=ROOT/"final_with_endcard.mp4"
    subprocess.run(["ffmpeg","-y","-hide_banner","-loglevel","error","-i",str(output),"-vf", "drawtext=text='PART 2 IS UP NOW':fontcolor=white:fontsize=76:borderw=3:bordercolor=black@0.7:x=(w-text_w)/2:y=h*0.78:enable='gte(t,118)'","-an","-c:v","libx264","-preset","veryfast","-crf","21","-pix_fmt","yuv420p","-r",str(FPS),"-movflags","+faststart",str(endcard)],check=True)
    final=ROOT/"Grandmas_Phone_Satisfying_Background_FINAL_120s_9x16.mp4"
    endcard.replace(final)
    p=probe(final)
    if p["width"]!=WIDTH or p["height"]!=HEIGHT or abs(p["duration"]-120)>0.08: raise RuntimeError(f"Final MP4 failed spec: {p}")
    manifest={"project":"Grandma's Phone Reddit storytime","final_video":final.name,"duration_seconds":p["duration"],"resolution":f"{WIDTH}x{HEIGHT}","fps":FPS,"unique_source_videos":len(timeline),"reused_sources":0,"audio":"none; source clips muted","shot_duration_seconds":2,"shots":timeline,"license_notice":"Each item is attributed to its Pixabay item page and the Pixabay Content License. Recheck current license terms and item availability before publishing.","failed_downloads":errors,"additional_source_discovery":["Mixkit free stock video (item-level Free License only): https://mixkit.co/free-stock-video/","Pexels satisfying videos (Pexels license): https://www.pexels.com/search/videos/satisfying/","Coverr stock video (verify item terms): https://coverr.co/"]}
    (ROOT/"asset_manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    (ROOT/"video_verification.json").write_text(json.dumps({"file":final.name,**p,"unique_source_videos":len(timeline),"duration_verified":True,"resolution_verified":True,"source_audio_removed":True},indent=2)+"\n")
    print("SUCCESS: final 120-second 1080x1920 video assembled from 60 unique clips.",flush=True)
if __name__=="__main__":
    try: main()
    except Exception as exc:
        print(f"FATAL: {exc}",file=sys.stderr); sys.exit(1)
