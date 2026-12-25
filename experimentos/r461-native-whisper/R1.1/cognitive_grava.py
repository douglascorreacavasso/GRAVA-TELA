"""GRAVA-TELA R461 proof-limited adapter: synthetic WAV and pinned local Whisper only."""
import os, sys, pathlib, json, hashlib, time, math, re, unicodedata, sqlite3, wave, importlib.util
from importlib.metadata import version
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',CUDA_VISIBLE_DEVICES='-1',OMP_NUM_THREADS='2')
import numpy as np
import legendas as native
D=pathlib.Path(__file__).resolve().parent; F=D/'factory-sources'
SOURCE='c4c80e6d70dcb310034ccdeee9d06343602193d5'
CONTRACT='2719b5ec994a81a503c03db02a23886ee58e9b0f'
M=pathlib.Path(os.environ.get('GRAVA_QA_LOCAL_MODEL',str(pathlib.Path.home()/'.cache/huggingface/hub/models--Systran--faster-whisper-base/snapshots/ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66')))
MODEL_FILES={'config.json':'56a6d8110d311f19c8f0471e562832c7527f146b567275bfca59fcf7c184da9a','model.bin':'d01c3014881c9c6f3133c182f3d2887eb6ca1c789a7538c5c007196857a0a6a9','tokenizer.json':'fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab','vocabulary.txt':'34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913'}
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def sha(p):
 with pathlib.Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def blob(p):
 b=pathlib.Path(p).read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def read(p):return json.loads(pathlib.Path(p).read_text(encoding='utf-8-sig'))
MODEL=digest(MODEL_FILES); PARAM={'backend':'faster_whisper','device':'cpu','compute_type':'int8','cpu_threads':2,'beam_size':5,'faster_whisper':version('faster-whisper'),'ctranslate2':version('ctranslate2')}
def verify_sources():
 return blob(D/'legendas.py')==SOURCE and blob(D/'PORTABLE-CONTRACT.json')==CONTRACT and all((M/k).is_file() and sha(M/k)==v for k,v in MODEL_FILES.items())
def read_wav(p):
 with wave.open(str(p),'rb') as f:
  n,r,c,w=f.getnframes(),f.getframerate(),f.getnchannels(),f.getsampwidth()
 return {'frames':n,'rate':r,'channels':c,'sample_bytes':w,'duration':n/r}
def words(s):return re.findall(r'\w+',''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c)))
def edits(a,b):
 row=list(range(len(b)+1))
 for i,x in enumerate(a,1):
  nxt=[i]
  for j,y in enumerate(b,1):nxt.append(min(nxt[-1]+1,row[j]+1,row[j-1]+int(x!=y)))
  row=nxt
 return row[-1]
