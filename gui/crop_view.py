"""Choose what to leave out of a page: drag its edges, draw rectangles"""
from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from gui.pdf_view import PdfView

LEFT, TOP, RIGHT, BOTTOM = range(4)
GRAB_DISTANCE = 12  # pixels
SMALLEST_PART = 0.2  # of the page, always kept
SMALLEST_BLOCK = 6  # pixels: less is a click, not a rectangle
CROSS_SIZE = 18  # pixels
LINE_COLOR = QColor("#1a73e8")
EXCLUDED_COLOR = QColor(90, 90, 90, 150)
FIGURE_COLOR = QColor("#1e8e3e")
FIGURE_BACKGROUND = QColor(30, 142, 62, 40)
BREAK_COLOR = QColor("#e8710a")


class CropOverlay(QWidget):
    """Transparent layer over a page

    There is a line to drag on each side, and rectangles can be drawn anywhere else.
    """

    changed = Signal()  # when a line is released
    area_drawn = Signal()  # waiting for add_... or forget_drawn_area
    clicked = Signal(float, float)  # position, as parts of the page
    areas_changed = Signal()  # when a rectangle or a break is added or removed

    def __init__(self, parent=None):
        super().__init__(parent)
        # excluded part of the page, from each side
        self.fractions = [0, 0, 0, 0]
        # rectangles (left, top, width, height), as parts of the page
        self.blocks = []  # excluded
        self.figures = []  # kept whole
        self.turned_figures = []  # kept whole, sideways
        self.drawn_area = None  # waiting to be one of them
        # thin areas where a new screen starts
        self.breaks = []
        self.drawn_break = None  # waiting to be one of them
        self.dragged = None
        self.draw_start = None
        self.draw_end = None
        self.setMouseTracking(True)

    def set_fractions(self, fractions):
        """Move the lines"""
        self.fractions = list(fractions)
        self.update()

    def set_areas(self, blocks, figures, turned_figures, breaks):
        """Change the rectangles and the breaks"""
        self.blocks = list(blocks)
        self.figures = list(figures)
        self.turned_figures = list(turned_figures)
        self.breaks = list(breaks)
        self.drawn_area = None
        self.drawn_break = None
        self.update()

    def add_block(self):
        """Exclude the area which has just been drawn"""
        self.__add_drawn_area(self.blocks)

    def add_figure(self):
        """Keep whole the area which has just been drawn"""
        self.__add_drawn_area(self.figures)

    def add_turned_figure(self):
        """Keep whole and turn the area which has just been drawn"""
        self.__add_drawn_area(self.turned_figures)

    def forget_drawn_area(self):
        """Do nothing with the area which has just been drawn"""
        self.drawn_area = None
        self.update()

    def show_break(self, area):
        """Show where a new screen would start, until add_break or forget_break"""
        self.drawn_break = area
        self.update()

    def add_break(self):
        """Start a new screen where it has just been shown"""
        if self.drawn_break is not None:
            self.breaks.append(self.drawn_break)
            self.forget_break()
            self.areas_changed.emit()

    def forget_break(self):
        """Do nothing where a new screen has just been shown"""
        self.drawn_break = None
        self.update()

    def __add_drawn_area(self, areas):
        if self.drawn_area is not None:
            areas.append(self.drawn_area)
            self.forget_drawn_area()
            self.areas_changed.emit()

    def __block_area(self, block):
        """Rectangle in pixels"""
        left, top, width, height = block
        return QRectF(
            left * self.width(),
            top * self.height(),
            width * self.width(),
            height * self.height(),
        )

    def cross(self, block):
        """Where to click, in pixels, to remove a rectangle"""
        corner = self.__block_area(block).topRight()
        left = min(max(corner.x() - CROSS_SIZE / 2, 0), self.width() - CROSS_SIZE)
        top = min(max(corner.y() - CROSS_SIZE / 2, 0), self.height() - CROSS_SIZE)
        return QRectF(left, top, CROSS_SIZE, CROSS_SIZE)

    def __cross_at(self, point):
        """Rectangle or break whose cross is at a point, or None"""
        for area in reversed(
            self.blocks + self.figures + self.turned_figures + self.breaks
        ):
            if self.cross(area).contains(point):
                return area
        return None

    def __inside(self, point):
        """Closest point of the page"""
        return QPointF(
            min(max(point.x(), 0), self.width()), min(max(point.y(), 0), self.height())
        )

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
        """Remove a rectangle, take a line or start a rectangle"""
        if event.button() != Qt.MouseButton.LeftButton:
            return
        crossed = self.__cross_at(event.position())
        if crossed is not None:
            for areas in (
                self.blocks,
                self.figures,
                self.turned_figures,
                self.breaks,
            ):
                if crossed in areas:
                    areas.remove(crossed)
                    break
            self.update()
            self.areas_changed.emit()
            return
        self.dragged = self.__side_at(event.position())
        if self.dragged is None:
            self.draw_start = self.draw_end = self.__inside(event.position())

    def mouseMoveEvent(self, event):  # pylint: disable=invalid-name
        """Move the line, extend the rectangle, or show what a click would do"""
        point = event.position()
        if self.draw_start is not None:
            self.draw_end = self.__inside(point)
            self.update()
            return
        if self.dragged is None:
            side = self.__side_at(point)
            if self.__cross_at(point) is not None:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            elif side is None:
                self.setCursor(Qt.CursorShape.CrossCursor)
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
        """Drop the line or finish the rectangle"""
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self.dragged is not None:
            self.dragged = None
            self.changed.emit()
        elif self.draw_start is not None:
            area = QRectF(self.draw_start, self.draw_end).normalized()
            start = self.draw_start
            self.draw_start = self.draw_end = None
            self.update()
            if max(area.width(), area.height()) < SMALLEST_BLOCK:
                self.clicked.emit(start.x() / self.width(), start.y() / self.height())
            elif min(area.width(), area.height()) >= SMALLEST_BLOCK:
                self.drawn_area = (
                    area.left() / self.width(),
                    area.top() / self.height(),
                    area.width() / self.width(),
                    area.height() / self.height(),
                )
                self.area_drawn.emit()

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
        self.__paint_blocks(painter)
        painter.end()

    def __paint_blocks(self, painter):
        areas = [
            (self.__block_area(block), EXCLUDED_COLOR, LINE_COLOR)
            for block in self.blocks
        ] + [
            (self.__block_area(figure), FIGURE_BACKGROUND, FIGURE_COLOR)
            for figure in self.figures + self.turned_figures
        ]
        if self.drawn_area is not None:
            areas.append(
                (self.__block_area(self.drawn_area), EXCLUDED_COLOR, LINE_COLOR)
            )
        if self.draw_start is not None:
            area = QRectF(self.draw_start, self.draw_end).normalized()
            areas.append((area, EXCLUDED_COLOR, LINE_COLOR))
        for area, background, color in areas:
            painter.setBrush(background)
            painter.setPen(QPen(color, 2))
            painter.drawRect(area)
        for figure in self.turned_figures:
            self.__paint_turn(painter, self.__block_area(figure).center())
        self.__paint_breaks(painter)
        for block, color in (
            [(block, LINE_COLOR) for block in self.blocks]
            + [(figure, FIGURE_COLOR) for figure in self.figures + self.turned_figures]
            + [(area, BREAK_COLOR) for area in self.breaks]
        ):
            cross = self.cross(block)
            painter.setBrush(color)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(cross)
            painter.setPen(QPen(Qt.GlobalColor.white, 2))
            lines = cross.adjusted(5.5, 5.5, -5.5, -5.5)
            painter.drawLine(lines.topLeft(), lines.bottomRight())
            painter.drawLine(lines.topRight(), lines.bottomLeft())

    def __paint_breaks(self, painter):
        pending = [self.drawn_break] if self.drawn_break is not None else []
        painter.setPen(QPen(BREAK_COLOR, 2, Qt.PenStyle.DashLine))
        for area in self.breaks + pending:
            line = self.__block_area(area)
            painter.drawLine(
                QPointF(line.left(), line.center().y()),
                QPointF(line.right(), line.center().y()),
            )

    @staticmethod
    def __paint_turn(painter, center):
        """Draw a turning arrow"""
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(FIGURE_COLOR)
        painter.drawEllipse(center, 16, 16)
        painter.setPen(QPen(Qt.GlobalColor.white, 2.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        circle = QRectF(center.x() - 8, center.y() - 8, 16, 16)
        painter.drawArc(circle, 90 * 16, 270 * 16)  # from the top, to the left
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(Qt.GlobalColor.white)
        tip = center + QPointF(7, -8)
        painter.drawPolygon([tip, tip + QPointF(-8, -5), tip + QPointF(-8, 5)])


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

    def page_size(self, page):
        """Width and height of a page (from 0), in points"""
        return self.document.pagePointSize(page).toTuple()

    def __place_overlay(self):
        if not self.pages:
            return
        label = self.pages[0][1]
        size = label.pixmap().deviceIndependentSize().toSize()
        area = QRect(0, 0, size.width(), size.height())
        area.moveCenter(label.contentsRect().center())
        self.overlay.setGeometry(area)
