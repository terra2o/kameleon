import QtQuick
import org.kde.plasma.configuration

ConfigModel {
    ConfigCategory {
        name: i18n("General")
        icon: "preferences-desktop-wallpaper"
        source: "config/ConfigGeneral.qml"
    }
    ConfigCategory {
        name: i18n("Targets")
        icon: "applications-other"
        source: "config/ConfigTargets.qml"
    }
    ConfigCategory {
        name: i18n("Paths & Overrides")
        icon: "folder"
        source: "config/ConfigPaths.qml"
    }
}
