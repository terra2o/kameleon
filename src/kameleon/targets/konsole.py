from __future__ import annotations

import os
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, atomic_write_text
from kameleon.targets.base import Target, TargetResult


def resolve_konsole_scheme_path(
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

    return data_root / "konsole" / "Kameleon.colorscheme"


class KonsoleTarget(Target):
    name = "konsole"

    def __init__(self, scheme_path: Path | None = None) -> None:
        self.scheme_path = resolve_konsole_scheme_path(scheme_path)

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        rendered = renderer.render("konsole.colorscheme.j2", palette)
        atomic_write_text(self.scheme_path, rendered)
        return TargetResult(
            name=self.name,
            applied=True,
            message=f"wrote {self.scheme_path} (mode={palette.mode})",
        )
