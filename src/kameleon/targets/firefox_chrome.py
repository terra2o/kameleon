from __future__ import annotations

import configparser
import os
import re
import shutil
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from kameleon.renderer import TemplateRenderer
from kameleon.schema import (
    Config,
    FirefoxChromeTheme,
    KameleonState,
    Palette,
    ThemeMode,
    atomic_write_text,
)
from kameleon.targets.base import Target, TargetResult

ResolvedFirefoxTheme = Literal["breeze", "oxygen"]

_CSS_START = "/* kameleon:start */"
_CSS_END = "/* kameleon:end */"
_JS_START = "// kameleon:start"
_JS_END = "// kameleon:end"

_CSS_BLOCK_RE = re.compile(
    r"/\* kameleon:start \*/.*?/\* kameleon:end \*/\n?",
    re.DOTALL,
)
_JS_BLOCK_RE = re.compile(
    r"// kameleon:start.*?// kameleon:end\n?",
    re.DOTALL,
)
_LEADING_AT_RULE_RE = re.compile(
    r"^(?:\s*(?:/\*.*?\*/\s*)*@(?:charset|namespace)\s+[^;]+;\s*)+",
    re.DOTALL | re.IGNORECASE,
)

# logical Firefox UI slots mapped to candidate freedesktop icon names
_FIREFOX_ICON_SPECS: dict[str, tuple[str, ...]] = {
    "back": ("go-previous",),
    "forward": ("go-next",),
    "reload": ("view-refresh",),
    "stop": ("process-stop",),
    "home": ("go-home",),
    "newtab": ("tab-new", "list-add"),
    "close": ("window-close",),
    "bookmarks": ("bookmarks",),
    "bookmark-hollow": ("rating-unrated", "bookmark-new", "star-shape"),
    "bookmark-filled": ("rating", "bookmarks", "bookmark-new"),
    "downloads": ("download",),
    "history": ("view-history",),
    "menu": ("application-menu",),
    "sidebar": ("sidebar-expand-left", "view-sidetree", "view-left-new"),
    "extensions": ("plugins",),
    "find": ("edit-find",),
    "open": ("document-open",),
    "save": ("document-save",),
    "folder": ("folder",),
}

_ICON_CSS_RULES: dict[str, str] = {
    "back": (
        '#back-button {{ list-style-image: url("icons/{file}") !important; }}\n'
        '#context-back > .menu-icon {{ content: url("icons/{file}") !important; box-sizing: content-box !important; width: 16px !important; height: 16px !important; }}'
    ),
    "forward": (
        '#forward-button {{ list-style-image: url("icons/{file}") !important; }}\n'
        '#context-forward > .menu-icon {{ content: url("icons/{file}") !important; box-sizing: content-box !important; width: 16px !important; height: 16px !important; }}'
    ),
    "reload": (
        '#reload-button {{ list-style-image: url("icons/{file}") !important; }}\n'
        '#context-reload > .menu-icon {{ content: url("icons/{file}") !important; box-sizing: content-box !important; width: 16px !important; height: 16px !important; }}'
    ),
    "stop": (
        '#stop-button {{ list-style-image: url("icons/{file}") !important; }}\n'
        '#context-stop > .menu-icon {{ content: url("icons/{file}") !important; box-sizing: content-box !important; width: 16px !important; height: 16px !important; }}'
    ),
    "home": '#home-button {{ list-style-image: url("icons/{file}") !important; }}',
    "newtab": '#tabs-newtab-button, #new-tab-button {{ list-style-image: url("icons/{file}") !important; }}',
    "close": '.tab-close-button {{ list-style-image: url("icons/{file}") !important; }}',
    "bookmarks": '#bookmarks-menu-button {{ list-style-image: url("icons/{file}") !important; }}',
    "bookmark-hollow": (
        '#star-button:not([starred]) {{ list-style-image: url("icons/{file}") !important; }}\n'
        '#context-bookmarkpage:not([starred]) > .menu-icon {{ content: url("icons/{file}") !important; box-sizing: content-box !important; width: 16px !important; height: 16px !important; }}'
    ),
    "bookmark-filled": (
        '#star-button[starred] {{ list-style-image: url("icons/{file}") !important; }}\n'
        '#context-bookmarkpage[starred] > .menu-icon {{ content: url("icons/{file}") !important; box-sizing: content-box !important; width: 16px !important; height: 16px !important; }}'
    ),
    "downloads": '#downloads-button {{ list-style-image: url("icons/{file}") !important; }}',
    "history": '#history-panelmenu {{ list-style-image: url("icons/{file}") !important; }}',
    "menu": '#PanelUI-menu-button {{ list-style-image: url("icons/{file}") !important; }}',
    "sidebar": '#sidebar-button {{ list-style-image: url("icons/{file}") !important; }}',
    "extensions": '#unified-extensions-button {{ list-style-image: url("icons/{file}") !important; }}',
    "find": '#find-button {{ list-style-image: url("icons/{file}") !important; }}',
    "open": '#open-file-button {{ list-style-image: url("icons/{file}") !important; }}',
    "save": '#save-page-button {{ list-style-image: url("icons/{file}") !important; }}',
    "folder": '.bookmark-item[container] {{ list-style-image: url("icons/{file}") !important; }}',
}

