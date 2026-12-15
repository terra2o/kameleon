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
    property var _applicationStyles: ["Breeze", "Fusion", "Windows"]
    property var _plasmaStyles: []
    property var _cursorThemes: []
    property var _iconThemes: []
    property var _splashScreens: ["None"]

    function _emptyToNull(text) {
        const trimmed = (text || "").trim();
        return trimmed.length > 0 ? trimmed : null;
    }

    function _markDirty() {
        if (!_loading) {
            configurationChanged();
        }
    }

    function saveConfig() {
        backend.saveConfig({
            enable_style_switcher: enableStyleSwitcher.checked,
            dark_application_style: _emptyToNull(darkAppRow.value),
            light_application_style: _emptyToNull(lightAppRow.value),
            dark_plasma_style: _emptyToNull(darkPlasmaRow.value),
            light_plasma_style: _emptyToNull(lightPlasmaRow.value),
            dark_cursor_theme: _emptyToNull(darkCursorRow.value),
            light_cursor_theme: _emptyToNull(lightCursorRow.value),
            dark_icon_theme: _emptyToNull(darkIconRow.value),
            light_icon_theme: _emptyToNull(lightIconRow.value),
            dark_splash_screen: _emptyToNull(darkSplashRow.value),
            light_splash_screen: _emptyToNull(lightSplashRow.value)
        });
    }

    component StyleRow: RowLayout {
        id: row
        property var suggestions: []
        property string value: ""

        function setValue(nextVal) {
            const cleaned = nextVal || "";
            const idx = suggestions.indexOf(cleaned);
            combo.currentIndex = idx >= 0 ? idx : -1;
            combo.editText = cleaned;
            row.value = cleaned;
        }

        Layout.fillWidth: true
        enabled: enableStyleSwitcher.checked

        QQC2.ComboBox {
            id: combo
            Layout.fillWidth: true
            editable: true
            model: row.suggestions
            currentIndex: -1
            onActivated: function(index) {
                row.value = textAt(index);
                page._markDirty();
            }
            onEditTextChanged: {
                if (row.value !== editText) {
                    row.value = editText;
                    page._markDirty();
                }
            }
            Component.onCompleted: {
                if (contentItem && contentItem.hasOwnProperty("placeholderText")) {
                    contentItem.placeholderText = i18n("Not set (keep current)");
                }
            }
        }

        QQC2.Button {
            icon.name: "edit-clear-symbolic"
            enabled: row.value.trim().length > 0
            onClicked: {
                row.setValue("");
                page._markDirty();
            }
            QQC2.ToolTip.text: i18n("Clear")
            QQC2.ToolTip.visible: hovered
        }
    }

    KameleonBackend {
        id: backend

        onConfigLoaded: function(cfg) {
            page._loading = true;
            if (cfg._meta) {
                if (Array.isArray(cfg._meta.application_styles)) {
                    page._applicationStyles = cfg._meta.application_styles;
                }
                if (Array.isArray(cfg._meta.plasma_styles)) {
                    page._plasmaStyles = cfg._meta.plasma_styles;
                }
                if (Array.isArray(cfg._meta.cursor_themes)) {
                    page._cursorThemes = cfg._meta.cursor_themes;
                }
                if (Array.isArray(cfg._meta.icon_themes)) {
                    page._iconThemes = cfg._meta.icon_themes;
                }
                if (Array.isArray(cfg._meta.splash_screens)) {
                    page._splashScreens = cfg._meta.splash_screens;
                }
            }

            enableStyleSwitcher.checked = cfg.enable_style_switcher !== undefined ? Boolean(cfg.enable_style_switcher) : true;
            darkAppRow.setValue(cfg.dark_application_style || "");
            darkPlasmaRow.setValue(cfg.dark_plasma_style || "");
            darkCursorRow.setValue(cfg.dark_cursor_theme || "");
            darkIconRow.setValue(cfg.dark_icon_theme || "");
            darkSplashRow.setValue(cfg.dark_splash_screen || "");

            lightAppRow.setValue(cfg.light_application_style || "");
            lightPlasmaRow.setValue(cfg.light_plasma_style || "");
            lightCursorRow.setValue(cfg.light_cursor_theme || "");
            lightIconRow.setValue(cfg.light_icon_theme || "");
            lightSplashRow.setValue(cfg.light_splash_screen || "");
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
            id: enableStyleSwitcher
            Kirigami.FormData.label: i18n("Style switcher:")
            text: i18n("Switch KDE styles automatically with light/dark mode")
            checked: true
            onToggled: page._markDirty()
        }

        Kirigami.Separator {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: i18n("Dark Mode")
        }

        StyleRow {
            id: darkAppRow
            Kirigami.FormData.label: i18n("Application style:")
            suggestions: page._applicationStyles
        }

        StyleRow {
            id: darkPlasmaRow
            Kirigami.FormData.label: i18n("Plasma style:")
            suggestions: page._plasmaStyles
        }

        StyleRow {
            id: darkCursorRow
            Kirigami.FormData.label: i18n("Cursor theme:")
            suggestions: page._cursorThemes
        }

        StyleRow {
            id: darkIconRow
            Kirigami.FormData.label: i18n("Icon theme:")
            suggestions: page._iconThemes
        }

        StyleRow {
            id: darkSplashRow
            Kirigami.FormData.label: i18n("Splash screen:")
            suggestions: page._splashScreens
        }

        Kirigami.Separator {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: i18n("Light Mode")
        }

        StyleRow {
            id: lightAppRow
            Kirigami.FormData.label: i18n("Application style:")
            suggestions: page._applicationStyles
        }

        StyleRow {
            id: lightPlasmaRow
            Kirigami.FormData.label: i18n("Plasma style:")
            suggestions: page._plasmaStyles
        }

        StyleRow {
            id: lightCursorRow
            Kirigami.FormData.label: i18n("Cursor theme:")
            suggestions: page._cursorThemes
        }

        StyleRow {
            id: lightIconRow
            Kirigami.FormData.label: i18n("Icon theme:")
            suggestions: page._iconThemes
        }

        StyleRow {
            id: lightSplashRow
            Kirigami.FormData.label: i18n("Splash screen:")
            suggestions: page._splashScreens
        }

        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            font: Kirigami.Theme.smallFont
            opacity: 0.75
            text: i18n("Leave any field empty to keep it unchanged. Disable the style switcher to preserve whatever styles you already set in System Settings.")
        }
    }
}
