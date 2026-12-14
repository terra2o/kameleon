from __future__ import annotations

import os
import re
import shutil
import struct
import tempfile
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

from kameleon.renderer import TemplateRenderer
from kameleon.schema import (
    KameleonState,
    Palette,
    atomic_write_text,
    blend_hex,
    hex_to_rgb,
)
from kameleon.targets.base import Target, TargetResult

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_COLOR_TAG_RE = re.compile(
    r'(<color\s+id="([^"]+)"\s+value=")([^"]+)("(?:\s*/)?\s*>)'
)
_THEME_NAME_RE = re.compile(r'(<theme\b[^>]*\bname=")([^"]*)(")')


def resolve_aseprite_theme_dir(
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

    return config_root / "aseprite" / "extensions" / "kameleon"


def find_aseprite_base_theme_dir(
    override: Path | None = None,
    *,
    home: Path | None = None,
) -> Path | None:
    if override is not None:
        candidate = override.expanduser()
        if (candidate / "sheet.png").is_file():
            return candidate
        return None

    base_home = home or Path.home()
    candidates: list[Path] = [
        base_home / ".local" / "bin" / "aseprite" / "data" / "extensions" / "aseprite-theme",
        base_home / ".local" / "share" / "aseprite" / "data" / "extensions" / "aseprite-theme",
        base_home
        / ".local"
        / "share"
        / "Steam"
        / "steamapps"
        / "common"
        / "Aseprite"
        / "data"
        / "extensions"
        / "aseprite-theme",
        base_home
        / ".var"
        / "app"
        / "com.valvesoftware.Steam"
        / ".local"
        / "share"
        / "Steam"
        / "steamapps"
        / "common"
        / "Aseprite"
        / "data"
        / "extensions"
        / "aseprite-theme",
        Path("/opt/aseprite/data/extensions/aseprite-theme"),
        Path("/usr/share/aseprite/data/extensions/aseprite-theme"),
        Path("/usr/local/share/aseprite/data/extensions/aseprite-theme"),
    ]

    which_bin = shutil.which("aseprite")
    if which_bin:
        exe_dir = Path(which_bin).resolve().parent
        candidates.insert(0, exe_dir / "data" / "extensions" / "aseprite-theme")

    for candidate in candidates:
        if (candidate / "sheet.png").is_file():
            return candidate
    return None


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def build_aseprite_color_map(palette: Palette) -> dict[tuple[int, int, int], tuple[int, int, int]]:
    """Map default aseprite-theme (light and dark) RGB tones to the active kameleon palette."""
    m = palette.material
    a = palette.ansi

    return {
        # shared outlines / pure white
        hex_to_rgb("#000000"): hex_to_rgb(m.outline if palette.mode == "light" else m.shadow),
        hex_to_rgb("#ffffff"): hex_to_rgb(
            m.surface_container_lowest if palette.mode == "light" else m.on_surface
        ),
        # light aseprite-theme sheet.png tones
        hex_to_rgb("#655561"): hex_to_rgb(m.surface_dim),
        hex_to_rgb("#645460"): hex_to_rgb(m.surface_dim),
        hex_to_rgb("#7c919d"): hex_to_rgb(m.primary),
        hex_to_rgb("#7d929e"): hex_to_rgb(m.primary),
        hex_to_rgb("#99b3c2"): hex_to_rgb(m.tertiary),
        hex_to_rgb("#adcade"): hex_to_rgb(m.primary_container),
        hex_to_rgb("#c6c6c6"): hex_to_rgb(m.surface_container),
        hex_to_rgb("#d2cabd"): hex_to_rgb(m.surface),
        hex_to_rgb("#d9d9d9"): hex_to_rgb(m.surface_container_high),
        hex_to_rgb("#7c7c7c"): hex_to_rgb(m.on_surface_variant),
        hex_to_rgb("#7d7d7d"): hex_to_rgb(m.on_surface_variant),
        hex_to_rgb("#808080"): hex_to_rgb(m.outline),
        hex_to_rgb("#4b575e"): hex_to_rgb(m.secondary_container),
        hex_to_rgb("#536069"): hex_to_rgb(m.secondary_container),
        hex_to_rgb("#786050"): hex_to_rgb(m.outline_variant),
        hex_to_rgb("#958174"): hex_to_rgb(m.on_surface_variant),
        hex_to_rgb("#ffff7d"): hex_to_rgb(a.color3),
        hex_to_rgb("#5c0421"): hex_to_rgb(m.error),
        # dark aseprite-theme sheet.png tones
        hex_to_rgb("#101114"): hex_to_rgb(m.surface_container_lowest),
        hex_to_rgb("#202125"): hex_to_rgb(m.background),
        hex_to_rgb("#292b30"): hex_to_rgb(m.surface),
        hex_to_rgb("#2f3136"): hex_to_rgb(m.surface_container_low),
        hex_to_rgb("#333333"): hex_to_rgb(m.surface_container),
        hex_to_rgb("#41444a"): hex_to_rgb(m.surface_container_high),
        hex_to_rgb("#575b61"): hex_to_rgb(m.outline_variant),
        hex_to_rgb("#575757"): hex_to_rgb(m.outline),
        hex_to_rgb("#c0c0c0"): hex_to_rgb(m.on_surface_variant),
        hex_to_rgb("#d7dbdf"): hex_to_rgb(blend_hex(m.on_surface_variant, m.on_surface, 0.6)),
        hex_to_rgb("#4069c2"): hex_to_rgb(m.primary_container),
        hex_to_rgb("#6e9adb"): hex_to_rgb(m.primary),
        hex_to_rgb("#52636a"): hex_to_rgb(m.secondary_container),
        hex_to_rgb("#826d61"): hex_to_rgb(m.outline_variant),
        hex_to_rgb("#9aaa9e"): hex_to_rgb(m.secondary),
    }


def _nearest_color(
    rgb: tuple[int, int, int],
    color_map: dict[tuple[int, int, int], tuple[int, int, int]],
    max_dist_sq: int = 2304,
) -> tuple[int, int, int]:
    if rgb in color_map:
        return color_map[rgb]

    best_rgb = rgb
    best_dist = max_dist_sq + 1
    r0, g0, b0 = rgb
    for src, dst in color_map.items():
        dr = r0 - src[0]
        dg = g0 - src[1]
        db = b0 - src[2]
        dist = dr * dr + dg * dg + db * db
        if dist < best_dist:
            best_dist = dist
            best_rgb = dst
    return best_rgb


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _unfilter_scanlines(raw: bytes, width: int, height: int, bpp: int) -> bytearray:
    stride = width * bpp
    expected = height * (1 + stride)
    if len(raw) != expected:
        raise ValueError(f"unexpected PNG scanline buffer size: {len(raw)} != {expected}")

    out = bytearray(height * stride)
    for y in range(height):
        src_row = y * (1 + stride)
        ftype = raw[src_row]
        row_in = raw[src_row + 1 : src_row + 1 + stride]
        dst_row = y * stride

        for x in range(stride):
            val = row_in[x]
            left = out[dst_row + x - bpp] if x >= bpp else 0
            up = out[dst_row - stride + x] if y > 0 else 0
            up_left = out[dst_row - stride + x - bpp] if (y > 0 and x >= bpp) else 0

            if ftype == 0:
                recon = val
            elif ftype == 1:
                recon = (val + left) & 0xFF
            elif ftype == 2:
                recon = (val + up) & 0xFF
            elif ftype == 3:
                recon = (val + ((left + up) >> 1)) & 0xFF
            elif ftype == 4:
                recon = (val + _paeth(left, up, up_left)) & 0xFF
            else:
                raise ValueError(f"unsupported PNG filter type: {ftype}")
            out[dst_row + x] = recon
    return out


def _pack_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def recolor_png_bytes(
    png_bytes: bytes,
    color_map: dict[tuple[int, int, int], tuple[int, int, int]],
) -> bytes:
    """Recolor an indexed (PLTE) or 8-bit RGB/RGBA PNG without external dependencies."""
    if not png_bytes.startswith(_PNG_SIGNATURE):
        raise ValueError("not a valid PNG file")

    pos = len(_PNG_SIGNATURE)
    chunks: list[tuple[bytes, bytes]] = []
    width = height = bit_depth = color_type = interlace = 0

    while pos < len(png_bytes):
        length = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
        ctype = png_bytes[pos + 4 : pos + 8]
        cdata = png_bytes[pos + 8 : pos + 8 + length]
        pos += 12 + length
        chunks.append((ctype, cdata))
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(
                ">IIBBBBB", cdata
            )

    if color_type == 3:
        rebuilt = [_PNG_SIGNATURE]
        for ctype, cdata in chunks:
            if ctype == b"PLTE":
                new_plte = bytearray()
                for i in range(0, len(cdata), 3):
                    rgb = (cdata[i], cdata[i + 1], cdata[i + 2])
                    new_plte.extend(_nearest_color(rgb, color_map))
                rebuilt.append(_pack_chunk(ctype, bytes(new_plte)))
            else:
                rebuilt.append(_pack_chunk(ctype, cdata))
        return b"".join(rebuilt)

    if color_type not in (2, 6) or bit_depth != 8 or interlace != 0:
        return png_bytes

    bpp = 3 if color_type == 2 else 4
    idat_data = b"".join(cdata for ctype, cdata in chunks if ctype == b"IDAT")
    pixels = _unfilter_scanlines(zlib.decompress(idat_data), width, height, bpp)

    for idx in range(0, len(pixels), bpp):
        rgb = (pixels[idx], pixels[idx + 1], pixels[idx + 2])
        nr, ng, nb = _nearest_color(rgb, color_map)
        pixels[idx] = nr
        pixels[idx + 1] = ng
        pixels[idx + 2] = nb

    stride = width * bpp
    filtered = bytearray()
    for y in range(height):
        filtered.append(0)
        start = y * stride
        filtered.extend(pixels[start : start + stride])

    new_idat = zlib.compress(bytes(filtered), level=6)
    rebuilt = [_PNG_SIGNATURE]
    wrote_idat = False
    for ctype, cdata in chunks:
        if ctype == b"IDAT":
            if not wrote_idat:
                rebuilt.append(_pack_chunk(b"IDAT", new_idat))
                wrote_idat = True
        else:
            rebuilt.append(_pack_chunk(ctype, cdata))
    return b"".join(rebuilt)


def _extract_rendered_colors(rendered_xml: str) -> dict[str, str]:
    root = ET.fromstring(rendered_xml)
    return {
        el.attrib["id"]: el.attrib["value"]
        for el in root.findall("./colors/color")
        if "id" in el.attrib and "value" in el.attrib
    }


def _patch_base_theme_xml(base_xml: str, colors: dict[str, str]) -> str:
    patched = _THEME_NAME_RE.sub(r"\1kameleon\3", base_xml, count=1)

    def _replace_color(match: re.Match[str]) -> str:
        cid = match.group(2)
        if cid in colors:
            return f"{match.group(1)}{colors[cid]}{match.group(4)}"
        return match.group(0)

    return _COLOR_TAG_RE.sub(_replace_color, patched)


class AsepriteTarget(Target):
    name = "aseprite"

    def __init__(
        self,
        theme_dir: Path | None = None,
        base_theme_dir: Path | None = None,
    ) -> None:
        self.theme_dir = resolve_aseprite_theme_dir(theme_dir)
        self.base_theme_dir = find_aseprite_base_theme_dir(base_theme_dir)

    def _select_variant_dir(self, palette: Palette) -> Path | None:
        if self.base_theme_dir is None:
            return None
        dark_dir = self.base_theme_dir / "dark"
        if palette.mode == "dark" and (dark_dir / "sheet.png").is_file():
            return dark_dir
        return self.base_theme_dir

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        pkg_json = renderer.render("aseprite.package.json.j2", palette)
        rendered_xml = renderer.render("aseprite.theme.xml.j2", palette)

        atomic_write_text(self.theme_dir / "package.json", pkg_json)

        variant_dir = self._select_variant_dir(palette)
        base_xml_path = variant_dir / "theme.xml" if variant_dir is not None else None
        if base_xml_path is not None and base_xml_path.is_file():
            colors = _extract_rendered_colors(rendered_xml)
            final_xml = _patch_base_theme_xml(
                base_xml_path.read_text(encoding="utf-8"),
                colors,
            )
            atomic_write_text(self.theme_dir / "theme.xml", final_xml)
        else:
            atomic_write_text(self.theme_dir / "theme.xml", rendered_xml)

        warnings: list[str] = []
        if variant_dir is not None:
            sheet_src = variant_dir / "sheet.png"
            data_src = variant_dir / "sheet.aseprite-data"
            try:
                recolored = recolor_png_bytes(
                    sheet_src.read_bytes(),
                    build_aseprite_color_map(palette),
                )
                _atomic_write_bytes(self.theme_dir / "sheet.png", recolored)
                if data_src.is_file():
                    _atomic_write_bytes(
                        self.theme_dir / "sheet.aseprite-data",
                        data_src.read_bytes(),
                    )
                suffix = "with recolored sheet.png"
            except Exception as exc:
                warnings.append(f"failed to recolor base sheet.png: {exc}")
                suffix = "without sheet.png"
        else:
            warnings.append(
                "aseprite base theme not found; wrote package.json and theme.xml only "
                "(set aseprite_base_theme_dir to enable sheet.png recoloring)"
            )
            suffix = "without sheet.png"

        return TargetResult(
            name=self.name,
            applied=True,
            message=f"wrote {self.theme_dir} {suffix} (mode={palette.mode})",
            warnings=warnings,
        )
