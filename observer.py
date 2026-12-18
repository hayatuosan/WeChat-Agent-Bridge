import os,sys,json,time,sqlite3,hashlib,re,threading,msvcrt,datetime
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
import bridge as b
home=root.parent
def db():
 c=sqlite3.connect(root/'delivery.db',timeout=5,isolation_level=None)
 c.execute('create table if not exists q(k text primary key,kind text,msg text,due real,tries integer default 0)')
 c.execute('create table if not exists state(k text primary key,v text)')
 return c
def put(c,k,v):
 c.execute('insert or replace into state values(?,?)',(k,str(v)))
def get(c,k,v):
 return next(c.execute('select v from state where k=?',(k,)),(v,))[0]
def clean(t):
 t=re.sub(r'(?i)(bearer\s+|(?:api[_-]?key|password|passwd|secret|token|密码|口令)\s*["\x27]*\s*[:=：]\s*["\x27]*)([^\s"\x27,}]+)',r'\1[隐藏]',t)
 return re.sub(r'\b(?:sk-|gh[pousr]_)[a-zA-Z0-9_-]{16,}','[隐藏]',t)
def enqueue(app,sid,cwd,kind,text,key):
 if not text.strip() or not b.read('enabled'):return
 c=db()
 label=Path(cwd or '').name or '工作区'
 header=clean(f'{app} · {label[:54]} · {sid[-6:]} · {kind}\n')
 text=clean(text)
 with c:
  for i in range(0,len(text),740):
   k=hashlib.sha256(f'{app}|{sid}|{key}|{i}'.encode()).hexdigest()
   c.execute('insert or ignore into q(k,kind,msg,due) values(?,?,?,?)',(k,kind,header+text[i:i+740],time.time()))
 c.close()
def final(e):
 enqueue('Codex',e.get('thread-id',''),e.get('cwd',''),'回复',e['last-assistant-message'],e.get('turn-id') or e['last-assistant-message'])
def hook(e):
 if e.get('hook_event_name')!='PermissionRequest':return
 x=e.get('tool_input') or {}
 reason=x.get('justification') or e.get('reason') or ''
 if not isinstance(reason,str):reason=''
 cmd=x.get('command','')
 action=re.match(r'[\w./:\\-]+',str(cmd).strip())
 text='申请使用 '+str(e.get('tool_name','工具'))+(' · '+action.group()[:70] if action else '')+'\n'+reason[:350]+'\n请在 Codex 中核对并审批。'
 enqueue('Codex',e.get('session_id',''),e.get('cwd',''),'权限申请',text,e.get('tool_use_id') or os.urandom(10).hex())
def codex(c,start):
 for p in (home/'sessions').glob('*/*/*/rollout-*.jsonl'):
  st=p.stat()
  if st.st_mtime<start:continue
  pos=int(get(c,str(p),0))
  if pos==st.st_size:continue
  with p.open('rb') as f:
   meta=json.loads(f.readline())['payload']
   sid=meta.get('id') or meta['session_id']
   cwd=meta.get('cwd','')
   if isinstance(meta.get('source'),dict) and 'subagent' in meta['source']:continue
   if pos and pos<=st.st_size:f.seek(pos)
   while True:
    line=f.readline()
    if not line.endswith(b'\n'):break
    obj=json.loads(line)
    if datetime.datetime.fromisoformat(obj['timestamp']).timestamp()>=start:
     x=obj['payload']
     if obj['type']=='response_item' and x.get('role')=='assistant' and x.get('type')=='message' and x.get('phase')=='commentary':
      txt='\n'.join(a.get('text','') for a in x['content'] if a.get('type')=='output_text')
      enqueue('Codex',sid,cwd,'进度',txt,x.get('id') or str(f.tell()))
     if obj['type']=='event_msg' and x.get('type')=='task_complete' and x.get('last_agent_message'):
      final({'thread-id':sid,'cwd':cwd,'turn-id':x.get('turn_id'),'last-assistant-message':x['last_agent_message']})
    pos=f.tell()
   put(c,str(p),pos)
