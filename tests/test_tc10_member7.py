import threading
import time
import tkinter as tk
import unittest

from client import gui
from tests.test_gui import RecordingNetwork, HAS_DISPLAY


class DelayedNetwork(RecordingNetwork):
    def __init__(self, event_queue):
        super().__init__(event_queue)
        self.started = threading.Event()
        self.finished = threading.Event()

    def connect(self, username, password, host=None, port=None):
        self.started.set()
        try:
            time.sleep(2.0)
            return super().connect(username, password, host, port)
        finally:
            self.finished.set()


@unittest.skipUnless(HAS_DISPLAY, "Tk display not available")
class TestTC10Responsiveness(unittest.TestCase):

    def test_gui_remains_responsive_during_slow_connection(self):
        root = tk.Tk()
        root.withdraw()
        app = gui.ChatApp(root, DelayedNetwork)
        network = app.network

        try:
            app.username_var.set("Me")
            app.password_var.set("secret")

            heartbeat = []
            started_at = time.monotonic()

            root.after(
                100,
                lambda: heartbeat.append(time.monotonic())
            )

            # Use the real background-thread implementation of _spawn.
            app.on_connect()

            deadline = started_at + 1.2

            while not heartbeat and time.monotonic() < deadline:
                root.update()
                time.sleep(0.01)

            self.assertTrue(
                network.started.is_set(),
                "Delayed network connection did not start"
            )
            self.assertTrue(
                heartbeat,
                "Tkinter stopped processing events during network delay"
            )
            self.assertLess(
                heartbeat[0] - started_at,
                1.2,
                "GUI response took too long"
            )
            self.assertFalse(
                network.finished.is_set(),
                "Network delay was not active during the GUI check"
            )

            print("TC-10: GUI responded while network was delayed")

        finally:
            app.on_close()
            network.finished.wait(timeout=3)
