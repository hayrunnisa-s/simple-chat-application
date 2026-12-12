
"""Client TCP socket networking and receive loop (Owner: Member 4)."""

from __future__ import annotations

import queue
import socket
import threading
from typing import Any

from common.validation import validate_host_port
from config import (
    DEFAULT_HOST,
    DEFAULT_PORT,
    CONNECT_TIMEOUT_SECONDS,
    SOCKET_TIMEOUT_SECONDS,
    RECV_BUFFER_SIZE,
)
from common.protocol import (
    FrameBuffer,
    ProtocolError,
    ErrorCode,
    build_join,
    build_chat_message,
    build_disconnect,
    build_kick,
    encode_message,
    decode_line,
)


class ClientNetwork:
    """Manage the client's TCP connection and background receive loop."""

    def __init__(
        self,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        event_queue: queue.Queue | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.event_queue = event_queue if event_queue is not None else queue.Queue()

        self.socket: socket.socket | None = None
        self.username: str | None = None
        self.client_id: str | None = None
        self.role: str | None = None

        self._receive_thread: threading.Thread | None = None
        self._stop_event = threading.Event()

        self._send_lock = threading.Lock()
        self._connect_lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._disconnected_emitted = True

    def _emit(self, event: dict[str, Any]) -> None:
        """Send an event to the GUI through the thread-safe queue."""
        self.event_queue.put(event)

    def _emit_local_error(self, message: str) -> None:
        self._emit({
            "type": "local_error",
            "message": message,
        })

    def _emit_disconnected(self, detail: str | None = None) -> None:
        """Emit the disconnected status only once per connection."""
        with self._state_lock:
            if self._disconnected_emitted:
                return
            self._disconnected_emitted = True

        event = {
            "type": "status",
            "state": "disconnected",
        }
        if detail:
            event["detail"] = detail

        self._emit(event)

    def connect(
        self,
        username: str,
        password: str,
        host: str | None = None,
        port: int | None = None,
    ) -> bool:
        """Connect to the server and send an authentication request."""
        with self._connect_lock:
            if self.socket is not None:
                self._emit_local_error("A connection is already active.")
                return False

            try:
                validated_host, validated_port = validate_host_port(
                    host if host is not None else self.host,
                    port if port is not None else self.port,
                )
                join_message = build_join(username, password)

                self.host = validated_host
                self.port = validated_port
                self.username = username
                self.client_id = None
                self.role = None

                # Each connection gets its own stop event.
                stop_event = threading.Event()
                self._stop_event = stop_event

                with self._state_lock:
                    self._disconnected_emitted = False

                self._emit({
                    "type": "status",
                    "state": "connecting",
                })

                sock = socket.create_connection(
                    (self.host, self.port),
                    timeout=CONNECT_TIMEOUT_SECONDS,
                )
                sock.settimeout(SOCKET_TIMEOUT_SECONDS)
                self.socket = sock

                self._emit({
                    "type": "status",
                    "state": "connected",
                })

                self._receive_thread = threading.Thread(
                    target=self._receive_loop,
                    args=(sock, stop_event),
                    name="ClientNetworkReceiver",
                    daemon=True,
                )
                self._receive_thread.start()

                self._send_payload(join_message)
                return True

            except (OSError, ValueError, ProtocolError) as exc:
                self._emit_local_error(f"Unable to connect: {exc}")
                self._stop_event.set()
                self._close_socket()
                self._emit_disconnected(str(exc))
                return False

    def _send_payload(self, payload: dict[str, Any]) -> None:
        """Encode and safely send one protocol message."""
        with self._send_lock:
            sock = self.socket
            if sock is None:
                raise ConnectionError("Not connected to the server.")

            sock.sendall(encode_message(payload))

    def send_chat_message(
        self,
        message: str,
        recipient_id: str | None = None,
    ) -> bool:
        """Send a broadcast or private chat message."""
        if self.socket is None or self.client_id is None:
            self._emit_local_error(
                "Cannot send a message before successful authentication."
            )
            return False

        try:
            payload = build_chat_message(
                message=message,
                sender_id=self.client_id,
                sender_name=self.username,
                recipient_id=recipient_id,
            )
            self._send_payload(payload)
            return True

        except ProtocolError as exc:
            self._emit_local_error(f"Unable to send message: {exc}")
            if exc.code == ErrorCode.FRAME_TOO_LARGE:
                self.disconnect()
            return False

        except (OSError, ConnectionError, ValueError) as exc:
            self._emit_local_error(f"Unable to send message: {exc}")
            self.disconnect()
            return False

    def send_kick(
        self,
        target_id: str,
        reason: str | None = None,
    ) -> bool:
        """Send an administrator kick command."""
        if self.socket is None or self.client_id is None:
            self._emit_local_error(
                "Cannot kick a user before successful authentication."
            )
            return False

        try:
            payload = build_kick(
                target_id=target_id,
                reason=reason,
            )
            self._send_payload(payload)
            return True

        except ProtocolError as exc:
            self._emit_local_error(f"Unable to send kick command: {exc}")
            if exc.code == ErrorCode.FRAME_TOO_LARGE:
                self.disconnect()
            return False

        except (OSError, ConnectionError, ValueError) as exc:
            self._emit_local_error(f"Unable to send kick command: {exc}")
            self.disconnect()
            return False

    def _receive_loop(
        self,
        sock: socket.socket,
        stop_event: threading.Event,
    ) -> None:
        """Receive, frame, decode, and queue incoming server messages."""
        frame_buffer = FrameBuffer()
        detail = None

        try:
            while not stop_event.is_set():
                try:
                    data = sock.recv(RECV_BUFFER_SIZE)
                except socket.timeout:
                    continue

                if not data:
                    detail = "Server closed the connection."
                    break

                # One recv() may contain partial or multiple messages.
                try:
                    raw_frames = frame_buffer.feed_raw(data)
                except ProtocolError as exc:
                    self._emit_local_error(
                        f"Invalid message received from server: {exc}"
                    )
                    if exc.code == ErrorCode.FRAME_TOO_LARGE:
                        detail = str(exc)
                        break
                    continue

                for raw_frame in raw_frames:
                    try:
                        event = decode_line(raw_frame)
                    except ProtocolError as exc:
                        self._emit_local_error(
                            f"Invalid message received from server: {exc}"
                        )
                        if exc.code == ErrorCode.FRAME_TOO_LARGE:
                            detail = str(exc)
                            break
                        continue

                    # Save information received after successful login.
                    if event.get("type") == "welcome":
                        self.client_id = event.get("client_id")
                        self.username = event.get("sender_name")
                        self.role = event.get("role")

                    # Forward server messages to the GUI.
                    self._emit(event)

                if detail is not None:
                    break

        except OSError as exc:
            if not stop_event.is_set():
                detail = str(exc)
                self._emit_local_error(f"Connection error: {exc}")

        finally:
            stop_event.set()

            # An old receive thread must not affect a newer connection.
            with self._state_lock:
                is_current_socket = self.socket is sock

            if is_current_socket:
                self._close_socket(sock)
                self._emit_disconnected(detail)

    def _close_socket(
        self,
        expected_sock: socket.socket | None = None,
    ) -> None:
        """Close the expected socket without affecting a newer connection."""
        with self._state_lock:
            if expected_sock is not None and self.socket is not expected_sock:
                return

            sock = self.socket
            self.socket = None

        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

            try:
                sock.close()
            except OSError:
                pass

    def disconnect(self) -> None:
        """Send a graceful disconnect and close the connection."""
        sock = self.socket
        stop_event = self._stop_event

        if sock is None:
            stop_event.set()
            self.client_id = None
            self.role = None
            self._emit_disconnected()
            return

        # Best-effort graceful disconnect.
        try:
            self._send_payload(build_disconnect())
        except (OSError, ConnectionError, ProtocolError):
            pass

        stop_event.set()
        self._close_socket(sock)

        thread = self._receive_thread
        if (
            thread is not None
            and thread.is_alive()
            and thread is not threading.current_thread()
        ):
            thread.join(timeout=2.0)

        self.client_id = None
        self.role = None
        self._emit_disconnected()

    def reconnect(
        self,
        username: str,
        password: str,
        host: str | None = None,
        port: int | None = None,
    ) -> bool:
        """Reconnect after the previous connection has closed."""
        self.disconnect()
        return self.connect(
            username=username,
            password=password,
            host=host,
            port=port,
        )
