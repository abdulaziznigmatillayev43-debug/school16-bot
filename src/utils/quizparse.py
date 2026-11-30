import re

OPTION_RE = re.compile(r"^(\*?)\s*([A-Fa-f])[\).]\s*(.+)$")
HELP = (
    "Savollarni quyidagi shaklda yuboring (savollar orasida bo'sh qator, to'g'ri javob oldiga * qo'ying):\n\n"
    "<code>2 + 2 nechiga teng?\nA) 3\n*B) 4\nC) 5\n\nO'zbekiston poytaxti?\n*A) Toshkent\nB) Samarqand</code>"
)


def parse_quiz(text: str) -> list[tuple[str, list[str], int]]:
    """[(savol, [variantlar], to'g'ri_indeks)] qaytaradi, xato bo'lsa ValueError (xabar bilan)."""
    blocks = [blk.strip() for blk in re.split(r"\n\s*\n", text.strip()) if blk.strip()]
    if not blocks:
        raise ValueError("Savollar topilmadi")
    result = []
    for n, block in enumerate(blocks, 1):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        question = re.sub(r"^\d+[\).]\s*", "", lines[0])
        options, correct = [], []
        for ln in lines[1:]:
            m = OPTION_RE.match(ln)
            if not m:
                raise ValueError(f"{n}-savol: «{ln[:30]}» variant shaklida emas (A) matn)")
            if m.group(1):
                correct.append(len(options))
            options.append(m.group(3).strip()[:100])
        if len(options) < 2 or len(options) > 6:
            raise ValueError(f"{n}-savolda 2 dan 6 gacha variant bo'lishi kerak")
        if len(correct) != 1:
            raise ValueError(f"{n}-savolda to'g'ri javob bitta * bilan belgilanishi kerak")
        result.append((question[:300], options, correct[0]))
    if len(result) > 30:
        raise ValueError("Maksimum 30 ta savol")
    return result
