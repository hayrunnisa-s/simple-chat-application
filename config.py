"""Shared configuration defaults for Simple Chat Application (COME413 Phase II).

Avoid hardcoding personal paths or machine-specific IP addresses in module code.
All network and framing defaults are centralized here.
"""

DEFAULT_HOST: str = "127.0.0.1"
DEFAULT_PORT: int = 5000

ENCODING: str = "utf-8"
FRAME_DELIMITER: str = "\n"
FRAME_DELIMITER_BYTES: bytes = b"\n"

RECV_BUFFER_SIZE: int = 4096
MAX_LINE_BYTES: int = 16384
MAX_MESSAGE_LENGTH: int = 2000
MAX_USERNAME_LENGTH: int = 32

CONNECT_TIMEOUT_SECONDS: float = 5.0
SOCKET_TIMEOUT_SECONDS: float = 1.0
GUI_POLL_INTERVAL_MS: int = 50