def srt_clock(t):
 # Native truncation semantics; independent format oracle.
 h=int(t//3600); m=int(t%3600//60); s=int(t%60); ms=int((t-int(t))*1000)
 return '%02d:%02d:%02d,%03d'%(h,m,s,ms)
def oracle(seg,srt,fixture,duration):
 valid=type(seg) is list and bool(seg) and all(type(s)==dict and set(s)=={'inicio','fim','texto'} and type(s['texto']) is str and bool(s['texto'].strip()) and 0<=s['inicio']<s['fim']<=duration+1e-6 for s in seg)
 bounds=valid and all(seg[i]['fim']<=seg[i+1]['inicio'] for i in range(len(seg)-1))
 expected='\n'.join('\n'.join([str(i+1),srt_clock(s['inicio'])+' --> '+srt_clock(s['fim']),s['texto'],'']) for i,s in enumerate(seg))
 hits=edits(words(fixture['text']),words(' '.join(s['texto'] for s in seg)))
 count=len(words(fixture['text']))
 return {'timestamps':bool(bounds),'srt_exact':srt==expected,'errors':hits,'words':count,'wer':hits/count,'verified':bool(bounds and srt==expected and hits/count<=.25)}
# Real constructor. No network fallback, model cannot download, CPU only.
REAL=native.WhisperModel; INFER=[]; BLOCKED=[]
assert native._BACKEND=='faster_whisper' and native.backend_disponivel()
def checked(path,*a,**k):
 assert pathlib.Path(path).resolve()==M.resolve() and k.get('compute_type')=='int8'
 obj=REAL(path,*a,device='cpu',cpu_threads=2,num_workers=1,local_files_only=True,**k)
 assert str(obj.model.device)=='cpu'; INFER.append({'device':str(obj.model.device),'compute_type':str(obj.model.compute_type)})
 return obj
native.WhisperModel=checked
def audit(event,args):
 if event.startswith('socket.') or event in ('subprocess.Popen','os.system'):
  BLOCKED.append(event);raise PermissionError('offline synthetic QA: '+event)
sys.addaudithook(audit)
def clamp_segments(raw,duration):
 if not isinstance(duration,(int,float)) or not math.isfinite(duration) or duration<=0 or not isinstance(raw,list):raise ValueError('invalid duration/segments')
 result=[]; corrections=[]; previous=0.
 for i,s in enumerate(raw):
  if type(s)!=dict or set(s)!={'inicio','fim','texto'} or type(s['texto']) is not str or not s['texto'].strip():raise ValueError('invalid segment')
  start,end=s['inicio'],s['fim']
  if type(start) not in (int,float) or type(end) not in (int,float) or not math.isfinite(start) or not math.isfinite(end) or not 0<=start<duration or end<=start or start<previous:raise ValueError('invalid start/end/order')
  clipped=min(end,duration)
  if clipped<=start:raise ValueError('invalid clipped interval')
  if clipped!=end:corrections.append({'index':i,'raw_end':end,'corrected_end':clipped,'source_duration':duration,'reason':'physical_end_bound'})
  result.append({'inicio':start,'fim':clipped,'texto':s['texto']});previous=clipped
 return result,corrections
def run_native(f,goal,correct=True):
 p=D/'fixtures'/(f['id']+'.wav'); old=len(INFER)
 raw=native.transcrever(str(p),idioma=f['lang'],modelo=str(M)); raw_srt=native.segmentos_para_srt(raw) if goal=='transcribe_srt' else None
 correction_error=None
 if correct:
  try:seg,corrections=clamp_segments(raw,f['audio']['duration'])
  except ValueError as e:seg=[];corrections=[];correction_error=str(e)
 else:seg=raw;corrections=[]
 srt=native.segmentos_para_srt(seg) if goal=='transcribe_srt' else None
 check=oracle(seg,srt if srt is not None else '\n'.join('\n'.join([str(i+1),srt_clock(s['inicio'])+' --> '+srt_clock(s['fim']),s['texto'],'']) for i,s in enumerate(seg)),f,f['audio']['duration'])
 assert len(INFER)==old+1
 return {'raw_segments':raw,'raw_srt':raw_srt,'segments':seg,'srt':srt,'corrections':corrections,'correction_error':correction_error,'oracle':check,'trace':['transcribe']+(['bound_timestamps'] if correct else [])+(['srt'] if goal=='transcribe_srt' else [])}
def load_factory(name,rel,aliases=None):
 old={k:sys.modules.get(k) for k in (aliases or {})}
 try:
  sys.modules.update(aliases or {})
  spec=importlib.util.spec_from_file_location('grava_'+name,F/rel); m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m);return m
 finally:
  for k,v in old.items():
   if v is None:sys.modules.pop(k,None)
   else:sys.modules[k]=v