_COLOR_SCHEME_TEXT_RE = re.compile(
    r"(\.ColorScheme-Text\s*\{[^}]*?color\s*:\s*)([^;}\s]+)",
    re.DOTALL,
)
_COLOR_SCHEME_HIGHLIGHT_RE = re.compile(
    r"(\.ColorScheme-Highlight\s*\{[^}]*?color\s*:\s*)([^;}\s]+)",
    re.DOTALL,
)
_COLOR_SCHEME_NEGATIVE_RE = re.compile(
    r"(\.ColorScheme-NegativeText\s*\{[^}]*?color\s*:\s*)([^;}\s]+)",
    re.DOTALL,
)


def _xdg_icon_dirs() -> list[Path]:
    dirs: list[Path] = []
    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    base_home = Path(xdg_data_home).expanduser() if xdg_data_home else Path.home() / ".local" / "share"
    dirs.append(base_home / "icons")
    raw_dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share")
    for entry in raw_dirs.split(":"):
        cleaned = entry.strip()
        if cleaned:
            icon_dir = Path(cleaned).expanduser() / "icons"
            if icon_dir not in dirs:
                dirs.append(icon_dir)
    return dirs


def _find_theme_icon(
    icon_names: tuple[str, ...],
    variant: ResolvedFirefoxTheme,
    icon_dirs: list[Path],
) -> Path | None:
    if variant == "breeze":
        subdirs = (
            ("breeze", "actions", "16"),
            ("breeze", "actions", "22"),
            ("breeze", "places", "16"),
            ("breeze", "places", "22"),
        )
        exts = (".svg",)
    else:
        subdirs = (
            ("oxygen", "base", "32x32", "actions"),
            ("oxygen", "base", "22x22", "actions"),
            ("oxygen", "base", "16x16", "actions"),
            ("oxygen", "base", "32x32", "places"),
            ("oxygen", "base", "22x22", "places"),
            ("oxygen", "base", "16x16", "places"),
        )
        exts = (".png", ".svg")

    for name in icon_names:
        for base in icon_dirs:
            for parts in subdirs:
                folder = base.joinpath(*parts)
                if not folder.is_dir():
                    continue
                for ext in exts:
                    candidate = folder / f"{name}{ext}"
                    if candidate.is_file():
                        return candidate
    return None


def _recolor_breeze_svg(svg_text: str, text_color: str, accent_color: str, error_color: str) -> str:
    updated = _COLOR_SCHEME_TEXT_RE.sub(rf"\g<1>{text_color}", svg_text)
    updated = _COLOR_SCHEME_HIGHLIGHT_RE.sub(rf"\g<1>{accent_color}", updated)
    updated = _COLOR_SCHEME_NEGATIVE_RE.sub(rf"\g<1>{error_color}", updated)
    if updated == svg_text:
        updated = re.sub(r"#(?:232629|eff0f1|fcfcfc|4d4d4d)\b", text_color, updated, flags=re.IGNORECASE)
    return updated


