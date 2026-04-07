#!/usr/bin/env bash
# 通过代理推送到 GitHub（需 Personal Access Token，勿提交到仓库）
# 用法:
#   export GITHUB_TOKEN=ghp_xxxxxxxx
#   export http_proxy=http://192.168.1.11:7890
#   export https_proxy=http://192.168.1.11:7890
#   ./scripts/push_to_github.sh
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"

if [[ -z "${GITHUB_TOKEN:-}" ]]; then
  echo "错误: 请设置环境变量 GITHUB_TOKEN（GitHub → Settings → Developer settings → PAT，勾选 repo）" >&2
  exit 1
fi

export http_proxy="${http_proxy:-http://192.168.1.11:7890}"
export https_proxy="${https_proxy:-http://192.168.1.11:7890}"

REMOTE="https://zhangbo010:${GITHUB_TOKEN}@github.com/zhangbo010/modbus-rtu-io-klipper.git"
echo "正在推送 main ..."
git push -u "$REMOTE" main
echo "完成。"
