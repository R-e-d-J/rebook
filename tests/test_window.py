"""The Qt window, used as a person would"""
import os
import time

import pytest
from PIL import Image, ImageDraw

pytest.importorskip("PySide6.QtPdf")

from PySide6.QtCore import QMimeData, QPoint, QPointF, QSettings, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtPdf import QPdfDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from gui.window import MainWindow


@pytest.fixture(scope="session")
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def wait(qt):
    def wait_for(condition, timeout=20):
        deadline = time.time() + timeout
        while not condition():
            assert time.time() < deadline, "timeout"
            qt.processEvents()
            time.sleep(0.005)

    return wait_for


@pytest.fixture
def article(tmp_path):
    folder = tmp_path / "articles"
    folder.mkdir()
    pages = [Image.new("L", (600, 800), shade) for shade in (255, 200)]
    path = folder / "article.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:])
    return path


@pytest.fixture
def open_window(qt, tmp_path, fake_k2pdfopt):
    windows = []

    def build(language="fr"):
        settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
        if language:
            settings.setValue("language", language)
        window = MainWindow(fake_k2pdfopt.path, settings)
        window.show()
        windows.append(window)
        return window

    yield build
    for window in windows:
        window.close()


@pytest.fixture
def window(open_window):
    return open_window()


@pytest.fixture
def ready(window, article, wait):
    """Window with an article and an e-reader, preview finished"""
    window.open_file(str(article))
    window.choose_device("kp3")
    wait(lambda: window.result_view.page_count() > 0)
    return window


def value(args, name):
    return args[args.index(name) + 1]


