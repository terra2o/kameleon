# Targets & One-Time Setup

`kameleon` renders theme files atomically for each enabled target. All targets are enabled by default and can be toggled individually in `~/.config/kameleon/config.json` (see [Configuration & Customization](configuration.md)).

---

## KDE Plasma 6

- **Config toggle**: `enable_plasma` (default: `true`)
- **Output path**: `~/.local/share/color-schemes/Kameleon_A.colors` and `Kameleon_B.colors`
- **Live reload**: Automatic via `plasma-apply-colorscheme`
- **One-time setup**: None

Plasma ignores `plasma-apply-colorscheme` if the requested scheme name matches the currently active scheme. To guarantee an immediate refresh on every theme change, `kameleon` alternates between `Kameleon_A` and `Kameleon_B` (A/B ping-pong) and tracks the active slot in `~/.config/kameleon/state.json`.

---

## Flatpak KDE Apps

- **Config toggle**: `enable_flatpak_kde` (default: `true`)
- **Output path**: `~/.config/kameleon/flatpak-xdg/kdeglobals` (shared `XDG_CONFIG_DIRS` fallback) and `~/.var/app/<app-id>/config/kdeglobals` (for installed `org.kde.Platform` apps)
- **Live reload**: Automatic via synced `kdeglobals` + `org.kde.KGlobalSettings.notifyChange` and `org.kde.kconfig.notify.ConfigChanged` D-Bus signals
- **One-time setup**: Handled automatically (restart any already-open KDE Flatpak apps once after the first run)

The `org.kde.Platform` Flatpak runtime mounts `~/.config/kdeglobals` as a read-only single-file bind mount (`xdg-config/kdeglobals:ro`). Because `plasma-apply-colorscheme` atomically replaces `~/.config/kdeglobals` with a new inode, running Flatpak KDE apps stay stuck on the old inode until restarted.

To make colors apply both on first launch (including newly installed apps) and on live updates, `kameleon` automatically applies a user-level Flatpak override once (`--nofilesystem=xdg-config/kdeglobals`, `--filesystem=xdg-data/color-schemes:ro`, `--filesystem=xdg-config/kameleon/flatpak-xdg:ro`, and `XDG_CONFIG_DIRS` including `~/.config/kameleon/flatpak-xdg`). It writes `~/.config/kameleon/flatpak-xdg/kdeglobals` (a directory bind mount that picks up atomic updates immediately), copies `~/.config/kdeglobals` into each installed KDE Flatpak app's `~/.var/app/<app-id>/config/kdeglobals`, and broadcasts KDE's D-Bus reload signals. The daemon also syncs on startup and watches for host `kdeglobals` changes and newly installed Flatpak apps.

To disable this target and revert the override:
1. Set `"enable_flatpak_kde": false` in `~/.config/kameleon/config.json`.
2. Run `flatpak override --user --reset` (or remove `!xdg-config/kdeglobals`, `xdg-config/kameleon/flatpak-xdg:ro`, and `XDG_CONFIG_DIRS` from `~/.local/share/flatpak/overrides/global`).

### Application Styles (including Oxygen)

