"""Exercise real UDP packets through the shared pure-Python firmware logic."""

import array
import socket

import numpy as np

from ledwall_server.protocol import HEADER_SIZE
from ledwall_server.sender import FrameSender
from picow_ws2812.framebuffer import FrameBuffer
from picow_ws2812.indexer import Indexer
from picow_ws2812.protocol import CMD_FRAME_DATA, MAX_PIXELS_PER_PACKET, parse_header


def test_udp_frames_reach_physical_pixel_positions():
    strips = [
        {"nrows": 8, "ncols": 32, "y_offset": offset, "zigzag": True}
        for offset in range(0, 40, 8)
    ]
    buffer = FrameBuffer(Indexer(strips), 40, 32)
    pixels = array.array("I", [0] * (40 * 32))
    frame = np.zeros((40, 32, 3), dtype=np.uint8)
    for y in range(40):
        for x in range(32):
            frame[y, x] = (x * 7, y * 6, (x + y) * 3)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(0.5)
        sender = FrameSender("127.0.0.1", receiver.getsockname()[1])
        try:
            for sequence in (15, 0):
                sender.send_frame(frame, sequence)
                packet_count = (
                    buffer.num_leds + MAX_PIXELS_PER_PACKET - 1
                ) // MAX_PIXELS_PER_PACKET
                for packet_number in range(packet_count):
                    packet, _ = receiver.recvfrom(1500)
                    command, flags, seq, offset, length = parse_header(packet)
                    assert command == CMD_FRAME_DATA
                    ready = buffer.update(
                        packet[HEADER_SIZE:], offset, length, seq, flags
                    )
                    assert ready == (packet_number == packet_count - 1)
                buffer.write_pixels(pixels, (8, 16, 0, 0), 255)

                for y in range(40):
                    for x in range(32):
                        panel, local_y = divmod(y, 8)
                        physical_y = 7 - local_y if x % 2 else local_y
                        physical = panel * 256 + x * 8 + physical_y
                        r, g, b = (int(value) for value in frame[y, x])
                        assert pixels[physical] == (g << 16) | (r << 8) | b
        finally:
            sender.close()
