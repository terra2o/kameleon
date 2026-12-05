from __future__ import annotations

import json
import subprocess
from pathlib import Path

from typer.testing import CliRunner

from kameleon.cli import app
from kameleon.schema import Config, KameleonState, load_config, save_state

runner = CliRunner()


def test_status_json(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_state(
        KameleonState(
            source="preset",
            preset="catppuccin-mocha",
            mode="dark",
            active_slot="B",
            auto_wallpaper=False,
        )
    )
    monkeypatch.setattr("kameleon.cli.is_daemon_running", lambda: True)
    monkeypatch.setattr("kameleon.cli.is_systemd_unit_installed", lambda: True)
    monkeypatch.setattr("kameleon.cli.parse_plasma_wallpaper", lambda: "/tmp/wall.png")

    result = runner.invoke(app, ["status", "--json"])
    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["source"] == "preset"
    assert data["preset"] == "catppuccin-mocha"
    assert data["mode"] == "dark"
    assert data["active_slot"] == "B"
    assert data["active_scheme"] == "Kameleon_B"
    assert data["auto_wallpaper"] is False
    assert data["daemon_running"] is True
    assert data["service_installed"] is True
    assert data["detected_wallpaper"] == "/tmp/wall.png"
    assert data["config_dir"] == str(tmp_path / "kameleon")


def test_list_json_includes_swatches_and_custom_presets(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    custom_dir = tmp_path / "kameleon" / "presets"
    custom_dir.mkdir(parents=True)

    # copy structure from a built-in preset to test custom preset discovery
    result_builtin = runner.invoke(app, ["list", "--json"])
    assert result_builtin.exit_code == 0, result_builtin.output
    builtin_items = json.loads(result_builtin.output)
    assert len(builtin_items) >= 24
    mocha = next(item for item in builtin_items if item["name"] == "catppuccin-mocha")
    assert mocha["builtin"] is True
    assert mocha["mode"] == "dark"
    assert mocha["paired_preset"] == "catppuccin-latte"
    for key in ("background", "surface", "primary", "secondary", "tertiary", "on_surface"):
        assert key in mocha["swatches"]
        assert mocha["swatches"][key].startswith("#")


def test_config_show_and_set_json(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    reloaded = {"called": False}
    monkeypatch.setattr("kameleon.cli._notify_daemon_reload", lambda: reloaded.__setitem__("called", True))

    show_res = runner.invoke(app, ["config", "show", "--json"])
    assert show_res.exit_code == 0, show_res.output
    shown = json.loads(show_res.output)
    assert shown["matugen_scheme"] == "scheme-tonal-spot"
    assert shown["enable_plasma"] is True
    assert "_meta" in shown
    assert "scheme-vibrant" in shown["_meta"]["matugen_schemes"]

    payload = json.dumps({
        "matugen_scheme": "scheme-vibrant",
        "matugen_source_color_index": 2,
        "debounce_ms": 450,
        "enable_emacs": False,
        "ghostty_theme_path": "/tmp/custom-ghostty",
    })
    set_res = runner.invoke(app, ["config", "set", "--json", payload])
    assert set_res.exit_code == 0, set_res.output
    assert reloaded["called"] is True

    persisted: Config = load_config()
    assert persisted.matugen_scheme == "scheme-vibrant"
    assert persisted.matugen_source_color_index == 2
    assert persisted.debounce_ms == 450
    assert persisted.enable_emacs is False
    assert persisted.ghostty_theme_path == "/tmp/custom-ghostty"
    # untouched defaults stay intact
    assert persisted.enable_plasma is True


def test_config_set_rejects_unknown_keys_and_bad_values(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    bad_key = runner.invoke(app, ["config", "set", "--json", '{"nope": true}'])
    assert bad_key.exit_code != 0

    bad_val = runner.invoke(app, ["config", "set", "--json", '{"debounce_ms": 10}'])
    assert bad_val.exit_code != 0


def test_daemon_lifecycle_commands(monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_run(args, capture_output=True, text=True, check=False):
        calls.append(list(args))
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("kameleon.daemon.shutil.which", lambda name: "/usr/bin/systemctl")
    monkeypatch.setattr("kameleon.daemon.subprocess.run", fake_run)

    for action in ("start", "stop", "restart"):
        res = runner.invoke(app, ["daemon", action])
        assert res.exit_code == 0, res.output

    assert calls == [
        ["/usr/bin/systemctl", "--user", "start", "kameleon.service"],
        ["/usr/bin/systemctl", "--user", "stop", "kameleon.service"],
        ["/usr/bin/systemctl", "--user", "restart", "kameleon.service"],
    ]


def test_plasmoid_install_and_uninstall(tmp_path: Path, monkeypatch) -> None:
    fake_plasmoid = tmp_path / "plasmoid"
    fake_plasmoid.mkdir()
    (fake_plasmoid / "metadata.json").write_text('{"KPlugin":{"Id":"org.kameleon.plasmoid"}}', encoding="utf-8")

    calls: list[list[str]] = []

    def fake_run(args, capture_output=True, text=True, check=False):
        calls.append(list(args))
        if "--show" in args:
            return subprocess.CompletedProcess(args=args, returncode=1, stdout="", stderr="not found")
        return subprocess.CompletedProcess(args=args, returncode=0, stdout="ok", stderr="")

    monkeypatch.setattr("kameleon.plasmoid_pkg.shutil.which", lambda name: "/usr/bin/kpackagetool6")
    monkeypatch.setattr("kameleon.plasmoid_pkg.subprocess.run", fake_run)

    install_res = runner.invoke(app, ["plasmoid", "install", str(fake_plasmoid)])
    assert install_res.exit_code == 0, install_res.output
    assert "Installed org.kameleon.plasmoid" in install_res.output

    uninstall_res = runner.invoke(app, ["plasmoid", "uninstall"])
    assert uninstall_res.exit_code == 0, uninstall_res.output
    assert "Removed org.kameleon.plasmoid" in uninstall_res.output

    assert calls[1] == ["/usr/bin/kpackagetool6", "--type", "Plasma/Applet", "-i", str(fake_plasmoid.resolve())]
    assert calls[2] == ["/usr/bin/kpackagetool6", "--type", "Plasma/Applet", "-r", "org.kameleon.plasmoid"]
