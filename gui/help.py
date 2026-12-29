"""Help window: how to use ReBook, its version and the one of k2pdfopt"""
from html import escape

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QLabel,
    QScrollArea,
    QVBoxLayout,
)

WEBSITE = "https://www.willus.com/k2pdfopt/"


class Help(QDialog):
    """Help, which can stay open next to the main window"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.content = QLabel()
        self.content.setTextFormat(Qt.TextFormat.RichText)
        self.content.setWordWrap(True)
        self.content.setOpenExternalLinks(True)
        self.content.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction
        )
        self.content.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.content.setMargin(12)
        area = QScrollArea()
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidgetResizable(True)
        area.setWidget(self.content)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        self.close_button = buttons.button(QDialogButtonBox.StandardButton.Close)
        layout = QVBoxLayout(self)
        layout.addWidget(area)
        layout.addWidget(buttons)
        self.resize(560, 640)

    def set_texts(self, texts, version, k2pdfopt_version):
        """Write the help; `k2pdfopt_version` is None if it can't run"""

        def section(title, tag, *keys):
            items = "".join(
                '<li style="margin-bottom: 4px">%s</li>' % escape(texts[key])
                for key in keys
            )
            return "<h3>%s</h3><%s>%s</%s>" % (escape(texts[title]), tag, items, tag)

        engine = (
            texts["help_engine"].format(version=k2pdfopt_version)
            if k2pdfopt_version
            else texts["help_engine_missing"]
        )
        self.setWindowTitle(texts["help"])
        self.close_button.setText(texts["close"])
        self.content.setText(
            section(
                "help_steps_title",
                "ol",
                "help_step_open",
                "help_step_choose",
                "help_step_check",
                "help_step_convert",
                "help_step_copy",
            )
            + section(
                "help_mouse_title",
                "ul",
                "help_mouse_edges",
                "help_mouse_exclude",
                "help_mouse_keep",
                "help_mouse_break",
                "help_mouse_remove",
            )
            + section(
                "help_problems_title", "ul", "help_problem_size", "help_problem_order"
            )
            + '<h3>%s</h3><p><b>%s</b></p><p>%s<br><a href="%s">%s</a></p>'
            % (
                escape(texts["help_about_title"]),
                escape(texts["help_version"].format(version=version)),
                escape(engine),
                WEBSITE,
                escape(texts["help_website"]),
            )
        )
