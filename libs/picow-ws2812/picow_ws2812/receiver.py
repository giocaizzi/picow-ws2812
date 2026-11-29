"""UDP frame receiver for Pico W — receives pixel data from Pi5 server."""

import socket
import time

import uasyncio as asyncio

from picow_ws2812.framebuffer import FrameBuffer
from picow_ws2812.protocol import (
    CFG_BRIGHTNESS,
    CFG_DIMENSIONS,
    CMD_CLEAR,
    CMD_CONFIG,
    CMD_FRAME_DATA,
    CMD_PING,
    CMD_PONG,
    DEFAULT_PORT,
    HEADER_SIZE,
    STATUS_IDLE,
    STATUS_RECEIVING,
    build_header,
    parse_header,
)


class FrameReceiver:
    """Receives UDP frames and writes them to the LedWall."""

    def __init__(self, ledwall, port=DEFAULT_PORT):
        """Initialize receiver.

        Args:
            ledwall: LedWall instance
            port: UDP port to listen on
        """
        self.ledwall = ledwall
        self.port = port
        self.num_leds = ledwall.num_leds
        self._frame = FrameBuffer(ledwall.indexer, ledwall.nrows, ledwall.ncols)
        self._last_packet_time = 0
        self._status = STATUS_IDLE
        self._sock = None

    @property
    def last_packet_time(self):
        """Time of last received packet (time.ticks_ms)."""
        return self._last_packet_time

    @property
    def seconds_since_last_packet(self):
        """Seconds elapsed since last packet."""
        if self._last_packet_time == 0:
            return 999
        return time.ticks_diff(time.ticks_ms(), self._last_packet_time) / 1000

    async def listen(self):
        """Main receive loop. Non-blocking UDP recv via polling."""
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind(("0.0.0.0", self.port))
        self._sock.setblocking(False)
        print("UDP receiver listening on port", self.port)

        while True:
            try:
                data, addr = self._sock.recvfrom(1500)
                self._last_packet_time = time.ticks_ms()
                self._dispatch(data, addr)
            except OSError:
                # EAGAIN — no data available
                pass
            await asyncio.sleep_ms(1)

    def _dispatch(self, data, addr):
        """Parse header and dispatch to handler."""
        parsed = parse_header(data)
        if parsed is None:
            return

        command, flags, sequence, offset, length = parsed
        payload = data[HEADER_SIZE:]

        if command == CMD_FRAME_DATA:
            self._handle_frame_data(payload, offset, length, sequence, flags)
        elif command == CMD_PING:
            self._handle_ping(addr)
        elif command == CMD_CONFIG:
            self._handle_config(payload)
        elif command == CMD_CLEAR:
            self._frame.reset()
            self.ledwall.clear()
            self.ledwall.show()
            self._status = STATUS_IDLE

    def _handle_frame_data(self, payload, offset, length, sequence, flags):
        """Show only complete frames, mapped from row-major to physical LEDs."""
        if self._frame.update(payload, offset, length, sequence, flags):
            self._frame.write_pixels(
                self.ledwall.pixels, self.ledwall.shift, self.ledwall.brightness()
            )
            self.ledwall.show()
        self._status = STATUS_RECEIVING if self._frame.in_progress else STATUS_IDLE

    def _handle_ping(self, addr):
        """Respond to PING with PONG containing device info."""
        header = build_header(CMD_PONG, 0, 0, 0, 0)
        nrows = self.ledwall.nrows
        ncols = self.ledwall.ncols
        brightness = self.ledwall.brightness()
        payload = bytes(
            [
                (nrows >> 8) & 0xFF,
                nrows & 0xFF,
                (ncols >> 8) & 0xFF,
                ncols & 0xFF,
                brightness,
                self._status,
            ]
        )
        self._sock.sendto(header + payload, addr)

    def _handle_config(self, payload):
        """Handle CONFIG commands."""
        if len(payload) < 1:
            return
        key = payload[0]
        if key == CFG_BRIGHTNESS and len(payload) >= 2:
            self.ledwall.brightness(payload[1])
        elif key == CFG_DIMENSIONS and len(payload) >= 3:
            # Read-only for now; dimensions are set at init
            pass
