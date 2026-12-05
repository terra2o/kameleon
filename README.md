# kameleon

CLI and background theme daemon for KDE Plasma 6. Manages system-wide color palettes from dynamic wallpapers (via `matugen`) or built-in static presets (such as Catppuccin Mocha & Latte) without changing Plasma's Global Theme.

## Targets
- **KDE Plasma 6**: Renders `.colors` schemes to `~/.local/share/color-schemes/` using A/B ping-pong (`Kameleon_A` / `Kameleon_B`) and applies via `plasma-apply-colorscheme`.
- **GTK4**: Renders `@define-color` overrides to `~/.config/gtk-4.0/gtk.css` and syncs `gsettings` `color-scheme`.
- **Firefox (`pywalfox`)**: Writes `~/.cache/wal/colors.json` and runs `pywalfox update` when installed.
- **Emacs**: Renders a `deftheme` to `~/.config/doom/themes/kameleon-theme.el` (if Doom Emacs is detected), `~/.config/emacs/themes/kameleon-theme.el`, or `~/.emacs.d/themes/kameleon-theme.el`, and live-reloads via `emacsclient` when an Emacs server is running.
- **Vesktop**: Renders a self-contained Vencord CSS theme to `~/.config/vesktop/themes/kameleon.theme.css` (or the Flatpak themes directory). Enable **Kameleon** once under *Settings -> Vencord -> Themes* for automatic hot-reloading.
- **Ghostty**: Renders a theme file to `~/.config/ghostty/themes/kameleon` and reloads running instances via `SIGUSR2`. Add `theme = kameleon` once to `~/.config/ghostty/config`.
- **Konsole**: Renders a color scheme to `~/.local/share/konsole/Kameleon.colorscheme`. Select **Kameleon** once under *Settings -> Edit Current Profile -> Appearance*.

## Quick Start

```bash
./install.sh

kameleon list
kameleon preset catppuccin-mocha
kameleon mode toggle
kameleon wallpaper /path/to/wallpaper.png
kameleon auto toggle
kameleon status
kameleon daemon install
```
