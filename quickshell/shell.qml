// GK65 Quickshell frontend (vertical slice: Keys page, settings style).
// Run via the Python launcher (gk65-quickshell), which spawns the
// service daemon and loads this config through dux-qt-base, or
// directly with: qs -p quickshell/shell.qml  (daemon must be running).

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
        implicitWidth: 1240
        implicitHeight: 800
        minimumSize: Qt.size(760, 540)
        color: Style.surface

        Item {
            anchors.fill: parent

            // Sidebar navigation, in the Dux settings style.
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

                    StyledText {
                        text: "GK65"
                        font.pixelSize: Style.fontSizeXXLarge
                        font.weight: Style.fontWeightMedium
                        color: Style.surfaceText
                    }

                    StyledText {
                        text: "Keyboard settings"
                        font.pixelSize: Style.fontSizeSmall
                        color: Style.surfaceVariantText
                    }

                    Item {
                        width: 1
                        height: Style.spacingL
                    }

                    DNavListItem {
                        width: parent.width - Style.spacingL * 2
                        title: "Keys"
                        subtitle: "Remap · Base & Fn layers"
                        iconName: "keyboard"
                        isSelected: true
                    }

                    DNavListItem {
                        width: parent.width - Style.spacingL * 2
                        title: "Macros"
                        subtitle: "Coming to this frontend next"
                        iconName: "macro"
                        enabled: false
                    }

                    DNavListItem {
                        width: parent.width - Style.spacingL * 2
                        title: "Lighting"
                        subtitle: "Coming to this frontend next"
                        iconName: "light_mode"
                        enabled: false
                    }

                    DNavListItem {
                        width: parent.width - Style.spacingL * 2
                        title: "Settings"
                        subtitle: "Coming to this frontend next"
                        iconName: "settings"
                        enabled: false
                    }
                }
            }

            // SettingsPage anchors itself to its parent; give it a
            // plain content region beside the sidebar to fill.
            Item {
                anchors.left: sidebar.right
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.bottom: parent.bottom

                KeysPage {
                    client: serviceClient
                    overlayParent: mainWindow.contentItem
                }
            }
        }
    }
}
