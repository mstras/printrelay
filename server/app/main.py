"""PrintRelay server — a self-hosted take on Google Cloud Print.

Clients (web UI, PWA share sheet, API/iOS Shortcuts) submit jobs here.
Connectors — one per location (office, home, Mom's house…) — long-poll for
work over plain HTTPS, so printers behind NAT need no inbound ports.

Multiple users (admin/member), per-location access control, job ownership,
page counting and usage reports.
"""
from __future__ import annotations

import asyncio
import csv
import hashlib
import hmac
import io
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import sqlite3
import threading
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import httpx
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse

try:
    from pypdf import PdfReader
except ImportError:  # page counting is optional
    PdfReader = None
from fastapi.staticfiles import StaticFiles

VERSION = "1.1.0"
log = logging.getLogger("printrelay")
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(message)s")

DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
FILES_DIR = DATA_DIR / "files"
PENDING_DIR = DATA_DIR / "pending"
DB_PATH = DATA_DIR / "printrelay.db"
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin").strip().lower()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")
ADMIN_RESET = os.environ.get("ADMIN_RESET", "false").lower() == "true"
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "50"))
FILE_RETENTION_HOURS = float(os.environ.get("FILE_RETENTION_HOURS", "24"))
JOB_RETENTION_DAYS = float(os.environ.get("JOB_RETENTION_DAYS", "365"))
SESSION_DAYS = float(os.environ.get("SESSION_DAYS", "30"))
GOTENBERG_URL = os.environ.get("GOTENBERG_URL", "").rstrip("/")
COOKIE_SECURE = os.environ.get("COOKIE_SECURE", "auto")  # auto|true|false
PUBLIC_URL = os.environ.get("PUBLIC_URL", "").rstrip("/")  # e.g. https://print.strasserco.com
DOWNLOADS_URL = os.environ.get("CONNECTOR_DOWNLOADS_URL",
                               "https://github.com/mstras/printrelay/releases/latest/download").rstrip("/")
CONNECTOR_OFFLINE_SECS = 90
DISPATCH_STALE_SECS = 120
MAX_ATTEMPTS = 3
PBKDF2_ITERS = 240_000

PRINTABLE = {
    "application/pdf", "application/postscript", "image/jpeg", "image/png",
    "image/gif", "image/tiff", "text/plain",
}
STATIC_DIR = Path(__file__).parent / "static"
SAFE_KEY = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
SAFE_VAL = re.compile(r"^[A-Za-z0-9_.,:\-]{1,64}$")
USERNAME_RE = re.compile(r"^[a-z0-9_.@\-]{2,64}$")

# ---------------------------------------------------------------- database

_db_lock = threading.Lock()
_db: sqlite3.Connection


def now() -> float:
    return time.time()


def _add_column(table: str, col: str, decl: str) -> None:
    cols = {r["name"] for r in _db.execute(f"PRAGMA table_info({table})")}
    if col not in cols:
        _db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def db_init() -> None:
    global _db
    for d in (DATA_DIR, FILES_DIR, PENDING_DIR):
        d.mkdir(parents=True, exist_ok=True)
    _db = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
    _db.row_factory = sqlite3.Row
    _db.execute("PRAGMA journal_mode=WAL")
    _db.execute("PRAGMA foreign_keys=ON")
    _db.executescript(
        """
        CREATE TABLE IF NOT EXISTS connectors (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE,
            created_at REAL, last_seen REAL, hostname TEXT, version TEXT
        );
        CREATE TABLE IF NOT EXISTS printers (
            id TEXT PRIMARY KEY,
            connector_id TEXT NOT NULL REFERENCES connectors(id) ON DELETE CASCADE,
            name TEXT NOT NULL, display_name TEXT, description TEXT, location TEXT,
            state TEXT, state_message TEXT, is_default INTEGER DEFAULT 0,
            options_json TEXT DEFAULT '{}', present INTEGER DEFAULT 1, hidden INTEGER DEFAULT 0,
            updated_at REAL, UNIQUE(connector_id, name)
        );
        CREATE TABLE IF NOT EXISTS tokens (
            id TEXT PRIMARY KEY, kind TEXT NOT NULL, name TEXT, token_hash TEXT NOT NULL UNIQUE,
            created_at REAL, last_used REAL, expires_at REAL
        );
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            printer_id TEXT REFERENCES printers(id) ON DELETE SET NULL,
            printer_label TEXT, title TEXT, filename TEXT, mime TEXT, size INTEGER,
            file_path TEXT, options_json TEXT DEFAULT '{}', state TEXT NOT NULL,
            message TEXT, cups_job_id TEXT, source TEXT, attempts INTEGER DEFAULT 0,
            cancel_requested INTEGER DEFAULT 0,
            created_at REAL, updated_at REAL, dispatched_at REAL
        );
        CREATE INDEX IF NOT EXISTS jobs_state ON jobs(state);
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, display_name TEXT,
            password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'member',
            active INTEGER NOT NULL DEFAULT 1, created_at REAL, last_login REAL
        );
        CREATE TABLE IF NOT EXISTS pair_codes (
            code_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at REAL, expires_at REAL, used_at REAL
        );
        CREATE TABLE IF NOT EXISTS location_access (
            connector_id TEXT NOT NULL REFERENCES connectors(id) ON DELETE CASCADE,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            PRIMARY KEY (connector_id, user_id)
        );
        """
    )
    # schema migrations for databases created by earlier builds
    _add_column("tokens", "user_id", "TEXT REFERENCES users(id) ON DELETE CASCADE")
    _add_column("connectors", "address", "TEXT")
    _add_column("connectors", "notes", "TEXT")
    _add_column("connectors", "restricted", "INTEGER DEFAULT 0")
    _add_column("jobs", "user_id", "TEXT")
    _add_column("jobs", "username", "TEXT")
    _add_column("jobs", "location_id", "TEXT")
    _add_column("jobs", "location_label", "TEXT")
    _add_column("jobs", "pages", "INTEGER")
    _db.execute("CREATE INDEX IF NOT EXISTS jobs_user ON jobs(user_id, created_at)")
    _db.execute("CREATE INDEX IF NOT EXISTS jobs_created ON jobs(created_at)")
    bootstrap_admin()


def bootstrap_admin() -> None:
    n = _db.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    existing = _db.execute("SELECT * FROM users WHERE username=?", (ADMIN_USERNAME,)).fetchone()
    if ADMIN_PASSWORD and (n == 0 or (ADMIN_RESET and existing)):
        if existing:
            _db.execute("UPDATE users SET password_hash=?, role='admin', active=1 WHERE id=?",
                        (hash_password(ADMIN_PASSWORD), existing["id"]))
            log.warning("ADMIN_RESET: reset password for %s", ADMIN_USERNAME)
        else:
            _db.execute("INSERT INTO users (id, username, display_name, password_hash, role, created_at) "
                        "VALUES (?,?,?,?, 'admin', ?)",
                        (uuid.uuid4().hex[:12], ADMIN_USERNAME, "Administrator", hash_password(ADMIN_PASSWORD), now()))
            log.info("Created admin user %r", ADMIN_USERNAME)
    elif n == 0:
        log.warning("No users yet and ADMIN_PASSWORD is not set — set it to create the first admin.")
    # Tokens from before user accounts existed: sessions are dropped; API tokens go to the first admin.
    _db.execute("DELETE FROM tokens WHERE kind='session' AND user_id IS NULL")
    admin = _db.execute("SELECT id FROM users WHERE role='admin' ORDER BY created_at LIMIT 1").fetchone()
    if admin:
        _db.execute("UPDATE tokens SET user_id=? WHERE user_id IS NULL", (admin["id"],))


