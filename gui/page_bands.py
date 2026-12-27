"""Where a PDF page is printed, from top to bottom"""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QPainter

SCALE = 2  # pixels per point: enough for a thin line or the number 1
SIDE = 0.05  # of the width, ignored: dark edges of scanned pages
SMALLEST_INK = 2  # pixels in a row: less is dust
IS_DARK = bytes(1 if level < 128 else 0 for level in range(256))


def printed_bands(document, page):
    """Height of a page and (top, bottom) of its printed bands, in points

    `document` is a QPdfDocument and `page` starts from 0.
    """
    size = document.pagePointSize(page)
    width, height = round(size.width() * SCALE), round(size.height() * SCALE)
    image = QImage(width, height, QImage.Format.Format_Grayscale8)
    image.fill(Qt.GlobalColor.white)
    painter = QPainter(image)
    painter.drawImage(0, 0, document.render(page, QSize(width, height)))
    painter.end()

    pixels, row_length = bytes(image.constBits()), image.bytesPerLine()
    left, right = int(width * SIDE), int(width * (1 - SIDE))
    bands = []
    start = None
    for row in range(height + 1):
        first = row * row_length
        ink = pixels[first + left : first + right].translate(IS_DARK).count(1)
        if row < height and ink >= SMALLEST_INK:
            if start is None:
                start = row
        elif start is not None:
            bands.append((start / SCALE, row / SCALE))
            start = None
    return size.height(), bands
