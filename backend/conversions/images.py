"""Images : PNG, JPEG et WebP entre eux (captures pour SpecGen, documents, présentations).

La transparence est gardée en PNG et WebP ; en JPEG, qui ne la connaît pas, elle est posée sur un fond blanc.
L'orientation des photos de téléphone (EXIF) est appliquée avant la conversion.
"""
from __future__ import annotations

import io

IMAGE_SOURCES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
_FORMATS = {"png": "PNG", "jpeg": "JPEG", "webp": "WEBP"}


def convert_image(content: bytes, target: str, max_width: int | None = None) -> bytes:
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        image = Image.open(io.BytesIO(content))
        image.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Image illisible ou format non reconnu.") from exc
    image = ImageOps.exif_transpose(image)
    if max_width and image.width > max_width:
        image = image.resize((max_width, round(image.height * max_width / image.width)), Image.LANCZOS)

    has_alpha = image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info)
    if target == "jpeg":
        if has_alpha:
            rgba = image.convert("RGBA")
            background = Image.new("RGB", rgba.size, (255, 255, 255))
            background.paste(rgba, mask=rgba.getchannel("A"))
            image = background
        else:
            image = image.convert("RGB")
    elif image.mode not in ("RGB", "RGBA", "L", "LA", "P"):
        image = image.convert("RGBA" if has_alpha else "RGB")

    buffer = io.BytesIO()
    options = {"JPEG": {"quality": 90, "optimize": True}, "WEBP": {"quality": 90}, "PNG": {"optimize": True}}[_FORMATS[target]]
    image.save(buffer, _FORMATS[target], **options)
    return buffer.getvalue()
