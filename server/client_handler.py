"""One reader and one serialized write path for each TCP connection."""

from __future__ import annotations

import socket
import threading
from contextlib import suppress
from typing import TYPE_CHECKING

from common.protocol import (
    ErrorCode, FrameBuffer, ProtocolError, build_error, decode_line,
    encode_message, verify_credentials,
)
from config import RECV_BUFFER_SIZE, SOCKET_TIMEOUT_SECONDS

if TYPE_CHECKING:
    from server.server import ChatServer


class ClientHandler:
    def __init__(self, server: ChatServer, sock: socket.socket, client_id: str):
        self.server = server
        self.sock = sock
        self.sock.settimeout(SOCKET_TIMEOUT_SECONDS)
        self.client_id = client_id
        self.sender_name = ""
        self.role = ""
        self.send_lock = threading.Lock()
        self.closed = threading.Event()

    def send(self, data: bytes) -> None:
        """Never retry a failed sendall: a partial frame may already be on the wire."""
        with self.send_lock:
            if self.closed.is_set():
                return
            try:
                self.sock.sendall(data)
                return
            except OSError:
                self._close_locked()
        # Cleanup can cause writes to other clients. Release this send lock first.
        self.server.remove(self)

    def _close_locked(self) -> None:
        self.closed.set()
        with suppress(OSError):
            self.sock.shutdown(socket.SHUT_RDWR)
        self.sock.close()

    def close(self, notice: bytes = b"") -> bool:
        """Only the first caller sends the final frame and closes the socket."""
        with self.send_lock:
            if self.closed.is_set():
                return False
            if notice:
                with suppress(OSError):
                    self.sock.sendall(notice)
            self._close_locked()
        self.server.remove(self)
        return True

    def error(self, code: str, message: str, *, fatal: bool = False) -> None:
        # Keep error replies bounded even when a field in the input was very long.
        frame = encode_message(build_error(code, message[:256]))
        if fatal:
            self.close(frame)
        else:
            self.send(frame)

    def _dispatch(self, message: dict) -> None:
        kind = message["type"]
        if kind == "disconnect":
            self.close()
        elif kind == "join":
            if self.role:
                self.error(ErrorCode.INVALID_PAYLOAD, "Client is already registered.")
                return
            name = message["sender_name"]
            role = verify_credentials(name, message["password"])
            if role is None:
                self.error(ErrorCode.AUTH_FAILED, "Invalid username or password.", fatal=True)
                return
            self.server.register(self, name, role)
        elif kind not in ("message", "kick"):
            self.error(ErrorCode.INVALID_PAYLOAD, "This message type is server-only.")
        elif not self.role:
            self.error(ErrorCode.NOT_REGISTERED, "Sign in with join first.")
        elif kind == "kick":
            if self.role != "administrator":
                self.error(ErrorCode.FORBIDDEN, "Only administrators can kick clients.")
            else:
                self.server.kick(self, message["target_id"])
        else:
            self.server.route(self, message)

    def run(self) -> None:
        buffer = FrameBuffer()
        try:
            while not self.closed.is_set():
                try:
                    chunk = self.sock.recv(RECV_BUFFER_SIZE)
                except socket.timeout:
                    continue  # An idle connection can still receive broadcasts.
                if not chunk:
                    break
                try:
                    lines = buffer.feed_raw(chunk)
                except ProtocolError as exc:
                    self.error(exc.code, exc.message, fatal=True)
                    break
                for raw in lines:
                    if self.closed.is_set():
                        return
                    try:
                        self._dispatch(decode_line(raw))
                    except ProtocolError as exc:
                        fatal = exc.code == ErrorCode.FRAME_TOO_LARGE or (
                            exc.code == ErrorCode.INVALID_USERNAME and not self.role
                        )
                        self.error(exc.code, exc.message, fatal=fatal)
                    except (ValueError, RecursionError):
                        # JSON parsing and UTF-8 encoding also have runtime limits.
                        self.error(ErrorCode.INVALID_PAYLOAD, "Invalid data in frame.")
        except OSError:
            pass  # Peer reset, server shutdown or kick.
        finally:
            self.close()
