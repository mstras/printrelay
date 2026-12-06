"""printrelay-connector command line.

  printrelay-connector [--minimized]   Tray/menu-bar app + window on Windows & macOS, service mode on Linux
  printrelay-connector setup <CODE>    Save a setup code from Settings → Locations
  printrelay-connector run             Run in the foreground (no tray) — used by Docker/systemd
  printrelay-connector status          Check configuration and the connection to the server
  printrelay-connector printers        List the printers this computer would share
"""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import os
import shutil
import signal
import subprocess
import sys

from . import APP_NAME, VERSION
from . import config as cfgmod


def setup_logging(to_file: bool) -> None:
    root = logging.getLogger()
    root.setLevel(os.environ.get("LOG_LEVEL", "INFO"))
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    if to_file:
        p = cfgmod.log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        h = logging.handlers.RotatingFileHandler(p, maxBytes=2_000_000, backupCount=2, encoding="utf-8")
        h.setFormatter(fmt)
        root.addHandler(h)
    if sys.stdout is not None and (not to_file or sys.stdout.isatty()):
        s = logging.StreamHandler(sys.stdout)
        s.setFormatter(fmt)
        root.addHandler(s)


def cmd_setup(code: str) -> int:
    cfg = cfgmod.load()
    try:
        cfgmod.apply_setup_code(cfg, code)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    try:
        path = cfgmod.save(cfg)
    except PermissionError:
        print("Error: permission denied writing the config. On Linux run: sudo printrelay-connector setup <CODE>",
              file=sys.stderr)
        return 1
    print(f"Saved. Location: {cfg.location_name or '(unnamed)'} → {cfg.server_url}\nConfig: {path}")
    if sys.platform.startswith("linux") and os.geteuid() == 0:
        try:
            shutil.chown(path, group="printrelay")
        except (LookupError, OSError):
            pass
        if (os.path.isdir("/run/systemd/system") and shutil.which("systemctl")
                and os.path.exists("/lib/systemd/system/printrelay-connector.service")):
            subprocess.run(["systemctl", "enable", "printrelay-connector"], check=False, capture_output=True)
            r = subprocess.run(["systemctl", "restart", "printrelay-connector"], capture_output=True, text=True)
            if r.returncode == 0:
                print("Service printrelay-connector started. Logs: journalctl -u printrelay-connector -f")
            else:
                print(f"Couldn't start the service: {r.stderr.strip()}")
        else:
            print("Start it with: printrelay-connector run   (no systemd detected)")
    return 0


def cmd_status() -> int:
    import requests
    from .core import make_backend
    cfg = cfgmod.load()
    print(f"{APP_NAME} {VERSION}\nConfig: {cfgmod.config_path()}")
    if not cfg.ready:
        print("Not set up yet. Run: printrelay-connector setup <CODE>")
        return 1
    print(f"Server: {cfg.server_url}\nLocation: {cfg.location_name or '?'}")
    b = make_backend()
    ok, why = b.available()
    print(f"Printing backend: {b.name} — {'ok' if ok else why}")
    try:
        r = requests.post(f"{cfg.server_url}/api/connector/hello", timeout=15, verify=cfg.tls_verify,
                          headers={"Authorization": f"Bearer {cfg.token}"},
                          json={"hostname": "status-check", "version": VERSION,
                                "printers": b.discover() if ok else []})
        print("Server: " + ("connected ✓" if r.ok else "token rejected — get a new setup code" if r.status_code == 401
                            else f"HTTP {r.status_code}"))
        return 0 if r.ok else 1
    except Exception as e:  # noqa: BLE001
        print(f"Server: unreachable ({e})")
        return 1


def cmd_printers() -> int:
    from .core import make_backend
    b = make_backend()
    ok, why = b.available()
    if not ok:
        print(why)
        return 1
    for p in b.discover():
        print(f"{'*' if p.get('is_default') else ' '} {p['name']:<40} {p['state']:<9} {p.get('state_message', '')}")
    return 0


def cmd_run() -> int:
    from .core import Agent
    cfg = cfgmod.load()
    if not cfg.ready:
        logging.error("Not configured. Set SERVER_URL + CONNECTOR_TOKEN (or SETUP_CODE), "
                      "or run: printrelay-connector setup <CODE>")
        return 2
    agent = Agent(cfg)
    signal.signal(signal.SIGTERM, lambda *_: agent.stop.set())
    signal.signal(signal.SIGINT, lambda *_: agent.stop.set())
    agent.run()
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="printrelay-connector", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=VERSION)
    ap.add_argument("--minimized", action="store_true", help="start in the tray without opening the window")
    sub = ap.add_subparsers(dest="cmd")
    s = sub.add_parser("setup", help="save a setup code")
    s.add_argument("code")
    sub.add_parser("run", help="run in the foreground without a tray icon")
    sub.add_parser("status", help="check the configuration and connection")
    sub.add_parser("printers", help="list local printers")
    t = sub.add_parser("tray", help="run the tray / menu-bar app")
    t.add_argument("--minimized", action="store_true")
    w = sub.add_parser("window", help=argparse.SUPPRESS)
    w.add_argument("--url", required=True)
    w.add_argument("--key", required=True)
    args = ap.parse_args(argv)

    cmd = args.cmd
    if cmd is None:
        cmd = "tray" if sys.platform in ("win32", "darwin") else "run"

    if cmd == "setup":
        return cmd_setup(args.code)
    if cmd == "status":
        return cmd_status()
    if cmd == "printers":
        return cmd_printers()
    if cmd == "window":
        from .window import run_window
        return run_window(args.url, args.key)
    if cmd == "tray":
        setup_logging(to_file=True)
        from .tray import run_tray
        return run_tray(minimized=args.minimized or getattr(args, "minimized", False))
    setup_logging(to_file=False)
    return cmd_run()


if __name__ == "__main__":
    sys.exit(main())
