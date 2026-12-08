"""CLI tests that never touch hardware.

The hardware backend class is replaced with an in-memory fake; no device node
is opened and no HID report is written.
"""

import types

from gk65.__main__ import main


class _FakeHardwareBackend:
    instances = []

    def __init__(self, device_path=None):
        self.device_path = device_path
        self._transport = types.SimpleNamespace(selected_path="/dev/fake-hidraw")
        self.last_write_acks = {}
        self.writes = []
        _FakeHardwareBackend.instances.append(self)

    def connect(self):
        return types.SimpleNamespace(name="GK65", vendor_id=0x3532, product_id=0xC0C2)

    def disconnect(self):
        self.disconnected = True

    def write_keymap(self, values, layer="base"):
        self.writes.append((layer, len(values)))
        self.last_write_acks[layer] = [
            bytes([0x04, 0xA0, 0x02, 0x04, n]) for n in range(1, 15)
        ]


def _patch_backend(monkeypatch, backend_class=_FakeHardwareBackend):
    import gk65.backend as backend_mod

    monkeypatch.setattr(backend_mod, "HardwareKeyboardBackend", backend_class)
    _FakeHardwareBackend.instances = []


def test_cli_send_default_layout_base(monkeypatch, capsys):
    _patch_backend(monkeypatch)
    assert main(["--send-default-layout"]) == 0
    backend = _FakeHardwareBackend.instances[-1]
    assert backend.writes == [("base", 68)]
    out = capsys.readouterr().out
    assert "14 chunk acknowledgement(s)" in out
    assert "no configuration read-back" in out


def test_cli_send_default_layout_both_layers(monkeypatch):
    _patch_backend(monkeypatch)
    assert main(["--send-default-layout", "--layer", "both"]) == 0
    backend = _FakeHardwareBackend.instances[-1]
    assert backend.writes == [("base", 68), ("fn", 68)]


def test_cli_send_default_layout_reports_failure(monkeypatch, capsys):
    class _FailingBackend(_FakeHardwareBackend):
        def write_keymap(self, values, layer="base"):
            raise RuntimeError("GK65 did not acknowledge matrix chunk 1/14")

    _patch_backend(monkeypatch, _FailingBackend)
    assert main(["--send-default-layout"]) == 1
    assert "Send failed" in capsys.readouterr().out
