"""Launcher tests with fakes: no Qt library, QML runtime, or display."""

import types

from gk65 import quickshell_app


def test_build_qs_argv_shape():
    from pathlib import Path

    argv = quickshell_app.build_qs_argv(Path("/cfg/shell.qml"), "gk65-quickshell", ["-c", "x"])
    assert argv == ["gk65-quickshell", "-p", "/cfg/shell.qml", "-c", "x"]


def test_find_qml_config_prefers_explicit_then_env_then_in_tree(tmp_path, monkeypatch):
    from pathlib import Path

    shell = tmp_path / "shell.qml"
    shell.write_text("// test", encoding="utf-8")
    assert quickshell_app.find_qml_config(str(shell)) == shell

    monkeypatch.setenv("GK65_QML_CONFIG", str(shell))
    assert quickshell_app.find_qml_config() == shell

    monkeypatch.delenv("GK65_QML_CONFIG")
    in_tree = quickshell_app.find_qml_config()
    assert in_tree.name == "shell.qml"
    assert in_tree.is_file()


def test_main_no_daemon_calls_library_with_fixed_config(tmp_path):
    shell = tmp_path / "shell.qml"
    shell.write_text("// test", encoding="utf-8")
    seen = {}

    def fake_dqb_main(argc, argv):
        seen["argc"] = argc
        seen["argv"] = [argv[i].decode() for i in range(argc)]
        return 7

    library = types.SimpleNamespace(dqb_main=fake_dqb_main)
    spawned = []
    result = quickshell_app.main(
        ["--no-daemon", "--config", str(shell), "--socket", "/tmp/test-gk65.sock"],
        load_library=lambda: library,
        spawn_daemon=lambda *a: spawned.append(a),
    )
    assert result == 7
    assert spawned == []
    assert seen["argv"][1:] == ["-p", str(shell)]


def test_main_spawns_daemon_and_stops_it(tmp_path):
    shell = tmp_path / "shell.qml"
    shell.write_text("// test", encoding="utf-8")
    log = []
    daemon = types.SimpleNamespace(
        terminate=lambda: log.append("terminate"),
        wait=lambda timeout=None: log.append("wait"),
    )

    def fake_spawn(socket_path, backend_name):
        log.append(("spawn", socket_path, backend_name))
        return daemon

    library = types.SimpleNamespace(dqb_main=lambda argc, argv: 0)
    result = quickshell_app.main(
        ["--config", str(shell), "--socket", "/tmp/test-gk65.sock", "--backend", "mock"],
        load_library=lambda: library,
        spawn_daemon=fake_spawn,
    )
    assert result == 0
    assert log[0] == ("spawn", "/tmp/test-gk65.sock", "mock")
    assert log[1:] == ["terminate", "wait"]
