"""What is printed on a PDF page: where, in which colors"""
from collections import Counter
from colorsys import rgb_to_hsv

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QPainter

SCALE = 2  # pixels per point: enough for a thin line or the number 1
SIDE = 0.05  # of the width, ignored: dark edges of scanned pages
SMALLEST_INK = 2  # pixels in a row: less is dust
IS_DARK = bytes(1 if level < 128 else 0 for level in range(256))

COLOR_WIDTH = 200  # pixels: a small image is enough to look for colors
COLOR_DIFFERENCE = 50  # between red, green and blue: less is a grey or an old paper
SMALLEST_COLOR = 10  # pixels
MARK_COLORS = {120: (0, 1, 0), 240: (0, 0, 1), 0: (1, 0, 0)}  # by hue
SIMILAR_HUES = 75  # degrees

# Lines of text, in points
COLUMN_SAMPLE = 30  # height which shows the sides of a column
GUTTER = 8  # smallest space between two columns
SMALLEST_LINE = 5
TIGHT_LINES = 18  # more can be several lines which touch each other
HIGHEST_LINE = 40  # more is certainly several lines
TILTED_WIDTH = 60
ACCENT = 2
MARK_HEIGHT = 1
MARK_DISTANCE = 4  # between the middle of the mark and the text
SMALLEST_LINE_INK = 0.01  # of the width: less is the bottom of a g in a tight text


def render(document, page):
    """Image of a page (from 0) of a QPdfDocument, on white paper"""
    size = document.pagePointSize(page)
    pixels = QSize(round(size.width() * SCALE), round(size.height() * SCALE))
    image = QImage(pixels, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    painter.drawImage(0, 0, document.render(page, pixels))
    painter.end()
    return image


def printed_bands(image):
    """(top, bottom) of the printed bands of a page image, in points"""
    image = image.convertToFormat(QImage.Format.Format_Grayscale8)
    pixels, row_length = bytes(image.constBits()), image.bytesPerLine()
    left, right = int(image.width() * SIDE), int(image.width() * (1 - SIDE))
    bands = []
    start = None
    for row in range(image.height() + 1):
        first = row * row_length
        ink = pixels[first + left : first + right].translate(IS_DARK).count(1)
        if row < image.height() and ink >= SMALLEST_INK:
            if start is None:
                start = row
        elif start is not None:
            bands.append((start / SCALE, row / SCALE))
            start = None
    return bands


def break_above(image, x, y):
    """Blank area above the line of text at (or else below) a point of a page image

    The area is (left, top, width, height), in points: it is as wide as the column of
    text. A new screen can start there. None if there is no line.
    """
    image = image.convertToFormat(QImage.Format.Format_Grayscale8)
    pixels, row_length = bytes(image.constBits()), image.bytesPerLine()
    rows = [
        pixels[first : first + image.width()].translate(IS_DARK)
        for first in range(0, image.height() * row_length, row_length)
    ]
    x, y = round(x * SCALE), round(y * SCALE)
    sample = COLUMN_SAMPLE * SCALE
    left, right = _column(rows[max(y - sample, 0) : y + sample], x)
    line = _line(rows, left, right, y)
    if line is not None:  # again without what is above, such as a wide title
        y = max(y, line[0])
        left, right = _column(rows[line[0] : line[0] + sample], x)
        line = _line(rows, left, right, y)
    if line is None or line[1] - line[0] > HIGHEST_LINE * SCALE:
        # the page is tilted: there is no blank from one side to the other
        left = max(left, min(x, right) - TILTED_WIDTH * SCALE // 2)
        right = min(right, left + TILTED_WIDTH * SCALE)
        line = _line(rows, left, right, y)
    if line is None:
        return None
    start, _end, blank = line
    height = min(blank / 2, MARK_HEIGHT * SCALE)
    top = start - min(blank / 2, MARK_DISTANCE * SCALE) - height / 2
    return tuple(value / SCALE for value in (left, top, right - left, height))


def _column(rows, x):
    """(left, right) of the text which is the closest to a column of pixels"""
    if not rows:
        return 0, 0
    ink = 0
    for row in rows:
        ink |= int.from_bytes(row, "big")
    ink = ink.to_bytes(len(rows[0]), "big")
    blank = bytes(GUTTER * SCALE)
    columns = []
    start = ink.find(1)
    while start >= 0:
        end = ink.find(blank, start)
        end = len(ink) if end < 0 else end
        columns.append((start, end))
        start = ink.find(1, end)
    if not columns:
        return 0, len(ink)
    return min(columns, key=lambda column: max(column[0] - x, x - column[1], 0))


def _line(rows, left, right, y):
    """(start, end, blank rows above) of the line at a row, or below; None if none"""
    ink = [row.count(1, left, right) for row in rows]
    previous_end = 0
    for start, end in _lines(ink):
        if end > y:
            break
        previous_end = end
    else:
        return None
    if end - start > TIGHT_LINES * SCALE:
        for cut_start, cut_end in _cuts(ink, start, end, right - left):
            if cut_end > y:
                end = cut_start
                break
            previous_end, start = cut_start, cut_end
    return start, end, start - previous_end


def _lines(ink):
    """(start, end) of the lines which are separated by blank rows"""
    lines = []
    start = None
    for number, count in enumerate([*ink, 0]):
        if count and start is None:
            start = number
        elif not count and start is not None:
            if lines and _is_accent(lines, start):
                start = lines.pop()[0]
            lines.append((start, number))
            start = None
    return lines


def _is_accent(lines, next_start):
    """Is the last line only the accents and dots of the next one?"""
    start, end = lines[-1]
    space_above = start - lines[-2][1] if len(lines) > 1 else start
    space_below = next_start - end
    return max(end - start, space_below) <= ACCENT * SCALE and (
        space_below <= space_above
    )


def _cuts(ink, start, end, width):
    """(start, end) of the rows with little ink between lines which touch each other"""
    cuts = []
    line_start = start
    row = start
    while row < end:
        first = row
        while row < end and ink[row] < width * SMALLEST_LINE_INK:
            row += 1
        if row == first:
            row += 1
        elif min(first - line_start, end - row) >= SMALLEST_LINE * SCALE:
            cuts.append((first, row))
            line_start = row
    return cuts


def hues(image):
    """Number of pixels of each hue (in degrees) of a page image; greys are ignored"""
    image = image.scaledToWidth(COLOR_WIDTH).convertToFormat(
        QImage.Format.Format_RGBX8888
    )
    pixels = bytes(image.constBits())
    result = Counter()
    for color, count in Counter(
        zip(pixels[0::4], pixels[1::4], pixels[2::4])
    ).items():
        if max(color) - min(color) >= COLOR_DIFFERENCE:
            hue, _saturation, _value = rgb_to_hsv(*color)
            result[round(hue * 360) % 360] += count
    return result


def has_color(image):
    """Is something printed in color on a page image?"""
    return sum(hues(image).values()) >= SMALLEST_COLOR


def unused_color(article_hues):
    """Color (red, green, blue), from 0 to 1, which is the least used in an article

    `article_hues` comes from `hues`. The neighbours of the color are taken into
    account because k2pdfopt confuses them.
    """

    def use(hue):
        return sum(
            count
            for other, count in article_hues.items()
            if min(abs(other - hue), 360 - abs(other - hue)) <= SIMILAR_HUES
        )

    return MARK_COLORS[min(MARK_COLORS, key=use)]
