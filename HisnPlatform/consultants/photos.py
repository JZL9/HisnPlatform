"""Profile photos: accept a common image, keep only a small square WebP.

Re-encoding throws away everything but the pixels (EXIF, GPS, embedded scripts or polyglot payloads),
and the size and pixel limits keep a crafted file from exhausting memory.
"""
import io
import logging
import warnings

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
SIZE = 320
UNREADABLE = _("This file is not a photo HISN can read. Upload a JPEG, PNG or WebP.")

logger = logging.getLogger(__name__)


def process(upload):
    """Return WebP bytes for an uploaded image, or raise ValidationError."""
    if upload.size > MAX_UPLOAD_BYTES:
        raise ValidationError(_("The photo must be 5 MB or smaller."), code="too_big")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(upload) as image:
                if image.format not in ALLOWED_FORMATS:
                    raise ValidationError(_("Upload a JPEG, PNG or WebP photo."), code="format")
                if image.width * image.height > MAX_PIXELS:
                    raise ValidationError(_("This photo is too large. Use one under 40 megapixels."), code="pixels")
                image.load()
                image = ImageOps.exif_transpose(image)
                if image.mode not in ("RGB", "RGBA"):
                    image = image.convert("RGBA" if "transparency" in image.info else "RGB")
                if image.mode == "RGBA":
                    background = Image.new("RGB", image.size, (255, 255, 255))
                    background.paste(image, mask=image.getchannel("A"))
                    image = background
                square = ImageOps.fit(image, (SIZE, SIZE), Image.Resampling.LANCZOS, centering=(0.5, 0.4))
    except ValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValidationError(UNREADABLE, code="invalid")
    except MemoryError:
        raise ValidationError(_("This photo is too large. Use one under 40 megapixels."), code="pixels")
    except Exception:
        # Crafted or damaged files make image decoders raise all sorts of errors (struct.error,
        # IndexError, ZeroDivisionError...). None of them should reach the person as a server error.
        logger.warning("photo upload could not be decoded", exc_info=True)
        raise ValidationError(UNREADABLE, code="invalid")
    output = io.BytesIO()
    try:
        square.save(output, format="WEBP", quality=82, method=6)
    except Exception:
        logger.exception("photo could not be encoded as WebP")
        raise ValidationError(_("The photo could not be saved. Try another one."), code="encode")
    return output.getvalue()