def drop(window, path):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path))])
    event = QDropEvent(
        QPointF(5, 5),
        Qt.DropAction.CopyAction,
        data,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.dropEvent(event)


# Choose a file


def test_the_window_starts_by_asking_for_a_file(window):
    assert window.drop_page.isVisible()
    assert "Déposez" in window.drop_title.text()


def test_dropping_an_article_shows_it(window, article):
    drop(window, article)
    assert window.main_page.isVisible()
    assert window.file_name.text() == "article.pdf"
    assert window.page_label.text() == "Page 1 sur 2"
    assert window.original_view.page_count() == 1


@pytest.mark.parametrize("name", ["notes.txt", "damaged.pdf"])
def test_an_unreadable_file_is_explained(window, tmp_path, name):
    path = tmp_path / name
    path.write_text("not a PDF")
    drop(window, path)
    assert window.drop_page.isVisible()
    assert name in window.drop_error.text()


# Preview


def test_no_preview_before_an_e_reader_is_chosen(window, article, fake_k2pdfopt, wait):
    window.open_file(str(article))
    wait(lambda: not window.preview_timer.isActive())
    assert fake_k2pdfopt.runs() == []
    assert "liseuse" in window.result_view.message()


def test_preview_converts_only_the_shown_page(ready, fake_k2pdfopt):
    assert value(fake_k2pdfopt.runs()[-1], "-p") == "1"
    assert value(fake_k2pdfopt.runs()[-1], "-dev") == "kp3"
    assert "-wrap+" in fake_k2pdfopt.runs()[-1]


def test_changing_a_setting_updates_the_preview(ready, fake_k2pdfopt, wait):
    ready.choose_document("layout")
    wait(lambda: "-wrap-" in fake_k2pdfopt.runs()[-1])
    assert not ready.size_slider.isEnabled()
    ready.choose_document("article")
    ready.size_slider.setValue(5)
    wait(lambda: "-mag" in fake_k2pdfopt.runs()[-1])


def test_next_and_previous_page(ready, fake_k2pdfopt, wait):
    ready.next_button.click()
    assert ready.page_label.text() == "Page 2 sur 2"
    assert not ready.next_button.isEnabled()
    wait(lambda: value(fake_k2pdfopt.runs()[-1], "-p") == "2")
    ready.previous_button.click()
    assert ready.page_label.text() == "Page 1 sur 2"
    assert not ready.previous_button.isEnabled()


def test_a_newer_preview_replaces_a_slow_one(window, article, fake_k2pdfopt, wait):
    fake_k2pdfopt.behave("slow")
    window.open_file(str(article))
    window.choose_device("kp3")
    wait(lambda: len(fake_k2pdfopt.runs()) == 1)
    fake_k2pdfopt.behave("ok")
    window.next_button.click()
    wait(lambda: window.result_view.page_count() > 0)
    assert value(fake_k2pdfopt.runs()[-1], "-p") == "2"


def test_a_failed_preview_is_explained(window, article, fake_k2pdfopt, wait):
    fake_k2pdfopt.behave("fail")
    window.open_file(str(article))
    window.choose_device("kp3")
    wait(lambda: "aperçu" in window.result_view.message().lower()
         and window.preview_job is None and fake_k2pdfopt.runs())
    assert window.result_view.page_count() == 0


# Convert


def test_convert_needs_an_e_reader(window, article, fake_k2pdfopt):
    window.open_file(str(article))
    window.convert_button.click()
    assert "liseuse" in window.status.text()
    assert fake_k2pdfopt.runs() == []


def test_convert_writes_next_to_the_article_by_default(ready, article, wait):
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    assert (article.parent / "article_k2opt.pdf").exists()
    assert "article_k2opt.pdf" in ready.status.text()


def test_convert_uses_the_chosen_folder_and_the_whole_article(
    ready, fake_k2pdfopt, tmp_path, wait
):
    folder = tmp_path / "liseuse"
    folder.mkdir()
    ready.set_output_folder(str(folder))
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    assert os.listdir(folder) == ["article_k2opt.pdf"]
    assert "-p" not in fake_k2pdfopt.runs()[-1]


def test_conversion_shows_its_progress_and_can_be_cancelled(
    ready, fake_k2pdfopt, article, wait
):
    fake_k2pdfopt.behave("slow")
    ready.convert_button.click()
    wait(lambda: ready.progress.maximum() == 2)
    assert ready.progress.isVisible() and not ready.convert_button.isVisible()
    assert not ready.settings_panel.isEnabled()
    ready.cancel_button.click()
    wait(lambda: ready.convert_button.isVisible())
    assert ready.settings_panel.isEnabled()
    assert "annulée" in ready.status.text()
    assert os.listdir(article.parent) == ["article.pdf"]


def test_a_failed_conversion_is_explained(ready, fake_k2pdfopt, wait):
    fake_k2pdfopt.behave("fail")
    ready.convert_button.click()
    wait(lambda: ready.details_button.isVisible())
    assert "k2pdfopt" not in ready.status.text()
    assert "technical reason" in ready.error_details
    assert not ready.open_result_button.isVisible()


def test_closing_the_window_stops_the_conversion(ready, fake_k2pdfopt, wait):
    fake_k2pdfopt.behave("slow")
    ready.convert_button.click()
    wait(lambda: ready.progress.maximum() == 2)
    job = ready.convert_job
    ready.close()
    assert job.isFinished()


# Language and memory


def test_the_language_can_be_changed_at_any_time(ready):
    ready.choose_language("en")
    assert ready.convert_button.text() == "Convert"
    assert ready.page_label.text() == "Page 1 of 2"
    ready.choose_language("fr")
    assert ready.convert_button.text() == "Convertir"


def test_choices_are_remembered(ready, open_window, tmp_path):
    ready.set_output_folder(str(tmp_path))
    ready.choose_language("en")
    ready.choose_document("book")
    ready.size_slider.setValue(4)
    ready.close()
    again = open_window(language=None)
    assert again.device() == "kp3"
    assert again.document() == "book"
    assert again.size_slider.value() == 4
    assert again.output_folder == str(tmp_path)
    assert again.convert_button.text() == "Convert"


def test_a_remembered_folder_which_no_longer_exists_is_forgotten(
    window, open_window, tmp_path
):
    folder = tmp_path / "usb"
    folder.mkdir()
    window.set_output_folder(str(folder))
    window.close()
    folder.rmdir()
    assert open_window().output_folder == ""


def test_only_the_latest_preview_is_visible(ready, wait):
    old_pages = [label for _number, label in ready.result_view.pages]
    ready.next_button.click()
    assert not any(label.isVisible() for label in old_pages)


def test_no_preview_is_announced_during_a_conversion(ready, fake_k2pdfopt):
    ready.next_button.click()
    assert "aperçu" in ready.result_view.message()
    ready.convert_button.click()
    assert ready.result_view.message() == "Conversion en cours…"


def test_changing_a_setting_hides_the_previous_result(ready, wait):
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    ready.size_slider.setValue(5)
    assert ready.status.text() == ""
    assert not ready.open_result_button.isVisible()


# Leave out headers and footers


def drag(window, start, end):
    """Drag on the original page; positions are fractions of its size"""
    overlay = window.original_view.overlay
    size = overlay.size()

    def point(position):
        return QPoint(
            min(round(position[0] * size.width()), size.width() - 1),
            min(round(position[1] * size.height()), size.height() - 1),
        )

    button = Qt.MouseButton.LeftButton
    QTest.mousePress(overlay, button, pos=point(start))
    QTest.mouseMove(overlay, point(end))
    QTest.mouseRelease(overlay, button, pos=point(end))


def inches(args, name):
    return float(value(args, name).replace("in", ""))


def test_dragging_the_bottom_line_leaves_out_the_footer(
    ready, article, fake_k2pdfopt, wait
):
    count = len(fake_k2pdfopt.runs())
    drag(ready, (0.5, 1), (0.5, 0.9))
    wait(lambda: len(fake_k2pdfopt.runs()) > count)
    height = page_height(article)
    assert inches(fake_k2pdfopt.runs()[-1], "-mb") == pytest.approx(
        0.1 * height / 72, abs=0.05
    )
    assert "-mt" not in fake_k2pdfopt.runs()[-1]


def page_height(path):
    document = QPdfDocument()
    document.load(str(path))
    return document.pagePointSize(0).height()


def test_each_side_can_be_moved(ready):
    drag(ready, (0, 0.5), (0.1, 0.5))
    drag(ready, (0.5, 0), (0.5, 0.2))
    drag(ready, (1, 0.5), (0.7, 0.5))
    assert ready.original_view.overlay.fractions == pytest.approx(
        [0.1, 0.2, 0.3, 0], abs=0.01
    )


def test_a_part_of_the_page_is_always_kept(ready):
    drag(ready, (0.5, 0), (0.5, 0.99))
    drag(ready, (0.5, 1), (0.5, 0.01))
    _left, top, _right, bottom = ready.original_view.overlay.fractions
    assert top + bottom < 1


def test_drawing_a_block_does_not_move_the_lines(ready):
    drag(ready, (0.5, 0.5), (0.7, 0.2))
    ready.exclude_action.trigger()
    assert ready.original_view.overlay.fractions == [0, 0, 0, 0]


def test_margins_apply_to_all_the_pages(ready, fake_k2pdfopt, wait):
    drag(ready, (0.5, 0), (0.5, 0.1))
    ready.next_button.click()
    assert ready.original_view.overlay.fractions[1] == pytest.approx(0.1, abs=0.01)
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    assert "-mt" in fake_k2pdfopt.runs()[-1]


def test_margins_can_be_reset(ready, fake_k2pdfopt, wait):
    assert not ready.crop_reset_button.isVisible()
    drag(ready, (0.5, 0), (0.5, 0.1))
    assert ready.crop_reset_button.isVisible()
    ready.crop_reset_button.click()
    assert not ready.crop_reset_button.isVisible()
    count = len(fake_k2pdfopt.runs())
    wait(lambda: len(fake_k2pdfopt.runs()) > count)
    assert "-mt" not in fake_k2pdfopt.runs()[-1]


def test_another_article_starts_without_margins(ready, article):
    drag(ready, (0.5, 0), (0.5, 0.1))
    ready.open_file(str(article))
    assert ready.original_view.overlay.fractions == [0, 0, 0, 0]


def test_margins_cannot_change_during_a_conversion(ready, fake_k2pdfopt):
    fake_k2pdfopt.behave("slow")
    ready.convert_button.click()
    drag(ready, (0.5, 0), (0.5, 0.1))
    assert ready.original_view.overlay.fractions == [0, 0, 0, 0]


def test_margins_follow_the_size_of_the_window(ready, qt):
    drag(ready, (0.5, 0), (0.5, 0.2))
    ready.resize(1400, 900)
    qt.processEvents()
    assert ready.original_view.overlay.width() == (
        ready.original_view.pages[0][1].pixmap().deviceIndependentSize().width()
    )
    assert ready.original_view.overlay.fractions[1] == pytest.approx(0.2, abs=0.01)


# Margins of a single page


def test_margins_of_one_page_do_not_change_the_others(ready, fake_k2pdfopt, wait):
    drag(ready, (0.5, 0), (0.5, 0.1))
    ready.next_button.click()
    ready.page_only_box.click()
    drag(ready, (0.5, 0.1), (0.5, 0.4))
    ready.previous_button.click()
    assert not ready.page_only_box.isChecked()
    assert ready.original_view.overlay.fractions[1] == pytest.approx(0.1, abs=0.01)
    ready.next_button.click()
    assert ready.page_only_box.isChecked()
    assert ready.original_view.overlay.fractions[1] == pytest.approx(0.4, abs=0.01)

    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    args = fake_k2pdfopt.runs()[-1]
    assert "-mt" in args and "-ibox2" in args


def test_the_preview_uses_the_margins_of_its_page(ready, article, fake_k2pdfopt, wait):
    ready.next_button.click()
    ready.page_only_box.click()
    count = len(fake_k2pdfopt.runs())
    drag(ready, (0.5, 0), (0.5, 0.5))
    wait(lambda: len(fake_k2pdfopt.runs()) > count)
    assert inches(fake_k2pdfopt.runs()[-1], "-mt") == pytest.approx(
        0.5 * page_height(article) / 72, abs=0.05
    )


def test_a_page_can_go_back_to_the_common_margins(ready):
    drag(ready, (0.5, 0), (0.5, 0.1))
    ready.page_only_box.click()
    drag(ready, (0.5, 0.1), (0.5, 0.4))
    ready.page_only_box.click()
    assert ready.original_view.overlay.fractions[1] == pytest.approx(0.1, abs=0.01)


def test_keeping_everything_on_one_page_only(ready):
    drag(ready, (0.5, 0), (0.5, 0.1))
    ready.page_only_box.click()
    ready.crop_reset_button.click()
    assert ready.original_view.overlay.fractions == [0, 0, 0, 0]
    ready.next_button.click()
    assert ready.original_view.overlay.fractions[1] == pytest.approx(0.1, abs=0.01)
    assert ready.crop_reset_button.isVisible()


def test_another_article_forgets_the_margins_of_the_pages(ready, article):
    ready.page_only_box.click()
    drag(ready, (0.5, 0), (0.5, 0.4))
    ready.open_file(str(article))
    assert not ready.page_only_box.isChecked()
    assert ready.original_view.overlay.fractions == [0, 0, 0, 0]


def test_too_many_different_pages_are_explained(ready, fake_k2pdfopt, monkeypatch):
    monkeypatch.setattr("app.profiles.MAX_AREAS", 0)
    ready.page_only_box.click()
    drag(ready, (0.5, 0), (0.5, 0.4))
    count = len(fake_k2pdfopt.runs())
    ready.convert_button.click()
    assert "Seulement sur cette page" in ready.status.text()
    assert ready.convert_button.isVisible()
    assert len(fake_k2pdfopt.runs()) == count


# Leave out a block inside a page


def draw_excluded(window, start, end):
    drag(window, start, end)
    window.exclude_action.trigger()


def test_drawing_a_block_leaves_it_out_of_this_page(
    ready, article, fake_k2pdfopt, wait
):
    ready.next_button.click()
    count = len(fake_k2pdfopt.runs())
    draw_excluded(ready, (0.75, 0.5), (0.25, 0.25))  # in any direction
    wait(lambda: len(fake_k2pdfopt.runs()) > count)
    args = fake_k2pdfopt.runs()[-1]
    assert value(args, "-p") == "2"
    height = page_height(article) / 72
    area = [float(number) for number in value(args, "-ibox2").split(",")]
    assert area[1] == pytest.approx(0.25 * height, abs=0.05)
    assert area[3] == pytest.approx(0.25 * height, abs=0.05)

    ready.previous_button.click()
    assert ready.original_view.overlay.blocks == []
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    assert "-ibox2" in fake_k2pdfopt.runs()[-1]


def test_several_blocks_can_be_drawn(ready):
    draw_excluded(ready, (0.2, 0.2), (0.4, 0.3))
    draw_excluded(ready, (0.6, 0.6), (0.8, 0.8))
    assert len(ready.original_view.overlay.blocks) == 2


def test_a_block_stays_inside_the_page(ready):
    draw_excluded(ready, (0.5, 0.5), (2, 2))
    assert ready.original_view.overlay.blocks[0] == pytest.approx(
        (0.5, 0.5, 0.5, 0.5), abs=0.01
    )


def test_a_simple_click_draws_nothing(ready, fake_k2pdfopt):
    drag(ready, (0.5, 0.5), (0.5, 0.5))
    assert ready.original_view.overlay.blocks == []
    assert not ready.preview_timer.isActive()


def test_a_block_can_be_removed(ready):
    draw_excluded(ready, (0.2, 0.2), (0.4, 0.3))
    draw_excluded(ready, (0.6, 0.6), (0.8, 0.8))
    overlay = ready.original_view.overlay
    cross = overlay.cross(overlay.blocks[0]).center().toPoint()
    QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=cross)
    assert len(overlay.blocks) == 1
    assert overlay.blocks[0][0] == pytest.approx(0.6, abs=0.01)


