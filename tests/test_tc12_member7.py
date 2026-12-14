"""Member 7 / Issue #9: TC-12 mixed broadcast, unicast, and disconnect.

This intentionally runs against a separate REAL TCP server process.
Run from the repository root:
    python -m unittest tests.test_tc12_member7 -v
"""

import platform
import threading
import time
from datetime import datetime
from pathlib import Path

from common.protocol import build_chat_message
from tests.test_functional import FunctionalBase


class TestTC12MixedTraffic(FunctionalBase):
    """Verify unaffected recipients while traffic and a disconnect overlap."""

    def _collect_messages(self, peer, expected, timeout=5.0):
        messages = []
        deadline = time.monotonic() + timeout
        while not set(expected).issubset(messages) and time.monotonic() < deadline:
            event = peer.get(max(0.01, deadline - time.monotonic()))
            if event is None:
                break
            if event.get("type") == "message":
                messages.append(event["message"])
        self.assertTrue(set(expected).issubset(messages),
                        f"Expected {expected}, received {messages}")
        return messages

    def test_tc12_mixed_broadcast_unicast_disconnect(self):
        admin = self.login("admin")
        manager = self.login("manager1")
        private_target = self.login("manager2")
        departing = self.login("viewer1")
        self.settle()

        gate = threading.Barrier(4)
        thread_errors = []

        def run_together(action):
            try:
                gate.wait(timeout=5)
                action()
            except Exception as error:
                thread_errors.append(repr(error))

        workers = [
            threading.Thread(target=run_together, args=(
                lambda: admin.send(build_chat_message("TC12-BROADCAST")),
            )),
            threading.Thread(target=run_together, args=(
                lambda: manager.send(build_chat_message(
                    "TC12-PRIVATE", recipient_id=private_target.client_id
                )),
            )),
            threading.Thread(target=run_together, args=(departing.sock.close,)),
        ]
        for worker in workers:
            worker.start()
        gate.wait(timeout=5)
        for worker in workers:
            worker.join(timeout=5)
        self.assertFalse(thread_errors, f"Concurrent action errors: {thread_errors}")
        self.assertTrue(all(not worker.is_alive() for worker in workers),
                        "At least one action thread did not finish")

        # The unaffected target must receive BOTH messages, once each.
        target_messages = self._collect_messages(
            private_target, {"TC12-BROADCAST", "TC12-PRIVATE"}
        )
        target_messages += [event["message"] for event in private_target.drain(0.3)
                            if event.get("type") == "message"]
        self.assertEqual(target_messages.count("TC12-BROADCAST"), 1)
        self.assertEqual(target_messages.count("TC12-PRIVATE"), 1)

        # The other sender receives the broadcast but not its own unicast.
        manager_messages = self._collect_messages(manager, {"TC12-BROADCAST"})
        self.assertEqual(manager_messages.count("TC12-BROADCAST"), 1)

        # A follow-up broadcast proves communication survives the disconnect.
        private_target.send(build_chat_message("TC12-AFTER"))

        # Collect admin's actual events (do not discard possible leaked messages).
        admin_events = []
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            event = admin.get(max(0.01, deadline - time.monotonic()))
            if event is None:
                break
            admin_events.append(event)
            got_marker = any(e.get("type") == "message" and
                             e.get("message") == "TC12-AFTER" for e in admin_events)
            got_leave = any(e.get("type") == "system" and
                            e.get("event") == "left" and
                            e.get("client_id") == departing.client_id
                            for e in admin_events)
            if got_marker and got_leave:
                break
        admin_events += admin.drain(0.3)
        admin_messages = [e["message"] for e in admin_events
                          if e.get("type") == "message"]
        self.assertEqual(admin_messages, ["TC12-AFTER"],
                         f"Unexpected broadcast echo or private-message leak: {admin_messages}")
        self.assertTrue(any(e.get("type") == "system" and
                            e.get("event") == "left" and
                            e.get("client_id") == departing.client_id
                            for e in admin_events),
                        "Admin did not observe departed viewer")
        self.assertEqual(self._collect_messages(manager, {"TC12-AFTER"}),
                         ["TC12-AFTER"])

        evidence = Path(__file__).resolve().parents[1] / "docs" / "test-evidence"
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "TC-12_mixed_operations_member7_observed.log").write_text(
            "Member 7 - Canonical TC-12: PASS\n"
            f"Date: {datetime.now().isoformat(timespec='seconds')}\n"
            f"OS: {platform.platform()}\n"
            "Network: local TCP 127.0.0.1, real server subprocess, 4 clients\n"
            "Concurrent actions: admin broadcast, manager1->manager2 unicast, viewer1 disconnect\n"
            "Observed: manager2 received 1 broadcast and 1 private message; "
            "manager1 received broadcast; admin received no echo or private leak; "
            "viewer1 left event observed; manager2 follow-up broadcast reached others.\n",
            encoding="utf-8",
        )
