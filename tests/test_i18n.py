from src.utils.i18n import LANGS, TEXTS, make_translator


def test_all_languages_have_same_keys():
    base = set(TEXTS["uz"])
    for lang in LANGS:
        assert set(TEXTS[lang]) == base, lang


def test_formatting_placeholders():
    for lang in LANGS:
        t = make_translator(lang)
        assert "T-ABC123" in t("ticket_saved", tid="T-ABC123")
        assert "1500" in t("too_long", n=1500)


def test_unknown_language_falls_back_to_uz():
    assert make_translator("xx")("back") == TEXTS["uz"]["back"]
