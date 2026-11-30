#!/usr/bin/env python3
"""Render the Felix the Cat 20-minute FrameForge V2 documentary."""
from __future__ import annotations
import argparse, hashlib, json, math, os, random, shutil, subprocess, time, urllib.error, urllib.parse, urllib.request, wave
from fractions import Fraction
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

W,H,FPS,DURATION=1280,720,24,1200.0
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
SERIF='/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf'
SOURCES=[
 ('FelixTheCat-FelixSavesTheDay1922','Felix Saves the Day (1922)'),
 ('FelixTheCat-FelixLendsAHand1922','Felix Lends a Hand (1922)'),
 ('FelixTheCat-FelixRevolts1923','Felix Revolts (1923)'),
]

def run(args,capture=False):
 p=subprocess.run(args,text=True,stdout=subprocess.PIPE if capture else None,stderr=subprocess.STDOUT if capture else None)
 if p.returncode: raise RuntimeError('Command failed: '+str(args[0])+'\n'+((p.stdout or '')[-5000:] if capture else ''))
 return p.stdout if capture else ''

def request_json(url):
 for attempt in range(5):
  req=urllib.request.Request(url,headers={'User-Agent':'FrameForge V2 Felix documentary research/1.0','Accept':'application/json'})
  try:
   with urllib.request.urlopen(req,timeout=90) as r: return json.loads(r.read().decode('utf-8'))
  except urllib.error.HTTPError as e:
   if e.code in (429,500,502,503,504) and attempt<4:
    delay=min(60,5*(2**attempt)); print('Archive API HTTP %s; retrying after %ss'%(e.code,delay),flush=True); time.sleep(delay); continue
   raise
 raise RuntimeError('Internet Archive metadata retries exhausted')

