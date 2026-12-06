"""Windows backend tests with a fake win32print + fake SumatraPDF (run anywhere: python -m pytest)."""
import subprocess
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import printrelay_connector.backend_windows as bw  # noqa: E402
from printrelay_connector.common import PrintError  # noqa: E402


class FakeSpooler:
    PRINTER_ENUM_LOCAL, PRINTER_ENUM_CONNECTIONS = 2, 4

    def __init__(self):
        self.jobs = {"Office Laser": []}
        self.deleted = []

    def GetDefaultPrinter(self):
        return "Office Laser"

    def EnumPrinters(self, flags, name, level):
        return [
            {"pPrinterName": "Office Laser", "pPortName": "IP_10.0.0.5", "pLocation": "2nd floor", "Status": 0,
             "Attributes": 0, "cJobs": 0},
            {"pPrinterName": r"\\srv\Front Desk", "pPortName": "", "pLocation": "", "Status": 0x10,
             "Attributes": 0, "cJobs": 1},
            {"pPrinterName": "Microsoft Print to PDF", "pPortName": "PORTPROMPT:", "Status": 0, "Attributes": 0,
             "cJobs": 0},
        ]

    def DeviceCapabilities(self, name, port, cap):
        return {bw.DC_PAPERNAMES: ["Letter", "Legal", "A4", "Executive", "Envelope #10"],
                bw.DC_DUPLEX: 1, bw.DC_BINNAMES: ["Automatically Select", "Tray 1", "Manual Feed"],
                bw.DC_BINS: [7, 1, 4]}.get(cap)

    def OpenPrinter(self, name):
        return name

    def ClosePrinter(self, h):
        pass

    def EnumJobs(self, h, first, n, level):
        return list(self.jobs.get(h, []))

    def SetJob(self, h, job_id, level, info, command):
        self.deleted.append((h, job_id, command))
        self.jobs[h] = [j for j in self.jobs[h] if j["JobId"] != job_id]


def setup(monkeypatch, tmp_path):
    fake = FakeSpooler()
    monkeypatch.setattr(bw, "win32print", fake)
    sumatra = tmp_path / "SumatraPDF.exe"
    sumatra.write_text("")
    monkeypatch.setenv("SUMATRA_PATH", str(sumatra))
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return types.SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
    monkeypatch.setattr(bw.subprocess, "run", fake_run)
    return fake, bw.WindowsBackend(), calls


def test_discover(monkeypatch, tmp_path):
    fake, b, _ = setup(monkeypatch, tmp_path)
    assert b.available() == (True, "")
    ps = {p["name"]: p for p in b.discover()}
    assert "Microsoft Print to PDF" not in ps                      # virtual printers hidden
    laser = ps["Office Laser"]
    assert laser["is_default"] and laser["state"] == "idle" and laser["location"] == "2nd floor"
    assert laser["options"]["PageSize"]["choices"] == ["letter", "legal", "A4"]
    assert "Duplex" in laser["options"]
    assert laser["options"]["InputSlot"]["choices"] == ["Automatically_Select", "Tray_1", "Manual_Feed"]
    fd = ps[r"\\srv\Front Desk"]
    assert fd["state"] == "stopped" and fd["state_message"] == "Out of paper" and fd["description"] == "Front Desk"


def test_settings_mapping(monkeypatch, tmp_path):
    fake, b, _ = setup(monkeypatch, tmp_path)
    b.discover()
    s = bw.build_settings({"copies": 3, "page_ranges": "1-3,5", "sides": "two-sided-long-edge",
                           "color": "monochrome", "orientation": "landscape", "media": "A4",
                           "advanced": {"InputSlot": "Manual_Feed"}}, b._bins["Office Laser"])
    assert s == "1-3,5,3x,duplexlong,monochrome,landscape,paper=A4,shrink,bin=4"
    assert bw.build_settings({"fit_to_page": True, "sides": "one-sided"}) == "simplex,fit"
    assert bw.build_settings({"page_ranges": "1;del", "media": "weird"}) == "shrink"   # junk ignored


def test_submit_and_poll(monkeypatch, tmp_path):
    fake, b, calls = setup(monkeypatch, tmp_path)
    f = tmp_path / "printrelay-abc-invoice-x.pdf"
    f.write_bytes(b"%PDF")
    h = b.submit("Office Laser", "Invoice", {"copies": 2}, str(f), "application/pdf")
    assert calls[-1][1:5] == ["-print-to", "Office Laser", "-print-settings", "2x,shrink"]
    fake.jobs["Office Laser"] = [{"JobId": 11, "pDocument": f.name, "Status": 0x10, "pStatus": None,
                                  "TotalPages": 4, "PagesPrinted": 1}]
    assert b.poll(h, "Office Laser") == ("pending", "Page 1 of 4")
    fake.jobs["Office Laser"][0]["Status"] = 0x40
    assert b.poll(h, "Office Laser") == ("pending", "Out of paper")
    fake.jobs["Office Laser"] = []
    assert b.poll(h, "Office Laser") == ("done", "Printed")


def test_fast_job_and_cancel(monkeypatch, tmp_path):
    fake, b, calls = setup(monkeypatch, tmp_path)
    f = tmp_path / "doc.pdf"
    f.write_bytes(b"%PDF")
    h = b.submit("Office Laser", "x", {}, str(f), "application/pdf")
    b._jobs[h]["t0"] -= 30                     # printed before we ever saw it in the queue
    assert b.poll(h, "Office Laser") == ("done", "Sent to Windows spooler")
    h = b.submit("Office Laser", "x", {}, str(f), "application/pdf")
    fake.jobs["Office Laser"] = [{"JobId": 12, "pDocument": f.name, "Status": 0}]
    b.poll(h, "Office Laser")
    b.cancel(h, "Office Laser")
    assert fake.deleted == [("Office Laser", 12, bw.JOB_CONTROL_DELETE)]
    assert b.poll(h, "Office Laser") == ("canceled", "Canceled by user")


def test_text_and_postscript(monkeypatch, tmp_path):
    fake, b, calls = setup(monkeypatch, tmp_path)
    f = tmp_path / "notes.txt"
    f.write_text("hi")
    b.submit("Office Laser", "n", {"copies": 2}, str(f), "text/plain")
    assert [c[0] for c in calls[-2:]] == ["notepad.exe", "notepad.exe"]
    try:
        b.submit("Office Laser", "n", {}, str(f), "application/postscript")
        raise AssertionError("expected PrintError")
    except PrintError:
        pass


def test_sumatra_failure(monkeypatch, tmp_path):
    fake, b, _ = setup(monkeypatch, tmp_path)
    monkeypatch.setattr(bw.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=1))
    f = tmp_path / "d.pdf"
    f.write_bytes(b"%PDF")
    try:
        b.submit("Office Laser", "x", {}, str(f), "application/pdf")
        raise AssertionError("expected PrintError")
    except PrintError as e:
        assert "exit 1" in str(e)
