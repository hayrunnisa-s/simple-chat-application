from common.protocol import build_chat_message, build_kick
from tests.test_functional import FunctionalBase


class TestTC15Connections(FunctionalBase):

    def test_forbidden_kick_keeps_connections_open(self):
        admin = self.login("admin")
        manager = self.login("manager1")
        viewer = self.login("viewer1")
        self.settle()

        for actor in (manager, viewer):
            actor.send(build_kick(admin.client_id))
            error = actor.wait("error")
            self.assertIsNotNone(error)
            self.assertEqual(error["code"], "FORBIDDEN")

        manager.send(build_chat_message("TC15_MANAGER_ACTIVE"))
        self.assertEqual(
            self.message_text(admin), "TC15_MANAGER_ACTIVE"
        )
        self.assertEqual(
            self.message_text(viewer), "TC15_MANAGER_ACTIVE"
        )

        admin.send(build_chat_message("TC15_VIEWER_ACTIVE"))
        self.assertEqual(
            self.message_text(viewer), "TC15_VIEWER_ACTIVE"
        )
        self.assertEqual(
            self.message_text(manager), "TC15_VIEWER_ACTIVE"
        )