def opencode(c,start):
 path=Path.home()/'.local/share/opencode/opencode.db'
 if not path.exists():return
 a=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1)
 try:
  since=int(get(c,'opentime',int(start*1000)))
  now=int(time.time()*1000)
  tables={r[0] for r in a.execute("select name from sqlite_master where type='table'")}
  if {'session_v2','session_message','session_part'}<=tables:
   for sid,cwd,data,key in a.execute("""select sp.session_id,s.directory,sp.data,sp.message_id||':'||sp.ordinal from session_part sp join session_v2 s on s.id=sp.session_id join session_message sm on sm.id=sp.message_id where sp.time_updated>=? and sp.type='text' and sm.type='assistant' and s.parent_id is null and json_extract(sm.data,'$.time.completed') is not null and coalesce(json_extract(sm.data,'$.finish'),'')!='tool-calls' order by sp.time_updated""",(since,)):
    x=json.loads(data);text=x.get('text','')
    if isinstance(text,str) and text.strip():enqueue('OpenCode',sid,cwd,'回复',text,key)
  if {'part','message','session'}<=tables:
   for pid,sid,cwd,data in a.execute("""select p.id,p.session_id,s.directory,p.data from part p join session s on s.id=p.session_id join message m on m.id=p.message_id where p.time_updated>=? and json_extract(p.data,'$.type')='text' and json_extract(m.data,'$.role')='assistant' and s.parent_id is null""",(since,)):
    x=json.loads(data)
    if (x.get('time') or {}).get('end') and not x.get('ignored') and not x.get('synthetic'):
     enqueue('OpenCode',sid,cwd,'回复',x.get('text',''),pid)
  put(c,'opentime',max(since,now-5000))
 finally:a.close()
def refresh():
 import approval
 approval.receive()
def send():
 c=db()
 while True:
  try:
   if not b.read('enabled'):time.sleep(3);continue
   r=c.execute("select k,kind,msg,tries from q where msg is not null and due<=? order by (kind='权限申请') desc,rowid limit 1",(time.time(),)).fetchone()
   if not r:time.sleep(1);continue
   k,kind,msg,n=r
   try:
    b.send(b.read('account.json'),msg)
   except Exception as err:
    c.execute('update q set tries=tries+1,due=? where k=?',(time.time()+min(300,5*2**min(n,6)),k))
    b.save('status.json',dict(time=time.time(),result=type(err).__name__,kind=kind))
    time.sleep(3);continue
   c.execute('update q set msg=NULL,due=? where k=?',(time.time(),k))
   b.save('status.json',dict(time=time.time(),result='API accepted',kind=kind))
   time.sleep(1)
  except Exception:time.sleep(3)
def watch():
 lock=open(root/'observer.lock','a+b')
 try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
 except OSError:return
 c=db()
 start=float(get(c,'start',time.time()))
 put(c,'start',start)
 import opencode_v2
 if b.read("v2-enabled"):threading.Thread(target=opencode_v2.watch,daemon=True).start()
 threading.Thread(target=refresh,daemon=True).start()
 threading.Thread(target=send,daemon=True).start()
 while True:
  status={'pid':os.getpid(),'time':time.time()}
  for fn in [codex,opencode]:
   try:
    if b.read('enabled'):fn(c,start)
    else:start=time.time();put(c,'start',start);put(c,'opentime',int(start*1000))
    status[fn.__name__]='ok'
   except Exception as ex:status[fn.__name__]=type(ex).__name__
  try:
   status['pending']=c.execute('select count(*) from q where msg is not null').fetchone()[0]
   b.save('observer.json',status)
  except OSError:pass
  time.sleep(3)
if __name__=='__main__':
 if sys.argv[1:] == ['hook']:hook(json.load(sys.stdin.buffer))
 elif sys.argv[1:]==['open']:
  x=json.load(sys.stdin.buffer)
  q=x.get('question')
  enqueue('OpenCode',x.get('sid') or '',x.get('directory'),'提问' if q else '权限申请',q or ('申请使用 '+str(x.get('tool') or '工具')+'，请在 OpenCode 中核对并审批。'),x.get('id') or os.urandom(10).hex())
 elif sys.argv[1:]==['watch']:watch()



