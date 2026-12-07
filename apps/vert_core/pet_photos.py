"""Pet photos: checked, cleaned and kept in a folder on the server, never in the database (ADR-0048).

Every photo is re-saved as a JPEG of at most 1600 px. Re-saving turns it upright and drops hidden data,
such as the location a phone records. The database keeps only the file's path in `Pet.photo`.
"""
import logging
import secrets
from io import BytesIO

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_BYTES = 10 * 1024 * 1024
MAX_SIDE = 1600
MAX_PIXELS = 50_000_000  # about 8,000 x 6,000; larger images would take too long to read
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
FOLDER = "pet_photos/"

log = logging.getLogger(__name__)


def storage():
    return FileSystemStorage(location=settings.MEDIA_ROOT)


def refuse(message):
    return ValidationError({"photo": message})


def clean_photo(upload):
    """The upload re-saved as JPEG bytes, or ValidationError if it is not a usable JPG, PNG or WebP of 10 MB or less."""
    if upload.size == 0:
        raise refuse("The photo file is empty.")
    if upload.size > MAX_BYTES:
        raise refuse("Choose a photo of 10 MB or less.")
    try:
        with Image.open(upload) as image:
            if image.format not in ALLOWED_FORMATS:
                raise refuse("Choose a JPG, PNG or WebP photo.")
            if image.width * image.height > MAX_PIXELS:
                raise refuse("This photo is too large. Choose a smaller photo.")
            image = ImageOps.exif_transpose(image)
            image.thumbnail((MAX_SIDE, MAX_SIDE))
            if image.mode != "RGB":
                # Transparent parts (PNG, WebP) become white; grey and CMYK photos become ordinary colour.
                image = image.convert("RGBA")
                flat = Image.new("RGB", image.size, "white")
                flat.paste(image, mask=image.getchannel("A"))
                image = flat
            out = BytesIO()
            image.save(out, "JPEG", quality=85, optimize=True)  # no exif= argument, so no hidden data is written
    except ValidationError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise refuse("This file could not be read as a photo. Choose a JPG, PNG or WebP photo.") from None
    return out.getvalue()


def save_photo(content):
    """Write cleaned JPEG bytes under a random name and return the stored path."""
    return storage().save(f"{FOLDER}{secrets.token_hex(16)}.jpg", ContentFile(content))


def delete_photo(path):
    """Remove a stored photo file. Only our own folder is touched, and a missing file is not an error."""
    if not path or not path.startswith(FOLDER) or ".." in path:
        return
    try:
        storage().delete(path)
    except OSError:
        log.warning("Could not delete the old pet photo %s", path)


def open_photo(path):
    """The stored file opened for reading, or None if there is no usable file."""
    if not path or not path.startswith(FOLDER) or ".." in path:
        return None
    try:
        return storage().open(path, "rb")
    except OSError:
        return None
