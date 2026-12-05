from __future__ import annotations

import configparser
import os
import shutil
import subprocess
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, atomic_write_text
from kameleon.targets.base import Target, TargetResult

_KDE_RUNTIME_PREFIX = "org.kde.Platform"
_NO_KDEGLOBALS_ENTRIES = {"!xdg-config/kdeglobals", "!xdg-config/kdeglobals:ro"}
_COLOR_SCHEMES_ENTRIES = {"xdg-data/color-schemes:ro", "xdg-data/color-schemes"}
_KCONFIG_NOTIFY_PAYLOAD = (
    "{'General': [b'ColorScheme'], "
    "'Colors:Window': [b'BackgroundNormal'], "
    "'Colors:View': [b'BackgroundNormal'], "
    "'Colors:Button': [b'BackgroundNormal'], "
    "'Colors:Selection': [b'BackgroundNormal'], "
    "'Colors:Header': [b'BackgroundNormal'], "
    "'Colors:Tooltip': [b'BackgroundNormal'], "
    "'Colors:Complementary': [b'BackgroundNormal']}"
)


def default_host_kdeglobals_path(
    home: Path | None = None,
    xdg_config_home: Path | None = None,
) -> Path:
    if xdg_config_home is not None:
        config_dir = xdg_config_home
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        config_dir = Path(xdg).expanduser() if xdg else (home or Path.home()) / ".config"
    return config_dir / "kdeglobals"


def default_flatpak_overrides_path(
    home: Path | None = None,
    xdg_data_home: Path | None = None,
) -> Path:
    if xdg_data_home is not None:
        data_dir = xdg_data_home
    else:
        xdg = os.environ.get("XDG_DATA_HOME")
        data_dir = Path(xdg).expanduser() if xdg else (home or Path.home()) / ".local" / "share"
    return data_dir / "flatpak" / "overrides" / "global"


def has_flatpak_kde_override(overrides_path: Path) -> bool:
    if not overrides_path.is_file():
        return False

    parser = configparser.RawConfigParser(strict=False)
    try:
        parser.read(overrides_path, encoding="utf-8")
    except Exception:
        return False

    if not parser.has_option("Context", "filesystems"):
        return False

    raw = parser.get("Context", "filesystems")
    entries = {item.strip() for item in raw.split(";") if item.strip()}
    has_no_kdeglobals = bool(entries & _NO_KDEGLOBALS_ENTRIES)
    has_color_schemes = bool(entries & _COLOR_SCHEMES_ENTRIES)
    return has_no_kdeglobals and has_color_schemes


def ensure_flatpak_kde_override(
    flatpak_bin: str,
    overrides_path: Path,
) -> tuple[bool, str | None]:
    if has_flatpak_kde_override(overrides_path):
        return False, None

    proc = subprocess.run(
        [
            flatpak_bin,
            "override",
            "--user",
            "--nofilesystem=xdg-config/kdeglobals",
            "--filesystem=xdg-data/color-schemes:ro",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return False, f"flatpak override failed: {err}"
    return True, None


def list_kde_flatpak_apps(flatpak_bin: str) -> tuple[list[str], str | None]:
    proc = subprocess.run(
        [flatpak_bin, "list", "--app", "--columns=application,runtime"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return [], f"flatpak list failed: {err}"

    apps: list[str] = []
    seen: set[str] = set()
    for line in proc.stdout.splitlines():
        parts = line.strip().split("\t")
        if len(parts) < 2:
            parts = line.strip().split()
        if len(parts) < 2:
            continue
        app_id, runtime = parts[0].strip(), parts[1].strip()
        if not app_id or app_id in seen:
            continue
        if runtime == _KDE_RUNTIME_PREFIX or runtime.startswith(f"{_KDE_RUNTIME_PREFIX}/"):
            seen.add(app_id)
            apps.append(app_id)
    return apps, None


def emit_kde_reload_signals() -> list[str]:
    warnings: list[str] = []
    dbus_send = shutil.which("dbus-send")
    gdbus = shutil.which("gdbus")

    # notify qt/plasma-integration (KHintsSettings::slotNotifyChange PaletteChanged=0)
    if dbus_send:
        proc = subprocess.run(
            [
                dbus_send,
                "--session",
                "--type=signal",
                "/KGlobalSettings",
                "org.kde.KGlobalSettings.notifyChange",
                "int32:0",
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
                "0",
                "0",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
            warnings.append(f"gdbus KGlobalSettings.notifyChange failed: {err}")
    else:
        warnings.append("neither dbus-send nor gdbus found in PATH; skipped KGlobalSettings reload signal")

    # notify KConfigWatcher (used by kirigami / KColorScheme)
    if gdbus:
        proc = subprocess.run(
            [
                gdbus,
                "emit",
                "--session",
                "--object-path",
                "/kdeglobals",
                "--signal",
                "org.kde.kconfig.notify.ConfigChanged",
                _KCONFIG_NOTIFY_PAYLOAD,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
            warnings.append(f"gdbus kconfig.notify.ConfigChanged failed: {err}")
    elif dbus_send:
        warnings.append("gdbus not found in PATH; skipped kconfig.notify.ConfigChanged signal")

    return warnings


class FlatpakKdeTarget(Target):
    name = "flatpak-kde"

    def __init__(
        self,
        kdeglobals_path: Path | None = None,
        overrides_path: Path | None = None,
        var_app_dir: Path | None = None,
    ) -> None:
        self.kdeglobals_path = kdeglobals_path or default_host_kdeglobals_path()
        self.overrides_path = overrides_path or default_flatpak_overrides_path()
        self.var_app_dir = var_app_dir or (Path.home() / ".var" / "app")

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        flatpak_bin = shutil.which("flatpak")
        if not flatpak_bin:
            return TargetResult(
                name=self.name,
                applied=True,
                message="flatpak not installed (skipped)",
            )

        warnings: list[str] = []
        override_added, override_warn = ensure_flatpak_kde_override(flatpak_bin, self.overrides_path)
        if override_warn:
            warnings.append(override_warn)

        apps, list_warn = list_kde_flatpak_apps(flatpak_bin)
        if list_warn:
            warnings.append(list_warn)
            return TargetResult(
                name=self.name,
                applied=False,
                message="failed to list Flatpak apps",
                warnings=warnings,
            )

        if not apps:
            return TargetResult(
                name=self.name,
                applied=True,
                message="no KDE Flatpak apps installed",
                warnings=warnings,
            )

        if not self.kdeglobals_path.is_file():
            warnings.append(f"host kdeglobals not found at {self.kdeglobals_path}; skipped Flatpak sync")
            return TargetResult(
                name=self.name,
                applied=False,
                message="host kdeglobals missing",
                warnings=warnings,
            )

        kdeglobals_text = self.kdeglobals_path.read_text(encoding="utf-8")
        synced = 0
        for app_id in apps:
            dest = self.var_app_dir / app_id / "config" / "kdeglobals"
            try:
                atomic_write_text(dest, kdeglobals_text)
                synced += 1
            except OSError as exc:
                warnings.append(f"failed to sync kdeglobals for {app_id}: {exc}")

        if synced > 0:
            warnings.extend(emit_kde_reload_signals())

        suffix = " (restart already-open KDE Flatpak apps once)" if override_added else ""
        return TargetResult(
            name=self.name,
            applied=synced > 0,
            message=f"synced {synced} KDE Flatpak app(s){suffix}",
            warnings=warnings,
        )
