#!/usr/bin/env python3
"""FrameForge V2 motion-comic renderer for two Golden Age superhero documentaries.

The page images are original comic scans from ComicBookPlus public reader pages.
Every page is treated as moving picture coverage: portrait pages pan vertically
from top to bottom. No captions, no horizontal page pans, and no static slides.
"""
from __future__ import annotations
import argparse, json, math, os, random, shutil, subprocess, time, urllib.error, urllib.request, wave
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, TOTAL_SECONDS, SR = 1280, 720, 24, 300, 48000
TOTAL_FRAMES = FPS * TOTAL_SECONDS
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

PROJECTS = {
    "the-clock": {
        "slug": "the-clock",
        "title": "Before Batman, There Was The Clock",
        "output": "the-clock-before-batman-5min-720p.mp4",
        "accent": "amber",
        "hook": ["BEFORE BATMAN", "THE CLOCK • 1936"],
        "outro": ["THE CLOCK", "A MASKED HERO FROM THE GOLDEN AGE"],
        "story": [
            {"key":"clock-fps1","book":"Funny Picture Stories v1 #1","date":"November 1936",
             "base":"https://box01.comicbookplus.com/viewer/cd/cd186babe980384a1be886dbe8facbfa/",
             "issue_url":"https://comicbookplus.com/?dlid=82436","first_page":2,"last_page":8,
             "creator":"George Brenner","role":"script, pencils and inks",
             "creator_death":"1952-09-13","territory_term_end":"2002-12-31",
             "story":"Alias the Clock / The Clock","story_pages":[2,3,4,5,6,7,8],
             "source_note":"Seven-page first Clock story; page order checked against issue contents and story index."}
        ],
        "main_plan":[
            ("clock-fps1",2,1),("clock-fps1",3,1),("clock-fps1",3,2),
            ("clock-fps1",4,1),("clock-fps1",4,2),("clock-fps1",5,1),
            ("clock-fps1",5,2),("clock-fps1",6,1),("clock-fps1",6,2),
            ("clock-fps1",7,1),("clock-fps1",7,2),("clock-fps1",8,1)
        ],
        "hook_page":("clock-fps1",2),
        "outro_page":("clock-fps1",8),
        "hook_frames":192,"outro_frames":288,
        "story_frames":6720
    },
    "amazing-man": {
        "slug": "amazing-man",
        "title": "The Forgotten Hero Who Left a Green Mist",
        "output": "amazing-man-green-mist-5min-720p.mp4",
        "accent": "green",
        "hook": ["THE FORGOTTEN HERO", "WHO LEFT A GREEN MIST"],
        "outro": ["AMAZING-MAN", "JOHN AMAN • 1939"],
        "story": [
            {"key":"amazing5","book":"Amazing-Man Comics #5","date":"September 1939",
             "base":"https://box01.comicbookplus.com/viewer/41/4112cb87b7f1c109b02630a9d0def67c/",
             "issue_url":"https://comicbookplus.com/?dlid=13624",
             "first_page":2,"last_page":11,"creator":"Bill Everett",
             "role":"script, pencils, inks and lettering for Origin of Amazing-Man",
             "creator_death":"1973-02-27","territory_term_end":"2023-12-31",
             "story":"Origin of Amazing-Man","story_pages":list(range(2,12)),
             "source_note":"Ten-page origin story; page indices follow the ComicBookPlus reader sequence. The full issue scan is also listed as public domain in the United States due to non-renewal on Wikimedia Commons."}
        ],
        "main_plan":[],
        "hook_page":("amazing5",2),
        "outro_page":("amazing5",11),
        "hook_frames":192,"outro_frames":288,
        "story_frames":6720
    }
}

def run(cmd, capture=False):
    p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.STDOUT if capture else None)
    if p.returncode:
        detail = (p.stdout or "")[-5000:] if capture else ""
        raise RuntimeError(f"Command failed ({p.returncode}): {cmd[0]}\n{detail}")
    return p.stdout if capture else ""

