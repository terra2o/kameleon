from __future__ import annotations

import logging
from pathlib import Path
from typing import Literal, Optional

import typer

from kameleon import __version__
from kameleon.daemon import (
    KameleonDaemon,
    install_systemd_service,
    is_daemon_running,
    parse_plasma_wallpaper,
    send_ipc_command,
)
from kameleon.engine import apply_mode, apply_preset, apply_wallpaper, set_auto_wallpaper
from kameleon.schema import ThemeMode, load_state
from kameleon.sources.matugen import MatugenError
from kameleon.sources.presets import list_presets
from kameleon.targets.base import TargetResult

app = typer.Typer(
    name="kameleon",
    help="CLI and background theme daemon for KDE Plasma 6.",
    no_args_is_help=True,
)
daemon_app = typer.Typer(
    help="Run or manage the kameleon background daemon.",
    invoke_without_command=True,
)
app.add_typer(daemon_app, name="daemon")


def _print_results(results: list[TargetResult]) -> None:
    for res in results:
        status = "ok" if res.applied else "warn"
        typer.echo(f"  [{status}] {res.name}: {res.message}")
        for warning in res.warnings:
            typer.secho(f"    warning: {warning}", fg=typer.colors.YELLOW, err=True)


def _notify_daemon_reload() -> None:
    if is_daemon_running():
        send_ipc_command({"action": "reload"}, timeout=0.5)


@app.command("preset")
def cmd_preset(
    name: str = typer.Argument(..., help="Preset name (e.g. catppuccin-mocha, catppuccin-latte)."),
) -> None:
    """Switch to a built-in or user static color preset."""
    try:
        palette, state, results = apply_preset(name)
    except KeyError as exc:
        typer.secho(f"error: {exc.args[0]}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    _notify_daemon_reload()
    typer.echo(f"Applied preset '{palette.name}' ({palette.mode}, scheme={state.active_scheme_name})")
    _print_results(results)


@app.command("wallpaper")
def cmd_wallpaper(
    path: Optional[Path] = typer.Argument(
        None,
        help="Path to wallpaper image. Uses the active KDE Plasma wallpaper if omitted.",
    ),
    mode: Optional[ThemeMode] = typer.Option(
        None,
        "--mode",
        "-m",
        help="Override color mode (dark or light).",
    ),
) -> None:
    """Extract colors from a wallpaper using matugen and apply them."""
    resolved_path: str | Path | None = path
    if resolved_path is None:
        resolved_path = parse_plasma_wallpaper()
        if not resolved_path:
            typer.secho(
                "error: could not detect active Plasma wallpaper. Pass an explicit image path.",
                fg=typer.colors.RED,
                err=True,
            )
            raise typer.Exit(code=1)

    try:
        palette, state, results = apply_wallpaper(resolved_path, mode=mode)
    except (FileNotFoundError, MatugenError) as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    _notify_daemon_reload()
    typer.echo(f"Applied wallpaper palette from '{palette.wallpaper}' ({palette.mode}, scheme={state.active_scheme_name})")
    _print_results(results)


@app.command("auto")
def cmd_auto(
    target: Literal["on", "off", "toggle"] = typer.Argument(
        "toggle",
        help="Enable, disable, or toggle automatic wallpaper fetching (on, off, toggle).",
    ),
    mode: Optional[ThemeMode] = typer.Option(
        None,
        "--mode",
        "-m",
        help="Override color mode (dark or light) when enabling.",
    ),
) -> None:
    """Toggle automatic palette extraction from the active KDE Plasma wallpaper."""
    detected_wallpaper = parse_plasma_wallpaper()
    try:
        palette, state, results = set_auto_wallpaper(
            target,
            wallpaper_path=detected_wallpaper,
            mode=mode,
        )
    except (FileNotFoundError, MatugenError) as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    _notify_daemon_reload()
    if state.auto_wallpaper:
        if palette:
            typer.echo(
                f"Auto-wallpaper enabled. Applied palette from '{palette.wallpaper}' "
                f"({palette.mode}, scheme={state.active_scheme_name})"
            )
            _print_results(results)
        else:
            typer.echo("Auto-wallpaper enabled.")
            typer.secho(
                "  warning: could not detect active Plasma wallpaper; will apply on next wallpaper change.",
                fg=typer.colors.YELLOW,
                err=True,
            )
        if not is_daemon_running():
            typer.secho(
                "  note: daemon is not running; run 'kameleon daemon install' to watch wallpaper changes automatically.",
                fg=typer.colors.YELLOW,
                err=True,
            )
    else:
        typer.echo("Auto-wallpaper disabled.")


@app.command("mode")
def cmd_mode(
    target: Literal["dark", "light", "toggle"] = typer.Argument(
        ...,
        help="Target mode: dark, light, or toggle.",
    ),
) -> None:
    """Switch between dark and light mode."""
    try:
        palette, state, results = apply_mode(target)
    except (FileNotFoundError, MatugenError) as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    _notify_daemon_reload()
    if palette:
        typer.echo(f"Switched to {state.mode} mode ({palette.name}, scheme={state.active_scheme_name})")
    else:
        typer.echo(f"Switched to {state.mode} mode")
    _print_results(results)


@app.command("status")
def cmd_status() -> None:
    """Show current theme source, mode, active A/B scheme, and daemon status."""
    state = load_state()
    running = is_daemon_running()

    typer.echo(f"kameleon {__version__}")
    typer.echo(f"  source:         {state.source}")
    if state.source == "preset":
        typer.echo(f"  preset:         {state.preset or 'none'}")
    else:
        typer.echo(f"  wallpaper:      {state.wallpaper or 'none'}")
    typer.echo(f"  mode:           {state.mode}")
    typer.echo(f"  auto-wallpaper: {'on' if state.auto_wallpaper else 'off'}")
    typer.echo(f"  active scheme:  {state.active_scheme_name} (slot {state.active_slot})")
    typer.echo(f"  daemon:         {'running' if running else 'stopped'}")


@app.command("list")
def cmd_list() -> None:
    """List available color presets."""
    presets = list_presets()
    name_width = max((len(item.name) for item in presets), default=0)
    display_width = max((len(item.display_name) for item in presets), default=0)
    name_col = max(20, name_width + 2)
    display_col = max(20, display_width + 2)
    for item in presets:
        origin = "built-in" if item.builtin else "custom"
        pair = f", pair={item.paired_preset}" if item.paired_preset else ""
        typer.echo(f"  {item.name:<{name_col}} {item.display_name:<{display_col}} ({item.mode}, {origin}{pair})")


@daemon_app.callback()
def daemon_main(
    ctx: typer.Context,
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable debug logging."),
) -> None:
    """Run the kameleon background daemon (watches Plasma wallpaper changes)."""
    if ctx.invoked_subcommand is not None:
        return
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    daemon = KameleonDaemon()
    daemon.start()


@daemon_app.command("install")
def daemon_install(
    no_enable: bool = typer.Option(
        False,
        "--no-enable",
        help="Write the systemd unit file without running systemctl enable --now.",
    ),
) -> None:
    """Install and enable the kameleon systemd --user service."""
    unit_path, warnings = install_systemd_service(enable_now=not no_enable)
    typer.echo(f"Installed systemd user service at {unit_path}")
    for warning in warnings:
        typer.secho(f"  warning: {warning}", fg=typer.colors.YELLOW, err=True)