def q(sql: str, args: tuple = ()) -> list[sqlite3.Row]:
    with _db_lock:
        return _db.execute(sql, args).fetchall()


def q1(sql: str, args: tuple = ()) -> Optional[sqlite3.Row]:
    rows = q(sql, args)
    return rows[0] if rows else None


def ex(sql: str, args: tuple = ()) -> int:
    with _db_lock:
        return _db.execute(sql, args).rowcount


def hash_token(tok: str) -> str:
    return hashlib.sha256(tok.encode()).hexdigest()


def setup_code(request: Request, token: str, name: str) -> str:
    """One string for native connectors: server URL + token + location name."""
    import base64
    url = PUBLIC_URL or str(request.base_url).rstrip("/")
    raw = json.dumps({"u": url, "t": token, "n": name}, separators=(",", ":")).encode()
    return "PR1:" + base64.urlsafe_b64encode(raw).decode().rstrip("=")


def hash_password(pw: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, PBKDF2_ITERS)
    return f"pbkdf2${PBKDF2_ITERS}${salt.hex()}${dk.hex()}"


def verify_password(pw: str, stored: str) -> bool:
    try:
        _, iters, salt, digest = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(iters))
        return hmac.compare_digest(dk.hex(), digest)
    except (ValueError, AttributeError):
        return False


# ---------------------------------------------------------------- notifications

_waiters: dict[str, asyncio.Event] = {}


def notify_connector(connector_id: Optional[str]) -> None:
    if connector_id and connector_id in _waiters:
        _waiters[connector_id].set()


def connector_for_printer(printer_id: Optional[str]) -> Optional[str]:
    if not printer_id:
        return None
    r = q1("SELECT connector_id FROM printers WHERE id=?", (printer_id,))
    return r["connector_id"] if r else None


# ---------------------------------------------------------------- auth

_fails: dict[str, list[float]] = {}


def _token_from_request(request: Request) -> Optional[str]:
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get("pr_session")


def require_user(request: Request) -> dict:
    tok = _token_from_request(request)
    if not tok:
        raise HTTPException(401, "Not signed in")
    row = q1("""SELECT t.id AS token_id, t.kind, t.last_used, t.expires_at, u.*
                FROM tokens t JOIN users u ON u.id = t.user_id WHERE t.token_hash=?""", (hash_token(tok),))
    if not row or (row["expires_at"] and row["expires_at"] < now()):
        raise HTTPException(401, "Invalid or expired token")
    if not row["active"]:
        raise HTTPException(403, "Account disabled")
    if not row["last_used"] or now() - row["last_used"] > 60:
        ex("UPDATE tokens SET last_used=? WHERE id=?", (now(), row["token_id"]))
    return {"id": row["id"], "username": row["username"], "display_name": row["display_name"] or row["username"],
            "role": row["role"], "is_admin": row["role"] == "admin", "kind": row["kind"], "token_id": row["token_id"]}


def require_admin(user: dict = Depends(require_user)) -> dict:
    if not user["is_admin"]:
        raise HTTPException(403, "Admins only")
    return user


def require_connector(request: Request) -> sqlite3.Row:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise HTTPException(401, "Missing connector token")
    row = q1("SELECT * FROM connectors WHERE token_hash=?", (hash_token(auth[7:].strip()),))
    if not row:
        raise HTTPException(401, "Unknown connector token")
    ex("UPDATE connectors SET last_seen=? WHERE id=?", (now(), row["id"]))
    return row


# ---------------------------------------------------------------- access control


def allowed_location_ids(user: dict) -> Optional[set[str]]:
    """None = everything (admin)."""
    if user["is_admin"]:
        return None
    rows = q("""SELECT id FROM connectors WHERE COALESCE(restricted,0)=0
                UNION SELECT connector_id FROM location_access WHERE user_id=?""", (user["id"],))
    return {r[0] for r in rows}


def can_use_printer(user: dict, printer: sqlite3.Row) -> bool:
    allowed = allowed_location_ids(user)
    if allowed is not None and printer["connector_id"] not in allowed:
        return False
    return user["is_admin"] or not printer["hidden"]


