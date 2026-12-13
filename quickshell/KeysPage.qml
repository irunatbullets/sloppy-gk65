import QtQuick
import qs.DCommon.Common
import qs.DCommon.Settings
import qs.DCommon.Widgets

// Keys page in the Dux settings style: a SettingsPage of cards and
// rows (not a replica of the GNOME window). Board first, then the
// assignment rows for the selected key, then profile/send actions.
// Talks only to ServiceClient; all state comes from daemon snapshots.
SettingsPage {
    id: page

    required property var client
    property Item overlayParent: parent

    readonly property var snapshot: client.snapshot
    readonly property string currentLayer: snapshot?.current_layer ?? "base"
    readonly property var layout: snapshot?.layout ?? null
    readonly property var bindings: snapshot?.bindings?.[currentLayer] ?? ({})

    property int selectedMatrixIndex: -1
    property string pickerLayer: "base"
    property string lastKeyName: "—"
    property int keyPressCount: 0

    function bindingFor(matrixIndex) {
        return bindings[String(matrixIndex)] ?? null;
    }

    function layerBinding(matrixIndex, layer) {
        return snapshot?.bindings?.[layer]?.[String(matrixIndex)] ?? null;
    }

    function selectedKeyDefinition() {
        if (!layout)
            return null;
        for (let i = 0; i < layout.keys.length; i++) {
            if (layout.keys[i].matrix_index === page.selectedMatrixIndex)
                return layout.keys[i];
        }
        return null;
    }

    function openPicker(layer) {
        if (page.selectedMatrixIndex < 0)
            return;
        page.pickerLayer = layer;
        pickerSheet.opened = true;
    }

    function assignKeycode(code) {
        client.request("assign_key", {
            "matrix_index": page.selectedMatrixIndex,
            "function": code,
            "layer": page.pickerLayer
        });
        pickerSheet.opened = false;
    }

    Connections {
        target: page.client
        function onPhysicalKey(keyName, keyValue, keyCode) {
            if (keyValue === 1) {
                page.keyPressCount++;
                page.lastKeyName = keyName;
            }
        }
    }

    // Heading: page title, live status, layer switch.
    Item {
        width: parent.width
        height: headingColumn.implicitHeight

        Column {
            id: headingColumn

            width: parent.width
            spacing: Style.spacingXS

            Row {
                width: parent.width
                spacing: Style.spacingM

                StyledText {
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Keyboard"
                    font.pixelSize: Style.fontSizeXXLarge
                    font.weight: Style.fontWeightMedium
                    color: Style.surfaceText
                }

                Item {
                    width: 1
                    height: 1
                }

                DButtonGroup {
                    anchors.verticalCenter: parent.verticalCenter
                    model: ["Base", "Fn"]
                    currentIndex: page.currentLayer === "fn" ? 1 : 0
                    enabled: page.snapshot !== null && (page.snapshot.available_layers ?? []).length > 1
                    onSelectionChanged: (index, selected) => {
                        if (selected)
                            page.client.request("set_layer", { "layer": index === 1 ? "fn" : "base" });
                    }
                }
            }

            StyledText {
                width: parent.width
                text: page.snapshot ? (page.snapshot.status_line ?? "") : "Connecting to GK65 service…"
                elide: Text.ElideRight
                color: Style.surfaceText
                font.pixelSize: Style.fontSizeSmall
            }
        }
    }

    // The board itself, on a settings-card surface. (A plain card
    // rather than a SettingsCard group custom slot: group layout
    // measuring a width-bound height creates a binding loop.)
    StyledRect {
        width: parent.width
        height: board.height + Style.spacingL * 2
        radius: Style.cornerRadiusL
        color: Style.cardSurface
        border.color: Style.outlineVariant
        border.width: 1

        Item {
            id: board

            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.spacingL
            height: page.layout ? width * page.layout.virtual_height / page.layout.virtual_width : 180

            readonly property real keyScale: page.layout ? width / page.layout.virtual_width : 1

            Repeater {
                model: page.layout ? page.layout.keys : []

                Rectangle {
                    required property var modelData

                    readonly property var binding: page.bindingFor(modelData.matrix_index)
                    readonly property bool isSelected: page.selectedMatrixIndex === modelData.matrix_index

                    x: modelData.x * board.keyScale
                    y: modelData.y * board.keyScale
                    width: Math.max(6, modelData.width * board.keyScale - 2)
                    height: Math.max(6, modelData.height * board.keyScale - 2)
                    radius: Math.min(10, height * 0.18)
                    color: !binding ? Style.surfaceContainer : (binding.disabled ? Style.errorContainer : (binding.is_default ? Style.surfaceContainer : Style.primaryContainer))
                    border.width: isSelected ? 3 : 1
                    border.color: isSelected ? Style.primary : Style.outlineVariant

                    StyledText {
                        anchors.centerIn: parent
                        width: parent.width - 4
                        horizontalAlignment: Text.AlignHCenter
                        elide: Text.ElideRight
                        text: !parent.binding ? parent.modelData.short_label : (parent.binding.disabled ? "Off" : (parent.binding.short_label || parent.modelData.short_label))
                        color: !parent.binding ? Style.surfaceText : (parent.binding.disabled ? Style.onErrorContainer : (parent.binding.is_default ? Style.surfaceText : Style.onPrimaryContainer))
                        font.pixelSize: Math.max(7, Math.min(15, parent.height * 0.34))
                    }

                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: page.selectedMatrixIndex = parent.modelData.matrix_index
                    }
                }
            }
        }
    }

    // Assignment actions for the selected key, as settings rows.
    SettingsCard {
        title: "Assignment"
        iconName: "tune"

        SettingsRow {
            title: "Last keypress"
            subtitle: page.keyPressCount > 0 ? `${page.lastKeyName} · ${page.keyPressCount} received · Fn is resolved by the keyboard itself` : "Press a key and see what the keyboard itself sends"
            iconName: "input"
        }

        SettingsRow {
            title: "Base layer"
            subtitle: page.selectedMatrixIndex >= 0 ? (page.layerBinding(page.selectedMatrixIndex, "base")?.label ?? "—") : "Select a key on the board first"
            iconName: "keyboard"
            clickable: page.selectedMatrixIndex >= 0
            showChevron: true
            onClicked: page.openPicker("base")
        }

        SettingsRow {
            visible: (page.snapshot?.available_layers ?? []).length > 1
            title: "Fn layer"
            subtitle: page.selectedMatrixIndex >= 0 ? (page.layerBinding(page.selectedMatrixIndex, "fn")?.label ?? "—") : "Select a key on the board first"
            iconName: "fn"
            clickable: page.selectedMatrixIndex >= 0
            showChevron: true
            onClicked: page.openPicker("fn")
        }

        SettingsRow {
            title: "Disable key"
            subtitle: `Current layer: ${page.currentLayer === "fn" ? "Fn" : "Base"}`
            iconName: "block"
            clickable: page.selectedMatrixIndex >= 0
            onClicked: page.client.request("disable_key", { "matrix_index": page.selectedMatrixIndex, "layer": page.currentLayer })
        }

        SettingsRow {
            title: "Reset key"
            subtitle: "Restore the factory assignment for the current layer"
            iconName: "restart_alt"
            clickable: page.selectedMatrixIndex >= 0
            onClicked: page.client.request("reset_key", { "matrix_index": page.selectedMatrixIndex, "layer": page.currentLayer })
        }
    }

    // Profile and device-level actions.
    SettingsCard {
        title: "Profile"
        iconName: "folder"

        SettingsRow {
            title: "Active profile"
            subtitle: page.snapshot?.active_layout_name ?? "—"
            iconName: "person"
        }

        SettingsRow {
            title: "Connection"
            subtitle: page.snapshot ? `${page.snapshot.device_name} · ${page.snapshot.connected ? (page.snapshot.is_mock ? "Simulated" : "Connected") : "Not connected"}` : "—"
            iconName: "usb"
        }

        SettingsRow {
            title: "Send to keyboard"
            subtitle: page.snapshot?.pending ? "Unsaved changes — sends the active profile" : "Send the active profile to the keyboard"
            iconName: "send"
            clickable: page.snapshot?.keyboard_ready ?? false
            showChevron: true
            onClicked: page.client.request("apply", { "confirmed": false })
        }

        SettingsRow {
            visible: page.client.lastError !== ""
            title: "Something went wrong"
            subtitle: page.client.lastError
            iconName: "error"
        }
    }

    // Assignment picker as a bottom sheet (the DMS pattern).
    DBottomSheet {
        id: pickerSheet

        parent: page.overlayParent
        title: `Assign ${page.pickerLayer === "fn" ? "Fn" : "Base"} key`
        onDismissRequested: opened = false

        GridView {
            width: parent.width
            height: 320
            clip: true
            cellWidth: 104
            cellHeight: 40
            model: page.snapshot?.keycodes ?? []

            delegate: Rectangle {
                required property var modelData

                width: 96
                height: 32
                x: 4
                y: 4
                radius: Style.cornerRadiusFull
                color: pickerMouse.containsMouse ? Style.secondaryContainer : Style.surfaceContainer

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
                    id: pickerMouse

                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: page.assignKeycode(parent.modelData.code)
                }
            }
        }
    }
}
