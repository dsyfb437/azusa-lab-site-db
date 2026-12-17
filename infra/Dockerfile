FROM ubuntu:24.04 AS tools
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates nano curl iproute2 iptables iputils-ping netcat-openbsd less procps && rm -rf /var/lib/apt/lists/*
COPY --chmod=755 firewall /usr/local/bin/firewall
RUN printf '#!/bin/sh\nexit 101\n' >/usr/sbin/policy-rc.d && chmod 755 /usr/sbin/policy-rc.d

FROM tools AS back
# 嵌套构建时不让包管理器启动临时数据库，数据目录在容器内首次启动时创建。
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends mysql-server-core-8.0 mysql-client-8.0 \
    && rm -rf /var/lib/apt/lists/* \
    && (id mysql || useradd --system --user-group --home-dir /var/lib/mysql --shell /usr/sbin/nologin mysql) \
    && mkdir -p /etc/mysql/mysql.conf.d \
    && printf '[client]\nsocket=/run/mysqld/mysqld.sock\n!includedir /etc/mysql/mysql.conf.d/\n' > /etc/mysql/my.cnf \
    && printf '[mysqld]\ndatadir=/var/lib/mysql\nsocket=/run/mysqld/mysqld.sock\nbind-address = 127.0.0.1\n' > /etc/mysql/mysql.conf.d/mysqld.cnf
COPY --chmod=755 start-db /usr/local/bin/start-db
CMD ["start-db"]

FROM wordpress:php8.3-apache AS upstream
RUN tar -C /usr/src -czf /wordpress.tar.gz wordpress

FROM tools AS front
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    apache2 libapache2-mod-php php-cli php-mysql php-curl php-gd php-mbstring php-xml php-zip php-intl mysql-client \
    && rm -rf /var/lib/apt/lists/* && a2dismod mpm_event && a2enmod mpm_prefork php8.3 \
    && printf 'ServerName default.invalid\n' > /etc/apache2/conf-enabled/lab.conf
COPY --from=upstream /wordpress.tar.gz /opt/lab/wordpress.tar.gz
COPY --chmod=755 start-web /usr/local/bin/start-web
COPY front.bash /etc/lab-interactive.bash
RUN echo ". /etc/lab-interactive.bash" >> /root/.bashrc
CMD ["start-web"]
