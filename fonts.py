"""Font resolution that works on any host.

PIL's ``ImageFont.truetype("DejaVuSans.ttf")`` depends on fontconfig knowing
where DejaVu lives. That holds on a desktop Linux box but *not* on Vercel's
Amazon Linux image, which ships no DejaVu at all. There, the call raises and
every label silently falls back to a 6x11 bitmap font — unreadable at barcode
scale.

So we ship the two TTFs we need in ``assets/fonts/`` and look for them in a
fixed order:

  1. ``assets/fonts/`` next to this module  (always present in the repo)
  2. a set of common system paths
  3. bare filename, letting fontconfig resolve it
  4. PIL's built-in bitmap default  (last resort — tiny but never crashes)

``PIL_FONT_DIR`` can override the search directory, which is handy in tests.
"""

from __future__ import annotations

import os

from PIL import ImageFont

_HERE = os.path.dirname(os.path.abspath(__file__))
_BUNDLED = os.path.join(_HERE, "assets", "fonts")

# System locations worth trying before giving up.
_SYSTEM_DIRS = [
    "/usr/share/fonts/truetype/dejavu",
    "/usr/share/fonts/dejavu",
    "/usr/share/fonts/TTF",
    "/usr/local/share/fonts",
    "/usr/share/fonts",
    "/Library/Fonts",
    "/System/Library/Fonts",
]

_CODES = ("BOLD", "REGULAR")
_NAMES = {
    "BOLD": "DejaVuSans-Bold.ttf",
    "REGULAR": "DejaVuSans.ttf",
}

_resolved: dict[str, str | None] = {}


def _candidates(weight: str) -> list[str]:
    fname = _NAMES[weight]
    out: list[str] = []

    override = os.environ.get("PIL_FONT_DIR")
    if override:
        out.append(os.path.join(override, fname))

    out.append(os.path.join(_BUNDLED, fname))
    for d in _SYSTEM_DIRS:
        out.append(os.path.join(d, fname))

    # Let fontconfig / PIL search by bare name as a last structured attempt.
    out.append(fname)
    return out


def resolve(weight: str = "REGULAR") -> str | None:
    """Return a usable path or bare name for the requested weight, or None.

    ``None`` means nothing was found and the caller should use
    ``ImageFont.load_default()``.
    """
    weight = weight.upper()
    if weight not in ("BOLD", "REGULAR"):
        weight = "REGULAR"

    if weight in _resolved:
        return _resolved[weight]

    for path in _candidates(weight):
        if os.path.isabs(path):
            if os.path.isfile(path):
                _resolved[weight] = path
                return path
        else:
            # Bare filename: probe without loading a full face if possible.
            try:
                ImageFont.truetype(path, 10)
            except Exception:
                continue
            _resolved[weight] = path
            return path

    _resolved[weight] = None
    return None


def load(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Load the requested face at ``size`` px, degrading gracefully.

    Never raises — a missing font must not take the whole render down, because
    the barcode itself is still perfectly valid without its caption.
    """
    weight = "BOLD" if bold else "REGULAR"
    path = resolve(weight)
    if path:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            pass

    # Last resort: PIL's bitmap default. Modern Pillow accepts a size arg.
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def describe() -> dict:
    """Report what resolved — surfaced by /healthz so a bad deploy is visible."""
    return {
        "bold_path": resolve("BOLD"),
        "regular_path": resolve("REGULAR"),
        "bundled_dir": _BUNDLED,
        "bundled_present": os.path.isdir(_BUNDLED),
    }
