"""Pre-registered synthetic test; phase two must be a new interpreter."""
import copy,statistics,sys,json,time,pathlib,hashlib
import cognitive_grava as C
D=C.D; P=C.read(D/'PREREG.json'); DB=D/'qa.sqlite'
def measured(fn):
 t=time.perf_counter();r=fn();return r,1000*(time.perf_counter()-t)
def stats(xs):
 s=sorted(xs);return {'n':len(s),'p50_ms':statistics.median(s),'p95_ms':s[max(0,__import__('math').ceil(.95*len(s))-1)],'values_ms':xs}
def put(name,x):
 p=D/name;p.write_text(json.dumps(x,ensure_ascii=True,indent=2),encoding='utf-8');print(name,C.sha(p),flush=True)
def fail_stats(fn):
 before=len(C.INFER);r=fn();return not r['ok'] and r['native_calls']==0 and len(C.INFER)==before
assert C.verify_sources()
if sys.argv[1]=='phase1':
 assert not DB.exists()
 inventory=[]
 for f0 in P['fixtures']:
  f=copy.deepcopy(f0);p=D/'fixtures'/(f['id']+'.wav');f['sha256']=C.sha(p);f['audio']=C.read_wav(p);inventory.append(f)
 assert len({f['sha256'] for f in inventory})==6
 put('FIXTURE-MANIFEST.json',inventory)
 a=C.Adapter(DB,inventory);base={};candidate={};bt=[];ct=[];fresh=[];cache=[];details=[];neg={}
 for f in inventory:
  g='transcribe_srt'
  r,ms=measured(lambda:C.run_native(f,g,correct=False));base[f['id']]=r;bt.append(ms);print('baseline',f['id'],r['oracle']['wer'],flush=True)
 for f in inventory:
  g='transcribe_srt';q=a.req(f,g)
  r,ms=measured(lambda:a.run(q));candidate[f['id']]=r;ct.append(ms);details.append({'id':f['id'],'part':f['part'],'native_exact':r['result']['raw_segments']==base[f['id']]['raw_segments'] and r['result']['raw_srt']==base[f['id']]['raw_srt'] and len(r['result']['segments'])==len(base[f['id']]['raw_segments']) and all(y['texto']==x['texto'] and y['inicio']==x['inicio'] and y['fim']==min(x['fim'],f['audio']['duration']) for x,y in zip(base[f['id']]['raw_segments'],r['result']['segments'])),'corrections':r['result']['corrections'],'wer':r['result']['oracle']['wer'],'oracle':r['result']['oracle'],'approved':r['ok'],'native_calls':r['native_calls'],'final':r['final']})
  print('candidate',f['id'],r['ok'],flush=True)
 pos=[f for f in inventory if f['part']=='train'];held=[f for f in inventory if f['part']=='holdout']
 first=a.status();qual=all(d['approved'] and d['native_exact'] for d in details)
 for f in pos:
  q=a.req(f);r,ms=measured(lambda:a.run(q));fresh.append({'matched':r['ok'] and r['plan_hit'] and r['native_calls']==1 and C.digest(r['result'])==C.digest(candidate[f['id']]['result']),'ms':ms})
 for f in pos:
  q=a.req(f);r,ms=measured(lambda:a.run(q,'exact_cache'));cache.append({'matched':r['ok'] and r['native_calls']==0 and C.digest(r['result'])==C.digest(candidate[f['id']]['result']),'ms':ms})
 state=a.status()
 q=a.req(pos[0]); bads={'source':{**q,'source':'obsolete'},'model':{**q,'model':'bad'},'sha':{**q,'input_sha':'bad'},'unknown':{**q,'fixture':'unknown'},'goal':{**q,'goal':'unsupported'},'partition':{**q,'part':'holdout'},'model_parameter':{**q,'param':{**q['param'],'beam_size':1}}}
 for k,b in bads.items():neg[k]=fail_stats(lambda:a.run(b))
 neg['holdout_cache']=fail_stats(lambda:a.run(a.req(held[0]),'exact_cache'))
 path=D/'fixtures'/(pos[0]['id']+'.wav');orig=path.read_bytes()
 try:
  path.write_bytes(b'bad WAV');neg['corrupt_fixture']=fail_stats(lambda:a.run(q))
 finally:path.write_bytes(orig)
 route=a.route(q);r=a.db.execute('SELECT key,body,body_sha FROM plans WHERE route=?',(route,)).fetchone()
 tampered=json.loads(r[1]);tampered['order']=['srt','transcribe'];a.db.execute('UPDATE plans SET body=? WHERE key=?',(C.canon(tampered),r[0]));a.db.commit()
 neg['tampered_plan']=fail_stats(lambda:a.run(q))
 a.db.execute('UPDATE plans SET body=? WHERE key=?',(r[1],r[0]));a.db.commit()
 c=a.db.execute('SELECT receipt,result_sha FROM cache WHERE route=?',(route,)).fetchone();a.db.execute("UPDATE cache SET result_sha='tampered' WHERE route=?",(route,));a.db.commit()
 neg['tampered_cache']=fail_stats(lambda:a.run(q,'exact_cache'))
 a.db.execute('UPDATE cache SET result_sha=? WHERE route=?',(c[1],route));a.db.commit()
 unknown=a.factory.policy({'known':[True],'missing':[]},'counterproof');conflict=a.factory.policy({'known':[True,False]},'counterproof')
 neg['unknown_fact']=not unknown['approved'];neg['contradiction']=not conflict['approved']
 def reject_clamp(s,d):
  try:C.clamp_segments(s,d);return False
  except ValueError:return True
 def seg(i,f,t='Neutral.'):return {'inicio':i,'fim':f,'texto':t}
 for k,s in {'clamp_inverted':[seg(1,0)],'clamp_start_outside':[seg(3,4)],'clamp_nan':[seg(0,float('nan'))],'clamp_overlap':[seg(0,2),seg(1,2.5)],'clamp_missing':[{'inicio':0,'fim':1}],'clamp_negative':[seg(-.1,1)]}.items():neg[k]=reject_clamp(s,3)
 good=[seg(0,1),seg(1.5,2.75)];neg['valid_unchanged']=C.clamp_segments(good,3)==(good,[])
 pro=[seg(0,7)];cl,changes=C.clamp_segments(pro,3);neg['physical_clamp_exact']=cl==[seg(0,3)] and changes[0]['raw_end']==7 and pro==[seg(0,7)]
 # Native direct regression: existing formatter and missing input fail with zero result. No inference missing input
 # would instantiate model before fail, so exercise backend-disponivel false branch by temporary explicit None.
 sample=[{'inicio':0.,'fim':1.5,'texto':'Neutral.'},{'inicio':2.,'fim':3.25,'texto':'Second.'}]
 regression={'formatter_exact':C.native.segmentos_para_srt(sample)=='1\n00:00:00,000 --> 00:00:01,500\nNeutral.\n\n2\n00:00:02,000 --> 00:00:03,250\nSecond.\n','empty':C.native.segmentos_para_srt([])=='','backend_available':C.native.backend_disponivel()}
 old=C.native._BACKEND
 try:
  C.native._BACKEND=None; regression['no_backend']=C.native.transcrever('unused.wav')==[]
 finally:C.native._BACKEND=old
 helddetail=[d for d in details if d['part']=='holdout'];pool=sum(d['oracle']['errors'] for d in helddetail)/sum(d['oracle']['words'] for d in helddetail)
 post=a.status()
 gates={'exact_6':qual,'holdout_wer':all(d['wer']<=.25 and d['oracle']['timestamps'] for d in helddetail) and pool<=.15,'four_factories':all(d['final']['approved'] and [s['factory'] for s in d['final']['stages']]==['recipes','rules','metacognition'] for d in details) and a.db.execute('SELECT count(*) FROM plans').fetchone()[0]==6,'warm_fresh':all(r['matched'] for r in fresh) and first['graph']==state['graph']==3 and state['receipts']=={'holdout':3,'positive':6},'exact_cache':all(r['matched'] for r in cache) and statistics.median(r['ms'] for r in cache)<statistics.median(ct[:3]),'negative':all(neg.values()) and post['graph']==state['graph'] and post['receipts']==state['receipts'],'offline':not C.BLOCKED,'native_regression':all(regression.values()) and C.verify_sources()}
 # Deliberate interrupted durable job; restart must not execute.
 a.db.execute("INSERT INTO jobs(state,key) VALUES('queued',?)",(r[0],));a.db.commit()
 snapshot=a.status()
 out={'schema':'grava-r461-r11-proof/1','prior_negative_sha':'54a15e64cb7136eb08cc71e38cdd42475ad31f9d125a04d0c8476868af7d1489','prereg_sha':C.sha(D/'PREREG.json'),'manifest_sha':C.sha(D/'FIXTURE-MANIFEST.json'),'source_sha':C.sha(D/'legendas.py'),'adapter_sha':C.sha(D/'cognitive_grava.py'),'model':C.MODEL,'model_files':C.MODEL_FILES,'params':C.PARAM,'factory_revision':a.factory.revision,'baseline':stats(bt),'candidate_cold':stats(ct),'candidate_fresh_repeat':stats([r['ms'] for r in fresh]),'exact_cache':stats([r['ms'] for r in cache]),'details':details,'holdout_pooled_wer':pool,'gates':gates,'negatives':neg,'regression':regression,'graph':snapshot,'shortlist':a.shortlist(4,1,8),'model_calls':len(C.INFER),'model_device':C.INFER[-1],'fixture_source':'Windows SAPI Maria pt-BR and Zira en-US neutral authored phrases','offline_attempts':C.BLOCKED,'stable_changed':False,'training':False,'await_restart':True}
 put('PHASE1.json',out);a.close()