def job_for_user(job_id: str, user: dict) -> sqlite3.Row:
    j = q1("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not j or (not user["is_admin"] and j["user_id"] != user["id"]):
        raise HTTPException(404, "Job not found")
    return j


# ---------------------------------------------------------------- helpers


def connector_online(c: sqlite3.Row) -> bool:
    return bool(c["last_seen"]) and now() - c["last_seen"] < CONNECTOR_OFFLINE_SECS


def printer_dict(p: sqlite3.Row, c: sqlite3.Row) -> dict:
    online = connector_online(c) and bool(p["present"])
    return {
        "id": p["id"],
        "name": p["name"],
        "display_name": p["display_name"] or p["description"] or p["name"],
        "description": p["description"],
        "location": p["location"],
        "state": p["state"] if online else "offline",
        "state_message": p["state_message"],
        "is_default": bool(p["is_default"]),
        "online": online,
        "hidden": bool(p["hidden"]),
        "present": bool(p["present"]),
        "connector": {"id": c["id"], "name": c["name"], "address": c["address"]},
        "options": json.loads(p["options_json"] or "{}"),
    }


def job_dict(j: sqlite3.Row) -> dict:
    d = {k: j[k] for k in j.keys() if k not in ("file_path", "options_json")}
    d["options"] = json.loads(j["options_json"] or "{}")
    d["file_available"] = bool(j["file_path"]) and Path(j["file_path"]).exists()
    d["cancel_requested"] = bool(j["cancel_requested"])
    return d


def clean_options(raw: dict) -> dict:
    """Whitelist job options; everything ends up as `lp` args on the connector."""
    out: dict[str, Any] = {}
    try:
        copies = int(raw.get("copies", 1))
    except (TypeError, ValueError):
        copies = 1
    out["copies"] = max(1, min(copies, 99))
    pr = str(raw.get("page_ranges", "") or "").replace(" ", "")
    if pr:
        if not re.fullmatch(r"\d+(-\d+)?(,\d+(-\d+)?)*", pr):
            raise HTTPException(400, "Page range must look like 1-3,5")
        out["page_ranges"] = pr
    enums = {
        "sides": {"one-sided", "two-sided-long-edge", "two-sided-short-edge"},
        "color": {"color", "monochrome"},
        "orientation": {"portrait", "landscape"},
    }
    for k, allowed in enums.items():
        v = raw.get(k)
        if v:
            if v not in allowed:
                raise HTTPException(400, f"Bad value for {k}")
            out[k] = v
    if raw.get("media"):
        if not SAFE_VAL.match(str(raw["media"])):
            raise HTTPException(400, "Bad media value")
        out["media"] = str(raw["media"])
    if raw.get("fit_to_page"):
        out["fit_to_page"] = True
    adv = raw.get("advanced") or {}
    if isinstance(adv, dict):
        out["advanced"] = {
            str(k): str(v) for k, v in adv.items()
            if SAFE_KEY.match(str(k)) and SAFE_VAL.match(str(v))
        }
    return out


def count_pages(path: Path, mime: str, options: dict) -> Optional[int]:
    """Sheets-of-content estimate for usage reports: document pages × page range × copies."""
    total: Optional[int] = None
    if mime == "application/pdf" and PdfReader is not None:
        try:
            total = len(PdfReader(str(path)).pages)
        except Exception:  # noqa: BLE001
            total = None
    elif mime.startswith("image/"):
        total = 1
    if total is None:
        return None
    selected = total
    if options.get("page_ranges"):
        pages: set[int] = set()
        for part in options["page_ranges"].split(","):
            a, _, b = part.partition("-")
            lo, hi = int(a), int(b or a)
            pages.update(p for p in range(lo, hi + 1) if 1 <= p <= total)
        selected = len(pages)
    return selected * int(options.get("copies", 1))


async def convert_if_needed(path: Path, filename: str, mime: str) -> tuple[Path, str, str]:
    if mime in PRINTABLE:
        return path, filename, mime
    if not GOTENBERG_URL:
        raise HTTPException(
            415,
            f"Can't print {mime or 'this file type'} directly. Send a PDF/image/text file, "
            "or set GOTENBERG_URL to enable Office/HTML conversion.",
        )
    log.info("Converting %s (%s) via Gotenberg", filename, mime)
    async with httpx.AsyncClient(timeout=180) as client:
        with path.open("rb") as fh:
            r = await client.post(
                f"{GOTENBERG_URL}/forms/libreoffice/convert",
                files={"files": (filename, fh, mime or "application/octet-stream")},
            )
    if r.status_code != 200:
        raise HTTPException(502, f"Conversion failed ({r.status_code}): {r.text[:200]}")
    out = path.with_suffix(".pdf")
    out.write_bytes(r.content)
    if out != path:
        path.unlink(missing_ok=True)
    return out, Path(filename).stem + ".pdf", "application/pdf"


def sniff_mime(filename: str, declared: Optional[str], head: bytes) -> str:
    if head.startswith(b"%PDF"):
        return "application/pdf"
    if head.startswith(b"%!PS"):
        return "application/postscript"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG"):
        return "image/png"
    guess = mimetypes.guess_type(filename)[0]
    if declared and declared != "application/octet-stream":
        return declared
    return guess or "application/octet-stream"


async def save_upload(upload: UploadFile, dest_dir: Path) -> tuple[Path, str, str, int]:
    file_id = uuid.uuid4().hex
    filename = Path(upload.filename or "document").name[:200] or "document"
    path = dest_dir / f"{file_id}{Path(filename).suffix.lower()[:10]}"
    size, limit, head = 0, MAX_UPLOAD_MB * 1024 * 1024, b""
    with path.open("wb") as fh:
        while chunk := await upload.read(1024 * 1024):
            if not head:
                head = chunk[:16]
            size += len(chunk)
            if size > limit:
                fh.close()
                path.unlink(missing_ok=True)
                raise HTTPException(413, f"File larger than {MAX_UPLOAD_MB} MB")
            fh.write(chunk)
    if size == 0:
        path.unlink(missing_ok=True)
        raise HTTPException(400, "Empty file")
    return path, filename, sniff_mime(filename, upload.content_type, head), size


async def create_job(user: dict, printer_id: str, path: Path, filename: str, mime: str, title: str,
                     options: dict, source: str) -> dict:
    p = q1("SELECT * FROM printers WHERE id=?", (printer_id,))
    if not p or not can_use_printer(user, p):
        path.unlink(missing_ok=True)
        raise HTTPException(404, "Printer not found")
    c = q1("SELECT * FROM connectors WHERE id=?", (p["connector_id"],))
    try:
        path, filename, mime = await convert_if_needed(path, filename, mime)
    except HTTPException:
        path.unlink(missing_ok=True)
        raise
    final = FILES_DIR / path.name
    if path.parent != FILES_DIR:
        shutil.move(str(path), final)
    pages = await asyncio.to_thread(count_pages, final, mime, options)
    job_id = uuid.uuid4().hex[:12]
    t = now()
    ex(
        """INSERT INTO jobs (id, printer_id, printer_label, title, filename, mime, size, file_path,
           options_json, state, source, created_at, updated_at, user_id, username, location_id,
           location_label, pages)
           VALUES (?,?,?,?,?,?,?,?,?,'queued',?,?,?,?,?,?,?,?)""",
        (job_id, printer_id, p["display_name"] or p["description"] or p["name"], title or filename,
         filename, mime, final.stat().st_size, str(final), json.dumps(options), source, t, t,
         user["id"], user["username"], c["id"], c["name"], pages),
    )
    notify_connector(p["connector_id"])
    log.info("Job %s queued by %s for %s @ %s (%s)", job_id, user["username"], p["name"], c["name"], filename)
    return job_dict(q1("SELECT * FROM jobs WHERE id=?", (job_id,)))


def visible_printers(user: dict, include_hidden: bool = False) -> list[dict]:
    allowed = allowed_location_ids(user)
    conns = {c["id"]: c for c in q("SELECT * FROM connectors")}
    out = []
    for p in q("SELECT * FROM printers ORDER BY display_name, name"):
        if allowed is not None and p["connector_id"] not in allowed:
            continue
        if (p["hidden"] or not p["present"]) and not (include_hidden and user["is_admin"]):
            continue
        out.append(printer_dict(p, conns[p["connector_id"]]))
    return out


def default_printer_id(user: dict) -> Optional[str]:
    candidates = [p for p in visible_printers(user) if p["online"]] or visible_printers(user)
    ids = {p["id"] for p in candidates}
    for key in (f"default_printer:{user['id']}", "default_printer"):
        r = q1("SELECT value FROM settings WHERE key=?", (key,))
        if r and r["value"] in ids:
            return r["value"]
    for p in candidates:
        if p["is_default"]:
            return p["id"]
    return candidates[0]["id"] if candidates else None


# ---------------------------------------------------------------- housekeeping


def housekeeping_once() -> None:
    t = now()
    # Requeue jobs a connector fetched but never confirmed (crash/restart mid-handoff)
    for j in q("SELECT * FROM jobs WHERE state='dispatched' AND dispatched_at < ?", (t - DISPATCH_STALE_SECS,)):
        if j["attempts"] >= MAX_ATTEMPTS:
            ex("UPDATE jobs SET state='failed', message=?, updated_at=? WHERE id=?",
               ("Connector never confirmed the job", t, j["id"]))
        else:
            ex("UPDATE jobs SET state='queued', updated_at=? WHERE id=?", (t, j["id"]))
            notify_connector(connector_for_printer(j["printer_id"]))
    # Drop file payloads of finished jobs after retention (records stay for reporting)
    cutoff = t - FILE_RETENTION_HOURS * 3600
    for j in q("SELECT id, file_path FROM jobs WHERE state IN ('done','failed','canceled') "
               "AND updated_at < ? AND file_path IS NOT NULL", (cutoff,)):
        Path(j["file_path"]).unlink(missing_ok=True)
        ex("UPDATE jobs SET file_path=NULL WHERE id=?", (j["id"],))
    for j in q("SELECT id, file_path FROM jobs WHERE updated_at < ? AND state IN ('done','failed','canceled')",
               (t - JOB_RETENTION_DAYS * 86400,)):
        if j["file_path"]:
            Path(j["file_path"]).unlink(missing_ok=True)
        ex("DELETE FROM jobs WHERE id=?", (j["id"],))
    for f in PENDING_DIR.iterdir():
        if f.stat().st_mtime < t - 3600:
            f.unlink(missing_ok=True)
    ex("DELETE FROM tokens WHERE expires_at IS NOT NULL AND expires_at < ?", (t,))
    ex("DELETE FROM pair_codes WHERE expires_at < ?", (t - 3600,))
    for ip in [k for k, v in _fails.items() if not v or v[-1] < t - 900]:
        _fails.pop(ip, None)


async def housekeeping_loop() -> None:
    while True:
        try:
            housekeeping_once()
        except Exception:  # noqa: BLE001
            log.exception("housekeeping failed")
        await asyncio.sleep(30)


@asynccontextmanager
async def lifespan(_: FastAPI):
    db_init()
    task = asyncio.create_task(housekeeping_loop())
    yield
    task.cancel()


app = FastAPI(title="PrintRelay", version=VERSION, lifespan=lifespan, docs_url="/api/docs", redoc_url=None)

# ---------------------------------------------------------------- auth endpoints


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "?"


@app.post("/api/login")
async def login(request: Request, response: Response):
    body = await request.json() if request.headers.get("content-type", "").startswith("application/json") \
        else dict(await request.form())
    username = str(body.get("username") or ADMIN_USERNAME).strip().lower()
    pw = str(body.get("password", ""))
    ip = _client_ip(request)
    recent = [t for t in _fails.get(ip, []) if t > now() - 600]
    if len(recent) >= 8:
        raise HTTPException(429, "Too many attempts — wait a few minutes")
    u = q1("SELECT * FROM users WHERE username=?", (username,))
    if not u or not u["active"] or not verify_password(pw, u["password_hash"]):
        _fails[ip] = recent + [now()]
        await asyncio.sleep(1.0)
        raise HTTPException(401, "Wrong username or password")
    _fails.pop(ip, None)
    tok = secrets.token_urlsafe(32)
    ex("INSERT INTO tokens (id, kind, name, token_hash, created_at, expires_at, user_id) VALUES (?,?,?,?,?,?,?)",
       (uuid.uuid4().hex, "session", request.headers.get("user-agent", "")[:120], hash_token(tok), now(),
        now() + SESSION_DAYS * 86400, u["id"]))
    ex("UPDATE users SET last_login=? WHERE id=?", (now(), u["id"]))
    secure = request.url.scheme == "https" if COOKIE_SECURE == "auto" else COOKIE_SECURE == "true"
    response.set_cookie("pr_session", tok, max_age=int(SESSION_DAYS * 86400), httponly=True,
                        samesite="lax", secure=secure)
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    tok = request.cookies.get("pr_session")
    if tok:
        ex("DELETE FROM tokens WHERE token_hash=?", (hash_token(tok),))
    response.delete_cookie("pr_session")
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(require_user)):
    out = {k: user[k] for k in ("id", "username", "display_name", "role", "is_admin", "kind")}
    out["downloads_url"] = DOWNLOADS_URL
    out["server_version"] = VERSION
    return out


