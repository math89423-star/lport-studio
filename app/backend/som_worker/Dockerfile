# som_worker/Dockerfile — SoM 分割服务 (MobileSAM, GPU 可选)
# 有 GPU 用 GPU，没有自动退 CPU（worker 内已处理）。
FROM pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime

WORKDIR /srv/som
ENV TZ=Asia/Shanghai \
    PYTHONUNBUFFERED=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends git curl \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir \
      opencv-python-headless \
      timm \
      fastapi \
      "uvicorn[standard]" \
      git+https://github.com/ChaoningZhang/MobileSAM.git

COPY server.py worker.py mobile_sam.pt ./

EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=10s --retries=3 --start-period=60s \
  CMD python -c "import urllib.request,sys;sys.exit(0 if urllib.request.urlopen('http://localhost:8001/health',timeout=5).read() else 1)"

CMD ["python", "server.py"]

# ── CA 信任库（防回归）──────────────────────────────────────────────
# 2026-10-20 Debian DSA-6572-1：eMudhra 中间 CA 被攻破 → 移除 emSign ECC Root CA - G3 与
# Comodo AAA Services root。镜像层会缓存，重建时 --pull（基础镜像 digest 变了）或 --no-cache
# 才会重跑这层；平时改 CA_REFRESH 的值也能强制刷新。
ARG CA_REFRESH=2026-10-21
RUN echo "ca-refresh=$CA_REFRESH" \
 && apt-get update \
 && apt-get install -y --only-upgrade ca-certificates \
 && rm -rf /var/lib/apt/lists/*

# Python 侧信任库走 certifi（apt 改不到），同样要在构建期拉最新
RUN pip install --no-cache-dir -U certifi
