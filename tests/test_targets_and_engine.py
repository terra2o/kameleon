import json
import struct
import subprocess
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path
from unittest.mock import patch

from kameleon.daemon import KameleonDaemon, install_systemd_service
from kameleon.engine import (
    apply_mode,
    apply_palette,
    apply_preset,
    apply_wallpaper,
    default_targets,
    set_auto_wallpaper,
    set_mode_styles,
    set_mode_wallpaper,
)
from kameleon.wallpaper import apply_mode_wallpaper, apply_plasma_wallpaper
from kameleon.renderer import TemplateRenderer
from kameleon.schema import Config, KameleonState, load_state, save_config, save_state
from kameleon.sources.presets import get_preset
from kameleon.targets.aseprite import (
    AsepriteTarget,
    find_aseprite_base_theme_dir,
    resolve_aseprite_theme_dir,
)
from kameleon.targets.emacs import EmacsTarget, resolve_emacs_theme_path
from kameleon.targets.firefox_chrome import (
    FirefoxChromeTarget,
    discover_firefox_profiles,
    resolve_firefox_chrome_theme,
)
from kameleon.targets.flatpak_kde import FlatpakKdeTarget, has_flatpak_kde_override
from kameleon.targets.fluxer import FluxerTarget, resolve_fluxer_theme_path
from kameleon.targets.ghostty import GhosttyTarget, resolve_ghostty_theme_path
from kameleon.targets.godot import (
    GodotTarget,
    hex_to_godot_color,
    resolve_godot_config_dir,
)
from kameleon.targets.gtk4 import Gtk4Target
from kameleon.targets.kate import KateTarget, resolve_kate_theme_path
from kameleon.targets.konsole import KonsoleTarget, resolve_konsole_scheme_path
from kameleon.targets.kwi import KwiTarget, resolve_kwi_scheme_paths
from kameleon.targets.plasma import PlasmaTarget
from kameleon.targets.pywalfox import PywalfoxTarget
from kameleon.targets.vesktop import VesktopTarget, resolve_vesktop_theme_path


def test_plasma_ab_slot_toggling_and_file_render(tmp_path: Path) -> None:
    schemes_dir = tmp_path / "color-schemes"
    target = PlasmaTarget(schemes_dir=schemes_dir)
    renderer = TemplateRenderer()
    palette = get_preset("catppuccin-mocha")
    state = KameleonState(active_slot="A")

    applied_calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        applied_calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.targets.plasma.shutil.which", return_value="/usr/bin/plasma-apply-colorscheme"),
        patch("kameleon.targets.plasma.subprocess.run", side_effect=fake_run),
    ):
        res1 = target.apply(palette, renderer, state)
        assert res1.applied is True
        assert state.active_slot == "B"
        assert (schemes_dir / "Kameleon_B.colors").is_file()
        assert applied_calls[-1] == ["/usr/bin/plasma-apply-colorscheme", "Kameleon_B"]

        content_b = (schemes_dir / "Kameleon_B.colors").read_text(encoding="utf-8")
        assert "ColorScheme=Kameleon_B" in content_b
        assert "BackgroundNormal=30,30,46" in content_b

        res2 = target.apply(palette, renderer, state)
        assert res2.applied is True
        assert state.active_slot == "A"
        assert (schemes_dir / "Kameleon_A.colors").is_file()
        assert applied_calls[-1] == ["/usr/bin/plasma-apply-colorscheme", "Kameleon_A"]


def test_missing_external_binaries_are_handled_gracefully(tmp_path: Path) -> None:
    renderer = TemplateRenderer()
    palette = get_preset("catppuccin-mocha")
    state = KameleonState()

    plasma = PlasmaTarget(schemes_dir=tmp_path / "schemes")
    gtk4 = Gtk4Target(css_path=tmp_path / "gtk-4.0" / "gtk.css")
    pywalfox = PywalfoxTarget(colors_json_path=tmp_path / "wal" / "colors.json")

    with (
        patch("kameleon.targets.plasma.shutil.which", return_value=None),
        patch("kameleon.targets.gtk4.shutil.which", return_value=None),
        patch("kameleon.targets.pywalfox.shutil.which", return_value=None),
    ):
        r_plasma = plasma.apply(palette, renderer, state)
        r_gtk4 = gtk4.apply(palette, renderer, state)
        r_wal = pywalfox.apply(palette, renderer, state)

    assert r_plasma.applied is False
    assert r_plasma.warnings
    assert (tmp_path / "schemes" / "Kameleon_B.colors").is_file()

    assert r_gtk4.applied is True
    assert r_gtk4.warnings
    css_text = (tmp_path / "gtk-4.0" / "gtk.css").read_text(encoding="utf-8")
    assert "@define-color window_bg_color #1e1e2e;" in css_text
    assert "@define-color accent_bg_color #cba6f7;" in css_text

    assert r_wal.applied is False
    assert r_wal.warnings
    wal_data = json.loads((tmp_path / "wal" / "colors.json").read_text(encoding="utf-8"))
    assert wal_data["special"]["background"] == "#1e1e2e"
    assert wal_data["special"]["foreground"] == "#f5f5f5"
    assert wal_data["colors"]["color0"] == "#1e1e2e"
    assert wal_data["colors"]["color1"] == "#cba6f7"
    assert wal_data["colors"]["color7"] == "#f5f5f5"
    assert wal_data["colors"]["color8"] == "#b8b8b8"
    assert wal_data["colors"]["color15"] == "#ffffff"
    assert len(wal_data["colors"]) == 16


def test_pywalfox_syncs_mode_and_uses_high_contrast_light_and_dark_slots(tmp_path: Path) -> None:
    renderer = TemplateRenderer()
    state = KameleonState()
    colors_path = tmp_path / "wal" / "colors.json"
    target = PywalfoxTarget(colors_json_path=colors_path)

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.targets.pywalfox.shutil.which", return_value="/usr/bin/pywalfox"),
        patch("kameleon.targets.pywalfox.subprocess.run", side_effect=fake_run),
    ):
        res_light = target.apply(get_preset("catppuccin-latte"), renderer, state)
        assert res_light.applied is True
        assert calls == [["/usr/bin/pywalfox", "light"], ["/usr/bin/pywalfox", "update"]]
        latte_wal = json.loads(colors_path.read_text(encoding="utf-8"))
        # pywalfox light mode uses color0 for dark text and distinct tinted light surfaces
        assert latte_wal["special"]["background"] == "#c6b5ea"
        assert latte_wal["special"]["foreground"] == "#181818"
        assert latte_wal["colors"]["color0"] == "#181818"
        assert latte_wal["colors"]["color7"] == "#b8a3e0"
        assert latte_wal["colors"]["color8"] == "#4a4a4a"
        assert latte_wal["colors"]["color15"] == "#d5c9ef"
        assert len({
            latte_wal["special"]["background"],
            latte_wal["colors"]["color7"],
            latte_wal["colors"]["color15"],
        }) == 3

        calls.clear()
        res_dark = target.apply(get_preset("catppuccin-mocha"), renderer, state)
        assert res_dark.applied is True
        assert calls == [["/usr/bin/pywalfox", "dark"], ["/usr/bin/pywalfox", "update"]]
        mocha_wal = json.loads(colors_path.read_text(encoding="utf-8"))
        assert mocha_wal["colors"]["color0"] == "#1e1e2e"
        assert mocha_wal["colors"]["color7"] == "#f5f5f5"
        assert mocha_wal["colors"]["color8"] == "#b8b8b8"
        assert mocha_wal["colors"]["color15"] == "#ffffff"


def test_pywalfox_light_presets_have_distinct_tinted_bodies_and_readable_text() -> None:
    from kameleon.contrast import contrast_ratio
    from kameleon.sources.presets import list_presets

    renderer = TemplateRenderer()
    light_presets = [p for p in list_presets() if p.mode == "light"]
    assert len(light_presets) == 12

    for meta in light_presets:
        wal = json.loads(renderer.render("pywal.json.j2", get_preset(meta.name)))
        bg = wal["special"]["background"]
        c7 = wal["colors"]["color7"]
        c15 = wal["colors"]["color15"]
        fg = wal["special"]["foreground"]
        c0 = wal["colors"]["color0"]

        assert len({bg, c7, c15}) == 3, f"{meta.name} collapsed light body slots: {bg}, {c7}, {c15}"
        for surface in (bg, c7, c15):
            assert contrast_ratio(surface, fg) >= 4.5
            assert contrast_ratio(surface, c0) >= 4.5


def test_engine_preset_and_mode_toggle_persists_state(tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    targets = [
        PlasmaTarget(schemes_dir=tmp_path / "schemes"),
        Gtk4Target(css_path=tmp_path / "gtk.css"),
        PywalfoxTarget(colors_json_path=tmp_path / "colors.json"),
    ]
    cfg = Config()

    with (
        patch("kameleon.targets.plasma.shutil.which", return_value=None),
        patch("kameleon.targets.gtk4.shutil.which", return_value=None),
        patch("kameleon.targets.pywalfox.shutil.which", return_value=None),
    ):
        palette, state, _ = apply_preset("catppuccin-mocha", config=cfg, state_path=state_file, targets=targets)
        assert palette.name == "catppuccin-mocha"
        assert state.mode == "dark"
        assert state.active_slot == "B"

        toggled_palette, toggled_state, _ = apply_mode("toggle", config=cfg, state_path=state_file, targets=targets)
        assert toggled_palette is not None
        assert toggled_palette.name == "catppuccin-latte"
        assert toggled_state.mode == "light"
        assert toggled_state.active_slot == "A"

    persisted = load_state(state_file)
    assert persisted.preset == "catppuccin-latte"
    assert persisted.mode == "light"
    assert persisted.active_slot == "A"


def test_systemd_unit_install_without_enable(tmp_path: Path) -> None:
    unit_path, warnings = install_systemd_service(unit_dir=tmp_path, enable_now=False)
    assert unit_path == tmp_path / "kameleon.service"
    assert unit_path.is_file()
    assert not warnings
    content = unit_path.read_text(encoding="utf-8")
    assert "ExecStart=" in content
    assert "kameleon" in content


def test_emacs_target_renders_valid_theme_and_reloads(tmp_path: Path) -> None:
    theme_file = tmp_path / "emacs" / "themes" / "kameleon-theme.el"
    target = EmacsTarget(theme_path=theme_file)
    renderer = TemplateRenderer()
    state = KameleonState()

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "t\n", "")

    with (
        patch("kameleon.targets.emacs.shutil.which", return_value="/usr/bin/emacsclient"),
        patch("kameleon.targets.emacs.subprocess.run", side_effect=fake_run),
    ):
        res_dark = target.apply(get_preset("catppuccin-mocha"), renderer, state)
        assert res_dark.applied is True
        assert not res_dark.warnings
        assert len(calls) == 1
        assert calls[0][0] == "/usr/bin/emacsclient"
        assert calls[0][1] == "--eval"
        assert "when (boundp 'doom-theme) (setq doom-theme 'kameleon)" in calls[0][2]
        assert "mapc #'disable-theme custom-enabled-themes" in calls[0][2]
        assert "load-theme 'kameleon t" in calls[0][2]
        assert "treemacs--setup-icon-background-colors" in calls[0][2]
        assert "centaur-tabs-headline-match" in calls[0][2]

        dark_el = theme_file.read_text(encoding="utf-8")
        assert "(deftheme kameleon" in dark_el
        assert '(bg "#1e1e2e")' in dark_el
        assert '(primary "#cba6f7")' in dark_el
        assert "`(treemacs-window-background-face" in dark_el
        assert "`(tab-line-tab-current" in dark_el
        assert "`(centaur-tabs-selected" in dark_el
        assert "'(frame-background-mode 'dark)" in dark_el
        assert "(provide-theme 'kameleon)" in dark_el
        assert dark_el.count("(") == dark_el.count(")")

        res_light = target.apply(get_preset("catppuccin-latte"), renderer, state)
        assert res_light.applied is True
        light_el = theme_file.read_text(encoding="utf-8")
        assert '(bg "#eff1f5")' in light_el
        assert "'(frame-background-mode 'light)" in light_el
        assert light_el.count("(") == light_el.count(")")


