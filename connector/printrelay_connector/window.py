"""The desktop window (separate process, started by the tray app).

Minimize or close → the window hides and PrintRelay keeps running in the tray.
The tray app shows it again (or switches page) through the private local server.
Exit code 3 = no native web view available; the tray app falls back to the browser.
"""
from __future__ import annotations

import json
import logging
import sys
import threading
import time
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from . import APP_NAME

log = logging.getLogger("printrelay.window")


def run_window(url: str, key: str) -> int:
    try:
        import webview
    except Exception:  # noqa: BLE001
        return 3

    base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    win = webview.create_window(APP_NAME, url, width=1060, height=720, min_size=(820, 560),
                                background_color="#0e1117", text_select=False)
    state = {"quitting": False}

    def local(path: str, data: dict | None = None, timeout: float = 5):
        req = Request(base + path, data=json.dumps(data or {}).encode() if data is not None else None,
                      headers={"X-Key": key, "Content-Type": "application/json"})
        with urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"null")

    def hide():
        win.hide()
        try:
            local("/local/window-hidden", {})
        except Exception:  # noqa: BLE001
            pass

    def on_closing():
        if state["quitting"]:
            return True
        hide()
        return False  # cancel the close: stay alive, hidden, in the tray

    def bring_to_front():
        win.show()
        win.restore()
        if sys.platform == "darwin":
            try:
                from AppKit import NSApp  # type: ignore
                NSApp.activateIgnoringOtherApps_(True)
            except Exception:  # noqa: BLE001
                pass

    win.events.closing += on_closing
    win.events.minimized += lambda: hide()

    def listen():
        # Long-poll the tray app for commands; if it goes away, close for real.
        failures = 0
        while True:
            try:
                events = local("/local/events?wait=25", timeout=40)
                failures = 0
            except Exception:  # noqa: BLE001
                failures += 1
                if failures >= 3:
                    state["quitting"] = True
                    win.destroy()
                    return
                time.sleep(1)
                continue
            for ev in events or []:
                if ev.get("cmd") == "quit":
                    state["quitting"] = True
                    win.destroy()
                    return
                if ev.get("cmd") == "show":
                    bring_to_front()
                    if ev.get("page"):
                        win.evaluate_js(f"go({json.dumps(ev['page'])})")

    threading.Thread(target=listen, daemon=True).start()
    try:
        webview.start(private_mode=False)
    except Exception as e:  # noqa: BLE001  (e.g. WebView2 runtime missing)
        log.error("web view failed: %s", e)
        return 3
    return 0
