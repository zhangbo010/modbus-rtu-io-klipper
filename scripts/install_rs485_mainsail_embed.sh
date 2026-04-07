#!/usr/bin/env bash
# Mainsail 更新后若 RS485 变成整页跳出：重新链文件并在 index.html 中插入路由脚本。
# 环境变量：MAINSAIL_ROOT（默认 ~/mainsail）、PRINTER_DATA（默认 ~/printer_data）
set -euo pipefail
MAINSAIL_ROOT="${MAINSAIL_ROOT:-$HOME/mainsail}"
PRINTER_DATA="${PRINTER_DATA:-$HOME/printer_data}"
MS="$MAINSAIL_ROOT"
PD="$PRINTER_DATA/http"
mkdir -p "$MS/rs485"
ln -sf "$PD/rs485_io_panel.html" "$MS/rs485/rs485_io_panel.html"
ln -sf "$PD/rs485_mainsail_route.js" "$MS/rs485/rs485_mainsail_route.js"
IDX="$MS/index.html"
if ! grep -q 'rs485_mainsail_route.js' "$IDX" 2>/dev/null; then
  sed -i '/<script type="module"/a\      <script defer src="/rs485/rs485_mainsail_route.js"></script>' "$IDX" || {
    echo "请手动在 $IDX 的主 module 脚本下一行加入:"
    echo '      <script defer src="/rs485/rs485_mainsail_route.js"></script>'
    exit 1
  }
fi
if [ -x "$PD/sync_rs485_mainsail_navi.sh" ]; then
  PRINTER_DATA="$PRINTER_DATA" "$PD/sync_rs485_mainsail_navi.sh" || true
fi
echo "OK: RS485 已嵌入 Mainsail（/rs485-io + iframe）。请硬刷新浏览器。"
