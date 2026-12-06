"""CUPS backend — Linux and macOS (uses lp / lpstat / lpoptions / cancel)."""
from __future__ import annotations

import os
import re
import subprocess

from .common import SAFE_KEY, SAFE_VAL, PrintError

ENV = {**os.environ, "LANG": "C", "LC_ALL": "C"}
# GUI apps on macOS may start with a minimal PATH
ENV["PATH"] = ENV.get("PATH", "") + os.pathsep + "/usr/bin:/usr/sbin:/bin"


def run(cmd: list[str], timeout: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=ENV)


def parse_ppd_options(text: str) -> dict:
    """`lpoptions -p X -l` → {key: {label, choices, default}}."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^([^/:]+)/([^:]*):\s*(.*)$", line)
        if not m:
            continue
        key, label, rest = m.group(1).strip(), m.group(2).strip(), m.group(3).split()
        choices, default = [], None
        for c in rest:
            if c.startswith("*"):
                c = c[1:]
                default = c
            if c.startswith("Custom.") or not SAFE_VAL.match(c):
                continue
            choices.append(c)
        if SAFE_KEY.match(key) and choices:
            out[key] = {"label": label or key, "choices": choices, "default": default}
    return out


class CupsBackend:
    name = "cups"

    def available(self) -> tuple[bool, str]:
        try:
            r = run(["lpstat", "-r"], timeout=10)
        except FileNotFoundError:
            return False, "CUPS tools (lpstat) not found — install cups-client"
        if "not running" in (r.stdout + r.stderr):
            return False, "CUPS scheduler is not running"
        return True, ""

    def discover(self) -> list[dict]:
        r = run(["lpstat", "-l", "-p"])
        printers: list[dict] = []
        cur = None
        for line in r.stdout.splitlines():
            m = re.match(r"^printer (\S+) (?:is |now )?(.*)$", line)
            if m:
                rest = m.group(2)
                state = "stopped" if "disabled" in rest else "printing" if "printing" in rest else "idle"
                cur = {"name": m.group(1), "state": state, "description": "", "location": "",
                       "state_message": "", "_first": True}
                printers.append(cur)
                continue
            if cur is None:
                continue
            s = line.strip()
            if s.startswith("Description:"):
                cur["description"] = s.split(":", 1)[1].strip()
            elif s.startswith("Location:"):
                cur["location"] = s.split(":", 1)[1].strip()
            elif s.startswith("Alerts:"):
                alerts = s.split(":", 1)[1].strip()
                if alerts and alerts != "none" and not cur["state_message"]:
                    cur["state_message"] = alerts
            elif cur.get("_first") and s and ":" not in s and not cur["state_message"]:
                cur["state_message"] = s
            cur["_first"] = False

        d = run(["lpstat", "-d"]).stdout
        default = d.split(":", 1)[1].strip() if ":" in d else None
        for p in printers:
            p.pop("_first", None)
            p["is_default"] = p["name"] == default
            try:
                p["options"] = parse_ppd_options(run(["lpoptions", "-p", p["name"], "-l"]).stdout)
            except subprocess.TimeoutExpired:
                p["options"] = {}
        return printers

    @staticmethod
    def build_args(printer: str, title: str, opts: dict, path: str) -> list[str]:
        args = ["lp", "-d", printer, "-t", (title or "PrintRelay job")[:100]]
        args += ["-n", str(max(1, min(int(opts.get("copies", 1) or 1), 99)))]
        pr = str(opts.get("page_ranges") or "")
        if pr and re.fullmatch(r"\d+(-\d+)?(,\d+(-\d+)?)*", pr):
            args += ["-o", f"page-ranges={pr}"]
        if opts.get("sides") in ("one-sided", "two-sided-long-edge", "two-sided-short-edge"):
            args += ["-o", f"sides={opts['sides']}"]
        if opts.get("color") in ("color", "monochrome"):
            args += ["-o", f"print-color-mode={opts['color']}"]
            if opts["color"] == "monochrome":
                args += ["-o", "ColorModel=Gray"]  # many PPD drivers ignore the IPP attribute
        if opts.get("orientation") == "landscape":
            args += ["-o", "orientation-requested=4"]
        elif opts.get("orientation") == "portrait":
            args += ["-o", "orientation-requested=3"]
        if opts.get("media") and SAFE_VAL.match(str(opts["media"])):
            args += ["-o", f"media={opts['media']}"]
        if opts.get("fit_to_page"):
            args += ["-o", "fit-to-page"]
        for k, v in (opts.get("advanced") or {}).items():
            if SAFE_KEY.match(str(k)) and SAFE_VAL.match(str(v)):
                args += ["-o", f"{k}={v}"]
        args += ["--", path]
        return args

    def submit(self, printer: str, title: str, opts: dict, path: str, mime: str) -> str:
        try:
            r = run(self.build_args(printer, title, opts, path), timeout=120)
        except subprocess.TimeoutExpired:
            raise PrintError("lp timed out")
        m = re.search(r"request id is (\S+)", r.stdout)
        if r.returncode != 0 or not m:
            raise PrintError((r.stderr or r.stdout or "lp failed").strip()[:400])
        return m.group(1)

    def poll(self, handle: str, printer: str) -> tuple[str, str]:
        """→ ("pending", detail) or a final state ("done"|"failed"|"canceled", message)."""
        r = run(["lpstat", "-W", "not-completed", "-l", "-o", printer])
        lines = r.stdout.splitlines()
        for i, line in enumerate(lines):
            if line.split() and line.split()[0] == handle:
                detail = ""
                for extra in lines[i + 1:i + 4]:
                    if extra.startswith("\t") and "Status:" in extra:
                        detail = extra.split("Status:", 1)[1].strip()
                        if "PID" in detail or "Filter" in detail or detail.startswith(("cf", "Started ")):
                            detail = ""
                return "pending", detail
        r = run(["lpstat", "-W", "completed", "-l", "-o", printer])
        lines = r.stdout.splitlines()
        for i, line in enumerate(lines):
            if line.split() and line.split()[0] == handle:
                block = " ".join(lines[i:i + 4]).lower()
                if "aborted" in block:
                    return "failed", "CUPS aborted the job"
                if "canceled" in block or "cancelled" in block:
                    return "canceled", "Canceled at printer"
        return "done", "Printed"

    def cancel(self, handle: str, printer: str) -> None:
        run(["cancel", handle])
