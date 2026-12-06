"""Gate 1 smoke tests verifying Python 3 environment and repository imports."""

import importlib
import sys
import unittest


class TestGate1Environment(unittest.TestCase):
    """Verify required Python 3 standard libraries and project packages."""

    def test_python_version_is_3_10_or_newer(self) -> None:
        self.assertGreaterEqual(
            sys.version_info[:2],
            (3, 10),
            "Python 3.10+ is required for COME413 Phase II.",
        )

    def test_standard_libraries_available(self) -> None:
        required_modules = [
            "socket",
            "threading",
            "queue",
            "json",
            "datetime",
            "time",
            "logging",
            "tkinter",
        ]
        for module_name in required_modules:
            with self.subTest(module=module_name):
                self.assertIsNotNone(importlib.import_module(module_name))

    def test_project_packages_importable(self) -> None:
        project_modules = [
            "config",
            "common",
            "common.protocol",
            "common.validation",
            "server",
            "server.server",
            "server.client_handler",
            "server.router",
            "client",
            "client.network",
            "client.gui",
        ]
        for module_name in project_modules:
            with self.subTest(module=module_name):
                self.assertIsNotNone(importlib.import_module(module_name))


if __name__ == "__main__":
    unittest.main()
