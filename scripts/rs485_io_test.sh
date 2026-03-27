#!/usr/bin/env bash
# 调用同目录 rs485_io_test.py（需 python3 与 pyserial）
exec python3 "$(dirname "$0")/rs485_io_test.py" "$@"
