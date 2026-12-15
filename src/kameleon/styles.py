from __future__ import annotations

import configparser
import os
import shutil
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Literal

from kameleon.schema import Config, ThemeMode, atomic_write_text
from kameleon.targets.base import TargetResult

StyleKind = Literal["application", "plasma", "cursor", "icons", "splash"]

STYLE_KINDS: tuple[StyleKind, ...] = ("application", "plasma", "cursor", "icons", "splash")

STYLE_FIELDS: dict[StyleKind, tuple[str, str]] = {
    "application": ("dark_application_style", "light_application_style"),
    "plasma": ("dark_plasma_style", "light_plasma_style"),
    "cursor": ("dark_cursor_theme", "light_cursor_theme"),
    "icons": ("dark_icon_theme", "light_icon_theme"),
    "splash": ("dark_splash_screen", "light_splash_screen"),
}

_BUILTIN_QT_STYLES: tuple[str, ...] = ("Breeze", "Fusion", "Windows")

_QT_STYLE_PLUGIN_MAP: dict[str, str] = {
    "breeze": "Breeze",
    "breeze6": "Breeze",
    "klassy": "Klassy",
    "klassy6": "Klassy",
    "kvantum": "kvantum",
    "oxygen": "Oxygen",
    "oxygen6": "Oxygen",
    "lightly": "Lightly",
    "lightly6": "Lightly",
    "qt6ct-style": "qt6ct-style",
    "unionwidgetsstyle": "Union",
}

_ICON_SUBDIRS: frozenset[str] = frozenset(
    {"16x16", "22x22", "24x24", "32x32", "48x48", "64x64", "128x128", "scalable", "apps", "places"}
)


def _xdg_config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return Path(xdg).expanduser() if xdg else Path.home() / ".config"


def _xdg_data_dirs() -> list[Path]:
    dirs: list[Path] = []
    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    dirs.append(Path(xdg_data_home).expanduser() if xdg_data_home else Path.home() / ".local" / "share")

    raw_dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share")
    for entry in raw_dirs.split(":"):
        cleaned = entry.strip()
        if cleaned:
            path = Path(cleaned).expanduser()
            if path not in dirs:
                dirs.append(path)
    return dirs


def get_configured_style(config: Config, kind: StyleKind, mode: ThemeMode) -> str | None:
    """Return the configured style name for a kind and mode, or None if disabled/unset."""
    if not config.enable_style_switcher:
        return None
    dark_field, light_field = STYLE_FIELDS[kind]
    raw = getattr(config, dark_field if mode == "dark" else light_field)
    if not raw or not str(raw).strip():
        return None
    return str(raw).strip()


def list_application_styles(plugin_dirs: Iterable[Path] | None = None) -> list[str]:
    """List available Qt6 application widget styles."""
    styles: set[str] = set(_BUILTIN_QT_STYLES)
    search_dirs = list(plugin_dirs) if plugin_dirs is not None else [
        Path("/usr/lib64/qt6/plugins/styles"),
        Path("/usr/lib/qt6/plugins/styles"),
        Path("/usr/lib/x86_64-linux-gnu/qt6/plugins/styles"),
    ]
    for directory in search_dirs:
        if not directory.is_dir():
            continue
        for item in directory.iterdir():
            if item.suffix != ".so":
                continue
            stem = item.stem
            if stem.startswith("lib"):
                stem = stem[3:]
            mapped = _QT_STYLE_PLUGIN_MAP.get(stem.lower())
            if mapped:
                styles.add(mapped)
            elif stem:
                styles.add(stem)
    return sorted(styles, key=str.casefold)


def list_plasma_styles(data_dirs: Iterable[Path] | None = None) -> list[str]:
    """List installed Plasma desktoptheme IDs."""
    found: set[str] = set()
    for base in data_dirs or _xdg_data_dirs():
        theme_root = base / "plasma" / "desktoptheme"
        if not theme_root.is_dir():
            continue
        for entry in theme_root.iterdir():
            if not entry.is_dir():
                continue
            if (entry / "metadata.json").is_file() or (entry / "metadata.desktop").is_file():
                found.add(entry.name)
    return sorted(found, key=str.casefold)


