"""What is found on the image of a page"""
import pytest
from PySide6.QtGui import QColor, QImage, QPainter

from gui import page_bands

SCALE = page_bands.SCALE


def page(*areas, color="black"):
    """A page of 600 x 800 points; the areas are (left, top, right, bottom)"""
    image = QImage(600 * SCALE, 800 * SCALE, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    for left, top, right, bottom in areas:
        painter.fillRect(
            round(left * SCALE),
            round(top * SCALE),
            round((right - left) * SCALE),
            round((bottom - top) * SCALE),
            QColor(color),
        )
    painter.end()
    return image


def column(left, right, first=100, step=12):
    return [(left, top, right, top + 9) for top in range(first, 700, step)]


def bottom(area):
    return area[1] + area[3]


def test_the_clicked_line_starts_the_new_screen():
    image = page(*column(50, 290), *column(310, 550, first=106))
    for y in (222, 225, 228):  # the line goes from 220 to 229
        left, top, width, height = page_bands.break_above(image, 400, y - 6 + 0)
        assert (left, left + width) == pytest.approx((310, 550), abs=1)
        assert 211 <= top and top + height <= 214
        assert height > 0


def test_between_two_lines_the_next_one_is_chosen():
    image = page((50, 100, 550, 109), (50, 140, 550, 149))
    area = page_bands.break_above(image, 300, 120)
    assert 130 < area[1] and bottom(area) <= 140


def test_a_click_beside_a_short_line_is_in_its_column():
    lines = column(50, 290)
    lines[5] = (50, 160, 90, 169)  # end of a paragraph
    area = page_bands.break_above(page(*lines, *column(310, 550)), 200, 165)
    assert 157 <= area[1] and bottom(area) <= 160
    assert area[0] == pytest.approx(50, abs=1)


def test_a_small_accent_is_not_a_line():
    image = page((50, 100, 550, 109), (60, 118, 62, 119), (50, 120, 550, 129))
    assert bottom(page_bands.break_above(image, 300, 125)) <= 118


def test_the_lines_of_a_tilted_page_are_found():
    lines = [
        (left, top + left / 30, left + 10, top + left / 30 + 8)
        for top in range(100, 600, 14)
        for left in range(50, 550, 10)
    ]
    area = page_bands.break_above(page(*lines), 300, 254 + 4)
    # around x = 300, the line starts at 240 + 14 = 250 +/- 1
    assert 245 <= area[1] and bottom(area) <= 252


def test_there_is_no_break_without_a_line_below():
    image = page((50, 100, 550, 109))
    assert page_bands.break_above(image, 300, 200) is None
    assert page_bands.break_above(page(), 300, 200) is None


@pytest.mark.parametrize(
    "color, unusable",
    [
        ("red", (1, 0, 0)),
        ("orange", (1, 0, 0)),
        ("#2ca02c", (0, 1, 0)),
        ("cyan", (0, 1, 0)),
        ("#1f77b4", (0, 0, 1)),
    ],
)
def test_the_color_of_the_marks_is_not_in_the_article(color, unusable):
    # otherwise k2pdfopt would take the lines of a figure for marks
    hues = page_bands.hues(page((50, 100, 550, 300), color=color))
    assert page_bands.unused_color(hues) != unusable


def test_black_and_grey_are_not_colors():
    image = page((50, 100, 550, 300), color="#808080")
    assert not page_bands.has_color(image)
    assert not page_bands.hues(image)
    assert page_bands.has_color(page((50, 100, 550, 300), color="red"))


def test_a_title_above_the_columns_does_not_join_them():
    title = (100, 60, 500, 80)
    image = page(title, *column(50, 290), *column(310, 550))
    for y in (95, 104, 125):  # above the first line, on it, on the third one
        left, _top, width, _height = page_bands.break_above(image, 400, y)
        assert (left, left + width) == pytest.approx((310, 550), abs=1)


def test_a_letter_taller_than_the_others_is_not_cut():
    capital = [(50, 100, 56, 101), (52, 101, 54, 109), (50, 109, 56, 110)]
    heading = [*capital, (60, 104, 130, 110)]
    image = page(*heading, *column(50, 290, first=120))
    assert bottom(page_bands.break_above(image, 100, 107)) <= 100


def test_lines_which_touch_each_other_are_separated():
    # the bottom of a letter reaches the next line
    image = page(*column(50, 290, step=10), (100, 100, 102, 700))
    area = page_bands.break_above(image, 200, 155)  # line from 150 to 159
    assert 148.5 <= area[1] and bottom(area) <= 150.5
