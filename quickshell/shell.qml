// GK65 Quickshell frontend (vertical slice: Keys page).
// Layout follows the GTK window's wireframe (profile sidebar,
// header with connection + Send + undo/redo + menu, banner,
// status bar), reimagined with Dux Material 3 components.
// Run via ./gk65 --quickshell or gk65-quickshell (spawns the service
// daemon); or `qs -p quickshell/shell.qml` against a running daemon.

import QtQuick
import Quickshell
import qs.DCommon.Common
import qs.DCommon.Widgets

ShellRoot {
    Component.onCompleted: Style.theme = Theme

    ServiceClient {
        id: serviceClient
    }

    FloatingWindow {
        id: mainWindow

        title: "GK65"
        visible: true
        // Quickshell instances outlive their windows by default;
        // as a standalone app, closing the window quits the app
        // (the launcher then stops the service daemon).
        onClosed: Qt.quit()
        implicitWidth: 1280
        implicitHeight: 840
        minimumSize: Qt.size(760, 540)
        color: Style.surface

        property bool menuOpen: false

        property string currentPage: "keys"

        readonly property var snapshot: serviceClient.snapshot
        readonly property bool keyboardReady: snapshot?.keyboard_ready ?? false
        readonly property bool profileLocked: snapshot?.active_layout_locked ?? false
        readonly property bool bannerVisible: snapshot !== null && (!keyboardReady || profileLocked)
        readonly property string bannerTitle: !keyboardReady ? (serviceClient.diagnostics?.permission_problem ? "Keyboard permissions not set up" : "Please plug in your keyboard") : "The default profile is read-only. Create a profile to customize the keyboard."
        readonly property string bannerButtonLabel: !keyboardReady ? (serviceClient.diagnostics?.permission_problem ? "How to fix" : "Reconnect") : "New Profile"

        function requestCreateProfile() {
            serviceClient.request("create_layout", { "name": "New Profile" });
        }

        function onBannerClicked() {
            if (!keyboardReady) {
                if (serviceClient.diagnostics?.permission_problem)
                    permissionDialog.opened = true;
                else
                    serviceClient.request("refresh_device_presence", {});
            } else if (profileLocked) {
                requestCreateProfile();
            }
        }

        Item {
            anchors.fill: parent

            // ---- Sidebar: profile selector + actions, then navigation.
            Rectangle {
                id: sidebar

                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: Style.sidebarWidth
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
                    spacing: Style.spacingS

                    DDropdown {
                        width: parent.width
                        options: (mainWindow.snapshot?.layouts ?? []).map(slot => slot.name)
                        currentValue: mainWindow.snapshot?.active_layout_name ?? ""
                        enabled: mainWindow.keyboardReady
                        onValueChanged: value => {
                            const layouts = mainWindow.snapshot?.layouts ?? [];
                            const index = layouts.findIndex(slot => slot.name === value);
                            if (index >= 0 && index !== mainWindow.snapshot.active_layout_index)
                                serviceClient.request("select_layout", { "index": index });
                        }
                    }

                    Row {
                        spacing: Style.spacingXS

                        DActionButton {
                            iconName: "add"
                            tooltipText: "Create a new profile"
                            enabled: mainWindow.keyboardReady
                            onClicked: profileTextDialog.openFor("new")
                        }

                        DActionButton {
                            iconName: "delete"
                            tooltipText: "Delete the current profile"
                            enabled: mainWindow.keyboardReady && (mainWindow.snapshot?.layouts ?? []).length > 1 && !mainWindow.profileLocked
                            onClicked: {
                                confirmDialog.mode = "delete";
                                confirmDialog.opened = true;
                            }
                        }

                        DActionButton {
                            iconName: "edit"
                            tooltipText: "Rename profile"
                            enabled: mainWindow.keyboardReady && !mainWindow.profileLocked
                            onClicked: profileTextDialog.openFor("rename")
                        }

                        DActionButton {
                            iconName: "content_copy"
                            tooltipText: "Duplicate profile"
                            enabled: mainWindow.keyboardReady && !mainWindow.profileLocked
                            onClicked: duplicateDialog.opened = true
                        }

                        DActionButton {
                            iconName: "restart_alt"
                            tooltipText: "Reset profile to factory assignments"
                            enabled: mainWindow.keyboardReady && !mainWindow.profileLocked
                            onClicked: {
                                confirmDialog.mode = "reset";
                                confirmDialog.opened = true;
                            }
                        }
                    }

                    Rectangle {
                        width: parent.width
                        height: 1
                        color: Style.outlineVariant
                    }

                    DNavListItem {
                        width: parent.width
                        title: "Keys"
                        subtitle: "Remap · Base & Fn layers"
                        iconName: "keyboard"
                        isSelected: mainWindow.currentPage === "keys"
                        onClicked: mainWindow.currentPage = "keys"
                    }

                    DNavListItem {
                        width: parent.width
                        title: "Macros"
                        subtitle: "Record & edit sequences"
                        iconName: "play_circle"
                        isSelected: mainWindow.currentPage === "macros"
                        onClicked: mainWindow.currentPage = "macros"
                    }

                    DNavListItem {
                        width: parent.width
                        title: "Lighting"
                        subtitle: "Effects, colours & painting"
                        iconName: "light_mode"
                        isSelected: mainWindow.currentPage === "lighting"
                        onClicked: mainWindow.currentPage = "lighting"
                    }

                    DNavListItem {
                        width: parent.width
                        title: "Settings"
                        subtitle: "Device, storage & diagnostics"
                        iconName: "settings"
                        isSelected: mainWindow.currentPage === "settings"
                        onClicked: mainWindow.currentPage = "settings"
                    }
                }
            }

            // ---- Main pane: header, banner, page, status bar.
            Column {
                anchors.left: sidebar.right
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                spacing: 0

                // Header bar (GTK wireframe): wordmark, connection
                // status, Send, undo/redo, menu.
                Rectangle {
                    width: parent.width
                    height: 56
                    color: Style.surfaceContainerLow

                    Item {
                        anchors.fill: parent

                        StyledText {
                            id: headerTitle

                            anchors.verticalCenter: parent.verticalCenter
                            anchors.left: parent.left
                            anchors.leftMargin: Style.spacingL
                            text: "GK65"
                            font.pixelSize: Style.fontSizeLarge
                            font.weight: Style.fontWeightMedium
                            color: Style.surfaceText
                        }

                        Rectangle {
                            id: connectionDot

                            anchors.verticalCenter: parent.verticalCenter
                            anchors.left: headerTitle.right
                            anchors.leftMargin: Style.spacingL
                            width: 10
                            height: 10
                            radius: Style.cornerRadiusFull
                            color: !mainWindow.snapshot ? Style.outline : (mainWindow.snapshot.is_mock ? Style.tertiary : (mainWindow.snapshot.connected ? Style.primary : Style.error))
                        }

                        StyledText {
                            anchors.verticalCenter: parent.verticalCenter
                            anchors.left: connectionDot.right
                            anchors.leftMargin: Style.spacingS
                            text: !mainWindow.snapshot ? "Connecting…" : (mainWindow.snapshot.is_mock ? "Simulated" : (mainWindow.snapshot.connected ? "Connected" : "Not connected"))
                            color: Style.surfaceVariantText
                            font.pixelSize: Style.fontSizeSmall
                        }

                        Row {
                            anchors.right: parent.right
                            anchors.rightMargin: Style.spacingS
                            anchors.verticalCenter: parent.verticalCenter
                            spacing: Style.spacingS

                            Item {
                                width: sendButton.implicitWidth
                                height: 48

                                DButton {
                                    id: sendButton

                                    anchors.centerIn: parent
                                    text: `Send Layout to Keyboard${mainWindow.snapshot?.pending ? " •" : ""}`
                                    iconName: "send"
                                    enabled: mainWindow.keyboardReady
                                    onClicked: serviceClient.request("apply", { "confirmed": false })
                                }
                            }

                            Item {
                                width: undoButton.implicitWidth
                                height: 48

                                DActionButton {
                                    id: undoButton

                                    anchors.centerIn: parent
                                    iconName: "undo"
                                    tooltipText: "Undo (Ctrl+Z)"
                                    enabled: (mainWindow.snapshot?.keyboard_ready ?? false) && !mainWindow.profileLocked && (mainWindow.snapshot?.can_undo ?? false)
                                    onClicked: serviceClient.request("undo", {})
                                }
                            }

                            Item {
                                width: redoButton.implicitWidth
                                height: 48

                                DActionButton {
                                    id: redoButton

                                    anchors.centerIn: parent
                                    iconName: "redo"
                                    tooltipText: "Redo (Ctrl+Shift+Z)"
                                    enabled: (mainWindow.snapshot?.keyboard_ready ?? false) && !mainWindow.profileLocked && (mainWindow.snapshot?.can_redo ?? false)
                                    onClicked: serviceClient.request("redo", {})
                                }
                            }

                            Item {
                                width: menuButton.implicitWidth
                                height: 48

                                DActionButton {
                                    id: menuButton

                                    anchors.centerIn: parent
                                    iconName: "menu"
                                    tooltipText: "Main menu"
                                    onClicked: mainWindow.menuOpen = true
                                }
                            }
                        }
                    }
                }

                // Banner (plug in / permissions / read-only profile).
                Item {
                    width: parent.width
                    height: mainWindow.bannerVisible ? bannerRect.height + Style.spacingM * 2 : 0
                    visible: mainWindow.bannerVisible

                    Rectangle {
                        id: bannerRect

                        anchors.left: parent.left
                        anchors.right: parent.right
                        anchors.top: parent.top
                        anchors.margins: Style.spacingM
                        anchors.topMargin: Style.spacingS
                        height: Math.max(40, bannerButton.implicitHeight) + Style.spacingM * 2
                        radius: Style.cornerRadiusM
                        color: Style.secondaryContainer

                        Item {
                            id: bannerRow

                            anchors.fill: parent

                            StyledText {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.left: parent.left
                                anchors.leftMargin: Style.spacingM
                                anchors.right: bannerButton.left
                                anchors.rightMargin: Style.spacingM
                                text: mainWindow.bannerTitle
                                elide: Text.ElideRight
                                color: Style.onSecondaryContainer
                                font.pixelSize: Style.fontSizeMedium
                                font.weight: Style.fontWeightMedium
                            }

                            DButton {
                                id: bannerButton

                                anchors.verticalCenter: parent.verticalCenter
                                anchors.right: parent.right
                                anchors.rightMargin: Style.spacingM
                                variant: "tonal"
                                text: mainWindow.bannerButtonLabel
                                onClicked: mainWindow.onBannerClicked()
                            }
                        }
                    }
                }

                Item {
                    width: parent.width
                    height: parent.height - 56 - bannerPlaceholder.height - statusBar.height

                    KeysPage {
                        anchors.fill: parent
                        visible: mainWindow.currentPage === "keys"
                        client: serviceClient
                        overlayParent: mainWindow.contentItem
                    }

                    MacrosPage {
                        anchors.fill: parent
                        visible: mainWindow.currentPage === "macros"
                        client: serviceClient
                        overlayParent: mainWindow.contentItem
                    }

                    LightingPage {
                        anchors.fill: parent
                        visible: mainWindow.currentPage === "lighting"
                        client: serviceClient
                        overlayParent: mainWindow.contentItem
                    }

                    SettingsPage {
                        anchors.fill: parent
                        visible: mainWindow.currentPage === "settings"
                        client: serviceClient
                        overlayParent: mainWindow.contentItem
                    }
                }

                Item {
                    id: bannerPlaceholder

                    width: parent.width
                    height: 0
                    visible: false
                }

                StatusBar {
                    id: statusBar

                    width: parent.width
                    client: serviceClient
                    overlayParent: mainWindow.contentItem
                }
            }
        }

        // ---- Sheets -------------------------------------------------

        // Main menu: card anchored under the header button.
        Item {
            anchors.fill: parent
            visible: mainWindow.menuOpen
            z: 50

            MouseArea {
                anchors.fill: parent
                onClicked: mainWindow.menuOpen = false
            }

            StyledRect {
                anchors.top: parent.top
                anchors.topMargin: 64
                anchors.right: parent.right
                anchors.rightMargin: Style.spacingS
                width: 272
                height: menuColumn.implicitHeight + Style.spacingM * 2
                radius: Style.cornerRadiusL
                color: Style.cardSurface
                border.color: Style.outlineVariant
                border.width: 1

                Column {
                    id: menuColumn

                    anchors.fill: parent
                    anchors.margins: Style.spacingS
                    spacing: Style.spacingXXS

                    MenuRow {
                        label: "Connect"
                        onChosen: {
                            serviceClient.request("connect", {});
                            mainWindow.menuOpen = false;
                        }
                    }

                    MenuRow {
                        label: "Disconnect"
                        onChosen: {
                            serviceClient.request("disconnect", {});
                            mainWindow.menuOpen = false;
                        }
                    }

                    MenuRow {
                        label: "Read from keyboard"
                        onChosen: {
                            serviceClient.request("read_from_device", {});
                            mainWindow.menuOpen = false;
                        }
                    }

                    MenuRow {
                        label: "Send Layout to Keyboard"
                        onChosen: {
                            serviceClient.request("apply", { "confirmed": false });
                            mainWindow.menuOpen = false;
                        }
                    }

                    MenuRow {
                        label: "Reset all remaps"
                        onChosen: {
                            serviceClient.request("reset_all_remaps", {});
                            mainWindow.menuOpen = false;
                        }
                    }
                }
            }
        }

        DDialog {
            id: permissionDialog

            anchors.fill: parent
            embedded: false
            opened: false
            title: "Allow the app to talk to your keyboard"
            supportingText: "Linux blocks the keyboard's configuration channel by default. Run this once in a terminal, enter your password when asked, then replug the keyboard:"
            onRejected: opened = false

            StyledRect {
                width: parent.width
                height: permissionCommand.implicitHeight + Style.spacingM * 2
                radius: Style.cornerRadiusM
                color: Style.surfaceContainer

                StyledText {
                    id: permissionCommand

                    anchors.fill: parent
                    anchors.margins: Style.spacingM
                    text: serviceClient.diagnostics?.udev_setup_command ?? ""
                    wrapMode: Text.WrapAnywhere
                    font.family: Style.monoFontFamily
                    color: Style.surfaceText
                    font.pixelSize: Style.fontSizeSmall
                }
            }

            actions: [
                DButton {
                    text: "Close"
                    variant: "text"
                    onClicked: permissionDialog.rejected()
                }
            ]
        }

        DDialog {
            id: profileTextDialog

            property string mode: "new"

            function openFor(action) {
                mode = action;
                profileNameField.text = action === "new" ? "New Profile" : (mainWindow.snapshot?.active_layout_name ?? "");
                opened = true;
            }

            anchors.fill: parent
            embedded: false
            opened: false
            title: profileTextDialog.mode === "new" ? "New profile" : "Rename profile"
            supportingText: profileTextDialog.mode === "new" ? "Name the new profile. It starts empty." : "Enter a name for the selected profile."
            acceptEnabled: profileNameField.text.trim().length > 0
            onAccepted: {
                if (profileTextDialog.mode === "new")
                    serviceClient.request("create_layout", { "name": profileNameField.text });
                else
                    serviceClient.request("rename_active_layout", { "name": profileNameField.text });
                opened = false;
            }
            onRejected: opened = false

            DTextField {
                id: profileNameField

                width: parent.width
                placeholderText: "Profile name"
            }

            actions: [
                DButton {
                    text: "Cancel"
                    variant: "text"
                    onClicked: profileTextDialog.rejected()
                },
                DButton {
                    text: profileTextDialog.mode === "new" ? "Create" : "Rename"
                    enabled: profileTextDialog.acceptEnabled
                    onClicked: profileTextDialog.accepted()
                }
            ]
        }

        DDialog {
            id: confirmDialog

            property string mode: "delete"

            anchors.fill: parent
            embedded: false
            opened: false
            title: confirmDialog.mode === "delete" ? `Delete “${mainWindow.snapshot?.active_layout_name ?? ""}”?` : `Reset “${mainWindow.snapshot?.active_layout_name ?? ""}”?`
            supportingText: confirmDialog.mode === "delete" ? "This removes the profile and its keybinds, macros and lighting from disk." : "This clears key remaps, macros, and lighting settings in the selected local layout."
            onAccepted: {
                if (confirmDialog.mode === "delete")
                    serviceClient.request("delete_active_layout", {});
                else
                    serviceClient.request("reset_active_layout", {});
                opened = false;
            }
            onRejected: opened = false

            actions: [
                DButton {
                    text: "Cancel"
                    variant: "text"
                    onClicked: confirmDialog.rejected()
                },
                DButton {
                    variant: "tonal"
                    danger: true
                    text: confirmDialog.mode === "delete" ? "Delete profile" : "Reset profile"
                    onClicked: confirmDialog.accepted()
                }
            ]
        }

        DDialog {
            id: duplicateDialog

            anchors.fill: parent
            embedded: false
            opened: false
            title: "Duplicate profile into…"
            onRejected: opened = false

            readonly property var targets: (mainWindow.snapshot?.layouts ?? []).filter((slot, index) => !slot.locked && index !== mainWindow.snapshot.active_layout_index)

            Column {
                width: parent.width
                spacing: Style.spacingXXS

                Repeater {
                    model: duplicateDialog.targets

                    MenuRow {
                        required property var modelData
                        required property int index

                        label: modelData.name
                        onChosen: {
                            serviceClient.request("duplicate_layout", { "source_index": mainWindow.snapshot.active_layout_index, "target_index": modelData.index });
                            duplicateDialog.opened = false;
                        }
                    }
                }

                StyledText {
                    visible: duplicateDialog.targets.length === 0
                    text: "Create another profile first"
                    color: Style.surfaceVariantText
                    font.pixelSize: Style.fontSizeSmall
                }
            }

            actions: [
                DButton {
                    text: "Cancel"
                    variant: "text"
                    onClicked: duplicateDialog.rejected()
                }
            ]
        }

        component MenuRow: Rectangle {
            required property string label

            signal chosen

            width: parent.width
            height: 48
            radius: Style.cornerRadiusM
            color: rowMouse.containsMouse ? Style.surfaceContainer : "transparent"

            StyledText {
                anchors.verticalCenter: parent.verticalCenter
                anchors.left: parent.left
                anchors.leftMargin: Style.spacingM
                text: parent.label
                color: Style.surfaceText
                font.pixelSize: Style.fontSizeMedium
            }

            MouseArea {
                id: rowMouse

                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: parent.chosen()
            }
        }
    }
}
