import approval as a, tempfile, pathlib,json,time,sys,io,hashlib
from unittest.mock import patch
user={'user':'bound','token':'fake'}
e={'hook_event_name':'PermissionRequest','tool_name':'Bash','tool_input':{'command':'Get-Date'},'session_id':'temp','cwd':'test'}
def msg(code,op='同意',sender='bound'):
 return dict(from_user_id=sender,context_token='x',item_list=[dict(type=1,text_item=dict(text=op+' '+code))])
with tempfile.TemporaryDirectory() as d:
 a.ROOT=pathlib.Path(d)
 a.b.read=lambda f:{'enabled':True,'account.json':user,'observer.json':{'time':time.time()}}[f]
 a.alert=lambda x:None
 a.obs.enqueue=lambda *args:None
 a.b.save=lambda *args:None
 c=a.db()
 def send(account,text):
  code=text.splitlines()[0][-8:]
  a.inbound(c,user,msg(code,sender='other'))
  a.inbound(c,user,msg('FFFFFFFF' if code!='FFFFFFFF' else '00000000'))
  assert c.execute("select phase from req where code=?",(code,)).fetchone()[0]=='pending'
  a.inbound(c,user,msg(code,op))
  a.inbound(c,user,msg(code,'拒绝' if op=='同意' else '同意'))
 a.b.send=send
 for op,decision in [('同意','allow'),('拒绝','deny')]:
  assert a.ask(e,'Codex',2)[0]==decision
  event=dict(directory='demo',tool='bash',sid='abcd',id=decision,input={'patterns':['dir']})
  assert a.ask(event,'OpenCode',2)[0]==decision
  assert a.ask(event,'OpenCode',2) is None
 a.b.send=lambda *args:None
 assert a.ask(e,'Codex',.1) is None
 assert not a.show(dict(e,tool_input={'command':'X'*900}),'Codex')
 assert not a.show(dict(e,tool_input={'command':'password=example'}),'Codex')
 a.inbound(c,user,msg('','暂停审批'))
 assert not a.active()
 a.inbound(c,user,msg('','恢复审批'))
 assert a.active()
 print('PASS allow deny timeout replay wrong-user wrong-code duplicate redaction length pause resume')

 c.close();import gc;gc.collect()
