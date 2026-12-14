from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

from kameleon.contrast import boost_palette_contrast
from kameleon.schema import (
    AnsiColors,
    MaterialColors,
    Palette,
    ThemeMode,
    hex_to_rgb,
)


class MatugenError(RuntimeError):
    pass


class MatugenNotFoundError(MatugenError):
    pass


def _blend(hex_a: str, hex_b: str, weight_b: float) -> str:
    ra, ga, ba = hex_to_rgb(hex_a)
    rb, gb, bb = hex_to_rgb(hex_b)
    r = round(ra * (1.0 - weight_b) + rb * weight_b)
    g = round(ga * (1.0 - weight_b) + gb * weight_b)
    b = round(ba * (1.0 - weight_b) + bb * weight_b)
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


def _unwrap_color_value(entry: Any, mode: ThemeMode) -> str | None:
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        # matugen 4.x nests mode -> {"color": "#..."} under each token
        mode_val = entry.get(mode) or entry.get("default")
        if isinstance(mode_val, str):
            return mode_val
        if isinstance(mode_val, dict) and isinstance(mode_val.get("color"), str):
            return mode_val["color"]
        if isinstance(entry.get("color"), str):
            return entry["color"]
    return None


def _extract_role_map(raw_colors: dict[str, Any], mode: ThemeMode) -> dict[str, str]:
    # matugen 2.x/3.x uses mode-first nesting: {"dark": {"background": "#..."}, "light": {...}}
    if mode in raw_colors and isinstance(raw_colors[mode], dict):
        nested = raw_colors[mode]
        if all(isinstance(v, str) for v in nested.values()):
            return dict(nested)

    # matugen 4.x uses role-first nesting: {"background": {"dark": {"color": "#..."}}}
    extracted: dict[str, str] = {}
    for role, value in raw_colors.items():
        resolved = _unwrap_color_value(value, mode)
        if resolved is not None:
            extracted[role] = resolved
    return extracted


def _extract_base16_ansi(raw_base16: dict[str, Any], mode: ThemeMode) -> AnsiColors | None:
    b16: dict[str, str] = {}
    if mode in raw_base16 and isinstance(raw_base16[mode], dict):
        for k, v in raw_base16[mode].items():
            if isinstance(v, str):
                b16[k] = v
    else:
        for k, v in raw_base16.items():
            resolved = _unwrap_color_value(v, mode)
            if resolved is not None:
                b16[k] = resolved

    required = [
        "base00", "base03", "base05", "base07",
        "base08", "base0a", "base0b", "base0c", "base0d", "base0e",
    ]
    if not all(k in b16 for k in required):
        return None

    return AnsiColors(
        color0=b16["base00"],
        color1=b16["base08"],
        color2=b16["base0b"],
        color3=b16["base0a"],
        color4=b16["base0d"],
        color5=b16["base0e"],
        color6=b16["base0c"],
        color7=b16["base05"],
        color8=b16["base03"],
        color9=b16.get("base09", b16["base08"]),
        color10=b16["base0b"],
        color11=b16["base0a"],
        color12=b16["base0d"],
        color13=b16["base0e"],
        color14=b16["base0c"],
        color15=b16["base07"],
    )


def _synthesize_ansi(material: MaterialColors, mode: ThemeMode) -> AnsiColors:
    # fallback ansi palette when older matugen builds omit base16
    fg_target = "#ffffff" if mode == "dark" else "#000000"
    return AnsiColors(
        color0=material.background,
        color1=material.error,
        color2=material.tertiary,
        color3=material.secondary,
        color4=material.primary,
        color5=material.primary_container if mode == "light" else _blend(material.primary, material.tertiary, 0.5),
        color6=material.secondary_container if mode == "light" else _blend(material.secondary, material.primary, 0.35),
        color7=material.on_surface,
        color8=material.outline,
        color9=_blend(material.error, fg_target, 0.2),
        color10=_blend(material.tertiary, fg_target, 0.2),
        color11=_blend(material.secondary, fg_target, 0.2),
        color12=_blend(material.primary, fg_target, 0.2),
        color13=_blend(material.tertiary, material.primary, 0.5),
        color14=_blend(material.secondary, fg_target, 0.3),
        color15=material.on_background,
    )


