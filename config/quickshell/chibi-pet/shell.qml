import QtQuick
import QtQuick.Dialogs as Dialogs
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

Scope {
    id: root
    property bool expanded: false
    property bool menuOpen: false
    property bool folderPickerOpen: false
    property bool searchMode: false
    property string fallbackSearchUrl: ""
    property bool historyOpen: false
    property bool resumeOpen: false
    property bool pluginsManagerOpen: false
    property bool permissionPickerOpen: false
    property string permissionMode: "default"
    property bool addPluginFormOpen: false
    property string newPluginKind: "n8n_webhook"
    property var userPlugins: []
    property var n8nState: ({installed: false, running: false, url: "http://127.0.0.1:5678"})
    property string resumeTab: "pet"
    property string resumeAgentName: "backend"
    property var resumablePetChats: []
    property var resumableBackendChats: []
    property var savedChats: []
    property var savedTurns: []
    property string historyKind: "text"
    property real voiceLevel: 0
    property int avatarSize: 112
    property string selectedAvatar: "castorice"
    readonly property string stateDirectory: (Quickshell.env("XDG_STATE_HOME")
        || (Quickshell.env("HOME") + "/.local/state")) + "/chibi-pet"
    property bool avatarAnimations: true
    readonly property bool reducedMotion: !root.avatarAnimations || Quickshell.env("CHIBI_REDUCED_MOTION") === "1"
    PersistentProperties {
        id: persisted
        reloadableId: "chibiState"
        property real px: 180
        property real py: 160
        property int screenIndex: 0
        property string targetScreenName: ""
    }
    property alias px: persisted.px
    property alias py: persisted.py
    property alias screenIndex: persisted.screenIndex
    property alias targetScreenName: persisted.targetScreenName
    readonly property var currentScreen: (Quickshell.screens && Quickshell.screens.length > root.screenIndex)
        ? Quickshell.screens[root.screenIndex]
        : (Quickshell.screens && Quickshell.screens.length > 0 ? Quickshell.screens[0] : null)

    function setScreenByName(name) {
        if (!name || !Quickshell.screens || Quickshell.screens.length === 0) return;
        for (let i = 0; i < Quickshell.screens.length; i++) {
            if (Quickshell.screens[i].name === name) {
                root.screenIndex = i;
                root.targetScreenName = name;
                return;
            }
        }
    }

    function findAdjacentScreen(curS, dir) {
        if (!Quickshell.screens || Quickshell.screens.length <= 1 || !curS) return null;
        let best = null;
        let minDiff = 999999;
        for (let i = 0; i < Quickshell.screens.length; i++) {
            let s = Quickshell.screens[i];
            if (s.name === curS.name) continue;
            if (dir === "right") {
                if (s.x >= curS.x + curS.width - 50) {
                    let dist = s.x - (curS.x + curS.width);
                    if (dist < minDiff) { minDiff = dist; best = { screen: s, index: i }; }
                }
            } else if (dir === "left") {
                if (s.x + s.width <= curS.x + 50) {
                    let dist = curS.x - (s.x + s.width);
                    if (dist < minDiff) { minDiff = dist; best = { screen: s, index: i }; }
                }
            } else if (dir === "down") {
                if (s.y >= curS.y + curS.height - 50) {
                    let dist = s.y - (curS.y + curS.height);
                    if (dist < minDiff) { minDiff = dist; best = { screen: s, index: i }; }
                }
            } else if (dir === "up") {
                if (s.y + s.height <= curS.y + 50) {
                    let dist = curS.y - (s.y + s.height);
                    if (dist < minDiff) { minDiff = dist; best = { screen: s, index: i }; }
                }
            }
        }
        return best;
    }

    function switchToScreen(idx, newPx, newPy) {
        if (!Quickshell.screens || idx < 0 || idx >= Quickshell.screens.length) return;
        root.screenIndex = idx;
        const s = Quickshell.screens[idx];
        root.targetScreenName = s.name;
        if (newPx !== undefined && newPx !== null) {
            root.px = Math.max(0, Math.min(s.width - pet.width, newPx));
        }
        if (newPy !== undefined && newPy !== null) {
            root.py = Math.max(0, Math.min(s.height - pet.height, newPy));
        }
        root.savePetPosition();
    }

    function cycleScreen() {
        if (!Quickshell.screens || Quickshell.screens.length <= 1) return;
        let nextIdx = (root.screenIndex + 1) % Quickshell.screens.length;
        root.switchToScreen(nextIdx, root.px, root.py);
    }

    function savePetPosition() {
        savePosTimer.restart();
    }

    Timer {
        id: savePosTimer
        interval: 350
        repeat: false
        onTriggered: {
            savePosProc.command = ["python3", root.daemonPath, "call", JSON.stringify({
                action: "set_pet_settings",
                changes: {
                    screen: root.currentScreen ? root.currentScreen.name : "",
                    px: Math.round(root.px),
                    py: Math.round(root.py)
                }
            })];
            savePosProc.running = true;
        }
    }
    Process { id: savePosProc }
    property string message: ""
    property string sessionStatus: "новая сессия"
    property bool supportsContinue: false
    property string currentCwd: Quickshell.env("HOME") || ""
    property var folderChoices: []
    property var presetCwds: []
    property var pendingPermission: null
    property string attachedImage: ""
    property var attachedFiles: []
    property string attachedSelectionText: ""
    property string attachedWindowClass: ""
    property string attachedWindowTitle: ""
    property bool screenShareActive: false
    property string chatTheme: "gpt-dark"
    property int chatSize: 296
    property int chatOpacity: 96
    readonly property real bgAlpha: Math.max(0.50, Math.min(1.0, root.chatOpacity / 100.0))
    property int chatFontSize: 12
    property int bubbleMaxHeight: 245
    property int bubbleRadius: 14
    readonly property real chatScale: Math.max(0.84, Math.min(1.30, root.chatSize / 296.0))
    readonly property var themePalette: {
        const themes = {
            "gpt-dark": {
                bg: "#212124", border: "#36363b", surface: "#2e2e32", surfaceHover: "#3b3b40",
                text: "#ececef", muted: "#8e8e96", accent: "#3b82f6", divider: "#414147",
                sendIdle: "#233c63", sendIdleFg: "#8eb2ed", sendActive: "#3b82f6", sendActiveFg: "#ffffff",
                menuBg: "#2e2e32", menuBorder: "#45454b", menuHover: "#3e3e44", menuTitle: "#ececef", menuSub: "#a0a0a8",
                bubbleBg: "#252529", bubbleBorder: "#3c3c42", bubbleText: "#ececef",
                permBg: "#2a251c", permBorder: "#5c4a24", permTitle: "#fbbf24", permSub: "#d6c79c",
                permArgsBg: "#201d17", permArgsBorder: "#3f3520", permArgsText: "#e5dcc5"
            },
            "gpt-light": {
                bg: "#fdfdfd", border: "#e2e2e8", surface: "#f0f0f4", surfaceHover: "#e5e5ec",
                text: "#202124", muted: "#8e8e96", accent: "#2563eb", divider: "#dddddf",
                sendIdle: "#b5cafa", sendIdleFg: "#ffffff", sendActive: "#2563eb", sendActiveFg: "#ffffff",
                menuBg: "#fdfdfd", menuBorder: "#e8e8ed", menuHover: "#f0f0f2", menuTitle: "#303136", menuSub: "#8e8e96",
                bubbleBg: "#fdfdfd", bubbleBorder: "#e2e1e8", bubbleText: "#292c31",
                permBg: "#fffcf0", permBorder: "#e8c97d", permTitle: "#8c5b00", permSub: "#736040",
                permArgsBg: "#f8f5ea", permArgsBorder: "#e0d7c0", permArgsText: "#2b271d"
            },
            "indigo": {
                bg: "#1f2233", border: "#353b59", surface: "#2a2e45", surfaceHover: "#363b57",
                text: "#eef2ff", muted: "#98a3c7", accent: "#6366f1", divider: "#383f5e",
                sendIdle: "#2c305e", sendIdleFg: "#a5b4fc", sendActive: "#6366f1", sendActiveFg: "#ffffff",
                menuBg: "#2b2d38", menuBorder: "#424554", menuHover: "#3a3d4c", menuTitle: "#eef2ff", menuSub: "#a2a8bf",
                bubbleBg: "#222536", bubbleBorder: "#373d59", bubbleText: "#eef2ff",
                permBg: "#2a251c", permBorder: "#5c4a24", permTitle: "#fbbf24", permSub: "#d6c79c",
                permArgsBg: "#201d17", permArgsBorder: "#3f3520", permArgsText: "#e5dcc5"
            },
            "rose": {
                bg: "#281d23", border: "#4d3240", surface: "#36272f", surfaceHover: "#45323c",
                text: "#fdf2f8", muted: "#c49fb0", accent: "#ec4899", divider: "#4d3240",
                sendIdle: "#4f273c", sendIdleFg: "#f9a8d4", sendActive: "#ec4899", sendActiveFg: "#ffffff",
                menuBg: "#31282d", menuBorder: "#4c3e45", menuHover: "#42363d", menuTitle: "#fdf2f8", menuSub: "#bfa7b2",
                bubbleBg: "#281d23", bubbleBorder: "#4d3240", bubbleText: "#fdf2f8",
                permBg: "#2a251c", permBorder: "#5c4a24", permTitle: "#fbbf24", permSub: "#d6c79c",
                permArgsBg: "#201d17", permArgsBorder: "#3f3520", permArgsText: "#e5dcc5"
            },
            "emerald": {
                bg: "#1a2622", border: "#2c473e", surface: "#24352f", surfaceHover: "#30473f",
                text: "#ecfdf5", muted: "#94b8aa", accent: "#10b981", divider: "#2c473e",
                sendIdle: "#1e4739", sendIdleFg: "#6ee7b7", sendActive: "#10b981", sendActiveFg: "#ffffff",
                menuBg: "#242e2a", menuBorder: "#394842", menuHover: "#313f39", menuTitle: "#ecfdf5", menuSub: "#9cb5ab",
                bubbleBg: "#1a2622", bubbleBorder: "#2c473e", bubbleText: "#ecfdf5",
                permBg: "#2a251c", permBorder: "#5c4a24", permTitle: "#fbbf24", permSub: "#d6c79c",
                permArgsBg: "#201d17", permArgsBorder: "#3f3520", permArgsText: "#e5dcc5"
            }
        };
        return themes[root.chatTheme] || themes["gpt-dark"];
    }
    property var _pendingScreenSend: null
    property var _pendingQuickChip: null
    property bool permInFlight: false
    property string lastPendingText: ""
    property bool failedRequestAvailable: false
    property bool requestFinished: false
    property string voiceHeard: ""
    property string voiceSaid: ""
    property var inputHistory: []
    property int historyIndex: -1
    property string currentDraft: ""
    property bool zenTabsPickerOpen: false
    property var zenTabsList: []
    property string zenSnapshotTime: ""
    property var selectedZenTabs: []
    property bool zenLoading: false
    property bool isSpeaking: false
    property bool ttsLoading: false
    property bool ttsSpeaking: false
    property bool replyCopied: false
    property bool isListeningVoice: false
    property bool voiceSpeaking: false
    property bool voiceAgentWorking: false
    property bool voiceTaskCancellable: false
    property bool voiceMuted: false
    property bool voicePushToTalk: false
    property string voiceStatus: ""
    property bool voiceActive: false
    property bool voiceStopping: false
    property bool voiceStartSent: false
    property int voiceStandbyFailures: 0
    property bool inErrorState: false
    property string lastErrorText: ""
    property bool isDragging: false
    property string dragAppearanceState: "idle"
    property bool isHovered: false

    property double lastInteractionAt: Date.now()
    property var avatarClickTimes: []
    property bool isSleepy: false
    property bool isLonely: false
    property bool isPouting: false
    property bool isPetting: false
    property bool isBlushing: false
    property bool attachmentNotice: false
    property bool successNotice: false
    property bool isVibingLofi: false
    property string reactionText: ""
    property string reactionKind: "info"
    property bool _ambientInit: false
    property bool _seenP5R: false
    property double _lastLofiNoticeAt: 0
    property double _lastTempWarnAt: 0
    property double _lastBatWarnAt: 0
    property int _lastBatWarnLevel: 100

    function showReaction(text, kind, durationMs) {
        if (!text) return;
        if (root.expanded || request.running || root.voiceActive || root.pendingPermission !== null) return;
        root.reactionKind = kind || "info";
        root.reactionText = String(text);
        reactionClearTimer.interval = durationMs || 6500;
        reactionClearTimer.restart();
    }

    Timer {
        id: reactionClearTimer
        interval: 6500
        repeat: false
        onTriggered: root.reactionText = ""
    }

    FileView {
        id: ambientStateFile
        printErrors: false
        onSaveFailed: error => console.warn("[FileView] Cannot save " + ambientStateFile.path + ": " + FileViewError.toString(error))
        onLoadFailed: error => {
            if (error !== FileViewError.FileNotFound)
                console.warn("[FileView] " + ambientStateFile.path + ": " + FileViewError.toString(error));
        }
        path: Quickshell.env("HOME") + "/.config/ambientd/state.json"
        watchChanges: true
        onFileChanged: ambientStateFile.reload()
        onLoaded: {
            try {
                const st = JSON.parse(ambientStateFile.text());
                const lofiVol = (st && st.volumes && typeof st.volumes.lofi === "number") ? st.volumes.lofi : 0;
                const vibing = Boolean(st && st.playing) && lofiVol > 0.01;
                const turnedOn = vibing && !root.isVibingLofi;
                root.isVibingLofi = vibing;
                if (root._ambientInit && turnedOn && Date.now() - root._lastLofiNoticeAt > 180000) {
                    root._lastLofiNoticeAt = Date.now();
                    root.showReaction("Lo-Fi vibe ♪", "info", 4500);
                }
                root._ambientInit = true;
            } catch (e) {}
        }
    }

    Timer {
        id: contextMonitorTimer
        interval: 6000
        running: true
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            if (!contextMonitorProc.running)
                contextMonitorProc.running = true;
        }
    }

    Process {
        id: contextMonitorProc
        command: ["sh", "-c",
            "t=0; for z in /sys/class/thermal/thermal_zone*; do " +
            "tp=$(cat \"$z/type\" 2>/dev/null); " +
            "if [ \"$tp\" = x86_pkg_temp ] || [ \"$tp\" = TCPU ]; then " +
            "v=$(cat \"$z/temp\" 2>/dev/null || echo 0); v=$((v/1000)); " +
            "[ \"$v\" -gt \"$t\" ] && t=$v; fi; done; " +
            "bc=-1; bs=''; for b in /sys/class/power_supply/BAT*; do " +
            "[ -d \"$b\" ] && bc=$(cat \"$b/capacity\" 2>/dev/null || echo -1) && bs=$(cat \"$b/status\" 2>/dev/null); break; done; " +
            "p5=0; if ps -eo comm= | grep -qiE '^p5r(\\.exe)?$'; then p5=1; elif command -v hyprctl >/dev/null && hyprctl clients -j 2>/dev/null | grep -qi 'Persona 5 Royal'; then p5=1; fi; " +
            "printf '%s|%s|%s|%s\\n' \"$t\" \"$bc\" \"$bs\" \"$p5\""]
        stdout: StdioCollector {
            onStreamFinished: {
                const parts = String(text).trim().split("|");
                if (parts.length < 4) return;
                const tempC = parseInt(parts[0], 10) || 0;
                const batCap = parseInt(parts[1], 10);
                const batStat = (parts[2] || "").trim();
                const p5Running = parts[3].trim() === "1";
                const now = Date.now();

                if (p5Running && !root._seenP5R) {
                    root._seenP5R = true;
                    root.successNotice = true;
                    successNoticeTimer.restart();
                    root.showReaction("Persona 5 Royal! Have a great run ♪", "info", 6500);
                } else if (!p5Running) {
                    root._seenP5R = false;
                }

                if (tempC >= 85 && now - root._lastTempWarnAt > 600000) {
                    root._lastTempWarnAt = now;
                    root.triggerError("High CPU temp!");
                    root.showReaction("Hot! CPU at " + tempC + "°C", "warn", 7500);
                }

                if (batStat === "Discharging" && !isNaN(batCap) && batCap >= 0) {
                    if (batCap <= 20 && (now - root._lastBatWarnAt > 600000 || (batCap <= 10 && root._lastBatWarnLevel > 10))) {
                        root._lastBatWarnAt = now;
                        root._lastBatWarnLevel = batCap;
                        root.showReaction("Battery at " + batCap + "%! Plug in charger", "warn", 7500);
                    }
                } else if (batStat === "Charging" || batStat === "Full") {
                    root._lastBatWarnLevel = 100;
                }
            }
        }
    }

    function noteInteraction() {
        root.lastInteractionAt = Date.now();
        root.isSleepy = false;
        root.isLonely = false;
    }

    function avatarTapped() {
        root.noteInteraction();
        if (root.isPouting) {
            root.avatarClickTimes = [];
            poutTimer.restart();
            return;
        }
        const now = Date.now();
        let recent = root.avatarClickTimes.filter(t => now - t <= 3000);
        recent.push(now);
        if (recent.length >= 4) {
            recent = [];
            root.isPetting = false;
            root.isPouting = true;
            poutTimer.restart();
        }
        root.avatarClickTimes = recent;
    }

    signal headStroked()

    function petAvatar() {
        if (root.selectedAvatar !== "castorice" && root.selectedAvatar !== "castoria" && root.selectedAvatar !== "rin-tohsaka" && root.selectedAvatar !== "hiyuki" && root.selectedAvatar !== "kurumi" && root.selectedAvatar !== "sparkle" && !root.selectedAvatar.startsWith("custom-")) return;
        root.noteInteraction();
        root.isPouting = false;
        root.isPetting = true;
        pettingTimer.restart();
        root.headStroked();
    }

    function reactToCompliment(text) {
        if (root.selectedAvatar !== "castorice" && root.selectedAvatar !== "castoria" && root.selectedAvatar !== "rin-tohsaka" && root.selectedAvatar !== "hiyuki" && root.selectedAvatar !== "kurumi" && root.selectedAvatar !== "sparkle" && !root.selectedAvatar.startsWith("custom-")) return;
        const expression = /(?:ты|вы)\s+(?:(?:очень|такая|такие|просто|самая|такая\s+же)\s+){0,3}(?:мил(?:ая|ые|енькая)|красив(?:ая|ые)|чудесн(?:ая|ые)|прекрасн(?:ая|ые)|замечательн(?:ая|ые)|очаровательн(?:ая|ые))|(?:ты\s+)?(?:моя\s+)?умница/i;
        if (expression.test(String(text))) {
            root.isBlushing = true;
            blushTimer.restart();
        }
    }

    Timer {
        id: moodIdleTimer
        interval: 1000
        running: true
        repeat: true
        onTriggered: {
            if (request.running || root.voiceAgentWorking || root.voiceActive || root.pendingPermission !== null || root.isDragging) {
                root.noteInteraction();
            } else if (Date.now() - root.lastInteractionAt >= 1800000) {
                root.isLonely = true;
                root.isSleepy = false;
            } else if (Date.now() - root.lastInteractionAt >= 600000) {
                root.isSleepy = true;
            }
        }
    }
    onAttachedImageChanged: {
        if (root.attachedImage.length) {
            root.attachmentNotice = true;
            attachmentNoticeTimer.restart();
        }
    }
    onSelectedZenTabsChanged: {
        if (root.selectedZenTabs && root.selectedZenTabs.length) {
            root.attachmentNotice = true;
            attachmentNoticeTimer.restart();
        }
    }
    Timer { id: attachmentNoticeTimer; interval: 2300; onTriggered: root.attachmentNotice = false }
    Timer { id: successNoticeTimer; interval: 2500; onTriggered: root.successNotice = false }
    Timer { id: poutTimer; interval: 4000; onTriggered: root.isPouting = false }
    Timer { id: pettingTimer; interval: 3000; onTriggered: root.isPetting = false }
    Timer { id: blushTimer; interval: 4000; onTriggered: root.isBlushing = false }

    readonly property string currentAvatarState: {
        if (root.inErrorState) return "error";
        if (root.pendingPermission !== null) return "permission";
        if ((root.selectedAvatar.startsWith("custom-") || root.selectedAvatar === "castorice" || root.selectedAvatar === "castoria" || root.selectedAvatar === "rin-tohsaka" || root.selectedAvatar === "hiyuki" || root.selectedAvatar === "kurumi" || root.selectedAvatar === "sparkle") && root.isPetting) return "petting";
        if ((root.selectedAvatar.startsWith("custom-") || root.selectedAvatar === "castorice" || root.selectedAvatar === "castoria" || root.selectedAvatar === "rin-tohsaka" || root.selectedAvatar === "hiyuki" || root.selectedAvatar === "kurumi" || root.selectedAvatar === "sparkle") && root.isBlushing) return "blush";
        if (root.voiceSpeaking || root.isSpeaking || root.ttsSpeaking) return "speaking";
        if (root.successNotice) return "success";
        if (request.running || root.voiceAgentWorking) return "thinking";
        if (root.attachmentNotice) return "attachment";
        if ((root.selectedAvatar.startsWith("custom-") || root.selectedAvatar === "castorice" || root.selectedAvatar === "castoria" || root.selectedAvatar === "rin-tohsaka" || root.selectedAvatar === "hiyuki" || root.selectedAvatar === "kurumi" || root.selectedAvatar === "sparkle") && root.isPouting) return "pout";
        if ((root.selectedAvatar.startsWith("custom-") || root.selectedAvatar === "castorice" || root.selectedAvatar === "castoria" || root.selectedAvatar === "rin-tohsaka" || root.selectedAvatar === "hiyuki" || root.selectedAvatar === "kurumi" || root.selectedAvatar === "sparkle") && root.isLonely) return "lonely";
        if ((root.selectedAvatar.startsWith("custom-") || root.selectedAvatar === "castorice" || root.selectedAvatar === "castoria" || root.selectedAvatar === "rin-tohsaka" || root.selectedAvatar === "hiyuki" || root.selectedAvatar === "kurumi" || root.selectedAvatar === "sparkle") && root.isSleepy) return "sleepy";
        if (chat.activeFocus || root.isListeningVoice) return "listening";
        if (root.isHovered) return "hover";
        return "idle";
    }

    Timer {
        id: speakingTimer
        interval: 650
        repeat: false
        onTriggered: { root.isSpeaking = false; }
    }

    Timer {
        id: errorTimer
        interval: 3000
        repeat: false
        onTriggered: { root.inErrorState = false; }
    }

    function triggerError(msg) {
        root.inErrorState = true;
        root.isSpeaking = false;
        if (msg) root.lastErrorText = msg;
        errorTimer.restart();

    }

    onExpandedChanged: {
        root.noteInteraction();
        if (!root.expanded) {
            chat.focus = false;
            root.historyIndex = -1;
            root.currentDraft = "";
            root.folderPickerOpen = false;
            root.zenTabsPickerOpen = false;
            root.historyOpen = false;
            root.resumeOpen = false;
            root.pluginsManagerOpen = false;
            root.permissionPickerOpen = false;
            root.menuOpen = false;
            root.searchMode = false;
        } else {
            root.reactionText = "";
        }
    }

    readonly property string daemonPath: Quickshell.env("HOME") + "/.config/quickshell/chibi-pet/daemon.py"

    FileView {
        id: settingsFile
        printErrors: false
        onSaveFailed: error => console.warn("[FileView] Cannot save " + settingsFile.path + ": " + FileViewError.toString(error))
        path: root.stateDirectory + "/pet_settings.json"
        property int retryCount: 0
        watchChanges: true
        onFileChanged: settingsFile.reload()
        onLoadFailed: error => {
            if (error !== FileViewError.FileNotFound)
                console.warn("[FileView] " + settingsFile.path + ": " + FileViewError.toString(error));
            if (settingsFile.retryCount < 8) settingsRetry.restart();
        }
        onLoaded: {
            settingsRetry.stop();
            settingsFile.retryCount = 0;
            try {
                const settings = JSON.parse(settingsFile.text());
                if (Number.isInteger(settings.size) && settings.size >= 80 && settings.size <= 300)
                    root.avatarSize = settings.size;
                if (typeof settings.animations === "boolean")
                    root.avatarAnimations = settings.animations;
                root.selectedAvatar = typeof settings.avatar === "string" && settings.avatar !== "violet" ? settings.avatar : "castorice";
                if (typeof settings.chat_theme === "string" && ["gpt-dark", "gpt-light", "indigo", "rose", "emerald"].indexOf(settings.chat_theme) !== -1)
                    root.chatTheme = settings.chat_theme;
                if (Number.isInteger(settings.chat_size) && settings.chat_size >= 240 && settings.chat_size <= 460)
                    root.chatSize = settings.chat_size;
                if (Number.isInteger(settings.chat_opacity) && settings.chat_opacity >= 50 && settings.chat_opacity <= 100)
                    root.chatOpacity = settings.chat_opacity;
                if (Number.isInteger(settings.chat_font_size) && settings.chat_font_size >= 10 && settings.chat_font_size <= 18)
                    root.chatFontSize = settings.chat_font_size;
                if (Number.isInteger(settings.bubble_max_height) && settings.bubble_max_height >= 150 && settings.bubble_max_height <= 460)
                    root.bubbleMaxHeight = settings.bubble_max_height;
                if (Number.isInteger(settings.bubble_radius) && settings.bubble_radius >= 6 && settings.bubble_radius <= 24)
                    root.bubbleRadius = settings.bubble_radius;
                if (typeof settings.permission_mode === "string" && ["review", "default", "auto", "turbo"].indexOf(settings.permission_mode) !== -1)
                    root.permissionMode = settings.permission_mode;
                if (typeof settings.screen === "string" && settings.screen.length > 0)
                    root.setScreenByName(settings.screen);
                if (!root.isDragging) {
                    if (typeof settings.px === "number") root.px = settings.px;
                    if (typeof settings.py === "number") root.py = settings.py;
                }
            } catch (error) {
                console.warn("Cannot read Chibi settings:", error.message);
            }
        }
    }

    Timer {
        id: settingsRetry
        interval: 450
        onTriggered: {
            settingsFile.retryCount++;
            settingsFile.reload();
        }
    }

    IpcHandler {
        target: "pet"
        function openChat(): void {
            root.expanded = true;
            root.menuOpen = false;
            Qt.callLater(chat.forceActiveFocus);
        }
        function resetPosition(): void {
            root.screenIndex = 0;
            root.targetScreenName = (Quickshell.screens && Quickshell.screens.length > 0) ? Quickshell.screens[0].name : "";
            root.px = 180;
            root.py = 160;
            root.savePetPosition();
        }
        function currentScreenName(): string { return root.currentScreen ? root.currentScreen.name : ""; }
        function currentScreenIndex(): int { return root.screenIndex; }
        function nextMonitor(): void { root.cycleScreen(); }
        function setMonitor(target: string): void {
            if (!Quickshell.screens || Quickshell.screens.length === 0) return;
            let idx = parseInt(target);
            if (!isNaN(idx) && idx >= 0 && idx < Quickshell.screens.length) {
                root.switchToScreen(idx, root.px, root.py);
                return;
            }
            for (let i = 0; i < Quickshell.screens.length; i++) {
                if (Quickshell.screens[i].name === target) {
                    root.switchToScreen(i, root.px, root.py);
                    return;
                }
            }
        }
        function startVoice(): void { if (!root.voiceActive) root.toggleVoice(); }
        function voiceRunning(): bool { return root.voiceActive; }
        function currentAvatar(): string { return root.selectedAvatar; }
        function appearance(): string {
            return JSON.stringify({size: root.avatarSize, animations: !root.reducedMotion});
        }
        function toggle(): void { root.expanded = !root.expanded; }
        function openMenu(): void {
            root.expanded = true;
            root.menuOpen = true;
            root.folderPickerOpen = false;
            root.zenTabsPickerOpen = false;
            root.historyOpen = false;
            root.resumeOpen = false;
            root.pluginsManagerOpen = false;
            root.permissionPickerOpen = false;
            root.refreshStatus();
            root.loadResumableChats();
            root.loadPlugins();
        }
        function openFolderPicker(): void { root.expanded = true; root.menuOpen = true; root.folderPickerOpen = true; root.zenTabsPickerOpen = false; root.historyOpen = false; root.resumeOpen = false; root.pluginsManagerOpen = false; root.permissionPickerOpen = false; root.refreshStatus(); }
        function openZenTabs(): void { root.expanded = true; root.menuOpen = true; root.zenTabsPickerOpen = true; root.folderPickerOpen = false; root.historyOpen = false; root.resumeOpen = false; root.pluginsManagerOpen = false; root.permissionPickerOpen = false; root.loadZenTabs(); }
        function closeMenu(): void { root.menuOpen = false; root.folderPickerOpen = false; root.zenTabsPickerOpen = false; root.historyOpen = false; root.resumeOpen = false; root.pluginsManagerOpen = false; root.permissionPickerOpen = false; }
        function clearMessage(): void { root.message = ""; root.fallbackSearchUrl = ""; }
        function getMessage(): string { return root.message; }
        function getChatText(): string { return chat.text; }
        function setChatText(t: string): void { chat.text = t; }
        function setAttachedImage(p: string): void { root.attachedImage = p; }
        function getAttachedImage(): string { return root.attachedImage; }
        function simulateStreamLine(line: string): void { root.handleStreamLine(line); }
        function sendCurrent(): void { root.sendMessage(); }
        function historyUp(): bool { return root.navigateHistoryUp(); }
        function historyDown(): bool { return root.navigateHistoryDown(); }
        function getHistory(): string { return JSON.stringify(root.inputHistory); }
        function addHistory(t: string): void {
            if (!t) return;
            let hist = root.inputHistory.slice();
            if (hist.length === 0 || hist[hist.length - 1] !== t) {
                hist.push(t);
                root.inputHistory = hist.slice(-200);
            }
        }
        function getDraft(): string { return root.currentDraft; }
        function getHistoryIndex(): int { return root.historyIndex; }
        function triggerScreenshot(region: bool): void { root.takeScreenshot(region); }
        function triggerDeleteAttachment(): void { root.deleteAttachment(); }
        function getZenTabsCount(): int { return root.zenTabsList ? root.zenTabsList.length : 0; }
        function getSelectedZenCount(): int { return root.selectedZenTabs ? root.selectedZenTabs.length : 0; }
        function selectZenTabByIndex(idx: int): void {
            if (root.zenTabsList && idx >= 0 && idx < root.zenTabsList.length) root.toggleZenTab(root.zenTabsList[idx]);
        }
        function clearZenSelection(): void { root.clearZenTabs(); }
        function getAvatarState(): string { return root.currentAvatarState; }
        function setListeningVoice(v: bool): void { root.isListeningVoice = v; }
        function triggerErrorState(msg: string): void { root.triggerError(msg); }
        function triggerReaction(text: string, kind: string): void { root.showReaction(text, kind || "info", 6500); }
        function toggleScreenShare(): bool { root.toggleScreenShare(); return root.screenShareActive; }
        function isScreenShareActive(): bool { return root.screenShareActive; }
        function grabSelection(): void { root.grabSelectionContext(); }
        function showMessage(t: string): void { root.expanded = true; root.menuOpen = false; root.message = t; }
        function pastePhoto(): void { root.expanded = true; root.menuOpen = false; root.pasteClipboardImage(); }
        function setChatTheme(t: string): void {
            if (["gpt-dark", "gpt-light", "indigo", "rose", "emerald"].indexOf(t) !== -1)
                root.chatTheme = t;
        }
        function setChatSize(sz: int): void {
            if (sz >= 240 && sz <= 460)
                root.chatSize = sz;
        }
        function setChatOpacity(v: int): void {
            if (v >= 50 && v <= 100)
                root.chatOpacity = v;
        }
        function setChatFontSize(v: int): void {
            if (v >= 10 && v <= 18)
                root.chatFontSize = v;
        }
        function setBubbleMaxHeight(v: int): void {
            if (v >= 150 && v <= 460)
                root.bubbleMaxHeight = v;
        }
        function setBubbleRadius(v: int): void {
            if (v >= 6 && v <= 24)
                root.bubbleRadius = v;
        }
        function setPermissionMode(m: string): void {
            root.applyPermissionMode(m);
        }
        function refreshPlugins(): void {
            root.loadPlugins();
        }
    }

    function toggleVoice() {
        root.stopSpeak();
        root.noteInteraction();
        if (root.voiceActive) {
            root.voiceActive = false;
            if (root.voiceStartSent) {
                root.voiceStopping = true;
                voiceProc.write(JSON.stringify({cmd: "stop"}) + "\n");
            }
            if (root.message === root.voiceStatus) root.message = "";
            root.voiceStatus = "Voice off";
            root.isListeningVoice = false;
            root.voiceSpeaking = false;
            root.voiceMuted = false;
            root.voicePushToTalk = false;
        } else {
            root.voiceStandbyFailures = 0;
            root.voiceActive = true;
            root.voiceHeard = "";
            root.voiceSaid = "";
            if (!warmAgentProc.running) warmAgentProc.running = true;
            root.voiceStatus = "Connecting voice…";
            root.message = root.voiceStatus;
            if (!root.voiceStopping) {
                if (voiceProc.running) root.startWarmVoice();
                else if (!voiceDependencyProc.running) voiceDependencyProc.running = true;
            }
        }
    }

    function syncVoiceScreenShare() {
        if (voiceProc.running && root.voiceStartSent) {
            voiceProc.write(JSON.stringify({
                cmd: "screen_share",
                enabled: root.screenShareActive,
                output: root.currentScreen ? root.currentScreen.name : ""
            }) + "\n");
        }
    }

    function toggleScreenShare() {
        root.noteInteraction();
        root.screenShareActive = !root.screenShareActive;
        root.syncVoiceScreenShare();
        if (root.screenShareActive && !root.expanded && !root.voiceActive) {
            root.showReaction("Screen Share ON — watching display", "info", 3500);
        }
    }

    onCurrentScreenChanged: {
        if (root.screenShareActive) root.syncVoiceScreenShare();
    }

    function startWarmVoice() {
        if (root.voiceActive && !root.voiceStopping && !root.voiceStartSent) {
            root.voiceStartSent = true;
            voiceProc.write(JSON.stringify({cmd: "start"}) + "\n");
            root.syncVoiceScreenShare();
        }
    }

    function cancelVoiceTask() {
        if (!root.voiceTaskCancellable || cancelProc.running) return;
        cancelProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "cancel"})];
        cancelProc.running = true;
        root.message = "Stopping agent…";
    }

    function toggleVoiceMute() {
        root.noteInteraction();
        if (!root.voiceActive) return;
        voiceProc.write(JSON.stringify({cmd: root.voiceMuted ? "unmute" : "mute"}) + "\n");
    }

    function voiceTalk(held) {
        if (!root.voiceActive || (held && root.voiceMuted)) return;
        if (held) {
            root.voicePushToTalk = true;
            voiceProc.write(JSON.stringify({cmd: "ptt", on: true}) + "\n");
            voiceProc.write(JSON.stringify({cmd: "talk", held: true}) + "\n");
        } else if (root.voicePushToTalk) {
            root.voicePushToTalk = false;
            voiceProc.write(JSON.stringify({cmd: "talk", held: false}) + "\n");
            voiceProc.write(JSON.stringify({cmd: "ptt", on: false}) + "\n");
        }
    }

    function handleVoiceLine(line) {
        try {
            const data = JSON.parse(line);
            if (data.event === "standby_ready") {
                root.voiceStandbyFailures = 0;
                return;
            }
            if (!root.voiceActive) return;
            if (data.event === "wave") {
                root.voiceLevel = Math.max(0, ...data.samples);
            } else if (data.event === "state") {
                root.isListeningVoice = data.value === "listening";
                root.voiceSpeaking = data.value === "speaking";
                if (!root.voiceSpeaking) root.voiceLevel = 0;
                if (data.value === "muted") root.voiceMuted = true;
                const previousStatus = root.voiceStatus;
                root.voiceStatus = data.value === "muted" ? "Microphone muted" : data.value === "listening" ? "Microphone on" :
                    data.value === "speaking" ? "Chibi speaking" :
                    data.value === "acting" ? "Agent working…" : "Voice on";
                if (root.message === previousStatus) root.message = root.voiceStatus;
            } else if (data.event === "agent_work") {
                root.voiceAgentWorking = Boolean(data.active);
                if (root.voiceAgentWorking) root.successNotice = false;
            } else if (data.event === "mic_mute") {
                root.voiceMuted = Boolean(data.muted);
            } else if (data.event === "heard" && data.text) {
                root.voiceHeard = String(data.text);
                if (data.final) root.reactToCompliment(root.voiceHeard);
                if (!data.final) {
                    root.voiceSaid = "";
                    if (!request.running) root.message = "You: " + root.voiceHeard;
                }
            } else if (data.event === "said" && data.text) {
                root.voiceSaid = String(data.text);
                if (!request.running) root.message = (root.voiceHeard ? "You: " + root.voiceHeard + "\n\n" : "") + "Chibi: " + root.voiceSaid;
            } else if (data.event === "agent_event") {
                if (data.data && data.data.event === "status" && (data.data.phase === "started" || data.data.text === "Thinking…")) root.voiceTaskCancellable = true;
                if (data.data && (data.data.event === "permission" || data.data.event === "permission_cleared"))
                    root.handleStreamLine(JSON.stringify(data.data));
            } else if (data.event === "voice_agent_result") {
                if (data.status === "done") {
                    root.successNotice = true;
                    successNoticeTimer.restart();
                }
                root.voiceTaskCancellable = false;
                if (data.status === "cancelled") root.message = "Agent stopped";
            } else if (data.event === "echo_cancel" && !data.enabled) {
                root.voiceStatus = "Voice ready · hold the wave to interrupt";
                root.message = root.voiceStatus;
            } else if (data.event === "error") {
                root.message = data.message || "Voice error";
                root.triggerError(root.message);
            } else if (data.event === "reconnecting") {
                root.voiceStatus = "Voice reconnecting…";
                root.message = root.voiceStatus;
            }
        } catch (e) { }
    }

    Process {
        id: warmAgentProc
        command: ["python3", root.daemonPath, "call", JSON.stringify({action: "warm_agent"})]
    }

    Component.onCompleted: voiceDependencyProc.running = true
    Process {
        id: voiceDependencyProc
        command: ["python3", "-c", "import google.genai"]
        onExited: code => {
            if (code === 0) {
                if (!voiceProc.running) voiceProc.running = true;
            } else {
                root.voiceStatus = "Voice unavailable — install google-genai";
                if (root.voiceActive) {
                    root.voiceActive = false;
                    root.triggerError(root.voiceStatus);
                }
            }
        }
    }
    Timer {
        id: voiceStandbyRestart
        interval: 250
        onTriggered: { if (!voiceProc.running) voiceProc.running = true; }
    }
    Process {
        id: voiceProc
        stdinEnabled: true
        command: ["python3", "-u", Quickshell.env("HOME") + "/.config/quickshell/chibi-pet/voice/voice.py", "--standby"]
        onStarted: root.startWarmVoice()
        stdout: SplitParser { splitMarker: "\n"; onRead: line => root.handleVoiceLine(String(line)) }
        stderr: SplitParser { splitMarker: "\n"; onRead: line => { if (String(line).trim()) console.warn("[chibi voice]", String(line)); } }
        onExited: code => {
            const expectedStop = root.voiceStopping;
            const wasActive = root.voiceActive;
            root.voiceStartSent = false;
            root.voiceStopping = false;
            root.isListeningVoice = false;
            root.voiceSpeaking = false;
            root.voiceAgentWorking = false;
            root.voiceTaskCancellable = false;
            root.voiceMuted = false;
            root.voicePushToTalk = false;
            if (!request.running) {
                root.pendingPermission = null;
                root.permInFlight = false;
            }
            if (wasActive && !expectedStop) {
                root.voiceActive = false;
                if (!root.inErrorState) root.triggerError("Voice disconnected");
                root.message = root.lastErrorText;
            }
            if (code !== 0 && !expectedStop) root.voiceStandbyFailures += 1;
            else root.voiceStandbyFailures = 0;
            if (root.voiceStandbyFailures < 3) {
                voiceStandbyRestart.interval = code === 0 || expectedStop ? 250 : 3000;
                voiceStandbyRestart.restart();
            } else {
                root.voiceStatus = "Voice unavailable — check its dependencies";
                console.warn("[chibi voice] standby stopped after repeated failures; retry by starting voice");
            }
        }
    }

    function shortPath(p) {
        if (!p) return "";
        const home = Quickshell.env("HOME") || "";
        if (p === home) return "~";
        if (p.startsWith(home + "/")) return "~/" + p.substring(home.length + 1);
        return p;
    }

    function formatToolDetails(perm) {
        if (!perm || !perm.toolCall) return "";
        const tc = perm.toolCall;
        let parts = [];
        if (tc.name) parts.push("Инструмент: " + tc.name);
        if (tc.title && tc.title !== tc.name) parts.push("Заголовок: " + tc.title);
        const args = tc.args || tc.rawInput || {};
        if (args.CommandLine) parts.push("Команда:\n$ " + args.CommandLine);
        if (args.Path) parts.push("Путь:\n" + args.Path);
        if (args.Content !== undefined) parts.push("Содержимое:\n" + args.Content);

        let extra = {};
        for (let k in args) {
            if (k !== "CommandLine" && k !== "Path" && k !== "Content" && k !== "WaitMsBeforeAsync" && k !== "IsDaemon" && k !== "toolSummary") {
                extra[k] = args[k];
            }
        }
        if (Object.keys(extra).length > 0) {
            parts.push("Параметры:\n" + JSON.stringify(extra, null, 2));
        }
        return parts.join("\n\n");
    }

    function navigateHistoryUp() {
        if (!root.inputHistory || root.inputHistory.length === 0) return false;
        if (root.historyIndex === -1) {
            root.currentDraft = chat.text;
            root.historyIndex = root.inputHistory.length - 1;
        } else if (root.historyIndex > 0) {
            root.historyIndex--;
        } else {
            return false;
        }
        chat.text = root.inputHistory[root.historyIndex];
        chat.cursorPosition = chat.text.length;
        return true;
    }

    function navigateHistoryDown() {
        if (root.historyIndex === -1) return false;
        if (root.historyIndex < root.inputHistory.length - 1) {
            root.historyIndex++;
            chat.text = root.inputHistory[root.historyIndex];
        } else {
            root.historyIndex = -1;
            chat.text = root.currentDraft;
        }
        chat.cursorPosition = chat.text.length;
        return true;
    }

    function loadZenTabs() {
        root.zenLoading = true;
        getZenTabsProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "get_zen_tabs"})];
        getZenTabsProc.running = true;
    }

    function toggleZenTab(tab) {
        root.noteInteraction();
        if (!tab || !tab.id) return;
        let list = (root.selectedZenTabs || []).slice();
        const idx = list.findIndex(t => t.id === tab.id);
        if (idx >= 0) {
            list.splice(idx, 1);
        } else {
            list.push({ id: tab.id, title: tab.title, url: tab.url });
        }
        root.selectedZenTabs = list;
    }

    function isZenTabSelected(tabId) {
        if (!root.selectedZenTabs) return false;
        return root.selectedZenTabs.some(t => t.id === tabId);
    }

    function selectAllZenTabs() {
        if (!root.zenTabsList) return;
        let list = [];
        for (let i = 0; i < root.zenTabsList.length; i++) {
            const t = root.zenTabsList[i];
            list.push({ id: t.id, title: t.title, url: t.url });
        }
        root.selectedZenTabs = list;
    }

    function clearZenTabs() {
        root.selectedZenTabs = [];
    }

    function runMenuAction(action, options) {
        root.noteInteraction();
        if (menuAction.running) return;
        menuAction.action = action;
        menuAction.command = ["python3", root.daemonPath, "call",
                              JSON.stringify(Object.assign({action: action}, options || {}))];
        menuAction.running = true;
    }

    function openHistory(kind) {
        if (menuAction.running) return;
        root.historyOpen = true;
        root.historyKind = kind;
        root.savedChats = [];
        root.savedTurns = [];
        root.runMenuAction("history", {kind: kind});
    }

    function escHtml(s) {
        return String(s || "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;");
    }

    function formatInlineMarkdown(s) {
        const pal = root.themePalette;
        let parts = String(s || "").split(/(`[^`\n]+`)/g);
        let out = "";
        for (let i = 0; i < parts.length; i++) {
            const seg = parts[i];
            if (seg.startsWith("`") && seg.endsWith("`") && seg.length >= 2) {
                out += "<code style=\"font-family: monospace; font-size: " + root.chatFontSize + "px; background-color: " + pal.surface + "; color: " + pal.bubbleText + ";\">&nbsp;" + root.escHtml(seg.slice(1, -1)) + "&nbsp;</code>";
            } else {
                let h = root.escHtml(seg);
                h = h.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+|file:\/\/[^\s)]+)\)/g, "<a href=\"$2\" style=\"color: " + pal.accent + "; text-decoration: none;\">$1</a>");
                h = h.replace(/\*\*([^*\n]+)\*\*/g, "<b>$1</b>");
                h = h.replace(/__([^_\n]+)__/g, "<b>$1</b>");
                h = h.replace(/~~([^~\n]+)~~/g, "<s>$1</s>");
                h = h.replace(/(^|[^\w*])\*([^*\n]+)\*(?=[^\w*]|$)/g, "$1<i>$2</i>");
                out += h;
            }
        }
        return out;
    }

    function formatMarkdown(md) {
        const raw = String(md || "");
        if (!raw) return "";
        const pal = root.themePalette;
        const chunks = [];
        const fenceRe = /```([^\n`]*)\n([\s\S]*?)(?:```|$)/g;
        let lastIdx = 0;
        let m;
        while ((m = fenceRe.exec(raw)) !== null) {
            if (m.index > lastIdx)
                chunks.push({ type: "text", content: raw.slice(lastIdx, m.index) });
            chunks.push({ type: "code", lang: (m[1] || "").trim(), content: m[2] });
            lastIdx = m.index + m[0].length;
        }
        if (lastIdx < raw.length)
            chunks.push({ type: "text", content: raw.slice(lastIdx) });

        let html = "";
        for (let c = 0; c < chunks.length; c++) {
            const ch = chunks[c];
            if (ch.type === "code") {
                const codeBody = root.escHtml(ch.content.replace(/\n$/, ""));
                const langHdr = ch.lang ? ("<div style=\"font-size: " + Math.max(9, root.chatFontSize - 2) + "px; color: " + pal.muted + "; margin-bottom: 3px;\">" + root.escHtml(ch.lang) + "</div>") : "";
                html += "<table width=\"100%\" cellspacing=\"0\" cellpadding=\"6\" style=\"background-color: " + pal.surface + "; margin-top: 4px; margin-bottom: 4px;\"><tr><td>"
                     + langHdr + "<pre style=\"margin: 0; font-family: monospace; font-size: " + Math.max(9, root.chatFontSize - 1) + "px; color: " + pal.bubbleText + "; white-space: pre-wrap;\">" + codeBody + "</pre></td></tr></table>";
                continue;
            }
            const lines = ch.content.split("\n");
            for (let li = 0; li < lines.length; li++) {
                const line = lines[li];
                const hdr = line.match(/^\s{0,3}(#{1,6})\s+(.*)$/);
                const ul = line.match(/^(\s*)[-*+]\s+(.*)$/);
                const ol = line.match(/^(\s*)(\d+\.)\s+(.*)$/);
                const bq = line.match(/^\s{0,3}>\s?(.*)$/);
                if (hdr) {
                    const sz = hdr[1].length === 1 ? root.chatFontSize + 3 : (hdr[1].length === 2 ? root.chatFontSize + 2 : root.chatFontSize + 1);
                    html += "<div style=\"font-size: " + sz + "px; font-weight: 600; margin-top: 4px; margin-bottom: 2px;\">" + root.formatInlineMarkdown(hdr[2]) + "</div>";
                } else if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
                    html += "<hr/>";
                } else if (bq) {
                    html += "<div style=\"border-left: 3px solid " + pal.accent + "; padding-left: 8px; color: " + pal.muted + "; margin: 2px 0;\">" + root.formatInlineMarkdown(bq[1]) + "</div>";
                } else if (ul) {
                    const indent = Math.min(24, ul[1].length * 6) + 6;
                    html += "<div style=\"margin-left: " + indent + "px;\">&bull;&nbsp;" + root.formatInlineMarkdown(ul[2]) + "</div>";
                } else if (ol) {
                    const indent = Math.min(24, ol[1].length * 6) + 6;
                    html += "<div style=\"margin-left: " + indent + "px;\">" + root.escHtml(ol[2]) + "&nbsp;" + root.formatInlineMarkdown(ol[3]) + "</div>";
                } else if (line.trim() === "") {
                    if (li > 0 && li < lines.length - 1) html += "<div style=\"height: 6px;\"></div>";
                } else {
                    html += "<div>" + root.formatInlineMarkdown(line) + "</div>";
                }
            }
        }
        return html;
    }

    function copyResponse() {
        if (!root.message) return;
        copyReplyProc.pendingPayload = JSON.stringify({text: root.message});
        if (!copyReplyProc.running) {
            copyReplyProc.running = true;
        }
        root.replyCopied = true;
        copiedResetTimer.restart();
    }

    function stopSpeak() {
        root.ttsLoading = false;
        root.ttsSpeaking = false;
        if (speakProc.running) {
            speakProc.signal(15);
        }
    }

    function toggleSpeakResponse() {
        if (root.ttsLoading || root.ttsSpeaking || speakProc.running) {
            root.stopSpeak();
            return;
        }
        if (!root.message || root.voiceActive) return;
        root.ttsLoading = true;
        speakProc.pendingPayload = JSON.stringify({text: root.message});
        speakProc.running = true;
    }

    Timer {
        id: copiedResetTimer
        interval: 1500
        repeat: false
        onTriggered: root.replyCopied = false
    }

    Process {
        id: copyReplyProc
        property string pendingPayload: ""
        stdinEnabled: true
        command: ["python3", "-c", "import json, subprocess, sys; subprocess.run(['wl-copy'], input=json.loads(sys.stdin.readline())['text'].encode('utf-8'), check=False)"]
        onStarted: {
            if (pendingPayload) {
                copyReplyProc.write(pendingPayload + "\n");
                pendingPayload = "";
            }
        }
    }

    Process {
        id: speakProc
        property string pendingPayload: ""
        stdinEnabled: true
        command: ["python3", "-u", Quickshell.env("HOME") + "/.config/quickshell/chibi-pet/voice/speak.py"]
        onStarted: {
            if (pendingPayload) {
                speakProc.write(pendingPayload + "\n");
                pendingPayload = "";
            }
        }
        stdout: SplitParser {
            splitMarker: "\n"
            onRead: line => {
                try {
                    const ev = JSON.parse(String(line));
                    if (ev.event === "speaking") {
                        root.ttsLoading = false;
                        root.ttsSpeaking = Boolean(ev.active);
                    } else if (ev.event === "error") {
                        root.ttsLoading = false;
                        root.ttsSpeaking = false;
                        root.triggerReaction(ev.message || "Speech failed", "warn");
                    }
                } catch (e) {}
            }
        }
        onExited: {
            root.ttsLoading = false;
            root.ttsSpeaking = false;
        }
    }

    function showTranscript() {
        root.menuOpen = false;
        root.historyOpen = false;
        root.message = root.savedTurns.map(t => "You: " + t.user + "\n\nChibi: " + t.assistant).join("\n\n")
                       || "No saved messages";
    }

    function permissionModeLabel(mode) {
        const labels = {
            "review": "Request Review",
            "default": "Default",
            "auto": "Auto",
            "turbo": "Turbo"
        };
        return labels[mode] || "Default";
    }

    function applyPermissionMode(mode) {
        if (["review", "default", "auto", "turbo"].indexOf(mode) === -1) return;
        root.permissionMode = mode;
        permModeProc.command = ["python3", root.daemonPath, "call", JSON.stringify({
            action: "set_permission_mode",
            mode: mode
        })];
        permModeProc.running = true;
    }

    Process {
        id: permModeProc
        stdout: StdioCollector { onStreamFinished: {
            try {
                const res = JSON.parse(this.text);
                if (res.ok && res.mode)
                    root.permissionMode = res.mode;
            } catch (e) {}
        } }
    }

    function loadPlugins() {
        if (pluginsProc.running) return;
        pluginsProc.pendingAction = "list_plugins";
        pluginsProc.openAfterStart = false;
        pluginsProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "list_plugins"})];
        pluginsProc.running = true;
    }

    function openPluginsManager() {
        root.pluginsManagerOpen = true;
        root.permissionPickerOpen = false;
        root.resumeOpen = false;
        root.historyOpen = false;
        root.folderPickerOpen = false;
        root.zenTabsPickerOpen = false;
        root.loadPlugins();
    }

    function openPermissionPicker() {
        root.permissionPickerOpen = true;
        root.pluginsManagerOpen = false;
        root.resumeOpen = false;
        root.historyOpen = false;
        root.folderPickerOpen = false;
        root.zenTabsPickerOpen = false;
    }

    function addUserPlugin(name, kind, target) {
        if (pluginsProc.running) return;
        pluginsProc.pendingAction = "add_plugin";
        pluginsProc.command = ["python3", root.daemonPath, "call", JSON.stringify({
            action: "add_plugin", name: name, kind: kind, target: target
        })];
        pluginsProc.running = true;
    }

    function toggleUserPlugin(pluginId) {
        if (pluginsProc.running) return;
        pluginsProc.pendingAction = "toggle_plugin";
        pluginsProc.command = ["python3", root.daemonPath, "call", JSON.stringify({
            action: "toggle_plugin", id: pluginId
        })];
        pluginsProc.running = true;
    }

    function deleteUserPlugin(pluginId) {
        if (pluginsProc.running) return;
        pluginsProc.pendingAction = "delete_plugin";
        pluginsProc.command = ["python3", root.daemonPath, "call", JSON.stringify({
            action: "delete_plugin", id: pluginId
        })];
        pluginsProc.running = true;
    }

    function toggleN8n(mode, openBrowser) {
        if (pluginsProc.running) return;
        pluginsProc.pendingAction = "n8n_control";
        pluginsProc.openAfterStart = Boolean(openBrowser);
        pluginsProc.command = ["python3", root.daemonPath, "call", JSON.stringify({
            action: "n8n_control", mode: mode || "toggle"
        })];
        pluginsProc.running = true;
    }

    function openN8nStudio() {
        if (root.n8nState && root.n8nState.running) {
            root.menuOpen = false;
            Qt.openUrlExternally(root.n8nState.url || "http://127.0.0.1:5678");
            return;
        }
        root.menuOpen = false;
        root.message = "Starting n8n on http://127.0.0.1:5678…";
        root.toggleN8n("start", true);
    }

    function runUserPlugin(pluginId) {
        if (pluginRunProc.running) return;
        const draftText = chat.text.trim();
        const prevReply = root.message;
        root.menuOpen = false;
        root.pluginsManagerOpen = false;
        root.message = "Running plugin…";
        root.requestPlugin({
            action: "run_plugin",
            id: pluginId,
            text: draftText,
            last_message: prevReply
        });
    }

    function requestPlugin(payload) {
        pluginRunProc.payload = JSON.stringify(payload) + "\n";
        pluginRunProc.running = true;
    }

    Process {
        id: pluginsProc
        property string pendingAction: ""
        property bool openAfterStart: false
        stdout: StdioCollector { onStreamFinished: {
            try {
                const res = JSON.parse(this.text);
                if (!res.ok) {
                    root.triggerError(res.error || "Plugin action failed");
                    root.message = root.lastErrorText;
                    return;
                }
                if (res.plugins) root.userPlugins = res.plugins;
                if (res.n8n) root.n8nState = res.n8n;
                if (pluginsProc.pendingAction === "add_plugin") {
                    root.addPluginFormOpen = false;
                } else if (pluginsProc.pendingAction === "n8n_control" && pluginsProc.openAfterStart) {
                    pluginsProc.openAfterStart = false;
                    if (res.n8n && res.n8n.running) {
                        root.message = "n8n Studio is running on " + (res.n8n.url || "http://127.0.0.1:5678");
                        Qt.openUrlExternally(res.n8n.url || "http://127.0.0.1:5678");
                    } else {
                        root.message = "n8n started, check :5678 in browser.";
                    }
                }
            } catch (e) {}
        } }
    }

    Process {
        id: pluginRunProc
        command: ["python3", root.daemonPath, "call", "-"]
        stdinEnabled: true
        property string payload: ""
        onStarted: {
            write(payload);
            payload = "";
        }
        stdout: StdioCollector { onStreamFinished: {
            try {
                const res = JSON.parse(this.text);
                if (!res.ok) {
                    root.triggerError(res.error || "Plugin failed");
                    root.message = root.lastErrorText;
                    return;
                }
                if (res.open_url) {
                    root.message = res.text || "";
                    Qt.openUrlExternally(res.open_url);
                } else if (res.attach_image) {
                    if (root.attachedImage) root.deleteAttachment();
                    root.attachedImage = res.attach_image;
                    root.message = res.text || "Screenshot attached.";
                    chat.forceActiveFocus();
                } else if (res.fill_prompt !== undefined) {
                    root.message = "";
                    chat.text = res.fill_prompt;
                    chat.forceActiveFocus();
                } else {
                    root.message = res.text || "Done";
                }
            } catch (e) {
                root.triggerError("Unable to parse plugin response");
                root.message = root.lastErrorText;
            }
        } }
    }

    function loadResumableChats() {
        if (resumeListProc.running) return;
        resumeListProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "list_resumable_chats"})];
        resumeListProc.running = true;
    }

    function openResumeDialog() {
        root.resumeOpen = true;
        root.historyOpen = false;
        root.folderPickerOpen = false;
        root.zenTabsPickerOpen = false;
        root.loadResumableChats();
    }

    function resumeDialog(source, chatId) {
        if (resumeChatProc.running || request.running) return;
        resumeChatProc.command = ["python3", root.daemonPath, "call", JSON.stringify({
            action: "resume_chat",
            source: source,
            id: chatId
        })];
        resumeChatProc.running = true;
    }

    Process {
        id: resumeListProc
        stdout: StdioCollector { onStreamFinished: {
            try {
                const res = JSON.parse(this.text);
                if (res.ok) {
                    root.resumeAgentName = res.agent || "backend";
                    root.resumablePetChats = res.pet_chats || [];
                    root.resumableBackendChats = res.backend_chats || [];
                }
            } catch (e) {}
        } }
    }

    Process {
        id: resumeChatProc
        stdout: StdioCollector { onStreamFinished: {
            try {
                const res = JSON.parse(this.text);
                if (!res.ok) {
                    root.triggerError(res.error || "Unable to resume dialog");
                    root.message = root.lastErrorText;
                    root.menuOpen = false;
                    root.resumeOpen = false;
                    return;
                }
                root.resumeOpen = false;
                root.menuOpen = false;
                root.message = res.preview_text || "Dialog resumed. Send a message to continue.";
            } catch (e) {
                root.triggerError("Unable to read resumed dialog");
                root.message = root.lastErrorText;
            }
        } }
    }

    Process {
        id: menuAction
        property string action
        stdout: StdioCollector { onStreamFinished: {
            try {
                const result = JSON.parse(this.text);
                if (!result.ok) {
                    root.triggerError(result.error || "Action failed");
                    root.message = root.lastErrorText;
                    root.menuOpen = false;
                    return;
                }
                if (menuAction.action === "history") {
                    root.savedTurns = result.turns || [];
                    root.savedChats = result.archives || [];
                } else if (menuAction.action === "new_chat") {
                    root.message = "";
                    root.savedTurns = [];
                    root.inputHistory = [];
                } else if (menuAction.action === "restore_chat") {
                    root.savedTurns = result.turns || [];
                    root.inputHistory = root.savedTurns.map(t => t.user);
                    root.showTranscript();
                } else {
                    root.message = result.text || "";
                    root.fallbackSearchUrl = result.browser_url || "";
                    if (result.sources && result.sources.length)
                        root.message += "\n\n" + result.sources.map(x => x.title + "\n" + x.url).join("\n\n");
                }
            } catch (error) {
                root.triggerError("Unable to read the tool response");
                root.message = root.lastErrorText;
            }
        } }
    }

    Process {
        id: attachmentPickerProc
        command: [
            "bash", "-c",
            "zenity --file-selection --title='Attach photo or file' --file-filter='Images & Files | *.png *.jpg *.jpeg *.webp *.txt *.py *.log *.json *.md *.yaml *.yml *.csv *.pdf *.qml *.js *.ts *.sh' --file-filter='All files | *' 2>/dev/null || kdialog --getopenfilename \"$HOME\" 2>/dev/null"
        ]
        stdout: StdioCollector {
            onStreamFinished: {
                const picked = (this.text || "").trim();
                if (!picked) return;
                if (/\.(png|jpe?g|webp)$/i.test(picked)) {
                    if (root.attachedImage) root.deleteAttachment();
                    root.attachedImage = picked;
                } else {
                    root.attachFilePath(picked);
                }
                root.expanded = true;
                chat.forceActiveFocus();
            }
        }
    }

    function openAttachmentPicker() {
        if (attachmentPickerProc.running) return;
        attachmentPickerProc.running = true;
    }

    function attachFilePath(p) {
        if (!p) return;
        let arr = (root.attachedFiles || []).slice();
        if (arr.some(item => item.path === p)) return;
        const parts = String(p).split("/");
        const name = parts[parts.length - 1] || p;
        arr.push({ name: name, path: p });
        root.attachedFiles = arr.slice(-5);
        root.attachmentNotice = true;
        attachmentNoticeTimer.restart();
    }

    function clearAttachedFiles() {
        root.attachedFiles = [];
    }

    function clearSelectionContext() {
        root.attachedSelectionText = "";
        root.attachedWindowClass = "";
        root.attachedWindowTitle = "";
    }

    function grabSelectionContext() {
        if (selectionContextProc.running || request.running) return;
        selectionContextProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "get_selection_context"})];
        selectionContextProc.running = true;
    }

    function runQuickChip(promptText, preferScreen) {
        if (request.running || setCwdProc.running || liveShareShotProc.running || quickChipShotProc.running) return;
        root.noteInteraction();
        root.menuOpen = false;
        const hasAnyAttach = Boolean(root.attachedImage) || (root.attachedFiles && root.attachedFiles.length > 0) || Boolean(root.attachedSelectionText);
        if ((preferScreen || root.screenShareActive) && !root.attachedImage) {
            root._pendingQuickChip = { text: promptText };
            root.message = "Capturing screen…";
            quickChipShotProc.command = ["python3", root.daemonPath, "call", JSON.stringify({
                action: "take_screenshot",
                region: false,
                output: root.currentScreen ? root.currentScreen.name : "",
                scale: 0.75
            })];
            quickChipShotProc.running = true;
            return;
        }
        if (!hasAnyAttach) {
            chat.text = promptText;
            root._pendingQuickChip = { text: promptText };
            root.grabSelectionContext();
            return;
        }
        chat.text = promptText;
        root.sendMessage();
    }

    function dispatchPromptPayload(text, imgToSend, zenToSend, filePathsToSend, selCtx) {
        const finalText = text || (imgToSend ? "Посмотри на изображение" : (filePathsToSend && filePathsToSend.length > 0 ? "Проанализируй прикреплённые файлы" : ""));
        let payload = { action: "message", text: finalText };
        if (imgToSend) {
            payload.image_path = imgToSend;
        }
        if (zenToSend && zenToSend.length > 0) {
            payload.zen_tabs = zenToSend;
        }
        if (filePathsToSend && filePathsToSend.length > 0) {
            payload.file_paths = filePathsToSend;
        }
        if (selCtx && (selCtx.selection || selCtx.window_class || selCtx.window_title)) {
            payload.selection_context = selCtx;
        }
        request.command = ["python3", "-u", root.daemonPath, "call", JSON.stringify(payload)];
        request.running = true;
    }

    function pasteClipboardImage() {
        if (pasteClipboardProc.running || request.running) return;
        pasteClipboardProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "paste_clipboard_image"})];
        pasteClipboardProc.running = true;
    }

    function sendMessage() {
        root.stopSpeak();
        root.noteInteraction();
        root.successNotice = false;
        root.attachmentNotice = false;
        const text = chat.text.trim();
        const hasFiles = root.attachedFiles && root.attachedFiles.length > 0;
        const hasSel = Boolean(root.attachedSelectionText) || Boolean(root.attachedWindowClass);
        if ((!text && !root.attachedImage && !hasFiles && !hasSel && !root.screenShareActive && root.selectedZenTabs.length === 0) || request.running || setCwdProc.running || liveShareShotProc.running || quickChipShotProc.running) return;
        root.fallbackSearchUrl = "";
        if (!root.searchMode && (text === "/plugins" || /^\/plugin(?:\s|$)/.test(text))) {
            if (pluginRunProc.running) return;
            const command = /^\/plugin\s+(\S+)(?:\s+([\s\S]*))?$/.exec(text);
            chat.text = "";
            root.message = "Running plugin…";
            root.requestPlugin(command
                ? {action: "run_plugin", id: command[1], text: command[2] || "", from_chat: true,
                   context: {tabs: (root.selectedZenTabs || []).slice(0, 20), selection: root.attachedSelectionText.slice(0, 12000),
                             output: root.currentScreen ? root.currentScreen.name : ""}}
                : {action: "list_plugin_actions"});
            return;
        }
        if (root.searchMode) {
            if (!text || menuAction.running) return;
            root.searchMode = false;
            root.message = "Searching…";
            root.runMenuAction("web_search", {query: text});
            chat.text = "";
            return;
        }
        if (text) root.reactToCompliment(text);
        const imgToSend = root.attachedImage;
        const zenToSend = (root.selectedZenTabs || []).slice();
        const filesToSend = (root.attachedFiles || []).map(f => f.path);
        const selCtxToSend = hasSel ? {
            selection: root.attachedSelectionText,
            window_class: root.attachedWindowClass,
            window_title: root.attachedWindowTitle
        } : null;
        root.requestFinished = false;
        root.lastPendingText = chat.text;
        root.failedRequestAvailable = false;

        if (text) {
            let hist = root.inputHistory.slice();
            if (hist.length === 0 || hist[hist.length - 1] !== text) {
                hist.push(text);
                root.inputHistory = hist.slice(-200);
            }
        }
        root.historyIndex = -1;
        root.currentDraft = "";

        chat.text = "";
        root.attachedFiles = [];
        root.clearSelectionContext();
        root.pendingPermission = null;
        root.isSpeaking = false;
        root.inErrorState = false;

        if (root.screenShareActive && !imgToSend) {
            root.message = "Capturing screen…";
            root._pendingScreenSend = { text: text, zen: zenToSend, files: filesToSend, selCtx: selCtxToSend };
            liveShareShotProc.command = ["python3", root.daemonPath, "call", JSON.stringify({
                action: "take_screenshot",
                region: false,
                output: root.currentScreen ? root.currentScreen.name : "",
                scale: 0.75
            })];
            liveShareShotProc.running = true;
            return;
        }

        root.message = "Thinking…";
        root.dispatchPromptPayload(text, imgToSend, zenToSend, filesToSend, selCtxToSend);
    }

    function cancelPrompt() {
        if (!request.running) return;
        cancelProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "cancel"})];
        cancelProc.running = true;
        root.message = "Stopping…";
    }

    function answerPermission(optId) {
        root.noteInteraction();
        if (root.permInFlight) return;
        root.permInFlight = true;
        permProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "permission", optionId: optId, requestId: root.pendingPermission?.id})];
        permProc.running = true;
    }

    function setCwd(folder, how) {
        root.noteInteraction();
        if (request.running || root.voiceAgentWorking) {
            root.message = "Wait for the current reply before switching folders";
            return;
        }
        setCwdProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "set_cwd", cwd: folder, session_mode: how || "new"})];
        setCwdProc.running = true;
        root.folderPickerOpen = false;
    }

    function takeScreenshot(region) {
        root.noteInteraction();
        if (screenshotProc.running || request.running) return;
        root.menuOpen = false;
        screenshotProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "take_screenshot", region: !!region})];
        screenshotProc.running = true;
    }

    function deleteAttachment() {
        if (!root.attachedImage || request.running) return;
        delAttachProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "delete_attachment", path: root.attachedImage})];
        delAttachProc.running = true;
        root.attachedImage = "";
    }

    function refreshStatus() {
        pingProc.command = ["python3", root.daemonPath, "call", JSON.stringify({action: "ping"})];
        pingProc.running = true;
    }

    function handleStreamLine(line) {
        const trimmed = line.trim();
        if (!trimmed) return;
        try {
            const data = JSON.parse(trimmed);
            if (data.ok === false || data.error || ["done", "cancelled", "error"].includes(data.event))
                root.requestFinished = true;

            // Обработка обычного ответа с ошибкой без поля event или раннего отказа
            if (data.ok === false || (data.error && data.event !== "error")) {
                root.message = data.error || "Request failed";
                root.triggerError(root.message);
                root.pendingPermission = null;
                root.permInFlight = false;
                if (root.lastPendingText && chat.text === "") {
                    chat.text = root.lastPendingText;
                    chat.cursorPosition = chat.text.length;
                } else if (root.lastPendingText && chat.text !== "") {
                    root.failedRequestAvailable = true;
                }
                return;
            }

            if (data.event === "status") {
                if (root.message === "Thinking…" || root.message === "Stopping…" || !root.message) {
                    root.message = data.text;
                }
            } else if (data.event === "thought") {
                // background reasoning
            } else if (data.event === "chunk") {
                if (root.message === "Thinking…" || root.message.startsWith("Running:")) root.message = "";
                root.message += data.text;
                root.isSpeaking = true;
                speakingTimer.restart();
            } else if (data.event === "permission") {
                root.pendingPermission = data.permission;
                root.permInFlight = false;
                root.menuOpen = false;
                root.folderPickerOpen = false;
            } else if (data.event === "permission_cleared") {
                root.pendingPermission = null;
                root.permInFlight = false;
            } else if (data.event === "done") {
                root.successNotice = true;
                successNoticeTimer.restart();
                if (data.result && data.result.text) {
                    root.message = data.result.text;
                } else if (root.message === "Thinking…") {
                    root.message = "Done";
                }
                root.isSpeaking = false;
                root.inErrorState = false;
                root.pendingPermission = null;
                root.permInFlight = false;
                root.attachedImage = "";
                root.selectedZenTabs = [];
                root.lastPendingText = "";
                root.failedRequestAvailable = false;
            } else if (data.event === "cancelled") {
                root.message = "Reply stopped";
                root.triggerError("Reply stopped");
                root.pendingPermission = null;
                root.permInFlight = false;
                if (root.lastPendingText && chat.text === "") {
                    chat.text = root.lastPendingText;
                    chat.cursorPosition = chat.text.length;
                } else if (root.lastPendingText && chat.text !== "") {
                    root.failedRequestAvailable = true;
                }
            } else if (data.event === "error") {
                root.message = data.error || "Request failed";
                root.triggerError(root.message);
                root.pendingPermission = null;
                root.permInFlight = false;
                if (root.lastPendingText && chat.text === "") {
                    chat.text = root.lastPendingText;
                    chat.cursorPosition = chat.text.length;
                } else if (root.lastPendingText && chat.text !== "") {
                    root.failedRequestAvailable = true;
                }
            } else if (data.text) {
                root.message = data.text;
            }
        } catch (e) {}
    }

    Process {
        id: broker
        command: ["python3", "-u", root.daemonPath]
        running: true
        onExited: brokerRetry.restart()
    }
    Timer { id: brokerRetry; interval: 1500; onTriggered: broker.running = true }

    Process {
        id: pingProc
        stdout: StdioCollector { onStreamFinished: {
            try {
                const res = JSON.parse(this.text);
                if (res.ok) {
                    if (res.cwd) root.currentCwd = res.cwd;
                    if (res.folder_choices) root.folderChoices = res.folder_choices;
                    if (res.session_status) root.sessionStatus = res.session_status;
                    root.supportsContinue = !!res.supports_continue;
                    if (res.pending_permission) {
                        root.pendingPermission = res.pending_permission;
                        root.menuOpen = false;
                        root.folderPickerOpen = false;
                    }
                }
            } catch (e) {}
        } }
    }

    Process {
        id: screenshotProc
        stdout: StdioCollector { onStreamFinished: {
            try {
                const res = JSON.parse(this.text);
                if (res.ok && res.path) {
                    if (root.attachedImage) root.deleteAttachment();
                    root.attachedImage = res.path;
                    root.expanded = true;
                    chat.forceActiveFocus();
                } else if (res.error) {
                    root.message = res.error;
                }
            } catch (e) {
                root.message = "Ошибка захвата снимка";
            }
        } }
    }

    Process { id: delAttachProc }

    Process {
        id: pasteClipboardProc
        stdout: StdioCollector { onStreamFinished: {
            try {
                const res = JSON.parse(this.text);
                if (res.ok && res.has_image && res.path) {
                    if (root.attachedImage) root.deleteAttachment();
                    root.attachedImage = res.path;
                    root.expanded = true;
                    chat.forceActiveFocus();
                } else if (res.error) {
                    root.message = res.error;
                } else {
                    chat.paste();
                }
            } catch (e) {
                chat.paste();
            }
        } }
    }

    Process {
        id: liveShareShotProc
        stdout: StdioCollector { onStreamFinished: {
            const pending = root._pendingScreenSend;
            root._pendingScreenSend = null;
            if (!pending) return;
            let shotPath = "";
            try {
                const res = JSON.parse(this.text);
                if (res.ok && res.path) shotPath = res.path;
            } catch (e) {}
            root.message = "Thinking…";
            root.dispatchPromptPayload(pending.text, shotPath, pending.zen, pending.files, pending.selCtx);
        } }
    }

    Process {
        id: quickChipShotProc
        stdout: StdioCollector { onStreamFinished: {
            const chip = root._pendingQuickChip;
            root._pendingQuickChip = null;
            if (!chip) return;
            let shotPath = "";
            try {
                const res = JSON.parse(this.text);
                if (res.ok && res.path) shotPath = res.path;
            } catch (e) {}
            root.message = "Thinking…";
            const filesToSend = (root.attachedFiles || []).map(f => f.path);
            const selCtx = (root.attachedSelectionText || root.attachedWindowClass) ? {
                selection: root.attachedSelectionText,
                window_class: root.attachedWindowClass,
                window_title: root.attachedWindowTitle
            } : null;
            root.attachedFiles = [];
            root.clearSelectionContext();
            root.dispatchPromptPayload(chip.text, shotPath, (root.selectedZenTabs || []).slice(), filesToSend, selCtx);
        } }
    }

    Process {
        id: selectionContextProc
        stdout: StdioCollector { onStreamFinished: {
            const pendingChip = root._pendingQuickChip;
            root._pendingQuickChip = null;
            try {
                const res = JSON.parse(this.text);
                if (res.ok) {
                    root.attachedSelectionText = res.selection || "";
                    root.attachedWindowClass = res.window_class || "";
                    root.attachedWindowTitle = res.window_title || "";
                    root.expanded = true;
                    if (pendingChip) {
                        chat.text = pendingChip.text;
                        root.sendMessage();
                    } else {
                        Qt.callLater(chat.forceActiveFocus);
                    }
                    return;
                }
            } catch (e) {}
            if (pendingChip) {
                chat.text = pendingChip.text;
                root.sendMessage();
            }
        } }
    }

    Process {
        id: setCwdProc
        stdout: StdioCollector { onStreamFinished: {
            try {
                const res = JSON.parse(this.text);
                if (res.ok && res.cwd) {
                    root.currentCwd = res.cwd;
                    if (res.session_status) root.sessionStatus = res.session_status;
                    root.supportsContinue = !!res.supports_continue;
                    root.message = "Папка: " + root.shortPath(res.cwd) + " (" + root.sessionStatus + ")";
                    root.refreshStatus();
                } else if (res.error) {
                    root.message = res.error;
                }
            } catch (e) {}
        } }
    }

    Process {
        id: permProc
        stdout: StdioCollector { onStreamFinished: {
            root.permInFlight = false;
            try {
                const res = JSON.parse(this.text);
                if (res.ok) {
                    root.pendingPermission = null;
                } else if (res.error) {
                    root.message = res.error;
                }
            } catch (e) {
                root.message = "Ошибка ответа на запрос разрешения";
            }
        } }
    }

    Process {
        id: cancelProc
        stdout: StdioCollector { onStreamFinished: {
            try {
                const res = JSON.parse(this.text);
                if (!res.ok && res.error) root.message = res.error;
            } catch (e) {}
        } }
    }

    Process {
        id: getZenTabsProc
        stdout: StdioCollector { onStreamFinished: {
            root.zenLoading = false;
            try {
                const res = JSON.parse(this.text);
                if (res.ok) {
                    root.zenTabsList = res.tabs || [];
                    root.zenSnapshotTime = res.snapshot_short || res.snapshot_time || "";
                } else if (res.error) {
                    root.message = res.error;
                }
            } catch (e) {
                root.message = "Ошибка загрузки вкладок Zen";
            }
        } }
    }

    Process {
        id: request
        stdout: SplitParser {
            splitMarker: "\n"
            onRead: (line) => root.handleStreamLine(String(line))
        }
        onExited: {
            if (!root.requestFinished) {
                root.handleStreamLine(JSON.stringify({event: "error", error: "Agent connection closed before replying"}));
            }
            root.pendingPermission = null;
            root.permInFlight = false;
        }
    }

    Timer {
        interval: 1000
        running: true
        repeat: false
        onTriggered: root.refreshStatus()
    }

    PanelWindow {
        id: win
        color: "transparent"
        screen: root.currentScreen
        anchors { top: true; bottom: true; left: true; right: true }
        WlrLayershell.namespace: "chibi-pet"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: (root.expanded || root.pendingPermission !== null) ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
        exclusionMode: ExclusionMode.Ignore

        mask: Region {
            Region {
                x: Math.round(pet.x + avatar.x)
                y: Math.round(pet.y + avatar.y)
                width: Math.ceil(avatar.width)
                height: Math.ceil(capsule.y + capsule.height - avatar.y)
            }
            Region {
                x: Math.round(pet.x + capsule.x)
                y: Math.round(pet.y + capsule.y)
                width: Math.ceil(capsule.width)
                height: Math.ceil(capsule.height)
            }
            Region {
                x: Math.round(pet.x + badgesRow.x)
                y: Math.round(pet.y + badgesRow.y)
                width: badgesRow.visible ? Math.ceil(badgesRow.width) : 0
                height: badgesRow.visible ? Math.ceil(badgesRow.height) : 0
            }
            Region {
                x: Math.round(pet.x + pluginsMenu.x)
                y: Math.round(pet.y + pluginsMenu.y)
                width: pluginsMenu.visible ? Math.ceil(pluginsMenu.width) : 0
                height: pluginsMenu.visible ? Math.ceil(pluginsMenu.height) : 0
            }
            Region {
                x: Math.round(pet.x + responseBubble.x)
                y: Math.round(pet.y + responseBubble.y)
                width: responseBubble.visible ? Math.ceil(responseBubble.width) : 0
                height: responseBubble.visible ? Math.ceil(responseBubble.height) : 0
            }
            Region {
                x: Math.round(pet.x + permCard.x)
                y: Math.round(pet.y + permCard.y)
                width: permCard.visible ? Math.ceil(permCard.width) : 0
                height: permCard.visible ? Math.ceil(permCard.height) : 0
            }
            Region {
                x: Math.round(pet.x + reactionBubble.x)
                y: Math.round(pet.y + reactionBubble.y)
                width: reactionBubble.visible ? Math.ceil(reactionBubble.width) : 0
                height: reactionBubble.visible ? Math.ceil(reactionBubble.height) : 0
            }
        }

        Item {
            id: pet
            x: Math.max(0, Math.min(root.px, win.width - width))
            y: Math.max(0, Math.min(root.py, win.height - height))
            width: root.expanded ? Math.max(root.avatarSize, root.chatSize + 16) : (root.pendingPermission !== null ? 260 : (reactionBubble.visible ? Math.max(228, root.avatarSize) : Math.max(root.avatarSize, root.voiceActive ? (root.voiceTaskCancellable ? 214 : 182) : 112)))
            height: 95 + root.avatarSize + (badgesRow.visible ? 28 : 0) + (root.pendingPermission !== null ? (permCard.height + 15) : (root.menuOpen ? (pluginsMenu.height + 12) : (root.expanded && !root.menuOpen && root.message.length > 0 ? (responseBubble.height + 15) : (reactionBubble.visible ? (reactionBubble.height + 15) : 0))))
            Behavior on width { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
            property bool controlsRevealed: root.expanded || root.voiceActive || petHover.hovered || hideControls.running

            DropArea {
                anchors.fill: parent
                keys: ["text/uri-list"]
                onDropped: drop => {
                    if (!drop.hasUrls || request.running) return;
                    let acceptedAny = false;
                    for (let i = 0; i < drop.urls.length; i++) {
                        const raw = decodeURIComponent(String(drop.urls[i]).replace(/^file:\/\//, ""));
                        if (/\.(png|jpe?g|webp)$/i.test(raw)) {
                            if (root.attachedImage) root.deleteAttachment();
                            root.attachedImage = raw;
                            acceptedAny = true;
                        } else if (raw && !raw.startsWith("http")) {
                            root.attachFilePath(raw);
                            acceptedAny = true;
                        }
                    }
                    if (acceptedAny) {
                        root.expanded = true;
                        Qt.callLater(chat.forceActiveFocus);
                        drop.acceptProposedAction();
                    }
                }
            }
            HoverHandler {
                id: petHover
                onHoveredChanged: { if (hovered) hideControls.stop(); else hideControls.restart(); }
            }
            Timer { id: hideControls; interval: 350; repeat: false }

            Item {
                id: avatar
                anchors.top: parent.top; anchors.topMargin: 24
                width: root.avatarSize; height: root.avatarSize
                anchors.horizontalCenter: parent.horizontalCenter

                ChibiAvatar {
                    id: picture
                    carried: root.isDragging
                    vibing: root.isVibingLofi && !root.isPouting && !root.isSleepy && !root.isLonely
                    Connections { target: root; function onHeadStroked() { picture.stroke(); } }
                    anchors.fill: parent
                    stateName: root.isDragging ? root.dragAppearanceState : root.currentAvatarState
                    avatarId: root.selectedAvatar
                    libraryPath: root.stateDirectory + "/avatars"
                    voiceLevel: root.voiceLevel
                    reducedMotion: root.reducedMotion
                }

                MouseArea {
                    id: avatarMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                    property real grabOffsetX: 0
                    property real grabOffsetY: 0
                    property real pressScreenX: 0
                    property real pressScreenY: 0
                    property bool moved: false
                    onPressedChanged: {
                        if (!pressed) {
                            root.isDragging = false;
                            if (moved) root.savePetPosition();
                        }
                    }
                    onContainsMouseChanged: { root.isHovered = containsMouse; }
                    onPressed: mouse => {
                        let p = avatarMouse.mapToItem(pet, mouse.x, mouse.y);
                        grabOffsetX = p.x;
                        grabOffsetY = p.y;
                        pressScreenX = root.px + p.x;
                        pressScreenY = root.py + p.y;
                        moved = false;
                        root.dragAppearanceState = root.currentAvatarState;
                    }
                    onClicked: mouse => {
                        if (moved) return;
                        root.avatarTapped();
                        if (mouse.y <= height * 0.52 && !root.isPouting)
                            root.petAvatar();
                    }
                    onPressAndHold: { if (!moved) root.petAvatar(); }
                    onPositionChanged: mouse => {
                        if (pressed) {
                            let p = avatarMouse.mapToItem(pet, mouse.x, mouse.y);
                            let currentScreenX = root.px + p.x;
                            let currentScreenY = root.py + p.y;
                            let distMoved = Math.hypot(currentScreenX - pressScreenX, currentScreenY - pressScreenY);
                            if (distMoved > 2) {
                                if (!moved) root.noteInteraction();
                                moved = true;
                                root.isDragging = true;
                            }
                            if (!moved) return;

                            let targetPx = currentScreenX - grabOffsetX;
                            let targetPy = currentScreenY - grabOffsetY;

                            // Horizontal screen transitions
                            if (targetPx > win.width - pet.width + 15) {
                                let next = root.findAdjacentScreen(root.currentScreen, "right");
                                if (next) {
                                    root.switchToScreen(next.index, 24, targetPy);
                                    pressScreenX = 24 + grabOffsetX;
                                    return;
                                }
                            } else if (targetPx < -15) {
                                let prev = root.findAdjacentScreen(root.currentScreen, "left");
                                if (prev) {
                                    let newX = prev.screen.width - pet.width - 24;
                                    root.switchToScreen(prev.index, newX, targetPy);
                                    pressScreenX = newX + grabOffsetX;
                                    return;
                                }
                            }

                            // Vertical screen transitions
                            if (targetPy > win.height - pet.height + 15) {
                                let next = root.findAdjacentScreen(root.currentScreen, "down");
                                if (next) {
                                    root.switchToScreen(next.index, targetPx, 24);
                                    pressScreenY = 24 + grabOffsetY;
                                    return;
                                }
                            } else if (targetPy < -15) {
                                let prev = root.findAdjacentScreen(root.currentScreen, "up");
                                if (prev) {
                                    let newY = prev.screen.height - pet.height - 24;
                                    root.switchToScreen(prev.index, targetPx, newY);
                                    pressScreenY = newY + grabOffsetY;
                                    return;
                                }
                            }

                            root.px = Math.max(0, Math.min(win.width - pet.width, targetPx));
                            root.py = Math.max(0, Math.min(win.height - pet.height, targetPy));
                        }
                    }
                }
            }

            // Ряд бейджей прикреплений (фото, файлы, выделение/окно, screen share и вкладки Zen)
            Row {
                id: badgesRow
                anchors.top: avatar.bottom; anchors.topMargin: 6
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 6
                visible: (root.expanded || root.voiceActive) && (root.attachedImage.length > 0 || (root.attachedFiles && root.attachedFiles.length > 0) || root.attachedSelectionText.length > 0 || root.attachedWindowClass.length > 0 || root.screenShareActive || (root.selectedZenTabs && root.selectedZenTabs.length > 0))

                // Бейдж активного Screen Share
                Rectangle {
                    visible: root.screenShareActive
                    width: shareBadgeRow.implicitWidth + 14; height: 24
                    radius: 12; color: "#dcfce7"; border.color: "#86efac"; border.width: 1
                    Row {
                        id: shareBadgeRow; anchors.centerIn: parent; spacing: 5
                        Rectangle { width: 7; height: 7; radius: 4; color: "#16a34a"; anchors.verticalCenter: parent.verticalCenter }
                        Text { text: "Live"; color: "#166534"; font.pixelSize: 11; font.weight: Font.Medium }
                        Text {
                            text: "×"; color: "#15803d"; font.pixelSize: 13; font.weight: Font.Bold
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.toggleScreenShare(); }
                        }
                    }
                }

                // Бейдж выделения / активного окна
                Rectangle {
                    visible: root.attachedSelectionText.length > 0 || root.attachedWindowClass.length > 0
                    width: Math.min(130, selBadgeRow.implicitWidth + 14); height: 24
                    radius: 12; color: "#fef3c7"; border.color: "#fcd34d"; border.width: 1
                    Row {
                        id: selBadgeRow; anchors.centerIn: parent; spacing: 5
                        Text {
                            text: "¶ " + (root.attachedWindowClass || "Selection")
                            color: "#92400e"; font.pixelSize: 11; font.weight: Font.Medium
                            elide: Text.ElideRight
                        }
                        Text {
                            text: "×"; color: "#b45309"; font.pixelSize: 13; font.weight: Font.Bold
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.clearSelectionContext(); }
                        }
                    }
                }

                // Бейдж прикреплённых файлов (код, логи, pdf)
                Rectangle {
                    visible: root.attachedFiles && root.attachedFiles.length > 0
                    width: Math.min(140, fileBadgeRow.implicitWidth + 14); height: 24
                    radius: 12; color: "#f3e8ff"; border.color: "#d8b4fe"; border.width: 1
                    Row {
                        id: fileBadgeRow; anchors.centerIn: parent; spacing: 5
                        Text {
                            text: "📄 " + (root.attachedFiles && root.attachedFiles.length === 1 ? root.attachedFiles[0].name : ((root.attachedFiles ? root.attachedFiles.length : 0) + " files"))
                            color: "#6b21a8"; font.pixelSize: 11; font.weight: Font.Medium
                            elide: Text.ElideMiddle
                        }
                        Text {
                            text: "×"; color: "#7e22ce"; font.pixelSize: 13; font.weight: Font.Bold
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.clearAttachedFiles(); }
                        }
                    }
                }

                // Бейдж прикреплённого фото/скриншота с превью
                Rectangle {
                    visible: root.attachedImage.length > 0
                    width: shotBadgeRow.implicitWidth + 14; height: 24
                    radius: 12; color: "#eef2ff"; border.color: "#c7d2fe"; border.width: 1
                    Row {
                        id: shotBadgeRow; anchors.centerIn: parent; spacing: 6
                        Image {
                            width: 16; height: 16
                            anchors.verticalCenter: parent.verticalCenter
                            source: root.attachedImage.length > 0 ? ("file://" + root.attachedImage) : ""
                            fillMode: Image.PreserveAspectCrop
                            smooth: true
                        }
                        Text { text: "Photo"; color: "#3730a3"; font.pixelSize: 11; font.weight: Font.Medium }
                        Text {
                            text: "×"; color: "#4f46e5"; font.pixelSize: 13; font.weight: Font.Bold
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.deleteAttachment(); }
                        }
                    }
                }

                // Бейдж прикреплённых вкладок Zen
                Rectangle {
                    visible: root.selectedZenTabs && root.selectedZenTabs.length > 0
                    width: zenBadgeRow.implicitWidth + 16; height: 24
                    radius: 12; color: "#f0fdf4"; border.color: "#bbf7d0"; border.width: 1
                    Row {
                        id: zenBadgeRow; anchors.centerIn: parent; spacing: 6
                        Text { text: "▤ Tabs (" + (root.selectedZenTabs ? root.selectedZenTabs.length : 0) + ")"; color: "#166534"; font.pixelSize: 11; font.weight: Font.Medium }
                        Text {
                            text: "×"; color: "#15803d"; font.pixelSize: 13; font.weight: Font.Bold
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.clearZenTabs(); }
                        }
                    }
                }
            }

            Rectangle {
                id: capsule
                anchors.top: badgesRow.visible ? badgesRow.bottom : avatar.bottom
                anchors.topMargin: badgesRow.visible ? 6 : 12
                anchors.horizontalCenter: parent.horizontalCenter
                width: root.expanded ? root.chatSize : (root.voiceActive ? (root.voiceTaskCancellable ? 214 : 182) : (pet.controlsRevealed ? 84 : 24))
                height: pet.controlsRevealed ? (root.expanded ? Math.round(36 * Math.min(1.18, Math.max(0.92, root.chatScale))) : 38) : 6
                radius: height / 2; color: Qt.alpha(root.themePalette.bg, root.bgAlpha); clip: true
                border.width: pet.controlsRevealed ? 1 : 0; border.color: root.themePalette.border
                Behavior on width { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }
                Behavior on height { NumberAnimation { duration: 160; easing.type: Easing.OutCubic } }

                RowLayout {
                    visible: pet.controlsRevealed && (root.expanded || !root.voiceActive)
                    anchors.fill: parent; anchors.leftMargin: 5; anchors.rightMargin: 5; spacing: 5

                    Button {
                        text: root.expanded ? "add" : "edit_square"
                        Accessible.name: root.expanded ? "Tools" : "Open chat"
                        Layout.preferredWidth: root.expanded ? 26 : 30; Layout.preferredHeight: root.expanded ? 26 : 30
                        background: Rectangle {
                            radius: width / 2
                            color: root.expanded
                                ? (parent.hovered ? root.themePalette.surfaceHover : root.themePalette.surface)
                                : (parent.hovered ? root.themePalette.surfaceHover : "transparent")
                        }
                        contentItem: Text { text: parent.text; color: root.themePalette.text; font.family: "Material Symbols Rounded"; font.pixelSize: root.expanded ? 16 : 18; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: {
                            if (root.expanded) {
                                if (root.pendingPermission === null) {
                                    root.menuOpen = !root.menuOpen;
                                    root.folderPickerOpen = false;
                                    root.zenTabsPickerOpen = false;
                                    root.historyOpen = false;
                                    root.resumeOpen = false;
                                    root.pluginsManagerOpen = false;
                                    root.permissionPickerOpen = false;
                                    if (root.menuOpen) {
                                        root.refreshStatus();
                                        root.loadResumableChats();
                                        root.loadPlugins();
                                    }
                                }
                            } else {
                                root.expanded = true;
                                chat.forceActiveFocus();
                            }
                        }
                    }

                    Rectangle {
                        visible: !root.expanded
                        Layout.preferredWidth: 1; Layout.preferredHeight: 18
                        color: root.themePalette.divider
                    }

                    TextField {
                        id: chat; visible: root.expanded; Layout.fillWidth: true
                        placeholderText: root.searchMode ? "Search the web…" : root.attachedImage ? ((root.selectedZenTabs && root.selectedZenTabs.length > 0) ? "Ask about photo and tabs…" : "Ask about photo…") : (root.screenShareActive ? "Screen Live ON — ask anything…" : ((root.selectedZenTabs && root.selectedZenTabs.length > 0) ? "Ask about selected tabs…" : "Ask anything"))
                        color: root.themePalette.text; placeholderTextColor: root.themePalette.muted; font.pixelSize: 12
                        selectByMouse: true; background: Item {}
                        onTextEdited: root.noteInteraction()
                        onAccepted: root.sendMessage()

                        Keys.onPressed: event => {
                            if ((event.modifiers & Qt.ControlModifier) && event.key === Qt.Key_V) {
                                event.accepted = true;
                                root.pasteClipboardImage();
                            }
                        }

                        Keys.onUpPressed: event => {
                            if (root.navigateHistoryUp()) {
                                event.accepted = true;
                            }
                        }

                        Keys.onDownPressed: event => {
                            if (root.navigateHistoryDown()) {
                                event.accepted = true;
                            }
                        }
                    }

                    Button {
                        visible: root.expanded && root.voiceTaskCancellable
                        Layout.preferredWidth: 28; Layout.preferredHeight: 28
                        Accessible.name: "Stop agent task"
                        background: Rectangle { radius: 14; color: "#3b1d1d" }
                        contentItem: Text { text: "stop_circle"; font.family: "Material Symbols Rounded"; font.pixelSize: 18; color: "#f87171"; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: root.cancelVoiceTask()
                    }
                    Button {
                        visible: root.expanded && root.voiceActive
                        Layout.preferredWidth: 28; Layout.preferredHeight: 28
                        Accessible.name: "End voice session"
                        background: Rectangle { radius: 14; color: "#3b1d1d" }
                        contentItem: Text { text: "mic_off"; font.family: "Material Symbols Rounded"; font.pixelSize: 18; color: "#f87171"; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        onClicked: root.toggleVoice()
                    }
                    Button {
                        id: capsulePrimaryBtn
                        readonly property bool hasDraft: chat.text.trim().length > 0 || root.attachedImage.length > 0 || (root.attachedFiles && root.attachedFiles.length > 0) || root.attachedSelectionText.length > 0 || (root.selectedZenTabs && root.selectedZenTabs.length > 0)
                        text: root.expanded ? (request.running ? "stop" : "arrow_upward") : (root.voiceActive ? "mic_off" : "graphic_eq")
                        Accessible.name: root.expanded ? (request.running ? "Cancel" : "Send") : (root.voiceActive ? "End voice session" : "Start voice")
                        Layout.preferredWidth: root.expanded ? 26 : 30; Layout.preferredHeight: root.expanded ? 26 : 30
                        background: Rectangle {
                            radius: width / 2
                            color: root.expanded
                                ? (request.running ? "#ef4444" : (capsulePrimaryBtn.hasDraft ? root.themePalette.sendActive : root.themePalette.sendIdle))
                                : (parent.hovered ? root.themePalette.surfaceHover : "transparent")
                        }
                        contentItem: Text {
                            text: parent.text
                            color: root.expanded
                                ? (request.running ? "#ffffff" : (capsulePrimaryBtn.hasDraft ? root.themePalette.sendActiveFg : root.themePalette.sendIdleFg))
                                : root.themePalette.text
                            font.family: "Material Symbols Rounded"; font.pixelSize: root.expanded ? 15 : 17
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        onClicked: {
                            if (root.expanded) {
                                if (request.running) root.cancelPrompt();
                                else root.sendMessage();
                            } else {
                                root.toggleVoice();
                            }
                        }
                    }
                }
            }

            // Compact live voice controls; the microphone remains active until muted or stopped.
            RowLayout {
                anchors.fill: capsule; anchors.leftMargin: 6; anchors.rightMargin: 6; spacing: 3
                visible: root.voiceActive && !root.expanded
                Button {
                    Accessible.name: "Open chat"
                    Layout.preferredWidth: 30; Layout.preferredHeight: 30
                    background: Rectangle { radius: 15; color: parent.hovered ? root.themePalette.surfaceHover : "transparent" }
                    contentItem: Text { text: "edit_square"; font.family: "Material Symbols Rounded"; font.pixelSize: 19; color: root.themePalette.text; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    onClicked: { root.expanded = true; chat.forceActiveFocus(); }
                }
                Rectangle { Layout.preferredWidth: 1; Layout.preferredHeight: 18; color: root.themePalette.divider }
                Button {
                    Accessible.name: root.voiceMuted ? "Unmute microphone" : "Mute microphone"
                    Layout.preferredWidth: 30; Layout.preferredHeight: 30
                    background: Rectangle { radius: 15; color: root.voiceMuted ? "#3b1d1d" : (parent.hovered ? root.themePalette.surfaceHover : "transparent") }
                    contentItem: Text { text: root.voiceMuted ? "mic_off" : "mic"; font.family: "Material Symbols Rounded"; font.pixelSize: 19; color: root.voiceMuted ? "#f87171" : root.themePalette.text; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    onClicked: root.toggleVoiceMute()
                }
                Button {
                    Accessible.name: "Hold to interrupt and speak"
                    enabled: !root.voiceMuted
                    Layout.preferredWidth: 28; Layout.preferredHeight: 28
                    background: Rectangle { radius: 14; color: root.voicePushToTalk ? "#7196e3" : (root.voiceMuted ? "#dedee2" : "#c5d6fb") }
                    contentItem: Text { text: "graphic_eq"; font.family: "Material Symbols Rounded"; font.pixelSize: 17; color: root.voicePushToTalk ? "white" : "#466eb7"; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    onPressed: root.voiceTalk(true)
                    onReleased: root.voiceTalk(false)
                    onCanceled: root.voiceTalk(false)
                }
                Button {
                    visible: root.voiceTaskCancellable
                    Accessible.name: "Stop agent task"
                    Layout.preferredWidth: 30; Layout.preferredHeight: 30
                    background: Rectangle { radius: 15; color: parent.hovered ? "#ffe9e8" : "transparent" }
                    contentItem: Text { text: "stop_circle"; font.family: "Material Symbols Rounded"; font.pixelSize: 19; color: "#b3261e"; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    onClicked: root.cancelVoiceTask()
                }
                Button {
                    Accessible.name: "Toggle live screen share"
                    Layout.preferredWidth: 30; Layout.preferredHeight: 30
                    background: Rectangle {
                        radius: 15
                        color: root.screenShareActive ? "#143322" : (parent.hovered ? root.themePalette.surfaceHover : "transparent")
                    }
                    contentItem: Text {
                        text: root.screenShareActive ? "cast_connected" : "screen_share"
                        font.family: "Material Symbols Rounded"
                        font.pixelSize: 18
                        color: root.screenShareActive ? "#4ade80" : root.themePalette.text
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: root.toggleScreenShare()
                }
                Button {
                    Accessible.name: "End voice session"
                    Layout.preferredWidth: 30; Layout.preferredHeight: 30
                    background: Rectangle { radius: 15; color: parent.hovered ? "#3b1d1d" : "transparent" }
                    contentItem: Text { text: "close"; font.family: "Material Symbols Rounded"; font.pixelSize: 19; color: root.themePalette.text; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                    onClicked: root.toggleVoice()
                }
            }

            // Меню инструментов (скрыто, если висит запрос разрешения)
            Rectangle {
                id: pluginsMenu
                anchors.top: capsule.bottom; anchors.topMargin: 8
                anchors.horizontalCenter: capsule.horizontalCenter
                width: capsule.width
                height: root.folderPickerOpen ? 290 : (root.zenTabsPickerOpen ? 315 : (root.permissionPickerOpen ? 236 : (root.historyOpen || root.resumeOpen || root.pluginsManagerOpen ? 330 : Math.min(Math.round(335 * Math.max(0.9, root.chatScale)), toolsList.implicitHeight + 18))))
                radius: root.bubbleRadius; color: Qt.alpha(root.themePalette.menuBg, root.bgAlpha); border.width: 1; border.color: root.themePalette.menuBorder; clip: true
                visible: root.menuOpen && root.pendingPermission === null

                Flickable {
                    anchors.fill: parent; anchors.margins: 9
                    contentHeight: toolsList.implicitHeight
                    clip: true
                    visible: !root.folderPickerOpen && !root.zenTabsPickerOpen && !root.historyOpen && !root.resumeOpen && !root.pluginsManagerOpen && !root.permissionPickerOpen
                    ScrollBar.vertical: ScrollBar {
                        policy: ScrollBar.AsNeeded
                        width: 4
                        contentItem: Rectangle {
                            implicitWidth: 4
                            radius: 2
                            color: root.themePalette.muted
                            opacity: 0.45
                        }
                    }

                    Column {
                        id: toolsList
                        width: parent.width - 8
                        spacing: 2

                        // Category: Plugins + n8n
                        Item {
                            width: toolsList.width; height: 22
                            Text {
                                anchors.left: parent.left; anchors.leftMargin: 10
                                anchors.bottom: parent.bottom; anchors.bottomMargin: 3
                                text: "Plugins"
                                color: root.themePalette.menuSub; font.pixelSize: 11; font.weight: Font.Medium
                            }
                        }

                        Rectangle {
                            width: toolsList.width; height: 30; radius: 8
                            color: plugMgmtMouse.containsMouse ? root.themePalette.menuHover : "transparent"
                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10; spacing: 8
                                Text { text: "extension"; color: root.themePalette.menuSub; font.family: "Material Symbols Rounded"; font.pixelSize: 17 }
                                Text { text: "Plugin management"; color: root.themePalette.menuTitle; font.pixelSize: 12; font.weight: Font.Medium }
                                Text { text: "n8n & custom workflows"; color: root.themePalette.muted; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                            }
                            MouseArea {
                                id: plugMgmtMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: root.openPluginsManager()
                            }
                        }

                        Repeater {
                            model: (root.userPlugins || []).filter(p => p.enabled !== false && p.kind !== "shell")
                            delegate: Rectangle {
                                required property var modelData
                                width: toolsList.width; height: 30; radius: 8
                                color: plugRowMouse.containsMouse ? root.themePalette.menuHover : "transparent"
                                RowLayout {
                                    anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10; spacing: 8
                                    Image {
                                        visible: Boolean(modelData.icon_image)
                                        source: modelData.icon_image ? Qt.resolvedUrl(modelData.icon_image) : ""
                                        Layout.preferredWidth: 16; Layout.preferredHeight: 16
                                        sourceSize: Qt.size(16, 16)
                                        fillMode: Image.PreserveAspectFit
                                        smooth: true
                                    }
                                    Text {
                                        visible: !modelData.icon_image
                                        text: modelData.icon || "bolt"
                                        color: modelData.icon_color || root.themePalette.accent
                                        font.family: "Material Symbols Rounded"
                                        font.pixelSize: 17
                                    }
                                    Text { text: modelData.name || "Plugin"; color: root.themePalette.menuTitle; font.pixelSize: 12; font.weight: Font.Medium }
                                    Text { text: modelData.description || ""; color: root.themePalette.muted; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                                }
                                MouseArea {
                                    id: plugRowMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: root.runUserPlugin(modelData.id)
                                }
                            }
                        }

                        Repeater {
                            model: [
                                { type: "header", label: "Screen & Media" },
                                { type: "item", id: "screen_share", icon: root.screenShareActive ? "cast_connected" : "screen_share", label: root.screenShareActive ? "Screen share: ON" : "Screen share", description: "Stream screen live to agent" },
                                { type: "item", id: "file", icon: "attach_file", label: "Attach photo / file", description: "Image, code, log or PDF" },
                                { type: "header", label: "Tools" },
                                { type: "item", id: "folder", icon: "folder_open", label: "Project folder", description: "Choose where the agent works" },
                                { type: "item", id: "search", icon: "search", label: "Web search", description: "Find results with sources" }
                            ].concat(
                                (root.userPlugins || []).filter(p => p.enabled !== false && p.kind === "shell").map(p => ({
                                    type: "item",
                                    id: "user_plugin:" + p.id,
                                    pluginId: p.id,
                                    icon: p.icon || "terminal",
                                    label: p.name || "Tool",
                                    description: p.description || ""
                                }))
                            ).concat([
                                { type: "header", label: "Conversations" },
                                { type: "item", id: "resume", icon: "forum", label: "Resume dialog", description: "Pet (" + root.resumablePetChats.length + ") or " + root.resumeAgentName + " (" + root.resumableBackendChats.length + ")" },
                                { type: "item", id: "history", icon: "history", label: "Chat history", description: "Browse text & voice logs" },
                                { type: "item", id: "new_chat", icon: "edit_square", label: "New chat", description: "Start a fresh conversation" }
                            ])
                            delegate: Item {
                                required property var modelData
                                required property int index
                                readonly property bool isHeader: modelData.type === "header"
                                width: toolsList.width
                                height: isHeader ? 26 : 30

                                Text {
                                    visible: isHeader
                                    anchors.left: parent.left; anchors.leftMargin: 10
                                    anchors.bottom: parent.bottom; anchors.bottomMargin: 3
                                    text: modelData.label
                                    color: root.themePalette.menuSub
                                    font.pixelSize: 11
                                    font.weight: Font.Medium
                                }

                                Rectangle {
                                    visible: !isHeader
                                    anchors.fill: parent
                                    radius: 8
                                    color: itemMouse.containsMouse ? root.themePalette.menuHover : "transparent"

                                    RowLayout {
                                        anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                                        spacing: 8
                                        Text { text: modelData.icon || ""; color: root.themePalette.menuSub; font.family: "Material Symbols Rounded"; font.pixelSize: 17 }
                                        Text { text: modelData.label; color: root.themePalette.menuTitle; font.pixelSize: 12; font.weight: Font.Medium }
                                        Text { text: modelData.description || ""; color: root.themePalette.muted; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true }
                                    }

                                    MouseArea {
                                        id: itemMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: {
                                            if (modelData.id === "screen_share") {
                                                root.toggleScreenShare();
                                                root.menuOpen = false;
                                            } else if (modelData.id === "folder") {
                                                root.folderPickerOpen = true;
                                                root.zenTabsPickerOpen = false;
                                                root.resumeOpen = false;
                                                root.pluginsManagerOpen = false;
                                            } else if (modelData.id === "file") {
                                                if (request.running) return;
                                                root.menuOpen = false;
                                                root.openAttachmentPicker();
                                            } else if (modelData.id === "search") {
                                                root.menuOpen = false;
                                                root.searchMode = true;
                                                chat.forceActiveFocus();
                                            } else if (modelData.id === "resume") {
                                                root.openResumeDialog();
                                            } else if (modelData.id === "history") {
                                                root.openHistory("text");
                                            } else if (modelData.id === "new_chat") {
                                                root.menuOpen = false;
                                                root.runMenuAction("new_chat");
                                            } else if (modelData.pluginId) {
                                                root.runUserPlugin(modelData.pluginId);
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // Подменю Local Permissions (Request Review / Default / Auto / Turbo)
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 10; spacing: 4
                    visible: root.permissionPickerOpen

                    RowLayout {
                        Layout.fillWidth: true; spacing: 6
                        Text {
                            text: "← Back"
                            color: root.themePalette.accent; font.pixelSize: 12
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.permissionPickerOpen = false }
                        }
                        Item { Layout.fillWidth: true }
                        Text { text: "Local Permissions"; color: root.themePalette.menuSub; font.pixelSize: 12 }
                    }

                    Repeater {
                        model: [
                            { id: "review", icon: "visibility", label: "Request Review", description: "Every command requires approval." },
                            { id: "default", icon: "lock", label: "Default", description: "Ask before sensitive operations." },
                            { id: "auto", icon: "shield", label: "Auto", description: "Allow workspace edits; ask before shell commands." },
                            { id: "turbo", icon: "release_alert", label: "Turbo", description: "Run all commands without restrictions." }
                        ]
                        delegate: Rectangle {
                            required property var modelData
                            readonly property bool selected: root.permissionMode === modelData.id
                            Layout.fillWidth: true; height: 46; radius: 8
                            color: selected ? root.themePalette.menuHover : (permOptMouse.containsMouse ? root.themePalette.surfaceHover : "transparent")

                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; spacing: 8
                                Text {
                                    text: modelData.icon
                                    font.family: "Material Symbols Rounded"; font.pixelSize: 17
                                    color: modelData.id === "turbo" && selected ? "#f59e0b" : root.themePalette.menuSub
                                }
                                Column {
                                    Layout.fillWidth: true; spacing: 1
                                    Text {
                                        text: modelData.label
                                        color: root.themePalette.menuTitle; font.pixelSize: 12; font.weight: Font.Medium
                                    }
                                    Text {
                                        text: modelData.description
                                        color: root.themePalette.muted; font.pixelSize: 10; elide: Text.ElideRight; width: parent.width
                                    }
                                }
                                Text {
                                    visible: selected
                                    text: "check"
                                    font.family: "Material Symbols Rounded"; font.pixelSize: 16
                                    color: root.themePalette.text
                                }
                            }

                            MouseArea {
                                id: permOptMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    root.applyPermissionMode(modelData.id);
                                    root.permissionPickerOpen = false;
                                }
                            }
                        }
                    }
                }

                // Подменю Plugin Management & n8n
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 10; spacing: 6
                    visible: root.pluginsManagerOpen

                    RowLayout {
                        Layout.fillWidth: true; spacing: 6
                        Text {
                            text: "← Back"
                            color: root.themePalette.accent; font.pixelSize: 12
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.pluginsManagerOpen = false }
                        }
                        Item { Layout.fillWidth: true }
                        Rectangle {
                            height: 22; width: n8nPillRow.implicitWidth + 12; radius: 11
                            color: (root.n8nState && root.n8nState.running) ? "#143322" : root.themePalette.surfaceHover
                            border.width: 1
                            border.color: (root.n8nState && root.n8nState.running) ? "#22c55e" : root.themePalette.border
                            Row {
                                id: n8nPillRow; anchors.centerIn: parent; spacing: 4
                                Rectangle {
                                    width: 6; height: 6; radius: 3; anchors.verticalCenter: parent.verticalCenter
                                    color: (root.n8nState && root.n8nState.running) ? "#4ade80" : root.themePalette.muted
                                }
                                Text {
                                    text: pluginsProc.running && pluginsProc.pendingAction === "n8n_control" ? "n8n…" : ((root.n8nState && root.n8nState.running) ? "n8n ON" : "Start n8n")
                                    color: (root.n8nState && root.n8nState.running) ? "#4ade80" : root.themePalette.text
                                    font.pixelSize: 10; font.weight: Font.Medium
                                }
                            }
                            MouseArea {
                                anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                onClicked: root.toggleN8n("toggle", false)
                            }
                        }
                        Rectangle {
                            width: 24; height: 22; radius: 7
                            color: openN8nBtnMouse.containsMouse ? root.themePalette.surfaceHover : root.themePalette.surface
                            Text { anchors.centerIn: parent; text: "open_in_new"; font.family: "Material Symbols Rounded"; font.pixelSize: 13; color: root.themePalette.text }
                            MouseArea { id: openN8nBtnMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.openN8nStudio() }
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true; height: 26; radius: 8
                        color: addToggleMouse.containsMouse ? root.themePalette.menuHover : root.themePalette.surface
                        Row {
                            anchors.centerIn: parent; spacing: 5
                            Text { text: root.addPluginFormOpen ? "close" : "add"; font.family: "Material Symbols Rounded"; font.pixelSize: 14; color: root.themePalette.accent; anchors.verticalCenter: parent.verticalCenter }
                            Text { text: root.addPluginFormOpen ? "Cancel" : "Add n8n webhook / plugin"; color: root.themePalette.menuTitle; font.pixelSize: 11; font.weight: Font.Medium; anchors.verticalCenter: parent.verticalCenter }
                        }
                        MouseArea { id: addToggleMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.addPluginFormOpen = !root.addPluginFormOpen }
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: root.addPluginFormOpen
                        spacing: 4

                        RowLayout {
                            Layout.fillWidth: true; spacing: 4
                            Repeater {
                                model: [
                                    { id: "mcp", label: "MCP" },
                                    { id: "skill", label: "Skill" },
                                    { id: "n8n_webhook", label: "n8n" },
                                    { id: "shell", label: "Shell" },
                                    { id: "prompt", label: "Prompt" },
                                    { id: "url", label: "URL" }
                                ]
                                delegate: Rectangle {
                                    required property var modelData
                                    Layout.fillWidth: true; height: 22; radius: 6
                                    color: root.newPluginKind === modelData.id ? root.themePalette.surfaceHover : root.themePalette.surface
                                    border.width: root.newPluginKind === modelData.id ? 1 : 0
                                    border.color: root.themePalette.accent
                                    Text { anchors.centerIn: parent; text: modelData.label; color: root.themePalette.text; font.pixelSize: 10; font.weight: Font.Medium }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.newPluginKind = modelData.id }
                                }
                            }
                        }

                        TextField {
                            id: newPlugName
                            Layout.fillWidth: true; Layout.preferredHeight: 28
                            placeholderText: "Name (e.g. Telegram)"
                            color: root.themePalette.text; placeholderTextColor: root.themePalette.muted; font.pixelSize: 11
                            background: Rectangle { radius: 6; color: root.themePalette.surface; border.color: root.themePalette.border; border.width: 1 }
                        }

                        RowLayout {
                            Layout.fillWidth: true; spacing: 4
                            TextField {
                                id: newPlugTarget
                                Layout.fillWidth: true; Layout.preferredHeight: 28
                                placeholderText: root.newPluginKind === "mcp" ? "npx -y chrome-devtools-mcp@latest" : (root.newPluginKind === "skill" ? "Skill prompt ({{text}})" : (root.newPluginKind === "n8n_webhook" ? "/webhook/my-flow" : (root.newPluginKind === "shell" ? "notify-send hi" : (root.newPluginKind === "url" ? "https://..." : "Prompt ({{text}})"))))
                                color: root.themePalette.text; placeholderTextColor: root.themePalette.muted; font.pixelSize: 11
                                background: Rectangle { radius: 6; color: root.themePalette.surface; border.color: root.themePalette.border; border.width: 1 }
                                onAccepted: {
                                    if (newPlugName.text.trim() && newPlugTarget.text.trim()) {
                                        root.addUserPlugin(newPlugName.text.trim(), root.newPluginKind, newPlugTarget.text.trim());
                                        newPlugName.text = ""; newPlugTarget.text = "";
                                    }
                                }
                            }
                            Rectangle {
                                width: 46; height: 28; radius: 6
                                color: root.themePalette.accent
                                Text { anchors.centerIn: parent; text: "Add"; color: "white"; font.pixelSize: 11; font.weight: Font.Medium }
                                MouseArea {
                                    anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        if (newPlugName.text.trim() && newPlugTarget.text.trim()) {
                                            root.addUserPlugin(newPlugName.text.trim(), root.newPluginKind, newPlugTarget.text.trim());
                                            newPlugName.text = ""; newPlugTarget.text = "";
                                        }
                                    }
                                }
                            }
                        }
                    }

                    ListView {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true; spacing: 3
                        model: root.userPlugins
                        delegate: Rectangle {
                            required property var modelData
                            width: ListView.view.width; height: 34; radius: 8
                            color: pmMouse.containsMouse ? root.themePalette.menuHover : "transparent"

                            MouseArea { id: pmMouse; anchors.fill: parent; hoverEnabled: true }

                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 6; spacing: 6
                                Text { text: modelData.icon || "bolt"; font.family: "Material Symbols Rounded"; font.pixelSize: 15; color: modelData.enabled !== false ? root.themePalette.accent : root.themePalette.muted }
                                Column {
                                    Layout.fillWidth: true; spacing: 1
                                    Text { text: modelData.name || "Plugin"; color: root.themePalette.menuTitle; font.pixelSize: 11; font.weight: Font.Medium; elide: Text.ElideRight; width: parent.width }
                                    Text { text: modelData.description || ""; color: root.themePalette.muted; font.pixelSize: 9; elide: Text.ElideRight; width: parent.width }
                                }
                                Rectangle {
                                    width: 24; height: 20; radius: 6; color: root.themePalette.surface
                                    Text { anchors.centerIn: parent; text: "play_arrow"; font.family: "Material Symbols Rounded"; font.pixelSize: 13; color: root.themePalette.text }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.runUserPlugin(modelData.id) }
                                }
                                Rectangle {
                                    width: 30; height: 20; radius: 10
                                    color: modelData.enabled !== false ? root.themePalette.accent : root.themePalette.surface
                                    Text { anchors.centerIn: parent; text: modelData.enabled !== false ? "ON" : "OFF"; color: modelData.enabled !== false ? "white" : root.themePalette.muted; font.pixelSize: 9; font.weight: Font.Bold }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.toggleUserPlugin(modelData.id) }
                                }
                                Rectangle {
                                    width: 20; height: 20; radius: 6; color: "transparent"
                                    Text { anchors.centerIn: parent; text: "×"; color: root.themePalette.muted; font.pixelSize: 13 }
                                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.deleteUserPlugin(modelData.id) }
                                }
                            }
                        }
                        ScrollBar.vertical: ScrollBar {
                            policy: ScrollBar.AsNeeded; width: 4
                            contentItem: Rectangle { implicitWidth: 4; radius: 2; color: root.themePalette.muted; opacity: 0.45 }
                        }
                    }
                }

                // Подменю Resume dialog (внутри пета / из выбранного бекенда)
                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 12; spacing: 8
                    visible: root.resumeOpen

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        Text {
                            text: "← Back"
                            color: root.themePalette.accent; font.pixelSize: 12
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.resumeOpen = false }
                        }
                        Item { Layout.fillWidth: true }
                        Text { text: "Resume dialog"; color: root.themePalette.menuSub; font.pixelSize: 12 }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6

                        Rectangle {
                            Layout.fillWidth: true; height: 28; radius: 8
                            color: root.resumeTab === "pet" ? root.themePalette.surfaceHover : root.themePalette.surface
                            border.width: root.resumeTab === "pet" ? 1 : 0
                            border.color: root.themePalette.accent
                            Text {
                                anchors.centerIn: parent
                                text: "Inside Pet (" + root.resumablePetChats.length + ")"
                                color: root.resumeTab === "pet" ? root.themePalette.text : root.themePalette.menuSub
                                font.pixelSize: 11; font.weight: Font.Medium
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.resumeTab = "pet" }
                        }

                        Rectangle {
                            Layout.fillWidth: true; height: 28; radius: 8
                            color: root.resumeTab === "backend" ? root.themePalette.surfaceHover : root.themePalette.surface
                            border.width: root.resumeTab === "backend" ? 1 : 0
                            border.color: root.themePalette.accent
                            Text {
                                anchors.centerIn: parent
                                text: root.resumeAgentName + " (" + root.resumableBackendChats.length + ")"
                                color: root.resumeTab === "backend" ? root.themePalette.text : root.themePalette.menuSub
                                font.pixelSize: 11; font.weight: Font.Medium
                            }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: root.resumeTab = "backend" }
                        }

                        Rectangle {
                            width: 28; height: 28; radius: 8
                            color: refreshResMouse.containsMouse ? root.themePalette.surfaceHover : root.themePalette.surface
                            Text {
                                anchors.centerIn: parent
                                text: resumeListProc.running ? "…" : "refresh"
                                font.family: resumeListProc.running ? "" : "Material Symbols Rounded"
                                color: root.themePalette.text; font.pixelSize: 15
                            }
                            MouseArea { id: refreshResMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: root.loadResumableChats() }
                        }
                    }

                    Text {
                        Layout.fillWidth: true
                        visible: (root.resumeTab === "pet" ? root.resumablePetChats.length : root.resumableBackendChats.length) === 0
                        text: resumeListProc.running ? "Loading dialogs…" : (root.resumeTab === "pet" ? "No saved pet dialogs yet" : "No local dialogs found for " + root.resumeAgentName)
                        color: root.themePalette.muted; font.pixelSize: 11
                    }

                    ListView {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true; spacing: 3
                        model: root.resumeTab === "pet" ? root.resumablePetChats : root.resumableBackendChats
                        delegate: Rectangle {
                            required property var modelData
                            width: ListView.view.width; height: 32; radius: 8
                            color: resItemMouse.containsMouse ? root.themePalette.menuHover : "transparent"

                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; spacing: 6
                                Text { text: "chat_bubble_outline"; color: root.themePalette.menuSub; font.family: "Material Symbols Rounded"; font.pixelSize: 15 }
                                Text {
                                    text: modelData.title || "Dialog"
                                    color: root.themePalette.menuTitle; font.pixelSize: 12
                                    elide: Text.ElideRight; Layout.fillWidth: true
                                }
                                Text {
                                    text: modelData.subtitle || ""
                                    color: root.themePalette.muted; font.pixelSize: 10
                                }
                            }

                            MouseArea {
                                id: resItemMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: if (!resumeChatProc.running && !request.running) root.resumeDialog(modelData.source || root.resumeTab, modelData.id)
                            }
                        }
                        ScrollBar.vertical: ScrollBar {
                            policy: ScrollBar.AsNeeded
                            width: 4
                            contentItem: Rectangle { implicitWidth: 4; radius: 2; color: root.themePalette.muted; opacity: 0.45 }
                        }
                    }
                }

                ColumnLayout {
                    anchors.fill: parent; anchors.margins: 12
                    visible: root.historyOpen
                    RowLayout {
                        Button { text: "Back"; onClicked: root.historyOpen = false }
                        Button { text: "Text"; onClicked: root.openHistory("text") }
                        Button { text: "Voice"; onClicked: root.openHistory("voice") }
                    }
                    Button {
                        Layout.fillWidth: true
                        text: root.historyKind === "voice" ? "Show voice transcript" : "Show current chat"
                        enabled: !menuAction.running
                        onClicked: root.showTranscript()
                    }
                    ListView {
                        Layout.fillWidth: true; Layout.fillHeight: true
                        clip: true
                        model: root.savedChats
                        delegate: Button {
                            required property var modelData
                            width: ListView.view.width
                            text: modelData.title || "Saved chat"
                            enabled: !request.running && !menuAction.running
                            onClicked: root.runMenuAction("restore_chat", {id: modelData.id})
                        }
                        ScrollBar.vertical: ScrollBar {}
                    }
                    Button {
                        Layout.fillWidth: true
                        visible: root.historyKind === "text"
                        enabled: !request.running && !menuAction.running
                        text: "New chat"
                        onClicked: {
                            root.historyOpen = false;
                            root.menuOpen = false;
                            root.runMenuAction("new_chat");
                        }
                    }
                }

                // Подменю выбора рабочей папки
                Column {
                    anchors.fill: parent; anchors.margins: 12; spacing: 5
                    visible: root.folderPickerOpen && !root.zenTabsPickerOpen

                    RowLayout {
                        width: parent.width; height: 24
                        Text { text: "← Back"; color: root.themePalette.accent; font.pixelSize: 12
                            MouseArea { anchors.fill: parent; onClicked: root.folderPickerOpen = false }
                        }
                        Item { Layout.fillWidth: true }
                        Text { text: "Project folder"; color: root.themePalette.menuSub; font.pixelSize: 12 }
                    }

                    Text {
                        text: "Session uses the selected folder"
                        color: root.themePalette.muted; font.pixelSize: 10
                    }

                    ListView {
                        id: folderListView
                        width: parent.width; height: 140; clip: true; spacing: 3
                        model: root.folderChoices.length > 0 ? root.folderChoices : [
                            { path: root.currentCwd, note: "current", is_current: true, supports_continue: root.supportsContinue }
                        ]
                        delegate: Rectangle {
                            id: fRow
                            required property var modelData
                            readonly property bool isCur: Boolean(modelData.is_current)
                            width: folderListView.width; height: 32; radius: 7
                            color: folderMouse.containsMouse ? root.themePalette.menuHover : (isCur ? root.themePalette.surface : "transparent")

                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8
                                spacing: 6
                                Text { text: "📁"; font.pixelSize: 12 }
                                Text {
                                    text: root.shortPath(fRow.modelData.path)
                                    color: fRow.isCur ? root.themePalette.accent : root.themePalette.menuTitle
                                    font.pixelSize: 11; font.weight: fRow.isCur ? Font.DemiBold : Font.Normal
                                    elide: Text.ElideLeft; Layout.fillWidth: true
                                }
                                Rectangle {
                                    visible: Boolean(fRow.modelData.note)
                                    radius: 4; height: 16; width: noteLbl.implicitWidth + 6
                                    color: root.themePalette.surfaceHover
                                    Text { id: noteLbl; anchors.centerIn: parent; text: fRow.modelData.note; color: root.themePalette.menuSub; font.pixelSize: 9 }
                                }
                                Rectangle {
                                    visible: Boolean(fRow.modelData.supports_continue)
                                    radius: 4; height: 18; width: contLbl.implicitWidth + 8
                                    color: contMouse.containsMouse ? "#2563eb" : root.themePalette.accent
                                    Text { id: contLbl; anchors.centerIn: parent; text: "Resume"; color: "white"; font.pixelSize: 9; font.weight: Font.Medium }
                                    MouseArea {
                                        id: contMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                        onClicked: root.setCwd(fRow.modelData.path, "continue")
                                    }
                                }
                            }

                            MouseArea {
                                id: folderMouse; anchors.fill: parent; hoverEnabled: true; z: -1
                                onClicked: root.setCwd(fRow.modelData.path, "new")
                            }
                        }
                    }

                    Rectangle { width: parent.width; height: 1; color: root.themePalette.divider }

                    RowLayout {
                        width: parent.width; height: 32; spacing: 6
                        TextField {
                            id: customPathInput; Layout.fillWidth: true; Layout.preferredHeight: 30
                            placeholderText: "Enter a folder path…"; color: root.themePalette.text; placeholderTextColor: root.themePalette.muted; font.pixelSize: 11
                            selectByMouse: true
                            background: Rectangle { radius: 6; color: root.themePalette.surface; border.color: root.themePalette.border; border.width: 1 }
                            onAccepted: { if (text.trim()) root.setCwd(text.trim(), "new"); }
                        }
                        Button {
                            text: "Open"; Layout.preferredHeight: 30
                            background: Rectangle { radius: 6; color: root.themePalette.accent }
                            contentItem: Text { text: parent.text; color: "white"; font.pixelSize: 11; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            onClicked: { if (customPathInput.text.trim()) root.setCwd(customPathInput.text.trim(), "new"); }
                        }
                    }
                }

                // Подменю выбора вкладок Zen
                Column {
                    anchors.fill: parent; anchors.margins: 12; spacing: 5
                    visible: root.zenTabsPickerOpen

                    RowLayout {
                        width: parent.width; height: 24
                        Text {
                            text: "← Back"
                            color: root.themePalette.accent; font.pixelSize: 12
                            MouseArea {
                                anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                onClicked: root.zenTabsPickerOpen = false
                            }
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: "Zen tabs"
                            color: root.themePalette.menuSub; font.pixelSize: 12
                        }
                    }

                    // Карточка-предупреждение о сессионном снимке
                    Rectangle {
                        width: parent.width; height: 32; radius: 6
                        color: "#fffbeb"; border.color: "#fde68a"; border.width: 1
                        RowLayout {
                            anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; spacing: 6
                            Text { text: "⚠"; color: "#d97706"; font.pixelSize: 13 }
                            Column {
                                Layout.fillWidth: true
                                Text {
                                    text: "Session snapshot: " + (root.zenSnapshotTime || "recent")
                                    color: "#92400e"; font.pixelSize: 10; font.weight: Font.Medium
                                }
                                Text {
                                    text: "Tabs may differ from the current browser state"
                                    color: "#b45309"; font.pixelSize: 9
                                }
                            }
                            Text {
                                text: root.zenLoading ? "…" : "⟳"
                                color: "#92400e"; font.pixelSize: 14; font.weight: Font.Bold
                                MouseArea {
                                    anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                    onClicked: root.loadZenTabs()
                                }
                            }
                        }
                    }

                    // Панель быстрого действия: Выбрать все / Снять / Прикрепить
                    RowLayout {
                        width: parent.width; height: 26; spacing: 6
                        Rectangle {
                            height: 24; width: selAllText.implicitWidth + 12; radius: 6
                            color: root.themePalette.surface
                            Text {
                                id: selAllText; anchors.centerIn: parent
                                text: (root.selectedZenTabs && root.zenTabsList && root.selectedZenTabs.length === root.zenTabsList.length && root.zenTabsList.length > 0) ? "Clear all" : "All tabs"
                                color: root.themePalette.menuTitle; font.pixelSize: 10
                            }
                            MouseArea {
                                anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    if (root.selectedZenTabs && root.zenTabsList && root.selectedZenTabs.length === root.zenTabsList.length) root.clearZenTabs();
                                    else root.selectAllZenTabs();
                                }
                            }
                        }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: (root.selectedZenTabs ? root.selectedZenTabs.length : 0) + " из " + (root.zenTabsList ? root.zenTabsList.length : 0)
                            color: "#6b7280"; font.pixelSize: 10
                        }
                        Rectangle {
                            height: 24; width: attachBtnText.implicitWidth + 14; radius: 6
                            color: (root.selectedZenTabs && root.selectedZenTabs.length > 0) ? "#4f46e5" : "#e5e7eb"
                            Text {
                                id: attachBtnText; anchors.centerIn: parent
                                text: (root.selectedZenTabs && root.selectedZenTabs.length > 0) ? ("Прикрепить (" + root.selectedZenTabs.length + ")") : "Закрыть"
                                color: (root.selectedZenTabs && root.selectedZenTabs.length > 0) ? "white" : "#6b7280"
                                font.pixelSize: 10; font.weight: Font.Medium
                            }
                            MouseArea {
                                anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    root.zenTabsPickerOpen = false;
                                    root.menuOpen = false;
                                }
                            }
                        }
                    }

                    // Список вкладок
                    ListView {
                        id: zenListView
                        width: parent.width; height: 180; clip: true; spacing: 4
                        model: root.zenTabsList
                        delegate: Rectangle {
                            required property var modelData
                            readonly property bool isSelected: root.isZenTabSelected(modelData.id)
                            width: zenListView.width; height: 40; radius: 7
                            color: isSelected ? "#eef2ff" : (tabMouse.containsMouse ? "#f9fafb" : "transparent")
                            border.color: isSelected ? "#c7d2fe" : (tabMouse.containsMouse ? "#e5e7eb" : "transparent")
                            border.width: 1

                            RowLayout {
                                anchors.fill: parent; anchors.leftMargin: 8; anchors.rightMargin: 8; spacing: 8
                                Rectangle {
                                    width: 16; height: 16; radius: 4
                                    color: isSelected ? "#4f46e5" : "white"
                                    border.color: isSelected ? "#4f46e5" : "#d1d5db"; border.width: 1
                                    Text {
                                        anchors.centerIn: parent; text: "✓"; color: "white"
                                        font.pixelSize: 11; font.weight: Font.Bold
                                        visible: isSelected
                                    }
                                }
                                Column {
                                    Layout.fillWidth: true; spacing: 2
                                    RowLayout {
                                        width: parent.width; spacing: 4
                                        Text {
                                            text: (modelData.pinned ? "📌 " : "") + modelData.title
                                            color: "#1f2937"; font.pixelSize: 11; font.weight: isSelected ? Font.Medium : Font.Normal
                                            elide: Text.ElideRight; Layout.fillWidth: true
                                        }
                                        Rectangle {
                                            visible: !!modelData.is_active
                                            height: 14; width: 48; radius: 4; color: "#dbeafe"
                                            Text { anchors.centerIn: parent; text: "active"; color: "#1e40af"; font.pixelSize: 8 }
                                        }
                                    }
                                    Text {
                                        text: modelData.url
                                        color: "#6b7280"; font.pixelSize: 9
                                        elide: Text.ElideMiddle; width: parent.width
                                    }
                                }
                            }
                            MouseArea {
                                id: tabMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                onClicked: root.toggleZenTab(modelData)
                            }
                        }
                    }
                }
            }

            // Полноценная карточка запроса разрешения ACP со всеми полями
            Rectangle {
                id: permCard
                anchors.top: capsule.bottom; anchors.topMargin: 8
                anchors.horizontalCenter: parent.horizontalCenter
                width: parent.width
                visible: root.pendingPermission !== null
                height: Math.min(270, Math.max(140, permContentColumn.implicitHeight + 20))
                radius: 16
                color: root.themePalette.permBg
                border.color: root.themePalette.permBorder
                border.width: 1

                Column {
                    id: permContentColumn
                    anchors.fill: parent; anchors.margins: 12; spacing: 8

                    RowLayout {
                        width: parent.width
                        Text { text: "Permission request"; color: root.themePalette.permTitle; font.pixelSize: 12; font.weight: Font.DemiBold }
                        Item { Layout.fillWidth: true }
                        Text {
                            text: {
                                if (!root.pendingPermission) return "";
                                const tc = root.pendingPermission.toolCall || {};
                                return tc.name || "";
                            }
                            color: root.themePalette.permSub; font.pixelSize: 11; font.weight: Font.Medium
                        }
                    }

                    // Контейнер с полным форматированным описанием без обрезки данных
                    Rectangle {
                        width: parent.width
                        height: Math.min(130, Math.max(50, fullArgsText.implicitHeight + 12))
                        radius: 8; color: root.themePalette.permArgsBg; border.color: root.themePalette.permArgsBorder; border.width: 1

                        Flickable {
                            anchors.fill: parent; anchors.margins: 6
                            contentHeight: fullArgsText.implicitHeight
                            clip: true

                            Text {
                                id: fullArgsText
                                width: parent.width - 4
                                text: root.formatToolDetails(root.pendingPermission)
                                color: root.themePalette.permArgsText; font.pixelSize: 11; font.family: "monospace"
                                wrapMode: Text.Wrap
                            }
                        }
                    }

                    // Кнопки вариантов ответа, предоставленных агентом
                    RowLayout {
                        width: parent.width; spacing: 8

                        Repeater {
                            model: (root.pendingPermission && root.pendingPermission.options && root.pendingPermission.options.length > 0)
                                   ? root.pendingPermission.options
                                   : []

                            delegate: Button {
                                required property var modelData
                                Layout.fillWidth: true; Layout.preferredHeight: 32
                                text: modelData.name || modelData.optionId
                                enabled: !root.permInFlight
                                readonly property bool isAllow: (modelData.kind && modelData.kind.indexOf("allow") !== -1) || modelData.optionId === "allow"
                                background: Rectangle {
                                    radius: 8
                                    color: isAllow ? (parent.hovered ? "#3d9e53" : "#4caf50") : (parent.hovered ? root.themePalette.surfaceHover : root.themePalette.surface)
                                    opacity: root.permInFlight ? 0.6 : 1.0
                                }
                                contentItem: Text {
                                    text: parent.text
                                    color: isAllow ? "white" : root.themePalette.text
                                    font.pixelSize: 12; font.weight: Font.Medium
                                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                }
                                onClicked: root.answerPermission(modelData.optionId)
                            }
                        }
                    }
                }
            }

            // Карточка текстового ответа
            Rectangle {
                id: responseBubble
                anchors.top: capsule.bottom; anchors.topMargin: 8
                anchors.horizontalCenter: parent.horizontalCenter
                width: Math.max(240, capsule.width)
                visible: root.expanded && !root.menuOpen && root.pendingPermission === null && root.message.length > 0
                height: Math.min(Math.round(root.bubbleMaxHeight * Math.max(0.9, root.chatScale)), Math.max(60, responseText.implicitHeight + 18) + 32)
                radius: root.bubbleRadius
                color: Qt.alpha(root.themePalette.bubbleBg, root.bgAlpha)
                border.color: root.themePalette.bubbleBorder
                border.width: 1

                Flickable {
                    anchors.fill: parent; anchors.margins: 9
                    anchors.bottomMargin: 34
                    contentHeight: responseText.implicitHeight
                    clip: true
                    ScrollBar.vertical: ScrollBar {
                        policy: ScrollBar.AsNeeded
                        width: 4
                        contentItem: Rectangle { implicitWidth: 4; radius: 2; color: root.themePalette.muted; opacity: 0.45 }
                    }

                    TextEdit {
                        id: responseText
                        width: parent.width - 8
                        text: root.formatMarkdown(root.message)
                        textFormat: TextEdit.RichText
                        wrapMode: TextEdit.Wrap
                        readOnly: true
                        selectByMouse: true
                        color: root.themePalette.bubbleText
                        font.pixelSize: root.chatFontSize
                        onLinkActivated: link => Qt.openUrlExternally(link)
                    }
                }

                RowLayout {
                    id: footer
                    anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                    anchors.leftMargin: 8; anchors.rightMargin: 8; anchors.bottomMargin: 6
                    height: 24
                    spacing: 4

                    Rectangle {
                        width: copyRow.implicitWidth + 10; height: 22; radius: 7
                        color: copyMouse.containsMouse ? root.themePalette.surfaceHover : root.themePalette.surface
                        Row {
                            id: copyRow; anchors.centerIn: parent; spacing: 4
                            Text {
                                text: root.replyCopied ? "check" : "content_copy"
                                font.family: "Material Symbols Rounded"; font.pixelSize: 13
                                color: root.replyCopied ? "#4ade80" : root.themePalette.menuSub
                                anchors.verticalCenter: parent.verticalCenter
                            }
                            Text {
                                text: root.replyCopied ? "Copied" : "Copy"
                                color: root.replyCopied ? "#4ade80" : root.themePalette.menuSub
                                font.pixelSize: 11
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                        MouseArea {
                            id: copyMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: root.copyResponse()
                        }
                    }

                    Rectangle {
                        visible: !root.voiceActive
                        width: speakRow.implicitWidth + 10; height: 22; radius: 7
                        color: (root.ttsLoading || root.ttsSpeaking)
                            ? root.themePalette.surfaceHover
                            : (speakMouse.containsMouse ? root.themePalette.surfaceHover : root.themePalette.surface)
                        border.width: (root.ttsLoading || root.ttsSpeaking) ? 1 : 0
                        border.color: root.themePalette.accent
                        Row {
                            id: speakRow; anchors.centerIn: parent; spacing: 4
                            Text {
                                text: root.ttsSpeaking ? "stop" : (root.ttsLoading ? "graphic_eq" : "volume_up")
                                font.family: "Material Symbols Rounded"; font.pixelSize: 14
                                color: (root.ttsLoading || root.ttsSpeaking) ? root.themePalette.accent : root.themePalette.menuSub
                                anchors.verticalCenter: parent.verticalCenter
                            }
                            Text {
                                text: root.ttsSpeaking ? "Stop" : (root.ttsLoading ? "Loading…" : "Speak")
                                color: (root.ttsLoading || root.ttsSpeaking) ? root.themePalette.text : root.themePalette.menuSub
                                font.pixelSize: 11
                                anchors.verticalCenter: parent.verticalCenter
                            }
                        }
                        MouseArea {
                            id: speakMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                            onClicked: root.toggleSpeakResponse()
                        }
                    }

                    Item { Layout.fillWidth: true }

                    Button {
                        visible: root.fallbackSearchUrl.length > 0
                        Layout.preferredHeight: 22
                        text: "Open search in browser"
                        onClicked: Qt.openUrlExternally(root.fallbackSearchUrl)
                    }
                    Button {
                        visible: root.failedRequestAvailable
                        Layout.preferredHeight: 22
                        text: "Recall previous message"
                        onClicked: {
                            root.expanded = true;
                            root.historyIndex = -1;
                            root.navigateHistoryUp();
                            root.failedRequestAvailable = false;
                            chat.forceActiveFocus();
                        }
                    }
                }

            }

            // Короткая контекстная реплика (Lo-Fi, Persona 5, температура/батарея)
            TextMetrics {
                id: reactionMetrics
                font: reactionLabel.font
                text: root.reactionText
            }

            Rectangle {
                id: reactionBubble
                anchors.top: capsule.bottom; anchors.topMargin: 8
                anchors.horizontalCenter: parent.horizontalCenter
                visible: !root.expanded && !root.menuOpen && root.pendingPermission === null && root.reactionText.length > 0
                width: Math.min(228, Math.max(132, reactionMetrics.width + 24))
                height: reactionLabel.implicitHeight + 16
                radius: 12
                color: root.reactionKind === "warn" ? "#3b1d1d" : root.themePalette.bubbleBg
                border.color: root.reactionKind === "warn" ? "#7f1d1d" : root.themePalette.bubbleBorder
                border.width: 1

                Text {
                    id: reactionLabel
                    anchors.fill: parent
                    anchors.margins: 8
                    text: root.reactionText
                    color: root.reactionKind === "warn" ? "#fca5a5" : root.themePalette.bubbleText
                    font.pixelSize: 12
                    font.weight: Font.Medium
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    wrapMode: Text.Wrap
                }

                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: root.reactionText = ""
                }
            }

            Shortcut {
                sequence: "Escape"
                enabled: root.expanded
                onActivated: {
                    if (root.pendingPermission !== null) {
                        const opts = (root.pendingPermission && root.pendingPermission.options) || [];
                        const denyOpt = opts.find(o => o.kind === "reject_once" || o.optionId === "deny");
                        if (denyOpt) root.answerPermission(denyOpt.optionId);
                        else if (request.running) root.cancelPrompt();
                        else root.cancelVoiceTask();
                    } else if (root.historyOpen) {
                        root.historyOpen = false;
                    } else if (root.zenTabsPickerOpen) {
                        root.zenTabsPickerOpen = false;
                    } else if (root.folderPickerOpen) {
                        root.folderPickerOpen = false;
                    } else if (root.menuOpen) {
                        root.menuOpen = false;
                    } else if (root.historyIndex !== -1) {
                        root.historyIndex = -1;
                        chat.text = root.currentDraft;
                        chat.cursorPosition = chat.text.length;
                    } else {
                        root.expanded = false;
                    }
                }
            }
        }
    }
}
