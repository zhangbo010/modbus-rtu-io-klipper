# Modbus RTU 数字 IO + Mainsail 面板（Klipper）

**在 Klipper 中通过 USB-RS485 控制常见 8 路数字量输入/输出模块（Modbus RTU），并提供 Mainsail 内嵌网页面板（保留侧栏与顶栏）、G 代码命令、`output_pin` 映射及独立串口测试脚本的扩展。**

[![GitHub stars](https://img.shields.io/github/stars/zhangbo010/modbus-rtu-io-klipper?style=social)](https://github.com/zhangbo010/modbus-rtu-io-klipper/stargazers)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![GitHub last commit](https://img.shields.io/github/last-commit/zhangbo010/modbus-rtu-io-klipper)](https://github.com/zhangbo010/modbus-rtu-io-klipper/commits)

<p align="center">
  <a href="config/modbus_rtu_io.cfg">配置示例</a> ·
  <a href="config/printer.cfg.snippet">printer.cfg 片段</a> ·
  <a href="scripts/rs485_io_selftest.sh">串口自检脚本</a>
</p>

---

## 功能概览

- **主机侧 Modbus**：使用 `pyserial`，默认 **9600 8N1**，站号可配。
- **读 DI / 写 DO**：FC02 / FC01 / FC05 / FC0F（位序 **b0 = 第 1 路**）。
- **G 代码**：`QUERY_MODBUS_IO`、`SET_MODBUS_IO`、`SET_MODBUS_IO_MASK`。
- **像 MCU 引脚一样用**：`pin: modbus_rtu_io:do1` … `do8`（配合 `[output_pin]` + `SET_PIN`）。
- **对象状态**：`printer["modbus_rtu_io"]`：`di`/`do` 数组、`di_mask`/`do_mask`、`channels`。
- **Mainsail**：路由 `/rs485-io` + iframe；`sync_rs485_mainsail_navi.sh` 按是否启用 modbus 生成 `navi.json`。
- **串口自检**：不依赖 Klipper 的 `scripts/rs485_io_selftest.sh`。

---

## 支持状态

**版本**：1.1.0（依源 README 标注；仓库暂无 GitHub Release）。

| 形态 | 状态 | 说明 |
|---|---|---|
| Klipper 扩展 | 支持 | `klipper/extras/modbus_rtu_io.py`，复制到 `klippy/extras` |
| 8 路数字量输入/输出模块（Modbus RTU，USB-RS485） | 支持 | FC02 / FC01 / FC05 / FC0F，默认 9600 8N1，站号可配 |
| Mainsail 内嵌面板 | 支持 | 路由 `/rs485-io` + iframe，保留侧栏与顶栏 |
| 独立串口自检（不依赖 Klipper） | 支持 | `scripts/rs485_io_selftest.sh` 与 `scripts/rs485_io_test.sh` |
| `output_pin` 映射 | 支持 | `pin: modbus_rtu_io:do1` … `do8`（配合 `[output_pin]` + `SET_PIN`） |
| 无主板时使用 Linux MCU | 可选 | `config/optional_host_mcu.cfg.example`；`optional_serial: True` 时 RS485 打不开仅禁用 Modbus，不阻塞 Klipper 启动 |

> 状态依据源 README 描述，未独立复核。

---

## 快速开始

```bash
git clone https://github.com/zhangbo010/modbus-rtu-io-klipper.git
cd modbus-rtu-io-klipper
chmod +x install.sh
./install.sh
```

然后在 `printer.cfg` **靠前位置**加入（须在 `[include mainsail.cfg]` 与任何 `pin: modbus_rtu_io:do*` 之前）：

```ini
[include modbus_rtu_io.cfg]
```

再执行 **FIRMWARE_RESTART**（或重启 Klipper），浏览器对 Mainsail **硬刷新 Ctrl+F5**。

非默认路径安装、手动步骤、配置要点与排错见下文「使用指南」；配置片段见 [config/modbus_rtu_io.cfg](config/modbus_rtu_io.cfg) 与 [config/printer.cfg.snippet](config/printer.cfg.snippet)。

---

## 技术栈

| 类别 | 技术 |
|---|---|
| 固件扩展 | Klipper（`klippy/extras`） |
| 串口 / 协议 | Modbus RTU over USB-RS485；Python `pyserial`；FC01 / FC02 / FC05 / FC0F |
| API | Moonraker（`/printer/objects/query`、`/printer/gcode/script`） |
| 网页前端 | Mainsail（Vue Router `/rs485-io` 路由、iframe 控制页、`navi.json` 导航） |
| 反向代理 | nginx（同源反代到 Moonraker，无需单独配置 CORS） |
| 脚本 | Bash（`install.sh`、`pack_release.sh`、`scripts/*.sh`）、Python（`scripts/rs485_io_test.py`） |

---

## 使用指南

### 概述

**版本**：1.1.0　**维护者**：[@zhangbo010](https://github.com/zhangbo010)

在 **Klipper** 中通过 **USB-RS485** 控制常见 **8 路数字量输入/输出**模块（Modbus RTU），并提供 **Mainsail** 内嵌网页面板（保留侧栏与顶栏）、G 代码命令、`output_pin` 映射及独立串口测试脚本。

### 能力一览

| 能力 | 说明 |
|------|------|
| 主机侧 Modbus | 使用 `pyserial`，默认 **9600 8N1**，站号可配 |
| 读 DI / 写 DO | FC02 / FC01 / FC05 / FC0F（位序 **b0 = 第 1 路**） |
| G 代码 | `QUERY_MODBUS_IO`、`SET_MODBUS_IO`、`SET_MODBUS_IO_MASK` |
| 像 MCU 引脚一样用 | `pin: modbus_rtu_io:do1` … `do8`（配合 `[output_pin]` + `SET_PIN`） |
| 对象状态 | `printer["modbus_rtu_io"]`：`di`/`do` 数组、`di_mask`/`do_mask`、`channels` |
| Mainsail | 路由 `/rs485-io` + iframe；`sync_rs485_mainsail_navi.sh` 按是否启用 modbus 生成 `navi.json` |
| 串口自检 | 不依赖 Klipper 的 `scripts/rs485_io_selftest.sh` |

### 仓库结构

```
modbus-rtu-io-klipper/
├── README.md
├── LICENSE
├── install.sh              # 一键安装
├── pack_release.sh         # 打 zip 包（发 Release 用）
├── klipper/extras/
│   └── modbus_rtu_io.py    # Klipper 扩展（复制到 klippy/extras）
├── config/
│   ├── modbus_rtu_io.cfg   # 模块与宏示例
│   ├── navi.json.example   # Mainsail 自定义导航示例
│   ├── printer.cfg.snippet # 写入 printer.cfg 的片段说明
│   └── optional_host_mcu.cfg.example  # 无主板时用 Linux MCU（可选）
├── mainsail/
│   ├── rs485_io_panel.html # 控制页（iframe 内加载）
│   └── rs485_mainsail_route.js  # 向 Vue Router 注册 /rs485-io
└── scripts/
    ├── rs485_io_test.py    # 独立 Modbus 测试
    ├── rs485_io_test.sh
    ├── rs485_io_selftest.sh
    ├── sync_rs485_mainsail_navi.sh   # 按 printer.cfg 生成 .theme/navi.json
    └── install_rs485_mainsail_embed.sh  # Mainsail 更新后重新嵌入 /rs485-io
```

### 依赖

- **Klipper**（含 `klippy/extras`）
- **Moonraker**（提供 `/printer/objects/query` 等 HTTP API；通常与 nginx 同机反代）
- **Mainsail**（静态文件目录，内含 `index.html`）
- Python **pyserial**（Klipper 运行环境一般已带；独立测试脚本需 `python3` + `pyserial`）

### 一键安装

```bash
git clone https://github.com/zhangbo010/modbus-rtu-io-klipper.git
cd modbus-rtu-io-klipper
chmod +x install.sh
./install.sh
```

非默认路径（常见于 KIAUH）：

```bash
export KLIPPER_HOME=/home/pi/klipper
export PRINTER_DATA=/home/pi/printer_data
export MAINSAIL_ROOT=/home/pi/mainsail
./install.sh
```

仅查看将要执行的操作：

```bash
./install.sh --dry-run
```

只安装 Klipper 扩展、不碰 Mainsail：

```bash
./install.sh --skip-mainsail
```

**安装脚本会：**

1. 拷贝 `modbus_rtu_io.py` → `$KLIPPER_HOME/klippy/extras/`
2. 拷贝 `modbus_rtu_io.cfg` → `$PRINTER_DATA/config/`（已有则备份为 `.bak.时间戳`）
3. 拷贝网页文件 → `$PRINTER_DATA/http/`（`rs485_io_panel.html`、`rs485_mainsail_route.js`）
4. 在 `$MAINSAIL_ROOT/rs485/` 下建立指向上述文件的符号链接
5. 若 `index.html` 尚未包含 `rs485_mainsail_route.js`，则自动插入 `<script defer>`
6. 若不存在 `config/.theme/navi.json`，则从 `navi.json.example` 创建；若已存在则提示合并

**你必须手动完成：**

在 `printer.cfg` **靠前位置**加入（须在 `[include mainsail.cfg]` 与任何 `pin: modbus_rtu_io:do*` 之前）：

```ini
[include modbus_rtu_io.cfg]
```

详细顺序说明见下文「配置要点」。

然后执行 **FIRMWARE_RESTART**（或重启 Klipper），浏览器对 Mainsail **硬刷新 Ctrl+F5**。

### 手动安装（概要）

1. 复制 `klipper/extras/modbus_rtu_io.py` → `$KLIPPER_HOME/klippy/extras/`
2. 复制 `config/modbus_rtu_io.cfg` → `$PRINTER_DATA/config/`，编辑 `serial:` 等参数
3. 复制 `mainsail/*.html` 与 `*.js` → `$PRINTER_DATA/http/`
4. `ln -sf` 上述文件到 `$MAINSAIL_ROOT/rs485/`
5. 编辑 `$MAINSAIL_ROOT/index.html`，在主 `module` 脚本下一行加入：
   ```html
   <script defer src="/rs485/rs485_mainsail_route.js"></script>
   ```
6. 创建或合并 `$PRINTER_DATA/config/.theme/navi.json`（参考 `config/navi.json.example`）

### 配置要点（include 顺序）

`[modbus_rtu_io]` 必须在 **`register_chip`** 完成之后再解析依赖它的段，否则会出现：

`Unknown pin chip name 'modbus_rtu_io'`。

推荐顺序示例：

```ini
[include modbus_rtu_io.cfg]
[include mainsail.cfg]

# 此处再写 output_pin，pin 使用 modbus_rtu_io:doN
# [output_pin 某阀门]
# pin: modbus_rtu_io:do1
```

更多片段见 `config/printer.cfg.snippet`。

### G 代码命令

| 命令 | 说明 |
|------|------|
| `QUERY_MODBUS_IO` | 读 DI/DO，并打印到终端 |
| `SET_MODBUS_IO CHANNEL=1 VALUE=1` | 单路 DO（通道 1…8） |
| `SET_MODBUS_IO_MASK MASK=0x85` | 多路 DO 位掩码（b0=第 1 路） |

配置项 `optional_serial: True` 时：RS485 打不开仅禁用 Modbus，**不**阻塞 Klipper 启动（主板 MCU 仍须正常）。

### 命令行独立测试（无 Klipper）

```bash
cd scripts
pip install pyserial   # 若尚未安装
./rs485_io_selftest.sh /dev/ttyUSB0 1
```

或：

```bash
./rs485_io_test.sh --help
```

### Mainsail 与 nginx

面板页通过 **同源** 请求 `/printer/objects/query`、`/printer/gcode/script`（与 Mainsail 相同，多数由 nginx 反代到 Moonraker），**无需**单独配置 CORS。

若 Mainsail 更新后 **侧栏 RS485 又变成整页跳出** 或 **iframe 失效**：重新执行 `./install.sh`（或仅检查 `index.html` 是否仍包含 `rs485_mainsail_route.js`）。

### 常见问题

| 现象 | 处理 |
|------|------|
| `No module named serial` | 安装 `python3-serial` 或确保 Klipper 虚拟环境含 pyserial |
| `Unknown pin chip name` | 调整 `include` 顺序，见上文 |
| `mcu` 无法连接 | 主板必须在线；仅测 RS485 时可用 `optional_host_mcu.cfg.example` 思路或先修串口 |
| 侧栏无「RS485 IO」 | 检查 `config/.theme/navi.json`；刷新/清缓存；确认 `install.sh` 已执行 |
| 宏不显示 | Mainsail 界面设置、Klipper 是否 ready 等（见各版本文档） |

### 打包发布（GitHub Release）

在仓库根目录：

```bash
./pack_release.sh 1.0.0
# 优先生成 /tmp/modbus-rtu-io-klipper-1.0.0.zip；若系统无 zip 命令则生成 .tar.gz
```

将压缩包上传到 GitHub **Releases** 即可。

### 发布到 GitHub 仓库（首次）

```bash
cd modbus-rtu-io-klipper
git init
git add .
git commit -m "chore: initial release modbus-rtu-io-klipper v1.0.0"
git branch -M main
git remote add origin https://github.com/zhangbo010/modbus-rtu-io-klipper.git
git push -u origin main
git tag v1.0.0
git push origin v1.0.0
```

### 许可证与使用边界

Klipper 扩展 `modbus_rtu_io.py` 与仓库文档遵循 **GPLv3**（见 `LICENSE`）。使用前请遵守 Klipper 与硬件厂商相关许可。

完整许可证正文见 <https://www.gnu.org/licenses/gpl-3.0.html>。

### 致谢

- [Klipper](https://www.klipper3d.org/)
- [Mainsail](https://github.com/mainsail-crew/mainsail)
- [Moonraker](https://github.com/Arksine/moonraker)

---

## 贡献

欢迎通过 [Issues](https://github.com/zhangbo010/modbus-rtu-io-klipper/issues) 反馈问题，或提交 Pull Request。改动安装器后可用 `./install.sh --dry-run` 查看将要执行的操作；涉及硬件的改动，请在说明中写明模块、串口与验证结果。

---

## 许可证

Klipper 扩展 `modbus_rtu_io.py` 与仓库文档遵循 **GPLv3**（见 [LICENSE](LICENSE)）。使用前请遵守 Klipper 与硬件厂商相关许可。

完整许可证正文见 <https://www.gnu.org/licenses/gpl-3.0.html>。

---

## 作者

[zhangbo010](https://github.com/zhangbo010)

---

## 贡献者

<a href="https://github.com/zhangbo010/modbus-rtu-io-klipper/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=zhangbo010/modbus-rtu-io-klipper" alt="贡献者" />
</a>

---

## 安全致谢

如发现安全问题，请通过 [GitHub Security Advisories](https://github.com/zhangbo010/modbus-rtu-io-klipper/security/advisories/new) 向维护者负责披露，勿在公开 Issue 中直接贴出可利用细节。

---

<p align="center">
  <a href="https://github.com/zhangbo010/modbus-rtu-io-klipper">GitHub 仓库</a> ·
  <a href="https://github.com/zhangbo010/modbus-rtu-io-klipper/issues">Issues</a> ·
  <a href="config/navi.json.example">导航示例</a>
</p>

---

## 星标历史

<a href="https://star-history.com/#zhangbo010/modbus-rtu-io-klipper&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=zhangbo010/modbus-rtu-io-klipper&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=zhangbo010/modbus-rtu-io-klipper&type=Date" />
    <img alt="星标历史" src="https://api.star-history.com/svg?repos=zhangbo010/modbus-rtu-io-klipper&type=Date" />
  </picture>
</a>