def ensure_tools():
    for executable in ("ffmpeg","ffprobe"):
        if not shutil.which(executable):
            raise RuntimeError(f"{executable} is required")

def font(size):
    if Path(FONT).is_file():
        return ImageFont.truetype(FONT,size)
    return ImageFont.load_default()

def download_page(url: str, dest: Path, referer: str):
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 30000:
        try:
            with Image.open(dest) as im:
                im.verify()
            return
        except Exception:
            dest.unlink(missing_ok=True)
    last = None
    for attempt in range(5):
        try:
            req = urllib.request.Request(url,headers={
                "User-Agent":"Mozilla/5.0 (compatible; FrameForgeV2/1.0; documentary production)",
                "Referer":referer,
                "Accept":"image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8"
            })
            with urllib.request.urlopen(req,timeout=90) as response:
                content_type = response.headers.get("Content-Type","")
                raw = response.read()
            if "image" not in content_type.lower() or len(raw) < 30000:
                raise RuntimeError(f"Unexpected reader response: {content_type}, {len(raw)} bytes")
            temp = dest.with_suffix(".download")
            temp.write_bytes(raw)
            with Image.open(temp) as im:
                im.verify()
            temp.replace(dest)
            return
        except Exception as exc:
            last = exc
            dest.unlink(missing_ok=True)
            time.sleep(min(20,2*(attempt+1)))
    raise RuntimeError(f"Could not retrieve source page {url}: {last}")

def validate_page(path: Path):
    with Image.open(path) as im:
        im.load()
        w,h = im.size
        if w < 650 or h < 850 or h <= w:
            raise RuntimeError(f"Page image is not a readable portrait comic page: {path.name} {w}x{h}")
        return {"width":w,"height":h,"format":im.format,"bytes":path.stat().st_size}

def prepare_sources(project, out):
    folder = out/"sources"
    folder.mkdir(parents=True,exist_ok=True)
    records, page_assets = [], {}
    for source in project["story"]:
        record = dict(source)
        record["pages"] = {}
        wanted = set(source["story_pages"])
        if project["slug"] == "the-clock":
            wanted.update([2,3,4,5,6,7,8])
        for page_no in sorted(wanted):
            key = f"{source['key']}-page-{page_no:02d}"
            dest = folder/(key+".jpg")
            url = source["base"]+f"{page_no}.jpg"
            download_page(url,dest,source["issue_url"])
            tech = validate_page(dest)
            rec = {"asset_id":key,"page_index_zero_based":page_no,
                   "source_url":url,"path":str(dest),"technical":tech,
                   "source_title":source["book"],"story":source["story"]}
            record["pages"][str(page_no)] = rec
            page_assets[(source["key"],page_no)] = rec
            print(f"Downloaded {source['book']} page {page_no}: {tech['width']}x{tech['height']} ({tech['bytes']/1024:.0f} KB)",flush=True)
        records.append(record)
    return records,page_assets

def frame_filter(frames:int, zoom:float, title_lines=None, title_seconds=None):
    progress = f"min(1,on/{max(1,frames-1)})"
    z = f"{zoom:.4f}"
    y_expr = f"(ih-oh/zoom)*{progress}"
    x_expr = "(iw-iw/zoom)/2"
    chain = [
        "scale=1280:-2:flags=lanczos",
        f"zoompan=z='{z}':x='{x_expr}':y='{y_expr}':d=1:s=1280x720:fps=24",
        "eq=contrast=1.035:saturation=1.06:brightness=0.005",
        "noise=alls=1.2:allf=t",
        "vignette=PI/5"
    ]
    if title_lines:
        first, second = title_lines
        chain.append(
            "drawtext=fontfile="+FONT+":text='"+first.replace("'","")+"':"
            "fontcolor=white:fontsize=55:x=(w-text_w)/2:y=h*0.37:"
            "box=1:boxcolor=black@0.62:boxborderw=20:"
            "enable='between(t,0.7,%.3f)'" % max(1.0,title_seconds-0.7)
        )
        chain.append(
            "drawtext=fontfile="+FONT+":text='"+second.replace("'","")+"':"
            "fontcolor=0xffe6b8:fontsize=24:x=(w-text_w)/2:y=h*0.53:"
            "box=1:boxcolor=black@0.50:boxborderw=12:"
            "enable='between(t,1.0,%.3f)'" % max(1.2,title_seconds-0.8)
        )
    chain += [f"fade=t=in:st=0:d=0.18",
              f"fade=t=out:st={max(0.0,frames/FPS-0.24):.3f}:d=0.22",
              "format=yuv420p"]
    return ",".join(chain)

