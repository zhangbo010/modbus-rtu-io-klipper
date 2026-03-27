# Modbus RTU 数字量 IO（USB-RS485 等），主机侧 pyserial 通讯
#
# Copyright (C) 2025
#
# This file may be distributed under the terms of the GNU GPLv3 license.
import logging
import struct
import time

import pins
import serial
from serial import SerialException


def _crc16_modbus(data):
    crc = 0xFFFF
    for b in bytearray(data):
        crc ^= b
        for _ in range(8):
            if crc & 1:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return crc & 0xFFFF


class ModbusRtuIo:
    def __init__(self, config):
        self.printer = config.get_printer()
        # 须最先执行：若其它段（如 output_pin）在本段之前解析会报 Unknown chip
        ppins = self.printer.lookup_object("pins")
        ppins.register_chip("modbus_rtu_io", self)
        self.reactor = self.printer.get_reactor()
        self.serial_port = config.get("serial")
        self.baud = config.getint("baud", 9600)
        self.slave = config.getint("slave", 1, minval=1, maxval=247)
        self.parity = config.getchoice("parity", ["N", "E", "O"], "N")
        self.stopbits = config.getint("stopbits", 1, minval=1, maxval=2)
        self.channels = config.getint("channels", 8, minval=1, maxval=64)
        self.poll_interval = config.getfloat("poll_interval", 0., minval=0.)
        # True: RS485 打开失败时仅记录警告，不阻止 Klipper 启动（仅当 MCU 已连上时有效）
        self.optional_serial = config.getboolean("optional_serial", False)

        self.ser = None
        self.disabled = False
        self.di_mask = 0
        self.do_mask = 0
        self.poll_timer = None
        self._digital_outs = []

        self.gcode = self.printer.lookup_object("gcode")
        self.gcode.register_command(
            "QUERY_MODBUS_IO",
            self.cmd_QUERY_MODBUS_IO,
            True,
            desc=self.cmd_QUERY_MODBUS_IO_help,
        )
        self.gcode.register_command(
            "SET_MODBUS_IO",
            self.cmd_SET_MODBUS_IO,
            True,
            desc=self.cmd_SET_MODBUS_IO_help,
        )
        self.gcode.register_command(
            "SET_MODBUS_IO_MASK",
            self.cmd_SET_MODBUS_IO_MASK,
            True,
            desc=self.cmd_SET_MODBUS_IO_MASK_help,
        )

        self.printer.add_object("modbus_rtu_io", self)
        self.printer.register_event_handler("klippy:connect", self._handle_connect)
        self.printer.register_event_handler("klippy:disconnect", self._handle_disconnect)
        self.printer.register_event_handler("klippy:shutdown", self._handle_shutdown)

    def setup_pin(self, pin_type, pin_params):
        if pin_type == "digital_out":
            return ModbusDigitalOut(self, pin_params)
        raise pins.error(
            "modbus_rtu_io 仅支持 digital_out，引脚名 do1..do%d"
            % (self.channels,)
        )

    def register_digital_out(self, mdo):
        self._digital_outs.append(mdo)

    def _handle_shutdown(self):
        if self.disabled or self.ser is None:
            return
        for mdo in self._digital_outs:
            try:
                mdo.apply_shutdown_value()
            except Exception:
                logging.exception("modbus_rtu_io: shutdown 写 DO 失败")

    def _open_serial(self):
        parity_map = {
            "N": serial.PARITY_NONE,
            "E": serial.PARITY_EVEN,
            "O": serial.PARITY_ODD,
        }
        stop = serial.STOPBITS_TWO if self.stopbits == 2 else serial.STOPBITS_ONE
        self.ser = serial.Serial(
            port=self.serial_port,
            baudrate=self.baud,
            bytesize=serial.EIGHTBITS,
            parity=parity_map[self.parity],
            stopbits=stop,
            timeout=0.5,
            write_timeout=0.5,
        )

    def _handle_connect(self):
        try:
            self._open_serial()
        except (SerialException, OSError) as e:
            if self.optional_serial:
                self.disabled = True
                logging.warning(
                    "modbus_rtu_io: 未打开串口 %s (%s)，已禁用 Modbus 功能"
                    % (self.serial_port, str(e))
                )
                return
            raise self.printer.config_error(
                "modbus_rtu_io: 无法打开串口 %s: %s" % (self.serial_port, str(e))
            )
        logging.info(
            "modbus_rtu_io: 已连接 %s %d %s%d"
            % (self.serial_port, self.baud, self.parity, self.stopbits)
        )
        for mdo in self._digital_outs:
            try:
                mdo.apply_start_value()
            except Exception as e:
                logging.warning("modbus_rtu_io: 初始 DO 电平失败: %s", str(e))
        self._refresh_state()
        if self.poll_interval > 0.0:
            self.poll_timer = self.reactor.register_timer(self._poll_timer)
            self.reactor.update_timer(self.poll_timer, self.reactor.NOW)

    def _handle_disconnect(self):
        if self.poll_timer is not None:
            self.reactor.unregister_timer(self.poll_timer)
            self.poll_timer = None
        if self.ser is not None:
            self.ser.close()
            self.ser = None

    def _poll_timer(self, eventtime):
        if self.disabled or self.ser is None:
            return self.reactor.NEVER
        try:
            self._refresh_state()
        except Exception:
            logging.exception("modbus_rtu_io: 轮询失败")
        return eventtime + self.poll_interval

    def _ensure_active(self, gcmd):
        if self.disabled or self.ser is None:
            raise gcmd.error(
                "modbus_rtu_io 未启用（串口未打开或 optional_serial 跳过）。"
                " 检查 MCU 是否已就绪、串口设备与 [modbus_rtu_io] serial 配置。"
            )

    def _build_pdu_read_coils(self, start, count):
        return bytes(
            [
                self.slave & 0xFF,
                0x01,
                (start >> 8) & 0xFF,
                start & 0xFF,
                (count >> 8) & 0xFF,
                count & 0xFF,
            ]
        )

    def _build_pdu_read_discrete(self, start, count):
        return bytes(
            [
                self.slave & 0xFF,
                0x02,
                (start >> 8) & 0xFF,
                start & 0xFF,
                (count >> 8) & 0xFF,
                count & 0xFF,
            ]
        )

    def _build_pdu_write_coil(self, addr, on):
        val = 0xFF00 if on else 0x0000
        return bytes(
            [
                self.slave & 0xFF,
                0x05,
                (addr >> 8) & 0xFF,
                addr & 0xFF,
                (val >> 8) & 0xFF,
                val & 0xFF,
            ]
        )

    def _build_pdu_write_coils(self, start, coil_count, data):
        need = (coil_count + 7) // 8
        if len(data) < need:
            raise ValueError("data length")
        data = data[:need]
        pdu = (
            bytes([self.slave & 0xFF, 0x0F])
            + struct.pack(">HHB", start, coil_count, len(data))
            + data
        )
        return pdu

    def _frame_with_crc(self, pdu):
        c = _crc16_modbus(pdu)
        return pdu + struct.pack("<H", c)

    def _verify_crc(self, frame):
        if len(frame) < 4:
            return False
        body, crc_rx = frame[:-2], struct.unpack("<H", frame[-2:])[0]
        return _crc16_modbus(body) == crc_rx

    def _read_response(self):
        time.sleep(0.02)
        buf = bytearray()
        deadline = time.monotonic() + 0.6
        while time.monotonic() < deadline:
            if self.ser.in_waiting:
                buf += self.ser.read(self.ser.in_waiting)
                if len(buf) >= 2 and not (buf[1] & 0x80) and buf[1] in (
                    5,
                    6,
                    0x0F,
                ):
                    if len(buf) >= 8:
                        break
                elif len(buf) >= 3 and not (buf[1] & 0x80) and buf[1] in (
                    1,
                    2,
                    3,
                    4,
                ):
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

    def _transact(self, pdu):
        frame = self._frame_with_crc(pdu)
        self.ser.reset_input_buffer()
        self.ser.write(frame)
        self.ser.flush()
        return self._read_response()

    def _write_coil_hw(self, addr, on):
        pdu = self._build_pdu_write_coil(addr, bool(on))
        resp = self._transact(pdu)
        if len(resp) < 8 or resp[1] & 0x80:
            raise ValueError("写线圈应答无效")
        if not self._verify_crc(resp):
            raise ValueError("写线圈 CRC 错误")
        self.do_mask = self._read_coils_hw()

    def _parse_bits_ok(self, resp, fc_expect):
        if len(resp) < 5:
            raise ValueError("应答过短")
        if resp[1] & 0x80:
            raise ValueError("Modbus 异常码 %d" % (resp[2],))
        if resp[1] != fc_expect:
            raise ValueError("功能码不符")
        bc = resp[2]
        data = resp[3 : 3 + bc]
        if not self._verify_crc(resp):
            raise ValueError("CRC 错误")
        return data

    def _data_to_mask(self, data):
        mask = 0
        for i, b in enumerate(bytearray(data)):
            mask |= int(b) << (8 * i)
        return mask & ((1 << self.channels) - 1)

    def _read_coils_hw(self):
        pdu = self._build_pdu_read_coils(0, self.channels)
        resp = self._transact(pdu)
        data = self._parse_bits_ok(resp, 0x01)
        if not data:
            return 0
        return self._data_to_mask(data)

    def _read_discrete_hw(self):
        pdu = self._build_pdu_read_discrete(0, self.channels)
        resp = self._transact(pdu)
        data = self._parse_bits_ok(resp, 0x02)
        if not data:
            return 0
        return self._data_to_mask(data)

    def _refresh_state(self):
        self.di_mask = self._read_discrete_hw()
        self.do_mask = self._read_coils_hw()

    def _mask_to_bits(self, mask):
        bits = []
        for i in range(self.channels):
            bits.append(1 if (mask >> i) & 1 else 0)
        return bits

    def get_status(self, eventtime=None):
        return {
            "disabled": self.disabled,
            "channels": self.channels,
            "di_mask": self.di_mask,
            "do_mask": self.do_mask,
            "di": self._mask_to_bits(self.di_mask),
            "do": self._mask_to_bits(self.do_mask),
        }

    cmd_QUERY_MODBUS_IO_help = "读取 Modbus RTU 模块数字量输入/输出状态"

    def cmd_QUERY_MODBUS_IO(self, gcmd):
        self._ensure_active(gcmd)
        try:
            self._refresh_state()
        except Exception as e:
            raise gcmd.error("QUERY_MODBUS_IO 失败: %s" % (str(e),))
        st = self.get_status()
        gcmd.respond_info(
            "DI mask=0x%02x %s" % (st["di_mask"], st["di"])
        )
        gcmd.respond_info(
            "DO mask=0x%02x %s" % (st["do_mask"], st["do"])
        )

    cmd_SET_MODBUS_IO_help = (
        "设置单路输出: SET_MODBUS_IO CHANNEL=1..8 VALUE=0|1"
    )

    def cmd_SET_MODBUS_IO(self, gcmd):
        self._ensure_active(gcmd)
        ch = gcmd.get_int("CHANNEL", minval=1, maxval=self.channels)
        val = gcmd.get_int("VALUE", minval=0, maxval=1)
        addr = ch - 1
        try:
            self._write_coil_hw(addr, bool(val))
        except Exception as e:
            raise gcmd.error("SET_MODBUS_IO 失败: %s" % (str(e),))
        gcmd.respond_info("DO%d=%d 已写入" % (ch, val))

    cmd_SET_MODBUS_IO_MASK_help = (
        "按位写多路输出: SET_MODBUS_IO_MASK MASK=0..255 (b0=DO1..)"
    )

    def cmd_SET_MODBUS_IO_MASK(self, gcmd):
        self._ensure_active(gcmd)
        raw = gcmd.get("MASK")
        try:
            mask = int(str(raw).strip(), 0)
        except ValueError:
            raise gcmd.error("MASK 无法解析")
        maxm = (1 << self.channels) - 1
        if mask < 0 or mask > maxm:
            raise gcmd.error("MASK 须在 0..%d" % (maxm,))
        nbyte = (self.channels + 7) // 8
        data = bytearray()
        for i in range(nbyte):
            data.append((mask >> (8 * i)) & 0xFF)
        pdu = self._build_pdu_write_coils(0, self.channels, bytes(data))
        try:
            resp = self._transact(pdu)
        except Exception as e:
            raise gcmd.error("SET_MODBUS_IO_MASK 失败: %s" % (str(e),))
        if len(resp) < 8 or resp[1] & 0x80:
            raise gcmd.error("SET_MODBUS_IO_MASK 应答无效")
        if not self._verify_crc(resp):
            raise gcmd.error("SET_MODBUS_IO_MASK CRC 错误")
        self.do_mask = self._read_coils_hw()
        gcmd.respond_info("已写入 DO 掩码 0x%02x" % (mask,))


