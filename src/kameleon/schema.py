from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field

ThemeMode = Literal["dark", "light"]
SourceType = Literal["preset", "wallpaper"]
Slot = Literal["A", "B"]
FirefoxChromeTheme = Literal["auto", "breeze", "oxygen"]

MATUGEN_SCHEMES: tuple[str, ...] = (
    "scheme-tonal-spot",
    "scheme-vibrant",
    "scheme-expressive",
    "scheme-fidelity",
    "scheme-content",
    "scheme-fruit-salad",
    "scheme-monochrome",
    "scheme-neutral",
    "scheme-rainbow",
)

_HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})$")


def normalize_hex(value: str) -> str:
    match = _HEX_RE.match(value.strip())
    if not match:
        raise ValueError(f"invalid hex color: {value!r}")
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(ch * 2 for ch in digits)
    return f"#{digits.lower()}"


HexColor = Annotated[str, AfterValidator(normalize_hex)]


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    cleaned = normalize_hex(value).lstrip("#")
    return (
        int(cleaned[0:2], 16),
        int(cleaned[2:4], 16),
        int(cleaned[4:6], 16),
    )


def hex_to_rgb_str(value: str) -> str:
    r, g, b = hex_to_rgb(value)
    return f"{r},{g},{b}"


def hex_to_rgba_str(value: str, alpha: float = 1.0) -> str:
    r, g, b = hex_to_rgb(value)
    return f"rgba({r}, {g}, {b}, {alpha:.2f})"


def blend_hex(hex_a: str, hex_b: str, weight_b: float) -> str:
    """Linearly interpolate two hex colors with weight_b in [0.0, 1.0]."""
    w = max(0.0, min(1.0, weight_b))
    ra, ga, ba = hex_to_rgb(hex_a)
    rb, gb, bb = hex_to_rgb(hex_b)
    r = round(ra * (1.0 - w) + rb * w)
    g = round(ga * (1.0 - w) + gb * w)
    b = round(ba * (1.0 - w) + bb * w)
    return f"#{max(0, min(255, r)):02x}{max(0, min(255, g)):02x}{max(0, min(255, b)):02x}"


class MaterialColors(BaseModel):
    background: HexColor
    on_background: HexColor
    surface: HexColor
    surface_dim: HexColor
    surface_bright: HexColor
    surface_container_lowest: HexColor
    surface_container_low: HexColor
    surface_container: HexColor
    surface_container_high: HexColor
    surface_container_highest: HexColor
    surface_variant: HexColor
    on_surface: HexColor
    on_surface_variant: HexColor

    primary: HexColor
    on_primary: HexColor
    primary_container: HexColor
    on_primary_container: HexColor

    secondary: HexColor
    on_secondary: HexColor
    secondary_container: HexColor
    on_secondary_container: HexColor

    tertiary: HexColor
    on_tertiary: HexColor
    tertiary_container: HexColor
    on_tertiary_container: HexColor

    outline: HexColor
    outline_variant: HexColor

    error: HexColor
    on_error: HexColor
    error_container: HexColor
    on_error_container: HexColor

    inverse_surface: HexColor
    inverse_on_surface: HexColor
    inverse_primary: HexColor

    shadow: HexColor = "#000000"
    scrim: HexColor = "#000000"


class AnsiColors(BaseModel):
    color0: HexColor
    color1: HexColor
    color2: HexColor
    color3: HexColor
    color4: HexColor
    color5: HexColor
    color6: HexColor
    color7: HexColor
    color8: HexColor
    color9: HexColor
    color10: HexColor
    color11: HexColor
    color12: HexColor
    color13: HexColor
    color14: HexColor
    color15: HexColor

    def as_dict(self) -> dict[str, str]:
        return {f"color{i}": getattr(self, f"color{i}") for i in range(16)}


class Palette(BaseModel):
    name: str
    mode: ThemeMode
    source: SourceType
    wallpaper: str | None = None
    material: MaterialColors
    ansi: AnsiColors


class KameleonState(BaseModel):
    source: SourceType = "preset"
    preset: str | None = None
    wallpaper: str | None = None
    mode: ThemeMode = "dark"
    active_slot: Slot = "A"
    auto_wallpaper: bool = False

    def next_slot(self) -> Slot:
        return "B" if self.active_slot == "A" else "A"

    @property
    def active_scheme_name(self) -> str:
        return f"Kameleon_{self.active_slot}"


class Config(BaseModel):
    matugen_scheme: str = "scheme-tonal-spot"
    matugen_source_color_index: int = Field(default=0, ge=0, le=4)
    more_contrast: bool = False
    dark_color_multiplier: float = Field(default=1.0, ge=0.0, le=2.0)
    light_color_multiplier: float = Field(default=1.0, ge=0.0, le=2.0)
    debounce_ms: int = Field(default=300, ge=50, le=5000)
    enable_plasma: bool = True
    enable_flatpak_kde: bool = True
    enable_gtk4: bool = True
    enable_pywalfox: bool = True
    enable_firefox_chrome: bool = False
    firefox_chrome_theme: FirefoxChromeTheme = "auto"
    enable_emacs: bool = True
    enable_vesktop: bool = True
    enable_fluxer: bool = True
    enable_ghostty: bool = True
    enable_konsole: bool = True
    enable_kwi: bool = True
    enable_kate: bool = True
    enable_godot: bool = True
    enable_aseprite: bool = True
    enable_wallpaper_switcher: bool = True
    dark_wallpaper: str | None = None
    light_wallpaper: str | None = None
    enable_style_switcher: bool = True
    dark_application_style: str | None = None
    light_application_style: str | None = None
    dark_plasma_style: str | None = None
    light_plasma_style: str | None = None
    dark_cursor_theme: str | None = None
    light_cursor_theme: str | None = None
    dark_icon_theme: str | None = None
    light_icon_theme: str | None = None
    dark_splash_screen: str | None = None
    light_splash_screen: str | None = None
    emacs_theme_path: str | None = None
    vesktop_theme_path: str | None = None
    fluxer_theme_path: str | None = None
    ghostty_theme_path: str | None = None
    konsole_scheme_path: str | None = None
    kwi_scheme_path: str | None = None
    kate_theme_path: str | None = None
    godot_config_dir: str | None = None
    aseprite_theme_dir: str | None = None
    aseprite_base_theme_dir: str | None = None
    firefox_profile_dir: str | None = None
    templates_dir: str | None = None


def get_config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "kameleon"


def get_state_path() -> Path:
    return get_config_dir() / "state.json"


def get_config_path() -> Path:
    return get_config_dir() / "config.json"


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def load_state(path: Path | None = None) -> KameleonState:
    target = path or get_state_path()
    if not target.exists():
        return KameleonState()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return KameleonState.model_validate(data)
    except Exception:
        return KameleonState()


def save_state(state: KameleonState, path: Path | None = None) -> None:
    target = path or get_state_path()
    atomic_write_text(target, state.model_dump_json(indent=2) + "\n")


def load_config(path: Path | None = None) -> Config:
    target = path or get_config_path()
    if not target.exists():
        return Config()
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        return Config.model_validate(data)
    except Exception:
        return Config()


def save_config(config: Config, path: Path | None = None) -> None:
    target = path or get_config_path()
    atomic_write_text(target, config.model_dump_json(indent=2) + "\n")
