FROM mcr.microsoft.com/devcontainers/base:ubuntu-24.04
# 不依赖 Yarn，移除基础镜像中未使用的第三方源，保留 APT 签名校验。
RUN rm -f /etc/apt/sources.list.d/yarn.list /etc/apt/sources.list.d/yarn.sources \
    && apt-get update && apt-get install -y --no-install-recommends python3 \
    && rm -rf /var/lib/apt/lists/*
# 使用独立 Docker 数据卷，避免嵌套容器在外层文件系统上挂载快照。
RUN mkdir -p /etc/docker && echo '{"features":{"containerd-snapshotter":false}}' > /etc/docker/daemon.json
