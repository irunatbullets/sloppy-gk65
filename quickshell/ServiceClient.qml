import QtQuick
import Quickshell
import Quickshell.Io

// Client for the gk65.service Unix-socket daemon (JSON-lines).
// Holds the latest snapshot, forwards physical-key events, and
// auto-reconnects when the daemon restarts.
QtObject {
    id: root

    property string socketPath: Quickshell.env("GK65_QS_SOCKET") || ((Quickshell.env("XDG_RUNTIME_DIR") || "/tmp") + "/gk65.sock")
    property var snapshot: null
    property var diagnostics: null
    property string lastError: ""
    property int nextRequestId: 1
    property var pendingCallbacks: ({})

    readonly property bool connected: serviceSocket.connected

    signal physicalKey(string keyName, int keyValue, int keyCode)

    function request(method, params, callback) {
        const requestId = root.nextRequestId++;
        if (callback)
            root.pendingCallbacks[requestId] = callback;
        serviceSocket.write(JSON.stringify({ "id": requestId, "method": method, "params": params || {} }) + "\n");
        serviceSocket.flush();
    }

    function handleLine(line) {
        let frame;
        try {
            frame = JSON.parse(line);
        } catch (e) {
            return;
        }
        if (frame.type === "hello") {
            root.snapshot = frame.snapshot;
            if (frame.snapshot?.diagnostics)
                root.diagnostics = frame.snapshot.diagnostics;
            root.request("device_diagnostics", {}, reply => {
                if (reply.result)
                    root.diagnostics = reply.result;
            });
            return;
        }
        if (frame.type === "event") {
            if (frame.snapshot)
                root.snapshot = frame.snapshot;
            const event = frame.event;
            if (event && event.kind === "physical_key")
                root.physicalKey(event.key_name ?? "", event.key_value ?? 0, event.key_code ?? 0);
            return;
        }
        if (frame.id !== undefined) {
            const callback = root.pendingCallbacks[frame.id];
            if (callback) {
                delete root.pendingCallbacks[frame.id];
                callback(frame);
            }
            if (frame.error)
                root.lastError = frame.error.message ?? "request failed";
        }
    }

    property Socket serviceSocket: Socket {
        path: root.socketPath
        connected: true
        parser: SplitParser {
            onRead: chunk => root.handleLine(chunk)
        }
    }

    property Timer reconnectTimer: Timer {
        interval: 1000
        repeat: true
        running: !root.connected
        onTriggered: root.serviceSocket.connected = true
    }
}
