import argparse, json, os, subprocess, sys
from pathlib import Path
import bridge as b

FILES = ['approval.py','bridge.py','observer.py','opencode_v2.py']
def setup(remove=False, approvals=False, v2=False):
    root=b.root
    root.mkdir(parents=True, exist_ok=True)
    hooks=b.home/'hooks.json'
    original=hooks.read_bytes() if hooks.exists() else b'{}'
    cfg=json.loads(original.decode('utf-8-sig'))
    events=cfg.setdefault('hooks',{})
    key='PermissionRequest'
    entries=events.get(key,[])
    exe=Path(sys.executable)
    command=f"{exe} -I {root/'approval.py'} codex"
    if any(ch in command.replace(' -I ','').removesuffix(' codex') for ch in ' &|;()$') and approvals:
        raise SystemExit('Use a Python path and CODEX_HOME without spaces or shell metacharacters for approvals.')
    definition={'hooks':[{'type':'command','command':command,'timeout':135}]}
    if remove:
        if not (root/'installed-by-bridge').exists(): raise SystemExit('No managed installation found.')
        b.save('enabled',False)
        if definition in entries:
            entries.remove(definition)
            b.write(hooks,json.dumps(cfg,ensure_ascii=False,indent=2).encode())
        if (root/'previous.json').exists(): b.install(True)
        return
    if approvals and entries and definition not in entries:
        raise SystemExit('An existing permission hook was found. Review it manually before enabling another hook.')
    if (root/'observer.py').exists() and not (root/'installed-by-bridge').exists():
        raise SystemExit('Existing installation detected. Back it up and review before migrating.')
    for name in FILES:
        b.write(root/name,Path(__file__).with_name(name).read_bytes())
    b.save('installed-by-bridge',True)
    b.save('v2-enabled',bool(v2))
    if not (root/'enabled').exists(): b.save('enabled',False)
    b.install()
    if approvals and definition not in entries:
        if hooks.exists():b.write(root/'hooks.before-install.bak',original)
        events.setdefault(key,[]).append(definition)
        b.write(hooks,json.dumps(cfg,ensure_ascii=False,indent=2).encode())
    print('Installed:',root)
    print('Review PermissionRequest in /hooks before using approvals.' if approvals else 'Notifications configured.')
if __name__=='__main__':
    if sys.platform!='win32' or sys.version_info<(3,11):raise SystemExit('Requires Windows and Python 3.11+')
    p=argparse.ArgumentParser()
    p.add_argument('--approvals',action='store_true')
    p.add_argument('--opencode-v2',action='store_true')
    p.add_argument('--remove',action='store_true')
    args=p.parse_args()
    setup(args.remove,args.approvals,args.opencode_v2)
