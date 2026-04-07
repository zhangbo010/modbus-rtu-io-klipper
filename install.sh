#!/usr/bin/env bash
# modbus-rtu-io-klipper 一键安装（Klipper 扩展 + Mainsail 嵌入面板）
# 用法: ./install.sh [选项]
#   环境变量可覆盖默认路径:
#     KLIPPER_HOME   默认 ~/klipper
#     PRINTER_DATA   默认 ~/printer_data
#     MAINSAIL_ROOT  默认 ~/mainsail
#   选项:
#     --klipper-home PATH
#     --printer-data PATH
#     --mainsail PATH
#     --skip-klipper      不安装 klippy 扩展
#     --skip-mainsail     不配置 Mainsail
#     --skip-config       不复制 modbus_rtu_io.cfg
#     --dry-run           只打印将要执行的命令
#     -h, --help

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KLIPPER_HOME="${KLIPPER_HOME:-$HOME/klipper}"
PRINTER_DATA="${PRINTER_DATA:-$HOME/printer_data}"
MAINSAIL_ROOT="${MAINSAIL_ROOT:-$HOME/mainsail}"

SKIP_KLIPPER=0
SKIP_MAINSAIL=0
SKIP_CONFIG=0
DRY_RUN=0

die() { echo "错误: $*" >&2; exit 1; }

usage() {
  cat <<'HELP'
用法: ./install.sh [选项]
环境变量: KLIPPER_HOME  PRINTER_DATA  MAINSAIL_ROOT（均有合理默认 ~/...）
选项:
  --klipper-home PATH   Klipper 源码根目录（含 klippy/extras）
  --printer-data PATH   Moonraker printer_data 目录
  --mainsail PATH       Mainsail 静态站点根目录（含 index.html）
  --skip-klipper        不复制 klippy 扩展
  --skip-mainsail       不配置 Mainsail / http 文件
  --skip-config         不复制 modbus_rtu_io.cfg
  --dry-run             仅打印操作
  -h, --help            本说明
HELP
  exit 0
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --klipper-home) KLIPPER_HOME="$2"; shift 2 ;;
    --printer-data) PRINTER_DATA="$2"; shift 2 ;;
    --mainsail) MAINSAIL_ROOT="$2"; shift 2 ;;
    --skip-klipper) SKIP_KLIPPER=1; shift ;;
    --skip-mainsail) SKIP_MAINSAIL=1; shift ;;
    --skip-config) SKIP_CONFIG=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage ;;
    *) die "未知参数: $1（见 --help）" ;;
  esac
done

run() {
  if [[ $DRY_RUN -eq 1 ]]; then
    printf '[dry-run] '; printf ' %q' "$@"; echo
  else
    "$@"
  fi
}

cp_f() {
  local src="$1" dest="$2"
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] cp -- $src -> $dest"
    return
  fi
  install -d "$(dirname "$dest")"
  if [[ -f "$dest" ]]; then
    cp -a "$dest" "${dest}.bak.$(date +%Y%m%d%H%M%S)"
    echo "已备份: $dest"
  fi
  cp -a "$src" "$dest"
  echo "已安装: $dest"
}

echo "=========================================="
echo " modbus-rtu-io-klipper 安装"
echo " 仓库: $REPO"
echo " KLIPPER_HOME=$KLIPPER_HOME"
echo " PRINTER_DATA=$PRINTER_DATA"
echo " MAINSAIL_ROOT=$MAINSAIL_ROOT"
echo "=========================================="

# --- 1. Klipper 扩展 ---
EXTRA_SRC="$REPO/klipper/extras/modbus_rtu_io.py"
EXTRA_DST="$KLIPPER_HOME/klippy/extras/modbus_rtu_io.py"

if [[ $SKIP_KLIPPER -eq 0 ]]; then
  [[ -f "$EXTRA_SRC" ]] || die "缺少 $EXTRA_SRC"
  [[ -d "$KLIPPER_HOME/klippy/extras" ]] || die "未找到 Klipper 目录: $KLIPPER_HOME/klippy/extras（请设置 KLIPPER_HOME）"
  cp_f "$EXTRA_SRC" "$EXTRA_DST"
else
  echo "[跳过] Klipper 扩展"
fi

# --- 2. printer_data 配置 ---
CFG_SRC="$REPO/config/modbus_rtu_io.cfg"
CFG_DST="$PRINTER_DATA/config/modbus_rtu_io.cfg"

if [[ $SKIP_CONFIG -eq 0 ]]; then
  [[ -d "$PRINTER_DATA/config" ]] || die "未找到 $PRINTER_DATA/config（请设置 PRINTER_DATA）"
  cp_f "$CFG_SRC" "$CFG_DST"
  echo ""
  echo ">>> 请在 printer.cfg 靠前位置加入（须在 mainsail.cfg 与 output_pin 之前或按说明调整顺序）:"
  echo "    [include modbus_rtu_io.cfg]"
  echo ""
