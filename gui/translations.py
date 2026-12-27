"""Texts of the interface

To add a language, copy locales/en.json, name it after the language code
(`nl.json`) and translate the texts. It then appears in the application.
"""
import json
import os

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "locales")
FALLBACK = "en"


def load(language):
    """Texts of a language, by key"""
    with open(os.path.join(FOLDER, language + ".json"), encoding="utf-8") as file:
        return json.load(file)


def available():
    """Name of each available language, by language code"""
    codes = sorted(
        os.path.splitext(name)[0]
        for name in os.listdir(FOLDER)
        if name.endswith(".json")
    )
    return {code: load(code)["language_name"] for code in codes}


def choose(system_locale):
    """Language to use for a system locale such as `fr_BE`"""
    language = system_locale.split("_")[0]
    return language if language in available() else FALLBACK
