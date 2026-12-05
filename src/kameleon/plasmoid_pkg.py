from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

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