else
  echo "[跳过] modbus_rtu_io.cfg"
fi

# --- 3. HTTP 静态文件（Moonraker 同机 nginx 反代时可访问 /printer/ API）---
HTTP_DIR="$PRINTER_DATA/http"
if [[ $SKIP_MAINSAIL -eq 0 ]]; then
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] mkdir -p $HTTP_DIR && cp mainsail/*.html mainsail/*.js -> $HTTP_DIR/"
  else
    install -d "$HTTP_DIR"
    for f in rs485_io_panel.html rs485_mainsail_route.js; do
      if [[ -f "$HTTP_DIR/$f" ]]; then
        cp -a "$HTTP_DIR/$f" "$HTTP_DIR/$f.bak.$(date +%Y%m%d%H%M%S)"
      fi
      cp -a "$REPO/mainsail/$f" "$HTTP_DIR/$f"
      echo "已安装: $HTTP_DIR/$f"
    done
    for f in sync_rs485_mainsail_navi.sh install_rs485_mainsail_embed.sh; do
      if [[ -f "$HTTP_DIR/$f" ]]; then
        cp -a "$HTTP_DIR/$f" "$HTTP_DIR/$f.bak.$(date +%Y%m%d%H%M%S)"
      fi
      cp -a "$REPO/scripts/$f" "$HTTP_DIR/$f"
      chmod +x "$HTTP_DIR/$f"
      echo "已安装: $HTTP_DIR/$f"
    done
  fi
fi

# --- 4. Mainsail 符号链接 + index.html 注入 ---
IDX="$MAINSAIL_ROOT/index.html"
RS_DIR="$MAINSAIL_ROOT/rs485"

if [[ $SKIP_MAINSAIL -eq 0 ]]; then
  [[ -f "$IDX" ]] || die "未找到 Mainsail: $IDX（请设置 MAINSAIL_ROOT）"

  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] mkdir -p $RS_DIR"
    echo "[dry-run] ln -sf $HTTP_DIR/rs485_io_panel.html $RS_DIR/"
    echo "[dry-run] ln -sf $HTTP_DIR/rs485_mainsail_route.js $RS_DIR/"
  else
    install -d "$RS_DIR"
    ln -sf "$HTTP_DIR/rs485_io_panel.html" "$RS_DIR/rs485_io_panel.html"
    ln -sf "$HTTP_DIR/rs485_mainsail_route.js" "$RS_DIR/rs485_mainsail_route.js"
    echo "符号链接: $RS_DIR -> $HTTP_DIR"
  fi

  if ! grep -q 'rs485_mainsail_route.js' "$IDX" 2>/dev/null; then
    if [[ $DRY_RUN -eq 1 ]]; then
      echo "[dry-run] sed 在 index.html 的 module 脚本后插入 rs485_mainsail_route.js"
    else
      sed -i '/<script type="module"/a\      <script defer src="/rs485/rs485_mainsail_route.js"></script>' "$IDX" || die "无法修改 $IDX，请手动插入 script 标签（见 README）"
      echo "已修改: $IDX（已插入 rs485_mainsail_route.js）"
    fi
  else
    echo "index.html 已包含 rs485_mainsail_route.js，跳过插入"
  fi

  # --- 5. navi.json ---
  THEME_DIR="$PRINTER_DATA/config/.theme"
  NAVI_DST="$THEME_DIR/navi.json"
  NAVI_EX="$REPO/config/navi.json.example"

  if [[ $DRY_RUN -eq 1 ]]; then
    echo "[dry-run] mkdir -p $THEME_DIR && 合并/复制 navi.json"
  else
    install -d "$THEME_DIR"
    if [[ ! -f "$NAVI_DST" ]]; then
      cp -a "$NAVI_EX" "$NAVI_DST"
      echo "已创建: $NAVI_DST"
    else
      if ! grep -q '"/rs485-io"' "$NAVI_DST" 2>/dev/null; then
        echo ""
        echo ">>> 已存在 $NAVI_DST，未自动合并。"
        echo "请手动将以下内容中的条目加入该文件（JSON 数组）:"
        cat "$NAVI_EX"
        echo ""
      else
        echo "navi.json 已含 /rs485-io，跳过"
      fi
    fi
  fi
else
  echo "[跳过] Mainsail 与 Web 面板"
fi

echo ""
echo "=========================================="
echo " 安装步骤完成。"
echo " 1) 若修改了 Klipper 扩展: 请 FIRMWARE_RESTART"
echo " 2) 浏览器硬刷新 Mainsail（Ctrl+F5），侧边栏应出现 RS485 IO"
echo " 3) 串口设备请编辑 $CFG_DST 中的 serial:"
echo "=========================================="
