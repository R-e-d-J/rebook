"""Shared fixtures for the ReBook2 tests"""
import time

import pytest

import app.app as app
import app.frames as frames


@pytest.fixture
def dialogs(monkeypatch):
    """Record the message boxes instead of blocking on them"""
    shown = {"error": [], "info": []}
    monkeypatch.setattr(
        frames.messagebox, "showerror", lambda **kw: shown["error"].append(kw["message"])
    )
    monkeypatch.setattr(
        frames.messagebox, "showinfo", lambda **kw: shown["info"].append(kw["message"])
    )
    return shown


@pytest.fixture
def frame(tmp_path, monkeypatch, dialogs):  # pylint: disable=unused-argument
    """A ReBook window started in an empty directory (no user preset, no leftovers)"""
    monkeypatch.chdir(tmp_path)
    root = app.ReBook()
    yield frames.MainFrame(root, "./k2pdfopt")
    root.destroy()


@pytest.fixture
def wait_until(frame):  # pylint: disable=redefined-outer-name
    """Run the Tk event loop until a condition is true"""

    def wait(condition, timeout=20):
        deadline = time.time() + timeout
        while not condition():
            assert time.time() < deadline, "timeout"
            frame.root.update()
            time.sleep(0.01)

    return wait