class Factory:
 def __init__(self,db):
  self.pins=read(F/'manifest.json');self.revision=digest(self.pins);self.db=db
  for f in self.pins:
   p=(F/f['dest']).resolve();assert p.is_relative_to(F.resolve()) and sha(p)==f['sha256'] and blob(p)==f['blob']
  mrc=load_factory('mrc','receita/mrc.py');fab=load_factory('fab','receita/fabrica.py',{'mrc':mrc})
  self.v31=load_factory('v31','receita/receitas_v31.py',{'fabrica':fab});self.v32=load_factory('v32','receita/receitas_v32.py',{'fabrica':fab,'receitas_v31':self.v31})
  self.formula=load_factory('formula','formula/engine.py');self.rules=load_factory('rules','regras/mre.py');self.meta=load_factory('meta','meta/evolucao.py');self.meta.setup(db);self.form=self.formula.compile_expr('frames/rate',['frames','rate'])
 def stage(self,f,fn,r):return {'factory':f,'operation':fn,'result':r,'revision':self.revision}
 def policy(self,facts,action):
  R=self.rules;req=tuple((k,True) for k in sorted(facts));rule=R.Regra('grava-'+action,(req,),f'permitir:{action}',1,'validado');m=R.MotorRegras();m.autorizar(rule)
  obs=[R.Observacao(k,v,'typed-grava-local') for k,xs in facts.items() for v in xs]
  dec=m.decidir([rule],obs,action); vals={k:R.valor_fato(obs,k).value for k in facts}
  return {'decision':dec,'facts':vals,'approved':dec=='permitido' and all(v=='verdadeiro' for v in vals.values()),'ruleSha':rule.assinatura()}
 def plan(self,r,f):
  steps=[{'id':'transcribe','deps':[],'kind':'transcribe'},{'id':'bound_timestamps','deps':['transcribe'],'kind':'bound_timestamps'}]+([{'id':'srt','deps':['bound_timestamps'],'kind':'srt'}] if r['goal']=='transcribe_srt' else [])
  key=digest([self.revision,SOURCE,MODEL,CONTRACT,PARAM,r,steps]); select=self.meta.choose_recipe(limited=True); selected=select['escolhida'];valid=self.meta.validate(selected['passos']);assert valid[0]
  stages=[self.stage('metacognition','choose_recipe+validate',{'selected':selected,'valid':list(valid),'scope':select['escopo']})];per={}
  for step in steps:
   rule=self.policy({'source':[True],'model':[True],'fixture':[True],'local_only':[True],'goal':[True]},'before_native')
   assert rule['approved']
   if step['kind'] in ('transcribe','bound_timestamps'):
    a=f['audio'];calc=self.form([[a['frames'],a['rate']]]);metrics=self.formula.metrics(calc,np.array([a['duration']]),atol=1e-9,rtol=0)
    form={'skipped':False,'expr':'frames/rate','actual':float(calc[0]),'expected':a['duration'],'metrics':metrics,'approved':metrics['acerto']==1 and metrics['invalidos']==0};assert form['approved']
   else:form={'skipped':True,'reason':'formatting not scalar formula'}
   per[step['id']]=[self.stage('rules','MotorRegras.decidir+valor_fato',rule),self.stage('formulas','skip' if form['skipped'] else 'compile_expr+metrics',form)]
  g=self.v32.grafo_receita({'nos':[s['id'] for s in steps],'arestas':[[a,s['id']] for s in steps for a in s['deps']]})
  stages.append(self.stage('recipes','grafo_receita',g))
  return {'key':key,'revision':self.revision,'stages':stages,'perStep':per,'order':g['ordem'],'steps':steps}
 def final(self,p,result):
  conform=self.v31.conformidade({'variantes':[p['order']],'observado':result['trace']})
  pol=self.policy({'native_verified':[result['oracle']['verified'] and result['correction_error'] is None],'trace':[conform['conforme']],'source_current':[True],'offline':[not BLOCKED]},'graph_evidence')
  met=self.meta.validate(p['stages'][0]['result']['selected']['passos'])
  approved=pol['approved'] and met[0] and p['revision']==self.revision
  return {'revision':self.revision,'preflightKey':p['key'],'approved':bool(approved),'resultDigest':digest(result),'stages':[self.stage('recipes','conformidade',conform),self.stage('rules','MotorRegras.decidir',pol),self.stage('metacognition','validate',list(met))]}
