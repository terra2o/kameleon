from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, Slot, atomic_write_text
from kameleon.targets.base import Target, TargetResult


class PlasmaTarget(Target):
    name = "plasma"

    def __init__(self, schemes_dir: Path | None = None) -> None:
        self.schemes_dir = schemes_dir or (Path.home() / ".local" / "share" / "color-schemes")

    def next_scheme(self, state: KameleonState) -> tuple[Slot, str, Path]:
        # plasma ignores plasma-apply-colorscheme if the active scheme name is unchanged
        slot = state.next_slot()
        scheme_name = f"Kameleon_{slot}"
        out_path = self.schemes_dir / f"{scheme_name}.colors"
        return slot, scheme_name, out_path

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        slot, scheme_name, out_path = self.next_scheme(state)
        rendered = renderer.render("plasma.colors.j2", palette, scheme_name=scheme_name)
        atomic_write_text(out_path, rendered)
        state.active_slot = slot

        warnings: list[str] = []
        apply_bin = shutil.which("plasma-apply-colorscheme")
        if not apply_bin:
            warnings.append(
                "plasma-apply-colorscheme not found in PATH; wrote color scheme file without applying"
            )
            return TargetResult(
                name=self.name,
                applied=False,
                message=f"wrote {out_path} (not applied)",
                warnings=warnings,
            )

        proc = subprocess.run(
            [apply_bin, scheme_name],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
            warnings.append(f"plasma-apply-colorscheme failed: {err}")
            return TargetResult(
                name=self.name,
                applied=False,
                message=f"wrote {out_path} (apply failed)",
                warnings=warnings,
            )

        return TargetResult(
            name=self.name,
            applied=True,
            message=f"applied {scheme_name}",
            warnings=warnings,
        )
