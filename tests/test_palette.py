import configparser
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from kameleon.renderer import TemplateRenderer
from kameleon.schema import (
    KameleonState,
    hex_to_rgb,
    hex_to_rgb_str,
    hex_to_rgba_str,
    normalize_hex,
)
from kameleon.sources.matugen import MatugenError, extract_from_wallpaper, parse_matugen_json
from kameleon.sources.presets import BUILTIN_PRESETS, get_paired_preset, get_preset, list_presets


def test_hex_normalization_and_conversions() -> None:
    assert normalize_hex("#ABC") == "#aabbcc"
    assert normalize_hex("1E1E2E") == "#1e1e2e"
    assert hex_to_rgb("#1e1e2e") == (30, 30, 46)
    assert hex_to_rgb_str("#1e1e2e") == "30,30,46"
    assert hex_to_rgba_str("#1e1e2e", 0.25) == "rgba(30, 30, 46, 0.25)"

    with pytest.raises(ValueError):
        normalize_hex("not-a-color")


def test_builtin_presets_load_into_unified_schema() -> None:
    presets = {p.name: p for p in list_presets()}
    assert "catppuccin-mocha" in presets
    assert "catppuccin-latte" in presets

    mocha = get_preset("catppuccin-mocha")
    assert mocha.mode == "dark"
    assert mocha.source == "preset"
    assert mocha.material.background == "#1e1e2e"
    assert mocha.material.primary == "#cba6f7"
    assert mocha.ansi.color1 == "#f38ba8"

    latte = get_preset("catppuccin-latte")
    assert latte.mode == "light"
    assert latte.material.background == "#eff1f5"
    assert latte.material.primary == "#8839ef"

    assert get_paired_preset("catppuccin-mocha", "light") == "catppuccin-latte"
    assert get_paired_preset("catppuccin-latte", "dark") == "catppuccin-mocha"
    assert get_paired_preset("catppuccin-mocha", "dark") == "catppuccin-mocha"