def list_cursor_themes(data_dirs: Iterable[Path] | None = None) -> list[str]:
    """List installed X11/Wayland cursor theme names."""
    found: set[str] = set()
    for base in data_dirs or _xdg_data_dirs():
        icons_root = base / "icons"
        if not icons_root.is_dir():
            continue
        for entry in icons_root.iterdir():
            if entry.is_dir() and (entry / "cursors").is_dir():
                found.add(entry.name)
    return sorted(found, key=str.casefold)


def _is_hidden_icon_theme(index_path: Path) -> bool:
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str
    try:
        parser.read(index_path, encoding="utf-8")
    except Exception:
        return False
    if parser.has_option("Icon Theme", "Hidden"):
        return parser.get("Icon Theme", "Hidden").strip().lower() == "true"
    return False


def list_icon_themes(data_dirs: Iterable[Path] | None = None) -> list[str]:
    """List installed icon theme names, excluding hidden and cursor-only themes."""
    found: set[str] = set()
    for base in data_dirs or _xdg_data_dirs():
        icons_root = base / "icons"
        if not icons_root.is_dir():
            continue
        for entry in icons_root.iterdir():
            if not entry.is_dir():
                continue
            index_file = entry / "index.theme"
            if not index_file.is_file() or _is_hidden_icon_theme(index_file):
                continue
            # skip cursor-only directories that have no icon size/category folders
            subdirs = {p.name for p in entry.iterdir() if p.is_dir()}
            if "cursors" in subdirs and not (subdirs & _ICON_SUBDIRS):
                continue
            found.add(entry.name)
    return sorted(found, key=str.casefold)


def list_splash_screens(data_dirs: Iterable[Path] | None = None) -> list[str]:
    """List installed Plasma splash screen package IDs plus 'None'."""
    found: set[str] = {"None"}
    for base in data_dirs or _xdg_data_dirs():
        lnf_root = base / "plasma" / "look-and-feel"
        if lnf_root.is_dir():
            for entry in lnf_root.iterdir():
                if entry.is_dir() and (entry / "contents" / "splash").is_dir():
                    found.add(entry.name)
        ksplash_root = base / "plasma" / "ksplash"
        if ksplash_root.is_dir():
            for entry in ksplash_root.iterdir():
                if entry.is_dir():
                    found.add(entry.name)
    ordered = sorted(item for item in found if item != "None")
    return ["None", *ordered]


def list_all_styles() -> dict[StyleKind, list[str]]:
    """Return discovered styles for all supported style categories."""
    return {
        "application": list_application_styles(),
        "plasma": list_plasma_styles(),
        "cursor": list_cursor_themes(),
        "icons": list_icon_themes(),
        "splash": list_splash_screens(),
    }


