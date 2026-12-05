import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid

MouseArea {
    id: compactRoot

    required property var backend
    required property var plasmoidItem

    Layout.minimumWidth: Kirigami.Units.iconSizes.small
    Layout.minimumHeight: Kirigami.Units.iconSizes.small
    Layout.preferredWidth: Layout.minimumWidth
    Layout.preferredHeight: Layout.minimumHeight

    acceptedButtons: Qt.LeftButton | Qt.MiddleButton
    hoverEnabled: true

    onClicked: function(mouse) {
        if (mouse.button === Qt.MiddleButton) {
            backend.toggleMode();
        } else {
            plasmoidItem.expanded = !plasmoidItem.expanded;
        }
    }

    Kirigami.Icon {
        anchors.fill: parent
        source: Plasmoid.icon || "preferences-desktop-color-symbolic"
        active: compactRoot.containsMouse
        roundToIconSize: false
    }
}
