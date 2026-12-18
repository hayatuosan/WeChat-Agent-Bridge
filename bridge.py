"""Codex notify adapter using the iLink protocol documented by Howardzhangdqs/mcp-wechat-server."""
import base64, json, os, socket, secrets, shutil, subprocess, sys, tempfile, time, tomllib, urllib.request, urllib.parse
from pathlib import Path
home=Path(os.environ.get("CODEX_HOME") or Path.home()/".codex").resolve()
root=home/"wechat-notify"
config=home/"config.toml"
app=root/"bridge.py"
base="https://ilinkai.weixin.qq.com"
def write(p,data):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(data)
    os.replace(f.name,p)
def save(name,obj):
    write(root/name,json.dumps(obj,ensure_ascii=False).encode())
def read(name):
    return json.loads((root/name).read_bytes())
def install(remove=False):
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    src=config.read_bytes() if config.exists() else b""
    lines=src.decode("utf-8-sig").splitlines(True)
    current=tomllib.loads("".join(lines)).get("notify",[])
    ours=[sys.executable,str(app),"notify"]
    if remove and current!=ours: raise ValueError("notify 已变动，未修改")
    new=read("previous.json") if remove else ours
    if not remove:
        if current!=ours:
            if str(app) in current: raise ValueError("已有另一 Python 环境安装")
            save("previous.json",current)
        if app.resolve()!=Path(__file__).resolve(): write(app,Path(__file__).read_bytes())
    line="notify = "+json.dumps(new,ensure_ascii=False)+"\n" if new else ""
    if b"\r\n" in src: line=line.replace("\n","\r\n")
    if current:
        import re
        idx=next(i for i,l in enumerate(lines) if re.match(r"^\s*notify\s*=",l))
        lines[idx]=line
    else: lines.insert(0,line)
    out="".join(lines)
    if tomllib.loads(out).get("notify",[])!=new: raise ValueError("配置检查失败")
    if src and src!=out.encode(): write(root/("config-"+str(time.time_ns())+".bak"),src)
    if config.exists() and config.read_bytes()!=src: raise ValueError("配置已变更")
    write(config,out.encode())
    print("原通知已恢复" if remove else "已安装，未绑定或暂停时仅执行原通知")
def api(endpoint,account=None,body=None):
    host=(account or {}).get("host",base).rstrip("/")
    u=urllib.parse.urlsplit(host)
    if u.scheme!="https" or not (u.hostname or "").endswith(".weixin.qq.com") or u.username or u.path or u.query or u.fragment: raise ValueError("域名异常")
    headers={"iLink-App-ClientVersion":"1"}
    data=None
    if body is not None:
        data=json.dumps(dict(body,base_info={"channel_version":"1.0.0"}),ensure_ascii=False).encode()
        headers.update({"Content-Type":"application/json","AuthorizationType":"ilink_bot_token","Authorization":"Bearer "+account["token"],"X-WECHAT-UIN":base64.b64encode(str(secrets.randbits(32)).encode()).decode()})
    opener=urllib.request.build_opener(NoRedirect)
    with opener.open(urllib.request.Request(host+"/ilink/bot/"+endpoint,data,headers),timeout=38) as f:
        result=json.loads(f.read() or b"{}")
    for key in ("ret","errcode"):
        if result.get(key,0) not in (0,"0",None): raise RuntimeError("微信返回错误 "+str(result[key]))
    return result
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None
def login():
    qr=api("get_bot_qrcode?bot_type=3")
    url=qr["qrcode_img_content"]
    print("请使用本人微信扫码确认。绑定后本机所有使用此配置的 Codex 会话最终回复将发往该微信。")
    if shutil.which("qrencode"): subprocess.run(["qrencode","-t","ANSIUTF8"],input=url.encode(),check=True)
    elif shutil.which("node") and (mod:=Path(shutil.which("node")).parent/"node_modules/npm/node_modules/qrcode-terminal").is_dir():
        subprocess.run(["node","-e","require(process.argv[1]).generate(require('fs').readFileSync(0,'utf8'),{small:true})",str(mod)],input=url.encode(),check=True)
    else: print("请在本人微信中打开登录链接",url)
    for _ in range(150):
        try: r=api("get_qrcode_status?qrcode="+urllib.parse.quote(qr["qrcode"],safe=""))
        except TimeoutError: continue
        if r.get("status")=="confirmed":
            a=dict(host=r.get("baseurl") or base,token=r["bot_token"],user=r["ilink_user_id"],bot=r["ilink_bot_id"])
            if not all(a.values()): raise ValueError("登录信息不完整")
            save("pending.json",a)
            return bind()
        if r.get("status")=="expired": break
        time.sleep(1)
    raise ValueError("二维码已过期，请重新登录")
def bind():
    a=read("pending.json") if (root/"pending.json").exists() else read("account.json")
    code=secrets.token_hex(3)
    print("请向刚绑定的微信助手发送以下验证码",code,flush=True)
    end=time.time()+180
    while time.time()<end:
        try: r=api("getupdates",a,{"get_updates_buf":a.get("cursor","")})
        except TimeoutError: continue
        a["cursor"]=r.get("get_updates_buf","")
        for m in r.get("msgs") or []:
            if m.get("from_user_id")!=a["user"] or not m.get("context_token"): continue
            if any((i.get("text_item") or {}).get("text","").strip()==code for i in m.get("item_list",[])):
                a["context"]=m["context_token"]
                save("account.json",a)
                (root/"pending.json").unlink(missing_ok=True)
                save("enabled",True)
                print("已绑定，已开启转发。重启 Codex 后生效。")
                return
        time.sleep(1)
    raise ValueError("验证超时，可用 bind 再试")
def send(a,text):
    if not a.get("context") or not a.get("user"): raise ValueError("未验证")
    for i in range(0,len(text),900):
        msg={"from_user_id":"","to_user_id":a["user"],"client_id":"codex:"+secrets.token_hex(12),"message_type":2,"message_state":2,"context_token":a["context"],"item_list":[{"type":1,"text_item":{"text":"【"+socket.gethostname()+" · Codex】\n"+text[i:i+900]}}]}
        api("sendmessage",a,{"msg":msg})
def notify(raw):
    try:
        old=read("previous.json")
        if old: subprocess.Popen([*old,raw])
    except Exception as e: save("original-error",type(e).__name__)
    if not (root/"enabled").exists() or not read("enabled"): return
    evt=json.loads(raw)
    text=evt.get("last-assistant-message")
    if evt.get("type")!="agent-turn-complete" or not isinstance(text,str) or not text.strip(): return
    import observer
    observer.final(evt)
    return

if __name__=="__main__":
    cmd=sys.argv[1]
    try:
        if cmd=="notify": notify(sys.argv[2])
        elif cmd=="install": install()
        elif cmd=="remove": install(True);save("enabled",False)
        elif cmd=="login": login()
        elif cmd=="bind": bind()
        elif cmd=="pause": save("enabled",False)
        elif cmd=="resume": read("account.json");save("enabled",True)
        elif cmd=="logout":
            save("enabled",False)
            for name in ["pending.json","account.json"]: (root/name).unlink(missing_ok=True)
        else: raise ValueError("未知操作")
    except Exception as e:
        if cmd=="notify":
            save("status.json",{"time":time.time(),"result":type(e).__name__})
        else:
            print(type(e).__name__,str(e) if isinstance(e,(RuntimeError,ValueError,OSError)) else "运行失败")
            sys.exit(1)



