"""Run k2pdfopt through app.converter

Most tests use a small fake k2pdfopt which writes down what it receives. The
last ones use the real program and are skipped when it can't run here.
"""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys

import pytest
from PySide6.QtPdf import QPdfDocument
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject

from app import converter, profiles

FAKE = """#!{python}
import json, os, sys, time
args = sys.argv[1:]
with open({record!r}, "w") as record:
    json.dump({{"args": args, "content": open(args[0]).read(), "cwd": os.getcwd()}}, record)
print("SOURCE PAGE 1 of 2 (8.3 x 11.7 in)")
print("a problem", file=sys.stderr)
behaviour = {behaviour!r}
if behaviour == "slow":
    sys.stdout.flush()
    time.sleep(60)
if behaviour == "nothing":
    sys.exit(0)
open(args[args.index("-o") + 1], "w").write("converted")
if "-sm" in args:
    open(os.path.splitext(args[0])[0] + "_marked.pdf", "w").write("marked")
if behaviour == "crash":
    sys.exit(3)
"""


@pytest.fixture
def fake(tmp_path):
    """Build a fake k2pdfopt; `fake.received()` returns what it was given"""
    record = tmp_path / "record.json"

    def build(behaviour="ok"):
        path = tmp_path / "fake_k2pdfopt"
        path.write_text(
            FAKE.format(python=sys.executable, record=str(record), behaviour=behaviour)
        )
        path.chmod(0o755)
        return str(path)

    build.received = lambda: json.loads(record.read_text())
    return build


@pytest.fixture
def article(tmp_path):
    folder = tmp_path / "articles"
    folder.mkdir()
    path = folder / "article.pdf"
    path.write_text("original")
    return path


def convert(program, source, folder="", options=(), on_progress=lambda *_page: None):
    parts = [converter.Part(list(options))]
    return asyncio.run(
        converter.convert(program, str(source), str(folder), parts, on_progress)
    )


def test_result_goes_to_the_output_folder(fake, article, tmp_path):
    folder = tmp_path / "liseuse"
    folder.mkdir()
    result = convert(fake(), article, folder)
    assert result == str(folder / "article_k2opt.pdf")
    assert (folder / "article_k2opt.pdf").read_text() == "converted"
    assert os.listdir(article.parent) == ["article.pdf"]


def test_result_goes_next_to_the_source_without_output_folder(fake, article):
    assert convert(fake(), article) == str(article.parent / "article_k2opt.pdf")


def test_marked_source_goes_with_the_result(fake, article, tmp_path):
    folder = tmp_path / "liseuse"
    folder.mkdir()
    convert(fake(), article, folder, ["-sm"])
    assert (folder / "article_marked.pdf").read_text() == "marked"


def test_options_are_passed_on(fake, article):
    convert(fake(), article, options=["-mode", "def", "-dev", "kp3"])
    assert fake.received()["args"][-4:] == ["-mode", "def", "-dev", "kp3"]


@pytest.mark.parametrize(
    "name",
    [
        "with space.pdf",
        "it's 100%b $HOME.pdf",
        "a;touch hacked;.pdf",
        "$(touch hacked).pdf",
        'quote".pdf',
        "-dash.pdf",
        "été.pdf",
    ],
)
def test_any_file_name_is_accepted(fake, article, name):
    source = article.with_name(name)
    article.rename(source)
    result = convert(fake(), source)
    assert os.path.basename(result) == name[:-4] + "_k2opt.pdf"
    assert fake.received()["content"] == "original"
    assert fake.received()["args"][0] == "source.pdf"
    assert not os.path.exists(os.path.join(fake.received()["cwd"], "hacked"))
    assert sorted(os.listdir(source.parent)) == sorted([name, os.path.basename(result)])


def test_djvu_keeps_its_extension(fake, article):
    source = article.with_suffix(".djvu")
    article.rename(source)
    convert(fake(), source)
    assert fake.received()["args"][0] == "source.djvu"


def test_progress_is_reported(fake, article):
    pages = []
    convert(fake(), article, on_progress=lambda *page: pages.append(page))
    assert pages == [(1, 2)]


def test_missing_source_is_an_error(fake, tmp_path):
    with pytest.raises(converter.ConversionError, match="none.pdf"):
        convert(fake(), tmp_path / "none.pdf")


