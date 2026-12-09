# backend/Dockerfile — L-Port Flask API Server
FROM node:24-bookworm-slim AS node-runtime

# dsh 运行时构建期装进本镜像：每个项目自带一份，不依赖宿主安装/挂载。
FROM node:24-bookworm-slim AS dsh-runtime
ARG DSH_VERSION=0.2.2-rc.5
ARG NPM_REGISTRY=https://registry.npmmirror.com
RUN npm install -g --prefix "/opt/dsh/${DSH_VERSION}" "@deepseek-ai/dsh@${DSH_VERSION}" \
      --registry="${NPM_REGISTRY}" --no-audit --no-fund \
      --allow-scripts=@deepseek-ai/dsh-subprocess-local,koffi,node-pty,protobufjs \
 && test -x "/opt/dsh/${DSH_VERSION}/bin/dsh" \
 && test -d "/opt/dsh/${DSH_VERSION}/lib/node_modules/@deepseek-ai/dsh/node_modules/@deepseek-ai/dsh-base" \
 && test -d "/opt/dsh/${DSH_VERSION}/lib/node_modules/@deepseek-ai/dsh/node_modules/@deepseek-ai/dsh-headless"

FROM python:3.13-slim

WORKDIR /app

# 系统依赖 (gcc/python3-dev 为 mysqlclient 等包编译所需)
# Node 24 只复制二进制与全局模块；DSH runtime 由 dsh-runtime 阶段装进 /opt/dsh/<版本>。
# 替换为清华 Debian 镜像源 (国内加速)
RUN sed -i 's|http://deb.debian.org|http://mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list.d/debian.sources 2>/dev/null; \
    sed -i 's|http://deb.debian.org|http://mirrors.tuna.tsinghua.edu.cn|g' /etc/apt/sources.list 2>/dev/null; \
    true \
    && apt-get update \
    && apt-get install -y --no-install-recommends tzdata gcc python3-dev curl bubblewrap libstdc++6 \
    && rm -rf /var/lib/apt/lists/*
ENV TZ=Asia/Shanghai

COPY --from=node-runtime /usr/local/bin/node /usr/local/bin/node
# npm 只用于运行时插件管理（pnpm 安装 DSH bundle）；不把 node 作为应用依赖。
COPY --from=node-runtime /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
    && ln -sf ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
    && npm install -g pnpm@10.34.9 --registry=https://registry.npmmirror.com

COPY requirements.txt .
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r requirements.txt

# 镜像内 dsh 运行时（构建期安装；steward 用户需要可读可执行）
# 放在 pip 之后：dsh 升版不会把 Python 依赖层一起打掉
ARG DSH_VERSION=0.2.2-rc.5
LABEL dsh.version=${DSH_VERSION}
COPY --from=dsh-runtime /opt/dsh /opt/dsh
RUN chmod -R a+rX /opt/dsh

COPY . .

# 运行时目录
RUN mkdir -p data/outputs data/uploads workflows_template /data/outputs /data/uploads \
    && groupadd -g 10001 steward \
    && useradd -u 10001 -g 10001 -m -s /usr/sbin/nologin steward \
    && mkdir -p /home/steward/.dsh data/steward_workspace \
    && chown -R steward:steward /home/steward data/steward_workspace

EXPOSE 5000

COPY entrypoint.sh /app/entrypoint.sh
RUN chmod +x /app/entrypoint.sh
ENTRYPOINT ["/app/entrypoint.sh"]

# Gunicorn 配置:
#   --preload: 先加载 app 再 fork worker，避免多 worker 并发执行 db.create_all() 导致 DDL 冲突
#   -w 4: 4 worker 进程 (按 CPU 核数调)
#   --threads 4: 每 worker 4 线程
#   --timeout 600: 长超时 (图像生成任务)
#   --max-requests 1000: 定期回收 worker 防内存泄漏
#   --max-requests-jitter 100: 随机化回收时机
#   --access-logfile -: 访问日志输出到 stdout (docker logs 可见)
CMD ["gunicorn", \
     "--preload", \
     "-w", "4", \
     "--threads", "4", \
     "-b", "0.0.0.0:5000", \
     "--timeout", "600", \
     "--graceful-timeout", "30", \
     "--max-requests", "1000", \
     "--max-requests-jitter", "100", \
     "--access-logfile", "-", \
     "run:app"]

# ── CA 信任库（防回归）──────────────────────────────────────────────
# 2026-10-20 Debian DSA-6572-1：eMudhra 中间 CA 被攻破 → 移除 emSign ECC Root CA - G3 与
# Comodo AAA Services root。镜像层会缓存，重建时 --pull（基础镜像 digest 变了）或 --no-cache
# 才会重跑这层；平时改 CA_REFRESH 的值也能强制刷新。
ARG CA_REFRESH=2026-10-21
RUN echo "ca-refresh=$CA_REFRESH" \
 && apt-get update \
 && apt-get install -y --only-upgrade ca-certificates \
 && rm -rf /var/lib/apt/lists/*
