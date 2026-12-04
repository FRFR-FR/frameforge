#!/usr/bin/env python3
"""Render an authentic comic-panel-only Blue Beetle documentary. No graphics or text are composited."""
from __future__ import annotations
import argparse, json, math, shutil, subprocess, urllib.request, wave
from collections import Counter
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps

W,H,FPS = 1280,720,24
TARGET = 720.0
TRANSITION = 3/FPS
FRAMES_PER_SHOT = 415

def run(cmd, capture=False):
    p=subprocess.run(cmd,text=True,stdout=subprocess.PIPE if capture else None,
                     stderr=subprocess.STDOUT if capture else None)
    if p.returncode:
        raise RuntimeError(f"Command failed ({p.returncode}): {cmd[0]}\n{(p.stdout or '')[-5000:] if capture else ''}")
    return p.stdout if capture else ""

def import_art(project: Path, out: Path, selected: set[str]):
    manifest=json.loads((project/"sources.json").read_text(encoding="utf-8"))
    rows={a["id"]:a for a in manifest.get("artwork",[]) if a["id"] in selected}
    if set(rows)!=selected:
        raise RuntimeError(f"Artwork manifest missing {selected-set(rows)}")
    artdir=out/"art-assets"; artdir.mkdir(parents=True,exist_ok=True)
    assets={}; inventory=[]
    for asset_id,row in rows.items():
        dest=artdir/row["filename"]
        req=urllib.request.Request(row["url"],headers={
            "User-Agent":"Mozilla/5.0 (compatible; FrameForgeV2/1.0; editorial-documentary)",
            "Referer":row.get("referer",row["source_url"])
        })
        with urllib.request.urlopen(req,timeout=90) as response:
            data=response.read()
        if len(data)<5000:
            raise RuntimeError(f"{asset_id}: downloaded artwork unexpectedly small")
        dest.write_bytes(data)
        with Image.open(dest) as im:
            im.verify()
        with Image.open(dest) as im:
            if im.width<300 or im.height<200:
                raise RuntimeError(f"{asset_id}: source too small ({im.size})")
            inventory.append({"id":asset_id,"file":dest.name,"width":im.width,
                              "height":im.height,"bytes":dest.stat().st_size,
                              "source_url":row["source_url"],"credit":row["credit"]})
        assets[asset_id]=dest
        print(f"VERIFIED ART: {asset_id}",flush=True)
    (out/"asset-inventory.json").write_text(json.dumps(inventory,indent=2),encoding="utf-8")
    return manifest,rows,assets

def build_panel_still(source: Path, rect, dest: Path):
    with Image.open(source) as im:
        im=im.convert("RGB")
        x0,y0,x1,y1=rect
        box=(round(x0*im.width),round(y0*im.height),
             round(x1*im.width),round(y1*im.height))
        if box[2]-box[0]<120 or box[3]-box[1]<90:
            raise RuntimeError(f"Panel crop too small: {rect} from {source.name}")
        crop=im.crop(box)
        # Full-bleed comic art only. No generated background, frame, labels or overlays.
        frame=ImageOps.fit(crop,(W,H),method=Image.Resampling.LANCZOS,centering=(0.5,0.5))
        frame.save(dest,quality=96,subsampling=0)

PAN_MOTIONS = [
    "left-to-right",
    "right-to-left",
    "top-to-bottom",
    "bottom-to-top",
    "upper-left-to-lower-right",
    "lower-right-to-upper-left",
    "lower-left-to-upper-right",
    "upper-right-to-lower-left",
]

