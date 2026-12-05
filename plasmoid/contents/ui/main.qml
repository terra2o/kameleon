import QtQuick
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasmoid

PlasmoidItem {
    id: root

    readonly property bool inPanel: [
        PlasmaCore.Types.TopEdge,
        PlasmaCore.Types.RightEdge,
        PlasmaCore.Types.BottomEdge,
        PlasmaCore.Types.LeftEdge,
    ].includes(Plasmoid.location)

    Plasmoid.icon: inPanel ? "preferences-desktop-color-symbolic" : "preferences-desktop-color"
    Plasmoid.busy: kameleonBackend.busy
    Plasmoid.status: PlasmaCore.Types.ActiveStatus

    toolTipMainText: i18n("Kameleon")
    toolTipSubText: {
        if (!kameleonBackend.cliAvailable) {
            return i18n("kameleon CLI not found");
        }
        const modeLabel = kameleonBackend.mode === "light" ? i18n("Light") : i18n("Dark");
        const autoLabel = kameleonBackend.autoWallpaper ? i18n("Auto-wallpaper on") : i18n("Auto-wallpaper off");
        return i18n("%1 (%2)\n%3 · Middle-click to toggle mode", kameleonBackend.activeDisplayName(), modeLabel, autoLabel);
    }

    KameleonBackend {
        id: kameleonBackend
    }

    Timer {
        interval: 15000
        repeat: true
        running: root.expanded
        onTriggered: kameleonBackend.refreshStatus()
    }

    Component.onCompleted: kameleonBackend.refreshAll()

    onExpandedChanged: {
        if (expanded) {
            kameleonBackend.refreshAll();
        }
    }

    Plasmoid.contextualActions: [
        PlasmaCore.Action {
            text: i18n("Toggle Dark/Light Mode")
            icon.name: kameleonBackend.mode === "dark" ? "weather-clear-symbolic" : "weather-clear-night-symbolic"
            onTriggered: kameleonBackend.toggleMode()
        },
        PlasmaCore.Action {
            text: i18n("Apply Active Wallpaper")
            icon.name: "preferences-desktop-wallpaper-symbolic"
            onTriggered: kameleonBackend.applyActiveWallpaper()
        },
        PlasmaCore.Action {
            text: kameleonBackend.autoWallpaper ? i18n("Disable Auto-Wallpaper") : i18n("Enable Auto-Wallpaper")
            icon.name: "view-refresh-symbolic"
            onTriggered: kameleonBackend.toggleAutoWallpaper()
        }
    ]

    compactRepresentation: CompactRepresentation {
        backend: kameleonBackend
        plasmoidItem: root
    }

    fullRepresentation: FullRepresentation {
        backend: kameleonBackend
    }
}
