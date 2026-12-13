from tests.test_functional import FunctionalBase
from common.protocol import build_chat_message


class TestTC05EmptyRecipient(FunctionalBase):

    def test_tc05_empty_recipient(self):
        admin = self.login("admin")
        manager = self.login("manager1")
        self.settle()

        # Send deliberately invalid raw JSON to the server.
        manager.sock.sendall(
            b'{"type":"message","message":"SHOULD_NOT_LEAK","recipient_id":""}\n'
        )

        error = manager.wait("error", timeout=3)
        self.assertIsNotNone(error)
        self.assertEqual(error["code"], "INVALID_RECIPIENT")

        # Verify invalid unicast did not become a broadcast.
        manager.send(build_chat_message("TC05_VALID_MARKER"))
        received = admin.wait("message", timeout=3)

        self.assertIsNotNone(received)
        self.assertEqual(received["message"], "TC05_VALID_MARKER")
