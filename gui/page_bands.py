"""What is printed on a PDF page: where, and in color or not"""
from collections import Counter

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QPainter

SCALE = 2  # pixels per point: enough for a thin line or the number 1
SIDE = 0.05  # of the width, ignored: dark edges of scanned pages
SMALLEST_INK = 2  # pixels in a row: less is dust
IS_DARK = bytes(1 if level < 128 else 0 for level in range(256))

COLOR_WIDTH = 200  # pixels: a small image is enough to look for colors
COLOR_DIFFERENCE = 50  # between red, green and blue: less is a grey or an old paper
SMALLEST_COLOR = 10  # pixels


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


def has_color(image):
    """Is something printed in color on a page image?"""
    image = image.scaledToWidth(COLOR_WIDTH).convertToFormat(
        QImage.Format.Format_RGBX8888
    )
    pixels = bytes(image.constBits())
    counts = Counter(zip(pixels[0::4], pixels[1::4], pixels[2::4]))
    colored = sum(
        count
        for color, count in counts.items()
        if max(color) - min(color) >= COLOR_DIFFERENCE
    )
    return colored >= SMALLEST_COLOR
