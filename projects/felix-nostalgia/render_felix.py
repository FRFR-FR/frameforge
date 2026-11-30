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
 ('FelixTheCat-FelineFollies1919','Feline Follies (1919)'),
 ('FelixTheCat-FelixSavesTheDay1922','Felix Saves the Day (1922)'),
 ('FelixTheCat-FelixTurnsTheTide1922','Felix Turns the Tide (1922)'),
 ('FelixTheCat-TheStoneAge1922','The Stone Age (1922)'),
 ('Felix_GetstheCan_NoAudio','Felix Gets the Can (1924)'),
 ('FelixTheCat-FelixRevolts1923','Felix Revolts (1923)'),
 ('Felix_inHollywood_NoAudio','Felix in Hollywood (1923)'),
 ('Felix_GoesWest_NoAudio','Felix Goes West (1924)'),
 ('Felix_FindsOut_NoAudio','Felix Finds Out (1924)'),
 ('FelixTheCat-TheNonStopFright1927','The Non-Stop Fright (1927)'),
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
 d=json.loads(run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,width,height,r_frame_rate,duration,nb_frames','-show_entries','format=duration,size','-of','json',str(path)],True))
 if not d.get('streams'): raise RuntimeError('No readable video stream in archive source: '+str(path))
 s=d['streams'][0]; meta=d.get('format') or {}
 duration=meta.get('duration') or s.get('duration')
 if not duration or str(duration)=='N/A':
  count=json.loads(run(['ffprobe','-v','error','-select_streams','v:0','-count_frames','-show_entries','stream=r_frame_rate,nb_read_frames','-of','json',str(path)],True))
  cs=count.get('streams',[{}])[0]
  frames=cs.get('nb_read_frames') or s.get('nb_frames')
  fps=cs.get('r_frame_rate') or s.get('r_frame_rate')
  if frames and fps and str(frames) not in ('N/A','0'):
   duration=float(int(frames)/float(Fraction(str(fps))))
 if not duration or str(duration)=='N/A':
  raise RuntimeError('Could not determine archive source duration: '+str(path))
 return {'duration':float(duration),'width':int(s['width']),'height':int(s['height']),'fps':str(s['r_frame_rate']),'codec':s['codec_name'],'size_bytes':int(meta.get('size') or path.stat().st_size)}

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

def draw_wrapped(draw,text,x,y,max_width,font_obj,fill,line_gap=7,max_lines=3):
 words=text.split(); lines=[]; line=''
 for word in words:
  candidate=(line+' '+word).strip()
  if draw.textbbox((0,0),candidate,font=font_obj)[2]>max_width and line:
   lines.append(line); line=word
  else: line=candidate
 if line: lines.append(line)
 for line in lines[:max_lines]:
  draw.text((x,y),line,font=font_obj,fill=fill,stroke_width=1,stroke_fill=(2,5,12,190))
  y+=draw.textbbox((0,0),line,font=font_obj)[3]+line_gap

def chapter_card(still,num,title,subtitle,path):
 bg=still.resize((W,H),Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(18))
 bg=ImageEnhance.Contrast(bg).enhance(1.35)
 bg=ImageEnhance.Color(bg).enhance(.28).convert('RGBA')
 bg=Image.alpha_composite(bg,Image.new('RGBA',(W,H),(5,8,17,178)))
 d=ImageDraw.Draw(bg,'RGBA')
 d.rectangle((0,0,W,H),outline=(229,198,148,170),width=3)
 for x in (16,1264):
  d.rectangle((x-4,0,x+4,H),fill=(234,220,195,110))
  for yy in range(12,H,34): d.rounded_rectangle((x-3,yy,x+3,yy+15),radius=2,fill=(6,10,18,220))
 d.rounded_rectangle((54,42,1226,678),radius=24,outline=(232,191,127,230),width=3)
 d.rounded_rectangle((83,77,334,119),radius=8,fill=(197,65,48,247))
 d.text((208,98),'THE FELIX FILES',font=font(16),fill=(255,244,222,255),anchor='mm')
 d.text((1188,98),'1919 — 1929',font=font(17),fill=(241,222,188,255),anchor='ra')
 d.text((69,172),f'{num:02d}',font=font(180,True),fill=(228,181,117,66))
 d.rounded_rectangle((103,263,114,500),radius=4,fill=(211,71,52,255))
 draw_wrapped(d,title,151,288,975,font(48,True),(255,248,230,255),max_lines=3)
 d.line((151,541,1176,541),fill=(230,188,125,190),width=2)
 draw_wrapped(d,subtitle,151,568,990,font(22),(224,226,228,255),max_lines=2)
 d.text((83,635),'A CARTOON MYSTERY • ARCHIVAL FOOTAGE • ORIGINAL COMMENTARY',font=font(14),fill=(232,207,169,255))
 bg.convert('RGB').save(path,quality=95)

def fact_card(still,num,kicker,headline,detail,path):
 bg=still.resize((W,H),Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(22))
 bg=ImageEnhance.Contrast(bg).enhance(1.4).convert('RGBA')
 bg=Image.alpha_composite(bg,Image.new('RGBA',(W,H),(4,9,20,195)))
 d=ImageDraw.Draw(bg,'RGBA')
 d.rounded_rectangle((54,48,1226,672),radius=24,fill=(7,13,26,218),outline=(231,190,126,220),width=2)
 d.rounded_rectangle((91,84,365,126),radius=7,fill=(200,69,51,245))
 d.text((228,105),kicker.upper(),font=font(17),fill=(255,244,223,255),anchor='mm')
 d.text((1180,105),f'FILE {num:02d}',font=font(16),fill=(231,210,174,255),anchor='ra')
 draw_wrapped(d,headline,96,176,1065,font(56,True),(255,246,224,255),max_lines=2)
 d.line((110,326,1170,326),fill=(226,186,123,220),width=4)
 for xx in (150,395,640,885,1130):
  d.ellipse((xx-12,314,xx+12,338),fill=(205,70,52,255),outline=(255,230,191,255),width=2)
 d.rounded_rectangle((105,384,1175,565),radius=14,fill=(20,31,49,235),outline=(228,190,135,100),width=1)
 draw_wrapped(d,detail,142,415,992,font(24),(238,232,218,255),max_lines=4)
 d.text((108,613),'THE RECORD, THE REEL, AND THE STORY BEHIND THE JOKES',font=font(14),fill=(226,194,145,255))
 bg.convert('RGB').save(path,quality=95)

def floating_still(still,label,path):
 w,h=450,304
 c=Image.new('RGBA',(w,h),(0,0,0,0))
 sh=Image.new('RGBA',(w,h),(0,0,0,0)); sd=ImageDraw.Draw(sh)
 sd.rounded_rectangle((25,25,425,286),radius=17,fill=(0,0,0,215))
 sh=sh.filter(ImageFilter.GaussianBlur(13)); c=Image.alpha_composite(c,sh)
 d=ImageDraw.Draw(c)
 d.rounded_rectangle((10,8,416,276),radius=13,fill=(241,232,214,255),outline=(255,255,255,255),width=3)
 c.alpha_composite(still.resize((378,194),Image.Resampling.LANCZOS).convert('RGBA'),(24,21))
 d=ImageDraw.Draw(c); d.rectangle((24,222,402,260),fill=(13,20,32,255))
 d.text((36,232),label.upper()[:42],font=font(14),fill=(248,227,190,255))
 c.save(path)

def render_card(png,dest,seconds):
 frames=max(1,round(seconds*FPS))
 filt="zoompan=z='min(1.0+0.00046*on,1.11)':x='iw/2-(iw/zoom/2)+9*sin(on/37)':y='ih/2-(ih/zoom/2)+5*cos(on/46)':d=1:s=1280x720:fps=24,vignette=PI/4,noise=alls=2:allf=t,fade=t=in:st=0:d=0.18,fade=t=out:st=%.3f:d=0.24,format=yuv420p"%(max(0,seconds-.24))
 run(['ffmpeg','-hide_banner','-loglevel','error','-y','-loop','1','-framerate',str(FPS),'-t',str(seconds),'-i',str(png),'-vf',filt,'-frames:v',str(frames),'-r','24','-an','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',str(dest)])

def render_shot(source,offset,seconds,dest,label,pip=None,variant=0):
 frames=max(1,round(seconds*FPS))
 safe_label=label.replace("'","").replace(":"," ")
 moves=[
  ("min(1.025+0.00024*on,1.14)","iw/2-(iw/zoom/2)+15*sin(on/61)","ih/2-(ih/zoom/2)+6*cos(on/55)"),
  ("min(1.13-0.00018*on,1.035)","iw/2-(iw/zoom/2)-16*sin(on/69)","ih/2-(ih/zoom/2)-8*cos(on/63)"),
  ("min(1.02+0.00027*on,1.13)","iw/2-(iw/zoom/2)+10*cos(on/49)","ih/2-(ih/zoom/2)+13*sin(on/67)"),
  ("min(1.12-0.00016*on,1.035)","iw/2-(iw/zoom/2)-11*cos(on/57)","ih/2-(ih/zoom/2)+10*sin(on/59)")
 ]
 z,x,y=moves[variant%4]
 base=("split=2[bgsrc][fgsrc];"
       "[bgsrc]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,gblur=sigma=24,eq=brightness=-0.32:saturation=0.22[bg];"
       "[fgsrc]scale=1100:680:force_original_aspect_ratio=decrease,eq=contrast=1.13:brightness=0.025:saturation=0.18,unsharp=5:5:0.68:5:5:0.0,format=rgba,"
       "pad=1100:680:(ow-iw)/2:(oh-ih)/2:color=black@0,zoompan=z='%s':x='%s':y='%s':d=1:s=1100x680:fps=24[fg];"
       "[bg][fg]overlay=(W-w)/2:(H-h)/2[comp];"
       "[comp]vignette=PI/4,noise=alls=2:allf=t,eq=contrast=1.07:brightness=0.01,"
       "drawbox=x=18:y=18:w=1244:h=684:color=0xe6c28b@0.74:t=2,"
       "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='%s':fontcolor=0xffe8c5:fontsize=17:x=45:y=43:box=1:boxcolor=0x07101add:boxborderw=8")%(z,x,y,safe_label.upper())
 args=['ffmpeg','-hide_banner','-loglevel','error','-y','-ss','%.3f'%offset,'-t','%.3f'%seconds,'-i',str(source)]
 if pip:
  args+=['-loop','1','-framerate','24','-t','%.3f'%seconds,'-i',str(pip)]
  graph='[0:v]'+base+'[base];[1:v]format=rgba,scale=330:-1,fade=t=in:st=0:d=0.25:alpha=1[pi];[base][pi]overlay=x=W-w-40-18*sin(t*0.8):y=52+18*cos(t*0.9):shortest=1,fade=t=in:st=0:d=0.20,fade=t=out:st=%.3f:d=0.24,format=yuv420p[outv]'%(max(0,seconds-.24))
  args+=['-filter_complex',graph,'-map','[outv]']
 else:
  graph='[0:v]'+base+',fade=t=in:st=0:d=0.20,fade=t=out:st=%.3f:d=0.24,format=yuv420p[outv]'%(max(0,seconds-.24))
  args+=['-filter_complex',graph,'-map','[outv]']
 args+=['-frames:v',str(frames),'-r','24','-an','-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',str(dest)]
 run(args)

def make_visuals(out,sources,timing):
 seg=out/'segments'; cards=out/'chapter_cards'; floats=out/'floating_stills'
 for folder in (seg,cards,floats): folder.mkdir(parents=True,exist_ok=True)
 chapters=timing['chapters']
 if len(sources)!=10 or len(chapters)!=10: raise RuntimeError('Expected ten unique sources and ten story chapters.')
 stills=[]
 for i,s in enumerate(sources):
  sec=min(max(8.0,s['technical']['duration']*.2),s['technical']['duration']-3)
  stills.append(extract_still(s['path'],sec,floats/('archive-still-%02d.jpg'%(i+1))))
 subtitles=[
  'THE FIRST CAT WHO BECAME A MOVIE STAR','A GLOBAL CELEBRITY BEFORE MICKEY',
  'THE CREATOR MYSTERY GETS A NEW CHAPTER','THE JOKES THAT REFUSED TO OBEY REALITY',
  'A CARTOON FACE TAKES OVER THE REAL WORLD','WHEN A CAT TURNS A CITY UPSIDE DOWN',
  'HOLLYWOOD MEETS ITS MOST UNLIKELY STAR','A CAT THAT CAN CHANGE GENRES OVERNIGHT',
  'THE SILENT SCREEN STARTS TO CHANGE','WHY THE CAT STILL DESERVES A PLACE IN HISTORY'
 ]
 evidence=[
  ('THE FIRST FRAME','NOVEMBER 1919','Master Tom appears in Feline Follies. The familiar Felix identity is about to take shape.'),
  ('THE HEAD START','NINE YEARS EARLIER','Felix became a recurring cinema personality before Mickey Mouse reached the screen.'),
  ('THE BIG QUESTION','TWO NAMES. ONE CAT.','Pat Sullivan launched the studio and series. Otto Messmer became central to Felix’s animation and screen personality.'),
  ('THE COMEDY ENGINE','RULES WERE OPTIONAL','The strongest gags turn ordinary objects, expectations and the frame itself into punchlines.'),
  ('THE MERCHANDISE BOOM','FROM SCREEN TO SHOP','Toys, newspaper strips and novelty products turned Felix into a face people recognised everywhere.'),
  ('THE WORLD OUTSIDE THE THEATRE','A STRIKE LED BY A CAT','Felix Revolts turns a ban on cats into a comic reflection of labour unrest.'),
  ('THE HOLLYWOOD MOMENT','THE CAT MEETS THE STARS','Felix in Hollywood pokes fun at the movie business and celebrity culture.'),
  ('THE GENRE-HOPPER','WESTERN. GHOST STORY. COMEDY.','Felix could jump between wildly different adventures without losing his mischievous personality.'),
  ('THE INDUSTRY TURNS A PAGE','SILENT FILMS. NEW RULES.','Sound changed the audience experience, and the silent-era formula lost its grip on the spotlight.'),
  ('THE LONG AFTERLIFE','A STAR DOES NOT VANISH','Felix returned in new forms, but his silent-era films remain the most surprising chapter.')
 ]
 timeline=[]; usage=[0]*len(sources); shot_no=0; total_frames=int(DURATION*FPS)
 for ci,ch in enumerate(chapters):
  start=round(float(ch['start_seconds'])*FPS)
  end=round((float(chapters[ci+1]['start_seconds']) if ci<len(chapters)-1 else DURATION)*FPS)
  span=end-start
  card_frames=min(round(3.8*FPS),max(1,span//15))
  fact_frames=min(round(7.2*FPS),max(1,span//12))
  remain=span-card_frames-fact_frames
  if remain<2*FPS: raise RuntimeError('Chapter too short for two archival scenes: '+ch['title'])
  first=remain//2; second=remain-first
  idx=ci; src=sources[idx]; dur=src['technical']['duration']
  max_start=max(1,dur-max(first,second)/FPS-2)
  offsets=[max(0.0,min(max_start*.10,dur-first/FPS-1)),max(0.0,min(max_start*.63,dur-second/FPS-1))]
  if offsets[1]<offsets[0]+first/FPS+4: offsets[1]=min(max_start,offsets[0]+first/FPS+8)
  if offsets[1]<offsets[0]+first/FPS-1: raise RuntimeError('Could not select two non-overlapping source scenes in '+src['title'])
  cp=cards/('chapter-%02d.png'%(ci+1)); cv=seg/('chapter-%02d.mp4'%(ci+1))
  chapter_card(stills[idx],ci+1,ch['title'],subtitles[ci],cp); render_card(cp,cv,card_frames/FPS)
  timeline.append({'type':'card','role':'chapter','path':str(cv),'png':str(cp),'start_frame':start,'frames':card_frames,'seconds':card_frames/FPS,'title':ch['title'],'chapter':ci+1})
  ep=cards/('evidence-%02d.png'%(ci+1)); ev=seg/('evidence-%02d.mp4'%(ci+1))
  fact_card(stills[idx],ci+1,evidence[ci][0],evidence[ci][1],evidence[ci][2],ep); render_card(ep,ev,fact_frames/FPS)
  timeline.append({'type':'card','role':'evidence','path':str(ev),'png':str(ep),'start_frame':start+card_frames,'frames':fact_frames,'seconds':fact_frames/FPS,'title':evidence[ci][1],'chapter':ci+1})
  shot_start=start+card_frames+fact_frames
  for local,(nframes,offset) in enumerate(((first,offsets[0]),(second,offsets[1]))):
   still=extract_still(src['path'],offset+(nframes/FPS)*.45,floats/('pip-%02d-%d.jpg'%(ci+1,local+1)))
   pip=floats/('pip-%02d-%d.png'%(ci+1,local+1))
   floating_still(still,src['title'],pip)
   dest=seg/('archival-%03d.mp4'%shot_no); label=src['title']+' • ORIGINAL FILM SCENE'
   render_shot(src['path'],offset,nframes/FPS,dest,label,pip,shot_no%4)
   usage[idx]+=1
   timeline.append({'type':'shot','path':str(dest),'start_frame':shot_start,'frames':nframes,'seconds':nframes/FPS,'source_index':idx,'source_in':offset,'label':label,'pip':str(pip),'pip_source':idx,'scene_use':usage[idx]})
   shot_start+=nframes; shot_no+=1
  if usage[idx]>2: raise RuntimeError('Source reuse limit exceeded: '+src['title'])
  print('Chapter %02d: %s — %s, two separate archival sequences'%(ci+1,ch['title'],src['title']),flush=True)
 if max(usage)>2 or min(usage)!=2: raise RuntimeError('Each source must appear in exactly two excerpt sequences.')
 timeline.sort(key=lambda item:item['start_frame']); cursor=0
 for item in timeline:
  if item['start_frame']!=cursor: raise RuntimeError('Timeline gap/overlap at frame %d (next %d)'%(cursor,item['start_frame']))
  cursor+=item['frames']
 if cursor!=total_frames: raise RuntimeError('Timeline frame count %d != %d'%(cursor,total_frames))
 concat=out/'concat-list.txt'
 with concat.open('w',encoding='utf-8') as f:
  for item in timeline: f.write("file '%s'\n"%Path(item['path']).resolve().as_posix().replace("'","'\\''"))
 picture=out/'picture-silent.mp4'
 run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','concat','-safe','0','-i',str(concat),'-c:v','copy','-an','-movflags','+faststart',str(picture)])
 return timeline,picture,stills,usage

def make_music(out):
 rate=48000; block=8; count=int(DURATION//block); ns=rate*block
 progressions=[
  [(130.81,164.81,196.00),(110.00,138.59,164.81),(146.83,174.61,220.00),(98.00,123.47,146.83)],
  [(146.83,174.61,220.00),(123.47,146.83,185.00),(164.81,196.00,246.94),(110.00,138.59,164.81)],
  [(123.47,155.56,185.00),(103.83,130.81,155.56),(138.59,164.81,207.65),(92.50,116.54,138.59)],
  [(164.81,196.00,246.94),(146.83,174.61,220.00),(130.81,164.81,196.00),(110.00,138.59,164.81)],
  [(110.00,138.59,164.81),(123.47,146.83,185.00),(146.83,174.61,220.00),(98.00,123.47,146.83)]
 ]
 wav=out/'original-music-bed.wav'
 with wave.open(str(wav),'wb') as wf:
  wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(rate)
  for i in range(count):
   at=i*block; t=np.arange(ns,dtype=np.float32)/rate
   section=min(9,at//120); prog=progressions[section%len(progressions)]; chord=prog[(at//8)%4]
   env=(.72+.14*np.sin(2*np.pi*t/9.5))*(.92+.08*np.sin(2*np.pi*t/1.9))
   pad=(np.sin(2*np.pi*chord[0]*t)+.62*np.sin(2*np.pi*chord[1]*t+.45)+.43*np.sin(2*np.pi*chord[2]*t+.9))/2.05
   bass=np.sin(2*np.pi*(chord[0]/2)*t+.2*np.sin(2*np.pi*t/6))
   melody_freq=chord[(section+i)%3]*2
   melody=np.sin(2*np.pi*melody_freq*t+.12*np.sin(2*np.pi*t/4))*np.maximum(0,np.sin(2*np.pi*t/3.2))**5
   pulse=np.mod(t,2.0)<.06; beat=np.zeros_like(t); beat[pulse]=.14*np.sin(2*np.pi*72*t[pulse])*np.exp(-np.mod(t[pulse],2.0)*18)
   left=(.052*pad+.028*bass+.014*melody+.008*beat)*env
   right=(.050*np.roll(pad,37)+.027*bass+.013*np.roll(melody,21)+.008*beat)*env
   wf.writeframes((np.stack((left,right),axis=1).clip(-.22,.22)*32767).astype('<i2').tobytes())
 flac=out/'original-music-bed.flac'
 run(['ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(wav),'-c:a','flac','-compression_level','8',str(flac)])
 wav.unlink(missing_ok=True)
 return flac

def make_stinger(out):
 paths=[]; rate=48000
 for i in range(10):
  n=int(rate*(1.0+(i%3)*.18)); x=np.arange(n,dtype=np.float32)/rate
  rng=np.random.default_rng(1922+i*37); noise=rng.normal(0,1,n).astype(np.float32)
  env=np.clip(x/(.08+i*.005),0,1)*np.exp(-x*(2.5+i*.14)); sweep=np.sin(2*np.pi*(180+420*x)*x)
  if i%4==0: cue=.06*noise*env+.11*sweep*env+.14*np.sin(2*np.pi*(66+22*x)*x)*np.exp(-x*8)
  elif i%4==1: cue=.06*noise*env+.09*sweep*env+.05*np.sin(2*np.pi*(440+90*x)*x)*np.exp(-x*5)
  elif i%4==2: cue=.05*noise*env+.10*sweep*env+.05*np.sin(2*np.pi*1120*x)*np.exp(-x*10)
  else: cue=.045*noise*env+.12*sweep*env+.06*np.sin(2*np.pi*(150+75*x)*x)*np.exp(-x*7)
  cue=np.tanh(cue*2.1).astype(np.float32); stereo=np.stack((cue,cue*.93),axis=1)
  wav=out/('original-sfx-%02d.wav'%(i+1))
  with wave.open(str(wav),'wb') as wf:
   wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(rate); wf.writeframes((stereo*32767).astype('<i2').tobytes())
  paths.append(wav)
 return paths

def make_sfx_bed(out,timing,stingers):
 bed=out/'original-sfx-bed.flac'
 args=['ffmpeg','-hide_banner','-loglevel','error','-y','-f','lavfi','-t',str(DURATION),'-i','anullsrc=channel_layout=stereo:sample_rate=48000']
 for chapter,stinger in zip(timing['chapters'],stingers):
  args+=['-itsoffset','%.3f'%float(chapter['start_seconds']),'-i',str(stinger)]
 graph='[0:a]volume=0[base];'; labels=['[base]']
 for i in range(len(stingers)):
  lab='s%d'%(i+1); graph+='[%d:a]volume=0.75,afade=t=out:st=0.82:d=0.28[%s];'%(i+1,lab); labels.append('['+lab+']')
 graph+=''.join(labels)+'amix=inputs=%d:duration=longest:dropout_transition=0[outa]'%len(labels)
 args+=['-filter_complex',graph,'-map','[outa]','-t',str(DURATION),'-c:a','flac','-compression_level','8',str(bed)]
 run(args)
 for p in stingers: p.unlink(missing_ok=True)
 return bed

def create_project(out,sources,timeline,timing):
 now=datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z'); assets=[]
 for i,s in enumerate(sources):
  tech=s['technical']; assets.append({'id':'asset-source-%d'%(i+1),'uri':'sources/'+Path(s['path']).name,'media_type':'video','label':s['title'],'metadata':{'duration_seconds':tech['duration'],'width':tech['width'],'height':tech['height'],'fps':float(Fraction(tech['fps'])),'codec':tech['codec'],'size_bytes':s['size_bytes'],'mime_type':'video/mpeg' if Path(s['path']).suffix=='.mpg' else 'video/mp4'},'provenance':{'source_type':'public_domain','source_url':s['item_url'],'source_title':s['title'],'creator':'Original silent-era film production','provider':'Internet Archive','acquired_at':now,'notes':'Internet Archive item page marks the original source film Public Domain; soundtrack is excluded.'},'rights':{'status':'approved','attribution_required':False,'review_basis':'Source item page is marked Public Domain. Use is limited to this original historical film picture; the original soundtrack is muted. Verify territorial status before public monetization.','reviewed_by':'FrameForge source review','reviewed_at':now,'restrictions':['No original soundtrack.','No modern Felix artwork, logos or later television footage.','Rights status is based on the cited item page; territory-specific review remains required.']},'tags':['archival','public-domain-labelled','felix-the-cat','commentary']})
 for aid,name,lab in [('asset-voiceover','narration-master-48k-stereo.flac','Kokoro Echo narration'),('asset-music','original-music-bed.flac','Original 20-minute score bed'),('asset-sfx','original-sfx-bed.flac','Original transition and impact SFX bed')]:
  p=out/name; assets.append({'id':aid,'uri':name,'media_type':'audio','label':lab,'metadata':{'size_bytes':p.stat().st_size,'sample_rate':48000 if p.suffix=='.wav' else 48000,'channels':2,'codec':'pcm_s16le' if p.suffix=='.wav' else 'flac','mime_type':'audio/wav' if p.suffix=='.wav' else 'audio/flac'},'provenance':{'source_type':'procedural','creator':'FrameForge V2','provider':'FrameForge V2','acquired_at':now,'notes':'Original synthesized soundtrack asset created for this documentary.'},'rights':{'status':'approved','attribution_required':False,'review_basis':'Original audio generated for this project.','reviewed_by':'FrameForge V2 production','reviewed_at':now,'restrictions':[]},'tags':['original-audio']})
 card_clips=[]; shot_clips=[]; pip_clips=[]
 for i,item in enumerate(timeline):
  if item['type']=='card':
   ap='chapter_cards/'+Path(item['png']).name; p=out/item['png'].split('/chapter_cards/')[-1] if False else Path(item['png'])
   asset_id='asset-card-%03d'%i; assets.append({'id':asset_id,'uri':ap,'media_type':'image','label':item['title'],'metadata':{'width':W,'height':H,'size_bytes':p.stat().st_size,'mime_type':'image/png'},'provenance':{'source_type':'procedural','creator':'FrameForge V2','provider':'FrameForge V2','acquired_at':now,'notes':'Original card design built around an archival source frame.'},'rights':{'status':'approved','attribution_required':False,'review_basis':'Original graphic card.','reviewed_by':'FrameForge V2 production','reviewed_at':now,'restrictions':[]},'tags':['animated-topic-card']})
   card_clips.append({'id':'clip-card-%03d'%i,'kind':'asset','asset_id':asset_id,'start_frame':item['start_frame'],'duration_frames':item['frames'],'enabled':True,'transform':{'position':[0,0],'scale':[1,1],'rotation_degrees':0,'opacity':1,'anchor':[.5,.5]},'keyframes':[{'property':'transform.scale','frame':0,'value':[1,1],'interpolation':'linear'},{'property':'transform.scale','frame':max(1,item['frames']-1),'value':[1.05,1.05],'interpolation':'ease_out'}],'notes':'Full-screen chapter card with animated push-in and transition.'})
  else:
   shot_clips.append({'id':'clip-shot-%03d'%i,'kind':'asset','asset_id':'asset-source-%d'%(item['source_index']+1),'start_frame':item['start_frame'],'duration_frames':item['frames'],'source_in_frame':round(item['source_in']*float(Fraction(sources[item['source_index']]['technical']['fps']))),'enabled':True,'audio':{'muted':True,'gain':0,'pan':0,'fade_in_frames':0,'fade_out_frames':0},'notes':'Muting original short-film audio; final picture uses zoom/pan, vignette, sharpen, grain, archival framing and lower-third.'})
   if item.get('pip'):
    aid='asset-pip-%03d'%i; pp=Path(item['pip']); assets.append({'id':aid,'uri':'floating_stills/'+pp.name,'media_type':'image','label':'Floating archival still','metadata':{'width':450,'height':304,'size_bytes':pp.stat().st_size,'mime_type':'image/png'},'provenance':{'source_type':'public_domain','source_url':sources[item['pip_source']]['item_url'],'source_title':sources[item['pip_source']]['title'],'provider':'Internet Archive','creator':'Original silent-film production','acquired_at':now,'notes':'Still extracted from the linked Public Domain labelled original film.'},'rights':{'status':'approved','attribution_required':False,'review_basis':'Source item page marks the film Public Domain; still is used for documentary commentary.','reviewed_by':'FrameForge source review','reviewed_at':now,'restrictions':['Original silent-film still only; no later franchise artwork.']},'tags':['floating-png','archival-still']})
    pip_clips.append({'id':'clip-pip-%03d'%i,'kind':'asset','asset_id':aid,'start_frame':item['start_frame'],'duration_frames':item['frames'],'enabled':True,'transform':{'position':[410,-165],'scale':[.8,.8],'rotation_degrees':-2,'opacity':1,'anchor':[.5,.5]},'keyframes':[{'property':'transform.position','frame':0,'value':[410,-165],'interpolation':'linear'},{'property':'transform.position','frame':max(1,item['frames']-1),'value':[430,-140],'interpolation':'ease_in_out'}],'notes':'Floating PNG overlay with subtle parallax drift.'})
 total=int(DURATION*FPS)
 audio_clips=lambda ident:{'id':'clip-'+ident,'kind':'asset','asset_id':ident,'start_frame':0,'duration_frames':total,'enabled':True,'audio':{'gain':1 if ident=='asset-voiceover' else (0.18 if ident=='asset-music' else 0.35),'pan':0,'fade_in_frames':0,'fade_out_frames':24,'muted':False}}
 tracks=[
  {'id':'track-cartoon','name':'Archival cartoon picture','type':'video','order':0,'enabled':True,'muted':False,'locked':False,'clips':shot_clips},
  {'id':'track-cards','name':'Animated chapter cards','type':'graphic','order':1,'enabled':True,'muted':False,'locked':False,'clips':card_clips},
  {'id':'track-pngs','name':'Floating archival PNGs','type':'image','order':2,'enabled':True,'muted':False,'locked':False,'clips':pip_clips},
  {'id':'track-voice','name':'Kokoro Echo narration','type':'voiceover','order':3,'enabled':True,'muted':False,'locked':False,'clips':[audio_clips('asset-voiceover')]},
  {'id':'track-music','name':'Original music','type':'music','order':4,'enabled':True,'muted':False,'locked':False,'clips':[audio_clips('asset-music')]},
   {'id':'track-sfx','name':'Original chapter transitions and impacts','type':'sfx','order':5,'enabled':True,'muted':False,'locked':False,'clips':[audio_clips('asset-sfx')]},
 ]
 project={'format':'frameforge-project','schema_version':2,'project':{'id':'ffv2-felix-before-mickey-20m','name':'Felix the Cat — The Cartoon Superstar Who Beat Mickey to the Screen','description':'20-minute entertainment-led archival documentary, original narration/music/SFX and an editable multi-track FrameForge V2 timeline.','author':'FrameForge V2','created_at':now,'updated_at':now},'settings':{'width':W,'height':H,'fps':FPS,'color_space':'srgb','pixel_aspect_ratio':1,'sample_rate':48000,'audio_channels':2},'assets':assets,'sequences':[{'id':'sequence-main','name':'Main documentary','width':W,'height':H,'fps':FPS,'duration_frames':total,'tracks':tracks}],'creative_brief':{'topic':'Felix the Cat: the cartoon superstar who beat Mickey to the screen','niche':'animation nostalgia and pop-culture history','audience':'Classic cartoon fans and viewers who enjoy entertaining media-history documentaries','platform':'youtube_longform','target_duration_seconds':DURATION,'tone':'Energetic, funny, nostalgic, curious and entertainment-centred','visual_direction':'Ten unique original silent-era shorts, two distinct excerpt sequences per source, custom chapter and evidence cards, dynamic camera push/pan, moving archival picture-in-picture, film-gate treatment, an evolving original score and ten transition/impact SFX cues.','constraints':['Use ten cited original silent shorts whose Internet Archive item pages carry Public Domain labels; each source appears in no more than two distinct excerpt sequences.','Mute original source-film audio and use original narration, score and SFX.','Do not imply that modern Felix branding, character trademarks or later TV episodes are public domain.','720p horizontal, 24 fps, H.264.']},'research':{'sources':[{'id':'source-nfsa','url':'https://www.nfsa.gov.au/stories/articles/100-years-felix-cat','title':'Felix the Cat: 1920s cartoons','publisher':'National Film and Sound Archive of Australia','retrieved_at':now,'source_type':'secondary','access_status':'public','confidence':'high','notes':'Debut, Master Tom, studio history, creator debate, Felix Revolts context and transition to sound.'},{'id':'source-slnsw','url':'https://www.sl.nsw.gov.au/collection-items/cartoon-strip-felix-cat','title':'Cartoon strip, Felix the Cat','publisher':'State Library of New South Wales','retrieved_at':now,'source_type':'secondary','access_status':'public','confidence':'high','notes':'Merchandising, comic-strip circulation and television-era revival.'},{'id':'source-powerhouse','url':'https://collection.powerhouse.com.au/object/167046','title':'Felix the Cat toy','publisher':'Powerhouse Collection','retrieved_at':now,'source_type':'secondary','access_status':'public','confidence':'high','notes':'1922 Gund Felix merchandising.'}],'claims':[],'visual_style_observations':['Curiosity-gap cold open, ten chapter title cards, continuous source-picture variation, floating archival stills, camera push/pan, original film-inspired score, transition stings and audience callbacks.'],'researched_at':now}}
 project['research']['sources'].extend([
  {'id':'source-marshall-2025','url':'https://press-files.anu.edu.au/downloads/press/n14444/html/04_marshall.xhtml','title':'A Cat with Two Tales: Who Created Felix the Cat?','publisher':'Australian Journal of Biography and History','retrieved_at':now,'source_type':'secondary','access_status':'public','confidence':'high','notes':'2025 reassessment of Sullivan and Messmer claims using archival records.'},
  {'id':'source-retention','url':'https://support.google.com/youtube/answer/9314415','title':'Measure key moments for audience retention','publisher':'YouTube Help','retrieved_at':now,'source_type':'official_documentation','access_status':'public','confidence':'high','notes':'First 30 seconds, top moments, spikes and dips.'},
  {'id':'source-yesterworld','url':'https://www.youtube.com/@YesterworldEntertainment','title':'Yesterworld Entertainment','publisher':'YouTube','retrieved_at':now,'source_type':'reference_video','access_status':'public','confidence':'medium','notes':'Nostalgia-history narrative and production reference; no assets copied.'},
  {'id':'source-secret-galaxy','url':'https://www.youtube.com/@SecretGalaxyTV','title':'Secret Galaxy','publisher':'YouTube','retrieved_at':now,'source_type':'reference_video','access_status':'public','confidence':'medium','notes':'Cartoon/pop-culture history and audience-facing packaging reference.'},
  {'id':'source-defunctland','url':'https://www.youtube.com/@Defunctland','title':'Defunctland','publisher':'YouTube','retrieved_at':now,'source_type':'reference_video','access_status':'public','confidence':'medium','notes':'Long-form pop-culture documentary structure reference; no assets copied.'}
 ])
 project['research']['visual_style_observations']=[
  'Open with the central contradiction and a clear unanswered question in the first 30 seconds.',
  'Use a curiosity chain: celebrity first, creator dispute, merchandising, satire, Hollywood, sound transition, legacy.',
  'Return to the central question at chapter turns instead of presenting a disconnected chronology.',
  'Use archival proof frames, focused camera moves, concise custom evidence cards and clean transitions.',
  'Use source-specific comedy and plot moments; never cycle unrelated footage under the narration.',
  'Original score and sound cues change across chapters; speech is the foreground.'
 ]
 path=out/'frameforge-v2-project.json'; path.write_text(json.dumps(project,indent=2)+'\n',encoding='utf-8'); return path

def mix_and_qa(out,timing):
 picture=out/'picture-silent.mp4'; voice=out/'narration-master-48k-stereo.flac'
 music=out/'original-music-bed.flac'; sfx=out/'original-sfx-bed.flac'
 final=out/'felix-the-cat-before-mickey-20min.mp4'
 args=['ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(picture),'-i',str(voice),'-i',str(music),'-i',str(sfx)]
 graph='[1:a]asplit=2[vo][key];[2:a]volume=0.18,lowpass=f=11000[music];[3:a]volume=0.82[sfx];[music][key]sidechaincompress=threshold=0.026:ratio=5:attack=22:release=650[duck];[vo][duck][sfx]amix=inputs=3:duration=first:dropout_transition=2,alimiter=limit=0.92[outa]'
 args+=['-filter_complex',graph,'-map','0:v:0','-map','[outa]','-t',str(DURATION),'-c:v','copy','-c:a','aac','-b:a','192k','-ar','48000','-ac','2','-movflags','+faststart',str(final)]
 run(args)
 d=json.loads(run(['ffprobe','-v','error','-show_entries','stream=codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels','-show_entries','format=duration,size','-of','json',str(final)],True))
 s=[x for x in d['streams'] if x['codec_type']=='video'][0]; a=[x for x in d['streams'] if x['codec_type']=='audio'][0]; duration=float(d['format']['duration'])
 if (s['codec_name']!='h264' or int(s['width'])!=W or int(s['height'])!=H or s['r_frame_rate']!='24/1' or a['codec_name']!='aac' or abs(duration-DURATION)>1):
  raise RuntimeError('Final MP4 technical validation failed: '+str(d))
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
 d.text((82,90),'THE CARTOON SUPERSTAR',font=font(38),fill=(255,226,174,255)); d.text((72,178),'FELIX',font=font(150,True),fill=(255,250,236,255),stroke_width=4,stroke_fill=(6,10,22,255)); d.text((82,350),'THE CAT WHO BEAT MICKEY TO THE SCREEN',font=font(28),fill=(247,244,235,255),stroke_width=2,stroke_fill=(6,10,22,255)); d.rounded_rectangle((82,564,530,628),radius=14,fill=(225,177,101,246)); d.text((306,596),'FELIX • THE UNTOLD STORY',font=font(17),fill=(22,23,28,255),anchor='mm'); hero.convert('RGB').save(review/'youtube-thumbnail-1280x720.jpg',quality=93)

def main():
 p=argparse.ArgumentParser(); p.add_argument('--out-dir',type=Path,default=Path('build/felix-nostalgia')); p.add_argument('--duration',type=float,default=DURATION); a=p.parse_args()
 if abs(a.duration-DURATION)>0.01: raise RuntimeError('This editorial package is fixed at 20 minutes.')
 out=a.out_dir.resolve(); out.mkdir(parents=True,exist_ok=True)
 timing=json.loads((out/'narration-timing.json').read_text(encoding='utf-8'))
 if timing.get('status')!='PASS' or abs(float(timing['target_duration_seconds'])-DURATION)>0.1:
  raise RuntimeError('Echo narration has not passed the 20-minute timing gate')
 sources=acquire_sources(out)
 if len(sources)!=10: raise RuntimeError('Expected ten different archival Felix films.')
 make_music(out)
 stingers=make_stinger(out)
 make_sfx_bed(out,timing,stingers)
 timeline,picture,stills,usage=make_visuals(out,sources,timing)
 project=create_project(out,sources,timeline,timing)
 final,video_report=mix_and_qa(out,timing)
 create_review(final,out,sources,timeline,timing,video_report)
 lines=['FELIX THE CAT — THE CARTOON SUPERSTAR WHO BEAT MICKEY TO THE SCREEN','FrameForge V2 • 1280×720 • 24fps • 20:00 • H.264/AAC','','ARCHIVAL SOURCE FILMS (source audio muted; two excerpt sequences maximum per source)']
 for i,s in enumerate(sources):
  lines += ['- '+s['title'],'  Item page: '+s['item_url'],'  Archive file: '+s['filename'],'  Source size: %.2f MB'%s['size_mb'],'  Item page rights label: '+s['rights'],'  Excerpt sequences used: %d'%usage[i]]
 lines += ['','ORIGINAL AUDIO','- Kokoro Echo (am_echo), original twenty-minute narration.','- Original evolving twenty-minute synthesized score.','- Ten individually synthesized transition and impact cues.','- Original source-film soundtracks excluded.','','RESEARCH','- National Film and Sound Archive of Australia: https://www.nfsa.gov.au/stories/articles/100-years-felix-cat','- Andrew Marshall, Australian Journal of Biography and History (2025): https://press-files.anu.edu.au/downloads/press/n14444/html/04_marshall.xhtml','- State Library of New South Wales: https://www.sl.nsw.gov.au/collection-items/cartoon-strip-felix-cat','- Powerhouse Collection: https://collection.powerhouse.com.au/object/167046','- YouTube retention guidance: https://support.google.com/youtube/answer/9314415','- Style study: Secret Galaxy, Yesterworld Entertainment and Defunctland; narrative and pacing observations only. No footage, graphics or scripts copied.','','EDITORIAL RULES','- Entertainment-led: creator mystery, celebrity, comedy, merchandising, social satire, Hollywood, changing tastes and legacy.','- No extended animation-technology lecture.','- Every archival film appears in exactly two distinct video excerpt sequences.','- PIP artwork is extracted from the scene already being shown, not an additional source-film excerpt.','- New chapter cards, evidence graphics, camera moves, score and SFX are original FrameForge creations.','','RIGHTS NOTE','The listed Internet Archive item pages carry Public Domain labels for historical film pictures. This is not universal legal clearance: rights may differ by territory, and Felix trademarks or later artwork are separate. Review the intended publication territory before monetization.']
 (out/'CREDITS.txt').write_text('\n'.join(lines)+'\n',encoding='utf-8')
 chapters=sum(x['type']=='card' and x.get('role')=='chapter' for x in timeline)
 explainers=sum(x['type']=='card' and x.get('role')=='evidence' for x in timeline)
 shots=sum(x['type']=='shot' for x in timeline)
 rep={'status':'PASS','video':final.name,'video_report':video_report,'chapter_count':len(timing['chapters']),'shot_count':shots,'chapter_card_count':chapters,'explainer_card_count':explainers,'floating_png_count':sum(bool(x.get('pip')) for x in timeline),'archive_sources':sources,'source_usage_counts':{sources[i]['title']:usage[i] for i in range(len(sources))},'max_source_uses':max(usage),'reuse_rule':'Every source film appears in exactly two distinct video excerpt sequences.','narration_words':timing['word_count'],'voice':'Kokoro Echo (am_echo)','source_audio_used':False,'music':'Original evolving 20-minute synthesized score','sfx':'Ten original transition and impact cues','editable_v2_project':project.name}
 (out/'render-report.json').write_text(json.dumps(rep,indent=2)+'\n',encoding='utf-8')
 print('FELIX_DOCUMENTARY_RENDER_PASS',flush=True); print(json.dumps(rep,indent=2),flush=True)

if __name__=='__main__': main()
