import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.components as PlasmaComponents3

PlasmaComponents3.ItemDelegate {
    id: delegateRoot

    required property var presetItem
    required property bool isActive

    signal applyRequested(string presetName)

    width: ListView.view ? ListView.view.width : implicitWidth
    highlighted: isActive

    onClicked: applyRequested(presetItem.name)

    contentItem: RowLayout {
        spacing: Kirigami.Units.smallSpacing * 1.5

        // 4-color palette swatch preview
        Row {
            spacing: 2
            Layout.alignment: Qt.AlignVCenter

            Repeater {
                model: [
                    delegateRoot.presetItem.swatches ? delegateRoot.presetItem.swatches.background : "#1e1e2e",
                    delegateRoot.presetItem.swatches ? delegateRoot.presetItem.swatches.primary : "#89b4fa",
                    delegateRoot.presetItem.swatches ? delegateRoot.presetItem.swatches.secondary : "#cba6f7",
                    delegateRoot.presetItem.swatches ? delegateRoot.presetItem.swatches.tertiary : "#a6e3a1"
                ]

                delegate: Rectangle {
                    required property var modelData
                    width: Math.round(Kirigami.Units.gridUnit * 0.65)
                    height: width
                    radius: width / 2
                    color: modelData || Kirigami.Theme.backgroundColor
                    border.width: 1
                    border.color: Qt.rgba(
                        Kirigami.Theme.textColor.r,
                        Kirigami.Theme.textColor.g,
                        Kirigami.Theme.textColor.b,
                        0.28
                    )
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 0

            PlasmaComponents3.Label {
                Layout.fillWidth: true
                text: delegateRoot.presetItem.display_name || delegateRoot.presetItem.name
                elide: Text.ElideRight
                font.weight: delegateRoot.isActive ? Font.DemiBold : Font.Normal
            }

            PlasmaComponents3.Label {
                Layout.fillWidth: true
                text: {
                    const modeLabel = delegateRoot.presetItem.mode === "light" ? i18n("Light") : i18n("Dark");
                    if (!delegateRoot.presetItem.builtin) {
                        return i18n("%1 · Custom", modeLabel);
                    }
                    return modeLabel;
                }
                font: Kirigami.Theme.smallFont
                opacity: 0.7
                elide: Text.ElideRight
            }
        }

        Kirigami.Icon {
            source: "checkmark-symbolic"
            implicitWidth: Kirigami.Units.iconSizes.small
            implicitHeight: Kirigami.Units.iconSizes.small
            visible: delegateRoot.isActive
            Layout.alignment: Qt.AlignVCenter
        }
    }
}