@app.post("/api/me/password")
async def change_password(request: Request, user=Depends(require_user)):
    body = await request.json()
    u = q1("SELECT * FROM users WHERE id=?", (user["id"],))
    if not verify_password(str(body.get("current", "")), u["password_hash"]):
        raise HTTPException(400, "Current password is wrong")
    new = str(body.get("new", ""))
    if len(new) < 8:
        raise HTTPException(400, "Use at least 8 characters")
    ex("UPDATE users SET password_hash=? WHERE id=?", (hash_password(new), user["id"]))
    # sign out other sessions
    ex("DELETE FROM tokens WHERE user_id=? AND kind='session' AND id<>?", (user["id"], user["token_id"]))
    return {"ok": True}


@app.post("/api/me/default-printer")
async def my_default_printer(request: Request, user=Depends(require_user)):
    pid = (await request.json()).get("printer_id")
    p = q1("SELECT * FROM printers WHERE id=?", (pid,))
    if not p or not can_use_printer(user, p):
        raise HTTPException(404)
    ex("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (f"default_printer:{user['id']}", pid))
    return {"ok": True}


# ---------------------------------------------------------------- users (admin)


def user_dict(u: sqlite3.Row) -> dict:
    locs = [r[0] for r in q("SELECT connector_id FROM location_access WHERE user_id=?", (u["id"],))]
    return {"id": u["id"], "username": u["username"], "display_name": u["display_name"] or u["username"],
            "role": u["role"], "active": bool(u["active"]), "created_at": u["created_at"],
            "last_login": u["last_login"], "locations": locs}


@app.get("/api/users")
def list_users(_=Depends(require_admin)):
    return [user_dict(u) for u in q("SELECT * FROM users ORDER BY role, username")]


@app.post("/api/users")
async def add_user(request: Request, _=Depends(require_admin)):
    b = await request.json()
    username = str(b.get("username", "")).strip().lower()
    if not USERNAME_RE.match(username):
        raise HTTPException(400, "Username: 2–64 chars, letters/numbers/._-@")
    if q1("SELECT 1 FROM users WHERE username=?", (username,)):
        raise HTTPException(409, "Username already exists")
    pw = str(b.get("password") or "")
    generated = None
    if not pw:
        pw = generated = secrets.token_urlsafe(9)
    if len(pw) < 8:
        raise HTTPException(400, "Password needs at least 8 characters")
    role = "admin" if b.get("role") == "admin" else "member"
    uid = uuid.uuid4().hex[:12]
    ex("INSERT INTO users (id, username, display_name, password_hash, role, created_at) VALUES (?,?,?,?,?,?)",
       (uid, username, (b.get("display_name") or "").strip()[:80] or None, hash_password(pw), role, now()))
    for cid in b.get("locations") or []:
        ex("INSERT OR IGNORE INTO location_access (connector_id, user_id) SELECT id, ? FROM connectors WHERE id=?",
           (uid, cid))
    out = user_dict(q1("SELECT * FROM users WHERE id=?", (uid,)))
    out["generated_password"] = generated
    return out


@app.patch("/api/users/{uid}")
async def update_user(uid: str, request: Request, admin=Depends(require_admin)):
    b = await request.json()
    u = q1("SELECT * FROM users WHERE id=?", (uid,))
    if not u:
        raise HTTPException(404)
    admins_left = q1("SELECT COUNT(*) n FROM users WHERE role='admin' AND active=1 AND id<>?", (uid,))["n"]
    if uid == admin["id"] or admins_left == 0:
        if b.get("role") == "member" or b.get("active") is False:
            raise HTTPException(400, "Can't demote or disable the last/your own admin account")
    if "display_name" in b:
        ex("UPDATE users SET display_name=? WHERE id=?", ((b["display_name"] or "").strip()[:80] or None, uid))
    if b.get("role") in ("admin", "member"):
        ex("UPDATE users SET role=? WHERE id=?", (b["role"], uid))
    if "active" in b:
        ex("UPDATE users SET active=? WHERE id=?", (1 if b["active"] else 0, uid))
        if not b["active"]:
            ex("DELETE FROM tokens WHERE user_id=? AND kind='session'", (uid,))
    generated = None
    if b.get("reset_password"):
        pw = str(b.get("password") or "") or secrets.token_urlsafe(9)
        if len(pw) < 8:
            raise HTTPException(400, "Password needs at least 8 characters")
        generated = pw if not b.get("password") else None
        ex("UPDATE users SET password_hash=? WHERE id=?", (hash_password(pw), uid))
        ex("DELETE FROM tokens WHERE user_id=? AND kind='session'", (uid,))
    if "locations" in b:
        ex("DELETE FROM location_access WHERE user_id=?", (uid,))
        for cid in b["locations"] or []:
            ex("INSERT OR IGNORE INTO location_access (connector_id, user_id) SELECT id, ? FROM connectors "
               "WHERE id=?", (uid, cid))
    out = user_dict(q1("SELECT * FROM users WHERE id=?", (uid,)))
    out["generated_password"] = generated
    return out


@app.delete("/api/users/{uid}")
def delete_user(uid: str, admin=Depends(require_admin)):
    if uid == admin["id"]:
        raise HTTPException(400, "You can't delete yourself")
    ex("DELETE FROM tokens WHERE user_id=?", (uid,))
    ex("DELETE FROM users WHERE id=?", (uid,))  # their jobs stay for reporting (username kept on the job)
    return {"ok": True}


# ---------------------------------------------------------------- printers


@app.get("/api/printers")
def list_printers(include_hidden: bool = False, user=Depends(require_user)):
    out = visible_printers(user, include_hidden)
    dflt = default_printer_id(user)
    for d in out:
        d["is_default"] = d["id"] == dflt
    out.sort(key=lambda d: (d["connector"]["name"].lower(), not d["is_default"], d["display_name"].lower()))
    return out


@app.patch("/api/printers/{printer_id}")
async def update_printer(printer_id: str, request: Request, _=Depends(require_admin)):
    body = await request.json()
    if not q1("SELECT 1 FROM printers WHERE id=?", (printer_id,)):
        raise HTTPException(404)
    if "display_name" in body:
        ex("UPDATE printers SET display_name=? WHERE id=?",
           ((body["display_name"] or "").strip()[:80] or None, printer_id))
    if "hidden" in body:
        ex("UPDATE printers SET hidden=? WHERE id=?", (1 if body["hidden"] else 0, printer_id))
    if body.get("make_default"):
        ex("INSERT OR REPLACE INTO settings (key, value) VALUES ('default_printer', ?)", (printer_id,))
    return {"ok": True}


@app.delete("/api/printers/{printer_id}")
def delete_printer(printer_id: str, _=Depends(require_admin)):
    ex("DELETE FROM printers WHERE id=?", (printer_id,))
    return {"ok": True}


# ---------------------------------------------------------------- jobs


@app.post("/api/jobs")
async def submit_job(
    request: Request,
    file: Optional[UploadFile] = File(None),
    pending_id: Optional[str] = Form(None),
    printer_id: Optional[str] = Form(None),
    printer: Optional[str] = Form(None),  # friendly: CUPS name or display name
    location: Optional[str] = Form(None),  # narrows `printer` lookup, e.g. "Office"
    title: Optional[str] = Form(None),
    options: Optional[str] = Form(None),  # JSON
    copies: Optional[int] = Form(None),
    sides: Optional[str] = Form(None),
    color: Optional[str] = Form(None),
    page_ranges: Optional[str] = Form(None),
    user=Depends(require_user),
):
    """Submit a print job. Multipart form: `file` (or `pending_id` from the share sheet),
    `printer_id`, or `printer` (name) optionally with `location`, defaulting to your default
    printer; and either an `options` JSON blob or the simple fields copies/sides/color/page_ranges."""
    if (printer or location) and not printer_id:
        cands = visible_printers(user)
        if location:
            cands = [p for p in cands if p["connector"]["name"].lower() == location.lower()]
        if printer:
            pl = printer.lower()
            cands = [p for p in cands if pl in (p["name"].lower(), p["display_name"].lower(),
                                                (p["description"] or "").lower())]
        cands.sort(key=lambda p: not p["online"])
        if not cands:
            raise HTTPException(404, f"No printer matching {printer or ''} {('@ ' + location) if location else ''}".strip())
        printer_id = cands[0]["id"]
    printer_id = printer_id or default_printer_id(user)
    if not printer_id:
        raise HTTPException(400, "No printers available to you")

    raw: dict = {}
    if options:
        try:
            raw = json.loads(options)
        except json.JSONDecodeError:
            raise HTTPException(400, "options must be JSON")
    for k, v in (("copies", copies), ("sides", sides), ("color", color), ("page_ranges", page_ranges)):
        if v not in (None, ""):
            raw[k] = v
    opts = clean_options(raw)

    if file is not None and file.filename:
        path, filename, mime, _size = await save_upload(file, FILES_DIR)
        source = "web" if user["kind"] == "session" else "api"
    elif pending_id:
        if not re.fullmatch(r"[a-f0-9]{32}", pending_id):
            raise HTTPException(400, "Bad pending id")
        meta_path = PENDING_DIR / f"{pending_id}.json"
        if not meta_path.exists():
            raise HTTPException(404, "Shared file expired — share it again")
        meta = json.loads(meta_path.read_text())
        if meta.get("user_id") != user["id"]:
            raise HTTPException(404, "Shared file expired — share it again")
        path, filename, mime = Path(meta["path"]), meta["filename"], meta["mime"]
        meta_path.unlink(missing_ok=True)
        source = "share"
    else:
        raise HTTPException(400, "Attach a file")
    return await create_job(user, printer_id, path, filename, mime, title or filename, opts, source)


@app.get("/api/jobs")
def list_jobs(limit: int = 50, scope: str = "mine", user_id: Optional[str] = None,
              location_id: Optional[str] = None, user=Depends(require_user)):
    where, args = [], []
    if not user["is_admin"] or scope == "mine":
        where.append("user_id=?")
        args.append(user["id"])
    elif user_id:
        where.append("user_id=?")
        args.append(user_id)
    if location_id:
        where.append("location_id=?")
        args.append(location_id)
    sql = "SELECT * FROM jobs" + (" WHERE " + " AND ".join(where) if where else "") + \
          " ORDER BY created_at DESC LIMIT ?"
    return [job_dict(j) for j in q(sql, (*args, min(limit, 500)))]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, user=Depends(require_user)):
    return job_dict(job_for_user(job_id, user))


