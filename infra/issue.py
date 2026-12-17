"""Issue 是进度记录。学生有仓库写权限，进度不能作为考试凭证。"""
import json, os, re, sys, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tutor import lesson, hint, NAMES

TITLE="Lab 01 · 站库分离"
BOT="github-actions[bot]"
URL="https://api.github.com/repos/"+os.environ["GITHUB_REPOSITORY"]+"/issues"
def api(path="",data=None):
    req=urllib.request.Request(URL+path,headers={
        "Authorization":"Bearer "+os.environ["GH_TOKEN"],
        "Content-Type":"application/json","User-Agent":"site-db-coach"
    },data=json.dumps(data).encode() if data is not None else None)
    with urllib.request.urlopen(req,timeout=20) as r:
        return json.load(r)

def panel(n):
    text=lesson(n,for_issue=True).replace("{{repo}}",os.environ["GITHUB_REPOSITORY"])
    return f"<!-- lab-stage:{n} -->\n"+text+("\n\n卡住时回复 `提示`，用 `/status` 查看进度。请勿在 Issue 中粘贴密码或配置文件。" if n==0 else "")

def authorized(issue):
    return issue["title"]==TITLE and issue["user"]["login"]==BOT and "pull_request" not in issue

def stage_of(body):
    m=re.search(r"<!-- lab-stage:([0-5]) -->",body)
    return int(m[1]) if m else None

def main():
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    mode=os.environ["GITHUB_EVENT_NAME"]
    if mode=="issue_comment":
        number=int(os.environ["LAB_ISSUE"])
        if number!=event["issue"]["number"]: return
        issue=api(f"/{number}")
        if not authorized(issue) or issue["state"]!="open": return
    else:
        issues=api("?state=open&per_page=100")
        issue=next((x for x in issues if authorized(x)),None)
        if issue is None:
            issue=api(data={"title":TITLE,"body":panel(0)})
        print(issue["html_url"])
        if mode in ("push","workflow_dispatch"): return
    path=f'/{issue["number"]}'
    stage=0
    for page in range((issue["comments"]+99)//100,0,-1):
        comments=api(path+f"/comments?per_page=100&page={page}")
        stages=[stage_of(x["body"]) for x in reversed(comments) if x["user"]["login"]==BOT]
        if any(s is not None for s in stages):
            stage=next(s for s in stages if s is not None)
            break
    if mode=="repository_dispatch":
        n=event["client_payload"].get("stage")
        if type(n) is not int or n not in range(6) or n==stage: return
        body=panel(n)
    else:
        cmd=event["comment"]["body"].strip()
        if cmd in ("提示","/hint"): body=hint(stage)
        elif cmd=="/status": body=f"当前进度 · {NAMES[stage]}。在 Codespaces 中运行 `./lab check` 复查，`./lab` 查看任务。"
        else: return
    print(api(path+"/comments",{"body":body})["html_url"])

if __name__=="__main__":
    main()
