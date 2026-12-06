"""PyInstaller entry point for the Windows/macOS apps."""
import sys

from printrelay_connector.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
