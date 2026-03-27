#!/usr/bin/env python3
"""
USB-RS485 / 串口 I/O 模块通讯测试（常见为 Modbus RTU）。
默认波特率 9600，与多数模块一致；若不符可用 -b 指定。

依赖: pip install pyserial
  若系统无 pip: sudo apt install python3-pip 后执行 pip install pyserial

常见 8 路 DI/DO 模块（与本手册一致，站号 1、9600 8N1）:
  # 读 8 路数字量输入 FC02，起始地址 0，对应 PLC 10001-10008
  python3 rs485_io_test.py -p /dev/ttyUSB0 --read-inputs 0 -c 8
  # 读 8 路输出状态 FC01，起始地址 0，对应 PLC 00001-00008
  python3 rs485_io_test.py -p /dev/ttyUSB0 --read-coils 0 -c 8
  # 写第 7 路输出 ON：线圈地址 6（手册通道 7 = 地址 0x0006）
  python3 rs485_io_test.py -p /dev/ttyUSB0 --write-coil 6 --value 1
  # 同时开 1、3、8 路：位掩码 0x85 = 10000101（b7=通8 … b0=通1）
  python3 rs485_io_test.py -p /dev/ttyUSB0 --write-coils-mask 0x85
  # 扫描从站（默认用 FC02，因纯 IO 模块常无保持寄存器）
  python3 rs485_io_test.py -p /dev/ttyUSB0 --scan-slaves

其它示例见 --help。
"""

from __future__ import annotations

import argparse
import struct
import sys
import time


