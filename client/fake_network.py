"""Fake network layer for GUI development (Owner: Member 5).

Offline stand-in with the same public API as Member 4's real
``client.network.ClientNetwork`` (used by ``python -m client.gui --fake`` for
demos without a server):

    net = ChatNetwork(event_queue)
    net.connect(username, password, host, port)
    net.send_chat_message(text, recipient_id=None)
    net.send_kick(target_id, reason=None)      # administrator only
    net.disconnect()

Everything is pushed into ``event_queue`` as plain dicts shaped like the
protocol messages (welcome, user_list, message, system, error) plus the local
``status`` / ``local_error`` events. The GUI never needs to know it is fake.

Roles follow the demo accounts: ``admin`` -> administrator, names starting
with ``viewer`` -> viewer, anything else -> manager. Test hooks: username
``fail`` simulates a failed TCP connect, password ``wrong`` simulates
AUTH_FAILED (server closes the connection).
"""

from __future__ import annotations

import itertools
import queue
import random
import threading
from datetime import datetime, timezone

BOTS = [("client-101", "Alice"), ("client-102", "Bob"), ("client-103", "Deniz")]
BOT_LINES = ["Merhaba!", "Herkes burada mı?", "Rapor ne durumda?", "Test mesajı."]
_ids = itertools.count(1)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class ChatNetwork:
    def __init__(self, event_queue: queue.Queue, chatter_interval: float = 6.0) -> None:
        self._q = event_queue
        self._interval = chatter_interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.client_id: str | None = None
        self._name = ""
        self._password = ""
        self._kicked: set[str] = set()

    def connect(self, username: str, password: str, host: str = "127.0.0.1", port: int = 5000) -> bool:
        self.disconnect(silent=True)
        self._stop = threading.Event()
        self._name, self._password = username, password
        self._thread = threading.Thread(target=self._run, args=(host, port), daemon=True)
        self._thread.start()
        return True

    @staticmethod
    def _role_for(name: str) -> str:
        if name == "admin":
            return "administrator"
        return "viewer" if name.startswith("viewer") else "manager"

    def send_kick(self, target_id: str, reason: str | None = None) -> bool:
        if self.client_id is None or self._role_for(self._name) != "administrator":
            self._q.put({"type": "error", "code": "FORBIDDEN", "message": "Only administrators can kick.",
                         "timestamp": _now()})
            return True
        name = dict(BOTS).get(target_id, "?")
        self._q.put({"type": "system", "event": "left", "client_id": target_id, "sender_name": name,
                     "message": f"{name} was removed by the administrator.", "timestamp": _now()})
        self._kicked.add(target_id)
        self._q.put({"type": "user_list", "users": self._users(), "timestamp": _now()})
        return True

    def _users(self) -> list[dict]:
        users = [{"client_id": self.client_id, "sender_name": self._name, "role": self._role_for(self._name)}]
        return users + [{"client_id": cid, "sender_name": n, "role": "manager"}
                        for cid, n in BOTS if cid not in self._kicked]

    def send_chat_message(self, message: str, recipient_id: str | None = None) -> bool:
        text = message
        if self.client_id is None:
            self._q.put({"type": "local_error", "message": "Cannot send a message before successful authentication."})
            return False
        valid = {cid for cid, _ in BOTS} - self._kicked
        if recipient_id is not None and recipient_id not in valid:
            self._q.put({"type": "error", "code": "INVALID_RECIPIENT",
                         "message": f"Target recipient '{recipient_id}' is not connected.",
                         "timestamp": _now()})
            return True
        if recipient_id is not None:
            name = dict(BOTS)[recipient_id]
            threading.Timer(0.5, self._q.put, args=({
                "type": "message", "sender_id": recipient_id, "sender_name": name,
                "recipient_id": self.client_id, "message": f"Özel mesajını aldım: {text!r}",
                "timestamp": _now()},)).start()
        return True

    def disconnect(self, silent: bool = False) -> None:
        was_running = self._thread is not None and self._thread.is_alive()
        self._stop.set()
        self.client_id = None
        if was_running and not silent:
            self._q.put({"type": "status", "state": "disconnected", "detail": "Disconnected by user."})

    def _run(self, host: str, port: int) -> None:
        self._q.put({"type": "status", "state": "connecting", "detail": f"{host}:{port}"})
        if self._stop.wait(0.4):
            return
        if self._name == "fail":
            self._q.put({"type": "local_error", "message": f"Unable to connect: {host}:{port} refused."})
            self._q.put({"type": "status", "state": "disconnected", "detail": "Connection refused."})
            return
        if self._password == "wrong":
            self._q.put({"type": "status", "state": "connected"})
            self._q.put({"type": "error", "code": "AUTH_FAILED",
                         "message": "Invalid username or password.", "timestamp": _now()})
            self._q.put({"type": "status", "state": "disconnected", "detail": "Server closed the connection."})
            return
        self.client_id = f"client-{next(_ids)}"
        role = self._role_for(self._name)
        self._kicked = set()
        users = self._users()
        self._q.put({"type": "status", "state": "connected"})
        self._q.put({"type": "welcome", "client_id": self.client_id, "sender_name": self._name,
                     "role": role, "timestamp": _now()})
        self._q.put({"type": "user_list", "users": users, "timestamp": _now()})
        while not self._stop.wait(self._interval * random.uniform(0.5, 1.5)):
            active = [b for b in BOTS if b[0] not in self._kicked]
            if not active:
                continue
            cid, name = random.choice(active)
            private = random.random() < 0.3  # sometimes a private (unicast) message
            self._q.put({"type": "message", "sender_id": cid, "sender_name": name,
                         "recipient_id": self.client_id if private else None,
                         "message": random.choice(BOT_LINES), "timestamp": _now()})
