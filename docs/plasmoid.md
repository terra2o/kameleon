# KDE Plasma 6 Plasmoid

`kameleon` ships with a native KDE Plasma 6 widget (`org.kameleon.plasmoid`) built with QML, Kirigami, and Plasma Components 3 following the KDE Human Interface Guidelines (HIG). It supports every feature of `kameleon` without adding extra Python dependencies.

## Features

- **Panel & System Tray support**: Add the widget to any Plasma panel, the desktop, or enable it inside the System Tray.
- **Quick mode switching**: Toggle dark and light mode from the popup header, by middle-clicking the panel icon, or from the right-click context menu.
- **Searchable presets with color swatches**: Browse all 24 built-in presets and custom JSON presets from `~/.config/kameleon/presets/`, filter by `All`, `Dark`, or `Light`, and preview each theme's 4-color palette before applying.
- **Wallpaper & Auto-Wallpaper controls**: Toggle automatic Plasma wallpaper syncing, extract colors from the current Plasma wallpaper on demand, or pick any image file with a native file dialog.
- **Daemon lifecycle management**: View live daemon status in the popup footer and start, restart, or stop `kameleon.service`.
- **Native Configure Widget dialog**: Manage all `config.json` options (Matugen scheme, source color index, debounce interval, all 9 target toggles, custom output paths, and quick links to your `presets/` and `templates/` folders) using Plasma's standard **Configure Kameleon...** window.

---

## Installation

### Via `install.sh` (Recommended)

Running `./install.sh` installs or upgrades the plasmoid automatically whenever `kpackagetool6` is available:

```bash
./install.sh
```

To skip installing the plasmoid, pass `--no-plasmoid`:

```bash
./install.sh --no-plasmoid
```

### Via the `kameleon` CLI

From the repository directory (or any editable install):

```bash
kameleon plasmoid install
```

You can also pass an explicit path to the `plasmoid/` directory:

```bash
kameleon plasmoid install /path/to/kameleon/plasmoid
```

To uninstall:

```bash
kameleon plasmoid uninstall
```

### Manual Installation with `kpackagetool6`

```bash
# first-time install
kpackagetool6 --type Plasma/Applet -i ./plasmoid

# upgrade an existing install
kpackagetool6 --type Plasma/Applet -u ./plasmoid

# remove
kpackagetool6 --type Plasma/Applet -r org.kameleon.plasmoid
```

---

## Adding the Widget to Plasma

- **Panel or Desktop**: Right-click your panel or desktop -> **Add or Manage Widgets...** -> search for **Kameleon** -> drag it onto your panel or desktop.
- **System Tray**: Right-click the System Tray arrow -> **Configure System Tray...** -> **Entries** -> find **Kameleon** and set its visibility to **Always shown** or **Shown when relevant**.

---

## Usage

### Panel Icon & Shortcuts

- **Left-click**: Open or close the Kameleon popup.
- **Middle-click**: Toggle between dark and light mode (`kameleon mode toggle`).
- **Right-click**: Access quick contextual actions (**Toggle Dark/Light Mode**, **Apply Active Wallpaper**, **Enable/Disable Auto-Wallpaper**, and **Configure Kameleon...**).
- **Hover**: Displays the active theme or wallpaper, current mode, and auto-wallpaper status.

### Popup Layout

1. **Header**: Shows the active theme/wallpaper name, source, mode, and active Plasma A/B color scheme slot (`Kameleon_A` / `Kameleon_B`), alongside Dark/Light toggle buttons, the **Configure** gear button, a preset search field, and `All` / `Dark` / `Light` filters.
2. **Wallpaper Strip**: Includes the **Auto-Wallpaper** switch (showing the detected active Plasma wallpaper), **Active Wallpaper** (one-shot extraction via `kameleon wallpaper`), and **Pick Image...** (choose any `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`, `.avif`, or `.jxl` file).
3. **Preset List**: Displays built-in and custom presets with 4-dot color swatches (`background`, `primary`, `secondary`, `tertiary`), mode/custom labels, and a checkmark on the active preset.
4. **Daemon Footer**: Shows a live status indicator (`Daemon running` or `Daemon stopped`) with **Start**, **Restart**, and **Stop** controls.

### Configure Kameleon (`config.json`)

Click the gear icon in the popup header (or right-click the panel icon -> **Configure Kameleon...**) to edit `~/.config/kameleon/config.json`:

- **General**: Matugen color scheme (`scheme-tonal-spot`, `scheme-vibrant`, etc.), source color index (`0` to `4`), and wallpaper watcher debounce (`50` to `5000` ms).
- **Wallpapers**: Enable or disable automatic light/dark wallpaper switching and manually pick separate dark mode and light mode wallpaper images.
- **Styles**: Enable or disable automatic light/dark KDE style switching and configure separate dark and light values for Application Style, Plasma Style, Cursor Theme, Icon Theme, and Splash Screen.
- **Targets**: Enable or disable each of the 10 targets (KDE Plasma 6, Flatpak KDE, GTK4, Firefox/Pywalfox, Vesktop, Emacs, Ghostty, Konsole, Kate, Godot Editor).
- **Paths & Overrides**: Set custom output paths for Emacs, Vesktop, Ghostty, Konsole, Kate, Godot Editor, and `templates_dir`, or click **Open Presets Folder** / **Open Templates Folder** to open those directories in your file manager.

Clicking **Apply** or **OK** writes changes atomically via `kameleon config set --json` and reloads the running daemon automatically.

---

## Packaging a `.plasmoid` Archive

If you want to share the widget or upload it to the KDE Store (`store.kde.org`), zip the contents of the `plasmoid/` directory:

```bash
cd plasmoid
zip -r ../kameleon-plasmoid.plasmoid metadata.json contents/
```

Users can then install the archive with:

```bash
kpackagetool6 --type Plasma/Applet -i kameleon-plasmoid.plasmoid
```

---

## Testing & Troubleshooting

### Previewing Without Restarting `plasmashell`

You can test the widget in a standalone window using `plasmawindowed`:

```bash
plasmawindowed org.kameleon.plasmoid
```

If you edit QML files after installing, upgrade the package and restart `plasmawindowed` (or `plasmashell --replace`):

```bash
kameleon plasmoid install
plasmawindowed org.kameleon.plasmoid
```

### Validating QML Syntax

Run `qmllint-qt6` against the QML files:

```bash
qmllint-qt6 plasmoid/contents/ui/*.qml plasmoid/contents/ui/config/*.qml plasmoid/contents/config/config.qml
```

### "kameleon CLI not found"

The plasmoid runs `kameleon` with `~/.local/bin` prepended to `PATH`. If you installed `kameleon` in a custom prefix or virtual environment, make sure a `kameleon` symlink exists in `~/.local/bin` or in your graphical session's `PATH`.