def sync_firefox_icons(
    icons_dir: Path,
    variant: ResolvedFirefoxTheme,
    palette: Palette,
    icon_dirs: Iterable[Path] | None = None,
) -> dict[str, str]:
    """Copy and tint system Breeze/Oxygen icons into chrome/kameleon/icons and return {slot: filename}."""
    search_dirs = list(icon_dirs) if icon_dirs is not None else _xdg_icon_dirs()
    icons_dir.mkdir(parents=True, exist_ok=True)
    synced: dict[str, str] = {}

    for slot, names in _FIREFOX_ICON_SPECS.items():
        # remove stale icon file from previous variant if extension changed
        for old_ext in (".svg", ".png"):
            old_path = icons_dir / f"{slot}{old_ext}"
            if old_path.exists():
                old_path.unlink()

        src = _find_theme_icon(names, variant, search_dirs)
        if src is None:
            continue

        dest_name = f"{slot}{src.suffix.lower()}"
        dest_path = icons_dir / dest_name
        if src.suffix.lower() == ".svg":
            svg_text = src.read_text(encoding="utf-8", errors="replace")
            if variant == "breeze":
                slot_text_color = (
                    palette.material.primary if slot == "bookmark-filled" else palette.material.on_surface
                )
                svg_text = _recolor_breeze_svg(
                    svg_text,
                    text_color=slot_text_color,
                    accent_color=palette.material.primary,
                    error_color=palette.material.error,
                )
            atomic_write_text(dest_path, svg_text)
        else:
            shutil.copy2(src, dest_path)

        synced[slot] = dest_name

    return synced


def _render_icons_css(synced_icons: dict[str, str], variant: ResolvedFirefoxTheme) -> str:
    lines = [f"/* kameleon {variant} icons for Firefox */", ""]
    if not synced_icons:
        lines.append("/* no local system icons found; using Firefox defaults */")
        return "\n".join(lines) + "\n"

    for slot, filename in synced_icons.items():
        rule = _ICON_CSS_RULES.get(slot)
        if rule:
            lines.append(rule.format(file=filename))

    lines.append("")
    lines.append(".toolbarbutton-1 > .toolbarbutton-icon,")
    lines.append(".toolbarbutton-1 > .toolbarbutton-badge-stack > .toolbarbutton-icon {")
    lines.append("  object-fit: contain;")
    lines.append("}")
    return "\n".join(lines) + "\n"


def _xdg_config_dir() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return Path(xdg).expanduser() if xdg else Path.home() / ".config"


def _read_kde_widget_style(kdeglobals_path: Path | None = None) -> str | None:
    path = kdeglobals_path or (_xdg_config_dir() / "kdeglobals")
    if not path.is_file():
        return None
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str
    try:
        parser.read(path, encoding="utf-8")
    except Exception:
        return None
    if parser.has_option("KDE", "widgetStyle"):
        val = parser.get("KDE", "widgetStyle").strip()
        return val or None
    return None


def resolve_firefox_chrome_theme(
    theme: FirefoxChromeTheme,
    mode: ThemeMode,
    config: Config | None = None,
    kdeglobals_path: Path | None = None,
) -> ResolvedFirefoxTheme:
    """Resolve auto/breeze/oxygen to a concrete Firefox chrome variant."""
    if theme in ("breeze", "oxygen"):
        return theme

    style_name: str | None = None
    if config is not None and config.enable_style_switcher:
        raw_style = config.dark_application_style if mode == "dark" else config.light_application_style
        if raw_style and raw_style.strip():
            style_name = raw_style.strip()
    if not style_name:
        style_name = _read_kde_widget_style(kdeglobals_path=kdeglobals_path)

    if style_name and style_name.strip().lower().startswith("oxygen"):
        return "oxygen"
    return "breeze"


