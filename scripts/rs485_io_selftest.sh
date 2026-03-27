#!/usr/bin/env bash
# 8 路 DI/DO 模块自检（不经过 Klipper，直连串口 Modbus）
# 用法: ./rs485_io_selftest.sh [串口] [站号]
# 例:   ./rs485_io_selftest.sh /dev/ttyUSB0 1

set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${1:-/dev/ttyUSB0}"
SLAVE="${2:-1}"
PY="${PYTHON:-python3}"
TEST_PY="$SCRIPT_DIR/rs485_io_test.py"

if [[ ! -f "$TEST_PY" ]]; then
  echo "未找到 $TEST_PY" >&2
  exit 1
fi

run() {
  echo ""
  echo "=== $1 ==="
  shift
  "$PY" "$TEST_PY" -p "$PORT" -s "$SLAVE" -t 0.5 "$@"
}

echo "端口=$PORT 站号=$SLAVE (9600 8N1)"

run "1) 读 8 路数字量输入 FC02" --read-inputs 0 -c 8
run "2) 读 8 路输出 FC01" --read-coils 0 -c 8
run "3) FC05 DO1=ON" --write-coil 0 --value 1
run "4) 读回输出" --read-coils 0 -c 8
run "5) FC05 DO1=OFF" --write-coil 0 --value 0
run "6) FC0F 掩码 0x85 (DO1/3/8)" --write-coils-mask 0x85
run "7) 读回输出" --read-coils 0 -c 8
run "8) FC0F 全关" --write-coils-mask 0x00
run "9) 最终 DI" --read-inputs 0 -c 8
run "10) 最终 DO" --read-coils 0 -c 8

echo ""
echo "自检结束：输出应已全部为 0；若接有负载，请确认 DO 动作安全。"
