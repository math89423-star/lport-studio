#!/bin/bash
# L-Port 容器启动脚本 (2026-10-15 起：直跑已退役，统一走 docker)
# 栈: frontend(:8080→80) / backend / queue-worker / cloudflared
# 数据经 bind 挂载落在 ./app/backend/data/，down 不丢数据
# 前端 dev 热更 (vite :5173) 走 dev 子命令，不属于容器栈
# 用法：bash cmd.bash [start|stop|restart|rebuild|status|logs|build|dev]

set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"
COMPOSE="docker compose --project-name l-port-comfy --project-directory $ROOT -f config/docker-compose.prod.yml"

# 宿主 80 已被占用，默认改走 8080（改 .env 的 FRONTEND_PORT 或 FRONTEND_PORT=xxx 前缀覆盖）
export FRONTEND_PORT="${FRONTEND_PORT:-8080}"

# ---------- 颜色 ----------
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# ---------- 前端 dev 热更 (vite :5173, 宿主进程) ----------
# 后端 5000 不对外暴露：dev 的 /api 经前端容器 nginx 反代（目标由 vite.config.ts 读 DEV_API_PROXY_TARGET）
DEV_DIR="$ROOT/app/frontend"
DEV_LOG="$ROOT/.pids/frontend.log"
DEV_PID_FILE="$ROOT/.pids/frontend.pid"
# vite 8 起进程是 node_modules/.bin/vite（不再走 vite/bin/vite.js），两种都认
DEV_PATTERN='node_modules/\.bin/vite|vite/bin/vit[e]\.js'
DEV_API_TARGET="${DEV_API_TARGET:-http://127.0.0.1:${FRONTEND_PORT}}"

dev_pids() {
    local pid
    for pid in $(pgrep -f "$DEV_PATTERN" 2>/dev/null); do
        [ "$(readlink -f "/proc/$pid/cwd" 2>/dev/null)" = "$DEV_DIR" ] && echo "$pid"
    done
}

dev_start() {
    local pids i
    pids="$(dev_pids)"
    if [ -n "$pids" ]; then
        echo "  dev 已在运行 (pid: $(echo "$pids" | tr '\n' ' '))"
        return 0
    fi
    if ! command -v pnpm >/dev/null 2>&1; then
        echo "  ✗ 未找到 pnpm（检查 nvm / PATH）"
        return 1
    fi
    if [ ! -d "$DEV_DIR/node_modules" ]; then
        echo "  node_modules 缺失，先安装依赖..."
        (cd "$DEV_DIR" && pnpm install) || return 1
    fi
    mkdir -p "$(dirname "$DEV_LOG")"
    (cd "$DEV_DIR" && setsid nohup env DEV_API_PROXY_TARGET="$DEV_API_TARGET" pnpm dev >"$DEV_LOG" 2>&1 </dev/null &)
    for i in $(seq 1 30); do
        if [ -n "$(dev_pids)" ]; then break; fi
        sleep 0.5
    done
    pids="$(dev_pids)"
    if [ -z "$pids" ]; then
        echo "  ✗ dev 启动失败，日志: $DEV_LOG"
        return 1
    fi
    echo "$pids" | head -1 >"$DEV_PID_FILE"
    echo "  dev 已启动: http://127.0.0.1:5173 (pid: $(echo "$pids" | tr '\n' ' '))"
    echo "  /api → $DEV_API_TARGET（经前端容器 nginx 反代）"
    echo "  日志: bash cmd.bash logs dev      停止: bash cmd.bash dev stop"
}

dev_stop() {
    local pids pgid
    pids="$(dev_pids)"
    if [ -z "$pids" ]; then
        echo "  dev 未在运行"
        rm -f "$DEV_PID_FILE"
        return 0
    fi
    pgid="$(ps -o pgid= -p "$(echo "$pids" | head -1)" 2>/dev/null | tr -d ' ')"
    if [ -n "$pgid" ]; then
        kill -- "-$pgid" 2>/dev/null || true   # 杀整组：连带 pnpm 父进程
    else
        echo "$pids" | xargs -r kill 2>/dev/null || true
    fi
    sleep 1
    if [ -n "$(dev_pids)" ]; then
        dev_pids | xargs -r kill -9 2>/dev/null || true
    fi
    rm -f "$DEV_PID_FILE"
    echo "  dev 已停止"
}

dev_status() {
    local pids
    pids="$(dev_pids)"
    if [ -n "$pids" ]; then
        echo "  dev (vite :5173): 运行中 (pid: $(echo "$pids" | tr '\n' ' '))"
    else
        echo "  dev (vite :5173): 未运行"
    fi
}

show_status() {
    echo "=== L-Port 容器状态 ==="
    echo ""
    $COMPOSE ps --format "  {{.Name}} {{.Status}}" 2>/dev/null || echo "  (栈未启动)"
    echo ""
    echo "端口占用:"
    ss -tlnp 2>/dev/null | grep -E ":${FRONTEND_PORT} " | sed 's/^/  /' || echo "  (无法检测)"
    echo ""
    dev_status
}

sync_skills() {
    echo "同步 Agent-Skills 运行时技能..."
    bash "$ROOT/scripts/sync-skills.sh" || { echo "技能同步失败，已停止"; exit 1; }
}

