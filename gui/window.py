"""Main window of ReBook: drop an article, check the preview, convert"""
import os
import subprocess
import sys
import tempfile
from collections import Counter

from PySide6.QtCore import QLocale, QSettings, QSignalBlocker, Qt, QTimer, QUrl
from PySide6.QtGui import QCursor, QDesktopServices, QKeySequence, QShortcut
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import converter, devices, page_ranges, profiles
from app.margins import find as find_margins
from gui import translations
from gui.crop_view import CropView
from gui.help import Help
from gui.job import ConversionJob
from gui.page_bands import (
    SMALLEST_COLOR,
    break_above,
    hues,
    printed_bands,
    render,
    unused_color,
)
from gui.pdf_view import PdfView

NO_MARGINS = [0, 0, 0, 0]
VERSION = "3.0"
PREVIEW_DELAY = 300  # ms: wait for the user to finish changing the settings


class DocumentChoice(QFrame):
    """A document type: a radio button and its explanation"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.button = QRadioButton()
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.hint.setIndent(24)
        layout = QVBoxLayout(self)
        layout.setSpacing(2)
        layout.addWidget(self.button)
        layout.addWidget(self.hint)

    def set_texts(self, title, hint):
        """Change the texts"""
        self.button.setText(title)
        self.button.setAccessibleDescription(hint)
        self.hint.setText(hint)

    def mousePressEvent(self, event):  # pylint: disable=invalid-name
        """The whole frame can be clicked"""
        super().mousePressEvent(event)
        self.button.setFocus()
        self.button.click()


class MainWindow(QMainWindow):
    """Main window of ReBook"""

    # pylint: disable=too-many-instance-attributes

    def __init__(self, k2pdfopt_path, settings=None):
        super().__init__()
        self.k2pdfopt_path = k2pdfopt_path
        self.settings = settings or QSettings("ReBook", "ReBook")
        self.file_path = None
        self.page = 0  # from 0
        self.page_total = 0
        # excluded part of the pages, from each side: see CropOverlay
        self.common_margins = NO_MARGINS
        self.page_margins = {}  # for the pages which have their own
        self.page_blocks = {}  # excluded rectangles, by page
        self.page_figures = {}  # rectangles kept whole, by page
        self.page_turned_figures = {}  # the same, sideways
        self.page_breaks = {}  # where new screens start, by page
        self.hues = Counter()  # colors of the examined pages
        self.detected_margins = {}  # page_margins found by the detection
        self.printed_pages = []  # already examined
        self.are_margins_chosen = False  # by the user
        self.has_color = None  # in the article; None: not known yet
        self.color_choice = None  # of the user; None: depends on the e-reader
        self.output_folder = ""  # empty: folder of the article
        self.result_path = None
        self.error_details = ""
        self.preview_job = None
        self.convert_job = None
        self.jobs = set()  # running, including the ones being cancelled
        self.preview_folder = tempfile.TemporaryDirectory(prefix="rebook_preview_")
        self.preview_number = 0
        self.status_message = None  # (key, values)
        self.drop_message = None
        self.preview_message = "preview_device"

        self.preview_timer = QTimer(self, singleShot=True, interval=PREVIEW_DELAY)
        self.preview_timer.timeout.connect(self.__start_preview)
        # one page at a time, to keep the window responsive
        self.detection_timer = QTimer(self, interval=0)
        self.detection_timer.timeout.connect(self.__examine_next_page)

        self.setWindowTitle("ReBook " + VERSION)
        self.setAcceptDrops(True)
        self.resize(1080, 760)
        self.__build()
        self.__restore_choices()
        self.__connect()

    # Construction

    def __build(self):
        self.texts = translations.load(translations.FALLBACK)
        self.language_box = QComboBox()
        for code, name in translations.available().items():
            self.language_box.addItem(name, code)
        self.pages = QStackedWidget()
        self.pages.addWidget(self.__build_drop_page())
        self.pages.addWidget(self.__build_main_page())

        self.file_name = QLabel()
        self.file_name.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        _bold(self.file_name)
        self.change_file_button = QPushButton()
        self.help_button = QPushButton()
        self.help = Help(self)
        header = QHBoxLayout()
        header.addWidget(self.file_name, 1)
        header.addWidget(self.change_file_button)
        header.addWidget(self.help_button)
        header.addWidget(self.language_box)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.addLayout(header)
        layout.addWidget(self.pages, 1)
        self.setCentralWidget(content)
        self.change_file_button.hide()

    def __build_drop_page(self):
        self.drop_page = QFrame()
        self.drop_page.setFrameShape(QFrame.Shape.StyledPanel)
        center = Qt.AlignmentFlag.AlignCenter
        self.drop_title = QLabel(alignment=center)
        _bold(self.drop_title, 10)
        self.drop_hint = QLabel(alignment=center)
        self.drop_error = QLabel(alignment=center)
        self.drop_error.setWordWrap(True)
        _bold(self.drop_error)
        self.choose_file_button = QPushButton()
        layout = QVBoxLayout(self.drop_page)
        layout.setSpacing(16)
        layout.addStretch()
        layout.addWidget(self.drop_title)
        layout.addWidget(self.drop_hint)
        layout.addWidget(self.choose_file_button, 0, center)
        layout.addWidget(self.drop_error)
        layout.addStretch()
        return self.drop_page

    def __build_main_page(self):
        self.main_page = QWidget()
        columns = QHBoxLayout()
        columns.setSpacing(16)
        # the panel can be scrolled on a small screen
        scrolled_panel = QScrollArea()
        scrolled_panel.setFrameShape(QFrame.Shape.NoFrame)
        scrolled_panel.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        scrolled_panel.setWidget(self.__build_settings_panel())
        scrolled_panel.setWidgetResizable(True)
        scrolled_panel.setFixedWidth(
            self.settings_panel.width()
            + scrolled_panel.verticalScrollBar().sizeHint().width()
        )
        columns.addWidget(scrolled_panel)
        columns.addLayout(self.__build_preview(), 1)
        layout = QVBoxLayout(self.main_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(columns, 1)
        layout.addLayout(self.__build_bottom_bar())
        return self.main_page

    def __build_settings_panel(self):
        self.settings_panel = QWidget()
        self.settings_panel.setFixedWidth(300)
        layout = QVBoxLayout(self.settings_panel)
        layout.setContentsMargins(0, 0, 0, 0)

        self.document_title = QLabel()
        layout.addWidget(self.document_title)
        self.document_choices = {}
        self.document_group = QButtonGroup(self)
        for document in profiles.DOCUMENT_TYPES:
            choice = DocumentChoice()
            self.document_choices[document] = choice
            self.document_group.addButton(choice.button)
            layout.addWidget(choice)

        self.device_title = QLabel()
        self.brand_box, self.model_box = QComboBox(), QComboBox()
        self.device_title.setBuddy(self.brand_box)
        for brand in devices.BRANDS:
            self.brand_box.addItem(brand, brand)
        self.brand_box.setCurrentIndex(-1)
        layout.addSpacing(12)
        layout.addWidget(self.device_title)
        layout.addWidget(self.brand_box)
        layout.addWidget(self.model_box)
        self.color_box = QCheckBox()
        self.color_hint = QLabel()
        self.color_hint.hide()
        layout.addWidget(self.color_box)
        layout.addWidget(self.color_hint)

        self.size_title = QLabel()
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(
            min(profiles.MAGNIFICATIONS), max(profiles.MAGNIFICATIONS)
        )
        self.size_slider.setPageStep(1)
        self.size_slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self.size_title.setBuddy(self.size_slider)
        small, large = QLabel("A"), QLabel("A")
        _bold(large, 6)
        sizes = QHBoxLayout()
        sizes.addWidget(small)
        sizes.addWidget(self.size_slider, 1)
        sizes.addWidget(large)
        self.size_hint = QLabel()
        self.size_hint.hide()
        self.size_hint.setWordWrap(True)
        layout.addSpacing(12)
        layout.addWidget(self.size_title)
        layout.addLayout(sizes)
        layout.addWidget(self.size_hint)

        self.pages_title = QLabel()
        self.all_pages_button = QRadioButton()
        self.page_range_button = QRadioButton()
        self.page_list_button = QRadioButton()
        self.pages_group = QButtonGroup(self)
        for button in (
            self.all_pages_button,
            self.page_range_button,
            self.page_list_button,
        ):
            self.pages_group.addButton(button)
        self.all_pages_button.setChecked(True)
        self.to_label = QLabel()
        self.first_page_box, self.last_page_box = QSpinBox(), QSpinBox()
        self.to_label.setBuddy(self.last_page_box)
        for box in (self.first_page_box, self.last_page_box):
            box.setKeyboardTracking(False)  # wait for the whole number
        page_range = QHBoxLayout()
        for widget in (
            self.page_range_button,
            self.first_page_box,
            self.to_label,
            self.last_page_box,
        ):
            page_range.addWidget(widget)
        page_range.addStretch()
        layout.addSpacing(12)
        self.page_list_edit = QLineEdit()
        page_list = QHBoxLayout()
        page_list.addWidget(self.page_list_button)
        page_list.addWidget(self.page_list_edit, 1)
        self.pages_example = QLabel()
        layout.addWidget(self.pages_title)
        layout.addWidget(self.all_pages_button)
        layout.addLayout(page_range)
        layout.addLayout(page_list)
        layout.addWidget(self.pages_example)
        layout.addStretch()
        return self.settings_panel

    def __build_preview(self):
        self.original_title, self.result_title = QLabel(), QLabel()
        self.original_view, self.result_view = CropView(), PdfView()
        views = QHBoxLayout()
        for title, view, stretch in (
            (self.original_title, self.original_view, 4),
            (self.result_title, self.result_view, 3),
        ):
            column = QVBoxLayout()
            column.addWidget(title)
            column.addWidget(view, 1)
            views.addLayout(column, stretch)

        self.previous_button, self.next_button = QPushButton("◀"), QPushButton("▶")
        self.page_label = QLabel()
        navigation = QHBoxLayout()
        navigation.addStretch()
        navigation.addWidget(self.previous_button)
        navigation.addWidget(self.page_label)
        navigation.addWidget(self.next_button)
        navigation.addStretch()

        self.area_menu = QMenu(self)  # what to do with a rectangle
        self.keep_action = self.area_menu.addAction("")
        self.turn_action = self.area_menu.addAction("")
        self.exclude_action = self.area_menu.addAction("")
        self.break_menu = QMenu(self)  # after a click on a line
        self.break_action = self.break_menu.addAction("")
        self.crop_hint = QLabel()
        self.crop_hint.setWordWrap(True)
        self.crop_reset_button = QPushButton()
        self.crop_reset_button.hide()
        crop = QHBoxLayout()
        self.page_only_box = QCheckBox()
        crop.addWidget(self.crop_hint, 1)
        crop.addWidget(self.page_only_box)
        crop.addWidget(self.crop_reset_button)

        layout = QVBoxLayout()
        layout.addLayout(crop)
        layout.addLayout(views, 1)
        layout.addLayout(navigation)
        return layout

    def __build_bottom_bar(self):
        self.folder_label = QLabel()
        self.folder_button = QPushButton()
        self.status = QLabel()
        self.status.setWordWrap(True)
        _bold(self.status)
        self.progress = QProgressBar()
        self.open_result_button = QPushButton()
        self.show_result_button = QPushButton()
        self.details_button = QPushButton()
        self.cancel_button = QPushButton()
        self.convert_button = QPushButton()
        self.convert_button.setDefault(True)
        _bold(self.convert_button, 2)

        folder = QHBoxLayout()
        folder.addWidget(self.folder_label)
        folder.addWidget(self.folder_button)
        folder.addStretch()
        actions = QHBoxLayout()
        actions.addWidget(self.status, 1)
        for widget in (
            self.progress,
            self.open_result_button,
            self.show_result_button,
            self.details_button,
            self.cancel_button,
        ):
            widget.hide()
            actions.addWidget(widget)
        actions.addWidget(self.convert_button)
        layout = QVBoxLayout()
        layout.addLayout(folder)
        layout.addLayout(actions)
        return layout

    def __connect(self):
        self.language_box.currentIndexChanged.connect(self.__language_changed)
        self.help_button.clicked.connect(self.show_help)
        QShortcut(QKeySequence.StandardKey.HelpContents, self, self.show_help)
        self.choose_file_button.clicked.connect(self.__ask_file)
        self.change_file_button.clicked.connect(self.__ask_file)
        self.document_group.buttonClicked.connect(self.__settings_changed)
        self.brand_box.currentIndexChanged.connect(self.__brand_changed)
        self.model_box.currentIndexChanged.connect(self.__settings_changed)
        self.color_box.clicked.connect(self.__color_changed)
        self.size_slider.valueChanged.connect(self.__settings_changed)
        self.first_page_box.valueChanged.connect(self.__page_range_changed)
        self.last_page_box.valueChanged.connect(self.__page_range_changed)
        self.page_list_edit.textChanged.connect(self.__page_list_changed)
        self.pages_group.buttonClicked.connect(self.__converted_pages_changed)
        self.previous_button.clicked.connect(lambda: self.__show_page(self.page - 1))
        self.next_button.clicked.connect(lambda: self.__show_page(self.page + 1))
        self.original_view.overlay.changed.connect(self.__margins_changed)
        overlay = self.original_view.overlay
        overlay.areas_changed.connect(self.__areas_changed)
        overlay.area_drawn.connect(self.__show_area_menu)
        self.keep_action.triggered.connect(overlay.add_figure)
        self.turn_action.triggered.connect(self.__add_turned_figure)
        self.exclude_action.triggered.connect(overlay.add_block)
        # the menu is hidden just before its action is triggered
        self.area_menu.aboutToHide.connect(
            lambda: QTimer.singleShot(0, overlay.forget_drawn_area)
        )
        overlay.clicked.connect(self.__show_break_menu)
        self.break_action.triggered.connect(overlay.add_break)
        self.break_menu.aboutToHide.connect(
            lambda: QTimer.singleShot(0, overlay.forget_break)
        )
        self.crop_reset_button.clicked.connect(self.__keep_everything)
        self.page_only_box.clicked.connect(self.__page_only_changed)
        self.folder_button.clicked.connect(self.__ask_output_folder)
        self.convert_button.clicked.connect(self.__convert)
        self.cancel_button.clicked.connect(lambda: self.convert_job.cancel())
        self.open_result_button.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.result_path))
        )
        self.show_result_button.clicked.connect(
            lambda: _show_in_folder(self.result_path)
        )
        self.details_button.clicked.connect(
            lambda: QMessageBox.information(
                self, self.texts["details"], self.error_details
            )
        )

    # Choices of the user, remembered from one time to the next

    def __restore_choices(self):
        language = self.settings.value("language", "")
        if self.language_box.findData(language) < 0:
            language = translations.choose(QLocale.system().name())
        self.language_box.setCurrentIndex(self.language_box.findData(language))

        document = self.settings.value("document", "")
        if document not in self.document_choices:
            document = profiles.DOCUMENT_TYPES[0]
        self.document_choices[document].button.setChecked(True)
        self.__list_models()
        self.choose_device(self.settings.value("device", ""))
        self.size_slider.setValue(
            int(self.settings.value("text_size", profiles.DEFAULT_TEXT_SIZE))
        )
        folder = self.settings.value("output_folder", "")
        self.output_folder = folder if os.path.isdir(folder) else ""
        self.__translate()

    def device(self):
        """Identifier of the e-reader, or None"""
        return self.model_box.currentData()

    def document(self):
        """Chosen document type"""
        for document, choice in self.document_choices.items():
            if choice.button.isChecked():
                return document
        return None

    def choose_device(self, code):
        """Choose the e-reader from its identifier"""
        device = devices.find(code)
        if device is not None:
            self.brand_box.setCurrentIndex(self.brand_box.findData(device.brand))
            self.__list_models()
            self.model_box.setCurrentIndex(self.model_box.findData(code))

    def __list_models(self):
        """List the models of the brand; none is chosen yet"""
        with QSignalBlocker(self.model_box):
            self.model_box.clear()
            for device in devices.models(self.brand_box.currentData()):
                self.model_box.addItem(self.__model_name(device), device.identifier)
            self.model_box.setCurrentIndex(-1)
            self.model_box.setEnabled(self.model_box.count() > 0)

    def __model_name(self, device):
        if device.name:
            return device.name
        locale = QLocale(self.language_box.currentData())
        size = locale.toString(device.inches, "f", 0 if device.inches % 1 == 0 else 1)
        return self.__text("inches_color" if device.has_color else "inches", size=size)

    def __brand_changed(self):
        self.__list_models()
        self.__settings_changed()

    def choose_document(self, document):
        """Choose the document type"""
        self.document_choices[document].button.click()

    def choose_language(self, code):
        """Choose the language of the interface"""
        self.language_box.setCurrentIndex(self.language_box.findData(code))

    def show_help(self):
        """Show how to use ReBook, and the versions"""
        k2pdfopt_version = converter.k2pdfopt_version(self.k2pdfopt_path)
        self.help.set_texts(self.texts, VERSION, k2pdfopt_version)
        self.help.show()
        self.help.raise_()  # it can be behind the main window
        self.help.activateWindow()

    def set_output_folder(self, folder):
        """Choose where the results are written"""
        self.output_folder = folder
        self.settings.setValue("output_folder", folder)
        self.__translate()

    def __language_changed(self):
        self.settings.setValue("language", self.language_box.currentData())
        self.__translate()
        if self.help.isVisible():
            self.show_help()

    def __color_changed(self, is_checked):
        self.color_choice = is_checked
        self.__settings_changed()

    def __show_color(self):
        """Colors are kept by default if the e-reader can show them"""
        device = devices.find(self.device())
        if self.has_color is False:
            is_kept = False
        elif self.color_choice is not None:
            is_kept = self.color_choice
        else:
            is_kept = device is not None and device.has_color
        self.color_box.setChecked(is_kept)
        self.color_box.setEnabled(self.has_color is not False)
        self.color_hint.setVisible(self.has_color is False)

    def __settings_changed(self):
        self.__show_color()
        self.settings.setValue("document", self.document())
        if self.device() is not None:
            self.settings.setValue("device", self.device())
        self.settings.setValue("text_size", self.size_slider.value())
        self.__set_status(None)  # it was about the previous settings
        self.__translate()
        self.__plan_preview()

    def __margins(self, page):
        """Excluded part of a page"""
        return self.page_margins.get(page, self.common_margins)

    def __converted_pages(self):
        """Numbers of the pages to convert, from 1; ValueError if they are wrong"""
        if self.page_list_button.isChecked():
            return page_ranges.parse(self.page_list_edit.text(), self.page_total)
        if self.page_range_button.isChecked():
            first, last = self.first_page_box.value(), self.last_page_box.value()
            return list(range(first, last + 1))
        return list(range(1, self.page_total + 1))

    def __is_page_converted(self):
        """Is the shown page converted? Yes as long as the choice is not finished"""
        try:
            return self.page + 1 in self.__converted_pages()
        except ValueError:
            return True

    def __show_all_pages_chosen(self):
        self.all_pages_button.setChecked(True)
        with QSignalBlocker(self.page_list_edit):
            self.page_list_edit.clear()
        for box, value in (
            (self.first_page_box, 1),
            (self.last_page_box, self.page_total),
        ):
            with QSignalBlocker(box):
                box.setRange(1, self.page_total)
                box.setValue(value)

    def __page_range_changed(self):
        self.first_page_box.setMaximum(self.last_page_box.value())
        self.last_page_box.setMinimum(self.first_page_box.value())
        self.page_range_button.setChecked(True)
        self.__converted_pages_changed()

    def __page_list_changed(self):
        self.page_list_button.setChecked(True)
        self.__converted_pages_changed()

    def __converted_pages_changed(self):
        if self.page_list_button.isChecked() and not self.page_list_edit.text():
            self.page_list_edit.setFocus()
        self.__set_status(None)
        was_converted = self.preview_message != "page_skipped"
        if was_converted != self.__is_page_converted():
            self.__plan_preview()

    def __areas(self, areas, pages):
        """Areas of the pages, from 1, in points"""
        result = {}
        for number in pages:
            width, height = self.original_view.page_size(number - 1)
            result[number] = [
                (left * width, top * height, area_width * width, area_height * height)
                for left, top, area_width, area_height in areas.get(number - 1, [])
            ]
        return result

    def __parts(self, pages):
        """What to convert, with what the user chose on these pages, from 1"""
        descriptions = {}
        for number in pages:
            width, height = self.original_view.page_size(number - 1)
            left, top, right, bottom = self.__margins(number - 1)
            descriptions[number] = (
                (width, height),
                (left * width, top * height, right * width, bottom * height),
            )
        return profiles.parts(
            descriptions,
            self.__areas(self.page_blocks, pages),
            self.__areas(self.page_figures, pages),
            self.__areas(self.page_turned_figures, pages),
            len(pages) == self.page_total,
            self.__areas(self.page_breaks, pages),
            unused_color(self.hues),
            document=self.document(),
            device=self.device(),
            text_size=self.size_slider.value(),
            color=self.color_box.isChecked(),
        )

    def __show_exclusions(self):
        margins = self.__margins(self.page)
        self.original_view.overlay.set_fractions(margins)
        self.page_only_box.setChecked(self.page in self.page_margins)
        blocks = self.page_blocks.get(self.page, [])
        figures = self.page_figures.get(self.page, [])
        turned_figures = self.page_turned_figures.get(self.page, [])
        breaks = self.page_breaks.get(self.page, [])
        self.original_view.overlay.set_areas(blocks, figures, turned_figures, breaks)
        self.crop_reset_button.setVisible(
            any(margins) or bool(blocks or figures or turned_figures or breaks)
        )

    def __set_margins(self, margins):
        """Change the margins of this page, or the common ones"""
        if self.page_only_box.isChecked():
            self.page_margins[self.page] = margins
        else:
            self.page_margins.pop(self.page, None)
            self.common_margins = margins
        self.__exclusions_changed()

    def __exclusions_changed(self):
        self.are_margins_chosen = True
        self.__show_exclusions()
        self.__set_status(None)
        self.__plan_preview()

    def __margins_changed(self):
        self.__set_margins(list(self.original_view.overlay.fractions))

    def __show_area_menu(self):
        _left, _top, width, height = self.original_view.overlay.drawn_area
        page_width, page_height = self.original_view.page_size(self.page)
        self.turn_action.setVisible(
            self.document() != "layout"  # the page stays whole
            and profiles.is_better_turned(width * page_width, height * page_height)
        )
        self.area_menu.popup(QCursor.pos())

    def __show_break_menu(self, x, y):
        """Offer to start a new screen at the clicked line, if it is useful"""
        if self.document() == "layout":  # each page is already a screen
            return
        width, height = self.original_view.page_size(self.page)
        image = render(self.original_view.document, self.page)
        area = break_above(image, x * width, y * height)
        if area is None:
            return
        area = (area[0] / width, area[1] / height, area[2] / width, area[3] / height)
        overlay = self.original_view.overlay
        if area in overlay.breaks or self.__is_left_out(x, y):
            return
        overlay.show_break(area)
        self.break_menu.popup(QCursor.pos())

    def __is_left_out(self, x, y):
        """Is this point of the page, as parts of it, excluded or in a figure?"""
        overlay = self.original_view.overlay
        left, top, right, bottom = overlay.fractions
        return not (left <= x <= 1 - right and top <= y <= 1 - bottom) or any(
            area[0] <= x <= area[0] + area[2] and area[1] <= y <= area[1] + area[3]
            for area in overlay.blocks + overlay.figures + overlay.turned_figures
        )

    def __add_turned_figure(self):
        self.original_view.overlay.add_turned_figure()
        self.__set_status("turn_hint")

    def __areas_changed(self):
        overlay = self.original_view.overlay
        self.page_blocks[self.page] = list(overlay.blocks)
        self.page_figures[self.page] = list(overlay.figures)
        self.page_turned_figures[self.page] = list(overlay.turned_figures)
        self.page_breaks[self.page] = list(overlay.breaks)
        self.__exclusions_changed()

    def __keep_everything(self):
        self.page_blocks.pop(self.page, None)
        self.page_figures.pop(self.page, None)
        self.page_turned_figures.pop(self.page, None)
        self.page_breaks.pop(self.page, None)
        if not self.page_only_box.isChecked():
            for page, found in self.detected_margins.items():
                if self.page_margins.get(page) == found:
                    del self.page_margins[page]
        self.__set_margins(NO_MARGINS)

    def __examine_next_page(self):
        """Look for colors, headers and footers; use them after the last page"""
        page = len(self.printed_pages)
        image = render(self.original_view.document, page)
        height = self.original_view.page_size(page)[1]
        self.printed_pages.append((height, printed_bands(image)))
        page_hues = hues(image)
        self.hues += page_hues
        if sum(page_hues.values()) >= SMALLEST_COLOR:
            self.has_color = True
        if len(self.printed_pages) < self.page_total:
            return
        self.detection_timer.stop()
        self.has_color = bool(self.has_color)
        was_color_kept = self.color_box.isChecked()
        self.__show_color()
        if self.color_box.isChecked() != was_color_kept:
            self.__plan_preview()
        if not self.are_margins_chosen:
            self.__exclude_headers()

    def __exclude_headers(self):
        """Exclude the headers and footers of the examined pages"""
        (top, bottom), special_pages = find_margins(self.printed_pages)
        if not (top or bottom or special_pages):
            return
        self.common_margins = [0, top, 0, bottom]
        self.detected_margins = {
            page: [0, page_top, 0, page_bottom]
            for page, (page_top, page_bottom) in special_pages.items()
        }
        self.page_margins = dict(self.detected_margins)
        self.__exclusions_changed()
        self.__set_status("margins_found")

    def __page_only_changed(self, is_page_only):
        # the page starts from the common margins, or goes back to them
        self.__set_margins(
            self.__margins(self.page) if is_page_only else self.common_margins
        )

    # Texts

    def __text(self, key, **values):
        return self.texts[key].format(**values)

    def __translate(self):
        """Write every text again: the language or the state has changed"""
        self.texts = translations.load(self.language_box.currentData())
        for widget, key in (
            (self.drop_title, "drop_title"),
            (self.drop_hint, "drop_hint"),
            (self.choose_file_button, "choose_file"),
            (self.change_file_button, "change_file"),
            (self.help_button, "help"),
            (self.document_title, "document_question"),
            (self.device_title, "device"),
            (self.color_box, "keep_colors"),
            (self.color_hint, "no_color"),
            (self.size_title, "text_size"),
            (self.pages_title, "pages"),
            (self.all_pages_button, "pages_all"),
            (self.page_range_button, "pages_from"),
            (self.page_list_button, "pages_list"),
            (self.pages_example, "pages_example"),
            (self.to_label, "pages_to"),
            (self.original_title, "original"),
            (self.result_title, "result"),
            (self.crop_hint, "crop_hint"),
            (self.crop_reset_button, "crop_reset"),
            (self.keep_action, "keep_area"),
            (self.turn_action, "turn_area"),
            (self.exclude_action, "exclude_area"),
            (self.break_action, "break_here"),
            (self.page_only_box, "page_only"),
            (self.folder_button, "change_folder"),
            (self.convert_button, "convert"),
            (self.cancel_button, "cancel"),
            (self.open_result_button, "open"),
            (self.show_result_button, "show_in_folder"),
            (self.details_button, "details"),
        ):
            widget.setText(self.texts[key])
        for widget, key in (
            (self.previous_button, "previous_page"),
            (self.next_button, "next_page"),
            (self.language_box, "language"),
            (self.brand_box, "brand"),
            (self.model_box, "model"),
        ):
            widget.setToolTip(self.texts[key])
            widget.setAccessibleName(self.texts[key])
        for document, choice in self.document_choices.items():
            choice.set_texts(self.texts[document], self.texts[document + "_hint"])
        self.brand_box.setPlaceholderText(self.texts["choose_brand"])
        self.model_box.setPlaceholderText(self.texts["choose_model"])
        self.brand_box.setItemText(
            self.brand_box.findData(devices.OTHER), self.texts["other_brand"]
        )
        for index in range(self.model_box.count()):
            device = devices.find(self.model_box.itemData(index))
            self.model_box.setItemText(index, self.__model_name(device))

        has_text_size = profiles.has_text_size(self.document())
        self.size_slider.setEnabled(has_text_size)
        self.size_hint.setText(self.texts["text_size_fixed"])
        self.size_hint.setVisible(not has_text_size)
        self.page_label.setText(
            self.__text("page", page=self.page + 1, count=self.page_total)
        )
        self.folder_label.setText(
            self.__text(
                "output_folder", folder=self.output_folder or self.texts["same_folder"]
            )
        )
        self.status.setText(self.__message_text(self.status_message))
        self.drop_error.setText(self.__message_text(self.drop_message))
        if not self.result_view.page_count():
            self.result_view.show_message(self.texts[self.preview_message])

    def __message_text(self, message):
        return self.__text(message[0], **message[1]) if message else ""

    def __set_status(self, key, **values):
        self.status_message = (key, values) if key else None
        self.status.setText(self.__message_text(self.status_message))
        self.open_result_button.setVisible(key == "finished")
        self.show_result_button.setVisible(key == "finished")
        self.details_button.setVisible(False)

    # Article

    def dragEnterEvent(self, event):  # pylint: disable=invalid-name
        """Accept a file, except during a conversion"""
        if event.mimeData().hasUrls() and self.convert_job is None:
            event.acceptProposedAction()

    def dropEvent(self, event):  # pylint: disable=invalid-name
        """Open the dropped file"""
        paths = [url.toLocalFile() for url in event.mimeData().urls()]
        if paths and paths[0] and self.convert_job is None:
            event.acceptProposedAction()
            self.open_file(paths[0])

    def __ask_file(self):
        folder = os.path.dirname(self.file_path) if self.file_path else ""
        path, _filter = QFileDialog.getOpenFileName(
            self,
            self.texts["choose_file"],
            folder,
            self.texts["pdf_files"] + " (*.pdf *.PDF)",
        )
        if path:
            self.open_file(path)

    def open_file(self, path):
        """Show an article, or explain why it can't be read"""
        name = os.path.basename(path)
        document = QPdfDocument(self)
        error = document.load(path)
        page_total = document.pageCount()
        document.close()
        document.deleteLater()

        self.__cancel_preview()
        self.detection_timer.stop()
        self.__set_status(None)
        self.drop_message = None
        if not name.lower().endswith(".pdf"):
            self.drop_message = ("not_a_pdf", {"name": name})
        elif error == QPdfDocument.Error.IncorrectPassword:
            self.drop_message = ("protected_file", {"name": name})
        elif error != QPdfDocument.Error.None_ or page_total == 0:
            self.drop_message = ("unreadable_file", {"name": name})

        is_open = self.drop_message is None
        self.file_path = path if is_open else None
        self.page_total = page_total if is_open else 0
        self.file_name.setText(name if is_open else "")
        self.change_file_button.setVisible(is_open)
        self.pages.setCurrentWidget(self.main_page if is_open else self.drop_page)
        if is_open:
            self.__show_all_pages_chosen()
            self.common_margins = NO_MARGINS
            self.page_margins = {}
            self.page_blocks = {}
            self.page_figures = {}
            self.page_turned_figures = {}
            self.page_breaks = {}
            self.hues = Counter()
            self.detected_margins = {}
            self.printed_pages = []
            self.are_margins_chosen = False
            self.has_color = None
            self.color_choice = None
            self.__show_color()
            self.detection_timer.start()
            self.__show_page(0)
        self.__translate()

    def __show_page(self, page):
        self.page = page
        self.previous_button.setEnabled(page > 0)
        self.next_button.setEnabled(page < self.page_total - 1)
        self.original_view.show_pdf(self.file_path, page)
        self.__show_exclusions()
        self.__translate()
        self.__plan_preview()

    # Preview: the shown page is really converted

    def __cancel_preview(self):
        self.preview_timer.stop()
        if self.preview_job is not None:
            self.preview_job.cancel()
            self.preview_job = None

    def __show_preview_message(self, key):
        self.preview_message = key
        self.result_view.show_message(self.texts[key])

    def __plan_preview(self):
        self.__cancel_preview()
        if self.file_path is None or self.convert_job is not None:
            return
        if self.device() is None:
            self.__show_preview_message("preview_device")
            return
        if not self.__is_page_converted():
            self.__show_preview_message("page_skipped")
            return
        self.__show_preview_message("preview_running")
        self.preview_timer.start()

    def __start_preview(self):
        self.preview_number += 1
        folder = os.path.join(self.preview_folder.name, str(self.preview_number))
        os.mkdir(folder)
        try:
            self.preview_job = self.__start_job(folder, [self.page + 1])
        except profiles.TooManyAreas:
            self.__show_preview_message("preview_failed")

    # Conversion

    def __ask_output_folder(self):
        folder = QFileDialog.getExistingDirectory(
            self, self.texts["change_folder"], self.output_folder
        )
        if folder:
            self.set_output_folder(folder)

    def __convert(self):
        if self.device() is None:
            self.__set_status("error_no_device")
            is_brand_chosen = self.brand_box.currentData() is not None
            (self.model_box if is_brand_chosen else self.brand_box).setFocus()
            return
        try:
            pages = self.__converted_pages()
        except ValueError:
            self.__set_status("error_pages", count=self.page_total)
            self.page_list_edit.setFocus()
            return
        try:
            job = self.__start_job(self.output_folder, pages)
        except profiles.TooManyAreas:
            self.__set_status("error_too_many_areas", count=profiles.MAX_AREAS)
            return
        self.are_margins_chosen = True  # they can't change any more
        self.__cancel_preview()
        if not self.result_view.page_count():
            self.__show_preview_message("converting")
        self.__set_status("converting")
        self.progress.setRange(0, 0)  # unknown until the first page
        self.convert_job = job
        self.__show_converting(True)

    def __show_converting(self, is_converting):
        self.progress.setVisible(is_converting)
        self.cancel_button.setVisible(is_converting)
        self.convert_button.setVisible(not is_converting)
        for widget in (
            self.settings_panel,
            self.original_view.overlay,
            self.crop_reset_button,
            self.page_only_box,
            self.folder_button,
            self.change_file_button,
        ):
            widget.setEnabled(not is_converting)

    def __start_job(self, folder, pages):
        """Convert some pages, from 1"""
        job = ConversionJob(
            self.k2pdfopt_path, self.file_path, folder, self.__parts(pages), self
        )
        job.progressed.connect(self.__job_progressed)
        job.succeeded.connect(self.__job_succeeded)
        job.failed.connect(self.__job_failed)
        job.cancelled.connect(self.__job_cancelled)
        self.jobs.add(job)
        job.start()
        return job

    # A preview which has been replaced is neither preview_job nor convert_job

    def __job_progressed(self, job, page, count):
        if job is self.convert_job:
            self.progress.setRange(0, count)
            self.progress.setValue(page)

    def __job_succeeded(self, job, result_path):
        if job is self.convert_job:
            self.result_path = result_path
            self.__end_conversion("finished", name=os.path.basename(result_path))
        elif job is self.preview_job:
            if not self.result_view.show_pdf(result_path):
                self.__show_preview_message("preview_failed")
        self.__forget(job)

    def __job_failed(self, job, code, details):
        if job is self.convert_job:
            self.__end_conversion("error_" + code)
            self.error_details = details
            self.details_button.show()
        elif job is self.preview_job:
            self.__show_preview_message("preview_failed")
        self.__forget(job)

    def __job_cancelled(self, job):
        if job is self.convert_job:
            self.__end_conversion("cancelled")
        self.__forget(job)

    def __end_conversion(self, key, **values):
        self.convert_job = None
        self.__show_converting(False)
        self.__set_status(key, **values)
        if not self.result_view.page_count():
            self.__plan_preview()

    def __forget(self, job):
        if job is self.preview_job:
            self.preview_job = None
        job.wait()
        self.jobs.discard(job)
        job.deleteLater()

    def closeEvent(self, event):  # pylint: disable=invalid-name
        """Stop k2pdfopt before leaving"""
        self.preview_timer.stop()
        self.detection_timer.stop()
        for job in self.jobs:
            job.cancel()
        for job in self.jobs:
            job.wait()
        self.result_view.document.close()
        self.preview_folder.cleanup()
        self.settings.sync()
        super().closeEvent(event)


def _bold(widget, larger=0):
    font = widget.font()
    font.setBold(True)
    font.setPointSize(font.pointSize() + larger)
    widget.setFont(font)


def _show_in_folder(path):
    """Show a file in the Finder, or the equivalent"""
    if sys.platform == "darwin":
        subprocess.run(["open", "-R", path], check=False)
    elif sys.platform == "win32":
        subprocess.run(["explorer", "/select,", os.path.normpath(path)], check=False)
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(path)))
