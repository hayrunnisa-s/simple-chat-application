"""GUI tests (Member 5). Pure helpers always run; widget tests need a display."""

import queue
import unittest

from client import gui
from client.gui import EVERYONE_ID, conversation_key, format_user_label

try:
    import tkinter as tk
    _root = tk.Tk()
    _root.destroy()
    HAS_DISPLAY = True
except Exception:  # no $DISPLAY / no Tk
    HAS_DISPLAY = False


class RecordingNetwork:
    """Same public API as client.network.ClientNetwork, records every call."""

    def __init__(self, event_queue):
        self.q = event_queue
        self.calls = []

    def connect(self, username, password, host=None, port=None):
        self.calls.append(("connect", host, port, username, password))
        return True

    def send_chat_message(self, message, recipient_id=None):
        self.calls.append(("send", message, recipient_id))
        return True

    def send_kick(self, target_id, reason=None):
        self.calls.append(("kick", target_id))
        return True

    def disconnect(self):
        self.calls.append(("disconnect",))


USERS = [{"client_id": "client-1", "sender_name": "Me", "role": "manager"},
         {"client_id": "client-2", "sender_name": "Bob", "role": "manager"},
         {"client_id": "client-3", "sender_name": "Alice", "role": "viewer"}]


def msg(sender_id, name, text, recipient_id=None):
    return {"type": "message", "sender_id": sender_id, "sender_name": name,
            "recipient_id": recipient_id, "message": text}


class TestHelpers(unittest.TestCase):
    def test_conversation_key(self):
        self.assertEqual(conversation_key(msg("client-2", "Bob", "hi"), "client-1"), EVERYONE_ID)
        self.assertEqual(conversation_key(msg("client-2", "Bob", "hi", "client-1"), "client-1"), "client-2")

    def test_user_label(self):
        self.assertEqual(format_user_label(USERS[1]), "Bob (client-2)")
        self.assertEqual(format_user_label({"client_id": "c", "username": "Old"}), "Old (c)")

    def test_format_time(self):
        self.assertRegex(gui.format_time("garbage"), r"^\d\d:\d\d$")
        self.assertRegex(gui.format_time("2026-12-06T22:00:00Z"), r"^\d\d:\d\d$")

    def test_name_color_and_shapes(self):
        self.assertEqual(gui.name_color("client-2"), gui.name_color("client-2"))
        self.assertEqual(len(gui.rounded_rect_points(0, 0, 10, 10, 4)), 24)

    def test_fallback_validators(self):
        self.assertEqual(gui._fallback_username("  Ali "), "Ali")
        self.assertEqual(gui._fallback_host_port("127.0.0.1", "5000"), ("127.0.0.1", 5000))
        for bad in ("", " ", "x" * 33):
            with self.assertRaises(ValueError):
                gui._fallback_username(bad)
        for port in ("abc", "0", "70000"):
            with self.assertRaises(ValueError):
                gui._fallback_host_port("h", port)