def parse_matugen_json(
    data: dict[str, Any],
    mode: ThemeMode = "dark",
    wallpaper: str | None = None,
) -> Palette:
    raw_colors = data.get("colors")
    if not isinstance(raw_colors, dict):
        raise MatugenError("matugen JSON output is missing a 'colors' object")

    roles = _extract_role_map(raw_colors, mode)
    if "background" not in roles or "primary" not in roles:
        raise MatugenError(f"matugen JSON output did not contain expected roles for mode '{mode}'")

    surface = roles.get("surface", roles["background"])
    on_surface = roles.get("on_surface", roles.get("on_background", "#ffffff" if mode == "dark" else "#000000"))

    material = MaterialColors(
        background=roles["background"],
        on_background=roles.get("on_background", on_surface),
        surface=surface,
        surface_dim=roles.get("surface_dim", surface),
        surface_bright=roles.get("surface_bright", roles.get("surface_container_high", surface)),
        surface_container_lowest=roles.get("surface_container_lowest", roles["background"]),
        surface_container_low=roles.get("surface_container_low", surface),
        surface_container=roles.get("surface_container", roles.get("surface_variant", surface)),
        surface_container_high=roles.get("surface_container_high", roles.get("surface_container", surface)),
        surface_container_highest=roles.get("surface_container_highest", roles.get("surface_container_high", surface)),
        surface_variant=roles.get("surface_variant", roles.get("surface_container", surface)),
        on_surface=on_surface,
        on_surface_variant=roles.get("on_surface_variant", on_surface),
        primary=roles["primary"],
        on_primary=roles.get("on_primary", roles["background"]),
        primary_container=roles.get("primary_container", roles["primary"]),
        on_primary_container=roles.get("on_primary_container", on_surface),
        secondary=roles.get("secondary", roles["primary"]),
        on_secondary=roles.get("on_secondary", roles["background"]),
        secondary_container=roles.get("secondary_container", roles.get("secondary", roles["primary"])),
        on_secondary_container=roles.get("on_secondary_container", on_surface),
        tertiary=roles.get("tertiary", roles.get("secondary", roles["primary"])),
        on_tertiary=roles.get("on_tertiary", roles["background"]),
        tertiary_container=roles.get("tertiary_container", roles.get("tertiary", roles["primary"])),
        on_tertiary_container=roles.get("on_tertiary_container", on_surface),
        outline=roles.get("outline", on_surface),
        outline_variant=roles.get("outline_variant", roles.get("outline", surface)),
        error=roles.get("error", "#f38ba8" if mode == "dark" else "#d20f39"),
        on_error=roles.get("on_error", roles["background"]),
        error_container=roles.get("error_container", roles.get("error", "#f38ba8")),
        on_error_container=roles.get("on_error_container", on_surface),
        inverse_surface=roles.get("inverse_surface", on_surface),
        inverse_on_surface=roles.get("inverse_on_surface", surface),
        inverse_primary=roles.get("inverse_primary", roles["primary"]),
        shadow=roles.get("shadow", "#000000"),
        scrim=roles.get("scrim", "#000000"),
    )

    ansi: AnsiColors | None = None
    raw_base16 = data.get("base16")
    if isinstance(raw_base16, dict):
        ansi = _extract_base16_ansi(raw_base16, mode)
    if ansi is None:
        ansi = _synthesize_ansi(material, mode)

    image_value = wallpaper or (data.get("image") if isinstance(data.get("image"), str) else None)
    name = f"wallpaper-{Path(image_value).stem}" if image_value else "wallpaper"

    return Palette(
        name=name,
        mode=mode,
        source="wallpaper",
        wallpaper=image_value,
        material=material,
        ansi=ansi,
    )


def extract_from_wallpaper(
    image_path: str | Path,
    mode: ThemeMode = "dark",
    scheme_type: str = "scheme-tonal-spot",
    source_color_index: int = 0,
    contrast: float = 0.0,
) -> Palette:
    matugen_bin = shutil.which("matugen")
    if not matugen_bin:
        raise MatugenNotFoundError(
            "matugen is not installed or not in PATH. Install matugen to extract wallpaper palettes."
        )

    resolved = Path(image_path).expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"wallpaper file not found: {resolved}")

    base_cmd = [
        matugen_bin,
        "image",
        str(resolved),
        "--mode",
        mode,
        "--type",
        scheme_type,
        "--json",
        "hex",
        "--dry-run",
    ]
    used_matugen_contrast = contrast != 0.0
    if used_matugen_contrast:
        base_cmd.extend(["--contrast", f"{contrast:.2f}"])

    # matugen 4.x prompts on a tty when multiple source colors are found unless an index is passed
    cmd = [*base_cmd, "--source-color-index", str(source_color_index)]
    proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if proc.returncode != 0 and "--source-color-index" in (proc.stderr or ""):
        proc = subprocess.run(base_cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if proc.returncode != 0 and used_matugen_contrast and "--contrast" in (proc.stderr or ""):
        used_matugen_contrast = False
        fallback_cmd = [arg for i, arg in enumerate(cmd) if arg != "--contrast" and (i == 0 or cmd[i - 1] != "--contrast")]
        proc = subprocess.run(fallback_cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        err = proc.stderr.strip() or proc.stdout.strip() or f"exit code {proc.returncode}"
        raise MatugenError(f"matugen failed: {err}")

    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise MatugenError(f"failed to parse matugen JSON output: {exc}") from exc

    palette = parse_matugen_json(payload, mode=mode, wallpaper=str(resolved))
    if contrast > 0.0:
        # matugen --contrast adjusts material tokens; keep ansi and readability checks in sync
        palette = boost_palette_contrast(palette, material=not used_matugen_contrast, ansi=True)
    return palette
