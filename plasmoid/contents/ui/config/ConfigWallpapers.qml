import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Dialogs
import QtQuick.Layouts
import org.kde.kcmutils as KCM
import org.kde.kirigami as Kirigami
import ".."

KCM.SimpleKCM {
    id: page

    signal configurationChanged()

    property bool _loading: true
    property string _errorText: ""

    function _emptyToNull(text) {
        const trimmed = (text || "").trim();
        return trimmed.length > 0 ? trimmed : null;
    }

    function _urlToPath(fileUrl) {
        const raw = String(fileUrl || "").replace(/^file:\/\//, "");
        try {
            return decodeURIComponent(raw);
        } catch (e) {
            return raw;
        }
    }

    function _markDirty() {
        if (!_loading) {
            configurationChanged();
        }
    }

    function saveConfig() {
        backend.saveConfig({
            enable_wallpaper_switcher: enableSwitcher.checked,
            dark_wallpaper: _emptyToNull(darkPath.text),
            light_wallpaper: _emptyToNull(lightPath.text)
        });
    }

    KameleonBackend {
        id: backend

        onConfigLoaded: function(cfg) {
            page._loading = true;
            enableSwitcher.checked = cfg.enable_wallpaper_switcher !== undefined ? Boolean(cfg.enable_wallpaper_switcher) : true;
            darkPath.text = cfg.dark_wallpaper || "";
            lightPath.text = cfg.light_wallpaper || "";
            page._loading = false;
        }

        onConfigSaved: function(ok, errorText) {
            page._errorText = ok ? "" : errorText;
        }
    }

    FileDialog {
        id: darkFileDialog
        title: i18n("Select Dark Mode Wallpaper")
        nameFilters: [
            i18n("Images (*.png *.jpg *.jpeg *.webp *.bmp *.avif *.jxl)"),
            i18n("All Files (*)")
        ]
        onAccepted: {
            if (selectedFile) {
                darkPath.text = page._urlToPath(selectedFile);
                page._markDirty();
            }
        }
    }

    FileDialog {
        id: lightFileDialog
        title: i18n("Select Light Mode Wallpaper")
        nameFilters: [
            i18n("Images (*.png *.jpg *.jpeg *.webp *.bmp *.avif *.jxl)"),
            i18n("All Files (*)")
        ]
        onAccepted: {
            if (selectedFile) {
                lightPath.text = page._urlToPath(selectedFile);
                page._markDirty();
            }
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
            id: enableSwitcher
            Kirigami.FormData.label: i18n("Wallpaper switcher:")
            text: i18n("Switch desktop wallpaper automatically with light/dark mode")
            checked: true
            onToggled: page._markDirty()
        }

        RowLayout {
            Kirigami.FormData.label: i18n("Dark mode wallpaper:")
            Layout.fillWidth: true
            enabled: enableSwitcher.checked

            QQC2.TextField {
                id: darkPath
                Layout.fillWidth: true
                placeholderText: i18n("Not set")
                onTextEdited: page._markDirty()
            }

            QQC2.Button {
                icon.name: "document-open-symbolic"
                onClicked: darkFileDialog.open()
                QQC2.ToolTip.text: i18n("Browse image")
                QQC2.ToolTip.visible: hovered
            }

            QQC2.Button {
                icon.name: "edit-clear-symbolic"
                enabled: darkPath.text.trim().length > 0
                onClicked: {
                    darkPath.text = "";
                    page._markDirty();
                }
                QQC2.ToolTip.text: i18n("Clear")
                QQC2.ToolTip.visible: hovered
            }
        }

        Rectangle {
            visible: darkPath.text.trim().length > 0
            Layout.preferredWidth: Kirigami.Units.gridUnit * 12
            Layout.preferredHeight: Kirigami.Units.gridUnit * 6.75
            radius: Kirigami.Units.smallSpacing
            color: Kirigami.Theme.backgroundColor
            border.color: Kirigami.Theme.disabledTextColor
            border.width: 1
            clip: true
            opacity: enableSwitcher.checked ? 1.0 : 0.45

            Image {
                anchors.fill: parent
                anchors.margins: 1
                source: darkPath.text.trim().length > 0 ? ("file://" + darkPath.text.trim()) : ""
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                cache: false
            }
        }

        RowLayout {
            Kirigami.FormData.label: i18n("Light mode wallpaper:")
            Layout.fillWidth: true
            enabled: enableSwitcher.checked

            QQC2.TextField {
                id: lightPath
                Layout.fillWidth: true
                placeholderText: i18n("Not set")
                onTextEdited: page._markDirty()
            }

            QQC2.Button {
                icon.name: "document-open-symbolic"
                onClicked: lightFileDialog.open()
                QQC2.ToolTip.text: i18n("Browse image")
                QQC2.ToolTip.visible: hovered
            }

            QQC2.Button {
                icon.name: "edit-clear-symbolic"
                enabled: lightPath.text.trim().length > 0
                onClicked: {
                    lightPath.text = "";
                    page._markDirty();
                }
                QQC2.ToolTip.text: i18n("Clear")
                QQC2.ToolTip.visible: hovered
            }
        }

        Rectangle {
            visible: lightPath.text.trim().length > 0
            Layout.preferredWidth: Kirigami.Units.gridUnit * 12
            Layout.preferredHeight: Kirigami.Units.gridUnit * 6.75
            radius: Kirigami.Units.smallSpacing
            color: Kirigami.Theme.backgroundColor
            border.color: Kirigami.Theme.disabledTextColor
            border.width: 1
            clip: true
            opacity: enableSwitcher.checked ? 1.0 : 0.45

            Image {
                anchors.fill: parent
                anchors.margins: 1
                source: lightPath.text.trim().length > 0 ? ("file://" + lightPath.text.trim()) : ""
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                cache: false
            }
        }

        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            font: Kirigami.Theme.smallFont
            opacity: 0.75
            text: i18n("Saved to ~/.config/kameleon/config.json. Updating the wallpaper for the active mode applies it immediately.")
        }
    }
}