else:
 phase=C.read(D/'PHASE1.json');inv=C.read(D/'FIXTURE-MANIFEST.json');a=C.Adapter(DB,inv)
 before=a.status(); pos=[f for f in inv if f['part']=='train']
 restored=[]
 for f in pos:
  q=a.req(f);out=a.run(q,'exact_cache');restored.append(out['ok'] and out['native_calls']==0)
 after=a.status();old=phase['graph']
 ok=all(restored) and len(C.INFER)==0 and before==after and after['interrupted']==1 and all(after[k]==old[k] for k in ('plans','graph','edges','receipts','cache')) and C.verify_sources()
 phase['restart']={'verified':ok,'before':before,'after':after,'model_calls':len(C.INFER),'cache_matches':restored};phase['gates']['restart']=ok;phase['passed']=all(phase['gates'].values());phase['await_restart']=False
 put('PROOF.json',phase);print(json.dumps({'gates':phase['gates'],'passed':phase['passed'],'baseline':phase['baseline'],'cold':phase['candidate_cold'],'fresh':phase['candidate_fresh_repeat'],'cache':phase['exact_cache'],'graph':phase['graph'],'model_calls':phase['model_calls'],'negative':phase['negatives'],'holdout_wer':phase['holdout_pooled_wer'],'restart':phase['restart']},ensure_ascii=True),flush=True);a.close()
 assert phase['passed']
