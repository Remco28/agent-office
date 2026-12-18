"""Look up or publish a small immutable conversation avatar. No Office calls."""
import argparse
import hashlib
import math
import os
from pathlib import Path
import struct
import tempfile
import zlib

SIZE = 128

# Pixel art in four tones. The thread chooses the palette, the lead chooses the motif.
ICONS = {
    "owl": (
        "..............*.",
        "...a........a...",
        "...aa......aa...",
        "...aaaaaaaaaa...",
        "..aWWWa..aWWWa..",
        "..WW.WWaaWW.WW..",
        "..WW.WWaaWW.WW..",
        "..aWWW.**.WWWa..",
        "...aaa.**.aaa...",
        "..aaWWaaaaWWaa..",
        "..aaWaWaaWaWaa..",
        "..aaaWWaaWWaaa..",
        "...aaWWWWWWaa...",
        "....aaWWWWaa....",
        "....**....**....",
        "................",
    ),
    "planet": (
        "................",
        "....*...........",
        "..........*.....",
        "......aaaaa.....",
        "....aaWWaaaa.**.",
        "...aaWWaaaa.*.*.",
        "...aWWaaa.**.*..",
        "...aaaa.**.aa...",
        "...aa.**.aaaa...",
        "...**.aaaaaaa...",
        "..*.aaaaWaaa....",
        ".*.**aaaaaa.....",
        ".**...aaa.......",
        "............*...",
        "................",
        "................",
    ),
    "sprout": (
        "................",
        "...........aaaa.",
        ".....*...aaaaWa.",
        "........aaaWWaa.",
        ".aaaa...aaWWaa..",
        ".aWWaa..aWaaa...",
        ".aaWWaa.W.......",
        "..aaaWW.W....*..",
        "....aaaWW.......",
        ".......WW.......",
        "....********....",
        "....*WWWWWW*....",
        ".....******.....",
        ".....*WW***.....",
        "......****......",
        "................",
    ),
}


def _encode_png(raw):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _corner_alpha(x, y):
    dx = max(0, 23.5 - min(x, SIZE - 1 - x))
    dy = max(0, 23.5 - min(y, SIZE - 1 - y))
    return round(255 * min(1, max(0, 24.5 - math.hypot(dx, dy))))


def _blend(a, b, t):
    t = min(1.0, max(0.0, t))
    return bytes(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def geometric(digest):
    """Build a key-seeded Bauhaus-style 4x4 geometric tile mark with stdlib only."""
    import colorsys

    hue = int.from_bytes(digest[:2], "big") / 65536
    spread = 0.22 + (digest[2] / 255) * 0.38

    def tone(h, s, v):
        return bytes(round(c * 255) for c in colorsys.hsv_to_rgb(h % 1, s, v))

    bg = tone(hue, 0.35, 0.16)
    colors = (
        tone(hue + 0.04, 0.62, 0.84),
        tone(hue + spread, 0.68, 0.90),
        tone(hue + 0.5 + spread * 0.3, 0.30, 0.96),
    )
    symmetry = digest[3] % 3  # 0: mirror X, 1: 4-way mirror, 2: rotational 180
    cell = SIZE // 4
    specs = []
    for i in range(16):
        b = digest[4 + i]
        specs.append((b % 6, (b >> 3) % 4, (b >> 5) % len(colors)))

    def cell_spec(gx, gy):
        if symmetry == 0:
            mx = gx if gx < 2 else 3 - gx
            return specs[gy * 2 + mx], gx >= 2, False
        if symmetry == 1:
            mx = gx if gx < 2 else 3 - gx
            my = gy if gy < 2 else 3 - gy
            return specs[my * 2 + mx], gx >= 2, gy >= 2
        idx = gy * 4 + gx
        if idx >= 8:
            return specs[15 - idx], True, True
        return specs[idx], False, False

    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)
        gy, ly = divmod(y, cell)
        for x in range(SIZE):
            gx, lx = divmod(x, cell)
            (kind, rot, ci), fx, fy = cell_spec(gx, gy)
            u = ((cell - 1 - lx) if fx else lx) + 0.5
            v = ((cell - 1 - ly) if fy else ly) + 0.5
            for _ in range(rot):
                u, v = cell - v, u
            if kind == 0:
                cov = 0.0
            elif kind == 1:
                cov = 1.0
            elif kind == 2:  # quarter circle anchored at (0, 0)
                cov = min(1.0, max(0.0, cell - math.hypot(u, v) + 0.5))
            elif kind == 3:  # diagonal half
                cov = min(1.0, max(0.0, (cell - (u + v)) * 0.7071 + 0.5))
            elif kind == 4:  # centered disc
                cov = min(1.0, max(0.0, cell * 0.36 - math.hypot(u - cell / 2, v - cell / 2) + 0.5))
            else:  # half bar
                cov = 1.0 if u <= cell * 0.5 else 0.0
            raw.extend(_blend(bg, colors[ci], cov))
            raw.append(_corner_alpha(x, y))
    return _encode_png(raw)


