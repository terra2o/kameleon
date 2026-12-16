# Configuration & Customization

`kameleon` stores its configuration and state under `$XDG_CONFIG_HOME/kameleon/` (default: `~/.config/kameleon/`):

```text
~/.config/kameleon/
├── config.json      # optional user configuration
├── state.json       # managed automatically by kameleon
├── presets/         # optional custom JSON presets (*.json)
└── templates/       # optional Jinja2 template overrides (*.j2)
```

---

## `config.json` Reference

All fields are optional; missing fields fall back to their defaults. If `config.json` does not exist, defaults are used.

| Key | Type | Default | Description |
| --- | --- | --- | --- |
| `matugen_scheme` | `string` | `"scheme-tonal-spot"` | Scheme type passed to `matugen --type` (e.g. `scheme-tonal-spot`, `scheme-vibrant`, `scheme-expressive`, `scheme-fidelity`). |
| `matugen_source_color_index` | `int` (`0`–`4`) | `0` | Source color index passed to `matugen --source-color-index` when multiple seed colors are detected. |
| `more_contrast` | `bool` | `false` | Slightly increase color contrast for built-in presets and matugen palettes so surfaces, borders, and text are easier to differentiate. |
| `dark_color_multiplier` | `float` (`0.0`–`2.0`) | `1.0` | Color saturation multiplier applied in dark mode (`0.8` is less colorful, `1.2` is more colorful). Text roles are dampened to keep contrast readable. |
| `light_color_multiplier` | `float` (`0.0`–`2.0`) | `1.0` | Color saturation multiplier applied in light mode (`0.8` is less colorful, `1.2` is more colorful). Text roles are dampened to keep contrast readable. |
| `debounce_ms` | `int` (`50`–`5000`) | `300` | Debounce interval (in milliseconds) before the daemon reacts to `appletsrc` changes. |
| `enable_plasma` | `bool` | `true` | Enable the KDE Plasma 6 target. |
| `enable_flatpak_kde` | `bool` | `true` | Sync `kdeglobals` and broadcast reload signals for Flatpak KDE/Qt apps. |
| `enable_gtk4` | `bool` | `true` | Enable the GTK4 target and `gsettings` color-scheme sync. |
| `enable_pywalfox` | `bool` | `true` | Enable the Firefox (`pywalfox`) target. |
| `enable_firefox_chrome` | `bool` | `false` | Enable the Firefox `userChrome.css` / `userContent.css` target (Breeze & Oxygen themes). |
| `firefox_chrome_theme` | `string` | `"auto"` | Firefox chrome style: `"auto"` (follows KDE `widgetStyle`), `"breeze"`, or `"oxygen"`. |
| `enable_emacs` | `bool` | `true` | Enable the Emacs / Doom Emacs target. |
| `enable_vesktop` | `bool` | `true` | Enable the Vesktop target. |
| `enable_fluxer` | `bool` | `true` | Enable the Fluxer target. |
| `enable_ghostty` | `bool` | `true` | Enable the Ghostty target. |
| `enable_konsole` | `bool` | `true` | Enable the Konsole target. |
| `enable_kwi` | `bool` | `true` | Enable the Kwi terminal target. |
| `enable_kate` | `bool` | `true` | Enable the Kate / KSyntaxHighlighting target. |
| `enable_godot` | `bool` | `true` | Enable the Godot Editor target (`.tet` theme and `editor_settings-4*.tres` UI colors). |
| `enable_aseprite` | `bool` | `true` | Enable the Aseprite theme extension target (`package.json`, `theme.xml`, and recolored `sheet.png`). |
| `enable_wallpaper_switcher` | `bool` | `true` | Automatically switch the KDE Plasma desktop wallpaper when toggling between light and dark mode. |
| `dark_wallpaper` | `string \| null` | `null` | Wallpaper image path applied when switching to dark mode. |
| `light_wallpaper` | `string \| null` | `null` | Wallpaper image path applied when switching to light mode. |
| `enable_style_switcher` | `bool` | `true` | Automatically switch KDE styles (application, Plasma, cursor, icons, splash) when toggling between light and dark mode. Disable to keep whatever is already set in System Settings. |
| `dark_application_style` | `string \| null` | `null` | Qt application widget style applied in dark mode (e.g. `Breeze`, `Klassy`, `kvantum`). |
| `light_application_style` | `string \| null` | `null` | Qt application widget style applied in light mode. |
| `dark_plasma_style` | `string \| null` | `null` | Plasma desktoptheme ID applied in dark mode (e.g. `breeze-dark`, `klassy-dark`). |
| `light_plasma_style` | `string \| null` | `null` | Plasma desktoptheme ID applied in light mode. |
| `dark_cursor_theme` | `string \| null` | `null` | Cursor theme applied in dark mode. |
| `light_cursor_theme` | `string \| null` | `null` | Cursor theme applied in light mode. |
| `dark_icon_theme` | `string \| null` | `null` | Icon theme applied in dark mode. |
| `light_icon_theme` | `string \| null` | `null` | Icon theme applied in light mode. |
| `dark_splash_screen` | `string \| null` | `null` | Splash screen theme ID applied in dark mode (or `None`). |
| `light_splash_screen` | `string \| null` | `null` | Splash screen theme ID applied in light mode (or `None`). |
| `emacs_theme_path` | `string \| null` | `null` | Custom output path for `kameleon-theme.el`. |
| `vesktop_theme_path` | `string \| null` | `null` | Custom output path for `kameleon.theme.css`. |
| `fluxer_theme_path` | `string \| null` | `null` | Custom output path for Fluxer's `kameleon.css`. |
| `ghostty_theme_path` | `string \| null` | `null` | Custom output path for Ghostty's theme file. |
| `konsole_scheme_path` | `string \| null` | `null` | Custom output path for Konsole's `.colorscheme` file. |
| `kwi_scheme_path` | `string \| null` | `null` | Custom output path for Kwi's `.colorscheme` file. |
| `kate_theme_path` | `string \| null` | `null` | Custom output path for Kate's `.theme` file. |
| `godot_config_dir` | `string \| null` | `null` | Custom Godot config directory (defaults to `~/.config/godot` or Flatpak path). |
| `aseprite_theme_dir` | `string \| null` | `null` | Custom output directory for Aseprite's `kameleon` theme extension. |
| `aseprite_base_theme_dir` | `string \| null` | `null` | Custom path to Aseprite's `data/extensions/aseprite-theme` directory for `sheet.png` recoloring. |
| `firefox_profile_dir` | `string \| null` | `null` | Custom Firefox profile directory override (defaults to `profiles.ini` auto-discovery). |
| `templates_dir` | `string \| null` | `null` | Custom directory for Jinja2 template overrides (defaults to `~/.config/kameleon/templates`). |

