"""Preview, Convert and Abort buttons"""
import threading

import pytest
from PIL import Image

import app.frames as frames


@pytest.fixture
def source(frame, tmp_path):
    path = tmp_path / "article.pdf"
    path.write_text("original")
    frame.strvar_input_file_path.set(str(path))
    return path


@pytest.fixture
def fake_convert(monkeypatch):
    """Replace the converter: the k2pdfopt run itself is tested in test_converter"""
    calls = []

    async def convert(program, path, folder, options, on_line):
        calls.append({"path": path, "folder": folder, "options": options})
        on_line("from the converter")
        return "/somewhere/article_k2opt.pdf"

    monkeypatch.setattr(frames.converter, "convert", convert)
    return calls


def test_convert_uses_the_output_folder(frame, source, fake_convert, wait_until):
    frame.strvar_output_file_path.set("/my/folder")
    frame.action_convert_pdf()
    wait_until(lambda: fake_convert)
    assert fake_convert[0]["folder"] == "/my/folder"
    assert fake_convert[0]["path"] == str(source)


def test_convert_uses_values_typed_without_clicking(
    frame, source, fake_convert, wait_until
):
    frame.is_column_num_checked.set(True)
    frame.strvar_column_num.set("1")
    frame.action_convert_pdf()
    wait_until(lambda: fake_convert)
    options = fake_convert[0]["options"]
    assert options[options.index("-col") + 1] == "1"


def test_convert_announces_success(frame, source, fake_convert, dialogs, wait_until):
    frame.action_convert_pdf()
    wait_until(lambda: dialogs["info"])
    assert "/somewhere/article_k2opt.pdf" in dialogs["info"][0]
    assert dialogs["error"] == []


def test_convert_announces_failure(frame, source, monkeypatch, dialogs, wait_until):
    async def convert(*args):
        raise frames.converter.ConversionError("damaged file")

    monkeypatch.setattr(frames.converter, "convert", convert)
    frame.action_convert_pdf()
    wait_until(lambda: dialogs["error"])
    assert "damaged file" in dialogs["error"][0]


def test_convert_without_file_is_an_error(frame, dialogs, wait_until):
    frame.action_convert_pdf()
    wait_until(lambda: dialogs["error"])


def test_convert_with_an_invalid_page_range_does_not_start(
    frame, source, fake_convert, dialogs
):
    frame.strvar_page_numbers.set("abc")
    frame.action_convert_pdf()
    assert dialogs["error"]
    assert frame.background_future is None


def test_abort_allows_a_new_conversion(frame, source, monkeypatch, dialogs, wait_until):
    started = threading.Event()

    async def convert(*args):
        started.set()
        await frames.asyncio.sleep(60)

    monkeypatch.setattr(frames.converter, "convert", convert)
    frame.action_convert_pdf()
    wait_until(started.is_set)
    frame.action_abort_conversion()
    wait_until(frame.background_future.done)
    for _ in range(20):
        frame.root.update()
    assert dialogs == {"error": [], "info": []}


def test_window_is_only_updated_from_its_own_thread(
    frame, source, fake_convert, dialogs, monkeypatch, wait_until
):
    threads = set()
    log_string = frame.log_string

    def spy(line):
        threads.add(threading.current_thread())
        log_string(line)

    monkeypatch.setattr(frame, "log_string", spy)
    frame.action_convert_pdf()
    wait_until(lambda: dialogs["info"])
    assert "from the converter" in frame.stdout_text.get("1.0", "end")
    assert threads == {threading.main_thread()}


def test_preview_shows_the_page_without_distortion(
    frame, source, monkeypatch, wait_until
):
    calls = []

    async def preview(program, path, page, options, image_path, on_line):
        calls.append((page, options))
        Image.new("L", (300, 400)).save(image_path)

    monkeypatch.setattr(frames.converter, "preview", preview)
    frame.action_preview_current_page()
    wait_until(lambda: frame.strvar_current_preview_page_num.get() == "Page: 1")
    ratio = frame.preview_image.height() / frame.preview_image.width()
    assert ratio == pytest.approx(400 / 300, abs=0.01)
    assert calls[0][0] == 1
    # `Fast preview` is a preview option
    assert calls[0][1][:2] == ["-rt", "0"]


def test_preview_failure_is_shown(frame, source, monkeypatch, dialogs, wait_until):
    async def preview(*args):
        raise frames.converter.ConversionError("damaged file")

    monkeypatch.setattr(frames.converter, "preview", preview)
    frame.action_preview_current_page()
    wait_until(lambda: dialogs["error"])
    assert "damaged file" in dialogs["error"][0]
    assert frame.strvar_current_preview_page_num.get() == "No Page: 1"
