import QtQuick
import qs.DCommon.Common
import qs.DCommon.Widgets

// Macros page following the GTK wireframe, reimagined in Material:
// macro list sidebar + step editor (steps, add key/delay, record,
// loop mode, delete). Recording runs daemon-side (MacroRecorder
// fed by the controller's physical-key events); this page only
// sends start/stop commands.
Item {
    id: page

    required property var client
    property Item overlayParent: parent

    readonly property var snapshot: client.snapshot
    readonly property var macros: snapshot?.macros ?? []
    readonly property var macro: macros.find(m => m.id === page.selectedMacroId) ?? null

    property string selectedMacroId: ""
    property bool recording: false
    property bool selectingNew: false
    property int delayMs: 100
    property string pendingDeleteId: ""

    function macroById(id) {
        return macros.find(m => m.id === id) ?? null;
    }

    function selectMacro(id) {
        if (page.recording && id !== page.selectedMacroId)
            page.stopRecording();
        page.selectedMacroId = id;
    }

    function stopRecording() {
        if (!page.recording)
            return;
        page.client.request("stop_recording", {}, () => page.recording = false);
    }

    function toggleRecording() {
        if (page.recording) {
            page.stopRecording();
        } else if (page.macro) {
            page.client.request("start_recording", { "macro_id": page.selectedMacroId, "record_hold": holdToggle.checked }, reply => {
                page.recording = reply.result?.ok ?? false;
            });
        }
    }

    function keycodeName(code) {
        const entry = (snapshot?.keycodes ?? []).find(k => k.code === code);
        return entry ? entry.label : `Key ${code}`;
    }

    function stepLabel(step) {
        if (step.type === "delay")
            return `Delay: ${step.duration_ms} ms`;
        const modifiers = (step.modifiers ?? []).map(code => page.keycodeName(code));
        const name = page.keycodeName(step.keycode);
        let label = modifiers.length ? `Key: ${modifiers.join("+")}+${name}` : `Key: ${name}`;
        if (step.hold_ms)
            label += ` · hold ${step.hold_ms} ms`;
        return label;
    }

    Connections {
        target: page.client
        function onSnapshotChanged() {
            const macros = page.client.snapshot?.macros ?? [];
            if (page.selectingNew && macros.length > 0) {
                page.selectedMacroId = macros[macros.length - 1].id;
                page.selectingNew = false;
            } else if (page.selectedMacroId !== "" && !page.macroById(page.selectedMacroId)) {
                page.selectedMacroId = macros.length > 0 ? macros[0].id : "";
            } else if (page.selectedMacroId === "" && macros.length > 0) {
                page.selectedMacroId = macros[0].id;
            }
        }
    }

    Row {
        anchors.fill: parent
        spacing: 0

        // Macro list sidebar.
        Rectangle {
            width: 280
            height: parent.height
            color: Style.surfaceContainerLowest

            Rectangle {
                x: parent.width - 1
                width: 1
                height: parent.height
                color: Style.outlineVariant
            }

            Column {
                anchors.fill: parent
                anchors.margins: Style.spacingL
                spacing: Style.spacingM

                Row {
                    width: parent.width
                    spacing: Style.spacingS

                    StyledText {
                        width: parent.width - newMacroButton.width - Style.spacingS
                        text: "Macros"
                        elide: Text.ElideRight
                        font.pixelSize: Style.fontSizeXLarge
                        font.weight: Style.fontWeightMedium
                        color: Style.surfaceText
                    }

                    DActionButton {
                        id: newMacroButton

                        iconName: "add"
                        tooltipText: "Create a macro"
                        onClicked: {
                            page.selectingNew = true;
                            page.client.request("create_macro", {});
                        }
                    }
                }

                DFlickable {
                    width: parent.width
                    height: parent.height - 52
                    contentHeight: macroListColumn.height
                    clip: true

                    Column {
                        id: macroListColumn

                        width: parent.width
                        spacing: Style.spacingXS

                        Repeater {
                            model: page.macros

                            Rectangle {
                                required property var modelData

                                width: parent.width
                                height: 56
                                radius: Style.cornerRadiusM
                                color: page.selectedMacroId === modelData.id ? Style.primaryContainer : (macroMouse.containsMouse ? Style.secondaryContainer : Style.surfaceContainer)

                                Column {
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.left: parent.left
                                    anchors.leftMargin: Style.spacingM
                                    anchors.right: deleteMacroButton.visible ? deleteMacroButton.left : parent.right
                                    anchors.rightMargin: Style.spacingS
                                    spacing: 2

                                    StyledText {
                                        width: parent.width
                                        text: parent.parent.modelData.name
                                        elide: Text.ElideRight
                                        color: page.selectedMacroId === parent.parent.modelData.id ? Style.onPrimaryContainer : Style.surfaceText
                                        font.pixelSize: Style.fontSizeMedium
                                        font.weight: Style.fontWeightMedium
                                    }

                                    StyledText {
                                        width: parent.width
                                        text: parent.parent.modelData.summary
                                        elide: Text.ElideRight
                                        color: Style.surfaceVariantText
                                        font.pixelSize: Style.fontSizeSmall
                                    }
                                }

                                DActionButton {
                                    id: deleteMacroButton

                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.right: parent.right
                                    anchors.rightMargin: Style.spacingS
                                    visible: page.selectedMacroId === parent.modelData.id
                                    iconName: "delete"
                                    tooltipText: "Delete macro"
                                    onClicked: {
                                        page.pendingDeleteId = parent.modelData.id;
                                        deleteDialog.opened = true;
                                    }
                                }

                                MouseArea {
                                    id: macroMouse

                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: page.selectMacro(parent.modelData.id)
                                }
                            }
                        }
                    }
                }
            }
        }

        // Editor / empty state.
        Item {
            width: parent.width - 280
            height: parent.height

            Column {
                anchors.fill: parent
                anchors.margins: Style.spacingL
                spacing: Style.spacingM
                visible: page.macro !== null

                Row {
                    width: parent.width
                    spacing: Style.spacingM

                    DTextField {
                        width: 300
                        text: page.macro?.name ?? ""
                        placeholderText: "Macro name"
                        onAccepted: {
                            const name = text.trim();
                            if (name && page.macro && name !== page.macro.name)
                                page.client.request("rename_macro", { "macro_id": page.selectedMacroId, "name": name });
                        }
                    }

                    StyledText {
                        width: parent.width - 300 - recordButton.implicitWidth - holdToggle.implicitWidth - Style.spacingM * 3
                        text: page.macro?.summary ?? ""
                        elide: Text.ElideRight
                        color: Style.surfaceVariantText
                        font.pixelSize: Style.fontSizeSmall
                    }

                    DToggle {
                        id: holdToggle

                        text: "Record hold times"
                        enabled: !page.recording
                    }

                    DButton {
                        id: recordButton

                        variant: page.recording ? "filled" : "tonal"
                        danger: page.recording
                        iconName: "fiber_manual_record"
                        text: page.recording ? "Stop" : "Record"
                        enabled: page.macro !== null
                        onClicked: page.toggleRecording()
                    }
                }

                // Steps card.
                StyledRect {
                    width: parent.width
                    height: stepsColumn.implicitHeight + Style.spacingM * 2
                    radius: Style.cornerRadiusL
                    color: Style.cardSurface
                    border.color: Style.outlineVariant
                    border.width: 1

                    Column {
                        id: stepsColumn

                        anchors.fill: parent
                        anchors.margins: Style.spacingM
                        spacing: Style.spacingS

                        Row {
                            spacing: Style.spacingS

                            StyledText {
                                text: "Steps"
                                color: Style.surfaceText
                                font.pixelSize: Style.fontSizeLarge
                                font.weight: Style.fontWeightMedium
                            }

                            StyledText {
                                text: page.macro ? `${page.macro.steps.length}` : ""
                                color: Style.surfaceVariantText
                                font.pixelSize: Style.fontSizeSmall
                            }
                        }

                        StyledText {
                            visible: (page.macro?.steps.length ?? 0) === 0
                            width: parent.width
                            text: "No steps yet — record keys as you press them, or add a key or delay below."
                            wrapMode: Text.WordWrap
                            color: Style.surfaceVariantText
                            font.pixelSize: Style.fontSizeSmall
                        }

                        Repeater {
                            model: page.macro?.steps ?? []

                            Rectangle {
                                required property var modelData
                                required property int index

                                width: parent.width
                                height: 40
                                radius: Style.cornerRadiusM
                                color: Style.surfaceContainer

                                StyledText {
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.left: parent.left
                                    anchors.leftMargin: Style.spacingM
                                    width: 36
                                    text: `#${index + 1}`
                                    color: Style.surfaceVariantText
                                    font.pixelSize: Style.fontSizeSmall
                                }

                                StyledText {
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.left: parent.left
                                    anchors.leftMargin: Style.spacingXL
                                    anchors.right: moveDownButton.left
                                    anchors.rightMargin: Style.spacingS
                                    text: page.stepLabel(modelData)
                                    elide: Text.ElideRight
                                    color: Style.surfaceText
                                    font.pixelSize: Style.fontSizeMedium
                                }

                                DActionButton {
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.right: parent.right
                                    anchors.rightMargin: Style.spacingS
                                    iconName: "delete"
                                    tooltipText: "Delete step"
                                    onClicked: page.client.request("remove_macro_step", { "macro_id": page.selectedMacroId, "index": index })
                                }

                                DActionButton {
                                    id: moveDownButton

                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.right: parent.right
                                    anchors.rightMargin: 44
                                    iconName: "arrow_downward"
                                    tooltipText: "Move step down"
                                    enabled: index < page.macro.steps.length - 1
                                    onClicked: page.client.request("move_macro_step", { "macro_id": page.selectedMacroId, "source": index, "destination": index + 1 })
                                }

                                DActionButton {
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.right: parent.right
                                    anchors.rightMargin: 80
                                    iconName: "arrow_upward"
                                    tooltipText: "Move step up"
                                    enabled: index > 0
                                    onClicked: page.client.request("move_macro_step", { "macro_id": page.selectedMacroId, "source": index, "destination": index - 1 })
                                }
                            }
                        }
                    }
                }

                Row {
                    spacing: Style.spacingS

                    DButton {
                        variant: "tonal"
                        iconName: "add"
                        text: "Add Key"
                        onClicked: addKeyDialog.opened = true
                    }

                    DNumberStepper {
                        text: `${page.delayMs} ms`
                        onIncrement: () => page.delayMs = Math.min(60000, page.delayMs + 10)
                        onDecrement: () => page.delayMs = Math.max(10, page.delayMs - 10)
                    }

                    DButton {
                        variant: "tonal"
                        text: "Add Delay"
                        onClicked: page.client.request("add_macro_delay", { "macro_id": page.selectedMacroId, "duration_ms": page.delayMs })
                    }
                }

                // Playback loop modes.
                Row {
                    spacing: Style.spacingM

                    StyledText {
                        text: "Playback"
                        color: Style.surfaceText
                        font.pixelSize: Style.fontSizeMedium
                        font.weight: Style.fontWeightMedium
                    }

                    Rectangle {
                        radius: Style.cornerRadiusFull
                        color: Style.surfaceContainer
                        border.color: Style.outlineVariant
                        border.width: 1
                        implicitWidth: loopRow.implicitWidth + 6
                        implicitHeight: 36

                        Row {
                            id: loopRow

                            anchors.centerIn: parent
                            spacing: 3

                            DButton {
                                text: "Once"
                                buttonHeight: 30
                                variant: page.macro?.loop_mode === "once" ? "filled" : "text"
                                onClicked: page.client.request("set_macro_loop", { "macro_id": page.selectedMacroId, "mode": "once", "count": page.macro?.loop_count ?? 1 })
                            }

                            DButton {
                                text: "Repeat"
                                buttonHeight: 30
                                variant: page.macro?.loop_mode === "repeat" ? "filled" : "text"
                                onClicked: page.client.request("set_macro_loop", { "macro_id": page.selectedMacroId, "mode": "repeat" })
                            }

                            DButton {
                                text: "While held"
                                buttonHeight: 30
                                variant: page.macro?.loop_mode === "hold" ? "filled" : "text"
                                onClicked: page.client.request("set_macro_loop", { "macro_id": page.selectedMacroId, "mode": "hold" })
                            }
                        }
                    }

                    DNumberStepper {
                        visible: page.macro?.loop_mode === "once"
                        text: `${page.macro?.loop_count ?? 1}×`
                        onIncrement: () => page.client.request("set_macro_loop", { "macro_id": page.selectedMacroId, "mode": "once", "count": Math.min(9999, (page.macro?.loop_count ?? 1) + 1) })
                        onDecrement: () => page.client.request("set_macro_loop", { "macro_id": page.selectedMacroId, "mode": "once", "count": Math.max(1, (page.macro?.loop_count ?? 1) - 1) })
                    }
                }

                Row {
                    width: parent.width

                    Item {
                        width: parent.width - deleteMacroButton.implicitWidth - Style.spacingS
                        height: 1
                    }

                    DButton {
                        id: deleteMacroButton

                        variant: "tonal"
                        danger: true
                        iconName: "delete"
                        text: "Delete Macro"
                        onClicked: {
                            page.pendingDeleteId = page.selectedMacroId;
                            deleteDialog.opened = true;
                        }
                    }
                }
            }

            // Empty state.
            Column {
                anchors.centerIn: parent
                spacing: Style.spacingM
                visible: page.macro === null

                DIcon {
                    anchors.horizontalCenter: parent.horizontalCenter
                    name: "macro"
                    size: 64
                    color: Style.primary
                }

                StyledText {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "No Macro Selected"
                    font.pixelSize: Style.fontSizeXLarge
                    font.weight: Style.fontWeightMedium
                    color: Style.surfaceText
                }

                StyledText {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "Create a macro to record a sequence of key presses and delays."
                    color: Style.surfaceVariantText
                    font.pixelSize: Style.fontSizeMedium
                }

                DButton {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: "New Macro"
                    iconName: "add"
                    onClicked: {
                        page.selectingNew = true;
                        page.client.request("create_macro", {});
                    }
                }
            }
        }
    }

    // Add-key dialog: standard keycodes grid (recording covers combos).
    DDialog {
        id: addKeyDialog

        anchors.fill: parent
        embedded: false
        opened: false
        maximumWidth: 640
        maximumHeight: 620
        title: "Add key"
        onRejected: opened = false

        Column {
            width: parent.width
            spacing: Style.spacingS

            DSearchField {
                id: addKeySearch

                width: parent.width
                placeholderText: "Search keys"
            }

            Flow {
                width: parent.width
                spacing: Style.spacingS

                Repeater {
                    model: page.snapshot?.keycodes ?? []

                    Rectangle {
                        required property var modelData

                        width: Math.max(64, Math.floor((parent.width - 5 * Style.spacingS) / 6))
                        height: 32
                        radius: Style.cornerRadiusFull
                        color: addKeyMouse.containsMouse ? Style.secondaryContainer : Style.surfaceContainer
                        visible: addKeySearch.text === "" || modelData.label.toLowerCase().includes(addKeySearch.text.toLowerCase())

                        StyledText {
                            anchors.centerIn: parent
                            width: parent.width - 12
                            horizontalAlignment: Text.AlignHCenter
                            elide: Text.ElideRight
                            text: parent.modelData.label
                            color: Style.surfaceText
                            font.pixelSize: Style.fontSizeSmall
                        }

                        MouseArea {
                            id: addKeyMouse

                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                page.client.request("add_macro_key", { "macro_id": page.selectedMacroId, "keycode": parent.modelData.code });
                                addKeyDialog.opened = false;
                            }
                        }
                    }
                }
            }
        }

        actions: [
            DButton {
                text: "Cancel"
                variant: "text"
                onClicked: addKeyDialog.rejected()
            }
        ]
    }

    DDialog {
        id: deleteDialog

        anchors.fill: parent
        embedded: false
        opened: false
        title: `Delete “${page.macroById(page.pendingDeleteId)?.name ?? ""}”?`
        supportingText: "This removes the macro from the saved profile and the simulated device."
        onAccepted: {
            if (page.pendingDeleteId === page.selectedMacroId)
                page.stopRecording();
            page.client.request("delete_macro", { "macro_id": page.pendingDeleteId });
            opened = false;
        }
        onRejected: opened = false

        actions: [
            DButton {
                text: "Cancel"
                variant: "text"
                onClicked: deleteDialog.rejected()
            },
            DButton {
                variant: "tonal"
                danger: true
                text: "Delete Macro"
                onClicked: deleteDialog.accepted()
            }
        ]
    }
}
