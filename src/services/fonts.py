import os

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT_PATHS = [
    r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/Library/Fonts/Arial.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
]
BOLD_PATHS = [
    r"C:\Windows\Fonts\arialbd.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]
_cache: tuple[str, str] | None = None


def get_fonts() -> tuple[str, str]:
    """(oddiy, qalin) shrift nomlari. TTF topilmasa Helvetica (faqat lotin harflari)."""
    global _cache
    if _cache is None:
        regular, bold = "Helvetica", "Helvetica-Bold"
        for path in FONT_PATHS:
            if os.path.exists(path):
                pdfmetrics.registerFont(TTFont("SchoolRegular", path))
                regular = bold = "SchoolRegular"
                break
        if regular == "SchoolRegular":
            for path in BOLD_PATHS:
                if os.path.exists(path):
                    pdfmetrics.registerFont(TTFont("SchoolBold", path))
                    bold = "SchoolBold"
                    break
        _cache = (regular, bold)
    return _cache


def pdf_text(text: str, font: str) -> str:
    """Maxsus apostroflarni oddiyga almashtiradi; Helvetica bo'lsa latin-1 dan tashqarini '?' qiladi."""
    for ch in "ʻʼ’‘`´":
        text = text.replace(ch, "'")
    return text.encode("latin-1", "replace").decode("latin-1") if font.startswith("Helvetica") else text
