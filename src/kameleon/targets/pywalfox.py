from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, atomic_write_text
from kameleon.targets.base import Target, TargetResult


class PywalfoxTarget(Target):
    name = "pywalfox"

    def __init__(self, colors_json_path: Path | None = None) -> None:
        self.colors_json_path = colors_json_path or (Path.home() / ".cache" / "wal" / "colors.json")

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        rendered = renderer.render("pywal.json.j2", palette)
        atomic_write_text(self.colors_json_path, rendered)

        warnings: list[str] = []
        pywalfox_bin = shutil.which("pywalfox")
        if not pywalfox_bin:
            warnings.append(
                "pywalfox not found in PATH; wrote colors.json and skipped Firefox update"
            )
            return TargetResult(
                name=self.name,
                applied=False,
                message=f"wrote {self.colors_json_path} (pywalfox skipped)",
                warnings=warnings,
            )

        # sync pywalfox dark/light mode before pushing colors so shading matches
        for subcmd in (palette.mode, "update"):
            proc = subprocess.run(
                [pywalfox_bin, subcmd],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
                warnings.append(f"pywalfox {subcmd} failed: {err}")
                return TargetResult(
                    name=self.name,
                    applied=False,
                    message=f"wrote {self.colors_json_path} (pywalfox {subcmd} failed)",
                    warnings=warnings,
                )

        return TargetResult(
            name=self.name,
            applied=True,
            message=f"updated Firefox via pywalfox (mode={palette.mode})",
            warnings=warnings,
        )
