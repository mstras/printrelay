"""Tray (Windows) / menu-bar (macOS) app.

One background process owns the tray icon, the connector agent and the private desktop-UI
server. The window is a separate, lightweight process (pywebview) that it starts on demand:
closing or minimizing the window just hides it, and PrintRelay keeps printing from the tray.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
import webbrowser
from importlib import resources
from pathlib import Path

import requests

from . import APP_NAME
from . import config as cfgmod

log = logging.getLogger("printrelay.tray")
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
LAUNCH_AGENT = Path.home() / "Library" / "LaunchAgents" / "com.printrelay.connector.plist"


# ---------------------------------------------------------------- single instance

def _lock_path() -> Path:
    return cfgmod.config_path().parent / "connector.lock"


def _port_path() -> Path:
    return cfgmod.config_path().parent / "connector.port"


def single_instance():
    p = _lock_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    f = open(p, "a+")
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def signal_running_instance(page: str | None = None) -> bool:
    """Second launch (Start menu, Dock, double-click): ask the running app to show its window."""
    try:
        info = json.loads(_port_path().read_text())
        requests.post(f"http://127.0.0.1:{info['port']}/local/show", json={"page": page}, timeout=3,
                      headers={"X-Key": info["key"]})
        return True
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- self-invocation

def self_command(*args: str) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, *args]
    return [sys.executable, "-m", "printrelay_connector", *args]


def has_webview() -> bool:
    try:
        import webview  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


# ---------------------------------------------------------------- start at login

def login_item_enabled() -> bool:
    if sys.platform == "win32":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
                winreg.QueryValueEx(k, APP_NAME)
                return True
        except OSError:
            return False
    if sys.platform == "darwin":
        return LAUNCH_AGENT.exists()
    return False


def set_login_item(enabled: bool) -> None:
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if enabled:
                winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ,
                                  " ".join(f'"{a}"' for a in self_command("--minimized")))
            else:
                try:
                    winreg.DeleteValue(k, APP_NAME)
                except OSError:
                    pass
    elif sys.platform == "darwin":
        if enabled:
            import plistlib
            LAUNCH_AGENT.parent.mkdir(parents=True, exist_ok=True)
            with open(LAUNCH_AGENT, "wb") as f:
                plistlib.dump({"Label": "com.printrelay.connector", "ProgramArguments": self_command("--minimized"),
                               "RunAtLoad": True, "LimitLoadToSessionType": "Aqua",
                               "ProcessType": "Interactive"}, f)
        else:
            LAUNCH_AGENT.unlink(missing_ok=True)


# ---------------------------------------------------------------- icons

def tray_image(color: str):
    from PIL import Image
    with resources.files(__package__).joinpath("assets", f"tray-{color}.png").open("rb") as f:
        return Image.open(f).copy()


def open_path(p: Path) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.touch(exist_ok=True)
    if sys.platform == "win32":
        os.startfile(str(p))  # noqa: S606
    else:
        subprocess.run(["open", str(p)])


# ---------------------------------------------------------------- controller

class TrayApp:
    def __init__(self, minimized: bool):
        from .localui import LocalUI
        self.cfg = cfgmod.load()
        self.agent = None
        self.icon = None
        self.window_proc: subprocess.Popen | None = None
        self.last_event = None
        self.minimized = minimized
        self.ui = LocalUI(self)
        self.ui.start()
        info = {"port": self.ui.port, "key": self.ui.key, "pid": os.getpid()}
        pp = _port_path()
        pp.write_text(json.dumps(info))
        try:
            os.chmod(pp, 0o600)
        except OSError:
            pass

    # ---- agent
    def restart_agent(self) -> None:
        from .core import Agent
        if self.agent:
            self.agent.shutdown()
            self.agent = None
        self.cfg = cfgmod.load() if not self.cfg.ready else self.cfg
        if not self.cfg.ready:
            self._update_icon()
            return
        a = Agent(self.cfg)  # shares the Config object, so share toggles apply immediately
        a.status.listeners.append(lambda st: self._update_icon())
        a.start_background()
        self.agent = a
        self._update_icon()

    # ---- window
    def show_window(self, page: str | None = None) -> None:
        if self.window_proc and self.window_proc.poll() is None and self.ui.events.window_alive:
            self.ui.events.push({"cmd": "show", "page": page})
            return
        url = self.ui.url + (f"&page={page}" if page else "")
        if has_webview():
            flags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
            try:
                self.window_proc = subprocess.Popen(self_command("window", "--url", url, "--key", self.ui.key),
                                                    creationflags=flags)
                threading.Thread(target=self._watch_window, args=(self.window_proc, url), daemon=True).start()
                return
            except OSError as e:
                log.warning("couldn't start window: %s", e)
        webbrowser.open(url)

    def _watch_window(self, proc: subprocess.Popen, url: str) -> None:
        code = proc.wait()
        if code == 3:  # window backend unavailable (e.g. no WebView2 runtime) → use the browser
            log.warning("native window unavailable; opening the browser instead")
            webbrowser.open(url)

    def window_hidden(self) -> None:
        if not self.cfg.tray_hint_shown and self.icon:
            try:
                self.icon.notify("PrintRelay is still running and will keep printing. "
                                 "Click the tray icon to open it again.", APP_NAME)
            except Exception:  # noqa: BLE001
                pass
            self.cfg.tray_hint_shown = True
            cfgmod.save(self.cfg)

    # ---- misc actions used by the UI
    def login_item_enabled(self) -> bool:
        return login_item_enabled()

    def set_login_item(self, enabled: bool) -> None:
        set_login_item(enabled)

    def open_log(self) -> None:
        open_path(cfgmod.log_path())

    def open_web(self, path: str = "") -> None:
        if self.cfg.server_url:
            webbrowser.open(self.cfg.server_url + (path or "/"))

    def quit(self) -> None:
        self.ui.events.push({"cmd": "quit"})
        if self.agent:
            self.agent.shutdown()
        time.sleep(0.5)
        try:
            _port_path().unlink(missing_ok=True)
        except OSError:
            pass
        if self.icon:
            self.icon.stop()

    # ---- tray icon
    def _status_line(self, _=None) -> str:
        if not self.cfg.ready:
            return "Not set up — open PrintRelay to connect"
        return self.agent.status.summary() if self.agent else "Starting…"

    def _update_icon(self) -> None:
        if not self.icon:
            return
        st = self.agent.status if self.agent else None
        color = "green" if st and st.connected else ("red" if (st and st.error) or not self.cfg.ready else "grey")
        self.icon.icon = tray_image(color)
        self.icon.title = f"{APP_NAME} — {self._status_line()}"
        ev = getattr(st, "last_event", None) if st else None
        if ev and ev != self.last_event:
            self.last_event = ev
            if ev[0] == "failed":
                try:
                    self.icon.notify(f"{ev[1]}\n{ev[2]}", "Print job failed")
                except Exception:  # noqa: BLE001
                    pass
        try:
            self.icon.update_menu()
        except Exception:  # noqa: BLE001
            pass

    def run(self) -> int:
        import pystray
        from pystray import Menu, MenuItem as Item

        def printers_line(_):
            names = self.agent.status.printers if self.agent else []
            if not names:
                return "No printers shared"
            return f"Sharing {names[0]}" + (f" + {len(names) - 1} more" if len(names) > 1 else "")

        self.icon = pystray.Icon("printrelay", tray_image("grey"), APP_NAME, menu=Menu(
            Item("Open PrintRelay", lambda *_: self.show_window(), default=True),
            Menu.SEPARATOR,
            Item(self._status_line, None, enabled=False),
            Item(printers_line, None, enabled=False),
            Menu.SEPARATOR,
            Item("This computer", lambda *_: self.show_window("computer")),
            Item("My printers", lambda *_: self.show_window("printers")),
            Item("Print a file…", lambda *_: self.show_window("print")),
            Item("Jobs", lambda *_: self.show_window("jobs")),
            Menu.SEPARATOR,
            Item("Open web app", lambda *_: self.open_web()),
            Item("Start when I sign in", lambda *_: set_login_item(not login_item_enabled()),
                 checked=lambda _: login_item_enabled()),
            Item("Settings…", lambda *_: self.show_window("settings")),
            Menu.SEPARATOR,
            Item("Quit PrintRelay", lambda *_: self.quit()),
        ))

        def setup(icon):
            icon.visible = True
            self.restart_agent()
            if not self.cfg.ready or not self.minimized:
                self.show_window()
        self.icon.run(setup=setup)
        return 0


def run_tray(minimized: bool = False) -> int:
    lock = single_instance()
    if lock is None:
        # Already running: bring its window up instead of starting a second copy
        if not minimized:
            signal_running_instance()
        return 0
    first_run = not cfgmod.load().ready
    if first_run and not login_item_enabled():
        try:
            set_login_item(True)
        except OSError:
            log.warning("could not enable start at login")
    return TrayApp(minimized=minimized and not first_run).run()
