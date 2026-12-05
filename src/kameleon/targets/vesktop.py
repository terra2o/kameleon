from __future__ import annotations

import os
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, atomic_write_text
from kameleon.targets.base import Target, TargetResult


def resolve_vesktop_theme_path(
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

    native_dir = config_root / "vesktop"
    flatpak_dir = base_home / ".var" / "app" / "dev.vencord.Vesktop" / "config" / "vesktop"

    if native_dir.is_dir():
        return native_dir / "themes" / "kameleon.theme.css"
    if flatpak_dir.is_dir():
        return flatpak_dir / "themes" / "kameleon.theme.css"
    return native_dir / "themes" / "kameleon.theme.css"


class VesktopTarget(Target):
    name = "vesktop"

    def __init__(self, theme_path: Path | None = None) -> None:
        self.theme_path = resolve_vesktop_theme_path(theme_path)

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        rendered = renderer.render("vesktop.theme.css.j2", palette)
        atomic_write_text(self.theme_path, rendered)
        return TargetResult(
            name=self.name,
            applied=True,
            message=f"wrote {self.theme_path} (mode={palette.mode})",
        )
