"""The runner every command shares: refusals, interrupts and the unexpected, never a traceback."""

import argparse

from slidetools.cli import Refusal, run


def _parser():
    return argparse.ArgumentParser(prog="x")


def test_a_refusal_is_one_line_on_stderr_with_its_code(capsys):
    def work(args):
        raise Refusal("no such file", code=1)

    assert run("x", _parser(), work, []) == 1
    assert capsys.readouterr().err == "x: no such file\n"


def test_an_interrupt_exits_130_with_one_line(capsys):
    def work(args):
        raise KeyboardInterrupt

    assert run("x", _parser(), work, []) == 130
    assert capsys.readouterr().err == "x: stopped\n"


def test_an_unexpected_error_exits_3_with_one_plain_line_and_no_traceback(capsys):
    def work(args):
        raise ValueError("odd")

    assert run("x", _parser(), work, []) == 3
    err = capsys.readouterr().err
    assert err == (
        "x: unexpected error (ValueError: odd); nothing was written."
        " Please report it with the command you ran.\n"
    )
