import QtQuick
import qs.DCommon.Common
import qs.DCommon.Settings
import qs.DCommon.Widgets

// Macros page following the GTK wireframe, reimagined in Material:
// macro list sidebar + step editor (steps, add key/delay, record,
// loop mode, delete). Recording runs daemon-side (MacroRecorder
// fed by the controller's physical-key events); this page only
// sends start/stop commands.
Item {
    id: page
    focus: true

    required property var client
    property Item overlayParent: parent

    readonly property var snapshot: client.snapshot
    readonly property var macros: snapshot?.macros ?? []
    readonly property var macro: macros.find(m => m.id === page.selectedMacroId) ?? null

    property string selectedMacroId: ""
    property bool recording: false
    property bool holdTimes: false
    property bool selectingNew: false
    property int delayMs: 100
    property int addKeyFilterIndex: 0
    property var addKeyModifiers: []

    readonly property var addKeyFilterModel: {
        const all = snapshot?.keycodes ?? [];
        const counts = {};
        const order = [];
        for (const entry of all) {
            if (!(entry.group in counts)) {
                counts[entry.group] = 0;
                order.push(entry.group);
            }
            counts[entry.group]++;
        }
        return [{ "label": "All", "count": all.length }, ...order.map(group => ({ "label": group, "count": counts[group] }))];
    }

    readonly property var addKeySections: {
        const all = snapshot?.keycodes ?? [];
        const filter = page.addKeyFilterModel[page.addKeyFilterIndex]?.label ?? "All";
        const query = (addKeySearch.text ?? "").trim().toLowerCase();
        const byGroup = {};
        const order = [];
        for (const entry of all) {
            if (filter !== "All" && entry.group !== filter)
                continue;
            if (query !== "" && !entry.label.toLowerCase().includes(query))
                continue;
            if (!(entry.group in byGroup)) {
                byGroup[entry.group] = [];
                order.push(entry.group);
            }
            byGroup[entry.group].push(entry);
        }
        return order.map(group => ({ "group": group, "entries": byGroup[group] }));
    }

    function toggleAddKeyModifier(code) {
        page.addKeyModifiers = page.addKeyModifiers.includes(code) ? page.addKeyModifiers.filter(c => c !== code) : [...page.addKeyModifiers, code];
    }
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
        page.client.request("stop_recording", {}, () => {
            page.recording = false;
            page.forceActiveFocus();
        });
    }

    function toggleRecording() {
        if (page.recording) {
            page.stopRecording();
        } else if (page.macro) {
            page.client.request("start_recording", { "macro_id": page.selectedMacroId, "record_hold": page.holdTimes }, reply => {
                page.recording = reply.result?.ok ?? false;
                if (page.recording)
                    page.forceActiveFocus();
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
        target: page
        function onMacroChanged() {
            loopCountStepper.value = page.macro?.loop_count ?? 1;
            // Not a binding: typing in the field must not be fought
            // by snapshot updates, and switching macros must reseed.
            nameField.text = page.macro?.name ?? "";
        }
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

                                    z: 2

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

            DFlickable {
                anchors.fill: parent
                visible: page.macro !== null
                clip: true
                contentHeight: editorColumn.height + Style.spacingL * 2

                Column {
                    id: editorColumn

                    x: (parent.width - width) / 2
                    y: Style.spacingL
                    width: Math.min(720, parent.width - Style.spacingL * 2)
                    spacing: Style.spacingM

                    // Details: name + recording hold behaviour.
                    SettingsCard {
                        title: "Details"

                        DTextField {
                            id: nameField

                            width: parent.width
                            leftIconName: "edit"
                            Component.onCompleted: text = page.macro?.name ?? ""
                            placeholderText: "Macro name"
                            onAccepted: page.commitName()
                            onActiveFocusChanged: {
                                if (!activeFocus)
                                    page.commitName();
                            }
                        }

                        SettingsToggleRow {
                            text: "Record hold times"
                            iconName: "timer"
                            description: "Off: recorded keys use a quick 10 ms press. On: keep your real press durations."
                            checked: page.holdTimes
                            enabled: !page.recording
                            onToggled: checked => page.holdTimes = checked
                        }
                    }

                    // Playback: radio rows like the OEM utility.
                    SettingsCard {
                        title: "Playback"

                        SettingsRow {
                            title: "Play specific number of times"
                            iconName: "looks_one"
                            subtitle: "Play the macro the set number of times (1 = play once)"
                            clickable: true
                            onClicked: page.setLoopMode("once")

                            RadioDot {
                                active: page.macro?.loop_mode === "once"
                            }
                        }

                        SettingsRow {
                            visible: page.macro?.loop_mode === "once"
                            title: "Times to play"
                            iconName: "schedule"

                            CircleStepper {
                                id: loopCountStepper

                                minimum: 1
                                maximum: 9999
                                Component.onCompleted: value = page.macro?.loop_count ?? 1
                                onValueChanged: page.setLoopMode("once", value)
                            }
                        }

                        SettingsRow {
                            title: "Repeat until key is pressed again"
                            iconName: "repeat"
                            subtitle: "Keep repeating until the assigned key is pressed again"
                            clickable: true
                            onClicked: page.setLoopMode("repeat")

                            RadioDot {
                                active: page.macro?.loop_mode === "repeat"
                            }
                        }

                        SettingsRow {
                            title: "While held"
                            iconName: "touch_app"
                            subtitle: "Keep repeating while the assigned key is held down"
                            clickable: true
                            onClicked: page.setLoopMode("hold")

                            RadioDot {
                                active: page.macro?.loop_mode === "hold"
                            }
                        }
                    }

                    // Steps: header actions mirror GTK (Record/Add Key/Add Delay).
                    SettingsCard {
                        title: "Steps"

                        headerActions: Row {
                            spacing: Style.spacingS

                            DButton {
                                buttonHeight: 32
                                focusPolicy: Qt.NoFocus
                                variant: page.recording ? "filled" : "tonal"
                                danger: page.recording
                                iconName: "fiber_manual_record"
                                text: page.recording ? "Stop" : "Record"
                                enabled: page.macro !== null
                                onClicked: page.toggleRecording()
                            }

                            DButton {
                                buttonHeight: 32
                                variant: "tonal"
                                iconName: "add"
                                text: "Add Key"
                                onClicked: {
                                    page.addKeyFilterIndex = 0;
                                    addKeySearch.text = "";
                                    page.addKeyModifiers = [];
                                    addKeyDialog.opened = true;
                                }
                            }

                            CircleStepper {
                                anchors.verticalCenter: parent.verticalCenter
                                minimum: 10
                                maximum: 60000
                                step: 10
                                suffix: " ms"
                                Component.onCompleted: value = page.delayMs
                                onValueChanged: page.delayMs = value
                            }

                            DButton {
                                buttonHeight: 32
                                variant: "tonal"
                                text: "Add Delay"
                                onClicked: page.client.request("add_macro_delay", { "macro_id": page.selectedMacroId, "duration_ms": page.delayMs })
                            }
                        }

                        Row {
                            width: parent.width
                            spacing: Style.spacingS

                            DIcon {
                                anchors.verticalCenter: parent.verticalCenter
                                name: "view_list"
                                size: Style.iconSizeMedium
                                color: Style.primary
                            }

                            StyledText {
                                anchors.verticalCenter: parent.verticalCenter
                                width: parent.width - Style.iconSizeMedium - Style.spacingS
                                text: "Key presses and delays play from top to bottom."
                                color: Style.surfaceVariantText
                                font.pixelSize: Style.fontSizeSmall
                            }
                        }

                        Column {
                            width: parent.width
                            spacing: Style.spacingXS
                            visible: (page.macro?.steps.length ?? 0) > 0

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
                                        id: stepIndexLabel

                                        anchors.verticalCenter: parent.verticalCenter
                                        anchors.left: parent.left
                                        anchors.leftMargin: Style.spacingM
                                        width: 44
                                        text: `#${index + 1}`
                                        color: Style.surfaceVariantText
                                        font.pixelSize: Style.fontSizeSmall
                                    }

                                    StyledText {
                                        anchors.verticalCenter: parent.verticalCenter
                                        anchors.left: stepIndexLabel.right
                                        anchors.leftMargin: Style.spacingS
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

                        StyledText {
                            visible: (page.macro?.steps.length ?? 0) === 0
                            width: parent.width
                            text: "No steps yet — press Record and use the GK65 keyboard."
                            color: Style.surfaceVariantText
                            font.pixelSize: Style.fontSizeSmall
                        }
                    }

                    DButton {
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
                    name: "play_circle"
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

            DFilterChips {
                width: parent.width
                model: page.addKeyFilterModel
                currentIndex: page.addKeyFilterIndex
                onSelectionChanged: index => page.addKeyFilterIndex = index
            }

            Row {
                spacing: Style.spacingS

                StyledText {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Hold:"
                    color: Style.surfaceVariantText
                    font.pixelSize: Style.fontSizeSmall
                }

                Repeater {
                    model: [
                        { "label": "Ctrl", "code": 0x11 },
                        { "label": "Shift", "code": 0x10 },
                        { "label": "Alt", "code": 0x12 },
                        { "label": "Win", "code": 0x5B }
                    ]

                    DButton {
                        required property var modelData

                        buttonHeight: 30
                        variant: page.addKeyModifiers.includes(modelData.code) ? "filled" : "outlined"
                        text: modelData.label
                        onClicked: page.toggleAddKeyModifier(modelData.code)
                    }
                }
            }

            Column {
                width: parent.width
                spacing: Style.spacingL

                Repeater {
                    model: page.addKeySections

                    Column {
                        id: addKeySection

                        required property var modelData

                        width: parent.width
                        spacing: Style.spacingS

                        StyledText {
                            text: addKeySection.modelData.group
                            color: Style.primary
                            font.pixelSize: Style.fontSizeMedium
                            font.weight: Style.fontWeightMedium
                        }

                        Flow {
                            width: parent.width
                            spacing: Style.spacingS

                            Repeater {
                                model: addKeySection.modelData.entries

                                Rectangle {
                                    required property var modelData

                                    width: Math.max(64, Math.floor((parent.width - 5 * Style.spacingS) / 6))
                                    height: 32
                                    radius: Style.cornerRadiusFull
                                    color: addKeyMouse.containsMouse ? Style.secondaryContainer : Style.surfaceContainer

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
                                            page.client.request("add_macro_key", { "macro_id": page.selectedMacroId, "keycode": parent.modelData.code, "modifiers": page.addKeyModifiers });
                                            addKeyDialog.opened = false;
                                        }
                                    }
                                }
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

    function commitName() {
        const name = nameField.text.trim();
        if (name && page.macro && name !== page.macro.name)
            page.client.request("rename_macro", { "macro_id": page.selectedMacroId, "name": name });
    }

    function setLoopMode(mode, count) {
        const params = { "macro_id": page.selectedMacroId, "mode": mode };
        if (count !== undefined)
            params.count = count;
        page.client.request("set_macro_loop", params);
    }

    // Circular minus/value/plus stepper (Material icon buttons).
    component CircleStepper: Row {
        id: stepperRoot

        property int value: 1
        property int minimum: 0
        property int maximum: 9999
        property int step: 1
        property string suffix: ""

        spacing: Style.spacingS

        DActionButton {
            anchors.verticalCenter: parent.verticalCenter
            iconName: "remove"
            backgroundColor: Style.secondaryContainer
            iconColor: Style.onSecondaryContainer
            tooltipText: "Decrease"
            enabled: stepperRoot.value > stepperRoot.minimum
            onClicked: stepperRoot.value = Math.max(stepperRoot.minimum, stepperRoot.value - stepperRoot.step)
        }

        Item {
            anchors.verticalCenter: parent.verticalCenter
            width: 52
            height: 32

            StyledText {
                anchors.centerIn: parent
                text: `${stepperRoot.value}${stepperRoot.suffix}`
                color: Style.surfaceText
                font.pixelSize: Style.fontSizeMedium
                font.weight: Style.fontWeightMedium
            }
        }

        DActionButton {
            anchors.verticalCenter: parent.verticalCenter
            iconName: "add"
            backgroundColor: Style.secondaryContainer
            iconColor: Style.onSecondaryContainer
            tooltipText: "Increase"
            enabled: stepperRoot.value < stepperRoot.maximum
            onClicked: stepperRoot.value = Math.min(stepperRoot.maximum, stepperRoot.value + stepperRoot.step)
        }
    }

    component RadioDot: Rectangle {
        required property bool active

        width: 20
        height: 20
        radius: Style.cornerRadiusFull
        color: "transparent"
        border.color: Style.primary
        border.width: 2

        Rectangle {
            anchors.centerIn: parent
            width: 10
            height: 10
            radius: Style.cornerRadiusFull
            color: Style.primary
            visible: parent.active
        }
    }
}
