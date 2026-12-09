from __future__ import annotations

import configparser
import json
import os
import re
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, atomic_write_text, get_config_dir
from kameleon.targets.base import Target, TargetResult

_EDITOR_SETTINGS_RE = re.compile(r"^editor_settings-4(?:\.(\d+))?\.tres$")
_SECTION_RE = re.compile(r"^\[([^\]]+)\]\s*$")
_ASSIGN_RE = re.compile(r"^([^=\s][^=]*?)\s*=\s*(.*)$")


def resolve_godot_config_dir(
    override: Path | None = None,
    *,
    home: Path | None = None,
    xdg_config_home: Path | None = None,
) -> Path:
    if override is not None:
        return override.expanduser()

    base_home = home or Path.home()
    if xdg_config_home is not None:
        config_root = xdg_config_home
    else:
        env_xdg = os.environ.get("XDG_CONFIG_HOME")
        config_root = Path(env_xdg).expanduser() if env_xdg else (base_home / ".config")

    native_dir = config_root / "godot"
    flatpak_app = base_home / ".var" / "app" / "org.godotengine.Godot"

    if native_dir.is_dir():
        return native_dir
    if flatpak_app.is_dir():
        return flatpak_app / "config" / "godot"
    return native_dir


def is_godot_editor_settings_filename(filename: str) -> bool:
    return _EDITOR_SETTINGS_RE.match(filename) is not None


def get_godot_cache_path() -> Path:
    return get_config_dir() / "godot-theme.json"


def find_godot_editor_settings(config_dir: Path) -> list[Path]:
    if not config_dir.is_dir():
        return []
    matches = [
        entry
        for entry in config_dir.iterdir()
        if entry.is_file() and _EDITOR_SETTINGS_RE.match(entry.name)
    ]
    return sorted(matches, key=lambda p: p.name)


def _format_channel(byte_val: int) -> str:
    if byte_val <= 0:
        return "0"
    if byte_val >= 255:
        return "1"
    return f"{byte_val / 255.0:.6f}".rstrip("0").rstrip(".")


def hex_to_godot_color(hex_value: str) -> str:
    cleaned = hex_value.strip().strip('"').lstrip("#")
    if len(cleaned) == 6:
        cleaned += "ff"
    if len(cleaned) != 8:
        raise ValueError(f"invalid hex color for godot: {hex_value!r}")
    r = _format_channel(int(cleaned[0:2], 16))
    g = _format_channel(int(cleaned[2:4], 16))
    b = _format_channel(int(cleaned[4:6], 16))
    a = _format_channel(int(cleaned[6:8], 16))
    return f"Color({r}, {g}, {b}, {a})"


def _parse_tet_colors(rendered_tet: str) -> dict[str, str]:
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # type: ignore[assignment]
    parser.read_string(rendered_tet)
    if not parser.has_section("color_theme"):
        return {}
    return {
        key: value.strip().strip('"')
        for key, value in parser.items("color_theme")
    }


def _theme_preset_key(settings_path: Path, content: str) -> str:
    if "interface/theme/color_preset" in content:
        return "interface/theme/color_preset"
    match = _EDITOR_SETTINGS_RE.match(settings_path.name)
    if match and match.group(1) is not None and int(match.group(1)) >= 6:
        return "interface/theme/color_preset"
    return "interface/theme/preset"


def patch_editor_settings_text(content: str, updates: dict[str, str]) -> tuple[str, bool]:
    lines = content.splitlines()
    resource_start: int | None = None
    resource_end = len(lines)

    for idx, line in enumerate(lines):
        sec = _SECTION_RE.match(line.strip())
        if sec:
            name = sec.group(1).strip()
            if name == "resource":
                resource_start = idx
            elif resource_start is not None:
                resource_end = idx
                break

    if resource_start is None:
        return content, False

    seen: set[str] = set()
    patched_lines: list[str] = list(lines[: resource_start + 1])

    for line in lines[resource_start + 1 : resource_end]:
        match = _ASSIGN_RE.match(line)
        if match:
            key = match.group(1).strip()
            if key in updates:
                patched_lines.append(f"{key} = {updates[key]}")
                seen.add(key)
                continue
        patched_lines.append(line)

    missing = [f"{key} = {value}" for key, value in updates.items() if key not in seen]
    if missing:
        # insert missing keys before trailing blank lines in [resource]
        insert_at = len(patched_lines)
        while insert_at > resource_start + 1 and not patched_lines[insert_at - 1].strip():
            insert_at -= 1
        patched_lines[insert_at:insert_at] = missing

    patched_lines.extend(lines[resource_end:])
    return "\n".join(patched_lines) + "\n", True


