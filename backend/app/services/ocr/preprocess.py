"""Image preprocessing for receipts (Pillow only; OpenCV is not justified yet, see ADR 004).

What helps on receipts and why:
  * grayscale: colour carries no text information and triples the data;
  * autocontrast (1% clip): rescues faded thermal prints, the most common failure;
  * resize into ~1000-2000 px width: Tesseract works best around 300 DPI; tiny phone crops are
    upscaled, huge photos are downscaled (also bounds CPU and memory);
  * Tesseract applies its own Otsu binarisation, so we do NOT threshold by hand (hand
    thresholding often destroys faint text); deskew/denoise need OpenCV and are deferred.
Also measures quality (sharpness, contrast) so the UI can ask for a better photo.
"""

import io
from dataclasses import dataclass

from PIL import Image, ImageFilter, ImageOps, ImageStat

MAX_WIDTH = 2000
MIN_WIDTH = 1000
SHARPNESS_WORKING_WIDTH = 800
# Measured on synthetic receipts (tests/ocr): clean ~1270, faded ~190, readable blur ~140,
# failing blur ~110.
# Sharpness alone cannot separate readable from unreadable blur, so it is only a SECONDARY hint,
# used together with low OCR confidence (see pipeline). Real photos need re-calibration.
BLURRY_BELOW = 400.0
LOW_CONTRAST_BELOW = 60  # of 255, 2nd-98th percentile spread of the original grey image

_LAPLACIAN = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)


@dataclass(frozen=True, slots=True)
class ImageQuality:
    sharpness: float  # variance of the Laplacian; low = blurry
    contrast: int  # spread between 2nd and 98th grey percentile; low = faded

    @property
    def possibly_blurry(self) -> bool:
        return self.sharpness < BLURRY_BELOW

    @property
    def low_contrast(self) -> bool:
        return self.contrast < LOW_CONTRAST_BELOW


def _percentile_spread(gray: Image.Image) -> int:
    hist = gray.histogram()
    total = sum(hist)
    lo = hi = 0
    acc = 0
    for value, count in enumerate(hist):
        acc += count
        if acc >= total * 0.02 and lo == 0:
            lo = value
        if acc >= total * 0.98:
            hi = value
            break
    return hi - lo


def measure_quality(gray: Image.Image) -> ImageQuality:
    small = gray
    if gray.width > SHARPNESS_WORKING_WIDTH:
        ratio = SHARPNESS_WORKING_WIDTH / gray.width
        small = gray.resize((SHARPNESS_WORKING_WIDTH, max(1, int(gray.height * ratio))))
    sharpness = float(ImageStat.Stat(small.filter(_LAPLACIAN)).var[0])
    return ImageQuality(sharpness=sharpness, contrast=_percentile_spread(gray))


def preprocess(image: Image.Image) -> tuple[Image.Image, ImageQuality]:
    gray = ImageOps.exif_transpose(image).convert("L")
    quality = measure_quality(gray)  # measured BEFORE autocontrast so faded prints are detected
    gray = ImageOps.autocontrast(gray, cutoff=1)
    if gray.width < MIN_WIDTH:
        scale = min(2.0, MIN_WIDTH / gray.width)
        gray = gray.resize(
            (int(gray.width * scale), int(gray.height * scale)), Image.Resampling.LANCZOS
        )
    elif gray.width > MAX_WIDTH:
        scale = MAX_WIDTH / gray.width
        gray = gray.resize((MAX_WIDTH, max(1, int(gray.height * scale))), Image.Resampling.LANCZOS)
    return gray, quality


def to_png_bytes(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, format="PNG")  # metadata-free re-encode
    return buf.getvalue()
