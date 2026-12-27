"""Page ranges, such as 1-3, 5, 8

This module does not depend on the graphical interface. Pages are numbered from 1.
"""
import re


def parse(text, page_total):
    """Sorted page numbers described by a text; ValueError if it makes no sense

    `8-` goes to the last page and `-3` starts from the first one.
    """
    pages = set()
    for part in re.split(r"[,;，；、]", text):
        part = part.strip()
        if not part:
            continue
        match = re.fullmatch(r"(\d*)\s*([-–—−])\s*(\d*)|(\d+)", part)
        if match is None or not re.search(r"\d", part):
            raise ValueError(part)
        if match[4]:
            first = last = int(match[4])
        else:
            first = int(match[1] or 1)
            last = int(match[3] or page_total)
        if not 1 <= first <= last <= page_total:
            raise ValueError(part)
        pages.update(range(first, last + 1))
    if not pages:
        raise ValueError(text)
    return sorted(pages)


def write(pages):
    """Sorted page numbers in the k2pdfopt format: 1-3,5"""
    ranges = []
    for page in pages:
        if ranges and page == ranges[-1][1] + 1:
            ranges[-1][1] = page
        else:
            ranges.append([page, page])
    return ",".join(
        str(first) if first == last else "%d-%d" % (first, last)
        for first, last in ranges
    )
