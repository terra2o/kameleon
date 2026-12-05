from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kameleon.schema import (
    AnsiColors,
    MaterialColors,
    Palette,
    ThemeMode,
    get_config_dir,
)


@dataclass(frozen=True)
class PresetMeta:
    name: str
    display_name: str
    mode: ThemeMode
    paired_preset: str | None = None
    builtin: bool = True


_CATPPUCCIN_MOCHA_DATA: dict[str, Any] = {
    "name": "catppuccin-mocha",
    "display_name": "Catppuccin Mocha",
    "mode": "dark",
    "paired_preset": "catppuccin-latte",
    "material": {
        "background": "#1e1e2e",
        "on_background": "#cdd6f4",
        "surface": "#1e1e2e",
        "surface_dim": "#181825",
        "surface_bright": "#313244",
        "surface_container_lowest": "#11111b",
        "surface_container_low": "#181825",
        "surface_container": "#242437",
        "surface_container_high": "#313244",
        "surface_container_highest": "#45475a",
        "surface_variant": "#313244",
        "on_surface": "#cdd6f4",
        "on_surface_variant": "#a6adc8",
        "primary": "#cba6f7",
        "on_primary": "#11111b",
        "primary_container": "#453459",
        "on_primary_container": "#eeddff",
        "secondary": "#89b4fa",
        "on_secondary": "#11111b",
        "secondary_container": "#2c3d59",
        "on_secondary_container": "#d6e6ff",
        "tertiary": "#f5c2e7",
        "on_tertiary": "#11111b",
        "tertiary_container": "#543b4d",
        "on_tertiary_container": "#ffe6f7",
        "outline": "#6c7086",
        "outline_variant": "#45475a",
        "error": "#f38ba8",
        "on_error": "#11111b",
        "error_container": "#592b38",
        "on_error_container": "#ffd9e2",
        "inverse_surface": "#cdd6f4",
        "inverse_on_surface": "#1e1e2e",
        "inverse_primary": "#8839ef",
        "shadow": "#11111b",
        "scrim": "#11111b",
    },
    "ansi": {
        "color0": "#45475a",
        "color1": "#f38ba8",
        "color2": "#a6e3a1",
        "color3": "#f9e2af",
        "color4": "#89b4fa",
        "color5": "#f5c2e7",
        "color6": "#94e2d5",
        "color7": "#bac2de",
        "color8": "#585b70",
        "color9": "#f38ba8",
        "color10": "#a6e3a1",
        "color11": "#f9e2af",
        "color12": "#89b4fa",
        "color13": "#f5c2e7",
        "color14": "#94e2d5",
        "color15": "#a6adc8",
    },
}

_CATPPUCCIN_LATTE_DATA: dict[str, Any] = {
    "name": "catppuccin-latte",
    "display_name": "Catppuccin Latte",
    "mode": "light",
    "paired_preset": "catppuccin-mocha",
    "material": {
        "background": "#eff1f5",
        "on_background": "#4c4f69",
        "surface": "#eff1f5",
        "surface_dim": "#dce0e8",
        "surface_bright": "#ffffff",
        "surface_container_lowest": "#ffffff",
        "surface_container_low": "#e6e9ef",
        "surface_container": "#dce0e8",
        "surface_container_high": "#ccd0da",
        "surface_container_highest": "#bcc0cc",
        "surface_variant": "#ccd0da",
        "on_surface": "#4c4f69",
        "on_surface_variant": "#6c6f85",
        "primary": "#8839ef",
        "on_primary": "#eff1f5",
        "primary_container": "#e6d4fc",
        "on_primary_container": "#3c1275",
        "secondary": "#1e66f5",
        "on_secondary": "#eff1f5",
        "secondary_container": "#d4e2fc",
        "on_secondary_container": "#0b2e75",
        "tertiary": "#ea76cb",
        "on_tertiary": "#eff1f5",
        "tertiary_container": "#fadcf2",
        "on_tertiary_container": "#661b52",
        "outline": "#8c8fa1",
        "outline_variant": "#bcc0cc",
        "error": "#d20f39",
        "on_error": "#eff1f5",
        "error_container": "#fbd5dd",
        "on_error_container": "#6e061c",
        "inverse_surface": "#4c4f69",
        "inverse_on_surface": "#eff1f5",
        "inverse_primary": "#cba6f7",
        "shadow": "#4c4f69",
        "scrim": "#4c4f69",
    },
    "ansi": {
        "color0": "#5c5f77",
        "color1": "#d20f39",
        "color2": "#40a02b",
        "color3": "#df8e1d",
        "color4": "#1e66f5",
        "color5": "#ea76cb",
        "color6": "#179299",
        "color7": "#acb0be",
        "color8": "#6c6f85",
        "color9": "#d20f39",
        "color10": "#40a02b",
        "color11": "#df8e1d",
        "color12": "#1e66f5",
        "color13": "#ea76cb",
        "color14": "#179299",
        "color15": "#bcc0cc",
    },
}

BUILTIN_PRESETS: dict[str, dict[str, Any]] = {
    "catppuccin-mocha": _CATPPUCCIN_MOCHA_DATA,
    "catppuccin-latte": _CATPPUCCIN_LATTE_DATA,
}


def _user_presets_dir() -> Path:
    return get_config_dir() / "presets"


def _load_all_raw_presets() -> dict[str, tuple[dict[str, Any], bool]]:
    presets: dict[str, tuple[dict[str, Any], bool]] = {
        key: (data, True) for key, data in BUILTIN_PRESETS.items()
    }
    user_dir = _user_presets_dir()
    if user_dir.is_dir():
        for path in sorted(user_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                name = str(data.get("name") or path.stem).lower()
                presets[name] = (data, False)
            except Exception:
                continue
    return presets


def list_presets() -> list[PresetMeta]:
    items: list[PresetMeta] = []
    for name, (data, is_builtin) in sorted(_load_all_raw_presets().items()):
        items.append(
            PresetMeta(
                name=name,
                display_name=str(data.get("display_name") or name),
                mode=data["mode"],
                paired_preset=data.get("paired_preset"),
                builtin=is_builtin,
            )
        )
    return items


def get_paired_preset(name: str, target_mode: ThemeMode) -> str | None:
    presets = _load_all_raw_presets()
    entry = presets.get(name.lower())
    if not entry:
        return None
    data, _ = entry
    if data.get("mode") == target_mode:
        return name.lower()
    paired = data.get("paired_preset")
    if isinstance(paired, str) and paired.lower() in presets:
        paired_data, _ = presets[paired.lower()]
        if paired_data.get("mode") == target_mode:
            return paired.lower()
    return None


def get_preset(name: str) -> Palette:
    key = name.strip().lower()
    presets = _load_all_raw_presets()
    if key not in presets:
        available = ", ".join(sorted(presets.keys()))
        raise KeyError(f"unknown preset '{name}'. available presets: {available}")

    data, _ = presets[key]
    return Palette(
        name=key,
        mode=data["mode"],
        source="preset",
        wallpaper=None,
        material=MaterialColors.model_validate(data["material"]),
        ansi=AnsiColors.model_validate(data["ansi"]),
    )
