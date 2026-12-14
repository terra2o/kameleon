import QtQuick
import QtQuick.Dialogs
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents3
import org.kde.plasma.extras as PlasmaExtras
import org.kde.plasma.plasmoid

PlasmaExtras.Representation {
    id: fullRoot

    required property var backend

    property string searchQuery: ""
    property string modeFilter: "all"

    implicitWidth: Kirigami.Units.gridUnit * 22
    implicitHeight: Kirigami.Units.gridUnit * 28
    Layout.preferredWidth: Kirigami.Units.gridUnit * 22
    Layout.preferredHeight: Kirigami.Units.gridUnit * 28
    Layout.minimumWidth: Kirigami.Units.gridUnit * 18
    Layout.minimumHeight: Kirigami.Units.gridUnit * 20
    collapseMarginsHint: true

    readonly property var filteredPresets: {
        const list = backend.presets || [];
        const query = searchQuery.trim().toLowerCase();
        const result = [];
        for (let i = 0; i < list.length; i++) {
            const item = list[i];
            if (modeFilter !== "all" && item.mode !== modeFilter) {
                continue;
            }
            if (query.length > 0) {
                const hay = ((item.display_name || "") + " " + (item.name || "")).toLowerCase();
                if (hay.indexOf(query) === -1) {
                    continue;
                }
            }
            result.push(item);
        }
        return result;
    }

    FileDialog {
        id: wallpaperDialog
        title: i18n("Select Wallpaper Image")
        nameFilters: [
            i18n("Images (*.png *.jpg *.jpeg *.webp *.bmp *.avif *.jxl)"),
            i18n("All Files (*)")
        ]
        onAccepted: {
            if (selectedFile) {
                backend.applyWallpaperPath(selectedFile.toString());
            }
        }
    }

    header: PlasmaExtras.PlasmoidHeading {
        contentItem: ColumnLayout {
            spacing: Kirigami.Units.smallSpacing

            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0

                    Kirigami.Heading {
                        Layout.fillWidth: true
                        level: 4
                        text: backend.activeDisplayName()
                        elide: Text.ElideRight
                    }

                    PlasmaComponents3.Label {
                        Layout.fillWidth: true
                        font: Kirigami.Theme.smallFont
                        opacity: 0.7
                        elide: Text.ElideRight
                        text: {
                            const modeLabel = backend.mode === "light" ? i18n("Light") : i18n("Dark");
                            const sourceLabel = backend.source === "wallpaper" ? i18n("Wallpaper") : i18n("Preset");
                            return i18n("%1 · %2 · %3", sourceLabel, modeLabel, backend.activeScheme);
                        }
                    }
                }

                // dark / light mode switcher
                RowLayout {
                    spacing: 2

                    PlasmaComponents3.ToolButton {
                        id: darkModeButton
                        icon.name: "weather-clear-night-symbolic"
                        checkable: true
                        autoExclusive: true
                        enabled: !fullRoot.backend.busy
                        onClicked: {
                            if (fullRoot.backend.mode !== "dark") {
                                fullRoot.backend.setMode("dark");
                            }
                        }
                        PlasmaComponents3.ToolTip.text: i18n("Dark mode")
                        PlasmaComponents3.ToolTip.visible: hovered
                        PlasmaComponents3.ToolTip.delay: Kirigami.Units.toolTipDelay

                        Binding on checked {
                            value: fullRoot.backend.mode === "dark"
                        }
                    }

                    PlasmaComponents3.ToolButton {
                        id: lightModeButton
                        icon.name: "weather-clear-symbolic"
                        checkable: true
                        autoExclusive: true
                        enabled: !fullRoot.backend.busy
                        onClicked: {
                            if (fullRoot.backend.mode !== "light") {
                                fullRoot.backend.setMode("light");
                            }
                        }
                        PlasmaComponents3.ToolTip.text: i18n("Light mode")
                        PlasmaComponents3.ToolTip.visible: hovered
                        PlasmaComponents3.ToolTip.delay: Kirigami.Units.toolTipDelay

                        Binding on checked {
                            value: fullRoot.backend.mode === "light"
                        }
                    }
                }

                PlasmaComponents3.ToolButton {
                    icon.name: "configure-symbolic"
                    onClicked: {
                        const action = Plasmoid.internalAction("configure");
                        if (action) {
                            action.trigger();
                        }
                    }
                    PlasmaComponents3.ToolTip.text: i18n("Configure Kameleon...")
                    PlasmaComponents3.ToolTip.visible: hovered
                    PlasmaComponents3.ToolTip.delay: Kirigami.Units.toolTipDelay
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing

                Kirigami.SearchField {
                    id: searchField
                    Layout.fillWidth: true
                    placeholderText: i18n("Search presets...")
                    onTextChanged: fullRoot.searchQuery = text
                }

                RowLayout {
                    spacing: 0

                    PlasmaComponents3.ToolButton {
                        text: i18n("All")
                        checkable: true
                        autoExclusive: true
                        checked: fullRoot.modeFilter === "all"
                        onClicked: fullRoot.modeFilter = "all"
                    }

                    PlasmaComponents3.ToolButton {
                        text: i18n("Dark")
                        checkable: true
                        autoExclusive: true
                        checked: fullRoot.modeFilter === "dark"
                        onClicked: fullRoot.modeFilter = "dark"
                    }

                    PlasmaComponents3.ToolButton {
                        text: i18n("Light")
                        checkable: true
                        autoExclusive: true
                        checked: fullRoot.modeFilter === "light"
                        onClicked: fullRoot.modeFilter = "light"
                    }
                }
            }
        }
    }

    contentItem: ColumnLayout {
        spacing: 0

        Kirigami.InlineMessage {
            Layout.fillWidth: true
            Layout.margins: Kirigami.Units.smallSpacing
            type: Kirigami.MessageType.Error
            text: backend.errorMessage
            visible: backend.errorMessage.length > 0
            showCloseButton: true
            onVisibleChanged: {
                if (!visible && backend.errorMessage.length > 0) {
                    backend.errorMessage = "";
                }
            }
        }

        // wallpaper and auto-wallpaper controls
        ColumnLayout {
            Layout.fillWidth: true
            Layout.leftMargin: Kirigami.Units.largeSpacing
            Layout.rightMargin: Kirigami.Units.largeSpacing
            Layout.topMargin: Kirigami.Units.smallSpacing
            Layout.bottomMargin: Kirigami.Units.smallSpacing
            spacing: Kirigami.Units.smallSpacing

            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing

                Kirigami.Icon {
                    source: "preferences-desktop-wallpaper-symbolic"
                    implicitWidth: Kirigami.Units.iconSizes.smallMedium
                    implicitHeight: Kirigami.Units.iconSizes.smallMedium
                }

                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 0

                    PlasmaComponents3.Label {
                        Layout.fillWidth: true
                        text: i18n("Auto-Wallpaper")
                        elide: Text.ElideRight
                    }

                    PlasmaComponents3.Label {
                        Layout.fillWidth: true
                        text: backend.detectedWallpaperName()
                        font: Kirigami.Theme.smallFont
                        opacity: 0.7
                        elide: Text.ElideRight
                    }
                }

                PlasmaComponents3.Switch {
                    checked: backend.autoWallpaper
                    enabled: !backend.busy
                    onToggled: backend.setAutoWallpaper(checked)
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing

                PlasmaComponents3.Button {
                    Layout.fillWidth: true
                    text: i18n("Active Wallpaper")
                    icon.name: "view-refresh-symbolic"
                    enabled: !backend.busy
                    onClicked: backend.applyActiveWallpaper()
                }

                PlasmaComponents3.Button {
                    Layout.fillWidth: true
                    text: i18n("Pick Image...")
                    icon.name: "document-open-symbolic"
                    enabled: !backend.busy
                    onClicked: wallpaperDialog.open()
                }
            }

            // color saturation multiplier for the active mode
            RowLayout {
                Layout.fillWidth: true
                spacing: Kirigami.Units.smallSpacing

                PlasmaComponents3.Label {
                    text: i18n("Color:")
                    font: Kirigami.Theme.smallFont
                }

                PlasmaComponents3.Slider {
                    id: colorSlider
                    Layout.fillWidth: true
                    from: 0.0
                    to: 2.0
                    stepSize: 0.05
                    enabled: !fullRoot.backend.busy

                    property bool _pendingCommit: false

                    Binding on value {
                        value: fullRoot.backend.mode === "light"
                            ? fullRoot.backend.lightColorMultiplier
                            : fullRoot.backend.darkColorMultiplier
                        when: !colorSlider.pressed && !colorSlider._pendingCommit
                    }

                    Timer {
                        id: colorCommitTimer
                        interval: 180
                        repeat: false
                        onTriggered: {
                            colorSlider._pendingCommit = false;
                            fullRoot.backend.setColorMultiplier(colorSlider.value, fullRoot.backend.mode);
                        }
                    }

                    onMoved: {
                        _pendingCommit = true;
                        if (!pressed) {
                            colorCommitTimer.restart();
                        }
                    }

                    onPressedChanged: {
                        if (!pressed && _pendingCommit) {
                            colorCommitTimer.stop();
                            _pendingCommit = false;
                            fullRoot.backend.setColorMultiplier(value, fullRoot.backend.mode);
                        }
                    }
                }

                PlasmaComponents3.Label {
                    Layout.minimumWidth: Kirigami.Units.gridUnit * 2.2
                    horizontalAlignment: Text.AlignRight
                    font: Kirigami.Theme.smallFont
                    opacity: 0.8
                    text: colorSlider.value.toFixed(2) + "x"
                }

                PlasmaComponents3.ToolButton {
                    icon.name: "edit-undo-symbolic"
                    visible: Math.abs(colorSlider.value - 1.0) > 0.005
                    enabled: !fullRoot.backend.busy
                    onClicked: {
                        colorCommitTimer.stop();
                        colorSlider._pendingCommit = false;
                        fullRoot.backend.setColorMultiplier(1.0, fullRoot.backend.mode);
                    }
                    PlasmaComponents3.ToolTip.text: i18n("Reset to 1.00x")
                    PlasmaComponents3.ToolTip.visible: hovered
                    PlasmaComponents3.ToolTip.delay: Kirigami.Units.toolTipDelay
                }
            }
        }

        Kirigami.Separator {
            Layout.fillWidth: true
        }

        // searchable preset list
        PlasmaComponents3.ScrollView {
            id: presetScrollView
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: Kirigami.Units.gridUnit * 10
            PlasmaComponents3.ScrollBar.horizontal.policy: PlasmaComponents3.ScrollBar.AlwaysOff
            contentWidth: availableWidth

            contentItem: ListView {
                id: presetList
                clip: true
                model: fullRoot.filteredPresets
                currentIndex: -1

                delegate: PresetDelegate {
                    required property var modelData
                    width: presetList.width
                    presetItem: modelData
                    isActive: fullRoot.backend.source === "preset" && fullRoot.backend.activePreset === modelData.name
                    enabled: !fullRoot.backend.busy
                    onApplyRequested: function(name) {
                        fullRoot.backend.applyPreset(name);
                    }
                }

                Kirigami.PlaceholderMessage {
                    anchors.centerIn: parent
                    width: parent.width - Kirigami.Units.largeSpacing * 4
                    visible: presetList.count === 0
                    icon.name: fullRoot.backend.cliAvailable ? "edit-none" : "dialog-error-symbolic"
                    text: fullRoot.backend.cliAvailable
                        ? i18n("No matching presets")
                        : i18n("kameleon CLI not found")
                    explanation: fullRoot.backend.cliAvailable
                        ? i18n("Try a different search term or mode filter.")
                        : i18n("Install kameleon and ensure it is in PATH or ~/.local/bin.")
                }
            }
        }
    }

    footer: PlasmaExtras.PlasmoidHeading {
        position: PlasmaExtras.PlasmoidHeading.Footer

        contentItem: RowLayout {
            spacing: Kirigami.Units.smallSpacing

            PlasmaComponents3.BusyIndicator {
                visible: fullRoot.backend.daemonBusy
                running: visible
                Layout.preferredWidth: Kirigami.Units.iconSizes.small
                Layout.preferredHeight: Kirigami.Units.iconSizes.small
                Layout.alignment: Qt.AlignVCenter
            }

            Rectangle {
                visible: !fullRoot.backend.daemonBusy
                Layout.preferredWidth: Math.round(Kirigami.Units.gridUnit * 0.5)
                Layout.preferredHeight: Layout.preferredWidth
                radius: Layout.preferredWidth / 2
                color: fullRoot.backend.daemonRunning
                    ? Kirigami.Theme.positiveTextColor
                    : Kirigami.Theme.neutralTextColor
                Layout.alignment: Qt.AlignVCenter
            }

            PlasmaComponents3.Label {
                Layout.fillWidth: true
                font: Kirigami.Theme.smallFont
                elide: Text.ElideRight
                text: {
                    if (fullRoot.backend.daemonAction === "starting") {
                        return i18n("Starting daemon...");
                    }
                    if (fullRoot.backend.daemonAction === "restarting") {
                        return i18n("Restarting daemon...");
                    }
                    if (fullRoot.backend.daemonAction === "stopping") {
                        return i18n("Stopping daemon...");
                    }
                    if (fullRoot.backend.daemonNotice.length > 0) {
                        return fullRoot.backend.daemonNotice;
                    }
                    return fullRoot.backend.daemonRunning ? i18n("Daemon running") : i18n("Daemon stopped");
                }
            }

            PlasmaComponents3.ToolButton {
                visible: !fullRoot.backend.daemonRunning
                text: i18n("Start")
                icon.name: "media-playback-start-symbolic"
                display: PlasmaComponents3.AbstractButton.TextBesideIcon
                enabled: !fullRoot.backend.daemonBusy
                onClicked: fullRoot.backend.daemonControl("start")
            }

            PlasmaComponents3.ToolButton {
                visible: fullRoot.backend.daemonRunning
                text: i18n("Restart")
                icon.name: "view-refresh-symbolic"
                display: PlasmaComponents3.AbstractButton.TextBesideIcon
                enabled: !fullRoot.backend.daemonBusy
                onClicked: fullRoot.backend.daemonControl("restart")
            }

            PlasmaComponents3.ToolButton {
                visible: fullRoot.backend.daemonRunning
                text: i18n("Stop")
                icon.name: "media-playback-stop-symbolic"
                display: PlasmaComponents3.AbstractButton.TextBesideIcon
                enabled: !fullRoot.backend.daemonBusy
                onClicked: fullRoot.backend.daemonControl("stop")
            }
        }
    }
}
