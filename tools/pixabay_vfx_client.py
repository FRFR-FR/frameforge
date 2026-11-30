#!/usr/bin/env python3
"""Find and download real Pixabay flame and explosion video plates.

The flame plate is intended to be screened over a transparent subject cut-out;
the explosion plate is composited at the reveal endpoint. Film-burns, fireballs,
fireworks and domestic flame sources are expressly excluded from selection.
"""
from __future__ import annotations
import json, os, subprocess, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

API='https://pixabay.com/api/videos/'
LICENSE='https://pixabay.com/service/license-summary/'
TTL=24*60*60
MAX_BYTES=180*1024*1024
USER_AGENT='FrameForge-V2-PreRendered-Fire-Effects/2.2'

EXCLUDE={'film burn','film-burn','fireball','fire ball','firework','fireworks','candle','fireplace','campfire','bonfire','torch','lighter','matchstick','sparkler','sparklers','frying pan','skillet','stove','kitchen','cooking','gas burner'}

def _request(url):
    req=urllib.request.Request(url,headers={'User-Agent':USER_AGENT,'Accept':'application/json','Referer':'https://pixabay.com/'})
    with urllib.request.urlopen(req,timeout=60) as r: return json.loads(r.read().decode('utf-8'))

def _search(api_key,kind,cache_dir):
    cache_dir.mkdir(parents=True,exist_ok=True)
    cache=cache_dir/('pixabay-'+kind+'-search.json')
    if cache.is_file():
        try:
            val=json.loads(cache.read_text(encoding='utf-8'))
            if 0 <= time.time()-float(val['cached_at']) < TTL and isinstance(val.get('hits'),list):
                print('Using cached Pixabay %s candidates.'%kind,flush=True); return val['hits']
        except Exception: pass
    query='wall of fire inferno red flames fire background' if kind=='flames' else 'large explosion smoke blast full frame'
    params={'key':api_key,'q':query,'video_type':'all','orientation':'horizontal','safesearch':'true','order':'popular','per_page':'100'}
    try: payload=_request(API+'?'+urllib.parse.urlencode(params))
    except urllib.error.HTTPError as exc:
        if exc.code==429: raise RuntimeError('Pixabay API rate limit reached; no further retry was sent.') from None
        raise RuntimeError('Pixabay %s search returned HTTP %d.'%(kind,exc.code)) from None
    except (urllib.error.URLError,TimeoutError) as exc: raise RuntimeError('Pixabay %s search unavailable: %s'%(kind,exc)) from None
    hits=payload.get('hits') if isinstance(payload,dict) else None
    if not isinstance(hits,list): raise RuntimeError('Pixabay %s response did not include hits.'%kind)
    cache.write_text(json.dumps({'cached_at':time.time(),'hits':hits},ensure_ascii=False),encoding='utf-8')
    return hits

def _candidate_score(hit,kind):
    tags=str(hit.get('tags') or '').lower()
    title=str(hit.get('pageURL') or '').lower()
    words=set(x.strip() for x in tags.split(','))
    text=' '.join([tags,title])
    if any(term in text for term in EXCLUDE): return -10000
    views=int(hit.get('views') or 0); likes=int(hit.get('likes') or 0)
    if kind=='flames':
        score=0
        for term,points in [('flame',70),('flames',85),('inferno',90),('blaze',65),('burning',55),('fire',35),('wall of fire',85),('wildfire',45),('heat',15)]:
            if term in words or term in tags: score=max(score,points) if term in ('flames','inferno','wall of fire') else score+points
        if not any(x in text for x in ('flame','fire','inferno','blaze','burning')): return -10000
        if 'fireball' in text or 'film burn' in text: return -10000
    else:
        score=0
        for term,points in [('explosion',95),('smoke',45),('blast',55),('detonation',50),('debris',10),('dust',15)]:
            if term in words or term in tags: score+=points
        if 'explosion' not in text and 'blast' not in text: return -10000
        if any(x in text for x in ('fireball','firework','fireworks')): return -10000
    return score+min(views/250000,20)+min(likes/10000,5)

def _select(hits,kind):
    choices=[]
    for hit in hits:
        score=_candidate_score(hit,kind)
        if score<0: continue
        duration=float(hit.get('duration') or 0)
        variants=hit.get('videos') or {}
        variant=variants.get('large') or variants.get('medium') or variants.get('small')
        if not isinstance(variant,dict): continue
        width=int(variant.get('width') or 0); height=int(variant.get('height') or 0)
        url=str(variant.get('url') or '')
        if not url.startswith('https://') or min(width,height)<540 or duration<2.5: continue
        choices.append((score+min(width*height/1000000,4),hit,variant))
    if not choices: raise RuntimeError('No suitable real Pixabay %s video met the flame/explosion, resolution and exclusion filters.'%kind)
    choices.sort(key=lambda x:x[0],reverse=True)
    return choices[0][1],choices[0][2],round(choices[0][0],2)

