"""Start ReBook with its new interface"""
import os
import sys

from PySide6.QtWidgets import QApplication

from app import converter
from gui.window import MainWindow


def main():
    """Open the window; a file can be given on the command line"""
    application = QApplication(sys.argv)
    application.setApplicationName("ReBook")
    folder = os.path.dirname(os.path.abspath(__file__))
    k2pdfopt_path = converter.find_k2pdfopt(folder) or os.path.join(folder, "k2pdfopt")
    window = MainWindow(k2pdfopt_path)
    window.show()
    if len(sys.argv) > 1:
        window.open_file(sys.argv[1])
    return application.exec()


if __name__ == "__main__":
    sys.exit(main())