### Example `config.json`

```json
{
  "matugen_scheme": "scheme-tonal-spot",
  "matugen_source_color_index": 0,
  "debounce_ms": 300,
  "enable_plasma": true,
  "enable_flatpak_kde": true,
  "enable_gtk4": true,
  "enable_pywalfox": true,
  "enable_firefox_chrome": false,
  "firefox_chrome_theme": "auto",
  "enable_emacs": true,
  "enable_vesktop": true,
  "enable_fluxer": true,
  "enable_ghostty": true,
  "enable_konsole": true,
  "enable_kwi": true,
  "enable_kate": true,
  "enable_godot": true,
  "enable_aseprite": true,
  "ghostty_theme_path": null,
  "konsole_scheme_path": null,
  "kwi_scheme_path": null,
  "kate_theme_path": null,
  "godot_config_dir": null,
  "aseprite_theme_dir": null,
  "aseprite_base_theme_dir": null,
  "firefox_profile_dir": null
}
```

After editing `config.json`, restart the daemon (`systemctl --user restart kameleon.service`) or run any `kameleon` command that notifies the daemon to reload.

---

## `state.json`

`~/.config/kameleon/state.json` is written automatically on every theme change and tracks:

- `source`: `"preset"` or `"wallpaper"`
- `preset`: active preset name (or `null`)
- `wallpaper`: active wallpaper file path (or `null`)
- `mode`: `"dark"` or `"light"`
- `active_slot`: `"A"` or `"B"` (Plasma A/B color scheme slot)
- `auto_wallpaper`: `true` or `false`

---

## Custom Presets

You can add your own static color presets by placing `*.json` files in `~/.config/kameleon/presets/`. They appear automatically in `kameleon list` and can be applied with `kameleon preset <name>`.

If a custom preset uses the same `name` as a built-in preset, it overrides the built-in one.

### Preset JSON Structure

