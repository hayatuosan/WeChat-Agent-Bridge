import urllib.request as u,urllib.parse as url,base64,json,time,threading,sqlite3,hashlib
from pathlib import Path
import approval as a
import bridge as b
class StopRedirect(u.HTTPRedirectHandler):
 def redirect_request(self,*args):return None
def req(path,body=None):
 password=json.loads((Path.home()/'.config/opencode/service.json').read_bytes())['password']
 auth='Basic '+base64.b64encode(('opencode:'+password).encode()).decode()
 request=u.Request('http://127.0.0.1:28894'+path,data=None if body is None else json.dumps(body).encode(),headers={'Authorization':auth,'Content-Type':'application/json'})
 with u.build_opener(u.ProxyHandler({}),StopRedirect).open(request,timeout=3) as r:
  if body is not None:return r.status==204
  return json.load(r)
def query(directory):return '?'+url.urlencode({'location[directory]':directory})
def handle(directory,p):
 try:
  sid=p['sessionID'];rid=p['id']
  route='/api/session/'+url.quote(sid,safe='')+'/permission/'+url.quote(rid,safe='')
  if req(route)['data']!=p:return
  event=dict(sid=sid,id=rid,directory=directory,tool=p['action'],input=dict(patterns=p['resources'],metadata=p.get('metadata'),message=p.get('message')))
  result=a.ask(event,'OpenCode')
  if not result:return
  choice,code=result
  if choice not in ('allow','deny') or not a.active():return
  if req(route)['data']!=p:
   a.alert(code+' 申请内容已变动，已停止处理。');return
  reply='once' if choice=='allow' else 'reject'
  if req(route+'/reply',{'decision':reply}):
   a.alert(code+' OpenCode 已确认'+('单次同意' if reply=='once' else '拒绝')+'。')
 except Exception as ex:
  b.save('opencode-error.json',dict(time=time.time(),error=type(ex).__name__))
  a.alert('OpenCode 请求已失效或未能确认，请在电脑上核对。')
def scan(seen):
 dirs=req('/api/debug/location')
 current=set()
 for d in dirs:
  directory=d['directory']
  res=req('/api/permission/request'+query(directory))
  if res['location']['directory']!=directory:continue
  for p in res['data']:
   key=(directory,p['sessionID'],p['id'])
   current.add(key)
   if key not in seen:
    threading.Thread(target=handle,args=(directory,p),daemon=True).start()
 return current,len(dirs)
def watch():
 seen=set()
 while True:
  try:
   if not a.active():time.sleep(4);continue
   seen,n=scan(seen)
   b.save('opencode-v2.json',dict(time=time.time(),locations=n,pending=len(seen),status='ok'))
   time.sleep(4)
  except Exception as e:
   b.save('opencode-v2.json',dict(time=time.time(),status=type(e).__name__))
   time.sleep(15)

