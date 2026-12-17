"""CIS 527 Lab 6 Task 6 容器版的自测。只连接这两台实验机和本机 HTTP 入口。"""
import http.client
import json
import re
import shlex
import subprocess

FE, BE = "10.52.7.10", "10.52.7.20"
HOST = "blog.localhost:8080"
MARK = "LAB01-OK"

def run(machine, cmd):
    try:
        r = subprocess.run(["docker","compose","exec","-T",machine,"bash","-c",cmd], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=12)
        return r.stdout.strip() if r.returncode == 0 else None
    except (subprocess.TimeoutExpired, UnicodeError):
        return None

def sql(query):
    return run("back", "mysql --protocol=socket -NB --raw -e " + shlex.quote(query))

def get_page(path, host=HOST):
    c = http.client.HTTPConnection("127.0.0.1", 8080, timeout=10)
    try:
        c.request("GET", path, headers={"Host": host, "Connection": "close"})
        res = c.getresponse()
        return res.status, res.read(2_000_000)
    except (OSError, http.client.HTTPException):
        return 0, b""
    finally:
        c.close()

def base():
    for name,ip,ready in (("front",FE,"test -s /opt/lab/wordpress.tar.gz"), ("back",BE,"mysqladmin ping --silent")):
        cmd = f"ip -4 -o addr | grep -Fq ' {ip}/24 ' && {ready}"
        yield run(name,cmd) is not None, name.upper()+"END 的地址和基础服务"
    yield run("front","ping -q -c 1 -W 2 "+BE) is not None, "前端能到达后端"

def firewall(machine,port):
    live = run(machine,"iptables -S INPUT") or ""
    if "-P INPUT DROP" not in live or run(machine,"test -s /etc/lab-ipv4.rules") is None:
        return False
    found = False
    for line in live.splitlines():
        if "-j ACCEPT" not in line or "-i lo " in line or "ESTABLISHED" in line or "-p icmp " in line:
            continue
        if f"--dport {port} " not in line or "-p tcp " not in line:
            return False
        if machine=="back" and f"-s {FE}/32 " not in line:
            return False
        found = True
    # 与保存时的 INPUT 规则作同格式比较，不受流量计数、Docker NAT 和生成时间影响。
    return found and live == run(machine, "cat /etc/lab-input.snapshot")

def negative():
    return run("observer", "ip -o -4 addr | grep -Fq ' 10.52.7.90/24 ' && ping -c1 -W2 "+BE+" >/dev/null && { nc -zw2 "+BE+" 3306; test $? -eq 1; }") is not None

def network():
    rows = (run("back", "ss -H -lnt 'sport = :3306'") or "").splitlines()
    yield {x.split()[3] for x in rows if len(x.split()) >= 4} == {BE+":3306"}, "MySQL 只监听后端私网地址的 3306"
    yield firewall("back", 3306), "后端已保存规则，默认丢弃入站连接，只放行前端访问 3306"
    linked = run("front", "nc -zw2 "+BE+" 3306") is not None
    yield linked, "前端能建立到数据库端口的 TCP 连接"
    yield linked and negative(), "对照检查通过，其他来源 10.52.7.90 无法建立同一连接"

def database():
    yield sql("SHOW VARIABLES LIKE 'have_ssl'") == "have_ssl\tYES", "MySQL 服务端支持 TLS"
    yield sql("SELECT SCHEMA_NAME FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='labblog'") == "labblog", "后端存在 labblog 数据库"
    acct = sql("SELECT Host FROM mysql.user WHERE User='blogapp' AND account_locked='N' AND authentication_string<>''")
    yield acct == FE and sql("SELECT COUNT(*) FROM mysql.user WHERE User='blogapp'") == "1", "blogapp 只有一个限定前端来源、已设密码且未锁定的账户"
    grants = (sql("SHOW GRANTS FOR 'blogapp'@'10.52.7.10'") or "").splitlines()
    permissions = set()
    good = True
    for line in grants:
        if line.startswith("GRANT USAGE ON *.* TO "):
            continue
        m = re.match(r"GRANT (.+?) ON `labblog`\.\* TO ", line)
        if not m or "WITH GRANT OPTION" in line:
            good = False
            continue
        permissions.update(m.group(1).split(", "))
    yield good and ("ALL PRIVILEGES" in permissions or {"SELECT","INSERT","UPDATE","DELETE","CREATE","ALTER","INDEX","DROP"} <= permissions), "应用账户具有建表和读写权限，直接授权范围限于 labblog，不能转授权"

def web():
    vhosts = run("front", "apache2ctl -S") or ""
    yield bool(re.search(r"(?:\*:80\s+|port 80 namevhost\s+)blog\.localhost\s",vhosts)), "Apache 已加载 blog.localhost 的 80 端口虚拟主机"
    yield firewall("front",80), "前端已保存规则，默认丢弃入站连接，放行 TCP 80"
    yield run("front","test -z \"$(ss -H -lnt 'sport = :3306')\"") is not None, "前端没有监听数据库端口"
    # Test the same host comparison as the lesson. Both names must select
    # distinct sites, and the Codespaces preview must select the blog.
    status, page = get_page("/")
    other, default = get_page("/", "example.invalid")
    preview, alias = get_page("/", "lab-8080.app.github.dev")
    yield (200 <= status < 400 and other == 200 and page != default and
           200 <= preview < 400 and alias != default), "8080 入口按 Host 区分默认站点和博客，预览地址可访问博客"

def application():
    # 只向控制端返回退出状态。无需输入密码，也不输出配置内容。
    checks = []
    for key, value in (("DB_HOST",r"10\.52\.7\.20(:3306)?"),("DB_NAME","labblog"),("DB_USER","blogapp")):
        pattern = r"""^[[:space:]]*define[[:space:]]*\([[:space:]]*['"]""" + key + r"""['"][[:space:]]*,[[:space:]]*['"]""" + value + r"""['"]"""
        checks.append("grep -Eq "+shlex.quote(pattern)+" /var/www/blog/wp-config.php")
    yield run("front", " && ".join(checks)) is not None, "WordPress 配置指向指定的后端、数据库和应用账户"
    pid = sql("SELECT ID FROM labblog.wp_posts WHERE post_type='post' AND post_status='publish' AND post_title='LAB01-OK' ORDER BY ID DESC LIMIT 1") or ""
    yield pid.isdecimal(), "在后端查到了标题为 LAB01-OK 的已发布文章"
    status, home = get_page("/")
    yield status == 200 and b"wp-content/" in home, "首页返回 WordPress 页面"
    matched = False
    if pid.isdecimal():
        code, body = get_page("/?rest_route=/wp/v2/posts/"+pid)
        try:
            post = json.loads(body)
            matched = (code == 200 and post["id"] == int(pid) and post["title"]["rendered"] == MARK and post["status"] == "publish")
        except (ValueError, TypeError, KeyError):
            pass
    yield matched, "通过 WordPress HTTP 接口读到了后端同一篇文章的编号和标题"

STEPS = [("环境",base),("数据库网络",network),("账户与权限",database),("虚拟主机",web),("站库联动",application)]

def results():
    checks=[]
    for title,tests in STEPS:
        for ok,label in tests():
            checks.append((bool(ok),title,label))
    assert len(checks)==19
    return checks

if __name__=="__main__":
    checks=results()
    for ok,title,label in checks:
        print("✓" if ok else "×",title,label)
    print(sum(x[0] for x in checks),"/ 19")
    raise SystemExit(int(not all(x[0] for x in checks)))