class ModbusDigitalOut(object):
    """与 MCU digital_out 接口兼容，供 [output_pin] pin: modbus_rtu_io:do1 使用。"""

    def __init__(self, modbus_io, pin_params):
        self._modbus = modbus_io
        self._printer = modbus_io.printer
        self._mcu = self._printer.lookup_object("mcu")
        pin = pin_params["pin"].strip().lower()
        if len(pin) < 3 or not pin.startswith("do"):
            raise pins.error(
                "modbus_rtu_io 引脚须为 do1..do%d" % (modbus_io.channels,)
            )
        try:
            ch = int(pin[2:])
        except ValueError:
            raise pins.error("无效的 modbus_rtu_io 引脚 %s" % (pin_params["pin"],))
        if ch < 1 or ch > modbus_io.channels:
            raise pins.error("modbus_rtu_io 引脚超出范围")
        self._addr = ch - 1
        self._invert = pin_params["invert"]
        self._start_value = self._shutdown_value = self._invert
        self._max_duration = 2.0
        self._last_clock = 0
        self._mcu.register_config_callback(self._build_config)
        modbus_io.register_digital_out(self)

    def _build_config(self):
        if self._max_duration and self._start_value != self._shutdown_value:
            raise pins.error(
                "modbus_rtu_io 数字输出用于加热器时须 value=shutdown_value"
            )
        mdur_ticks = self._mcu.seconds_to_clock(self._max_duration)
        if mdur_ticks >= 1 << 31:
            raise pins.error("Digital pin max duration too large")
        self._mcu.request_move_queue_slot()

    def get_mcu(self):
        return self._mcu

    def setup_max_duration(self, max_duration):
        self._max_duration = max_duration

    def setup_start_value(self, start_value, shutdown_value):
        self._start_value = (not not start_value) ^ self._invert
        self._shutdown_value = (not not shutdown_value) ^ self._invert

    def set_digital(self, print_time, value):
        val = bool((not not value) ^ self._invert)
        if self._modbus.disabled or self._modbus.ser is None:
            logging.warning("modbus_rtu_io: 串口未开，跳过 set_digital")
            return
        try:
            self._modbus._write_coil_hw(self._addr, val)
        except Exception:
            logging.exception("modbus_rtu_io: set_digital 失败")

    def apply_start_value(self):
        if self._modbus.disabled or self._modbus.ser is None:
            return
        self._modbus._write_coil_hw(self._addr, self._start_value)

    def apply_shutdown_value(self):
        if self._modbus.disabled or self._modbus.ser is None:
            return
        self._modbus._write_coil_hw(self._addr, self._shutdown_value)


def load_config(config):
    return ModbusRtuIo(config)
