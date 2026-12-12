"""Central TCP server for the Group 6 chat application (Member 3)."""

from __future__ import annotations

import itertools
import logging
import queue
import socket
import threading
from contextlib import suppress
from dataclasses import dataclass

from common.protocol import (
    ErrorCode, build_system_event, build_user_list, build_welcome, encode_message,
)
from config import DEFAULT_HOST, DEFAULT_PORT
from server.client_handler import ClientHandler
from server.router import ActiveClientsSnapshot, route_message


def _users(clients: tuple[ClientHandler, ...]) -> bytes:
    return encode_message(build_user_list([
        {"client_id": c.client_id, "sender_name": c.sender_name, "role": c.role}
        for c in clients
    ]))


def _notice(client: ClientHandler, event: str) -> bytes:
    return encode_message(build_system_event(
        event, f"{client.sender_name} ({client.client_id}) {event} the chat.",
        client_id=client.client_id, sender_name=client.sender_name,
    ))


@dataclass(frozen=True)
class _Update:
    recipients: tuple[ClientHandler, ...]
    member: ClientHandler
    event: str


class ChatServer:
    """Own the listener, connected sockets, and authenticated client registry."""

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT):
        self.address = (host, port)
        self._lock = threading.Lock()
        self._ids = itertools.count(1)
        self._active: dict[str, ClientHandler] = {}
        # A socket awaiting join is not routable but must still close on shutdown.
        self._workers: dict[ClientHandler, threading.Thread] = {}
        self._stopping = threading.Event()
        self._listener: socket.socket | None = None
        self._updates: queue.SimpleQueue[_Update | None] = queue.SimpleQueue()

    def start(self) -> None:
        """Bind before returning, including when the OS chooses a test port."""
        if self._listener is not None:
            raise RuntimeError("Server already started.")
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(self.address)
            listener.listen()
            listener.settimeout(0.25)
        except OSError:
            listener.close()
            raise
        self.address = listener.getsockname()
        self._stopping.clear()
        self._listener = listener
        self._publisher = threading.Thread(target=self._publish, name="chat-presence")
        self._acceptor = threading.Thread(target=self._accept, args=(listener,), name="chat-accept")
        self._publisher.start()
        self._acceptor.start()

    def _accept(self, listener: socket.socket) -> None:
        while not self._stopping.is_set():
            try:
                sock, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                if not self._stopping.is_set():
                    logging.exception("Listener failed")
                break
            cid = f"client-{next(self._ids)}"
            client = ClientHandler(self, sock, cid)
            worker = threading.Thread(target=self._serve, args=(client,), name=cid)
            with self._lock:
                self._workers[client] = worker
            try:
                worker.start()
            except RuntimeError:
                client.close()
                with self._lock:
                    del self._workers[client]
                logging.exception("Could not start %s", cid)

    def _serve(self, client: ClientHandler) -> None:
        try:
            client.run()
        finally:
            with self._lock:
                del self._workers[client]

    def snapshot(self) -> ActiveClientsSnapshot:
        with self._lock:
            return {
                key: {"sender_name": peer.sender_name, "role": peer.role}
                for key, peer in self._active.items()
            }

    def register(self, client: ClientHandler, name: str, role: str) -> None:
        """Hold only the new socket's send lock during the initial write."""
        client.sender_name, client.role = name, role
        welcome = encode_message(build_welcome(client.client_id, name, role))
        joined = _notice(client, "joined")
        with client.send_lock:
            if client.closed.is_set() or self._stopping.is_set():
                return
            # Do not advertise a connection before its welcome was sent.
            client.sock.sendall(welcome)
            # Prepare a complete user list outside the registry lock. If it no
            # longer fits in one frame, the new client never becomes routable.
            while True:
                with self._lock:
                    others = tuple(self._active.values())
                update = _users(others + (client,)) + joined
                with self._lock:
                    if others != tuple(self._active.values()):
                        continue  # Membership changed while encoding the list.
                    self._active[client.client_id] = client
                    self._updates.put(_Update(others, client, "joined"))
                    break
            # Concurrent chat writers cannot get ahead of welcome or user_list.
            client.sock.sendall(update)

    def remove(self, client: ClientHandler) -> None:
        """Remove a registered connection once, including on failed delivery."""
        with self._lock:
            if self._active.pop(client.client_id, None) is None:
                return
            if not self._stopping.is_set():
                remaining = tuple(self._active.values())
                self._updates.put(_Update(remaining, client, "left"))

    def _publish(self) -> None:
        # One FIFO keeps older membership lists from overtaking newer ones.
        while True:
            item = self._updates.get()
            if item is None:
                return
            if self._stopping.is_set():
                continue
            notice = _notice(item.member, item.event)
            if item.event == "left":
                data = notice + _users(item.recipients)
            else:
                data = _users(item.recipients + (item.member,)) + notice
            for client in item.recipients:
                client.send(data)

    def route(self, sender: ClientHandler, message: dict) -> None:
        result = route_message(sender.client_id, message, self.snapshot())
        if result.error_for_sender is not None:
            sender.send(encode_message(result.error_for_sender))
            return
        for target_id, payload in result.deliveries:
            with self._lock:
                target = self._active.get(target_id)
            if target is not None:
                target.send(encode_message(payload))

    def kick(self, sender: ClientHandler, target_id: str) -> None:
        """Called only after the handler verifies the administrator role."""
        with self._lock:
            if self._active.get(sender.client_id) is not sender:
                return
            target = self._active.get(target_id)
        if target is not None and target is not sender:
            notice = build_system_event(
                "kicked", "Removed by administrator.", client_id=target_id,
                sender_name=target.sender_name,
            )
            if target.close(encode_message(notice)):
                return
        sender.error(ErrorCode.INVALID_RECIPIENT, "Select another active client.")

    def stop(self) -> None:
        if self._listener is None:
            return
        self._stopping.set()
        with suppress(OSError):
            self._listener.shutdown(socket.SHUT_RDWR)
        self._listener.close()
        self._acceptor.join()
        with self._lock:
            workers = list(self._workers.items())
            registered = set(self._active.values())
        goodbye = encode_message(build_system_event("server_shutdown", "Server stopped."))
        for client, _ in workers:
            client.close(goodbye if client in registered else b"")
        for _, worker in workers:
            worker.join()
        self._updates.put(None)
        self._publisher.join()
        self._listener = None

    def serve_forever(self) -> None:
        self.start()
        print(f"Chat server listening on {self.address[0]}:{self.address[1]}", flush=True)
        try:
            while self._acceptor.is_alive():
                self._acceptor.join(timeout=0.5)
        finally:
            self.stop()


def main() -> None:
    try:
        ChatServer().serve_forever()
    except KeyboardInterrupt:
        print("Server stopped.")


if __name__ == "__main__":
    main()
