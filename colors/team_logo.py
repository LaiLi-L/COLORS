"""Bounded local team artwork. Public data contains only a small static PNG."""

from base64 import b64decode, b64encode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import struct
from zlib import crc32

from .protocol import require

SIZE = 96
MAX_BYTES = 2 * 1024 * 1024


def read_logo(path):
    """Bind review to the author's attachment before stripping ancillary metadata."""
    from PIL import Image, ImageOps

    path = Path(path)
    require(
        path.is_file()
        and not path.is_symlink()
        and 0 < path.stat().st_size <= MAX_BYTES,
        "Use a local logo up to 2 MiB",
    )
    raw = path.read_bytes()
    try:
        with Image.open(BytesIO(raw), formats=["PNG", "JPEG", "WEBP"]) as image:
            require(
                max(image.size) <= 4096
                and image.width * image.height <= 8_388_608
                and not getattr(image, "is_animated", False),
                "Use a small static image",
            )
            mark = ImageOps.exif_transpose(image).convert("RGBA")
            mark.thumbnail((SIZE, SIZE), Image.Resampling.LANCZOS)
            output = Image.new("RGBA", (SIZE, SIZE))
            output.paste(mark, ((SIZE - mark.width) // 2, (SIZE - mark.height) // 2))
            require(output.getchannel("A").getbbox() is not None, "Logo is transparent")
            # Fresh pixels only. No EXIF, profile, comment, filename or trailing payload.
            stream = BytesIO()
            output.save(stream, format="PNG")
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Use a static PNG, JPEG or WebP logo") from exc
    return sha256(raw).hexdigest(), b64encode(stream.getvalue()).decode("ascii")


def validate_logo(encoded):
    """Reject non-image data, links, extra chunks and stale or oversized assets."""
    from PIL import Image

    require(type(encoded) is str and 0 < len(encoded) <= 65536, "Invalid logo payload")
    raw = b64decode(encoded, validate=True)
    require(raw.startswith(b"\x89PNG\r\n\x1a\n"), "Use an approved PNG logo")
    cursor = 8
    chunks = []
    while cursor + 12 <= len(raw):
        size, kind = struct.unpack_from(">I4s", raw, cursor)
        end = cursor + 12 + size
        require(
            end <= len(raw)
            and kind in (b"IHDR", b"IDAT", b"IEND")
            and crc32(raw[cursor + 4 : end - 4])
            == int.from_bytes(raw[end - 4 : end], "big"),
            "Invalid logo chunk",
        )
        chunks.append(kind)
        cursor = end
    require(
        chunks == [b"IHDR", b"IDAT", b"IEND"]
        and cursor == len(raw)
        and raw[8:12] == b"\0\0\0\r"
        and raw[-12:-8] == bytes(4)
        and struct.unpack_from(">II", raw, 16) == (SIZE, SIZE),
        "Unexpected logo format",
    )
    with Image.open(BytesIO(raw), formats=["PNG"]) as im:
        require(
            im.mode == "RGBA" and im.getchannel("A").getbbox() is not None,
            "Invalid logo pixels",
        )
