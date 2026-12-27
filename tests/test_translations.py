"""Translation files"""
import re

import pytest

from gui import translations

REFERENCE = translations.load("en")


def test_provided_languages_are_available():
    assert {"en", "es", "fr", "pt", "zh"} <= set(translations.available())
    assert translations.available()["fr"] == "Français"


@pytest.mark.parametrize("language", translations.available())
def test_every_language_is_complete(language):
    texts = translations.load(language)
    assert set(texts) == set(REFERENCE)
    for key, text in texts.items():
        assert text.strip(), key
        assert re.findall(r"{\w+}", text) == re.findall(r"{\w+}", REFERENCE[key]), key


@pytest.mark.parametrize(
    "system, expected",
    [
        ("fr_BE", "fr"),
        ("en_US", "en"),
        ("es_MX", "es"),
        ("pt_BR", "pt"),
        ("zh_CN", "zh"),
        ("xx_XX", "en"),
    ],
)
def test_the_system_language_is_used_when_possible(system, expected):
    assert translations.choose(system) == expected