@app.get("/api/jobs/{job_id}/file")
def job_file_user(job_id: str, user=Depends(require_user)):
    j = job_for_user(job_id, user)
    if not j["file_path"] or not Path(j["file_path"]).exists():
        raise HTTPException(404, "File no longer kept")
    return FileResponse(j["file_path"], media_type=j["mime"], filename=j["filename"])


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str, user=Depends(require_user)):
    j = job_for_user(job_id, user)
    if j["state"] == "queued":
        ex("UPDATE jobs SET state='canceled', message=?, updated_at=? WHERE id=?",
           ("Canceled before sending" + ("" if j["user_id"] == user["id"] else f" by {user['username']}"),
            now(), job_id))
    elif j["state"] in ("dispatched", "printing"):
        ex("UPDATE jobs SET cancel_requested=1, updated_at=? WHERE id=?", (now(), job_id))
        notify_connector(connector_for_printer(j["printer_id"]))
    return job_dict(q1("SELECT * FROM jobs WHERE id=?", (job_id,)))


@app.post("/api/jobs/{job_id}/reprint")
async def reprint_job(job_id: str, request: Request, user=Depends(require_user)):
    j = job_for_user(job_id, user)
    if not j["file_path"] or not Path(j["file_path"]).exists():
        raise HTTPException(404, "File no longer kept")
    body = {}
    if request.headers.get("content-type", "").startswith("application/json"):
        body = await request.json()
    printer_id = body.get("printer_id") or j["printer_id"]
    if not printer_id:
        raise HTTPException(400, "Original printer is gone; pick another")
    src = Path(j["file_path"])
    copy = FILES_DIR / f"{uuid.uuid4().hex}{src.suffix}"
    shutil.copyfile(src, copy)
    return await create_job(user, printer_id, copy, j["filename"], j["mime"], j["title"],
                            json.loads(j["options_json"] or "{}"), "reprint")


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str, user=Depends(require_user)):
    j = job_for_user(job_id, user)
    if j["state"] in ("queued", "dispatched", "printing"):
        raise HTTPException(409, "Cancel the job first")
    if j["file_path"]:
        Path(j["file_path"]).unlink(missing_ok=True)
    ex("DELETE FROM jobs WHERE id=?", (job_id,))
    return {"ok": True}


