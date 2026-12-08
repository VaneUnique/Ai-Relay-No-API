"""Generate the app icon (PNG + ICO) without third-party imaging libraries.

The mark is three stacked relay bars with a connected node: draft -> critique
-> final. Rendered with 3x supersampling so small tray sizes stay clean.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "desktop" / "assets"

BAR_COLORS = [
    (0x4C, 0xC9, 0xF0),
    (0x8B, 0x9C, 0xFF),
    (0xF0, 0x7A, 0xB8),
]


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, value))


def _rounded_box(px, py, cx, cy, half_w, half_h, radius):
    """Signed distance to a rounded rectangle (negative inside)."""
    qx = abs(px - cx) - (half_w - radius)
    qy = abs(py - cy) - (half_h - radius)
    outside = math.hypot(max(qx, 0.0), max(qy, 0.0))
    inside = min(max(qx, qy), 0.0)
    return outside + inside - radius


def _blend(dst, src, coverage):
    if coverage <= 0:
        return dst
    a = dst[3] / 255.0
    sa = coverage
    out_a = sa + a * (1 - sa)
    if out_a <= 0:
        return (0, 0, 0, 0)
    out = tuple(
        int(round((src[i] * sa + dst[i] * a * (1 - sa)) / out_a)) for i in range(3)
    )
    return out + (int(round(out_a * 255)),)


def render(size: int) -> bytes:
    scale = 3
    n = size * scale
    pixels = [(0, 0, 0, 0)] * (n * n)

    radius = n * 0.235
    cx = cy = n / 2

    # Background: rounded charcoal tile with a soft vertical lift.
    for y in range(n):
        t = y / max(1, n - 1)
        base = (
            int(0x1A + (0x0C - 0x1A) * t),
            int(0x21 + (0x10 - 0x21) * t),
            int(0x29 + (0x14 - 0x29) * t),
        )
        for x in range(n):
            d = _rounded_box(x + 0.5, y + 0.5, cx, cy, n * 0.5, n * 0.5, radius)
            coverage = _clamp(0.5 - d)
            if coverage <= 0:
                continue
            # Border glow along the edge.
            edge = _clamp(1.0 - abs(d + n * 0.012) / (n * 0.018))
            color = tuple(
                min(255, int(base[i] + (0x3A - base[i]) * edge * 0.55))
                for i in range(3)
            )
            pixels[y * n + x] = _blend(pixels[y * n + x], color, coverage)

    # Three bars: each shorter than the one above, like a relay narrowing to
    # a single answer.
    bar_h = n * 0.072
    left = 0.235
    ends = (0.665, 0.545, 0.425)
    centers = (0.335, 0.500, 0.665)
    for (rgb, end, cy_ratio) in zip(BAR_COLORS, ends, centers):
        top = n * cy_ratio - bar_h / 2
        bottom = n * cy_ratio + bar_h / 2
        x0 = n * left
        x1 = n * end
        for y in range(int(top) - 1, int(bottom) + 2):
            for x in range(int(x0) - 1, int(x1) + 2):
                d = _rounded_box(x + 0.5, y + 0.5, (x0 + x1) / 2, (top + bottom) / 2, (x1 - x0) / 2, (bottom - top) / 2, bar_h / 2)
                coverage = _clamp(0.5 - d)
                if coverage > 0 and 0 <= x < n and 0 <= y < n:
                    pixels[y * n + x] = _blend(pixels[y * n + x], rgb + (255,), coverage)

    # Node: a ring with a solid core, connected to the last bar.
    node_x = n * 0.755
    node_y = n * 0.665
    node_r = n * 0.085
    core_r = n * 0.036
    for y in range(int(node_y - node_r) - 2, int(node_y + node_r) + 2):
        for x in range(int(node_x - node_r) - 2, int(node_x + node_r) + 2):
            if not (0 <= x < n and 0 <= y < n):
                continue
            d = math.hypot(x + 0.5 - node_x, y + 0.5 - node_y)
            ring = _clamp(0.5 - (abs(d - node_r * 0.72) - node_r * 0.16))
            core = _clamp(0.5 - (d - core_r))
            coverage = max(ring, core)
            if coverage > 0:
                pixels[y * n + x] = _blend(
                    pixels[y * n + x], (0xE9, 0xED, 0xF1, 255), coverage
                )
    # Connector between last bar and node.
    conn_y = node_y
    for y in range(int(conn_y - bar_h * 0.28), int(conn_y + bar_h * 0.28)):
        for x in range(int(n * ends[2]) - 1, int(node_x - node_r * 0.8)):
            if 0 <= x < n and 0 <= y < n:
                pixels[y * n + x] = _blend(
                    pixels[y * n + x], BAR_COLORS[2] + (255,), 0.9
                )

    # Downsample (box filter) into the requested size.
    out = bytearray()
    for y in range(size):
        out.append(0)  # filter type 0
        for x in range(size):
            r = g = b = a = 0
            for dy in range(scale):
                row = (y * scale + dy) * n
                for dx in range(scale):
                    p = pixels[row + x * scale + dx]
                    r += p[0] * p[3]
                    g += p[1] * p[3]
                    b += p[2] * p[3]
                    a += p[3]
            if a:
                out.extend((r // a, g // a, b // a, a // (scale * scale)))
            else:
                out.extend((0, 0, 0, 0))
    return bytes(out)


def png(size: int) -> bytes:
    raw = render(size)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def ico(sizes: list[int]) -> bytes:
    images = [(size, png(size)) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    for size, data in images:
        entries += struct.pack(
            "<BBBBHHII",
            0 if size >= 256 else size,
            0 if size >= 256 else size,
            0,
            0,
            1,
            32,
            len(data),
            offset,
        )
        offset += len(data)
    return header + entries + b"".join(data for _, data in images)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "icon.png").write_bytes(png(256))
    (OUT / "icon.ico").write_bytes(ico([16, 24, 32, 48, 64, 128, 256]))
    print(f"wrote {OUT / 'icon.png'}")
    print(f"wrote {OUT / 'icon.ico'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
