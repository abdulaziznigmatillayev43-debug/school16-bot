import pytest

from src.services.analytics import summary_lines
from src.services.exports import build_pdf
from src.utils.quizparse import parse_quiz


def test_quiz_parse_ok():
    r = parse_quiz("1. Savol?\nA) a\n*B) b\n\nIkkinchi\n*A) x\nB) y\nC) z")
    assert r == [("Savol?", ["a", "b"], 1), ("Ikkinchi", ["x", "y", "z"], 0)]


@pytest.mark.parametrize("bad", ["", "Savol\nA) a", "Savol\nA) a\nB) b", "Savol\n*A) a\n*B) b", "Savol\nnoto'g'ri\n*A) a"])
def test_quiz_parse_errors(bad):
    with pytest.raises(ValueError):
        parse_quiz(bad)


def test_pdf_builds():
    data = {"total": 3, "roles": {"student": 2}, "dau": 1, "wau": 2, "mau": 3, "top_classes": [("9-A", 4.5)],
            "top_teachers": [("Ali", 5)], "top_students": [("Vali", 10)], "attendance_pct": 90.0, "open_tickets": 0}
    assert summary_lines(data)
    assert build_pdf(data, "01.01.2026").startswith(b"%PDF")
