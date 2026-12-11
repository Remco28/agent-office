"""Look up or publish a small immutable conversation portrait. No Office calls."""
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


def emblem(motif, digest):
    """Encode RGBA scanlines with the standard library so offline use needs no setup."""
    import colorsys

    hue = int.from_bytes(digest[:2], "big") / 65536

    def tone(h, s, v):
        return bytes(round(c * 255) for c in colorsys.hsv_to_rgb(h % 1, s, v))

    palette = {".": tone(hue, .65, .24), "a": tone(hue + .05, .65, .87),
               "W": b"\xff\xf5\xda", "*": tone(hue + .47, .75, 1)}
    raw = bytearray()
    for y in range(SIZE):
        raw.append(0)  # PNG filter: none
        dy = max(0, 23.5 - min(y, SIZE - 1 - y))
        for x in range(SIZE):
            dx = max(0, 23.5 - min(x, SIZE - 1 - x))
            alpha = min(1, max(0, 24.5 - math.hypot(dx, dy)))
            raw.extend(palette[ICONS[motif][y // 8][x // 8]])
            raw.append(round(255 * alpha))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def portrait(source):
    from io import BytesIO
    try:
        from PIL import Image, ImageChops, ImageDraw, ImageOps
    except ImportError:
        raise SystemExit("Resizing needs Pillow. Use --emblem for an offline portrait.")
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
    mode.add_argument("--image", type=Path)
    mode.add_argument("--emblem", choices=ICONS)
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
        if not args.image and not args.emblem:
            return
        data = portrait(args.image) if args.image else emblem(args.emblem, digest)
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