def test_keeping_everything_removes_the_blocks_of_the_page(ready):
    draw_excluded(ready, (0.2, 0.2), (0.4, 0.3))
    ready.next_button.click()
    draw_excluded(ready, (0.2, 0.2), (0.4, 0.3))
    ready.crop_reset_button.click()
    assert ready.original_view.overlay.blocks == []
    assert not ready.crop_reset_button.isVisible()
    ready.previous_button.click()
    assert len(ready.original_view.overlay.blocks) == 1


def test_another_article_starts_without_blocks(ready, article):
    draw_excluded(ready, (0.2, 0.2), (0.4, 0.3))
    ready.open_file(str(article))
    assert ready.original_view.overlay.blocks == []


# Choose the e-reader: brand, then model


def model_names(window):
    return [window.model_box.itemText(i) for i in range(window.model_box.count())]


def test_choosing_a_brand_lists_its_models(window):
    window.brand_box.setCurrentText("Kobo")
    assert "Clara Colour (2024)" in model_names(window)
    assert not any("Paperwhite" in name for name in model_names(window))
    assert window.device() is None


def test_choosing_a_model_starts_the_preview(window, article, fake_k2pdfopt, wait):
    window.open_file(str(article))
    window.brand_box.setCurrentText("Kobo")
    window.model_box.setCurrentText("Clara Colour (2024)")
    wait(lambda: fake_k2pdfopt.runs())