# ---------------------------------------------------------------- usage reports (admin)


def _range(start: Optional[str], end: Optional[str]) -> tuple[float, float]:
    def parse(s: str) -> float:
        return datetime.fromisoformat(s).timestamp()
    if start:
        a = parse(start)
    else:
        d = datetime.now()
        a = datetime(d.year, d.month, 1).timestamp()
    b = parse(end) + 86400 if end else now() + 1
    return a, b


@app.get("/api/usage")
def usage(start: Optional[str] = None, end: Optional[str] = None, group: str = "user",
          _=Depends(require_admin)):
    """Totals by user | location | printer between start and end (YYYY-MM-DD, end inclusive)."""
    col = {"user": "COALESCE(username,'(unknown)')", "location": "COALESCE(location_label,'(unknown)')",
           "printer": "COALESCE(location_label,'?') || ' / ' || COALESCE(printer_label,'?')"}.get(group)
    if not col:
        raise HTTPException(400, "group must be user, location or printer")
    a, b = _range(start, end)
    rows = q(f"""SELECT {col} AS k, COUNT(*) AS jobs,
                 SUM(CASE WHEN state='done' THEN COALESCE(pages,0) ELSE 0 END) AS pages,
                 SUM(state='done') AS done, SUM(state='failed') AS failed, SUM(state='canceled') AS canceled,
                 SUM(CASE WHEN state='done' AND pages IS NULL THEN 1 ELSE 0 END) AS uncounted
                 FROM jobs WHERE created_at >= ? AND created_at < ? GROUP BY k ORDER BY pages DESC, jobs DESC""",
             (a, b))
    return {"start": a, "end": b, "group": group, "rows": [dict(r) for r in rows]}


