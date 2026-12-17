"""检查在当前 Codespace 中运行。远程只发送阶段编号。"""
import json
import os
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
HINTS = [
    "用两个终端分别进入 front 和 back。在 ip -br -4 addr 中找 10.52.7 开头的地址。先记录，再 ping。",
    "先看 ss -lnt。再对照 iptables -S INPUT 中的来源、目的端口与默认策略。两条路径都不通时，先检查允许的那条。保存规则后再验收。",
    "在后端核对 CURRENT_USER() 和 SHOW GRANTS。注意客户端 -h 的值与账户 @ 后面的地址各由谁使用。错误 1044 表示已经完成登录。",
    "apache2ctl -S 能发现站点是否已启用。URL 不变而 Host 改变时，哪份页面出现？再查前端的入站策略及保存状态。",
    "先核对 DocumentRoot 和首页顺序。如果安装器不能创建配置，请看权限提示。确认发的是文章、已经发布且标题完全一致。不要打印配置文件。",
    "修改文章后再查看 post_type 和 post_parent。一次发布产生几行，哪些才是公开文章？"
]

def lesson(stage, for_issue=False):
    text=(ROOT / "steps" / f"{stage}.md").read_text(encoding="utf-8").strip()
    if for_issue: return text
    if stage==0:
        text=text.replace("[打开这个仓库的 Codespace](https://github.com/codespaces/new/{{repo}})。首次启动需要几分钟。等环境准备好后，", "")
    return text.replace("回复 `提示`","在外层终端运行 `./lab hint`").replace("我会在这里发下一步","这里会显示下一步")

def hint(stage):
    guide=ROOT/"hints"/f"{stage}.md"
    return HINTS[stage]+("\n\n"+guide.read_text(encoding="utf-8") if guide.exists() else "")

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

def check(watch=False):
    if run("front","true") is None or run("back","true") is None:
        print("服务尚未就绪。在外层终端运行 ./lab up")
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
    if old!=stage:
        STATE.parent.mkdir(exist_ok=True)
        STATE.write_text(str(stage))
        print("\n"+lesson(stage),flush=True)
        if SYNC.exists() and not notify(stage):
            print("本地进度已保存。Issue 同步未成功，请确认副本权限后运行 ./lab sync。")
    return 0 if stage==5 else 1

def main(op):
    STATE.parent.mkdir(exist_ok=True)
    if op=="lesson":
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
        try:
            while True:
                rc=check(watch=True)
                if rc!=1: return rc
                time.sleep(15)
        except KeyboardInterrupt:
            return 0
    else:
        return check()
    return 0

if __name__=="__main__":
    sys.exit(main(sys.argv[1]))
