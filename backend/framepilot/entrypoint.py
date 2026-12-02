# FPSTUDIO-ORIGINAL-SOURCE
# Project: FramePilot Studio | Original Creator: Atawur Rahman | Copyright (c) 2026
"""Frozen backend entry point for the app-private PyInstaller runtime."""
import os
import sys

os.environ.setdefault("PYTHONIOENCODING", "utf-8")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from bridge import main

if __name__ == '__main__':
    raise SystemExit(main(sys.argv))