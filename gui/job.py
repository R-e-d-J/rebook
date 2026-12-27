"""Run a conversion without blocking the window"""
import asyncio
import threading

from PySide6.QtCore import QThread, Signal

from app import converter


class ConversionJob(QThread):
    """One run of k2pdfopt. Each signal gives the job, then its information."""

    progressed = Signal(object, int, int)
    succeeded = Signal(object, str)
    failed = Signal(object, str, str)  # error code, technical details
    cancelled = Signal(object)

    def __init__(
        self, k2pdfopt_path, source_path, output_folder, options, pages, parent
    ):
        super().__init__(parent)
        self.arguments = (k2pdfopt_path, source_path, output_folder, options)
        self.pages = pages  # see converter.convert
        self.lock = threading.Lock()
        self.is_cancelled = False
        self.loop = None
        self.task = None

    def cancel(self):
        """Stop k2pdfopt; `cancelled` is emitted once it is done"""
        with self.lock:
            self.is_cancelled = True
            if self.loop is not None:
                self.loop.call_soon_threadsafe(self.task.cancel)

    def run(self):
        """Executed in the thread"""
        try:
            result_path = asyncio.run(self.__convert())
        except asyncio.CancelledError:
            self.cancelled.emit(self)
        except converter.ConversionError as error:
            self.failed.emit(self, error.code, str(error))
        except Exception as error:  # pylint: disable=broad-except
            self.failed.emit(self, "failed", repr(error))
        else:
            self.succeeded.emit(self, result_path)

    async def __convert(self):
        with self.lock:
            if self.is_cancelled:
                raise asyncio.CancelledError
            self.loop = asyncio.get_running_loop()
            self.task = asyncio.current_task()
        try:
            return await converter.convert(
                *self.arguments, self.__read_progress, self.pages
            )
        finally:
            with self.lock:
                self.loop = None

    def __read_progress(self, line):
        progress = converter.progress(line)
        if progress:
            self.progressed.emit(self, *progress)