def _apply_plasma_tool(target_name: str, binary: str, value: str) -> TargetResult:
    tool_bin = shutil.which(binary)
    if not tool_bin:
        return TargetResult(
            name=target_name,
            applied=False,
            message=f"{binary} not found",
            warnings=[f"{binary} not found in PATH; skipped {target_name} switch"],
        )

    proc = subprocess.run(
        [tool_bin, value],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return TargetResult(
            name=target_name,
            applied=False,
            message=f"failed to apply {value}",
            warnings=[f"{binary} failed: {err}"],
        )

    return TargetResult(
        name=target_name,
        applied=True,
        message=f"applied {value}",
    )


def _write_kde_ini_fallback(config_path: Path, group: str, updates: dict[str, str]) -> None:
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str
    if config_path.is_file():
        parser.read(config_path, encoding="utf-8")
    if not parser.has_section(group):
        parser.add_section(group)
    for key, val in updates.items():
        parser.set(group, key, val)

    lines: list[str] = []
    for section in parser.sections():
        lines.append(f"[{section}]")
        for key, val in parser.items(section):
            lines.append(f"{key}={val}")
        lines.append("")
    atomic_write_text(config_path, "\n".join(lines).rstrip() + "\n")


def _write_kde_config(file_name: str, group: str, updates: dict[str, str]) -> list[str]:
    warnings: list[str] = []
    kwrite = shutil.which("kwriteconfig6")
    if kwrite:
        for key, val in updates.items():
            proc = subprocess.run(
                [kwrite, "--file", file_name, "--group", group, "--key", key, val],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
                warnings.append(f"kwriteconfig6 failed for {file_name} [{group}] {key}: {err}")
        return warnings

    config_path = _xdg_config_dir() / file_name
    _write_kde_ini_fallback(config_path, group, updates)
    return warnings


def _emit_kde_style_reload(change_type: int, notify_group: str, notify_key: str) -> list[str]:
    warnings: list[str] = []
    dbus_send = shutil.which("dbus-send")
    gdbus = shutil.which("gdbus")

    if dbus_send:
        proc = subprocess.run(
            [
                dbus_send,
                "--session",
                "--type=signal",
                "/KGlobalSettings",
                "org.kde.KGlobalSettings.notifyChange",
                f"int32:{change_type}",
                "int32:0",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
            warnings.append(f"dbus-send KGlobalSettings.notifyChange failed: {err}")
    elif gdbus:
        proc = subprocess.run(
            [
                gdbus,
                "emit",
                "--session",
                "--object-path",
                "/KGlobalSettings",
                "--signal",
                "org.kde.KGlobalSettings.notifyChange",
                str(change_type),
                "0",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
            warnings.append(f"gdbus KGlobalSettings.notifyChange failed: {err}")

    if gdbus:
        payload = f"{{'{notify_group}': [b'{notify_key}']}}"
        proc = subprocess.run(
            [
                gdbus,
                "emit",
                "--session",
                "--object-path",
                "/kdeglobals",
                "--signal",
                "org.kde.kconfig.notify.ConfigChanged",
                payload,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
            warnings.append(f"gdbus ConfigChanged failed: {err}")

    return warnings


def apply_plasma_style(theme_name: str) -> TargetResult:
    """Apply a KDE Plasma desktoptheme via plasma-apply-desktoptheme."""
    return _apply_plasma_tool("plasma-style", "plasma-apply-desktoptheme", theme_name)


def apply_cursor_theme(theme_name: str) -> TargetResult:
    """Apply a cursor theme via plasma-apply-cursortheme."""
    return _apply_plasma_tool("cursor-theme", "plasma-apply-cursortheme", theme_name)


def apply_application_style(style_name: str) -> TargetResult:
    """Set KDE Application Style (widgetStyle) in kdeglobals and notify running apps."""
    warnings = _write_kde_config("kdeglobals", "KDE", {"widgetStyle": style_name})
    # KGlobalSettings::StyleChanged == 2
    warnings.extend(_emit_kde_style_reload(2, "KDE", "widgetStyle"))
    return TargetResult(
        name="application-style",
        applied=True,
        message=f"set widgetStyle to {style_name}",
        warnings=warnings,
    )


def apply_icon_theme(theme_name: str) -> TargetResult:
    """Set KDE Icon Theme in kdeglobals and notify running apps."""
    warnings = _write_kde_config("kdeglobals", "Icons", {"Theme": theme_name})
    # KGlobalSettings::IconChanged == 4
    warnings.extend(_emit_kde_style_reload(4, "Icons", "Theme"))
    return TargetResult(
        name="icon-theme",
        applied=True,
        message=f"set icon theme to {theme_name}",
        warnings=warnings,
    )


def apply_splash_screen(theme_name: str) -> TargetResult:
    """Set KDE Splash Screen in ksplashrc."""
    is_none = theme_name.strip().lower() == "none"
    updates = {
        "Engine": "none" if is_none else "KSplashQML",
        "Theme": "None" if is_none else theme_name,
    }
    warnings = _write_kde_config("ksplashrc", "KSplash", updates)
    return TargetResult(
        name="splash-screen",
        applied=True,
        message=f"set splash screen to {updates['Theme']}",
        warnings=warnings,
    )


_STYLE_APPLIERS: dict[StyleKind, Callable[[str], TargetResult]] = {
    "application": apply_application_style,
    "plasma": apply_plasma_style,
    "cursor": apply_cursor_theme,
    "icons": apply_icon_theme,
    "splash": apply_splash_screen,
}


def apply_mode_styles(
    mode: ThemeMode,
    config: Config,
    kinds: Iterable[StyleKind] | None = None,
) -> list[TargetResult]:
    """Apply all configured styles for the given mode when style switching is enabled."""
    if not config.enable_style_switcher:
        return []

    results: list[TargetResult] = []
    selected = tuple(kinds) if kinds is not None else STYLE_KINDS
    for kind in selected:
        configured = get_configured_style(config, kind, mode)
        if configured:
            results.append(_STYLE_APPLIERS[kind](configured))
    return results
