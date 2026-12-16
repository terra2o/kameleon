import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami
import ".."

KCM.SimpleKCM {
    id: page

    signal configurationChanged()

    property bool _loading: true
    property string _errorText: ""

    property var _firefoxThemeValues: ["auto", "breeze", "oxygen"]

    function saveConfig() {
        backend.saveConfig({
            enable_plasma: enablePlasma.checked,
            enable_flatpak_kde: enableFlatpakKde.checked,
            enable_gtk4: enableGtk4.checked,
            enable_pywalfox: enablePywalfox.checked,
            enable_firefox_chrome: enableFirefoxChrome.checked,
            firefox_chrome_theme: page._firefoxThemeValues[firefoxChromeTheme.currentIndex] || "auto",
            enable_vesktop: enableVesktop.checked,
            enable_fluxer: enableFluxer.checked,
            enable_emacs: enableEmacs.checked,
            enable_ghostty: enableGhostty.checked,
            enable_konsole: enableKonsole.checked,
            enable_kwi: enableKwi.checked,
            enable_kate: enableKate.checked,
            enable_godot: enableGodot.checked,
            enable_aseprite: enableAseprite.checked
        });
    }

    function _markDirty() {
        if (!_loading) {
            configurationChanged();
        }
    }

    KameleonBackend {
        id: backend

        onConfigLoaded: function(cfg) {
            page._loading = true;
            enablePlasma.checked = cfg.enable_plasma !== false;
            enableFlatpakKde.checked = cfg.enable_flatpak_kde !== false;
            enableGtk4.checked = cfg.enable_gtk4 !== false;
            enablePywalfox.checked = cfg.enable_pywalfox !== false;
            enableFirefoxChrome.checked = cfg.enable_firefox_chrome === true;
            var ffIdx = page._firefoxThemeValues.indexOf(cfg.firefox_chrome_theme || "auto");
            firefoxChromeTheme.currentIndex = ffIdx >= 0 ? ffIdx : 0;
            enableVesktop.checked = cfg.enable_vesktop !== false;
            enableFluxer.checked = cfg.enable_fluxer !== false;
            enableEmacs.checked = cfg.enable_emacs !== false;
            enableGhostty.checked = cfg.enable_ghostty !== false;
            enableKonsole.checked = cfg.enable_konsole !== false;
            enableKwi.checked = cfg.enable_kwi !== false;
            enableKate.checked = cfg.enable_kate !== false;
            enableGodot.checked = cfg.enable_godot !== false;
            enableAseprite.checked = cfg.enable_aseprite !== false;
            page._loading = false;
        }

        onConfigSaved: function(ok, errorText) {
            page._errorText = ok ? "" : errorText;
        }
    }

    Component.onCompleted: backend.loadConfig()

    Kirigami.FormLayout {
        Kirigami.InlineMessage {
            Layout.fillWidth: true
            type: Kirigami.MessageType.Error
            text: page._errorText
            visible: page._errorText.length > 0
            showCloseButton: true
            onVisibleChanged: {
                if (!visible) {
                    page._errorText = "";
                }
            }
        }

        QQC2.CheckBox {
            id: enablePlasma
            Kirigami.FormData.label: i18n("Desktop:")
            text: i18n("KDE Plasma 6 color scheme")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enableFlatpakKde
            text: i18n("Flatpak KDE / Qt apps")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enableGtk4
            text: i18n("GTK4 & portal dark/light mode")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enablePywalfox
            Kirigami.FormData.label: i18n("Browser & Chat:")
            text: i18n("Firefox (Pywalfox)")
            onToggled: page._markDirty()
        }

        RowLayout {
            spacing: Kirigami.Units.smallSpacing

            QQC2.CheckBox {
                id: enableFirefoxChrome
                text: i18n("Firefox (userChrome theme)")
                onToggled: page._markDirty()
            }

            QQC2.ComboBox {
                id: firefoxChromeTheme
                enabled: enableFirefoxChrome.checked
                model: [
                    i18n("Auto (follow KDE style)"),
                    i18n("Breeze"),
                    i18n("Oxygen")
                ]
                onActivated: page._markDirty()
            }
        }

        QQC2.CheckBox {
            id: enableVesktop
            text: i18n("Vesktop / Vencord")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enableFluxer
            text: i18n("Fluxer")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enableEmacs
            Kirigami.FormData.label: i18n("Editors & Terminals:")
            text: i18n("Emacs / Doom Emacs")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enableGhostty
            text: i18n("Ghostty")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enableKonsole
            text: i18n("Konsole")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enableKwi
            text: i18n("Kwi")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enableKate
            text: i18n("Kate / KSyntaxHighlighting")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enableGodot
            text: i18n("Godot Editor")
            onToggled: page._markDirty()
        }

        QQC2.CheckBox {
            id: enableAseprite
            text: i18n("Aseprite")
            onToggled: page._markDirty()
        }
    }
}
