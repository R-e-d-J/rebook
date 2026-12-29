"""Run k2pdfopt. This module does not depend on the graphical interface.

k2pdfopt gives the file names it receives to other programs through a shell, and
reports success even when it could not read the file. So it always works in a
temporary folder, on a copy with a neutral name, and a conversion is successful
only if the expected file has been produced.
"""
import asyncio
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from typing import NamedTuple

from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject, RectangleObject

VERSION_TIMEOUT = 5  # s
OUTPUT_SUFFIX = "_k2opt.pdf"
MARKED_SUFFIX = "_marked.pdf"
RESULT_NAME = "result.pdf"
MESSAGE_LINE_COUNT = 5
MAX_LINE_LENGTH = 2 ** 20


class Part(NamedTuple):
    """Part of a document which is converted in one run of k2pdfopt"""

    options: list
    pages: list = None  # from 1, can be repeated; None: all the document
    is_turned: bool = False  # pages turned to the left
    # Areas (left, top, width, height), in points from the top left corner, to paint
    # on `pages`, by position in this list from 1. k2pdfopt starts a new screen at each
    # mark if its option -bpm1 gives the same color, and removes the mark.
    marks: dict = {}
    mark_color: tuple = (0, 1, 0)


class ConversionError(Exception):
    """The conversion failed

    The message can be shown to the user. `code` lets an interface use its own
    words: missing_source, missing_folder, cannot_copy, cannot_run, cannot_write or
    failed.
    """

    def __init__(self, message, code="failed"):
        super().__init__(message)
        self.code = code


def find_k2pdfopt(folder):
    """Path of k2pdfopt: in `folder`, or installed on the computer, or None"""
    name = "k2pdfopt.exe" if sys.platform == "win32" else "k2pdfopt"
    path = os.path.join(folder, name)
    return path if os.path.exists(path) else shutil.which("k2pdfopt")


