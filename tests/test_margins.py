"""Detection of headers and footers"""
import pytest

from app import margins

HEIGHT = 800


def page(*bands):
    """A page, from the (top, bottom) of what is printed on it"""
    return HEIGHT, list(bands)


def text(top, bottom, line=9, gap=3):
    """Lines of text"""
    lines = []
    while top + line <= bottom:
        lines.append((top, top + line))
        top += line + gap
    return lines


def points(result):
    """Margins in points: common top and bottom, then the ones of special pages"""
    (top, bottom), special = result
    return (
        round(top * HEIGHT),
        round(bottom * HEIGHT),
        {number: (round(t * HEIGHT), round(b * HEIGHT)) for number, (t, b) in special.items()},
    )


def test_header_and_footers_are_found():
    pages = [page((50, 62), *text(82, 730), (745, 757), (775, 784))] * 5
    top, bottom, special = points(margins.find(pages))
    assert 62 <= top <= 82
    assert 730 <= HEIGHT - bottom <= 745
    assert special == {}


def test_nothing_is_excluded_without_header():
    pages = [page(*text(60, 740))] * 5
    assert margins.find(pages) == ((0, 0), {})


def test_first_line_of_a_double_spaced_manuscript_is_kept():
    pages = [page(*text(60, 740, line=10, gap=14))] * 5
    assert margins.find(pages) == ((0, 0), {})


def test_header_of_a_double_spaced_manuscript_is_found():
    pages = [page((30, 40), *text(72, 740, line=10, gap=14))] * 5
    top, bottom, _special = points(margins.find(pages))
    assert 40 <= top <= 72
    assert bottom == 0


def test_a_title_isolated_on_one_page_is_kept():
    pages = [page(*text(60, 740))] * 4 + [page((60, 70), *text(90, 740))]
    assert margins.find(pages) == ((0, 0), {})


def test_first_page_without_header_keeps_its_text():
    pages = [page(*text(40, 740))] + [page((40, 50), *text(66, 740))] * 4
    top, _bottom, special = points(margins.find(pages))
    assert 50 <= top <= 66
    assert special[0][0] <= 40


def test_header_lower_on_a_page_does_not_cut_its_text():
    # scanned pages are not placed in the same way
    pages = [page((60, 70), *text(80, 740))] * 4 + [page((68, 78), *text(92, 740))]
    (top, _bottom), special = margins.find(pages)
    last = special.get(4, (top, 0))[0] * HEIGHT
    assert 78 <= last <= 92


def test_a_single_page_has_no_detection():
    assert margins.find([page((50, 60), *text(80, 740))]) == ((0, 0), {})
    assert margins.find([]) == ((0, 0), {})


def test_blank_pages_are_ignored():
    pages = [page((50, 60), *text(80, 740)), page()] * 3
    top, _bottom, special = points(margins.find(pages))
    assert 60 <= top <= 80 and special == {}


def test_pages_of_different_sizes():
    large = (1600, [(top * 2, bottom * 2) for top, bottom in [(50, 60), *text(80, 740)]])
    top, _bottom, _special = points(margins.find([page((50, 60), *text(80, 740)), large]))
    assert 60 <= top <= 80


def test_too_many_special_pages_disable_the_side():
    pages = [page((60, 70), *text(84, 740))] * 20 + [page(*text(40, 740))] * 20
    assert margins.find(pages)[0][0] == 0


@pytest.mark.parametrize("count", [2, 3])
def test_a_short_document(count):
    pages = [page((50, 60), *text(80, 740))] * count
    assert margins.find(pages)[0][0] > 0


def test_a_line_under_the_header_belongs_to_it():
    pages = [page((51, 62), (63, 64), *text(82, 740))] * 5
    top, _bottom, _special = points(margins.find(pages))
    assert 64 <= top <= 82