def test_emacs_target_handles_missing_server_and_binary_gracefully(tmp_path: Path) -> None:
    theme_file = tmp_path / "kameleon-theme.el"
    target = EmacsTarget(theme_path=theme_file)
    renderer = TemplateRenderer()
    palette = get_preset("catppuccin-mocha")
    state = KameleonState()

    with patch("kameleon.targets.emacs.shutil.which", return_value=None):
        res_no_bin = target.apply(palette, renderer, state)
        assert res_no_bin.applied is True
        assert not res_no_bin.warnings
        assert theme_file.is_file()

    def fake_no_server(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            cmd,
            1,
            "",
            "emacsclient: can't find socket; have you started the server?",
        )

    with (
        patch("kameleon.targets.emacs.shutil.which", return_value="/usr/bin/emacsclient"),
        patch("kameleon.targets.emacs.subprocess.run", side_effect=fake_no_server),
    ):
        res_no_srv = target.apply(palette, renderer, state)
        assert res_no_srv.applied is True
        assert not res_no_srv.warnings
        assert "no active Emacs server" in res_no_srv.message


def test_emacs_path_resolution(tmp_path: Path) -> None:
    home = tmp_path / "home"
    xdg = home / ".config"

    # defaults to xdg when neither exists
    assert resolve_emacs_theme_path(home=home, xdg_config_home=xdg) == xdg / "emacs" / "themes" / "kameleon-theme.el"

    # uses ~/.emacs.d if only legacy dir exists
    (home / ".emacs.d").mkdir(parents=True)
    assert resolve_emacs_theme_path(home=home, xdg_config_home=xdg) == home / ".emacs.d" / "themes" / "kameleon-theme.el"

    # prefers ~/.config/emacs when present
    (xdg / "emacs").mkdir(parents=True)
    assert resolve_emacs_theme_path(home=home, xdg_config_home=xdg) == xdg / "emacs" / "themes" / "kameleon-theme.el"

    # prefers ~/.doom.d over vanilla emacs when present
    (home / ".doom.d").mkdir(parents=True)
    assert resolve_emacs_theme_path(home=home, xdg_config_home=xdg) == home / ".doom.d" / "themes" / "kameleon-theme.el"

    # prefers ~/.config/doom over ~/.doom.d when present
    (xdg / "doom").mkdir(parents=True)
    assert resolve_emacs_theme_path(home=home, xdg_config_home=xdg) == xdg / "doom" / "themes" / "kameleon-theme.el"

    # explicit override always wins
    custom = tmp_path / "custom.el"
    assert resolve_emacs_theme_path(override=custom, home=home, xdg_config_home=xdg) == custom


def test_vesktop_target_renders_css_for_dark_and_light(tmp_path: Path) -> None:
    theme_file = tmp_path / "vesktop" / "themes" / "kameleon.theme.css"
    target = VesktopTarget(theme_path=theme_file)
    renderer = TemplateRenderer()
    state = KameleonState()

    res_dark = target.apply(get_preset("catppuccin-mocha"), renderer, state)
    assert res_dark.applied is True
    assert not res_dark.warnings
    dark_css = theme_file.read_text(encoding="utf-8")
    assert "@name Kameleon" in dark_css
    assert "color-scheme: dark;" in dark_css
    assert "--background-primary: #1e1e2e;" in dark_css
    assert "--bg-base-primary: #1e1e2e;" in dark_css
    assert "--text-primary: #f2f2f2;" in dark_css
    assert "--mention-foreground: #eeddff;" in dark_css
    assert "--brand-260: #eeddff;" in dark_css
    assert "--brand-500: #cba6f7;" in dark_css
    assert "--background-modifier-hover: rgba(" in dark_css

    res_light = target.apply(get_preset("catppuccin-latte"), renderer, state)
    assert res_light.applied is True
    light_css = theme_file.read_text(encoding="utf-8")
    assert "color-scheme: light;" in light_css
    assert "--background-primary: #eff1f5;" in light_css
    assert "--text-primary: #181818;" in light_css
    assert "--mention-foreground: #3c1275;" in light_css
    assert "--brand-260: #3c1275;" in light_css
    assert "--brand-500: #8839ef;" in light_css


def test_vesktop_path_resolution(tmp_path: Path) -> None:
    home = tmp_path / "home"
    xdg = home / ".config"

    # defaults to native xdg path when neither exists
    assert resolve_vesktop_theme_path(home=home, xdg_config_home=xdg) == xdg / "vesktop" / "themes" / "kameleon.theme.css"

    # detects flatpak install if native dir is absent
    flatpak = home / ".var" / "app" / "dev.vencord.Vesktop" / "config" / "vesktop"
    flatpak.mkdir(parents=True)
    assert resolve_vesktop_theme_path(home=home, xdg_config_home=xdg) == flatpak / "themes" / "kameleon.theme.css"

    # prefers native xdg dir when present
    (xdg / "vesktop").mkdir(parents=True)
    assert resolve_vesktop_theme_path(home=home, xdg_config_home=xdg) == xdg / "vesktop" / "themes" / "kameleon.theme.css"

    custom = tmp_path / "custom.css"
    assert resolve_vesktop_theme_path(override=custom, home=home, xdg_config_home=xdg) == custom


def test_default_targets_honors_emacs_and_vesktop_config(tmp_path: Path) -> None:
    emacs_out = tmp_path / "custom-emacs.el"
    vesktop_out = tmp_path / "custom-vesktop.css"
    cfg = Config(
        enable_plasma=False,
        enable_flatpak_kde=False,
        enable_gtk4=False,
        enable_pywalfox=False,
        enable_emacs=True,
        enable_vesktop=True,
        enable_fluxer=False,
        enable_ghostty=False,
        enable_konsole=False,
        enable_kwi=False,
        enable_kate=False,
        enable_godot=False,
        enable_aseprite=False,
        emacs_theme_path=str(emacs_out),
        vesktop_theme_path=str(vesktop_out),
    )
    targets = default_targets(cfg)
    assert [t.name for t in targets] == ["emacs", "vesktop"]
    assert isinstance(targets[0], EmacsTarget)
    assert targets[0].theme_path == emacs_out
    assert isinstance(targets[1], VesktopTarget)
    assert targets[1].theme_path == vesktop_out


def test_fluxer_target_renders_css_for_dark_and_light(tmp_path: Path) -> None:
    theme_file = tmp_path / "fluxer" / "themes" / "kameleon.css"
    target = FluxerTarget(theme_path=theme_file)
    renderer = TemplateRenderer()
    state = KameleonState()

    res_dark = target.apply(get_preset("catppuccin-mocha"), renderer, state)
    assert res_dark.applied is True
    assert not res_dark.warnings
    dark_css = theme_file.read_text(encoding="utf-8")
    assert "@name Kameleon" in dark_css
    assert "color-scheme: dark;" in dark_css
    assert "--background-primary: #1e1e2e;" in dark_css
    assert "--background-textarea: #242437;" in dark_css
    assert "--channel-header-background: #1e1e2e;" in dark_css
    assert "--guild-list-foreground: #313244;" in dark_css
    assert "--brand-primary: #cba6f7;" in dark_css
    assert "--text-primary: #f2f2f2;" in dark_css
    assert "--text-chat: #f2f2f2;" in dark_css
    assert "--text-chat-muted: #b8b8b8;" in dark_css
    assert "--icon-primary: #ffffff;" in dark_css
    assert "--status-online: #a6e3a1;" in dark_css
    assert "--background-modifier-hover: rgba(" in dark_css
    assert "[data-flx-mentioned]" in dark_css

    res_light = target.apply(get_preset("catppuccin-latte"), renderer, state)
    assert res_light.applied is True
    light_css = theme_file.read_text(encoding="utf-8")
    assert "color-scheme: light;" in light_css
    assert "--background-primary: #eff1f5;" in light_css
    assert "--guild-list-foreground: #ccd0da;" in light_css
    assert "--brand-primary: #8839ef;" in light_css
    assert "--text-primary: #181818;" in light_css
    assert "--text-chat: #181818;" in light_css
    assert "--text-chat-muted: #4a4a4a;" in light_css
    assert "--icon-primary: #111111;" in light_css


def test_fluxer_path_resolution(tmp_path: Path) -> None:
    home = tmp_path / "home"
    xdg = home / ".config"

    # defaults to native xdg path when neither exists
    assert resolve_fluxer_theme_path(home=home, xdg_config_home=xdg) == xdg / "fluxer" / "themes" / "kameleon.css"

    # detects flatpak install if native dir is absent
    flatpak_app = home / ".var" / "app" / "app.fluxer.Fluxer"
    flatpak_app.mkdir(parents=True)
    assert (
        resolve_fluxer_theme_path(home=home, xdg_config_home=xdg)
        == flatpak_app / "config" / "fluxer" / "themes" / "kameleon.css"
    )

    # prefers native xdg dir when present
    (xdg / "fluxer").mkdir(parents=True)
    assert resolve_fluxer_theme_path(home=home, xdg_config_home=xdg) == xdg / "fluxer" / "themes" / "kameleon.css"

    custom = tmp_path / "custom-fluxer.css"
    assert resolve_fluxer_theme_path(override=custom, home=home, xdg_config_home=xdg) == custom


def test_default_targets_honors_fluxer_config(tmp_path: Path) -> None:
    fluxer_out = tmp_path / "custom-fluxer.css"
    cfg = Config(
        enable_plasma=False,
        enable_flatpak_kde=False,
        enable_gtk4=False,
        enable_pywalfox=False,
        enable_emacs=False,
        enable_vesktop=False,
        enable_fluxer=True,
        enable_ghostty=False,
        enable_konsole=False,
        enable_kwi=False,
        enable_kate=False,
        enable_godot=False,
        enable_aseprite=False,
        fluxer_theme_path=str(fluxer_out),
    )
    targets = default_targets(cfg)
    assert [t.name for t in targets] == ["fluxer"]
    assert isinstance(targets[0], FluxerTarget)
    assert targets[0].theme_path == fluxer_out


def test_ghostty_target_renders_theme_and_reloads(tmp_path: Path) -> None:
    theme_file = tmp_path / "ghostty" / "themes" / "kameleon"
    target = GhosttyTarget(theme_path=theme_file)
    renderer = TemplateRenderer()
    state = KameleonState()

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.targets.ghostty.shutil.which", return_value="/usr/bin/pkill"),
        patch("kameleon.targets.ghostty.subprocess.run", side_effect=fake_run),
    ):
        res_dark = target.apply(get_preset("catppuccin-mocha"), renderer, state)
        assert res_dark.applied is True
        assert not res_dark.warnings
        assert calls == [["/usr/bin/pkill", "-USR2", "-x", "ghostty"]]

        dark_conf = theme_file.read_text(encoding="utf-8")
        assert "background = #1e1e2e" in dark_conf
        assert "foreground = #cdd6f4" in dark_conf
        assert "cursor-color = #cba6f7" in dark_conf
        assert "cursor-text = #11111b" in dark_conf
        assert "selection-background = #453459" in dark_conf
        assert "selection-foreground = #eeddff" in dark_conf
        assert "palette = 0=#45475a" in dark_conf
        assert "palette = 1=#f38ba8" in dark_conf
        assert "palette = 15=#a6adc8" in dark_conf

        res_light = target.apply(get_preset("catppuccin-latte"), renderer, state)
        assert res_light.applied is True
        light_conf = theme_file.read_text(encoding="utf-8")
        assert "background = #eff1f5" in light_conf
        assert "foreground = #4c4f69" in light_conf
        assert "cursor-color = #8839ef" in light_conf
        assert "palette = 0=#5c5f77" in light_conf
        assert "palette = 15=#bcc0cc" in light_conf