@app.get("/api/usage.csv")
def usage_csv(start: Optional[str] = None, end: Optional[str] = None, _=Depends(require_admin)):
    a, b = _range(start, end)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "user", "location", "printer", "title", "pages", "copies", "duplex", "color", "state",
                "source", "job_id"])
    for j in q("SELECT * FROM jobs WHERE created_at >= ? AND created_at < ? ORDER BY created_at", (a, b)):
        o = json.loads(j["options_json"] or "{}")
        w.writerow([datetime.fromtimestamp(j["created_at"]).isoformat(timespec="seconds"), j["username"] or "",
                    j["location_label"] or "", j["printer_label"] or "", j["title"] or "",
                    j["pages"] if j["pages"] is not None else "", o.get("copies", 1), o.get("sides", ""),
                    o.get("color", ""), j["state"], j["source"] or "", j["id"]])
    name = f"printrelay-usage-{datetime.fromtimestamp(a):%Y%m%d}-{datetime.fromtimestamp(b - 1):%Y%m%d}.csv"
    return Response(buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------------------------------------------------------------- share sheet (PWA share_target)


@app.post("/share")
async def share_target(request: Request, file: Optional[UploadFile] = File(None)):
    try:
        user = require_user(request)
    except HTTPException:
        return RedirectResponse("/?login=1&shared=lost", status_code=303)
    if file is None or not file.filename:
        return RedirectResponse("/?shared=empty", status_code=303)
    path, filename, mime, size = await save_upload(file, PENDING_DIR)
    pid = uuid.uuid4().hex
    (PENDING_DIR / f"{pid}.json").write_text(json.dumps(
        {"path": str(path), "filename": filename, "mime": mime, "size": size, "user_id": user["id"]}))
    return RedirectResponse(f"/?pending={pid}", status_code=303)


@app.get("/api/pending/{pid}")
def pending_info(pid: str, user=Depends(require_user)):
    if not re.fullmatch(r"[a-f0-9]{32}", pid):
        raise HTTPException(400)
    p = PENDING_DIR / f"{pid}.json"
    if not p.exists():
        raise HTTPException(404)
    m = json.loads(p.read_text())
    if m.get("user_id") != user["id"]:
        raise HTTPException(404)
    return {"filename": m["filename"], "mime": m["mime"], "size": m["size"]}


# ---------------------------------------------------------------- locations (= connectors, admin)


def location_dict(c: sqlite3.Row) -> dict:
    n = q1("SELECT COUNT(*) n FROM printers WHERE connector_id=? AND present=1", (c["id"],))["n"]
    users = [r[0] for r in q("SELECT user_id FROM location_access WHERE connector_id=?", (c["id"],))]
    return {"id": c["id"], "name": c["name"], "address": c["address"], "notes": c["notes"],
            "restricted": bool(c["restricted"]), "users": users, "hostname": c["hostname"],
            "version": c["version"], "last_seen": c["last_seen"], "online": connector_online(c), "printers": n,
            "created_at": c["created_at"]}


@app.get("/api/locations")
@app.get("/api/connectors", include_in_schema=False)
def list_locations(user=Depends(require_user)):
    allowed = allowed_location_ids(user)
    out = []
    for c in q("SELECT * FROM connectors ORDER BY name"):
        if allowed is not None and c["id"] not in allowed:
            continue
        d = location_dict(c)
        if not user["is_admin"]:
            d = {k: d[k] for k in ("id", "name", "address", "online", "printers")}
        out.append(d)
    return out


@app.post("/api/locations")
@app.post("/api/connectors", include_in_schema=False)
async def add_location(request: Request, _=Depends(require_admin)):
    body = await request.json()
    name = (body.get("name") or "").strip()[:60] or "Location"
    tok = "prc_" + secrets.token_urlsafe(32)
    cid = uuid.uuid4().hex[:12]
    ex("INSERT INTO connectors (id, name, token_hash, created_at, address, restricted) VALUES (?,?,?,?,?,?)",
       (cid, name, hash_token(tok), now(), (body.get("address") or "").strip()[:200] or None,
        1 if body.get("restricted") else 0))
    for uid in body.get("users") or []:
        ex("INSERT OR IGNORE INTO location_access (connector_id, user_id) SELECT ?, id FROM users WHERE id=?",
           (cid, uid))
    d = location_dict(q1("SELECT * FROM connectors WHERE id=?", (cid,)))
    d["token"] = tok
    d["setup_code"] = setup_code(request, tok, name)
    return d


@app.patch("/api/locations/{cid}")
async def update_location(cid: str, request: Request, _=Depends(require_admin)):
    b = await request.json()
    if not q1("SELECT 1 FROM connectors WHERE id=?", (cid,)):
        raise HTTPException(404)
    if "name" in b and (b["name"] or "").strip():
        ex("UPDATE connectors SET name=? WHERE id=?", (b["name"].strip()[:60], cid))
    for k in ("address", "notes"):
        if k in b:
            ex(f"UPDATE connectors SET {k}=? WHERE id=?", ((b[k] or "").strip()[:200] or None, cid))
    if "restricted" in b:
        ex("UPDATE connectors SET restricted=? WHERE id=?", (1 if b["restricted"] else 0, cid))
    if "users" in b:
        ex("DELETE FROM location_access WHERE connector_id=?", (cid,))
        for uid in b["users"] or []:
            ex("INSERT OR IGNORE INTO location_access (connector_id, user_id) SELECT ?, id FROM users WHERE id=?",
               (cid, uid))
    out = location_dict(q1("SELECT * FROM connectors WHERE id=?", (cid,)))
    if b.get("rotate_token"):
        tok = "prc_" + secrets.token_urlsafe(32)
        ex("UPDATE connectors SET token_hash=? WHERE id=?", (hash_token(tok), cid))
        out["token"] = tok
        out["setup_code"] = setup_code(request, tok, out["name"])
    return out


@app.delete("/api/locations/{cid}")
@app.delete("/api/connectors/{cid}", include_in_schema=False)
def delete_location(cid: str, _=Depends(require_admin)):
    ex("DELETE FROM connectors WHERE id=?", (cid,))
    return {"ok": True}


# ---------------------------------------------------------------- API tokens (per user)


@app.get("/api/tokens")
def list_tokens(scope: str = "mine", user=Depends(require_user)):
    if user["is_admin"] and scope == "all":
        rows = q("""SELECT t.*, u.username FROM tokens t LEFT JOIN users u ON u.id=t.user_id
                    WHERE t.kind='api' ORDER BY t.created_at DESC""")
    else:
        rows = q("""SELECT t.*, u.username FROM tokens t LEFT JOIN users u ON u.id=t.user_id
                    WHERE t.kind='api' AND t.user_id=? ORDER BY t.created_at DESC""", (user["id"],))
    return [{"id": t["id"], "name": t["name"], "username": t["username"], "created_at": t["created_at"],
             "last_used": t["last_used"]} for t in rows]


# ---------------------------------------------------------------- phones & tablets
# Apps sign in once and keep an API token (named after the device, revocable in Settings → API tokens).
# Two ways in: username + password, or a short-lived pairing code shown as a QR code in the web app.

PAIR_TTL = 600
PAIR_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I


def _device_token(user_id: str, device: str, platform: str) -> dict:
    tok = "pra_" + secrets.token_urlsafe(32)
    tid = uuid.uuid4().hex[:12]
    label = {"ios": "iPhone app", "android": "Android app"}.get(platform, "App")
    name = f"{label} · {(device or '').strip()[:40] or 'device'}"
    ex("INSERT INTO tokens (id, kind, name, token_hash, created_at, user_id) VALUES (?,?,?,?,?,?)",
       (tid, "api", name, hash_token(tok), now(), user_id))
    u = q1("SELECT * FROM users WHERE id=?", (user_id,))
    return {"token": tok, "token_id": tid, "server_version": VERSION,
            "user": {"id": u["id"], "username": u["username"], "display_name": u["display_name"] or u["username"],
                     "role": u["role"], "is_admin": u["role"] == "admin"}}


def _throttle(request: Request) -> list[float]:
    ip = _client_ip(request)
    recent = [t for t in _fails.get(ip, []) if t > now() - 600]
    if len(recent) >= 8:
        raise HTTPException(429, "Too many attempts — wait a few minutes")
    return recent


@app.post("/api/auth/token")
async def auth_token(request: Request):
    """Sign in from an app: {username, password, device, platform} → long-lived API token."""
    b = await request.json()
    recent = _throttle(request)
    u = q1("SELECT * FROM users WHERE username=?", (str(b.get("username", "")).strip().lower(),))
    if not u or not u["active"] or not verify_password(str(b.get("password", "")), u["password_hash"]):
        _fails[_client_ip(request)] = recent + [now()]
        await asyncio.sleep(1.0)
        raise HTTPException(401, "Wrong username or password")
    ex("UPDATE users SET last_login=? WHERE id=?", (now(), u["id"]))
    return _device_token(u["id"], str(b.get("device", "")), str(b.get("platform", "")))


@app.post("/api/pair")
def create_pair_code(request: Request, user=Depends(require_user)):
    """Web app → 'Connect a phone': a one-time code (10 minutes) plus a printrelay:// link for the QR code."""
    code = "".join(secrets.choice(PAIR_ALPHABET) for _ in range(8))
    ex("INSERT INTO pair_codes (code_hash, user_id, created_at, expires_at) VALUES (?,?,?,?)",
       (hash_token(code), user["id"], now(), now() + PAIR_TTL))
    server = PUBLIC_URL or str(request.base_url).rstrip("/")
    from urllib.parse import urlencode
    return {"code": f"{code[:4]}-{code[4:]}", "expires_at": now() + PAIR_TTL, "server": server,
            "link": "printrelay://pair?" + urlencode({"server": server, "code": code}),
            "downloads": {"ios": os.environ.get("IOS_APP_URL", ""), "android": f"{DOWNLOADS_URL}/PrintRelay-Android.apk"}}


@app.post("/api/auth/pair")
async def auth_pair(request: Request):
    """App exchanges a pairing code for a token: {code, device, platform}."""
    b = await request.json()
    recent = _throttle(request)
    code = re.sub(r"[^A-Z0-9]", "", str(b.get("code", "")).upper())
    with _db_lock:
        row = _db.execute("SELECT * FROM pair_codes WHERE code_hash=?", (hash_token(code),)).fetchone()
        valid = row and not row["used_at"] and row["expires_at"] > now()
        if valid:
            _db.execute("UPDATE pair_codes SET used_at=? WHERE code_hash=?", (now(), row["code_hash"]))
    if not valid:
        _fails[_client_ip(request)] = recent + [now()]
        await asyncio.sleep(1.0)
        raise HTTPException(401, "That code is wrong or expired — make a new one in Settings")
    u = q1("SELECT * FROM users WHERE id=?", (row["user_id"],))
    if not u or not u["active"]:
        raise HTTPException(403, "Account disabled")
    return _device_token(u["id"], str(b.get("device", "")), str(b.get("platform", "")))


@app.delete("/api/auth/token")
def auth_token_revoke(user=Depends(require_user)):
    """Sign out from an app: revokes the token used for this request."""
    if user["kind"] == "api":
        ex("DELETE FROM tokens WHERE id=?", (user["token_id"],))
    return {"ok": True}


@app.post("/api/tokens")
async def add_token(request: Request, user=Depends(require_user)):
    body = await request.json()
    tok = "pra_" + secrets.token_urlsafe(32)
    tid = uuid.uuid4().hex[:12]
    ex("INSERT INTO tokens (id, kind, name, token_hash, created_at, user_id) VALUES (?,?,?,?,?,?)",
       (tid, "api", (body.get("name") or "API token").strip()[:60], hash_token(tok), now(), user["id"]))
    return {"id": tid, "token": tok}


@app.delete("/api/tokens/{tid}")
def delete_token(tid: str, user=Depends(require_user)):
    if user["is_admin"]:
        ex("DELETE FROM tokens WHERE id=? AND kind='api'", (tid,))
    else:
        ex("DELETE FROM tokens WHERE id=? AND kind='api' AND user_id=?", (tid, user["id"]))
    return {"ok": True}


# ---------------------------------------------------------------- connector protocol


@app.post("/api/connector/hello")
async def connector_hello(request: Request, conn=Depends(require_connector)):
    """Heartbeat + printer inventory. Called on start and every ~30s."""
    body = await request.json()
    t = now()
    ex("UPDATE connectors SET hostname=?, version=? WHERE id=?",
       (str(body.get("hostname", ""))[:120], str(body.get("version", ""))[:20], conn["id"]))
    seen = []
    for p in body.get("printers", [])[:200]:
        name = str(p.get("name", ""))[:128]
        if not name:
            continue
        seen.append(name)
        existing = q1("SELECT id FROM printers WHERE connector_id=? AND name=?", (conn["id"], name))
        vals = (str(p.get("description") or "")[:200], str(p.get("location") or "")[:200],
                str(p.get("state") or "idle")[:20], str(p.get("state_message") or "")[:300],
                1 if p.get("is_default") else 0, json.dumps(p.get("options") or {})[:200000], t)
        if existing:
            ex("""UPDATE printers SET description=?, location=?, state=?, state_message=?, is_default=?,
                  options_json=?, updated_at=?, present=1 WHERE id=?""", vals + (existing["id"],))
        else:
            ex("""INSERT INTO printers (description, location, state, state_message, is_default, options_json,
                  updated_at, id, connector_id, name) VALUES (?,?,?,?,?,?,?,?,?,?)""",
               vals + (uuid.uuid4().hex[:12], conn["id"], name))
    if seen:
        ex(f"UPDATE printers SET present=0 WHERE connector_id=? AND name NOT IN ({','.join('?' * len(seen))})",
           (conn["id"], *seen))
    else:
        ex("UPDATE printers SET present=0 WHERE connector_id=?", (conn["id"],))
    cancels = [{"id": j["id"], "cups_job_id": j["cups_job_id"]} for j in q(
        """SELECT j.id, j.cups_job_id FROM jobs j JOIN printers p ON p.id=j.printer_id
           WHERE p.connector_id=? AND j.cancel_requested=1 AND j.state IN ('dispatched','printing')""",
        (conn["id"],))]
    return {"ok": True, "connector": conn["name"], "cancel": cancels}


def _claim_job(connector_id: str) -> Optional[sqlite3.Row]:
    with _db_lock:
        r = _db.execute(
            """SELECT j.* , p.name AS printer_name FROM jobs j JOIN printers p ON p.id=j.printer_id
               WHERE p.connector_id=? AND j.state='queued' ORDER BY j.created_at LIMIT 1""",
            (connector_id,)).fetchone()
        if r:
            _db.execute("UPDATE jobs SET state='dispatched', dispatched_at=?, updated_at=?, attempts=attempts+1 "
                        "WHERE id=?", (now(), now(), r["id"]))
        return r


_cancel_sent: dict[str, float] = {}


def _pending_cancels(conn: sqlite3.Row) -> list[dict]:
    """Cancel requests are pushed down the long-poll (the heartbeat also carries them as a fallback)."""
    out = []
    for j in q("""SELECT j.id, j.cups_job_id FROM jobs j JOIN printers p ON p.id=j.printer_id
                  WHERE p.connector_id=? AND j.cancel_requested=1 AND j.state IN ('dispatched','printing')""",
               (conn["id"],)):
        if now() - _cancel_sent.get(j["id"], 0) > 20:
            _cancel_sent[j["id"]] = now()
            out.append({"id": j["id"], "cups_job_id": j["cups_job_id"]})
    return out


@app.get("/api/connector/jobs/next")
async def connector_next(request: Request, wait: int = 25, conn=Depends(require_connector)):
    """Long-poll: returns the next job for this connector, or 204 after `wait` seconds."""
    deadline = time.monotonic() + max(0, min(wait, 55))
    ev = _waiters.setdefault(conn["id"], asyncio.Event())
    while True:
        # A connector that restarted leaves its old request hanging; never hand a job to a dead socket.
        if await request.is_disconnected():
            return Response(status_code=204)
        conn = q1("SELECT * FROM connectors WHERE id=?", (conn["id"],)) or conn
        cancels = _pending_cancels(conn)
        if cancels:
            return {"cancel": cancels}
        r = _claim_job(conn["id"])
        if r:
            title = r["title"] or ""
            if r["username"]:
                title = f"{title} ({r['username']})"
            return {
                "id": r["id"], "printer": r["printer_name"], "title": title, "filename": r["filename"],
                "mime": r["mime"], "size": r["size"], "options": json.loads(r["options_json"] or "{}"),
                "file_url": f"/api/connector/jobs/{r['id']}/file",
            }
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return Response(status_code=204)
        ev.clear()
        try:
            await asyncio.wait_for(ev.wait(), timeout=min(remaining, 5))
        except asyncio.TimeoutError:
            pass


def _connector_job(job_id: str, conn: sqlite3.Row) -> sqlite3.Row:
    j = q1("""SELECT j.* FROM jobs j JOIN printers p ON p.id=j.printer_id
              WHERE j.id=? AND p.connector_id=?""", (job_id, conn["id"]))
    if not j:
        raise HTTPException(404)
    return j


@app.get("/api/connector/jobs/{job_id}/file")
def connector_file(job_id: str, conn=Depends(require_connector)):
    j = _connector_job(job_id, conn)
    if not j["file_path"] or not Path(j["file_path"]).exists():
        raise HTTPException(410, "File gone")
    return FileResponse(j["file_path"], media_type=j["mime"], filename=j["filename"])


@app.post("/api/connector/jobs/{job_id}/status")
async def connector_status(job_id: str, request: Request, conn=Depends(require_connector)):
    j = _connector_job(job_id, conn)
    body = await request.json()
    state = body.get("state")
    if state not in ("printing", "done", "failed", "canceled"):
        raise HTTPException(400, "bad state")
    if j["state"] in ("done", "failed", "canceled"):
        return {"cancel_requested": False, "final": True}
    ex("UPDATE jobs SET state=?, message=?, cups_job_id=COALESCE(?, cups_job_id), updated_at=? WHERE id=?",
       (state, str(body.get("message") or "")[:500] or None, body.get("cups_job_id"), now(), job_id))
    j = q1("SELECT * FROM jobs WHERE id=?", (job_id,))
    return {"cancel_requested": bool(j["cancel_requested"])}


# ---------------------------------------------------------------- misc


@app.get("/healthz")
def healthz():
    q1("SELECT 1")
    return {"ok": True, "version": VERSION}


@app.exception_handler(HTTPException)
async def http_exc(_: Request, exc: HTTPException):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/sw.js")
def sw():
    return FileResponse(STATIC_DIR / "sw.js", media_type="application/javascript",
                        headers={"Cache-Control": "no-cache"})


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
