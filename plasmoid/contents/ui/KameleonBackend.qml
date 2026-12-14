import QtQuick
import org.kde.plasma.plasma5support as Plasma5Support

Item {
    id: backend

    property bool busy: false
    property bool cliAvailable: true
    property string errorMessage: ""
    property string daemonAction: ""
    readonly property bool daemonBusy: daemonAction.length > 0
    property string daemonNotice: ""

    property string version: ""
    property string source: "preset"
    property string activePreset: ""
    property string activeWallpaper: ""
    property string detectedWallpaper: ""
    property string mode: "dark"
    property string activeSlot: "A"
    property string activeScheme: "Kameleon_A"
    property bool autoWallpaper: false
    property real darkColorMultiplier: 1.0
    property real lightColorMultiplier: 1.0
    property bool daemonRunning: false
    property bool serviceInstalled: false
    property string configDir: ""

    property var presets: []
    property var configData: ({})

    property int _cmdSeq: 0
    property var _pending: ({})

    signal configLoaded(var cfg)
    signal configSaved(bool ok, string errorText)

    function shellQuote(value) {
        return "'" + String(value).replace(/'/g, "'\\''") + "'";
    }

    function _run(args, kind, isMutation) {
        _cmdSeq += 1;
        const seq = _cmdSeq;
        // include a unique trailing shell comment so identical back-to-back commands never collide
        const cmd = "sh -c " + shellQuote("PATH=\"$HOME/.local/bin:$PATH\" exec kameleon " + args) + " # " + seq;

        const nextPending = Object.assign({}, _pending);
        nextPending[cmd] = { kind: kind, isMutation: Boolean(isMutation) };
        _pending = nextPending;

        if (isMutation) {
            busy = true;
            errorMessage = "";
        }
        execSource.connectSource(cmd);
    }

    function refreshStatus() {
        _run("status --json", "status", false);
    }

    function refreshPresets() {
        _run("list --json", "list", false);
    }

    function refreshAll() {
        refreshStatus();
        refreshPresets();
    }

    function loadConfig() {
        _run("config show --json", "config_show", false);
    }

    function saveConfig(updates) {
        const jsonArg = shellQuote(JSON.stringify(updates));
        _run("config set --json " + jsonArg, "config_set", true);
    }

    function applyPreset(name) {
        _run("preset " + shellQuote(name), "action", true);
    }

    function setMode(targetMode) {
        _run("mode " + shellQuote(targetMode), "action", true);
    }

    function toggleMode() {
        setMode("toggle");
    }

    function setAutoWallpaper(enabled) {
        _run("auto " + (enabled ? "on" : "off"), "action", true);
    }

    function setColorMultiplier(value, targetMode) {
        const rounded = Math.round(Number(value) * 100) / 100;
        const resolvedMode = targetMode || mode || "dark";
        const payload = {};
        if (resolvedMode === "light") {
            lightColorMultiplier = rounded;
            payload["light_color_multiplier"] = rounded;
        } else {
            darkColorMultiplier = rounded;
            payload["dark_color_multiplier"] = rounded;
        }
        saveConfig(payload);
    }

    function toggleAutoWallpaper() {
        _run("auto toggle", "action", true);
    }

    function applyActiveWallpaper() {
        _run("wallpaper", "action", true);
    }

    function applyWallpaperPath(filePath) {
        const cleaned = String(filePath).replace(/^file:\/\//, "");
        _run("wallpaper " + shellQuote(cleaned), "action", true);
    }

    function daemonControl(action) {
        if (action === "start") {
            daemonAction = "starting";
        } else if (action === "restart") {
            daemonAction = "restarting";
        } else if (action === "stop") {
            daemonAction = "stopping";
        } else {
            daemonAction = action;
        }
        daemonNotice = "";
        _run("daemon " + shellQuote(action), "daemon_" + action, true);
    }

    Timer {
        id: daemonNoticeTimer
        interval: 2500
        repeat: false
        onTriggered: backend.daemonNotice = ""
    }

    Timer {
        id: daemonFollowupTimer
        interval: 500
        repeat: false
        onTriggered: backend.refreshStatus()
    }

    function activeDisplayName() {
        if (source === "preset" && activePreset.length > 0) {
            for (let i = 0; i < presets.length; i++) {
                if (presets[i].name === activePreset) {
                    return presets[i].display_name;
                }
            }
            return activePreset;
        }
        if (source === "wallpaper" && activeWallpaper.length > 0) {
            const parts = activeWallpaper.split("/");
            return parts[parts.length - 1] || activeWallpaper;
        }
        return i18n("No theme applied");
    }

    function detectedWallpaperName() {
        if (!detectedWallpaper || detectedWallpaper.length === 0) {
            return i18n("No Plasma wallpaper detected");
        }
        const parts = detectedWallpaper.split("/");
        return parts[parts.length - 1] || detectedWallpaper;
    }

    Plasma5Support.DataSource {
        id: execSource
        engine: "executable"
        connectedSources: []

        onNewData: function(sourceName, data) {
            const meta = backend._pending[sourceName];
            const stdout = (data["stdout"] || "").trim();
            const stderr = (data["stderr"] || "").trim();
            const exitCode = data["exit code"] !== undefined ? data["exit code"] : 0;

            execSource.disconnectSource(sourceName);

            const nextPending = Object.assign({}, backend._pending);
            delete nextPending[sourceName];
            backend._pending = nextPending;

            let stillBusy = false;
            for (const key in backend._pending) {
                if (backend._pending[key].isMutation) {
                    stillBusy = true;
                    break;
                }
            }
            backend.busy = stillBusy;

            if (!meta) {
                return;
            }

            if (exitCode === 127) {
                backend.cliAvailable = false;
                backend.errorMessage = i18n("kameleon CLI not found in PATH or ~/.local/bin");
                return;
            }
            backend.cliAvailable = true;

            if (exitCode !== 0) {
                const msg = stderr || stdout || i18n("kameleon command failed (exit %1)", exitCode);
                if (meta.kind && meta.kind.startsWith("daemon_")) {
                    backend.daemonAction = "";
                }
                if (meta.kind === "config_set") {
                    backend.configSaved(false, msg);
                } else {
                    backend.errorMessage = msg;
                }
                return;
            }

            if (meta.kind === "status") {
                try {
                    const parsed = JSON.parse(stdout);
                    backend.version = parsed.version || "";
                    backend.source = parsed.source || "preset";
                    backend.activePreset = parsed.preset || "";
                    backend.activeWallpaper = parsed.wallpaper || "";
                    backend.detectedWallpaper = parsed.detected_wallpaper || "";
                    backend.mode = parsed.mode || "dark";
                    backend.activeSlot = parsed.active_slot || "A";
                    backend.activeScheme = parsed.active_scheme || "Kameleon_A";
                    backend.autoWallpaper = Boolean(parsed.auto_wallpaper);
                    if (parsed.dark_color_multiplier !== undefined) {
                        backend.darkColorMultiplier = Number(parsed.dark_color_multiplier);
                    }
                    if (parsed.light_color_multiplier !== undefined) {
                        backend.lightColorMultiplier = Number(parsed.light_color_multiplier);
                    }
                    backend.daemonRunning = Boolean(parsed.daemon_running);
                    backend.serviceInstalled = Boolean(parsed.service_installed);
                    backend.configDir = parsed.config_dir || "";
                } catch (e) {
                    backend.errorMessage = i18n("Failed to parse kameleon status output");
                }
                return;
            }

            if (meta.kind === "list") {
                try {
                    const parsed = JSON.parse(stdout);
                    if (Array.isArray(parsed)) {
                        backend.presets = parsed;
                    }
                } catch (e) {
                    backend.errorMessage = i18n("Failed to parse kameleon preset list");
                }
                return;
            }

            if (meta.kind === "config_show") {
                try {
                    const parsed = JSON.parse(stdout);
                    backend.configData = parsed;
                    backend.configLoaded(parsed);
                } catch (e) {
                    backend.errorMessage = i18n("Failed to parse kameleon config");
                }
                return;
            }

            if (meta.kind === "config_set") {
                backend.configSaved(true, "");
                backend.loadConfig();
                backend.refreshStatus();
                return;
            }

            if (meta.kind && meta.kind.startsWith("daemon_")) {
                backend.daemonAction = "";
                if (meta.kind === "daemon_start") {
                    backend.daemonRunning = true;
                    backend.daemonNotice = i18n("Daemon started");
                } else if (meta.kind === "daemon_restart") {
                    backend.daemonRunning = true;
                    backend.daemonNotice = i18n("Daemon restarted");
                } else if (meta.kind === "daemon_stop") {
                    backend.daemonRunning = false;
                    backend.daemonNotice = i18n("Daemon stopped");
                }
                daemonNoticeTimer.restart();
                backend.refreshStatus();
                daemonFollowupTimer.restart();
                return;
            }

            if (meta.kind === "action") {
                backend.refreshStatus();
            }
        }
    }
}
