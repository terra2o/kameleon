from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal, Optional

import typer
from pydantic import ValidationError

from kameleon import __version__
from kameleon.daemon import (
    KameleonDaemon,
    control_systemd_service,
    install_systemd_service,
    is_daemon_running,
    is_systemd_unit_installed,
    parse_plasma_wallpaper,
    send_ipc_command,
)
from kameleon.engine import (
    apply_mode,
    apply_preset,
    apply_wallpaper,
    reapply_current_theme,
    set_auto_wallpaper,
    set_mode_styles,
    set_mode_wallpaper,
    sync_flatpak_kde_for_styles,
)
from kameleon.plasmoid_pkg import install_plasmoid, uninstall_plasmoid
from kameleon.schema import (
    MATUGEN_SCHEMES,
    Config,
    ThemeMode,
    get_config_dir,
    load_config,
    load_state,
    save_config,
)
from kameleon.sources.matugen import MatugenError
from kameleon.sources.presets import list_presets
from kameleon.styles import (
    STYLE_FIELDS,
    STYLE_KINDS,
    StyleKind,
    apply_mode_styles,
    list_all_styles,
)
from kameleon.targets.base import TargetResult
from kameleon.wallpaper import apply_mode_wallpaper

app = typer.Typer(
    name="kameleon",
    help="CLI and background theme daemon for KDE Plasma 6.",
    no_args_is_help=True,
)
daemon_app = typer.Typer(
    help="Run or manage the kameleon background daemon.",
    invoke_without_command=True,
)
config_app = typer.Typer(
    help="Inspect or update kameleon configuration.",
    no_args_is_help=True,
)
plasmoid_app = typer.Typer(
    help="Install or remove the KDE Plasma 6 plasmoid.",
    no_args_is_help=True,
)
wallpapers_app = typer.Typer(
    help="Configure light and dark mode wallpapers.",
    no_args_is_help=True,
)
styles_app = typer.Typer(
    help="Configure light and dark mode KDE styles (application, plasma, cursor, icons, splash).",
    no_args_is_help=True,
)
app.add_typer(daemon_app, name="daemon")
app.add_typer(config_app, name="config")
app.add_typer(plasmoid_app, name="plasmoid")
app.add_typer(wallpapers_app, name="wallpapers")
app.add_typer(styles_app, name="styles")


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


@app.command("contrast")
def cmd_contrast(
    target: Literal["on", "off", "toggle"] = typer.Argument(
        "toggle",
        help="Enable, disable, or toggle slightly higher contrast (on, off, toggle).",
    ),
) -> None:
    """Toggle slightly higher color contrast for presets and wallpaper palettes."""
    cfg = load_config()
    if target == "toggle":
        cfg.more_contrast = not cfg.more_contrast
    else:
        cfg.more_contrast = target == "on"
    save_config(cfg)

    try:
        palette, state, results = reapply_current_theme(cfg)
    except (FileNotFoundError, MatugenError) as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    _notify_daemon_reload()
    label = "enabled" if cfg.more_contrast else "disabled"
    if palette:
        typer.echo(f"More contrast {label}. Re-applied '{palette.name}' (scheme={state.active_scheme_name})")
        _print_results(results)
    else:
        typer.echo(f"More contrast {label}.")