def test_ghostty_target_handles_not_running_and_missing_pkill(tmp_path: Path) -> None:
    theme_file = tmp_path / "kameleon"
    target = GhosttyTarget(theme_path=theme_file)
    renderer = TemplateRenderer()
    palette = get_preset("catppuccin-mocha")
    state = KameleonState()

    with patch("kameleon.targets.ghostty.shutil.which", return_value=None):
        res_no_bin = target.apply(palette, renderer, state)
        assert res_no_bin.applied is True
        assert not res_no_bin.warnings
        assert theme_file.is_file()

    def fake_not_running(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 1, "", "")

    with (
        patch("kameleon.targets.ghostty.shutil.which", return_value="/usr/bin/pkill"),
        patch("kameleon.targets.ghostty.subprocess.run", side_effect=fake_not_running),
    ):
        res_not_running = target.apply(palette, renderer, state)
        assert res_not_running.applied is True
        assert not res_not_running.warnings
        assert "Ghostty not running" in res_not_running.message


def test_ghostty_path_resolution(tmp_path: Path) -> None:
    home = tmp_path / "home"
    xdg = home / ".config"

    assert resolve_ghostty_theme_path(home=home, xdg_config_home=xdg) == xdg / "ghostty" / "themes" / "kameleon"

    custom = tmp_path / "custom-ghostty"
    assert resolve_ghostty_theme_path(override=custom, home=home, xdg_config_home=xdg) == custom


def test_konsole_target_renders_colorscheme_for_dark_and_light(tmp_path: Path) -> None:
    scheme_file = tmp_path / "konsole" / "Kameleon.colorscheme"
    target = KonsoleTarget(scheme_path=scheme_file)
    renderer = TemplateRenderer()
    state = KameleonState()

    res_dark = target.apply(get_preset("catppuccin-mocha"), renderer, state)
    assert res_dark.applied is True
    assert not res_dark.warnings
    dark_scheme = scheme_file.read_text(encoding="utf-8")
    assert "[Background]\nColor=30,30,46" in dark_scheme
    assert "[Foreground]\nColor=205,214,244" in dark_scheme
    assert "[Color0]\nColor=69,71,90" in dark_scheme
    assert "[Color0Intense]\nColor=88,91,112" in dark_scheme
    assert "[Color1]\nColor=243,139,168" in dark_scheme
    assert "[Color7Intense]\nColor=166,173,200" in dark_scheme
    assert "Description=Kameleon" in dark_scheme

    res_light = target.apply(get_preset("catppuccin-latte"), renderer, state)
    assert res_light.applied is True
    light_scheme = scheme_file.read_text(encoding="utf-8")
    assert "[Background]\nColor=239,241,245" in light_scheme
    assert "[Foreground]\nColor=76,79,105" in light_scheme
    assert "[Color0]\nColor=92,95,119" in light_scheme
    assert "[Color7Intense]\nColor=188,192,204" in light_scheme


def test_konsole_path_resolution(tmp_path: Path) -> None:
    home = tmp_path / "home"
    data = home / ".local" / "share"

    assert resolve_konsole_scheme_path(home=home, xdg_data_home=data) == data / "konsole" / "Kameleon.colorscheme"

    custom = tmp_path / "Custom.colorscheme"
    assert resolve_konsole_scheme_path(override=custom, home=home, xdg_data_home=data) == custom


def test_default_targets_honors_ghostty_and_konsole_config(tmp_path: Path) -> None:
    ghostty_out = tmp_path / "custom-ghostty"
    konsole_out = tmp_path / "Custom.colorscheme"
    cfg = Config(
        enable_plasma=False,
        enable_flatpak_kde=False,
        enable_gtk4=False,
        enable_pywalfox=False,
        enable_emacs=False,
        enable_vesktop=False,
        enable_fluxer=False,
        enable_ghostty=True,
        enable_konsole=True,
        enable_kwi=False,
        enable_kate=False,
        enable_godot=False,
        enable_aseprite=False,
        ghostty_theme_path=str(ghostty_out),
        konsole_scheme_path=str(konsole_out),
    )
    targets = default_targets(cfg)
    assert [t.name for t in targets] == ["ghostty", "konsole"]
    assert isinstance(targets[0], GhosttyTarget)
    assert targets[0].theme_path == ghostty_out
    assert isinstance(targets[1], KonsoleTarget)
    assert targets[1].scheme_path == konsole_out


def test_auto_wallpaper_toggle_and_preset_disables_auto(tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    wall_file = tmp_path / "wall.png"
    wall_file.write_bytes(b"png")
    targets = [Gtk4Target(css_path=tmp_path / "gtk.css")]
    cfg = Config()
    fake_palette = get_preset("catppuccin-mocha").model_copy(
        update={"name": "wallpaper-wall", "source": "wallpaper", "wallpaper": str(wall_file)}
    )

    with (
        patch("kameleon.targets.gtk4.shutil.which", return_value=None),
        patch("kameleon.engine.extract_from_wallpaper", return_value=fake_palette),
    ):
        # manual wallpaper apply leaves auto_wallpaper off by default
        _, manual_state, _ = apply_wallpaper(wall_file, config=cfg, state_path=state_file, targets=targets)
        assert manual_state.source == "wallpaper"
        assert manual_state.auto_wallpaper is False

        # toggling auto on applies the wallpaper and persists auto_wallpaper=True
        palette, on_state, _ = set_auto_wallpaper(
            "toggle", wallpaper_path=wall_file, config=cfg, state_path=state_file, targets=targets
        )
        assert palette is not None
        assert on_state.auto_wallpaper is True
        assert load_state(state_file).auto_wallpaper is True

        # switching to a static preset disables auto_wallpaper
        _, preset_state, _ = apply_preset("catppuccin-mocha", config=cfg, state_path=state_file, targets=targets)
        assert preset_state.source == "preset"
        assert preset_state.auto_wallpaper is False
        assert load_state(state_file).auto_wallpaper is False

        # enabling then turning off persists False
        _, enabled_state, _ = set_auto_wallpaper(
            "on", wallpaper_path=wall_file, config=cfg, state_path=state_file, targets=targets
        )
        assert enabled_state.auto_wallpaper is True
        off_palette, off_state, off_results = set_auto_wallpaper(
            "off", wallpaper_path=wall_file, config=cfg, state_path=state_file, targets=targets
        )
        assert off_palette is None
        assert off_results == []
        assert off_state.auto_wallpaper is False
        assert load_state(state_file).auto_wallpaper is False


def test_daemon_only_applies_wallpaper_changes_when_auto_enabled(tmp_path: Path) -> None:
    appletsrc = tmp_path / "plasma-org.kde.plasma.desktop-appletsrc"
    wall1 = tmp_path / "wall1.png"
    wall2 = tmp_path / "wall2.png"
    wall1.write_bytes(b"1")
    wall2.write_bytes(b"2")

    appletsrc.write_text(
        f"[Containments][1][Wallpaper][org.kde.image][General]\nImage={wall1}\n",
        encoding="utf-8",
    )
    daemon = KameleonDaemon(config=Config(), appletsrc_path=appletsrc, socket_path=tmp_path / "k.sock")

    # update wallpaper in appletsrc while auto_wallpaper is False
    appletsrc.write_text(
        f"[Containments][1][Wallpaper][org.kde.image][General]\nImage={wall2}\n",
        encoding="utf-8",
    )
    with (
        patch("kameleon.daemon.load_state", return_value=KameleonState(source="wallpaper", auto_wallpaper=False)),
        patch("kameleon.daemon.apply_wallpaper") as mock_apply,
    ):
        daemon.handle_wallpaper_change()
        mock_apply.assert_not_called()

    # now enable auto_wallpaper and switch back to wall1
    appletsrc.write_text(
        f"[Containments][1][Wallpaper][org.kde.image][General]\nImage={wall1}\n",
        encoding="utf-8",
    )
    with (
        patch("kameleon.daemon.load_state", return_value=KameleonState(source="wallpaper", mode="dark", auto_wallpaper=True)),
        patch("kameleon.daemon.apply_wallpaper") as mock_apply,
    ):
        daemon.handle_wallpaper_change()
        mock_apply.assert_called_once_with(str(wall1), mode="dark", config=daemon.config, auto_wallpaper=True)


def test_flatpak_kde_target_applies_override_syncs_kdeglobals_and_emits_dbus(tmp_path: Path) -> None:
    kdeglobals = tmp_path / "config" / "kdeglobals"
    kdeglobals.parent.mkdir(parents=True)
    kdeglobals.write_text("[General]\nColorScheme=Kameleon_B\n[Colors:Window]\nBackgroundNormal=30,30,46\n", encoding="utf-8")

    overrides_path = tmp_path / "flatpak" / "overrides" / "global"
    var_app_dir = tmp_path / "var" / "app"
    shared_xdg_dir = tmp_path / "config" / "kameleon" / "flatpak-xdg"
    target = FlatpakKdeTarget(
        kdeglobals_path=kdeglobals,
        overrides_path=overrides_path,
        var_app_dir=var_app_dir,
        shared_xdg_dir=shared_xdg_dir,
    )
    renderer = TemplateRenderer()
    palette = get_preset("catppuccin-mocha")
    state = KameleonState()

    calls: list[list[str]] = []

    def fake_which(name: str) -> str | None:
        return {
            "flatpak": "/usr/bin/flatpak",
            "dbus-send": "/usr/bin/dbus-send",
            "gdbus": "/usr/bin/gdbus",
        }.get(name)

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if cmd[:2] == ["/usr/bin/flatpak", "list"]:
            stdout = (
                "org.kde.marknote\torg.kde.Platform/x86_64/6.11\n"
                "org.qbittorrent.qBittorrent\torg.kde.Platform/x86_64/6.11\n"
                "org.gnome.Epiphany\torg.gnome.Platform/x86_64/51\n"
                "dev.vencord.Vesktop\torg.freedesktop.Platform/x86_64/26.08\n"
            )
            return subprocess.CompletedProcess(cmd, 0, stdout, "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.targets.flatpak_kde.shutil.which", side_effect=fake_which),
        patch("kameleon.targets.flatpak_kde.subprocess.run", side_effect=fake_run),
    ):
        res = target.apply(palette, renderer, state)

    assert res.applied is True
    assert not res.warnings
    assert "synced 2 KDE Flatpak app(s)" in res.message
    assert "restart already-open KDE Flatpak apps once" in res.message

    assert calls[0] == [
        "/usr/bin/flatpak",
        "override",
        "--user",
        "--nofilesystem=xdg-config/kdeglobals",
        "--filesystem=xdg-data/color-schemes:ro",
        "--filesystem=xdg-config/kameleon/flatpak-xdg:ro",
        f"--env=XDG_CONFIG_DIRS=/app/etc/xdg:{shared_xdg_dir}:/etc/xdg",
    ]
    assert calls[1] == ["/usr/bin/flatpak", "list", "--app", "--columns=application,runtime"]
    assert calls[2][0] == "/usr/bin/dbus-send"
    assert "org.kde.KGlobalSettings.notifyChange" in calls[2]
    assert calls[3][0] == "/usr/bin/gdbus"
    assert "org.kde.kconfig.notify.ConfigChanged" in calls[3]

    assert (shared_xdg_dir / "kdeglobals").read_text(encoding="utf-8") == kdeglobals.read_text(encoding="utf-8")
    assert (var_app_dir / "org.kde.marknote" / "config" / "kdeglobals").read_text(encoding="utf-8") == kdeglobals.read_text(encoding="utf-8")
    assert (var_app_dir / "org.qbittorrent.qBittorrent" / "config" / "kdeglobals").read_text(encoding="utf-8") == kdeglobals.read_text(encoding="utf-8")
    assert not (var_app_dir / "org.gnome.Epiphany").exists()
    assert not (var_app_dir / "dev.vencord.Vesktop").exists()