def test_missing_output_folder_is_an_error(fake, article, tmp_path):
    with pytest.raises(converter.ConversionError, match="nowhere"):
        convert(fake(), article, tmp_path / "nowhere")


def test_no_result_is_an_error_even_when_k2pdfopt_reports_success(fake, article):
    with pytest.raises(converter.ConversionError, match="a problem"):
        convert(fake("nothing"), article)


def test_a_crash_is_an_error_and_leaves_no_partial_result(fake, article):
    with pytest.raises(converter.ConversionError):
        convert(fake("crash"), article)
    assert os.listdir(article.parent) == ["article.pdf"]


def test_a_failure_keeps_the_previous_result(fake, article):
    previous = article.parent / "article_k2opt.pdf"
    previous.write_text("previous")
    with pytest.raises(converter.ConversionError):
        convert(fake("crash"), article)
    assert previous.read_text() == "previous"


def test_a_program_that_cannot_start_is_an_error(article, tmp_path):
    with pytest.raises(converter.ConversionError):
        convert(str(tmp_path / "absent"), article)


def test_cancelling_stops_k2pdfopt_and_cleans_up(fake, article):
    async def scenario():
        started = asyncio.Event()
        task = asyncio.ensure_future(
            converter.convert(
                fake("slow"),
                str(article),
                "",
                [converter.Part([])],
                lambda *_page: started.set(),
            )
        )
        await asyncio.wait_for(started.wait(), 20)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, 20)

    asyncio.run(scenario())
    assert not os.path.exists(fake.received()["cwd"])
    assert os.listdir(article.parent) == ["article.pdf"]


# With the real k2pdfopt