`org.kde.Platform` bundles `Breeze` and `Union` (alongside Qt's built-in `Fusion` and `Windows` styles) and reads `[KDE] widgetStyle` from the synced `kdeglobals`. Additional styles are loaded from `org.kde.KStyle.*` Flatpak runtime extensions (for example `org.kde.KStyle.Adwaita` or `org.kde.KStyle.Kvantum`).

There is currently no official Flathub `org.kde.KStyle.Oxygen` package. If you use `Oxygen` as your application style in `kameleon`, KDE Flatpak apps will fall back to a built-in style unless you build and install `org.kde.KStyle.Oxygen` locally for your `org.kde.Platform` branch (for example `6.10` or `6.11`):

1. Install `flatpak-builder` and the matching `org.kde.Sdk` branch:
   ```bash
   flatpak install --user flathub org.kde.Sdk//6.11
   ```
2. Create a build directory (for example `~/Projects/org.kde.KStyle.Oxygen`) with `org.kde.KStyle.Oxygen.metainfo.xml`:
   ```xml
   <?xml version="1.0" encoding="UTF-8"?>
   <component type="addon">
     <id>org.kde.KStyle.Oxygen</id>
     <extends>org.kde.Platform</extends>
     <name>Oxygen Style</name>
     <summary>Oxygen Qt widget style for KDE Flatpak applications</summary>
     <metadata_license>CC0-1.0</metadata_license>
     <project_license>GPL-2.0-or-later</project_license>
   </component>
   ```
3. Create `org.kde.KStyle.Oxygen.json` in the same directory, stripping Plasma desktoptheme, wallpapers, and kdecoration targets so it builds against `org.kde.Sdk`:
   ```json
   {
     "id": "org.kde.KStyle.Oxygen",
     "branch": "6.11",
     "runtime": "org.kde.Platform",
     "runtime-version": "6.11",
     "sdk": "org.kde.Sdk",
     "build-extension": true,
     "separate-locales": false,
     "cleanup": ["/include", "/lib/cmake", "/lib/pkgconfig"],
     "modules": [
       {
         "name": "oxygen",
         "buildsystem": "cmake-ninja",
         "config-opts": [
           "-DCMAKE_BUILD_TYPE=Release",
           "-DBUILD_TESTING=OFF",
           "-DCMAKE_INSTALL_PREFIX=/usr/share/runtime/lib/plugins/Oxygen",
           "-DKDE_INSTALL_QTPLUGINDIR=/usr/share/runtime/lib/plugins/Oxygen",
           "-DKDE_INSTALL_LIBDIR=/usr/share/runtime/lib/plugins/Oxygen/lib"
         ],
         "sources": [
           {
             "type": "git",
             "url": "https://invent.kde.org/plasma/oxygen.git",
             "branch": "master"
           },
           {
             "type": "shell",
             "commands": [
               "sed -i '/find_package(Plasma /d;/find_package(KDecoration/d;/add_subdirectory(desktoptheme)/d;/add_subdirectory(wallpapers)/d;/add_subdirectory(kdecoration)/d;/add_subdirectory(cursors)/d;/add_subdirectory(sounds)/d' CMakeLists.txt"
             ]
           }
         ]
       },
       {
         "name": "metainfo",
         "buildsystem": "simple",
         "build-commands": [
           "install -Dm644 org.kde.KStyle.Oxygen.metainfo.xml /usr/share/runtime/lib/plugins/Oxygen/share/metainfo/org.kde.KStyle.Oxygen.metainfo.xml"
         ],
         "sources": [
           {
             "type": "file",
             "path": "org.kde.KStyle.Oxygen.metainfo.xml"
           }
         ]
       }
     ]
   }
   ```
4. Build and install into your `--user` Flatpak installation (repeat with `"branch"` / `"runtime-version"` set to `6.10` if you have apps still on `org.kde.Platform//6.10`):
   ```bash
   flatpak-builder --user --install --force-clean build-dir org.kde.KStyle.Oxygen.json
   ```
5. Verify the extension is installed and test with an app:
   ```bash
   flatpak list --runtime | grep KStyle
   flatpak run --env=QT_STYLE_OVERRIDE=oxygen <app-id>
   ```

Once installed, setting `Oxygen` as your application style in `kameleon` (`kameleon styles set dark --application Oxygen`) syncs `widgetStyle=Oxygen` into Flatpak `kdeglobals` automatically.

---

## GTK4

- **Config toggle**: `enable_gtk4` (default: `true`)
- **Output path**: `~/.config/gtk-4.0/gtk.css`
- **Live reload**: Automatic `color-scheme` sync via `gsettings` (`prefer-dark` / `prefer-light`)
- **One-time setup**: None

Writes `@define-color` overrides for GTK4 / libadwaita applications and updates `org.gnome.desktop.interface color-scheme` via `gsettings`.

---

## Firefox (`pywalfox`)

- **Config toggle**: `enable_pywalfox` (default: `true`)
- **Output path**: `~/.cache/wal/colors.json`
- **Live reload**: Automatic via `pywalfox <dark|light>` followed by `pywalfox update`
- **One-time setup**:
  1. Install the **Pywalfox** extension in Firefox.
  2. Install the `pywalfox` CLI package and register its native messaging host:
     ```bash
     pywalfox install
     ```

If `pywalfox` is not found in `PATH`, `kameleon` still writes `~/.cache/wal/colors.json` and reports a warning.

---

## Firefox Chrome (`userChrome.css` / Breeze & Oxygen)

- **Config toggles**: `enable_firefox_chrome` (default: `false`), `firefox_chrome_theme` (`"auto"`, `"breeze"`, or `"oxygen"`, default: `"auto"`)
- **Path override**: `firefox_profile_dir` (auto-discovers active profiles from `~/.mozilla/firefox/profiles.ini`, `$XDG_CONFIG_HOME/mozilla/firefox/profiles.ini`, and Flatpak `org.mozilla.firefox` when unset)
- **Output files** (inside each active Firefox profile):
  - `chrome/kameleon/colors.css`: Material + ANSI palette tokens for dark and light modes
  - `chrome/kameleon/chrome.css`: Breeze or Oxygen `userChrome.css` rules (with full Firefox 157-162+ Nova token overrides)
  - `chrome/kameleon/icons.css` + `chrome/kameleon/icons/`: Breeze SVGs (recolored to Kameleon's palette) or Oxygen PNGs synced from your local XDG icon themes
  - `chrome/kameleon/content.css`: Nova-aware `about:*` internal page styling (`about:preferences`, `about:firefoxview`, `about:addons`, `about:newtab`, `about:home`, `about:privatebrowsing`, etc.)
  - `chrome/userChrome.css`, `chrome/userContent.css`, and `user.js`: updated non-destructively via marked `kameleon:start` / `kameleon:end` blocks (enabling `toolkit.legacyUserProfileCustomizations.stylesheets` and setting `widget.gtk.native-context-menus` to `false`)
- **Live reload**: Takes effect the next time Firefox is restarted.
- **Native GTK context menus on Linux**: Right-click context menus can only be styled by `userChrome.css` when `widget.gtk.native-context-menus` is `false`. Kameleon writes `user_pref("widget.gtk.native-context-menus", false);` into `user.js` automatically, which applies on the next Firefox restart. If a context menu still renders with your system GTK theme (for example staying dark in light mode), verify in `about:config` that `widget.gtk.native-context-menus` is `false` and restart Firefox.
- **Coexistence with Pywalfox**: `enable_pywalfox` and `enable_firefox_chrome` are independent. You can use either one or both together, and `./install.sh` prompts you to choose during installation.
- **Auto mode (`"auto"`)**: Follows your active KDE application widget style (`dark_application_style` / `light_application_style`, falling back to `kdeglobals` `[KDE] widgetStyle`). Any Oxygen style selects the Oxygen chrome; everything else defaults to Breeze.

---

## Emacs / Doom Emacs

- **Config toggle**: `enable_emacs` (default: `true`)
- **Path override**: `emacs_theme_path`
- **Output path** (first existing directory wins, falling back to XDG Emacs):
  1. `$XDG_CONFIG_HOME/doom/themes/kameleon-theme.el` (`~/.config/doom/themes/kameleon-theme.el`)
  2. `~/.doom.d/themes/kameleon-theme.el`
  3. `$XDG_CONFIG_HOME/emacs/themes/kameleon-theme.el` (`~/.config/emacs/themes/kameleon-theme.el`)
  4. `~/.emacs.d/themes/kameleon-theme.el`
- **Live reload**: Automatic via `emacsclient --eval` when an Emacs server is running (never spawns a new frame if Emacs is closed).
- **One-time setup**:
  - **Doom Emacs** (`~/.config/doom/config.el`):
    ```elisp
    (setq doom-theme 'kameleon)
    ```
  - **Vanilla Emacs** (`init.el`):
    ```elisp
    (add-to-list 'custom-theme-load-path "~/.config/emacs/themes")
    (load-theme 'kameleon t)
    ```

---

## Vesktop

- **Config toggle**: `enable_vesktop` (default: `true`)
- **Path override**: `vesktop_theme_path`
- **Output path**:
  1. `$XDG_CONFIG_HOME/vesktop/themes/kameleon.theme.css` (native install, default)
  2. `~/.var/app/dev.vencord.Vesktop/config/vesktop/themes/kameleon.theme.css` (Flatpak install, used automatically when the native directory is absent)
- **Live reload**: Automatic (Vencord watches the themes directory).
- **One-time setup**:
  1. Run `kameleon preset catppuccin-mocha` (or any theme command) once so `kameleon.theme.css` exists.
  2. In Vesktop, open **Settings -> Vencord -> Themes** and enable **Kameleon**.

---

## Fluxer

- **Config toggle**: `enable_fluxer` (default: `true`)
- **Path override**: `fluxer_theme_path`
- **Output path**:
  1. `$XDG_CONFIG_HOME/fluxer/themes/kameleon.css` (native / AUR / AppImage install, default)
  2. `~/.var/app/app.fluxer.Fluxer/config/fluxer/themes/kameleon.css` (Flatpak install, used automatically when the native directory is absent)
- **Live reload**: Automatic once the themes folder is imported in Fluxer desktop (Fluxer watches imported CSS folders for changes on disk).
- **One-time setup**:
  1. Run `kameleon preset catppuccin-mocha` (or any theme command) once so `kameleon.css` exists.
  2. In Fluxer desktop, open **User Settings -> Themes** and import `~/.config/fluxer/themes/` (or your custom themes folder).
  3. If a custom CSS override ever breaks the layout, press `Ctrl+Alt+Shift+K` in Fluxer to toggle custom CSS off.

---

## Ghostty

- **Config toggle**: `enable_ghostty` (default: `true`)
- **Path override**: `ghostty_theme_path`
- **Output path**: `$XDG_CONFIG_HOME/ghostty/themes/kameleon` (default: `~/.config/ghostty/themes/kameleon`)
- **Live reload**: Automatic via `SIGUSR2` (`pkill -USR2 -x ghostty`). If Ghostty is not running or `pkill` is unavailable, `kameleon` still writes the theme file without error.
- **One-time manual setup**:
  1. Run `kameleon` once (e.g. `kameleon preset catppuccin-mocha`) so the theme file is created.
  2. Add the theme name to `~/.config/ghostty/config`:
     ```ini
     theme = kameleon
     ```
  3. Reload Ghostty once (`Ctrl+Shift+,`) or restart it. Subsequent `kameleon` theme changes will hot-reload all open Ghostty windows automatically.

> Note: Ghostty loads themes before your main `config` file, so make sure you don't have conflicting `background`, `foreground`, or `palette` lines hardcoded in `~/.config/ghostty/config` that would override `theme = kameleon`.

---

## Konsole

- **Config toggle**: `enable_konsole` (default: `true`)
- **Path override**: `konsole_scheme_path`
- **Output path**: `$XDG_DATA_HOME/konsole/Kameleon.colorscheme` (default: `~/.local/share/konsole/Kameleon.colorscheme`)
- **Live reload**: New tabs and windows pick up the updated scheme automatically. Already-open Konsole tabs keep their cached colors because `kameleon` writes a single `.colorscheme` file and never modifies your Konsole `.profile` files.
- **One-time manual setup**:
  1. Run `kameleon` once (e.g. `kameleon preset catppuccin-mocha`) so `Kameleon.colorscheme` is created.
  2. In Konsole, open **Settings -> Edit Current Profile -> Appearance**, select **Kameleon** from the color scheme list, and click **Apply**.
  3. Alternatively, enter the theme name directly in your profile file (`~/.local/share/konsole/<YourProfile>.profile`):
     ```ini
     [Appearance]
     ColorScheme=Kameleon
     ```

---

## Kwi

- **Config toggle**: `enable_kwi` (default: `true`)
- **Path override**: `kwi_scheme_path`
- **Output path**:
  1. `~/.var/app/org.kde.kwi/data/kwi/color-schemes/user/Kameleon.colorscheme` (Flatpak install, default when neither install is detected)
  2. `$XDG_DATA_HOME/kwi/color-schemes/user/Kameleon.colorscheme` (manually built native install, default `~/.local/share/kwi/color-schemes/user/Kameleon.colorscheme`)
  - If both Flatpak and native installs are detected, `kameleon` writes to both paths.
- **Live reload**: Automatic via Kwi's `KDirWatch` file watcher on the active `.colorscheme` file. Window chrome, tabs, and selection highlight colors are synced by the Plasma and Flatpak KDE targets.
- **One-time manual setup**:
  1. Run `kameleon` once (e.g. `kameleon preset catppuccin-mocha`) so `Kameleon.colorscheme` is created.
  2. In Kwi, open **Settings -> Appearance -> Terminal** and select **Kameleon**.
  3. Alternatively, set `ColorScheme=user:Kameleon.colorscheme` under `[Appearance]` in `kwiterminalrc`.

---

## Kate / KSyntaxHighlighting

- **Config toggle**: `enable_kate` (default: `true`)
- **Path override**: `kate_theme_path`
- **Output path**:
  1. `$XDG_DATA_HOME/org.kde.syntax-highlighting/themes/kameleon.theme` (native install, default `~/.local/share/org.kde.syntax-highlighting/themes/kameleon.theme`)
  2. `~/.var/app/org.kde.kate/data/org.kde.syntax-highlighting/themes/kameleon.theme` (Flatpak install, used automatically when the native `org.kde.syntax-highlighting` directory is absent)
- **Live reload**: New Kate instances (or re-selecting **Kameleon** in settings) pick up the updated colors. `KTextEditor` does not watch `.theme` files on disk for live updates.
- **One-time manual setup**:
  1. Run `kameleon` once (e.g. `kameleon preset catppuccin-mocha`) so `kameleon.theme` is created.
  2. In Kate, open **Settings -> Color Theme** (or **Settings -> Configure Kate -> Color Themes**) and select **Kameleon**.
  3. Because the theme uses KDE's `KSyntaxHighlighting` format, it is also available in KWrite, KDevelop, and other `KTextEditor`-based apps.

---

## Godot Editor

- **Config toggle**: `enable_godot` (default: `true`)
- **Path override**: `godot_config_dir`
- **Config directory**:
  1. `$XDG_CONFIG_HOME/godot` (native install, default `~/.config/godot`)
  2. `~/.var/app/org.godotengine.Godot/config/godot` (Flatpak install, used automatically when the native directory is absent)
- **Output files**:
  - `<godot_config_dir>/text_editor_themes/Kameleon.tet` (Godot 4 script editor syntax theme)
  - Existing `<godot_config_dir>/editor_settings-4*.tres` files (patched in-place for `interface/theme/color_preset` on Godot 4.6+ or `interface/theme/preset` on Godot 4.0-4.5, `interface/theme/base_color`, `interface/theme/accent_color`, `interface/theme/contrast`, `interface/theme/icon_saturation`, `text_editor/theme/color_theme = "Kameleon"`, and `text_editor/theme/highlighting/*`)
- **Live reload**: Takes effect on the next Godot launch. If you switch themes while Godot is running, Godot overwrites `editor_settings-4*.tres` on exit; `kameleon-daemon` watches `editor_settings-4*.tres` and automatically re-applies the active Kameleon theme (preserving all other Godot settings) so reopening Godot immediately picks up the new theme.
- **One-time manual setup**: None (if `editor_settings-4*.tres` already exists, both the UI theme and the **Kameleon** script editor theme are selected automatically). If you haven't launched Godot yet, open it once so it creates `editor_settings-4*.tres`, close it, and re-run `kameleon`.

---

## Aseprite

- **Config toggle**: `enable_aseprite` (default: `true`)
- **Path overrides**: `aseprite_theme_dir`, `aseprite_base_theme_dir`
- **Output directory**: `$XDG_CONFIG_HOME/aseprite/extensions/kameleon` (default: `~/.config/aseprite/extensions/kameleon`)
- **Output files**:
  - `package.json`: Aseprite extension manifest registering the `kameleon` theme
  - `theme.xml`: Aseprite UI colors and styles mapped from the active palette
  - `sheet.png` and `sheet.aseprite-data`: recolored in pure Python from your local Aseprite `data/extensions/aseprite-theme/` directory (auto-detected from common Steam and system paths, or configured via `aseprite_base_theme_dir`)
- **Live reload**: Takes effect when Aseprite starts (or when re-selecting the theme in Preferences).
- **One-time manual setup**:
  1. Run `kameleon` once (e.g. `kameleon preset catppuccin-mocha`) so the extension directory is created.
  2. In Aseprite, open **Edit -> Preferences -> Theme**, select **kameleon**, and click **Select**.
