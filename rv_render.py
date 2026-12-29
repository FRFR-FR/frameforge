"""Cuts real footage to the narration: ~3 s shots, captions, section cards, bottom disclaimers."""
import json, random, subprocess, textwrap, wave, contextlib
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont
from common import ROOT, load

W, H, FPS, SHOT, MIN_SECONDS = 1920, 1080, 30, 3.2, 605
WHITE, ORANGE, RED, BLACK = (255,255,255), (255,95,0), (214,20,20), (0,0,0)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
TMP = ROOT / "build"; TMP.mkdir(exist_ok=True)
random.seed(7)
f = lambda n: ImageFont.truetype(FONT, n)

def run(*a): subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, a)], check=True)
def length(p):
    return float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",str(p)]))

def centered(d, text, y, font, fill, box=None):
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    x = (W - (r - l)) // 2
    if box: d.rectangle((x-18, y+t-12, x+(r-l)+18, y+b+12), fill=box)
    d.text((x, y), text, font=font, fill=fill)

def overlay(name, sec, caption, card):
    im = Image.new("RGBA", (W, H), (0,0,0,0)); d = ImageDraw.Draw(im)
    if card:
        d.rectangle((0, 90, W, 250), fill=BLACK+(235,))
        d.rectangle((0, 250, W, 268), fill=ORANGE); d.rectangle((0, 268, W, 280), fill=RED)
        size = 76
        while d.textlength(sec["card"], font=f(size)) > W - 120: size -= 4
        centered(d, sec["card"], 130, f(size), WHITE)
    for k, row in enumerate(textwrap.wrap(caption, 46)):
        centered(d, row, 850 + k*68, f(48), WHITE, BLACK+(225,))
    d.rectangle((0, H-52, W, H), fill=BLACK+(220,)); d.rectangle((0, H-56, W, H-52), fill=ORANGE)
    size = 26
    while d.textlength(sec["disclaimer"], font=f(size)) > W - 40: size -= 1
    centered(d, sec["disclaimer"], H-42, f(size), WHITE)
    p = TMP / name; im.save(p); return p

def chunks(line):
    w = line.split(); n = max(1, round(len(w) / 7)); step = -(-len(w) // n)
    return [" ".join(w[i:i+step]) for i in range(0, len(w), step)]

def shot(src, ov, dur, out):
    frames = max(1, round(dur * FPS))
    fill = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    if src.suffix.lower() in (".jpg", ".jpeg", ".png"):
        inp = ["-loop", "1", "-i", src]
        vf = (f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},"
              f"zoompan=z='1+0.10*on/{frames}':x='iw/2-iw/zoom/2':y='ih/3-ih/zoom/3':d=1:s={W}x{H}:fps={FPS}")
    else:
        start = random.uniform(0, max(0, length(src) - dur - 0.5))
        inp = ["-stream_loop", "-1", "-ss", f"{start:.2f}", "-i", src]
        vf = f"{fill},fps={FPS}"
    run(*inp, "-i", ov, "-filter_complex", f"[0:v]{vf},setsar=1,vignette=PI/5[b];[b][1:v]overlay,format=yuv420p[v]",
        "-map", "[v]", "-frames:v", frames, "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", out)
    return frames / FPS

def main():
    secs = load()
    dur = {(s["id"], i): sf.info(str(ROOT/"audio"/s["id"]/f"{i:03d}.wav")).duration
           for s in secs for i in range(len(s["lines"]))}
    # comedic pause after each line; stretched if needed to clear the 10 minute minimum
    pause = max(0.35, (MIN_SECONDS - sum(dur.values())) / len(dur))
    if pause > 1.5: print(f"::warning::narration is short; pauses are {pause:.1f}s. Consider adding lines.")
    videos, audios, n, used = [], [], 0, set()
    for s in secs:
        files = [p for d in (ROOT/"media"/"manual"/s["id"], ROOT/"media"/s["id"]) if d.exists()
                 for p in sorted(d.iterdir()) if p.suffix.lower() in (".mp4",".webm",".ogv",".mkv",".jpg",".jpeg",".png")]
        assert files, f"no footage for {s['id']}"
        random.shuffle(files)
        k = 0
        for i, line in enumerate(s["lines"]):
            total = round((dur[s["id"], i] + pause) * FPS) / FPS
            a = TMP / f"a{n:04d}.wav"
            run("-i", ROOT/"audio"/s["id"]/f"{i:03d}.wav", "-af", "aresample=48000,apad", "-ac", "2", "-t", f"{total:.4f}", a)
            audios.append(a)
            caps = chunks(line); words = sum(len(c.split()) for c in caps)
            done, t = 0, 0.0
            for c in caps:
                done += len(c.split())
                end = total if done == words else round(dur[s["id"], i] * done / words * FPS) / FPS
                while end - t > 0.5 / FPS:
                    piece = end - t if end - t < SHOT * 1.5 else SHOT
                    ov = overlay(f"o{n:05d}.png", s, c, card=(i == 0))
                    out = TMP / f"v{n:05d}.mp4"
                    used.add(files[k % len(files)].relative_to(ROOT/"media").as_posix())
                    t += shot(files[k % len(files)], ov, piece, out)
                    videos.append(out); n += 1; k += 1
    # credits roll with attribution (required by CC licences)
    cr = json.loads((ROOT/"media"/"credits.json").read_text())
    rows = [f"{c['title'].replace('File:','')[:60]}  |  {c['artist'][:30]}  |  {c['license']}" for c in cr if c.get("file") in used or "file" not in c]
    for j in range(0, len(rows), 24):
        im = Image.new("RGB", (W, H), BLACK); d = ImageDraw.Draw(im)
        centered(d, "FOOTAGE CREDITS (edited: cropped and captioned)", 40, f(40), ORANGE)
        for q, row in enumerate(rows[j:j+24]): d.text((60, 120 + q*38), row, font=f(24), fill=WHITE)
        png = TMP / f"cred{j}.png"; im.save(png)
        out = TMP / f"z{j:04d}.mp4"
        run("-loop","1","-i",png,"-t","4","-r",FPS,"-pix_fmt","yuv420p","-c:v","libx264","-preset","veryfast",out)
        a = TMP / f"za{j:04d}.wav"
        run("-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","4",a)
        videos.append(out); audios.append(a)
    for name, lst in (("v.txt", videos), ("a.txt", audios)):
        (TMP/name).write_text("".join(f"file '{p.name}'\n" for p in lst))
    (ROOT/"out").mkdir(exist_ok=True)
    final = ROOT/"out"/"final_video.mp4"
    run("-f","concat","-safe","0","-i",TMP/"v.txt","-f","concat","-safe","0","-i",TMP/"a.txt",
        "-c:v","copy","-af","loudnorm=I=-14:TP=-1.5","-ar","48000","-c:a","aac","-b:a","192k","-movflags","+faststart",final)
    (ROOT/"out"/"credits.txt").write_text("\n".join(f"{c['title']} | {c['artist']} | {c['license']} | {c['page']}" for c in cr))
    secs_len = length(final); print(f"final length {secs_len/60:.2f} min")
    assert secs_len >= 600, "video is under 10 minutes"

if __name__ == "__main__":
    main()
