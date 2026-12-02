#!/usr/bin/env python3
"""Live shared browser CLI — see core/live.py for the implementation and docs.

    python3 live.py                     # loopback only (safe default)
    python3 live.py --host 0.0.0.0      # share on your own machine/network (opt-in)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from core.live import main

if __name__ == "__main__":
    raise SystemExit(main())
