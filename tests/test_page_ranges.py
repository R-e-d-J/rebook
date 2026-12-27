"""Page ranges typed by the user"""
import pytest

from app import page_ranges


@pytest.mark.parametrize(
    "text, pages",
    [
        ("3", [3]),
        ("1-3", [1, 2, 3]),
        ("1-3, 5, 8", [1, 2, 3, 5, 8]),
        ("1-3;5", [1, 2, 3, 5]),
        (" 1 - 3 ,5 ", [1, 2, 3, 5]),
        ("1\u20133", [1, 2, 3]),  # dash inserted by a text editor
        ("8-", [8, 9, 10]),
        ("-2", [1, 2]),
        ("5, 1-3", [1, 2, 3, 5]),
        ("1-3, 2-4", [1, 2, 3, 4]),
        ("1-3,", [1, 2, 3]),
        ("1，3", [1, 3]),  # Chinese comma
    ],
)
def test_pages_are_understood(text, pages):
    assert page_ranges.parse(text, 10) == pages


@pytest.mark.parametrize("text", ["", " ", ",", "-", "abc", "0", "11", "9-11", "5-3", "1.5", "1-2-3", "1 3"])
def test_what_makes_no_sense_is_refused(text):
    with pytest.raises(ValueError):
        page_ranges.parse(text, 10)


@pytest.mark.parametrize(
    "pages, text", [([4], "4"), ([1, 2, 3], "1-3"), ([1, 2, 3, 5, 8, 9], "1-3,5,8-9")]
)
def test_pages_are_written_for_k2pdfopt(pages, text):
    assert page_ranges.write(pages) == text
