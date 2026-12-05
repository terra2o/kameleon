from __future__ import annotations

import os
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, atomic_write_text
from kameleon.targets.base import Target, TargetResult


def resolve_kate_theme_path(
    override: Path | None = None,
    *,
    home: Path | None = None,
    xdg_data_home: Path | None = None,
) -> Path:
    if override is not None:
        return override.expanduser()

    base_home = home or Path.home()
    if xdg_data_home is not None:
        data_root = xdg_data_home
    else:
        env_xdg = os.environ.get("XDG_DATA_HOME")
        data_root = Path(env_xdg).expanduser() if env_xdg else (base_home / ".local" / "share")

    native_dir = data_root / "org.kde.syntax-highlighting"
    flatpak_app = base_home / ".var" / "app" / "org.kde.kate"

    if native_dir.is_dir():
        return native_dir / "themes" / "kameleon.theme"
    if flatpak_app.is_dir():
        return flatpak_app / "data" / "org.kde.syntax-highlighting" / "themes" / "kameleon.theme"
    return native_dir / "themes" / "kameleon.theme"


class KateTarget(Target):
    name = "kate"

    def __init__(self, theme_path: Path | None = None) -> None:
        self.theme_path = resolve_kate_theme_path(theme_path)

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        rendered = renderer.render("kate.theme.j2", palette)
        atomic_write_text(self.theme_path, rendered)
        return TargetResult(
            name=self.name,
            applied=True,
            message=f"wrote {self.theme_path} (mode={palette.mode})",
        )