def crc16_modbus(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


def build_read_holding_registers(slave: int, start: int, count: int) -> bytes:
    pdu = bytes([slave & 0xFF, 0x03, (start >> 8) & 0xFF, start & 0xFF, (count >> 8) & 0xFF, count & 0xFF])
    c = crc16_modbus(pdu)
    return pdu + struct.pack("<H", c)


def build_read_coils(slave: int, start: int, count: int) -> bytes:
    pdu = bytes([slave & 0xFF, 0x01, (start >> 8) & 0xFF, start & 0xFF, (count >> 8) & 0xFF, count & 0xFF])
    c = crc16_modbus(pdu)
    return pdu + struct.pack("<H", c)


def build_read_discrete_inputs(slave: int, start: int, count: int) -> bytes:
    pdu = bytes([slave & 0xFF, 0x02, (start >> 8) & 0xFF, start & 0xFF, (count >> 8) & 0xFF, count & 0xFF])
    c = crc16_modbus(pdu)
    return pdu + struct.pack("<H", c)


def build_read_input_registers(slave: int, start: int, count: int) -> bytes:
    pdu = bytes([slave & 0xFF, 0x04, (start >> 8) & 0xFF, start & 0xFF, (count >> 8) & 0xFF, count & 0xFF])
    c = crc16_modbus(pdu)
    return pdu + struct.pack("<H", c)


def build_write_single_register(slave: int, address: int, value: int) -> bytes:
    pdu = bytes(
        [slave & 0xFF, 0x06, (address >> 8) & 0xFF, address & 0xFF, (value >> 8) & 0xFF, value & 0xFF]
    )
    c = crc16_modbus(pdu)
    return pdu + struct.pack("<H", c)


def build_write_single_coil(slave: int, address: int, on: bool) -> bytes:
    val = 0xFF00 if on else 0x0000
    pdu = bytes([slave & 0xFF, 0x05, (address >> 8) & 0xFF, address & 0xFF, (val >> 8) & 0xFF, val & 0xFF])
    c = crc16_modbus(pdu)
    return pdu + struct.pack("<H", c)


def build_write_multiple_coils(slave: int, start: int, coil_count: int, data: bytes) -> bytes:
    """FC0F 写多线圈；data 为位打包，bit0=起始线圈，8 路共 1 字节。"""
    need = (coil_count + 7) // 8
    if len(data) < need:
        raise ValueError(f"线圈数据需 {need} 字节，实际 {len(data)}")
    data = data[:need]
    pdu = bytes([slave & 0xFF, 0x0F]) + struct.pack(">HHB", start, coil_count, len(data)) + data
    c = crc16_modbus(pdu)
    return pdu + struct.pack("<H", c)


def verify_response_crc(frame: bytes) -> bool:
    if len(frame) < 4:
        return False
    body, crc_rx = frame[:-2], struct.unpack("<H", frame[-2:])[0]
    return crc16_modbus(body) == crc_rx


def parse_read_holding_response(frame: bytes) -> tuple[int, list[int]]:
    """返回 (功能码, 寄存器值列表) 或抛错。"""
    if len(frame) < 5:
        raise ValueError(f"应答过短: {frame.hex()}")
    slave, fc = frame[0], frame[1]
    if fc & 0x80:
        exc = frame[2] if len(frame) > 2 else -1
        raise RuntimeError(f"Modbus 异常应答 slave={slave} 异常码={exc}")
    byte_count = frame[2]
    data = frame[3 : 3 + byte_count]
    if len(data) != byte_count:
        raise ValueError("字节数与数据不符")
    if not verify_response_crc(frame):
        raise ValueError("CRC 校验失败")
    regs = []
    for i in range(0, len(data), 2):
        regs.append(struct.unpack(">H", data[i : i + 2])[0])
    return fc, regs


def parse_read_bits_response(frame: bytes) -> tuple[int, bytes]:
    if len(frame) < 5:
        raise ValueError(f"应答过短: {frame.hex()}")
    slave, fc = frame[0], frame[1]
    if fc & 0x80:
        exc = frame[2] if len(frame) > 2 else -1
        raise RuntimeError(f"Modbus 异常应答 slave={slave} 异常码={exc}")
    byte_count = frame[2]
    data = frame[3 : 3 + byte_count]
    if not verify_response_crc(frame):
        raise ValueError("CRC 校验失败")
    return fc, data


def parse_write_multiple_response(frame: bytes) -> None:
    """FC0F 正常应答 8 字节。"""
    if len(frame) < 8:
        raise ValueError(f"应答过短: {frame.hex()}")
    slave, fc = frame[0], frame[1]
    if fc & 0x80:
        exc = frame[2] if len(frame) > 2 else -1
        raise RuntimeError(f"Modbus 异常应答 slave={slave} 异常码={exc}")
    if fc != 0x0F:
        raise ValueError(f"功能码不符: 期望 0x0F 收到 {fc:#04x}")
    if not verify_response_crc(frame):
        raise ValueError("CRC 校验失败")


def parse_write_single_response(frame: bytes, expect_fc: int) -> None:
    """FC05/06 正常应答为请求回显，共 8 字节。"""
    if len(frame) < 5:
        raise ValueError(f"应答过短: {frame.hex()}")
    slave, fc = frame[0], frame[1]
    if fc & 0x80:
        exc = frame[2] if len(frame) > 2 else -1
        raise RuntimeError(f"Modbus 异常应答 slave={slave} 异常码={exc}")
    if fc != expect_fc:
        raise ValueError(f"功能码不符: 期望 {expect_fc} 收到 {fc}")
    if len(frame) < 8:
        raise ValueError("写应答长度异常")
    if not verify_response_crc(frame):
        raise ValueError("CRC 校验失败")


def decode_8channel_mask(first_byte: int, prefix: str) -> None:
    """手册：1 字节内 b0=通道1 … b7=通道8（与标准 Modbus 线圈打包一致）。"""
    names = []
    for ch in range(1, 9):
        on = (first_byte >> (ch - 1)) & 1
        names.append(f"{prefix}{ch}:{'1' if on else '0'}")
    print(f"  按通道: {'  '.join(names)}")


def hex_to_bytes(s: str) -> bytes:
    parts = s.replace(",", " ").split()
    return bytes(int(x, 16) for x in parts if x.strip())


def list_serial_ports() -> None:
    try:
        from serial.tools import list_ports
    except ImportError:
        print("需要安装 pyserial: python3 -m pip install pyserial", file=sys.stderr)
        sys.exit(1)
    ports = list_ports.comports()
    if not ports:
        print("未发现串口设备。请检查 USB-485 是否插入、驱动是否加载。")
        return
    for p in ports:
        print(f"{p.device}\t{p.description}")


def read_response(ser, settle_s: float = 0.05) -> bytes:
    """读取一帧：先发后短暂等待，再按长度或超时收齐。"""
    time.sleep(settle_s)
    buf = bytearray()
    deadline = time.monotonic() + max(ser.timeout or 0.5, 0.3)
    while time.monotonic() < deadline:
        if ser.in_waiting:
            buf += ser.read(ser.in_waiting)
            if len(buf) >= 2 and not (buf[1] & 0x80) and buf[1] in (5, 6, 0x0F):
                if len(buf) >= 8:
                    break
            elif len(buf) >= 3 and not (buf[1] & 0x80) and buf[1] in (1, 2, 3, 4):
                need = 5 + buf[2]
                if len(buf) >= need:
                    break
            elif len(buf) >= 3 and (buf[1] & 0x80):
                if len(buf) >= 5:
                    break
        elif buf:
            break
        time.sleep(0.005)
    return bytes(buf)


def scan_slaves(
    ser,
    scan_fc: int,
    addr: int,
    count: int,
    start: int,
    end: int,
) -> list[int]:
    """用 FC01/02/03 读 1 次探测在线从站（纯 IO 模块请用 scan_fc=2）。"""
    found: list[int] = []
    old_timeout = ser.timeout
    ser.timeout = min(0.2, old_timeout or 0.2)
    try:
        for sid in range(start, end + 1):
            if scan_fc == 3:
                req = build_read_holding_registers(sid, addr, count)
            elif scan_fc == 2:
                req = build_read_discrete_inputs(sid, addr, count)
            elif scan_fc == 1:
                req = build_read_coils(sid, addr, count)
            else:
                raise ValueError(f"不支持的 scan_fc={scan_fc}")
            ser.reset_input_buffer()
            ser.write(req)
            ser.flush()
            resp = read_response(ser, settle_s=0.02)
            if not resp:
                continue
            try:
                if scan_fc == 3:
                    parse_read_holding_response(resp)
                else:
                    parse_read_bits_response(resp)
            except (ValueError, RuntimeError):
                continue
            found.append(sid)
            print(f"  发现从站地址: {sid}  应答: {resp.hex(' ')}")
    finally:
        ser.timeout = old_timeout
    return found


def main() -> None:
    ap = argparse.ArgumentParser(description="USB-RS485 Modbus RTU 通讯测试")
    ap.add_argument("--list", action="store_true", help="列出串口")
    ap.add_argument("-p", "--port", default="/dev/ttyUSB0", help="串口设备，如 /dev/ttyUSB0")
    ap.add_argument(
        "-b",
        "--baud",
        type=int,
        default=9600,
        help="波特率，默认 9600；常见 19200/38400/115200",
    )
    ap.add_argument("-s", "--slave", type=int, default=1, help="从站地址 1-247")
    ap.add_argument("--parity", choices=["N", "E", "O"], default="N", help="校验位")
    ap.add_argument("--stopbits", type=int, choices=[1, 2], default=1)
    ap.add_argument("-t", "--timeout", type=float, default=0.5, help="读超时(秒)")

    ap.add_argument("--read-holding", type=int, metavar="ADDR", help="读保持寄存器起始地址 (FC03)")
    ap.add_argument("--read-input-regs", type=int, metavar="ADDR", help="读输入寄存器 (FC04)")
    ap.add_argument("--read-coils", type=int, metavar="ADDR", help="读线圈 (FC01)")
    ap.add_argument("--read-inputs", type=int, metavar="ADDR", help="读离散输入 (FC02)")
    ap.add_argument("-c", "--count", type=int, default=1, help="寄存器个数或线圈/输入个数")

    ap.add_argument("--write-holding", type=int, metavar="ADDR", help="写单个保持寄存器 (FC06)，需配合 --value")
    ap.add_argument("--write-coil", type=int, metavar="ADDR", help="写单个线圈 (FC05)，需配合 --value 0 或 1")
    ap.add_argument(
        "--write-coils-mask",
        default=None,
        metavar="MASK",
        help="FC0F 一次写 8 路输出，掩码 0-255（如 133 或 0x85 对应开 1/3/8 路）",
    )
    ap.add_argument("--value", type=int, help="寄存器写入值 0-65535，或线圈 0/1")

    ap.add_argument(
        "--scan-slaves",
        action="store_true",
        help="扫描从站 (默认 FC02 读 1 点离散输入；纯 IO 模块无保持寄存器时请用此项而非 FC03)",
    )
    ap.add_argument("--scan-fc", type=int, choices=[1, 2, 3], default=2, metavar="N", help="1=读线圈 2=读离散输入 3=读保持寄存器")
    ap.add_argument("--scan-from", type=int, default=1, metavar="N", help="扫描起始站号")
    ap.add_argument("--scan-to", type=int, default=32, metavar="N", help="扫描结束站号")
    ap.add_argument(
        "--scan-reg",
        type=int,
        default=0,
        metavar="ADDR",
        help="扫描时起始地址 (FC01/02/03 共用，一般为 0)",
    )

    ap.add_argument("--raw-send", type=str, metavar="HEX", help='发送十六进制，空格分隔，如 "01 03 00 00 00 01"（若未含 CRC 请自行补全）')

    args = ap.parse_args()

    if args.list:
        list_serial_ports()
        return

    has_modbus = sum(
        1
        for x in (
            args.read_holding is not None,
            args.read_input_regs is not None,
            args.read_coils is not None,
            args.read_inputs is not None,
            args.raw_send,
            args.scan_slaves,
            args.write_holding is not None,
            args.write_coil is not None,
            args.write_coils_mask is not None,
        )
        if x
    )
    if has_modbus == 0:
        ap.print_help()
        print(
            "\n请指定 --read-holding / --read-input-regs / --read-coils / --read-inputs / "
            "--write-holding / --write-coil / --write-coils-mask / --scan-slaves 或 --raw-send",
            file=sys.stderr,
        )
        sys.exit(1)

    import serial

    ser = serial.Serial()
    ser.port = args.port
    ser.baudrate = args.baud
    ser.bytesize = 8
    ser.parity = {"N": serial.PARITY_NONE, "E": serial.PARITY_EVEN, "O": serial.PARITY_ODD}[args.parity]
    ser.stopbits = serial.STOPBITS_TWO if args.stopbits == 2 else serial.STOPBITS_ONE
    ser.timeout = args.timeout
    ser.write_timeout = args.timeout

    if args.write_holding is not None and args.value is None:
        print("--write-holding 需要同时指定 --value", file=sys.stderr)
        sys.exit(1)
    if args.write_coil is not None:
        if args.value is None:
            print("--write-coil 需要同时指定 --value 0 或 1", file=sys.stderr)
            sys.exit(1)
        if args.value not in (0, 1):
            print("--write-coil 的 --value 仅支持 0 或 1", file=sys.stderr)
            sys.exit(1)
    if args.write_holding is not None and not (0 <= args.value <= 65535):
        print("--value 须在 0-65535", file=sys.stderr)
        sys.exit(1)
    coils_mask_val: int | None = None
    if args.write_coils_mask is not None:
        try:
            coils_mask_val = int(str(args.write_coils_mask).strip(), 0)
        except ValueError:
            print("--write-coils-mask 须为整数或 0x 前缀十六进制", file=sys.stderr)
            sys.exit(1)
        if not (0 <= coils_mask_val <= 255):
            print("--write-coils-mask 须在 0-255", file=sys.stderr)
            sys.exit(1)

    try:
        ser.open()
    except serial.SerialException as e:
        print(f"无法打开 {args.port}: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"已打开 {args.port} {args.baud} {args.parity}{args.stopbits} 从站={args.slave}")

    try:
        if args.raw_send:
            payload = hex_to_bytes(args.raw_send)
            ser.reset_input_buffer()
            ser.write(payload)
            ser.flush()
            print(f"发送 ({len(payload)} B): {payload.hex(' ')}")
            resp = read_response(ser)
            print(f"接收 ({len(resp)} B): {resp.hex(' ')}")
            if resp and verify_response_crc(resp):
                print("CRC: OK")
            elif resp:
                print("CRC: 未通过或长度不足（自定义帧可忽略）")
            return

        if args.scan_slaves:
            fc_name = {1: "FC01 读线圈", 2: "FC02 读离散输入", 3: "FC03 读保持寄存器"}[args.scan_fc]
            print(f"扫描从站 {args.scan_from}-{args.scan_to}，{fc_name}，起始地址 [{args.scan_reg}] 数量 1 ...")
            found = scan_slaves(ser, args.scan_fc, args.scan_reg, 1, args.scan_from, args.scan_to)
            if found:
                print(f"共发现 {len(found)} 个从站: {found}")
            else:
                print("未发现应答从站（可尝试改波特率、--scan-fc 3 若模块有保持寄存器、接线 A/B、终端电阻）。")

        if coils_mask_val is not None:
            req = build_write_multiple_coils(args.slave, 0, 8, bytes([coils_mask_val]))
            ser.reset_input_buffer()
            ser.write(req)
            ser.flush()
            print(f"请求 FC0F (写 8 路线圈): {req.hex(' ')}")
            resp = read_response(ser)
            print(f"应答: {resp.hex(' ')}")
            parse_write_multiple_response(resp)
            print(f"写多线圈成功；掩码=0x{coils_mask_val:02X} ({coils_mask_val})")
            decode_8channel_mask(coils_mask_val, "DO")

        if args.write_holding is not None:
            req = build_write_single_register(args.slave, args.write_holding, args.value)
            ser.reset_input_buffer()
            ser.write(req)
            ser.flush()
            print(f"请求 FC06: {req.hex(' ')}")
            resp = read_response(ser)
            print(f"应答: {resp.hex(' ')}")
            parse_write_single_response(resp, 0x06)
            print("写保持寄存器成功 (CRC OK)。")

        if args.write_coil is not None:
            req = build_write_single_coil(args.slave, args.write_coil, bool(args.value))
            ser.reset_input_buffer()
            ser.write(req)
            ser.flush()
            print(f"请求 FC05: {req.hex(' ')}")
            resp = read_response(ser)
            print(f"应答: {resp.hex(' ')}")
            parse_write_single_response(resp, 0x05)
            print("写线圈成功 (CRC OK)。")

        if args.read_holding is not None:
            req = build_read_holding_registers(args.slave, args.read_holding, args.count)
            ser.reset_input_buffer()
            ser.write(req)
            ser.flush()
            print(f"请求 FC03: {req.hex(' ')}")
            resp = read_response(ser)
            print(f"应答: {resp.hex(' ')}")
            if not resp:
                print("无数据返回：检查接线 A/B、终端电阻、波特率/站号、从站是否上电。")
                return
            _, regs = parse_read_holding_response(resp)
            for i, v in enumerate(regs):
                print(f"  寄存器 {args.read_holding + i} = {v} (0x{v:04X})")

        if args.read_input_regs is not None:
            req = build_read_input_registers(args.slave, args.read_input_regs, args.count)
            ser.reset_input_buffer()
            ser.write(req)
            ser.flush()
            print(f"请求 FC04: {req.hex(' ')}")
            resp = read_response(ser)
            print(f"应答: {resp.hex(' ')}")
            if not resp:
                print("无数据返回。")
            else:
                _, regs = parse_read_holding_response(resp)
                for i, v in enumerate(regs):
                    print(f"  输入寄存器 {args.read_input_regs + i} = {v} (0x{v:04X})")

        if args.read_coils is not None:
            req = build_read_coils(args.slave, args.read_coils, args.count)
            ser.reset_input_buffer()
            ser.write(req)
            ser.flush()
            print(f"请求 FC01: {req.hex(' ')}")
            resp = read_response(ser)
            print(f"应答: {resp.hex(' ')}")
            if not resp:
                print("无数据返回。")
                return
            _, data = parse_read_bits_response(resp)
            print(f"  线圈状态原始字节: {data.hex(' ')}")
            if data and args.count <= 8:
                decode_8channel_mask(data[0], "DO")

        if args.read_inputs is not None:
            req = build_read_discrete_inputs(args.slave, args.read_inputs, args.count)
            ser.reset_input_buffer()
            ser.write(req)
            ser.flush()
            print(f"请求 FC02: {req.hex(' ')}")
            resp = read_response(ser)
            print(f"应答: {resp.hex(' ')}")
            if not resp:
                print("无数据返回。")
                return
            _, data = parse_read_bits_response(resp)
            print(f"  离散输入原始字节: {data.hex(' ')}")
            if data and args.count <= 8:
                decode_8channel_mask(data[0], "DI")

    finally:
        ser.close()


if __name__ == "__main__":
    main()
