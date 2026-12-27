"""Run k2pdfopt. This module does not depend on the graphical interface.

k2pdfopt gives the file names it receives to other programs through a shell, and
reports success even when it could not read the file. So it always works in a
temporary folder, on a copy with a neutral name, and a conversion is successful
only if the expected file has been produced.
"""
import asyncio
import os
import re
import shutil
import sys
import tempfile

OUTPUT_SUFFIX = "_k2opt.pdf"
MARKED_SUFFIX = "_marked.pdf"
PREVIEW_IMAGE = "k2pdfopt_out.png"  # name chosen by k2pdfopt
MESSAGE_LINE_COUNT = 5
MAX_LINE_LENGTH = 2 ** 20


class ConversionError(Exception):
    """The conversion failed

    The message can be shown to the user. `code` lets an interface use its own
    words: missing_source, missing_folder, cannot_run, cannot_write or failed.
    """

    def __init__(self, message, code="failed"):
        super().__init__(message)
        self.code = code


def find_k2pdfopt(folder):
    """Path of k2pdfopt: in `folder`, or installed on the computer, or None"""
    name = "k2pdfopt.exe" if sys.platform == "win32" else "k2pdfopt"
    path = os.path.join(folder, name)
    return path if os.path.exists(path) else shutil.which("k2pdfopt")


def progress(line):
    """(page, page count) if this line of k2pdfopt announces a page, or None"""
    # "2 of 8", or "5 (2 of 3)" when only some pages are converted
    match = re.match(r"SOURCE PAGE (?:\d+ \()?(\d+) of (\d+)", line)
    return (int(match[1]), int(match[2])) if match else None


async def convert(k2pdfopt_path, source_path, output_folder, options, on_line):
    """Convert a file and return the path of the result

    The result goes to `output_folder`, or next to the source if it is empty.
    `on_line` is called with each line written by k2pdfopt.
    """
    output_folder = output_folder or os.path.dirname(os.path.abspath(source_path))
    if not os.path.isdir(output_folder):
        raise ConversionError(
            "The output folder does not exist: " + output_folder, "missing_folder"
        )

    name = os.path.splitext(os.path.basename(source_path))[0]
    result_path = os.path.join(output_folder, name + OUTPUT_SUFFIX)

    with tempfile.TemporaryDirectory(prefix="rebook_") as work_folder:
        await _run(
            k2pdfopt_path,
            source_path,
            ["-o", "result.pdf"] + options,
            work_folder,
            "result.pdf",
            "k2pdfopt could not process this file.",
            on_line,
        )
        _move(os.path.join(work_folder, "result.pdf"), result_path)
        marked_path = os.path.join(work_folder, "source" + MARKED_SUFFIX)
        if os.path.exists(marked_path):
            _move(marked_path, os.path.join(output_folder, name + MARKED_SUFFIX))
    return result_path


async def preview(k2pdfopt_path, source_path, page, options, image_path, on_line):
    """Write the preview of one page to `image_path`"""
    with tempfile.TemporaryDirectory(prefix="rebook_") as work_folder:
        await _run(
            k2pdfopt_path,
            source_path,
            ["-bmp", str(page)] + options,
            work_folder,
            PREVIEW_IMAGE,
            "No preview for page %d. The page may not exist, "
            "or the file can't be read." % page,
            on_line,
        )
        _move(os.path.join(work_folder, PREVIEW_IMAGE), image_path)


def _move(path, destination):
    try:
        shutil.move(path, destination)
    except OSError as error:
        raise ConversionError(
            "Can't write %s\n%s" % (destination, error), "cannot_write"
        ) from error


async def _run(
    k2pdfopt_path, source_path, args, work_folder, expected, failure, on_line
):
    """Run k2pdfopt on a copy of the source and check it wrote `expected`

    `failure` is the beginning of the error message if it did not.
    """
    if not os.path.isfile(source_path):
        raise ConversionError(
            "Can't find the file to convert: " + source_path, "missing_source"
        )

    source_name = "source" + os.path.splitext(source_path)[1].lower()
    try:
        shutil.copyfile(source_path, os.path.join(work_folder, source_name))
        process = await asyncio.create_subprocess_exec(
            os.path.abspath(k2pdfopt_path),
            source_name,
            *args,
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

    if return_code != 0 or not os.path.exists(os.path.join(work_folder, expected)):
        raise ConversionError(
            failure + "\n\n" + "\n".join(lines[-MESSAGE_LINE_COUNT:])
        )
