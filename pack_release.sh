#!/usr/bin/env bash
# 生成可上传 GitHub Releases 的压缩包（在仓库根目录执行）
# 用法: ./pack_release.sh [版本号]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
VER="${1:-1.0.0}"
NAME="modbus-rtu-io-klipper-${VER}"
TMP="/tmp/pack-$$-$NAME"
rm -rf "$TMP"
mkdir -p "$TMP"
if command -v rsync >/dev/null 2>&1; then
  rsync -a --exclude '.git' "$ROOT/" "$TMP/$NAME/"
else
  mkdir -p "$TMP/$NAME"
  (cd "$ROOT" && tar cf - --exclude='.git' .) | (cd "$TMP/$NAME" && tar xf -)
fi
cd "$TMP"
if command -v zip >/dev/null 2>&1; then
  OUT="/tmp/${NAME}.zip"
  zip -r "$OUT" "$NAME"
  echo "已生成: $OUT"
else
  OUT="/tmp/${NAME}.tar.gz"
  tar czf "$OUT" "$NAME"
  echo "已生成: $OUT（本机未安装 zip，已使用 tar.gz）"
fi
rm -rf "$TMP"
ls -la "$OUT"
