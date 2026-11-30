#!/usr/bin/env python3
"""Engulf an isolated portrait in real flame footage and trigger a timed blast."""
from __future__ import annotations
import json, os, subprocess, tempfile, time, urllib.error, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image
from rembg import new_session, remove
from pixabay_vfx_client import search_and_download_fire, search_and_download_explosion

OUT=Path(os.environ.get('OUTPUT_DIR','artifacts/vfx-test')).resolve()
PORTRAIT_URL='https://upload.wikimedia.org/wikipedia/commons/a/a3/Vladimir_Putin_portrait_%282024-02-23%29.png'
W,H,FPS,DURATION=1280,720,24,10
FRAMES=FPS*DURATION
BLAST_AT=3.60

def run(args):
 p=subprocess.run(args,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 if p.returncode: raise RuntimeError('Command failed (%d): %s\n%s'%(p.returncode,args[0],(p.stdout or '')[-4000:]))
 return p.stdout

def fetch(url,path):
 path.parent.mkdir(parents=True,exist_ok=True)
 for attempt in range(5):
  req=urllib.request.Request(url,headers={'User-Agent':'FrameForge/2.2 (https://github.com/FRFR-FR/frameforge)','Referer':'https://commons.wikimedia.org/','Accept':'image/png,image/*;q=0.9,*/*;q=0.8'})
  try:
   with urllib.request.urlopen(req,timeout=180) as r,path.open('wb') as f:
    while True:
     block=r.read(1024*1024)
     if not block: break
     f.write(block)
   break
  except urllib.error.HTTPError as e:
   path.unlink(missing_ok=True)
   if e.code not in (429,500,502,503,504) or attempt==4: raise RuntimeError('Portrait download failed after retries: HTTP %d'%e.code) from None
   delay=min(120,max(10,int(e.headers.get('Retry-After','0') or 0),10*(2**attempt)))
   print('Portrait source HTTP %d; waiting %ds before retry'%(e.code,delay),flush=True); time.sleep(delay)
 if not path.is_file() or path.stat().st_size<100000: raise RuntimeError('Portrait download is missing or too small')

def make_cutout(src,dest):
 print('Cutting out subject with BiRefNet portrait...',flush=True)
 session=new_session('birefnet-portrait')
 with Image.open(src) as im: result=remove(im.convert('RGB'),session=session).convert('RGBA')
 alpha=np.asarray(result.getchannel('A'),dtype=np.uint8); bbox=result.getchannel('A').getbbox()
 coverage=float(np.count_nonzero(alpha>16))/alpha.size
 if bbox is None or not .08<=coverage<=.98: raise RuntimeError('Portrait alpha mask is implausible: %.3f'%coverage)
 result.save(dest,optimize=True)
 return {'model':'BiRefNet portrait via rembg','model_license':'MIT','width':result.width,'height':result.height,'foreground_coverage':round(coverage,4),'alpha_bounds':list(bbox),'transparent_background':True}

def subject_canvas(src):
 with Image.open(src) as im:
  im=im.convert('RGBA'); im.thumbnail((520,720),Image.Resampling.LANCZOS)
  canvas=Image.new('RGBA',(520,720),(0,0,0,0)); canvas.alpha_composite(im,((520-im.width)//2,(720-im.height)//2))
 return np.asarray(canvas,dtype=np.uint8)

def smoothstep(a,b,x):
 t=np.clip((x-a)/max(b-a,1e-6),0,1); return t*t*(3-2*t)

def make_red(src,dest):
 with Image.open(src) as im: rgba=np.asarray(im.convert('RGBA'),dtype=np.float32)
 rgb=rgba[:,:,:3]/255.0; lum=.2126*rgb[:,:,0]+.7152*rgb[:,:,1]+.0722*rgb[:,:,2]
 graded=np.dstack((np.clip(.35+.65*lum,0,1),np.clip(.02+.18*lum,0,1),np.clip(.015+.14*lum,0,1),rgba[:,:,3]/255.0))
 Image.fromarray(np.uint8(np.clip(graded*255,0,255)),'RGBA').save(dest,optimize=True)

def create_red_sequence(red_png,folder):
 folder.mkdir(parents=True,exist_ok=True); rgba=subject_canvas(red_png).copy(); alpha=rgba[:,:,3].astype(np.float32); y=np.arange(H,dtype=np.float32)[:,None]; coverage=[]
 for frame in range(FRAMES):
  t=frame/FPS; progress=np.clip((t-.8)/2.8,0,1)
  edge=742.0-764.0*progress
  reveal=smoothstep(edge-22.0,edge+22.0,y)
  frame_rgba=rgba.copy(); frame_rgba[:,:,3]=np.uint8(np.clip(alpha*reveal,0,255))
  Image.fromarray(frame_rgba,'RGBA').save(folder/('red_%04d.png'%frame),optimize=True)
  if frame in {24,36,48,60,72}: coverage.append(float(np.count_nonzero(frame_rgba[:,:,3]>16))/(520*720))
 if len(coverage)!=5 or not all(a<b for a,b in zip(coverage,coverage[1:])): raise RuntimeError('Red sweep did not steadily move from the bottom to the top')
 return coverage

def preview_clip(source,destination,second=1.0):
 run(['ffmpeg','-hide_banner','-loglevel','error','-y','-ss',str(second),'-i',str(source),'-frames:v','1','-vf','scale=640:360:force_original_aspect_ratio=decrease,pad=640:360:(ow-iw)/2:(oh-ih)/2:color=black','-q:v','2',str(destination)])

def compose(portrait,subject_png,red_folder,flames,explosion,output):
 bold='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'; regular='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
 graph=';'.join([
  '[0:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,boxblur=28:12,eq=brightness=-0.24:saturation=0.82[bg]',
  '[1:v]format=rgba[subject]',
  '[2:v]format=rgba[red]',
  '[subject][red]overlay=0:0:shortest=1:eof_action=pass:format=auto[revealed]',
  "[3:v]fps=24,scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,format=rgb24,lutrgb=r='val':g='val*0.08':b='val*0.015'[fire]",
  '[bg][fire]blend=all_mode=screen:all_opacity=0.92[fierybg]',
  '[fierybg][revealed]overlay=(W-w)/2:(H-h)/2:shortest=1:format=auto[personfire]',
  '[4:v]fps=24,scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,format=rgb24,trim=duration=1.55,setpts=PTS-STARTPTS+3.60/TB[blast]',
  "[personfire][blast]blend=all_mode=screen:all_opacity=0.96:enable='between(t,3.60,5.15)'[exploded]",
  "[exploded]drawbox=x=0:y=0:w=iw:h=ih:color=white@0.88:t=fill:enable='between(t,3.60,3.68)'[flash]",
  "[flash]rotate=angle='if(between(t,3.60,4.20),0.015*sin(t*65),0)':ow=iw:oh=ih:fillcolor=black[shake]",
  '[shake]eq=contrast=1.08:saturation=1.12,vignette=PI/4,drawtext=fontfile='+bold+":text='FRAMEFORGE VFX TEST':fontcolor=white:fontsize=31:x=(w-text_w)/2:y=22:box=1:boxcolor=0x07111dcc:boxborderw=12,drawtext=fontfile="+regular+":text='RED FIRE FILLS THE FRAME  /  SUBJECT REVEAL  /  EXPLOSION':fontcolor=white:fontsize=15:x=(w-text_w)/2:y=h-46:box=1:boxcolor=0x07111dcc:boxborderw=8,drawtext=fontfile="+regular+":text='PORTRAIT CREDIT  /  KREMLIN.RU CC BY 4.0':fontcolor=0xe6edf5:fontsize=12:x=18:y=h-18:box=1:boxcolor=0x07111dcc:boxborderw=5[outv]"
 ])
 run(['ffmpeg','-hide_banner','-y',
  '-loop','1','-framerate','24','-i',str(portrait),
  '-loop','1','-framerate','24','-i',str(subject_png),
  '-framerate','24','-start_number','0','-i',str(red_folder/'red_%04d.png'),
  '-stream_loop','-1','-i',str(flames),
  '-stream_loop','-1','-i',str(explosion),
  '-filter_complex',graph,'-map','[outv]','-t','10','-frames:v','240','-r','24','-fps_mode','cfr',
  '-c:v','libx264','-preset','medium','-crf','18','-pix_fmt','yuv420p','-movflags','+faststart','-an',str(output)])


def main():
 key=os.environ.get('PIXABAY_API_KEY','').strip()
 if not key: raise RuntimeError('PIXABAY_API_KEY is required; no source assets were generated')
 OUT.mkdir(parents=True,exist_ok=True); portrait=OUT/'putin-original.png'; cutout=OUT/'putin-cutout-transparent.png'; red=OUT/'putin-red-tinted-transparent.png'; subject=OUT/'putin-subject-alpha.png'
 output=OUT/'frameforge-vfx-russia-president-10s-fire-engulf-explosion.mp4'
 if not portrait.exists(): fetch(PORTRAIT_URL,portrait)
 cutout_report=make_cutout(portrait,cutout); make_red(cutout,red); Image.fromarray(subject_canvas(cutout),'RGBA').save(subject,optimize=True)
 with tempfile.TemporaryDirectory(prefix='ffv2-fire-explosion-') as temp:
  temp=Path(temp); flames=temp/'real-flames.mp4'; explosion=temp/'explosion-smoke.mp4'; cache=Path(os.environ.get('PIXABAY_CACHE_DIR','.cache/pixabay-vfx'))
  fire_info=search_and_download_fire(key,flames,cache); blast_info=search_and_download_explosion(key,explosion,cache)
  preview_clip(flames,OUT/'selected-flames-source-preview.jpg',1.0); preview_clip(explosion,OUT/'selected-explosion-source-preview.jpg',1.0)
  with tempfile.TemporaryDirectory(prefix='ffv2-red-sweep-') as rd:
   red_dir=Path(rd); coverage=create_red_sequence(red,red_dir); compose(portrait,subject,red_dir,flames,explosion,output)
 probe=json.loads(run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_frames','-show_entries','format=duration,size','-of','json',str(output)]))
 stream=probe['streams'][0]; duration=float(probe['format']['duration']); size=int(probe['format']['size'])
 if not (stream['codec_name']=='h264' and int(stream['width'])==W and int(stream['height'])==H and stream['r_frame_rate']=='24/1' and int(stream['nb_frames'])==240 and abs(duration-10)<.03): raise RuntimeError('Final effect render failed H.264/720p/24fps/240-frame validation')
 run(['ffmpeg','-hide_banner','-loglevel','error','-i',str(output),'-f','null','-'])
 for sec in (0.3,0.7,1,2,3,3.7,4.2,6,9): run(['ffmpeg','-hide_banner','-loglevel','error','-y','-ss',str(sec),'-i',str(output),'-frames:v','1','-q:v','2',str(OUT/('preview-%04dms.jpg'%int(sec*1000)))])
 credits=['FRAMEFORGE V2 — FULL-FRAME RED FIRE + REVEAL + EXPLOSION TEST','','PORTRAIT','Vladimir Putin portrait, 23 February 2024. Kremlin.ru via Wikimedia Commons.','Source: '+PORTRAIT_URL,'Licence: Creative Commons Attribution 4.0 International (CC BY 4.0).','Cut out with BiRefNet portrait.','','REAL FLAME FOOTAGE','Title/tags: '+fire_info['title'],'Creator: '+fire_info['creator'],'Source: '+fire_info['source_page'],'Licence: '+fire_info['license'],'Licence terms: '+fire_info['license_url'],'Treatment: color-remapped to red and screen-blended across the full 1280x720 background behind the isolated subject.','','EXPLOSION FOOTAGE','Title/tags: '+blast_info['title'],'Creator: '+blast_info['creator'],'Source: '+blast_info['source_page'],'Licence: '+blast_info['license'],'Licence terms: '+blast_info['license_url'],'Timing: begins at 3.60 seconds, when the bottom-to-top red sweep reaches the top.','','No original or procedural fire simulation is used. The fire and blast are downloaded pre-rendered video assets.']
 (OUT/'CREDITS.txt').write_text('\n'.join(credits)+'\n',encoding='utf-8')
 report={'status':'PASS','render':{'file':output.name,'duration_seconds':duration,'width':W,'height':H,'fps':stream['r_frame_rate'],'frames':int(stream['nb_frames']),'codec':stream['codec_name'],'size_bytes':size,'size_mb':round(size/1048576,3),'audio':False},'subject_cutout':cutout_report,'fire_overlay':fire_info,'explosion_overlay':blast_info,'processing':{'fire_method':'full-frame red-tinted flame plate screen-blended across the 1280x720 background behind the isolated subject; never alpha-matted to the person','fire_visibility':'red fire footage fills the complete video canvas and remains visible around the subject, not clipped to the Putin cut-out','fire_color':'red-only luminance remap: green reduced to 8 percent and blue to 1.5 percent to eliminate pink/magenta cast','red_reveal':'bottom-to-top, 0.8s start, 2.8s duration, 3.60s completion','red_coverage_samples':coverage,'explosion_timing_seconds':BLAST_AT,'explosion_method':'separate pre-rendered explosion/smoke clip, screen-blended over subject at reveal completion','camera_shake_seconds':[3.60,4.20],'white_flash_seconds':[3.60,3.68],'heavy_3d_rendering':False}}
 (OUT/'technical-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 print('FIRE_ENGULF_EXPLOSION_PASS',flush=True); print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__': main()
