"""What every command shares: plain one-line refusals on stderr, and the exit codes."""

import sys


class Refusal(Exception):
    """A plain-English reason the command will not go on; `code` is its exit code."""

    def __init__(self, message, code=2):
        super().__init__(message)
        self.code = code


def run(name, parser, work, argv):
    """Parse `argv` with `parser` and run `work(args)`; return the exit code. argparse's own
    errors exit 2 with usage; a Refusal prints "name: message" on stderr; anything
    unexpected prints a plain line too, never a traceback."""
    try:
        args = parser.parse_args(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    try:
        return work(args)
    except SystemExit as stop:  # parser.error() on a check made after parsing
        return stop.code if isinstance(stop.code, int) else 2
    except Refusal as refusal:
        print(f"{name}: {refusal}", file=sys.stderr)
        return refusal.code
    except KeyboardInterrupt:
        print(f"{name}: stopped{_written(args)}", file=sys.stderr)
        return 130
    except Exception as error:  # noqa: BLE001 never a traceback (non-negotiable 5)
        print(
            f"{name}: unexpected error ({type(error).__name__}: {error})"
            f"{_written(args) or '; nothing was written'}."
            " Please report it with the command you ran.",
            file=sys.stderr,
        )
        return 3


def _written(args):
    """Where the new deck is, if the command got as far as naming one (args.output_written)."""
    path = getattr(args, "output_written", None)
    return f"; the new deck is at {path}" if path else ""
