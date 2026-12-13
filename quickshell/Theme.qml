pragma Singleton

import QtQuick
import Quickshell
import Quickshell.Io

// Theme bridge: exposes the role names DCommon's Style singleton
// expects, populated from the DMS matugen palette
// (~/.cache/DankMaterialShell/dms-colors.json) so this app follows
// the user's Dux theme (including live changes). Anything missing
// falls back to Style's built-in Material 3 baseline values.
QtObject {
    id: root

    readonly property string dmsColorsPath: Quickshell.env("HOME") + "/.cache/DankMaterialShell/dms-colors.json"

    property var paletteFile: ({})

    readonly property string mode: paletteFile.mode ?? "dark"
    readonly property bool isLightMode: mode === "light"
    readonly property var tokens: paletteFile.colors?.[mode] ?? ({})

    readonly property color primary: tokens.primary ?? "#D0BCFF"
    readonly property color primaryText: tokens.on_primary ?? "#381E72"
    readonly property color primaryContainer: tokens.primary_container ?? "#4F378B"
    readonly property color secondary: tokens.secondary ?? "#CCC2DC"
    readonly property color secondaryContainer: tokens.secondary_container ?? "#4A4458"
    readonly property color tertiary: tokens.tertiary ?? "#EFB8C8"
    readonly property color tertiaryContainer: tokens.tertiary_container ?? "#633B48"
    readonly property color surface: tokens.surface ?? "#141218"
    readonly property color surfaceText: tokens.on_surface ?? "#E6E0E9"
    readonly property color surfaceVariant: tokens.surface_variant ?? "#49454F"
    readonly property color surfaceVariantText: tokens.on_surface_variant ?? "#CAC4D0"
    readonly property color surfaceTint: tokens.surface_tint ?? "#D0BCFF"
    readonly property color outline: tokens.outline ?? "#938F99"
    readonly property color outlineVariant: tokens.outline_variant ?? "#49454F"
    readonly property color surfaceContainer: tokens.surface_container ?? "#211F26"
    readonly property color surfaceContainerHigh: tokens.surface_container_high ?? "#2B2930"
    readonly property color surfaceContainerHighest: tokens.surface_container_highest ?? "#36343B"
    readonly property color surfaceContainerLow: tokens.surface_container_low ?? "#1D1B20"
    readonly property color surfaceContainerLowest: tokens.surface_container_lowest ?? "#0F0D13"
    readonly property color surfaceBright: tokens.surface_bright ?? "#3B383E"
    readonly property color surfaceDim: tokens.surface_dim ?? "#141218"
    readonly property color error: tokens.error ?? "#F2B8B5"
    readonly property color errorContainer: tokens.error_container ?? "#8C1D18"
    readonly property color inverseSurface: tokens.inverse_surface ?? "#E6E0E9"
    readonly property color inverseOnSurface: tokens.inverse_on_surface ?? "#322F35"
    readonly property color inversePrimary: tokens.inverse_primary ?? "#D0BCFF"

    // DCommon's Style delegates spring presets to the theme when one
    // is set; provide the standard Material expressive specs.
    function springPreset(name) {
        const specs = {
            "fastSpatial": [800, 33.9],
            "defaultSpatial": [380, 31.2],
            "slowSpatial": [200, 22.6],
            "fastEffects": [3800, 123.3],
            "defaultEffects": [1600, 80],
            "slowEffects": [800, 56.6]
        };
        const spec = specs[name] ?? specs.defaultEffects;
        const dampingScales = [1.22, 1.0, 0.82];
        const dampingScale = name.endsWith("Spatial") ? (dampingScales[1] ?? 1) : 1;
        return { "stiffness": spec[0], "damping": spec[1] * dampingScale, "mass": 1 };
    }

    function refreshPalette() {
        try {
            root.paletteFile = JSON.parse(colorsFile.text());
        } catch (e) {
            root.paletteFile = {};
        }
    }

    Component.onCompleted: refreshPalette()

    property FileView colorsFile: FileView {
        path: root.dmsColorsPath
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: root.refreshPalette()
    }
}
