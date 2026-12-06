"""Connector core: heartbeat + long-poll loops, shared by every platform."""
from __future__ import annotations

import logging
import os
import re
import socket
import sys
import tempfile
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from . import VERSION
from .common import PrintError
from .config import Config

log = logging.getLogger("printrelay.connector")


def make_backend():
    if sys.platform == "win32":
        from .backend_windows import WindowsBackend
        return WindowsBackend(include_virtual=os.environ.get("INCLUDE_VIRTUAL_PRINTERS", "").lower() == "true")
    from .backend_cups import CupsBackend
    return CupsBackend()


class Status:
    """Thread-safe snapshot for the tray icon / `status` command."""

    def __init__(self):
        self.lock = threading.Lock()
        self.connected = False
        self.location = ""
        self.printers: list[str] = []
        self.error = ""
        self.last_job = ""
        self.last_contact = 0.0
        self.last_event = None
        self.listeners: list = []

    def update(self, **kw):
        with self.lock:
            for k, v in kw.items():
                setattr(self, k, v)
        for fn in list(self.listeners):
            try:
                fn(self)
            except Exception:  # noqa: BLE001
                pass

    def summary(self) -> str:
        if self.error and not self.connected:
            return self.error
        if not self.connected:
            return "Connecting…"
        n = len(self.printers)
        return f"Connected{' · ' + self.location if self.location else ''} · {n} printer{'s' if n != 1 else ''}"


