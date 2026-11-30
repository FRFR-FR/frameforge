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