def render_shot(still: Path,dest: Path,motion_id: int):
    frames=FRAMES_PER_SHOT
    p=f"(on/{frames-1})"
    ease=f"({p}*{p}*(3-2*{p}))"
    reverse=f"(1-{ease})"
    max_x="(iw-iw/zoom)"
    max_y="(ih-ih/zoom)"
    motions=[
        (f"{max_x}*{ease}", f"{max_y}*0.25"),
        (f"{max_x}*{reverse}", f"{max_y}*0.72"),
        (f"{max_x}*0.20", f"{max_y}*{ease}"),
        (f"{max_x}*0.76", f"{max_y}*{reverse}"),
        (f"{max_x}*{ease}", f"{max_y}*{ease}"),
        (f"{max_x}*{reverse}", f"{max_y}*{reverse}"),
        (f"{max_x}*{ease}", f"{max_y}*{reverse}"),
        (f"{max_x}*{reverse}", f"{max_y}*{ease}"),
    ]
    if motion_id < 0 or motion_id >= len(motions):
        raise ValueError(f"Unknown camera motion id: {motion_id}")
    xexpr,yexpr=motions[motion_id]
    # Every 17-second panel shot has a real, smooth travel path plus a gentle push-in.
    # 1.12x to 1.16x overscan keeps the panel legible while giving the camera room to move.
    vf=(f"zoompan=z='1.12+0.04*on/{frames-1}':x='{xexpr}':y='{yexpr}':"
        f"d=1:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p")
    run(["ffmpeg","-hide_banner","-loglevel","error","-y",
         "-loop","1","-framerate",str(FPS),"-i",str(still),
         "-vf",vf,"-frames:v",str(frames),"-an","-c:v","libx264",
         "-preset","veryfast","-crf","19","-pix_fmt","yuv420p",
         "-movflags","+faststart",str(dest)])

