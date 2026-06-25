"""Externalize base64-embedded images from exported Markdown into sibling files.

Google's Markdown export inlines images as base64 ``data:`` URIs — either inline
(``![alt](data:image/png;base64,...)``) or, more commonly, as reference-style
definitions collected at the bottom (``[image1]: <data:image/png;base64,...>``).
Those blobs bloat the file, don't render in many viewers, and tokenize terribly
when fed to an LLM. This module pulls each image out into its own file named
``<stem>.image-<n>.<ext>`` next to the Markdown and rewrites every reference to a
relative path, preserving each image's original format.
"""
from __future__ import annotations

import base64
import binascii
import re
from pathlib import Path
from typing import Dict, List

# data:image/<subtype>;base64,<payload>
_DATA_URI_RE = re.compile(
    r"data:image/(?P<subtype>[A-Za-z0-9.+-]+);base64,(?P<data>[A-Za-z0-9+/=]+)"
)

# MIME subtype -> file extension. Unlisted subtypes fall back to the subtype itself.
_EXT_BY_SUBTYPE = {
    "jpeg": "jpg",
    "jpg": "jpg",
    "png": "png",
    "gif": "gif",
    "webp": "webp",
    "bmp": "bmp",
    "svg+xml": "svg",
    "tiff": "tiff",
    "x-icon": "ico",
}


def _extension_for(subtype: str) -> str:
    subtype = subtype.lower()
    if subtype in _EXT_BY_SUBTYPE:
        return _EXT_BY_SUBTYPE[subtype]
    return re.sub(r"[^a-z0-9]+", "", subtype) or "img"


def _image_pattern(stem: str) -> re.Pattern:
    """Match files this module generated for ``stem`` (e.g. ``MyDoc.image-1.png``)."""
    return re.compile(re.escape(stem) + r"\.image-\d+\.[A-Za-z0-9]+$")


def doc_image_paths(directory: Path, stem: str) -> List[Path]:
    """Return existing externalized image files belonging to ``stem`` in ``directory``."""
    if not directory.is_dir():
        return []
    pattern = _image_pattern(stem)
    return sorted(
        p for p in directory.iterdir() if p.is_file() and pattern.match(p.name)
    )


def clear_doc_images(directory: Path, stem: str) -> None:
    """Delete previously externalized images for ``stem`` (call before regenerating)."""
    for path in doc_image_paths(directory, stem):
        try:
            path.unlink()
        except OSError:
            pass


def externalize_images(markdown: str, output_dir: Path, stem: str) -> str:
    """Write each embedded base64 image to a sibling file and rewrite references.

    Distinct images are numbered by order of first appearance and written as
    ``<stem>.image-<n>.<ext>`` in ``output_dir``. Both inline and reference-style
    occurrences of the same image collapse to one file. Returns the rewritten
    Markdown; text with no embedded images is returned unchanged.
    """
    replacements: Dict[str, str] = {}
    counter = 0

    def _replace(match: "re.Match[str]") -> str:
        nonlocal counter
        uri = match.group(0)
        if uri in replacements:
            return replacements[uri]
        try:
            raw = base64.b64decode(match.group("data"), validate=True)
        except (binascii.Error, ValueError):
            return uri  # leave malformed data untouched
        counter += 1
        filename = f"{stem}.image-{counter}.{_extension_for(match.group('subtype'))}"
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / filename).write_bytes(raw)
        replacements[uri] = filename
        return filename

    return _DATA_URI_RE.sub(_replace, markdown)