def _default_firefox_roots() -> list[Path]:
    home = Path.home()
    return [
        home / ".mozilla" / "firefox",
        _xdg_config_dir() / "mozilla" / "firefox",
        home / ".var" / "app" / "org.mozilla.firefox" / ".mozilla" / "firefox",
        home / ".var" / "app" / "org.mozilla.firefox" / "config" / "mozilla" / "firefox",
    ]


def _resolve_profile_path(root: Path, raw_path: str, is_relative: bool) -> Path:
    candidate = Path(raw_path).expanduser()
    if is_relative and not candidate.is_absolute():
        return root / candidate
    return candidate


def _profiles_from_ini(root: Path) -> list[Path]:
    ini_path = root / "profiles.ini"
    if not ini_path.is_file():
        return []

    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str
    try:
        parser.read(ini_path, encoding="utf-8")
    except Exception:
        return []

    found: list[Path] = []
    # prefer [Install*] Default entries because modern Firefox tracks per-install defaults there
    for section in parser.sections():
        if section.startswith("Install") and parser.has_option(section, "Default"):
            raw = parser.get(section, "Default").strip()
            if raw:
                path = _resolve_profile_path(root, raw, is_relative=True)
                if path.is_dir():
                    found.append(path)

    if found:
        return found

    profile_sections = [s for s in parser.sections() if s.startswith("Profile")]
    for section in profile_sections:
        if parser.get(section, "Default", fallback="0").strip() == "1":
            raw = parser.get(section, "Path", fallback="").strip()
            is_rel = parser.get(section, "IsRelative", fallback="1").strip() != "0"
            if raw:
                path = _resolve_profile_path(root, raw, is_relative=is_rel)
                if path.is_dir():
                    found.append(path)

    if found:
        return found

    if len(profile_sections) == 1:
        section = profile_sections[0]
        raw = parser.get(section, "Path", fallback="").strip()
        is_rel = parser.get(section, "IsRelative", fallback="1").strip() != "0"
        if raw:
            path = _resolve_profile_path(root, raw, is_relative=is_rel)
            if path.is_dir():
                found.append(path)

    return found


def discover_firefox_profiles(
    override_dir: Path | None = None,
    search_roots: Iterable[Path] | None = None,
) -> list[Path]:
    """Return active Firefox profile directories (explicit override or profiles.ini discovery)."""
    if override_dir is not None:
        return [override_dir.expanduser()]

    roots = list(search_roots) if search_roots is not None else _default_firefox_roots()
    profiles: list[Path] = []
    seen: set[Path] = set()
    for root in roots:
        if not root.is_dir():
            continue
        for profile in _profiles_from_ini(root):
            resolved = profile.resolve()
            if resolved not in seen:
                seen.add(resolved)
                profiles.append(profile)
    return profiles


def _upsert_css_import_block(existing: str, block: str) -> str:
    clean_block = block.rstrip() + "\n"
    if _CSS_BLOCK_RE.search(existing):
        updated = _CSS_BLOCK_RE.sub(lambda _: clean_block, existing, count=1)
        return updated.rstrip() + "\n"

    if not existing.strip():
        return clean_block

    # @import rules must appear before regular CSS rules (only after @charset/@namespace)
    match = _LEADING_AT_RULE_RE.match(existing)
    if match:
        prefix = existing[: match.end()].rstrip() + "\n\n"
        rest = existing[match.end() :].lstrip("\n")
        return f"{prefix}{clean_block}\n{rest}".rstrip() + "\n"

    return f"{clean_block}\n{existing.lstrip()}".rstrip() + "\n"


def _upsert_user_js_block(existing: str, block: str) -> str:
    clean_block = block.rstrip() + "\n"
    if _JS_BLOCK_RE.search(existing):
        updated = _JS_BLOCK_RE.sub(lambda _: clean_block, existing, count=1)
        return updated.rstrip() + "\n"

    if not existing.strip():
        return clean_block

    return f"{existing.rstrip()}\n\n{clean_block}"