def make_music(path: Path,seconds: float):
    rate=48000; block=rate*4
    chords=[(130.81,164.81,196.00),(146.83,174.61,220.00),
            (110.00,138.59,164.81),(123.47,155.56,185.00),
            (164.81,196.00,246.94),(146.83,185.00,220.00)]
    with wave.open(str(path),"wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(rate)
        total=int(seconds*rate)
        for start in range(0,total,block):
            n=min(block,total-start); t=(np.arange(n,dtype=np.float32)+start)/rate
            ix=(t//12).astype(np.int32)%len(chords)
            f1=np.take(np.array([c[0] for c in chords]),ix)
            f2=np.take(np.array([c[1] for c in chords]),ix)
            f3=np.take(np.array([c[2] for c in chords]),ix)
            pad=(np.sin(2*np.pi*f1*t)+.58*np.sin(2*np.pi*f2*t+.3)+
                 .36*np.sin(2*np.pi*f3*t+.7))/2
            bass=np.sin(2*np.pi*(f1/2)*t+.13*np.sin(2*np.pi*t/8))
            pulse=np.sin(2*np.pi*f1*2*t)*np.exp(-np.mod(t,.9)*6)
            left=.040*pad+.016*bass+.006*pulse
            right=.039*np.roll(pad,37)+.015*bass+.006*pulse
            wf.writeframes((np.stack([left,right],axis=1).clip(-.2,.2)*32767).astype("<i2").tobytes())

def make_whooshes(path: Path,seconds: float,starts):
    rate=48000; total=int(seconds*rate); mix=np.zeros((total,2),np.float32)
    for j,sec in enumerate(starts):
        a=int(sec*rate); n=int(.34*rate)
        if a+n>total: continue
        x=np.arange(n,dtype=np.float32)/rate
        rng=np.random.default_rng(2001+j); noise=rng.normal(0,1,n)
        env=np.sin(np.pi*x/.34)**2
        sweep=np.sin(2*np.pi*(110+500*x)*x)
        cue=np.tanh((.018*noise+.028*sweep)*1.8)*env*.24
        mix[a:a+n,0]+=cue; mix[a:a+n,1]+=cue*.94
    with wave.open(str(path),"wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(rate)
        wf.writeframes((mix.clip(-.8,.8)*32767).astype("<i2").tobytes())

def assemble_picture(scene_dir:Path,dest:Path,shot_count:int):
    inputs=[]
    for i in range(shot_count): inputs += ["-i",str(scene_dir/f"shot-{i:02d}.mp4")]
    filters=[f"[{i}:v]settb=AVTB,setpts=PTS-STARTPTS,fps={FPS},format=yuv420p[v{i}]"
             for i in range(shot_count)]
    prev="v0"
    clip_seconds=FRAMES_PER_SHOT/FPS
    for i in range(1,shot_count):
        name=f"x{i}"; offset=i*(clip_seconds-TRANSITION)
        filters.append(f"[{prev}][v{i}]xfade=transition=fade:duration={TRANSITION:.6f}:offset={offset:.6f}[{name}]")
        prev=name
    run(["ffmpeg","-hide_banner","-loglevel","error","-y","-filter_complex_threads","4",
         *inputs,"-filter_complex",";".join(filters),"-map",f"[{prev}]","-an",
         "-t",str(TARGET),"-r",str(FPS),"-c:v","libx264","-preset","veryfast",
         "-crf","18","-pix_fmt","yuv420p","-movflags","+faststart",str(dest)])

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--input-dir",type=Path,required=True)
    ap.add_argument("--out-dir",type=Path,required=True)
    args=ap.parse_args()
    for exe in ("ffmpeg","ffprobe"):
        if not shutil.which(exe): raise RuntimeError(f"{exe} is required")
    args.out_dir.mkdir(parents=True,exist_ok=True)
    layout=json.loads((args.input_dir/"panel-layout.json").read_text(encoding="utf-8"))
    panels=layout["panels"]
    if len(panels)<20: raise RuntimeError("At least 20 individually curated panel crops required")
    selected={p["asset_id"] for p in panels}
    manifest,rows,assets=import_art(args.input_dir,args.out_dir,selected)
    scene_dir=args.out_dir/"scenes"; scene_dir.mkdir(exist_ok=True)
    timeline=[]; crop_counts=Counter(); source_counts=Counter()
    shot_no=0
    camera_modes_used=set()
    for panel_index,panel in enumerate(panels):
        asset_id=panel["asset_id"]
        still=scene_dir/f"panel-{panel['id']}.jpg"
        build_panel_still(assets[asset_id],panel["crop"],still)
        for repeat_index in (0,1):
            motion_id=(panel_index*2+repeat_index)%len(PAN_MOTIONS)
            motion_name=PAN_MOTIONS[motion_id]
            clip=scene_dir/f"shot-{shot_no:02d}.mp4"
            render_shot(still,clip,motion_id)
            crop_counts[panel["id"]]+=1; source_counts[asset_id]+=1
            camera_modes_used.add(motion_name)
            timeline.append({"shot":shot_no+1,"panel_id":panel["id"],"asset_id":asset_id,
                             "variant":"first-use" if repeat_index==0 else "second-use",
                             "camera_motion":motion_name,
                             "duration_frames":FRAMES_PER_SHOT,"visual_source":"authentic-comic-panel"})
            print(f"Rendered panel shot {shot_no+1}/{len(panels)*2}: {panel['id']} [{motion_name}]",flush=True)
            shot_no+=1
    if len(crop_counts)<20 or max(crop_counts.values())>2:
        raise RuntimeError(f"Panel reuse gate failed: {dict(crop_counts)}")
    voice=args.out_dir/"narration-master-48k-stereo.flac"
    if not voice.is_file(): raise RuntimeError("Narration master missing")
    silent=args.out_dir/"picture-master-silent.mp4"
    assemble_picture(scene_dir,silent,len(timeline))
    music=args.out_dir/"documentary-score.wav"
    whoosh=args.out_dir/"panel-transition-whooshes.wav"
    make_music(music,TARGET)
    make_whooshes(whoosh,TARGET,[i*(FRAMES_PER_SHOT/FPS-TRANSITION) for i in range(1,len(timeline))])
    final=args.out_dir/"blue-beetle-before-the-scarab-panel-only-12min-720p.mp4"
    run(["ffmpeg","-hide_banner","-loglevel","error","-y",
         "-i",str(silent),"-i",str(voice),"-i",str(music),"-i",str(whoosh),
         "-filter_complex","[1:a]volume=1.0[n];[2:a]volume=0.10[m];[3:a]volume=0.08[s];"
         "[n][m][s]amix=inputs=3:duration=first:dropout_transition=0,"
         "alimiter=limit=0.94[a]","-map","0:v","-map","[a]",
         "-c:v","copy","-c:a","aac","-b:a","192k","-ar","48000","-ac","2",
         "-t",str(TARGET),"-movflags","+faststart",str(final)])
    probe=json.loads(run(["ffprobe","-v","error","-count_frames","-show_streams",
                          "-show_format","-of","json",str(final)],True))
    v=next(s for s in probe["streams"] if s["codec_type"]=="video")
    a=next(s for s in probe["streams"] if s["codec_type"]=="audio")
    duration=float(probe["format"]["duration"]); frames=int(v.get("nb_read_frames") or 0)
    if (v["codec_name"],v["width"],v["height"],v["r_frame_rate"]) != ("h264",W,H,"24/1"):
        raise RuntimeError(f"Video stream QA failed: {v}")
    if frames!=int(TARGET*FPS) or abs(duration-TARGET)>.75:
        raise RuntimeError(f"Runtime/frame QA failed: {duration}s, {frames} frames")
    if a["codec_name"]!="aac" or a["sample_rate"]!="48000" or int(a["channels"])!=2:
        raise RuntimeError(f"Audio stream QA failed: {a}")
    if any(s["codec_type"]=="subtitle" for s in probe["streams"]):
        raise RuntimeError("Unexpected subtitle stream")
    run(["ffmpeg","-hide_banner","-loglevel","error","-i",str(final),"-f","null","-"])
    credit_lines=["BLUE BEETLE — PANEL-ONLY DOCUMENTARY","Comic-art source inventory and attribution",""]
    for aid in sorted(selected):
        credit_lines.append("- "+rows[aid]["credit"])
        credit_lines.append("  Source: "+rows[aid]["source_url"])
    credit_lines += ["","No on-screen title cards, overlays, captions or credits are used.",
                     "Artwork remains the property of its respective rights holders.",
                     "This documentary is presented for criticism, review and historical commentary.",
                     "The use of excerpts is not a claim of public-domain status, a licence or an endorsement."]
    (args.out_dir/"CREDITS.txt").write_text("\n".join(credit_lines)+"\n",encoding="utf-8")
    (args.out_dir/"panel-layout.json").write_text(json.dumps(layout,indent=2),encoding="utf-8")
    (args.out_dir/"sources.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    report={"status":"PASS","title":"Blue Beetle: Before the Scarab — Panel-Only Cut",
            "duration_seconds":round(duration,3),"resolution":"1280x720","fps":FPS,
            "frames":frames,"panel_only":True,"visual_method":"full-bleed authentic comic-panel crops only",
            "title_cards":0,"custom_graphics":0,"overlay_elements":0,"captions":False,
            "on_screen_credits":False,"panel_shot_count":len(timeline),
            "unique_panel_count":len(crop_counts),"max_uses_per_panel":max(crop_counts.values()),
            "panel_use_counts":dict(crop_counts),"source_use_counts":dict(source_counts),
            "camera_motion_modes":sorted(camera_modes_used),
            "continuous_camera_motion":len(camera_modes_used)==len(PAN_MOTIONS),
            "video_size_bytes":final.stat().st_size,"full_decode":"PASS"}
    (args.out_dir/"render-report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    timing=json.loads((args.out_dir/"narration-timing.json").read_text(encoding="utf-8"))
    project={"schema_version":"frameforge-v2","project_id":"blue-beetle-before-the-scarab-panel-only",
             "title":report["title"],"sequence":{"width":W,"height":H,"fps":FPS,
             "duration_frames":frames,"duration_seconds":duration},
             "visual_rule":"All video imagery is taken directly from authentic comic panel crops.",
             "timeline":timeline,"voice":timing.get("voice","user-selected")}
    (args.out_dir/"timeline.json").write_text(json.dumps({"title":report["title"],
        "duration_seconds":TARGET,"panel_only":True,"shots":timeline},indent=2),encoding="utf-8")
    (args.out_dir/"frameforge-v2-project.json").write_text(json.dumps(project,indent=2),encoding="utf-8")
    (args.out_dir/"README-panel-only.md").write_text(
        "Panel-only documentary edit. Every frame is a full-bleed crop of authentic comic artwork. "
        "There are no title cards, custom graphics, overlays, captions or on-screen credits. "
        "Attribution and rights notes are in CREDITS.txt and research-rights.md.\n",encoding="utf-8")
    print(json.dumps(report,indent=2),flush=True)

if __name__=="__main__":
    main()