def real_k2pdfopt():
    """Path of a k2pdfopt able to run on this computer, or None"""
    project = os.path.dirname(os.path.dirname(os.path.abspath(converter.__file__)))
    for path in (os.path.join(project, "k2pdfopt"), shutil.which("k2pdfopt")):
        try:
            if path and subprocess.run(
                [path, "-a-", "-ui-", "-x", "-?"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=60,
                check=False,
            ).returncode == 0:
                return path
        except (OSError, subprocess.SubprocessError):
            pass
    return None


K2PDFOPT = real_k2pdfopt()
needs_k2pdfopt = pytest.mark.skipif(K2PDFOPT is None, reason="k2pdfopt can't run here")
END = ["-dev", "kp3", "-a-", "-ui-", "-x"]


@pytest.fixture
def two_columns(tmp_path):
    """A one page, two columns PDF"""
    page = Image.new("L", (1240, 1754), 255)
    draw = ImageDraw.Draw(page)
    for left in (100, 660):
        for top in range(120, 1600, 28):
            draw.text((left, top), "lorem ipsum dolor sit amet " * 3, fill=0)
    path = tmp_path / "l'article $1 (100%b).pdf"
    page.save(path, resolution=150)
    return path


@needs_k2pdfopt
def test_real_conversion(two_columns, tmp_path):
    folder = tmp_path / "out"
    folder.mkdir()
    result = convert(K2PDFOPT, two_columns, folder, ["-mode", "def", "-wrap+"] + END)
    with open(result, "rb") as pdf:
        assert pdf.read(5) == b"%PDF-"


@needs_k2pdfopt
def test_real_failure_on_a_damaged_file(tmp_path):
    source = tmp_path / "damaged.pdf"
    source.write_text("this is not a PDF")
    with pytest.raises(converter.ConversionError):
        convert(K2PDFOPT, source, options=END)


# What the interface needs to explain what happens


@pytest.mark.parametrize(
    "line, progress",
    [
        ("SOURCE PAGE 2 of 8 (8.1 x 10.9 in) ... 4 pages saved", (2, 8)),
        ("SOURCE PAGE 5 (2 of 3) (8.1 x 10.9 in) ... 4 pages saved", (2, 3)),
        ("Reading 8 pages from source.pdf ...", None),
    ],
)
def test_progress_is_read_from_the_output(line, progress):
    assert converter.progress(line) == progress


def test_each_kind_of_error_has_a_code(fake, article, tmp_path):
    def code(*args, **kwargs):
        with pytest.raises(converter.ConversionError) as error:
            convert(*args, **kwargs)
        return error.value.code

    assert code(fake(), tmp_path / "none.pdf") == "missing_source"
    assert code(fake(), article, tmp_path / "nowhere") == "missing_folder"
    assert code(str(tmp_path / "absent"), article) == "cannot_run"
    assert code(fake("nothing"), article) == "failed"
    if hasattr(os, "geteuid") and os.geteuid() != 0:
        locked = tmp_path / "locked"
        locked.mkdir(mode=0o500)
        assert code(fake(), article, locked) == "cannot_write"


def test_k2pdfopt_next_to_the_application_is_preferred(tmp_path, monkeypatch):
    monkeypatch.setattr(converter.shutil, "which", lambda name: "/usr/bin/" + name)
    assert converter.find_k2pdfopt(str(tmp_path)) == "/usr/bin/k2pdfopt"
    program = tmp_path / "k2pdfopt"
    program.write_text("")
    assert converter.find_k2pdfopt(str(tmp_path)) == str(program)


# Figures kept whole: some pages are repeated


@pytest.fixture
def three_pages(tmp_path):
    """A PDF whose pages have different widths"""
    pages = [Image.new("L", (width, 300), 255) for width in (100, 200, 300)]
    path = tmp_path / "pages.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:])
    return path


def widths(path):
    return [round(page.mediabox.width) for page in PdfReader(path).pages]


def test_pages_can_be_repeated(three_pages, tmp_path):
    copy = tmp_path / "copy.pdf"
    converter.copy_pages(str(three_pages), str(copy), [1, 2, 2, 3])
    assert widths(copy) == [100, 200, 200, 300]
    assert widths(three_pages) == [100, 200, 300]


def test_a_pdf_with_restrictions_can_be_copied(three_pages, tmp_path):
    # journals often forbid changes; the file opens without password
    writer = PdfWriter(clone_from=str(three_pages))
    writer.encrypt("", "owner", algorithm="AES-256")
    restricted, copy = tmp_path / "restricted.pdf", tmp_path / "copy.pdf"
    writer.write(restricted)
    converter.copy_pages(str(restricted), str(copy), [2, 2])
    assert widths(copy) == [200, 200]


def test_a_file_which_cannot_be_copied_has_its_own_error(article, tmp_path):
    with pytest.raises(converter.ConversionError) as error:
        converter.copy_pages(str(article), str(tmp_path / "copy.pdf"), [1])
    assert error.value.code == "cannot_copy"


@needs_k2pdfopt
def test_real_conversion_with_a_figure(two_columns, tmp_path):
    pages, args = profiles.keep_whole(
        {1: ((595, 842), (0, 0, 0, 0))}, {}, {1: [(50, 300, 500, 200)]}
    )
    options = profiles.options("article", "kp3", exclusions=args)
    result = asyncio.run(
        converter.convert(
            K2PDFOPT,
            str(two_columns),
            str(tmp_path),
            [converter.Part(options, pages)],
            print,
        )
    )
    assert len(PdfReader(result).pages) >= 2


# Several parts: some figures are turned


def test_pages_can_be_turned(three_pages, tmp_path):
    copy = tmp_path / "copy.pdf"
    converter.copy_pages(str(three_pages), str(copy), [2], is_turned=True)
    assert PdfReader(copy).pages[0].rotation == 270  # its top is on the left


def test_the_hidden_edges_of_the_pages_are_not_copied(three_pages, tmp_path):
    # the areas are measured on the visible page, but some k2pdfopt use all of it
    writer = PdfWriter(clone_from=str(three_pages))
    writer.pages[0].cropbox = RectangleObject((10, 20, 90, 280))
    cropped, copy = tmp_path / "cropped.pdf", tmp_path / "copy.pdf"
    writer.write(cropped)
    converter.copy_pages(str(cropped), str(copy), [1])
    assert tuple(PdfReader(copy).pages[0].mediabox) == (10, 20, 90, 280)


def test_parts_are_put_together_in_order(three_pages, fake_k2pdfopt, tmp_path):
    pages = []
    parts = [
        converter.Part(["-a"], [1, 2]),
        converter.Part(["-b"], [2], is_turned=True),
        converter.Part(["-c"], [3]),
    ]
    result = asyncio.run(
        converter.convert(
            fake_k2pdfopt.path,
            str(three_pages),
            str(tmp_path),
            parts,
            lambda *page: pages.append(page),
        )
    )
    assert widths(result) == [100, 200, 200, 300]
    assert [page.rotation for page in PdfReader(result).pages] == [0, 0, 270, 0]
    assert [run[-1] for run in fake_k2pdfopt.runs()] == ["-a", "-b", "-c"]
    assert pages == [(1, 4), (3, 4), (4, 4)]


def blank_and_table(tmp_path):
    """A blank page, then a page with a black frame"""
    page = Image.new("L", (600, 800), 255)
    table = page.copy()
    ImageDraw.Draw(table).rectangle((50, 300, 550, 450), outline=0, width=5)
    path = tmp_path / "table.pdf"
    page.save(path, save_all=True, append_images=[table])
    return path


@needs_k2pdfopt
def test_a_part_without_text_adds_nothing(tmp_path):
    # a table can take a whole page
    path = blank_and_table(tmp_path)
    options = profiles.options("article", "kp3")
    parts = [converter.Part(options, [1]), converter.Part(options, [2])]
    result = asyncio.run(
        converter.convert(K2PDFOPT, str(path), str(tmp_path), parts, print)
    )
    assert len(PdfReader(result).pages) == 1


@needs_k2pdfopt
def test_a_turned_table_fills_one_screen(tmp_path):
    path = blank_and_table(tmp_path)
    parts = profiles.parts(
        {2: ((600, 800), (0, 0, 0, 0))},
        {},
        {},
        {2: [(40, 290, 520, 170)]},
        False,
        document="article",
        device="kp3",
    )
    result = asyncio.run(
        converter.convert(K2PDFOPT, str(path), str(tmp_path), parts, print)
    )
    pages = PdfReader(result).pages
    assert len(pages) == 1
    image = pages[0].images[0].image.convert("L").resize((300, 400))
    image = image.point(lambda grey: 255 if grey < 128 else 0)
    left, top, right, bottom = image.getbbox()
    assert bottom - top > 2 * (right - left)  # it was wider than tall
    assert bottom - top > 0.9 * image.height


# Version of k2pdfopt


def test_the_version_of_k2pdfopt_is_read(fake_k2pdfopt):
    assert converter.k2pdfopt_version(fake_k2pdfopt.path) == "2.55"


def test_there_is_no_version_if_k2pdfopt_cannot_run(tmp_path):
    other = tmp_path / "k2pdfopt"
    other.write_text("not a program")
    assert converter.k2pdfopt_version(str(other)) is None
    assert converter.k2pdfopt_version(str(tmp_path / "missing")) is None
    assert converter.k2pdfopt_version(None) is None


@needs_k2pdfopt
def test_the_version_of_the_real_k2pdfopt_is_read():
    assert re.fullmatch(r"\d+\.\d+", converter.k2pdfopt_version(K2PDFOPT))


# Some files declare pages which are not the ones shown


def with_boxes(source, path, media, crop):
    writer = PdfWriter(clone_from=str(source))
    for page in writer.pages:
        page.mediabox = RectangleObject(media)
        page.cropbox = RectangleObject(crop)
    writer.write(path)
    return path


def boxes(path):
    page = PdfReader(path).pages[0]
    return tuple(page.mediabox), tuple(page.cropbox)


@pytest.mark.parametrize(
    "media, crop, visible",
    [
        ((0, 0, 100, 300), (0, 0, 172, 372), (0, 0, 100, 300)),  # too large
        ((0, 0, 100, 300), (10, 20, 90, 280), (10, 20, 90, 280)),
        ((0, 0, 100, 300), (10, -20, 190, 280), (10, 0, 100, 280)),
    ],
)
@pytest.mark.parametrize("pages", [None, [1, 1]])
def test_k2pdfopt_receives_the_visible_page(
    three_pages, fake_k2pdfopt, tmp_path, media, crop, visible, pages
):
    # otherwise, depending on its version, the areas are shifted
    source = with_boxes(three_pages, tmp_path / "boxes.pdf", media, crop)
    parts = [converter.Part([], pages)]
    result = asyncio.run(
        converter.convert(fake_k2pdfopt.path, str(source), "", parts, print)
    )
    assert boxes(result) == (visible, visible)
    assert boxes(source) == (media, crop)


def test_the_visible_page_is_used_in_a_restricted_file(
    three_pages, fake_k2pdfopt, tmp_path
):
    writer = PdfWriter(clone_from=str(three_pages))
    for page in writer.pages:
        page.cropbox = RectangleObject((0, 0, 500, 500))
    writer.encrypt("", "owner", algorithm="AES-256")
    source = tmp_path / "restricted.pdf"
    writer.write(source)
    convert(fake_k2pdfopt.path, source)
    assert boxes(tmp_path / "restricted_k2opt.pdf") == ((0, 0, 100, 300),) * 2


@needs_k2pdfopt
@pytest.mark.parametrize("extra", [0, 72])
def test_real_exclusion_is_at_the_right_place(tmp_path, extra):
    # two black bands; the second one is left out
    page = Image.new("L", (600, 800), 255)
    draw = ImageDraw.Draw(page)
    draw.rectangle((50, 100, 550, 160), fill=0)
    draw.rectangle((50, 250, 550, 450), fill=0)
    page.save(tmp_path / "bands.pdf")
    source = with_boxes(
        tmp_path / "bands.pdf",
        tmp_path / "boxes.pdf",
        (0, 0, 600, 800),
        (0, 0, 600 + extra, 800 + extra),
    )
    parts = profiles.parts(
        {1: ((600, 800), (0, 0, 0, 0))},
        {1: [(40, 240, 520, 220)]},
        {},
        {},
        True,
        document="layout",
        device="kp3",
    )
    result = asyncio.run(converter.convert(K2PDFOPT, str(source), "", parts, print))
    image = PdfReader(result).pages[0].images[0].image.convert("L").resize((300, 400))
    left, top, right, bottom = image.point(lambda grey: 255 * (grey < 128)).getbbox()
    assert (right - left) / (bottom - top) == pytest.approx(500 / 60, rel=0.15)


# Screen breaks


def lines_of_text(path, count=12):
    """A page of long black lines, each 20 points high, every 40 points"""
    page = Image.new("L", (600, 800), 255)
    draw = ImageDraw.Draw(page)
    for number in range(count):
        for left in range(60, 540, 60):
            top = 100 + 40 * number
            draw.rectangle((left, top, left + 45, top + 20), fill=0)
    page.save(path)
    return path


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("crop", [(0, 0, 600, 800), (30, 50, 630, 850)])
def test_marks_are_drawn_where_they_are_seen(tmp_path, rotation, crop):
    writer = PdfWriter()
    page = writer.add_blank_page(700, 900)
    page.cropbox = RectangleObject(crop)
    page.rotate(rotation)
    source, copy = tmp_path / "blank.pdf", tmp_path / "copy.pdf"
    writer.write(source)
    part = converter.Part([], [1], marks={1: [(100, 200, 90, 12)]})
    converter.copy_pages(str(source), str(copy), part.pages, marks=part.marks)

    document = QPdfDocument(None)
    document.load(str(copy))
    size = document.pagePointSize(0).toSize()
    assert (size.width(), size.height()) == (
        (600, 800) if rotation in (0, 180) else (800, 600)
    )
    image = document.render(0, size)
    colored = [
        (x, y)
        for x in range(size.width())
        for y in range(size.height())
        if image.pixelColor(x, y).alpha() > 128
    ]
    assert min(colored) == pytest.approx((100, 200), abs=1)
    assert max(y for _x, y in colored) == pytest.approx(211, abs=1)


@needs_k2pdfopt
@pytest.mark.parametrize("color", [(1, 0, 0), (0, 1, 0), (0, 0, 1)])
def test_a_real_break_starts_a_new_screen(tmp_path, color):
    source = lines_of_text(tmp_path / "text.pdf", count=6)
    counts = []
    for breaks in ({}, {1: [(60, 212, 480, 1)]}):  # above the fourth line
        parts = profiles.parts(
            {1: ((600, 800), (0, 0, 0, 0))}, {}, {}, {}, True, breaks, color,
            document="article", device="kp3",
        )  # fmt: skip
        result = asyncio.run(
            converter.convert(K2PDFOPT, str(source), "", parts, print)
        )
        counts.append(len(PdfReader(result).pages))
    assert counts[1] == counts[0] + 1
