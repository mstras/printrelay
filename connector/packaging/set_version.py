"""Stamp the release version into the package: python packaging/set_version.py 2.0.1"""
import pathlib
import re
import sys

version = sys.argv[1].lstrip("v")
p = pathlib.Path(__file__).resolve().parents[1] / "printrelay_connector" / "__init__.py"
p.write_text(re.sub(r'VERSION = ".*"', f'VERSION = "{version}"', p.read_text()))
print(f"version → {version}")
