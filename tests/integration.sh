#!/bin/bash
# 仅对 GitHub 托管运行器里的临时容器运行。包含配置参考答案。
set -euo pipefail
[[ $GITHUB_ACTIONS == true && $RUNNER_ENVIRONMENT == github-hosted ]]
in_node(){ docker compose exec -T "$@"; }
# Run the examples in the Issue. Substitute the student's password and
# automate editor input and the WordPress setup screens.
example(){ python3 tests/snippet.py "$@"; }
activity(){ example "$2" "$3" | in_node "$1" bash -se; }
debug_firewall(){
  for target in front back; do
    in_node "$target" iptables -S INPUT || true
    in_node "$target" cat /etc/lab-input.snapshot || true
  done
}
trap debug_firewall ERR
waitdb(){ for i in {1..60}; do if in_node back mysql -Nse 'SELECT 1' 2>/dev/null | grep -qx 1; then return; fi; sleep 1; done; return 1; }
waitdb
# A grading ping must not advance a new student's issue.
python3 -c 'import tutor; assert not tutor.tick() and tutor.stored()==0'
activity front 1 hostname
activity back 1 hostname
in_node front bash -ic "$(example 1 'ping -c 2 10.')"
in_node front test -e /tmp/lab-ping-ok
./lab
./lab hint
./lab check || test "$?" -eq 1
test "$(cat .local/progress)" = 1
python3 - <<'PY'
from grade import *
assert all(ok for ok,_ in base())
assert not any(ok for ok,_ in network())
assert not any(ok for ok,_ in application())
PY
# 2. The process is up but listening on loopback. Only the port test fails.
in_node back nc -zw2 127.0.0.1 3306
activity back 2 'ss -lnt' | grep -F '127.0.0.1:3306'
probe=$(example 2 'nc -vz -w 2 10.')
if in_node front bash -c "$probe"; then exit 1; fi
in_node back sed -i "s/^bind-address.*/$(example 2 bind-address)/" /etc/mysql/mysql.conf.d/mysqld.cnf
python3 -c 'import tutor; assert tutor.apply_bind_address()'
waitdb
activity back 2 'ss -lnt' | grep -F '10.52.7.20:3306'
in_node front bash -c "$probe"
in_node observer bash -c "$probe"
# Saving with a wrong port should explain the error, not advance the student.
in_node back iptables -A INPUT -s 10.52.7.10 -p tcp --dport 22 -j ACCEPT
activity back 2 'iptables -P'
activity back 2 'firewall save' | grep -F '3306'
in_node back iptables -D INPUT -s 10.52.7.10 -p tcp --dport 22 -j ACCEPT
activity back 2 'iptables -A INPUT -s 10.'
activity back 2 'firewall save'
in_node front bash -c "$probe"
if in_node observer bash -c "$probe"; then exit 1; fi
python3 -c 'import grade; assert all(ok for ok,_ in grade.network())'

# 3. Log in without database privileges. Retry after the exact scoped GRANT.
PW=$(openssl rand -hex 24)
example 3 'CREATE DATABASE' | in_node back mysql
example 3 'CREATE USER' | sed "s/换成你的实验密码/$PW/" | in_node back mysql >/dev/null
mysql_as_app(){
  # Use an ephemeral client file so the password never appears in mysql arguments.
  { printf '%s\n' "$PW"; cat; } | in_node front bash -ec '
    read -r secret
    umask 077
    cfg=$(mktemp)
    trap "rm -f -- $cfg" EXIT
    printf "[client]\npassword=%s\n" "$secret" >"$cfg"
    mysql --defaults-extra-file="$cfg" -NB -h 10.52.7.20 -u blogapp --ssl-mode=REQUIRED
  '
}
if initial=$(example 3 'SHOW DATABASES;' | mysql_as_app 2>&1); then exit 1; fi
grep -F 'ERROR 1044' <<<"$initial"
example 3 'GRANT SELECT' | in_node back mysql
session=$(example 3 'USE labblog;' | mysql_as_app)
grep -F $'blogapp@10.52.7.10\tlabblog' <<<"$session"
grep -E '^Ssl_cipher[[:space:]]+[^[:space:]]+' <<<"$session"
python3 -c 'import grade; assert all(ok for ok,_ in grade.database())'

# 4. Verify name-based routing and the optional server-side PHP experiment.
activity front 4 'apache2ctl -S' | grep -F '/var/www/html'
activity front 4 'mkdir -p'
example 4 '<VirtualHost' | in_node front tee /etc/apache2/sites-available/blog.conf >/dev/null
activity front 4 'a2ensite blog'
activity front 4 'apache2ctl graceful'
titles=$(activity front 4 'curl -s')
grep -i 'Apache2' <<<"$titles"
grep -F '<title>Lab 01</title>' <<<"$titles"
activity front 4 'cd /var/www/blog' | grep -E '^frontend [0-9]{2}:[0-9]{2}:[0-9]{2}'
activity front 4 'mv /var/www/blog/clock.php'
activity front 4 'iptables -A'
activity front 4 'firewall save'
python3 -c 'import grade; assert all(ok for ok,_ in grade.web())'

# 5. Use the same archive layout and file permissions as the hand installation.
activity front 5 'cd /var/www/blog
tar -tzf'
activity front 5 'mv /var/www/blog/index.html'
example 5 'cd /var/www/blog
touch' | sed '/^nano /d' | in_node front bash -se
in_node front bash -se <<WEB
cd /var/www/blog
sed -e 's/database_name_here/labblog/' -e 's/username_here/blogapp/' -e 's/password_here/$PW/' -e 's/localhost/10.52.7.20/' wp-config-sample.php >wp-config.php
test "\$(stat -c %a wp-config.php)" = 640
WEB
activity front 5 'ls -l /var/www/blog/wp-config.php'
in_node front php <<'PHP'
<?php
chdir('/var/www/blog');
$_SERVER["HTTP_HOST"]="blog.localhost:8080";
$_SERVER["SERVER_PORT"]=8080;
$_SERVER["REQUEST_URI"]="/wp-admin/install.php";
$_SERVER["SERVER_PROTOCOL"]="HTTP/1.1";
$_SERVER["SCRIPT_NAME"]="/wp-admin/install.php";
define("WP_INSTALLING",true);
require "wp-load.php";
require ABSPATH."wp-admin/includes/upgrade.php";
wp_install("Lab", "tester", "tester@example.invalid", false, "", bin2hex(random_bytes(32)));
update_option("siteurl","http://blog.localhost:8080");
update_option("home","http://blog.localhost:8080");
wp_insert_post(["post_type"=>"post","post_status"=>"publish","post_title"=>"LAB01-OK","post_content"=>"Hello lab","post_author"=>1]);
PHP
example 5 'SHOW TABLES;' | in_node back mysql labblog | grep -F LAB01-OK
example 5 'SELECT ID, post_content' | in_node back mysql labblog | grep -F 'Hello lab'
python3 grade.py
./lab check
test "$(cat .local/progress)" = 5
docker compose restart front back
waitdb
python3 grade.py
in_node back iptables -I INPUT -p tcp --dport 3306 -j ACCEPT
in_node back mysql -e "UPDATE labblog.wp_posts SET post_status='draft' WHERE post_title='LAB01-OK'"
python3 - <<'PY'
from grade import *
assert [ok for ok,_ in network()]==[True,False,True,False]
assert [ok for ok,_ in application()]==[True,False,True,False]
print('过宽放行与未发布文章均未通过验收')
PY
./lab check || test "$?" -eq 1
test "$(cat .local/progress)" = 1