def test_changing_brand_asks_for_the_model_again(ready):
    ready.brand_box.setCurrentText("Kobo")
    assert ready.device() is None
    ready.convert_button.click()
    assert "liseuse" in ready.status.text()


def test_an_unlisted_device_is_described_by_its_size(window):
    window.brand_box.setCurrentText("Autre marque")
    assert "7,8 pouces" in model_names(window)
    assert "7 pouces, couleur" in model_names(window)
    window.model_box.setCurrentText("7,8 pouces")
    window.choose_language("en")
    assert window.brand_box.currentText() == "Other brand"
    assert window.model_box.currentText() == "7.8 inches"
    assert window.device() == "other-7.8"


def test_no_resolution_is_shown(window):
    for index in range(window.brand_box.count()):
        window.brand_box.setCurrentIndex(index)
        assert not any("×" in name or "ppi" in name for name in model_names(window))


def test_an_unfinished_choice_keeps_the_remembered_device(ready, open_window):
    ready.brand_box.setCurrentText("Kobo")
    ready.close()
    assert open_window().device() == "kp3"


def test_the_model_waits_for_the_brand(window):
    assert not window.model_box.isEnabled()
    window.brand_box.setCurrentText("Kobo")
    assert window.model_box.isEnabled()


# Detection of headers and footers


