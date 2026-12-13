import QtQuick
import qs.DCommon.Common
import qs.DCommon.Settings
import qs.DCommon.Widgets

// Lighting page following the GTK wireframe, reimagined in Material:
// preview board (paintable in Custom mode), summary, paint row,
// settings card (enabled/effect/colour/brightness/speed/direction),
// reset actions. All state arrives via daemon snapshots; controls
// are re-synced imperatively on every snapshot (bindings would be
// broken by user interaction).
Item {
    id: page

    required property var client
    property Item overlayParent: parent

    readonly property var snapshot: client.snapshot
    readonly property var lighting: snapshot?.lighting ?? null
    readonly property var layout: snapshot?.layout ?? null
    readonly property var effectEntry: (snapshot?.lighting_effects ?? []).find(e => e.mode === (lighting?.effect ?? 4)) ?? null
    readonly property bool active: (lighting?.enabled ?? false) && (lighting?.effect ?? 1) !== 1
    readonly property bool customEffect: lighting?.effect === 21

    property bool paintMode: false
    property bool eraser: false
    property int pendingKeyIndex: -1

    readonly property var pendingKeyColor: lighting?.key_colors?.[String(pendingKeyIndex)] ?? null
    readonly property string pendingKeyLabel: {
        const key = (layout?.keys ?? []).find(k => k.matrix_index === pendingKeyIndex);
        return key ? key.label : `Key ${pendingKeyIndex}`;
    }
    property int selectedPaletteIndex: -1

    readonly property var uniformCapHeight: {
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
        const order = Object.keys(rows).sort((a, b) => a - b);
        order.forEach((rowKey, idx) => {
            const top = idx === 0 ? 0 : (rows[order[idx - 1]].bottom + rows[rowKey].top) / 2;
            const bottom = idx === order.length - 1 ? layout.virtual_height : (rows[rowKey].bottom + rows[order[idx + 1]].top) / 2;
            bands[rowKey] = { "top": top, "height": bottom - top };
        });
        return bands;
    }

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

    function rgbToColor(rgb) {
        return Qt.rgba(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, 1);
    }

    function previewColor(matrixIndex) {
        if (!page.lighting || !page.lighting.enabled || page.lighting.effect === 1)
            return Style.surfaceContainer;
        const brightness = page.lighting.brightness / 10;
        if (page.customEffect) {
            const painted = page.lighting.key_colors[String(matrixIndex)];
            return painted ? page.rgbToColor(painted) : Style.surfaceContainer;
        }
        if (page.lighting.colorful) {
            const hue = ((matrixIndex * 37) % 360) / 360;
            return Qt.hsva(hue, 0.85, 0.25 + 0.75 * brightness);
        }
        const color = page.lighting.color;
        const scale = 0.15 + 0.85 * brightness;
        return Qt.rgba(color[0] / 255 * scale, color[1] / 255 * scale, color[2] / 255 * scale, 1);
    }

    function textColorOn(color) {
        const luminance = 0.299 * color.r + 0.587 * color.g + 0.114 * color.b;
        return luminance > 0.6 ? "#000000" : "#FFFFFF";
    }

    function paletteIndexForColor(rgb) {
        const palette = snapshot?.lighting_palette ?? [];
        for (let i = 0; i < palette.length; i++) {
            const c = palette[i].color;
            if (c[0] === rgb[0] && c[1] === rgb[1] && c[2] === rgb[2])
                return i;
        }
        return -1;
    }

    function selectedPaletteColor() {
        const palette = snapshot?.lighting_palette ?? [];
        const entry = palette[page.selectedPaletteIndex];
        return entry ? entry.color : null;
    }

    function applyPaint(matrixIndex) {
        if (!page.customEffect || !page.paintMode)
            return;
        if (page.eraser) {
            page.client.request("remove_lighting_key_color", { "matrix_index": matrixIndex });
        } else {
            const color = page.selectedPaletteColor();
            if (color)
                page.client.request("set_lighting_key_color", { "matrix_index": matrixIndex, "color": color });
        }
    }

    function syncControls() {
        if (!page.lighting)
            return;
        enabledToggle.checked = page.lighting.enabled;
        effectDropdown.currentValue = page.effectEntry?.label ?? "";
        brightnessSlider.value = page.lighting.brightness;
        speedSlider.value = page.lighting.speed;
        directionDropdown.currentValue = page.lighting.direction === "reverse" ? "Reverse" : "Forward";
        // NOTE: selectedPaletteIndex is deliberately not re-derived
        // here — it is user paint state, seeded once on completion
        // and owned by swatch clicks. Re-deriving it from every
        // snapshot raced with clicks and clobbered the selection.
    }

    function initPaletteSelection() {
        if (!page.lighting)
            return;
        page.selectedPaletteIndex = page.lighting.colorful ? -1 : page.paletteIndexForColor(page.lighting.color);
    }

    Connections {
        target: page.client
        function onSnapshotChanged() {
            page.syncControls();
        }
    }

    Component.onCompleted: {
        syncControls();
        initPaletteSelection();
    }

    DFlickable {
        anchors.fill: parent
        clip: true
        contentHeight: contentColumn.height + Style.spacingXL

        Column {
            id: contentColumn

            x: (parent.width - width) / 2
            y: Style.spacingL
            width: Math.min(1040, parent.width - Style.spacingL * 2)
            spacing: Style.spacingM

            StyledText {
                text: "Lighting"
                font.pixelSize: Style.fontSizeXLarge
                font.weight: Style.fontWeightMedium
                color: Style.surfaceText
            }

            StyledText {
                width: parent.width
                text: "Choose an effect and colour — the preview shows this app's settings (the keyboard can't be read back). In Custom mode, paint keys on the board."
                wrapMode: Text.WordWrap
                color: Style.surfaceVariantText
                font.pixelSize: Style.fontSizeSmall
            }

            // Preview board.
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
                    height: page.layout ? width * page.layout.virtual_height / page.layout.virtual_width : 150

                    readonly property real keyScale: page.layout ? width / page.layout.virtual_width : 1

                    Repeater {
                        model: page.layout ? page.layout.keys : []

                        Item {
                            id: keyCell

                            required property var modelData

                            readonly property var cap: page.capGeometry(modelData)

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
                                color: page.previewColor(keyCell.modelData.matrix_index)
                                border.color: Style.outlineVariant
                                border.width: 1

                                StyledText {
                                    anchors.centerIn: parent
                                    width: parent.width - 4
                                    horizontalAlignment: Text.AlignHCenter
                                    elide: Text.ElideRight
                                    text: keyCell.modelData.short_label
                                    color: page.textColorOn(parent.color)
                                    font.pixelSize: Math.max(7, Math.min(15, parent.height * 0.34))
                                }
                            }

                            MouseArea {
                                anchors.fill: parent
                                enabled: page.customEffect
                                cursorShape: Qt.PointingHandCursor
                                onPressed: {
                                    if (page.paintMode)
                                        page.applyPaint(keyCell.modelData.matrix_index);
                                    else {
                                        page.pendingKeyIndex = keyCell.modelData.matrix_index;
                                        keyColorDialog.opened = true;
                                    }
                                }
                                onEntered: {
                                    if (pressed)
                                        page.applyPaint(keyCell.modelData.matrix_index);
                                }
                            }
                        }
                    }
                }
            }

            StyledText {
                width: parent.width
                text: page.lighting?.summary ?? ""
                elide: Text.ElideRight
                color: Style.surfaceVariantText
                font.pixelSize: Style.fontSizeSmall
            }

            // Paint row (Custom effect only, like GTK).
            Row {
                visible: page.customEffect
                spacing: Style.spacingS

                Item {
                    width: paintToggle.implicitWidth
                    height: 40

                    DToggle {
                        id: paintToggle

                        anchors.centerIn: parent
                        text: "Paint keys"
                        checked: page.paintMode
                        onToggled: checked => page.paintMode = checked
                    }
                }

                Item {
                    width: eraserToggle.implicitWidth
                    height: 40

                    DToggle {
                        id: eraserToggle

                        anchors.centerIn: parent
                        text: "Eraser"
                        checked: page.eraser
                        enabled: page.paintMode
                        onToggled: checked => page.eraser = checked
                    }
                }

                Item {
                    width: fillAllButton.implicitWidth
                    height: 40

                    DButton {
                        id: fillAllButton

                        anchors.centerIn: parent
                        variant: "tonal"
                        text: "Fill All"
                        enabled: page.selectedPaletteIndex >= 0
                        onClicked: page.client.request("fill_lighting_key_colors", { "color": page.selectedPaletteColor() })
                    }
                }

                Item {
                    width: paintHint.implicitWidth
                    height: 40

                    StyledText {
                        id: paintHint

                        anchors.centerIn: parent
                        text: "Pick a colour under Lighting settings, then click keys to paint them."
                        color: Style.surfaceVariantText
                        font.pixelSize: Style.fontSizeSmall
                    }
                }
            }

            SettingsCard {
                title: "Lighting settings"

                SettingsToggleRow {
                    id: enabledToggle

                    text: "Lighting enabled"
                    description: "Turn the keyboard backlight on or off"
                    iconName: "power_settings_new"
                    onToggled: checked => page.client.request("set_lighting_enabled", { "enabled": checked })
                }

                SettingsRow {
                    title: "Effect"
                    subtitle: page.effectEntry?.description ?? ""
                    iconName: "auto_awesome"
                    enabled: page.lighting?.enabled ?? false

                    DDropdown {
                        id: effectDropdown

                        width: 280
                        options: (page.snapshot?.lighting_effects ?? []).map(effect => effect.label)
                        onValueChanged: value => {
                            const effects = page.snapshot?.lighting_effects ?? [];
                            const entry = effects.find(e => e.label === value);
                            if (entry && entry.mode !== page.lighting?.effect)
                                page.client.request("set_lighting_effect", { "mode": entry.mode });
                        }
                    }
                }

                SettingsRow {
                    title: "Colour"
                    subtitle: "Pick one static colour, or Colorful for multi-colour"
                    iconName: "palette"
                    enabled: page.active && (page.effectEntry?.supports_color ?? false)

                    Row {
                        spacing: Style.spacingXS

                        Repeater {
                            model: page.snapshot?.lighting_palette ?? []

                            Rectangle {
                                required property var modelData
                                required property int index

                                width: 28
                                height: 28
                                radius: Style.cornerRadiusFull
                                color: page.rgbToColor(modelData.color)
                                border.color: page.selectedPaletteIndex === index ? Style.primary : Style.outlineVariant
                                border.width: page.selectedPaletteIndex === index ? 3 : 1

                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        page.selectedPaletteIndex = index;
                                        page.client.request("set_lighting_color", { "color": modelData.color });
                                    }
                                }
                            }
                        }

                        Rectangle {
                            width: 28
                            height: 28
                            radius: Style.cornerRadiusFull
                            clip: true
                            border.color: page.lighting?.colorful ? Style.primary : Style.outlineVariant
                            border.width: page.lighting?.colorful ? 3 : 1

                            Rectangle {
                                anchors.fill: parent
                                gradient: Gradient {
                                    orientation: Gradient.Horizontal
                                    GradientStop { position: 0.0; color: "#FF0000" }
                                    GradientStop { position: 0.2; color: "#FFFF00" }
                                    GradientStop { position: 0.4; color: "#00FF00" }
                                    GradientStop { position: 0.6; color: "#00FFFF" }
                                    GradientStop { position: 0.8; color: "#0000FF" }
                                    GradientStop { position: 1.0; color: "#FF00FF" }
                                }
                            }

                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    page.selectedPaletteIndex = -1;
                                    page.client.request("set_lighting_colorful", { "enabled": !(page.lighting?.colorful ?? false) });
                                }
                            }
                        }
                    }
                }

                SettingsRow {
                    title: "Brightness"
                    iconName: "brightness_high"
                    visible: page.active

                    Row {
                        spacing: Style.spacingS

                        DSlider {
                            id: brightnessSlider

                            width: 180
                            minimum: 0
                            maximum: 10
                            step: 1
                            showStops: true
                            value: page.lighting?.brightness ?? 9
                            onSliderValueChanged: value => page.client.request("set_lighting_brightness", { "brightness": Math.round(value) })
                        }

                        StyledText {
                            anchors.verticalCenter: parent.verticalCenter
                            text: `${page.lighting?.brightness ?? 9}/10`
                            color: Style.surfaceVariantText
                            font.pixelSize: Style.fontSizeSmall
                        }
                    }
                }

                SettingsRow {
                    title: "Effect speed"
                    iconName: "speed"
                    visible: page.active && (page.effectEntry?.supports_speed ?? false)

                    Row {
                        spacing: Style.spacingS

                        DSlider {
                            id: speedSlider

                            width: 180
                            minimum: 0
                            maximum: 10
                            step: 1
                            showStops: true
                            value: page.lighting?.speed ?? 4
                            onSliderValueChanged: value => page.client.request("set_lighting_speed", { "speed": Math.round(value) })
                        }

                        StyledText {
                            anchors.verticalCenter: parent.verticalCenter
                            text: `${page.lighting?.speed ?? 4}/10`
                            color: Style.surfaceVariantText
                            font.pixelSize: Style.fontSizeSmall
                        }
                    }
                }

                SettingsRow {
                    title: "Direction"
                    iconName: "swap_horiz"
                    visible: page.active && (page.effectEntry?.supports_direction ?? false)

                    DDropdown {
                        id: directionDropdown

                        width: 160
                        options: ["Forward", "Reverse"]
                        onValueChanged: value => {
                            const direction = value === "Reverse" ? "reverse" : "forward";
                            if (page.lighting && direction !== page.lighting.direction)
                                page.client.request("set_lighting_direction", { "direction": direction });
                        }
                    }
                }
            }

            Row {
                spacing: Style.spacingS

                DButton {
                    variant: "tonal"
                    text: "Restore Stock Lighting"
                    onClicked: page.client.request("reset_lighting", {})
                }

                DButton {
                    variant: "tonal"
                    text: `Clear Per-Key Colours${(page.lighting?.key_colors ? Object.keys(page.lighting.key_colors).length : 0) > 0 ? ` (${Object.keys(page.lighting.key_colors).length})` : ""}`
                    enabled: (page.lighting?.key_colors ? Object.keys(page.lighting.key_colors).length : 0) > 0
                    onClicked: page.client.request("clear_lighting_key_colors", {})
                }
            }
        }
    }

    // Per-key colour popup (GTK KeyColorDialog flow): click a key
    // with painting off, pick a colour for exactly that key.
    DDialog {
        id: keyColorDialog

        anchors.fill: parent
        embedded: false
        opened: false
        maximumWidth: 332
        title: `Colour for ${page.pendingKeyLabel}`
        supportingText: page.pendingKeyColor ? "This key has a custom colour. Pick a new one, or remove it." : "No per-key colour set. Pick one for this key."
        onRejected: opened = false

        Flow {
            width: parent.width
            spacing: Style.spacingS

            Repeater {
                model: page.snapshot?.lighting_palette ?? []

                Rectangle {
                    required property var modelData
                    required property int index

                    width: 36
                    height: 36
                    radius: Style.cornerRadiusFull
                    color: page.rgbToColor(modelData.color)
                    border.color: page.pendingKeyColor && page.paletteIndexForColor(page.pendingKeyColor) === index ? Style.primary : Style.outlineVariant
                    border.width: page.pendingKeyColor && page.paletteIndexForColor(page.pendingKeyColor) === index ? 3 : 1

                    MouseArea {
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            page.selectedPaletteIndex = index;
                            page.client.request("set_lighting_key_color", { "matrix_index": page.pendingKeyIndex, "color": modelData.color });
                            keyColorDialog.opened = false;
                        }
                    }
                }
            }
        }

        actions: [
            DButton {
                text: "Remove colour"
                variant: "tonal"
                danger: true
                visible: page.pendingKeyColor !== null
                onClicked: {
                    page.client.request("remove_lighting_key_color", { "matrix_index": page.pendingKeyIndex });
                    keyColorDialog.opened = false;
                }
            },
            DButton {
                text: "Close"
                variant: "text"
                onClicked: keyColorDialog.rejected()
            }
        ]
    }
}
