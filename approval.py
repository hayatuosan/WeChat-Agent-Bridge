import os,sys,sqlite3,time,json,re,secrets,hashlib,uuid,threading
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
import bridge as b
import observer as obs
def db():
 c=sqlite3.connect(ROOT/'approvals.db',timeout=3,isolation_level=None)
 c.execute('create table if not exists req(code text primary key, ref text unique, owner text, app text, created real, deadline real, phase text)')
 return c
def owner(a):
 return hashlib.sha256((a['user']+'|'+a['token']).encode()).hexdigest()
def active():
 return b.read('enabled') and not (ROOT/'paused').exists()
def alert(text):
 obs.enqueue('微信审批','本机','控制','状态',text,uuid.uuid4().hex)
def inbound(c,a,m):
 if not a.get('user') or m.get('from_user_id')!=a['user'] or not m.get('context_token') or m.get('group_id') or m.get('room_id'):return
 items=m.get('item_list') or []
 if len(items)!=1 or items[0].get('type')!=1:return
 text=(items[0].get('text_item') or {}).get('text','').strip()
 if text=='暂停审批':
  (ROOT/'paused').touch()
  c.execute("update req set phase='local' where phase in ('pending','allow','deny')")
  alert('已暂停远程审批。新请求交由电脑处理。回复「恢复审批」可恢复。')
  return
 if text=='恢复审批':
  (ROOT/'paused').unlink(missing_ok=True)
  alert('已恢复微信单次审批。')
  return
 match=re.fullmatch(r'(同意|拒绝)\s*([A-Fa-f0-9]{8})',text)
 if not match or not active():return
 op,code=match.groups()
 code=code.upper()
 changed=c.execute("update req set phase=? where code=? and owner=? and phase='pending' and deadline>?",('allow' if op=='同意' else 'deny',code,owner(a),time.time())).rowcount
 if not changed:alert('编号 '+code+' 无效、已处理或过期。未执行操作。')
def receive():
 c=db()
 while True:
  try:
   if not b.read('enabled'):time.sleep(3);continue
   a=b.read('account.json')
   result=b.api('getupdates',a,{'get_updates_buf':a.get('cursor','')})
   if a!=b.read('account.json') or not b.read('enabled'):continue
   msgs=[m for m in result.get('msgs') or [] if m.get('from_user_id')==a.get('user') and m.get('context_token') and not m.get('group_id') and not m.get('room_id')]
   if msgs:a['context']=msgs[-1]['context_token']
   a['cursor']=result.get('get_updates_buf',a.get('cursor',''))
   for m in msgs:inbound(c,a,m)
   b.save('account.json',a)
   if msgs:obs.db().execute('update q set due=0 where msg is not null')
   c.execute("update req set phase='expired' where deadline<=? and phase in ('pending','allow','deny')",(time.time(),))
   c.execute('delete from req where deadline<?',(time.time()-86400*7,))
   b.save('receiver.json',dict(time=time.time(),result='ok',bound_updates=len(msgs)))
   time.sleep(.5)
  except Exception as ex:
   b.save('receiver.json',dict(time=time.time(),result=type(ex).__name__))
   time.sleep(4)
def show(e,app):
 if app=='Codex':
  if e.get('hook_event_name')!='PermissionRequest':return
  tool=e.get('tool_name')
  x=e.get('tool_input')
  if not isinstance(x,dict) or not tool:return
  sid=e.get('session_id','')
  cwd=e.get('cwd','')
  ident=e.get('tool_use_id') or uuid.uuid4().hex
 else:
  tool=e.get('tool')
  x=e.get('input')
  sid=e.get('sid')
  cwd=e.get('directory')
  ident=e.get('id')
  if not (tool and sid and ident):return
 detail=json.dumps(x,ensure_ascii=False,separators=(',',':'))
 body=f'{app} · {sid[-8:]}\n工作目录 {cwd}\n工具 {tool}\n参数 {detail}'
 if (not x or not cwd or len(body)>640 or obs.clean(body)!=body or re.search(r'(?i)private key|authorization|cookie|passphrase|api[_-]?key|password|access_token|secret|密码|口令|[\u202a-\u202e\u2066-\u2069]',body) or (tool=='Bash' and not x.get('command')) or (app=='OpenCode' and not x.get('patterns'))):
  obs.enqueue(app,sid,cwd,'权限申请','请求参数过长、缺失或含敏感字段，请在电脑上核对。',ident);return
 return body,hashlib.sha256(json.dumps([app,sid,ident]).encode()).hexdigest()
def ask(e,app,ttl=120):
 if not active():return
 if time.time()-b.read('observer.json')['time']>20:return
 info=show(e,app)
 if not info:return
 body,ref=info
 c=db();code=secrets.token_hex(4).upper()
 a=b.read('account.json'); peer=owner(a)
 now=time.time();deadline=now+ttl;end=time.monotonic()+ttl
 if not c.execute("insert or ignore into req values(?,?,?,?,?,?,'pending')",(code,ref,peer,app,now,deadline)).rowcount:return
 try:
  msg=f'【单次权限申请】{code}\n{body}\n有效至 {time.strftime("%H:%M:%S",time.localtime(deadline))}\n回复「同意 {code}」或「拒绝 {code}」'
  b.send(a,msg)
  while time.monotonic()<end and time.time()<deadline:
   if not active():return
   row=c.execute('select phase from req where code=?',(code,)).fetchone()
   if not row or row[0] in ('expired','local'):return
   if row[0] in ('allow','deny'):
    if owner(b.read('account.json'))!=peer or not active():return
    if c.execute("update req set phase=? where code=? and phase=? and deadline>?",('returned-'+row[0],code,row[0],time.time())).rowcount:
     return row[0],code
    return
   time.sleep(.3)
 except Exception as ex:
  b.save('approval-error.json',dict(time=time.time(),error=type(ex).__name__))
  obs.enqueue(app,'本机','审批','权限申请','微信审批发送失败，已转回电脑处理。',ref);return
 finally:
  c.execute("update req set phase='local' where code=? and phase in ('pending','allow','deny')",(code,))
def main():
 e=json.load(sys.stdin.buffer)
 app={'codex':'Codex','open':'OpenCode'}[sys.argv[1]]
 result=ask(e,app)
 if not result:return
 decision,code=result
 if app=='Codex':
  print(json.dumps({'hookSpecificOutput':{'hookEventName':'PermissionRequest','decision':{'behavior':decision}}}),flush=True)
  alert(code+' 已向 Codex 返回单次'+('同意' if decision=='allow' else '拒绝')+'。')
 else:print(json.dumps({'response':'once' if decision=='allow' else 'reject','code':code}),flush=True)
if __name__=='__main__':
 b.save('hook-run.json',dict(time=time.time(),phase='start'))
 try:
  main()
  b.save('hook-run.json',dict(time=time.time(),phase='done'))
 except Exception as err:
  b.save('hook-run.json',dict(time=time.time(),phase=type(err).__name__))
  raise

