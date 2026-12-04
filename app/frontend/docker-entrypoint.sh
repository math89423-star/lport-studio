#!/bin/sh
# 自动检测 DNS resolver 地址，适配 Docker / K8s / 云 VM 等多环境
# 优先取第一个非 localhost 的 nameserver，兜底 127.0.0.11 (Docker)

RESOLVER=$(awk '/^nameserver/ && $2 != "127.0.0.1" && $2 != "::1" {print $2; exit}' /etc/resolv.conf)
if [ -z "$RESOLVER" ]; then
    RESOLVER="127.0.0.11"
fi

sed -i "s/__RESOLVER__/${RESOLVER}/g" /etc/nginx/conf.d/default.conf
exec nginx -g "daemon off;"
