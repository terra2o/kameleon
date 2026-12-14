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
    property string _presetsDir: ""
    property string _defaultTemplatesDir: ""

    function _emptyToNull(text) {
        const trimmed = (text || "").trim();
        return trimmed.length > 0 ? trimmed : null;
    }

    function saveConfig() {
        backend.saveConfig({
            emacs_theme_path: _emptyToNull(emacsPath.text),
            vesktop_theme_path: _emptyToNull(vesktopPath.text),
            fluxer_theme_path: _emptyToNull(fluxerPath.text),
            ghostty_theme_path: _emptyToNull(ghosttyPath.text),
            konsole_scheme_path: _emptyToNull(konsolePath.text),
            kwi_scheme_path: _emptyToNull(kwiPath.text),
            kate_theme_path: _emptyToNull(katePath.text),
            godot_config_dir: _emptyToNull(godotPath.text),
            aseprite_theme_dir: _emptyToNull(asepritePath.text),
            templates_dir: _emptyToNull(templatesDir.text)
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
            emacsPath.text = cfg.emacs_theme_path || "";
            vesktopPath.text = cfg.vesktop_theme_path || "";
            fluxerPath.text = cfg.fluxer_theme_path || "";
            ghosttyPath.text = cfg.ghostty_theme_path || "";
            konsolePath.text = cfg.konsole_scheme_path || "";
            kwiPath.text = cfg.kwi_scheme_path || "";
            katePath.text = cfg.kate_theme_path || "";
            godotPath.text = cfg.godot_config_dir || "";
            asepritePath.text = cfg.aseprite_theme_dir || "";
            templatesDir.text = cfg.templates_dir || "";
            if (cfg._meta) {
                page._presetsDir = cfg._meta.presets_dir || "";
                page._defaultTemplatesDir = cfg._meta.default_templates_dir || "";
            }
            page._loading = false;
        }

        onConfigSaved: function(ok, errorText) {
            page._errorText = ok ? "" : errorText;
        }
    }

    FolderDialog {
        id: templatesFolderDialog
        title: i18n("Select Custom Templates Directory")
        onAccepted: {
            if (selectedFolder) {
                templatesDir.text = selectedFolder.toString().replace(/^file:\/\//, "");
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

        QQC2.TextField {
            id: emacsPath
            Kirigami.FormData.label: i18n("Emacs theme path:")
            Layout.fillWidth: true
            placeholderText: i18n("Default")
            onTextEdited: page._markDirty()
        }

        QQC2.TextField {
            id: vesktopPath
            Kirigami.FormData.label: i18n("Vesktop theme path:")
            Layout.fillWidth: true
            placeholderText: i18n("Default")
            onTextEdited: page._markDirty()
        }

        QQC2.TextField {
            id: fluxerPath
            Kirigami.FormData.label: i18n("Fluxer theme path:")
            Layout.fillWidth: true
            placeholderText: i18n("Default")
            onTextEdited: page._markDirty()
        }

        QQC2.TextField {
            id: ghosttyPath
            Kirigami.FormData.label: i18n("Ghostty theme path:")
            Layout.fillWidth: true
            placeholderText: i18n("Default")
            onTextEdited: page._markDirty()
        }

        QQC2.TextField {
            id: konsolePath
            Kirigami.FormData.label: i18n("Konsole scheme path:")
            Layout.fillWidth: true
            placeholderText: i18n("Default")
            onTextEdited: page._markDirty()
        }

        QQC2.TextField {
            id: kwiPath
            Kirigami.FormData.label: i18n("Kwi scheme path:")
            Layout.fillWidth: true
            placeholderText: i18n("Default")
            onTextEdited: page._markDirty()
        }

        QQC2.TextField {
            id: katePath
            Kirigami.FormData.label: i18n("Kate theme path:")
            Layout.fillWidth: true
            placeholderText: i18n("Default")
            onTextEdited: page._markDirty()
        }

        QQC2.TextField {
            id: godotPath
            Kirigami.FormData.label: i18n("Godot config dir:")
            Layout.fillWidth: true
            placeholderText: i18n("Default")
            onTextEdited: page._markDirty()
        }

        QQC2.TextField {
            id: asepritePath
            Kirigami.FormData.label: i18n("Aseprite theme dir:")
            Layout.fillWidth: true
            placeholderText: i18n("Default")
            onTextEdited: page._markDirty()
        }

        RowLayout {
            Kirigami.FormData.label: i18n("Templates directory:")
            Layout.fillWidth: true

            QQC2.TextField {
                id: templatesDir
                Layout.fillWidth: true
                placeholderText: page._defaultTemplatesDir || i18n("Default")
                onTextEdited: page._markDirty()
            }

            QQC2.Button {
                icon.name: "document-open-folder-symbolic"
                onClicked: templatesFolderDialog.open()
                QQC2.ToolTip.text: i18n("Browse folder")
                QQC2.ToolTip.visible: hovered
            }
        }

        RowLayout {
            Kirigami.FormData.label: i18n("Customization folders:")
            spacing: Kirigami.Units.smallSpacing

            QQC2.Button {
                text: i18n("Open Presets Folder")
                icon.name: "folder-open-symbolic"
                enabled: page._presetsDir.length > 0
                onClicked: Qt.openUrlExternally("file://" + page._presetsDir)
            }

            QQC2.Button {
                text: i18n("Open Templates Folder")
                icon.name: "folder-open-symbolic"
                enabled: (templatesDir.text.trim().length > 0) || (page._defaultTemplatesDir.length > 0)
                onClicked: {
                    const target = templatesDir.text.trim().length > 0
                        ? templatesDir.text.trim()
                        : page._defaultTemplatesDir;
                    Qt.openUrlExternally("file://" + target);
                }
            }
        }
    }
}
