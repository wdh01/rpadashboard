from __future__ import annotations

import hashlib
import io
import mimetypes
import re
import secrets
import unicodedata
from pathlib import Path

import bcrypt
import bleach
from bleach.css_sanitizer import CSSSanitizer
from PIL import Image, UnidentifiedImageError

ALLOWED_TAGS = [
    "p",
    "br",
    "div",
    "span",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "strong",
    "b",
    "em",
    "i",
    "u",
    "s",
    "strike",
    "ul",
    "ol",
    "li",
    "blockquote",
    "pre",
    "code",
    "a",
    "img",
    "table",
    "thead",
    "tbody",
    "tfoot",
    "tr",
    "th",
    "td",
    "hr",
    "figure",
    "figcaption",
]

ALLOWED_ATTRS = {
    "a": ["href", "title", "target", "rel"],
    "img": ["src", "alt", "title", "width", "height"],
    "td": ["colspan", "rowspan", "style"],
    "th": ["colspan", "rowspan", "style"],
    "table": ["style"],
    "p": ["style"],
    "div": ["style"],
    "span": ["style"],
    "h1": ["style"],
    "h2": ["style"],
    "h3": ["style"],
    "h4": ["style"],
    "h5": ["style"],
    "h6": ["style"],
    "li": ["style"],
}

_CSS_SANITIZER = CSSSanitizer(
    allowed_css_properties=[
        "color",
        "background-color",
        "font-size",
        "font-weight",
        "font-style",
        "text-align",
        "text-decoration",
        "line-height",
        "margin-left",
        "padding-left",
        "width",
        "height",
        "border",
        "border-collapse",
    ]
)


def sanitize_html(html: str | None) -> str:
    if not html:
        return ""
    return bleach.clean(
        html,
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRS,
        protocols=["http", "https", "mailto"],
        strip=True,
        css_sanitizer=_CSS_SANITIZER,
    )


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except (ValueError, TypeError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def safe_filename(filename: str | None) -> str:
    name = Path(filename or "file").name
    name = unicodedata.normalize("NFKC", name)
    name = re.sub(r"[\x00-\x1f\x7f]", "", name).strip()
    name = name.replace("/", "_").replace("\\", "_")
    if not name:
        name = "file"
    if len(name) > 180:
        stem = Path(name).stem[:120]
        suffix = Path(name).suffix[:20]
        name = stem + suffix
    return name


def inspect_image(data: bytes) -> tuple[str, str] | None:
    """Return (extension, mime) for a supported image, otherwise None."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            fmt = (image.format or "").upper()
            image.verify()
        mapping = {
            "PNG": ("png", "image/png"),
            "JPEG": ("jpg", "image/jpeg"),
            "GIF": ("gif", "image/gif"),
            "WEBP": ("webp", "image/webp"),
        }
        return mapping.get(fmt)
    except (UnidentifiedImageError, OSError, ValueError):
        return None


ALLOWED_ATTACHMENT_EXTENSIONS = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".txt",
    ".csv",
    ".zip",
    ".7z",
    ".rar",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
}


def attachment_mime(filename: str) -> tuple[str, str]:
    suffix = Path(filename).suffix.lower()
    mime, _ = mimetypes.guess_type(filename)
    return suffix, mime or "application/octet-stream"