def render_page(page_path: Path, dest: Path, frames: int, zoom=1.0, title_lines=None):
    seconds = frames/FPS
    vf = frame_filter(frames,zoom,title_lines,seconds if title_lines else None)
    run(["ffmpeg","-hide_banner","-loglevel","error","-y",
         "-loop","1","-framerate",str(FPS),"-t",f"{seconds:.6f}","-i",str(page_path),
         "-vf",vf,"-frames:v",str(frames),"-r",str(FPS),
         "-an","-c:v","libx264","-preset","veryfast","-crf","18",
         "-pix_fmt","yuv420p","-movflags","+faststart",str(dest)])

def make_page_plan(project, page_assets):
    cover = project["hook_page"]
    outro = project["outro_page"]
    hook_rec = page_assets[cover]
    outro_rec = page_assets[outro]
    n = len(project["main_plan"])
    total = project["story_frames"]
    base = total//n
    extra = total% n
    clips = []
    cursor = 0
    usage = Counter()
    for i,(source_key,page_no,pass_no) in enumerate(project["main_plan"]):
        rec = page_assets[(source_key,page_no)]
        frames = base + (1 if i < extra else 0)
        usage[rec["asset_id"]] += 1
        clips.append({
            "kind":"page","asset_id":rec["asset_id"],"path":rec["path"],
            "source_key":source_key,"page_no":page_no,"pass":pass_no,
            "frames":frames,"start_frame":project["hook_frames"]+cursor,
            "zoom":1.0 if pass_no == 1 else 1.075
        })
        cursor += frames
    usage[hook_rec["asset_id"]] += 1
    usage[outro_rec["asset_id"]] += 1
    if cursor != total:
        raise RuntimeError(f"Page plan is {cursor} frames, expected {total}")
    if max(usage.values()) > 2:
        raise RuntimeError(f"Source page reuse limit exceeded: {dict(usage)}")
    return clips,usage

