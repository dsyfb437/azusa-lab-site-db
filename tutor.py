"""检查在当前 Codespace 中运行。远程只发送阶段编号。"""
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
from grade import STEPS, run

ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".local" / "progress"
SYNC = STATE.with_name("sync")
SIZES = [3,4,4,4,4]
NAMES = [name for name,_ in STEPS] + ["完成"]
def lesson(stage, for_issue=False):
    text=(ROOT / "steps" / f"{stage}.md").read_text(encoding="utf-8").strip()
    if for_issue:
        return text
    text="\n\n".join(part for part in text.split("\n\n") if "{{repo}}" not in part)
    return re.sub(r"</?(?:summary|details)>", "", text)

def hint(stage):
    guide=ROOT/"hints"/f"{stage}.md"
    return guide.read_text(encoding="utf-8").strip() if guide.exists() else lesson(stage)

def stored():
    try:
        return min(5,max(0,int(STATE.read_text())))
    except (ValueError,OSError):
        return 0

def notify(stage):
    repo = os.getenv("GITHUB_REPOSITORY","")
    if not repo or not os.getenv("CODESPACES"):
        return False
    event={"event_type":"site-db-progress","client_payload":{"stage":stage}}
    try:
        p=subprocess.run(["gh","api","repos/"+repo+"/dispatches","--method","POST","--input","-"],
                         text=True,input=json.dumps(event),capture_output=True,timeout=12)
        return p.returncode==0
    except (OSError,subprocess.TimeoutExpired):
        return False

def check(watch=False, automatic=False):
    if run("front","true") is None or run("back","true") is None:
        if not watch: print("服务还没准备好。如果正在安装或重启，稍后再试。否则在仓库终端运行 ./lab up。")
        return 2
    # 每次从头复查，避免上一步回退后仍显示满分。
    for i,(title,tests) in enumerate(STEPS):
        rows=list(tests())
        assert len(rows)==SIZES[i]
        if not all(ok for ok,_ in rows):
            stage=i
            break
    else:
        stage=5
    old=stored()
    if not watch or old!=stage:
        if stage==5:
            print("✓ 19/19")
        else:
            print(f"{NAMES[stage]}  {sum(ok for ok,_ in rows)}/{len(rows)}")
            for ok,label in rows:
                print(" ✓" if ok else " ·",label)
            print("需要提示时运行 ./lab hint")
    if old!=stage and (not automatic or stage>old):
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(str(stage))
        print("\n"+lesson(stage),flush=True)
        if not automatic and SYNC.exists() and not notify(stage):
            print("本地进度已保存。Issue 同步未成功，请确认副本权限后运行 ./lab sync。")
    return 0 if stage==5 else 1

def apply_bind_address():
    # Only restart on a saved change to the lab address. Never rewrite student files.
    path="/etc/mysql/mysql.conf.d/mysqld.cnf"
    value=run("back",r"sed -nE 's/^[[:space:]]*bind-address[[:space:]]*=[[:space:]]*([0-9.]+).*/\1/p' "+path)
    if value!="10.52.7.20":
        return False
    # Saving in nano and exiting are separate actions. Don't kill a student's editor.
    if run("back","pgrep -x nano") is not None:
        return False
    active=run("back","ss -H -lnt 'sport = :3306'")
    if not active or "127.0.0.1:3306" not in active:
        return False
    if run("back","mysqld --validate-config --user=mysql --mysqlx=0 --secure-file-priv=NULL") is None:
        return False
    signal=STATE.with_name("restarting")
    signal.touch()
    try:
        subprocess.run(["docker","compose","restart","back"],timeout=45,check=True)
    except (subprocess.SubprocessError,OSError):
        print("重启失败，请检查 MySQL 配置。")
    finally:
        signal.unlink(missing_ok=True)
    return True

def tick():
    # The first task must not be solved by the grader's own ping.
    if stored()==0 and run("front","test -e /tmp/lab-ping-ok") is None:
        return False
    if stored()==1 and apply_bind_address():
        return False
    rc=check(watch=True,automatic=True)
    stage=stored()
    sent=STATE.with_name("sent")
    try:
        last=int(sent.read_text())
    except (ValueError,OSError):
        last=0
    if stage>last:
        if not notify(stage):
            print("暂时无法同步，下一轮重试。")
            return False
        sent.write_text(str(stage))
    return rc==0

def main(op):
    STATE.parent.mkdir(exist_ok=True)
    if op=="auto":
        while not tick(): time.sleep(8)
    elif op=="lesson":
        print(lesson(stored()))
    elif op=="hint":
        print(hint(stored()))
    elif op=="bot-off":
        SYNC.unlink(missing_ok=True)
        print("已关闭自动同步，仍可在终端验收。")
    elif op in ("sync","bot-on"):
        if not notify(stored()):
            print("同步失败。请确认你在自己的仓库副本中打开了 Codespace。也可以继续在终端做实验。")
            return 2
        if op=="bot-on":
            SYNC.touch()
        print("已发送进度，稍后可以在仓库的 Issue 里查看。")
    elif op in ("watch","start"):
        if op=="start" and os.getenv("CODESPACES") and os.getenv("GITHUB_REPOSITORY"):
            SYNC.touch()
        print("我会每隔 15 秒检查一次。请在另一个终端操作，按 Ctrl+C 可以暂停检查。",flush=True)
        print(lesson(stored()),flush=True)
        if op=="start" and SYNC.exists() and stored() and not notify(stored()):
            print("暂时无法同步到 Issue，可以继续在终端做实验。",flush=True)
        pending=False
        try:
            while True:
                rc=check(watch=True)
                if rc==0: return 0
                if rc==2 and not pending:
                    print("暂时连不上实验主机，我会自动重试。如果服务已停止，在另一个仓库终端运行 ./lab up。",flush=True)
                if pending and rc==1: print("已恢复检查。",flush=True)
                pending=rc==2
                time.sleep(15)
        except KeyboardInterrupt:
            return 0
    else:
        return check()
    return 0

if __name__=="__main__":
    sys.exit(main(sys.argv[1]))
