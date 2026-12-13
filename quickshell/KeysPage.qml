import QtQuick
import qs.DCommon.Common
import qs.DCommon.Widgets

// Keys page following the GTK wireframe, reimagined in Material:
// header (title + layer pills + compare), board card with live
// readout row, legend footer, selected-key inspector card.
// Talks only to ServiceClient; all state comes from daemon snapshots.
DFlickable {
    id: page

    required property var client
    property Item overlayParent: parent

    readonly property var snapshot: client.snapshot
    readonly property string currentLayer: snapshot?.current_layer ?? "base"
    readonly property var layout: snapshot?.layout ?? null
    readonly property var bindings: snapshot?.bindings?.[currentLayer] ?? ({})
    readonly property bool editable: (snapshot?.keyboard_ready ?? false) && !(snapshot?.active_layout_locked ?? true)
    readonly property bool compareMode: compareToggle.checked

    property int selectedMatrixIndex: -1
    property string pickerLayer: "base"
    property int pickerFilterIndex: 0

    // Every assignable picker entry: standard keycodes (plain VK
    // codes), media/hardware functions (Fn layer only, typed), and
    // macro bindings (1-based slot, type by loop mode).
    readonly property var pickerEntries: {
        const entries = [...(snapshot?.keycodes ?? [])];
        if (page.pickerLayer === "fn") {
            for (const fn of snapshot?.media_functions ?? [])
                entries.push({ "code": fn.code, "label": fn.label, "group": "Media", "type": 0x04 });
            for (const fn of snapshot?.hardware_functions ?? [])
                entries.push({ "code": fn.code, "label": fn.label, "group": "Hardware", "type": 0x08 });
        }
        const macroTypes = { "hold": 0xF0, "repeat": 0xF1, "once": 0xF3 };
        (snapshot?.macros ?? []).forEach((macro, i) => {
            entries.push({
                "code": i + 1,
                "label": macro.name,
                "group": "Macros",
                "type": macroTypes[macro.loop_mode] ?? 0xF3,
                "flags": macro.loop_mode === "once" ? macro.loop_count : 0
            });
        });
        return entries;
    }

    readonly property var pickerFilterModel: {
        const counts = {};
        const order = [];
        for (const entry of page.pickerEntries) {
            if (!(entry.group in counts)) {
                counts[entry.group] = 0;
                order.push(entry.group);
            }
            counts[entry.group]++;
        }
        return [{ "label": "All", "count": page.pickerEntries.length }, ...order.map(group => ({ "label": group, "count": counts[group] }))];
    }

    // Filtered keycodes grouped by type, for headed picker sections.
    readonly property var pickerSections: {
        const all = page.pickerEntries;
        const filter = page.pickerFilterModel[page.pickerFilterIndex]?.label ?? "All";
        const query = (pickerSearch.text ?? "").trim().toLowerCase();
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
    property string lastKeyName: "—"
    property int keyPressCount: 0
    property var keyHistory: []

    readonly property string historyText: keyHistory.slice().reverse().join("  ·  ")

    function bindingFor(matrixIndex) {
        return bindings[String(matrixIndex)] ?? null;
    }

    function layerBinding(matrixIndex, layer) {
        return snapshot?.bindings?.[layer]?.[String(matrixIndex)] ?? null;
    }

    // Uniform cap height: median row pitch * 0.84 (mirrors the GTK
    // KeyboardBoard, whose virtual coords leave wide inter-key gaps).
    readonly property real uniformCapHeight: {
        if (!layout)
            return 36;
        const rowTops = {};
        for (const key of layout.keys)
            rowTops[key.row] = Math.min(rowTops[key.row] ?? Infinity, key.y);
        const tops = Object.values(rowTops).sort((a, b) => a - b);
        const pitches = [];
        for (let i = 1; i < tops.length; i++)
            if (tops[i] > tops[i - 1])
                pitches.push(tops[i] - tops[i - 1]);
        pitches.sort((a, b) => a - b);
        return pitches.length ? pitches[Math.floor(pitches.length / 2)] * 0.84 : 36;
    }

    // Row bands (midpoints between rows), for cell-accurate hit areas.
    readonly property var rowBands: {
        const bands = {};
        if (!layout)
            return bands;
        const rows = {};
        for (const key of layout.keys) {
            const row = rows[key.row] ?? { "top": key.y, "bottom": key.y + key.height };
            row.top = Math.min(row.top, key.y);
            row.bottom = Math.max(row.bottom, key.y + key.height);
            rows[key.row] = row;
        }
        const order = Object.keys(rows).sort((a, b) => rows[a].top - rows[b].top);
        order.forEach((rowKey, idx) => {
            const top = idx === 0 ? 0 : (rows[order[idx - 1]].bottom + rows[rowKey].top) / 2;
            const bottom = idx === order.length - 1 ? layout.virtual_height : (rows[rowKey].bottom + rows[order[idx + 1]].top) / 2;
            bands[rowKey] = { "top": top, "height": bottom - top };
        });
        return bands;
    }

    // Cap rect filling the midpoint cell between neighbouring keys,
    // minus a uniform gap — ported from KeyboardBoard._compute_cap_rects.
    function capGeometry(key) {
        const ordered = layout.keys.filter(k => k.row === key.row).sort((a, b) => a.x - b.x);
        const index = ordered.findIndex(k => k.matrix_index === key.matrix_index);
        const cellLeft = index === 0 ? 0 : (ordered[index - 1].x + ordered[index - 1].width + key.x) / 2;
        const cellRight = index === ordered.length - 1 ? layout.virtual_width : (key.x + key.width + ordered[index + 1].x) / 2;
        const cellWidth = cellRight - cellLeft;
        const capWidth = Math.max(10, cellWidth - 7);
        const band = rowBands[key.row] ?? { "top": 0, "height": layout.virtual_height };
        return {
            "cellLeft": cellLeft,
            "cellWidth": cellWidth,
            "cellTop": band.top,
            "cellHeight": band.height,
            "x": cellLeft + (cellWidth - capWidth) / 2,
            "y": key.y + (key.height - uniformCapHeight) / 2,
            "width": capWidth,
            "height": uniformCapHeight
        };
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

    function otherLayer() {
        return page.currentLayer === "fn" ? "base" : "fn";
    }

    function inspectorInfoText() {
        if (page.selectedMatrixIndex < 0)
            return "Click a key on the board to edit its assignment.";
        const current = page.bindingFor(page.selectedMatrixIndex);
        if (current?.disabled)
            return "This key is disabled on the current layer. Click its assignment box to assign a function again.";
        let modifiedAny = false;
        for (const layer of page.snapshot?.available_layers ?? [])
            if (!page.layerBinding(page.selectedMatrixIndex, layer)?.is_default)
                modifiedAny = true;
        if (modifiedAny)
            return "This key has been remapped. The undo icon restores that layer's factory function.";
        return "This key uses its factory assignment on both layers. Click an assignment box to remap it.";
    }

    function openPicker(layer) {
        if (page.selectedMatrixIndex < 0)
            return;
        page.pickerLayer = layer;
        page.pickerFilterIndex = 0;
        pickerSearch.text = "";
        pickerDialog.opened = true;
    }

    function assignEntry(entry) {
        const fn = entry.type !== undefined ? { "type": entry.type, "code": entry.code, "flags": entry.flags ?? 0 } : entry.code;
        client.request("assign_key", {
            "matrix_index": page.selectedMatrixIndex,
            "function": fn,
            "layer": page.pickerLayer
        });
        pickerDialog.opened = false;
    }

    Connections {
        target: page.client
        function onPhysicalKey(keyName, keyValue, keyCode) {
            if (keyValue !== 1)
                return;
            page.keyPressCount++;
            page.lastKeyName = keyName;
            if (!page.keyHistory.length || page.keyHistory[0] !== keyName) {
                page.keyHistory = [keyName, ...page.keyHistory].slice(0, 6);
            }
        }
    }

    contentHeight: contentColumn.height + Style.spacingXL
    clip: true

    Column {
        id: contentColumn

        x: Style.spacingL
        y: Style.spacingL
        width: parent.width - Style.spacingL * 2
        spacing: Style.spacingM

        // Header row: title/hint left, layer switch + compare right.
        Item {
            width: parent.width
            height: Math.max(48, headerTextColumn.implicitHeight)

            Column {
                id: headerTextColumn

                anchors.verticalCenter: parent.verticalCenter
                spacing: Style.spacingXXS

                StyledText {
                    text: "Keys"
                    font.pixelSize: Style.fontSizeXLarge
                    font.weight: Style.fontWeightMedium
                    color: Style.surfaceText
                }

                StyledText {
                    text: "Click a key to edit its assignment, or choose a layer to view."
                    color: Style.surfaceVariantText
                    font.pixelSize: Style.fontSizeSmall
                }
            }

            Row {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: Style.spacingM

                Rectangle {
                    radius: Style.cornerRadiusFull
                    color: Style.surfaceContainer
                    border.color: Style.outlineVariant
                    border.width: 1
                    implicitWidth: layerRow.implicitWidth + 6
                    implicitHeight: 36

                    Row {
                        id: layerRow

                        anchors.centerIn: parent
                        spacing: 3

                        DButton {
                            text: "Base"
                            buttonHeight: 30
                            variant: page.currentLayer === "base" ? "filled" : "text"
                            enabled: page.snapshot !== null && (page.snapshot.available_layers ?? []).length > 1
                            onClicked: page.client.request("set_layer", { "layer": "base" })
                        }

                        DButton {
                            text: "Fn"
                            buttonHeight: 30
                            variant: page.currentLayer === "fn" ? "filled" : "text"
                            enabled: page.snapshot !== null && (page.snapshot.available_layers ?? []).length > 1
                            onClicked: page.client.request("set_layer", { "layer": "fn" })
                        }
                    }
                }

                Item {
                    width: compareToggle.implicitWidth
                    height: 48

                    DToggle {
                        id: compareToggle

                        anchors.centerIn: parent
                        text: "Compare layers"
                        enabled: (page.snapshot?.available_layers ?? []).length > 1
                    }
                }
            }
        }

        // Board card with the live readout row at its foot.
        StyledRect {
            width: parent.width
            height: Style.spacingL + board.height + Style.spacingM * 2 + readoutRow.height + Style.spacingM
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

                    Item {
                        id: keyCell

                        required property var modelData

                        readonly property var cap: page.capGeometry(modelData)
                        readonly property var binding: page.bindingFor(modelData.matrix_index)
                        readonly property var otherBinding: page.layerBinding(modelData.matrix_index, page.otherLayer())
                        readonly property bool isSelected: page.selectedMatrixIndex === modelData.matrix_index

                        x: cap.cellLeft * board.keyScale
                        y: cap.cellTop * board.keyScale
                        width: cap.cellWidth * board.keyScale
                        height: cap.cellHeight * board.keyScale

                        Rectangle {
                            x: (keyCell.cap.x - keyCell.cap.cellLeft) * board.keyScale
                            y: (keyCell.cap.y - keyCell.cap.cellTop) * board.keyScale
                            width: keyCell.cap.width * board.keyScale
                            height: keyCell.cap.height * board.keyScale
                            radius: Math.min(10, height * 0.18)
                            color: !keyCell.binding ? Style.surfaceContainer : (keyCell.binding.disabled ? Style.errorContainer : (keyCell.binding.is_default ? Style.surfaceContainer : Style.primaryContainer))
                            border.width: keyCell.isSelected ? 3 : 1
                            border.color: keyCell.isSelected ? Style.primary : Style.outlineVariant

                            StyledText {
                                anchors.centerIn: parent
                                width: parent.width - 4
                                horizontalAlignment: Text.AlignHCenter
                                elide: Text.ElideRight
                                text: !keyCell.binding ? keyCell.modelData.short_label : (keyCell.binding.disabled ? "Off" : (keyCell.binding.short_label || keyCell.modelData.short_label))
                                color: !keyCell.binding ? Style.surfaceText : (keyCell.binding.disabled ? Style.onErrorContainer : (keyCell.binding.is_default ? Style.surfaceText : Style.onPrimaryContainer))
                                font.pixelSize: Math.max(7, Math.min(15, parent.height * 0.34))
                            }

                            StyledText {
                                anchors.horizontalCenter: parent.horizontalCenter
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: 2
                                visible: page.compareMode && keyCell.otherBinding && !keyCell.otherBinding.disabled && parent.height > 34
                                text: keyCell.otherBinding?.short_label ?? ""
                                color: keyCell.binding?.disabled ? Style.onErrorContainer : Style.surfaceVariantText
                                font.pixelSize: 8
                            }
                        }

                        MouseArea {
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: page.selectedMatrixIndex = keyCell.modelData.matrix_index
                        }
                    }
                }
            }

            Rectangle {
                anchors.left: parent.left
                anchors.leftMargin: Style.spacingL
                anchors.right: parent.right
                anchors.rightMargin: Style.spacingL
                anchors.top: board.bottom
                anchors.topMargin: Style.spacingM
                height: 1
                color: Style.outlineVariant
            }

            Item {
                id: readoutRow

                anchors.left: parent.left
                anchors.leftMargin: Style.spacingL
                anchors.right: parent.right
                anchors.rightMargin: Style.spacingL
                anchors.top: board.bottom
                anchors.topMargin: Style.spacingM * 2
                height: 28

                DIcon {
                    id: readoutIcon

                    anchors.verticalCenter: parent.verticalCenter
                    name: "keyboard"
                    size: Style.iconSizeMedium
                    color: Style.primary
                }

                StyledText {
                    id: lastKeypressLabel

                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: readoutIcon.right
                    anchors.leftMargin: Style.spacingS
                    text: "Last keypress:"
                    color: Style.surfaceVariantText
                    font.pixelSize: Style.fontSizeSmall
                }

                StyledText {
                    id: lastKeyValueLabel

                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: lastKeypressLabel.right
                    anchors.leftMargin: Style.spacingS
                    text: page.lastKeyName
                    color: Style.surfaceText
                    font.pixelSize: Style.fontSizeLarge
                    font.weight: Style.fontWeightMedium
                }

                StyledText {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.left: lastKeyValueLabel.right
                    anchors.leftMargin: Style.spacingM
                    anchors.right: hintLabel.left
                    anchors.rightMargin: Style.spacingM
                    text: page.historyText
                    elide: Text.ElideRight
                    color: Style.surfaceVariantText
                    font.pixelSize: Style.fontSizeSmall
                }

                StyledText {
                    id: hintLabel

                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: parent.right
                    text: page.keyPressCount > 0 ? `${page.keyPressCount} press(es) received · Fn is resolved by the keyboard itself (Fn+1 arrives as F1).` : "Press a key (try Fn+1) — Fn is resolved by the keyboard itself."
                    color: Style.surfaceVariantText
                    font.pixelSize: Style.fontSizeSmall
                }
            }
        }

        // Legend footer, with breathing room above and below.
        Item {
            width: parent.width
            height: legendRow.implicitHeight + Style.spacingM * 2

            Row {
                id: legendRow

                anchors.centerIn: parent
                spacing: Style.spacingL

            Row {
                spacing: Style.spacingXS

                Rectangle {
                    width: 12
                    height: 12
                    radius: 4
                    color: Style.surfaceContainer
                    border.color: Style.outlineVariant
                    border.width: 1
                }

                StyledText {
                    text: "Factory"
                    color: Style.surfaceVariantText
                    font.pixelSize: Style.fontSizeSmall
                }
            }

            Row {
                spacing: Style.spacingXS

                Rectangle {
                    width: 12
                    height: 12
                    radius: 4
                    color: Style.primaryContainer
                }

                StyledText {
                    text: "Remapped"
                    color: Style.surfaceVariantText
                    font.pixelSize: Style.fontSizeSmall
                }
            }

            Row {
                spacing: Style.spacingXS

                Rectangle {
                    width: 12
                    height: 12
                    radius: 4
                    color: Style.errorContainer
                }

                StyledText {
                    text: "Disabled"
                    color: Style.surfaceVariantText
                    font.pixelSize: Style.fontSizeSmall
                }
            }
            }
        }

        // Selected-key inspector card (GTK wireframe).
        StyledRect {
            width: parent.width
            height: inspectorColumn.implicitHeight + Style.spacingM * 2
            radius: Style.cornerRadiusL
            color: Style.cardSurface
            border.color: Style.outlineVariant
            border.width: 1

            Column {
                id: inspectorColumn

                anchors.fill: parent
                anchors.margins: Style.spacingM
                spacing: Style.spacingM

                Row {
                    spacing: Style.spacingS

                    StyledText {
                        text: page.selectedMatrixIndex >= 0 && page.selectedKeyDefinition() ? `Selected key: ${page.selectedKeyDefinition().label}` : "No key selected"
                        color: Style.surfaceText
                        font.pixelSize: Style.fontSizeLarge
                        font.weight: Style.fontWeightMedium
                    }

                    Rectangle {
                        visible: page.selectedMatrixIndex >= 0 && !!page.bindingFor(page.selectedMatrixIndex) && (!page.bindingFor(page.selectedMatrixIndex).is_default || (page.snapshot?.available_layers ?? []).some(layer => !page.layerBinding(page.selectedMatrixIndex, layer)?.is_default))
                        width: badgeLabel.implicitWidth + Style.spacingM * 2
                        height: 24
                        radius: Style.cornerRadiusFull
                        color: page.bindingFor(page.selectedMatrixIndex)?.disabled ? Style.errorContainer : Style.primaryContainer

                        StyledText {
                            id: badgeLabel

                            anchors.centerIn: parent
                            text: page.bindingFor(page.selectedMatrixIndex)?.disabled ? "Disabled" : "Remapped"
                            color: parent.color === Style.errorContainer ? Style.onErrorContainer : Style.onPrimaryContainer
                            font.pixelSize: Style.fontSizeSmall
                            font.weight: Style.fontWeightMedium
                        }
                    }
                }

                Row {
                    width: parent.width
                    spacing: Style.spacingL

                    // Base assignment column.
                    Column {
                        id: baseAssignmentColumn

                        width: Math.min(248, Math.max(120, (inspectorColumn.width - 200 - Style.spacingL * 3) / ((page.snapshot?.available_layers ?? []).length > 1 ? 2 : 1)))
                        spacing: Style.spacingXS

                        Row {
                            width: parent.width
                            spacing: Style.spacingXS

                            StyledText {
                                width: parent.width - resetBaseButton.width - disableBaseButton.width - Style.spacingXS * 2
                                text: "Base assignment"
                                elide: Text.ElideRight
                                color: Style.surfaceVariantText
                                font.pixelSize: Style.fontSizeSmall
                            }

                            DActionButton {
                                id: resetBaseButton

                                iconName: "undo"
                                tooltipText: "Restore factory function for this layer"
                                enabled: page.editable && page.selectedMatrixIndex >= 0
                                onClicked: page.client.request("reset_key", { "matrix_index": page.selectedMatrixIndex, "layer": "base" })
                            }

                            DActionButton {
                                id: disableBaseButton

                                iconName: "block"
                                tooltipText: "Disable this key on this layer"
                                enabled: page.editable && page.selectedMatrixIndex >= 0
                                onClicked: page.client.request("disable_key", { "matrix_index": page.selectedMatrixIndex, "layer": "base" })
                            }
                        }

                        Rectangle {
                            width: parent.width
                            height: 52
                            radius: Style.cornerRadiusM
                            color: Style.surfaceContainer
                            border.color: Style.outlineVariant
                            border.width: 1
                            opacity: page.editable && page.selectedMatrixIndex >= 0 ? 1 : 0.55

                            Item {
                                anchors.fill: parent
                                anchors.margins: Style.spacingS

                                Rectangle {
                                    id: baseKeycap

                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 44
                                    height: 34
                                    radius: Style.cornerRadiusS
                                    color: Style.surfaceContainerHighest
                                    border.color: Style.outline
                                    border.width: 1

                                    StyledText {
                                        anchors.centerIn: parent
                                        width: parent.width - 6
                                        horizontalAlignment: Text.AlignHCenter
                                        elide: Text.ElideRight
                                        text: page.selectedMatrixIndex >= 0 ? (page.layerBinding(page.selectedMatrixIndex, "base")?.disabled ? "Off" : (page.layerBinding(page.selectedMatrixIndex, "base")?.short_label ?? "—")) : "—"
                                        color: Style.surfaceText
                                        font.pixelSize: Style.fontSizeSmall
                                        font.weight: Style.fontWeightMedium
                                    }
                                }

                                StyledText {
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.left: baseKeycap.right
                                    anchors.leftMargin: Style.spacingM
                                    anchors.right: parent.right
                                    text: page.selectedMatrixIndex >= 0 ? (page.layerBinding(page.selectedMatrixIndex, "base")?.label ?? "—") : "—"
                                    elide: Text.ElideRight
                                    color: Style.surfaceText
                                    font.pixelSize: Style.fontSizeMedium
                                }
                            }

                            MouseArea {
                                anchors.fill: parent
                                enabled: page.editable && page.selectedMatrixIndex >= 0
                                cursorShape: Qt.PointingHandCursor
                                onClicked: page.openPicker("base")
                            }
                        }
                    }

                    // Fn assignment column.
                    Column {
                        id: fnAssignmentColumn

                        visible: (page.snapshot?.available_layers ?? []).length > 1
                        width: Math.min(248, Math.max(120, (inspectorColumn.width - 200 - Style.spacingL * 3) / 2))
                        spacing: Style.spacingXS

                        Row {
                            width: parent.width
                            spacing: Style.spacingXS

                            StyledText {
                                width: parent.width - resetFnButton.width - disableFnButton.width - Style.spacingXS * 2
                                text: "Fn assignment"
                                elide: Text.ElideRight
                                color: Style.surfaceVariantText
                                font.pixelSize: Style.fontSizeSmall
                            }

                            DActionButton {
                                id: resetFnButton

                                iconName: "undo"
                                tooltipText: "Restore factory function for this layer"
                                enabled: page.editable && page.selectedMatrixIndex >= 0
                                onClicked: page.client.request("reset_key", { "matrix_index": page.selectedMatrixIndex, "layer": "fn" })
                            }

                            DActionButton {
                                id: disableFnButton

                                iconName: "block"
                                tooltipText: "Disable this key on this layer"
                                enabled: page.editable && page.selectedMatrixIndex >= 0
                                onClicked: page.client.request("disable_key", { "matrix_index": page.selectedMatrixIndex, "layer": "fn" })
                            }
                        }

                        Rectangle {
                            width: parent.width
                            height: 52
                            radius: Style.cornerRadiusM
                            color: Style.surfaceContainer
                            border.color: Style.outlineVariant
                            border.width: 1
                            opacity: page.editable && page.selectedMatrixIndex >= 0 ? 1 : 0.55

                            Item {
                                anchors.fill: parent
                                anchors.margins: Style.spacingS

                                Rectangle {
                                    id: fnKeycap

                                    anchors.verticalCenter: parent.verticalCenter
                                    width: 44
                                    height: 34
                                    radius: Style.cornerRadiusS
                                    color: Style.surfaceContainerHighest
                                    border.color: Style.outline
                                    border.width: 1

                                    StyledText {
                                        anchors.centerIn: parent
                                        width: parent.width - 6
                                        horizontalAlignment: Text.AlignHCenter
                                        elide: Text.ElideRight
                                        text: page.selectedMatrixIndex >= 0 ? (page.layerBinding(page.selectedMatrixIndex, "fn")?.disabled ? "Off" : (page.layerBinding(page.selectedMatrixIndex, "fn")?.short_label ?? "—")) : "—"
                                        color: Style.surfaceText
                                        font.pixelSize: Style.fontSizeSmall
                                        font.weight: Style.fontWeightMedium
                                    }
                                }

                                StyledText {
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.left: fnKeycap.right
                                    anchors.leftMargin: Style.spacingM
                                    anchors.right: parent.right
                                    text: page.selectedMatrixIndex >= 0 ? (page.layerBinding(page.selectedMatrixIndex, "fn")?.label ?? "—") : "—"
                                    elide: Text.ElideRight
                                    color: Style.surfaceText
                                    font.pixelSize: Style.fontSizeMedium
                                }
                            }

                            MouseArea {
                                anchors.fill: parent
                                enabled: page.editable && page.selectedMatrixIndex >= 0
                                cursorShape: Qt.PointingHandCursor
                                onClicked: page.openPicker("fn")
                            }
                        }
                    }

                    Rectangle {
                        visible: (page.snapshot?.available_layers ?? []).length > 1
                        width: 1
                        height: 76
                        color: Style.outlineVariant
                    }

                    Row {
                        width: inspectorColumn.width - baseAssignmentColumn.width - (fnAssignmentColumn.visible ? fnAssignmentColumn.width + Style.spacingL : 0) - Style.spacingL * 2 - 1
                        spacing: Style.spacingS

                        DIcon {
                            name: "info"
                            size: Style.iconSizeMedium
                            color: Style.primary
                        }

                        StyledText {
                            width: parent.width - Style.iconSizeMedium - Style.spacingS
                            text: page.inspectorInfoText()
                            wrapMode: Text.WordWrap
                            color: Style.surfaceVariantText
                            font.pixelSize: Style.fontSizeSmall
                        }
                    }
                }
            }
        }
    }

    // Assignment picker as a centered dialog (the Dux pattern).
    DDialog {
        id: pickerDialog

        anchors.fill: parent
        embedded: false
        opened: false
        maximumWidth: 640
        maximumHeight: 620
        title: `Assign ${page.pickerLayer === "fn" ? "Fn" : "Base"} key`
        onRejected: opened = false

        Column {
            width: parent.width
            spacing: Style.spacingS

            DSearchField {
                id: pickerSearch

                width: parent.width
                placeholderText: "Search keys"
            }

            DFilterChips {
                width: parent.width
                model: page.pickerFilterModel
                currentIndex: page.pickerFilterIndex
                onSelectionChanged: index => page.pickerFilterIndex = index
            }

            Column {
                width: parent.width
                spacing: Style.spacingL

                Repeater {
                    model: page.pickerSections

                    Column {
                        id: pickerSection

                        required property var modelData

                        width: parent.width
                        spacing: Style.spacingS

                        StyledText {
                            text: pickerSection.modelData.group
                            color: Style.primary
                            font.pixelSize: Style.fontSizeMedium
                            font.weight: Style.fontWeightMedium
                        }

                        Flow {
                            width: parent.width
                            spacing: Style.spacingS

                            Repeater {
                                model: pickerSection.modelData.entries

                                Rectangle {
                                    required property var modelData

                                    // Six tiles across, sized to fill the section width.
                                    width: Math.max(64, Math.floor((parent.width - 5 * Style.spacingS) / 6))
                                    height: 32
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
                                        onClicked: page.assignEntry(parent.modelData)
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
                onClicked: pickerDialog.rejected()
            }
        ]
    }
    }
