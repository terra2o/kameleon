from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import ChoiceLoader, Environment, FileSystemLoader

from kameleon.schema import (
    Palette,
    blend_hex,
    get_config_dir,
    hex_to_rgb_str,
    hex_to_rgba_str,
)

BUILTIN_TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def _strip_hash(value: str) -> str:
    return value.lstrip("#")


class TemplateRenderer:
    def __init__(self, custom_templates_dir: Path | None = None) -> None:
        loaders: list[FileSystemLoader] = []
        user_dir = custom_templates_dir or (get_config_dir() / "templates")
        if user_dir.is_dir():
            loaders.append(FileSystemLoader(str(user_dir)))
        loaders.append(FileSystemLoader(str(BUILTIN_TEMPLATES_DIR)))

        self.env = Environment(
            loader=ChoiceLoader(loaders),
            autoescape=False,
            keep_trailing_newline=True,
        )
        self.env.filters["rgb"] = hex_to_rgb_str
        self.env.filters["rgba"] = hex_to_rgba_str
        self.env.filters["strip_hash"] = _strip_hash
        self.env.filters["blend"] = blend_hex

    def render(self, template_name: str, palette: Palette, **extra: Any) -> str:
        template = self.env.get_template(template_name)
        context: dict[str, Any] = {
            "palette": palette,
            "m": palette.material,
            "ansi": palette.ansi,
            "mode": palette.mode,
            **extra,
        }
        return template.render(**context)
