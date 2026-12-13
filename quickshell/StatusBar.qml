import QtQuick
import qs.DCommon.Common
import qs.DCommon.Widgets

// Bottom status bar (GTK wireframe): status icon + line, then the
// remaps summary button opening the assignments sheet.
Rectangle {
    id: bar

    required property var client
    property Item overlayParent: parent

    readonly property var snapshot: client.snapshot

    readonly property string remapSummary: {
        const modified = snapshot?.modified;
        if (!modified)
            return "0 remaps";
        let parts = [`${modified.count} ${modified.count === 1 ? "remap" : "remaps"}`];
        if ((snapshot.available_layers ?? []).includes("fn"))
            parts.push(`${modified.by_layer?.fn ?? 0} on Fn`);
        let disabledCount = 0;
        for (const layer of Object.keys(modified.overrides ?? {}))
            for (const entry of modified.overrides[layer])
                if (!entry.function)
                    disabledCount++;
        if (disabledCount > 0)
            parts.push(`${disabledCount} disabled`);
        return parts.join(" · ");
    }

    readonly property var overrideRows: {
        let rows = [];
        const layoutKeys = snapshot?.layout?.keys ?? [];
        const labelFor = idx => {
            for (const key of layoutKeys) {
                if (key.matrix_index === idx)
                    return key.label;
            }
            return `Key ${idx}`;
        };
        for (const layer of ["base", "fn"]) {
            for (const entry of snapshot?.modified?.overrides?.[layer] ?? [])
                rows.push({ "layer": layer, "matrix_index": entry.matrix_index, "label": entry.label, "physical_label": labelFor(entry.matrix_index) });
        }
        return rows;
    }

    height: 40
    color: Style.surfaceContainerLowest

    Rectangle {
        x: 0
        y: 0
        width: parent.width
        height: 1
        color: Style.outlineVariant
    }

    Item {
        anchors.fill: parent

        DIcon {
            id: statusIcon

            anchors.verticalCenter: parent.verticalCenter
            anchors.left: parent.left
            anchors.leftMargin: Style.spacingL
            name: bar.snapshot?.status_kind === "error" ? "error" : (bar.snapshot?.status_kind === "warning" ? "warning" : (bar.snapshot?.status_kind === "success" ? "check_circle" : "info"))
            size: Style.iconSizeMedium
            color: Style.primary
        }

        StyledText {
            anchors.verticalCenter: parent.verticalCenter
            anchors.left: statusIcon.right
            anchors.leftMargin: Style.spacingM
            anchors.right: remapsButton.left
            anchors.rightMargin: Style.spacingM
            text: bar.snapshot?.status_line ?? "Connecting…"
            elide: Text.ElideRight
            color: Style.surfaceText
            font.pixelSize: Style.fontSizeSmall
        }

        DButton {
            id: remapsButton

            anchors.verticalCenter: parent.verticalCenter
            anchors.right: parent.right
            anchors.rightMargin: Style.spacingL
            variant: "text"
            text: bar.remapSummary
            enabled: (bar.snapshot?.modified?.count ?? 0) > 0
            onClicked: assignmentsSheet.opened = true
        }
    }

    DBottomSheet {
        id: assignmentsSheet

        parent: bar.overlayParent
        title: "Current assignments"
        onDismissRequested: opened = false

        Column {
            width: parent.width
            spacing: Style.spacingS

            StyledText {
                width: parent.width
                text: "Every key that differs from the factory layout, by layer."
                wrapMode: Text.WordWrap
                color: Style.surfaceVariantText
                font.pixelSize: Style.fontSizeSmall
            }

            DFlickable {
                width: parent.width
                height: Math.min(280, assignmentsColumn.implicitHeight)
                contentHeight: assignmentsColumn.height
                clip: true

                Column {
                    id: assignmentsColumn

                    width: parent.width
                    spacing: Style.spacingXXS

                    Repeater {
                        model: bar.overrideRows

                        Rectangle {
                            required property var modelData

                            width: parent.width
                            height: 44
                            radius: Style.cornerRadiusM
                            color: Style.surfaceContainer

                            StyledText {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.left: parent.left
                                anchors.leftMargin: Style.spacingM
                                text: `${parent.modelData.physical_label}  →  ${parent.modelData.label}`
                                color: Style.surfaceText
                                font.pixelSize: Style.fontSizeMedium
                            }

                            StyledText {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.right: resetButton.left
                                anchors.rightMargin: Style.spacingS
                                text: parent.modelData.layer === "fn" ? "Fn" : "Base"
                                color: Style.surfaceVariantText
                                font.pixelSize: Style.fontSizeSmall
                            }

                            DActionButton {
                                id: resetButton

                                anchors.verticalCenter: parent.verticalCenter
                                anchors.right: parent.right
                                anchors.rightMargin: Style.spacingS
                                iconName: "undo"
                                tooltipText: "Reset this key to its factory function"
                                onClicked: bar.client.request("reset_key", { "matrix_index": parent.modelData.matrix_index, "layer": parent.modelData.layer })
                            }
                        }
                    }
                }
            }

            DButton {
                variant: "tonal"
                text: "Reset all remaps"
                enabled: (bar.snapshot?.modified?.count ?? 0) > 0
                onClicked: {
                    bar.client.request("reset_all_remaps", {});
                    assignmentsSheet.opened = false;
                }
            }
        }
    }
}
