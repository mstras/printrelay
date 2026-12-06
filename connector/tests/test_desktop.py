"""Desktop app pieces that run anywhere: share toggles and the local UI server's guards."""
import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from printrelay_connector.config import Config  # noqa: E402
from printrelay_connector.core import Agent  # noqa: E402
from printrelay_connector.localui import LocalUI  # noqa: E402


class FakeBackend:
    name = "fake"

    def available(self):
        return True, ""

    def discover(self):
        return [{"name": n, "description": n, "state": "idle"} for n in ("A", "B", "C")]


def agent(**cfg):
    a = Agent(Config(server_url="http://127.0.0.1:9", token="t", **cfg), backend=FakeBackend())
    a.discovered = a.backend.discover()
    return a


def shared(a):
    return [p["name"] for p in a.discovered if a.is_shared(p["name"])]


def test_share_toggles_with_exclude_list():
    a = agent()
    assert shared(a) == ["A", "B", "C"]
    a.set_shared("B", False)
    assert shared(a) == ["A", "C"] and a.cfg.exclude == ["B"]
    a.set_shared("B", True)
    assert shared(a) == ["A", "B", "C"] and a.cfg.exclude == []


def test_share_toggles_with_include_list():
    a = agent(include=["A"])
    a.set_shared("C", True)
    assert shared(a) == ["A", "C"]
    a.set_shared("A", False)
    a.set_shared("C", False)            # unsharing the last one must not mean "share everything"
    assert shared(a) == []


class FakeApp:
    def __init__(self):
        self.cfg = Config(server_url="http://127.0.0.1:9", token="t")
        self.agent = agent()

    def login_item_enabled(self):
        return False


def test_local_ui_guards(tmp_path, monkeypatch):
    monkeypatch.setenv("PRINTRELAY_CONFIG", str(tmp_path / "c.json"))
    ui = LocalUI(FakeApp())
    ui.start()
    base = f"http://127.0.0.1:{ui.port}"
    try:
        assert requests.get(base + "/local/status").status_code == 403
        assert requests.get(base + "/local/status", headers={"X-Key": "x"}).status_code == 403
        assert requests.get(base + "/local/status", headers={"X-Key": ui.key, "Host": "evil.test"}).status_code == 403
        r = requests.get(base + "/local/status", headers={"X-Key": ui.key})
        assert r.status_code == 200 and [p["name"] for p in r.json()["printers"]] == ["A", "B", "C"]
        r = requests.post(base + "/local/share", headers={"X-Key": ui.key}, json={"name": "A", "shared": False})
        assert [p["shared"] for p in r.json()["printers"]] == [False, True, True]
        assert json.loads((tmp_path / "c.json").read_text())["exclude"] == ["A"]
        assert requests.get(base + "/account/api/users", headers={"X-Key": ui.key}).status_code == 403
        assert requests.get(base + "/account/api/printers", headers={"X-Key": ui.key}).status_code == 401
        assert requests.get(base + "/assets/logo.svg").status_code == 200
        assert requests.get(base + "/assets/../config.py").status_code == 403
    finally:
        ui.stop()


def test_window_without_webview_returns_3(monkeypatch):
    import builtins
    real = builtins.__import__
    monkeypatch.setattr(builtins, "__import__",
                        lambda n, *a, **k: (_ for _ in ()).throw(ImportError()) if n == "webview" else real(n, *a, **k))
    from printrelay_connector.window import run_window
    assert run_window("http://127.0.0.1:1/?k=x", "x") == 3
