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
    property var _schemes: [
        "scheme-tonal-spot",
        "scheme-vibrant",
        "scheme-expressive",
        "scheme-fidelity",
        "scheme-content",
        "scheme-fruit-salad",
        "scheme-monochrome",
        "scheme-neutral",
        "scheme-rainbow"
    ]

    function saveConfig() {
        backend.saveConfig({
            matugen_scheme: schemeCombo.currentText,
            matugen_source_color_index: colorIndexSpin.value,
            more_contrast: moreContrastCheck.checked,
            dark_color_multiplier: Math.round(darkColorSlider.value * 100) / 100,
            light_color_multiplier: Math.round(lightColorSlider.value * 100) / 100,
            debounce_ms: debounceSpin.value
        });
    }

    KameleonBackend {
        id: backend

        onConfigLoaded: function(cfg) {
            page._loading = true;
            if (cfg._meta && Array.isArray(cfg._meta.matugen_schemes) && cfg._meta.matugen_schemes.length > 0) {
                page._schemes = cfg._meta.matugen_schemes;
            }
            const idx = page._schemes.indexOf(cfg.matugen_scheme || "scheme-tonal-spot");
            schemeCombo.currentIndex = idx >= 0 ? idx : 0;
            colorIndexSpin.value = cfg.matugen_source_color_index !== undefined ? cfg.matugen_source_color_index : 0;
            moreContrastCheck.checked = cfg.more_contrast === true;
            darkColorSlider.value = cfg.dark_color_multiplier !== undefined ? Number(cfg.dark_color_multiplier) : 1.0;
            lightColorSlider.value = cfg.light_color_multiplier !== undefined ? Number(cfg.light_color_multiplier) : 1.0;
            debounceSpin.value = cfg.debounce_ms !== undefined ? cfg.debounce_ms : 300;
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

        QQC2.ComboBox {
            id: schemeCombo
            Kirigami.FormData.label: i18n("Matugen scheme:")
            model: page._schemes
            onActivated: {
                if (!page._loading) {
                    page.configurationChanged();
                }
            }
        }

        QQC2.SpinBox {
            id: colorIndexSpin
            Kirigami.FormData.label: i18n("Source color index:")
            from: 0
            to: 4
            onValueModified: {
                if (!page._loading) {
                    page.configurationChanged();
                }
            }
        }

        QQC2.CheckBox {
            id: moreContrastCheck
            Kirigami.FormData.label: i18n("Contrast:")
            text: i18n("More contrast")
            onToggled: {
                if (!page._loading) {
                    page.configurationChanged();
                }
            }
        }

        RowLayout {
            Kirigami.FormData.label: i18n("Dark mode color:")
            spacing: Kirigami.Units.smallSpacing

            QQC2.Slider {
                id: darkColorSlider
                Layout.fillWidth: true
                from: 0.0
                to: 2.0
                stepSize: 0.05
                value: 1.0
                onMoved: {
                    if (!page._loading) {
                        page.configurationChanged();
                    }
                }
            }

            QQC2.Label {
                Layout.minimumWidth: Kirigami.Units.gridUnit * 2.4
                horizontalAlignment: Text.AlignRight
                text: darkColorSlider.value.toFixed(2) + "x"
            }
        }

        RowLayout {
            Kirigami.FormData.label: i18n("Light mode color:")
            spacing: Kirigami.Units.smallSpacing

            QQC2.Slider {
                id: lightColorSlider
                Layout.fillWidth: true
                from: 0.0
                to: 2.0
                stepSize: 0.05
                value: 1.0
                onMoved: {
                    if (!page._loading) {
                        page.configurationChanged();
                    }
                }
            }

            QQC2.Label {
                Layout.minimumWidth: Kirigami.Units.gridUnit * 2.4
                horizontalAlignment: Text.AlignRight
                text: lightColorSlider.value.toFixed(2) + "x"
            }
        }

        QQC2.SpinBox {
            id: debounceSpin
            Kirigami.FormData.label: i18n("Wallpaper debounce (ms):")
            from: 50
            to: 5000
            stepSize: 50
            onValueModified: {
                if (!page._loading) {
                    page.configurationChanged();
                }
            }
        }

        QQC2.Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            font: Kirigami.Theme.smallFont
            opacity: 0.75
            text: i18n("Changes are saved directly to ~/.config/kameleon/config.json and reload the daemon automatically.")
        }
    }
}
