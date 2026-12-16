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
_OXYGEN_KSTYLE_ID = "org.kde.KStyle.Oxygen"
_NO_KDEGLOBALS_ENTRIES = {"!xdg-config/kdeglobals", "!xdg-config/kdeglobals:ro"}
_COLOR_SCHEMES_ENTRIES = {"xdg-data/color-schemes:ro", "xdg-data/color-schemes"}
_SHARED_XDG_FS_ENTRIES = {"xdg-config/kameleon/flatpak-xdg:ro", "xdg-config/kameleon/flatpak-xdg"}
_KCONFIG_NOTIFY_PAYLOAD = (
    "{'General': [b'ColorScheme'], "
    "'KDE': [b'widgetStyle'], "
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


def default_flatpak_xdg_dir(
    home: Path | None = None,
    xdg_config_home: Path | None = None,
) -> Path:
    if xdg_config_home is not None:
        config_dir = xdg_config_home
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        config_dir = Path(xdg).expanduser() if xdg else (home or Path.home()) / ".config"
    return config_dir / "kameleon" / "flatpak-xdg"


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


def _read_overrides_parser(overrides_path: Path) -> configparser.RawConfigParser | None:
    if not overrides_path.is_file():
        return None
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str  # preserve case for Environment keys like XDG_CONFIG_DIRS
    try:
        parser.read(overrides_path, encoding="utf-8")
    except Exception:
        return None
    return parser


def _build_xdg_config_dirs_value(overrides_path: Path, shared_xdg_dir: Path) -> str:
    shared_str = str(shared_xdg_dir)
    parser = _read_overrides_parser(overrides_path)
    existing: list[str] = []
    if parser is not None and parser.has_option("Environment", "XDG_CONFIG_DIRS"):
        raw = parser.get("Environment", "XDG_CONFIG_DIRS")
        existing = [item.strip() for item in raw.split(":") if item.strip()]

    if not existing:
        return f"/app/etc/xdg:{shared_str}:/etc/xdg"

    if shared_str in existing:
        return ":".join(existing)

    # place right after /app/etc/xdg so app-shipped defaults keep priority over kdeglobals
    if "/app/etc/xdg" in existing:
        idx = existing.index("/app/etc/xdg") + 1
        existing.insert(idx, shared_str)
    else:
        existing.insert(0, shared_str)
    return ":".join(existing)


def has_flatpak_kde_override(
    overrides_path: Path,
    shared_xdg_dir: Path | None = None,
) -> bool:
    parser = _read_overrides_parser(overrides_path)
    if parser is None:
        return False

    if not parser.has_option("Context", "filesystems"):
        return False

    raw_fs = parser.get("Context", "filesystems")
    fs_entries = {item.strip() for item in raw_fs.split(";") if item.strip()}
    has_no_kdeglobals = bool(fs_entries & _NO_KDEGLOBALS_ENTRIES)
    has_color_schemes = bool(fs_entries & _COLOR_SCHEMES_ENTRIES)
    has_shared_fs = bool(fs_entries & _SHARED_XDG_FS_ENTRIES)
    if not (has_no_kdeglobals and has_color_schemes and has_shared_fs):
        return False

    if not parser.has_option("Environment", "XDG_CONFIG_DIRS"):
        return False

    target_dir = str(shared_xdg_dir or default_flatpak_xdg_dir())
    xdg_entries = [item.strip() for item in parser.get("Environment", "XDG_CONFIG_DIRS").split(":") if item.strip()]
    return target_dir in xdg_entries


def ensure_flatpak_kde_override(
    flatpak_bin: str,
    overrides_path: Path,
    shared_xdg_dir: Path | None = None,
) -> tuple[bool, str | None]:
    target_xdg_dir = shared_xdg_dir or default_flatpak_xdg_dir()
    if has_flatpak_kde_override(overrides_path, target_xdg_dir):
        return False, None

    target_xdg_dir.mkdir(parents=True, exist_ok=True)
    xdg_config_dirs = _build_xdg_config_dirs_value(overrides_path, target_xdg_dir)

    proc = subprocess.run(
        [
            flatpak_bin,
            "override",
            "--user",
            "--nofilesystem=xdg-config/kdeglobals",
            "--filesystem=xdg-data/color-schemes:ro",
            "--filesystem=xdg-config/kameleon/flatpak-xdg:ro",
            f"--env=XDG_CONFIG_DIRS={xdg_config_dirs}",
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


def _read_kdeglobals_widget_style(kdeglobals_text: str) -> str | None:
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str
    try:
        parser.read_string(kdeglobals_text)
    except Exception:
        return None
    if not parser.has_option("KDE", "widgetStyle"):
        return None
    val = parser.get("KDE", "widgetStyle").strip()
    return val or None


def has_flatpak_runtime(flatpak_bin: str, runtime_id: str) -> tuple[bool, str | None]:
    """Return whether a Flatpak runtime or extension ID is installed."""
    proc = subprocess.run(
        [flatpak_bin, "list", "--runtime", "--columns=application"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return False, f"flatpak list --runtime failed: {err}"
    for line in proc.stdout.splitlines():
        if line.strip() == runtime_id:
            return True, None
    return False, None


def _emit_kglobalsettings_notify(
    change_type: int,
    dbus_send: str | None,
    gdbus: str | None,
) -> str | None:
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
            return f"dbus-send KGlobalSettings.notifyChange failed: {err}"
        return None
    if gdbus:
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
            return f"gdbus KGlobalSettings.notifyChange failed: {err}"
        return None
    return "neither dbus-send nor gdbus found in PATH; skipped KGlobalSettings reload signal"


def emit_kde_reload_signals(*, include_style: bool = False) -> list[str]:
    warnings: list[str] = []
    dbus_send = shutil.which("dbus-send")
    gdbus = shutil.which("gdbus")

    # notify qt/plasma-integration (KHintsSettings::slotNotifyChange PaletteChanged=0)
    warn = _emit_kglobalsettings_notify(0, dbus_send, gdbus)
    if warn:
        warnings.append(warn)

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

    # notify qt/plasma-integration (KHintsSettings::slotNotifyChange StyleChanged=2)
    if include_style and (dbus_send or gdbus):
        style_warn = _emit_kglobalsettings_notify(2, dbus_send, gdbus)
        if style_warn:
            warnings.append(style_warn)

    return warnings


def _write_if_needed(dest: Path, content: str, only_if_changed: bool) -> bool:
    if only_if_changed and dest.is_file():
        try:
            if dest.read_text(encoding="utf-8") == content:
                return False
        except OSError:
            pass
    atomic_write_text(dest, content)
    return True


class FlatpakKdeTarget(Target):
    name = "flatpak-kde"

    def __init__(
        self,
        kdeglobals_path: Path | None = None,
        overrides_path: Path | None = None,
        var_app_dir: Path | None = None,
        shared_xdg_dir: Path | None = None,
    ) -> None:
        self.kdeglobals_path = kdeglobals_path or default_host_kdeglobals_path()
        self.overrides_path = overrides_path or default_flatpak_overrides_path()
        self.var_app_dir = var_app_dir or (Path.home() / ".var" / "app")
        self.shared_xdg_dir = shared_xdg_dir or default_flatpak_xdg_dir()

    def sync(
        self,
        *,
        emit_signals: bool = True,
        only_if_changed: bool = False,
    ) -> TargetResult:
        flatpak_bin = shutil.which("flatpak")
        if not flatpak_bin:
            return TargetResult(
                name=self.name,
                applied=True,
                message="flatpak not installed (skipped)",
            )

        warnings: list[str] = []
        override_added, override_warn = ensure_flatpak_kde_override(
            flatpak_bin,
            self.overrides_path,
            self.shared_xdg_dir,
        )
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

        if not self.kdeglobals_path.is_file():
            if not apps:
                return TargetResult(
                    name=self.name,
                    applied=True,
                    message="no KDE Flatpak apps installed",
                    warnings=warnings,
                )
            warnings.append(f"host kdeglobals not found at {self.kdeglobals_path}; skipped Flatpak sync")
            return TargetResult(
                name=self.name,
                applied=False,
                message="host kdeglobals missing",
                warnings=warnings,
            )

        kdeglobals_text = self.kdeglobals_path.read_text(encoding="utf-8")
        widget_style = _read_kdeglobals_widget_style(kdeglobals_text)

        shared_written = False
        try:
            shared_written = _write_if_needed(
                self.shared_xdg_dir / "kdeglobals",
                kdeglobals_text,
                only_if_changed=only_if_changed,
            )
        except OSError as exc:
            warnings.append(f"failed to write shared Flatpak kdeglobals: {exc}")

        if not apps:
            return TargetResult(
                name=self.name,
                applied=True,
                message="no KDE Flatpak apps installed",
                warnings=warnings,
            )

        if widget_style and widget_style.casefold() == "oxygen":
            has_oxygen, oxygen_warn = has_flatpak_runtime(flatpak_bin, _OXYGEN_KSTYLE_ID)
            if oxygen_warn:
                warnings.append(oxygen_warn)
            elif not has_oxygen:
                warnings.append(
                    f"Oxygen application style is set, but {_OXYGEN_KSTYLE_ID} is not installed in Flatpak; "
                    "see docs/targets.md to build it"
                )

        synced = 0
        written = 0
        for app_id in apps:
            dest = self.var_app_dir / app_id / "config" / "kdeglobals"
            try:
                if _write_if_needed(dest, kdeglobals_text, only_if_changed=only_if_changed):
                    written += 1
                synced += 1
            except OSError as exc:
                warnings.append(f"failed to sync kdeglobals for {app_id}: {exc}")

        if emit_signals and synced > 0 and (not only_if_changed or written > 0 or shared_written):
            warnings.extend(emit_kde_reload_signals(include_style=bool(widget_style)))

        suffix = " (restart already-open KDE Flatpak apps once)" if override_added else ""
        if only_if_changed and written == 0 and not shared_written:
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"{synced} KDE Flatpak app(s) already up to date{suffix}",
                warnings=warnings,
            )
        return TargetResult(
            name=self.name,
            applied=synced > 0,
            message=f"synced {synced} KDE Flatpak app(s){suffix}",
            warnings=warnings,
        )

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        return self.sync(emit_signals=True, only_if_changed=False)
