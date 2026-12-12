import QtQuick
import Quickshell.Io

Item {
    id: avatar
    required property string stateName
    property real voiceLevel: 0
    property bool reducedMotion: false
    property string avatarId: "castorice"
    property string libraryPath: ""
    readonly property bool pixelArt: /^pixel-[0-9a-f]{32}$/.test(avatarId) && libraryPath.length > 0
    readonly property bool customArt: /^custom-[0-9a-f]{32}$/.test(avatarId) && libraryPath.length > 0
    property var customFrameStates: []
    property string customOutfit: ""
    property int customSpriteRevision: 0
    FileView {
        id: customManifest
        path: avatar.customArt ? avatar.libraryPath + "/" + avatar.avatarId + "/avatar.json" : ""
        watchChanges: true
        onFileChanged: reload()
        onLoaded: {
            try {
                const data = JSON.parse(text());
                avatar.customFrameStates = data.frame_states || [];
                avatar.customOutfit = data.active_outfit === "classic" ? "/outfits/classic" : "";
                avatar.customSpriteRevision = Number(data.sprite_revision) || 0;
            } catch (error) { avatar.customFrameStates = []; avatar.customOutfit = ""; avatar.customSpriteRevision = 0; }
        }
        onLoadFailed: { avatar.customFrameStates = []; avatar.customOutfit = ""; avatar.customSpriteRevision = 0; }
    }
    // Each entry points to a four-frame strip; absent states keep their existing artwork.
    readonly property var frameSets: ({
        "hiyuki": {"hover": "hiyuki-hover-frames-v1.png", "blush": "hiyuki-blush-frames-v1.png", "attachment": "hiyuki-attachment-frames-v1.png", "success": "hiyuki-success-frames-v1.png", "permission": "hiyuki-permission-frames-v1.png", "lonely": "hiyuki-lonely-frames-v1.png", "listening": "hiyuki-listening-frames-v1.png", "idle": "hiyuki-idle-frames-v1.png", "error": "hiyuki-error-frames-v1.png", "thinking": "hiyuki-thinking-frames-v1.png", "petting": "hiyuki-pet-frames-v1.png", "speaking": "hiyuki-speech-frames-v1.png", "sleepy": "hiyuki-sleepy-frames-v1.png", "pout": "hiyuki-pout-frames-v1.png"},
        "castoria": {"hover": "castoria-hover-frames-v1.png", "blush": "castoria-blush-frames-v1.png", "attachment": "castoria-attachment-frames-v1.png", "success": "castoria-success-frames-v1.png", "permission": "castoria-permission-frames-v1.png", "lonely": "castoria-lonely-frames-v1.png", "listening": "castoria-listening-frames-v1.png", "sleepy": "castoria-sleepy-frames-v1.png", "pout": "castoria-pout-frames-v1.png", "idle": "castoria-idle-frames-v1.png", "error": "castoria-error-frames-v1.png", "thinking": "castoria-thinking-frames-v1.png", "petting": "castoria-pet-frames-v1.png", "speaking": "castoria-speech-frames-v1.png"},
        "castorice": {"hover": "castorice-hover-frames-v1.png", "attachment": "castorice-attachment-frames-v1.png", "blush": "castorice-blush-frames-v1.png", "success": "castorice-success-frames-v1.png", "permission": "castorice-permission-frames-v1.png", "lonely": "castorice-lonely-frames-v1.png", "listening": "castorice-listening-frames-v1.png", "sleepy": "castorice-sleepy-frames-v1.png", "pout": "castorice-pout-frames-v1.png", "idle": "castorice-idle-frames-v1.png", "error": "castorice-error-frames-v1.png", "thinking": "castorice-thinking-frames-v1.png", "petting": "castorice-pet-frames-v1.png", "speaking": "castorice-speech-frames-v1.png"},
        "rin-tohsaka": {"hover": "rin-hover-frames-v1.png", "blush": "rin-blush-frames-v1.png", "attachment": "rin-attachment-frames-v1.png", "success": "rin-success-frames-v1.png", "permission": "rin-permission-frames-v1.png", "lonely": "rin-lonely-frames-v1.png", "listening": "rin-listening-frames-v1.png", "sleepy": "rin-sleepy-frames-v1.png", "pout": "rin-pout-frames-v1.png", "idle": "rin-idle-frames-v1.png", "error": "rin-error-frames-v1.png", "thinking": "rin-thinking-frames-v1.png", "petting": "rin-pet-frames-v1.png", "speaking": "rin-speech-frames-v1.png"},
        "kurumi": {"hover": "kurumi-hover-frames-v1.png", "blush": "kurumi-blush-frames-v1.png", "attachment": "kurumi-attachment-frames-v1.png", "success": "kurumi-success-frames-v1.png", "permission": "kurumi-permission-frames-v1.png", "lonely": "kurumi-lonely-frames-v1.png", "listening": "kurumi-listening-frames-v1.png", "sleepy": "kurumi-sleepy-frames-v1.png", "pout": "kurumi-pout-frames-v1.png", "error": "kurumi-error-frames-v1.png", "idle": "kurumi-idle-frames-v1.png", "thinking": "kurumi-thinking-frames-v1.png", "petting": "kurumi-pet-frames-v1.png", "speaking": "kurumi-speech-frames-v1.png"},
        "sparkle": {"hover": "sparkle-hover-frames-v1.png", "blush": "sparkle-blush-frames-v1.png", "attachment": "sparkle-attachment-frames-v1.png", "success": "sparkle-success-frames-v1.png", "permission": "sparkle-permission-frames-v1.png", "lonely": "sparkle-lonely-frames-v1.png", "listening": "sparkle-listening-frames-v1.png", "sleepy": "sparkle-sleepy-frames-v1.png", "pout": "sparkle-pout-frames-v1.png", "idle": "sparkle-idle-frames-v1.png", "error": "sparkle-error-frames-v1.png", "thinking": "sparkle-thinking-frames-v1.png", "petting": "sparkle-pet-frames-v1.png", "speaking": "sparkle-speech-frames-v1.png"}
    })
    readonly property var currentFrameSet: frameSets[avatarId] || ({})
    readonly property bool customFrameAnimation: customArt && customFrameStates.includes(stateName)
    readonly property bool hasFrameAnimation: !reducedMotion && (!!currentFrameSet[stateName] || customFrameAnimation)
    property int animationFrame: 0
    onStateNameChanged: animationFrame = 0
    onAvatarIdChanged: { animationFrame = 0; customFrameStates = []; customOutfit = ""; customSpriteRevision = 0; }
    Timer {
        interval: (avatar.stateName === "idle" || avatar.stateName === "hover") ? (avatar.animationFrame === 0 ? 3000 : 120)
            : (avatar.stateName === "sleepy" || avatar.stateName === "lonely" || avatar.stateName === "listening") ? (avatar.animationFrame === 0 ? 3200 : 350)
            : (avatar.stateName === "speaking" ? 180 : 200)
        running: avatar.hasFrameAnimation && !avatar.carried
        repeat: true
        onTriggered: avatar.animationFrame = (avatar.animationFrame + 1) % (avatar.stateName === "petting" ? 6 : 4)
    }
    readonly property string actionSheet: ({"castorice": "castorice-actions-v1.png", "castoria": "castoria-actions-v1.png", "rin-tohsaka": "rin-actions-v1.png", "hiyuki": "hiyuki-actions-v1.png", "kurumi": "kurumi-actions-v1.png", "sparkle": "sparkle-actions-v1.png"})[avatarId] || ""
    readonly property bool hasActions: actionSheet.length > 0
    readonly property bool isActionState: stateName === "listening" || stateName === "permission" || stateName === "attachment" || stateName === "success"

    readonly property int pose: stateName === "thinking" ? 1 :
        stateName === "speaking" ? 2 :
        (stateName === "error" || stateName === "permission") ? 3 : 0
    property real breathing: 0
    property real rocking: 0
    property real groove: 0
    property bool vibing: false
    property bool carried: false
    readonly property bool animatePose: !reducedMotion && !pixelArt
    property real lift: animatePose && carried ? 1 : 0
    property real attention: animatePose && stateName === "listening" ? 1 : 0
    property real speech: animatePose && stateName === "speaking" ? 1 : 0
    property real loudness: speech ? Math.max(0, Math.min(1, voiceLevel)) : 0
    property real nod: 0
    Behavior on lift { enabled: avatar.animatePose; NumberAnimation { duration: 190; easing.type: Easing.OutCubic } }
    Behavior on attention { enabled: avatar.animatePose; NumberAnimation { duration: 180; easing.type: Easing.InOutSine } }
    Behavior on speech { enabled: avatar.animatePose; NumberAnimation { duration: 150; easing.type: Easing.OutCubic } }
    Behavior on loudness { enabled: avatar.animatePose; NumberAnimation { duration: 85; easing.type: Easing.OutQuad } }

    function stroke() {
        if (animatePose && !carried)
            headPat.restart();
    }
    SequentialAnimation {
        id: headPat
        NumberAnimation { target: avatar; property: "nod"; to: 1; duration: 105; easing.type: Easing.OutQuad }
        NumberAnimation { target: avatar; property: "nod"; to: -0.25; duration: 160; easing.type: Easing.InOutSine }
        NumberAnimation { target: avatar; property: "nod"; to: 0; duration: 145; easing.type: Easing.InOutSine }
    }
    // Sustained poses settle once. Only drowsiness continues to breathe slowly.
    readonly property string mood: animatePose ? stateName : ""
    property real lean: ({hover: -2, permission: 3, blush: 4, pout: -4, lonely: -2.5, sleepy: 2})[mood] || 0
    property real settle: ({hover: -0.009, blush: 0.012, lonely: 0.018, sleepy: 0.012})[mood] || 0
    Behavior on lean { enabled: avatar.animatePose; NumberAnimation { duration: 240; easing.type: Easing.InOutSine } }
    Behavior on settle { enabled: avatar.animatePose; NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }

    // A short shake on error, a hop on success, and a forward dip to inspect an attachment.
    property real accent: 0
    onMoodChanged: {
        accentMotion.stop();
        accent = 0;
        if (mood === "error" || mood === "success" || mood === "attachment")
            accentMotion.start();
    }
    SequentialAnimation {
        id: accentMotion
        NumberAnimation { target: avatar; property: "accent"; to: 1; duration: 125; easing.type: Easing.OutQuad }
        NumberAnimation { target: avatar; property: "accent"; to: -0.38; duration: 140; easing.type: Easing.InOutSine }
        NumberAnimation { target: avatar; property: "accent"; to: 0; duration: 150; easing.type: Easing.OutQuad }
    }

    scale: animatePose ? 1 + breathing + lift * 0.018 + speech * (0.008 + loudness * 0.025) - nod * 0.022 + groove * 0.016 : 1
    rotation: animatePose ? rocking + attention * 2 + nod * 2 + lean + (mood === "error" ? -3.5 : mood === "attachment" ? 3 : 0) * accent : 0
    transformOrigin: Item.Bottom
    transform: Translate {
        x: avatar.mood === "error" ? avatar.width * 0.015 * avatar.accent : 0
        y: avatar.animatePose ? avatar.height * (-0.028 * avatar.lift + 0.009 * avatar.nod + avatar.settle + 0.022 * avatar.groove
            + (avatar.mood === "success" ? -0.038 : avatar.mood === "attachment" ? 0.012 : 0) * avatar.accent) : 0
    }

    Repeater {
        model: avatar.avatarId === "violet-classic" || avatar.pixelArt || avatar.customArt ? 0 : 4
        delegate: Image {
            required property int index
            anchors.fill: parent
            source: avatar.avatarId === "castorice" ? "assets/castorice-states-v1.png" :
                avatar.avatarId === "castoria" ? "assets/castoria-states-v1.png" :
                avatar.avatarId === "rin-tohsaka" ? "assets/rin-states-v3.png" :
                avatar.avatarId === "hiyuki" ? "assets/hiyuki-states-v1.png" :
                avatar.avatarId === "kurumi" ? "assets/kurumi-states-v1.png" :
                avatar.avatarId === "sparkle" ? "assets/sparkle-states-v1.png" : "assets/chibi-states.png"
            sourceClipRect: Qt.rect(index * 543, 0, 543, 724)
            fillMode: Image.PreserveAspectFit
            // Linear filtering keeps small facial details sharper than mipmaps.
            smooth: true
            asynchronous: true
            visible: opacity > 0
            opacity: !avatar.hasFrameAnimation && avatar.pose === index && !(avatar.hasActions && avatar.isActionState) && !((avatar.avatarId === "castorice" || avatar.avatarId === "castoria" || avatar.avatarId === "rin-tohsaka" || avatar.avatarId === "hiyuki" || avatar.avatarId === "kurumi" || avatar.avatarId === "sparkle") && (avatar.stateName === "sleepy" || avatar.stateName === "pout" || avatar.stateName === "lonely" || ((avatar.avatarId === "castorice" || avatar.avatarId === "castoria" || avatar.avatarId === "rin-tohsaka" || avatar.avatarId === "hiyuki" || avatar.avatarId === "kurumi" || avatar.avatarId === "sparkle") && (avatar.stateName === "petting" || avatar.stateName === "blush")))) ? 1 : 0
            Behavior on opacity {
                enabled: !avatar.reducedMotion
                NumberAnimation { duration: 110 }
            }
        }
    }

    Repeater {
        model: avatar.avatarId === "castorice" ? 2 : 0
        delegate: Image {
            required property int index
            anchors.fill: parent
            source: "assets/castorice-moods-v1.png"
            sourceClipRect: Qt.rect(452 + index * 724, 0, 543, 724)
            fillMode: Image.PreserveAspectFit
            smooth: true
            opacity: !avatar.hasFrameAnimation && ((index === 0 && avatar.stateName === "sleepy") ||
                (index === 1 && avatar.stateName === "pout")) ? 1 : 0
            Behavior on opacity {
                enabled: !avatar.reducedMotion
                NumberAnimation { duration: 110 }
            }
        }
    }

    Image {
        anchors.fill: parent
        source: avatar.avatarId === "castorice" ? "assets/castorice-lonely-v1.png" : ""
        fillMode: Image.PreserveAspectFit
        smooth: true
        opacity: !avatar.hasFrameAnimation && avatar.avatarId === "castorice" && avatar.stateName === "lonely" ? 1 : 0
        Behavior on opacity {
            enabled: !avatar.reducedMotion
            NumberAnimation { duration: 110 }
        }
    }

    Repeater {
        model: avatar.avatarId === "castoria" || avatar.avatarId === "rin-tohsaka" || avatar.avatarId === "hiyuki" || avatar.avatarId === "kurumi" || avatar.avatarId === "sparkle" ? 4 : 0
        delegate: Image {
            required property int index
            anchors.fill: parent
            source: avatar.avatarId === "rin-tohsaka" ? "assets/rin-moods-v3.png" :
                avatar.avatarId === "hiyuki" ? "assets/hiyuki-moods-v1.png" :
                avatar.avatarId === "kurumi" ? "assets/kurumi-moods-v1.png" :
                avatar.avatarId === "sparkle" ? "assets/sparkle-moods-v1.png" : "assets/castoria-moods-v1.png"
            sourceClipRect: Qt.rect(index * 543, 0, 543, 724)
            fillMode: Image.PreserveAspectFit
            smooth: true
            opacity: !avatar.hasFrameAnimation && ((index === 0 && avatar.stateName === "pout") ||
                (index === 1 && avatar.stateName === "sleepy") ||
                (index === 2 && avatar.stateName === "lonely") ||
                (index === 3 && avatar.stateName === "petting")) ? 1 : 0
            Behavior on opacity { enabled: !avatar.reducedMotion; NumberAnimation { duration: 110 } }
        }
    }
    Repeater {
        model: Object.keys(avatar.currentFrameSet)
        delegate: Item {
            id: frameClip
            required property string modelData
            readonly property bool isActive: avatar.hasFrameAnimation && avatar.stateName === modelData
            readonly property int frameIdx: isActive
                ? (modelData === "petting" ? [0, 1, 2, 3, 2, 1][avatar.animationFrame] : avatar.animationFrame % 4)
                : 0
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.round(height * (543 / 724))
            clip: true
            visible: opacity > 0
            opacity: isActive ? 1 : 0
            Behavior on opacity { enabled: !avatar.reducedMotion; NumberAnimation { duration: 110 } }

            Image {
                height: frameClip.height
                width: frameClip.width * 4
                x: -frameClip.frameIdx * frameClip.width
                y: 0
                source: (frameClip.isActive || frameClip.visible || frameClip.modelData === "idle" || frameClip.modelData === "listening")
                    ? ("assets/" + avatar.currentFrameSet[frameClip.modelData])
                    : ""
                fillMode: Image.PreserveAspectFit
                smooth: true
                asynchronous: frameClip.modelData !== "idle"
            }
        }
    }
    Image {
        anchors.fill: parent
        source: avatar.avatarId === "castoria" ? "assets/castoria-blush-v1.png" :
            avatar.avatarId === "rin-tohsaka" ? "assets/rin-blush-v3.png" :
            avatar.avatarId === "hiyuki" ? "assets/hiyuki-blush-v1.png" :
            avatar.avatarId === "kurumi" ? "assets/kurumi-blush-v1.png" :
            avatar.avatarId === "sparkle" ? "assets/sparkle-blush-v1.png" : ""
        sourceClipRect: avatar.avatarId === "kurumi" ? Qt.rect(810, 0, 552, 724) : Qt.rect(0, 0, 0, 0)
        fillMode: Image.PreserveAspectFit
        smooth: true
        asynchronous: true
        visible: opacity > 0
        opacity: !avatar.hasFrameAnimation && (avatar.avatarId === "castoria" || avatar.avatarId === "rin-tohsaka" || avatar.avatarId === "hiyuki" || avatar.avatarId === "kurumi" || avatar.avatarId === "sparkle") && avatar.stateName === "blush" ? 1 : 0
        Behavior on opacity { enabled: !avatar.reducedMotion; NumberAnimation { duration: 110 } }
    }

    Repeater {
        model: avatar.hasActions ? 4 : 0
        delegate: Image {
            required property int index
            anchors.fill: parent
            source: "assets/" + avatar.actionSheet
            sourceClipRect: Qt.rect(index * 543, 0, 543, 724)
            fillMode: Image.PreserveAspectFit
            smooth: true
            opacity: !avatar.hasFrameAnimation && ((index === 0 && avatar.stateName === "listening") ||
                (index === 1 && avatar.stateName === "permission") ||
                (index === 2 && avatar.stateName === "attachment") ||
                (index === 3 && avatar.stateName === "success")) ? 1 : 0
            Behavior on opacity { enabled: !avatar.reducedMotion; NumberAnimation { duration: 110 } }
        }
    }
    Repeater {
        model: avatar.avatarId === "castorice" ? 2 : 0
        delegate: Image {
            required property int index
            anchors.fill: parent
            source: "assets/castorice-affection-v1.png"
            sourceClipRect: Qt.rect(137 + index * 887, 0, 665, 887)
            fillMode: Image.PreserveAspectFit
            smooth: true
            opacity: !avatar.hasFrameAnimation && ((index === 0 && avatar.stateName === "petting") ||
                (index === 1 && avatar.stateName === "blush")) ? 1 : 0
            Behavior on opacity { enabled: !avatar.reducedMotion; NumberAnimation { duration: 110 } }
        }
    }

    Repeater {
        model: avatar.customArt ? ["idle","thinking","speaking","error","listening","permission","attachment","success","pout","sleepy","lonely","petting","blush"].concat(avatar.customFrameStates.includes("hover") ? ["hover"] : []) : []
        delegate: Item {
            id: customClip
            required property string modelData
            readonly property bool isStrip: avatar.customFrameStates.includes(modelData) && !avatar.reducedMotion
            readonly property bool isActive: modelData === (avatar.stateName === "hover" && !avatar.customFrameStates.includes("hover") ? "idle" : avatar.stateName)
            readonly property int frameIdx: isActive && isStrip
                ? (modelData === "petting" ? [0,1,2,3,2,1][avatar.animationFrame] : avatar.animationFrame % 4)
                : 0
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.horizontalCenter: parent.horizontalCenter
            width: isStrip ? Math.round(height * (543 / 724)) : parent.width
            clip: true
            visible: opacity > 0
            opacity: isActive ? 1 : 0
            Behavior on opacity { enabled: !avatar.reducedMotion; NumberAnimation { duration: 110 } }

            Image {
                height: customClip.height
                width: customClip.isStrip ? customClip.width * 4 : customClip.width
                x: customClip.isStrip ? (-customClip.frameIdx * customClip.width) : 0
                y: 0
                source: (customClip.isActive || customClip.visible || customClip.modelData === "idle" || customClip.modelData === "listening")
                    ? ("file://" + avatar.libraryPath + "/" + avatar.avatarId + avatar.customOutfit + "/" + customClip.modelData + (customClip.isStrip ? "-frames" : "") + (!avatar.customOutfit && avatar.customSpriteRevision === 3 ? "-v3" : (!avatar.customOutfit && avatar.customSpriteRevision === 2 && (customClip.modelData === "idle" || customClip.modelData === "speaking") ? "-v2" : "")) + ".png")
                    : ""
                fillMode: Image.PreserveAspectFit
                smooth: true
                asynchronous: customClip.modelData !== "idle"
            }
        }
    }

    Image {
        // Scale drawings by whole cells and animate their position on the pixel grid.
        width: avatar.pixelArt ? Math.floor(Math.min(avatar.width, avatar.height) / 24) * 24 : avatar.width
        height: avatar.pixelArt ? width : avatar.height
        x: Math.round((avatar.width - width) / 2 + (avatar.pixelArt && !avatar.reducedMotion ? avatar.rocking : 0))
        y: Math.round((avatar.height - height) / 2 - (avatar.pixelArt && !avatar.reducedMotion
            ? (avatar.breathing - avatar.groove * 0.022 + (avatar.stateName === "speaking" ? avatar.voiceLevel * 0.035 : 0)) * avatar.height : 0))
        visible: source.toString().length > 0
        source: avatar.pixelArt ? "file://" + avatar.libraryPath + "/" + avatar.avatarId + ".png"
            : avatar.avatarId === "violet-classic" ? "assets/chibi-v1.png" : ""
        fillMode: Image.PreserveAspectFit
        smooth: !avatar.pixelArt
    }

    SequentialAnimation {
        running: !avatar.reducedMotion && (avatar.stateName === "idle" || avatar.mood === "sleepy")
        loops: Animation.Infinite
        onStopped: avatar.breathing = 0
        NumberAnimation { target: avatar; property: "breathing"; to: 0.018; duration: avatar.mood === "sleepy" ? 3200 : 2000; easing.type: Easing.InOutSine }
        NumberAnimation { target: avatar; property: "breathing"; to: 0; duration: avatar.mood === "sleepy" ? 3200 : 2000; easing.type: Easing.InOutSine }
    }

    readonly property bool grooveActive: !avatar.reducedMotion && avatar.vibing && !avatar.carried
        && (avatar.stateName === "idle" || avatar.stateName === "hover" || avatar.stateName === "listening" || avatar.stateName === "success")

    SequentialAnimation {
        running: !avatar.reducedMotion && avatar.stateName === "thinking"
        loops: Animation.Infinite
        onStopped: if (!avatar.grooveActive) avatar.rocking = 0
        NumberAnimation { target: avatar; property: "rocking"; to: -2; duration: 530; easing.type: Easing.InOutSine }
        NumberAnimation { target: avatar; property: "rocking"; to: 2; duration: 530; easing.type: Easing.InOutSine }
    }

    SequentialAnimation {
        running: avatar.grooveActive
        loops: Animation.Infinite
        onStopped: avatar.groove = 0
        NumberAnimation { target: avatar; property: "groove"; to: 1; duration: 170; easing.type: Easing.OutQuad }
        NumberAnimation { target: avatar; property: "groove"; to: 0; duration: 250; easing.type: Easing.InOutSine }
        PauseAnimation { duration: 40 }
    }

    SequentialAnimation {
        running: avatar.grooveActive && avatar.stateName !== "thinking"
        loops: Animation.Infinite
        onStopped: if (avatar.stateName !== "thinking") avatar.rocking = 0
        NumberAnimation { target: avatar; property: "rocking"; to: -3.2; duration: 460; easing.type: Easing.InOutSine }
        NumberAnimation { target: avatar; property: "rocking"; to: 3.2; duration: 460; easing.type: Easing.InOutSine }
    }
}
