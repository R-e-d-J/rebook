"""Shared fixtures for the ReBook2 tests"""
import json
import os
import sys
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture
def dialogs(monkeypatch):
    """Record the message boxes of the Tk window instead of blocking on them"""
    import app.frames as frames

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
    """The Tk window, started in an empty directory (no user preset, no leftovers)"""
    import app.app as app
    import app.frames as frames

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


FAKE_K2PDFOPT = """#!{python}
import json, shutil, sys, time
args = sys.argv[1:]
with open({record!r}, "a") as record:
    record.write(json.dumps(args) + "\\n")
print("SOURCE PAGE 1 of 2 (8.3 x 11.7 in) ... 4 pages saved", flush=True)
if open({behaviour!r}).read() == "slow":
    time.sleep(60)
if open({behaviour!r}).read() == "fail":
    print("technical reason")
    sys.exit(1)
shutil.copy(args[0], args[args.index("-o") + 1])
"""


@pytest.fixture
def fake_k2pdfopt(tmp_path):
    """A k2pdfopt whose result is a copy of the source

    `path` is the program, `runs()` the arguments of each run and `behave()`
    makes it "slow" or "fail".
    """
    record = tmp_path / "runs.txt"
    record.write_text("")
    behaviour = tmp_path / "behaviour.txt"
    behaviour.write_text("ok")
    program = tmp_path / "fake_k2pdfopt"
    program.write_text(
        FAKE_K2PDFOPT.format(
            python=sys.executable, record=str(record), behaviour=str(behaviour)
        )
    )
    program.chmod(0o755)

    class Fake:
        path = str(program)
        behave = staticmethod(behaviour.write_text)

        @staticmethod
        def runs():
            return [json.loads(line) for line in record.read_text().splitlines()]

    return Fake
