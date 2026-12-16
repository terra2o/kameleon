from __future__ import annotations

from pathlib import Path
from typing import Literal

from kameleon.contrast import apply_color_multiplier, boost_palette_contrast
from kameleon.renderer import TemplateRenderer
from kameleon.schema import (
    Config,
    KameleonState,
    Palette,
    ThemeMode,
    load_config,
    load_state,
    save_config,
    save_state,
)
from kameleon.styles import STYLE_FIELDS, StyleKind, apply_mode_styles
from kameleon.wallpaper import apply_mode_wallpaper, normalize_wallpaper_path
from kameleon.sources.matugen import extract_from_wallpaper
from kameleon.sources.presets import get_paired_preset, get_preset
from kameleon.targets.aseprite import AsepriteTarget
from kameleon.targets.base import Target, TargetResult
from kameleon.targets.emacs import EmacsTarget
from kameleon.targets.firefox_chrome import FirefoxChromeTarget
from kameleon.targets.flatpak_kde import FlatpakKdeTarget
from kameleon.targets.fluxer import FluxerTarget
from kameleon.targets.ghostty import GhosttyTarget
from kameleon.targets.godot import GodotTarget
from kameleon.targets.gtk4 import Gtk4Target, sync_gsettings_color_scheme
from kameleon.targets.kate import KateTarget
from kameleon.targets.konsole import KonsoleTarget
from kameleon.targets.kwi import KwiTarget
from kameleon.targets.plasma import PlasmaTarget
from kameleon.targets.pywalfox import PywalfoxTarget
from kameleon.targets.vesktop import VesktopTarget


def default_targets(config: Config) -> list[Target]:
    targets: list[Target] = []
    if config.enable_plasma:
        targets.append(PlasmaTarget())
    if config.enable_flatpak_kde:
        targets.append(FlatpakKdeTarget())
    if config.enable_gtk4:
        targets.append(Gtk4Target())
    if config.enable_pywalfox:
        targets.append(PywalfoxTarget())
    if config.enable_firefox_chrome:
        firefox_profile = Path(config.firefox_profile_dir) if config.firefox_profile_dir else None
        targets.append(
            FirefoxChromeTarget(
                theme=config.firefox_chrome_theme,
                profile_dir=firefox_profile,
                config=config,
            )
        )
    if config.enable_emacs:
        emacs_path = Path(config.emacs_theme_path) if config.emacs_theme_path else None
        targets.append(EmacsTarget(theme_path=emacs_path))
    if config.enable_vesktop:
        vesktop_path = Path(config.vesktop_theme_path) if config.vesktop_theme_path else None
        targets.append(VesktopTarget(theme_path=vesktop_path))
    if config.enable_fluxer:
        fluxer_path = Path(config.fluxer_theme_path) if config.fluxer_theme_path else None
        targets.append(FluxerTarget(theme_path=fluxer_path))
    if config.enable_ghostty:
        ghostty_path = Path(config.ghostty_theme_path) if config.ghostty_theme_path else None
        targets.append(GhosttyTarget(theme_path=ghostty_path))
    if config.enable_konsole:
        konsole_path = Path(config.konsole_scheme_path) if config.konsole_scheme_path else None
        targets.append(KonsoleTarget(scheme_path=konsole_path))
    if config.enable_kwi:
        kwi_path = Path(config.kwi_scheme_path) if config.kwi_scheme_path else None
        targets.append(KwiTarget(scheme_path=kwi_path))
    if config.enable_kate:
        kate_path = Path(config.kate_theme_path) if config.kate_theme_path else None
        targets.append(KateTarget(theme_path=kate_path))
    if config.enable_godot:
        godot_dir = Path(config.godot_config_dir) if config.godot_config_dir else None
        targets.append(GodotTarget(config_dir=godot_dir))
    if config.enable_aseprite:
        aseprite_dir = Path(config.aseprite_theme_dir) if config.aseprite_theme_dir else None
        aseprite_base = (
            Path(config.aseprite_base_theme_dir) if config.aseprite_base_theme_dir else None
        )
        targets.append(AsepriteTarget(theme_dir=aseprite_dir, base_theme_dir=aseprite_base))
    return targets


