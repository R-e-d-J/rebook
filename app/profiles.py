"""What the user chooses, in terms of k2pdfopt options

This module does not depend on the graphical interface.
"""
from app import devices, page_ranges
from app.converter import Part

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
SMALLEST_TURNED_SHAPE = 1.2  # width / height: below, turning gains too little
MAX_AREAS = 32  # k2pdfopt ignores the next ones


class TooManyAreas(Exception):
    """k2pdfopt can't leave out so many different areas"""


def has_text_size(document):
    """The size of the text can be chosen only if the text is reflowed"""
    return "-wrap+" in DOCUMENT_OPTIONS[document]


def options(
    document,
    device,
    text_size=DEFAULT_TEXT_SIZE,
    pages=None,
    exclusions=(),
    color=False,
):
    """k2pdfopt arguments

    `device` is the identifier of the e-reader (see `devices`).
    `pages` limits the conversion to these page numbers, from 1; `exclusions` comes
    from the function of the same name. The result is in shades of grey unless
    `color` is true.
    """
    # pylint: disable=redefined-outer-name, too-many-arguments
    args = ["-mode", "def"] + DOCUMENT_OPTIONS[document]
    magnification = MAGNIFICATIONS[text_size]
    if magnification and has_text_size(document):
        args += ["-mag", magnification]
    args += exclusions  # after -mode, which resets them
    if pages is not None:
        args += ["-p", page_ranges.write(pages)]
    if color:
        args.append("-c")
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


def keep_whole(pages, blocks, figures):
    """Pages to convert and k2pdfopt arguments which keep figures whole

    `pages` and `blocks` are those of `exclusions`; `figures` gives the areas of the
    figures in the same way as `blocks`.

    k2pdfopt keeps an area whole if it is alone on its page. So a page with figures is
    converted without them, and followed by a copy of itself for each figure, which
    starts a new screen. The result is the page numbers of this new document, and the
    arguments to convert it entirely.
    """
    copied_pages = []
    figure_pages = []
    areas = {}  # numbers, in the new document, of the pages which use each area

    def use(option, area):
        areas.setdefault((option, _area(*area)), []).append(len(copied_pages))

    for number, ((width, height), (left, top, right, bottom)) in pages.items():
        copied_pages.append(number)
        # once an area is given for a page, one is needed for each page
        use("-cbox", (left, top, width - left - right, height - top - bottom))
        page_figures = sorted(figures.get(number, []), key=lambda area: area[1])
        for area in blocks.get(number, []) + page_figures:
            use("-ibox", area)
        for area in page_figures:
            copied_pages.append(number)
            figure_pages.append(len(copied_pages))
            use("-cbox", area)

    if len(areas) > MAX_AREAS:
        raise TooManyAreas
    args = []
    for (option, area), numbers in areas.items():
        args += [option + page_ranges.write(numbers), area]
    if figure_pages:
        args += ["-bpl", page_ranges.write(figure_pages)]
    return copied_pages, args


def is_better_turned(width, height):
    """Whether a figure is clearly larger on the screen once turned"""
    return width >= SMALLEST_TURNED_SHAPE * height


def parts(
    pages,
    blocks,
    figures,
    turned_figures,
    is_whole,
    breaks=None,
    break_color=(0, 1, 0),
    **settings,
):
    """Parts to convert, for `converter.convert`

    `pages`, `blocks` and `figures` are those of `keep_whole`; `turned_figures` are
    also kept whole, but turned to the left, each on its own screen, after the text of
    their page. A new screen starts at each of the `breaks`: thin blank areas, given in
    the same way, where a mark of the color `break_color` is painted. `is_whole` tells that `pages` are all those of the document, and
    `settings` are given to `options`.

    A turned figure needs other options than the text, so it is a separate part.
    """
    # the pages are already whole when the layout is kept
    breaks = breaks or {}
    is_copied = any(
        any(areas.values()) for areas in (figures, turned_figures, breaks)
    )
    if settings["document"] == "layout" or not is_copied:
        numbers = None if is_whole else list(pages)
        areas = exclusions(pages, blocks)
        return [Part(options(pages=numbers, exclusions=areas, **settings))]

    result = []
    text_blocks = {
        number: blocks.get(number, []) + turned_figures.get(number, [])
        for number in pages
    }
    text_pages = {}

    def add_text():
        if text_pages:
            numbers, areas = keep_whole(text_pages, text_blocks, figures)
            # on the text, not on the copies of the page for its figures
            marks = {
                numbers.index(number) + 1: breaks[number]
                for number in text_pages
                if breaks.get(number)
            }
            if marks:
                areas += ["-bpm1", ",".join("%g" % level for level in break_color)]
            result.append(
                Part(
                    options(exclusions=areas, **settings),
                    numbers,
                    marks=marks,
                    mark_color=break_color,
                )
            )
            text_pages.clear()

    for number, page in pages.items():
        text_pages[number] = page
        page_figures = sorted(turned_figures.get(number, []), key=lambda area: area[1])
        if page_figures:
            add_text()
        for area in page_figures:
            result.append(_turned_part(number, page[0][0], area, settings))
    add_text()
    return result


def _turned_part(number, page_width, area, settings):
    left, top, width, height = area
    areas = ["-cbox1", _area(top, page_width - left - width, height, width)]
    if settings["document"] == "scan":
        areas.append("-as")
    layout = {**settings, "document": "layout"}
    return Part(options(exclusions=areas, **layout), [number], True)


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