@pytest.fixture
def journal(tmp_path):
    """Four pages with a header and a footer; the first one starts higher"""
    pages = []
    for number in range(4):
        image = Image.new("L", (600, 800), 255)
        draw = ImageDraw.Draw(image)
        if number > 0:
            draw.rectangle((60, 50, 300, 60), fill=0)  # header
        for top in range(85 if number else 52, 720, 12):
            draw.rectangle((60, top, 540, top + 8), fill=0)
        draw.rectangle((290, 750, 310, 760), fill=0)  # page number
        pages.append(image)
    path = tmp_path / "journal.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:])
    return path


def detected(window):
    return lambda: any(window.common_margins)


def test_headers_and_footers_are_left_out_when_opening(window, journal, wait):
    window.open_file(str(journal))
    wait(detected(window))
    window.next_button.click()
    left, top, right, bottom = window.original_view.overlay.fractions
    assert (left, right) == (0, 0)
    assert 60 / 800 < top < 85 / 800
    assert 40 / 800 < bottom < 71 / 800
    assert "repérés" in window.status.text()


def test_a_page_without_header_keeps_its_text(window, journal, wait):
    window.open_file(str(journal))
    wait(detected(window))
    assert window.original_view.overlay.fractions[1] < 52 / 800
    assert window.page_only_box.isChecked()


def test_the_conversion_uses_what_was_found(window, journal, fake_k2pdfopt, wait):
    window.choose_device("kp3")
    window.open_file(str(journal))
    wait(detected(window))
    window.convert_button.click()
    wait(lambda: window.open_result_button.isVisible())
    assert "-mb" in fake_k2pdfopt.runs()[-1]


def test_nothing_is_announced_without_header(ready):
    assert ready.common_margins == [0, 0, 0, 0]
    assert ready.status.text() == ""


def test_detection_does_not_replace_the_choice_of_the_user(window, journal, qt):
    window.open_file(str(journal))
    drag(window, (0.5, 0), (0.5, 0.3))
    for _ in range(50):
        qt.processEvents()
    assert window.common_margins[1] == pytest.approx(0.3, abs=0.01)
    assert window.common_margins[3] == 0


def test_keeping_everything_undoes_the_detection_on_every_page(window, journal, wait):
    window.open_file(str(journal))
    wait(detected(window))
    window.next_button.click()
    window.crop_reset_button.click()
    window.previous_button.click()
    assert window.original_view.overlay.fractions == [0, 0, 0, 0]
    assert not window.page_only_box.isChecked()


def test_keeping_everything_respects_pages_changed_by_the_user(window, journal, wait):
    window.open_file(str(journal))
    wait(detected(window))
    drag(window, (0, 0.5), (0.2, 0.5))  # first page, which has its own margins
    window.next_button.click()
    window.crop_reset_button.click()
    window.previous_button.click()
    assert window.original_view.overlay.fractions[0] == pytest.approx(0.2, abs=0.01)


# Choose the pages to convert


def test_all_the_pages_are_converted_by_default(ready, fake_k2pdfopt, wait):
    assert (ready.first_page_box.value(), ready.last_page_box.value()) == (1, 2)
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    assert "-p" not in fake_k2pdfopt.runs()[-1]


def test_only_the_chosen_pages_are_converted(ready, fake_k2pdfopt, wait):
    ready.last_page_box.setValue(1)
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    assert value(fake_k2pdfopt.runs()[-1], "-p") == "1"


def test_a_page_which_is_not_converted_has_no_preview(ready, fake_k2pdfopt, wait):
    ready.last_page_box.setValue(1)
    count = len(fake_k2pdfopt.runs())
    ready.next_button.click()
    assert ready.result_view.message() == "Cette page ne sera pas convertie."
    wait(lambda: not ready.preview_timer.isActive())
    assert len(fake_k2pdfopt.runs()) == count
    ready.last_page_box.setValue(2)
    wait(lambda: ready.result_view.page_count() > 0)


def test_changing_the_pages_keeps_the_preview_of_a_converted_page(ready):
    ready.last_page_box.setValue(1)
    assert ready.result_view.page_count() > 0


def test_the_first_page_cannot_be_after_the_last(ready):
    ready.last_page_box.setValue(1)
    assert ready.first_page_box.maximum() == 1
    ready.last_page_box.setValue(2)
    ready.first_page_box.setValue(2)
    assert ready.last_page_box.minimum() == 2


