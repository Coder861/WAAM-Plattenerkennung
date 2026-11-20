"""Genau eine Editorinstanz je Bibliothek und Benutzer, per lokaler Qt-Pipe.

QLockFile entscheidet auch bei gleichzeitigem Start atomar, wer den Editor
anlegt. Weitere Prozesse schicken lediglich Aktivierung/optionale Importpfade.
Die Kommunikation bleibt lokal; der aufrufende Tkinter-/Rhino-Prozess wartet
nicht darauf. Diese Klasse wird ausschließlich in der externen venv importiert.
"""

import hashlib
import json
import os
from pathlib import Path
import tempfile
import time

from PySide6 import QtCore, QtNetwork


def instance_name(library_path):
    canonical = os.path.normcase(os.path.realpath(str(library_path)))
    return "waam-clamping-" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]


class EditorInstance(QtCore.QObject):
    def __init__(self, library_path, parent=None):
        super().__init__(parent)
        self.name = instance_name(library_path)
        self.lock = QtCore.QLockFile(str(Path(tempfile.gettempdir()) / (self.name + ".lock")))
        self.lock.setStaleLockTime(0)
        self.server = QtNetwork.QLocalServer(self)
        self.server.setSocketOptions(QtNetwork.QLocalServer.SocketOption.UserAccessOption)
        self.server.newConnection.connect(self._accept)
        self.clients = {}
        self.pending = []
        self.handler = None
        self.primary = False

    def claim_or_activate(self, files=(), timeout_ms=10000):
        """True: eigene neue Instanz; False: vorhandene Instanz hat übernommen."""
        if self.lock.tryLock(0):
            self.primary = True
            if os.name != "nt":
                # Nur nach erfolgreicher exklusiver Sperre einen alten Socket entfernen.
                QtNetwork.QLocalServer.removeServer(self.name)
            if not self.server.listen(self.name):
                message = self.server.errorString()
                self.close()
                raise RuntimeError("Lokale Editor-Kommunikation konnte nicht gestartet werden: " + message)
            return True

        request = json.dumps({"action": "activate", "files": list(files)}).encode("utf-8") + b"\n"
        if len(request) > 65536:
            raise ValueError("Zu viele/lange Importpfade für die Aktivierung.")
        deadline = time.monotonic() + timeout_ms / 1000.0
        while time.monotonic() < deadline:
            socket = QtNetwork.QLocalSocket()
            socket.connectToServer(self.name)
            if socket.waitForConnected(150):
                socket.write(request)
                socket.flush()
                if socket.bytesToWrite() and not socket.waitForBytesWritten(1000):
                    raise RuntimeError("Aktivierungsanfrage konnte nicht gesendet werden.")
                response = bytearray()
                while time.monotonic() < deadline:
                    if socket.bytesAvailable() or socket.waitForReadyRead(150):
                        response.extend(bytes(socket.readAll()))
                        if b"\n" in response:
                            reply = json.loads(response.split(b"\n", 1)[0])
                            socket.disconnectFromServer()
                            if not reply.get("ok"):
                                raise RuntimeError(reply.get("error", "Aktivierung fehlgeschlagen."))
                            return False
                    elif socket.state() == QtNetwork.QLocalSocket.LocalSocketState.UnconnectedState:
                        break
                raise RuntimeError("Die laufende Spannmittelverwaltung antwortet noch nicht. Bitte nach dem Start erneut öffnen.")
            socket.abort()
            QtCore.QThread.msleep(50)
        raise RuntimeError("Spannmittelverwaltung startet bereits oder reagiert nicht. Es wurde kein zweites Fenster angelegt.")

    def set_handler(self, handler):
        self.handler = handler
        pending, self.pending = self.pending, []
        for request in pending:
            QtCore.QTimer.singleShot(0, lambda value=request: self.handler(value))

    def _accept(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            self.clients[socket] = bytearray()
            socket.readyRead.connect(lambda s=socket: self._read(s))
            socket.disconnected.connect(lambda s=socket: self._disconnect(s))
            QtCore.QTimer.singleShot(10000, socket, socket.abort)
            if socket.bytesAvailable():
                self._read(socket)

    def _disconnect(self, socket):
        self.clients.pop(socket, None)
        socket.deleteLater()

    def _read(self, socket):
        buffer = self.clients.get(socket)
        if buffer is None:
            return
        buffer.extend(bytes(socket.readAll()))
        if len(buffer) > 65536:
            socket.abort()
            return
        if b"\n" not in buffer:
            return
        try:
            request = json.loads(buffer.split(b"\n", 1)[0])
            if not isinstance(request, dict) or request.get("action") != "activate" or not isinstance(request.get("files"), list) or not all(isinstance(p, str) and os.path.isabs(p) for p in request["files"]):
                raise ValueError("Ungültige Aktivierungsanfrage.")
            if self.handler is None:
                if len(self.pending) >= 32:
                    raise ValueError("Zu viele Aktivierungsanfragen während des Starts.")
                self.pending.append(request)
            else:
                self.handler(request)
            reply = {"ok": True}
        except (ValueError, RuntimeError) as exc:
            reply = {"ok": False, "error": str(exc)}
        socket.write(json.dumps(reply).encode("utf-8") + b"\n")
        socket.flush()
        socket.disconnectFromServer()
        self.clients.pop(socket, None)

    def close(self):
        self.server.close()
        if self.primary:
            self.lock.unlock()
            self.primary = False