def test_flatpak_kde_target_skips_override_when_already_configured(tmp_path: Path) -> None:
    kdeglobals = tmp_path / "kdeglobals"
    kdeglobals.write_text("[General]\nColorScheme=Kameleon_A\n", encoding="utf-8")

    shared_xdg_dir = tmp_path / "config" / "kameleon" / "flatpak-xdg"
    overrides_path = tmp_path / "overrides" / "global"
    overrides_path.parent.mkdir(parents=True)
    overrides_path.write_text(
        "[Context]\n"
        "filesystems=xdg-config/gtk-4.0:ro;!xdg-config/kdeglobals;xdg-data/color-schemes:ro;xdg-config/kameleon/flatpak-xdg:ro;\n"
        "\n"
        "[Environment]\n"
        f"XDG_CONFIG_DIRS=/app/etc/xdg:{shared_xdg_dir}:/etc/xdg\n",
        encoding="utf-8",
    )
    assert has_flatpak_kde_override(overrides_path, shared_xdg_dir) is True

    var_app_dir = tmp_path / "var" / "app"
    target = FlatpakKdeTarget(
        kdeglobals_path=kdeglobals,
        overrides_path=overrides_path,
        var_app_dir=var_app_dir,
        shared_xdg_dir=shared_xdg_dir,
    )
    renderer = TemplateRenderer()
    palette = get_preset("catppuccin-latte")
    state = KameleonState()

    calls: list[list[str]] = []

    def fake_which(name: str) -> str | None:
        return {"flatpak": "/usr/bin/flatpak", "dbus-send": "/usr/bin/dbus-send", "gdbus": "/usr/bin/gdbus"}.get(name)

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if cmd[:2] == ["/usr/bin/flatpak", "list"]:
            return subprocess.CompletedProcess(cmd, 0, "org.kde.kolourpaint\torg.kde.Platform/x86_64/6.11\n", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.targets.flatpak_kde.shutil.which", side_effect=fake_which),
        patch("kameleon.targets.flatpak_kde.subprocess.run", side_effect=fake_run),
    ):
        res = target.apply(palette, renderer, state)

    assert res.applied is True
    assert not res.warnings
    assert res.message == "synced 1 KDE Flatpak app(s)"
    assert all(cmd[:2] != ["/usr/bin/flatpak", "override"] for cmd in calls)


def test_flatpak_kde_sync_only_if_changed_and_preserves_existing_xdg_config_dirs(tmp_path: Path) -> None:
    kdeglobals = tmp_path / "kdeglobals"
    kdeglobals.write_text("[General]\nColorScheme=Kameleon_A\n", encoding="utf-8")

    shared_xdg_dir = tmp_path / "config" / "kameleon" / "flatpak-xdg"
    overrides_path = tmp_path / "overrides" / "global"
    overrides_path.parent.mkdir(parents=True)
    overrides_path.write_text(
        "[Context]\nfilesystems=!xdg-config/kdeglobals;xdg-data/color-schemes:ro;\n"
        "[Environment]\nXDG_CONFIG_DIRS=/app/etc/xdg:/custom/xdg:/etc/xdg\n",
        encoding="utf-8",
    )
    assert has_flatpak_kde_override(overrides_path, shared_xdg_dir) is False

    var_app_dir = tmp_path / "var" / "app"
    target = FlatpakKdeTarget(
        kdeglobals_path=kdeglobals,
        overrides_path=overrides_path,
        var_app_dir=var_app_dir,
        shared_xdg_dir=shared_xdg_dir,
    )

    calls: list[list[str]] = []

    def fake_which(name: str) -> str | None:
        return {"flatpak": "/usr/bin/flatpak", "dbus-send": "/usr/bin/dbus-send", "gdbus": "/usr/bin/gdbus"}.get(name)

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if cmd[:2] == ["/usr/bin/flatpak", "list"]:
            return subprocess.CompletedProcess(cmd, 0, "org.kde.drawy\torg.kde.Platform/x86_64/6.11\n", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.targets.flatpak_kde.shutil.which", side_effect=fake_which),
        patch("kameleon.targets.flatpak_kde.subprocess.run", side_effect=fake_run),
    ):
        res1 = target.sync(emit_signals=True, only_if_changed=True)
        assert res1.applied is True
        assert f"--env=XDG_CONFIG_DIRS=/app/etc/xdg:{shared_xdg_dir}:/custom/xdg:/etc/xdg" in calls[0]

        # simulate override now present; second sync with unchanged files skips dbus reload signals
        overrides_path.write_text(
            "[Context]\n"
            "filesystems=!xdg-config/kdeglobals;xdg-data/color-schemes:ro;xdg-config/kameleon/flatpak-xdg:ro;\n"
            "[Environment]\n"
            f"XDG_CONFIG_DIRS=/app/etc/xdg:{shared_xdg_dir}:/custom/xdg:/etc/xdg\n",
            encoding="utf-8",
        )
        calls.clear()
        res2 = target.sync(emit_signals=True, only_if_changed=True)
        assert res2.applied is True
        assert "already up to date" in res2.message
        assert calls == [["/usr/bin/flatpak", "list", "--app", "--columns=application,runtime"]]


def test_daemon_sync_flatpak_kde_respects_config_toggle(tmp_path: Path) -> None:
    appletsrc = tmp_path / "plasma-org.kde.plasma.desktop-appletsrc"
    appletsrc.write_text("", encoding="utf-8")

    target = FlatpakKdeTarget(
        kdeglobals_path=tmp_path / "kdeglobals",
        overrides_path=tmp_path / "global",
        var_app_dir=tmp_path / "var" / "app",
        shared_xdg_dir=tmp_path / "flatpak-xdg",
    )

    daemon_disabled = KameleonDaemon(
        config=Config(enable_flatpak_kde=False),
        appletsrc_path=appletsrc,
        socket_path=tmp_path / "k1.sock",
        flatpak_target=target,
        flatpak_app_dirs=[],
    )
    with patch.object(target, "sync") as mock_sync:
        daemon_disabled.sync_flatpak_kde()
        mock_sync.assert_not_called()

    daemon_enabled = KameleonDaemon(
        config=Config(enable_flatpak_kde=True),
        appletsrc_path=appletsrc,
        socket_path=tmp_path / "k2.sock",
        flatpak_target=target,
        flatpak_app_dirs=[],
    )
    with patch.object(target, "sync") as mock_sync:
        daemon_enabled.sync_flatpak_kde(only_if_changed=True)
        mock_sync.assert_called_once_with(emit_signals=True, only_if_changed=True)


def test_flatpak_kde_target_handles_missing_flatpak_and_missing_kdeglobals(tmp_path: Path) -> None:
    renderer = TemplateRenderer()
    palette = get_preset("catppuccin-mocha")
    state = KameleonState()

    target = FlatpakKdeTarget(
        kdeglobals_path=tmp_path / "missing-kdeglobals",
        overrides_path=tmp_path / "overrides" / "global",
        var_app_dir=tmp_path / "var" / "app",
        shared_xdg_dir=tmp_path / "flatpak-xdg",
    )

    with patch("kameleon.targets.flatpak_kde.shutil.which", return_value=None):
        res_no_flatpak = target.apply(palette, renderer, state)
    assert res_no_flatpak.applied is True
    assert not res_no_flatpak.warnings
    assert "skipped" in res_no_flatpak.message

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        if cmd[:2] == ["/usr/bin/flatpak", "list"]:
            return subprocess.CompletedProcess(cmd, 0, "org.kde.marknote\torg.kde.Platform/x86_64/6.11\n", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.targets.flatpak_kde.shutil.which", return_value="/usr/bin/flatpak"),
        patch("kameleon.targets.flatpak_kde.subprocess.run", side_effect=fake_run),
    ):
        res_no_kdeglobals = target.apply(palette, renderer, state)
    assert res_no_kdeglobals.applied is False
    assert res_no_kdeglobals.warnings
    assert "host kdeglobals missing" in res_no_kdeglobals.message


def test_default_targets_honors_flatpak_kde_config() -> None:
    cfg_enabled = Config(
        enable_plasma=True,
        enable_flatpak_kde=True,
        enable_gtk4=False,
        enable_pywalfox=False,
        enable_emacs=False,
        enable_vesktop=False,
        enable_fluxer=False,
        enable_ghostty=False,
        enable_konsole=False,
        enable_kwi=False,
        enable_kate=False,
        enable_godot=False,
        enable_aseprite=False,
    )
    targets = default_targets(cfg_enabled)
    assert [t.name for t in targets] == ["plasma", "flatpak-kde"]
    assert isinstance(targets[1], FlatpakKdeTarget)

    cfg_disabled = cfg_enabled.model_copy(update={"enable_flatpak_kde": False})
    assert [t.name for t in default_targets(cfg_disabled)] == ["plasma"]


def test_kate_target_renders_valid_json_for_dark_and_light(tmp_path: Path) -> None:
    theme_file = tmp_path / "org.kde.syntax-highlighting" / "themes" / "kameleon.theme"
    target = KateTarget(theme_path=theme_file)
    renderer = TemplateRenderer()
    state = KameleonState()

    res_dark = target.apply(get_preset("catppuccin-mocha"), renderer, state)
    assert res_dark.applied is True
    assert not res_dark.warnings
    dark_data = json.loads(theme_file.read_text(encoding="utf-8"))
    assert dark_data["metadata"]["name"] == "Kameleon"
    assert len(dark_data["editor-colors"]) == 28
    assert len(dark_data["text-styles"]) == 31
    assert dark_data["editor-colors"]["BackgroundColor"] == "#1e1e2e"
    assert dark_data["editor-colors"]["TextSelection"] == "#453459"
    assert dark_data["editor-colors"]["CurrentLineNumber"] == "#cba6f7"
    assert dark_data["text-styles"]["Normal"]["text-color"] == "#cdd6f4"
    assert dark_data["text-styles"]["Keyword"]["text-color"] == "#cba6f7"
    assert dark_data["text-styles"]["Keyword"]["bold"] is True
    assert dark_data["text-styles"]["Comment"]["italic"] is True
    assert dark_data["text-styles"]["String"]["text-color"] == "#a6e3a1"

    res_light = target.apply(get_preset("catppuccin-latte"), renderer, state)
    assert res_light.applied is True
    light_data = json.loads(theme_file.read_text(encoding="utf-8"))
    assert light_data["metadata"]["name"] == "Kameleon"
    assert light_data["editor-colors"]["BackgroundColor"] == "#eff1f5"
    assert light_data["editor-colors"]["CurrentLineNumber"] == "#8839ef"
    assert light_data["text-styles"]["Normal"]["text-color"] == "#4c4f69"
    assert light_data["text-styles"]["Keyword"]["text-color"] == "#8839ef"


def test_kate_path_resolution(tmp_path: Path) -> None:
    home = tmp_path / "home"
    data = home / ".local" / "share"

    # defaults to native xdg data path when neither exists
    assert (
        resolve_kate_theme_path(home=home, xdg_data_home=data)
        == data / "org.kde.syntax-highlighting" / "themes" / "kameleon.theme"
    )

    # detects flatpak install if native dir is absent
    flatpak_app = home / ".var" / "app" / "org.kde.kate"
    flatpak_app.mkdir(parents=True)
    assert (
        resolve_kate_theme_path(home=home, xdg_data_home=data)
        == flatpak_app / "data" / "org.kde.syntax-highlighting" / "themes" / "kameleon.theme"
    )

    # prefers native xdg dir when present
    (data / "org.kde.syntax-highlighting").mkdir(parents=True)
    assert (
        resolve_kate_theme_path(home=home, xdg_data_home=data)
        == data / "org.kde.syntax-highlighting" / "themes" / "kameleon.theme"
    )

    custom = tmp_path / "custom.theme"
    assert resolve_kate_theme_path(override=custom, home=home, xdg_data_home=data) == custom


def test_default_targets_honors_kate_config(tmp_path: Path) -> None:
    kate_out = tmp_path / "custom.theme"
    cfg = Config(
        enable_plasma=False,
        enable_flatpak_kde=False,
        enable_gtk4=False,
        enable_pywalfox=False,
        enable_emacs=False,
        enable_vesktop=False,
        enable_fluxer=False,
        enable_ghostty=False,
        enable_konsole=False,
        enable_kwi=False,
        enable_kate=True,
        enable_godot=False,
        enable_aseprite=False,
        kate_theme_path=str(kate_out),
    )
    targets = default_targets(cfg)
    assert [t.name for t in targets] == ["kate"]
    assert isinstance(targets[0], KateTarget)
    assert targets[0].theme_path == kate_out