def test_another_article_is_converted_entirely(ready, journal):
    ready.first_page_box.setValue(2)
    ready.open_file(str(journal))
    assert (ready.first_page_box.value(), ready.last_page_box.value()) == (1, 4)


def test_pages_left_out_do_not_change_the_margins(ready, fake_k2pdfopt, wait):
    ready.page_only_box.click()
    drag(ready, (0.5, 0), (0.5, 0.4))
    ready.first_page_box.setValue(2)
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    args = fake_k2pdfopt.runs()[-1]
    assert not any(arg.startswith("-ibox") for arg in args)


def test_a_page_range_can_be_typed(ready, journal, fake_k2pdfopt, wait):
    ready.open_file(str(journal))
    ready.page_list_edit.setText("1-2, 4")
    assert ready.page_list_button.isChecked()
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    assert value(fake_k2pdfopt.runs()[-1], "-p") == "1-2,4"


def test_a_page_missing_from_the_range_has_no_preview(ready, journal):
    ready.open_file(str(journal))
    ready.page_list_edit.setText("1-2, 4")
    ready.next_button.click()
    ready.next_button.click()
    assert ready.result_view.message() == "Cette page ne sera pas convertie."


@pytest.mark.parametrize("text", ["1-", "abc", "9", ""])
def test_a_wrong_range_is_explained_when_converting(ready, fake_k2pdfopt, wait, text):
    ready.page_list_button.click()
    ready.page_list_edit.setText(text)
    count = len(fake_k2pdfopt.runs())
    ready.convert_button.click()
    if text == "1-":  # until the end: correct
        wait(lambda: ready.open_result_button.isVisible())
        return
    assert "2 pages" in ready.status.text()
    assert ready.convert_button.isVisible()
    assert len(fake_k2pdfopt.runs()) == count


def test_a_range_being_typed_does_not_hide_the_preview(ready):
    ready.page_list_edit.setText("abc")
    assert ready.result_view.page_count() > 0


def test_changing_from_or_to_selects_this_choice(ready):
    assert ready.all_pages_button.isChecked()
    ready.last_page_box.setValue(1)
    assert ready.page_range_button.isChecked()
    ready.all_pages_button.click()
    ready.next_button.click()
    assert ready.result_view.message() != "Cette page ne sera pas convertie."


def test_another_article_forgets_the_range(ready, journal):
    ready.page_list_edit.setText("2")
    ready.open_file(str(journal))
    assert ready.all_pages_button.isChecked()
    assert ready.page_list_edit.text() == ""


# Colors


@pytest.fixture
def color_article(tmp_path):
    """Two pages; there is a small blue text on the second one"""
    pages = [Image.new("RGB", (600, 800), "white") for _ in range(2)]
    for page in pages:
        ImageDraw.Draw(page).rectangle((60, 60, 540, 700), fill="black")
    ImageDraw.Draw(pages[1]).rectangle((60, 720, 160, 728), fill=(30, 60, 220))
    path = tmp_path / "color.pdf"
    pages[0].save(path, save_all=True, append_images=pages[1:])
    return path


def examined(window):
    return lambda: window.file_path and not window.detection_timer.isActive()


def open_on(window, wait, path, device):
    window.choose_device(device)
    window.open_file(str(path))
    wait(examined(window))


def converted_in_color(window, fake_k2pdfopt, wait):
    window.convert_button.click()
    wait(lambda: window.open_result_button.isVisible())
    return "-c" in fake_k2pdfopt.runs()[-1]


def test_colors_are_kept_on_a_color_screen(window, color_article, fake_k2pdfopt, wait):
    open_on(window, wait, color_article, "kindle-colorsoft")
    assert window.color_box.isChecked() and window.color_box.isEnabled()
    assert converted_in_color(window, fake_k2pdfopt, wait)


def test_colors_are_not_kept_on_a_grey_screen(window, color_article, fake_k2pdfopt, wait):
    open_on(window, wait, color_article, "kp3")
    assert not window.color_box.isChecked() and window.color_box.isEnabled()
    assert not converted_in_color(window, fake_k2pdfopt, wait)


def test_colors_can_be_kept_anyway(window, color_article, fake_k2pdfopt, wait):
    open_on(window, wait, color_article, "kp3")
    window.color_box.click()
    wait(lambda: fake_k2pdfopt.runs() and "-c" in fake_k2pdfopt.runs()[-1])  # preview
    assert converted_in_color(window, fake_k2pdfopt, wait)


def test_a_black_and_white_article_has_no_color_to_keep(
    window, journal, fake_k2pdfopt, wait
):
    open_on(window, wait, journal, "kindle-colorsoft")
    assert not window.color_box.isChecked() and not window.color_box.isEnabled()
    assert window.color_hint.isVisible()
    assert not converted_in_color(window, fake_k2pdfopt, wait)


def test_changing_the_device_changes_the_colors(window, color_article, wait):
    open_on(window, wait, color_article, "kp3")
    window.choose_device("kobo-libra-colour")
    assert window.color_box.isChecked()


