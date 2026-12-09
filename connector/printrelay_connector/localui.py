"""Private web server behind the desktop window (Windows/macOS).

Binds 127.0.0.1 on a random port and requires a random key (cookie or X-Key header), plus a
Host check against DNS rebinding. Serves the desktop UI and:
  /local/*    this computer: connection status, local printers (share on/off), setup code, window events
  /account/*  the user's PrintRelay account: sign in (stores an API token), then a proxy to the
              server's /api for printers, jobs and printing.
"""
from __future__ import annotations

import json
import logging
import re
import secrets
import socket
import sys
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from urllib.parse import parse_qs, urlparse

import requests

from . import VERSION
from . import config as cfgmod

log = logging.getLogger("printrelay.localui")

PROXY_ALLOW = re.compile(
    r"^(me|me/default-printer|printers(/[\w-]+)?|locations|jobs(/[\w-]+(/(cancel|reprint))?)?)$")
STATIC = {"logo.svg": "image/svg+xml", "icon.png": "image/png", "desktop.html": "text/html; charset=utf-8",
          "overpass-latin.woff2": "font/woff2", "overpass-latin-ext.woff2": "font/woff2"}


class Events:
    """Commands for the window process (long-polled)."""

    def __init__(self):
        self.cond = threading.Condition()
        self.queue: list[dict] = []
        self.window_seen = 0.0

    def push(self, ev: dict) -> None:
        with self.cond:
            self.queue.append(ev)
            self.cond.notify_all()

    def wait(self, timeout: float) -> list[dict]:
        self.window_seen = time.time()
        with self.cond:
            if not self.queue:
                self.cond.wait(timeout)
            out, self.queue = self.queue, []
        self.window_seen = time.time()
        return out

    @property
    def window_alive(self) -> bool:
        return time.time() - self.window_seen < 40


