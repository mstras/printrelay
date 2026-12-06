#!/usr/bin/env python3
"""Back-compat entry point (Docker image and v1 bare-metal installs)."""
import sys

from printrelay_connector.__main__ import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["run"]))
