#!/usr/bin/env python3
"""PyInstaller entry point for jarvis-graphify.

This file exists so PyInstaller can build a single-file executable that
correctly resolves the jarvis_graphify package's relative imports.
"""
import sys
import os

# Ensure the package directory is on the path when frozen by PyInstaller
if getattr(sys, "frozen", False):
    # Running as a PyInstaller bundle
    _base = sys._MEIPASS  # type: ignore[attr-defined]
else:
    _base = os.path.dirname(os.path.abspath(__file__))

if _base not in sys.path:
    sys.path.insert(0, _base)

from jarvis_graphify.__main__ import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