class LocalUI:
    def __init__(self, app):
        """`app` is the tray controller: .agent, .cfg, .restart_agent(), .quit(), .login_item_*(), .open_log()."""
        self.app = app
        self.key = secrets.token_urlsafe(24)
        self.events = Events()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?k={self.key}"

    def start(self) -> None:
        threading.Thread(target=self.httpd.serve_forever, daemon=True, name="localui").start()
        log.info("desktop UI on 127.0.0.1:%s", self.port)

    def stop(self) -> None:
        self.httpd.shutdown()

    # ------------------------------------------------------------------ state

    def status(self) -> dict:
        cfg, agent = self.app.cfg, self.app.agent
        st = agent.status if agent else None
        printers = []
        for p in (agent.discovered if agent else []):
            printers.append({k: p.get(k) for k in ("name", "description", "location", "state", "state_message",
                                                     "is_default")} | {"shared": agent.is_shared(p["name"])})
        return {
            "version": VERSION, "platform": sys.platform, "hostname": socket.gethostname(),
            "configured": cfg.ready, "server_url": cfg.server_url, "location": (st.location if st else "") or
            cfg.location_name, "connected": bool(st and st.connected), "error": st.error if st else "",
            "summary": st.summary() if st else "Not set up", "backend": agent.backend.name if agent else "",
            "printers": printers, "recent": list(agent.recent) if agent else [],
            "account": {"signed_in": bool(cfg.account_token), "user": cfg.account_user},
            "login_item": self.app.login_item_enabled(), "log_path": str(cfgmod.log_path()),
        }

    # ------------------------------------------------------------------ account

    def account_login(self, username: str, password: str) -> dict:
        cfg = self.app.cfg
        s = requests.Session()
        s.verify = cfg.tls_verify
        r = s.post(f"{cfg.server_url}/api/login", json={"username": username, "password": password}, timeout=20)
        if r.status_code != 200:
            raise ValueError(_err(r, "Sign-in failed"))
        me = s.get(f"{cfg.server_url}/api/me", timeout=20).json()
        name = f"Desktop app · {socket.gethostname()}"
        t = s.post(f"{cfg.server_url}/api/tokens", json={"name": name}, timeout=20)
        if t.status_code != 200:
            raise ValueError(_err(t, "Couldn't create a token for this computer"))
        s.post(f"{cfg.server_url}/api/logout", timeout=10)
        tok = t.json()
        cfg.account_token, cfg.account_token_id = tok["token"], tok["id"]
        cfg.account_user = me.get("display_name") or me.get("username") or username
        cfgmod.save(cfg)
        return me

    def account_logout(self) -> None:
        cfg = self.app.cfg
        if cfg.account_token and cfg.account_token_id:
            try:
                requests.delete(f"{cfg.server_url}/api/tokens/{cfg.account_token_id}", timeout=10,
                                headers={"Authorization": f"Bearer {cfg.account_token}"}, verify=cfg.tls_verify)
            except requests.RequestException:
                pass
        cfg.account_token = cfg.account_token_id = cfg.account_user = ""
        cfgmod.save(cfg)

    # ------------------------------------------------------------------ http

    def _handler(self):
        ui = self

        class H(BaseHTTPRequestHandler):
            server_version = f"PrintRelayLocal/{VERSION}"

            def log_message(self, fmt, *args):  # quiet
                log.debug("localui: " + fmt, *args)

            # -------- helpers
            def _send(self, code: int, body=b"", ctype="application/json", headers=None):
                if isinstance(body, (dict, list)):
                    body = json.dumps(body).encode()
                elif isinstance(body, str):
                    body = body.encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Frame-Options", "DENY")
                for k, v in (headers or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _json(self) -> dict:
                n = int(self.headers.get("Content-Length") or 0)
                return json.loads(self.rfile.read(n) or b"{}") if n else {}

            def _authed(self, query: dict) -> bool:
                if self.headers.get("Host") not in (f"127.0.0.1:{ui.port}", f"localhost:{ui.port}"):
                    return False
                key = self.headers.get("X-Key") or (query.get("k") or [None])[0]
                if not key:
                    c = SimpleCookie(self.headers.get("Cookie") or "")
                    key = c["prk"].value if "prk" in c else None
                return bool(key) and secrets.compare_digest(key, ui.key)

            def do_GET(self):
                self._route("GET")

            def do_POST(self):
                self._route("POST")

            def do_PATCH(self):
                self._route("PATCH")

            def do_DELETE(self):
                self._route("DELETE")

            # -------- routing
            def _route(self, method: str):
                u = urlparse(self.path)
                q = parse_qs(u.query)
                path = u.path
                if method == "GET" and path.startswith("/assets/") and path[8:] in STATIC:
                    return self._send(200, resources.files(__package__).joinpath("assets", path[8:]).read_bytes(),
                                      STATIC[path[8:]], {"Cache-Control": "max-age=3600"})
                if not self._authed(q):
                    return self._send(403, {"error": "forbidden"})
                try:
                    if method == "GET" and path == "/":
                        html = resources.files(__package__).joinpath("assets", "desktop.html").read_bytes()
                        return self._send(200, html, STATIC["desktop.html"], {
                            "Set-Cookie": f"prk={ui.key}; HttpOnly; SameSite=Strict; Path=/"})
                    if path.startswith("/local/"):
                        return self._local(method, path[7:], q)
                    if path.startswith("/account/"):
                        return self._account(method, path[9:], u.query)
                    return self._send(404, {"error": "not found"})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                except requests.RequestException as e:
                    return self._send(502, {"error": f"Can't reach the PrintRelay server ({type(e).__name__})"})
                except Exception as e:  # noqa: BLE001
                    log.exception("localui error")
                    return self._send(500, {"error": str(e)})

            def _local(self, method, name, q):
                app = ui.app
                if method == "GET" and name == "status":
                    return self._send(200, ui.status())
                if method == "GET" and name == "events":
                    wait = min(float((q.get("wait") or ["25"])[0]), 50)
                    return self._send(200, ui.events.wait(wait))
                if method != "POST":
                    return self._send(405, {"error": "method"})
                body = self._json()
                if name == "share":
                    if not app.agent:
                        raise ValueError("Not connected yet")
                    app.agent.set_shared(str(body["name"]), bool(body["shared"]))
                    app.cfg.include, app.cfg.exclude = app.agent.cfg.include, app.agent.cfg.exclude
                    cfgmod.save(app.cfg)
                    return self._send(200, ui.status())
                if name == "setup":
                    cfgmod.apply_setup_code(app.cfg, str(body.get("code", "")))
                    cfgmod.save(app.cfg)
                    app.restart_agent()
                    return self._send(200, ui.status())
                if name == "refresh":
                    if app.agent:
                        app.agent.kick.set()
                    return self._send(200, {"ok": True})
                if name == "login-item":
                    app.set_login_item(bool(body.get("enabled")))
                    return self._send(200, ui.status())
                if name == "open-log":
                    app.open_log()
                    return self._send(200, {"ok": True})
                if name == "open-web":
                    app.open_web(body.get("path", ""))
                    return self._send(200, {"ok": True})
                if name == "show":
                    ui.events.push({"cmd": "show", "page": body.get("page")})
                    return self._send(200, {"ok": True})
                if name == "window-hidden":
                    app.window_hidden()
                    return self._send(200, {"ok": True})
                if name == "quit":
                    self._send(200, {"ok": True})
                    threading.Thread(target=app.quit, daemon=True).start()
                    return None
                return self._send(404, {"error": "not found"})

            def _account(self, method, name, query):
                cfg = ui.app.cfg
                if name == "login" and method == "POST":
                    b = self._json()
                    me = ui.account_login(str(b.get("username", "")), str(b.get("password", "")))
                    return self._send(200, {"ok": True, "me": me})
                if name == "logout" and method == "POST":
                    ui.account_logout()
                    return self._send(200, {"ok": True})
                if not name.startswith("api/"):
                    return self._send(404, {"error": "not found"})
                sub = name[4:]
                if not PROXY_ALLOW.match(sub):
                    return self._send(403, {"error": "not allowed from the desktop app"})
                if not cfg.account_token:
                    return self._send(401, {"error": "Sign in first"})
                n = int(self.headers.get("Content-Length") or 0)
                data = self.rfile.read(n) if n else None
                headers = {"Authorization": f"Bearer {cfg.account_token}"}
                if self.headers.get("Content-Type"):
                    headers["Content-Type"] = self.headers["Content-Type"]
                r = requests.request(method, f"{cfg.server_url}/api/{sub}" + (f"?{query}" if query else ""),
                                     data=data, headers=headers, timeout=120, verify=cfg.tls_verify)
                if r.status_code == 401:  # token revoked on the server
                    cfg.account_token = cfg.account_token_id = cfg.account_user = ""
                    cfgmod.save(cfg)
                return self._send(r.status_code, r.content, r.headers.get("Content-Type", "application/json"))

        return H


def _err(r: requests.Response, default: str) -> str:
    try:
        return r.json().get("error") or default
    except ValueError:
        return f"{default} (HTTP {r.status_code})"