def test_kwi_target_renders_dark_and_light_schemes(tmp_path: Path) -> None:
    scheme_file = tmp_path / "Kameleon.colorscheme"
    target = KwiTarget(scheme_path=scheme_file)
    renderer = TemplateRenderer()
    state = KameleonState()

    res_dark = target.apply(get_preset("catppuccin-mocha"), renderer, state)
    assert res_dark.applied is True
    dark_text = scheme_file.read_text(encoding="utf-8")
    assert "[General]\nDescription=Kameleon\n" in dark_text
    assert "[Background]\nColor=30,30,46\n" in dark_text
    assert "[Foreground]\nColor=205,214,244\n" in dark_text
    assert "[Color0]\nColor=" in dark_text
    assert "[Color7Intense]\nColor=" in dark_text

    res_light = target.apply(get_preset("catppuccin-latte"), renderer, state)
    assert res_light.applied is True
    light_text = scheme_file.read_text(encoding="utf-8")
    assert "[Background]\nColor=239,241,245\n" in light_text
    assert "[Foreground]\nColor=76,79,105\n" in light_text


def test_kwi_path_resolution(tmp_path: Path) -> None:
    home = tmp_path / "home"
    data = home / ".local" / "share"
    cfg = home / ".config"
    sys_flatpak = tmp_path / "var" / "lib" / "flatpak"

    flatpak_expected = (
        home / ".var" / "app" / "org.kde.kwi" / "data" / "kwi" / "color-schemes" / "user" / "Kameleon.colorscheme"
    )
    native_expected = data / "kwi" / "color-schemes" / "user" / "Kameleon.colorscheme"

    # defaults to flatpak path when neither install exists
    assert resolve_kwi_scheme_paths(
        home=home,
        xdg_data_home=data,
        xdg_config_home=cfg,
        system_flatpak_dir=sys_flatpak,
        check_path_binary=False,
    ) == [flatpak_expected]

    # detects flatpak install
    (home / ".var" / "app" / "org.kde.kwi").mkdir(parents=True)
    assert resolve_kwi_scheme_paths(
        home=home,
        xdg_data_home=data,
        xdg_config_home=cfg,
        system_flatpak_dir=sys_flatpak,
        check_path_binary=False,
    ) == [flatpak_expected]

    # detects both flatpak and native when kwiterminalrc or binary exists
    cfg.mkdir(parents=True)
    (cfg / "kwiterminalrc").write_text("[Appearance]\n", encoding="utf-8")
    assert resolve_kwi_scheme_paths(
        home=home,
        xdg_data_home=data,
        xdg_config_home=cfg,
        system_flatpak_dir=sys_flatpak,
        check_path_binary=False,
    ) == [flatpak_expected, native_expected]

    # explicit override returns only that path
    custom = tmp_path / "custom.colorscheme"
    assert resolve_kwi_scheme_paths(override=custom, home=home, xdg_data_home=data) == [custom]


def test_default_targets_honors_kwi_config(tmp_path: Path) -> None:
    kwi_out = tmp_path / "Kameleon.colorscheme"
    cfg = Config(
        enable_plasma=False,
        enable_flatpak_kde=False,
        enable_gtk4=False,
        enable_pywalfox=False,
        enable_emacs=False,
        enable_vesktop=False,
        enable_fluxer=False,
        enable_ghostty=False,
        enable_konsole=False,
        enable_kwi=True,
        enable_kate=False,
        enable_godot=False,
        enable_aseprite=False,
        kwi_scheme_path=str(kwi_out),
    )
    targets = default_targets(cfg)
    assert [t.name for t in targets] == ["kwi"]
    assert isinstance(targets[0], KwiTarget)
    assert targets[0].scheme_paths == [kwi_out]


def test_godot_target_writes_tet_and_patches_editor_settings(tmp_path: Path) -> None:
    godot_dir = tmp_path / "godot"
    godot_dir.mkdir(parents=True)

    # settings file with Kameleon selected as script editor color theme
    settings_44 = godot_dir / "editor_settings-4.4.tres"
    settings_44.write_text(
        '[gd_resource type="EditorSettings" format=3]\n\n'
        "[resource]\n"
        'interface/theme/preset = "Default"\n'
        "interface/theme/base_color = Color(0.2, 0.2, 0.2, 1)\n"
        'text_editor/theme/color_theme = "Kameleon"\n'
        "text_editor/theme/highlighting/keyword_color = Color(0, 0, 0, 1)\n"
        "run/window_placement/rect = 1\n",
        encoding="utf-8",
    )

    # godot 4.6+ settings file uses interface/theme/color_preset
    settings_46 = godot_dir / "editor_settings-4.6.tres"
    settings_46.write_text(
        '[gd_resource type="EditorSettings" format=3]\n\n'
        "[resource]\n"
        'interface/theme/color_preset = "Default"\n'
        'text_editor/theme/color_theme = "Kameleon"\n',
        encoding="utf-8",
    )

    # older settings file using a different script editor theme
    settings_40 = godot_dir / "editor_settings-4.tres"
    settings_40.write_text(
        '[gd_resource type="EditorSettings" format=3]\n\n'
        "[resource]\n"
        'text_editor/theme/color_theme = "Default"\n'
        "text_editor/theme/highlighting/keyword_color = Color(0.1, 0.2, 0.3, 1)\n",
        encoding="utf-8",
    )

    target = GodotTarget(config_dir=godot_dir, cache_path=tmp_path / "godot-theme.json")
    renderer = TemplateRenderer()
    state = KameleonState()

    mocha = get_preset("catppuccin-mocha")
    res_dark = target.apply(mocha, renderer, state)
    assert res_dark.applied is True
    assert not res_dark.warnings
    assert "patched 3 editor_settings file(s)" in res_dark.message

    tet_path = godot_dir / "text_editor_themes" / "Kameleon.tet"
    tet_text = tet_path.read_text(encoding="utf-8")
    assert "[color_theme]" in tet_text
    assert 'background_color="1e1e2eff"' in tet_text
    assert 'keyword_color="cba6f7ff"' in tet_text
    assert 'string_color="a6e3a1ff"' in tet_text
    assert 'gdscript/annotation_color=' in tet_text

    # 4.4 gets UI colors, contrast/saturation, and synced highlighting while preserving unrelated keys
    patched_44 = settings_44.read_text(encoding="utf-8")
    assert 'interface/theme/preset = "Custom"' in patched_44
    assert f"interface/theme/base_color = {hex_to_godot_color(mocha.material.background)}" in patched_44
    assert f"interface/theme/accent_color = {hex_to_godot_color(mocha.material.primary)}" in patched_44
    assert "interface/theme/contrast = 0.2" in patched_44
    assert "interface/theme/icon_saturation = 0.6" in patched_44
    assert 'text_editor/theme/color_theme = "Kameleon"' in patched_44
    assert f"text_editor/theme/highlighting/keyword_color = {hex_to_godot_color(mocha.material.primary)}" in patched_44
    assert f"text_editor/theme/highlighting/background_color = {hex_to_godot_color(mocha.material.background)}" in patched_44
    assert f"text_editor/theme/highlighting/string_placeholder_color = {hex_to_godot_color(mocha.ansi.color3)}" in patched_44
    assert "run/window_placement/rect = 1" in patched_44

    # 4.6+ uses interface/theme/color_preset instead of interface/theme/preset
    patched_46 = settings_46.read_text(encoding="utf-8")
    assert 'interface/theme/color_preset = "Custom"' in patched_46
    assert "interface/theme/preset =" not in patched_46
    assert f"interface/theme/base_color = {hex_to_godot_color(mocha.material.background)}" in patched_46
    assert f"interface/theme/accent_color = {hex_to_godot_color(mocha.material.primary)}" in patched_46
    assert "interface/theme/contrast = 0.2" in patched_46
    assert "interface/theme/icon_saturation = 0.6" in patched_46
    assert f"text_editor/theme/highlighting/keyword_color = {hex_to_godot_color(mocha.material.primary)}" in patched_46

    # 4.0 also gets auto-selected to Kameleon and synced
    patched_40 = settings_40.read_text(encoding="utf-8")
    assert 'interface/theme/preset = "Custom"' in patched_40
    assert 'text_editor/theme/color_theme = "Kameleon"' in patched_40
    assert f"interface/theme/base_color = {hex_to_godot_color(mocha.material.background)}" in patched_40
    assert f"interface/theme/accent_color = {hex_to_godot_color(mocha.material.primary)}" in patched_40
    assert f"text_editor/theme/highlighting/keyword_color = {hex_to_godot_color(mocha.material.primary)}" in patched_40

    # switching to a light preset updates both .tet and .tres files (including light contrast/saturation)
    latte = get_preset("catppuccin-latte")
    res_light = target.apply(latte, renderer, state)
    assert res_light.applied is True
    assert 'background_color="eff1f5ff"' in tet_path.read_text(encoding="utf-8")
    light_46 = settings_46.read_text(encoding="utf-8")
    assert f"interface/theme/base_color = {hex_to_godot_color(latte.material.background)}" in light_46
    assert f"interface/theme/accent_color = {hex_to_godot_color(latte.material.primary)}" in light_46
    assert "interface/theme/contrast = 0.06" in light_46
    assert "interface/theme/icon_saturation = 1.0" in light_46

    # fresh directory with no editor_settings-4*.tres still succeeds cleanly
    fresh_dir = tmp_path / "fresh-godot"
    fresh_res = GodotTarget(
        config_dir=fresh_dir,
        cache_path=tmp_path / "fresh-godot-theme.json",
    ).apply(mocha, renderer, state)
    assert fresh_res.applied is True
    assert not fresh_res.warnings
    assert "no editor_settings-4*.tres found" in fresh_res.message
    assert (fresh_dir / "text_editor_themes" / "Kameleon.tet").is_file()


def test_godot_sync_reapplies_after_godot_exit_overwrite(tmp_path: Path) -> None:
    godot_dir = tmp_path / "godot"
    godot_dir.mkdir(parents=True)
    settings_47 = godot_dir / "editor_settings-4.7.tres"
    settings_47.write_text(
        '[gd_resource type="EditorSettings" format=3]\n\n'
        "[resource]\n"
        'interface/theme/color_preset = "Custom"\n'
        "interface/theme/base_color = Color(0.1, 0.1, 0.1, 1)\n",
        encoding="utf-8",
    )

    cache_file = tmp_path / "godot-theme.json"
    target = GodotTarget(config_dir=godot_dir, cache_path=cache_file)
    latte = get_preset("catppuccin-latte")
    target.apply(latte, TemplateRenderer(), KameleonState())
    assert cache_file.is_file()

    # simulate running godot exiting and overwriting editor_settings-4.7.tres with old theme + new user pref
    settings_47.write_text(
        '[gd_resource type="EditorSettings" format=3]\n\n'
        "[resource]\n"
        'interface/theme/color_preset = "Custom"\n'
        "interface/theme/base_color = Color(0.117647, 0.117647, 0.180392, 1)\n"
        "interface/theme/contrast = 0.2\n"
        "interface/editor/main_font_size = 16\n",
        encoding="utf-8",
    )

    sync_res = target.sync(only_if_changed=True)
    assert sync_res.applied is True
    restored = settings_47.read_text(encoding="utf-8")
    assert f"interface/theme/base_color = {hex_to_godot_color(latte.material.background)}" in restored
    assert "interface/theme/contrast = 0.06" in restored
    assert "interface/editor/main_font_size = 16" in restored

    # second sync is a no-op (prevents watcher loops)
    noop_res = target.sync(only_if_changed=True)
    assert noop_res.applied is False


