"""Synthetic receipt images (no real receipts, no PII) for realistic OCR tests."""

from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_PATHS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
)

RECEIPT_LINES = [
    "AL-BARKAT RESTAURANT",
    "Tel: 051-1234567",
    "Date: 14/11/2026",
    "2 x Chicken Karahi    1,800.00",
    "Naan                     60.00",
    "Soft Drink              120.00",
    "Subtotal              1,980.00",
    "GST 16%                 316.80",
    "Total                 2,296.80",
    "Cash                  3,000.00",
]


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_PATHS:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def render_receipt(
    lines: list[str] = RECEIPT_LINES, *, size: int = 30, fg: int = 20, bg: int = 255
) -> Image.Image:
    font = _font(size)
    line_h = int(size * 1.5)
    width = int(size * 0.62 * max(len(ln) for ln in lines)) + 80
    img = Image.new("L", (width, line_h * len(lines) + 80), bg)
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        draw.text((40, 40 + i * line_h), line, font=font, fill=fg)
    return img


def faded(img: Image.Image) -> Image.Image:
    """Thermal-paper fade: compress the grey range into a narrow, light band."""
    return img.point(lambda p: 170 + int(p * 0.2))


def blurred(img: Image.Image, radius: float = 4.0) -> Image.Image:
    return img.filter(ImageFilter.GaussianBlur(radius))