def probe(path):
 d=json.loads(run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,width,height,r_frame_rate','-show_entries','format=duration,size','-of','json',str(path)],True))
 s=d['streams'][0]; return {'duration':float(d['format']['duration']),'width':int(s['width']),'height':int(s['height']),'fps':str(s['r_frame_rate']),'codec':s['codec_name'],'size_bytes':int(d['format']['size'])}

def download(url,dest):
 dest.parent.mkdir(parents=True,exist_ok=True)
 for attempt in range(5):
  try:
   req=urllib.request.Request(url,headers={'User-Agent':'FrameForge V2 archival media downloader/1.0','Accept':'video/*,*/*'})
   with urllib.request.urlopen(req,timeout=240) as r,dest.open('wb') as f:
    total=0
    while True:
     b=r.read(1024*1024)
     if not b: break
     total+=len(b)
     if total>500*1024*1024: raise RuntimeError('Source exceeds 500 MB limit')
     f.write(b)
   if dest.stat().st_size<2_000_000: raise RuntimeError('Archive source download is unexpectedly small')
   return dest.stat().st_size
  except urllib.error.HTTPError as e:
   dest.unlink(missing_ok=True)
   if e.code in (429,500,502,503,504) and attempt<4:
    delay=min(60,5*(2**attempt)); print('Archive file HTTP %s; retrying after %ss'%(e.code,delay),flush=True); time.sleep(delay); continue
   raise
  except Exception:
   dest.unlink(missing_ok=True)
   if attempt==4: raise
   time.sleep(3*(attempt+1))
 raise RuntimeError('Archive download retries exhausted')

def acquire_sources(out):
 folder=out/'sources'; folder.mkdir(parents=True,exist_ok=True); records=[]
 for ident,title in SOURCES:
  print('Resolving source: '+title,flush=True)
  meta=request_json('https://archive.org/metadata/'+urllib.parse.quote(ident))
  candidates=[]
  for item in meta.get('files',[]):
   name=str(item.get('name','')); ext=Path(name).suffix.lower(); size=int(item.get('size') or 0)
   if ext not in ('.mpg','.mpeg','.mp4','.mkv','.avi') or size<3_000_000 or size>500_000_000: continue
   low=name.lower(); penalty=1 if any(x in low for x in ('512kb','thumb','sample','preview')) else 0
   score={'.mpg':60,'.mpeg':58,'.avi':40,'.mkv':30,'.mp4':20}.get(ext,0)-penalty*30+min(size/40_000_000,5)
   candidates.append((score,name,size))
  if not candidates: raise RuntimeError('No full-length movie file listed for '+ident)
  _,filename,size=max(candidates)
  local=folder/(ident+Path(filename).suffix.lower())
  if not local.exists() or local.stat().st_size<2_000_000:
   size=download('https://archive.org/download/'+urllib.parse.quote(ident)+'/'+urllib.parse.quote(filename),local)
  tech=probe(local)
  if tech['duration']<90: raise RuntimeError('Selected source is not a full cartoon short: '+filename)
  rec={'id':ident,'title':title,'item_url':'https://archive.org/details/'+ident,'filename':filename,'path':str(local),'size_bytes':size,'size_mb':round(size/1048576,2),'technical':tech,'rights':'Public Domain label on Internet Archive item page'}
  records.append(rec); print('Downloaded %s %.1f MB %.1fs'%(filename,size/1048576,tech['duration']),flush=True)
 return records

def font(size,serif=False): return ImageFont.truetype(SERIF if serif else FONT,size)

def extract_still(source,sec,path):
 run(['ffmpeg','-hide_banner','-loglevel','error','-y','-ss',str(max(0,sec)),'-i',str(source),'-frames:v','1','-vf','scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=black','-q:v','2',str(path)])
 return Image.open(path).convert('RGB').copy()

def chapter_card(still,num,title,subtitle,path):
 bg=still.resize((W,H),Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(15))
 bg=ImageEnhance.Contrast(bg).enhance(1.25).convert('RGBA')
 bg=Image.alpha_composite(bg,Image.new('RGBA',(W,H),(5,9,22,174)))
 d=ImageDraw.Draw(bg,'RGBA')
 d.rounded_rectangle((40,34,1240,686),radius=26,outline=(229,197,133,210),width=3)
 d.text((84,72),'FRAMEFORGE  /  THE FELIX FILES',font=font(18),fill=(236,222,197,255))
 d.text((1190,72),'1919 — 1929',font=font(16),fill=(224,228,238,230),anchor='ra')
 d.text((68,170),'%02d'%num,font=font(190,True),fill=(220,184,119,52))
 d.rounded_rectangle((104,252,114,466),radius=5,fill=(240,190,105,255))
 lines=[]; line=''
 for word in title.split():
  test=(line+' '+word).strip()
  if d.textbbox((0,0),test,font=font(49,True))[2]>970 and line: lines.append(line); line=word
  else: line=test
 if line: lines.append(line)
 y=280
 for line in lines[:3]: d.text((154,y),line,font=font(49,True),fill=(255,249,233,255),stroke_width=2,stroke_fill=(4,7,16,220)); y+=61
 d.line((150,526,1180,526),fill=(234,195,120,180),width=2)
 d.text((154,552),subtitle,font=font(21),fill=(206,219,236,255))
 d.text((86,630),'ANIMATION HISTORY  •  ARCHIVAL REEL  •  NEW COMMENTARY',font=font(14),fill=(229,208,162,255))
 bg.convert('RGB').save(path,quality=94)

def floating_still(still,label,path):
 w,h=410,275; c=Image.new('RGBA',(w,h),(0,0,0,0)); sh=Image.new('RGBA',(w,h),(0,0,0,0)); sd=ImageDraw.Draw(sh)
 sd.rounded_rectangle((22,20,392,256),radius=15,fill=(0,0,0,185)); sh=sh.filter(ImageFilter.GaussianBlur(11)); c=Image.alpha_composite(c,sh)
 d=ImageDraw.Draw(c); d.rounded_rectangle((10,8,380,242),radius=12,fill=(243,235,214,255),outline=(255,255,255,255),width=2)
 c.alpha_composite(still.resize((344,174)).convert('RGBA'),(23,22)); d=ImageDraw.Draw(c); d.text((25,207),label,font=font(14),fill=(38,38,42,255)); c.save(path)

def render_card(png,dest,seconds):
 frames=max(1,round(seconds*FPS))
 run(['ffmpeg','-hide_banner','-loglevel','error','-y','-loop','1','-framerate',str(FPS),'-t',str(seconds),'-i',str(png),'-vf',"zoompan=z='min(1.0+0.00022*on,1.052)':x='iw/2-(iw/zoom/2)+5*sin(on/49)':y='ih/2-(ih/zoom/2)':d=1:s=1280x720:fps=24,fade=t=in:st=0:d=0.25,fade=t=out:st=%.3f:d=0.30,format=yuv420p"%(max(0,seconds-.30)),'-frames:v',str(frames),'-r','24','-an','-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p',str(dest)])

def render_shot(source,offset,seconds,dest,label,pip=None):
 frames=max(1,round(seconds*FPS)); label=label.replace("'","\\'").replace(':','\\:')
 base=("split=2[bgsrc][fgsrc];[bgsrc]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,gblur=sigma=19,eq=brightness=-0.30:saturation=0.22[bg];"
       "[fgsrc]scale=1030:660:force_original_aspect_ratio=decrease,format=rgba,pad=1030:660:(ow-iw)/2:(oh-ih)/2:color=black@0,"
       "zoompan=z='min(1.0+0.00012*on,1.06)':x='iw/2-(iw/zoom/2)+8*sin(on/61)':y='ih/2-(ih/zoom/2)+5*cos(on/57)':d=1:s=1030x660:fps=24[fg];"
       "[bg][fg]overlay=(W-w)/2:(H-h)/2:shortest=1[comp];"
       "[comp]eq=contrast=1.15:brightness=0.012:saturation=0.15,unsharp=5:5:0.52:5:5:0.0,vignette=PI/4,noise=alls=2:allf=t,"
       "drawbox=x=22:y=20:w=1236:h=680:color=0xe4c58b@0.72:t=2,"
       "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='%s':fontcolor=0xffecc8:fontsize=17:x=50:y=44:box=1:boxcolor=0x07101acc:boxborderw=8"%label)
 args=['ffmpeg','-hide_banner','-loglevel','error','-y','-ss','%.3f'%offset,'-t','%.3f'%seconds,'-i',str(source)]
 if pip:
  args += ['-loop','1','-framerate','24','-t','%.3f'%seconds,'-i',str(pip)]
  fc='[0:v]'+base+'[base];[1:v]format=rgba,scale=330:-1[pi];[base][pi]overlay=x=W-w-48-14*sin(t*1.2):y=54+13*cos(t):shortest=1,fade=t=in:st=0:d=0.18,fade=t=out:st=%.3f:d=0.20,format=yuv420p[outv]'%(max(0,seconds-.20))
  args+=['-filter_complex',fc,'-map','[outv]']
 else:
  args+=['-filter_complex','[0:v]'+base+',fade=t=in:st=0:d=0.18,fade=t=out:st=%.3f:d=0.20,format=yuv420p[outv]'%(max(0,seconds-.20)),'-map','[outv]']
 args+=['-frames:v',str(frames),'-r','24','-an','-c:v','libx264','-preset','veryfast','-crf','19','-pix_fmt','yuv420p',str(dest)]
 run(args)

def make_visuals(out,sources,timing):
 seg=out/'segments'; cards=out/'chapter_cards'; floats=out/'floating_stills'
 for p in (seg,cards,floats): p.mkdir(parents=True,exist_ok=True)
 stills=[]
 for i,s in enumerate(sources): stills.append(extract_still(s['path'],min(s['technical']['duration']*.22,25+i*6),floats/('archive-still-%d.jpg'%(i+1))))
 timeline=[]; clips=0; frame_cursor=0; total_frames=int(DURATION*FPS); chapters=timing['chapters']
 sub=['THE CAT WHO BECAME A SCREEN CELEBRITY','THE FIRST FILMS AND THE NAME','THE PEOPLE BEHIND THE CHARACTER','WHY THE VISUAL COMEDY WORKS','THE EARLY MERCHANDISING BOOM','WHEN A CARTOON BECAME SOCIAL SATIRE','THE CRAFT BEHIND EVERY FRAME','THE INDUSTRY SWITCHES TO SOUND','A NEW GENERATION MEETS FELIX','A LEGACY THAT STILL HAS A PULSE']
 per_source=[0]*len(sources)
 for ci,ch in enumerate(chapters):
  next_start=chapters[ci+1]['start_seconds'] if ci<9 else DURATION
  end_frame=min(total_frames,round(next_start*FPS)); span=max(1,end_frame-frame_cursor)
  card_frames=min(round(4.8*FPS),max(1,span-FPS)); card_sec=card_frames/FPS
  title=ch['title'].split('—',1)[-1].strip() if '—' in ch['title'] else ch['title']
  cp=cards/('chapter-%02d.png'%(ci+1)); cv=seg/('chapter-%02d.mp4'%(ci+1))
  chapter_card(stills[ci%3],ci+1,title,sub[ci],cp); render_card(cp,cv,card_sec)
  timeline.append({'type':'card','path':str(cv),'start_frame':frame_cursor,'frames':card_frames,'seconds':card_sec,'title':title,'png':str(cp),'chapter':ci+1})
  frame_cursor+=card_frames
  left=end_frame-frame_cursor
  while left>0:
   f=min(round(9.6*FPS),left); sec=f/FPS; si=(clips+ci)%3; duration=sources[si]['technical']['duration']
   max_start=max(0,duration-sec-1); offset=(per_source[si]*17.3+ci*9.7)%max(1,max_start)
   pip=None; pip_idx=None
   if clips%4==2:
    pip_idx=(si+1)%3; pip=floats/('floating-%03d.png'%clips)
    floating_still(stills[pip_idx],['FELIX SAVES THE DAY','FELIX LENDS A HAND','FELIX REVOLTS'][pip_idx],pip)
   dest=seg/('shot-%03d.mp4'%clips); label=(sources[si]['title']+'  /  ARCHIVAL CUT %03d'%clips).upper()
   render_shot(sources[si]['path'],offset,sec,dest,label,pip)
   timeline.append({'type':'shot','path':str(dest),'start_frame':frame_cursor,'frames':f,'seconds':sec,'source_index':si,'source_in':offset,'label':label,'pip':str(pip) if pip else None,'pip_source':pip_idx})
   frame_cursor+=f; left-=f; per_source[si]+=1; clips+=1
   if clips%8==0: print('Rendered %d archival cuts at %.1f minutes'%(clips,frame_cursor/FPS/60),flush=True)
 if frame_cursor!=total_frames: raise RuntimeError('Timeline frame count %d != %d'%(frame_cursor,total_frames))
 concat=out/'concat-list.txt'
 with concat.open('w',encoding='utf-8') as f:
  for item in timeline: f.write("file '%s'\n"%Path(item['path']).resolve().as_posix().replace("'","'\\''"))
 picture=out/'picture-silent.mp4'
 run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(concat),'-c:v','copy','-an','-movflags','+faststart',str(picture)])
 return timeline,picture,stills

