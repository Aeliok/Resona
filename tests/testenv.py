"""Test helper: where the sources are (the Resona folder next to the tests, or the project folder above them)."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = next(d for d in (os.path.join(HERE, "Resona"), os.path.dirname(HERE), HERE) if os.path.isfile(os.path.join(d, "rs_core.py")))
if SRC not in sys.path:
    sys.path.insert(0, SRC)