class GodotTarget(Target):
    name = "godot"

    def __init__(
        self,
        config_dir: Path | None = None,
        cache_path: Path | None = None,
    ) -> None:
        self.config_dir = resolve_godot_config_dir(config_dir)
        self.theme_path = self.config_dir / "text_editor_themes" / "Kameleon.tet"
        self.cache_path = cache_path or get_godot_cache_path()

    def _patch_settings_files(
        self,
        base_updates: dict[str, str],
        *,
        only_if_changed: bool = False,
    ) -> tuple[int, list[str]]:
        settings_files = find_godot_editor_settings(self.config_dir)
        patched_count = 0
        warnings: list[str] = []

        for settings_path in settings_files:
            raw = settings_path.read_text(encoding="utf-8")
            updates: dict[str, str] = {
                _theme_preset_key(settings_path, raw): '"Custom"',
                **base_updates,
            }

            patched, ok = patch_editor_settings_text(raw, updates)
            if not ok:
                warnings.append(f"skipped {settings_path.name}: missing [resource] section")
                continue
            if only_if_changed and patched == raw:
                continue
            atomic_write_text(settings_path, patched)
            patched_count += 1

        return patched_count, warnings

    def sync(self, *, only_if_changed: bool = True) -> TargetResult:
        if not self.cache_path.is_file():
            return TargetResult(
                name=self.name,
                applied=False,
                message="no cached godot theme to sync",
            )
        try:
            data = json.loads(self.cache_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return TargetResult(
                name=self.name,
                applied=False,
                message=f"failed to read {self.cache_path}",
                warnings=[str(exc)],
            )
        if not isinstance(data, dict):
            return TargetResult(
                name=self.name,
                applied=False,
                message=f"invalid godot theme cache in {self.cache_path}",
            )

        base_updates = {str(k): str(v) for k, v in data.items()}
        patched_count, warnings = self._patch_settings_files(
            base_updates,
            only_if_changed=only_if_changed,
        )
        if patched_count:
            msg = f"re-synced {patched_count} editor_settings file(s)"
        else:
            msg = "editor_settings already up to date"
        return TargetResult(
            name=self.name,
            applied=patched_count > 0,
            message=msg,
            warnings=warnings,
        )

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        rendered = renderer.render("godot.tet.j2", palette)
        atomic_write_text(self.theme_path, rendered)

        tet_colors = _parse_tet_colors(rendered)
        is_dark = palette.mode == "dark"
        base_updates: dict[str, str] = {
            "interface/theme/base_color": hex_to_godot_color(palette.material.background),
            "interface/theme/accent_color": hex_to_godot_color(palette.material.primary),
            "interface/theme/contrast": "0.2" if is_dark else "0.06",
            "interface/theme/icon_saturation": "0.6" if is_dark else "1.0",
            "text_editor/theme/color_theme": '"Kameleon"',
        }
        for key, hex_rgba in tet_colors.items():
            base_updates[f"text_editor/theme/highlighting/{key}"] = hex_to_godot_color(hex_rgba)

        # persist desired patch so daemon can re-apply if godot overwrites editor_settings on exit
        atomic_write_text(self.cache_path, json.dumps(base_updates, indent=2) + "\n")

        patched_count, warnings = self._patch_settings_files(base_updates, only_if_changed=False)

        if patched_count:
            suffix = f"and patched {patched_count} editor_settings file(s)"
        else:
            suffix = "(no editor_settings-4*.tres found)"

        return TargetResult(
            name=self.name,
            applied=True,
            message=f"wrote {self.theme_path} {suffix} (mode={palette.mode})",
            warnings=warnings,
        )
