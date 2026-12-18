import opencode_v2 as v
p=dict(sessionID='ses_test',id='req_test',action='bash',resources=['pwd'])
calls=[]
def mock(path,body=None):
 if body is None:return {'data':p}
 calls.append((path,body))
 return True
v.req=mock;v.a.alert=lambda s:None;v.a.active=lambda:True
for choice in ['allow','deny','always',None]:
 v.a.ask=lambda *args:(choice,'TEST') if choice else None
 v.handle('demo',p)
assert calls==[('/api/session/ses_test/permission/req_test/reply',{'decision':x}) for x in ('once','reject')],calls
print('pass v2 single-use, reject, unknown, timeout')