class Adapter:
 def __init__(self,path,manifest):
  self.fixtures={f['id']:f for f in manifest};self.db=sqlite3.connect(path)
  self.db.executescript("PRAGMA journal_mode=WAL;PRAGMA synchronous=FULL;CREATE TABLE IF NOT EXISTS plans(key TEXT PRIMARY KEY,route TEXT UNIQUE,body TEXT,body_sha TEXT);CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,state TEXT,key TEXT);CREATE TABLE IF NOT EXISTS receipts(id INTEGER PRIMARY KEY,key TEXT,category TEXT,body TEXT,sha TEXT);CREATE TABLE IF NOT EXISTS graph(key TEXT PRIMARY KEY,x REAL,y REAL,z REAL,weight REAL,receipt INTEGER);CREATE TABLE IF NOT EXISTS cache(route TEXT PRIMARY KEY,receipt INTEGER,result_sha TEXT);CREATE TABLE IF NOT EXISTS audit(key TEXT PRIMARY KEY,body TEXT);CREATE TABLE IF NOT EXISTS edges(src TEXT,dst TEXT,kind TEXT,PRIMARY KEY(src,dst,kind));")
  self.factory=Factory(self.db);self.db.execute("UPDATE jobs SET state='interrupted' WHERE state='queued'");self.db.commit()
 def req(self,f,goal='transcribe_srt'):
  return {'fixture':f['id'],'part':f['part'],'input_sha':f['sha256'],'lang':f['lang'],'goal':goal,'source':SOURCE,'model':MODEL,'contract':CONTRACT,'param':PARAM}
 def admission(self,r):
  if type(r)!=dict or set(r)!={'fixture','part','input_sha','lang','goal','source','model','contract','param'}:return None
  if type(r['fixture']) is not str:return None
  f=self.fixtures.get(r['fixture'])
  if not f or r!=self.req(f,r['goal']) or r['goal'] not in ('transcribe','transcribe_srt'):return None
  p=D/'fixtures'/(f['id']+'.wav')
  if not p.is_file() or sha(p)!=f['sha256'] or read_wav(p)!=f['audio'] or not verify_sources():return None
  return f
 def route(self,r):return digest([self.factory.revision,SOURCE,MODEL,CONTRACT,PARAM,r])
 def plan_key(self,r,p):return digest([self.factory.revision,SOURCE,MODEL,CONTRACT,PARAM,r,p['steps']])
 def reject(self,why,r):
  pol=self.factory.policy({'typed':[False],'local_only':[True]},'reject');assert not pol['approved'];k=digest([why,repr(r)])
  self.db.execute('INSERT OR IGNORE INTO audit VALUES(?,?)',(k,canon({'reason':why,'rule':pol})));self.db.commit();return {'ok':False,'reason':why,'native_calls':0}
 def run(self,r,mode='fresh'):
  f=self.admission(r)
  if not f or mode not in ('fresh','exact_cache'):return self.reject('typed_or_pin',r)
  route=self.route(r);row=self.db.execute('SELECT key,body,body_sha FROM plans WHERE route=?',(route,)).fetchone();hit=bool(row)
  if row:
   p=json.loads(row[1])
   if digest(p)!=row[2] or p['key']!=row[0] or p['key']!=self.plan_key(r,p):return self.reject('tampered_plan',r)
  else:
   if mode=='exact_cache':return self.reject('no_exact_cache',r)
   p=self.factory.plan(r,f);self.db.execute('INSERT INTO plans VALUES(?,?,?,?)',(p['key'],route,canon(p),digest(p)));self.db.commit()
  if mode=='exact_cache':
   if f['part']!='train':return self.reject('holdout_not_cache',r)
   rec=self.db.execute('SELECT c.receipt,c.result_sha,r.body,r.sha FROM cache c JOIN receipts r ON c.receipt=r.id WHERE c.route=? AND r.category=? AND r.key=?',(route,'positive',p['key'])).fetchone()
   if not rec:return self.reject('no_exact_cache',r)
   body=json.loads(rec[2]);result=body['result']
   if digest(body)!=rec[3] or digest(result)!=rec[1] or body['final']['resultDigest']!=rec[1] or not body['final']['approved'] or not oracle(result['segments'],result['srt'] if result['srt'] is not None else '\n'.join('\n'.join([str(i+1),srt_clock(s['inicio'])+' --> '+srt_clock(s['fim']),s['texto'],'']) for i,s in enumerate(result['segments'])),f,f['audio']['duration'])['verified']:return self.reject('tampered_cache',r)
   return {'ok':True,'result':result,'native_calls':0,'cache':True,'plan_hit':True,'receipt_id':rec[0]}
  jid=self.db.execute("INSERT INTO jobs(state,key) VALUES('queued',?)",(p['key'],)).lastrowid;self.db.commit()
  before=len(INFER);result=run_native(f,r['goal']);final=self.factory.final(p,result)
  cat='holdout' if f['part']=='holdout' else ('positive' if final['approved'] else 'negative')
  body={'key':p['key'],'result':result,'final':final,'category':cat,'native_calls':len(INFER)-before}
  self.db.execute('INSERT INTO receipts VALUES(?,?,?,?,?)',(jid,p['key'],cat,canon(body),digest(body)))
  self.db.execute("UPDATE jobs SET state=? WHERE id=?",('verified' if final['approved'] else 'failed',jid))
  if cat=='positive':
   k=digest([p['key'],final['resultDigest']]);a=f['audio']; coords=(a['duration'],float(len(result['segments'])),float(result['oracle']['words']))
   added=self.db.execute('INSERT OR IGNORE INTO graph VALUES(?,?,?,?,?,?)',(k,*coords,1.0,jid)).rowcount
   if added:
    others=self.db.execute('SELECT key FROM graph WHERE key<>? AND y=?',(k,coords[1])).fetchall()
    for other, in others:self.db.execute('INSERT OR IGNORE INTO edges VALUES(?,?,?)',(other,k,'same_segment_count'))
    support=self.db.execute('SELECT count(*) FROM graph WHERE y=?',(coords[1],)).fetchone()[0]
    self.db.execute('UPDATE graph SET weight=? WHERE y=?',(float(support),coords[1]))
    self.factory.meta.assertion(self.db,k,'grava_native_receipt',True,time.time(),None,final['resultDigest'])
   self.db.execute('INSERT OR IGNORE INTO cache VALUES(?,?,?)',(route,jid,final['resultDigest']))
  elif cat=='negative':self.factory.meta.reflect(self.db,'receita','grava-r461',{'reason':'oracle_failed','receipt':jid})
  self.db.commit()
  return {'ok':final['approved'],'result':result,'native_calls':len(INFER)-before,'cache':False,'plan_hit':hit,'receipt_id':jid,'final':final}
 def status(self):
  return {'plans':self.db.execute('SELECT count(*) FROM plans').fetchone()[0],'graph':self.db.execute('SELECT count(*) FROM graph').fetchone()[0],'edges':self.db.execute('SELECT count(*) FROM edges').fetchone()[0],'receipts':dict(self.db.execute('SELECT category,count(*) FROM receipts GROUP BY category')),'cache':self.db.execute('SELECT count(*) FROM cache').fetchone()[0],'interrupted':self.db.execute("SELECT count(*) FROM jobs WHERE state='interrupted'").fetchone()[0]}
 def shortlist(self,x,y,z):
  rows=self.db.execute('SELECT key,x,y,z,weight FROM graph').fetchall()
  return sorted([{'key':k,'score':w/(1+math.sqrt((x-a)**2+(y-b)**2+(z-c)**2))} for k,a,b,c,w in rows],key=lambda r:(-r['score'],r['key']))[:5]
 def close(self):self.db.close()
