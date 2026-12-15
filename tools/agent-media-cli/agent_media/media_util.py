"""Media file utilities: stdlib dimension inspection + optional Pillow helpers.

Core API calls work with Python stdlib alone. Pillow (PIL) is optional and used
only when needed for PNG transcoding, mask-edit compositing/dilation, or RGBA
alpha-fringe cleanup.
"""

from __future__ import annotations

import base64
import io
import math
import mimetypes
import struct
from pathlib import Path

from .errors import MediaApiError, MediaUsageError

SUPPORTED_IMAGE_MIMES = ("image/png", "image/jpeg", "image/webp")
SUPPORTED_AUDIO_MIMES = ("audio/mpeg", "audio/mp3", "audio/wav", "audio/x-wav", "audio/ogg", "audio/flac")
SUPPORTED_VIDEO_MIMES = ("video/mp4", "video/webm", "video/quicktime")


def _require_pillow(feature: str):
    try:
        from PIL import Image
        return Image
    except ImportError:
        raise MediaUsageError(
            f"{feature} requires Pillow (PIL). Install it with `pip install pillow` "
            f"or run in an environment with Pillow available."
        ) from None


def guess_image_mime(path: Path) -> str:
    mime, _ = mimetypes.guess_type(str(path))
    if mime not in SUPPORTED_IMAGE_MIMES:
        raise MediaUsageError(
            f"{path}: unsupported image type '{mime}' (use .png, .jpg/.jpeg, or .webp)"
        )
    return mime


def guess_media_mime(path: Path) -> str:
    suffix = path.suffix.lower()
    explicit = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".mp3": "audio/mpeg",
        ".wav": "audio/wav",
        ".ogg": "audio/ogg",
        ".flac": "audio/flac",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mov": "video/quicktime",
        ".pdf": "application/pdf",
        ".txt": "text/plain",
        ".md": "text/markdown",
    }
    if suffix in explicit:
        return explicit[suffix]
    mime, _ = mimetypes.guess_type(str(path))
    if not mime:
        raise MediaUsageError(f"cannot determine MIME type for {path}")
    return mime


def read_image_part(path: Path) -> dict:
    p = Path(path)
    if not p.is_file():
        raise MediaUsageError(f"image not found: {p}")
    return {
        "type": "image",
        "mime_type": guess_image_mime(p),
        "data": base64.b64encode(p.read_bytes()).decode("ascii"),
    }


def _png_size(data: bytes) -> tuple[int, int] | None:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        w, h = struct.unpack(">II", data[16:24])
        return int(w), int(h)
    return None


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return None
    i = 2
    n = len(data)
    sof_markers = {
        0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7,
        0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF,
    }
    while i + 4 <= n:
        if data[i] != 0xFF:
            i += 1
            continue
        while i < n and data[i] == 0xFF:
            i += 1
        if i >= n:
            break
        marker = data[i]
        i += 1
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            continue
        if i + 2 > n:
            break
        seg_len = struct.unpack(">H", data[i : i + 2])[0]
        if marker in sof_markers and i + 7 <= n:
            h, w = struct.unpack(">HH", data[i + 3 : i + 7])
            return int(w), int(h)
        i += seg_len
    return None


def _webp_size(data: bytes) -> tuple[int, int] | None:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunk = data[12:16]
    if chunk == b"VP8X" and len(data) >= 30:
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
        return w, h
    if chunk == b"VP8 " and len(data) >= 30:
        w, h = struct.unpack("<HH", data[26:30])
        return int(w & 0x3FFF), int(h & 0x3FFF)
    if chunk == b"VP8L" and len(data) >= 25:
        bits = struct.unpack("<I", data[21:25])[0]
        w = (bits & 0x3FFF) + 1
        h = ((bits >> 14) & 0x3FFF) + 1
        return int(w), int(h)
    return None


def image_size_bytes(data: bytes) -> tuple[int, int]:
    """Read (width, height) from PNG/JPEG/WEBP bytes without requiring Pillow."""
    for fn in (_png_size, _jpeg_size, _webp_size):
        res = fn(data)
        if res is not None:
            return res
    Image = _require_pillow("reading dimensions of this image format")
    with Image.open(io.BytesIO(data)) as im:
        return im.size


def image_size(path: Path) -> tuple[int, int]:
    p = Path(path)
    if not p.is_file():
        raise MediaUsageError(f"image not found: {p}")
    return image_size_bytes(p.read_bytes())


def nearest_aspect(w: int, h: int, aspects: tuple[str, ...]) -> str:
    r = math.log(w / h)
    return min(
        aspects,
        key=lambda a: abs(math.log(int(a.split(":")[0]) / int(a.split(":")[1])) - r),
    )


