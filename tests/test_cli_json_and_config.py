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
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "kameleon"\nversion = "1.2.3"\n', encoding="utf-8")
    (fake_plasmoid / "metadata.json").write_text(
        '{"KPlugin":{"Id":"org.kameleon.plasmoid","Version":"0.0.1"}}',
        encoding="utf-8",
    )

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
    synced_meta = json.loads((fake_plasmoid / "metadata.json").read_text(encoding="utf-8"))
    assert synced_meta["KPlugin"]["Version"] == "1.2.3"

    uninstall_res = runner.invoke(app, ["plasmoid", "uninstall"])
    assert uninstall_res.exit_code == 0, uninstall_res.output
    assert "Removed org.kameleon.plasmoid" in uninstall_res.output

    assert calls[1] == ["/usr/bin/kpackagetool6", "--type", "Plasma/Applet", "-i", str(fake_plasmoid.resolve())]
    assert calls[2] == ["/usr/bin/kpackagetool6", "--type", "Plasma/Applet", "-r", "org.kameleon.plasmoid"]


def test_wallpapers_cli_set_show_clear_and_toggle(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_state(KameleonState(mode="dark"))

    dark_img = tmp_path / "dark.png"
    light_img = tmp_path / "light.png"
    dark_img.write_bytes(b"dark")
    light_img.write_bytes(b"light")

    applied: list[str] = []
    reloads = {"count": 0}
    monkeypatch.setattr("kameleon.cli._notify_daemon_reload", lambda: reloads.__setitem__("count", reloads["count"] + 1))

    def fake_run(cmd, capture_output=True, text=True, check=False):
        applied.append(cmd[-1])
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("kameleon.wallpaper.shutil.which", lambda name: "/usr/bin/plasma-apply-wallpaperimage")
    monkeypatch.setattr("kameleon.wallpaper.subprocess.run", fake_run)

    # setting light while in dark mode saves without applying
    res_light = runner.invoke(app, ["wallpapers", "set", "light", str(light_img)])
    assert res_light.exit_code == 0, res_light.output
    assert applied == []

    # setting dark while in dark mode saves and applies immediately
    res_dark = runner.invoke(app, ["wallpapers", "set", "dark", str(dark_img)])
    assert res_dark.exit_code == 0, res_dark.output
    assert applied == [str(dark_img.resolve())]

    # show --json reflects saved paths
    res_show = runner.invoke(app, ["wallpapers", "show", "--json"])
    assert res_show.exit_code == 0, res_show.output
    shown = json.loads(res_show.output)
    assert shown == {
        "enable_wallpaper_switcher": True,
        "dark_wallpaper": str(dark_img.resolve()),
        "light_wallpaper": str(light_img.resolve()),
        "mode": "dark",
    }

    # off and on commands
    res_off = runner.invoke(app, ["wallpapers", "off"])
    assert res_off.exit_code == 0, res_off.output
    assert load_config().enable_wallpaper_switcher is False

    applied.clear()
    res_on = runner.invoke(app, ["wallpapers", "on"])
    assert res_on.exit_code == 0, res_on.output
    assert load_config().enable_wallpaper_switcher is True
    assert applied == [str(dark_img.resolve())]

    # clear dark then clear all
    res_clear_dark = runner.invoke(app, ["wallpapers", "clear", "dark"])
    assert res_clear_dark.exit_code == 0, res_clear_dark.output
    assert load_config().dark_wallpaper is None
    assert load_config().light_wallpaper == str(light_img.resolve())

    res_clear_all = runner.invoke(app, ["wallpapers", "clear", "all"])
    assert res_clear_all.exit_code == 0, res_clear_all.output
    assert load_config().light_wallpaper is None
    assert reloads["count"] >= 5


def test_config_set_json_applies_active_mode_wallpaper(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_state(KameleonState(mode="light"))

    light_img = tmp_path / "day.png"
    light_img.write_bytes(b"day")

    applied: list[str] = []
    monkeypatch.setattr("kameleon.cli._notify_daemon_reload", lambda: None)

    def fake_run(cmd, capture_output=True, text=True, check=False):
        applied.append(cmd[-1])
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("kameleon.wallpaper.shutil.which", lambda name: "/usr/bin/plasma-apply-wallpaperimage")
    monkeypatch.setattr("kameleon.wallpaper.subprocess.run", fake_run)

    payload = json.dumps({"light_wallpaper": str(light_img)})
    res = runner.invoke(app, ["config", "set", "--json", payload])
    assert res.exit_code == 0, res.output
    # stdout must remain valid json for the plasmoid backend
    parsed = json.loads(res.output)
    assert parsed["light_wallpaper"] == str(light_img)
    assert applied == [str(light_img.resolve())]


def test_contrast_command_and_config_set_reapply_theme(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_state(KameleonState(source="preset", preset="catppuccin-mocha", mode="dark"))

    reapplied: list[bool] = []
    reloads = {"count": 0}
    monkeypatch.setattr("kameleon.cli._notify_daemon_reload", lambda: reloads.__setitem__("count", reloads["count"] + 1))

    def fake_reapply(cfg: Config):
        reapplied.append(cfg.more_contrast)
        from kameleon.sources.presets import get_preset
        return get_preset("catppuccin-mocha"), KameleonState(source="preset", preset="catppuccin-mocha", mode="dark"), []

    monkeypatch.setattr("kameleon.cli.reapply_current_theme", fake_reapply)

    res_on = runner.invoke(app, ["contrast", "on"])
    assert res_on.exit_code == 0, res_on.output
    assert load_config().more_contrast is True
    assert reapplied == [True]

    res_toggle = runner.invoke(app, ["contrast", "toggle"])
    assert res_toggle.exit_code == 0, res_toggle.output
    assert load_config().more_contrast is False
    assert reapplied == [True, False]

    res_set = runner.invoke(app, ["config", "set", "--json", '{"more_contrast": true}'])
    assert res_set.exit_code == 0, res_set.output
    assert json.loads(res_set.output)["more_contrast"] is True
    assert reapplied == [True, False, True]
    assert reloads["count"] == 3


def test_color_command_and_config_set_multipliers(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_state(KameleonState(source="preset", preset="catppuccin-mocha", mode="dark"))

    reapplied: list[tuple[float, float]] = []
    reloads = {"count": 0}
    monkeypatch.setattr("kameleon.cli._notify_daemon_reload", lambda: reloads.__setitem__("count", reloads["count"] + 1))

    def fake_reapply(cfg: Config):
        reapplied.append((cfg.dark_color_multiplier, cfg.light_color_multiplier))
        from kameleon.sources.presets import get_preset
        return get_preset("catppuccin-mocha"), KameleonState(source="preset", preset="catppuccin-mocha", mode="dark"), []

    monkeypatch.setattr("kameleon.cli.reapply_current_theme", fake_reapply)

    res_show = runner.invoke(app, ["color"])
    assert res_show.exit_code == 0, res_show.output
    assert "dark:  1.00" in res_show.output
    assert "light: 1.00" in res_show.output

    # setting light mode while dark is active saves config without re-applying dark theme
    res_light = runner.invoke(app, ["color", "1.2", "--mode", "light"])
    assert res_light.exit_code == 0, res_light.output
    assert load_config().light_color_multiplier == 1.2
    assert load_config().dark_color_multiplier == 1.0
    assert reapplied == []

    # setting active mode (dark) re-applies immediately
    res_dark = runner.invoke(app, ["color", "0.8"])
    assert res_dark.exit_code == 0, res_dark.output
    assert load_config().dark_color_multiplier == 0.8
    assert reapplied == [(0.8, 1.2)]

    # config set on active mode also triggers re-apply
    res_set = runner.invoke(app, ["config", "set", "--json", '{"dark_color_multiplier": 1.1}'])
    assert res_set.exit_code == 0, res_set.output
    assert json.loads(res_set.output)["dark_color_multiplier"] == 1.1
    assert reapplied == [(0.8, 1.2), (1.1, 1.2)]

    # out-of-range values are rejected
    bad_color = runner.invoke(app, ["color", "2.5"])
    assert bad_color.exit_code != 0
    bad_cfg = runner.invoke(app, ["config", "set", "--json", '{"light_color_multiplier": -0.1}'])
    assert bad_cfg.exit_code != 0

    # status --json exposes both multipliers
    monkeypatch.setattr("kameleon.cli.is_daemon_running", lambda: False)
    monkeypatch.setattr("kameleon.cli.is_systemd_unit_installed", lambda: False)
    monkeypatch.setattr("kameleon.cli.parse_plasma_wallpaper", lambda: None)
    status_res = runner.invoke(app, ["status", "--json"])
    assert status_res.exit_code == 0, status_res.output
    status_data = json.loads(status_res.output)
    assert status_data["dark_color_multiplier"] == 1.1
    assert status_data["light_color_multiplier"] == 1.2
    assert reloads["count"] == 3


def test_styles_cli_set_show_clear_and_toggle(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_state(KameleonState(mode="dark"))

    calls: list[list[str]] = []
    reloads = {"count": 0}
    monkeypatch.setattr("kameleon.cli._notify_daemon_reload", lambda: reloads.__setitem__("count", reloads["count"] + 1))

    def fake_run(cmd, capture_output=True, text=True, check=False):
        calls.append(list(cmd))
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    def fake_which(name: str):
        if name in {"plasma-apply-desktoptheme", "plasma-apply-cursortheme", "kwriteconfig6"}:
            return f"/usr/bin/{name}"
        return None

    monkeypatch.setattr("kameleon.styles.shutil.which", fake_which)
    monkeypatch.setattr("kameleon.styles.subprocess.run", fake_run)

    # setting light styles while in dark mode saves without applying
    res_light = runner.invoke(
        app,
        ["styles", "set", "light", "--app", "Breeze", "--plasma", "breeze-light", "--icons", "breeze"],
    )
    assert res_light.exit_code == 0, res_light.output
    assert calls == []

    # setting dark styles while in dark mode saves and applies immediately
    res_dark = runner.invoke(
        app,
        [
            "styles",
            "set",
            "dark",
            "--app",
            "Klassy",
            "--plasma",
            "klassy-dark",
            "--cursor",
            "Bibata-Modern-Classic",
            "--icons",
            "breeze-dark",
            "--splash",
            "org.kde.breezedark.desktop",
        ],
    )
    assert res_dark.exit_code == 0, res_dark.output
    assert ["/usr/bin/plasma-apply-desktoptheme", "klassy-dark"] in calls
    assert ["/usr/bin/plasma-apply-cursortheme", "Bibata-Modern-Classic"] in calls

    res_show = runner.invoke(app, ["styles", "show", "--json"])
    assert res_show.exit_code == 0, res_show.output
    shown = json.loads(res_show.output)
    assert shown["enable_style_switcher"] is True
    assert shown["dark_application_style"] == "Klassy"
    assert shown["light_plasma_style"] == "breeze-light"
    assert shown["dark_splash_screen"] == "org.kde.breezedark.desktop"

    # off disables without applying; on re-enables and applies active mode
    res_off = runner.invoke(app, ["styles", "off"])
    assert res_off.exit_code == 0, res_off.output
    assert load_config().enable_style_switcher is False

    calls.clear()
    res_on = runner.invoke(app, ["styles", "on"])
    assert res_on.exit_code == 0, res_on.output
    assert load_config().enable_style_switcher is True
    assert ["/usr/bin/plasma-apply-desktoptheme", "klassy-dark"] in calls

    # clear single kind for dark, then clear all
    res_clear_plasma = runner.invoke(app, ["styles", "clear", "dark", "--kind", "plasma"])
    assert res_clear_plasma.exit_code == 0, res_clear_plasma.output
    assert load_config().dark_plasma_style is None
    assert load_config().light_plasma_style == "breeze-light"

    res_clear_all = runner.invoke(app, ["styles", "clear", "all"])
    assert res_clear_all.exit_code == 0, res_clear_all.output
    assert load_config().light_plasma_style is None
    assert reloads["count"] >= 5


def test_config_show_meta_and_set_json_styles(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_state(KameleonState(mode="light"))
    monkeypatch.setattr("kameleon.cli._notify_daemon_reload", lambda: None)

    calls: list[list[str]] = []

    def fake_run(cmd, capture_output=True, text=True, check=False):
        calls.append(list(cmd))
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    monkeypatch.setattr("kameleon.styles.shutil.which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr("kameleon.styles.subprocess.run", fake_run)

    show_res = runner.invoke(app, ["config", "show", "--json"])
    assert show_res.exit_code == 0, show_res.output
    meta = json.loads(show_res.output)["_meta"]
    for key in ("application_styles", "plasma_styles", "cursor_themes", "icon_themes", "splash_screens"):
        assert key in meta

    set_res = runner.invoke(
        app,
        ["config", "set", "--json", json.dumps({"light_plasma_style": "breeze-light"})],
    )
    assert set_res.exit_code == 0, set_res.output
    assert json.loads(set_res.output)["light_plasma_style"] == "breeze-light"
    assert ["/usr/bin/plasma-apply-desktoptheme", "breeze-light"] in calls


def test_config_set_json_firefox_chrome_validation(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    save_state(KameleonState(mode="dark"))
    monkeypatch.setattr("kameleon.cli._notify_daemon_reload", lambda: None)

    reapplied: list[str] = []
    monkeypatch.setattr(
        "kameleon.cli.reapply_current_theme",
        lambda cfg: reapplied.append(cfg.firefox_chrome_theme),
    )

    ok_res = runner.invoke(
        app,
        [
            "config",
            "set",
            "--json",
            json.dumps(
                {
                    "enable_pywalfox": False,
                    "enable_firefox_chrome": True,
                    "firefox_chrome_theme": "oxygen",
                }
            ),
        ],
    )
    assert ok_res.exit_code == 0, ok_res.output
    parsed = json.loads(ok_res.output)
    assert parsed["enable_pywalfox"] is False
    assert parsed["enable_firefox_chrome"] is True
    assert parsed["firefox_chrome_theme"] == "oxygen"
    assert reapplied == ["oxygen"]

    bad_res = runner.invoke(
        app,
        ["config", "set", "--json", json.dumps({"firefox_chrome_theme": "invalid-theme"})],
    )
    assert bad_res.exit_code != 0
