# Development

Host-side tooling is managed with [uv](https://docs.astral.sh/uv/). The repo is a uv workspace: the root project is virtual (not packaged) and `libs/*` are its members, installed editable.

| Path | Runs on | Notes |
|---|---|---|
| `libs/picow-ws2812` | Pico W | MicroPython library: neopixel PIO driver, indexer, ledwall, UDP frame protocol, receiver, WiFi, fallback mode; `core` holds the objects, collections and fonts. MicroPython-only: no CPython-only code. The pure-Python parts are tested on the host. |
| `libs/ledwall-server` | host (e.g. a Raspberry Pi 5) | FastAPI server: renderer, plugins (clock, text, weather, bitcoin, images, effects), scene manager, UDP frame sender, REST API. |
| `libs/picow-ws2812-devtools` | host | matplotlib visualizer, `preview` CLI and reference sheets. |
| `main.py` | Pico W | asyncio entry point: WiFi, UDP frame receiver, fallback mode. |
| `3d/` | - | OpenSCAD enclosure (`ledwall_enclosure.scad`) and the component dimensions reference (`dimensions.txt`; keep it up to date). |
| `docs/diagrams/` | - | Wiring diagram (HTML). |

Hardware: Raspberry Pi Pico W, five 8×32 WS2812B panels stacked vertically
(32 columns × 40 rows, 1,280 LEDs), data on GP28, and a 5 V 10 A supply used
at low brightness. The panel layout is `STRIPS_CONFIG` in `main.py`.

## Setup

```sh
uv sync            # creates .venv with all libs and the dev + test groups
uv run pre-commit install
```

## Checks

```sh
make check         # = make lint (ruff check + ruff format --check + mypy) + make test (pytest)
```

CI (`.github/workflows/ci.yml`) runs `make check` in the `check` job, after a gitleaks `secrets` job. No hardware is involved.

## Previews

Render plugins and scenes on the host, without hardware:

```sh
uv run preview ScrollingText              # PNG -> previews/plugins/
uv run preview ScrollingText --gif -n 60  # also an animated GIF
uv run preview reference                  # icon, font and element sheets -> previews/reference/
uv run preview FullWall                   # five-panel 32×40 scene -> previews/scenes/
uv run preview                            # everything
```

`uv run preview --help` lists the plugins and scenes. `previews/` is gitignored.

## Streaming to a Pico W

The firmware, server and enclosure use **32 columns × 40 rows**: five
8×32 panels stacked vertically, with column-wise zigzag wiring on each panel.
The full-wall previews and dashboard use one 32×8 content row per panel;
individual plugin previews default to one 32×8 panel.

The server defaults to **20 FPS** (`LEDWALL_FPS`). Sending 1,280 RGB pixels
at 800 kHz takes 38.4 ms on the LED data wire alone, so 30 FPS is too fast
for this layout. The 20 FPS default leaves processing headroom; confirm
achievable throughput on the actual Pico before increasing it.

### Bench wiring before the enclosure

Use the [wiring reference](diagrams/WS2812B%20LED%20Wiring%20Diagram.html)
to review logical connections, not to infer a physical connector pin order.
The panel markings, supply polarity, wire/connector current ratings and fuse
selection must be confirmed on the actual hardware before power is connected.
The diagrams distinguish single feeds from additional power injection; neither
permits full-white/full-brightness operation with the 10 A supply.

1. Disconnect LED power and Pico USB before changing wiring. Use a regulated
   5 V supply, rated distribution and DC-rated main/branch protection; do not
   carry LED current through Dupont jumpers or solderless breadboard contacts.
2. For bench work, power Pico only over USB and share ground with the LED
   supply and signal buffer. Do not connect the LED +5 V bus to Pico VSYS or
   VBUS. Use a suitable 3.3 V-to-5 V data buffer, the data resistor and power
   capacitors shown in the reference, following the selected chip's pinout.
3. Check one panel at minimum brightness before expanding to all five. Keep
   panels flat on non-conductive supports, do not stack powered panels, and
   leave the Pico antenna away from conductive panel backing.
4. Power the LEDs and buffer before Pico; remove USB first when shutting down,
   then switch off LED power. Never rearrange live connections.
5. Complete the physical acceptance checks below with all five panels outside
   the enclosure. Use the proven component positions, actual dimensions and
   cable bends to finalize the enclosure only after these tests pass.

The hardware procedure is **not yet physically verified**. In particular,
temporary connectors still need suitable current ratings; software brightness
settings do not replace overcurrent protection.

### Installing and starting the software

1. Install MicroPython on the Pico W. Set `SSID`, `PASSWORD` and, if needed,
   `STRIPS_CONFIG` in `main.py`. Do not commit Wi-Fi credentials.
2. With the Pico connected over USB, copy the library and entry point using
   [mpremote](https://docs.micropython.org/en/latest/reference/mpremote.html):

   ```sh
   uvx --from mpremote mpremote fs cp -r libs/picow-ws2812/picow_ws2812 :
   uvx --from mpremote mpremote fs cp main.py :main.py
   uvx --from mpremote mpremote reset
   uvx --from mpremote mpremote repl
   ```

   Read the `WiFi connected:` address from the serial console. Exit the console
   before issuing further `mpremote` commands.
3. On a host on the same network, start the server with that address:

   ```sh
   LEDWALL_TARGET_IP=192.168.1.100 uv run python -m ledwall_server.main
   ```

   Replace the example IP with the Pico's address. The default UDP port is
   `21324`; HTTP listens on port `8000`. Keep the API on a trusted LAN: it has
   no authentication. If the wall dimensions change, set
   `LEDWALL_DISPLAY_WIDTH` and `LEDWALL_DISPLAY_HEIGHT` to match the firmware.
4. In another terminal, check the device and select a scene:

   ```sh
   curl --fail http://localhost:8000/api/device
   curl --fail -X POST http://localhost:8000/api/scenes/active \
     -H 'Content-Type: application/json' -d '{"scene":"rainbow"}'
   ```

Frames are row-major RGB on the wire. The Pico assembles complete, contiguous
chunks with the same sequence number, then maps them through the panel indexer
before displaying. Incomplete frames are dropped; the next frame starts at
offset zero.

### Physical acceptance checks

- Use an external, suitably rated 5 V supply with common ground; do not power
  the LED wall through the Pico's USB connection. Keep brightness low: five
  panels can draw about 77 A at full-white output, far beyond a 10 A supply.
- Confirm `GET /api/device` reports the expected `nrows` and `ncols`.
- Check pixel orientation and panel boundaries with text and a rainbow scene.
- Stop the server for more than five seconds and confirm fallback appears;
  restart it and confirm streaming resumes.
- Disconnect and restore Wi-Fi to verify reconnection on the device.
- Check enclosure, USB, power connector and diffuser fit physically before
  printing a full enclosure. Host protocol tests cannot validate these.

## Enclosure exports

This is a **prototype**, not a final print-ready assembly. Finalize its layout
only after all five panels pass bench tests and the actual power distribution,
buffer, connectors and antenna clearance have been measured.

The portrait enclosure is **336×416×24 mm**; its diffuser is
**332.6×412.6×1.5 mm**, with 0.2 mm clearance per edge. The shelf clears
the Pico's USB connector by 1.3 mm and includes a pocket for the barrel jack
body and mounting nut. Dimensions are recorded in `3d/dimensions.txt`.

Export each printable part independently; the default assembly view includes
non-printable panel models and an exploded diffuser:

```sh
openscad -o /tmp/ledwall-body.stl -D 'part="body"' 3d/ledwall_enclosure.scad
openscad -o /tmp/ledwall-diffuser.stl -D 'part="diffuser"' 3d/ledwall_enclosure.scad
```

Both exports sit at Z=0. The body requires a print bed large enough for its
336×416 mm footprint (plus any brim); check printer capacity before printing.
Use translucent material for the diffuser. CAD clearance checks do not replace
a physical fit test of your actual connectors, boards and printed parts.

## Dependencies

```sh
uv add --group dev <pkg>                  # root dev tooling
uv add --package ledwall-server <pkg>     # a library's runtime dependency
```

Commit `uv.lock` with every dependency change; CI runs with `UV_LOCKED=1` and fails on a stale lock. Dependabot updates `uv` and GitHub Actions weekly.
