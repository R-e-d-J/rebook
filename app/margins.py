"""Find the headers and footers of a document

This module does not depend on the graphical interface.

A header is a thin band, separated from the text by a blank larger than the space
between two lines, which is at the same place on many pages. Only what is printed is
considered, not the words, so scanned documents are supported. Positions are parts of
the height of the page.
"""
ZONE = 0.15  # part of the page, at each end, where headers and footers are
# points
THICKNESS = 26  # largest band: two lines
SMALLEST_BLANK = 5
SAME_PLACE = 10  # largest difference between two pages
PADDING = 6  # preferred distance after a header

BLANK_RATIO = 1.5  # of the space between two lines
PAGE_RATIO = 0.4  # of the pages must have the header
MOST_SPECIAL_PAGES = 10  # with their own margin: more means a wrong detection


def find(pages):
    """Margins which leave out the headers and footers

    `pages` gives, for each page, its height and the bands (top, bottom) of what is
    printed on it, from top to bottom. The result is the (top, bottom) margins of the
    document, and those of the pages which need others, by index.
    """
    upside_down = [
        (height, [(height - bottom, height - top) for top, bottom in reversed(bands)])
        for height, bands in pages
    ]
    top, special_top = _find_header(pages)
    bottom, special_bottom = _find_header(upside_down)
    special = {
        index: (special_top.get(index, top), special_bottom.get(index, bottom))
        for index in sorted(set(special_top) | set(special_bottom))
    }
    return (top, bottom), special


def _find_header(pages):
    """Top margin of the document, and of the pages which need another"""
    printed = {index: page for index, page in enumerate(pages) if page[1]}
    ends = {index: _band_ends(*page) for index, page in printed.items()}

    def is_repeated(end):
        same_place = [
            index
            for index, (height, _bands) in printed.items()
            if any(abs(other - end) * height <= SAME_PLACE for other in ends[index])
        ]
        return len(same_place) >= max(2, PAGE_RATIO * len(printed))

    # where the margin can be on each page without cutting anything but the header
    blanks = {}
    has_header = False
    for index, (height, bands) in printed.items():
        header_end = max(filter(is_repeated, ends[index]), default=None)
        if header_end is None:
            blanks[index] = (0, bands[0][0] / height)
        else:
            has_header = True
            text_top = next(top for top, _ in bands if top / height > header_end)
            blanks[index] = (header_end, text_top / height)
    if not has_header:
        return 0, {}

    def margin(index):
        start, end = blanks[index]
        if start == 0:
            return 0
        return min(start + PADDING / printed[index][0], (start + end) / 2)

    def fitting_pages(position):
        return sum(start <= position <= end for start, end in blanks.values())

    # the same margin for as many pages as possible, then the largest one
    common = max(map(margin, blanks), key=lambda value: (fitting_pages(value), value))
    special = {
        index: margin(index)
        for index, (start, end) in blanks.items()
        if not start <= common <= end
    }
    if len(special) > MOST_SPECIAL_PAGES:
        return 0, {}
    return common, special


def _band_ends(height, bands):
    """End of each band which could belong to a header, from the top"""
    spaces = sorted(
        below[0] - above[1] for above, below in zip(bands, bands[1:])
    )
    line_space = spaces[len(spaces) // 4] if spaces else 0
    smallest_blank = max(SMALLEST_BLANK, BLANK_RATIO * line_space)
    # what is very close belongs together: two lines, or a line and a rule
    groups = []
    for top, bottom in bands:
        if groups and top - groups[-1][1] < smallest_blank:
            groups[-1][1] = bottom
        else:
            groups.append([top, bottom])

    ends = []
    for top, bottom in groups[:-1]:
        if bottom - top > THICKNESS or bottom > ZONE * height:
            break
        ends.append(bottom / height)
    return ends