class Agent:
    def __init__(self, cfg: Config, backend=None):
        self.cfg = cfg
        self.backend = backend or make_backend()
        self.stop = threading.Event()
        self.status = Status()
        self.session = requests.Session()
        self.session.headers.update({"Authorization": f"Bearer {cfg.token}",
                                     "User-Agent": f"PrintRelay-Connector/{VERSION} ({sys.platform})"})
        self.session.verify = cfg.tls_verify
        self.active: dict[str, tuple[str, str]] = {}  # server job id -> (backend handle, printer)
        self.canceled: set[str] = set()
        self.lock = threading.Lock()
        self.server = cfg.server_url.rstrip("/")
        self.titles: dict[str, str] = {}
        self.discovered: list[dict] = []          # every local printer, shared or not
        self.recent: deque = deque(maxlen=40)       # jobs handled on this computer
        self.kick = threading.Event()               # wake the heartbeat now

    # ------------------------------------------------------------ helpers

    def _filter(self, printers: list[dict]) -> list[dict]:
        inc, exc = set(self.cfg.include), set(self.cfg.exclude)
        return [p for p in printers if (not inc or p["name"] in inc) and p["name"] not in exc]

    def report(self, job_id: str, state: str, message: str = "", handle: str | None = None) -> dict:
        for r in self.recent:
            if r["id"] == job_id:
                r.update(state=state, message=message, updated=time.time())
        if state in ("done", "failed", "canceled"):
            self.status.update(last_event=(state, self.titles.pop(job_id, job_id), message, time.time()))
        for attempt in range(5):
            try:
                r = self.session.post(f"{self.server}/api/connector/jobs/{job_id}/status",
                                      json={"state": state, "message": message, "cups_job_id": handle}, timeout=20)
                if r.status_code == 200:
                    return r.json()
                if r.status_code in (401, 404):
                    return {}
                log.warning("status report %s → HTTP %s", job_id, r.status_code)
            except requests.RequestException as e:
                log.warning("status report failed (%s), retrying", e)
            if self.stop.wait(2 * (attempt + 1)):
                break
        return {}

    # ------------------------------------------------------------ jobs

    def handle_job(self, job: dict) -> None:
        jid, printer = job["id"], job["printer"]
        log.info("Job %s → %s (%s)", jid, printer, job.get("filename"))
        self.titles[jid] = job.get("title") or job.get("filename") or jid
        friendly = next((p.get("description") or p["name"] for p in self.discovered if p["name"] == printer), printer)
        self.recent.appendleft({"id": jid, "title": self.titles[jid], "printer": friendly, "state": "received",
                                "message": "", "created": time.time(), "updated": time.time(),
                                "pages": None, "copies": (job.get("options") or {}).get("copies", 1)})
        self.status.update(last_job=f"{self.titles[jid]} → {printer}")
        suffix = Path(job.get("filename") or "doc").suffix[:10]
        stem = re.sub(r"[^A-Za-z0-9_.\-]", "_", Path(job.get("filename") or "document").stem)[:40]
        fd, path = tempfile.mkstemp(prefix=f"printrelay-{jid}-{stem}-", suffix=suffix)
        os.close(fd)
        try:
            try:
                with self.session.get(f"{self.server}{job['file_url']}", stream=True, timeout=120) as r:
                    r.raise_for_status()
                    with open(path, "wb") as fh:
                        for chunk in r.iter_content(1 << 16):
                            fh.write(chunk)
            except requests.RequestException as e:
                self.report(jid, "failed", f"Download failed: {e}")
                return
            try:
                handle = self.backend.submit(printer, job.get("title") or "", job.get("options") or {}, path,
                                             job.get("mime") or "application/pdf")
            except PrintError as e:
                self.report(jid, "failed", str(e))
                return
            with self.lock:
                self.active[jid] = (handle, printer)
            resp = self.report(jid, "printing", "Sent to printer", handle)

            started, last_report, last_detail = time.monotonic(), 0.0, ""
            while not self.stop.is_set():
                if resp.get("cancel_requested") or jid in self.canceled:
                    self.backend.cancel(handle, printer)
                    self.canceled.discard(jid)
                    self.report(jid, "canceled", "Canceled by user")
                    return
                state, detail = self.backend.poll(handle, printer)
                if state != "pending":
                    if jid in self.canceled:
                        state, detail = "canceled", "Canceled by user"
                        self.canceled.discard(jid)
                    self.report(jid, state, detail)
                    log.info("Job %s finished: %s", jid, state)
                    return
                if time.monotonic() - started > self.cfg.monitor_timeout_mins * 60:
                    self.report(jid, "done", "Handed to the printer; stopped watching (timeout)")
                    return
                if detail != last_detail or time.monotonic() - last_report > 20:
                    resp = self.report(jid, "printing", detail or "Printing", handle)
                    last_report, last_detail = time.monotonic(), detail
                self.stop.wait(3)
        finally:
            with self.lock:
                self.active.pop(jid, None)
            # Windows may still be reading the file for a moment after the spooler returns
            for _ in range(10):
                try:
                    os.unlink(path)
                    break
                except FileNotFoundError:
                    break
                except OSError:
                    time.sleep(1)

    # ------------------------------------------------------------ loops

    def heartbeat_loop(self) -> None:
        while not self.stop.is_set():
            ok, why = self.backend.available()
            try:
                self.discovered = self.backend.discover() if ok else []
                printers = self._filter(self.discovered)
                r = self.session.post(f"{self.server}/api/connector/hello", timeout=20, json={
                    "hostname": socket.gethostname(), "version": f"{VERSION}/{self.backend.name}",
                    "printers": printers})
                if r.status_code == 401:
                    self.status.update(connected=False, error="Server rejected this connector — enter a new setup code")
                    log.error("Server rejected the connector token — create a new setup code in Settings → Locations")
                elif r.ok:
                    data = r.json()
                    self.status.update(connected=True, location=data.get("connector", ""), last_contact=time.time(),
                                       printers=[p.get("description") or p["name"] for p in printers],
                                       error=why if not ok else "")
                    self.apply_cancels(data.get("cancel", []))
                else:
                    self.status.update(connected=False, error=f"Server error (HTTP {r.status_code})")
            except Exception as e:  # noqa: BLE001
                self.status.update(connected=False, error=f"Can't reach server: {type(e).__name__}")
                log.warning("heartbeat failed: %s", e)
            if not ok:
                log.warning("printing backend unavailable: %s", why)
            self.kick.wait(self.cfg.heartbeat_secs)
            self.kick.clear()

    def apply_cancels(self, cancels: list[dict]) -> None:
        for c in cancels:
            with self.lock:
                handle, printer = self.active.get(c["id"], (None, None))
            if handle:
                self.canceled.add(c["id"])
                try:
                    self.backend.cancel(handle, printer)
                except Exception as e:  # noqa: BLE001
                    log.warning("cancel failed: %s", e)

    def poll_loop(self, pool: ThreadPoolExecutor) -> None:
        sem = threading.Semaphore(self.cfg.max_parallel)
        backoff = 1
        while not self.stop.is_set():
            sem.acquire()
            r = None
            try:
                r = self.session.get(f"{self.server}/api/connector/jobs/next", params={"wait": 25}, timeout=40)
                if r.status_code == 204:
                    sem.release()
                    backoff = 1
                    continue
                r.raise_for_status()
                job = r.json()
                backoff = 1
                if "cancel" in job:  # server pushed cancel requests instead of a job
                    sem.release()
                    self.apply_cancels(job["cancel"])
                    continue
                if self.stop.is_set():  # reconfigured/quitting: leave it for the server to requeue
                    sem.release()
                    break

                def run_job(j=job):
                    try:
                        self.handle_job(j)
                    except Exception as e:  # noqa: BLE001
                        log.exception("job crashed")
                        self.report(j["id"], "failed", f"Connector error: {e}")
                    finally:
                        sem.release()
                pool.submit(run_job)
            except Exception as e:  # noqa: BLE001
                sem.release()
                if r is not None and getattr(r, "status_code", 0) == 401:
                    backoff = 60
                log.warning("poll failed: %s (retry in %ss)", e, backoff)
                self.stop.wait(backoff)
                backoff = min(backoff * 2, 60)

    def run(self) -> None:
        """Blocking. Call agent.stop.set() from another thread to exit."""
        log.info("PrintRelay connector %s (%s) → %s", VERSION, self.backend.name, self.server)
        threading.Thread(target=self.heartbeat_loop, daemon=True, name="heartbeat").start()
        with ThreadPoolExecutor(max_workers=self.cfg.max_parallel) as pool:
            self.poll_loop(pool)

    def shutdown(self) -> None:
        self.stop.set()
        self.kick.set()

    def is_shared(self, name: str) -> bool:
        return bool(self._filter([{"name": name}]))

    def set_shared(self, name: str, shared: bool) -> None:
        """Toggle one printer; keeps whichever list (include or exclude) the config already uses."""
        inc, exc = list(self.cfg.include), list(self.cfg.exclude)
        if inc:
            inc = [n for n in inc if n != name] + ([name] if shared else [])
            if not inc:  # an empty include list means "everything", so switch to excluding them all
                exc = [p["name"] for p in self.discovered]
        else:
            exc = [n for n in exc if n != name] + ([] if shared else [name])
        self.cfg.include, self.cfg.exclude = inc, exc
        self.kick.set()

    def start_background(self) -> threading.Thread:
        t = threading.Thread(target=self.run, daemon=True, name="agent")
        t.start()
        return t
