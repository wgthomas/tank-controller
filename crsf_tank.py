"""
ELRS Tank Controller - CRSF Protocol Library

Sends CRSF RC channel packets over USB serial to an ELRS TX module.
The TX module transmits them over 2.4GHz to a PWM receiver wired to brushed ESCs.

CRSF Protocol:
  - Baud: 420000
  - Frame type 0x16: RC Channels Packed (16 channels x 11 bits)
  - Values: 172 (-100% / 1000us) to 1811 (+100% / 2000us), center 992 (1500us)
  - CRC8 polynomial: 0xD5
"""

import struct
import time
import serial


# CRSF constants
CRSF_SYNC = 0xC8
CRSF_FRAMETYPE_RC_CHANNELS = 0x16
CRSF_NUM_CHANNELS = 16
CRSF_CHANNEL_BITS = 11

# Channel value range (11-bit)
CRSF_MIN = 172    # -100% (1000us PWM)
CRSF_CENTER = 992  # 0% (1500us PWM)
CRSF_MAX = 1811   # +100% (2000us PWM)

# CRC8 lookup table (polynomial 0xD5)
_crc8_table = None


def _build_crc8_table():
    global _crc8_table
    _crc8_table = [0] * 256
    for i in range(256):
        crc = i
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0xD5) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
        _crc8_table[i] = crc


def crc8(data: bytes) -> int:
    """Calculate CRSF CRC8 over a byte sequence."""
    if _crc8_table is None:
        _build_crc8_table()
    crc = 0
    for b in data:
        crc = _crc8_table[crc ^ b]
    return crc


def pack_channels(channels: list[int]) -> bytes:
    """Pack 16 x 11-bit channel values into 22 bytes (little-endian bitstream).

    Args:
        channels: List of 16 integer values, each 0-2047 (CRSF range).
                  Missing channels are filled with CRSF_CENTER (992).

    Returns:
        22 bytes of packed channel data.
    """
    if len(channels) < CRSF_NUM_CHANNELS:
        channels = list(channels) + [CRSF_CENTER] * (CRSF_NUM_CHANNELS - len(channels))

    # Build a continuous bitstream, LSB first within each channel
    bits = 0
    total_bits = 0
    for ch in channels[:CRSF_NUM_CHANNELS]:
        ch = max(0, min(2047, int(ch)))
        bits |= ch << total_bits
        total_bits += CRSF_CHANNEL_BITS

    # Extract 22 bytes from the bitstream
    result = bytearray(22)
    for i in range(22):
        result[i] = (bits >> (i * 8)) & 0xFF
    return bytes(result)


def build_rc_frame(channels: list[int]) -> bytes:
    """Build a complete CRSF RC Channels Packed frame.

    Frame format:
      [SYNC] [LEN] [TYPE] [PAYLOAD (22 bytes)] [CRC8]
      SYNC = 0xC8
      LEN  = payload_size + 2 (type + crc)
      TYPE = 0x16
      CRC8 over TYPE + PAYLOAD

    Args:
        channels: List of up to 16 channel values (CRSF range 172-1811).

    Returns:
        Complete 26-byte CRSF frame.
    """
    payload = pack_channels(channels)
    frame_type = bytes([CRSF_FRAMETYPE_RC_CHANNELS])
    length = len(payload) + 2  # type byte + payload + crc byte
    crc_data = frame_type + payload
    checksum = crc8(crc_data)
    return bytes([CRSF_SYNC, length]) + crc_data + bytes([checksum])


def float_to_crsf(value: float) -> int:
    """Convert a -1.0 to 1.0 float to a CRSF channel value (172-1811).

    Args:
        value: Float from -1.0 (full reverse) to 1.0 (full forward).
               0.0 = center/neutral.

    Returns:
        Integer CRSF channel value.
    """
    value = max(-1.0, min(1.0, value))
    return int(CRSF_CENTER + value * (CRSF_MAX - CRSF_CENTER))


def crsf_to_float(value: int) -> float:
    """Convert a CRSF channel value (172-1811) to a -1.0 to 1.0 float."""
    return (value - CRSF_CENTER) / (CRSF_MAX - CRSF_CENTER)


