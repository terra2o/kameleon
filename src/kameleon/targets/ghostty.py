from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, atomic_write_text
from kameleon.targets.base import Target, TargetResult


def resolve_ghostty_theme_path(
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

    return config_root / "ghostty" / "themes" / "kameleon"


class GhosttyTarget(Target):
    name = "ghostty"

    def __init__(self, theme_path: Path | None = None, reload_live: bool = True) -> None:
        self.theme_path = resolve_ghostty_theme_path(theme_path)
        self.reload_live = reload_live

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        rendered = renderer.render("ghostty.conf.j2", palette)
        atomic_write_text(self.theme_path, rendered)

        if not self.reload_live:
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"wrote {self.theme_path} (mode={palette.mode})",
            )

        pkill_bin = shutil.which("pkill")
        if not pkill_bin:
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"wrote {self.theme_path} (pkill not found)",
            )

        # ghostty reloads its config when it receives SIGUSR2
        try:
            proc = subprocess.run(
                [pkill_bin, "-USR2", "-x", "ghostty"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"wrote {self.theme_path} (reload timed out)",
                warnings=["pkill timed out while signaling Ghostty"],
            )

        if proc.returncode == 0:
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"wrote {self.theme_path} and reloaded Ghostty (mode={palette.mode})",
            )

        # pkill exits 1 when no matching process is running
        if proc.returncode == 1:
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"wrote {self.theme_path} (Ghostty not running)",
            )

        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return TargetResult(
            name=self.name,
            applied=True,
            message=f"wrote {self.theme_path} (reload failed)",
            warnings=[f"ghostty reload failed: {err}"],
        )