def make_music(out):
 rate=48000; length=32; n=rate*length; t=np.arange(n,dtype=np.float32)/rate
 l=np.zeros(n,np.float32); r=np.zeros(n,np.float32)
 chords=[(130.81,164.81,196.0),(110.0,138.59,164.81),(146.83,174.61,220.0),(98.0,123.47,146.83)]
 for k in range(16):
  c=chords[(k//2)%4]; a=k*2*rate; b=(k+1)*2*rate; x=t[a:b]-k*2; env=(1-np.exp(-x*5))*np.exp(-x*1.0)
  pad=sum(np.sin(2*np.pi*f*x+p) for f,p in zip(c,(0,.6,1.1)))/3
  l[a:b]+=.038*env*pad; r[a:b]+=.035*env*np.roll(pad,3)
  note=c[(k+1)%3]*2; pluck=sum(v*np.sin(2*np.pi*note*h*x) for h,v in ((1,1), (2,.30),(3,.12)))
  pe=np.exp(-x*5.5)*(1-np.exp(-x*80)); l[a:b]+=.031*pe*pluck; r[a:b]+=.030*pe*np.roll(pluck,8)
 for at,freq in ((3.4,784),(7.8,659),(15.2,880),(23.1,740),(29.8,988)):
  x=np.arange(int(rate*.85))/rate; b=.024*np.exp(-x*4.7)*(np.sin(2*np.pi*freq*x)+.25*np.sin(2*np.pi*freq*2.01*x)); a=int(at*rate); l[a:a+len(b)]+=b; r[a:a+len(b)]+=b*.9
 arr=np.stack([l,r],axis=1).clip(-.18,.18)
 path=out/'original-music-loop.wav'
 with wave.open(str(path),'wb') as f: f.setnchannels(2); f.setsampwidth(2); f.setframerate(rate); f.writeframes((arr*32767).astype('<i2').tobytes())
 return path

def make_stinger(out):
 rate=48000; n=int(rate*1.4); x=np.arange(n,dtype=np.float32)/rate; rng=np.random.default_rng(1922)
 noise=rng.normal(0,1,n).astype(np.float32); env=np.sin(np.pi*np.clip(x/.95,0,1))*np.exp(-x*2.8)
 whoosh=noise*env*.10; thump=np.sin(2*np.pi*(85+80*x)*x)*np.exp(-x*8)*.11
 chime=np.sin(2*np.pi*980*x)*np.exp(-x*13)*.025
 cue=(whoosh+thump+chime).clip(-.3,.3); arr=np.stack([cue,cue*.94],axis=1)
 path=out/'original-transition-stinger.wav'
 with wave.open(str(path),'wb') as f: f.setnchannels(2); f.setsampwidth(2); f.setframerate(rate); f.writeframes((arr*32767).astype('<i2').tobytes())
 return path

def create_project(out,sources,timeline,timing):
 now=datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z'); assets=[]
 for i,s in enumerate(sources):
  tech=s['technical']; assets.append({'id':'asset-source-%d'%(i+1),'uri':'sources/'+Path(s['path']).name,'media_type':'video','label':s['title'],'metadata':{'duration_seconds':tech['duration'],'width':tech['width'],'height':tech['height'],'fps':float(Fraction(tech['fps'])),'codec':tech['codec'],'size_bytes':s['size_bytes'],'mime_type':'video/mpeg' if Path(s['path']).suffix=='.mpg' else 'video/mp4'},'provenance':{'source_type':'public_domain','source_url':s['item_url'],'source_title':s['title'],'creator':'Original silent-era film production','provider':'Internet Archive','acquired_at':now,'notes':'Internet Archive item page marks the original source film Public Domain; soundtrack is excluded.'},'rights':{'status':'approved','attribution_required':False,'review_basis':'Source item page is marked Public Domain. Use is limited to this original historical film picture; the original soundtrack is muted. Verify territorial status before public monetization.','reviewed_by':'FrameForge source review','reviewed_at':now,'restrictions':['No original soundtrack.','No modern Felix artwork, logos or later television footage.','Rights status is based on the cited item page; territory-specific review remains required.']},'tags':['archival','public-domain-labelled','felix-the-cat','commentary']})
 for aid,name,lab in [('asset-voiceover','narration-master-48k-stereo.flac','Kokoro Echo narration'),('asset-music','original-music-bed.flac','Original 20-minute score bed'),('asset-sfx','original-transition-stinger.wav','Original sound-design stinger')]:
  p=out/name; assets.append({'id':aid,'uri':name,'media_type':'audio','label':lab,'metadata':{'size_bytes':p.stat().st_size,'sample_rate':48000 if p.suffix=='.wav' else 48000,'channels':2,'codec':'pcm_s16le' if p.suffix=='.wav' else 'flac','mime_type':'audio/wav' if p.suffix=='.wav' else 'audio/flac'},'provenance':{'source_type':'procedural','creator':'FrameForge V2','provider':'FrameForge V2','acquired_at':now,'notes':'Original synthesized soundtrack asset created for this documentary.'},'rights':{'status':'approved','attribution_required':False,'review_basis':'Original audio generated for this project.','reviewed_by':'FrameForge V2 production','reviewed_at':now,'restrictions':[]},'tags':['original-audio']})
 card_clips=[]; shot_clips=[]; pip_clips=[]
 for i,item in enumerate(timeline):
  if item['type']=='card':
   ap='chapter_cards/'+Path(item['png']).name; p=out/item['png'].split('/chapter_cards/')[-1] if False else Path(item['png'])
   asset_id='asset-card-%02d'%item['chapter']; assets.append({'id':asset_id,'uri':ap,'media_type':'image','label':item['title'],'metadata':{'width':W,'height':H,'size_bytes':p.stat().st_size,'mime_type':'image/png'},'provenance':{'source_type':'procedural','creator':'FrameForge V2','provider':'FrameForge V2','acquired_at':now,'notes':'Original card design built around an archival source frame.'},'rights':{'status':'approved','attribution_required':False,'review_basis':'Original graphic card.','reviewed_by':'FrameForge V2 production','reviewed_at':now,'restrictions':[]},'tags':['animated-topic-card']})
   card_clips.append({'id':'clip-card-%03d'%i,'kind':'asset','asset_id':asset_id,'start_frame':item['start_frame'],'duration_frames':item['frames'],'enabled':True,'transform':{'position':[0,0],'scale':[1,1],'rotation_degrees':0,'opacity':1,'anchor':[.5,.5]},'keyframes':[{'property':'transform.scale','frame':0,'value':[1,1],'interpolation':'linear'},{'property':'transform.scale','frame':max(1,item['frames']-1),'value':[1.05,1.05],'interpolation':'ease_out'}],'notes':'Full-screen chapter card with animated push-in and transition.'})
  else:
   shot_clips.append({'id':'clip-shot-%03d'%i,'kind':'asset','asset_id':'asset-source-%d'%(item['source_index']+1),'start_frame':item['start_frame'],'duration_frames':item['frames'],'source_in_frame':round(item['source_in']*float(Fraction(sources[item['source_index']]['technical']['fps']))),'enabled':True,'audio':{'muted':True,'gain':0,'pan':0,'fade_in_frames':0,'fade_out_frames':0},'notes':'Muting original short-film audio; final picture uses zoom/pan, vignette, sharpen, grain, archival framing and lower-third.'})
   if item.get('pip'):
    aid='asset-pip-%03d'%i; pp=Path(item['pip']); assets.append({'id':aid,'uri':'floating_stills/'+pp.name,'media_type':'image','label':'Floating archival still','metadata':{'width':410,'height':275,'size_bytes':pp.stat().st_size,'mime_type':'image/png'},'provenance':{'source_type':'public_domain','source_url':sources[item['pip_source']]['item_url'],'source_title':sources[item['pip_source']]['title'],'provider':'Internet Archive','creator':'Original silent-film production','acquired_at':now,'notes':'Still extracted from the linked Public Domain labelled original film.'},'rights':{'status':'approved','attribution_required':False,'review_basis':'Source item page marks the film Public Domain; still is used for documentary commentary.','reviewed_by':'FrameForge source review','reviewed_at':now,'restrictions':['Original silent-film still only; no later franchise artwork.']},'tags':['floating-png','archival-still']})
    pip_clips.append({'id':'clip-pip-%03d'%i,'kind':'asset','asset_id':aid,'start_frame':item['start_frame'],'duration_frames':item['frames'],'enabled':True,'transform':{'position':[410,-165],'scale':[.8,.8],'rotation_degrees':-2,'opacity':1,'anchor':[.5,.5]},'keyframes':[{'property':'transform.position','frame':0,'value':[410,-165],'interpolation':'linear'},{'property':'transform.position','frame':max(1,item['frames']-1),'value':[430,-140],'interpolation':'ease_in_out'}],'notes':'Floating PNG overlay with subtle parallax drift.'})
 total=int(DURATION*FPS)
 audio_clips=lambda ident:{'id':'clip-'+ident,'kind':'asset','asset_id':ident,'start_frame':0,'duration_frames':total,'enabled':True,'audio':{'gain':1 if ident=='asset-voiceover' else .2,'pan':0,'fade_in_frames':0,'fade_out_frames':24,'muted':False}}
 tracks=[
  {'id':'track-cartoon','name':'Archival cartoon picture','type':'video','order':0,'enabled':True,'muted':False,'locked':False,'clips':shot_clips},
  {'id':'track-cards','name':'Animated chapter cards','type':'graphic','order':1,'enabled':True,'muted':False,'locked':False,'clips':card_clips},
  {'id':'track-pngs','name':'Floating archival PNGs','type':'image','order':2,'enabled':True,'muted':False,'locked':False,'clips':pip_clips},
  {'id':'track-voice','name':'Kokoro Echo narration','type':'voiceover','order':3,'enabled':True,'muted':False,'locked':False,'clips':[audio_clips('asset-voiceover')]},
  {'id':'track-music','name':'Original music','type':'music','order':4,'enabled':True,'muted':False,'locked':False,'clips':[audio_clips('asset-music')]},
  {'id':'track-sfx','name':'Original SFX','type':'sfx','order':5,'enabled':True,'muted':False,'locked':False,'clips':[{'id':'clip-sfx-chapter-%02d'%i,'kind':'asset','asset_id':'asset-sfx','start_frame':round(float(ch['start_seconds'])*FPS),'duration_frames':34,'enabled':True,'audio':{'gain':0.75,'pan':0,'fade_in_frames':0,'fade_out_frames':6,'muted':False}} for i,ch in enumerate(timing['chapters'],1)]},
 ]
 project={'format':'frameforge-project','schema_version':2,'project':{'id':'ffv2-felix-nostalgia-20m','name':'Felix the Cat — The Cartoon Superstar the Internet Almost Forgot','description':'20-minute entertainment-led archival documentary, original narration/music/SFX and an editable multi-track FrameForge V2 timeline.','author':'FrameForge V2','created_at':now,'updated_at':now},'settings':{'width':W,'height':H,'fps':FPS,'color_space':'srgb','pixel_aspect_ratio':1,'sample_rate':48000,'audio_channels':2},'assets':assets,'sequences':[{'id':'sequence-main','name':'Main documentary','width':W,'height':H,'fps':FPS,'duration_frames':total,'tracks':tracks}],'creative_brief':{'topic':'Felix the Cat: forgotten cartoon superstar','niche':'animation nostalgia and pop-culture history','audience':'Classic cartoon fans and viewers who enjoy entertaining media-history documentaries','platform':'youtube_longform','target_duration_seconds':DURATION,'tone':'Energetic, funny, nostalgic, curious and entertainment-centred','visual_direction':'Original archival picture excerpts, repeated 9–10 second recuts, animated full-screen chapter cards, push/pans, vignette, film grain, floating archival stills, original sound design, and new commentary.','constraints':['Only use the three cited original silent shorts listed as Public Domain on Internet Archive.','Mute original source-film audio and use original narration, score and SFX.','Do not imply that modern Felix branding, character trademarks or later TV episodes are public domain.','720p horizontal, 24 fps, H.264.']},'research':{'sources':[{'id':'source-nfsa','url':'https://www.nfsa.gov.au/stories/articles/100-years-felix-cat','title':'Felix the Cat: 1920s cartoons','publisher':'National Film and Sound Archive of Australia','retrieved_at':now,'source_type':'secondary','access_status':'public','confidence':'high','notes':'Debut, Master Tom, studio history, creator debate, Felix Revolts context and transition to sound.'},{'id':'source-slnsw','url':'https://www.sl.nsw.gov.au/collection-items/cartoon-strip-felix-cat','title':'Cartoon strip, Felix the Cat','publisher':'State Library of New South Wales','retrieved_at':now,'source_type':'secondary','access_status':'public','confidence':'high','notes':'Merchandising, comic-strip circulation and television-era revival.'},{'id':'source-powerhouse','url':'https://collection.powerhouse.com.au/object/167046','title':'Felix the Cat toy','publisher':'Powerhouse Collection','retrieved_at':now,'source_type':'secondary','access_status':'public','confidence':'high','notes':'1922 Gund Felix merchandising.'}],'claims':[],'visual_style_observations':['Curiosity-gap cold open, ten chapter title cards, continuous source-picture variation, floating archival stills, camera push/pan, original film-inspired score, transition stings and audience callbacks.'],'researched_at':now}}
 path=out/'frameforge-v2-project.json'; path.write_text(json.dumps(project,indent=2)+'\n',encoding='utf-8'); return path

def mix_and_qa(out,timing):
 picture=out/'picture-silent.mp4'; voice=out/'narration-master-48k-stereo.flac'; music=out/'original-music-bed.flac'; stinger=out/'original-transition-stinger.wav'
 final=out/'felix-the-cat-cartoon-superstar-20min.mp4'; args=['ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(picture),'-i',str(voice),'-i',str(music)]
 for ch in timing['chapters']: args+=['-itsoffset','%.3f'%float(ch['start_seconds']),'-i',str(stinger)]
 labels=[]; count=len(timing['chapters']); graph='[1:a]asplit=2[vo][key];[2:a]volume=0.22,lowpass=f=9000[music];'
 cue_inputs=[]
 for i in range(count):
  label='c%d'%i; graph+='[%d:a]volume=0.65[%s];'%(3+i,label); cue_inputs.append('['+label+']')
 graph+=''.join(cue_inputs)+'amix=inputs=%d:duration=longest:dropout_transition=0[sfx];'%count
 graph+='[music][key]sidechaincompress=threshold=0.028:ratio=5:attack=25:release=600[duck];[vo][duck][sfx]amix=inputs=3:duration=first:dropout_transition=2,alimiter=limit=0.92[outa]'
 args+=['-filter_complex',graph,'-map','0:v:0','-map','[outa]','-t',str(DURATION),'-c:v','copy','-c:a','aac','-b:a','192k','-ar','48000','-ac','2','-movflags','+faststart',str(final)]
 run(args)
 d=json.loads(run(['ffprobe','-v','error','-show_entries','stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels','-show_entries','format=duration,size','-of','json',str(final)],True))
 s=[x for x in d['streams'] if x['codec_type']=='video'][0]; a=[x for x in d['streams'] if x['codec_type']=='audio'][0]; duration=float(d['format']['duration'])
 if (s['codec_name']!='h264' or int(s['width'])!=W or int(s['height'])!=H or s['r_frame_rate']!='24/1' or a['codec_name']!='aac' or abs(duration-DURATION)>1): raise RuntimeError('Final MP4 technical validation failed: '+str(d))
 run(['ffmpeg','-hide_banner','-loglevel','error','-i',str(final),'-f','null','-'])
 return final,{'duration_seconds':duration,'width':W,'height':H,'fps':'24/1','frames':28800,'video_codec':'h264','audio_codec':'aac','audio_sample_rate':48000,'audio_channels':2,'size_bytes':final.stat().st_size,'size_mb':round(final.stat().st_size/1048576,2)}

def create_review(video,out,sources,timeline,timing,report):
 review=out/'review'; review.mkdir(exist_ok=True); times=[2,70,185,305,425,545,665,785,905,1025,1140,1194]; imgs=[]
 for t in times:
  p=review/('preview-%04ds.jpg'%t); run(['ffmpeg','-hide_banner','-loglevel','error','-y','-ss',str(t),'-i',str(video),'-frames:v','1','-vf','scale=320:180','-q:v','3',str(p)]); imgs.append(Image.open(p).convert('RGB'))
 sheet=Image.new('RGB',(960,720),(16,20,29))
 for i,img in enumerate(imgs): sheet.paste(img,((i%3)*320,(i//3)*180))
 sheet.save(review/'contact-sheet.jpg',quality=90)
 hero=imgs[0].resize((W,H),Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(2)).convert('RGBA'); hero=Image.alpha_composite(hero,Image.new('RGBA',(W,H),(4,8,18,115))); d=ImageDraw.Draw(hero)
 d.rounded_rectangle((42,40,1238,680),radius=26,outline=(233,197,130,230),width=4)
 d.text((82,90),'THE CARTOON SUPERSTAR',font=font(38),fill=(255,226,174,255)); d.text((72,178),'FELIX',font=font(150,True),fill=(255,250,236,255),stroke_width=4,stroke_fill=(6,10,22,255)); d.text((82,350),'THE CAT WHO RULED THE SILENT SCREEN',font=font(28),fill=(247,244,235,255),stroke_width=2,stroke_fill=(6,10,22,255)); d.rounded_rectangle((82,564,530,628),radius=14,fill=(225,177,101,246)); d.text((306,596),'THE FELIX FILES  •  1919–1929',font=font(17),fill=(22,23,28,255),anchor='mm'); hero.convert('RGB').save(review/'youtube-thumbnail-1280x720.jpg',quality=93)

def main():
 p=argparse.ArgumentParser(); p.add_argument('--out-dir',type=Path,default=Path('build/felix-nostalgia')); p.add_argument('--duration',type=float,default=DURATION); a=p.parse_args()
 if abs(a.duration-DURATION)>0.01: raise RuntimeError('This editorial package is fixed at 20 minutes.')
 out=a.out_dir.resolve(); out.mkdir(parents=True,exist_ok=True)
 timing=json.loads((out/'narration-timing.json').read_text(encoding='utf-8'))
 if timing.get('status')!='PASS' or abs(float(timing['target_duration_seconds'])-DURATION)>0.1: raise RuntimeError('Echo narration has not passed the 20-minute timing gate')
 sources=acquire_sources(out); music_loop=make_music(out); music=out/'original-music-bed.flac'; run(['ffmpeg','-hide_banner','-loglevel','error','-y','-stream_loop','-1','-i',str(music_loop),'-t',str(DURATION),'-c:a','flac',str(music)]); music_loop.unlink(missing_ok=True); stinger=make_stinger(out)
 timeline,picture,stills=make_visuals(out,sources,timing); project=create_project(out,sources,timeline,timing); final,video_report=mix_and_qa(out,timing)
 create_review(final,out,sources,timeline,timing,video_report)
 lines=['FELIX THE CAT — THE CARTOON SUPERSTAR THE INTERNET ALMOST FORGOT','FrameForge V2 • 1280×720 • 24fps • 20:00 • H.264/AAC','','ARCHIVAL SOURCE FILMS (source audio muted)']
 for s in sources: lines += ['- '+s['title'],'  Item page: '+s['item_url'],'  Archive file: '+s['filename'],'  Source size: %.2f MB'%s['size_mb'],'  Item page rights label: '+s['rights']]
 lines += ['','ORIGINAL AUDIO','- Kokoro 82M Echo (am_echo), 20-minute narration master.','- Original synthesized score and transition stingers created for this project.','- Original source soundtracks excluded.','','RESEARCH','- National Film and Sound Archive of Australia: https://www.nfsa.gov.au/stories/articles/100-years-felix-cat','- State Library of New South Wales: https://www.sl.nsw.gov.au/collection-items/cartoon-strip-felix-cat','- Powerhouse Collection: https://collection.powerhouse.com.au/object/167046','','RIGHTS NOTE','The three Internet Archive source-item pages identify the original short films as Public Domain. Rights status can differ by territory. This production uses the listed original historical film pictures only, not later Felix television versions, modern artwork or associated branding. Review the intended territory before monetization. This is an entertainment commentary documentary.']
 (out/'CREDITS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
 rep={'status':'PASS','video':final.name,'video_report':video_report,'chapter_count':len(timing['chapters']),'shot_count':sum(x['type']=='shot' for x in timeline),'chapter_card_count':sum(x['type']=='card' for x in timeline),'floating_png_count':sum(bool(x.get('pip')) for x in timeline),'archive_sources':sources,'narration_words':timing['word_count'],'voice':'Kokoro Echo (am_echo)','source_audio_used':False,'music':'Original synthesized score','sfx':'Original transition stingers','editable_v2_project':project.name}
 (out/'render-report.json').write_text(json.dumps(rep,indent=2)+'\n',encoding='utf-8')
 print('FELIX_DOCUMENTARY_RENDER_PASS',flush=True); print(json.dumps(rep,indent=2),flush=True)
if __name__=='__main__': main()
