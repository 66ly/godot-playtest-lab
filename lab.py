#!/usr/bin/env python3
"""Run from any directory without changing the meaning of --project ."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from playtest.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
