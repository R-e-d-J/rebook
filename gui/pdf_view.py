"""Show pages of a PDF, one under the other"""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QFrame, QLabel, QScrollArea, QVBoxLayout, QWidget

MARGIN = 12


class PdfView(QScrollArea):
    """Pages fitted to the width of the view, or a message"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.document = QPdfDocument(self)
        self.pages = []  # (page number, label)
        self.message_label = QLabel(alignment=Qt.AlignmentFlag.AlignCenter)
        self.message_label.setWordWrap(True)

        content = QWidget()
        self.page_layout = QVBoxLayout(content)
        self.page_layout.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        self.page_layout.setSpacing(MARGIN)
        self.page_layout.addWidget(self.message_label)
        self.page_layout.addStretch()
        self.setWidget(content)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)

    def message(self):
        """Displayed message, empty when pages are displayed"""
        return "" if self.pages else self.message_label.text()

    def page_count(self):
        """Number of displayed pages"""
        return len(self.pages)

    def show_message(self, text):
        """Replace the pages by a message"""
        self.__clear()
        self.message_label.setText(text)
        self.message_label.show()

    def show_pdf(self, path, page=None):
        """Show a file, or only one of its pages (from 0). False if unreadable."""
        self.__clear()
        if self.document.load(path) != QPdfDocument.Error.None_:
            return False
        self.message_label.hide()
        numbers = range(self.document.pageCount()) if page is None else [page]
        for number in numbers:
            label = QLabel(alignment=Qt.AlignmentFlag.AlignHCenter)
            label.setFrameShape(QFrame.Shape.Box)
            self.page_layout.insertWidget(self.page_layout.count() - 1, label)
            self.pages.append((number, label))
        self.verticalScrollBar().setValue(0)
        self.__draw()
        return True

    def resizeEvent(self, event):  # pylint: disable=invalid-name
        """Keep the pages fitted to the width"""
        super().resizeEvent(event)
        self.__draw()

    def __clear(self):
        for _number, label in self.pages:
            self.page_layout.removeWidget(label)
            label.hide()
            label.deleteLater()
        self.pages = []
        self.document.close()

    def __draw(self):
        width = self.viewport().width() - 2 * MARGIN - 2
        ratio = self.devicePixelRatioF()
        for number, label in self.pages:
            size = self.document.pagePointSize(number)
            if width <= 0 or size.isEmpty():
                continue
            height = round(width * size.height() / size.width())
            image = self.document.render(
                number, QSize(round(width * ratio), round(height * ratio))
            )
            # the paper is white: a PDF page has no background of its own
            pixmap = QPixmap(image.size())
            pixmap.fill(Qt.GlobalColor.white)
            painter = QPainter(pixmap)
            painter.drawImage(0, 0, image)
            painter.end()
            pixmap.setDevicePixelRatio(ratio)
            label.setPixmap(pixmap)