def test_godot_path_resolution(tmp_path: Path) -> None:
    home = tmp_path / "home"
    cfg = home / ".config"

    # defaults to native xdg config path when neither exists
    assert resolve_godot_config_dir(home=home, xdg_config_home=cfg) == cfg / "godot"

    # detects flatpak install if native dir is absent
    flatpak_app = home / ".var" / "app" / "org.godotengine.Godot"
    flatpak_app.mkdir(parents=True)
    assert (
        resolve_godot_config_dir(home=home, xdg_config_home=cfg)
        == flatpak_app / "config" / "godot"
    )

    # prefers native xdg dir when present
    (cfg / "godot").mkdir(parents=True)
    assert resolve_godot_config_dir(home=home, xdg_config_home=cfg) == cfg / "godot"

    custom = tmp_path / "custom-godot"
    assert resolve_godot_config_dir(override=custom, home=home, xdg_config_home=cfg) == custom


def test_default_targets_honors_godot_config(tmp_path: Path) -> None:
    godot_out = tmp_path / "custom-godot"
    cfg = Config(
        enable_plasma=False,
        enable_flatpak_kde=False,
        enable_gtk4=False,
        enable_pywalfox=False,
        enable_emacs=False,
        enable_vesktop=False,
        enable_fluxer=False,
        enable_ghostty=False,
        enable_konsole=False,
        enable_kwi=False,
        enable_kate=False,
        enable_godot=True,
        enable_aseprite=False,
        godot_config_dir=str(godot_out),
    )
    targets = default_targets(cfg)
    assert [t.name for t in targets] == ["godot"]
    assert isinstance(targets[0], GodotTarget)
    assert targets[0].config_dir == godot_out
    assert targets[0].theme_path == godot_out / "text_editor_themes" / "Kameleon.tet"


def _make_indexed_png(rgb_entries: list[tuple[int, int, int]]) -> bytes:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 2, 1, 8, 3, 0, 0, 0)
    plte = b"".join(bytes(rgb) for rgb in rgb_entries)
    idat = zlib.compress(b"\x00\x00\x01")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"PLTE", plte) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _make_rgba_png(pixels: list[tuple[int, int, int, int]]) -> bytes:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", len(pixels), 1, 8, 6, 0, 0, 0)
    raw = b"\x00" + b"".join(bytes(px) for px in pixels)
    idat = zlib.compress(raw)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def test_aseprite_target_writes_theme_and_recolors_sheet(tmp_path: Path) -> None:
    base_dir = tmp_path / "aseprite-theme"
    base_dir.mkdir()
    # default aseprite surface (#d2c9a5) and accent (#6a89a7)
    (base_dir / "sheet.png").write_bytes(_make_indexed_png([(210, 201, 165), (106, 137, 167)]))
    (base_dir / "sheet.aseprite-data").write_text("<aseprite><slices /></aseprite>", encoding="utf-8")

    out_dir = tmp_path / "extensions" / "kameleon"
    target = AsepriteTarget(theme_dir=out_dir, base_theme_dir=base_dir)
    renderer = TemplateRenderer()
    mocha = get_preset("catppuccin-mocha")
    res = target.apply(mocha, renderer, KameleonState())

    assert res.applied is True
    assert res.warnings == []
    assert (out_dir / "package.json").is_file()
    assert (out_dir / "theme.xml").is_file()
    assert (out_dir / "sheet.png").is_file()
    assert (out_dir / "sheet.aseprite-data").read_text(encoding="utf-8") == "<aseprite><slices /></aseprite>"

    pkg = json.loads((out_dir / "package.json").read_text(encoding="utf-8"))
    assert pkg["contributes"]["themes"][0]["id"] == "kameleon"

    root = ET.fromstring((out_dir / "theme.xml").read_text(encoding="utf-8"))
    colors = {el.attrib["id"]: el.attrib["value"] for el in root.findall("./colors/color")}
    assert colors["face"] == mocha.material.surface_container
    assert colors["text"] == mocha.material.on_surface
    assert colors["selected"] == mocha.material.primary_container

    # verify indexed PLTE was recolored to mocha surface and primary
    sheet_bytes = (out_dir / "sheet.png").read_bytes()
    plte_idx = sheet_bytes.index(b"PLTE")
    plte_data = sheet_bytes[plte_idx + 4 : plte_idx + 10]
    assert plte_data[:3] != bytes((210, 201, 165))
    assert plte_data[3:6] != bytes((106, 137, 167))

    # also verify RGBA PNG recoloring works cleanly
    rgba_base = tmp_path / "aseprite-rgba"
    rgba_base.mkdir()
    (rgba_base / "sheet.png").write_bytes(_make_rgba_png([(210, 201, 165, 255), (106, 137, 167, 128)]))
    rgba_base_xml = (
        '<theme name="Default" screenscaling="2" uiscaling="1">\n'
        '  <colors><color id="face" value="#d3cbbe"/></colors>\n'
        '  <parts><part id="cursor_normal" x="80" y="0" w="16" h="16"/></parts>\n'
        '</theme>\n'
    )
    (rgba_base / "theme.xml").write_text(rgba_base_xml, encoding="utf-8")
    rgba_target = AsepriteTarget(theme_dir=tmp_path / "out-rgba", base_theme_dir=rgba_base)
    latte = get_preset("catppuccin-latte")
    rgba_res = rgba_target.apply(latte, renderer, KameleonState())
    assert rgba_res.applied is True
    assert rgba_res.warnings == []
    patched_root = ET.fromstring((tmp_path / "out-rgba" / "theme.xml").read_text(encoding="utf-8"))
    assert patched_root.attrib["name"] == "kameleon"
    assert patched_root.find("./parts/part") is not None
    patched_colors = {el.attrib["id"]: el.attrib["value"] for el in patched_root.findall("./colors/color")}
    assert patched_colors["face"] == latte.material.surface_container


def test_aseprite_target_without_base_sheet_warns_gracefully(tmp_path: Path) -> None:
    out_dir = tmp_path / "extensions" / "kameleon"
    target = AsepriteTarget(theme_dir=out_dir, base_theme_dir=tmp_path / "missing-base")
    res = target.apply(get_preset("catppuccin-mocha"), TemplateRenderer(), KameleonState())

    assert res.applied is True
    assert res.warnings
    assert (out_dir / "package.json").is_file()
    assert (out_dir / "theme.xml").is_file()
    assert not (out_dir / "sheet.png").exists()


def test_aseprite_path_resolution(tmp_path: Path) -> None:
    home = tmp_path / "home"
    cfg = tmp_path / "xdg-config"
    assert (
        resolve_aseprite_theme_dir(home=home, xdg_config_home=cfg)
        == cfg / "aseprite" / "extensions" / "kameleon"
    )
    custom = tmp_path / "custom-aseprite"
    assert resolve_aseprite_theme_dir(override=custom, home=home, xdg_config_home=cfg) == custom

    steam_base = (
        home
        / ".local"
        / "share"
        / "Steam"
        / "steamapps"
        / "common"
        / "Aseprite"
        / "data"
        / "extensions"
        / "aseprite-theme"
    )
    steam_base.mkdir(parents=True)
    (steam_base / "sheet.png").write_bytes(b"png")
    with patch("kameleon.targets.aseprite.shutil.which", return_value=None):
        assert find_aseprite_base_theme_dir(home=home) == steam_base

    local_bin_base = (
        home / ".local" / "bin" / "aseprite" / "data" / "extensions" / "aseprite-theme"
    )
    local_bin_base.mkdir(parents=True)
    (local_bin_base / "sheet.png").write_bytes(b"png")
    with patch("kameleon.targets.aseprite.shutil.which", return_value=None):
        assert find_aseprite_base_theme_dir(home=home) == local_bin_base


def test_default_targets_honors_aseprite_config(tmp_path: Path) -> None:
    aseprite_out = tmp_path / "custom-aseprite"
    cfg = Config(
        enable_plasma=False,
        enable_flatpak_kde=False,
        enable_gtk4=False,
        enable_pywalfox=False,
        enable_emacs=False,
        enable_vesktop=False,
        enable_fluxer=False,
        enable_ghostty=False,
        enable_konsole=False,
        enable_kwi=False,
        enable_kate=False,
        enable_godot=False,
        enable_aseprite=True,
        aseprite_theme_dir=str(aseprite_out),
    )
    targets = default_targets(cfg)
    assert [t.name for t in targets] == ["aseprite"]
    assert isinstance(targets[0], AsepriteTarget)
    assert targets[0].theme_dir == aseprite_out


def test_apply_plasma_wallpaper_handles_success_missing_file_and_missing_binary(tmp_path: Path) -> None:
    img = tmp_path / "night.png"
    img.write_bytes(b"png")

    # missing file
    missing_res = apply_plasma_wallpaper(tmp_path / "nope.png")
    assert missing_res.applied is False
    assert missing_res.warnings

    # missing binary
    with patch("kameleon.wallpaper.shutil.which", return_value=None):
        nobin_res = apply_plasma_wallpaper(img)
    assert nobin_res.applied is False
    assert nobin_res.warnings

    # success (also verifies file:// url normalization)
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.wallpaper.shutil.which", return_value="/usr/bin/plasma-apply-wallpaperimage"),
        patch("kameleon.wallpaper.subprocess.run", side_effect=fake_run),
    ):
        ok_res = apply_plasma_wallpaper(f"file://{img}")

    assert ok_res.applied is True
    assert calls == [["/usr/bin/plasma-apply-wallpaperimage", str(img.resolve())]]


def test_mode_and_preset_switches_apply_configured_light_dark_wallpapers(tmp_path: Path) -> None:
    dark_img = tmp_path / "dark.png"
    light_img = tmp_path / "light.png"
    dark_img.write_bytes(b"dark")
    light_img.write_bytes(b"light")

    state_file = tmp_path / "state.json"
    save_state(KameleonState(source="preset", preset="catppuccin-mocha", mode="dark"), state_file)

    cfg = Config(
        enable_wallpaper_switcher=True,
        dark_wallpaper=str(dark_img),
        light_wallpaper=str(light_img),
    )

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.wallpaper.shutil.which", return_value="/usr/bin/plasma-apply-wallpaperimage"),
        patch("kameleon.wallpaper.subprocess.run", side_effect=fake_run),
    ):
        # toggle dark -> light switches to light wallpaper
        _, state, results = apply_mode("toggle", config=cfg, state_path=state_file, targets=[])
        assert state.mode == "light"
        assert calls == [["/usr/bin/plasma-apply-wallpaperimage", str(light_img.resolve())]]
        assert any(r.name == "plasma-wallpaper" and r.applied for r in results)

        # switching to another light preset does not re-apply wallpaper
        calls.clear()
        apply_preset("nord-light", config=cfg, state_path=state_file, targets=[])
        assert calls == []

        # switching directly to a dark preset switches to dark wallpaper
        apply_preset("nord-dark", config=cfg, state_path=state_file, targets=[])
        assert calls == [["/usr/bin/plasma-apply-wallpaperimage", str(dark_img.resolve())]]

        # disabled switcher does not apply wallpapers
        calls.clear()
        disabled_cfg = cfg.model_copy(update={"enable_wallpaper_switcher": False})
        apply_mode("light", config=disabled_cfg, state_path=state_file, targets=[])
        assert calls == []


def test_set_mode_wallpaper_persists_and_applies_only_for_active_mode(tmp_path: Path) -> None:
    dark_img = tmp_path / "dark.png"
    light_img = tmp_path / "light.png"
    dark_img.write_bytes(b"dark")
    light_img.write_bytes(b"light")

    config_file = tmp_path / "config.json"
    state_file = tmp_path / "state.json"
    save_state(KameleonState(mode="dark"), state_file)

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.wallpaper.shutil.which", return_value="/usr/bin/plasma-apply-wallpaperimage"),
        patch("kameleon.wallpaper.subprocess.run", side_effect=fake_run),
    ):
        # inactive mode (light while in dark mode) saves without applying
        cfg_light, res_light = set_mode_wallpaper("light", light_img, config_path=config_file, state_path=state_file)
        assert cfg_light.light_wallpaper == str(light_img.resolve())
        assert res_light is None
        assert calls == []

        # active mode (dark while in dark mode) saves and applies immediately
        cfg_dark, res_dark = set_mode_wallpaper("dark", dark_img, config_path=config_file, state_path=state_file)
        assert cfg_dark.dark_wallpaper == str(dark_img.resolve())
        assert res_dark is not None and res_dark.applied is True
        assert calls == [["/usr/bin/plasma-apply-wallpaperimage", str(dark_img.resolve())]]

    assert apply_mode_wallpaper("light", cfg_dark.model_copy(update={"enable_wallpaper_switcher": False})) is None


