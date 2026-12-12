pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Dialogs as Dialogs
import QtQuick.Controls
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import "../services"
import "../widgets"

Flickable {
    id: root

    required property bool active
    readonly property string petDirectory: Quickshell.env("HOME") + "/.config/quickshell/chibi-pet"
    readonly property string libraryPath: (Quickshell.env("XDG_STATE_HOME")
        || (Quickshell.env("HOME") + "/.local/state")) + "/chibi-pet/avatars"
    readonly property var defaultAgents: [
        {id: "antigravity", name: "Antigravity", available: true, reason: ""},
        {id: "hermes", name: "Hermes", available: true, reason: ""},
        {id: "codex", name: "Codex", available: true, reason: ""},
        {id: "claude", name: "Claude", available: false, reason: "The configured Claude proxy is offline"}
    ]
    property var agents: defaultAgents
    property var avatars: [
        {id: "castorice", name: "Castorice", kind: "animated"}
    ]
    property string selectedAvatar: "castorice"
    property string currentAgent: "antigravity"
    property string pathAgent: ""
    readonly property var pathDetails: agents.find(agent => agent.id === pathAgent) || null
    property string defaultAgent: "antigravity"
    readonly property var currentAgentDetails: agents.find(agent => agent.id === currentAgent) || null
    property var modelConnection: ({provider:"ollama", model:""})
    property var agentModels: ({})
    property bool editingConnection: false
    property bool forgetKey: false
    property bool pickAgent: false
    readonly property var presets: [
        {name:"Custom API", url:"", modelId:""},
        {name:"Ollama", url:"http://127.0.0.1:11434/v1", modelId:""},
        {name:"LM Studio", url:"http://127.0.0.1:1234/v1", modelId:""},
        {name:"DeepSeek", url:"https://api.deepseek.com", modelId:"deepseek-flash"}
    ]
    function loadConnection(): void {
        urlEntry.text = modelConnection.url || presets[1].url;
        modelEntry.text = modelConnection.model || "";
        keyEntry.clear();
        forgetKey = false;
        discoveredModels = [];
        editingConnection = false;
    }
    function connectionArgs(): var {
        const args = {url:urlEntry.text.trim(), model:modelEntry.text.trim()};
        if (keyEntry.text.length || forgetKey) args.key = keyEntry.text;
        return args;
    }
    property var discoveredModels: []
    readonly property bool direct: currentAgent === "direct"
    readonly property var offeredModels: direct ? discoveredModels : (agentModels.availableModels || []).map(m => m.modelId)
    property bool backendExpanded: false
    property bool voiceExpanded: false
    property bool chatAppearanceExpanded: false
    property bool chatFunctionalExpanded: false
    property bool chatPluginsExpanded: false
    property string permissionMode: "default"
    property bool screenShareActive: false
    property bool pluginAddOpen: false
    property string newPluginKind: "n8n_webhook"
    property var userPlugins: []
    property var savedNotes: []
    property bool notesExpanded: false
    property string noteDeleteId: ""
    property string voiceProvider: "gemini"
    property string voiceFilter: "all"
    readonly property var filteredVoices: {
        if (!root.voiceOptions || root.voiceOptions.length === 0) return [];
        if (root.voiceProvider === "openai" || root.voiceFilter === "all") return root.voiceOptions;
        if (root.voiceFilter === "Female") return root.voiceOptions.filter(v => v.group === "Female");
        if (root.voiceFilter === "Male") return root.voiceOptions.filter(v => v.group === "Male");
        return root.voiceOptions;
    }
    property string selectedVoice: ""
    property var voiceOptions: []
    property bool openaiKeyConfigured: false
    property bool geminiKeyConfigured: false
    property bool voiceSettingsLoaded: false
    property bool showVoiceKey: false
    property bool customHasKey: false
    property bool agentBusy: false
    property bool connected: false
    property bool statusReceived: false
    property bool animations: true
    property bool desktopControlEnabled: true
    property int avatarSize: 112
    property int chatSize: 296
    property int chatOpacity: 96
    property int chatFontSize: 12
    property int bubbleMaxHeight: 245
    property int bubbleRadius: 14
    property string chatTheme: "gpt-dark"
    property string feedback: ""
    property bool failed: false
    property bool petSpawned: false
    readonly property bool changing: rpc.running
    property int settingsRevision: 0
    property bool cardSettingsExpanded: false
    property int cardHeight: 94
    property string cardColor: "theme"
    property string cardEffect: "none"
    property string cardBackground: "gradient"
    property int cardDensity: 18
    property int cardSpeed: 100
    property int cardGlow: 100
    property int cardPortraitScale: 100
    property int cardPortraitX: 0
    property int cardPortraitY: 0
    property int cardBorder: 100
    property bool cardShowName: true
    property string cardImage: ""
    property int cardImageOpacity: 45
    property string cardImageFit: "crop"

    function saveCardSettings(): void { cardSettingsSave.restart(); }
    Timer {
        id: cardSettingsSave
        interval: 250
        onTriggered: cardSettingsFile.setText(JSON.stringify({height: root.cardHeight, color: root.cardColor, effect: root.cardEffect, background: root.cardBackground, density: root.cardDensity, speed: root.cardSpeed, glow: root.cardGlow, portraitScale: root.cardPortraitScale, portraitX: root.cardPortraitX, portraitY: root.cardPortraitY, border: root.cardBorder, showName: root.cardShowName, image: root.cardImage, imageOpacity: root.cardImageOpacity, imageFit: root.cardImageFit}))
    }
    FileView {
        id: cardSettingsFile
        printErrors: false
        onSaveFailed: error => console.warn("[FileView] Cannot save " + cardSettingsFile.path + ": " + FileViewError.toString(error))
        onLoadFailed: error => {
            if (error !== FileViewError.FileNotFound)
                console.warn("[FileView] " + cardSettingsFile.path + ": " + FileViewError.toString(error));
        }
        path: Quickshell.env("HOME") + "/.config/quickshell/quasar/companion-card.json"
        preload: true
        onLoaded: {
            try {
                const data = JSON.parse(text());
                if (typeof data.height === "number" && isFinite(data.height)) root.cardHeight = Math.max(80, Math.min(220, Math.round(data.height)));
                if (data.color === "theme" || /^#[0-9a-fA-F]{6}$/.test(data.color)) root.cardColor = data.color;
                if (["none", "snow", "stars", "rain", "petals", "fireflies"].includes(data.effect)) root.cardEffect = data.effect;
                if (["gradient", "solid", "tinted"].includes(data.background)) root.cardBackground = data.background;
                if (typeof data.density === "number" && isFinite(data.density)) root.cardDensity = Math.max(4, Math.min(36, Math.round(data.density)));
                if (typeof data.speed === "number" && isFinite(data.speed)) root.cardSpeed = Math.max(25, Math.min(200, Math.round(data.speed)));
                if (typeof data.glow === "number" && isFinite(data.glow)) root.cardGlow = Math.max(0, Math.min(200, Math.round(data.glow)));
                if (typeof data.portraitScale === "number" && isFinite(data.portraitScale)) root.cardPortraitScale = Math.max(50, Math.min(150, Math.round(data.portraitScale)));
                if (typeof data.portraitX === "number" && isFinite(data.portraitX)) root.cardPortraitX = Math.max(-80, Math.min(80, Math.round(data.portraitX)));
                if (typeof data.portraitY === "number" && isFinite(data.portraitY)) root.cardPortraitY = Math.max(-30, Math.min(30, Math.round(data.portraitY)));
                if (typeof data.border === "number" && isFinite(data.border)) root.cardBorder = Math.max(0, Math.min(200, Math.round(data.border)));
                if (typeof data.showName === "boolean") root.cardShowName = data.showName;
                if (typeof data.image === "string" && (data.image === "" || data.image.startsWith("file:///"))) root.cardImage = data.image;
                if (typeof data.imageOpacity === "number" && isFinite(data.imageOpacity)) root.cardImageOpacity = Math.max(0, Math.min(100, Math.round(data.imageOpacity)));
                if (["crop", "fit", "stretch"].includes(data.imageFit)) root.cardImageFit = data.imageFit;
            } catch (e) {}
        }
    }

    function requestStatus(): void {
        if (statusProc.running || rpc.running)
            return;
        statusProc.revision = root.settingsRevision;
        statusProc.running = true;
    }

    Component.onCompleted: {
        root.failed = false;
        root.feedback = "";
        checkSpawnProc.running = true;
    }

    function applyAppearance(settings: var): void {
        if (!sizeSlider.pressed && !sizeCommit.running)
            root.avatarSize = settings.size;
        root.animations = settings.animations;
        root.selectedAvatar = settings.avatar && settings.avatar !== "violet" ? settings.avatar : "castorice";
        if (typeof settings.chat_theme === "string" && settings.chat_theme.length > 0)
            root.chatTheme = settings.chat_theme;
        if (!chatSizeCard.busy && Number.isInteger(settings.chat_size))
            root.chatSize = settings.chat_size;
        if (!chatOpacityCard.busy && Number.isInteger(settings.chat_opacity))
            root.chatOpacity = settings.chat_opacity;
        if (!chatFontSizeCard.busy && Number.isInteger(settings.chat_font_size))
            root.chatFontSize = settings.chat_font_size;
        if (!bubbleMaxHeightCard.busy && Number.isInteger(settings.bubble_max_height))
            root.bubbleMaxHeight = settings.bubble_max_height;
        if (!bubbleRadiusCard.busy && Number.isInteger(settings.bubble_radius))
            root.bubbleRadius = settings.bubble_radius;
        if (typeof settings.permission_mode === "string" && ["review", "default", "auto", "turbo"].indexOf(settings.permission_mode) !== -1)
            root.permissionMode = settings.permission_mode;
        if (typeof settings.desktop_control === "boolean")
            root.desktopControlEnabled = settings.desktop_control;
    }

    function applyLibrary(library: var): void {
        const visibleAvatars = library ? library.filter(avatar => avatar.id !== "violet-classic" && avatar.id !== "violet") : null;
        if (visibleAvatars && JSON.stringify(root.avatars) !== JSON.stringify(visibleAvatars))
            root.avatars = visibleAvatars;
    }

    clip: true
    contentWidth: width
    contentHeight: content.implicitHeight
    boundsBehavior: Flickable.StopAtBounds
    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

    function call(action: string, args: var): void {
        if (rpc.running)
            return;
        rpc.action = action;
        root.settingsRevision++;
        root.feedback = action === "set_agent" ? LocaleService.t("chibi.switching_agent", "Switching agent…") : LocaleService.t("chibi.saving", "Saving…");
        root.failed = false;
        rpc.payload = JSON.stringify(Object.assign({action: action}, args));
        rpc.command = ["python3", root.petDirectory + "/daemon.py", "call", "-"];
        rpc.running = true;
    }

    function showError(message: string): void {
        root.feedback = message;
        root.failed = true;
    }

    function isConnectionError(message: string): bool {
        if (!message)
            return false;
        return message.indexOf("Не удалось связаться с сервисом") === 0
            || message === LocaleService.t("chibi.overlay_unavailable", "Chibi overlay is unavailable")
            || message === LocaleService.t("chibi.no_response", "Chibi did not return a settings response");
    }

    function runPetCommand(command: string, extraArgs: var): void {
        if (petCommand.running)
            return;
        petCommand.action = command;
        const cmd = ["qs", "-c", "chibi-pet", "ipc", "call", "pet", command];
        if (extraArgs && extraArgs.length) {
            for (let i = 0; i < extraArgs.length; i++)
                cmd.push(String(extraArgs[i]));
        }
        petCommand.command = cmd;
        petCommand.running = true;
    }

    function toggleSpawn(): void {
        const nextState = !root.petSpawned;
        root.petSpawned = nextState;
        if (root.failed && root.isConnectionError(root.feedback)) {
            root.failed = false;
            root.feedback = "";
        }
        spawnToggleProc.toSpawn = nextState;
        spawnToggleProc.running = true;
    }

    // Gemini Live uses these named voices; categories follow Google's published
    // Gemini-TTS voice list and are an approximate guide for Live rendering.
    function classifyVoices(names: var, provider: string): var {
        if (provider === "openai")
            return names.map(name => ({name: name, label: name, group: ""}));
        const female = ["Achernar", "Aoede", "Autonoe", "Callirrhoe", "Despina",
            "Erinome", "Gacrux", "Kore", "Laomedeia", "Leda", "Pulcherrima",
            "Sulafat", "Vindemiatrix", "Zephyr"];
        const male = ["Achird", "Algenib", "Algieba", "Alnilam", "Charon", "Enceladus",
            "Fenrir", "Iapetus", "Orus", "Puck", "Rasalgethi", "Sadachbia", "Sadaltager",
            "Schedar", "Umbriel", "Zubenelgenubi"];
        return names.map(name => {
            const group = female.includes(name) ? "Female" : male.includes(name) ? "Male" : "Other";
            const groupLabel = group === "Female" ? LocaleService.t("chibi.voice_female", "Female")
                : group === "Male" ? LocaleService.t("chibi.voice_male", "Male")
                : LocaleService.t("chibi.voice_other", "Other");
            return {name: name, label: groupLabel + " · " + name, group: group};
        }).sort((a, b) => {
            const rank = {Female: 0, Male: 1, Other: 2};
            return rank[a.group] - rank[b.group] || a.name.localeCompare(b.name);
        });
    }

    function permissionLabel(mode: string): string {
        const labels = {
            "review": "Request Review",
            "default": "Default",
            "auto": "Auto",
            "turbo": "Turbo"
        };
        return labels[mode] || "Default";
    }

    function refreshPlugins(): void {
        if (!root.connected || pluginsProc.running)
            return;
        pluginsProc.action = "list_plugins";
        pluginsProc.command = ["python3", root.petDirectory + "/daemon.py", "call", '{"action":"list_plugins"}'];
        pluginsProc.running = true;
    }

    function notesRequest(operation: string, fields: var): void {
        if (notesProc.running) return;
        notesProc.operation = operation;
        notesProc.payload = JSON.stringify(Object.assign({action: "notes_panel", operation: operation}, fields || {})) + "\n";
        notesProc.running = true;
    }

    Process {
        id: notesProc
        property string operation: ""
        property string payload: ""
        command: ["python3", root.petDirectory + "/daemon.py", "call", "-"]
        stdinEnabled: true
        onStarted: { write(payload); payload = ""; }
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const result = JSON.parse(text);
                    if (!result.ok) { root.showError(result.error || "Unable to update notes"); return; }
                    root.savedNotes = result.notes || [];
                    if (notesProc.operation === "save") { noteTitle.text = ""; noteBody.text = ""; }
                    root.noteDeleteId = "";
                } catch (e) { root.showError("Unable to read notes"); }
            }
        }
    }

    function pluginRpc(action: string, args: var): void {
        if (pluginsProc.running)
            return;
        pluginsProc.action = action;
        pluginsProc.command = ["python3", root.petDirectory + "/daemon.py", "call", JSON.stringify(Object.assign({action: action}, args || {}))];
        pluginsProc.running = true;
    }

    function refreshVoiceSettings(): void {
        if (!root.active || !root.currentAgent || voiceSettingsProc.running)
            return;
        voiceSettingsProc.saving = false;
        voiceSettingsProc.backend = root.currentAgent;
        voiceSettingsProc.command = ["python3", root.petDirectory + "/voice/voice_settings.py", root.currentAgent];
        voiceSettingsProc.running = true;
    }

    onCurrentAgentChanged: {
        root.voiceFilter = "all";
        root.refreshVoiceSettings();
    }
    onActiveChanged: {
        if (active) {
            root.requestStatus();
            root.refreshVoiceSettings();
            root.refreshPlugins();
        }
    }

    Timer {
        interval: 1800
        repeat: true
        running: root.active
        onTriggered: root.requestStatus()
    }

    Timer {
        id: refreshAfterChange
        interval: 120
        onTriggered: root.requestStatus()
    }

    Process {
        id: statusProc
        property int revision
        command: ["python3", root.petDirectory + "/daemon.py", "call", '{"action":"settings_status"}']
        stdout: StdioCollector {
            onStreamFinished: {
                if (statusProc.revision !== root.settingsRevision)
                    return;
                root.statusReceived = true;
                try {
                    const result = JSON.parse(text);
                    const wasConnected = root.connected;
                    root.connected = result.ok === true;
                    if (!root.connected) {
                        root.agentBusy = false;
                        return;
                    }
                    if (!wasConnected || (root.failed && root.isConnectionError(root.feedback))) {
                        root.failed = false;
                        root.feedback = "";
                    }
                    if (!wasConnected)
                        root.refreshPlugins();
                    if (result.agent)
                        root.currentAgent = result.agent;
                    if (result.default_agent)
                        root.defaultAgent = result.default_agent;
                    const cfg = result.model_connection || {};
                    if (JSON.stringify(cfg) !== JSON.stringify(root.modelConnection)) {
                        root.modelConnection = cfg;
                        if (!root.editingConnection) root.loadConnection();
                    }
                    root.agentModels = result.agent_models || {};
                    root.agentBusy = !!result.busy;
                    const agents = result.available_agents || [];
                    if (agents.length > 0 && JSON.stringify(root.agents) !== JSON.stringify(agents))
                        root.agents = agents;
                    root.applyLibrary(result.avatars);
                    root.applyAppearance(result.pet_settings);

                } catch (error) {
                    root.connected = false;
                    root.agentBusy = false;
                }
            }
        }
    }

    Process {
        id: rpc
        property string payload: ""
        stdinEnabled: true
        onStarted: { write(payload + "\n"); payload = ""; }
        property string action
        stdout: StdioCollector {
            onStreamFinished: {
                refreshAfterChange.restart();
                try {
                    const result = JSON.parse(text);
                    if (!result.ok) {
                        root.showError(result.error || LocaleService.t("chibi.error_apply", "Unable to apply this setting"));
                        return;
                    }
                    root.applyLibrary(result.avatars);
                    if (result.pet_settings)
                        root.applyAppearance(result.pet_settings);
                    if (rpc.action === "list_models") {
                        root.discoveredModels = result.models || [];
                        root.feedback = root.discoveredModels.length ? "" : (root.direct ? "No installed models found" : "This agent manages its own model");
                        return;
                    }
                    if (rpc.action === "check_model") {
                        root.feedback = "Connection verified · model responded";
                        return;
                    }
                    if (rpc.action === "set_model" && result.model_connection) {
                        root.modelConnection = result.model_connection;
                        root.loadConnection();
                    }
                    if (rpc.action === "load_avatar")
                        avatarGallery.startEditing(result.drawing);
                    if (rpc.action === "save_avatar")
                        avatarGallery.openPanel = "";
                    if (rpc.action === "set_agent") {
                        root.currentAgent = result.agent;
                        root.pickAgent = false;
                        root.feedback = LocaleService.t("chibi.agent_selected", "%1 selected").arg(result.agent_name);
                        root.refreshPlugins();
                        if (root.petSpawned)
                            root.runPetCommand("refreshPlugins");
                    } else {
                        root.feedback = "";
                    }
                } catch (error) {
                    root.showError(LocaleService.t("chibi.no_response", "Chibi did not return a settings response"));
                }
            }
        }
    }

    Dialogs.FileDialog {
        id: cardImagePicker
        title: "Choose card background"
        nameFilters: ["Images (*.png *.jpg *.jpeg *.webp *.bmp)"]
        onAccepted: { root.cardImage = selectedFile.toString(); root.saveCardSettings(); }
    }

    Dialogs.FileDialog {
        id: executablePicker
        property bool cli: false
        title: cli ? LocaleService.t("chibi.choose_cli", "Choose the agent CLI executable") : LocaleService.t("chibi.choose_acp", "Choose the ACP agent executable")
        onAccepted: {
            const path = decodeURIComponent(selectedFile.toString().replace(/^file:\/\//, ""));
            if (cli) cliPath.text = path;
            else agentPath.text = path;
        }
    }

    Process {
        id: voiceSettingsProc
        property bool saving: false
        property string backend: ""
        property string keyInput: ""
        stdinEnabled: true
        onStarted: {
            if (keyInput.length) {
                voiceSettingsProc.write(keyInput + "\n");
                keyInput = "";
            }
        }
        onExited: if (root.active && backend !== root.currentAgent) root.refreshVoiceSettings()
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const result = JSON.parse(text);
                    if (!result.ok) {
                        root.showError(result.error || LocaleService.t("chibi.error_save_voice", "Unable to save the voice"));
                        return;
                    }
                    if (result.backend === root.currentAgent) {
                        root.selectedVoice = result.voice;
                        root.voiceProvider = result.provider;
                        root.voiceOptions = root.classifyVoices(result.voices || [], result.provider);
                    }
                    root.openaiKeyConfigured = Boolean(result.key_configured);
                    root.geminiKeyConfigured = Boolean(result.gemini_key_configured);
                    root.voiceSettingsLoaded = true;
                    if (result.custom) {
                        customVoiceUrl.text = result.custom.url || "";
                        customVoiceModel.text = result.custom.model || "";
                        customVoiceName.text = result.custom.voice || "";
                        root.customHasKey = Boolean(result.custom.has_key);
                    }
                    if (voiceSettingsProc.saving) {
                        root.feedback = "";
                        root.failed = false;
                    }
                } catch (error) {
                    root.showError(LocaleService.t("chibi.error_read_voice", "Unable to read voice settings"));
                }
            }
        }
    }

    Process {
        id: petCommand
        property string action
        onExited: code => {
            if (code !== 0) {
                root.petSpawned = false;
                root.showError(LocaleService.t("chibi.overlay_unavailable", "Chibi overlay is unavailable"));
            } else if (petCommand.action === "openChat" || petCommand.action === "startVoice") {
                root.petSpawned = true;
                GlobalService.closeLeftCenter();
            } else if (petCommand.action === "toggleScreenShare") {
                screenShareSyncProc.running = true;
            }
        }
    }

    Process {
        id: screenShareSyncProc
        command: ["qs", "-c", "chibi-pet", "ipc", "call", "pet", "isScreenShareActive"]
        stdout: StdioCollector {
            onStreamFinished: {
                const v = text.trim().toLowerCase();
                if (v === "true" || v === "false")
                    root.screenShareActive = (v === "true");
            }
        }
    }

    Process {
        id: pluginsProc
        property string action: ""
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const res = JSON.parse(text);
                    if (!res.ok) {
                        root.showError(res.error || "Plugin error");
                        return;
                    }
                    if (res.plugins) root.userPlugins = res.plugins;
                    if (pluginsProc.action === "add_plugin") {
                        newPlugNameField.text = "";
                        newPlugTargetField.text = "";
                        root.pluginAddOpen = false;
                        root.feedback = "";
                        root.failed = false;
                    }
                    if (root.petSpawned)
                        root.runPetCommand("refreshPlugins");
                } catch (e) { root.showError("Unable to read plugin response"); }
            }
        }
    }

    Process {
        id: permModeProc
        stdout: StdioCollector {
            onStreamFinished: {
                try {
                    const res = JSON.parse(text);
                    if (res.ok && res.mode) {
                        root.permissionMode = res.mode;
                        root.feedback = "";
                        root.failed = false;
                    } else if (res.error) {
                        root.showError(res.error);
                    }
                } catch (e) {}
            }
        }
    }

    Process {
        id: spawnToggleProc
        property bool toSpawn: false
        command: toSpawn
            ? ["bash", "-c", "systemctl --user start chibi-pet 2>/dev/null || nohup qs -c chibi-pet </dev/null >/dev/null 2>&1 &"]
            : ["bash", "-c", "systemctl --user stop chibi-pet 2>/dev/null || true; qs -c chibi-pet kill 2>/dev/null || true"]
        onExited: {
            checkSpawnTimer.restart();
            refreshAfterChange.restart();
        }
    }

    Process {
        id: checkSpawnProc
        property bool found: false
        command: ["qs", "-c", "chibi-pet", "list", "--json"]
        stdout: StdioCollector {
            onStreamFinished: {
                try { const instances = JSON.parse(text); checkSpawnProc.found = Array.isArray(instances) && instances.length > 0; }
                catch (e) { checkSpawnProc.found = false; }
            }
        }
        onStarted: found = false
        onExited: code => {
            root.petSpawned = code === 0 && found;
            if (root.petSpawned && root.active && !screenShareSyncProc.running)
                screenShareSyncProc.running = true;
        }
    }

    Timer {
        id: checkSpawnTimer
        interval: 1500
        running: true
        repeat: true
        onTriggered: {
            if (!checkSpawnProc.running && !spawnToggleProc.running)
                checkSpawnProc.running = true;
        }
    }

    component Caption: Text {
        color: AppearanceService.colOnSurfaceVariant
        font.family: AppearanceService.fontFamily
        font.pixelSize: 12
        wrapMode: Text.WordWrap
    }

    component SectionTitle: Text {
        color: AppearanceService.colOnSurface
        font.family: AppearanceService.fontFamily
        font.pixelSize: 14
        font.weight: Font.DemiBold
    }

    component PanelButton: Button {
        id: button
        leftPadding: 12
        rightPadding: 12
        font.family: AppearanceService.fontFamily
        font.pixelSize: 12
        contentItem: Text {
            text: button.text
            color: button.enabled ? AppearanceService.colOnSurface : AppearanceService.colOnSurfaceVariant
            font: button.font
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
        background: Rectangle {
            implicitHeight: 34
            radius: 10
            color: Qt.alpha(AppearanceService.colOnSurface, button.hovered || button.down ? 0.13 : 0.07)
            border.width: button.visualFocus ? 1 : 0
            border.color: AppearanceService.colPrimary
        }
    }

    component CardSlider: Slider {
        id: control
        Layout.fillWidth: true
        Layout.preferredHeight: 22
        leftPadding: 7
        rightPadding: 7
        topPadding: 0
        bottomPadding: 0
        background: Rectangle {
            x: control.leftPadding
            y: (control.height - height) / 2
            width: control.availableWidth
            height: 4
            radius: 2
            color: Qt.alpha(AppearanceService.colOnSurface, 0.18)
            Rectangle {
                width: control.visualPosition * parent.width
                height: parent.height
                radius: 2
                color: AppearanceService.colPrimary
            }
        }
        handle: Rectangle {
            x: control.leftPadding + control.visualPosition * (control.availableWidth - width)
            y: (control.height - height) / 2
            width: 16
            height: 16
            radius: 8
            color: control.enabled ? AppearanceService.colOnSurface : AppearanceService.colOnSurfaceVariant
            border.width: control.visualFocus ? 2 : 0
            border.color: AppearanceService.colPrimary
        }
    }

    component AppearanceSliderCard: Rectangle {
        id: card
        property string title: ""
        property string unit: " px"
        property real fromVal: 0
        property real toVal: 100
        property real stepVal: 1
        property int settingValue: 0
        property string settingKey: ""
        property string ipcMethod: ""
        readonly property bool busy: slider.pressed || commitTimer.running
        signal sliderChanged(int val)

        Layout.fillWidth: true
        implicitHeight: cardCol.implicitHeight + 18
        radius: 12
        color: Qt.alpha(AppearanceService.colOnSurface, 0.055)

        ColumnLayout {
            id: cardCol
            anchors.fill: parent
            anchors.margins: 9
            spacing: 4

            RowLayout {
                Layout.fillWidth: true
                Text {
                    Layout.fillWidth: true
                    text: card.title
                    color: AppearanceService.colOnSurfaceVariant
                    font.family: AppearanceService.fontFamily
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                }
                Text {
                    text: Math.round(slider.value) + card.unit
                    color: AppearanceService.colOnSurfaceVariant
                    font.family: AppearanceService.fontFamily
                    font.pixelSize: 12
                }
            }

            Slider {
                id: slider
                Layout.fillWidth: true
                Accessible.name: card.title
                Layout.preferredHeight: 22
                leftPadding: 7
                rightPadding: 7
                topPadding: 0
                bottomPadding: 0
                background: Rectangle {
                    x: slider.leftPadding
                    y: (slider.height - height) / 2
                    width: slider.availableWidth
                    height: 4
                    radius: 2
                    color: Qt.alpha(AppearanceService.colOnSurface, 0.18)
                    Rectangle {
                        width: slider.visualPosition * parent.width
                        height: parent.height
                        radius: 2
                        color: AppearanceService.colPrimary
                    }
                }
                handle: Rectangle {
                    x: slider.leftPadding + slider.visualPosition * (slider.availableWidth - width)
                    y: (slider.height - height) / 2
                    width: 16
                    height: 16
                    radius: 8
                    color: slider.enabled ? AppearanceService.colOnSurface : AppearanceService.colOnSurfaceVariant
                    border.width: slider.visualFocus ? 2 : 0
                    border.color: AppearanceService.colPrimary
                }
                from: card.fromVal
                to: card.toVal
                stepSize: card.stepVal
                value: card.settingValue
                Component.onCompleted: value = Qt.binding(() => card.settingValue)
                enabled: root.connected && !root.changing
                onMoved: {
                    const val = Math.round(slider.value);
                    card.sliderChanged(val);
                    if (root.petSpawned && card.ipcMethod)
                        root.runPetCommand(card.ipcMethod, [val]);
                    commitTimer.restart();
                }
            }

            Timer {
                id: commitTimer
                interval: 220
                onTriggered: {
                    if (slider.pressed || rpc.running)
                        restart();
                    else if (card.settingKey) {
                        const changes = {};
                        changes[card.settingKey] = Math.round(slider.value);
                        root.call("set_pet_settings", {changes: changes});
                    }
                }
            }
        }
    }

    property bool promptExpanded: false
    property bool promptProfileLoaded: false
    property var characterDrafts: ({})
    function loadPromptCharacter(): void {
        if (!root.promptExpanded || promptProc.running || root.loadedCharacterAvatar === root.selectedAvatar)
            return;
        promptProc.payload = "";
        promptProc.requestedAvatar = root.selectedAvatar;
        promptProc.command = ["python3", root.petDirectory + "/prompt_profile.py", promptProc.requestedAvatar];
        promptProc.running = true;
    }
    onSelectedAvatarChanged: {
        if (root.loadedCharacterAvatar) {
            const drafts = Object.assign({}, root.characterDrafts);
            drafts[root.loadedCharacterAvatar] = characterInput.text;
            root.characterDrafts = drafts;
        }
        root.loadedCharacterAvatar = "";
        if (Object.prototype.hasOwnProperty.call(root.characterDrafts, root.selectedAvatar)) {
            characterInput.text = root.characterDrafts[root.selectedAvatar];
            root.loadedCharacterAvatar = root.selectedAvatar;
        } else {
            characterInput.text = "";
        }
        Qt.callLater(root.loadPromptCharacter);
    }
    property string loadedCharacterAvatar: ""
    Process {
        id: promptProc
        property string payload: ""
        property string requestedAvatar: ""
        stdinEnabled: true
        onStarted: { if (payload) { write(payload + "\n"); payload = ""; } }
        onExited: {
            if (requestedAvatar !== root.selectedAvatar)
                Qt.callLater(root.loadPromptCharacter);
        }
        stdout: StdioCollector { onStreamFinished: {
            try {
                const r = JSON.parse(text);
                if (!r.ok) { root.showError(r.error || "Unable to save instructions"); return; }
                if (!root.promptProfileLoaded) {
                    behaviorInput.text = r.profile.behavior;
                    communicationInput.text = r.profile.communication;
                    contextInput.text = r.profile.context;
                    root.promptProfileLoaded = true;
                }
                if (r.avatar === root.selectedAvatar && !root.loadedCharacterAvatar) {
                    characterInput.text = r.character || "";
                    root.loadedCharacterAvatar = r.avatar;
                }
            } catch(e) { root.showError("Unable to read instructions"); }
        } }
    }

    ColumnLayout {
        id: content
        width: root.width
        spacing: 6

        SectionTitle { text: LocaleService.t("chibi.title", "Компаньон") }

        CompanionCard {
            id: companionCard
            Layout.fillWidth: true
            avatars: root.avatars
            libraryPath: root.libraryPath
            selectedAvatar: root.selectedAvatar
            cardHeight: root.cardHeight
            cardColor: root.cardColor
            cardEffect: root.cardEffect
            effectActive: root.active
            effectDensity: root.cardDensity
            effectSpeed: root.cardSpeed
            glowStrength: root.cardGlow
            cardBackground: root.cardBackground
            portraitScale: root.cardPortraitScale
            portraitOffsetX: root.cardPortraitX
            portraitOffsetY: root.cardPortraitY
            borderStrength: root.cardBorder
            showName: root.cardShowName
            backgroundImage: root.cardImage
            imageOpacity: root.cardImageOpacity
            imageFit: root.cardImageFit
        }

        PanelButton {
            Layout.fillWidth: true
            text: (root.cardSettingsExpanded ? "▾  " : "▸  ") + "Card appearance"
            onClicked: root.cardSettingsExpanded = !root.cardSettingsExpanded
        }

        Rectangle {
            Layout.fillWidth: true
            visible: root.cardSettingsExpanded
            implicitHeight: cardControls.implicitHeight + 20
            radius: 12
            color: Qt.alpha(AppearanceService.colOnSurface, 0.055)
            ColumnLayout {
                id: cardControls
                anchors.fill: parent
                anchors.margins: 10
                spacing: 7
                RowLayout {
                    Layout.fillWidth: true
                    Caption { text: "Height"; Layout.fillWidth: true }
                    Caption { text: root.cardHeight + " px" }
                }
                CardSlider {
                    Layout.fillWidth: true
                    from: 80; to: 220; stepSize: 1
                    value: root.cardHeight
                    onMoved: { root.cardHeight = Math.round(value); root.saveCardSettings(); }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Caption { text: "Character size"; Layout.fillWidth: true }
                    Caption { text: root.cardPortraitScale + "%" }
                }
                CardSlider {
                    from: 50; to: 150; stepSize: 5; value: root.cardPortraitScale
                    Accessible.name: "Character size"
                    onMoved: { root.cardPortraitScale = Math.round(value); root.saveCardSettings(); }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Caption { text: "Horizontal position"; Layout.fillWidth: true }
                    Caption { text: root.cardPortraitX + " px" }
                }
                CardSlider {
                    from: -80; to: 80; stepSize: 1; value: root.cardPortraitX
                    Accessible.name: "Horizontal position"
                    onMoved: { root.cardPortraitX = Math.round(value); root.saveCardSettings(); }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Caption { text: "Vertical position"; Layout.fillWidth: true }
                    Caption { text: root.cardPortraitY + " px" }
                }
                CardSlider {
                    from: -30; to: 30; stepSize: 1; value: root.cardPortraitY
                    Accessible.name: "Vertical position"
                    onMoved: { root.cardPortraitY = Math.round(value); root.saveCardSettings(); }
                }
                PanelButton {
                    Layout.fillWidth: true
                    text: (root.cardShowName ? "✓  " : "") + "Show character name"
                    onClicked: { root.cardShowName = !root.cardShowName; root.saveCardSettings(); }
                }
                Caption { text: "Color" }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 7
                    Repeater {
                        model: ["theme", "#9abaff", "#c49aff", "#ff9db9", "#ffc979", "#8ad9b1"]
                        delegate: Rectangle {
                            required property string modelData
                            Layout.preferredWidth: 25
                            Layout.preferredHeight: 25
                            radius: 13
                            color: modelData === "theme" ? AppearanceService.colPrimary : modelData
                            border.width: root.cardColor.toLowerCase() === modelData.toLowerCase() ? 2 : 0
                            border.color: AppearanceService.colOnSurface
                            MouseArea { anchors.fill: parent; onClicked: { root.cardColor = parent.modelData; root.saveCardSettings(); } }
                        }
                    }
                    TextField {
                        id: cardColorInput
                        Layout.fillWidth: true
                        Layout.minimumWidth: 60
                        placeholderText: "#RRGGBB"
                        text: root.cardColor === "theme" ? "" : root.cardColor
                        font.pixelSize: 11
                        color: AppearanceService.colOnSurface
                        selectByMouse: true
                        background: Rectangle { radius: 7; color: Qt.alpha(AppearanceService.colOnSurface, 0.08) }
                        Connections {
                            target: root
                            function onCardColorChanged() {
                                if (!cardColorInput.activeFocus) cardColorInput.text = root.cardColor === "theme" ? "" : root.cardColor;
                            }
                        }
                        onEditingFinished: {
                            if (/^#[0-9a-fA-F]{6}$/.test(text.trim())) { root.cardColor = text.trim(); root.saveCardSettings(); }
                            else text = root.cardColor === "theme" ? "" : root.cardColor;
                        }
                    }
                }
                Caption { text: "Background" }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 5
                    Repeater {
                        model: [{id:"gradient", label:"Gradient"}, {id:"solid", label:"Solid"}, {id:"tinted", label:"Tinted"}]
                        delegate: PanelButton {
                            required property var modelData
                            Layout.fillWidth: true
                            text: (root.cardBackground === modelData.id ? "✓ " : "") + modelData.label
                            onClicked: { root.cardBackground = modelData.id; root.saveCardSettings(); }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 5
                    PanelButton {
                        Layout.fillWidth: true
                        text: root.cardImage.length ? "Change background image" : "Choose background image"
                        onClicked: cardImagePicker.open()
                    }
                    PanelButton {
                        visible: root.cardImage.length > 0
                        text: "Remove"
                        onClicked: { root.cardImage = ""; root.saveCardSettings(); }
                    }
                }
                Caption {
                    Layout.fillWidth: true
                    visible: root.cardImage.length > 0
                    text: companionCard.backgroundImageError ? "Image unavailable — choose it again" : decodeURIComponent(root.cardImage.split("/").pop())
                    elide: Text.ElideMiddle
                    maximumLineCount: 1
                    color: companionCard.backgroundImageError ? AppearanceService.colError : AppearanceService.colOnSurfaceVariant
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: root.cardImage.length > 0
                    Caption { text: "Image opacity"; Layout.fillWidth: true }
                    Caption { text: root.cardImageOpacity + "%" }
                }
                CardSlider {
                    visible: root.cardImage.length > 0
                    from: 0; to: 100; stepSize: 1; value: root.cardImageOpacity
                    Accessible.name: "Image opacity"
                    onMoved: { root.cardImageOpacity = Math.round(value); root.saveCardSettings(); }
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: root.cardImage.length > 0
                    spacing: 5
                    Repeater {
                        model: [{id:"crop", label:"Fill"}, {id:"fit", label:"Fit"}, {id:"stretch", label:"Stretch"}]
                        delegate: PanelButton {
                            required property var modelData
                            Layout.fillWidth: true
                            text: (root.cardImageFit === modelData.id ? "✓ " : "") + modelData.label
                            onClicked: { root.cardImageFit = modelData.id; root.saveCardSettings(); }
                        }
                    }
                }
                Caption { text: "Background animation" }
                GridLayout {
                    Layout.fillWidth: true
                    columns: 3
                    columnSpacing: 5
                    rowSpacing: 5
                    Repeater {
                        model: [{id:"none", label:"None"}, {id:"snow", label:"Snow"}, {id:"stars", label:"Stars"}, {id:"rain", label:"Rain"}, {id:"petals", label:"Petals"}, {id:"fireflies", label:"Fireflies"}]
                        delegate: PanelButton {
                            required property var modelData
                            Layout.fillWidth: true
                            text: (root.cardEffect === modelData.id ? "✓  " : "") + modelData.label
                            onClicked: { root.cardEffect = modelData.id; root.saveCardSettings(); }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Caption { text: "Border"; Layout.fillWidth: true }
                    Caption { text: root.cardBorder + "%" }
                }
                CardSlider {
                    from: 0; to: 200; stepSize: 5; value: root.cardBorder
                    Accessible.name: "Border"
                    onMoved: { root.cardBorder = Math.round(value); root.saveCardSettings(); }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Caption { text: "Glow"; Layout.fillWidth: true }
                    Caption { text: root.cardGlow + "%" }
                }
                CardSlider {
                    Layout.fillWidth: true
                    from: 0; to: 200; stepSize: 5; value: root.cardGlow
                    onMoved: { root.cardGlow = Math.round(value); root.saveCardSettings(); }
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: root.cardEffect !== "none"
                    Caption { text: "Amount"; Layout.fillWidth: true }
                    Caption { text: root.cardDensity }
                }
                CardSlider {
                    Layout.fillWidth: true
                    visible: root.cardEffect !== "none"
                    from: 4; to: 36; stepSize: 1; value: root.cardDensity
                    onMoved: { root.cardDensity = Math.round(value); root.saveCardSettings(); }
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: root.cardEffect !== "none"
                    Caption { text: "Speed"; Layout.fillWidth: true }
                    Caption { text: root.cardSpeed + "%" }
                }
                CardSlider {
                    Layout.fillWidth: true
                    visible: root.cardEffect !== "none"
                    from: 25; to: 200; stepSize: 5; value: root.cardSpeed
                    onMoved: { root.cardSpeed = Math.round(value); root.saveCardSettings(); }
                }
                PanelButton {
                    Layout.fillWidth: true
                    text: "Reset card appearance"
                    onClicked: {
                        root.cardHeight = 94; root.cardColor = "theme"; root.cardEffect = "none";
                        root.cardBackground = "gradient"; root.cardDensity = 18; root.cardSpeed = 100; root.cardGlow = 100;
                        root.cardPortraitScale = 100; root.cardPortraitX = 0; root.cardPortraitY = 0;
                        root.cardBorder = 100; root.cardShowName = true;
                        root.cardImage = ""; root.cardImageOpacity = 45; root.cardImageFit = "crop";
                        root.saveCardSettings();
                    }
                }
            }
        }

        Caption {
            Layout.fillWidth: true
            visible: root.failed && text.length > 0 && text !== "Instructions saved"
            text: root.feedback
            color: AppearanceService.colError
        }

        PanelButton {
            id: spawnButton
            objectName: "chibi-spawn-toggle"
            Layout.fillWidth: true
            text: root.petSpawned ? LocaleService.t("chibi.despawn", "Despawn") : LocaleService.t("chibi.spawn", "Spawn")
            onClicked: root.toggleSpawn()
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 6
            PanelButton {
                Layout.fillWidth: true
                text: LocaleService.t("chibi.open_chat", "Open chat")
                enabled: root.petSpawned
                onClicked: root.runPetCommand("openChat")
            }
            PanelButton {
                Layout.fillWidth: true
                objectName: "chibi-start-voice"
                text: LocaleService.t("chibi.start_voice", "Start voice")
                enabled: root.petSpawned
                onClicked: root.runPetCommand("startVoice")
            }
        }

        AvatarGallery {
            id: avatarGallery
            Layout.fillWidth: true
            avatars: root.avatars
            libraryPath: root.libraryPath
            petDirectory: root.petDirectory
            selectedAvatar: root.selectedAvatar
            connected: root.connected
            busy: root.changing
            onSelectRequested: avatar => root.call("set_pet_settings", {changes: {avatar: avatar}})
            onEditRequested: avatar => root.call("load_avatar", {avatar: avatar})
            onDeleteRequested: avatar => root.call("delete_avatar", {avatar: avatar})
            onRestoreBuiltinsRequested: root.call("restore_builtin_avatars", {})
            onSaveRequested: (name, pixels) => root.call("save_avatar", {name: name, pixels: pixels})
            onPublished: { root.requestStatus(); }
        }

        Rectangle {
            Layout.fillWidth: true
            visible: avatarGallery.openPanel.length > 0
            implicitHeight: settingsContent.implicitHeight + 16
            radius: 14
            color: Qt.alpha(AppearanceService.colOnSurface, 0.055)

            ColumnLayout {
                id: settingsContent
                anchors.fill: parent
                anchors.margins: 8
                spacing: 3

                RowLayout {
                    Layout.fillWidth: true
                    Caption { Layout.fillWidth: true; text: LocaleService.t("chibi.avatar_size", "Avatar size") }
                    Caption { text: Math.round(sizeSlider.value) + " px" }
                }

                Slider {
                    id: sizeSlider
                    Layout.fillWidth: true
                    Accessible.name: LocaleService.t("chibi.avatar_size", "Avatar size")
                    Layout.preferredHeight: 22
                    leftPadding: 7
                    rightPadding: 7
                    topPadding: 0
                    bottomPadding: 0
                    background: Rectangle {
                        x: sizeSlider.leftPadding
                        y: (sizeSlider.height - height) / 2
                        width: sizeSlider.availableWidth
                        height: 4
                        radius: 2
                        color: Qt.alpha(AppearanceService.colOnSurface, 0.18)
                        Rectangle {
                            width: sizeSlider.visualPosition * parent.width
                            height: parent.height
                            radius: 2
                            color: AppearanceService.colPrimary
                        }
                    }
                    handle: Rectangle {
                        x: sizeSlider.leftPadding + sizeSlider.visualPosition * (sizeSlider.availableWidth - width)
                        y: (sizeSlider.height - height) / 2
                        width: 16
                        height: 16
                        radius: 8
                        color: sizeSlider.enabled ? AppearanceService.colOnSurface : AppearanceService.colOnSurfaceVariant
                        border.width: sizeSlider.visualFocus ? 2 : 0
                        border.color: AppearanceService.colPrimary
                    }
                    from: 80
                    to: 300
                    stepSize: 4
                    value: root.avatarSize
                    enabled: root.connected && !root.changing
                    onMoved: sizeCommit.restart()
                }

                Timer {
                    id: sizeCommit
                    interval: 220
                    onTriggered: {
                        if (sizeSlider.pressed || rpc.running)
                            restart();
                        else
                            root.call("set_pet_settings", {changes: {size: Math.round(sizeSlider.value)}});
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Caption { Layout.fillWidth: true; text: LocaleService.t("chibi.avatar_animations", "Avatar animations") }
                    Switch {
                        id: animationSwitch
                        Accessible.name: LocaleService.t("chibi.avatar_animations", "Avatar animations")
                        Layout.preferredWidth: 42
                        Layout.preferredHeight: 26
                        padding: 0
                        indicator: Rectangle {
                            x: (animationSwitch.width - width) / 2
                            y: (animationSwitch.height - height) / 2
                            width: 36
                            height: 20
                            radius: height / 2
                            color: animationSwitch.checked ? AppearanceService.colPrimary
                                : Qt.alpha(AppearanceService.colOnSurface, 0.18)
                            border.width: animationSwitch.visualFocus ? 2 : 0
                            border.color: AppearanceService.colOnSurface
                            Rectangle {
                                x: animationSwitch.checked ? parent.width - width - 3 : 3
                                y: (parent.height - height) / 2
                                width: 14
                                height: 14
                                radius: width / 2
                                color: animationSwitch.checked ? AppearanceService.colOnPrimary : AppearanceService.colOnSurfaceVariant
                                Behavior on x { NumberAnimation { duration: AppearanceService.reduceMotion ? 0 : 100 } }
                            }
                        }
                        checked: root.animations
                        enabled: root.connected && !root.changing
                        onClicked: root.call("set_pet_settings", {changes: {animations: checked}})
                    }
                }

            }
        }

        SectionTitle { Layout.topMargin: 5; text: LocaleService.t("chibi.backend", "Backend") }

        Caption {
            Layout.fillWidth: true
            text: !root.connected ? (root.statusReceived ? LocaleService.t("chibi.disconnected_reconnecting", "Chibi service disconnected. Reconnecting…") : LocaleService.t("chibi.connecting", "Connecting to Chibi…"))
                : root.agentBusy ? LocaleService.t("chibi.agent_busy", "Agent busy. You can switch after the current request.")
                : ""
            visible: text.length > 0
        }

        Button {
            id: backendHeaderButton
            Layout.fillWidth: true
            padding: 8
            hoverEnabled: true
            Accessible.name: LocaleService.t("chibi.backend", "Backend")
            Accessible.description: root.backendExpanded ? LocaleService.t("chibi.collapse", "Collapse") : LocaleService.t("chibi.expand", "Expand")
            onClicked: root.backendExpanded = !root.backendExpanded

            background: Rectangle {
                radius: 12
                color: backendHeaderButton.hovered
                    ? Qt.alpha(AppearanceService.colOnSurface, 0.1)
                    : Qt.alpha(AppearanceService.colOnSurface, 0.055)
                border.width: 1
                border.color: root.backendExpanded
                    ? Qt.alpha(AppearanceService.colPrimary, 0.55)
                    : Qt.alpha(AppearanceService.colOnSurface, 0.12)
            }

            contentItem: RowLayout {
                spacing: 9
                MaterialSymbol {
                    text: "smart_toy"
                    iconSize: 18
                    color: AppearanceService.colPrimary
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Text {
                        Layout.fillWidth: true
                        text: root.currentAgentDetails ? root.currentAgentDetails.name : (root.currentAgent || "Antigravity")
                        color: AppearanceService.colOnSurface
                        font.family: AppearanceService.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                    }
                    Caption {
                        Layout.fillWidth: true
                        visible: text.length > 0
                        text: root.currentAgentDetails && !root.currentAgentDetails.available ? root.currentAgentDetails.reason : ""
                    }
                }
                Caption {
                    visible: root.currentAgent.length > 0
                    text: root.currentAgentDetails && !root.currentAgentDetails.available
                        ? LocaleService.t("chibi.unavailable", "Unavailable")
                        : LocaleService.t("chibi.active", "Active")
                    color: root.currentAgentDetails && !root.currentAgentDetails.available
                        ? AppearanceService.colOnSurfaceVariant : AppearanceService.colPrimary
                }
                MaterialSymbol {
                    text: root.backendExpanded ? "expand_less" : "expand_more"
                    iconSize: 20
                    color: AppearanceService.colOnSurfaceVariant
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: root.backendExpanded
            spacing: 6

            ChibiAgentSelector {
                objectName: "chibi-connection-mode"
                Accessible.name: "Connection mode"
                model: [{name:"Agent with tools"}, {name:"Direct chat"}]
                textRole: "name"
                currentIndex: root.direct && !root.pickAgent ? 1 : 0
                enabled: root.connected && !root.changing && !root.agentBusy
                onActivated: index => {
                    root.pickAgent = !index && root.direct;
                    if (index && !root.direct) root.call("set_agent", {agent:"direct"});
                }
            }
            Repeater {
                model: root.direct && !root.pickAgent ? [] : root.agents.filter(a => a.id !== "direct")
                delegate: Button {
                    id: agentButton
                    required property var modelData
                    readonly property bool selected: modelData.id === root.currentAgent
                    objectName: "chibi-agent-" + modelData.id
                    Layout.fillWidth: true
                    padding: 7
                    hoverEnabled: true
                    enabled: root.connected && modelData.available && !selected && !root.agentBusy && !root.changing
                    Accessible.name: modelData.name
                    Accessible.description: !modelData.available ? modelData.reason : (selected ? LocaleService.t("chibi.current_agent", "Current agent") : LocaleService.t("chibi.switch_agent", "Switch agent"))
                    onClicked: root.call("set_agent", {agent: modelData.id})

                    background: Rectangle {
                        radius: 12
                        color: agentButton.selected
                            ? Qt.alpha(AppearanceService.colPrimary, 0.17)
                            : Qt.alpha(AppearanceService.colOnSurface, agentButton.hovered && agentButton.enabled ? 0.11 : 0.055)
                        border.width: agentButton.visualFocus || agentButton.selected ? 1 : 0
                        border.color: Qt.alpha(AppearanceService.colPrimary, agentButton.visualFocus ? 1 : 0.55)
                    }

                    contentItem: RowLayout {
                        spacing: 9
                        MaterialSymbol {
                            text: agentButton.selected ? "radio_button_checked" : "radio_button_unchecked"
                            iconSize: 17
                            color: agentButton.selected ? AppearanceService.colPrimary : AppearanceService.colOnSurfaceVariant
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 1
                            Text {
                                Layout.fillWidth: true
                                text: agentButton.modelData.name
                                color: agentButton.modelData.available ? AppearanceService.colOnSurface : AppearanceService.colOnSurfaceVariant
                                font.family: AppearanceService.fontFamily
                                font.pixelSize: 13
                                font.weight: agentButton.selected ? Font.DemiBold : Font.Normal
                            }
                            Caption {
                                Layout.fillWidth: true
                                visible: text.length > 0
                                text: !agentButton.modelData.available ? agentButton.modelData.reason : ""
                            }
                        }
                        Caption {
                            visible: text.length > 0
                            text: agentButton.selected && !agentButton.modelData.available ? LocaleService.t("chibi.unavailable", "Unavailable") : agentButton.selected ? LocaleService.t("chibi.active", "Active") : agentButton.modelData.id === root.defaultAgent ? LocaleService.t("chibi.default", "Default") : ""
                        }
                    }
                }
            }

        ChibiAgentSelector {
            visible: root.direct && !root.pickAgent
            Accessible.name: "API preset"
            model: root.presets
            textRole: "name"
            currentIndex: Math.max(0, model.findIndex(p => p.url === urlEntry.text.trim()))
            enabled: !root.changing
            onActivated: index => {
                root.editingConnection = true;
                urlEntry.text = model[index].url;
                modelEntry.text = model[index].modelId;
                keyEntry.clear(); root.forgetKey = false; root.discoveredModels = [];
                if (!index) urlEntry.forceActiveFocus();
            }
        }
        ChibiPathField {
            id: urlEntry
            visible: root.direct && !root.pickAgent
            enabled: !root.changing
            Accessible.name: "API base URL"
            placeholderText: "API base URL · https://host/v1"
            onTextEdited: {
                root.editingConnection = true; root.discoveredModels = [];
                keyEntry.clear(); root.forgetKey = false;
            }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: root.direct && !root.pickAgent
            enabled: !root.changing
            ChibiPathField {
                id: keyEntry
                echoMode: TextInput.Password
                Accessible.name: "Optional API key"
                placeholderText: root.modelConnection.has_key && !root.forgetKey && urlEntry.text === root.modelConnection.url ? "API key configured" : (root.modelConnection.environment_key && urlEntry.text === root.modelConnection.url ? "Uses environment API key" : "API key (optional)")
                onTextEdited: root.editingConnection = true
            }
            PanelButton {
                text: "Clear key"
                visible: keyEntry.length > 0 || (urlEntry.text === root.modelConnection.url && root.modelConnection.has_key && !root.forgetKey)
                onClicked: { keyEntry.clear(); root.forgetKey = true; root.editingConnection = true; }
            }
        }
        Caption {
            Layout.fillWidth: true
            visible: !root.pickAgent
            text: "Model · " + ((root.direct ? root.modelConnection.model : root.agentModels.currentModelId) || "Default")
        }
        RowLayout {
            Layout.fillWidth: true
            ChibiAgentSelector {
                visible: !root.pickAgent && root.offeredModels.length > 0
                Accessible.name: "Available models"
                model: root.offeredModels.map(name => ({name:name}))
                textRole: "name"
                currentIndex: root.offeredModels.indexOf(root.direct ? root.modelConnection.model : root.agentModels.currentModelId)
                enabled: !root.changing && !root.agentBusy
                onActivated: index => {
                    if (root.direct) { modelEntry.text = root.offeredModels[index]; root.editingConnection = true; }
                    else root.call("set_model", {model: root.offeredModels[index]});
                }
            }
            PanelButton {
                visible: !root.pickAgent
                text: "Find models"
                enabled: root.connected && !root.changing && !root.agentBusy
                onClicked: root.call("list_models", root.direct ? root.connectionArgs() : {})
            }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: root.direct && !root.pickAgent
            ChibiPathField {
                id: modelEntry
                Accessible.name: "Model ID"
                placeholderText: "Model ID"
                enabled: !root.changing
                onTextEdited: root.editingConnection = true
            }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: root.direct && !root.pickAgent
            enabled: root.connected && !root.changing && !root.agentBusy && urlEntry.text.trim().length && modelEntry.text.trim().length
            PanelButton {
                Layout.fillWidth: true
                text: "Test connection"
                onClicked: root.call("check_model", root.connectionArgs())
            }
            PanelButton {
                Layout.fillWidth: true
                text: "Apply"
                onClicked: root.call("set_model", root.connectionArgs())
            }
        }

        PanelButton {
            Layout.fillWidth: true
            visible: !root.direct
            objectName: "chibi-configure-agent-paths"
            text: root.pathAgent ? LocaleService.t("chibi.close_agent_paths", "Close agent paths") : LocaleService.t("chibi.configure_agent_paths", "Configure agent paths")
            onClicked: root.pathAgent = root.pathAgent ? "" : (root.currentAgent || "antigravity")
        }

        Rectangle {
            Layout.fillWidth: true
            implicitHeight: pathColumn.implicitHeight + 20
            visible: !root.direct && root.pathAgent.length > 0
            radius: 12
            color: Qt.alpha(AppearanceService.colOnSurface, 0.055)

            ColumnLayout {
                id: pathColumn
                anchors.fill: parent
                anchors.margins: 10
                spacing: 6

                ChibiAgentSelector {
                    id: agentChoice
                    objectName: "chibi-path-agent-choice"
                    model: root.agents.filter(a => a.id !== "direct")
                    textRole: "name"
                    valueRole: "id"
                    currentIndex: Math.max(0, model.findIndex(agent => agent.id === root.pathAgent))
                    onActivated: index => root.pathAgent = model[index].id
                }

                Caption {
                    Layout.fillWidth: true
                    text: root.pathDetails ? LocaleService.t("chibi.acp_executable_for", "%1 ACP executable").arg(root.pathDetails.name) : LocaleService.t("chibi.acp_executable", "ACP executable")
                }

                RowLayout {
                    Layout.fillWidth: true
                    ChibiPathField {
                        id: agentPath
                        objectName: "chibi-acp-path"
                        text: root.pathDetails ? root.pathDetails.configured_path : ""
                        Accessible.name: LocaleService.t("chibi.acp_path_a11y", "ACP executable path")
                    }
                    PanelButton {
                        text: LocaleService.t("chibi.browse", "Browse")
                        onClicked: { executablePicker.cli = false; executablePicker.open(); }
                    }
                }
                Caption {
                    Layout.fillWidth: true
                    text: root.pathDetails && root.pathDetails.executable
                        ? LocaleService.t("chibi.detected", "Detected: %1").arg(root.pathDetails.executable) : LocaleService.t("chibi.executable_not_found", "Executable not found")
                }
                RowLayout {
                    Layout.fillWidth: true
                    PanelButton {
                        Layout.fillWidth: true
                        objectName: "chibi-save-acp-path"
                        text: LocaleService.t("chibi.save_path", "Save path")
                        enabled: root.connected && !root.agentBusy && !root.changing
                        onClicked: root.call("set_agent_path", {agent: root.pathAgent, path: agentPath.text})
                    }
                    PanelButton {
                        Layout.fillWidth: true
                        text: LocaleService.t("chibi.auto_detect", "Auto detect")
                        enabled: root.connected && !root.agentBusy && !root.changing
                        onClicked: { agentPath.text = ""; root.call("set_agent_path", {agent: root.pathAgent, path: ""}); }
                    }
                }
                Caption {
                    Layout.fillWidth: true
                    visible: root.pathAgent === "codex" || root.pathAgent === "claude"
                    text: root.pathAgent === "codex" ? LocaleService.t("chibi.codex_cli_executable", "Codex CLI executable") : LocaleService.t("chibi.claude_cli_executable", "Claude CLI executable")
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: root.pathAgent === "codex" || root.pathAgent === "claude"
                    ChibiPathField {
                        id: cliPath
                        text: root.pathDetails ? root.pathDetails.cli_configured_path : ""
                        Accessible.name: LocaleService.t("chibi.cli_path_a11y", "Agent CLI executable path")
                    }
                    PanelButton {
                        text: LocaleService.t("chibi.browse", "Browse")
                        onClicked: { executablePicker.cli = true; executablePicker.open(); }
                    }
                }
                Caption {
                    Layout.fillWidth: true
                    visible: root.pathAgent === "codex" || root.pathAgent === "claude"
                    text: root.pathDetails && root.pathDetails.cli_executable
                        ? LocaleService.t("chibi.detected", "Detected: %1").arg(root.pathDetails.cli_executable) : LocaleService.t("chibi.cli_not_found", "CLI executable not found")
                }
                RowLayout {
                    Layout.fillWidth: true
                    visible: root.pathAgent === "codex" || root.pathAgent === "claude"
                    PanelButton {
                        Layout.fillWidth: true
                        text: LocaleService.t("chibi.save_cli", "Save CLI")
                        enabled: root.connected && !root.agentBusy && !root.changing
                        onClicked: root.call("set_agent_path", {agent: root.pathAgent + "_cli", path: cliPath.text})
                    }
                    PanelButton {
                        Layout.fillWidth: true
                        text: LocaleService.t("chibi.auto_detect", "Auto detect")
                        enabled: root.connected && !root.agentBusy && !root.changing
                        onClicked: { cliPath.text = ""; root.call("set_agent_path", {agent: root.pathAgent + "_cli", path: ""}); }
                    }
                }
                Caption {
                    Layout.fillWidth: true
                    text: LocaleService.t("chibi.auth_warning", "Executable found does not confirm authentication. Switch to the agent to connect.")
                }
            }
        }
    }

        Button {
            id: voiceHeaderButton
            objectName: "chibi-voice-header"
            Layout.fillWidth: true
            padding: 8
            hoverEnabled: true
            Accessible.name: LocaleService.t("chibi.voice", "Voice")
            Accessible.description: root.voiceExpanded ? LocaleService.t("chibi.collapse", "Collapse") : LocaleService.t("chibi.expand", "Expand")
            onClicked: root.voiceExpanded = !root.voiceExpanded

            background: Rectangle {
                radius: 12
                color: voiceHeaderButton.hovered
                    ? Qt.alpha(AppearanceService.colOnSurface, 0.1)
                    : Qt.alpha(AppearanceService.colOnSurface, 0.055)
                border.width: 1
                border.color: root.voiceExpanded
                    ? Qt.alpha(AppearanceService.colPrimary, 0.55)
                    : Qt.alpha(AppearanceService.colOnSurface, 0.12)
            }

            contentItem: RowLayout {
                spacing: 9
                MaterialSymbol {
                    text: "mic"
                    iconSize: 18
                    color: AppearanceService.colPrimary
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Text {
                        Layout.fillWidth: true
                        text: {
                            const found = root.voiceOptions.find(o => o.name === root.selectedVoice);
                            return found ? found.label : (root.selectedVoice || LocaleService.t("chibi.select_voice", "Select voice"));
                        }
                        color: AppearanceService.colOnSurface
                        font.family: AppearanceService.fontFamily
                        font.pixelSize: 13
                        font.weight: Font.DemiBold
                        elide: Text.ElideRight
                    }
                }
                Caption {
                    visible: root.selectedVoice.length > 0
                    text: root.voiceSettingsLoaded && ((root.voiceProvider === "gemini" && !root.geminiKeyConfigured) || (root.voiceProvider === "openai" && !root.openaiKeyConfigured))
                        ? "API key required" : "Selected"
                    color: root.voiceSettingsLoaded && ((root.voiceProvider === "gemini" && !root.geminiKeyConfigured) || (root.voiceProvider === "openai" && !root.openaiKeyConfigured))
                        ? AppearanceService.colOnSurfaceVariant : AppearanceService.colPrimary
                }
                MaterialSymbol {
                    text: root.voiceExpanded ? "expand_less" : "expand_more"
                    iconSize: 20
                    color: AppearanceService.colOnSurfaceVariant
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            visible: root.voiceExpanded
            spacing: 6

            RowLayout {
                Layout.fillWidth: true
                Repeater {
                    model: [{id: "gemini", name: "Gemini Live"}, {id: "openai", name: "OpenAI"}, {id: "custom", name: "Custom"}]
                    delegate: PanelButton {
                        required property var modelData
                        Layout.fillWidth: true
                        text: (root.voiceProvider === modelData.id ? "✓  " : "") + modelData.name
                        enabled: !voiceSettingsProc.running && root.voiceProvider !== modelData.id
                        onClicked: {
                            voiceSettingsProc.backend = root.currentAgent;
                            voiceSettingsProc.saving = true;
                            voiceSettingsProc.command = ["python3", root.petDirectory + "/voice/voice_settings.py", "set-provider", modelData.id, root.currentAgent];
                            voiceSettingsProc.running = true;
                        }
                    }
                }
            }

            Caption {
                Layout.fillWidth: true
                text: "Restart the voice session to apply changes"
            }

            RowLayout {
                Layout.fillWidth: true
                visible: root.voiceProvider === "gemini" && root.voiceOptions.length > 0
                spacing: 5

                Repeater {
                    model: [
                        { id: "all", label: LocaleService.t("chibi.voice_all", "All") + " (" + root.voiceOptions.length + ")" },
                        { id: "Female", label: LocaleService.t("chibi.voice_female", "Female") + " (" + root.voiceOptions.filter(v => v.group === "Female").length + ")" },
                        { id: "Male", label: LocaleService.t("chibi.voice_male", "Male") + " (" + root.voiceOptions.filter(v => v.group === "Male").length + ")" }
                    ]
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        readonly property bool active: root.voiceFilter === modelData.id
                        Layout.fillWidth: true
                        implicitHeight: 28
                        radius: 8
                        color: active
                            ? Qt.alpha(AppearanceService.colPrimary, 0.18)
                            : (filterMouse.containsMouse ? Qt.alpha(AppearanceService.colOnSurface, 0.08) : Qt.alpha(AppearanceService.colOnSurface, 0.04))
                        border.width: 1
                        border.color: active ? Qt.alpha(AppearanceService.colPrimary, 0.5) : Qt.alpha(AppearanceService.colOnSurface, 0.1)

                        Text {
                            anchors.centerIn: parent
                            text: parent.modelData.label
                            font.family: AppearanceService.fontFamily
                            font.pixelSize: 11
                            font.weight: parent.active ? Font.DemiBold : Font.Normal
                            color: parent.active ? AppearanceService.colPrimary : AppearanceService.colOnSurface
                        }

                        MouseArea {
                            id: filterMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: root.voiceFilter = parent.modelData.id
                        }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                visible: root.voiceProvider !== "custom"
                implicitHeight: Math.min(Math.max(root.filteredVoices.length * 40 + 8, 44), 220)
                radius: 12
                color: Qt.alpha(AppearanceService.colOnSurface, 0.03)
                border.width: 1
                border.color: Qt.alpha(AppearanceService.colOnSurface, 0.08)
                clip: true

                ListView {
                    id: voiceListView
                    anchors.fill: parent
                    anchors.margins: 4
                    spacing: 4
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    model: root.filteredVoices

                    function positionActiveVoice(): void {
                        const idx = root.filteredVoices.findIndex(v => v.name === root.selectedVoice);
                        if (idx >= 0)
                            positionViewAtIndex(idx, ListView.Contain);
                    }

                    Component.onCompleted: positionActiveVoice()
                    Connections {
                        target: root
                        function onSelectedVoiceChanged() { voiceListView.positionActiveVoice(); }
                        function onVoiceExpandedChanged() { if (root.voiceExpanded) Qt.callLater(voiceListView.positionActiveVoice); }
                        function onVoiceFilterChanged() { Qt.callLater(voiceListView.positionActiveVoice); }
                    }

                    delegate: Button {
                        id: voiceItemButton
                        required property var modelData
                        required property int index
                        readonly property bool selected: modelData.name === root.selectedVoice
                        objectName: "chibi-voice-" + modelData.name
                        width: voiceListView.width - (voiceScrollBar.visible ? 8 : 0)
                        padding: 7
                        hoverEnabled: true
                        enabled: !voiceSettingsProc.running && !root.changing && !selected
                        Accessible.name: modelData.label
                        Accessible.description: selected ? LocaleService.t("chibi.active", "Active") : LocaleService.t("chibi.select_voice_a11y", "Select voice")
                        onClicked: {
                            if (modelData.name !== root.selectedVoice) {
                                voiceSettingsProc.saving = true;
                                voiceSettingsProc.backend = root.currentAgent;
                                voiceSettingsProc.command = ["python3", root.petDirectory + "/voice/voice_settings.py", "set", modelData.name, root.currentAgent];
                                voiceSettingsProc.running = true;
                            }
                        }

                        background: Rectangle {
                            radius: 10
                            color: voiceItemButton.selected
                                ? Qt.alpha(AppearanceService.colPrimary, 0.17)
                                : Qt.alpha(AppearanceService.colOnSurface, voiceItemButton.hovered && voiceItemButton.enabled ? 0.11 : 0.03)
                            border.width: voiceItemButton.visualFocus || voiceItemButton.selected ? 1 : 0
                            border.color: Qt.alpha(AppearanceService.colPrimary, voiceItemButton.visualFocus ? 1 : 0.55)
                        }

                        contentItem: RowLayout {
                            spacing: 9
                            MaterialSymbol {
                                text: voiceItemButton.selected ? "radio_button_checked" : "radio_button_unchecked"
                                iconSize: 17
                                color: voiceItemButton.selected ? AppearanceService.colPrimary : AppearanceService.colOnSurfaceVariant
                            }
                            ColumnLayout {
                                Layout.fillWidth: true
                                spacing: 1
                                Text {
                                    Layout.fillWidth: true
                                    text: voiceItemButton.modelData.name
                                    color: AppearanceService.colOnSurface
                                    font.family: AppearanceService.fontFamily
                                    font.pixelSize: 13
                                    font.weight: voiceItemButton.selected ? Font.DemiBold : Font.Normal
                                }
                                Caption {
                                    Layout.fillWidth: true
                                    visible: text.length > 0
                                    text: voiceItemButton.modelData.group ? (voiceItemButton.modelData.group === "Female" ? LocaleService.t("chibi.voice_female", "Female") : LocaleService.t("chibi.voice_male", "Male")) : ""
                                }
                            }
                            Caption {
                                visible: voiceItemButton.selected
                                text: LocaleService.t("chibi.active", "Active")
                                color: AppearanceService.colPrimary
                            }
                        }
                    }

                    ScrollBar.vertical: ScrollBar {
                        id: voiceScrollBar
                        policy: voiceListView.contentHeight > voiceListView.height ? ScrollBar.AlwaysOn : ScrollBar.AsNeeded
                        width: 5
                        contentItem: Rectangle {
                            implicitWidth: 4
                            radius: 2
                            color: voiceScrollBar.hovered || voiceScrollBar.pressed ? AppearanceService.colPrimary : Qt.rgba(1, 1, 1, 0.25)
                        }
                    }
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                visible: root.voiceProvider === "custom"
                spacing: 6
                Caption { Layout.fillWidth: true; text: "OpenAI Realtime-compatible WebSocket. Use wss://, or ws:// for localhost."; wrapMode: Text.WordWrap }
                ChibiPathField { id: customVoiceUrl; Layout.fillWidth: true; placeholderText: "WebSocket URL (wss://...)" }
                ChibiPathField { id: customVoiceModel; Layout.fillWidth: true; placeholderText: "Model ID" }
                ChibiPathField { id: customVoiceName; Layout.fillWidth: true; placeholderText: "Voice ID" }
                ChibiPathField { id: customVoiceKey; Layout.fillWidth: true; echoMode: TextInput.Password; placeholderText: root.customHasKey ? "API key saved (leave blank to keep)" : "API key (optional)" }
                PanelButton {
                    Layout.fillWidth: true
                    text: "Save voice connection"
                    enabled: !voiceSettingsProc.running && customVoiceUrl.text.trim().length > 0 && customVoiceModel.text.trim().length > 0 && customVoiceName.text.trim().length > 0
                    onClicked: {
                        voiceSettingsProc.backend = root.currentAgent;
                        voiceSettingsProc.saving = true;
                        voiceSettingsProc.keyInput = JSON.stringify({url: customVoiceUrl.text, model: customVoiceModel.text, voice: customVoiceName.text, key: customVoiceKey.text});
                        customVoiceKey.text = "";
                        voiceSettingsProc.command = ["python3", root.petDirectory + "/voice/voice_settings.py", "set-custom", root.currentAgent];
                        voiceSettingsProc.running = true;
                    }
                }
            }

            Caption {
                Layout.fillWidth: true
                visible: root.voiceProvider === "openai"
                text: root.openaiKeyConfigured ? LocaleService.t("chibi.openai_key_configured", "OpenAI API key configured") : LocaleService.t("chibi.openai_key_required", "OpenAI API key required")
            }

            Caption {
                Layout.fillWidth: true
                visible: root.voiceProvider === "gemini"
                text: root.geminiKeyConfigured ? "Gemini API key configured" : "Gemini API key required"
            }
            PanelButton {
                Layout.fillWidth: true
                objectName: "chibi-gemini-key-toggle"
                visible: root.voiceProvider === "gemini"
                text: root.showVoiceKey ? "Close key settings" : (root.geminiKeyConfigured ? "Change API key" : "Set API key")
                onClicked: root.showVoiceKey = !root.showVoiceKey
            }
            RowLayout {
                Layout.fillWidth: true
                visible: root.voiceProvider === "gemini" && root.showVoiceKey
                ChibiPathField {
                    id: geminiKeyInput
                    objectName: "chibi-gemini-key-input"
                    Layout.fillWidth: true
                    echoMode: TextInput.Password
                    placeholderText: "Gemini API key"
                    Accessible.name: "Gemini API key"
                }
                PanelButton {
                    objectName: "chibi-gemini-key-save"
                    text: LocaleService.t("chibi.save", "Save")
                    enabled: geminiKeyInput.text.trim().length > 0 && !voiceSettingsProc.running
                    onClicked: {
                        voiceSettingsProc.saving = false;
                        voiceSettingsProc.backend = root.currentAgent;
                        voiceSettingsProc.keyInput = geminiKeyInput.text.trim();
                        geminiKeyInput.text = "";
                        root.showVoiceKey = false;
                        voiceSettingsProc.command = ["python3", root.petDirectory + "/voice/voice_settings.py", "set-gemini-key", root.currentAgent];
                        voiceSettingsProc.running = true;
                    }
                }
            }

            PanelButton {
                Layout.fillWidth: true
                objectName: "chibi-openai-key-toggle"
                visible: root.voiceProvider === "openai"
                text: root.showVoiceKey ? LocaleService.t("chibi.close_key_settings", "Close key settings") : (root.openaiKeyConfigured ? LocaleService.t("chibi.change_api_key", "Change API key") : LocaleService.t("chibi.set_api_key", "Set API key"))
                onClicked: root.showVoiceKey = !root.showVoiceKey
            }

            RowLayout {
                Layout.fillWidth: true
                visible: root.voiceProvider === "openai" && root.showVoiceKey
                ChibiPathField {
                    id: openaiKey
                    objectName: "chibi-openai-key-input"
                    Layout.fillWidth: true
                    echoMode: TextInput.Password
                    placeholderText: LocaleService.t("chibi.openai_key_placeholder", "OpenAI API key")
                    Accessible.name: LocaleService.t("chibi.openai_key_placeholder", "OpenAI API key")
                }
                PanelButton {
                    objectName: "chibi-openai-key-save"
                    text: LocaleService.t("chibi.save", "Save")
                    enabled: openaiKey.text.trim().length > 0 && !voiceSettingsProc.running
                    onClicked: {
                        voiceSettingsProc.saving = false;
                        voiceSettingsProc.backend = root.currentAgent;
                        voiceSettingsProc.keyInput = openaiKey.text.trim();
                        openaiKey.text = "";
                        root.showVoiceKey = false;
                        voiceSettingsProc.command = ["python3", root.petDirectory + "/voice/voice_settings.py", "set-key", root.currentAgent];
                        voiceSettingsProc.running = true;
                    }
                }
            }
        }

        PanelButton {
            Layout.fillWidth: true
            text: root.promptExpanded ? "▾  System prompt" : "▸  System prompt"
            onClicked: {
                root.promptExpanded = !root.promptExpanded;
                if (root.promptExpanded) Qt.callLater(root.loadPromptCharacter);
            }
        }
        Rectangle {
            Layout.fillWidth: true
            visible: root.promptExpanded
            implicitHeight: promptColumn.implicitHeight + 16
            radius: 14
            color: Qt.alpha(AppearanceService.colOnSurface, 0.055)
            ColumnLayout {
                id: promptColumn
                anchors.fill: parent
                anchors.margins: 8
                spacing: 6
                Caption { text: "Behavior" }
                TextArea { id: behaviorInput; Layout.fillWidth: true; Layout.preferredHeight: 76; wrapMode: TextEdit.Wrap; selectByMouse: true; color: AppearanceService.colOnSurface; background: Rectangle { radius: 8; color: AppearanceService.colSurfaceContainer } }
                Caption { text: "Communication" }
                TextArea { id: communicationInput; Layout.fillWidth: true; Layout.preferredHeight: 76; wrapMode: TextEdit.Wrap; selectByMouse: true; color: AppearanceService.colOnSurface; background: Rectangle { radius: 8; color: AppearanceService.colSurfaceContainer } }
                Caption { text: "About you and context" }
                TextArea { id: contextInput; Layout.fillWidth: true; Layout.preferredHeight: 76; wrapMode: TextEdit.Wrap; selectByMouse: true; color: AppearanceService.colOnSurface; background: Rectangle { radius: 8; color: AppearanceService.colSurfaceContainer } }
                Caption { text: "Character · " + ((root.avatars.find(a => a.id === root.selectedAvatar) || {}).name || root.selectedAvatar) }
                TextArea { id: characterInput; Layout.fillWidth: true; Layout.preferredHeight: Math.max(52, contentHeight + topPadding + bottomPadding); wrapMode: TextEdit.Wrap; selectByMouse: true; color: AppearanceService.colOnSurface; background: Rectangle { radius: 8; color: AppearanceService.colSurfaceContainer } }
                PanelButton {
                    Layout.fillWidth: true; text: "Save instructions"; enabled: !promptProc.running && root.loadedCharacterAvatar === root.selectedAvatar
                    onClicked: {
                        promptProc.requestedAvatar = root.selectedAvatar;
                        promptProc.command = ["python3", root.petDirectory + "/prompt_profile.py", "save"];
                        promptProc.payload = JSON.stringify({behavior: behaviorInput.text, communication: communicationInput.text, context: contextInput.text, avatar: root.selectedAvatar, character: characterInput.text});
                        promptProc.running = true;
                    }
                }
            }
        }

        SectionTitle { Layout.topMargin: 5; text: "Chat" }

        Button {
            id: chatAppearanceButton
            Layout.fillWidth: true
            padding: 8
            hoverEnabled: true
            Accessible.name: "Appearance"
            Accessible.description: root.chatAppearanceExpanded ? LocaleService.t("chibi.collapse", "Collapse") : LocaleService.t("chibi.expand", "Expand")
            onClicked: root.chatAppearanceExpanded = !root.chatAppearanceExpanded

            background: Rectangle {
                radius: 12
                color: chatAppearanceButton.hovered
                    ? Qt.alpha(AppearanceService.colOnSurface, 0.1)
                    : Qt.alpha(AppearanceService.colOnSurface, 0.055)
                border.width: 1
                border.color: root.chatAppearanceExpanded
                    ? Qt.alpha(AppearanceService.colPrimary, 0.55)
                    : Qt.alpha(AppearanceService.colOnSurface, 0.12)
            }

            contentItem: RowLayout {
                spacing: 9
                MaterialSymbol {
                    text: "palette"
                    iconSize: 18
                    color: AppearanceService.colPrimary
                }
                Text {
                    Layout.fillWidth: true
                    text: "Appearance"
                    color: AppearanceService.colOnSurface
                    font.family: AppearanceService.fontFamily
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                Caption {
                    text: root.chatSize + " px"
                    color: AppearanceService.colPrimary
                }
                MaterialSymbol {
                    text: root.chatAppearanceExpanded ? "expand_less" : "expand_more"
                    iconSize: 20
                    color: AppearanceService.colOnSurfaceVariant
                }
            }
        }

        ColumnLayout {
            id: chatAppearanceCol
            Layout.fillWidth: true
            visible: root.chatAppearanceExpanded
            spacing: 8

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: colorRow.implicitHeight + 18
                radius: 12
                color: Qt.alpha(AppearanceService.colOnSurface, 0.055)

                RowLayout {
                    id: colorRow
                    anchors.fill: parent
                    anchors.margins: 9
                    spacing: 7
                    Caption {
                        Layout.fillWidth: true
                        text: "Chat color"
                    }
                    Repeater {
                        model: [
                            { id: "gpt-dark", label: "Dark", fill: "#2e2e32", border: "#3b82f6" },
                            { id: "gpt-light", label: "Light", fill: "#f4f4f6", border: "#2563eb" },
                            { id: "indigo", label: "Indigo", fill: "#2b2d38", border: "#6366f1" },
                            { id: "rose", label: "Rose", fill: "#31282d", border: "#ec4899" },
                            { id: "emerald", label: "Emerald", fill: "#242e2a", border: "#10b981" }
                        ]
                        delegate: Rectangle {
                            required property var modelData
                            readonly property bool selected: root.chatTheme === modelData.id
                            width: 22
                            height: 22
                            radius: 11
                            color: modelData.fill
                            border.width: selected ? 2 : 1
                            border.color: selected ? modelData.border : Qt.alpha(AppearanceService.colOnSurface, 0.25)
                            scale: swatchMouse.containsMouse ? 1.12 : 1.0
                            Behavior on scale { NumberAnimation { duration: 90 } }

                            MouseArea {
                                id: swatchMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    root.chatTheme = modelData.id;
                                    if (root.petSpawned)
                                        root.runPetCommand("setChatTheme", [modelData.id]);
                                    root.call("set_pet_settings", {changes: {chat_theme: modelData.id}});
                                }
                            }
                        }
                    }
                }
            }

            AppearanceSliderCard {
                id: chatSizeCard
                title: "Chat size"
                unit: " px"
                fromVal: 240
                toVal: 460
                stepVal: 4
                settingValue: root.chatSize
                settingKey: "chat_size"
                ipcMethod: "setChatSize"
                onSliderChanged: val => root.chatSize = val
            }

            AppearanceSliderCard {
                id: chatOpacityCard
                title: "Bubble opacity"
                unit: "%"
                fromVal: 50
                toVal: 100
                stepVal: 2
                settingValue: root.chatOpacity
                settingKey: "chat_opacity"
                ipcMethod: "setChatOpacity"
                onSliderChanged: val => root.chatOpacity = val
            }

            AppearanceSliderCard {
                id: chatFontSizeCard
                title: "Font size"
                unit: " px"
                fromVal: 10
                toVal: 18
                stepVal: 1
                settingValue: root.chatFontSize
                settingKey: "chat_font_size"
                ipcMethod: "setChatFontSize"
                onSliderChanged: val => root.chatFontSize = val
            }

            AppearanceSliderCard {
                id: bubbleMaxHeightCard
                title: "Max height"
                unit: " px"
                fromVal: 150
                toVal: 460
                stepVal: 5
                settingValue: root.bubbleMaxHeight
                settingKey: "bubble_max_height"
                ipcMethod: "setBubbleMaxHeight"
                onSliderChanged: val => root.bubbleMaxHeight = val
            }

            AppearanceSliderCard {
                id: bubbleRadiusCard
                title: "Corner radius"
                unit: " px"
                fromVal: 6
                toVal: 24
                stepVal: 1
                settingValue: root.bubbleRadius
                settingKey: "bubble_radius"
                ipcMethod: "setBubbleRadius"
                onSliderChanged: val => root.bubbleRadius = val
            }
        }

        Button {
            id: chatFunctionalButton
            Layout.fillWidth: true
            padding: 8
            hoverEnabled: true
            Accessible.name: "Functional"
            Accessible.description: root.chatFunctionalExpanded ? LocaleService.t("chibi.collapse", "Collapse") : LocaleService.t("chibi.expand", "Expand")
            onClicked: root.chatFunctionalExpanded = !root.chatFunctionalExpanded

            background: Rectangle {
                radius: 12
                color: chatFunctionalButton.hovered
                    ? Qt.alpha(AppearanceService.colOnSurface, 0.1)
                    : Qt.alpha(AppearanceService.colOnSurface, 0.055)
                border.width: 1
                border.color: root.chatFunctionalExpanded
                    ? Qt.alpha(AppearanceService.colPrimary, 0.55)
                    : Qt.alpha(AppearanceService.colOnSurface, 0.12)
            }

            contentItem: RowLayout {
                spacing: 9
                MaterialSymbol {
                    text: "tune"
                    iconSize: 18
                    color: AppearanceService.colPrimary
                }
                Text {
                    Layout.fillWidth: true
                    text: "Functional"
                    color: AppearanceService.colOnSurface
                    font.family: AppearanceService.fontFamily
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                Caption {
                    text: root.permissionLabel(root.permissionMode)
                    color: AppearanceService.colPrimary
                }
                MaterialSymbol {
                    text: root.chatFunctionalExpanded ? "expand_less" : "expand_more"
                    iconSize: 20
                    color: AppearanceService.colOnSurfaceVariant
                }
            }
        }

        ColumnLayout {
            id: chatFunctionalCol
            Layout.fillWidth: true
            visible: root.chatFunctionalExpanded
            spacing: 8

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: permCol.implicitHeight + 16
                radius: 12
                color: Qt.alpha(AppearanceService.colOnSurface, 0.055)

                ColumnLayout {
                    id: permCol
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 4

                    Caption {
                        Layout.fillWidth: true
                        text: "Local Permissions"
                    }

                    Repeater {
                        model: [
                            { id: "review", icon: "visibility", label: "Request Review", desc: "Every command requires approval" },
                            { id: "default", icon: "lock", label: "Default", desc: "Ask before sensitive operations" },
                            { id: "auto", icon: "shield", label: "Auto", desc: "Allow workspace edits; ask before shell commands" },
                            { id: "turbo", icon: "release_alert", label: "Turbo", desc: "Run all commands without restrictions" }
                        ]
                        delegate: Button {
                            id: permRowBtn
                            required property var modelData
                            readonly property bool selected: root.permissionMode === modelData.id
                            Layout.fillWidth: true
                            padding: 6
                            hoverEnabled: true
                            enabled: root.connected && !permModeProc.running
                            onClicked: {
                                root.permissionMode = modelData.id;
                                if (root.petSpawned)
                                    root.runPetCommand("setPermissionMode", [modelData.id]);
                                permModeProc.command = ["python3", root.petDirectory + "/daemon.py", "call", JSON.stringify({action: "set_permission_mode", mode: modelData.id})];
                                permModeProc.running = true;
                            }

                            background: Rectangle {
                                radius: 9
                                color: permRowBtn.selected
                                    ? Qt.alpha(AppearanceService.colPrimary, 0.16)
                                    : Qt.alpha(AppearanceService.colOnSurface, permRowBtn.hovered ? 0.1 : 0.03)
                                border.width: permRowBtn.selected ? 1 : 0
                                border.color: Qt.alpha(AppearanceService.colPrimary, 0.55)
                            }

                            contentItem: RowLayout {
                                spacing: 8
                                MaterialSymbol {
                                    text: permRowBtn.modelData.icon
                                    iconSize: 16
                                    color: permRowBtn.selected ? AppearanceService.colPrimary : AppearanceService.colOnSurfaceVariant
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        Layout.fillWidth: true
                                        text: permRowBtn.modelData.label
                                        color: AppearanceService.colOnSurface
                                        font.family: AppearanceService.fontFamily
                                        font.pixelSize: 12
                                        font.weight: permRowBtn.selected ? Font.DemiBold : Font.Normal
                                    }
                                    Caption {
                                        Layout.fillWidth: true
                                        text: permRowBtn.modelData.desc
                                        font.pixelSize: 10
                                    }
                                }
                                MaterialSymbol {
                                    visible: permRowBtn.selected
                                    text: "check"
                                    iconSize: 16
                                    color: AppearanceService.colPrimary
                                }
                            }
                        }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: shareRow.implicitHeight + 16
                radius: 12
                color: Qt.alpha(AppearanceService.colOnSurface, 0.055)

                RowLayout {
                    id: shareRow
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 8
                    MaterialSymbol {
                        text: root.screenShareActive ? "cast_connected" : "screen_share"
                        iconSize: 17
                        color: root.screenShareActive ? "#4ade80" : AppearanceService.colOnSurfaceVariant
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Text {
                            text: "Live screen share"
                            color: AppearanceService.colOnSurface
                            font.family: AppearanceService.fontFamily
                            font.pixelSize: 12
                            font.weight: Font.Medium
                        }
                        Caption {
                            text: "Attach current screen on message send"
                            font.pixelSize: 10
                        }
                    }
                    Switch {
                        id: screenShareSwitch
                        Layout.preferredWidth: 42
                        Layout.preferredHeight: 26
                        padding: 0
                        checked: root.screenShareActive
                        enabled: root.petSpawned
                        onClicked: {
                            root.screenShareActive = !root.screenShareActive;
                            root.runPetCommand("toggleScreenShare");
                        }
                        indicator: Rectangle {
                            x: (screenShareSwitch.width - width) / 2
                            y: (screenShareSwitch.height - height) / 2
                            width: 36
                            height: 20
                            radius: height / 2
                            color: screenShareSwitch.checked ? AppearanceService.colPrimary : Qt.alpha(AppearanceService.colOnSurface, 0.18)
                            Rectangle {
                                x: screenShareSwitch.checked ? parent.width - width - 3 : 3
                                y: (parent.height - height) / 2
                                width: 14
                                height: 14
                                radius: width / 2
                                color: screenShareSwitch.checked ? AppearanceService.colOnPrimary : AppearanceService.colOnSurfaceVariant
                                Behavior on x { NumberAnimation { duration: AppearanceService.reduceMotion ? 0 : 100 } }
                            }
                        }
                    }
                }
            }

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: desktopCtlRow.implicitHeight + 16
                radius: 12
                color: Qt.alpha(AppearanceService.colOnSurface, 0.055)

                RowLayout {
                    id: desktopCtlRow
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 8
                    MaterialSymbol {
                        text: "mouse"
                        iconSize: 17
                        color: root.desktopControlEnabled ? AppearanceService.colPrimary : AppearanceService.colOnSurfaceVariant
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Text {
                            text: "Desktop control"
                            color: AppearanceService.colOnSurface
                            font.family: AppearanceService.fontFamily
                            font.pixelSize: 12
                            font.weight: Font.Medium
                        }
                        Caption {
                            text: "Mouse, keyboard, OCR and screen tools"
                            font.pixelSize: 10
                        }
                    }
                    Switch {
                        id: desktopCtlSwitch
                        Layout.preferredWidth: 42
                        Layout.preferredHeight: 26
                        padding: 0
                        checked: root.desktopControlEnabled
                        enabled: root.connected && !root.changing
                        onClicked: {
                            const nextVal = !root.desktopControlEnabled;
                            root.desktopControlEnabled = nextVal;
                            root.call("set_pet_settings", {changes: {desktop_control: nextVal}});
                        }
                        indicator: Rectangle {
                            x: (desktopCtlSwitch.width - width) / 2
                            y: (desktopCtlSwitch.height - height) / 2
                            width: 36
                            height: 20
                            radius: height / 2
                            color: desktopCtlSwitch.checked ? AppearanceService.colPrimary : Qt.alpha(AppearanceService.colOnSurface, 0.18)
                            Rectangle {
                                x: desktopCtlSwitch.checked ? parent.width - width - 3 : 3
                                y: (parent.height - height) / 2
                                width: 14
                                height: 14
                                radius: width / 2
                                color: desktopCtlSwitch.checked ? AppearanceService.colOnPrimary : AppearanceService.colOnSurfaceVariant
                                Behavior on x { NumberAnimation { duration: AppearanceService.reduceMotion ? 0 : 100 } }
                            }
                        }
                    }
                }
            }
        }

        Button {
            id: chatPluginsButton
            Layout.fillWidth: true
            padding: 8
            hoverEnabled: true
            Accessible.name: "Plugins"
            Accessible.description: root.chatPluginsExpanded ? LocaleService.t("chibi.collapse", "Collapse") : LocaleService.t("chibi.expand", "Expand")
            onClicked: {
                root.chatPluginsExpanded = !root.chatPluginsExpanded;
                if (root.chatPluginsExpanded)
                    root.refreshPlugins();
            }

            background: Rectangle {
                radius: 12
                color: chatPluginsButton.hovered
                    ? Qt.alpha(AppearanceService.colOnSurface, 0.1)
                    : Qt.alpha(AppearanceService.colOnSurface, 0.055)
                border.width: 1
                border.color: root.chatPluginsExpanded
                    ? Qt.alpha(AppearanceService.colPrimary, 0.55)
                    : Qt.alpha(AppearanceService.colOnSurface, 0.12)
            }

            contentItem: RowLayout {
                spacing: 9
                MaterialSymbol {
                    text: "extension"
                    iconSize: 18
                    color: AppearanceService.colPrimary
                }
                Text {
                    Layout.fillWidth: true
                    text: "Plugins"
                    color: AppearanceService.colOnSurface
                    font.family: AppearanceService.fontFamily
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                }
                Caption {
                    text: (root.userPlugins.filter(p => p.enabled !== false).length) + " enabled"
                    color: AppearanceService.colPrimary
                }
                MaterialSymbol {
                    text: root.chatPluginsExpanded ? "expand_less" : "expand_more"
                    iconSize: 20
                    color: AppearanceService.colOnSurfaceVariant
                }
            }
        }

        ColumnLayout {
            id: chatPluginsCol
            Layout.fillWidth: true
            visible: root.chatPluginsExpanded
            spacing: 8

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: pluginListInnerCol.implicitHeight + 16
                radius: 12
                color: Qt.alpha(AppearanceService.colOnSurface, 0.055)

                ColumnLayout {
                    id: pluginListInnerCol
                    anchors.fill: parent
                    anchors.margins: 8
                    spacing: 6

                    RowLayout {
                        Layout.fillWidth: true
                        Caption { Layout.fillWidth: true; text: "Installed plugins" }
                        PanelButton {
                            text: root.pluginAddOpen ? "Cancel" : "+ Add"
                            onClicked: root.pluginAddOpen = !root.pluginAddOpen
                        }
                    }

                    Caption {
                        Layout.fillWidth: true
                        text: "Use /plugins in chat to see available actions"
                    }

                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: root.pluginAddOpen
                        spacing: 5

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 4
                            Repeater {
                                model: [
                                    { id: "mcp", label: "MCP" },
                                    { id: "skill", label: "Skill" },
                                    { id: "n8n_webhook", label: "n8n" },
                                    { id: "shell", label: "Shell" },
                                    { id: "prompt", label: "Prompt" },
                                    { id: "url", label: "URL" }
                                ]
                                delegate: PanelButton {
                                    required property var modelData
                                    Layout.fillWidth: true
                                    text: (root.newPluginKind === modelData.id ? "✓ " : "") + modelData.label
                                    onClicked: root.newPluginKind = modelData.id
                                }
                            }
                        }

                        ChibiPathField {
                            id: newPlugNameField
                            Layout.fillWidth: true
                            placeholderText: "Name (e.g. Telegram)"
                        }

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 5
                            ChibiPathField {
                                id: newPlugTargetField
                                Layout.fillWidth: true
                                placeholderText: root.newPluginKind === "mcp" ? "npx -y chrome-devtools-mcp@latest" : (root.newPluginKind === "skill" ? "Skill prompt ({{text}})" : (root.newPluginKind === "n8n_webhook" ? "/webhook/my-flow" : (root.newPluginKind === "shell" ? "command..." : (root.newPluginKind === "url" ? "https://..." : "Prompt ({{text}})"))))
                            }
                            PanelButton {
                                text: "Save"
                                enabled: newPlugNameField.text.trim().length > 0 && newPlugTargetField.text.trim().length > 0 && !pluginsProc.running
                                onClicked: {
                                    root.pluginRpc("add_plugin", {
                                        name: newPlugNameField.text.trim(),
                                        kind: root.newPluginKind,
                                        target: newPlugTargetField.text.trim()
                                    });
                                }
                            }
                        }
                    }

                    Repeater {
                        model: root.userPlugins
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            implicitHeight: pRow.implicitHeight + 10
                            radius: 9
                            color: Qt.alpha(AppearanceService.colOnSurface, 0.04)

                            RowLayout {
                                id: pRow
                                anchors.fill: parent
                                anchors.margins: 5
                                spacing: 7
                                Image {
                                    visible: Boolean(modelData.icon_image)
                                    source: modelData.icon_image ? ("file://" + root.petDirectory + "/" + modelData.icon_image) : ""
                                    Layout.preferredWidth: 16
                                    Layout.preferredHeight: 16
                                    sourceSize: Qt.size(16, 16)
                                    fillMode: Image.PreserveAspectFit
                                    smooth: true
                                }
                                MaterialSymbol {
                                    visible: !modelData.icon_image
                                    text: modelData.icon || "bolt"
                                    iconSize: 16
                                    color: modelData.enabled !== false ? AppearanceService.colPrimary : AppearanceService.colOnSurfaceVariant
                                }
                                ColumnLayout {
                                    Layout.fillWidth: true
                                    spacing: 1
                                    Text {
                                        Layout.fillWidth: true
                                        text: modelData.name || "Plugin"
                                        color: AppearanceService.colOnSurface
                                        font.family: AppearanceService.fontFamily
                                        font.pixelSize: 12
                                        font.weight: Font.Medium
                                        elide: Text.ElideRight
                                    }
                                    Caption {
                                        Layout.fillWidth: true
                                        text: (modelData.source === "agent"
                                            ? "[" + (modelData.agent || "agent") + " · " + (modelData.kind || "skill") + "] "
                                            : "[mutual · " + (modelData.kind || "plugin") + "] ")
                                            + (modelData.description || "")
                                        font.pixelSize: 10
                                        elide: Text.ElideRight
                                    }
                                }
                                Switch {
                                    Layout.preferredWidth: 38
                                    Layout.preferredHeight: 22
                                    padding: 0
                                    checked: modelData.enabled !== false
                                    enabled: !pluginsProc.running
                                    onClicked: root.pluginRpc("toggle_plugin", {id: modelData.id})
                                    indicator: Rectangle {
                                        x: (parent.width - width) / 2
                                        y: (parent.height - height) / 2
                                        width: 34
                                        height: 18
                                        radius: height / 2
                                        color: parent.checked ? AppearanceService.colPrimary : Qt.alpha(AppearanceService.colOnSurface, 0.18)
                                        Rectangle {
                                            x: parent.checked ? parent.width - width - 2 : 2
                                            y: (parent.height - height) / 2
                                            width: 14
                                            height: 14
                                            radius: width / 2
                                            color: parent.checked ? AppearanceService.colOnPrimary : AppearanceService.colOnSurfaceVariant
                                        }
                                    }
                                }
                                Button {
                                    visible: modelData.source !== "agent"
                                    Layout.preferredWidth: 24
                                    Layout.preferredHeight: 24
                                    padding: 0
                                    enabled: !pluginsProc.running
                                    onClicked: root.pluginRpc("delete_plugin", {id: modelData.id})
                                    background: Rectangle { radius: 6; color: parent.hovered ? Qt.alpha(AppearanceService.colError, 0.16) : "transparent" }
                                    contentItem: MaterialSymbol {
                                        text: "close"
                                        iconSize: 15
                                        color: AppearanceService.colOnSurfaceVariant
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

    }
}