def _relative_luminance(hex_color: str) -> float:
    def _channel(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = hex_to_rgb(hex_color)
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def _contrast_ratio(c1: str, c2: str) -> float:
    l1 = _relative_luminance(c1)
    l2 = _relative_luminance(c2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def test_all_24_builtin_presets_pairing_contrast_and_templates() -> None:
    assert len(BUILTIN_PRESETS) == 24
    builtin_meta = {p.name: p for p in list_presets() if p.builtin}
    assert len(builtin_meta) == 24

    dark_presets = [p for p in builtin_meta.values() if p.mode == "dark"]
    light_presets = [p for p in builtin_meta.values() if p.mode == "light"]
    assert len(dark_presets) == 12
    assert len(light_presets) == 12

    renderer = TemplateRenderer()
    templates = [
        "plasma.colors.j2",
        "gtk4.css.j2",
        "pywal.json.j2",
        "emacs-theme.el.j2",
        "vesktop.theme.css.j2",
        "fluxer.theme.css.j2",
        "ghostty.conf.j2",
        "konsole.colorscheme.j2",
        "kate.theme.j2",
        "godot.tet.j2",
        "aseprite.package.json.j2",
        "aseprite.theme.xml.j2",
    ]

    for name, meta in builtin_meta.items():
        # symmetric dark/light pairing
        assert meta.paired_preset is not None, f"{name} is missing paired_preset"
        assert meta.paired_preset in builtin_meta, f"{name} paired_preset {meta.paired_preset!r} not found"
        paired = builtin_meta[meta.paired_preset]
        assert paired.mode != meta.mode, f"{name} and {paired.name} have the same mode"
        assert paired.paired_preset == name, f"asymmetric pairing between {name} and {paired.name}"

        opposite = "light" if meta.mode == "dark" else "dark"
        assert get_paired_preset(name, opposite) == paired.name
        assert get_paired_preset(name, meta.mode) == name

        # schema validation and contrast checks
        palette = get_preset(name)
        assert palette.name == name
        assert palette.mode == meta.mode
        assert len(palette.ansi.as_dict()) == 16

        bg_ratio = _contrast_ratio(palette.material.background, palette.material.on_background)
        assert bg_ratio >= 4.5, f"{name} background/on_background contrast too low: {bg_ratio:.2f}"

        surf_ratio = _contrast_ratio(palette.material.surface, palette.material.on_surface)
        assert surf_ratio >= 4.5, f"{name} surface/on_surface contrast too low: {surf_ratio:.2f}"

        prim_ratio = _contrast_ratio(palette.material.primary, palette.material.on_primary)
        assert prim_ratio >= 3.0, f"{name} primary/on_primary contrast too low: {prim_ratio:.2f}"

        # render smoke test for every target template
        for tpl in templates:
            rendered = renderer.render(tpl, palette, scheme_name="Kameleon_A")
            assert rendered.strip(), f"{name} rendered empty output for {tpl}"
            if tpl.endswith(".json.j2") or tpl == "kate.theme.j2":
                json.loads(rendered)
            elif tpl.endswith(".xml.j2"):
                root = ET.fromstring(rendered)
                assert root.tag == "theme"
            elif tpl == "godot.tet.j2":
                parser = configparser.ConfigParser(interpolation=None)
                parser.optionxform = str  # type: ignore[assignment]
                parser.read_string(rendered)
                assert parser.has_section("color_theme")
                items = dict(parser.items("color_theme"))
                assert len(items) >= 40
                for key, val in items.items():
                    assert re.fullmatch(r'"[0-9a-f]{8}"', val), f"{name} bad godot color {key}={val!r}"


def test_unknown_preset_raises_key_error() -> None:
    with pytest.raises(KeyError):
        get_preset("does-not-exist")


def test_parse_matugen_v4_json_with_base16() -> None:
    sample_v4 = {
        "image": "/tmp/wall.png",
        "mode": "dark",
        "colors": {
            "background": {"dark": {"color": "#151218"}, "light": {"color": "#fff7ff"}},
            "on_background": {"dark": {"color": "#e7e0e8"}, "light": {"color": "#1d1b20"}},
            "surface": {"dark": {"color": "#151218"}, "light": {"color": "#fff7ff"}},
            "surface_container": {"dark": {"color": "#211e24"}, "light": {"color": "#f3ecf4"}},
            "on_surface": {"dark": {"color": "#e7e0e8"}, "light": {"color": "#1d1b20"}},
            "primary": {"dark": {"color": "#d6bbfb"}, "light": {"color": "#6b538c"}},
            "on_primary": {"dark": {"color": "#3b255b"}, "light": {"color": "#ffffff"}},
            "secondary": {"dark": {"color": "#cfc2da"}, "light": {"color": "#645a6f"}},
            "tertiary": {"dark": {"color": "#f2b7c2"}, "light": {"color": "#80515c"}},
            "outline": {"dark": {"color": "#958e99"}, "light": {"color": "#7b757f"}},
            "error": {"dark": {"color": "#ffb4ab"}, "light": {"color": "#ba1a1a"}},
        },
        "base16": {
            "base00": {"dark": {"color": "#151218"}, "light": {"color": "#ffffff"}},
            "base03": {"dark": {"color": "#847793"}, "light": {"color": "#a399ae"}},
            "base05": {"dark": {"color": "#c1bbc9"}, "light": {"color": "#655578"}},
            "base07": {"dark": {"color": "#ffffff"}, "light": {"color": "#271141"}},
            "base08": {"dark": {"color": "#ffb4ab"}, "light": {"color": "#ba1a1a"}},
            "base09": {"dark": {"color": "#ff9e80"}, "light": {"color": "#c44500"}},
            "base0a": {"dark": {"color": "#f9e2af"}, "light": {"color": "#df8e1d"}},
            "base0b": {"dark": {"color": "#a6e3a1"}, "light": {"color": "#40a02b"}},
            "base0c": {"dark": {"color": "#94e2d5"}, "light": {"color": "#179299"}},
            "base0d": {"dark": {"color": "#89b4fa"}, "light": {"color": "#1e66f5"}},
            "base0e": {"dark": {"color": "#d6bbfb"}, "light": {"color": "#6b538c"}},
        },
    }

    dark_palette = parse_matugen_json(sample_v4, mode="dark")
    assert dark_palette.mode == "dark"
    assert dark_palette.source == "wallpaper"
    assert dark_palette.material.background == "#151218"
    assert dark_palette.material.primary == "#d6bbfb"
    assert dark_palette.ansi.color0 == "#151218"
    assert dark_palette.ansi.color1 == "#ffb4ab"
    assert dark_palette.ansi.color4 == "#89b4fa"

    light_palette = parse_matugen_json(sample_v4, mode="light")
    assert light_palette.mode == "light"
    assert light_palette.material.background == "#fff7ff"
    assert light_palette.material.primary == "#6b538c"
    assert light_palette.ansi.color0 == "#ffffff"


def test_parse_matugen_v2_v3_json_synthesizes_ansi() -> None:
    sample_v2 = {
        "colors": {
            "dark": {
                "background": "#101418",
                "on_background": "#e0e2e8",
                "surface": "#101418",
                "on_surface": "#e0e2e8",
                "primary": "#9ccbfb",
                "on_primary": "#003354",
                "secondary": "#b8c8da",
                "tertiary": "#d2bfe7",
                "outline": "#8c9198",
                "error": "#ffb4ab",
            }
        }
    }

    palette = parse_matugen_json(sample_v2, mode="dark", wallpaper="/tmp/bg.jpg")
    assert palette.name == "wallpaper-bg"
    assert palette.material.primary == "#9ccbfb"
    assert palette.ansi.color0 == "#101418"
    assert palette.ansi.color4 == "#9ccbfb"
    assert len(palette.ansi.as_dict()) == 16


def test_parse_matugen_invalid_payload_raises() -> None:
    with pytest.raises(MatugenError):
        parse_matugen_json({}, mode="dark")

    with pytest.raises(ValidationError):
        KameleonState(active_slot="C")  # type: ignore[arg-type]


def test_extract_from_wallpaper_passes_source_color_index_and_falls_back(tmp_path: Path) -> None:
    wall = tmp_path / "wall.png"
    wall.write_bytes(b"fake-png")

    sample_json = json.dumps(
        {
            "colors": {
                "background": {"dark": {"color": "#151218"}},
                "on_background": {"dark": {"color": "#e7e0e8"}},
                "surface": {"dark": {"color": "#151218"}},
                "on_surface": {"dark": {"color": "#e7e0e8"}},
                "primary": {"dark": {"color": "#d6bbfb"}},
                "on_primary": {"dark": {"color": "#3b255b"}},
                "secondary": {"dark": {"color": "#cfc2da"}},
                "tertiary": {"dark": {"color": "#f2b7c2"}},
                "outline": {"dark": {"color": "#958e99"}},
                "error": {"dark": {"color": "#ffb4ab"}},
            }
        }
    )

    calls: list[list[str]] = []

    def fake_run_v4(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        assert kwargs.get("stdin") == subprocess.DEVNULL
        return subprocess.CompletedProcess(cmd, 0, sample_json, "")

    with (
        patch("kameleon.sources.matugen.shutil.which", return_value="/usr/bin/matugen"),
        patch("kameleon.sources.matugen.subprocess.run", side_effect=fake_run_v4),
    ):
        palette = extract_from_wallpaper(wall, mode="dark")
        assert palette.material.primary == "#d6bbfb"
        assert len(calls) == 1
        assert "--source-color-index" in calls[0]
        assert calls[0][calls[0].index("--source-color-index") + 1] == "0"

    # simulate older matugen rejecting --source-color-index
    calls.clear()

    def fake_run_legacy(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if "--source-color-index" in cmd:
            return subprocess.CompletedProcess(cmd, 2, "", "error: unexpected argument '--source-color-index' found")
        return subprocess.CompletedProcess(cmd, 0, sample_json, "")

    with (
        patch("kameleon.sources.matugen.shutil.which", return_value="/usr/bin/matugen"),
        patch("kameleon.sources.matugen.subprocess.run", side_effect=fake_run_legacy),
    ):
        palette = extract_from_wallpaper(wall, mode="dark")
        assert palette.material.primary == "#d6bbfb"
        assert len(calls) == 2
        assert "--source-color-index" in calls[0]
        assert "--source-color-index" not in calls[1]


def test_boost_palette_contrast_preserves_readability_on_all_builtin_presets() -> None:
    from kameleon.contrast import boost_palette_contrast

    for meta in list_presets():
        if not meta.builtin:
            continue
        base = get_preset(meta.name)
        boosted = boost_palette_contrast(base)
        m = boosted.material

        # text-on-background and text-on-surface must remain clearly readable
        assert _contrast_ratio(m.on_background, m.background) >= 7.0, meta.name
        assert _contrast_ratio(m.on_surface, m.surface) >= 6.0, meta.name
        assert _contrast_ratio(m.on_surface, m.surface_container_high) >= 6.0, meta.name
        assert _contrast_ratio(m.on_surface_variant, m.surface) >= 4.5, meta.name
        assert _contrast_ratio(m.on_surface_variant, m.surface_container_high) >= 4.5, meta.name
        assert _contrast_ratio(m.on_primary, m.primary) >= 4.5, meta.name
        assert _contrast_ratio(m.on_primary_container, m.primary_container) >= 4.5, meta.name
        assert _contrast_ratio(m.on_secondary_container, m.secondary_container) >= 4.5, meta.name
        assert _contrast_ratio(m.on_tertiary_container, m.tertiary_container) >= 4.5, meta.name
        assert _contrast_ratio(m.on_error_container, m.error_container) >= 4.5, meta.name

        # surface hierarchy separation should increase slightly
        base_diff = _contrast_ratio(base.material.surface_container_high, base.material.background)
        boosted_diff = _contrast_ratio(m.surface_container_high, m.background)
        assert boosted_diff > base_diff, f"{meta.name} surface separation did not increase"


def test_extract_from_wallpaper_with_contrast_and_fallback(tmp_path: Path) -> None:
    wall = tmp_path / "wall.png"
    wall.write_bytes(b"png")

    sample_json = json.dumps(
        {
            "colors": {
                "background": {"dark": {"color": "#151218"}},
                "on_background": {"dark": {"color": "#e7e0e8"}},
                "surface": {"dark": {"color": "#151218"}},
                "surface_container_high": {"dark": {"color": "#2b2830"}},
                "on_surface": {"dark": {"color": "#e7e0e8"}},
                "on_surface_variant": {"dark": {"color": "#958e99"}},
                "primary": {"dark": {"color": "#d6bbfb"}},
                "on_primary": {"dark": {"color": "#3b255b"}},
                "secondary": {"dark": {"color": "#cfc2da"}},
                "tertiary": {"dark": {"color": "#f2b7c2"}},
                "outline": {"dark": {"color": "#958e99"}},
                "error": {"dark": {"color": "#ffb4ab"}},
            }
        }
    )

    calls: list[list[str]] = []

    def fake_run_with_contrast(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, sample_json, "")

    with (
        patch("kameleon.sources.matugen.shutil.which", return_value="/usr/bin/matugen"),
        patch("kameleon.sources.matugen.subprocess.run", side_effect=fake_run_with_contrast),
    ):
        palette = extract_from_wallpaper(wall, mode="dark", contrast=0.30)
        assert "--contrast" in calls[0]
        assert calls[0][calls[0].index("--contrast") + 1] == "0.30"
        # readability guard still guarantees on_surface_variant meets >= 4.5
        assert _contrast_ratio(palette.material.on_surface_variant, palette.material.surface_container_high) >= 4.5


def _hls_saturation(hex_color: str) -> float:
    import colorsys

    r, g, b = hex_to_rgb(hex_color)
    return colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)[2]


def test_apply_color_multiplier_scales_accents_and_protects_text() -> None:
    from kameleon.contrast import apply_color_multiplier

    mocha = get_preset("catppuccin-mocha")
    assert apply_color_multiplier(mocha, 1.0) == mocha

    muted = apply_color_multiplier(mocha, 0.8)
    vivid = apply_color_multiplier(mocha, 1.5)

    assert _hls_saturation(muted.material.primary) < _hls_saturation(mocha.material.primary)
    assert _hls_saturation(vivid.material.primary) > _hls_saturation(mocha.material.primary)

    # text saturation change is dampened relative to accent colors
    base_text_sat = _hls_saturation(mocha.material.on_surface)
    vivid_text_sat = _hls_saturation(vivid.material.on_surface)
    assert abs(vivid_text_sat - base_text_sat) <= 0.15

    # readability guarantees hold across both multipliers
    for pal in (muted, vivid):
        assert _contrast_ratio(pal.material.on_background, pal.material.background) >= 7.0
        assert _contrast_ratio(pal.material.on_surface, pal.material.surface) >= 6.0
        assert _contrast_ratio(pal.material.on_surface_variant, pal.material.surface_container) >= 4.5
        assert _contrast_ratio(pal.ansi.color15, pal.material.background) >= 5.5

    calls.clear()

    def fake_run_no_contrast_flag(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        if "--contrast" in cmd:
            return subprocess.CompletedProcess(cmd, 2, "", "error: unexpected argument '--contrast' found")
        return subprocess.CompletedProcess(cmd, 0, sample_json, "")

    with (
        patch("kameleon.sources.matugen.shutil.which", return_value="/usr/bin/matugen"),
        patch("kameleon.sources.matugen.subprocess.run", side_effect=fake_run_no_contrast_flag),
    ):
        palette = extract_from_wallpaper(wall, mode="dark", contrast=0.30)
        assert len(calls) == 2
        assert "--contrast" in calls[0]
        assert "--contrast" not in calls[1]
        # fallback applies python contrast boost
        assert palette.material.background != "#151218"
        assert _contrast_ratio(palette.material.on_surface_variant, palette.material.surface_container_high) >= 4.5


def _hls_saturation(hex_color: str) -> float:
    import colorsys

    r, g, b = hex_to_rgb(hex_color)
    return colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)[2]


def test_apply_color_multiplier_scales_accents_and_protects_text() -> None:
    from kameleon.contrast import apply_color_multiplier

    mocha = get_preset("catppuccin-mocha")
    assert apply_color_multiplier(mocha, 1.0) == mocha

    muted = apply_color_multiplier(mocha, 0.8)
    vivid = apply_color_multiplier(mocha, 1.5)

    assert _hls_saturation(muted.material.primary) < _hls_saturation(mocha.material.primary)
    assert _hls_saturation(vivid.material.primary) > _hls_saturation(mocha.material.primary)

    # text saturation change is dampened relative to accent colors
    base_text_sat = _hls_saturation(mocha.material.on_surface)
    vivid_text_sat = _hls_saturation(vivid.material.on_surface)
    assert abs(vivid_text_sat - base_text_sat) <= 0.15

    # readability guarantees hold across both multipliers
    for pal in (muted, vivid):
        assert _contrast_ratio(pal.material.on_background, pal.material.background) >= 7.0
        assert _contrast_ratio(pal.material.on_surface, pal.material.surface) >= 6.0
        assert _contrast_ratio(pal.material.on_surface_variant, pal.material.surface_container) >= 4.5
        assert _contrast_ratio(pal.ansi.color15, pal.material.background) >= 5.5
