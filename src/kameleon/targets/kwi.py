from __future__ import annotations

import os
import shutil
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, atomic_write_text
from kameleon.targets.base import Target, TargetResult

_FLATPAK_APP_ID = "org.kde.kwi"
_SCHEME_REL_PATH = Path("kwi") / "color-schemes" / "user" / "Kameleon.colorscheme"


def resolve_kwi_scheme_paths(
    override: Path | None = None,
    *,
    home: Path | None = None,
    xdg_data_home: Path | None = None,
    xdg_config_home: Path | None = None,
    system_flatpak_dir: Path | None = None,
    native_binary: str | None = None,
    check_path_binary: bool = True,
) -> list[Path]:
    if override is not None:
        return [override.expanduser()]

    base_home = home or Path.home()
    if xdg_data_home is not None:
        data_root = xdg_data_home
    else:
        env_data = os.environ.get("XDG_DATA_HOME")
        data_root = Path(env_data).expanduser() if env_data else (base_home / ".local" / "share")

    if xdg_config_home is not None:
        config_root = xdg_config_home
    else:
        env_cfg = os.environ.get("XDG_CONFIG_HOME")
        config_root = Path(env_cfg).expanduser() if env_cfg else (base_home / ".config")

    sys_flatpak = system_flatpak_dir or Path("/var/lib/flatpak")

    flatpak_app = base_home / ".var" / "app" / _FLATPAK_APP_ID
    flatpak_user_install = data_root / "flatpak" / "app" / _FLATPAK_APP_ID
    flatpak_sys_install = sys_flatpak / "app" / _FLATPAK_APP_ID
    flatpak_scheme = flatpak_app / "data" / _SCHEME_REL_PATH

    native_dir = data_root / "kwi"
    native_rc = config_root / "kwiterminalrc"
    native_scheme = data_root / _SCHEME_REL_PATH

    resolved_bin = native_binary
    if resolved_bin is None and check_path_binary:
        resolved_bin = shutil.which("kwi")

    has_flatpak = (
        flatpak_app.is_dir()
        or flatpak_user_install.is_dir()
        or flatpak_sys_install.is_dir()
    )
    has_native = native_dir.is_dir() or native_rc.is_file() or bool(resolved_bin)

    paths: list[Path] = []
    if has_flatpak:
        paths.append(flatpak_scheme)
    if has_native:
        paths.append(native_scheme)
    if not paths:
        # kwi officially ships as a flatpak, so default there when neither install is found yet
        paths.append(flatpak_scheme)
    return paths


class KwiTarget(Target):
    name = "kwi"

    def __init__(self, scheme_path: Path | None = None) -> None:
        self.scheme_paths = resolve_kwi_scheme_paths(scheme_path)

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        rendered = renderer.render("kwi.colorscheme.j2", palette)
        for path in self.scheme_paths:
            atomic_write_text(path, rendered)
        joined = ", ".join(str(p) for p in self.scheme_paths)
        return TargetResult(
            name=self.name,
            applied=True,
            message=f"wrote {joined} (mode={palette.mode})",
        )
