from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import KameleonState, Palette, atomic_write_text
from kameleon.targets.base import Target, TargetResult

_NO_SERVER_HINTS = (
    "can't find socket",
    "no server",
    "server has not been started",
    "connection refused",
)


def resolve_emacs_theme_path(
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

    doom_xdg = config_root / "doom"
    doom_legacy = base_home / ".doom.d"
    xdg_emacs = config_root / "emacs"
    legacy_emacs = base_home / ".emacs.d"

    if doom_xdg.is_dir():
        return doom_xdg / "themes" / "kameleon-theme.el"
    if doom_legacy.is_dir():
        return doom_legacy / "themes" / "kameleon-theme.el"
    if xdg_emacs.is_dir():
        return xdg_emacs / "themes" / "kameleon-theme.el"
    if legacy_emacs.is_dir():
        return legacy_emacs / "themes" / "kameleon-theme.el"
    return xdg_emacs / "themes" / "kameleon-theme.el"


def _escape_elisp_str(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _is_no_server_error(stderr: str) -> bool:
    lowered = stderr.lower()
    return any(hint in lowered for hint in _NO_SERVER_HINTS)


class EmacsTarget(Target):
    name = "emacs"

    def __init__(self, theme_path: Path | None = None, reload_live: bool = True) -> None:
        self.theme_path = resolve_emacs_theme_path(theme_path)
        self.reload_live = reload_live

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        rendered = renderer.render("emacs-theme.el.j2", palette)
        atomic_write_text(self.theme_path, rendered)

        if not self.reload_live:
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"wrote {self.theme_path} (mode={palette.mode})",
            )

        emacsclient_bin = shutil.which("emacsclient")
        if not emacsclient_bin:
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"wrote {self.theme_path} (emacsclient not found)",
            )

        escaped_dir = _escape_elisp_str(str(self.theme_path.parent))
        elisp = (
            f'(progn (add-to-list \'custom-theme-load-path "{escaped_dir}") '
            f"(when (boundp 'doom-theme) (setq doom-theme 'kameleon)) "
            f"(mapc #'disable-theme custom-enabled-themes) "
            f"(load-theme 'kameleon t) "
            f"(mapc #'frame-set-background-mode (frame-list)) "
            f"(when (fboundp 'treemacs--setup-icon-background-colors) "
            f"(ignore-errors (treemacs--setup-icon-background-colors))) "
            f"(when (fboundp 'centaur-tabs-headline-match) "
            f"(ignore-errors (centaur-tabs-headline-match))) "
            f"(force-mode-line-update t))"
        )

        # omit -a/-c so emacsclient never spawns a new frame when emacs is closed
        try:
            proc = subprocess.run(
                [emacsclient_bin, "--eval", elisp],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"wrote {self.theme_path} (emacsclient timed out)",
                warnings=["emacsclient timed out while reloading theme"],
            )

        if proc.returncode == 0:
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"wrote {self.theme_path} and reloaded Emacs (mode={palette.mode})",
            )

        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        if _is_no_server_error(err):
            return TargetResult(
                name=self.name,
                applied=True,
                message=f"wrote {self.theme_path} (no active Emacs server)",
            )

        return TargetResult(
            name=self.name,
            applied=True,
            message=f"wrote {self.theme_path} (reload failed)",
            warnings=[f"emacsclient reload failed: {err}"],
        )