def _download(url,dest):
    dest.parent.mkdir(parents=True,exist_ok=True)
    for attempt in range(4):
        req=urllib.request.Request(url,headers={'User-Agent':USER_AGENT,'Accept':'video/mp4,*/*','Referer':'https://pixabay.com/'})
        try:
            with urllib.request.urlopen(req,timeout=180) as r,dest.open('wb') as out:
                length=r.headers.get('Content-Length')
                if length and int(length)>MAX_BYTES: raise RuntimeError('Pixabay video exceeds the 180 MB size cap.')
                total=0
                while True:
                    block=r.read(1024*1024)
                    if not block: break
                    total+=len(block)
                    if total>MAX_BYTES: raise RuntimeError('Pixabay video exceeded the 180 MB size cap.')
                    out.write(block)
            if total<100_000: raise RuntimeError('Pixabay video is unexpectedly small.')
            return total
        except urllib.error.HTTPError as exc:
            dest.unlink(missing_ok=True)
            if exc.code in (429,500,502,503,504) and attempt<3:
                delay=min(45,5*(2**attempt)); print('Pixabay CDN HTTP %d; retrying after %ds'%(exc.code,delay),flush=True); time.sleep(delay); continue
            raise RuntimeError('Pixabay CDN returned HTTP %d.'%exc.code) from None
        except Exception:
            dest.unlink(missing_ok=True)
            if attempt==3: raise
            time.sleep(3*(attempt+1))
    raise RuntimeError('Pixabay download retries exhausted.')

def _probe(path):
    p=subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height,r_frame_rate,codec_name','-show_entries','format=duration,size','-of','json',str(path)],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if p.returncode: raise RuntimeError('Downloaded Pixabay asset is not a readable video: '+p.stdout[-1000:])
    v=json.loads(p.stdout); s=v['streams'][0]; return {'duration_seconds':float(v['format']['duration']),'width':int(s['width']),'height':int(s['height']),'fps':str(s['r_frame_rate']),'codec':str(s['codec_name']),'size_bytes':int(v['format']['size'])}

def search_and_download_vfx(api_key,destination,kind,cache_dir=None):
    if not api_key: raise RuntimeError('PIXABAY_API_KEY is not configured.')
    if kind not in ('flames','explosion'): raise ValueError('kind must be flames or explosion')
    cache=cache_dir or Path(os.environ.get('PIXABAY_CACHE_DIR','.cache/pixabay-vfx'))
    hit,variant,score=_select(_search(api_key,kind,cache),kind)
    size=_download(variant['url'],destination); tech=_probe(destination)
    page=str(hit.get('pageURL') or '')
    if not page.startswith('https://pixabay.com/videos/'): raise RuntimeError('Pixabay returned an invalid item page URL.')
    report={'provider':'Pixabay','effect_type':kind,'item_id':str(hit.get('id')),'title':str(hit.get('tags') or kind).replace(',',' • '),'creator':str(hit.get('user') or 'Pixabay contributor'),'creator_url':'https://pixabay.com/users/%s-%s/'%(urllib.parse.quote(str(hit.get('user') or '')),str(hit.get('user_id') or '')),'source_page':page,'license':'Free for use under the Pixabay Content License','license_url':LICENSE,'license_name':'Pixabay Content License','selection_score':score,'selected_quality':'large' if variant.get('width',0)>=1280 else 'medium','duration_seconds':tech['duration_seconds'],'width':tech['width'],'height':tech['height'],'fps':tech['fps'],'codec':tech['codec'],'size_bytes':size,'size_mb':round(size/1048576,3),'downloaded_file':destination.name,'source_video_in_delivery_artifact':False}
    print('Downloaded Pixabay %s: item %s — %s (%s), %.2f MB'%(kind,report['item_id'],report['title'],report['creator'],report['size_mb']),flush=True)
    return report

def search_and_download_fire(api_key,destination,cache_dir=None):
    return search_and_download_vfx(api_key,destination,'flames',cache_dir)

def search_and_download_explosion(api_key,destination,cache_dir=None):
    return search_and_download_vfx(api_key,destination,'explosion',cache_dir)
