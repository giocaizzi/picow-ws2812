"""Frame assembly is host-testable without importing MicroPython drivers."""

import array

import pytest

from picow_ws2812.framebuffer import FrameBuffer
from picow_ws2812.indexer import Indexer
from picow_ws2812.protocol import FLAG_PUSH


def make_buffer():
    indexer = Indexer(
        [
            {"nrows": 2, "ncols": 2, "y_offset": 0, "zigzag": True},
            {"nrows": 2, "ncols": 2, "y_offset": 2, "zigzag": True},
        ]
    )
    return FrameBuffer(indexer, 4, 2)


def test_row_major_rgb_maps_to_chained_zigzag_panels():
    frame = make_buffer()
    payload = bytes(value for i in range(8) for value in (i * 30, 128, 255))
    assert frame.update(payload, 0, 8, 15, FLAG_PUSH)
    pixels = array.array("I", [0] * 8)
    frame.write_pixels(pixels, (8, 16, 0, 0), 128)

    # Row-major positions 0..7 map to physical positions 0,3,1,2,4,7,5,6.
    for physical, logical in enumerate((0, 2, 3, 1, 4, 6, 7, 5)):
        expected = (logical * 30 * 128 // 255) << 8 | (128 * 128 // 255) << 16 | 128
        assert pixels[physical] == expected


def test_contiguous_chunks_complete_one_frame():
    frame = make_buffer()
    assert not frame.update(bytes([255, 0, 0]) * 4, 0, 4, 0, 0)
    assert frame.in_progress
    assert frame.update(bytes([0, 0, 255]) * 4, 4, 4, 0, FLAG_PUSH)
    assert not frame.in_progress
    pixels = array.array("I", [0] * 8)
    frame.write_pixels(pixels, (16, 8, 0, 0), 255)
    assert list(pixels) == [0xFF0000] * 4 + [0x0000FF] * 4


@pytest.mark.parametrize(
    "payload,offset,length,sequence,flags",
    [
        (bytes(12), 8, 4, 0, FLAG_PUSH),  # Outside the LED array.
        (bytes(11), 4, 4, 0, FLAG_PUSH),  # Truncated RGB triplet.
        (bytes(13), 4, 4, 0, FLAG_PUSH),  # Trailing data.
        (bytes(6), 6, 2, 0, FLAG_PUSH),  # Missing middle chunk.
        (bytes(12), 4, 4, 1, FLAG_PUSH),  # Mixed frame sequence.
        (bytes(6), 4, 2, 0, FLAG_PUSH),  # Premature PUSH.
        (b"", 4, 0, 0, FLAG_PUSH),
    ],
)
def test_incomplete_or_invalid_frame_drops_and_next_frame_recovers(
    payload, offset, length, sequence, flags
):
    frame = make_buffer()
    assert not frame.update(bytes([255, 0, 0]) * 4, 0, 4, 0, 0)
    assert not frame.update(payload, offset, length, sequence, flags)
    assert not frame.in_progress

    assert frame.update(bytes([0, 255, 0]) * 8, 0, 8, 1, FLAG_PUSH)
    pixels = array.array("I", [0] * 8)
    frame.write_pixels(pixels, (16, 8, 0, 0), 255)
    assert list(pixels) == [0x00FF00] * 8


def test_new_frame_replaces_incomplete_frame_across_sequence_wrap():
    frame = make_buffer()
    assert not frame.update(bytes([255, 0, 0]) * 4, 0, 4, 15, 0)
    assert not frame.update(bytes([0, 255, 0]) * 4, 0, 4, 0, 0)
    assert frame.update(bytes([0, 0, 255]) * 4, 4, 4, 0, FLAG_PUSH)
    pixels = array.array("I", [0] * 8)
    frame.write_pixels(pixels, (16, 8, 0, 0), 255)
    assert list(pixels) == [0x00FF00] * 4 + [0x0000FF] * 4


def test_clear_discards_partial_frame():
    frame = make_buffer()
    assert not frame.update(bytes(12), 0, 4, 0, 0)
    frame.reset()
    assert not frame.update(bytes(12), 4, 4, 0, FLAG_PUSH)
