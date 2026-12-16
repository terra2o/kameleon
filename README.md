# kameleon

CLI and background theme daemon for KDE Plasma 6. `kameleon` applies consistent color palettes across your desktop, browser, editor, chat, and terminal apps, either dynamically extracted from your wallpaper (via `matugen`) or from static color presets (such as Catppuccin Mocha & Latte), without changing Plasma's Global Theme.

> [!IMPORTANT]
> I'm a college student and I work on `kameleon` in my free time, so updates and issue replies might be a bit slow when classes or exams get busy. If you'd like to support the project, you can [buy me a coffee](https://buymeacoffee.com/terra2o)!

## Showcase

| Dark Mode | Light Mode |
| --- | --- |
| ![kameleon dark mode](assets/kameleon-dark.png) | ![kameleon light mode](assets/kameleon-light.png) |



https://github.com/user-attachments/assets/5020f092-194f-4bf3-adb9-ceb811d4af02



## Features

- **Dynamic wallpaper theming**: Extracts Material You + ANSI palettes from any image or your active KDE Plasma wallpaper using `matugen`.
- **Static presets & dark/light pairing**: Ships with 12 built-in color scheme families (24 paired dark/light presets) and supports custom JSON presets.
- **Background wallpaper daemon**: Watches Plasma's wallpaper config (`plasma-org.kde.plasma.desktop-appletsrc`) and updates your theme automatically when `auto-wallpaper` is enabled.
- **KDE Plasma 6 plasmoid**: Native panel and System Tray widget (`org.kameleon.plasmoid`) for switching presets, toggling dark/light mode, extracting wallpaper palettes, managing the daemon, and editing `config.json`.
- **Customizable templates**: Every target is rendered with Jinja2 and can be overridden with your own templates.

## Requirements

- **Python 3.11+**
- Optional external tools (only needed for the targets/features you use):
  - `matugen`: wallpaper color extraction
  - `plasma-apply-colorscheme`: applying KDE Plasma 6 color schemes
  - `gsettings`: syncing GTK / portal dark & light mode
  - `pywalfox`: updating Firefox theme colors
  - `emacsclient`: live-reloading a running Emacs server
  - `pkill`: live-reloading running Ghostty instances via `SIGUSR2`

## Installation

```bash
./install.sh
```

The install script uses `pipx` or `uv tool` when available, or falls back to an isolated virtual environment at `~/.local/share/kameleon/venv` and links `kameleon` and `kam` into `~/.local/bin`.

To install manually with `pipx`:

```bash
pipx install .
```

## Quick Start

Both `kameleon` and the short alias `kam` are installed:

```bash
kameleon list                        # list available presets
kameleon preset catppuccin-mocha     # apply a static preset
kameleon mode toggle                 # switch between dark and light mode
kameleon wallpaper /path/to/img.png  # extract and apply colors from an image
kameleon auto toggle                 # toggle automatic Plasma wallpaper syncing
kameleon status                      # show active source, mode, and daemon status
kameleon daemon install              # install & enable the systemd --user daemon
kameleon plasmoid install            # install or upgrade the KDE Plasma 6 widget
```

## Built-in Color Schemes

`kameleon` includes 12 pre-made color scheme families with paired dark and light variants (24 presets total). All built-in pairs support `kameleon mode toggle`:

| Scheme | Dark Preset | Light Preset |
| --- | --- | --- |
| **Catppuccin** | `catppuccin-mocha` | `catppuccin-latte` |
| **Gruvbox** | `gruvbox-dark` | `gruvbox-light` |
| **Tokyo Night** | `tokyo-night` | `tokyo-night-day` |
| **Rose Pine** | `rose-pine` | `rose-pine-dawn` |
| **Nord** | `nord-dark` | `nord-light` |
| **Dracula** | `dracula` | `dracula-light` |
| **Solarized** | `solarized-dark` | `solarized-light` |
| **Everforest** | `everforest-dark` | `everforest-light` |
| **Kanagawa** | `kanagawa-wave` | `kanagawa-lotus` |
| **One** | `one-dark` | `one-light` |
| **Flexoki** | `flexoki-dark` | `flexoki-light` |
| **Ayu** | `ayu-dark` | `ayu-light` |

## Supported Targets

| Target           | Output Path                                                                                     | Live Reload                                      | One-Time Setup                                            |
|------------------|-------------------------------------------------------------------------------------------------|--------------------------------------------------|-----------------------------------------------------------|
| **KDE Plasma 6** | `~/.local/share/color-schemes/Kameleon_{A,B}.colors`                                            | Automatic (`plasma-apply-colorscheme`)           | None                                                      |
| **Flatpak KDE**  | `~/.var/app/<app-id>/config/kdeglobals`                                                         | Automatic (Flatpak override + D-Bus)             | Automatic (restart open apps once)                        |
| **GTK4**         | `~/.config/gtk-4.0/gtk.css`                                                                     | Automatic (`gsettings` color-scheme)             | None                                                      |
| **Firefox**      | `~/.cache/wal/colors.json`                                                                      | Automatic (`pywalfox`)                           | Install Pywalfox extension & CLI                          |
| **Firefox Chrome** | `<profile>/chrome/kameleon/{colors,chrome,content}.css` (Breeze & Oxygen, Nova-ready)         | Next Firefox restart                             | Opt in via `./install.sh` or `enable_firefox_chrome`      |
| **Emacs / Doom** | `~/.config/doom/themes/kameleon-theme.el` (or Emacs themes dir)                                 | Automatic (`emacsclient` if running)             | Load `kameleon` theme in config                           |
| **Vesktop**      | `~/.config/vesktop/themes/kameleon.theme.css` (or Flatpak path)                                 | Automatic (Vencord watcher)                      | Enable **Kameleon** in Vencord Themes                     |
| **Fluxer**       | `~/.config/fluxer/themes/kameleon.css` (or Flatpak path)                                        | Automatic (imported folder watcher)              | Import `~/.config/fluxer/themes/` in Fluxer Themes        |
| **Ghostty**      | `~/.config/ghostty/themes/kameleon`                                                             | Automatic (`SIGUSR2` via `pkill`)                | Add `theme = kameleon` to Ghostty config                  |
| **Konsole**      | `~/.local/share/konsole/Kameleon.colorscheme`                                                   | New tabs/windows                                 | Select **Kameleon** in Konsole profile                    |
| **Kwi**          | `~/.var/app/org.kde.kwi/data/kwi/color-schemes/user/Kameleon.colorscheme` (or native XDG path) | Automatic (`KDirWatch`)                          | Select **Kameleon** in Kwi Appearance settings            |
| **Kate**         | `~/.local/share/org.kde.syntax-highlighting/themes/kameleon.theme` (or Flatpak path)            | New windows / re-select theme                    | Select **Kameleon** in Kate Color Theme settings          |
| **Godot Editor** | `~/.config/godot/text_editor_themes/Kameleon.tet` + `editor_settings-4*.tres` (or Flatpak path) | Next Godot launch (daemon auto-re-syncs on exit) | None (patched automatically in `editor_settings-4*.tres`) |
| **Aseprite**     | `~/.config/aseprite/extensions/kameleon/` (`package.json`, `theme.xml`, `sheet.png`)            | Next Aseprite launch (or re-select theme)        | Select **kameleon** in **Edit -> Preferences -> Theme**   |

See [docs/targets.md](docs/targets.md) for full per-target setup instructions.

## Documentation

- [Targets & One-Time Setup](docs/targets.md): output paths, reload behavior, and manual setup steps for every target (including Ghostty and Konsole)
- [CLI & Daemon Guide](docs/cli-and-daemon.md): command reference, `auto-wallpaper` behavior, systemd service management, and troubleshooting
- [Configuration & Customization](docs/configuration.md): `config.json` options, `state.json`, custom presets, and Jinja2 template overrides
- [KDE Plasma 6 Plasmoid](docs/plasmoid.md): widget installation, panel/System Tray usage, shortcuts, Configure Widget dialog, and packaging