def test_the_choice_of_colors_is_only_for_this_article(window, color_article, wait):
    open_on(window, wait, color_article, "kp3")
    window.color_box.click()
    window.open_file(str(color_article))
    wait(examined(window))
    assert not window.color_box.isChecked()


def test_moving_a_line_does_not_stop_the_search_for_colors(window, journal, wait):
    window.choose_device("kindle-colorsoft")
    window.open_file(str(journal))
    drag(window, (0.5, 0), (0.5, 0.3))
    wait(examined(window))
    assert not window.color_box.isEnabled()
    assert window.common_margins[1] == pytest.approx(0.3, abs=0.01)


def test_an_article_is_not_black_and_white_before_its_last_page(
    window, color_article, qt
):
    window.choose_device("kindle-colorsoft")
    window.open_file(str(color_article))
    while len(window.printed_pages) < 1:
        qt.processEvents()
    window.choose_device("kobo-libra-colour")
    if window.detection_timer.isActive():
        assert window.color_box.isEnabled()
        assert not window.color_hint.isVisible()
    assert window.has_color is not False


def test_the_window_fits_on_a_small_screen(ready):
    ready.choose_document("layout")  # with its explanation
    assert ready.minimumSizeHint().height() <= 640


def test_the_title_gives_the_version(window):
    assert window.windowTitle() == "ReBook 3.0"


# Keep a figure whole


def draw_figure(window, start, end):
    drag(window, start, end)
    window.keep_action.trigger()


def test_a_menu_asks_what_to_do_with_a_rectangle(ready, qt, fake_k2pdfopt):
    drag(ready, (0.2, 0.2), (0.8, 0.5))
    assert ready.area_menu.isVisible()
    assert [action.text() for action in ready.area_menu.actions()] == [
        "Garder entier",
        "Garder entier, en paysage",
        "Exclure",
    ]
    ready.area_menu.close()
    qt.processEvents()
    overlay = ready.original_view.overlay
    assert overlay.blocks == [] and overlay.figures == []
    assert overlay.drawn_area is None


def test_a_figure_is_kept_whole(ready, fake_k2pdfopt, wait):
    count = len(fake_k2pdfopt.runs())
    draw_figure(ready, (0.2, 0.2), (0.8, 0.5))
    wait(lambda: len(fake_k2pdfopt.runs()) > count)  # preview
    args = fake_k2pdfopt.runs()[-1]
    assert "-cbox2" in args and "-p" not in args
    wait(lambda: ready.result_view.page_count() == 2)  # the page and its copy

    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    args = fake_k2pdfopt.runs()[-1]
    assert "-cbox1,3" in args and value(args, "-bpl") == "2"


def test_a_figure_of_a_page_left_out_is_ignored(ready, fake_k2pdfopt, wait):
    draw_figure(ready, (0.2, 0.2), (0.8, 0.5))
    ready.first_page_box.setValue(2)
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    assert value(fake_k2pdfopt.runs()[-1], "-p") == "2"


def test_figures_change_nothing_when_the_layout_is_kept(ready, fake_k2pdfopt, wait):
    # the page is already whole
    ready.choose_document("layout")
    draw_figure(ready, (0.2, 0.2), (0.8, 0.5))
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    assert not any("box" in arg for arg in fake_k2pdfopt.runs()[-1])


def test_a_figure_can_be_removed(ready):
    draw_figure(ready, (0.2, 0.2), (0.8, 0.5))
    draw_excluded(ready, (0.2, 0.6), (0.8, 0.8))
    overlay = ready.original_view.overlay
    cross = overlay.cross(overlay.figures[0]).center().toPoint()
    QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=cross)
    assert overlay.figures == [] and len(overlay.blocks) == 1


def test_figures_belong_to_their_page_and_article(ready, article):
    draw_figure(ready, (0.2, 0.2), (0.8, 0.5))
    ready.next_button.click()
    assert ready.original_view.overlay.figures == []
    ready.previous_button.click()
    assert len(ready.original_view.overlay.figures) == 1
    ready.crop_reset_button.click()
    assert ready.original_view.overlay.figures == []
    draw_figure(ready, (0.2, 0.2), (0.8, 0.5))
    ready.open_file(str(article))
    assert ready.original_view.overlay.figures == []


# Keep a figure whole, sideways


def draw_turned_figure(window):
    drag(window, (0.1, 0.2), (0.9, 0.4))
    window.turn_action.trigger()


def test_turning_is_offered_only_if_it_helps(ready):
    drag(ready, (0.1, 0.2), (0.9, 0.4))
    assert ready.turn_action.isVisible()
    ready.area_menu.close()
    drag(ready, (0.3, 0.2), (0.6, 0.8))
    assert not ready.turn_action.isVisible()
    ready.area_menu.close()
    ready.choose_document("layout")  # the page stays whole anyway
    drag(ready, (0.1, 0.2), (0.9, 0.4))
    assert not ready.turn_action.isVisible()