def test_style_switcher_applies_on_mode_change_and_respects_disable(tmp_path: Path) -> None:
    from kameleon.styles import (
        apply_mode_styles,
        list_cursor_themes,
        list_icon_themes,
        list_plasma_styles,
        list_splash_screens,
    )

    data_dir = tmp_path / "share"
    (data_dir / "plasma" / "desktoptheme" / "klassy-dark").mkdir(parents=True)
    (data_dir / "plasma" / "desktoptheme" / "klassy-dark" / "metadata.json").write_text("{}", encoding="utf-8")
    (data_dir / "icons" / "Bibata-Modern-Classic" / "cursors").mkdir(parents=True)
    (data_dir / "icons" / "breeze-dark" / "16x16").mkdir(parents=True)
    (data_dir / "icons" / "breeze-dark" / "index.theme").write_text("[Icon Theme]\nName=Breeze Dark\n", encoding="utf-8")
    (data_dir / "plasma" / "look-and-feel" / "org.kde.breezedark.desktop" / "contents" / "splash").mkdir(parents=True)

    assert list_plasma_styles([data_dir]) == ["klassy-dark"]
    assert list_cursor_themes([data_dir]) == ["Bibata-Modern-Classic"]
    assert list_icon_themes([data_dir]) == ["breeze-dark"]
    assert list_splash_screens([data_dir]) == ["None", "org.kde.breezedark.desktop"]

    state_file = tmp_path / "state.json"
    save_state(KameleonState(source="preset", preset="catppuccin-mocha", mode="dark"), state_file)

    cfg = Config(
        enable_style_switcher=True,
        dark_application_style="Klassy",
        light_application_style="Breeze",
        dark_plasma_style="klassy-dark",
        light_plasma_style="breeze-light",
        dark_cursor_theme="Bibata-Modern-Classic",
        light_cursor_theme="breeze_cursors",
        dark_icon_theme="breeze-dark",
        light_icon_theme="breeze",
        dark_splash_screen="org.kde.breezedark.desktop",
        light_splash_screen="None",
    )

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def fake_which(name: str) -> str | None:
        if name in {"plasma-apply-desktoptheme", "plasma-apply-cursortheme", "kwriteconfig6", "dbus-send", "gdbus"}:
            return f"/usr/bin/{name}"
        return None

    with (
        patch("kameleon.styles.shutil.which", side_effect=fake_which),
        patch("kameleon.styles.subprocess.run", side_effect=fake_run),
    ):
        _, state, results = apply_mode("toggle", config=cfg, state_path=state_file, targets=[])
        assert state.mode == "light"
        assert ["/usr/bin/plasma-apply-desktoptheme", "breeze-light"] in calls
        assert ["/usr/bin/plasma-apply-cursortheme", "breeze_cursors"] in calls
        assert [
            "/usr/bin/kwriteconfig6",
            "--file",
            "kdeglobals",
            "--group",
            "KDE",
            "--key",
            "widgetStyle",
            "Breeze",
        ] in calls
        assert [
            "/usr/bin/kwriteconfig6",
            "--file",
            "kdeglobals",
            "--group",
            "Icons",
            "--key",
            "Theme",
            "breeze",
        ] in calls
        assert [
            "/usr/bin/kwriteconfig6",
            "--file",
            "ksplashrc",
            "--group",
            "KSplash",
            "--key",
            "Engine",
            "none",
        ] in calls
        assert any(r.name == "plasma-style" and r.applied for r in results)

        # disabling style switcher leaves user settings untouched
        calls.clear()
        disabled_cfg = cfg.model_copy(update={"enable_style_switcher": False})
        assert apply_mode_styles("dark", disabled_cfg) == []
        apply_mode("dark", config=disabled_cfg, state_path=state_file, targets=[])
        assert calls == []


