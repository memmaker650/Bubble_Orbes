import pytest

from bubblequest import translations
from bubblequest.translations import t


@pytest.fixture(autouse=True)
def reset_language():
    translations.load()
    yield
    translations.set_language("es")


def test_three_languages_in_menu_order():
    assert [lang.code for lang in translations.languages()] == ["es", "en", "fr"]
    assert [lang.flag for lang in translations.languages()] == ["es", "uk", "fr"]


def test_all_languages_have_same_keys():
    keys = [set(lang.texts) for lang in translations.languages()]
    assert keys[0] == keys[1] == keys[2]


def test_texts_change_with_language():
    assert t("win.title", level=2) == "Nivel 2 completado"
    translations.set_language("en")
    assert t("win.title", level=2) == "Level 2 complete"
    translations.set_language("fr")
    assert t("win.title", level=2) == "Niveau 2 terminé"


def test_next_language_cycles():
    seen = []
    for _ in range(4):
        lang = translations.next_language()
        translations.set_language(lang.code)
        seen.append(lang.code)
    assert seen == ["en", "fr", "es", "en"]


def test_unknown_key_shows_key():
    assert t("no.existe") == "no.existe"


def test_format_points_uses_dot_as_thousands_separator():
    from bubblequest.translations import format_points

    assert format_points(0) == "0"
    assert format_points(999) == "999"
    assert format_points(1000) == "1.000"
    assert format_points(12345) == "12.345"
    assert format_points(1234567) == "1.234.567"


def test_hud_score_text_has_thousands_separator():
    from bubblequest import translations
    from bubblequest.translations import format_points, t

    for code in ("es", "en", "fr"):
        translations.set_language(code)
        assert "12.345" in t("hud.score", score=format_points(12345))
    translations.set_language("es")
