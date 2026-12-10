"""Shared configuration defaults for Simple Chat Application (COME413 Phase II).

Avoid hardcoding personal paths or machine-specific IP addresses in module code.
All network, framing, and in-memory RBAC demo account settings are centralized here.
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
MAX_PASSWORD_LENGTH: int = 64

CONNECT_TIMEOUT_SECONDS: float = 5.0
SOCKET_TIMEOUT_SECONDS: float = 1.0
GUI_POLL_INTERVAL_MS: int = 50

# Role-Based Access Control (RBAC) — Chapter 8 Network Security (Prof. Aburas update)
ALLOWED_ROLES: tuple[str, ...] = ("administrator", "manager", "viewer")

# In-memory salted SHA-256 demo account table (no plaintext passwords stored in code).
# Format: username -> {"role": str, "salt": str, "password_hash": sha256(f"{salt}:{password}")}
DEMO_ACCOUNTS: dict[str, dict[str, str]] = {
    "admin": {
        "role": "administrator",
        "salt": "salt_admin_01",
        "password_hash": "6b7d46ffecf1011c1387ee8a61e8f3537139224f78f935c6be0648309b8b0577",
    },
    "manager1": {
        "role": "manager",
        "salt": "salt_mgr_01",
        "password_hash": "233fa5882935052825e168a9d1252956c77ca381993c893cbc1f30475cf7bb5a",
    },
    "manager2": {
        "role": "manager",
        "salt": "salt_mgr_02",
        "password_hash": "71266f894de3d04751bb583ad1216911b615a3c12f6508a6ac6a0f39566bbe9c",
    },
    "viewer1": {
        "role": "viewer",
        "salt": "salt_view_01",
        "password_hash": "2596ba1b500f03095a013ae00b2d949ea36550c159599655f4b4b7880bfdf625",
    },
}
