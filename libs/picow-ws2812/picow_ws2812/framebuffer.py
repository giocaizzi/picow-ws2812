"""Pure-Python assembly and physical mapping of row-major RGB frames."""

import array

from picow_ws2812.protocol import FLAG_PUSH


class FrameBuffer:
    """Assemble one complete frame before writing the physical LED array.

    Missing, reordered or mixed-sequence chunks drop the frame. The next
    offset-zero packet starts a new frame, without displaying stale pixels.
    """

    def __init__(self, indexer, nrows, ncols):
        self.num_leds = indexer.num_leds
        self._buf = bytearray(self.num_leds * 3)
        self._indices = array.array("H")
        for y in range(nrows):
            for x in range(ncols):
                self._indices.append(indexer.get_pixel_number(x, y))
        self.reset()

    def reset(self):
        """Discard any incomplete frame without changing the display."""
        self._sequence = None
        self._next_offset = 0

    @property
    def in_progress(self):
        return self._next_offset != 0

    def update(self, payload, offset, length, sequence, flags):
        """Accept a chunk; return True only for a complete pushed frame."""
        end = offset + length
        if (
            length <= 0
            or offset < 0
            or end > self.num_leds
            or len(payload) != length * 3
        ):
            self.reset()
            return False

        if offset == 0:
            self._sequence = sequence
            self._next_offset = 0
        if sequence != self._sequence or offset != self._next_offset:
            self.reset()
            return False

        self._buf[offset * 3 : end * 3] = payload
        self._next_offset = end
        if flags & FLAG_PUSH:
            self.reset()
            return end == self.num_leds
        if end == self.num_leds:
            self.reset()
        return False

    def write_pixels(self, pixels, shift, brightness):
        """Write RGB bytes to physical indices, applying brightness once."""
        sh_r, sh_g, sh_b = shift[0], shift[1], shift[2]
        buf = self._buf
        for i in range(self.num_leds):
            base = i * 3
            r = buf[base] * brightness // 255
            g = buf[base + 1] * brightness // 255
            b = buf[base + 2] * brightness // 255
            pixels[self._indices[i]] = (r << sh_r) | (g << sh_g) | (b << sh_b)
