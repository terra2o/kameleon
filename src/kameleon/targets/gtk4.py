from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, ThemeMode, atomic_write_text
from kameleon.targets.base import Target, TargetResult


def sync_gsettings_color_scheme(mode: ThemeMode) -> str | None:
    gsettings_bin = shutil.which("gsettings")
    if not gsettings_bin:
        return "gsettings not found in PATH; skipped GTK/portal color-scheme sync"

    value = "prefer-dark" if mode == "dark" else "prefer-light"
    proc = subprocess.run(
        [gsettings_bin, "set", "org.gnome.desktop.interface", "color-scheme", value],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        return f"gsettings failed: {err}"
    return None


class Gtk4Target(Target):
    name = "gtk4"

    def __init__(self, css_path: Path | None = None) -> None:
        self.css_path = css_path or (Path.home() / ".config" / "gtk-4.0" / "gtk.css")

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        rendered = renderer.render("gtk4.css.j2", palette)
        atomic_write_text(self.css_path, rendered)

        warnings: list[str] = []
        warning = sync_gsettings_color_scheme(palette.mode)
        if warning:
            warnings.append(warning)

        return TargetResult(
            name=self.name,
            applied=True,
            message=f"wrote {self.css_path} (mode={palette.mode})",
            warnings=warnings,
        )
