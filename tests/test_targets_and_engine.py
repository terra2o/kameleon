import json
import subprocess
from pathlib import Path
from unittest.mock import patch

from kameleon.daemon import install_systemd_service
from kameleon.engine import apply_mode, apply_preset
from kameleon.renderer import TemplateRenderer
from kameleon.schema import Config, KameleonState, load_state
from kameleon.sources.presets import get_preset
from kameleon.targets.gtk4 import Gtk4Target
from kameleon.targets.plasma import PlasmaTarget
from kameleon.targets.pywalfox import PywalfoxTarget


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
        # pywalfox light mode uses color0 for dark text and color7/15 for light surfaces
        assert latte_wal["special"]["background"] == "#eff1f5"
        assert latte_wal["special"]["foreground"] == "#181818"
        assert latte_wal["colors"]["color0"] == "#181818"
        assert latte_wal["colors"]["color7"] == "#eff1f5"
        assert latte_wal["colors"]["color8"] == "#4a4a4a"
        assert latte_wal["colors"]["color15"] == "#eff1f5"

        calls.clear()
        res_dark = target.apply(get_preset("catppuccin-mocha"), renderer, state)
        assert res_dark.applied is True
        assert calls == [["/usr/bin/pywalfox", "dark"], ["/usr/bin/pywalfox", "update"]]
        mocha_wal = json.loads(colors_path.read_text(encoding="utf-8"))
        assert mocha_wal["colors"]["color0"] == "#1e1e2e"
        assert mocha_wal["colors"]["color7"] == "#f5f5f5"
        assert mocha_wal["colors"]["color8"] == "#b8b8b8"
        assert mocha_wal["colors"]["color15"] == "#ffffff"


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
