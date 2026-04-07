#!/usr/bin/env bash
# 根据 printer.cfg 是否启用 modbus_rtu_io，生成 Mainsail 侧边栏 config/.theme/navi.json。
# 未启用 RS485 时写入 []；启用时写入「RS485 IO」→ /rs485-io。
# 在修改 printer.cfg 的 include 后执行一次。
set -euo pipefail

PRINTER_DATA="${PRINTER_DATA:-$HOME/printer_data}"
PD_CONFIG="$PRINTER_DATA/config"
THEME_DIR="$PD_CONFIG/.theme"
NAVI="$THEME_DIR/navi.json"
PRINTER_CFG="$PD_CONFIG/printer.cfg"

mkdir -p "$THEME_DIR"

modbus_enabled=0
if [ -f "$PRINTER_CFG" ]; then
  if grep -E '^[[:space:]]*\[include[[:space:]]+modbus_rtu_io\.cfg\]|^[[:space:]]*\[modbus_rtu_io\]' "$PRINTER_CFG" -q; then
    modbus_enabled=1
  fi
fi

if [ "$modbus_enabled" -eq 1 ]; then
  cat > "$NAVI" << 'NAVJSON'
[
  {
    "title": "RS485 IO",
    "href": "/rs485-io",
    "target": "_self",
    "position": 45,
    "icon": "M12,18A2,2 0 0,1 10,20A2,2 0 0,1 8,18A2,2 0 0,1 10,16A2,2 0 0,1 12,18M17.5,10H16V16H17.5V10M19.5,10H18V16H19.5V10M6.5,10H4V16H6.5V10M8.5,16H10V10H8.5V16M6.5,16H7.5V10H6.5V16M13,10H11V16H13V10M15,16H16.5V10H15V16M20,4H4C2.89,4 2,4.89 2,6V18A2,2 0 0,0 4,20H20A2,2 0 0,0 22,18V6C22,4.89 21.1,4 20,4Z"
  }
]
NAVJSON
else
  printf '%s\n' '[]' > "$NAVI"
fi

echo "OK: $NAVI ($(wc -c < "$NAVI") bytes, modbus_rtu_io=$modbus_enabled) — 刷新 Mainsail 页面生效。"