def save_png_bytes(blob_bytes: bytes, mime_type: str, out: Path) -> tuple[int, int]:
    """Save raster image bytes as PNG; returns (width, height)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    if mime_type == "image/png" and blob_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        out.write_bytes(blob_bytes)
        return image_size_bytes(blob_bytes)
    Image = _require_pillow("converting non-PNG image output to PNG")
    with Image.open(io.BytesIO(blob_bytes)) as im:
        im.save(out, format="PNG")
        return im.size


def has_alpha_channel(path: Path) -> bool:
    """Detect whether a PNG has an alpha channel (pure stdlib PNG header check, Pillow fallback)."""
    data = Path(path).read_bytes()
    if len(data) >= 26 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        color_type = data[25]
        return color_type in (4, 6)  # grayscale+alpha or RGBA
    try:
        from PIL import Image
        with Image.open(path) as im:
            return "A" in im.getbands()
    except ImportError:
        return False


def load_binary_mask_pil(path: Path, expected_size: tuple[int, int], dilate: int = 0):
    """Load lossless binary PNG mask (white>127 = edit, black<=127 = frozen) via Pillow only."""
    Image = _require_pillow("mask-edit")
    from PIL import ImageFilter

    p = Path(path)
    if not p.is_file():
        raise MediaUsageError(f"--mask not found: {p}")
    if p.suffix.lower() != ".png":
        raise MediaUsageError(
            f"--mask must be a lossless PNG (JPEG masks cause 400 INVALID_ARGUMENT): {p}"
        )
    with Image.open(p) as im:
        if im.size != tuple(expected_size):
            raise MediaUsageError(
                f"--mask is {im.size[0]}x{im.size[1]} but BASE_IMAGE is "
                f"{expected_size[0]}x{expected_size[1]}; dimensions must match exactly"
            )
        gray = im.convert("L")
        mask = gray.point(lambda px: 255 if px > 127 else 0, mode="L")
    if dilate > 0:
        # Iterative 3x3 MaxFilter dilates cleanly for any integer radius
        for _ in range(int(dilate)):
            mask = mask.filter(ImageFilter.MaxFilter(3))
    return mask


def encode_pil_png(im) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def composite_outside_mask_pil(base_img, edited_bytes: bytes, mask_l) -> tuple[object, dict]:
    """Composite edited image ONLY inside white pixels of `mask_l`; pixels outside are byte-exact base."""
    Image = _require_pillow("mask-edit compositing")
    from PIL import ImageChops

    w, h = base_img.size
    mode = "RGBA" if ("A" in base_img.getbands() or "transparency" in base_img.info) else "RGB"
    base_conv = base_img.convert(mode)
    with Image.open(io.BytesIO(edited_bytes)) as ed:
        resized = ed.size != (w, h)
        ed_orig_size = list(ed.size)
        ed_conv = ed.convert(mode)
        if resized:
            ed_conv = ed_conv.resize((w, h), Image.Resampling.LANCZOS)

    result = Image.composite(ed_conv, base_conv, mask_l)

    # C-speed byte-exact verification via ImageChops.difference + mask histogram
    diff = ImageChops.difference(base_conv, result)
    # Any channel > 0 means the pixel changed
    diff_any = ImageChops.lighter(diff.getchannel(0), diff.getchannel(1))
    for ch_idx in range(2, len(diff.getbands())):
        diff_any = ImageChops.lighter(diff_any, diff.getchannel(ch_idx))
    changed_bin = diff_any.point(lambda v: 255 if v > 0 else 0, mode="L")
    inv_mask = ImageChops.invert(mask_l)

    outside_changed_img = ImageChops.darker(changed_bin, inv_mask)
    inside_changed_img = ImageChops.darker(changed_bin, mask_l)

    mask_px = int(sum(mask_l.histogram()[128:]))
    changed_outside = int(sum(outside_changed_img.histogram()[128:]))
    changed_inside = int(sum(inside_changed_img.histogram()[128:]))
    if changed_outside:
        raise MediaApiError(f"internal: {changed_outside} px changed outside the binary mask")

    return result, {
        "edit_resized_from": ed_orig_size if resized else None,
        "mask_px": mask_px,
        "changed_outside_px": changed_outside,
        "changed_inside_px": changed_inside,
    }


def clean_rgba_alpha_pil(path: Path, *, alpha_floor: int = 8) -> dict:
    """Zero out near-transparent fringe pixels (alpha <= alpha_floor) using pure Pillow."""
    Image = _require_pillow("--clean-rgba")
    with Image.open(path) as im:
        rgba = im.convert("RGBA")
        w, h = rgba.size
        pixels = list(rgba.getdata())
    cleaned = []
    zeroed = 0
    for r, g, b, a in pixels:
        if a <= alpha_floor:
            if a != 0 or r != 0 or g != 0 or b != 0:
                zeroed += 1
            cleaned.append((0, 0, 0, 0))
        else:
            cleaned.append((r, g, b, a))
    out_im = Image.new("RGBA", (w, h))
    out_im.putdata(cleaned)
    out_im.save(path, format="PNG")
    return {"alpha_floor": alpha_floor, "zeroed_fringe_px": zeroed, "width": w, "height": h}