case "${1:-start}" in
    start)
        sync_skills
        SKIP_DEV=0
        for arg in "$@"; do
            case "$arg" in
                --no-dev) SKIP_DEV=1 ;;
            esac
        done
        echo "=== L-Port 容器启动 ==="
        echo ""
        $COMPOSE up -d --remove-orphans
        echo ""
        echo -n "等待服务就绪..."
        for _ in $(seq 1 24); do
            if $COMPOSE ps --format '{{.Name}} {{.Health}}' 2>/dev/null | grep -q "healthy"; then
                break
            fi
            sleep 5
        done
        echo " 完成"
        echo ""
        if [ "$SKIP_DEV" = "1" ]; then
            echo "=== 前端 dev 热更：--no-dev，已跳过 ==="
        else
            echo "=== 前端 dev 热更 ==="
            dev_start
        fi
        echo ""
        show_status
        echo ""
        echo "=== 启动完成 ==="
        echo "  前端: http://localhost:${FRONTEND_PORT}"
        echo "  dev : http://127.0.0.1:5173（热更；不需要时加 --no-dev）"
        echo "  后端: 经前端 /api/ 反代（容器内 backend:5000，不对外暴露）"
        echo "  队列: queue-worker 独立串行消费 task_logs"
        echo "  查看: bash cmd.bash logs [backend|frontend|queue|dev]"
        echo "  停止: bash cmd.bash stop（容器 + dev）"
        echo "  状态: bash cmd.bash status"
        ;;

    stop)
        echo "=== L-Port 容器停止 ==="
        $COMPOSE down
        dev_stop
        echo "=== 已停止（数据在 ./app/backend/data/，未动；dev 进程一并停止） ==="
        ;;

    restart)
        shift || true
        echo "=== L-Port 容器重启 ${*:-（全部）} ==="
        if [ $# -eq 0 ]; then
            $COMPOSE restart
        else
            $COMPOSE restart "$@"
        fi
        echo ""
        show_status
        echo ""
        echo "=== 重启完成 ==="
        ;;

    rebuild)
        sync_skills
        shift || true
        echo "=== L-Port 重新构建并拉起 ${*:-（全部）} ==="
        if [ $# -eq 0 ]; then
            $COMPOSE build
            $COMPOSE up -d --remove-orphans
        else
            $COMPOSE build "$@"
            $COMPOSE up -d --remove-orphans "$@"
        fi
        echo ""
        show_status
        echo ""
        echo "=== 重建完成（数据在 ./app/backend/data/，未动） ==="
        ;;

    dev)
        shift || true
        case "${1:-start}" in
            start)   echo "=== L-Port 前端 dev 热更启动 ==="; dev_start ;;
            stop)    echo "=== L-Port 前端 dev 热更停止 ==="; dev_stop ;;
            restart) echo "=== L-Port 前端 dev 热更重启 ==="; dev_stop; dev_start ;;
            status)  dev_status ;;
            logs)    tail -f "$DEV_LOG" ;;
            *)       echo "用法: bash cmd.bash dev [start|stop|restart|status|logs]" ;;
        esac
        ;;

    status)
        show_status
        ;;

    build)
        shift
        echo "=== 构建镜像 ${*:-（全部）} ==="
        $COMPOSE build "$@"
        echo "=== 构建完成 ==="
        ;;

    log|logs)
        shift
        TAIL_ARGS=(-f -n 50)
        SERVICE=""
        for arg in "$@"; do
            case "$arg" in
                -n|--static) TAIL_ARGS=(-n 100);;
                -f)         TAIL_ARGS=(-f -n 50);;
                backend|be) SERVICE="backend" ;;
                frontend|fe) SERVICE="frontend" ;;
                queue|worker|qw) SERVICE="queue-worker" ;;
                tunnel|cf)  SERVICE="cloudflared" ;;
                dev)        SERVICE="dev" ;;
            esac
        done
        if [ "$SERVICE" = "dev" ]; then
            echo -e "${GREEN}─── dev (vite :5173) (Ctrl+C 退出) ───${NC}"
            if [ -f "$DEV_LOG" ]; then
                tail "${TAIL_ARGS[@]}" "$DEV_LOG"
            else
                echo "(无 dev 日志: $DEV_LOG)"
            fi
        elif [ -z "$SERVICE" ]; then
            echo -e "${GREEN}─── 实时日志 (Ctrl+C 退出) ───${NC}"
            $COMPOSE logs "${TAIL_ARGS[@]}" backend frontend queue-worker 2>/dev/null
        else
            echo -e "${GREEN}─── $SERVICE (Ctrl+C 退出) ───${NC}"
            $COMPOSE logs "${TAIL_ARGS[@]}" "$SERVICE" 2>/dev/null || echo "(无日志)"
        fi
        ;;

    *)
        echo "用法: bash cmd.bash [start|stop|restart|rebuild|status|logs|build|dev]"
        echo ""
        echo "  start              拉起全部容器"
        echo "  stop               停止全部容器 + dev 进程（数据保留）"
        echo "  restart [服务]       重启容器（默认全部）"
        echo "  rebuild [服务]       重新构建镜像并拉起（默认全部）"
        echo "  status             查看容器状态（含 dev）"
        echo "  logs [服务]         查看日志 (backend|frontend|queue|tunnel|dev，默认三核心并排实时)"
        echo "    bash cmd.bash logs              四核心并排实时"
        echo "    bash cmd.bash logs queue        队列 worker 实时"
        echo "    bash cmd.bash logs backend -n   后端最近 100 行 (静态)"
        echo "    bash cmd.bash logs dev          前端 dev 热更日志"
        echo "  build [服务]        重新构建镜像 (默认全部)"
        echo "  dev [动作]          前端 dev 热更 vite :5173（start|stop|restart|status|logs，默认 start）"
        echo "    bash cmd.bash dev               拉起 dev（/api 经前端容器 nginx 反代）"
        echo "    bash cmd.bash dev stop          停止 dev"
        exit 1
        ;;
esac