def test_a_turned_figure_is_shown_and_converted(ready, fake_k2pdfopt, wait):
    draw_turned_figure(ready)
    assert len(ready.original_view.overlay.turned_figures) == 1
    assert "Tournez votre liseuse" in ready.status.text()
    wait(lambda: ready.result_view.page_count() == 2)  # text, then figure

    count = len(fake_k2pdfopt.runs())
    ready.convert_button.click()
    wait(lambda: ready.open_result_button.isVisible())
    assert len(fake_k2pdfopt.runs()) == count + 3
    assert ready.progress.maximum() == 3


def test_a_turned_figure_can_be_removed_and_belongs_to_its_page(ready, article):
    overlay = ready.original_view.overlay
    draw_turned_figure(ready)
    ready.next_button.click()
    assert overlay.turned_figures == []
    ready.previous_button.click()
    cross = overlay.cross(overlay.turned_figures[0]).center().toPoint()
    QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=cross)
    assert overlay.turned_figures == []
    draw_turned_figure(ready)
    ready.crop_reset_button.click()
    assert overlay.turned_figures == []
    draw_turned_figure(ready)
    ready.open_file(str(article))
    assert overlay.turned_figures == []


# Help


def test_the_help_shows_the_steps_and_the_versions(window):
    # available before an article is opened
    window.help_button.click()
    assert window.help.isVisible()
    text = window.help.content.text()
    assert "En cinq étapes" in text
    assert "ReBook 3.0" in text and "k2pdfopt 2.55" in text
    assert "https://www.willus.com/k2pdfopt/" in text
    window.help.close_button.click()
    assert not window.help.isVisible()


def test_the_help_follows_the_language(window):
    window.help_button.click()
    window.choose_language("en")
    assert "In five steps" in window.help.content.text()
    assert window.help.windowTitle() == "Help"


def test_the_help_tells_that_k2pdfopt_is_missing(window):
    window.k2pdfopt_path = None
    window.help_button.click()
    assert "introuvable" in window.help.content.text()


# Start a new screen


@pytest.fixture
def journal_page(window, journal, wait):
    """Second page of the journal: lines from 85, every 12 points"""
    window.choose_device("kp3")
    window.open_file(str(journal))
    wait(examined(window))
    window.next_button.click()
    wait(lambda: window.result_view.page_count() > 0)
    return window


def click(window, x, y):
    """Click at a position in points"""
    width, height = window.original_view.page_size(window.page)
    drag(window, (x / width, y / height), (x / width, y / height))


def test_a_click_on_a_line_offers_a_new_screen(journal_page, qt):
    click(journal_page, 300, 305)
    assert journal_page.break_menu.isVisible()
    assert journal_page.break_action.text() == "Commencer un nouvel écran ici"
    assert not journal_page.area_menu.isVisible()
    overlay = journal_page.original_view.overlay
    assert overlay.drawn_break is not None  # shown, but not chosen yet
    journal_page.break_menu.close()
    qt.processEvents()
    assert overlay.drawn_break is None and overlay.breaks == []


def test_a_new_screen_is_previewed_and_converted(journal_page, fake_k2pdfopt, wait):
    count = len(fake_k2pdfopt.runs())
    click(journal_page, 300, 305)  # line from 301 to 309
    journal_page.break_action.trigger()
    (area,) = journal_page.original_view.overlay.breaks
    height = journal_page.original_view.page_size(1)[1]
    assert 297 <= area[1] * height and (area[1] + area[3]) * height <= 301.1
    wait(lambda: len(fake_k2pdfopt.runs()) > count)
    assert "-bpm1" in fake_k2pdfopt.runs()[-1]
    wait(lambda: journal_page.preview_job is None)

    journal_page.convert_button.click()
    wait(lambda: journal_page.open_result_button.isVisible())
    assert "-bpm1" in fake_k2pdfopt.runs()[-1]


def test_a_break_is_not_added_twice(journal_page):
    for _ in range(2):
        click(journal_page, 300, 305)
        journal_page.break_action.trigger()
    assert len(journal_page.original_view.overlay.breaks) == 1


def test_no_break_where_it_would_be_useless(journal_page):
    click(journal_page, 300, 55)  # header, left out
    assert not journal_page.break_menu.isVisible()
    draw_excluded(journal_page, (0.05, 0.3), (0.95, 0.5))
    click(journal_page, 300, 305)
    assert not journal_page.break_menu.isVisible()
    journal_page.choose_document("layout")  # each page is a screen
    click(journal_page, 300, 505)
    assert not journal_page.break_menu.isVisible()


def test_a_break_can_be_removed_and_belongs_to_its_page(journal_page, article):
    overlay = journal_page.original_view.overlay

    def add():
        click(journal_page, 300, 305)
        journal_page.break_action.trigger()
        assert len(overlay.breaks) == 1

    add()
    journal_page.next_button.click()
    assert overlay.breaks == []
    journal_page.previous_button.click()
    cross = overlay.cross(overlay.breaks[0]).center().toPoint()
    QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=cross)
    assert overlay.breaks == []
    add()
    journal_page.crop_reset_button.click()
    assert overlay.breaks == []
    add()
    journal_page.open_file(str(article))
    assert overlay.breaks == []