class FirefoxChromeTarget(Target):
    name = "firefox-chrome"

    def __init__(
        self,
        theme: FirefoxChromeTheme = "auto",
        profile_dir: Path | None = None,
        config: Config | None = None,
        search_roots: Iterable[Path] | None = None,
        kdeglobals_path: Path | None = None,
        icon_dirs: Iterable[Path] | None = None,
    ) -> None:
        self.theme: FirefoxChromeTheme = theme
        self.profile_dir = profile_dir
        self.config = config
        self.search_roots = list(search_roots) if search_roots is not None else None
        self.kdeglobals_path = kdeglobals_path
        self.icon_dirs = list(icon_dirs) if icon_dirs is not None else None

    def apply(
        self,
        palette: Palette,
        renderer: TemplateRenderer,
        state: KameleonState,
    ) -> TargetResult:
        profiles = discover_firefox_profiles(
            override_dir=self.profile_dir,
            search_roots=self.search_roots,
        )
        if not profiles:
            return TargetResult(
                name=self.name,
                applied=False,
                message="no Firefox profile found",
                warnings=[
                    "no Firefox profile found in ~/.mozilla/firefox, ~/.config/mozilla/firefox, or Flatpak; "
                    "launch Firefox once or set firefox_profile_dir in config.json"
                ],
            )

        variant = resolve_firefox_chrome_theme(
            self.theme,
            palette.mode,
            config=self.config,
            kdeglobals_path=self.kdeglobals_path,
        )

        colors_css = renderer.render("firefox-colors.css.j2", palette, variant=variant)
        chrome_css = renderer.render(f"firefox-{variant}.css.j2", palette, variant=variant)
        content_css = renderer.render("firefox-content.css.j2", palette, variant=variant)

        chrome_import = (
            f"{_CSS_START}\n"
            '@import "kameleon/colors.css";\n'
            '@import "kameleon/chrome.css";\n'
            '@import "kameleon/icons.css";\n'
            f"{_CSS_END}\n"
        )
        content_import = (
            f"{_CSS_START}\n"
            '@import "kameleon/colors.css";\n'
            '@import "kameleon/content.css";\n'
            f"{_CSS_END}\n"
        )
        user_js_block = (
            f"{_JS_START}\n"
            'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);\n'
            'user_pref("widget.gtk.native-context-menus", false);\n'
            f"{_JS_END}\n"
        )

        for profile in profiles:
            kameleon_dir = profile / "chrome" / "kameleon"
            atomic_write_text(kameleon_dir / "colors.css", colors_css)
            atomic_write_text(kameleon_dir / "chrome.css", chrome_css)
            atomic_write_text(kameleon_dir / "content.css", content_css)
            synced_icons = sync_firefox_icons(
                kameleon_dir / "icons",
                variant=variant,
                palette=palette,
                icon_dirs=self.icon_dirs,
            )
            atomic_write_text(kameleon_dir / "icons.css", _render_icons_css(synced_icons, variant))

            user_chrome = profile / "chrome" / "userChrome.css"
            existing_chrome = user_chrome.read_text(encoding="utf-8") if user_chrome.is_file() else ""
            atomic_write_text(user_chrome, _upsert_css_import_block(existing_chrome, chrome_import))

            user_content = profile / "chrome" / "userContent.css"
            existing_content = user_content.read_text(encoding="utf-8") if user_content.is_file() else ""
            atomic_write_text(user_content, _upsert_css_import_block(existing_content, content_import))

            user_js = profile / "user.js"
            existing_js = user_js.read_text(encoding="utf-8") if user_js.is_file() else ""
            atomic_write_text(user_js, _upsert_user_js_block(existing_js, user_js_block))

        suffix = "profile" if len(profiles) == 1 else "profiles"
        return TargetResult(
            name=self.name,
            applied=True,
            message=f"wrote {variant} Firefox chrome to {len(profiles)} {suffix} (restart Firefox to apply)",
        )
