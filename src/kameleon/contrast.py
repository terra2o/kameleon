from __future__ import annotations

import colorsys

from kameleon.schema import AnsiColors, MaterialColors, Palette, ThemeMode, hex_to_rgb


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


def _relative_luminance(hex_color: str) -> float:
    def _channel(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = hex_to_rgb(hex_color)
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(c1: str, c2: str) -> float:
    l1 = _relative_luminance(c1)
    l2 = _relative_luminance(c2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def adjust_lightness(hex_color: str, delta: float) -> str:
    if delta == 0.0:
        return hex_color
    r, g, b = hex_to_rgb(hex_color)
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    new_l = max(0.0, min(1.0, l + delta))
    nr, ng, nb = colorsys.hls_to_rgb(h, new_l, s)
    return _rgb_to_hex(round(nr * 255), round(ng * 255), round(nb * 255))


def ensure_min_contrast(fg_hex: str, bg_hex: str, min_ratio: float) -> str:
    """Nudge fg_hex lightness away from bg_hex until min_ratio is met."""
    if contrast_ratio(fg_hex, bg_hex) >= min_ratio:
        return fg_hex

    r, g, b = hex_to_rgb(fg_hex)
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    bg_lum = _relative_luminance(bg_hex)

    # move toward white when background is dark, or toward black when background is light
    if bg_lum < 0.18:
        lo, hi = l, 1.0
        toward_light = True
    else:
        lo, hi = 0.0, l
        toward_light = False

    best = "#ffffff" if toward_light else "#000000"
    if contrast_ratio(best, bg_hex) < min_ratio:
        # fallback to the opposite extreme if one side cannot reach min_ratio
        alt = "#000000" if toward_light else "#ffffff"
        if contrast_ratio(alt, bg_hex) > contrast_ratio(best, bg_hex):
            return alt
        return best

    for _ in range(16):
        mid = (lo + hi) * 0.5
        nr, ng, nb = colorsys.hls_to_rgb(h, mid, s)
        candidate = _rgb_to_hex(round(nr * 255), round(ng * 255), round(nb * 255))
        if contrast_ratio(candidate, bg_hex) >= min_ratio:
            best = candidate
            if toward_light:
                hi = mid
            else:
                lo = mid
        else:
            if toward_light:
                lo = mid
            else:
                hi = mid
    return best


def _boost_material(m: MaterialColors, mode: ThemeMode) -> MaterialColors:
    # sign +1 lifts dark-mode foregrounds/elevated surfaces; -1 darkens light-mode equivalents
    sign = 1.0 if mode == "dark" else -1.0

    # base canvas vs elevated containers
    background = adjust_lightness(m.background, -0.025 * sign)
    surface = adjust_lightness(m.surface, -0.025 * sign)
    surface_dim = adjust_lightness(m.surface_dim, -0.03 * sign)
    surface_container_lowest = adjust_lightness(m.surface_container_lowest, -0.03 * sign)
    surface_container_low = adjust_lightness(m.surface_container_low, -0.015 * sign)
    surface_container = adjust_lightness(m.surface_container, 0.02 * sign)
    surface_container_high = adjust_lightness(m.surface_container_high, 0.035 * sign)
    surface_container_highest = adjust_lightness(m.surface_container_highest, 0.05 * sign)
    surface_bright = adjust_lightness(m.surface_bright, 0.045 * sign)
    surface_variant = adjust_lightness(m.surface_variant, 0.035 * sign)

    # borders and text
    outline_variant = adjust_lightness(m.outline_variant, 0.06 * sign)
    outline = adjust_lightness(m.outline, 0.08 * sign)
    on_background = adjust_lightness(m.on_background, 0.04 * sign)
    on_surface = adjust_lightness(m.on_surface, 0.04 * sign)
    on_surface_variant = adjust_lightness(m.on_surface_variant, 0.07 * sign)

    # accents and containers
    primary = adjust_lightness(m.primary, 0.02 * sign)
    secondary = adjust_lightness(m.secondary, 0.02 * sign)
    tertiary = adjust_lightness(m.tertiary, 0.02 * sign)
    error = adjust_lightness(m.error, 0.02 * sign)

    primary_container = adjust_lightness(m.primary_container, -0.02 * sign)
    secondary_container = adjust_lightness(m.secondary_container, -0.02 * sign)
    tertiary_container = adjust_lightness(m.tertiary_container, -0.02 * sign)
    error_container = adjust_lightness(m.error_container, -0.02 * sign)

    on_primary = adjust_lightness(m.on_primary, -0.02 * sign)
    on_secondary = adjust_lightness(m.on_secondary, -0.02 * sign)
    on_tertiary = adjust_lightness(m.on_tertiary, -0.02 * sign)
    on_error = adjust_lightness(m.on_error, -0.02 * sign)

    on_primary_container = adjust_lightness(m.on_primary_container, 0.04 * sign)
    on_secondary_container = adjust_lightness(m.on_secondary_container, 0.04 * sign)
    on_tertiary_container = adjust_lightness(m.on_tertiary_container, 0.04 * sign)
    on_error_container = adjust_lightness(m.on_error_container, 0.04 * sign)

    inverse_surface = adjust_lightness(m.inverse_surface, 0.03 * sign)
    inverse_on_surface = adjust_lightness(m.inverse_on_surface, -0.03 * sign)
    inverse_primary = m.inverse_primary

    boosted = MaterialColors(
        background=background,
        on_background=on_background,
        surface=surface,
        surface_dim=surface_dim,
        surface_bright=surface_bright,
        surface_container_lowest=surface_container_lowest,
        surface_container_low=surface_container_low,
        surface_container=surface_container,
        surface_container_high=surface_container_high,
        surface_container_highest=surface_container_highest,
        surface_variant=surface_variant,
        on_surface=on_surface,
        on_surface_variant=on_surface_variant,
        primary=primary,
        on_primary=on_primary,
        primary_container=primary_container,
        on_primary_container=on_primary_container,
        secondary=secondary,
        on_secondary=on_secondary,
        secondary_container=secondary_container,
        on_secondary_container=on_secondary_container,
        tertiary=tertiary,
        on_tertiary=on_tertiary,
        tertiary_container=tertiary_container,
        on_tertiary_container=on_tertiary_container,
        outline=outline,
        outline_variant=outline_variant,
        error=error,
        on_error=on_error,
        error_container=error_container,
        on_error_container=on_error_container,
        inverse_surface=inverse_surface,
        inverse_on_surface=inverse_on_surface,
        inverse_primary=inverse_primary,
        shadow=m.shadow,
        scrim=m.scrim,
    )
    return ensure_material_readability(boosted)


def ensure_material_readability(m: MaterialColors) -> MaterialColors:
    """Guarantee WCAG readable contrast for all text-on-surface and accent pairs."""
    on_background = ensure_min_contrast(m.on_background, m.background, 7.0)

    on_surface = m.on_surface
    for surf in (m.surface, m.surface_container, m.surface_container_high, m.surface_container_highest):
        on_surface = ensure_min_contrast(on_surface, surf, 6.0)

    on_surface_variant = m.on_surface_variant
    for surf in (m.surface, m.surface_container, m.surface_container_high, m.surface_variant):
        on_surface_variant = ensure_min_contrast(on_surface_variant, surf, 4.5)

    primary = ensure_min_contrast(m.primary, m.surface_container, 4.5)
    secondary = ensure_min_contrast(m.secondary, m.surface_container, 4.5)
    tertiary = ensure_min_contrast(m.tertiary, m.surface_container, 4.5)
    error = ensure_min_contrast(m.error, m.surface_container, 4.5)

    on_primary = ensure_min_contrast(m.on_primary, primary, 4.5)
    on_secondary = ensure_min_contrast(m.on_secondary, secondary, 4.5)
    on_tertiary = ensure_min_contrast(m.on_tertiary, tertiary, 4.5)
    on_error = ensure_min_contrast(m.on_error, error, 4.5)

    on_primary_container = ensure_min_contrast(m.on_primary_container, m.primary_container, 4.5)
    on_secondary_container = ensure_min_contrast(m.on_secondary_container, m.secondary_container, 4.5)
    on_tertiary_container = ensure_min_contrast(m.on_tertiary_container, m.tertiary_container, 4.5)
    on_error_container = ensure_min_contrast(m.on_error_container, m.error_container, 4.5)

    inverse_on_surface = ensure_min_contrast(m.inverse_on_surface, m.inverse_surface, 6.0)

    return m.model_copy(
        update={
            "on_background": on_background,
            "on_surface": on_surface,
            "on_surface_variant": on_surface_variant,
            "primary": primary,
            "on_primary": on_primary,
            "secondary": secondary,
            "on_secondary": on_secondary,
            "tertiary": tertiary,
            "on_tertiary": on_tertiary,
            "error": error,
            "on_error": on_error,
            "on_primary_container": on_primary_container,
            "on_secondary_container": on_secondary_container,
            "on_tertiary_container": on_tertiary_container,
            "on_error_container": on_error_container,
            "inverse_on_surface": inverse_on_surface,
        }
    )


def _boost_ansi(a: AnsiColors, mode: ThemeMode, bg_hex: str) -> AnsiColors:
    sign = 1.0 if mode == "dark" else -1.0
    updates = {
        "color0": adjust_lightness(a.color0, -0.03 * sign),
        "color7": ensure_min_contrast(adjust_lightness(a.color7, 0.04 * sign), bg_hex, 4.5),
        "color8": adjust_lightness(a.color8, 0.06 * sign),
        "color15": ensure_min_contrast(adjust_lightness(a.color15, 0.05 * sign), bg_hex, 5.5),
    }
    for idx in (1, 2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 14):
        key = f"color{idx}"
        shifted = adjust_lightness(getattr(a, key), 0.03 * sign)
        updates[key] = ensure_min_contrast(shifted, bg_hex, 3.5)
    return a.model_copy(update=updates)


def boost_palette_contrast(
    palette: Palette,
    *,
    material: bool = True,
    ansi: bool = True,
) -> Palette:
    """Return a copy of palette with slightly higher contrast and readable text."""
    new_material = _boost_material(palette.material, palette.mode) if material else ensure_material_readability(palette.material)
    new_ansi = _boost_ansi(palette.ansi, palette.mode, new_material.background) if ansi else palette.ansi
    return palette.model_copy(
        update={
            "material": new_material,
            "ansi": new_ansi,
        }
    )


def scale_saturation(hex_color: str, multiplier: float) -> str:
    if multiplier == 1.0:
        return hex_color
    r, g, b = hex_to_rgb(hex_color)
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    new_s = max(0.0, min(1.0, s * multiplier))
    nr, ng, nb = colorsys.hls_to_rgb(h, l, new_s)
    return _rgb_to_hex(round(nr * 255), round(ng * 255), round(nb * 255))


def _text_multiplier(multiplier: float) -> float:
    # dampen saturation changes on text so high multipliers stay legible
    if multiplier > 1.0:
        return 1.0 + (multiplier - 1.0) * 0.25
    return 1.0 - (1.0 - multiplier) * 0.5


def apply_color_multiplier(palette: Palette, multiplier: float) -> Palette:
    """Scale palette color saturation while keeping text roles subtle and readable."""
    if multiplier == 1.0:
        return palette

    text_mult = _text_multiplier(multiplier)
    text_roles = {
        "on_background",
        "on_surface",
        "on_surface_variant",
        "on_primary",
        "on_secondary",
        "on_tertiary",
        "on_error",
        "on_primary_container",
        "on_secondary_container",
        "on_tertiary_container",
        "on_error_container",
        "inverse_on_surface",
    }

    mat_updates: dict[str, str] = {}
    for field_name in type(palette.material).model_fields:
        if field_name in ("shadow", "scrim"):
            continue
        role_mult = text_mult if field_name in text_roles else multiplier
        mat_updates[field_name] = scale_saturation(getattr(palette.material, field_name), role_mult)

    new_material = ensure_material_readability(palette.material.model_copy(update=mat_updates))

    ansi_updates: dict[str, str] = {}
    for idx in range(16):
        key = f"color{idx}"
        role_mult = text_mult if idx in (7, 15) else multiplier
        ansi_updates[key] = scale_saturation(getattr(palette.ansi, key), role_mult)
    ansi_updates["color7"] = ensure_min_contrast(ansi_updates["color7"], new_material.background, 4.5)
    ansi_updates["color15"] = ensure_min_contrast(ansi_updates["color15"], new_material.background, 5.5)

    return palette.model_copy(
        update={
            "material": new_material,
            "ansi": palette.ansi.model_copy(update=ansi_updates),
        }
    )