```json
{
  "name": "my-dark-theme",
  "display_name": "My Dark Theme",
  "mode": "dark",
  "paired_preset": "my-light-theme",
  "material": {
    "background": "#1e1e2e",
    "on_background": "#cdd6f4",
    "surface": "#1e1e2e",
    "surface_dim": "#181825",
    "surface_bright": "#313244",
    "surface_container_lowest": "#11111b",
    "surface_container_low": "#181825",
    "surface_container": "#242437",
    "surface_container_high": "#313244",
    "surface_container_highest": "#45475a",
    "surface_variant": "#313244",
    "on_surface": "#cdd6f4",
    "on_surface_variant": "#a6adc8",
    "primary": "#cba6f7",
    "on_primary": "#11111b",
    "primary_container": "#453459",
    "on_primary_container": "#eeddff",
    "secondary": "#89b4fa",
    "on_secondary": "#11111b",
    "secondary_container": "#2c3d59",
    "on_secondary_container": "#d6e6ff",
    "tertiary": "#f5c2e7",
    "on_tertiary": "#11111b",
    "tertiary_container": "#543b4d",
    "on_tertiary_container": "#ffe6f7",
    "outline": "#6c7086",
    "outline_variant": "#45475a",
    "error": "#f38ba8",
    "on_error": "#11111b",
    "error_container": "#592b38",
    "on_error_container": "#ffd9e2",
    "inverse_surface": "#cdd6f4",
    "inverse_on_surface": "#1e1e2e",
    "inverse_primary": "#8839ef",
    "shadow": "#11111b",
    "scrim": "#11111b"
  },
  "ansi": {
    "color0": "#45475a",
    "color1": "#f38ba8",
    "color2": "#a6e3a1",
    "color3": "#f9e2af",
    "color4": "#89b4fa",
    "color5": "#f5c2e7",
    "color6": "#94e2d5",
    "color7": "#bac2de",
    "color8": "#585b70",
    "color9": "#f38ba8",
    "color10": "#a6e3a1",
    "color11": "#f9e2af",
    "color12": "#89b4fa",
    "color13": "#f5c2e7",
    "color14": "#94e2d5",
    "color15": "#a6adc8"
  }
}
```

- `paired_preset` is optional; when set, `kameleon mode toggle` switches between the dark and light presets automatically.
- `shadow` and `scrim` default to `"#000000"` if omitted.

---

## Custom Jinja2 Templates

To customize the generated theme for any target, place a file with the same filename in `~/.config/kameleon/templates/` (or the directory set in `config.json` -> `templates_dir`). `kameleon` checks your template directory first and falls back to its built-in templates.

### Built-in Template Filenames

| Target | Template Filename |
| --- | --- |
| KDE Plasma 6 | `plasma.colors.j2` |
| GTK4 | `gtk4.css.j2` |
| Firefox (`pywalfox`) | `pywal.json.j2` |
| Firefox Chrome (colors) | `firefox-colors.css.j2` |
| Firefox Chrome (Breeze) | `firefox-breeze.css.j2` |
| Firefox Chrome (Oxygen) | `firefox-oxygen.css.j2` |
| Firefox Chrome (`userContent.css`) | `firefox-content.css.j2` |
| Emacs / Doom Emacs | `emacs-theme.el.j2` |
| Vesktop | `vesktop.theme.css.j2` |
| Fluxer | `fluxer.theme.css.j2` |
| Ghostty | `ghostty.conf.j2` |
| Konsole | `konsole.colorscheme.j2` |
| Kwi | `kwi.colorscheme.j2` |
| Kate | `kate.theme.j2` |
| Godot Editor | `godot.tet.j2` |
| Aseprite (manifest) | `aseprite.package.json.j2` |
| Aseprite (theme) | `aseprite.theme.xml.j2` |

### Template Context & Filters

Every template receives:
- `palette`: the full `Palette` object (`palette.name`, `palette.mode`, `palette.source`, `palette.wallpaper`)
- `m`: `palette.material` (Material 3 color tokens as lowercase `#rrggbb` strings)
- `ansi`: `palette.ansi` (`color0` through `color15` as lowercase `#rrggbb` strings)
- `mode`: `"dark"` or `"light"`
- `scheme_name`: `"Kameleon_A"` or `"Kameleon_B"` (passed to `plasma.colors.j2`)

Available Jinja2 filters:
- `| rgb`: converts `#rrggbb` to `r,g,b` (e.g. `30,30,46`)
- `| rgba(alpha)`: converts `#rrggbb` to `rgba(r, g, b, alpha)` (e.g. `{{ m.shadow | rgba(0.25) }}`)
- `| strip_hash`: strips the leading `#` (e.g. `1e1e2e`)
