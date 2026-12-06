from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from urllib.parse import unquote

from kameleon.schema import Config, ThemeMode
from kameleon.targets.base import TargetResult


def normalize_wallpaper_path(raw_path: str | Path) -> Path:
    text = str(raw_path).strip()
    if text.startswith("file://"):
        text = unquote(text[len("file://") :])
    return Path(text).expanduser().resolve()


def get_configured_wallpaper(config: Config, mode: ThemeMode) -> str | None:
    if not config.enable_wallpaper_switcher:
        return None
    raw = config.dark_wallpaper if mode == "dark" else config.light_wallpaper
    if not raw or not raw.strip():
        return None
    return raw.strip()


def apply_plasma_wallpaper(image_path: str | Path) -> TargetResult:
    path = normalize_wallpaper_path(image_path)
    if not path.is_file():
        return TargetResult(
            name="plasma-wallpaper",
            applied=False,
            message=f"wallpaper not found: {path}",
            warnings=[f"configured wallpaper file does not exist: {path}"],
        )

    apply_bin = shutil.which("plasma-apply-wallpaperimage")
    if not apply_bin:
        return TargetResult(
            name="plasma-wallpaper",
            applied=False,
            message="plasma-apply-wallpaperimage not found",
            warnings=["plasma-apply-wallpaperimage not found in PATH; skipped wallpaper switch"],
        )

    proc = subprocess.run(
        [apply_bin, str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return TargetResult(
            name="plasma-wallpaper",
            applied=False,
            message="failed to apply wallpaper",
            warnings=[f"plasma-apply-wallpaperimage failed: {err}"],
        )

    return TargetResult(
        name="plasma-wallpaper",
        applied=True,
        message=f"applied wallpaper {path.name}",
    )


def apply_mode_wallpaper(mode: ThemeMode, config: Config) -> TargetResult | None:
    configured = get_configured_wallpaper(config, mode)
    if not configured:
        return None
    return apply_plasma_wallpaper(configured)
