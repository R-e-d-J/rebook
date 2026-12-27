"""Choose the margins to leave out by dragging lines on the page"""
from PySide6.QtCore import QEvent, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from gui.pdf_view import PdfView

LEFT, TOP, RIGHT, BOTTOM = range(4)
GRAB_DISTANCE = 12  # pixels
SMALLEST_PART = 0.2  # of the page, always kept
LINE_COLOR = QColor("#1a73e8")
EXCLUDED_COLOR = QColor(90, 90, 90, 150)


class CropOverlay(QWidget):
    """Transparent layer over a page, with a line to drag on each side"""

    changed = Signal()  # when a line is released

    def __init__(self, parent=None):
        super().__init__(parent)
        # excluded part of the page, from each side
        self.fractions = [0, 0, 0, 0]
        self.dragged = None
        self.setMouseTracking(True)

    def set_fractions(self, fractions):
        """Move the lines"""
        self.fractions = list(fractions)
        self.update()

    def __position(self, side):
        """Position of a line, in pixels"""
        size = self.width() if side in (LEFT, RIGHT) else self.height()
        fraction = self.fractions[side]
        return size * (fraction if side in (LEFT, TOP) else 1 - fraction)

    def __side_at(self, point):
        """Side whose line is close to a point, or None"""
        distances = {
            side: abs(
                (point.x() if side in (LEFT, RIGHT) else point.y())
                - self.__position(side)
            )
            for side in (TOP, BOTTOM, LEFT, RIGHT)
        }
        side = min(distances, key=distances.get)
        return side if distances[side] <= GRAB_DISTANCE else None

    def mousePressEvent(self, event):  # pylint: disable=invalid-name
        """Take a line"""
        if event.button() == Qt.MouseButton.LeftButton:
            self.dragged = self.__side_at(event.position())

    def mouseMoveEvent(self, event):  # pylint: disable=invalid-name
        """Move the line, or show that it can be moved"""
        point = event.position()
        if self.dragged is None:
            side = self.__side_at(point)
            if side is None:
                self.unsetCursor()
            elif side in (LEFT, RIGHT):
                self.setCursor(Qt.CursorShape.SplitHCursor)
            else:
                self.setCursor(Qt.CursorShape.SplitVCursor)
            return
        if self.dragged in (LEFT, RIGHT):
            fraction = point.x() / self.width()
        else:
            fraction = point.y() / self.height()
        if self.dragged in (RIGHT, BOTTOM):
            fraction = 1 - fraction
        opposite = self.fractions[(self.dragged + 2) % 4]
        self.fractions[self.dragged] = min(
            max(fraction, 0), 1 - SMALLEST_PART - opposite
        )
        self.update()

    def mouseReleaseEvent(self, event):  # pylint: disable=invalid-name
        """Drop the line"""
        if self.dragged is not None and event.button() == Qt.MouseButton.LeftButton:
            self.dragged = None
            self.changed.emit()

    def paintEvent(self, _event):  # pylint: disable=invalid-name
        """Darken what is left out and draw the lines"""
        left, top, right, bottom = (self.__position(side) for side in range(4))
        width, height = self.width(), self.height()
        painter = QPainter(self)
        for area in (
            QRectF(0, 0, width, top),
            QRectF(0, bottom, width, height - bottom),
            QRectF(0, top, left, bottom - top),
            QRectF(right, top, width - right, bottom - top),
        ):
            painter.fillRect(area, EXCLUDED_COLOR)

        painter.setPen(QPen(LINE_COLOR, 2))
        kept = QRectF(left, top, right - left, bottom - top)
        painter.drawRect(kept.adjusted(1, 1, -1, -1))
        # handles, to show that the lines can be moved
        center = kept.center()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(LINE_COLOR)
        for handle in (
            QRectF(center.x() - 22, top, 44, 7),
            QRectF(center.x() - 22, bottom - 7, 44, 7),
            QRectF(left, center.y() - 22, 7, 44),
            QRectF(right - 7, center.y() - 22, 7, 44),
        ):
            painter.drawRoundedRect(handle, 3, 3)
        painter.end()


class CropView(PdfView):
    """Show one page, with the margins to leave out"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.overlay = CropOverlay(self)
        self.overlay.hide()

    def show_pdf(self, path, page=None):
        """Show a page; the margins stay the same"""
        self.overlay.hide()
        self.overlay.setParent(self)  # the previous page will be deleted
        if not super().show_pdf(path, page):
            return False
        label = self.pages[0][1]
        self.overlay.setParent(label)
        label.installEventFilter(self)
        self.__place_overlay()
        self.overlay.show()
        return True

    def eventFilter(self, watched, event):  # pylint: disable=invalid-name
        """Follow the page when it is moved or resized"""
        if event.type() in (QEvent.Type.Resize, QEvent.Type.LayoutRequest):
            self.__place_overlay()
        return super().eventFilter(watched, event)

    def resizeEvent(self, event):  # pylint: disable=invalid-name
        """Follow the page when it is resized"""
        super().resizeEvent(event)
        self.__place_overlay()

    def margins(self):
        """Excluded margins of the page in points: left, top, right, bottom"""
        size = self.document.pagePointSize(self.pages[0][0])
        left, top, right, bottom = self.overlay.fractions
        return (
            left * size.width(),
            top * size.height(),
            right * size.width(),
            bottom * size.height(),
        )

    def __place_overlay(self):
        if not self.pages:
            return
        label = self.pages[0][1]
        size = label.pixmap().deviceIndependentSize().toSize()
        area = QRect(0, 0, size.width(), size.height())
        area.moveCenter(label.contentsRect().center())
        self.overlay.setGeometry(area)