def apply_palette(
    palette: Palette,
    state: KameleonState | None = None,
    config: Config | None = None,
    targets: list[Target] | None = None,
    state_path: Path | None = None,
) -> tuple[KameleonState, list[TargetResult]]:
    cfg = config or load_config()
    current_state = state or load_state(state_path)
    custom_dir = Path(cfg.templates_dir).expanduser() if cfg.templates_dir else None
    renderer = TemplateRenderer(custom_templates_dir=custom_dir)

    active_targets = targets if targets is not None else default_targets(cfg)
    results: list[TargetResult] = []
    for target in active_targets:
        results.append(target.apply(palette, renderer, current_state))

    previous_mode = current_state.mode
    current_state.source = palette.source
    current_state.mode = palette.mode
    if palette.source == "preset":
        current_state.preset = palette.name
        # switching to a static preset disables automatic wallpaper syncing
        current_state.auto_wallpaper = False
    else:
        current_state.preset = None
        current_state.wallpaper = palette.wallpaper

    if previous_mode != palette.mode:
        wall_result = apply_mode_wallpaper(palette.mode, cfg)
        if wall_result is not None:
            results.append(wall_result)
        style_results = apply_mode_styles(palette.mode, cfg)
        results.extend(style_results)
        _merge_flatpak_result(
            results,
            sync_flatpak_kde_for_styles(cfg, style_results, targets=targets),
        )

    save_state(current_state, state_path)
    return current_state, results


def _active_color_multiplier(cfg: Config, mode: ThemeMode) -> float:
    return cfg.dark_color_multiplier if mode == "dark" else cfg.light_color_multiplier


def apply_preset(
    preset_name: str,
    config: Config | None = None,
    state_path: Path | None = None,
    targets: list[Target] | None = None,
) -> tuple[Palette, KameleonState, list[TargetResult]]:
    cfg = config or load_config()
    palette = get_preset(preset_name)
    palette = apply_color_multiplier(palette, _active_color_multiplier(cfg, palette.mode))
    if cfg.more_contrast:
        palette = boost_palette_contrast(palette)
    state, results = apply_palette(
        palette,
        state=load_state(state_path),
        config=cfg,
        targets=targets,
        state_path=state_path,
    )
    return palette, state, results


def apply_wallpaper(
    image_path: str | Path,
    mode: ThemeMode | None = None,
    config: Config | None = None,
    state_path: Path | None = None,
    targets: list[Target] | None = None,
    auto_wallpaper: bool | None = None,
) -> tuple[Palette, KameleonState, list[TargetResult]]:
    cfg = config or load_config()
    current_state = load_state(state_path)
    resolved_mode: ThemeMode = mode or current_state.mode
    palette = extract_from_wallpaper(
        image_path,
        mode=resolved_mode,
        scheme_type=cfg.matugen_scheme,
        source_color_index=cfg.matugen_source_color_index,
        contrast=0.30 if cfg.more_contrast else 0.0,
    )
    palette = apply_color_multiplier(palette, _active_color_multiplier(cfg, palette.mode))
    if auto_wallpaper is not None:
        current_state.auto_wallpaper = auto_wallpaper
    state, results = apply_palette(
        palette,
        state=current_state,
        config=cfg,
        targets=targets,
        state_path=state_path,
    )
    return palette, state, results


