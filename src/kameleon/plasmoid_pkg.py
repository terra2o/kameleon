from __future__ import annotations

import importlib.metadata
import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

from kameleon.schema import atomic_write_text

PLASMOID_ID = "org.kameleon.plasmoid"


def find_plasmoid_dir(explicit_path: Path | None = None) -> Path | None:
    if explicit_path is not None:
        candidate = explicit_path.expanduser().resolve()
        if (candidate / "metadata.json").is_file():
            return candidate
        return None

    xdg_data = os.environ.get("XDG_DATA_HOME")
    data_base = Path(xdg_data) if xdg_data else Path.home() / ".local" / "share"

    candidates = [
        Path.cwd() / "plasmoid",
        Path(__file__).resolve().parents[2] / "plasmoid",
        data_base / "kameleon" / "plasmoid",
    ]
    for candidate in candidates:
        if (candidate / "metadata.json").is_file():
            return candidate
    return None


def is_plasmoid_installed() -> bool:
    tool = shutil.which("kpackagetool6")
    if not tool:
        return False
    proc = subprocess.run(
        [tool, "--type", "Plasma/Applet", "--show", PLASMOID_ID],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0


def _resolve_project_version(plasmoid_dir: Path) -> str | None:
    pyproject = plasmoid_dir.parent / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            version = data.get("project", {}).get("version")
            if isinstance(version, str) and version.strip():
                return version.strip()
        except Exception:
            pass
    try:
        return importlib.metadata.version("kameleon")
    except importlib.metadata.PackageNotFoundError:
        return None


def _sync_metadata_version(plasmoid_dir: Path) -> None:
    version = _resolve_project_version(plasmoid_dir)
    if not version:
        return
    meta_path = plasmoid_dir / "metadata.json"
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception:
        return
    kplugin = data.get("KPlugin")
    if not isinstance(kplugin, dict) or kplugin.get("Version") == version:
        return
    kplugin["Version"] = version
    atomic_write_text(meta_path, json.dumps(data, indent=4) + "\n")


def install_plasmoid(source_dir: Path | None = None) -> tuple[bool, str]:
    tool = shutil.which("kpackagetool6")
    if not tool:
        return False, "kpackagetool6 not found in PATH (install plasma-workspace / kpackage)"

    resolved = find_plasmoid_dir(source_dir)
    if resolved is None:
        return (
            False,
            "could not locate plasmoid/ directory containing metadata.json; pass a path explicitly",
        )

    _sync_metadata_version(resolved)
    action_flag = "-u" if is_plasmoid_installed() else "-i"
    proc = subprocess.run(
        [tool, "--type", "Plasma/Applet", action_flag, str(resolved)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return False, err

    verb = "Upgraded" if action_flag == "-u" else "Installed"
    return True, f"{verb} {PLASMOID_ID} from {resolved}"


def uninstall_plasmoid() -> tuple[bool, str]:
    tool = shutil.which("kpackagetool6")
    if not tool:
        return False, "kpackagetool6 not found in PATH"

    proc = subprocess.run(
        [tool, "--type", "Plasma/Applet", "-r", PLASMOID_ID],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return False, err

    return True, f"Removed {PLASMOID_ID}"
