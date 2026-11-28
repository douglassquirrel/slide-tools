"""Shared by every test: no bytecode beside the code, and the stand-in programs on PATH.

A stand-in is a file under tests/stubs/, never written by a test (LOBSTER-RULES.md, "Testing"): a test
links it onto its own PATH and tells it its folder with SLIDETOOLS_STUB_DIR. The suite checks at its end
that no stand-in was written over.
"""

import hashlib
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True

STUBS = Path(__file__).parent / "stubs"
DIGESTS = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in STUBS.iterdir()}


class Stubs:
    """A test's stand-in folder: what the stand-ins are told to do, and what they were given."""

    def __init__(self, folder):
        self.folder = folder

    def calls(self, program):
        log = self.folder / f"{program}.args"
        if not log.exists():
            return []
        text = log.read_text(encoding="utf-8")
        return [chunk.strip("\n").split("\n") for chunk in text.split("---\n") if chunk.strip("\n")]

    def answer(self, program, name, value):
        path = self.folder / f"{program}.{name}"
        if isinstance(value, bytes):
            path.write_bytes(value)
        else:
            path.write_text(str(value), encoding="utf-8")


@pytest.fixture
def stubs(tmp_path, monkeypatch):
    """rsvg-convert's stand-in on PATH, before /usr/bin and /bin only."""
    from tests.deckkit import png

    bin_folder, folder = tmp_path / "stub-bin", tmp_path / "stub"
    bin_folder.mkdir()
    folder.mkdir()
    (bin_folder / "rsvg-convert").symlink_to(STUBS / "rsvg-convert")
    monkeypatch.setenv("PATH", f"{bin_folder}:/usr/bin:/bin")
    monkeypatch.setenv("SLIDETOOLS_STUB_DIR", str(folder))
    out = Stubs(folder)
    out.answer("rsvg-convert", "png", png(12, 9))
    return out


@pytest.fixture
def no_renderer(tmp_path, monkeypatch):
    """A PATH with no rsvg-convert on it."""
    monkeypatch.setenv("PATH", "/usr/bin:/bin")


def pytest_sessionfinish(session, exitstatus):
    now = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in STUBS.iterdir()}
    if now != DIGESTS:
        print("\nA stand-in under tests/stubs/ was written over during the run.", file=sys.stderr)
        session.exitstatus = 1
