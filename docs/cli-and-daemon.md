# CLI & Daemon Guide

`kameleon` installs two identical entry points: `kameleon` and the short alias `kam`.

## CLI Commands

### `kameleon list`

Lists all built-in and user-defined presets in `~/.config/kameleon/presets/`, showing each preset's display name, mode (`dark` or `light`), origin (`built-in` or `custom`), and paired preset if configured.

```bash
kameleon list
```

### `kameleon preset <name>`

Applies a static color preset across all enabled targets (`kameleon` ships with 12 built-in dark/light pairs, 24 presets total).

```bash
kameleon preset catppuccin-mocha
kameleon preset gruvbox-dark
kameleon preset tokyo-night-day
```

> Switching to a static preset automatically disables `auto-wallpaper` so the background daemon won't immediately overwrite your chosen preset when Plasma's wallpaper changes.

### `kameleon wallpaper [path] [--mode dark|light]`

Extracts a Material You + ANSI palette from an image using `matugen` and applies it to all enabled targets.

- If `path` is omitted, `kameleon` detects the active KDE Plasma wallpaper from `~/.config/plasma-org.kde.plasma.desktop-appletsrc`.
- If `--mode` / `-m` is omitted, `kameleon` preserves your current mode (`dark` or `light`) from `state.json`.

```bash
kameleon wallpaper                           # use active Plasma wallpaper
kameleon wallpaper ~/Pictures/forest.png     # use explicit image
kameleon wallpaper ~/Pictures/forest.png -m light
```

### `kameleon mode <dark|light|toggle>`

Switches between dark and light mode:

- When the current source is **wallpaper**, re-runs `matugen` on the current wallpaper in the new mode.
- When the current source is **preset**, switches to the preset's `paired_preset` (e.g. `catppuccin-mocha` <-> `catppuccin-latte`).
- If no preset or wallpaper has been applied yet, updates the saved mode and syncs `gsettings`.

```bash
kameleon mode toggle
kameleon mode dark
kameleon mode light
```

### `kameleon wallpapers <set|clear|show|on|off>`

Configures separate dark mode and light mode wallpapers stored in `~/.config/kameleon/config.json`. When enabled, `kameleon` automatically switches the Plasma desktop wallpaper via `plasma-apply-wallpaperimage` whenever the color mode changes. Setting the wallpaper for the currently active mode applies it right away.

```bash
kameleon wallpapers set dark ~/Pictures/night.png
kameleon wallpapers set light ~/Pictures/day.png
kameleon wallpapers show
kameleon wallpapers off
kameleon wallpapers on
kameleon wallpapers clear dark
kameleon wallpapers clear all
```

### `kameleon styles <set|clear|show|list|on|off>`

Configures separate dark mode and light mode KDE styles (application style, Plasma style, cursor theme, icon theme, and splash screen) stored in `~/.config/kameleon/config.json`. Disable with `kameleon styles off` to keep whatever styles are already set in KDE System Settings.

```bash
kameleon styles set dark --app Klassy --plasma klassy-dark --cursor Bibata-Modern-Classic --icons breeze-dark --splash org.kde.breezedark.desktop
kameleon styles set light --app Breeze --plasma breeze-light --icons breeze --splash org.kde.breeze.desktop
kameleon styles list
kameleon styles show
kameleon styles off
kameleon styles on
kameleon styles clear dark --kind plasma
kameleon styles clear all
```

### `kameleon auto [on|off|toggle] [--mode dark|light]`

Enables, disables, or toggles automatic wallpaper syncing (`toggle` is the default when no argument is passed).

```bash
kameleon auto toggle
kameleon auto on -m dark
kameleon auto off
```

When enabled, `kameleon` immediately extracts and applies the active Plasma wallpaper (if detected) and persists `auto_wallpaper: true` in `state.json` so the background daemon tracks future wallpaper changes.

### `kameleon contrast [on|off|toggle]`

Enables, disables, or toggles the `more_contrast` option (`toggle` is the default when no argument is passed) and immediately re-applies the active preset or wallpaper palette.

```bash
kameleon contrast toggle
kameleon contrast on
kameleon contrast off
```

### `kameleon color [VALUE] [--mode dark|light]`

Gets or sets the color saturation multiplier (`0.0` to `2.0`, default `1.0`) for dark mode or light mode. When `VALUE` is omitted, prints both multipliers. When `VALUE` is provided, updates the target mode (defaulting to the active mode) and re-applies the theme if that mode is currently active.

```bash
kameleon color
kameleon color 1.2 --mode light
kameleon color 0.8 --mode dark
```

### `kameleon status`

Displays the current version, source (`preset` or `wallpaper`), active preset or wallpaper path, mode, `auto-wallpaper` state, active Plasma A/B scheme slot, and whether the background daemon is running.

```bash
kameleon status
```

### `kameleon daemon [--verbose]`

Runs the background daemon in the foreground. Use `-v` / `--verbose` for debug logging.

```bash
kameleon daemon -v
```

### `kameleon daemon install [--no-enable]`

Installs the `systemd --user` service unit at `~/.config/systemd/user/kameleon.service` and runs `daemon-reload`, `enable`, and `restart` via `systemctl --user`.

Pass `--no-enable` to write the unit file without enabling or starting it.

```bash
kameleon daemon install
kameleon daemon install --no-enable
```

---

## Background Daemon

The daemon watches `~/.config/plasma-org.kde.plasma.desktop-appletsrc` (with debouncing controlled by `debounce_ms` in `config.json`) for wallpaper changes:

- On startup, if `auto_wallpaper` is enabled and the active Plasma wallpaper differs from `state.json`, it syncs the palette automatically.
- Whenever Plasma writes a new wallpaper to `appletsrc`, the daemon re-runs `matugen` and updates all targets **only if `auto_wallpaper` is enabled**.
- It also listens on a Unix domain socket (`$XDG_RUNTIME_DIR/kameleon.sock`, or `/tmp/kameleon-<uid>.sock` as fallback) so CLI commands can notify the daemon to reload its config and cached wallpaper state.

### Managing the systemd service

```bash
systemctl --user status kameleon.service
systemctl --user restart kameleon.service
journalctl --user -u kameleon.service -f
```

---

## Troubleshooting

- **`matugen is not installed or not in PATH`**: Install `matugen` to use `kameleon wallpaper` or `kameleon auto`. Static presets (`kameleon preset`) do not require `matugen`.
- **Could not detect active Plasma wallpaper**: Make sure Plasma has a wallpaper set in `~/.config/plasma-org.kde.plasma.desktop-appletsrc`, or pass an explicit image path to `kameleon wallpaper /path/to/image.png`.
- **Daemon not reacting to wallpaper changes**: Check `kameleon status` to confirm both `auto-wallpaper: on` and `daemon: running`. If you switched to a static preset, `auto-wallpaper` was turned off; run `kameleon auto on` to re-enable it.
- **Ghostty doesn't reflect the new colors**: Confirm `theme = kameleon` is in `~/.config/ghostty/config` and that no explicit `background`, `foreground`, or `palette` lines in your main Ghostty config override it.
- **Open Konsole tabs still show the old theme**: Konsole caches loaded `.colorscheme` files per open session. Open a new tab/window to see the updated `Kameleon.colorscheme`, and make sure **Kameleon** is selected in your Konsole profile's Appearance settings.
