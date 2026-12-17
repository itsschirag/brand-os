"""Color math: WCAG contrast, perceptual distance, color-blindness simulation."""
import math
import re

HEX = re.compile(r"^#[0-9A-F]{6}$")

# Machado et al. (2009), full severity, applied to linear RGB.
CVD = {
    "protanopia": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deuteranopia": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritanopia": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}


def normalize(value: str) -> str:
    """Return #RRGGBB, accepting #RGB and lower case."""
    if not isinstance(value, str) or not value.isascii():
        raise ValueError(f"{value!r} is not a hex color such as #1F5C4A")
    v = value.strip().upper()
    if re.fullmatch(r"#[0-9A-F]{3}", v):
        v = "#" + "".join(c * 2 for c in v[1:])
    if not HEX.match(v):
        raise ValueError(f"'{value}' is not a hex color such as #1F5C4A")
    return v


def linear(value: str) -> tuple[float, float, float]:
    h = normalize(value)
    r, g, b = (int(h[i : i + 2], 16) / 255 for i in (1, 3, 5))

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    return lin(r), lin(g), lin(b)


def contrast(a: str, b: str) -> float:
    """WCAG 2 contrast ratio, 1 to 21."""
    lum = sorted((sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), linear(x), strict=True)) for x in (a, b)), reverse=True)
    return (lum[0] + 0.05) / (lum[1] + 0.05)


def _oklab(rgb) -> tuple[float, float, float]:
    r, g, b = rgb
    l = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)  # noqa: E741 (OKLab axis name)
    m = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return (
        0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
    )


def _simulate(rgb, kind: str):
    return tuple(min(1.0, max(0.0, sum(w * c for w, c in zip(row, rgb, strict=True)))) for row in CVD[kind])


def distance(a: str, b: str, vision: str | None = None) -> float:
    """OKLab distance x100: 0 is identical, black to white is 100."""
    x, y = linear(a), linear(b)
    if vision:
        x, y = _simulate(x, vision), _simulate(y, vision)
    return 100 * math.dist(_oklab(x), _oklab(y))
