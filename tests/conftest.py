"""Shared by every test: no bytecode is written beside the code or the tests."""

import sys

sys.dont_write_bytecode = True