@app.command("color")
def cmd_color(
    multiplier: Optional[float] = typer.Argument(
        None,
        help="Color saturation multiplier (0.0 to 2.0, default 1.0). Omit to show current values.",
    ),
    mode: Optional[ThemeMode] = typer.Option(
        None,
        "--mode",
        "-m",
        help="Target mode (dark or light). Defaults to the active mode.",
    ),
) -> None:
    """Get or set the color multiplier for dark or light mode."""
    cfg = load_config()
    state = load_state()

    if multiplier is None:
        typer.echo(f"dark:  {cfg.dark_color_multiplier:.2f}")
        typer.echo(f"light: {cfg.light_color_multiplier:.2f}")
        return

    if multiplier < 0.0 or multiplier > 2.0:
        typer.secho("error: color multiplier must be between 0.0 and 2.0", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    target_mode: ThemeMode = mode or state.mode
    if target_mode == "dark":
        cfg.dark_color_multiplier = round(multiplier, 4)
    else:
        cfg.light_color_multiplier = round(multiplier, 4)
    save_config(cfg)

    palette = None
    results: list[TargetResult] = []
    if target_mode == state.mode:
        try:
            palette, state, results = reapply_current_theme(cfg)
        except (FileNotFoundError, MatugenError) as exc:
            typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
            raise typer.Exit(code=1)

    _notify_daemon_reload()
    typer.echo(f"Set {target_mode} color multiplier to {multiplier:.2f}")
    if palette:
        typer.echo(f"Re-applied '{palette.name}' (scheme={state.active_scheme_name})")
        _print_results(results)


@app.command("status")
def cmd_status(
    as_json: bool = typer.Option(False, "--json", help="Emit status as JSON."),
) -> None:
    """Show current theme source, mode, active A/B scheme, and daemon status."""
    state = load_state()
    cfg = load_config()
    running = is_daemon_running()

    if as_json:
        payload = {
            "version": __version__,
            "source": state.source,
            "preset": state.preset,
            "wallpaper": state.wallpaper,
            "detected_wallpaper": parse_plasma_wallpaper(),
            "mode": state.mode,
            "active_slot": state.active_slot,
            "active_scheme": state.active_scheme_name,
            "auto_wallpaper": state.auto_wallpaper,
            "dark_color_multiplier": cfg.dark_color_multiplier,
            "light_color_multiplier": cfg.light_color_multiplier,
            "daemon_running": running,
            "service_installed": is_systemd_unit_installed(),
            "config_dir": str(get_config_dir()),
        }
        typer.echo(json.dumps(payload))
        return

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
def cmd_list(
    as_json: bool = typer.Option(False, "--json", help="Emit presets as JSON."),
) -> None:
    """List available color presets."""
    presets = list_presets()
    if as_json:
        payload = [
            {
                "name": item.name,
                "display_name": item.display_name,
                "mode": item.mode,
                "paired_preset": item.paired_preset,
                "builtin": item.builtin,
                "swatches": item.swatches,
            }
            for item in presets
        ]
        typer.echo(json.dumps(payload))
        return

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


@daemon_app.command("start")
def daemon_start() -> None:
    """Start the kameleon systemd --user service."""
    ok, msg = control_systemd_service("start")
    if not ok:
        typer.secho(f"error: {msg}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    typer.echo(msg)


@daemon_app.command("stop")
def daemon_stop() -> None:
    """Stop the kameleon systemd --user service."""
    ok, msg = control_systemd_service("stop")
    if not ok:
        typer.secho(f"error: {msg}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    typer.echo(msg)


@daemon_app.command("restart")
def daemon_restart() -> None:
    """Restart the kameleon systemd --user service."""
    ok, msg = control_systemd_service("restart")
    if not ok:
        typer.secho(f"error: {msg}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    typer.echo(msg)


@config_app.command("show")
def config_show(
    as_json: bool = typer.Option(False, "--json", help="Emit configuration as JSON."),
) -> None:
    """Show the active kameleon configuration."""
    cfg = load_config()
    cfg_dir = get_config_dir()
    if as_json:
        discovered_styles = list_all_styles()
        payload = cfg.model_dump()
        payload["_meta"] = {
            "config_dir": str(cfg_dir),
            "presets_dir": str(cfg_dir / "presets"),
            "default_templates_dir": str(cfg_dir / "templates"),
            "matugen_schemes": list(MATUGEN_SCHEMES),
            "application_styles": discovered_styles["application"],
            "plasma_styles": discovered_styles["plasma"],
            "cursor_themes": discovered_styles["cursor"],
            "icon_themes": discovered_styles["icons"],
            "splash_screens": discovered_styles["splash"],
        }
        typer.echo(json.dumps(payload))
        return

    typer.echo(cfg.model_dump_json(indent=2))


@config_app.command("set")
def config_set(
    payload_json: str = typer.Option(..., "--json", help="JSON object of config fields to update."),
) -> None:
    """Update kameleon config.json fields and reload the daemon."""
    try:
        updates = json.loads(payload_json)
    except json.JSONDecodeError as exc:
        typer.secho(f"error: invalid JSON: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    if not isinstance(updates, dict):
        typer.secho("error: config payload must be a JSON object", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    # ignore internal metadata keys if a caller round-trips config show --json
    updates.pop("_meta", None)

    old_cfg = load_config()
    current = old_cfg.model_dump()
    unknown_keys = sorted(set(updates.keys()) - set(current.keys()))
    if unknown_keys:
        typer.secho(f"error: unknown config key(s): {', '.join(unknown_keys)}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    current.update(updates)
    try:
        validated = Config.model_validate(current)
    except ValidationError as exc:
        typer.secho(f"error: invalid config value: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    save_config(validated)

    active_mode = load_state().mode
    active_key = "dark_wallpaper" if active_mode == "dark" else "light_wallpaper"
    switcher_turned_on = (not old_cfg.enable_wallpaper_switcher) and validated.enable_wallpaper_switcher
    active_wall_changed = getattr(old_cfg, active_key) != getattr(validated, active_key)
    if validated.enable_wallpaper_switcher and (switcher_turned_on or active_wall_changed):
        apply_mode_wallpaper(active_mode, validated)

    style_switcher_turned_on = (not old_cfg.enable_style_switcher) and validated.enable_style_switcher
    if validated.enable_style_switcher:
        if style_switcher_turned_on:
            style_results = apply_mode_styles(active_mode, validated)
            sync_flatpak_kde_for_styles(validated, style_results)
        else:
            changed_style_kinds = [
                kind
                for kind, (dark_field, light_field) in STYLE_FIELDS.items()
                if getattr(old_cfg, dark_field if active_mode == "dark" else light_field)
                != getattr(validated, dark_field if active_mode == "dark" else light_field)
            ]
            if changed_style_kinds:
                style_results = apply_mode_styles(active_mode, validated, kinds=changed_style_kinds)
                sync_flatpak_kde_for_styles(validated, style_results)

    active_mult_key = "dark_color_multiplier" if active_mode == "dark" else "light_color_multiplier"
    active_mult_changed = getattr(old_cfg, active_mult_key) != getattr(validated, active_mult_key)
    firefox_chrome_changed = validated.enable_firefox_chrome and (
        old_cfg.enable_firefox_chrome != validated.enable_firefox_chrome
        or old_cfg.firefox_chrome_theme != validated.firefox_chrome_theme
        or old_cfg.firefox_profile_dir != validated.firefox_profile_dir
    )
    if old_cfg.more_contrast != validated.more_contrast or active_mult_changed or firefox_chrome_changed:
        try:
            reapply_current_theme(validated)
        except (FileNotFoundError, MatugenError) as exc:
            typer.secho(f"warning: could not re-apply theme: {exc}", fg=typer.colors.YELLOW, err=True)

    _notify_daemon_reload()
    typer.echo(validated.model_dump_json())


@wallpapers_app.command("show")
def wallpapers_show(
    as_json: bool = typer.Option(False, "--json", help="Emit wallpaper settings as JSON."),
) -> None:
    """Show configured light and dark mode wallpapers."""
    cfg = load_config()
    state = load_state()
    if as_json:
        payload = {
            "enable_wallpaper_switcher": cfg.enable_wallpaper_switcher,
            "dark_wallpaper": cfg.dark_wallpaper,
            "light_wallpaper": cfg.light_wallpaper,
            "mode": state.mode,
        }
        typer.echo(json.dumps(payload))
        return

    typer.echo(f"  enabled: {('on' if cfg.enable_wallpaper_switcher else 'off')}")
    typer.echo(f"  mode:    {state.mode}")
    typer.echo(f"  dark:    {cfg.dark_wallpaper or 'not set'}")
    typer.echo(f"  light:   {cfg.light_wallpaper or 'not set'}")


@wallpapers_app.command("set")
def wallpapers_set(
    mode: ThemeMode = typer.Argument(..., help="Target mode: dark or light."),
    path: Path = typer.Argument(..., help="Path to the wallpaper image."),
) -> None:
    """Set the wallpaper for dark or light mode."""
    try:
        cfg, result = set_mode_wallpaper(mode, path)
    except FileNotFoundError as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    _notify_daemon_reload()
    saved_path = cfg.dark_wallpaper if mode == "dark" else cfg.light_wallpaper
    typer.echo(f"Set {mode} wallpaper to '{saved_path}'")
    if result is not None:
        _print_results([result])


@wallpapers_app.command("clear")
def wallpapers_clear(
    target: Literal["dark", "light", "all"] = typer.Argument(
        "all",
        help="Which wallpaper to clear: dark, light, or all.",
    ),
) -> None:
    """Clear the configured dark and/or light wallpaper."""
    cfg = load_config()
    if target in ("dark", "all"):
        cfg.dark_wallpaper = None
    if target in ("light", "all"):
        cfg.light_wallpaper = None
    save_config(cfg)
    _notify_daemon_reload()
    if target == "all":
        typer.echo("Cleared dark and light wallpapers.")
    else:
        typer.echo(f"Cleared {target} wallpaper.")


@wallpapers_app.command("on")
def wallpapers_on() -> None:
    """Enable automatic light/dark wallpaper switching."""
    cfg = load_config()
    cfg.enable_wallpaper_switcher = True
    save_config(cfg)
    result = apply_mode_wallpaper(load_state().mode, cfg)
    _notify_daemon_reload()
    typer.echo("Wallpaper switcher enabled.")
    if result is not None:
        _print_results([result])


@wallpapers_app.command("off")
def wallpapers_off() -> None:
    """Disable automatic light/dark wallpaper switching."""
    cfg = load_config()
    cfg.enable_wallpaper_switcher = False
    save_config(cfg)
    _notify_daemon_reload()
    typer.echo("Wallpaper switcher disabled.")


@styles_app.command("show")
def styles_show(
    as_json: bool = typer.Option(False, "--json", help="Emit style settings as JSON."),
) -> None:
    """Show configured light and dark mode KDE styles."""
    cfg = load_config()
    state = load_state()
    if as_json:
        payload = {
            "enable_style_switcher": cfg.enable_style_switcher,
            "mode": state.mode,
            "dark_application_style": cfg.dark_application_style,
            "light_application_style": cfg.light_application_style,
            "dark_plasma_style": cfg.dark_plasma_style,
            "light_plasma_style": cfg.light_plasma_style,
            "dark_cursor_theme": cfg.dark_cursor_theme,
            "light_cursor_theme": cfg.light_cursor_theme,
            "dark_icon_theme": cfg.dark_icon_theme,
            "light_icon_theme": cfg.light_icon_theme,
            "dark_splash_screen": cfg.dark_splash_screen,
            "light_splash_screen": cfg.light_splash_screen,
        }
        typer.echo(json.dumps(payload))
        return

    typer.echo(f"  enabled: {('on' if cfg.enable_style_switcher else 'off')}")
    typer.echo(f"  mode:    {state.mode}")
    for kind, (dark_field, light_field) in STYLE_FIELDS.items():
        dark_val = getattr(cfg, dark_field) or "not set"
        light_val = getattr(cfg, light_field) or "not set"
        typer.echo(f"  {kind} (dark):  {dark_val}")
        typer.echo(f"  {kind} (light): {light_val}")


@styles_app.command("list")
def styles_list(
    as_json: bool = typer.Option(False, "--json", help="Emit available styles as JSON."),
) -> None:
    """List installed application, plasma, cursor, icon, and splash styles."""
    discovered = list_all_styles()
    if as_json:
        typer.echo(json.dumps(discovered))
        return

    for kind in STYLE_KINDS:
        typer.echo(f"{kind}:")
        items = discovered[kind]
        if not items:
            typer.echo("  (none detected)")
        else:
            for item in items:
                typer.echo(f"  {item}")


@styles_app.command("set")
def styles_set(
    mode: ThemeMode = typer.Argument(..., help="Target mode: dark or light."),
    app_style: Optional[str] = typer.Option(None, "--app", help="Qt application widget style."),
    plasma: Optional[str] = typer.Option(None, "--plasma", help="Plasma desktoptheme ID."),
    cursor: Optional[str] = typer.Option(None, "--cursor", help="Cursor theme name."),
    icons: Optional[str] = typer.Option(None, "--icons", help="Icon theme name."),
    splash: Optional[str] = typer.Option(None, "--splash", help="Splash screen theme ID (or 'None')."),
) -> None:
    """Set one or more styles for dark or light mode."""
    updates: dict[StyleKind, str | None] = {}
    if app_style is not None:
        updates["application"] = app_style
    if plasma is not None:
        updates["plasma"] = plasma
    if cursor is not None:
        updates["cursor"] = cursor
    if icons is not None:
        updates["icons"] = icons
    if splash is not None:
        updates["splash"] = splash

    if not updates:
        typer.secho(
            "error: pass at least one of --app, --plasma, --cursor, --icons, or --splash",
            fg=typer.colors.RED,
            err=True,
        )
        raise typer.Exit(code=1)

    _, results = set_mode_styles(mode, updates)
    _notify_daemon_reload()
    typer.echo(f"Updated {mode} mode styles ({', '.join(updates.keys())}).")
    if results:
        _print_results(results)


@styles_app.command("clear")
def styles_clear(
    target: Literal["dark", "light", "all"] = typer.Argument(
        "all",
        help="Which mode to clear: dark, light, or all.",
    ),
    kind: Literal["app", "application", "plasma", "cursor", "icons", "splash", "all"] = typer.Option(
        "all",
        "--kind",
        "-k",
        help="Which style kind to clear.",
    ),
) -> None:
    """Clear configured dark and/or light styles without changing current KDE settings."""
    cfg = load_config()
    resolved_kinds: tuple[StyleKind, ...]
    if kind == "all":
        resolved_kinds = STYLE_KINDS
    elif kind == "app":
        resolved_kinds = ("application",)
    else:
        resolved_kinds = (kind,)

    for item in resolved_kinds:
        dark_field, light_field = STYLE_FIELDS[item]
        if target in ("dark", "all"):
            setattr(cfg, dark_field, None)
        if target in ("light", "all"):
            setattr(cfg, light_field, None)

    save_config(cfg)
    _notify_daemon_reload()
    typer.echo(f"Cleared {kind} style(s) for {target} mode.")


@styles_app.command("on")
def styles_on() -> None:
    """Enable automatic light/dark KDE style switching."""
    cfg = load_config()
    cfg.enable_style_switcher = True
    save_config(cfg)
    results = apply_mode_styles(load_state().mode, cfg)
    flatpak_res = sync_flatpak_kde_for_styles(cfg, results)
    if flatpak_res is not None:
        results.append(flatpak_res)
    _notify_daemon_reload()
    typer.echo("Style switcher enabled.")
    if results:
        _print_results(results)


@styles_app.command("off")
def styles_off() -> None:
    """Disable automatic light/dark KDE style switching."""
    cfg = load_config()
    cfg.enable_style_switcher = False
    save_config(cfg)
    _notify_daemon_reload()
    typer.echo("Style switcher disabled.")


@plasmoid_app.command("install")
def cmd_plasmoid_install(
    path: Optional[Path] = typer.Argument(
        None,
        help="Path to the plasmoid directory (auto-detected if omitted).",
    ),
) -> None:
    """Install or upgrade the KDE Plasma 6 plasmoid via kpackagetool6."""
    ok, msg = install_plasmoid(path)
    if not ok:
        typer.secho(f"error: {msg}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    typer.echo(msg)


@plasmoid_app.command("uninstall")
def cmd_plasmoid_uninstall() -> None:
    """Remove the KDE Plasma 6 plasmoid via kpackagetool6."""
    ok, msg = uninstall_plasmoid()
    if not ok:
        typer.secho(f"error: {msg}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)
    typer.echo(msg)