def set_auto_wallpaper(
    target: bool | Literal["on", "off", "toggle"],
    wallpaper_path: str | Path | None = None,
    mode: ThemeMode | None = None,
    config: Config | None = None,
    state_path: Path | None = None,
    targets: list[Target] | None = None,
) -> tuple[Palette | None, KameleonState, list[TargetResult]]:
    cfg = config or load_config()
    current_state = load_state(state_path)

    if isinstance(target, bool):
        enabled = target
    elif target == "toggle":
        enabled = not current_state.auto_wallpaper
    else:
        enabled = target == "on"

    if not enabled:
        current_state.auto_wallpaper = False
        save_state(current_state, state_path)
        return None, current_state, []

    if wallpaper_path is not None and Path(wallpaper_path).expanduser().is_file():
        return apply_wallpaper(
            wallpaper_path,
            mode=mode,
            config=cfg,
            state_path=state_path,
            targets=targets,
            auto_wallpaper=True,
        )

    current_state.auto_wallpaper = True
    save_state(current_state, state_path)
    return None, current_state, []


_STYLE_TARGET_NAMES: frozenset[str] = frozenset(
    {"application-style", "plasma-style", "cursor-theme", "icon-theme", "splash-screen"}
)


def sync_flatpak_kde_for_styles(
    cfg: Config,
    style_results: list[TargetResult],
    targets: list[Target] | None = None,
) -> TargetResult | None:
    """Re-sync Flatpak kdeglobals after application style updates."""
    if not cfg.enable_flatpak_kde:
        return None
    if not any(r.name == "application-style" for r in style_results):
        return None

    flatpak_target: FlatpakKdeTarget | None = None
    if targets is not None:
        for target in targets:
            if isinstance(target, FlatpakKdeTarget):
                flatpak_target = target
                break
        if flatpak_target is None:
            return None
    else:
        flatpak_target = FlatpakKdeTarget()

    return flatpak_target.sync(emit_signals=True, only_if_changed=True)


def _merge_flatpak_result(results: list[TargetResult], flatpak_res: TargetResult | None) -> None:
    if flatpak_res is None:
        return
    for idx, existing in enumerate(results):
        if existing.name == flatpak_res.name:
            results[idx] = flatpak_res
            return
    results.append(flatpak_res)


def _append_missing_mode_extras(
    results: list[TargetResult],
    mode: ThemeMode,
    cfg: Config,
    targets: list[Target] | None = None,
) -> None:
    if not any(r.name == "plasma-wallpaper" for r in results):
        wall_result = apply_mode_wallpaper(mode, cfg)
        if wall_result is not None:
            results.append(wall_result)
    if not any(r.name in _STYLE_TARGET_NAMES for r in results):
        style_results = apply_mode_styles(mode, cfg)
        results.extend(style_results)
        _merge_flatpak_result(
            results,
            sync_flatpak_kde_for_styles(cfg, style_results, targets=targets),
        )


def apply_mode(
    mode_arg: Literal["dark", "light", "toggle"],
    config: Config | None = None,
    state_path: Path | None = None,
    targets: list[Target] | None = None,
) -> tuple[Palette | None, KameleonState, list[TargetResult]]:
    cfg = config or load_config()
    current_state = load_state(state_path)
    new_mode: ThemeMode = (
        ("light" if current_state.mode == "dark" else "dark")
        if mode_arg == "toggle"
        else mode_arg
    )

    if current_state.source == "wallpaper" and current_state.wallpaper:
        palette, state, results = apply_wallpaper(
            current_state.wallpaper,
            mode=new_mode,
            config=cfg,
            state_path=state_path,
            targets=targets,
        )
        _append_missing_mode_extras(results, new_mode, cfg, targets=targets)
        return palette, state, results

    if current_state.source == "preset" and current_state.preset:
        paired = get_paired_preset(current_state.preset, new_mode)
        if paired:
            palette, state, results = apply_preset(
                paired,
                config=cfg,
                state_path=state_path,
                targets=targets,
            )
            _append_missing_mode_extras(results, new_mode, cfg, targets=targets)
            return palette, state, results

    # fallback: no paired preset or wallpaper yet; update mode and sync gsettings
    current_state.mode = new_mode
    save_state(current_state, state_path)
    warnings: list[str] = []
    warn = sync_gsettings_color_scheme(new_mode)
    if warn:
        warnings.append(warn)
    results = [
        TargetResult(
            name="gsettings",
            applied=warn is None,
            message=f"set mode to {new_mode}",
            warnings=warnings,
        )
    ]
    _append_missing_mode_extras(results, new_mode, cfg, targets=targets)
    return None, current_state, results


