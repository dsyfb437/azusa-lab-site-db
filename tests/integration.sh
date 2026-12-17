#!/bin/bash
# 仅对 GitHub 托管运行器里的临时容器运行。包含配置参考答案。
set -euo pipefail
[[ $GITHUB_ACTIONS == true && $RUNNER_ENVIRONMENT == github-hosted ]]
in_node(){ docker compose exec -T "$@"; }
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
in_node front bash -ic 'ping -c 1 10.52.7.20; test -e /tmp/lab-ping-ok'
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
in_node back sed -i 's/^bind-address.*/bind-address = 10.52.7.20/' /etc/mysql/mysql.conf.d/mysqld.cnf
python3 -c 'import tutor; assert tutor.apply_bind_address()'
waitdb
in_node observer nc -zw3 10.52.7.20 3306
for node in front back; do
  in_node "$node" bash -se <<'RULES'
iptables -A INPUT -i lo -j ACCEPT
iptables -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A INPUT -p icmp -j ACCEPT
if [[ $(hostname) == backend ]]; then
  iptables -A INPUT -p tcp -s 10.52.7.10 --dport 3306 -j ACCEPT
else
  iptables -A INPUT -p tcp --dport 80 -j ACCEPT
fi
iptables -P INPUT DROP
firewall save
RULES
done
PW=$(openssl rand -hex 24)
in_node back mysql <<SQL
CREATE DATABASE labblog;
CREATE USER 'blogapp'@'10.52.7.10' IDENTIFIED BY '$PW';
GRANT ALL ON labblog.* TO 'blogapp'@'10.52.7.10';
SQL
in_node front bash -se <<'WEB'
mkdir -p /var/www/blog
cd /var/www/blog
tar --no-same-owner -xzf /opt/lab/wordpress.tar.gz --strip-components=1
cat > /etc/apache2/sites-available/blog.conf <<'VHOST'
<VirtualHost *:80>
 ServerName blog.localhost
 ServerAlias localhost 127.0.0.1 *.app.github.dev
 DocumentRoot /var/www/blog
</VirtualHost>
VHOST
a2ensite blog
apache2ctl configtest
apache2ctl graceful
WEB
in_node front bash -se <<WEB
cd /var/www/blog
sed -e 's/database_name_here/labblog/' -e 's/username_here/blogapp/' -e 's/password_here/$PW/' -e 's/localhost/10.52.7.20/' wp-config-sample.php >wp-config.php
chown root:www-data wp-config.php
chmod 640 wp-config.php
WEB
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
