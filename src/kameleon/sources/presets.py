from __future__ import annotations

import json
from dataclasses import dataclass, field
from importlib import resources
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
    swatches: dict[str, str] = field(default_factory=dict)


def _load_builtin_presets() -> dict[str, dict[str, Any]]:
    presets: dict[str, dict[str, Any]] = {}
    presets_pkg = resources.files("kameleon").joinpath("presets")
    entries = sorted(
        (entry for entry in presets_pkg.iterdir() if entry.name.endswith(".json")),
        key=lambda entry: entry.name,
    )
    for entry in entries:
        data = json.loads(entry.read_text(encoding="utf-8"))
        name = str(data.get("name") or Path(entry.name).stem).lower()
        presets[name] = data
    return presets


BUILTIN_PRESETS: dict[str, dict[str, Any]] = _load_builtin_presets()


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


def _extract_swatches(data: dict[str, Any]) -> dict[str, str]:
    mat = data.get("material")
    if not isinstance(mat, dict):
        return {}
    keys = ("background", "surface", "primary", "secondary", "tertiary", "on_surface")
    return {k: str(mat[k]) for k in keys if isinstance(mat.get(k), str)}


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
                swatches=_extract_swatches(data),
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
