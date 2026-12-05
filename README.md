# kameleon

CLI and background theme daemon for KDE Plasma 6. Manages system-wide color palettes from dynamic wallpapers (via `matugen`) or built-in static presets (such as Catppuccin Mocha & Latte) without changing Plasma's Global Theme.

## Targets
- **KDE Plasma 6**: Renders `.colors` schemes to `~/.local/share/color-schemes/` using A/B ping-pong (`Kameleon_A` / `Kameleon_B`) and applies via `plasma-apply-colorscheme`.
- **GTK4**: Renders `@define-color` overrides to `~/.config/gtk-4.0/gtk.css` and syncs `gsettings` `color-scheme`.
- **Firefox (`pywalfox`)**: Writes `~/.cache/wal/colors.json` and runs `pywalfox update` when installed.

## Quick Start

```bash
./install.sh

kameleon list
kameleon preset catppuccin-mocha
kameleon mode toggle
kameleon wallpaper /path/to/wallpaper.png
kameleon status
kameleon daemon install
```
