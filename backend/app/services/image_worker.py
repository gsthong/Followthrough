"""Isolated local native image worker. Binary stdin, bounded binary/JSON stdout.

No user-controlled program names, filenames, shell, network calls or model credentials.
"""

import io
import json
import resource
import sys
import warnings

# Linux deployment/local environment. Kernel limits survive native-code blocking.
resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))

from PIL import Image, ImageOps  # noqa: E402

Image.MAX_IMAGE_PIXELS = 12_000_000


def main():
    raw = sys.stdin.buffer.read(5 * 1024 * 1024 + 1)
    if len(raw) > 5 * 1024 * 1024:
        return 13
    if not (
        raw.startswith(b"\x89PNG\r\n\x1a\n")
        or raw.startswith(b"\xff\xd8\xff")
        or (raw.startswith(b"RIFF") and raw[8:12] == b"WEBP")
    ):
        return 15
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as original:
                if original.format not in {"PNG", "JPEG", "WEBP"}:
                    return 15
                if original.width * original.height > 12_000_000:
                    return 13
                original.load()
                image = ImageOps.exif_transpose(original).convert("RGB")
                image.info.clear()
        if sys.argv[1] == "sanitize":
            image.save(sys.stdout.buffer, format="PNG")
        elif sys.argv[1] == "qr":
            import zxingcpp

            results = zxingcpp.read_barcodes(image, formats=zxingcpp.BarcodeFormat.QRCode)
            if len(results) != 1 or not results[0].text or len(results[0].text) > 8192:
                return 22
            sys.stdout.buffer.write(
                json.dumps({"payload": results[0].text}, ensure_ascii=False).encode()
            )
        else:
            return 22
        return 0
    except Exception:
        return 15


if __name__ == "__main__":
    raise SystemExit(main())
