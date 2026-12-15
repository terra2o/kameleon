import QtQuick
import org.kde.plasma.configuration

ConfigModel {
    ConfigCategory {
        name: i18n("General")
        icon: "preferences-system"
        source: "config/ConfigGeneral.qml"
    }
    ConfigCategory {
        name: i18n("Wallpapers")
        icon: "preferences-desktop-wallpaper"
        source: "config/ConfigWallpapers.qml"
    }
    ConfigCategory {
        name: i18n("Styles")
        icon: "preferences-desktop-theme"
        source: "config/ConfigStyles.qml"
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
