"""Configuration: env vars (Docker) > config file (native installs).

Native installs are configured with a *setup code* from the web UI
(Settings → Locations): "PR1:" + base64url(JSON {"u": server_url, "t": token, "n": name}).
"""
from __future__ import annotations

import base64
import json
import os
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Config:
    server_url: str = ""
    token: str = ""
    location_name: str = ""
    include: list[str] = field(default_factory=list)
    exclude: list[str] = field(default_factory=list)
    heartbeat_secs: int = 30
    max_parallel: int = 2
    monitor_timeout_mins: float = 60
    tls_verify: bool = True
    # desktop app: signed-in PrintRelay account (an API token created at sign-in, revocable in Settings)
    account_token: str = ""
    account_token_id: str = ""
    account_user: str = ""
    tray_hint_shown: bool = False

    @property
    def ready(self) -> bool:
        return bool(self.server_url and self.token)


def config_path() -> Path:
    if os.environ.get("PRINTRELAY_CONFIG"):
        return Path(os.environ["PRINTRELAY_CONFIG"])
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return base / "PrintRelay" / "connector.json"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "PrintRelay" / "connector.json"
    # Linux: system service config if present/writable, else per-user
    system = Path("/etc/printrelay/connector.json")
    if system.exists() or os.geteuid() == 0:
        return system
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "printrelay" / "connector.json"


def log_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "PrintRelay" / "connector.log"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "PrintRelay" / "connector.log"
    return Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state") / "printrelay" / "connector.log"


def _csv(v: str | None) -> list[str]:
    return [p.strip() for p in (v or "").split(",") if p.strip()]


def load() -> Config:
    cfg = Config()
    p = config_path()
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            for k, v in data.items():
                if hasattr(cfg, k):
                    setattr(cfg, k, v)
        except (OSError, ValueError):
            pass
    env = os.environ
    if env.get("SETUP_CODE"):
        apply_setup_code(cfg, env["SETUP_CODE"])
    if env.get("SERVER_URL"):  # explicit URL wins (e.g. internal address for a co-located connector)
        cfg.server_url = env["SERVER_URL"]
    if env.get("CONNECTOR_TOKEN"):
        cfg.token = env["CONNECTOR_TOKEN"]
    if env.get("INCLUDE_PRINTERS"):
        cfg.include = _csv(env["INCLUDE_PRINTERS"])
    if env.get("EXCLUDE_PRINTERS"):
        cfg.exclude = _csv(env["EXCLUDE_PRINTERS"])
    for key, attr, cast in (("HEARTBEAT_SECS", "heartbeat_secs", int), ("MAX_PARALLEL", "max_parallel", int),
                            ("MONITOR_TIMEOUT_MINS", "monitor_timeout_mins", float)):
        if env.get(key):
            setattr(cfg, attr, cast(env[key]))
    if env.get("TLS_VERIFY"):
        cfg.tls_verify = env["TLS_VERIFY"].lower() != "false"
    cfg.server_url = cfg.server_url.rstrip("/")
    return cfg


def save(cfg: Config) -> Path:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
    try:
        os.chmod(tmp, 0o640 if p.is_relative_to("/etc") else 0o600)
    except (OSError, AttributeError):
        pass
    os.replace(tmp, p)
    return p


def decode_setup_code(code: str) -> dict:
    code = "".join(code.split())  # tolerate line breaks from copy/paste
    if not code.startswith("PR1:"):
        raise ValueError("That doesn't look like a PrintRelay setup code (it should start with PR1:)")
    raw = code[4:]
    raw += "=" * (-len(raw) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(raw))
    except Exception as e:  # noqa: BLE001
        raise ValueError("The setup code is incomplete — copy the whole thing") from e
    if not data.get("u") or not data.get("t"):
        raise ValueError("The setup code is missing the server or token")
    return data


def apply_setup_code(cfg: Config, code: str) -> Config:
    data = decode_setup_code(code)
    cfg.server_url = data["u"].rstrip("/")
    cfg.token = data["t"]
    cfg.location_name = data.get("n", "")
    return cfg
