"""Issue 是进度记录。学生有仓库写权限，进度不能作为考试凭证。"""
import json, os, re, sys, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tutor import lesson, hint

TITLE="Lab 01 · 站库分离"
BOT="github-actions[bot]"
def api(path="",data=None,method=None):
    url="https://api.github.com/repos/"+os.environ["GITHUB_REPOSITORY"]+"/issues"
    req=urllib.request.Request(url+path,method=method,headers={
        "Authorization":"Bearer "+os.environ["GH_TOKEN"],
        "Content-Type":"application/json","User-Agent":"site-db-coach"
    },data=json.dumps(data).encode() if data is not None else None)
    with urllib.request.urlopen(req,timeout=20) as r:
        return json.load(r)

LABELS = ["认出两台主机", "只让网站连进来", "配置数据库账户", "让两个首页共存", "发文，再去数据库找它"]
HELP = ["ping 有回复却没等到下一步", "没有重连，或两个来源的结果不对",
        "分清 1044 和 1045，重设实验密码", "没看到 8080 或自己的首页",
        "安装失败，或发了文章还没通关"]

def panel(n):
    text=lesson(n,for_issue=True).replace("{{repo}}",os.environ["GITHUB_REPOSITORY"])
    head, body=text.split("\n",1)
    if n<5:
        head=f"## 第 {n+1}/5 步 · {head.removeprefix('## ')}"
        body+=f"\n\n<details>\n<summary>🛠️ 排查 · {HELP[n]}</summary>\n\n{hint(n)}\n\n</details>"
    return f"<!-- lab-stage:{n} -->\n{head}\n{body}"

def overview(n,links):
    title="🏆 已通关 · 5/5" if n==5 else f"第 {n+1}/5 步 · {LABELS[n]}"
    meter="🟩"*n+"⬜"*(5-n)
    if not n:
        return panel(0)
    # Keep the first lesson accessible even after replacing the Issue body.
    # Later lessons are permanent comments, so link to them rather than copying them.
    previous = " · ".join(f"[第 {i + 1} 步 {LABELS[i]}]({links[i]})"
                          for i in range(1, n) if i in links)
    return (f"{meter}　**[{title}]({links[n]})**\n\n"
            "<details>\n<summary>回看第 1 步 · 你的博客有两台服务器</summary>\n\n"
            + panel(0) + "\n\n</details>"
            + ("\n\n回看　" + previous if previous else ""))

def stage_of(body):
    m=re.match(r"<!-- lab-stage:([0-5]) -->",body or "")
    return int(m[1]) if m else None

def main():
    event=json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    mode=os.environ["GITHUB_EVENT_NAME"]
    issues=api("?state=open&per_page=100")
    issue=next((x for x in issues if x["title"]==TITLE and x["user"]["login"]==BOT and "pull_request" not in x),None)
    if issue is None:
        issue=api(data={"title":TITLE,"body":overview(0,{})})
    print(issue["html_url"])
    if mode=="push": return
    path=f'/{issue["number"]}'
    links={}
    for page in range(1,(issue["comments"]+99)//100+1):
        for item in api(path+f"/comments?per_page=100&page={page}"):
            n=stage_of(item["body"])
            if item["user"]["login"]==BOT and n and n not in links:
                links[n]=item["html_url"]
    current=max(links,default=0)
    if mode=="repository_dispatch":
        goal=event["client_payload"].get("stage")
        if type(goal) is not int or goal not in range(6): return
        # Backfill missed events if several steps finished while Actions was queued.
        for n in range(current+1,goal+1):
            links[n]=api(path+"/comments",{"body":panel(n)})["html_url"]
            current=n
    body=overview(current,links)
    if body!=issue["body"]:
        api(path,{"body":body},method="PATCH")

if __name__=="__main__":
    main()