def set_mode_wallpaper(
    mode: ThemeMode,
    image_path: str | Path | None,
    config: Config | None = None,
    config_path: Path | None = None,
    state_path: Path | None = None,
) -> tuple[Config, TargetResult | None]:
    cfg = config.model_copy() if config is not None else load_config(config_path)
    resolved_str: str | None = None
    if image_path is not None:
        resolved = normalize_wallpaper_path(image_path)
        if not resolved.is_file():
            raise FileNotFoundError(f"wallpaper file not found: {resolved}")
        resolved_str = str(resolved)

    if mode == "dark":
        cfg.dark_wallpaper = resolved_str
    else:
        cfg.light_wallpaper = resolved_str

    save_config(cfg, config_path)

    result: TargetResult | None = None
    if resolved_str is not None and load_state(state_path).mode == mode:
        result = apply_mode_wallpaper(mode, cfg)
    return cfg, result


def set_mode_styles(
    mode: ThemeMode,
    updates: dict[StyleKind, str | None],
    config: Config | None = None,
    config_path: Path | None = None,
    state_path: Path | None = None,
) -> tuple[Config, list[TargetResult]]:
    cfg = config.model_copy() if config is not None else load_config(config_path)
    changed_kinds: list[StyleKind] = []
    for kind, raw_val in updates.items():
        dark_field, light_field = STYLE_FIELDS[kind]
        field_name = dark_field if mode == "dark" else light_field
        cleaned = raw_val.strip() if raw_val is not None and raw_val.strip() else None
        if getattr(cfg, field_name) != cleaned:
            setattr(cfg, field_name, cleaned)
        if cleaned is not None:
            changed_kinds.append(kind)

    save_config(cfg, config_path)

    results: list[TargetResult] = []
    if changed_kinds and cfg.enable_style_switcher and load_state(state_path).mode == mode:
        results = apply_mode_styles(mode, cfg, kinds=changed_kinds)
        _merge_flatpak_result(results, sync_flatpak_kde_for_styles(cfg, results))
        if (
            "application" in changed_kinds
            and cfg.enable_firefox_chrome
            and cfg.firefox_chrome_theme == "auto"
        ):
            firefox_profile = Path(cfg.firefox_profile_dir) if cfg.firefox_profile_dir else None
            ff_target = FirefoxChromeTarget(
                theme=cfg.firefox_chrome_theme,
                profile_dir=firefox_profile,
                config=cfg,
            )
            _, _, ff_results = reapply_current_theme(
                config=cfg,
                state_path=state_path,
                targets=[ff_target],
            )
            results.extend(ff_results)
    return cfg, results


def reapply_current_theme(
    config: Config | None = None,
    state_path: Path | None = None,
    targets: list[Target] | None = None,
) -> tuple[Palette | None, KameleonState, list[TargetResult]]:
    cfg = config or load_config()
    current_state = load_state(state_path)
    if current_state.source == "wallpaper" and current_state.wallpaper:
        if Path(current_state.wallpaper).expanduser().is_file():
            return apply_wallpaper(
                current_state.wallpaper,
                mode=current_state.mode,
                config=cfg,
                state_path=state_path,
                targets=targets,
            )
    elif current_state.source == "preset" and current_state.preset:
        return apply_preset(
            current_state.preset,
            config=cfg,
            state_path=state_path,
            targets=targets,
        )
    return None, current_state, []
