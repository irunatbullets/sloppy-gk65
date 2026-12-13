"""Unix-socket JSON-lines service exposing AppController to frontends.

Protocol (one JSON object per line):

* On connect the server sends ``{"type": "hello", "snapshot": {...}}``.
* Requests: ``{"id": n, "method": name, "params": {...}}`` — plus the
  pseudo-method ``get_snapshot`` handled here.
* Replies: ``{"id": n, "result": ...}`` or
  ``{"id": n, "error": {"message": ...}}``.
* Change events (from any controller mutation, including the live
  keypress readout): ``{"type": "event", "event": {...},
  "snapshot": {...}}`` broadcast to every connected client.

The controller is not thread-safe, so all dispatch and snapshot
building runs under one re-entrant lock; change notifications raised
while a request is in flight are broadcast after that request's reply
bookkeeping releases into the same thread (RLock), which keeps event
order consistent per client.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import threading
from pathlib import Path
from typing import Any

from .commands import ServiceError, dispatch
from .recorder import RecordingSession
from .snapshot import build_snapshot


class _Client:
    def __init__(self, client_socket: socket.socket) -> None:
        self._socket = client_socket
        self._send_lock = threading.Lock()
        self._socket_file = client_socket.makefile("rwb", buffering=0)

    def send(self, payload: dict[str, Any]) -> None:
        line = (json.dumps(payload) + "\n").encode("utf-8")
        with self._send_lock:
            self._socket_file.write(line)
            self._socket_file.flush()

    def readline(self) -> bytes:
        return self._socket_file.readline()

    def close(self) -> None:
        try:
            self._socket.close()
        except OSError:
            pass


class ServiceServer:
    def __init__(self, controller: Any, socket_path: str | Path) -> None:
        self._controller = controller
        self._socket_path = str(socket_path)
        self._lock = threading.RLock()
        self._clients: list[_Client] = []
        self._clients_lock = threading.Lock()
        self._listener: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._recording_session = RecordingSession()
        self._unsubscribe = controller.subscribe(self._on_change)

    # -- lifecycle ------------------------------------------------------
    def start(self) -> str:
        """Bind the socket and accept clients on a daemon thread."""
        path = Path(self._socket_path)
        if path.parent and str(path.parent) not in ("", "."):
            path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.unlink(self._socket_path)
        except FileNotFoundError:
            pass
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(self._socket_path)
        listener.listen(8)
        listener.settimeout(0.5)
        self._listener = listener
        self._thread = threading.Thread(
            target=self._accept_loop, name="gk65-service", daemon=True
        )
        self._thread.start()
        return self._socket_path

    def stop(self) -> None:
        try:
            self._unsubscribe()
        except Exception:
            pass
        if self._listener is not None:
            try:
                self._listener.close()
            except OSError:
                pass
            self._listener = None
        with self._clients_lock:
            clients, self._clients = self._clients, []
        for client in clients:
            client.close()
        try:
            os.unlink(self._socket_path)
        except OSError:
            pass

    # -- client handling --------------------------------------------------
    def _accept_loop(self) -> None:
        assert self._listener is not None
        while self._listener is not None:
            try:
                client_socket, _address = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            client = _Client(client_socket)
            with self._clients_lock:
                self._clients.append(client)
            threading.Thread(
                target=self._serve_client, args=(client,), daemon=True
            ).start()

    def _serve_client(self, client: _Client) -> None:
        try:
            with self._lock:
                client.send(
                    {
                        "type": "hello",
                        "snapshot": build_snapshot(self._controller),
                    }
                )
            while True:
                line = client.readline()
                if not line:
                    return
                self._handle_request_line(client, line)
        except (OSError, ValueError):
            return
        finally:
            with self._clients_lock:
                if client in self._clients:
                    self._clients.remove(client)
            client.close()

    def _handle_request_line(self, client: _Client, line: bytes) -> None:
        try:
            request = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            client.send({"id": None, "error": {"message": f"bad request: {exc}"}})
            return
        req_id = request.get("id")
        method = request.get("method")
        params = request.get("params") or {}
        try:
            with self._lock:
                if method == "get_snapshot":
                    result: Any = build_snapshot(self._controller)
                elif isinstance(method, str):
                    result = dispatch(
                        self._controller,
                        method,
                        params,
                        recording_session=self._recording_session,
                    )
                else:
                    raise ServiceError("missing method")
        except ServiceError as exc:
            client.send({"id": req_id, "error": {"message": str(exc)}})
            return
        except Exception as exc:  # never kill the daemon on one bad call
            client.send({"id": req_id, "error": {"message": str(exc)}})
            return
        client.send({"id": req_id, "result": result})

    # -- change broadcast ---------------------------------------------------
    def _on_change(self, event: Any) -> None:
        if event.kind == "physical_key":
            self._recording_session.feed(event.key_code or 0, event.key_value or 0)
        event_payload = {
            "kind": event.kind,
            "macro_id": event.macro_id,
            "key_name": event.key_name,
            "key_value": event.key_value,
            "key_code": event.key_code,
        }
        with self._lock:
            try:
                snapshot = build_snapshot(self._controller, diagnostics=False)
            except Exception:
                return
            message = {
                "type": "event",
                "event": event_payload,
                "snapshot": snapshot,
            }
        with self._clients_lock:
            clients = list(self._clients)
        for client in clients:
            try:
                client.send(message)
            except OSError:
                pass


def default_socket_path() -> str:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        return os.path.join(runtime, "gk65.sock")
    return "/tmp/gk65.sock"


def _set_parent_death_signal() -> None:
    """Ask the kernel to SIGTERM us when our parent (the launcher) dies.

    Launchers reset SIGTERM to its default disposition so Ctrl+C can
    stop the blocking Qt call — which bypasses all cleanup. Without
    this, a killed launcher orphans the daemon (holding the socket
    path hostage). Best-effort, Linux-only.
    """
    try:
        import ctypes

        libc = ctypes.CDLL("libc.so.6", use_errno=True)
        PR_SET_PDEATHSIG = 1
        libc.prctl(PR_SET_PDEATHSIG, signal.SIGTERM)
        if os.getppid() == 1:
            raise SystemExit("parent already gone")
    except SystemExit:
        raise
    except Exception:
        pass


def run_daemon(
    socket_path: str | None = None, *, backend_name: str | None = None
) -> int:
    """Build a controller and serve it until interrupted."""
    _set_parent_death_signal()
    import logging

    logging.basicConfig(
        level=logging.DEBUG if os.environ.get("GK65_DEBUG") else logging.INFO
    )
    from ..bootstrap import build_controller

    controller = build_controller(backend_name=backend_name, live_readout=True)
    controller.connect()
    controller.start_live_readout()
    server = ServiceServer(controller, socket_path or default_socket_path())
    server.start()
    try:
        while True:
            threading.Event().wait(3600)
    except KeyboardInterrupt:
        pass
    finally:
        controller.stop_live_readout()
        server.stop()
    return 0
