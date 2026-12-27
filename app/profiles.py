"""What the user chooses, in terms of k2pdfopt options

This module does not depend on the graphical interface.
"""
import app.constant as cst

DOCUMENT_OPTIONS = {
    # -ehl would remove the horizontal lines of the figures
    "article": ["-wrap+", "-ws", "0.200", "-evl", "1"],
    "book": ["-wrap+", "-ws", "0.200", "-col", "1"],
    "scan": ["-wrap+", "-ws", "0.200", "-evl", "1", "-ehl", "1", "-as", "-de", "1.5"],
    # each page, without its margins, on one screen
    "layout": ["-wrap-", "-col", "1", "-f2p", "-2", "-vb", "-2", "-t"],
}
DOCUMENT_TYPES = list(DOCUMENT_OPTIONS)

MAGNIFICATIONS = {1: "0.7", 2: "0.85", 3: None, 4: "1.2", 5: "1.4"}
DEFAULT_TEXT_SIZE = 3
POINTS_PER_INCH = 72

# (k2pdfopt code, name) of each e-reader
DEVICES = [
    (code, cst.DEVICE_CHOICE_MAP[index])
    for index, code in cst.DEVICE_ARGUMENT_MAP.items()
    if code is not None
]


def has_text_size(document):
    """The size of the text can be chosen only if the text is reflowed"""
    return "-wrap+" in DOCUMENT_OPTIONS[document]


def options(
    document, device, text_size=DEFAULT_TEXT_SIZE, page=None, margins=(0, 0, 0, 0)
):
    """k2pdfopt arguments

    `page` (from 1) limits the conversion to one page. `margins` are left out of
    every page: left, top, right and bottom, in points.
    """
    args = ["-mode", "def"] + DOCUMENT_OPTIONS[document]
    magnification = MAGNIFICATIONS[text_size]
    if magnification and has_text_size(document):
        args += ["-mag", magnification]
    # after -mode, which resets them
    for name, margin in zip(("-ml", "-mt", "-mr", "-mb"), margins):
        if margin > 0:
            args += [name, "%.3fin" % (margin / POINTS_PER_INCH)]
    if page is not None:
        args += ["-p", str(page)]
    return args + ["-dev", device, "-a-", "-ui-", "-x"]