@unittest.skipUnless(HAS_DISPLAY, "Tk display not available")
class TestChatApp(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = gui.ChatApp(self.root, RecordingNetwork)
        self.app._spawn = lambda func, *a, **kw: func(*a, **kw)  # run network calls inline
        self.net = self.app.network

    def tearDown(self):
        self.app.on_close()

    def feed(self, *events):
        for ev in events:
            self.app.events.put(ev)
        self.app.poll_queue()

    def login(self, role="manager"):
        self.app.username_var.set("Me")
        self.app.password_var.set("secret")
        self.app.on_connect()
        self.feed({"type": "status", "state": "connecting"}, {"type": "status", "state": "connected"},
                  {"type": "welcome", "client_id": "client-1", "sender_name": "Me", "role": role},
                  {"type": "user_list", "users": USERS})

    def send(self, text):
        self.app.message_var.set(text)
        self.app.on_send()

    def test_connect_validates_input(self):
        self.app.username_var.set("   ")
        self.app.password_var.set("secret")
        self.app.on_connect()
        self.app.username_var.set("Me")
        self.app.password_var.set("")
        self.app.on_connect()
        self.assertEqual(self.net.calls, [])
        self.assertTrue(self.app.connect_error.cget("text"))

    def test_password_is_masked_and_cleared(self):
        self.login()
        entries = [w for w in self.app.connect_frame.winfo_children()[0].winfo_children()
                   if isinstance(w, gui.ttk.Entry) and str(w.cget("textvariable")) == str(self.app.password_var)]
        self.assertEqual(entries[0].cget("show"), "*")
        self.assertEqual(self.app.password_var.get(), "")
        self.assertIn("manager", self.app.me_label.cget("text"))

    def test_conversation_per_user_without_self(self):
        self.login()
        self.assertEqual(self.net.calls[0], ("connect", "127.0.0.1", 5000, "Me", "secret"))
        self.assertEqual(self.app.client_id, "client-1")
        self.assertEqual(set(self.app.conversations), {EVERYONE_ID, "client-2", "client-3"})
        self.assertEqual(self.app.active_id, EVERYONE_ID)

    def test_everyone_is_broadcast_private_is_unicast(self):
        self.login()
        self.send("hi all")
        self.app.select_conversation("client-2")
        self.send("hi bob")
        self.assertIn(("send", "hi all", None), self.net.calls)
        self.assertIn(("send", "hi bob", "client-2"), self.net.calls)
        self.assertIn("You: hi all", self.app.conversation_text(EVERYONE_ID))
        self.assertNotIn("hi bob", self.app.conversation_text(EVERYONE_ID))
        self.assertIn("You: hi bob", self.app.conversation_text("client-2"))
        self.assertEqual(self.app.message_var.get(), "")

    def test_histories_are_separate(self):
        self.login()
        self.feed(msg("client-2", "Bob", "from bob", "client-1"),
                  msg("client-3", "Alice", "from alice", "client-1"),
                  msg("client-3", "Alice", "to all"))
        self.assertEqual(self.app.conversation_text("client-2"), "Bob (client-2): from bob")
        self.assertEqual(self.app.conversation_text("client-3"), "Alice (client-3): from alice")
        self.assertIn("to all", self.app.conversation_text(EVERYONE_ID))

    def test_unread_and_preview(self):
        self.login()
        self.feed(msg("client-2", "Bob", "one", "client-1"), msg("client-2", "Bob", "two", "client-1"))
        bob = self.app.conversations["client-2"]
        self.assertEqual((bob.unread, bob.preview), (2, "two"))
        self.assertEqual(self.app.visible_conversations()[1].conv_id, "client-2")  # most recent first
        self.app.select_conversation("client-2")
        self.assertEqual(bob.unread, 0)
        self.feed(msg("client-2", "Bob", "three", "client-1"))
        self.assertEqual(bob.unread, 0)  # active conversation does not count as unread

    def test_user_leaves_keeps_history_offline(self):
        self.login()
        self.feed(msg("client-2", "Bob", "bye", "client-1"))
        self.app.select_conversation("client-2")
        self.feed({"type": "user_list", "users": USERS[:1]})
        self.assertFalse(self.app.conversations["client-2"].online)
        self.assertNotIn("client-3", self.app.conversations)  # empty chat removed
        self.send("are you there?")
        self.assertNotIn(("send", "are you there?", "client-2"), self.net.calls)

    def test_empty_message_not_sent(self):
        self.login()
        self.send("   ")
        self.assertFalse([c for c in self.net.calls if c[0] == "send"])

    def test_non_closing_error_is_warning(self):
        self.login()
        self.feed({"type": "error", "code": "INVALID_RECIPIENT", "message": "offline"})
        self.assertEqual(self.app.client_id, "client-1")
        self.assertIn("INVALID_RECIPIENT", self.app.log_text())

    def test_closing_error_returns_to_connect_screen(self):
        self.login()
        self.feed({"type": "error", "code": "INVALID_USERNAME", "message": "bad"})
        self.assertIsNone(self.app.client_id)
        self.assertIn(("disconnect",), self.net.calls)
        self.assertIn("INVALID_USERNAME", self.app.connect_error.cget("text"))
        self.assertEqual(list(self.app.conversations), [EVERYONE_ID])

    def test_connection_lost(self):
        self.login()
        self.feed({"type": "local_error", "message": "Connection error: reset"},
                  {"type": "status", "state": "disconnected", "detail": "reset"})
        self.assertIsNone(self.app.client_id)
        self.assertTrue(self.app.connect_frame.winfo_manager())

    def test_auth_failed_stays_on_login(self):
        self.app.username_var.set("Me")
        self.app.password_var.set("wrong")
        self.app.on_connect()
        self.feed({"type": "status", "state": "connected"},
                  {"type": "error", "code": "AUTH_FAILED", "message": "Invalid username or password."},
                  {"type": "status", "state": "disconnected", "detail": "Server closed the connection."})
        self.assertIsNone(self.app.client_id)
        self.assertIn("AUTH_FAILED", self.app.connect_error.cget("text"))
        self.assertTrue(self.app.connect_btn.instate(["!disabled"]))

    def test_connect_refused_resets_login(self):
        self.app.username_var.set("Me")
        self.app.password_var.set("secret")
        self.app.on_connect()
        self.assertTrue(self.app.connect_btn.instate(["disabled"]))
        self.feed({"type": "local_error", "message": "Unable to connect: refused"},
                  {"type": "status", "state": "disconnected", "detail": "refused"})
        self.assertIn("Unable to connect", self.app.connect_error.cget("text"))
        self.assertTrue(self.app.connect_btn.instate(["!disabled"]))

    def test_viewer_is_read_only(self):
        self.login(role="viewer")
        self.assertTrue(self.app.send_btn.instate(["disabled"]))
        self.assertTrue(self.app.message_entry.instate(["disabled"]))
        self.send("hello")
        self.assertFalse([c for c in self.net.calls if c[0] == "send"])
        self.feed(msg("client-2", "Bob", "viewers can read"))
        self.assertIn("viewers can read", self.app.conversation_text(EVERYONE_ID))
        self.assertFalse(self.app.kick_btn.winfo_manager())

    def test_admin_can_kick_selected_user(self):
        self.login(role="administrator")
        self.assertTrue(self.app.kick_btn.winfo_manager())
        self.assertTrue(self.app.kick_btn.instate(["disabled"]))  # Everyone selected
        self.app.select_conversation("client-2")
        self.assertTrue(self.app.kick_btn.instate(["!disabled"]))
        self.app.on_kick()
        self.assertIn(("kick", "client-2"), self.net.calls)

    def test_manager_has_no_kick(self):
        self.login()
        self.app.select_conversation("client-2")
        self.app.on_kick()
        self.assertFalse(self.app.kick_btn.winfo_manager())
        self.assertNotIn(("kick", "client-2"), self.net.calls)

    def test_kicked_returns_to_login_with_reason(self):
        self.login()
        self.feed({"type": "system", "event": "kicked", "client_id": "client-1",
                   "message": "You were removed by the administrator."},
                  {"type": "status", "state": "disconnected", "detail": "Server closed the connection."})
        self.assertIsNone(self.app.client_id)
        self.assertIn("removed", self.app.connect_error.cget("text"))

    def test_theme_toggle_keeps_messages(self):
        self.login()
        self.feed(msg("client-2", "Bob", "hey"))
        self.app.toggle_theme()
        self.assertEqual(self.app.theme, "light")
        self.assertEqual(len(self.app.conversations[EVERYONE_ID].items), 2)  # join notice + message

    def test_enter_key_sends(self):
        self.login()
        self.app.message_var.set("via enter")
        self.root.deiconify()
        self.root.update()
        self.app.message_entry.focus_force()
        self.app.message_entry.event_generate("<Return>")
        self.root.update()
        self.assertIn(("send", "via enter", None), self.net.calls)

    def test_unknown_event_ignored(self):
        self.feed({"type": "whatever"}, {})


class TestFakeNetwork(unittest.TestCase):
    def test_connect_flow(self):
        from client.fake_network import ChatNetwork
        q = queue.Queue()
        net = ChatNetwork(q, chatter_interval=60)
        net.connect("Me", "pw", "127.0.0.1", 5000)
        events = [q.get(timeout=2) for _ in range(4)]
        self.assertEqual([e["type"] for e in events], ["status", "status", "welcome", "user_list"])
        self.assertEqual(events[2]["role"], "manager")
        self.assertIn("sender_name", events[3]["users"][0])
        net.send_chat_message("x", recipient_id="client-999")
        self.assertEqual(q.get(timeout=2)["code"], "INVALID_RECIPIENT")
        net.disconnect()
        self.assertEqual(q.get(timeout=2)["state"], "disconnected")


@unittest.skipUnless(HAS_DISPLAY, "Tk display not available")
class TestEndToEnd(unittest.TestCase):
    """Real ChatServer + real ClientNetwork + GUI (TC-10 style integration)."""

    def setUp(self):
        from server.server import ChatServer
        self.server = ChatServer("127.0.0.1", 0)
        self.server.start()
        self.port = self.server.address[1]
        self.root = tk.Tk()
        self.root.withdraw()
        self.apps = []

    def tearDown(self):
        try:
            for app in reversed(self.apps):  # Toplevels before the root window
                app.on_close()
        finally:
            self.server.stop()

    def make_app(self, user, password):
        app = gui.ChatApp(tk.Toplevel(self.root) if self.apps else self.root, gui._pick_network(False))
        app.username_var.set(user)
        app.password_var.set(password)
        app.port_var.set(str(self.port))
        app.on_connect()
        self.apps.append(app)
        return app

    def wait_for(self, cond, timeout=5.0):
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            for app in self.apps:
                app.poll_queue()
            self.root.update()
            if cond():
                return
            time.sleep(0.02)
        self.fail("condition not met in time")

    def test_broadcast_unicast_and_roles(self):
        admin = self.make_app("admin", "admin123")
        self.wait_for(lambda: admin.role == "administrator")
        viewer = self.make_app("viewer1", "viewer123")
        self.wait_for(lambda: viewer.role == "viewer" and viewer.client_id in admin.conversations)
        self.assertTrue(viewer.send_btn.instate(["disabled"]))

        admin.message_var.set("hello everyone")
        admin.on_send()
        self.wait_for(lambda: "hello everyone" in viewer.conversation_text(EVERYONE_ID))

        admin.select_conversation(viewer.client_id)
        admin.message_var.set("private hi")
        admin.on_send()
        self.wait_for(lambda: admin.client_id in viewer.conversations
                      and "private hi" in viewer.conversation_text(admin.client_id))
        self.assertNotIn("private hi", viewer.conversation_text(EVERYONE_ID))

        viewer_id = viewer.client_id
        admin.on_kick()
        self.wait_for(lambda: viewer.client_id is None)
        self.assertIn("removed", viewer.connect_error.cget("text").lower())
        self.wait_for(lambda: not admin.conversations[viewer_id].online)

    def test_wrong_password(self):
        app = self.make_app("admin", "nope")
        self.wait_for(lambda: "AUTH_FAILED" in app.connect_error.cget("text"))
        self.assertTrue(app.connect_btn.instate(["!disabled"]))


if __name__ == "__main__":
    unittest.main()
