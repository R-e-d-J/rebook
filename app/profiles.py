"""What the user chooses, in terms of k2pdfopt options

This module does not depend on the graphical interface.
"""
from app import devices, page_ranges

# -rt 0: k2pdfopt must not guess the orientation, except for a scan
DOCUMENT_OPTIONS = {
    # -ehl would remove the horizontal lines of the figures
    "article": ["-rt", "0", "-wrap+", "-ws", "0.200", "-evl", "1"],
    "book": ["-rt", "0", "-wrap+", "-ws", "0.200", "-col", "1"],
    "scan": ["-wrap+", "-ws", "0.200", "-evl", "1", "-ehl", "1", "-as", "-de", "1.5"],
    # each page, without its margins, on one screen
    "layout": ["-rt", "0", "-wrap-", "-col", "1", "-f2p", "-2", "-vb", "-2", "-t"],
}
DOCUMENT_TYPES = list(DOCUMENT_OPTIONS)

MAGNIFICATIONS = {1: "0.7", 2: "0.85", 3: None, 4: "1.2", 5: "1.4"}
DEFAULT_TEXT_SIZE = 3
POINTS_PER_INCH = 72
MAX_AREAS = 32  # k2pdfopt ignores the next ones


class TooManyAreas(Exception):
    """k2pdfopt can't leave out so many different areas"""



def has_text_size(document):
    """The size of the text can be chosen only if the text is reflowed"""
    return "-wrap+" in DOCUMENT_OPTIONS[document]


def options(
    document, device, text_size=DEFAULT_TEXT_SIZE, pages=None, exclusions=()
):
    """k2pdfopt arguments

    `device` is the identifier of the e-reader (see `devices`).
    `pages` limits the conversion to these page numbers, from 1; `exclusions` comes from the
    function of the same name.
    """
    # pylint: disable=redefined-outer-name
    args = ["-mode", "def"] + DOCUMENT_OPTIONS[document]
    magnification = MAGNIFICATIONS[text_size]
    if magnification and has_text_size(document):
        args += ["-mag", magnification]
    args += exclusions  # after -mode, which resets them
    if pages is not None:
        args += ["-p", page_ranges.write(pages)]
    return args + devices.options(device) + ["-a-", "-ui-", "-x"]


def exclusions(pages, blocks=None):
    """k2pdfopt arguments which leave out parts of the pages

    `pages` gives the size (width, height) and the margins (left, top, right, bottom)
    of each page, in points, by page number from 1. What all the pages have in common
    is excluded with margins; the rest with areas, whose number is limited.

    `blocks` gives the areas (left, top, width, height), in points, to leave out of
    a page, by page number from 1.
    """
    common = [min(margins) for margins in zip(*(margins for _size, margins in pages.values()))]
    args = []
    for name, margin in zip(("-ml", "-mt", "-mr", "-mb"), common):
        if margin > 0:
            args += [name, "%.3fin" % (margin / POINTS_PER_INCH)]

    areas = {}  # numbers of the pages where each area is excluded
    for number, (size, margins) in pages.items():
        for side, margin in enumerate(margins):
            if margin > common[side]:
                area = _area(*_side(side, margin, *size))
                areas.setdefault(area, []).append(number)
    for number, page_blocks in (blocks or {}).items():
        for block in page_blocks:
            areas.setdefault(_area(*block), []).append(number)
    if len(areas) > MAX_AREAS:
        raise TooManyAreas
    for area, numbers in areas.items():
        args += ["-ibox" + page_ranges.write(sorted(numbers)), area]
    return args


def _side(side, margin, width, height):
    """Area (left, top, width, height) covered by a margin"""
    return (
        (0, 0, margin, height),
        (0, 0, width, margin),
        (width - margin, 0, margin, height),
        (0, height - margin, width, margin),
    )[side]


def _area(*area):
    """Area in the k2pdfopt format, in inches"""
    return ",".join("%.3f" % (value / POINTS_PER_INCH) for value in area)