def emblem(motif, digest):
    """Legacy pixel-art emblem generator kept for backwards compatibility."""
    import colorsys

    hue = int.from_bytes(digest[:2], "big") / 65536

    def tone(h, s, v):
        return bytes(round(c * 255) for c in colorsys.hsv_to_rgb(h % 1, s, v))

    palette = {".": tone(hue, .65, .24), "a": tone(hue + .05, .65, .87),
               "W": b"\xff\xf5\xda", "*": tone(hue + .47, .75, 1)}
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # PNG filter: none
        for x in range(SIZE):
            raw.extend(palette[ICONS[motif][y // 8][x // 8]])
            raw.append(_corner_alpha(x, y))
    return _encode_png(raw)


def portrait(source):
    from io import BytesIO
    try:
        from PIL import Image, ImageChops, ImageDraw, ImageOps
    except ImportError:
        raise SystemExit("Resizing needs Pillow. Use --offline for a generated geometric avatar.")
    with Image.open(source) as original:
        art = ImageOps.exif_transpose(original).convert("RGBA")
        art = ImageOps.fit(art, (SIZE, SIZE), method=Image.Resampling.LANCZOS)
    mask = Image.new("L", (SIZE * 4, SIZE * 4))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), 96, fill=255)
    art.putalpha(ImageChops.multiply(art.getchannel("A"), mask.resize(art.size, Image.Resampling.LANCZOS)))
    output = BytesIO()
    art.save(output, format="PNG")
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", help="stable, non-secret conversation key")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--image", type=Path, help="resize and publish a local PNG or JPEG")
    mode.add_argument("--offline", action="store_true", help="generate a deterministic geometric avatar without Pillow")
    mode.add_argument("--emblem", choices=ICONS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if not args.key.strip():
        parser.error("supply a nonempty conversation key")
    home = Path(os.environ.get("OFFICE_HOME") or Path.home() / ".local/share/agent-office")
    if not home.is_absolute():
        parser.error("OFFICE_HOME must be absolute")
    directory = home / "avatars"
    digest = hashlib.sha256(args.key.encode()).digest()
    target = directory / (digest.hex() + ".png")
    if not target.exists():
        if not args.image and not args.offline and not args.emblem:
            return
        if args.image:
            data = portrait(args.image)
        elif args.offline:
            data = geometric(digest)
        else:
            data = emblem(args.emblem, digest)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Publish only a complete file. Concurrent writers reuse the first result.
        with tempfile.NamedTemporaryFile(dir=directory) as temp:
            temp.write(data)
            temp.flush()
            try:
                os.link(temp.name, target)
            except FileExistsError:
                pass
    if target.is_symlink() or not target.is_file():
        parser.error("expected a regular avatar file")
    print(target)


if __name__ == "__main__":
    main()
