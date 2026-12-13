import QtQuick
import qs.DCommon.Common
import qs.DCommon.Settings
import qs.DCommon.Widgets

// Settings page following the GTK wireframe, reimagined in Material:
// Device, Keyboard recovery, Storage, and Diagnostics groups as
// settings cards. All state arrives via daemon snapshots.
Item {
    id: page

    required property var client
    property Item overlayParent: parent

    readonly property var snapshot: client.snapshot
    readonly property bool keyboardReady: snapshot?.keyboard_ready ?? false

    property bool debugLogging: false

    DFlickable {
        anchors.fill: parent
        clip: true
        contentHeight: contentColumn.height + Style.spacingXL

        Column {
            id: contentColumn

            x: (parent.width - width) / 2
            y: Style.spacingL
            width: Math.min(720, parent.width - Style.spacingL * 2)
            spacing: Style.spacingM

            StyledText {
                text: "Settings"
                font.pixelSize: Style.fontSizeXLarge
                font.weight: Style.fontWeightMedium
                color: Style.surfaceText
            }

            SettingsCard {
                title: "Device"

                SettingsRow {
                    title: "Device"
                    subtitle: page.snapshot?.device_name ?? "—"
                    iconName: "keyboard"
                }

                SettingsRow {
                    title: "Backend"
                    subtitle: page.snapshot ? (page.snapshot.is_mock ? "mock (simulated)" : "hardware") : "—"
                    iconName: "developer_board"
                }

                SettingsRow {
                    title: "Connection"
                    subtitle: page.snapshot ? (page.snapshot.connected ? "Connected" : "Not connected") : "—"
                    iconName: "usb"

                    Row {
                        spacing: Style.spacingXS

                        DButton {
                            variant: "tonal"
                            text: "Connect"
                            enabled: !(page.snapshot?.connected ?? false)
                            onClicked: page.client.request("connect", {})
                        }

                        DButton {
                            variant: "text"
                            text: "Disconnect"
                            enabled: page.snapshot?.connected ?? false
                            onClicked: page.client.request("disconnect", {})
                        }
                    }
                }
            }

            SettingsCard {
                title: "Keyboard recovery"

                SettingsRow {
                    title: "Restore factory keymap"
                    subtitle: "Rewrite the factory base matrix and clear custom Fn overrides (requires hardware writes to be enabled)"
                    iconName: "restart_alt"

                    DButton {
                        variant: "tonal"
                        danger: true
                        text: "Restore"
                        enabled: page.keyboardReady
                        onClicked: factoryRestoreDialog.opened = true
                    }
                }
            }

            SettingsCard {
                title: "Storage"

                SettingsRow {
                    title: "Profiles file"
                    subtitle: page.snapshot?.paths?.layouts ?? "—"
                    iconName: "folder"
                }
            }

            SettingsCard {
                title: "Diagnostics"

                SettingsToggleRow {
                    text: "Debug logging"
                    description: "Write detailed logs to the terminal when available, otherwise to the log file"
                    iconName: "bug_report"
                    checked: page.debugLogging
                    onToggled: checked => {
                        page.debugLogging = checked;
                        page.client.request("set_debug_logging", { "enabled": checked });
                    }
                }

                SettingsRow {
                    title: "Log file"
                    subtitle: page.snapshot?.paths?.log ?? "—"
                    iconName: "description"
                }
            }
        }
    }

    DDialog {
        id: factoryRestoreDialog

        anchors.fill: parent
        embedded: false
        opened: false
        title: "Restore the factory keymap on the keyboard?"
        supportingText: "This rewrites the factory base matrix on the keyboard and clears any custom Fn assignments. Your local profile is not changed."
        onAccepted: {
            page.client.request("factory_restore", { "confirmed": true });
            opened = false;
        }
        onRejected: opened = false

        actions: [
            DButton {
                text: "Cancel"
                variant: "text"
                onClicked: factoryRestoreDialog.rejected()
            },
            DButton {
                variant: "tonal"
                danger: true
                text: "Restore Keyboard"
                onClicked: factoryRestoreDialog.accepted()
            }
        ]
    }
}
