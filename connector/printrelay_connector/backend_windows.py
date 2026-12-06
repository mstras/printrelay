"""Windows backend — enumerates printers with the spooler API (pywin32) and
prints PDFs/images with a bundled SumatraPDF, plain text with Notepad.

SumatraPDF -print-settings reference: https://www.sumatrapdfreader.org/docs/Printing
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from .common import PAGE_RANGES, SAFE_VAL, PrintError

try:  # imported lazily so the module can be unit-tested off Windows
    import win32print  # type: ignore
except ImportError:  # pragma: no cover
    win32print = None

CREATE_NO_WINDOW = 0x08000000

# PRINTER_STATUS_* flags → (message, blocks printing)
PRINTER_STATUS = [
    (0x00000001, "Paused", True), (0x00000002, "Error", True), (0x00000008, "Paper jam", True),
    (0x00000010, "Out of paper", True), (0x00000040, "Paper problem", True), (0x00000080, "Offline", True),
    (0x00000800, "Output bin full", False), (0x00001000, "Not available", True),
    (0x00020000, "Toner low", False), (0x00040000, "Out of toner", True),
    (0x00100000, "Needs attention", True), (0x00400000, "Door open", True),
]
PRINTER_STATUS_PRINTING = 0x00000400
PRINTER_ATTRIBUTE_WORK_OFFLINE = 0x00000400

# JOB_STATUS_* flags
JOB_STATUS = [(0x0001, "Paused"), (0x0002, "Error"), (0x0020, "Printer offline"), (0x0040, "Out of paper"),
              (0x0200, "Blocked"), (0x0400, "Needs attention")]
JOB_STATUS_DELETING, JOB_STATUS_DELETED = 0x0004, 0x0100
JOB_CONTROL_DELETE = 5

DC_DUPLEX, DC_BINS, DC_BINNAMES, DC_PAPERNAMES, DC_COLORDEVICE = 7, 6, 12, 16, 32

# Paper sizes SumatraPDF accepts for paper=
SUMATRA_PAPERS = ["letter", "legal", "tabloid", "statement", "A2", "A3", "A4", "A5", "A6"]

VIRTUAL_PRINTERS = ("Microsoft Print to PDF", "Microsoft XPS Document Writer", "OneNote", "Send To OneNote",
                    "Fax", "Adobe PDF")


def find_sumatra() -> str | None:
    candidates = []
    if os.environ.get("SUMATRA_PATH"):
        candidates.append(Path(os.environ["SUMATRA_PATH"]))
    exe_dir = Path(sys.executable).resolve().parent
    candidates += [exe_dir / "SumatraPDF.exe", exe_dir / "tools" / "SumatraPDF.exe",
                   Path(__file__).resolve().parent / "SumatraPDF.exe"]
    for env in ("LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)"):
        if os.environ.get(env):
            candidates.append(Path(os.environ[env]) / "SumatraPDF" / "SumatraPDF.exe")
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


def status_from_flags(status: int, attributes: int, jobs: int) -> tuple[str, str]:
    msgs, blocked = [], False
    for flag, msg, blocks in PRINTER_STATUS:
        if status & flag:
            msgs.append(msg)
            blocked = blocked or blocks
    if attributes & PRINTER_ATTRIBUTE_WORK_OFFLINE:
        msgs.append("Set to use printer offline")
        blocked = True
    if blocked:
        state = "stopped"
    elif status & PRINTER_STATUS_PRINTING or jobs:
        state = "printing"
    else:
        state = "idle"
    return state, ", ".join(msgs)


def safe_choice(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.\-]", "_", name.strip())[:64] or "tray"


def build_settings(opts: dict, bins: dict[str, int] | None = None) -> str:
    """Map PrintRelay job options to a SumatraPDF -print-settings string."""
    s: list[str] = []
    pr = str(opts.get("page_ranges") or "")
    if pr and PAGE_RANGES.fullmatch(pr):
        s.append(pr)  # Sumatra takes ranges as comma items too: "1-3,5"
    copies = max(1, min(int(opts.get("copies", 1) or 1), 99))
    if copies > 1:
        s.append(f"{copies}x")
    s.append({"one-sided": "simplex", "two-sided-long-edge": "duplexlong",
              "two-sided-short-edge": "duplexshort"}.get(opts.get("sides"), ""))
    if opts.get("color") in ("color", "monochrome"):
        s.append(opts["color"])
    if opts.get("orientation") in ("portrait", "landscape"):
        s.append(opts["orientation"])
    media = str(opts.get("media") or "")
    if media and media.lower() in {p.lower() for p in SUMATRA_PAPERS}:
        s.append(f"paper={media}")
    s.append("fit" if opts.get("fit_to_page") else "shrink")
    slot = (opts.get("advanced") or {}).get("InputSlot")
    if slot and bins and slot in bins:
        s.append(f"bin={bins[slot]}")
    return ",".join(x for x in s if x)


class WindowsBackend:
    name = "windows"

    def __init__(self, include_virtual: bool = False):
        self.include_virtual = include_virtual
        self._bins: dict[str, dict[str, int]] = {}
        self._jobs: dict[str, dict] = {}
        self.sumatra = find_sumatra()

    def available(self) -> tuple[bool, str]:
        if win32print is None:
            return False, "pywin32 is not installed"
        if not self.sumatra:
            return False, "SumatraPDF.exe not found (reinstall the connector or set SUMATRA_PATH)"
        return True, ""

    # ---------------------------------------------------------------- discovery

    def _capabilities(self, name: str, port: str) -> dict:
        opts: dict = {}
        dc = win32print.DeviceCapabilities
        try:
            papers = [p.lower() for p in dc(name, port, DC_PAPERNAMES) or []]
            choices = [sp for sp in SUMATRA_PAPERS if any(re.match(rf"^{sp.lower()}\b", p) for p in papers)]
            if choices:
                opts["PageSize"] = {"label": "Media Size", "choices": choices, "default": None}
        except Exception:  # noqa: BLE001
            pass
        try:
            if dc(name, port, DC_DUPLEX) == 1:
                opts["Duplex"] = {"label": "2-Sided Printing", "choices": ["None", "DuplexNoTumble", "DuplexTumble"],
                                  "default": None}
        except Exception:  # noqa: BLE001
            pass
        try:
            names, ids = dc(name, port, DC_BINNAMES) or [], dc(name, port, DC_BINS) or []
            mapping = {}
            for n, i in zip(names, ids):
                key = safe_choice(n)
                if SAFE_VAL.match(key) and key not in mapping:
                    mapping[key] = int(i)
            if len(mapping) > 1:
                self._bins[name] = mapping
                opts["InputSlot"] = {"label": "Paper Source", "choices": list(mapping), "default": None}
        except Exception:  # noqa: BLE001
            pass
        return opts

    def discover(self) -> list[dict]:
        flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
        try:
            default = win32print.GetDefaultPrinter()
        except Exception:  # noqa: BLE001
            default = None
        out = []
        for p in win32print.EnumPrinters(flags, None, 2):
            name = p["pPrinterName"]
            if not self.include_virtual and name.startswith(VIRTUAL_PRINTERS):
                continue
            state, msg = status_from_flags(p.get("Status", 0), p.get("Attributes", 0), p.get("cJobs", 0))
            out.append({
                "name": name,
                "description": name.split("\\")[-1],  # \\server\Printer → Printer
                "location": p.get("pLocation") or "",
                "state": state, "state_message": msg,
                "is_default": name == default,
                "options": self._capabilities(name, p.get("pPortName") or ""),
            })
        return out

    # ---------------------------------------------------------------- printing

    def submit(self, printer: str, title: str, opts: dict, path: str, mime: str) -> str:
        doc = Path(path).name
        if mime == "text/plain":
            for _ in range(max(1, min(int(opts.get("copies", 1) or 1), 99))):
                r = subprocess.run(["notepad.exe", "/pt", path, printer], capture_output=True, timeout=120,
                                   creationflags=CREATE_NO_WINDOW)
                if r.returncode != 0:
                    raise PrintError("Notepad could not print the text file")
        elif mime in ("application/postscript",):
            raise PrintError("PostScript files can't be printed by Windows connectors — send a PDF")
        else:
            if not self.sumatra:
                raise PrintError("SumatraPDF.exe not found on this computer")
            settings = build_settings(opts, self._bins.get(printer))
            cmd = [self.sumatra, "-print-to", printer, "-print-settings", settings, "-silent", path]
            try:
                r = subprocess.run(cmd, capture_output=True, timeout=300, creationflags=CREATE_NO_WINDOW)
            except subprocess.TimeoutExpired:
                raise PrintError("Timed out sending the job to Windows")
            if r.returncode != 0:
                raise PrintError(f"SumatraPDF couldn't print (exit {r.returncode}) — is the printer available?")
        self._jobs[doc] = {"t0": time.monotonic(), "seen": set()}
        return doc

    def _matching_jobs(self, printer: str, doc: str) -> list[dict]:
        h = win32print.OpenPrinter(printer)
        try:
            jobs = win32print.EnumJobs(h, 0, 999, 1)
        finally:
            win32print.ClosePrinter(h)
        return [j for j in jobs if doc in (j.get("pDocument") or "")]

    def poll(self, handle: str, printer: str) -> tuple[str, str]:
        state = self._jobs.setdefault(handle, {"t0": time.monotonic(), "seen": set()})
        try:
            jobs = self._matching_jobs(printer, handle)
        except Exception as e:  # noqa: BLE001
            return "pending", f"Can't read the print queue: {e}"
        if jobs:
            for j in jobs:
                state["seen"].add(j["JobId"])
            j = jobs[0]
            st = j.get("Status", 0)
            if st & (JOB_STATUS_DELETING | JOB_STATUS_DELETED) and not state.get("canceling"):
                return "pending", "Being removed from the queue"
            msgs = [m for f, m in JOB_STATUS if st & f]
            detail = j.get("pStatus") or ", ".join(msgs)
            if not detail and j.get("TotalPages"):
                detail = f"Page {j.get('PagesPrinted', 0)} of {j['TotalPages']}"
            return "pending", detail
        # Not in the queue any more (or printed before we looked)
        if state["seen"] or time.monotonic() - state["t0"] > 10:
            self._jobs.pop(handle, None)
            if state.get("canceling"):
                return "canceled", "Canceled by user"
            return "done", "Printed" if state["seen"] else "Sent to Windows spooler"
        return "pending", "Spooling"

    def cancel(self, handle: str, printer: str) -> None:
        state = self._jobs.setdefault(handle, {"t0": time.monotonic(), "seen": set()})
        state["canceling"] = True
        h = win32print.OpenPrinter(printer)
        try:
            for j in win32print.EnumJobs(h, 0, 999, 1):
                if handle in (j.get("pDocument") or "") or j["JobId"] in state["seen"]:
                    try:
                        win32print.SetJob(h, j["JobId"], 0, None, JOB_CONTROL_DELETE)
                    except Exception:  # noqa: BLE001
                        pass
        finally:
            win32print.ClosePrinter(h)