def k2pdfopt_version(k2pdfopt_path):
    """Version of k2pdfopt such as "2.55", or None if it can't run"""
    if not k2pdfopt_path:
        return None
    try:
        output = subprocess.run(
            [k2pdfopt_path, "-ui-", "-x", "-?"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=VERSION_TIMEOUT,
            check=False,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(rb"k2pdfopt v(\d+\.\d+)", output)
    return match[1].decode() if match else None


def progress(line):
    """(page, page count) if this line of k2pdfopt announces a page, or None"""
    # "2 of 8", or "5 (2 of 3)" when only some pages are converted
    match = re.match(r"SOURCE PAGE (?:\d+ \()?(\d+) of (\d+)", line)
    return (int(match[1]), int(match[2])) if match else None


async def convert(k2pdfopt_path, source_path, output_folder, parts, on_progress):
    """Convert a file and return the path of the result

    The result goes to `output_folder`, or next to the source if it is empty. It is
    made of the results of all the `parts`, in order. `on_progress` is called with the
    page being converted, and the page count.
    """
    output_folder = output_folder or os.path.dirname(os.path.abspath(source_path))
    if not os.path.isdir(output_folder):
        raise ConversionError(
            "The output folder does not exist: " + output_folder, "missing_folder"
        )

    name = os.path.splitext(os.path.basename(source_path))[0]
    result_path = os.path.join(output_folder, name + OUTPUT_SUFFIX)

    with tempfile.TemporaryDirectory(prefix="rebook_") as work_folder:
        results = []
        done = 0
        total = sum(len(part.pages or []) for part in parts)

        def read_progress(line):
            page = progress(line)
            if page:
                on_progress(done + page[0], total or page[1])

        for number, part in enumerate(parts):
            folder = os.path.join(work_folder, str(number))
            os.mkdir(folder)
            if await _run(k2pdfopt_path, source_path, part, folder, read_progress):
                results.append(os.path.join(folder, RESULT_NAME))
            done += len(part.pages or [])
        _move(_join(results, work_folder), result_path)
        marked_path = os.path.join(work_folder, "0", "source" + MARKED_SUFFIX)
        if os.path.exists(marked_path):
            _move(marked_path, os.path.join(output_folder, name + MARKED_SUFFIX))
    return result_path


def _join(paths, work_folder):
    """Path of a PDF made of others"""
    if not paths:
        raise ConversionError("There is nothing on these pages.")
    if len(paths) == 1:
        return paths[0]
    joined_path = os.path.join(work_folder, RESULT_NAME)
    writer = PdfWriter()
    for path in paths:
        writer.append(path)
    writer.write(joined_path)
    return joined_path


def _move(path, destination):
    try:
        shutil.move(path, destination)
    except OSError as error:
        raise ConversionError(
            "Can't write %s\n%s" % (destination, error), "cannot_write"
        ) from error


def _visible_area(page):
    """Part of a page which is shown: some files declare a larger one"""
    media, crop = page.mediabox, page.cropbox
    left, bottom = max(media.left, crop.left), max(media.bottom, crop.bottom)
    right, top = min(media.right, crop.right), min(media.top, crop.top)
    if left >= right or bottom >= top:
        return media
    return RectangleObject((left, bottom, right, top))


def _keep_visible_area(page):
    """Remove the other areas of a page

    The versions of k2pdfopt do not measure from the same one.
    """
    page.mediabox = page.cropbox = _visible_area(page)


def _copy_source(source_path, copy_path):
    """Copy a file, reduced to the visible area of its pages if it is a PDF"""
    try:
        reader = PdfReader(source_path)
        if reader.is_encrypted:
            reader.decrypt("")
        if any(page.mediabox != page.cropbox for page in reader.pages):
            writer = PdfWriter()
            writer.append(reader)
            for page in writer.pages:
                _keep_visible_area(page)
            writer.write(copy_path)
            return
    except Exception:  # pylint: disable=broad-except
        pass  # k2pdfopt may understand a file which pypdf can't read
    shutil.copyfile(source_path, copy_path)


def _paint(page, areas, color):
    """Paint areas, given as they are seen, on a page"""
    left, bottom, right, top = (float(value) for value in page.mediabox)
    operations = ["%g %g %g rg" % color]
    for x, y, width, height in areas:
        rectangle = {
            0: (left + x, top - y - height, width, height),
            90: (left + y, bottom + x, height, width),
            180: (right - x - width, bottom + y, width, height),
            270: (right - y - height, top - x - width, height, width),
        }[page.rotation % 360]
        operations.append("%.3f %.3f %.3f %.3f re f" % rectangle)
    content = DecodedStreamObject()
    content.set_data("\n".join(operations).encode())
    layer = PdfWriter()
    layer_page = layer.add_blank_page(1, 1)
    layer_page.mediabox = RectangleObject((left, bottom, right, top))
    layer_page[NameObject("/Contents")] = content
    file = io.BytesIO()
    layer.write(file)
    page.merge_page(PdfReader(file).pages[0])


def copy_pages(
    source_path, copy_path, pages, is_turned=False, marks=None, mark_color=(0, 1, 0)
):
    """Write some pages of a PDF, from 1, to another one

    They are turned to the left if asked; for `marks`, see `Part`.
    """
    try:
        reader = PdfReader(source_path)
        if reader.is_encrypted:
            reader.decrypt("")  # changes are restricted, but not reading
        writer = PdfWriter()
        for position, number in enumerate(pages, 1):
            page = writer.add_page(reader.pages[number - 1])
            _keep_visible_area(page)
            if marks and marks.get(position):
                _paint(page, marks[position], mark_color)
            if is_turned:
                page.rotate(270)
        writer.write(copy_path)
    except Exception as error:  # pylint: disable=broad-except
        # damaged files cause all kinds of errors
        raise ConversionError(
            "Can't copy the pages of this file\n%r" % error, "cannot_copy"
        ) from error


async def _run(k2pdfopt_path, source_path, part, work_folder, on_line):
    """Run k2pdfopt on a copy of the source and check that there is a result

    Return False if it is empty, because the pages are blank.
    """
    if not os.path.isfile(source_path):
        raise ConversionError(
            "Can't find the file to convert: " + source_path, "missing_source"
        )

    source_name = "source" + os.path.splitext(source_path)[1].lower()
    copy_path = os.path.join(work_folder, source_name)
    if part.pages is not None:
        copy_pages(
            source_path,
            copy_path,
            part.pages,
            part.is_turned,
            part.marks,
            part.mark_color,
        )
    try:
        if part.pages is None:
            _copy_source(source_path, copy_path)
        process = await asyncio.create_subprocess_exec(
            os.path.abspath(k2pdfopt_path),
            source_name,
            "-o",
            RESULT_NAME,
            *part.options,
            cwd=work_folder,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            limit=MAX_LINE_LENGTH,
        )
    except OSError as error:
        raise ConversionError(
            "Can't run k2pdfopt\n%s" % error, "cannot_run"
        ) from error

    lines = []
    try:
        async for raw_line in process.stdout:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if line:
                lines.append(line)
                on_line(line)
        return_code = await process.wait()
    finally:
        if process.returncode is None:  # aborted
            process.kill()
            await process.wait()

    if return_code == 0 and any(line.startswith("0 pages written") for line in lines):
        return False
    if return_code != 0 or not os.path.exists(os.path.join(work_folder, RESULT_NAME)):
        raise ConversionError(
            "k2pdfopt could not process this file.\n\n"
            + "\n".join(lines[-MESSAGE_LINE_COUNT:])
        )
    return True
