import re

SAFE_KEY = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
SAFE_VAL = re.compile(r"^[A-Za-z0-9_.,:\-]{1,64}$")
PAGE_RANGES = re.compile(r"\d+(-\d+)?(,\d+(-\d+)?)*")


class PrintError(Exception):
    """A job failed in a way the user should see."""