def test_flatpak_kde_target_emits_style_signal_and_checks_oxygen_extension(tmp_path: Path) -> None:
    kdeglobals = tmp_path / "config" / "kdeglobals"
    kdeglobals.parent.mkdir(parents=True)
    kdeglobals.write_text("[General]\nColorScheme=Kameleon_A\n[KDE]\nwidgetStyle=Oxygen\n", encoding="utf-8")

    shared_xdg_dir = tmp_path / "config" / "kameleon" / "flatpak-xdg"
    overrides_path = tmp_path / "overrides" / "global"
    overrides_path.parent.mkdir(parents=True)
    overrides_path.write_text(
        "[Context]\n"
        "filesystems=!xdg-config/kdeglobals;xdg-data/color-schemes:ro;xdg-config/kameleon/flatpak-xdg:ro;\n"
        "\n"
        "[Environment]\n"
        f"XDG_CONFIG_DIRS=/app/etc/xdg:{shared_xdg_dir}:/etc/xdg\n",
        encoding="utf-8",
    )

    var_app_dir = tmp_path / "var" / "app"
    target = FlatpakKdeTarget(
        kdeglobals_path=kdeglobals,
        overrides_path=overrides_path,
        var_app_dir=var_app_dir,
        shared_xdg_dir=shared_xdg_dir,
    )

    def fake_which(name: str) -> str | None:
        return {"flatpak": "/usr/bin/flatpak", "dbus-send": "/usr/bin/dbus-send", "gdbus": "/usr/bin/gdbus"}.get(name)

    calls: list[list[str]] = []

    def run_without_oxygen(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if cmd == ["/usr/bin/flatpak", "list", "--app", "--columns=application,runtime"]:
            return subprocess.CompletedProcess(cmd, 0, "org.kde.marknote\torg.kde.Platform/x86_64/6.11\n", "")
        if cmd == ["/usr/bin/flatpak", "list", "--runtime", "--columns=application"]:
            return subprocess.CompletedProcess(cmd, 0, "org.kde.Platform\norg.kde.KStyle.Adwaita\n", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.targets.flatpak_kde.shutil.which", side_effect=fake_which),
        patch("kameleon.targets.flatpak_kde.subprocess.run", side_effect=run_without_oxygen),
    ):
        res_missing = target.sync(emit_signals=True, only_if_changed=False)

    assert res_missing.applied is True
    assert any("org.kde.KStyle.Oxygen" in w and "docs/targets.md" in w for w in res_missing.warnings)
    assert [
        "/usr/bin/dbus-send",
        "--session",
        "--type=signal",
        "/KGlobalSettings",
        "org.kde.KGlobalSettings.notifyChange",
        "int32:2",
        "int32:0",
    ] in calls
    gdbus_calls = [c for c in calls if c[0] == "/usr/bin/gdbus"]
    assert any("'KDE': [b'widgetStyle']" in c[-1] for c in gdbus_calls)

    calls.clear()

    def run_with_oxygen(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if cmd == ["/usr/bin/flatpak", "list", "--app", "--columns=application,runtime"]:
            return subprocess.CompletedProcess(cmd, 0, "org.kde.marknote\torg.kde.Platform/x86_64/6.11\n", "")
        if cmd == ["/usr/bin/flatpak", "list", "--runtime", "--columns=application"]:
            return subprocess.CompletedProcess(cmd, 0, "org.kde.Platform\norg.kde.KStyle.Oxygen\n", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.targets.flatpak_kde.shutil.which", side_effect=fake_which),
        patch("kameleon.targets.flatpak_kde.subprocess.run", side_effect=run_with_oxygen),
    ):
        res_present = target.sync(emit_signals=True, only_if_changed=False)

    assert res_present.applied is True
    assert not res_present.warnings


def test_apply_palette_and_set_mode_styles_sync_flatpak_after_application_style(tmp_path: Path) -> None:
    kdeglobals = tmp_path / "config" / "kdeglobals"
    kdeglobals.parent.mkdir(parents=True)
    kdeglobals.write_text("[General]\nColorScheme=Kameleon_A\n[KDE]\nwidgetStyle=Breeze\n", encoding="utf-8")

    shared_xdg_dir = tmp_path / "config" / "kameleon" / "flatpak-xdg"
    overrides_path = tmp_path / "overrides" / "global"
    overrides_path.parent.mkdir(parents=True)
    overrides_path.write_text(
        "[Context]\n"
        "filesystems=!xdg-config/kdeglobals;xdg-data/color-schemes:ro;xdg-config/kameleon/flatpak-xdg:ro;\n"
        "\n"
        "[Environment]\n"
        f"XDG_CONFIG_DIRS=/app/etc/xdg:{shared_xdg_dir}:/etc/xdg\n",
        encoding="utf-8",
    )
    var_app_dir = tmp_path / "var" / "app"
    flatpak_target = FlatpakKdeTarget(
        kdeglobals_path=kdeglobals,
        overrides_path=overrides_path,
        var_app_dir=var_app_dir,
        shared_xdg_dir=shared_xdg_dir,
    )

    state_file = tmp_path / "state.json"
    save_state(KameleonState(mode="dark"), state_file)
    config_file = tmp_path / "config.json"
    cfg = Config(
        enable_flatpak_kde=True,
        enable_style_switcher=True,
        dark_application_style="Breeze",
        light_application_style="Oxygen",
    )
    save_config(cfg, config_file)

    def fake_which_styles(name: str) -> str | None:
        return None if name == "kwriteconfig6" else f"/usr/bin/{name}"

    def fake_which_flatpak(name: str) -> str | None:
        return {"flatpak": "/usr/bin/flatpak", "dbus-send": "/usr/bin/dbus-send", "gdbus": "/usr/bin/gdbus"}.get(name)

    def fake_run_flatpak(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        if cmd == ["/usr/bin/flatpak", "list", "--app", "--columns=application,runtime"]:
            return subprocess.CompletedProcess(cmd, 0, "org.kde.marknote\torg.kde.Platform/x86_64/6.11\n", "")
        if cmd == ["/usr/bin/flatpak", "list", "--runtime", "--columns=application"]:
            return subprocess.CompletedProcess(cmd, 0, "org.kde.KStyle.Oxygen\n", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    with (
        patch("kameleon.styles._xdg_config_dir", return_value=kdeglobals.parent),
        patch("kameleon.styles.shutil.which", side_effect=fake_which_styles),
        patch("kameleon.styles.subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")),
        patch("kameleon.targets.flatpak_kde.shutil.which", side_effect=fake_which_flatpak),
        patch("kameleon.targets.flatpak_kde.subprocess.run", side_effect=fake_run_flatpak),
    ):
        _, results = apply_palette(
            get_preset("catppuccin-latte"),
            config=cfg,
            targets=[flatpak_target],
            state_path=state_file,
        )

    flatpak_kdeglobals = (var_app_dir / "org.kde.marknote" / "config" / "kdeglobals").read_text(encoding="utf-8")
    assert "widgetStyle=Oxygen" in flatpak_kdeglobals
    assert sum(1 for r in results if r.name == "flatpak-kde") == 1

    # set_mode_styles for active mode ("light") also triggers FlatpakKdeTarget sync
    with (
        patch("kameleon.styles._xdg_config_dir", return_value=kdeglobals.parent),
        patch("kameleon.styles.shutil.which", side_effect=fake_which_styles),
        patch("kameleon.styles.subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")),
        patch("kameleon.engine.FlatpakKdeTarget", return_value=flatpak_target),
        patch("kameleon.targets.flatpak_kde.shutil.which", side_effect=fake_which_flatpak),
        patch("kameleon.targets.flatpak_kde.subprocess.run", side_effect=fake_run_flatpak),
    ):
        _, set_results = set_mode_styles(
            "light",
            {"application": "Fusion"},
            config=cfg,
            config_path=config_file,
            state_path=state_file,
        )

    assert any(r.name == "flatpak-kde" and r.applied for r in set_results)
    updated_flatpak_kdeglobals = (var_app_dir / "org.kde.marknote" / "config" / "kdeglobals").read_text(encoding="utf-8")
    assert "widgetStyle=Fusion" in updated_flatpak_kdeglobals


def test_resolve_firefox_chrome_theme_auto_and_explicit(tmp_path: Path) -> None:
    kdeglobals = tmp_path / "kdeglobals"
    kdeglobals.write_text("[KDE]\nwidgetStyle=Oxygen\n", encoding="utf-8")

    # explicit overrides always win
    assert resolve_firefox_chrome_theme("breeze", "dark", kdeglobals_path=kdeglobals) == "breeze"
    assert resolve_firefox_chrome_theme("oxygen", "light", kdeglobals_path=kdeglobals) == "oxygen"

    # auto checks per-mode configured application style first
    cfg = Config(dark_application_style="Breeze", light_application_style="Oxygen")
    assert resolve_firefox_chrome_theme("auto", "dark", config=cfg, kdeglobals_path=kdeglobals) == "breeze"
    assert resolve_firefox_chrome_theme("auto", "light", config=cfg, kdeglobals_path=kdeglobals) == "oxygen"

    # auto falls back to kdeglobals widgetStyle when mode style is unset
    empty_cfg = Config()
    assert resolve_firefox_chrome_theme("auto", "dark", config=empty_cfg, kdeglobals_path=kdeglobals) == "oxygen"

    kdeglobals.write_text("[KDE]\nwidgetStyle=Breeze\n", encoding="utf-8")
    assert resolve_firefox_chrome_theme("auto", "dark", config=empty_cfg, kdeglobals_path=kdeglobals) == "breeze"

    # non-oxygen styles (e.g. Klassy) and missing kdeglobals fall back to breeze
    klassy_cfg = Config(dark_application_style="Klassy")
    assert resolve_firefox_chrome_theme("auto", "dark", config=klassy_cfg, kdeglobals_path=kdeglobals) == "breeze"
    kdeglobals.write_text("[KDE]\nwidgetStyle=Klassy\n", encoding="utf-8")
    assert resolve_firefox_chrome_theme("auto", "dark", config=empty_cfg, kdeglobals_path=kdeglobals) == "breeze"
    assert resolve_firefox_chrome_theme("auto", "dark", config=empty_cfg, kdeglobals_path=tmp_path / "missing") == "breeze"


def test_discover_firefox_profiles_reads_install_and_profile_defaults(tmp_path: Path) -> None:
    native_root = tmp_path / "native-firefox"
    prof_default = native_root / "abcd.default-release"
    prof_other = native_root / "efgh.dev"
    prof_default.mkdir(parents=True)
    prof_other.mkdir(parents=True)
    (native_root / "profiles.ini").write_text(
        "[Install1234]\n"
        "Default=abcd.default-release\n"
        "\n"
        "[Profile0]\n"
        "Name=dev\n"
        "IsRelative=1\n"
        "Path=efgh.dev\n"
        "Default=1\n",
        encoding="utf-8",
    )

    flatpak_root = tmp_path / "flatpak-firefox"
    prof_fp = flatpak_root / "fp.default"
    prof_fp.mkdir(parents=True)
    (flatpak_root / "profiles.ini").write_text(
        "[Profile0]\n"
        "Name=default\n"
        "IsRelative=1\n"
        "Path=fp.default\n"
        "Default=1\n",
        encoding="utf-8",
    )

    found = discover_firefox_profiles(search_roots=[native_root, flatpak_root])
    assert found == [prof_default, prof_fp]

    override = tmp_path / "explicit-profile"
    assert discover_firefox_profiles(override_dir=override, search_roots=[native_root]) == [override]


def test_firefox_chrome_target_renders_breeze_and_oxygen_and_preserves_user_files(tmp_path: Path) -> None:
    profile = tmp_path / "profile"
    chrome_dir = profile / "chrome"
    chrome_dir.mkdir(parents=True)

    # pre-existing user rules and prefs must be preserved across applies
    user_chrome = chrome_dir / "userChrome.css"
    user_chrome.write_text(
        '@namespace url("http://www.mozilla.org/keymaster/gatekeeper/there.is.only.xul");\n'
        ".my-custom-rule { color: red; }\n",
        encoding="utf-8",
    )
    user_js = profile / "user.js"
    user_js.write_text('user_pref("browser.compactmode.show", true);\n', encoding="utf-8")

    renderer = TemplateRenderer()
    state = KameleonState()

    dark_palette = get_preset("catppuccin-mocha")
    breeze_target = FirefoxChromeTarget(theme="breeze", profile_dir=profile)
    res_breeze = breeze_target.apply(dark_palette, renderer, state)
    assert res_breeze.applied is True
    assert "breeze" in res_breeze.message

    colors_css = (chrome_dir / "kameleon" / "colors.css").read_text(encoding="utf-8")
    chrome_css = (chrome_dir / "kameleon" / "chrome.css").read_text(encoding="utf-8")
    content_css = (chrome_dir / "kameleon" / "content.css").read_text(encoding="utf-8")
    assert dark_palette.material.primary in colors_css
    assert dark_palette.material.background in colors_css
    assert "--kam-color-scheme: dark;" in colors_css
    assert "--toolbox-background-gradient: none !important;" in chrome_css
    assert "--tab-border-color-accent: transparent !important;" in chrome_css
    assert "--panel-background-color: var(--kam-surface-container) !important;" in chrome_css
    assert f"background: {dark_palette.material.surface_container} !important;" in chrome_css
    assert f"--popup-background-color: {dark_palette.material.surface_container} !important;" in chrome_css
    assert "inset 0 3px 0 0 var(--kam-primary)" in chrome_css
    assert 'url-prefix("about:")' in content_css
    assert "--page-nav-button-background-color-selected: var(--kam-primary) !important;" in content_css
    assert "--fxview-background-color: var(--kam-bg) !important;" in content_css

    uc_text = user_chrome.read_text(encoding="utf-8")
    assert '@import "kameleon/icons.css";' in uc_text
    assert uc_text.index('@import "kameleon/colors.css";') < uc_text.index(".my-custom-rule")
    assert "@namespace" in uc_text
    assert uc_text.index("@namespace") < uc_text.index('@import "kameleon/colors.css";')
    assert ".my-custom-rule { color: red; }" in uc_text

    ujs_text = user_js.read_text(encoding="utf-8")
    assert 'user_pref("browser.compactmode.show", true);' in ujs_text
    assert 'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);' in ujs_text
    assert 'user_pref("widget.gtk.native-context-menus", false);' in ujs_text

    # re-applying with oxygen in light mode updates in-place without duplicating blocks
    light_palette = get_preset("catppuccin-latte")
    oxygen_target = FirefoxChromeTarget(theme="oxygen", profile_dir=profile)
    res_oxygen = oxygen_target.apply(light_palette, renderer, state)
    assert res_oxygen.applied is True
    assert "oxygen" in res_oxygen.message

    oxy_colors_css = (chrome_dir / "kameleon" / "colors.css").read_text(encoding="utf-8")
    assert "--kam-oxy-bevel-dark:" in oxy_colors_css
    assert "--kam-oxy-tab-active-top:" in oxy_colors_css
    assert "--kam-oxy-tab-active-bottom:" in oxy_colors_css
    assert "--kam-oxy-hole-bg:" in oxy_colors_css
    assert "--kam-oxy-hole-border:" in oxy_colors_css

    oxy_chrome_css = (chrome_dir / "kameleon" / "chrome.css").read_text(encoding="utf-8")
    assert "radial-gradient(" in oxy_chrome_css
    assert "--tab-border-color-accent: transparent !important;" in oxy_chrome_css
    assert "box-shadow: inset 0 -1px 0 var(--kam-oxy-bevel-dark) !important;" in oxy_chrome_css
    assert "border-top: none !important;" in oxy_chrome_css
    assert "var(--kam-oxy-tab-active-top)" in oxy_chrome_css
    assert "inset 0 -2px 0 var(--kam-primary)" in oxy_chrome_css
    assert "background-color: var(--kam-oxy-hole-bg) !important;" in oxy_chrome_css
    assert "border: 1px solid var(--kam-oxy-hole-border) !important;" in oxy_chrome_css
    assert "--tab-margin-block: 3px !important;" in oxy_chrome_css
    assert "position: relative !important;" not in oxy_chrome_css
    assert '#tabbrowser-tabs[orient="horizontal"] .tabbrowser-tab:not([dragtarget]) {' in oxy_chrome_css
    assert '#tabbrowser-tabs[orient="horizontal"]:not([movingtab]) .tabbrowser-tab:not([selected], [visuallyselected], :hover, [beforeselected-visible], [dragtarget], :last-of-type)::after' in oxy_chrome_css
    uc_after = user_chrome.read_text(encoding="utf-8")
    assert uc_after.count("/* kameleon:start */") == 1
    assert ".my-custom-rule { color: red; }" in uc_after
    ujs_after = user_js.read_text(encoding="utf-8")
    assert ujs_after.count("// kameleon:start") == 1


def test_default_targets_allows_pywalfox_and_firefox_chrome_independently(tmp_path: Path) -> None:
    profile = tmp_path / "ff-profile"
    cfg_both = Config(
        enable_plasma=False,
        enable_flatpak_kde=False,
        enable_gtk4=False,
        enable_pywalfox=True,
        enable_firefox_chrome=True,
        firefox_chrome_theme="oxygen",
        firefox_profile_dir=str(profile),
        enable_emacs=False,
        enable_vesktop=False,
        enable_fluxer=False,
        enable_ghostty=False,
        enable_konsole=False,
        enable_kwi=False,
        enable_kate=False,
        enable_godot=False,
        enable_aseprite=False,
    )
    targets = default_targets(cfg_both)
    assert [t.name for t in targets] == ["pywalfox", "firefox-chrome"]
    ff = targets[1]
    assert isinstance(ff, FirefoxChromeTarget)
    assert ff.theme == "oxygen"
    assert ff.profile_dir == profile


def test_firefox_chrome_syncs_breeze_svg_and_oxygen_png_icons(tmp_path: Path) -> None:
    icons_root = tmp_path / "icons"
    breeze_dir = icons_root / "breeze" / "actions" / "16"
    breeze_dir.mkdir(parents=True)
    (breeze_dir / "go-previous.svg").write_text(
        '<svg viewBox="0 0 16 16"><style>.ColorScheme-Text { color:#232629; }</style>'
        '<path class="ColorScheme-Text" fill="currentColor" d="M0 0"/></svg>',
        encoding="utf-8",
    )

    oxy_dir = icons_root / "oxygen" / "base" / "32x32" / "actions"
    oxy_dir.mkdir(parents=True)
    (oxy_dir / "go-previous.png").write_bytes(b"\x89PNG\r\n\x1a\noxygen")

    profile = tmp_path / "profile"
    profile.mkdir()
    renderer = TemplateRenderer()
    state = KameleonState()

    light_palette = get_preset("catppuccin-latte")
    breeze_target = FirefoxChromeTarget(theme="breeze", profile_dir=profile, icon_dirs=[icons_root])
    res_breeze = breeze_target.apply(light_palette, renderer, state)
    assert res_breeze.applied is True

    synced_svg = profile / "chrome" / "kameleon" / "icons" / "back.svg"
    assert synced_svg.is_file()
    assert light_palette.material.on_surface in synced_svg.read_text(encoding="utf-8")
    icons_css = (profile / "chrome" / "kameleon" / "icons.css").read_text(encoding="utf-8")
    assert '#back-button { list-style-image: url("icons/back.svg") !important; }' in icons_css

    # switching to oxygen removes stale back.svg and writes back.png
    oxy_target = FirefoxChromeTarget(theme="oxygen", profile_dir=profile, icon_dirs=[icons_root])
    res_oxy = oxy_target.apply(light_palette, renderer, state)
    assert res_oxy.applied is True
    assert not synced_svg.exists()
    synced_png = profile / "chrome" / "kameleon" / "icons" / "back.png"
    assert synced_png.read_bytes() == b"\x89PNG\r\n\x1a\noxygen"
    oxy_icons_css = (profile / "chrome" / "kameleon" / "icons.css").read_text(encoding="utf-8")
    assert '#back-button { list-style-image: url("icons/back.png") !important; }' in oxy_icons_css
