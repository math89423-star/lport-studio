#!/bin/sh
# L-Port 容器入口：准备 DSH profile 与可写目录，再 exec 原命令。
set -eu

# dsh 二进制由镜像自带（/opt/dsh/<版本>），缺了就是构建有问题：
# 直接失败，别等 agent 调用时才报 dsh binary not found。
DSH_BIN_LOCAL="${LPORT_STEWARD_DSH_BIN:-/opt/dsh/0.2.2-rc.5/bin/dsh}"
if [ ! -x "$DSH_BIN_LOCAL" ]; then
  echo "[entrypoint] FATAL: dsh binary missing: $DSH_BIN_LOCAL" >&2
  exit 1
fi

DSH_HOME="${DSH_HOME:-/home/steward/.dsh}"
DSH_PROFILE="${DSH_PROFILE:-lport}"

BASE_PROFILE="/opt/lport-dsh-profile/${DSH_PROFILE}"
PROFILE_DIR="${DSH_HOME}/profiles/${DSH_PROFILE}"

if [ -d "${BASE_PROFILE}" ]; then
  mkdir -p "${DSH_HOME}/profiles"
  if [ ! -f "${PROFILE_DIR}/package.json" ]; then
    # 首次初始化：完整复制内置 profile。
    rm -rf "${PROFILE_DIR}"
    cp -a "${BASE_PROFILE}" "${PROFILE_DIR}"
  else
    # 已初始化：保留 package.json、锁文件和已安装的 node_modules，
    # 只刷新静态配置与技能目录，避免重启把插件市场安装的插件清掉。
    for file in cordis.yml cordis.patch.yml; do
      if [ -f "${BASE_PROFILE}/${file}" ]; then
        cp -a "${BASE_PROFILE}/${file}" "${PROFILE_DIR}/${file}"
      fi
    done
    if [ -d "${BASE_PROFILE}/skills" ]; then
      mkdir -p "${PROFILE_DIR}/skills" "${PROFILE_DIR}/skills-disabled"
      for src in "${BASE_PROFILE}/skills"/*; do
        [ -d "${src}" ] || continue
        name="$(basename "${src}")"
        # 用户已停用的技能保持停用，不被启动同步重新启用。
        if [ -d "${PROFILE_DIR}/skills-disabled/${name}" ]; then
          continue
        fi
        rm -rf "${PROFILE_DIR}/skills/${name}"
        cp -a "${src}" "${PROFILE_DIR}/skills/${name}"
      done
    fi
  fi
fi

# profile 依赖：dsh-comfyui 等插件需要 node_modules；首次启动或上次安装失败时补齐。
if [ -d "${PROFILE_DIR}" ] && [ ! -d "${PROFILE_DIR}/node_modules/dsh-comfyui" ]; then
  echo "[entrypoint] installing profile dependencies ..."
  chown -R steward:steward "${PROFILE_DIR}" 2>/dev/null || true
  runuser -u steward -- env \
    HOME="${DSH_HOME}" \
    PATH=/usr/local/bin:/usr/bin:/bin \
    CI=true \
    npm_config_registry=https://registry.npmmirror.com \
    sh -c "cd \"${PROFILE_DIR}\" && pnpm install --ignore-scripts --prefer-offline --no-frozen-lockfile" \
    || echo "[entrypoint] WARNING: profile dependencies install failed; retrying next boot" >&2
  chown -R steward:steward "${PROFILE_DIR}/node_modules" 2>/dev/null || true
fi

# 长期记忆：@tr1v3r/dsh-ltm 是第三方 bundle，数据库落在 DSH_HOME/memory/ltm.db。
# 插件 peer 依赖必须是一套一致的 0.1.0-rc.8 内核；直接装进 profile 会和
# dsh-comfyui 的 0.2.x 依赖树混在一起，导致 dsh-tools 导入 dsh-llm 时缺 CallId。
# 因此把 ltm 装进独立的 DSH_HOME/ltm-runtime，再把 profile 的包与 CLI 软链过去。
MEMORY_MARKER="${PROFILE_DIR}/.lport-memory-enabled"
LTM_RUNTIME="${DSH_HOME}/ltm-runtime"
if [ -d "${PROFILE_DIR}" ]; then
  if [ ! -f "${MEMORY_MARKER}" ]; then
    python3 - "${PROFILE_DIR}/package.json" <<'PY'
import json
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as fh:
    package = json.load(fh)
package.setdefault("dependencies", {})["@tr1v3r/dsh-ltm"] = "0.3.6"
profile = package.setdefault("dsh", {}).setdefault("profile", {})
bundles = profile.setdefault("bundles", [])
if "@tr1v3r/dsh-ltm" not in bundles:
    bundles.append("@tr1v3r/dsh-ltm")
with open(path, "w", encoding="utf-8") as fh:
    json.dump(package, fh, ensure_ascii=False, indent=2)
    fh.write("\n")
PY

    chown -R steward:steward "${PROFILE_DIR}" 2>/dev/null || true
    mkdir -p "${LTM_RUNTIME}"
    if [ ! -f "${LTM_RUNTIME}/package.json" ]; then
      cat > "${LTM_RUNTIME}/package.json" <<'JSON'
{
  "name": "lport-ltm-runtime",
  "private": true,
  "dependencies": {
    "@tr1v3r/dsh-ltm": "0.3.6"
  }
}
JSON
    fi
    chown -R steward:steward "${LTM_RUNTIME}" 2>/dev/null || true

    echo "[entrypoint] preparing isolated @tr1v3r/dsh-ltm runtime ..."
    if runuser -u steward -- env \
      HOME="${DSH_HOME}" \
      PATH=/usr/local/bin:/usr/bin:/bin \
      CI=true \
      npm_config_registry=https://registry.npmmirror.com \
      sh -c "cd \"${LTM_RUNTIME}\" && pnpm install --ignore-scripts --prefer-offline --no-frozen-lockfile" \
      && [ -f "${LTM_RUNTIME}/node_modules/@tr1v3r/dsh-ltm/package.json" ] \
      && [ -f "${LTM_RUNTIME}/node_modules/.bin/dsh-ltm" ]; then
      chown -R steward:steward "${LTM_RUNTIME}/node_modules" 2>/dev/null || true
      mkdir -p "${PROFILE_DIR}/node_modules/@tr1v3r" "${PROFILE_DIR}/node_modules/.bin"
      rm -rf "${PROFILE_DIR}/node_modules/@tr1v3r/dsh-ltm" "${PROFILE_DIR}/node_modules/.bin/dsh-ltm"
      ln -s ../../../../ltm-runtime/node_modules/@tr1v3r/dsh-ltm \
        "${PROFILE_DIR}/node_modules/@tr1v3r/dsh-ltm"
      ln -s ../../../../ltm-runtime/node_modules/@tr1v3r/dsh-ltm/bin/dsh-ltm.mjs \
        "${PROFILE_DIR}/node_modules/.bin/dsh-ltm"
      touch "${MEMORY_MARKER}"
    else
      echo "[entrypoint] WARNING: @tr1v3r/dsh-ltm runtime install failed; disabling bundle for this boot" >&2
      python3 - "${PROFILE_DIR}/package.json" <<'PY'
import json
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as fh:
    package = json.load(fh)
package.get("dependencies", {}).pop("@tr1v3r/dsh-ltm", None)
profile = package.setdefault("dsh", {}).setdefault("profile", {})
profile["bundles"] = [x for x in profile.get("bundles", []) if x != "@tr1v3r/dsh-ltm"]
with open(path, "w", encoding="utf-8") as fh:
    json.dump(package, fh, ensure_ascii=False, indent=2)
    fh.write("\n")
PY
    fi
  fi

  # profile 依赖重装可能把顶层 ltm 覆盖成混合 peer 树；每次启动校正软链。
  if [ -f "${MEMORY_MARKER}" ] \
     && [ -f "${LTM_RUNTIME}/node_modules/@tr1v3r/dsh-ltm/package.json" ] \
     && [ -f "${LTM_RUNTIME}/node_modules/@tr1v3r/dsh-ltm/bin/dsh-ltm.mjs" ]; then
    LTM_PACKAGE_REAL="$(readlink -f "${LTM_RUNTIME}/node_modules/@tr1v3r/dsh-ltm" 2>/dev/null || true)"
    LTM_BIN_REAL="$(readlink -f "${LTM_RUNTIME}/node_modules/@tr1v3r/dsh-ltm/bin/dsh-ltm.mjs" 2>/dev/null || true)"
    LINKED_PACKAGE="$(readlink -f "${PROFILE_DIR}/node_modules/@tr1v3r/dsh-ltm" 2>/dev/null || true)"
    LINKED_BIN="$(readlink -f "${PROFILE_DIR}/node_modules/.bin/dsh-ltm" 2>/dev/null || true)"
    if [ "${LINKED_PACKAGE}" != "${LTM_PACKAGE_REAL}" ] || [ "${LINKED_BIN}" != "${LTM_BIN_REAL}" ]; then
      mkdir -p "${PROFILE_DIR}/node_modules/@tr1v3r" "${PROFILE_DIR}/node_modules/.bin"
      rm -rf "${PROFILE_DIR}/node_modules/@tr1v3r/dsh-ltm" "${PROFILE_DIR}/node_modules/.bin/dsh-ltm"
      ln -s ../../../../ltm-runtime/node_modules/@tr1v3r/dsh-ltm \
        "${PROFILE_DIR}/node_modules/@tr1v3r/dsh-ltm"
      ln -s ../../../../ltm-runtime/node_modules/@tr1v3r/dsh-ltm/bin/dsh-ltm.mjs \
        "${PROFILE_DIR}/node_modules/.bin/dsh-ltm"
    fi
  fi
fi
mkdir -p "${DSH_HOME}/memory"
chown -R steward:steward "${DSH_HOME}/memory" 2>/dev/null || true

mkdir -p "${DSH_HOME}" "${PROFILE_DIR}" /app/data/steward_workspace
chown -R steward:steward "${DSH_HOME}" /app/data/steward_workspace 2>/dev/null || true

exec "$@"