class TankController:
    """Differential-drive tank controller over CRSF/ELRS.

    Converts throttle/steering inputs into left/right channel values
    and sends them as CRSF RC channel frames over USB serial.

    Args:
        port: Serial port name (e.g. "COM3" on Windows, "/dev/ttyUSB0" on Linux).
        baudrate: CRSF baud rate. Default 420000 (ELRS standard).
        frame_rate: How many CRSF frames per second to send. Default 50 (matching
                    typical ELRS packet rate). Used by continuous-send methods.
    """

    def __init__(self, port: str, baudrate: int = 420000, frame_rate: int = 50):
        self.port = port
        self.baudrate = baudrate
        self.frame_rate = frame_rate
        self.frame_interval = 1.0 / frame_rate
        self._serial = None
        self._channels = [CRSF_CENTER] * CRSF_NUM_CHANNELS

    def connect(self):
        """Open the serial connection to the ELRS TX module."""
        self._serial = serial.Serial(
            port=self.port,
            baudrate=self.baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=0.1,
        )
        # Small delay for module to initialize
        time.sleep(0.1)

    def disconnect(self):
        """Close the serial connection."""
        if self._serial and self._serial.is_open:
            # Send neutral before disconnecting
            self.stop()
            self._send_frame()
            time.sleep(0.05)
            self._serial.close()
            self._serial = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.disconnect()

    def _send_frame(self):
        """Send the current channel state as a CRSF frame."""
        if self._serial and self._serial.is_open:
            frame = build_rc_frame(self._channels)
            self._serial.write(frame)

    def set_channel(self, channel: int, value: float):
        """Set a single channel value.

        Args:
            channel: Channel number (1-16).
            value: Float from -1.0 to 1.0.
        """
        if not 1 <= channel <= 16:
            raise ValueError(f"Channel must be 1-16, got {channel}")
        self._channels[channel - 1] = float_to_crsf(value)

    def set_channel_raw(self, channel: int, value: int):
        """Set a single channel to a raw CRSF value (172-1811).

        Args:
            channel: Channel number (1-16).
            value: Raw CRSF value.
        """
        if not 1 <= channel <= 16:
            raise ValueError(f"Channel must be 1-16, got {channel}")
        self._channels[channel - 1] = max(CRSF_MIN, min(CRSF_MAX, value))

    def drive(self, throttle: float, steering: float):
        """Set tank drive from throttle and steering inputs and send a frame.

        Uses differential (skid-steer) mixing:
          left  = throttle + steering
          right = throttle - steering

        Args:
            throttle: -1.0 (full reverse) to 1.0 (full forward).
            steering: -1.0 (full left) to 1.0 (full right).
        """
        throttle = max(-1.0, min(1.0, throttle))
        steering = max(-1.0, min(1.0, steering))

        left = throttle + steering
        right = throttle - steering

        # Clamp to [-1, 1] while preserving ratio
        max_val = max(abs(left), abs(right), 1.0)
        left /= max_val
        right /= max_val

        self._channels[0] = float_to_crsf(left)   # CH1 = left ESC
        self._channels[1] = float_to_crsf(right)   # CH2 = right ESC
        self._send_frame()

    def drive_raw(self, left: float, right: float):
        """Set left/right motor values directly and send a frame.

        Args:
            left: -1.0 to 1.0 for left motor.
            right: -1.0 to 1.0 for right motor.
        """
        self._channels[0] = float_to_crsf(max(-1.0, min(1.0, left)))
        self._channels[1] = float_to_crsf(max(-1.0, min(1.0, right)))
        self._send_frame()

    def stop(self):
        """Set all drive channels to neutral (center)."""
        self._channels[0] = CRSF_CENTER
        self._channels[1] = CRSF_CENTER

    def send(self):
        """Send the current channel state. Call this at your desired frame rate."""
        self._send_frame()


if __name__ == "__main__":
    # Quick self-test: build a frame and print hex
    channels = [CRSF_CENTER] * 16
    channels[0] = float_to_crsf(0.5)   # CH1 = 50% forward
    channels[1] = float_to_crsf(-0.3)  # CH2 = 30% reverse
    frame = build_rc_frame(channels)
    print(f"Frame ({len(frame)} bytes): {frame.hex(' ')}")
    print(f"CH1 CRSF value: {channels[0]} (expect ~1402)")
    print(f"CH2 CRSF value: {channels[1]} (expect ~746)")
    print(f"Center value:   {CRSF_CENTER}")
    print(f"Min value:      {CRSF_MIN}")
    print(f"Max value:      {CRSF_MAX}")