def make_music(path:Path, style:str):
    rate=SR; total=TOTAL_SECONDS*rate; block=rate*4
    progressions = (
        [(146.83,174.61,220.00),(130.81,164.81,196.00),(110.00,138.59,164.81),(123.47,155.56,185.00)]
        if style=="amber" else
        [(196.00,246.94,293.66),(164.81,207.65,246.94),(220.00,261.63,329.63),(174.61,220.00,261.63)]
    )
    with wave.open(str(path),"wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(rate)
        for start in range(0,total,block):
            n=min(block,total-start)
            t=(np.arange(n,dtype=np.float32)+start)/rate
            bars=(t//12).astype(np.int32)%len(progressions)
            idx=(t//3).astype(np.int32)%4
            # Chord changes are segmented by 12-second chapters.
            f1=np.take(np.array([p[0] for p in progressions]),bars)
            f2=np.take(np.array([p[1] for p in progressions]),bars)
            f3=np.take(np.array([p[2] for p in progressions]),bars)
            pad=(np.sin(2*np.pi*f1*t)+.62*np.sin(2*np.pi*f2*t+.3)+.42*np.sin(2*np.pi*f3*t+.7))/2.05
            bass=np.sin(2*np.pi*(f1/2)*t+.18*np.sin(2*np.pi*t/7.4))
            pulse_phase=np.mod(t,0.75)
            pulse_env=np.exp(-pulse_phase*7.0)*np.clip(pulse_phase/.018,0,1)
            pulse=np.sin(2*np.pi*(f1*2)*t)*pulse_env
            shimmer=np.sin(2*np.pi*(f3*2)*t+.4*np.sin(2*np.pi*t/3.4))*np.maximum(0,np.sin(2*np.pi*t/4.8))**5
            env=.82+.13*np.sin(2*np.pi*t/15.0)
            left=(.050*pad+.022*bass+.010*pulse+.008*shimmer)*env
            right=(.048*np.roll(pad,31)+.021*bass+.010*pulse+.007*np.roll(shimmer,19))*env
            stereo=np.stack((left,right),axis=1).clip(-.22,.22)
            wf.writeframes((stereo*32767).astype("<i2").tobytes())

def make_sfx(path:Path, starts):
    rate=SR; total=TOTAL_SECONDS*rate
    mix=np.zeros((total,2),dtype=np.float32)
    for index,sec in enumerate(starts):
        start=int(sec*rate); length=int(.72*rate)
        if start+length>total: continue
        x=np.arange(length,dtype=np.float32)/rate
        rng=np.random.default_rng(1801+index*73)
        noise=rng.normal(0,1,length).astype(np.float32)
        # Original airy page-turn whoosh with a soft low impact.
        env=np.sin(np.pi*np.clip(x/.72,0,1))**1.7
        sweep=np.sin(2*np.pi*(260+380*x)*x)
        low=np.sin(2*np.pi*(58+18*x)*x)*np.exp(-x*5.2)
        cue=(.035*noise+.035*sweep+.08*low)*env
        cue=np.tanh(cue*1.8).astype(np.float32)
        mix[start:start+length,0]+=cue
        mix[start:start+length,1]+=cue*.92
    np.clip(mix,-.9,.9,out=mix)
    with wave.open(str(path),"wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(rate)
        wf.writeframes((mix*32767).astype("<i2").tobytes())

def project_and_manifest(project, sources, page_assets, clips, usage, timing, out, video):
    now=datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
    assets=[]
    source_by_key={s["key"]:s for s in project["story"]}
    for (source_key,page_no),rec in sorted(page_assets.items()):
        source=source_by_key[source_key]
        rights_basis=(
            f"Original contribution by {source['creator']} ({source['role']}); creator died {source['creator_death']}. "
            f"Under South African Copyright Act 1978 section 3(2)(a), author-life-plus-50 protection ends {source['territory_term_end']}. "
            "ComicBookPlus states that it aims to host public-domain material; the scan is from its public reader. "
            "This is a documented underlying-work public-domain basis for South Africa, not a guarantee for every territory or a later reproduction."
        )
        assets.append({
            "id":rec["asset_id"],"uri":"sources/"+Path(rec["path"]).name,
            "media_type":"image","label":f"{source['story']} — page {page_no}",
            "metadata":{"width":rec["technical"]["width"],"height":rec["technical"]["height"],
                        "size_bytes":rec["technical"]["bytes"],"mime_type":"image/jpeg"},
            "provenance":{"source_type":"public_domain","source_url":rec["source_url"],
                          "source_title":source["book"],"creator":source["creator"],
                          "provider":"ComicBookPlus public reader","acquired_at":now,
                          "notes":source["source_note"]},
            "rights":{"status":"approved","attribution_required":True,
                      "review_basis":rights_basis,"reviewed_by":"FrameForge source research",
                      "reviewed_at":now,"restrictions":[
                          "Original Golden Age page only; no modern redesigns, reprints, recolouring or adaptations.",
                          "For publication outside South Africa, check the relevant territorial copyright term.",
                          "Credit ComicBookPlus as scan host and cite the original issue/creator."
                      ]},
            "tags":["golden-age-comics","motion-comic","original-page","vertical-page-pan"]
        })
    audio_specs=[
        ("asset-voiceover","narration-master-48k-stereo.flac","Kokoro Echo narration",1.0),
        ("asset-music","original-music-bed.wav","Original FrameForge score",0.20),
        ("asset-sfx","original-page-turn-sfx.wav","Original synthesized page-turn whooshes",0.28)
    ]
    for aid,name,label,gain in audio_specs:
        p=out/name
        assets.append({"id":aid,"uri":name,"media_type":"audio","label":label,
            "metadata":{"size_bytes":p.stat().st_size,"sample_rate":48000,"channels":2,
                        "mime_type":"audio/wav" if p.suffix==".wav" else "audio/flac"},
            "provenance":{"source_type":"procedural","creator":"FrameForge V2","provider":"FrameForge V2",
                          "acquired_at":now,"notes":"Original narration or soundtrack synthesized for this documentary."},
            "rights":{"status":"approved","attribution_required":False,
                      "review_basis":"Original project audio created for this production.",
                      "reviewed_by":"FrameForge V2 production","reviewed_at":now,"restrictions":[]},
            "tags":["original-audio"]})
    visual_clips=[]
    def make_clip(rec,start,frames,zoom,clip_id,notes):
        return {
            "id":clip_id,"kind":"asset","asset_id":rec["asset_id"],
            "start_frame":start,"duration_frames":frames,"enabled":True,
            "transform":{"position":[0,650],"scale":[zoom,zoom],"rotation_degrees":0,
                         "opacity":1,"anchor":[.5,.5],"fit":"cover"},
            "keyframes":[
                {"property":"transform.position","frame":0,"value":[0,650],"interpolation":"linear"},
                {"property":"transform.position","frame":max(1,frames-1),"value":[0,-650],"interpolation":"linear"}
            ],
            "notes":notes
        }
    hook_key=project["hook_page"]
    hook_rec=page_assets[hook_key]
    visual_clips.append(make_clip(hook_rec,0,project["hook_frames"],1.0,"clip-hook",
        "Eight-second cold open over original comic page; vertical page pan, centred headline overlay."))
    for i,item in enumerate(clips):
        rec=page_assets[(item["source_key"],item["page_no"])]
        visual_clips.append(make_clip(rec,item["start_frame"],item["frames"],item["zoom"],
            f"clip-page-{i+1:03d}","Original full comic page with top-to-bottom vertical browsing motion."))
    outro_key=project["outro_page"]
    outro_rec=page_assets[outro_key]
    visual_clips.append(make_clip(outro_rec,TOTAL_FRAMES-project["outro_frames"],
        project["outro_frames"],1.04,"clip-outro",
        "Moving final comic page with a single centred closing title; no static slide."))
    def audio_clip(ident,gain):
        return {"id":"clip-"+ident,"kind":"asset","asset_id":ident,"start_frame":0,
                "duration_frames":TOTAL_FRAMES,"enabled":True,
                "audio":{"gain":gain,"pan":0,"fade_in_frames":24,"fade_out_frames":36,"muted":False}}
    project_json={
        "format":"frameforge-project","schema_version":2,
        "project":{"id":"ffv2-"+project["slug"]+"-5min","name":project["title"],
                   "description":"Five-minute entertainment documentary built from verified Golden Age comic pages, animated by vertical page browsing and original Echo narration, music and sound design.",
                   "author":"FrameForge V2","created_at":now,"updated_at":now},
        "settings":{"width":W,"height":H,"fps":FPS,"color_space":"srgb","pixel_aspect_ratio":1,
                    "sample_rate":48000,"audio_channels":2},
        "assets":assets,
        "sequences":[{"id":"sequence-main","name":"Five-minute motion-comic documentary",
                      "width":W,"height":H,"fps":FPS,"duration_frames":TOTAL_FRAMES,
                      "tracks":[
                          {"id":"track-pages","name":"Original comic pages — vertical motion","type":"video",
                           "order":0,"enabled":True,"muted":False,"locked":False,"clips":visual_clips},
                          {"id":"track-voice","name":"Kokoro Echo narration","type":"voiceover","order":1,
                           "enabled":True,"muted":False,"locked":False,"clips":[audio_clip("asset-voiceover",1.0)]},
                          {"id":"track-music","name":"Original music bed","type":"music","order":2,
                           "enabled":True,"muted":False,"locked":False,"clips":[audio_clip("asset-music",.20)]},
                          {"id":"track-sfx","name":"Original page-turn whooshes","type":"sfx","order":3,
                           "enabled":True,"muted":False,"locked":False,"clips":[audio_clip("asset-sfx",.28)]}
                      ]}],
        "creative_brief":{"topic":project["title"],"niche":"Golden Age comic-book history",
             "audience":"Viewers interested in forgotten superheroes and comic-book history",
             "platform":"youtube_longform","target_duration_seconds":300,
             "tone":"Energetic, curious, entertaining and nostalgic",
             "visual_direction":"Actual original comic pages fill the frame and are browsed vertically from top to bottom. A centred high-impact hook overlays moving original art. No horizontal pans, slideshow cards, captions or static backgrounds.",
             "constraints":["1280x720, 24fps, H.264/AAC.","At least 90% relevant moving page footage; this build targets 100%.",
                            "No source page reused more than twice.","No modern adaptations, character redesigns or franchise artwork."]},
        "research":{"sources":[{"id":s["key"],"url":s["issue_url"],"title":s["book"],
                   "publisher":"Centaur / Comics Magazine Company","retrieved_at":now,
                   "source_type":"comic_scan","access_status":"public_reader","confidence":"high",
                   "notes":s["source_note"]} for s in sources],
                   "claims":[],"researched_at":now}
    }
    (out/"frameforge-v2-project.json").write_text(json.dumps(project_json,indent=2),encoding="utf-8")
    ledger={}
    for item in clips:
        rec=page_assets[(item["source_key"],item["page_no"])]
        ledger[rec["asset_id"]]=ledger.get(rec["asset_id"],0)+1
    ledger[hook_rec["asset_id"]]=ledger.get(hook_rec["asset_id"],0)+1
    ledger[outro_rec["asset_id"]]=ledger.get(outro_rec["asset_id"],0)+1
    manifest={
        "manifest_format":"frameforge-media-manifest","schema_version":1,
        "project_id":"ffv2-"+project["slug"]+"-5min","generated_at":now,
        "coverage":{"total_runtime_seconds":300,"moving_page_seconds":300,
                    "static_card_seconds":0,"moving_coverage_percent":100.0,
                    "static_card_percent":0.0},
        "source_page_usage":ledger,
        "max_source_page_uses":max(ledger.values()),
        "assets":assets
    }
    (out/"media_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    (out/"clip-use-ledger.json").write_text(json.dumps(ledger,indent=2),encoding="utf-8")
    return project_json,manifest,ledger

def make_contact_sheet(page_assets,out):
    items=[]
    for (source_key,page_no),rec in sorted(page_assets.items()):
        im=Image.open(rec["path"]).convert("RGB")
        im.thumbnail((190,260))
        items.append((source_key,page_no,im.copy()))
    cols=5; cellw,cellh=220,300; rows=math.ceil(len(items)/cols)
    sheet=Image.new("RGB",(cols*cellw,rows*cellh),(24,28,38))
    d=ImageDraw.Draw(sheet)
    for i,(source_key,page_no,im) in enumerate(items):
        x=(i%cols)*cellw+(cellw-im.width)//2
        y=(i//cols)*cellh+10
        sheet.paste(im,(x,y))
        label=f"{source_key} • page {page_no}"
        d.text(((i%cols)*cellw+8,(i//cols)*cellh+275),label,font=font(12),fill=(246,232,200))
    target=out/"review"/"source-page-contact-sheet.jpg"
    target.parent.mkdir(parents=True,exist_ok=True)
    sheet.save(target,quality=92)

def create_credits(project,sources,out):
    lines=[project["title"],"FrameForge V2 — 5-minute motion-comic documentary","",
           "Original issue scans / research sources:"]
    for source in sources:
        lines += [f"- {source['book']} ({source['date']})",
                  f"  ComicBookPlus reader: {source['issue_url']}",
                  f"  Story: {source['story']}; credited creator: {source['creator']} ({source['role']})",
                  f"  Pages used: {', '.join(map(str,source['story_pages']))} (zero-based ComicBookPlus reader page indices)"]
    lines += ["","Rights note:",
              "The rights record covers the original page contributions identified above, not later adaptations, redesigns, reprints or remastered editions.",
              "South African Copyright Act 1978 section 3(2)(a) applies a life-of-author-plus-50-years term to the original literary/artistic contribution.",
              "The documented creator-death dates and resulting term-end dates are recorded in media_manifest.json.",
              "ComicBookPlus says it aims to host public-domain material and allows public online reading; its disclaimer says use is at the reader's own risk.",
              "Before distribution outside South Africa, check the copyright term and scan/reproduction status for each territory.",
              "No later franchise artwork, licensed adaptations or third-party soundtrack has been included."]
    (out/"CREDITS.txt").write_text("\n".join(lines)+"\n",encoding="utf-8")

def render(project, out):
    out.mkdir(parents=True,exist_ok=True)
    sources,page_assets=prepare_sources(project,out)
    clips,usage=make_page_plan(project,page_assets)
    if project["slug"]=="the-clock":
        # Page 2 and page 8 are each used once in the main sequence plus once in hook/outro.
        if len(clips)!=12 or max(usage.values())>2:
            raise RuntimeError(f"Clock page plan failed: {len(clips)} segments, usage {dict(usage)}")
    else:
        if len(clips)!=18 or max(usage.values())>2:
            raise RuntimeError(f"Amazing-Man page plan failed: {len(clips)} segments, usage {dict(usage)}")
    segdir=out/"segments"; segdir.mkdir(exist_ok=True)
    ordered=[]
    hook_rec=page_assets[project["hook_page"]]
    hook=segdir/"000-hook.mp4"
    render_page(Path(hook_rec["path"]),hook,project["hook_frames"],1.0,project["hook"])
    ordered.append(hook)
    # The opening and ending run on moving original comic art, not static title slides.
    for i,item in enumerate(clips,1):
        target=segdir/f"{i:03d}-page-{item['source_key']}-{item['page_no']:02d}-pass-{item['pass']}.mp4"
        render_page(Path(item["path"]),target,item["frames"],item["zoom"])
        ordered.append(target)
        print(f"Rendered page segment {i}/{len(clips)}: {item['source_key']} page {item['page_no']} pass {item['pass']}",flush=True)
    outro_rec=page_assets[project["outro_page"]]
    outro=segdir/"999-outro.mp4"
    render_page(Path(outro_rec["path"]),outro,project["outro_frames"],1.04,project["outro"])
    ordered.append(outro)
    concat=out/"concat-list.txt"
    with concat.open("w",encoding="utf-8") as f:
        for p in ordered:
            f.write("file '"+p.resolve().as_posix().replace("'","'\\''")+"'\n")
    silent=out/"picture-silent.mp4"
    run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(concat),
         "-c:v","copy","-an","-movflags","+faststart",str(silent)])
    # Generate an original mystery/adventure score and original page-turn transition SFX.
    music=out/"original-music-bed.wav"
    sfx=out/"original-page-turn-sfx.wav"
    make_music(music,project["accent"])
    starts=[0.0]+[x["start_frame"]/FPS for x in clips]
    make_sfx(sfx,starts)
    voice=out/"narration-master-48k-stereo.flac"
    if not voice.is_file():
        raise RuntimeError("Echo narration master missing; generate narration before rendering.")
    final=out/project["output"]
    run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(silent),
         "-i",str(voice),"-i",str(music),"-i",str(sfx),
         "-filter_complex","[1:a]volume=1.0[n];[2:a]volume=0.20[m];[3:a]volume=0.28[s];[n][m][s]amix=inputs=3:duration=first:dropout_transition=0,alimiter=limit=0.96[a]",
         "-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","192k",
         "-ar","48000","-ac","2","-t","300","-movflags","+faststart",str(final)])
    # Check duration, decode, frame count, codecs and soundtrack.
    probe=json.loads(run(["ffprobe","-v","error","-count_frames","-select_streams","v:0",
        "-show_entries","stream=codec_name,width,height,r_frame_rate,nb_read_frames",
        "-show_entries","format=duration,size","-of","json",str(final)],True))
    v=probe["streams"][0]
    duration=float(probe["format"]["duration"])
    frame_count=int(v.get("nb_read_frames") or 0)
    aud=json.loads(run(["ffprobe","-v","error","-select_streams","a:0",
        "-show_entries","stream=codec_name,sample_rate,channels","-of","json",str(final)],True))
    a=aud["streams"][0]
    run(["ffmpeg","-hide_banner","-loglevel","error","-i",str(final),"-f","null","-"])
    if (v["codec_name"],v["width"],v["height"],v["r_frame_rate"]) != ("h264",1280,720,"24/1"):
        raise RuntimeError(f"Video stream failed QA: {v}")
    if frame_count != TOTAL_FRAMES:
        raise RuntimeError(f"Frame count mismatch: {frame_count} != {TOTAL_FRAMES}")
    if a["codec_name"]!="aac" or a["sample_rate"]!="48000" or int(a["channels"])!=2:
        raise RuntimeError(f"Audio stream failed QA: {a}")
    if abs(duration-300.0)>0.75:
        raise RuntimeError(f"Duration mismatch: {duration:.3f}s")
    if max(usage.values())>2:
        raise RuntimeError("Clip reuse hard gate failed.")
    timing=json.loads((out/"narration-timing.json").read_text(encoding="utf-8"))
    if timing.get("status")!="PASS" or timing.get("word_count",0)<650:
        raise RuntimeError(f"Narration timing/word-count gate failed: {timing}")
    project_json,manifest,ledger=project_and_manifest(project,sources,page_assets,clips,usage,timing,out,final)
    (out/"timeline.json").write_text(json.dumps({
        "duration_seconds":300,"fps":FPS,"width":W,"height":H,
        "hook_frames":project["hook_frames"],"outro_frames":project["outro_frames"],
        "page_clips":[{k:x[k] for k in ("asset_id","source_key","page_no","pass","frames","start_frame","zoom")} for x in clips],
        "page_use_counts":dict(ledger)
    },indent=2),encoding="utf-8")
    make_contact_sheet(page_assets,out)
    create_credits(project,sources,out)
    report={
        "status":"PASS","title":project["title"],"duration_seconds":round(duration,3),
        "resolution":"1280x720","fps":24,"frames":frame_count,"codec":"h264",
        "audio_codec":"aac","audio_sample_rate":48000,"audio_channels":2,
        "moving_page_seconds":300,"static_card_seconds":0,
        "moving_coverage_percent":100.0,"static_card_percent":0.0,
        "page_segment_count":len(clips),"unique_source_pages":len(page_assets),
        "max_source_page_uses":max(ledger.values()),"source_page_usage":dict(ledger),
        "narration_words":timing["word_count"],"video_size_bytes":final.stat().st_size,
        "full_decode":"PASS","rights_manifest":"media_manifest.json",
        "editable_project":"frameforge-v2-project.json"
    }
    (out/"render-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2),flush=True)

def main():
    ensure_tools()
    ap=argparse.ArgumentParser()
    ap.add_argument("--project",choices=sorted(PROJECTS),required=True)
    ap.add_argument("--out-dir",type=Path,required=True)
    args=ap.parse_args()
    project=dict(PROJECTS[args.project])
    if args.project=="amazing-man":
        # Ten-page origin story, each page browsed vertically; first/last page double as hook/outro.
        plan=[]
        for page_no in range(2,12):
            if page_no==2:
                plan.append(("amazing5",page_no,1))
            elif page_no==11:
                plan.append(("amazing5",page_no,1))
            else:
                plan.extend([("amazing5",page_no,1),("amazing5",page_no,2)])
        project["main_plan"]=plan
    render(project,args.out_dir)

if __name__=="__main__":
    main()
