"""Tkinter desktop GUI for the Simple Chat Application (Owner: Member 5).

Threading model (PROTOCOL_CONTRACT 6.2): the network layer runs on a background
thread and only pushes dicts into a ``queue.Queue``. This module runs entirely
on the Tk main thread and drains that queue with ``root.after(...)`` polling, so
widgets are never touched from another thread and the window never freezes.

Layout (standard library only, tkinter/ttk): a conversation list on the left
("Everyone" = broadcast channel, one private chat per online user = unicast)
and the selected conversation on the right. Each conversation keeps its own
history, unread counter and last-message preview. Dark/light theme, chat
bubbles (own right, others left), coloured names, timestamps, status dot.

Network layer: Member 4's ``client.network.ClientNetwork`` (real TCP). Its
``connect()`` blocks on the TCP handshake, so the GUI calls it from a short-lived
worker thread; every result still arrives through the event queue.

Security (contract v1.2): login asks for a password, the server-assigned role is
shown after ``welcome``, ``viewer`` is read-only and ``administrator`` can kick
the user of the open private chat.

Run:  python -m server.server       (start the server first)
      python -m client.gui          (real network)
      python -m client.gui --fake   (offline demo with client/fake_network.py)
"""

from __future__ import annotations

import argparse
import itertools
import queue
import sys
import threading
import tkinter as tk
from dataclasses import dataclass, field
from datetime import datetime, timezone
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable

import config

APP_TITLE = "Simple Chat"
EVERYONE_LABEL = "Everyone"
EVERYONE_ID = "__everyone__"
MAX_RENDERED_MESSAGES = 500
# Errors after which the server closes the socket -> back to the connect screen.
CLOSING_ERROR_CODES = frozenset({"AUTH_FAILED", "INVALID_USERNAME", "FRAME_TOO_LARGE"})
FATAL_LOCAL_ERRORS = frozenset({"CONNECT_FAILED", "CONNECTION_LOST"})
ROLE_VIEWER, ROLE_ADMIN = "viewer", "administrator"

THEMES = {
    "dark": {
        "bg": "#17191e", "surface": "#1f2229", "surface2": "#2a2e37", "hover": "#252931",
        "border": "#343944", "text": "#e7e9ee", "muted": "#8b93a3", "accent": "#4f7cff",
        "accent_hover": "#6a90ff", "on_accent": "#ffffff", "error": "#ff6b6b", "error_bg": "#3a2326",
        "ok": "#3ecf6e", "warn": "#f5b83d", "bad": "#ef5350",
    },
    "light": {
        "bg": "#eef1f5", "surface": "#ffffff", "surface2": "#e3e8f0", "hover": "#f1f3f7",
        "border": "#d5dae3", "text": "#1d2330", "muted": "#6b7486", "accent": "#2f62e8",
        "accent_hover": "#4a78f0", "on_accent": "#ffffff", "error": "#c62828", "error_bg": "#fde7e7",
        "ok": "#22a559", "warn": "#d99a14", "bad": "#d93636",
    },
}
NAME_COLORS = {
    "dark": ["#ff8a65", "#4dd0e1", "#aed581", "#f06292", "#ffd54f", "#9575cd", "#4db6ac", "#e57373"],
    "light": ["#d84315", "#00838f", "#558b2f", "#ad1457", "#b28704", "#5e35b1", "#00796b", "#c62828"],
}
STATE_COLOR_KEY = {"connected": "ok", "connecting": "warn", "reconnecting": "warn", "disconnected": "bad"}


# --------------------------------------------------------------------------- #
# Validation: use Member 2's helpers when implemented, otherwise local fallback.
# --------------------------------------------------------------------------- #
def _fallback_username(username: str) -> str:
    name = (username or "").strip()
    if not name:
        raise ValueError("Username cannot be empty.")
    if len(name) > config.MAX_USERNAME_LENGTH:
        raise ValueError(f"Username must be at most {config.MAX_USERNAME_LENGTH} characters.")
    return name


def _fallback_host_port(host: str, port: int | str) -> tuple[str, int]:
    host = (host or "").strip()
    if not host:
        raise ValueError("Host cannot be empty.")
    try:
        port_num = int(str(port).strip())
    except ValueError:
        raise ValueError("Port must be a number.") from None
    if not 1 <= port_num <= 65535:
        raise ValueError("Port must be between 1 and 65535.")
    return host, port_num


def _fallback_password(password: str) -> str:
    if not password:
        raise ValueError("Password cannot be empty.")
    if len(password) > config.MAX_PASSWORD_LENGTH:
        raise ValueError(f"Password must be at most {config.MAX_PASSWORD_LENGTH} characters.")
    return password


def _fallback_message_text(text: str) -> str:
    stripped = (text or "").strip()
    if not stripped:
        raise ValueError("Message cannot be empty.")
    if len(stripped) > config.MAX_MESSAGE_LENGTH:
        raise ValueError(f"Message must be at most {config.MAX_MESSAGE_LENGTH} characters.")
    return stripped


try:  # pragma: no cover - depends on Member 2's progress
    from common.validation import (validate_host_port, validate_message_text, validate_password,
                                   validate_username)
except ImportError:
    validate_username = _fallback_username
    validate_password = _fallback_password
    validate_host_port = _fallback_host_port
    validate_message_text = _fallback_message_text


def _check(func: Callable, *args):
    """Call a validator; return (value, None) or (None, error text)."""
    try:
        return func(*args), None
    except Exception as exc:  # ProtocolError subclasses ValueError, keep generic
        return None, getattr(exc, "message", None) or str(exc)


# --------------------------------------------------------------------------- #
# Pure helpers (unit-tested without a display)
# --------------------------------------------------------------------------- #
def user_name(user: dict) -> str:
    """Display name from a ``user_list`` entry (contract v1.2 uses ``sender_name``)."""
    return user.get("sender_name") or user.get("username") or "?"


def format_user_label(user: dict) -> str:
    return f"{user_name(user)} ({user.get('client_id', '?')})"


def conversation_key(message: dict, own_id: str | None) -> str:
    """Which conversation an incoming ``message`` belongs to.

    Broadcast (recipient_id null) -> Everyone; unicast to me -> chat with sender.
    """
    if message.get("recipient_id") is None:
        return EVERYONE_ID
    return message.get("sender_id") or EVERYONE_ID


def format_time(iso_ts: str | None) -> str:
    """ISO-8601 UTC -> local HH:MM; falls back to current local time."""
    try:
        dt = datetime.strptime(iso_ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        return dt.astimezone().strftime("%H:%M")
    except (TypeError, ValueError):
        return datetime.now().strftime("%H:%M")


def name_color(key: str, theme: str = "dark") -> str:
    """Stable colour per sender (no hash(): it is randomised per process)."""
    palette = NAME_COLORS[theme]
    return palette[sum(ord(c) for c in key or "?") % len(palette)]


def rounded_rect_points(x1: float, y1: float, x2: float, y2: float, r: float) -> list[float]:
    """Polygon points that draw a rounded rectangle with ``smooth=True``."""
    r = max(0.0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
            x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


def elide(text: str, font: tkfont.Font, max_px: int) -> str:
    """Shorten ``text`` with an ellipsis so it fits in ``max_px`` pixels."""
    text = " ".join(text.split())
    if font.measure(text) <= max_px:
        return text
    while text and font.measure(text + "…") > max_px:
        text = text[:-1]
    return text + "…"


_order = itertools.count(1)


@dataclass
class Conversation:
    conv_id: str
    title: str
    client_id: str | None  # None -> broadcast channel
    online: bool = True
    items: list[dict] = field(default_factory=list)
    unread: int = 0
    preview: str = ""
    last_time: str = ""
    order: int = 0

    def add(self, item: dict, preview: str) -> None:
        self.items.append(item)
        del self.items[:-MAX_RENDERED_MESSAGES]
        self.preview, self.last_time, self.order = preview, item["time"], next(_order)


def _bind_wheel(widget: tk.Widget, target: tk.Canvas) -> None:
    def on_wheel(event) -> None:
        if event.num == 4:
            step = -3
        elif event.num == 5:
            step = 3
        elif sys.platform == "darwin":
            step = -event.delta
        else:
            step = -int(event.delta / 40)
        target.yview_scroll(step, "units")
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        widget.bind(seq, on_wheel)


# --------------------------------------------------------------------------- #
# Chat view: bubbles of the selected conversation drawn on a Canvas
# --------------------------------------------------------------------------- #
class ChatView(tk.Canvas):
    PAD_X, PAD_Y, GAP, MARGIN, RADIUS = 12, 8, 6, 16, 14

    def __init__(self, master, app: "ChatApp") -> None:
        super().__init__(master, highlightthickness=0, borderwidth=0)
        self.app = app
        self.items: list[dict] = []
        self.empty_text = ""
        self._y = self.MARGIN
        self._last_width = 0
        self._redraw_job = None
        self.bind("<Configure>", self._on_resize)
        _bind_wheel(self, self)

    def show(self, items: list[dict], empty_text: str = "") -> None:
        self.items, self.empty_text = items, empty_text
        self.redraw()

    def append(self, item: dict) -> None:
        """``item`` was already appended to ``self.items`` (shared list)."""
        if len(self.items) <= 1 or len(self.items) >= MAX_RENDERED_MESSAGES:
            self.redraw()
        else:
            self._draw(item)
            self._finish()

    def redraw(self) -> None:
        self.delete("all")
        self._y = self.MARGIN
        if not self.items and self.empty_text:
            self.create_text(self._width() / 2, max(self.winfo_height(), 200) / 2, text=self.empty_text,
                             fill=self.app.colors["muted"], font=self.app.fonts["body"], justify="center")
        for item in self.items:
            self._draw(item)
        self._finish()

    def _finish(self) -> None:
        self.configure(scrollregion=(0, 0, self._width(), max(self._y + self.MARGIN, self.winfo_height())))
        self.yview_moveto(1.0)

    def _width(self) -> int:
        return max(self.winfo_width(), 320)

    def _on_resize(self, event) -> None:
        if abs(event.width - self._last_width) > 2:
            self._last_width = event.width
            if self._redraw_job:
                self.after_cancel(self._redraw_job)
            self._redraw_job = self.after(60, self.redraw)

    def _draw(self, item: dict) -> None:
        if item["kind"] in ("system", "error"):
            self._draw_notice(item)
        else:
            self._draw_bubble(item)

    def _draw_notice(self, item: dict) -> None:
        c, f = self.app.colors, self.app.fonts
        tag = f"n{id(item)}"
        is_error = item["kind"] == "error"
        tid = self.create_text(0, 0, text=f"{item['text']}  ·  {item['time']}", anchor="n",
                               fill=c["error"] if is_error else c["muted"], font=f["small"],
                               width=int(self._width() * 0.8), justify="center", tags=tag)
        x1, y1, x2, y2 = self.bbox(tid)
        w, h = x2 - x1 + 20, y2 - y1 + 8
        cx, top = self._width() / 2, self._y + 4
        self.coords(tid, cx, top + 4)
        rect = self.create_polygon(rounded_rect_points(cx - w / 2, top, cx + w / 2, top + h, h / 2),
                                   smooth=True, fill=c["error_bg"] if is_error else c["surface2"],
                                   outline="", tags=tag)
        self.tag_lower(rect, tid)
        self._y = top + h + self.GAP + 4

    def _draw_bubble(self, item: dict) -> None:
        c, f = self.app.colors, self.app.fonts
        own = item["kind"] == "own"
        tag = f"b{id(item)}"
        max_text = int(self._width() * 0.62) - 2 * self.PAD_X
        y = self._y + self.PAD_Y
        if not own and item.get("show_name"):  # names only matter in the group channel
            nid = self.create_text(0, y, anchor="nw", text=item["sender"], font=f["bold"],
                                   fill=name_color(item.get("sender_id") or item["sender"], self.app.theme),
                                   tags=tag)
            y = self.bbox(nid)[3] + 2
        bid = self.create_text(0, y, anchor="nw", text=item["text"], font=f["body"], width=max_text,
                               fill=c["on_accent"] if own else c["text"], tags=tag)
        y = self.bbox(bid)[3] + 3
        mid = self.create_text(0, y, anchor="nw", text=item["time"], font=f["small"],
                               fill="#dfe6ff" if own else c["muted"], tags=tag)
        x1, _, x2, y2 = self.bbox(tag)
        content_w = x2 - x1
        mx1, _, mx2, _ = self.bbox(mid)  # right-align the timestamp inside the bubble
        self.move(mid, content_w - (mx2 - mx1), 0)
        bw, bh = content_w + 2 * self.PAD_X, y2 - self._y + self.PAD_Y
        bx = self._width() - self.MARGIN - bw if own else self.MARGIN
        self.move(tag, bx + self.PAD_X, 0)
        rect = self.create_polygon(rounded_rect_points(bx, self._y, bx + bw, self._y + bh, self.RADIUS),
                                   smooth=True, fill=c["accent"] if own else c["surface2"],
                                   outline="" if own else c["border"], tags=tag)
        self.tag_lower(rect, tag)
        self._y += bh + self.GAP


# --------------------------------------------------------------------------- #
# Conversation list: rows drawn on a Canvas (avatar, name, preview, badge)
# --------------------------------------------------------------------------- #
class ConversationList(tk.Canvas):
    ROW_H, WIDTH = 66, 280

    def __init__(self, master, app: "ChatApp") -> None:
        super().__init__(master, width=self.WIDTH, highlightthickness=0, borderwidth=0)
        self.app = app
        self.rows: list[str] = []
        self._hover: str | None = None
        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda _e: self._set_hover(None))
        self.bind("<Button-1>", self._on_click)
        _bind_wheel(self, self)

    def _row_at(self, y: float) -> str | None:
        idx = int(self.canvasy(y) // self.ROW_H)
        return self.rows[idx] if 0 <= idx < len(self.rows) else None

    def _on_click(self, event) -> None:
        conv_id = self._row_at(event.y)
        if conv_id:
            self.app.select_conversation(conv_id)

    def _on_motion(self, event) -> None:
        self._set_hover(self._row_at(event.y))

    def _set_hover(self, conv_id: str | None) -> None:
        if conv_id != self._hover:
            self._hover = conv_id
            self.configure(cursor="hand2" if conv_id else "")
            self.redraw()

    def redraw(self) -> None:
        app, c, f = self.app, self.app.colors, self.app.fonts
        self.delete("all")
        self.rows = [conv.conv_id for conv in app.visible_conversations()]
        width = max(self.winfo_width(), self.WIDTH)
        for i, conv_id in enumerate(self.rows):
            conv = app.conversations[conv_id]
            top, bottom = i * self.ROW_H, (i + 1) * self.ROW_H
            active = conv_id == app.active_id
            if active or conv_id == self._hover:
                self.create_polygon(rounded_rect_points(8, top + 3, width - 8, bottom - 3, 10), smooth=True,
                                    fill=c["surface2"] if active else c["hover"], outline="")
            # avatar with online dot
            cx, cy, r = 36, top + self.ROW_H / 2, 20
            avatar = c["accent"] if conv.client_id is None else name_color(conv.client_id, app.theme)
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=avatar, outline="")
            self.create_text(cx, cy, text="#" if conv.client_id is None else conv.title[:1].upper(),
                             fill="#ffffff", font=f["header"])
            if conv.client_id is not None:
                dot = c["ok"] if conv.online else c["muted"]
                self.create_oval(cx + 9, cy + 9, cx + 19, cy + 19, fill=dot, outline=c["surface"], width=2)
            # name + time
            x, right = 66, width - 16
            time_w = f["small"].measure(conv.last_time)
            self.create_text(right, top + 17, text=conv.last_time, anchor="ne", font=f["small"],
                             fill=c["accent"] if conv.unread else c["muted"])
            self.create_text(x, top + 14, anchor="nw", font=f["bold_body"], fill=c["text"],
                             text=elide(conv.title, f["bold_body"], right - x - time_w - 8))
            # unread badge + preview
            badge_w = 0
            if conv.unread:
                label = str(conv.unread) if conv.unread < 100 else "99+"
                badge_w = max(20, f["badge"].measure(label) + 12)
                self.create_polygon(rounded_rect_points(right - badge_w, top + 36, right, top + 56, 10),
                                    smooth=True, fill=c["accent"], outline="")
                self.create_text(right - badge_w / 2, top + 46, text=label, fill=c["on_accent"], font=f["badge"])
            preview = conv.preview or ("Group chat with everyone" if conv.client_id is None
                                       else ("online" if conv.online else "offline"))
            self.create_text(x, top + 38, anchor="nw", font=f["small_body"],
                             fill=c["text"] if conv.unread else c["muted"],
                             text=elide(preview, f["small_body"], right - x - badge_w - 8))
        self.configure(scrollregion=(0, 0, width, max(len(self.rows) * self.ROW_H, self.winfo_height())))


# --------------------------------------------------------------------------- #
# Main application
# --------------------------------------------------------------------------- #
class ChatApp:
    def __init__(self, root: tk.Tk, network_factory: Callable[[queue.Queue], object],
                 poll_ms: int = config.GUI_POLL_INTERVAL_MS, theme: str = "dark") -> None:
        self.root = root
        self.events: queue.Queue = queue.Queue()
        self.network = network_factory(self.events)
        self.poll_ms = poll_ms
        self.client_id: str | None = None
        self.username = ""
        self.role: str | None = None
        self._pending_error = ""  # reason shown on the login screen after a disconnect
        self.users: list[dict] = []
        self.conversations: dict[str, Conversation] = {}
        self.active_id = EVERYONE_ID
        self.transcript: list[str] = []
        self.theme = theme
        self.colors = THEMES[theme]
        self._focused = True
        self._bg_unread = 0
        self._closing = False
        self._poll_job = ""

        root.title(APP_TITLE)
        root.geometry("980x640")
        root.minsize(760, 480)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.bind("<FocusIn>", self._on_focus_in)
        root.bind("<FocusOut>", lambda _e: setattr(self, "_focused", False))
        self._init_fonts()
        self.style = ttk.Style(root)
        self.style.theme_use("clam")
        self._reset_conversations()
        self._build_status_bar()
        self._build_connect_screen()
        self._build_chat_screen()
        self.apply_theme(theme)
        self.show_connect_screen()
        self.set_status("Not connected", "disconnected")
        self._poll_job = root.after(self.poll_ms, self.poll_queue)

    # ---- theme ----------------------------------------------------------- #
    def _init_fonts(self) -> None:
        family = tkfont.nametofont("TkDefaultFont").actual("family")
        self.fonts = {
            "body": tkfont.Font(family=family, size=11),
            "bold_body": tkfont.Font(family=family, size=11, weight="bold"),
            "small_body": tkfont.Font(family=family, size=10),
            "bold": tkfont.Font(family=family, size=10, weight="bold"),
            "small": tkfont.Font(family=family, size=9),
            "badge": tkfont.Font(family=family, size=9, weight="bold"),
            "title": tkfont.Font(family=family, size=20, weight="bold"),
            "header": tkfont.Font(family=family, size=13, weight="bold"),
        }

    def apply_theme(self, theme: str) -> None:
        self.theme, c = theme, THEMES[theme]
        self.colors = c
        s, f = self.style, self.fonts
        self.root.configure(bg=c["bg"])
        s.configure(".", background=c["bg"], foreground=c["text"], font=f["body"],
                    bordercolor=c["border"], focuscolor=c["accent"])
        s.configure("TFrame", background=c["bg"])
        s.configure("Surface.TFrame", background=c["surface"])
        s.configure("TLabel", background=c["bg"], foreground=c["text"])
        s.configure("Muted.TLabel", background=c["surface"], foreground=c["muted"], font=f["small"])
        s.configure("Title.TLabel", background=c["surface"], foreground=c["text"], font=f["title"])
        s.configure("Header.TLabel", background=c["surface"], foreground=c["text"], font=f["header"])
        s.configure("Error.TLabel", background=c["surface"], foreground=c["error"], font=f["small"])
        s.configure("Status.TLabel", background=c["surface"], foreground=c["muted"], font=f["small"])
        s.configure("TButton", background=c["surface2"], foreground=c["text"], borderwidth=0,
                    padding=(12, 6), relief="flat")
        s.map("TButton", background=[("active", c["border"]), ("disabled", c["surface2"])],
              foreground=[("disabled", c["muted"])])
        s.configure("Accent.TButton", background=c["accent"], foreground=c["on_accent"],
                    font=f["bold"], padding=(16, 8))
        s.map("Accent.TButton", background=[("active", c["accent_hover"]), ("disabled", c["border"])],
              foreground=[("disabled", c["muted"])])
        s.configure("Ghost.TButton", background=c["surface"], foreground=c["muted"], padding=(8, 4))
        s.map("Ghost.TButton", background=[("active", c["surface2"])], foreground=[("active", c["text"])])
        s.configure("TEntry", fieldbackground=c["surface2"], foreground=c["text"], insertcolor=c["text"],
                    bordercolor=c["border"], lightcolor=c["surface2"], darkcolor=c["surface2"], padding=7)
        s.map("TEntry", bordercolor=[("focus", c["accent"])], lightcolor=[("focus", c["accent"])],
              fieldbackground=[("disabled", c["surface"])], foreground=[("disabled", c["muted"])])
        s.configure("Vertical.TScrollbar", background=c["surface2"], troughcolor=c["bg"], bordercolor=c["bg"],
                    arrowcolor=c["muted"], lightcolor=c["surface2"], darkcolor=c["surface2"])
        self.chat_view.configure(bg=c["bg"])
        self.conv_list.configure(bg=c["surface"])
        self.avatar.configure(bg=c["surface"])
        self.status_dot.configure(bg=c["surface"])
        self._paint_dot()
        self.theme_btn.configure(text="Light mode" if theme == "dark" else "Dark mode")
        self._refresh_header()
        self.conv_list.redraw()
        self.chat_view.redraw()

    def toggle_theme(self) -> None:
        self.apply_theme("light" if self.theme == "dark" else "dark")

    # ---- layout ---------------------------------------------------------- #
    def _build_status_bar(self) -> None:
        bar = ttk.Frame(self.root, style="Surface.TFrame", padding=(10, 4))
        bar.pack(side="bottom", fill="x")
        self.status_dot = tk.Canvas(bar, width=14, height=14, highlightthickness=0, bd=0)
        self.status_dot.pack(side="left", padx=(0, 6))
        self._dot = self.status_dot.create_oval(2, 2, 13, 13, outline="")
        self._dot_state = "disconnected"
        self.status_var = tk.StringVar()
        ttk.Label(bar, textvariable=self.status_var, style="Status.TLabel").pack(side="left")
        self.theme_btn = ttk.Button(bar, text="", style="Ghost.TButton", command=self.toggle_theme)
        self.theme_btn.pack(side="right")

    def _build_connect_screen(self) -> None:
        outer = self.connect_frame = ttk.Frame(self.root)
        card = ttk.Frame(outer, style="Surface.TFrame", padding=(36, 30))
        card.place(relx=0.5, rely=0.45, anchor="center")
        ttk.Label(card, text=APP_TITLE, style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(card, text="Connect to a chat server to start messaging.",
                  style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(2, 18))
        self.username_var = tk.StringVar()
        self.host_var = tk.StringVar(value=config.DEFAULT_HOST)
        self.port_var = tk.StringVar(value=str(config.DEFAULT_PORT))
        row = 2
        self.password_var = tk.StringVar()
        for text, var in (("Username", self.username_var), ("Password", self.password_var),
                          ("Server host", self.host_var), ("Port", self.port_var)):
            ttk.Label(card, text=text.upper(), style="Muted.TLabel").grid(row=row, column=0, sticky="w")
            entry = ttk.Entry(card, textvariable=var, width=34, font=self.fonts["body"],
                              show="*" if var is self.password_var else "")
            entry.grid(row=row + 1, column=0, sticky="ew", pady=(2, 10))
            entry.bind("<Return>", lambda _e: self.on_connect())
            if var is self.username_var:
                self.username_entry = entry
            row += 2
        self.connect_btn = ttk.Button(card, text="Connect", style="Accent.TButton", command=self.on_connect)
        self.connect_btn.grid(row=row, column=0, sticky="ew", pady=(8, 6))
        self.connect_error = ttk.Label(card, text="", style="Error.TLabel", wraplength=300)
        self.connect_error.grid(row=row + 1, column=0, sticky="w")

    def _build_chat_screen(self) -> None:
        f = self.chat_frame = ttk.Frame(self.root)
        f.columnconfigure(1, weight=1)
        f.rowconfigure(0, weight=1)

        # left: "Chats" header, conversation list, signed-in footer
        side = ttk.Frame(f, style="Surface.TFrame")
        side.grid(row=0, column=0, sticky="nsw", padx=(0, 1))
        side.rowconfigure(1, weight=1)
        top = ttk.Frame(side, style="Surface.TFrame", padding=(16, 12, 10, 8))
        top.grid(row=0, column=0, sticky="ew")
        ttk.Label(top, text="Chats", style="Header.TLabel").pack(side="left")
        ttk.Button(top, text="Disconnect", style="Ghost.TButton", command=self.on_disconnect).pack(side="right")
        self.conv_list = ConversationList(side, self)
        self.conv_list.grid(row=1, column=0, sticky="ns")
        self.me_label = ttk.Label(side, text="", style="Muted.TLabel", padding=(16, 6, 0, 8))
        self.me_label.grid(row=2, column=0, sticky="w")

        # right: conversation header, messages, composer
        main = ttk.Frame(f)
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)
        header = ttk.Frame(main, style="Surface.TFrame", padding=(14, 8))
        header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 1))
        self.avatar = tk.Canvas(header, width=38, height=38, highlightthickness=0, bd=0)
        self.avatar.pack(side="left", padx=(0, 10))
        titles = ttk.Frame(header, style="Surface.TFrame")
        titles.pack(side="left")
        self.chat_title = ttk.Label(titles, text="", style="Header.TLabel")
        self.chat_title.pack(anchor="w")
        self.chat_subtitle = ttk.Label(titles, text="", style="Muted.TLabel")
        self.chat_subtitle.pack(anchor="w")
        # administrator only: kick the user of the open private chat
        self.kick_btn = ttk.Button(header, text="Kick", style="Ghost.TButton", command=self.on_kick)

        self.chat_view = ChatView(main, self)
        self.chat_view.grid(row=1, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(main, command=self.chat_view.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        self.chat_view.configure(yscrollcommand=scroll.set)

        composer = ttk.Frame(main, style="Surface.TFrame", padding=(12, 10))
        composer.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(1, 0))
        composer.columnconfigure(0, weight=1)
        self.message_var = tk.StringVar()
        self.message_entry = ttk.Entry(composer, textvariable=self.message_var, font=self.fonts["body"])
        self.message_entry.grid(row=0, column=0, sticky="ew")
        self.message_entry.bind("<Return>", lambda _e: self.on_send())
        self.message_entry.bind("<KP_Enter>", lambda _e: self.on_send())
        self.send_btn = ttk.Button(composer, text="Send", style="Accent.TButton", command=self.on_send)
        self.send_btn.grid(row=0, column=1, padx=(8, 0))
        self.counter_label = ttk.Label(composer, text="", style="Muted.TLabel")
        self.counter_label.grid(row=1, column=0, sticky="e", pady=(2, 0))
        self.message_var.trace_add("write", lambda *_: self._update_counter())
        self._update_counter()
        # Ctrl+Up / Ctrl+Down switch conversations
        self.root.bind("<Control-Up>", lambda _e: self._cycle_conversation(-1))
        self.root.bind("<Control-Down>", lambda _e: self._cycle_conversation(1))

    def show_connect_screen(self, error: str = "") -> None:
        self.chat_frame.pack_forget()
        self.connect_frame.pack(fill="both", expand=True)
        self.connect_btn.state(["!disabled"])
        self.connect_btn.configure(text="Connect")
        self.connect_error.config(text=error)
        self.username_entry.focus_set()

    def show_chat_screen(self) -> None:
        self.connect_frame.pack_forget()
        self.chat_frame.pack(fill="both", expand=True)
        self.message_entry.focus_set()

    # ---- conversations --------------------------------------------------- #
    def _reset_conversations(self) -> None:
        self.conversations = {EVERYONE_ID: Conversation(EVERYONE_ID, EVERYONE_LABEL, None)}
        self.active_id = EVERYONE_ID

    def visible_conversations(self) -> list[Conversation]:
        """Everyone pinned first, then private chats by latest activity."""
        others = [c for cid, c in self.conversations.items() if cid != EVERYONE_ID]
        others.sort(key=lambda c: (-c.order, not c.online, c.title.lower()))
        return [self.conversations[EVERYONE_ID], *others]

    @property
    def active(self) -> Conversation:
        return self.conversations[self.active_id]

    def select_conversation(self, conv_id: str) -> None:
        if conv_id not in self.conversations:
            return
        self.active_id = conv_id
        self.active.unread = 0
        self._update_title()
        self._refresh_header()
        self.chat_view.show(self.active.items, self._empty_text(self.active))
        self.conv_list.redraw()
        self.message_entry.focus_set()

    def _cycle_conversation(self, step: int) -> None:
        ids = [c.conv_id for c in self.visible_conversations()]
        self.select_conversation(ids[(ids.index(self.active_id) + step) % len(ids)])

    def _ensure_private(self, client_id: str, name: str) -> Conversation:
        conv = self.conversations.get(client_id)
        if conv is None:
            conv = self.conversations[client_id] = Conversation(client_id, name, client_id)
        elif name and name != "?":
            conv.title = name
        return conv

    @staticmethod
    def _empty_text(conv: Conversation) -> str:
        if conv.client_id is None:
            return "Messages here go to everyone online."
        return f"No messages with {conv.title} yet.\nMessages here are private."

    def _refresh_header(self) -> None:
        conv, c = self.active, self.colors
        self.chat_title.config(text=conv.title)
        if conv.client_id is None:
            online = len([u for u in self.users if u.get("client_id") != self.client_id])
            sub = f"Broadcast · {online} other{'s' if online != 1 else ''} online"
        else:
            sub = f"Private · {conv.client_id} · {'online' if conv.online else 'offline'}"
        self.chat_subtitle.config(text=sub)
        self.avatar.delete("all")
        fill = c["accent"] if conv.client_id is None else name_color(conv.client_id, self.theme)
        self.avatar.create_oval(1, 1, 37, 37, fill=fill, outline="")
        self.avatar.create_text(19, 19, text="#" if conv.client_id is None else conv.title[:1].upper(),
                                fill="#ffffff", font=self.fonts["header"])
        can_send = self.client_id is not None and conv.online and self.role != ROLE_VIEWER
        for widget in (self.message_entry, self.send_btn):
            widget.state(["!disabled"] if can_send else ["disabled"])
        self._update_counter()
        if self.role == ROLE_ADMIN:
            self.kick_btn.pack(side="right")
            can_kick = conv.client_id is not None and conv.online
            self.kick_btn.state(["!disabled"] if can_kick else ["disabled"])
        else:
            self.kick_btn.pack_forget()

    def _post(self, conv: Conversation, item: dict, preview: str, transcript_line: str,
              count_unread: bool = False) -> None:
        conv.add(item, preview)
        self.transcript.append(f"[{item['time']}] {transcript_line}")
        if conv.conv_id == self.active_id:
            self.chat_view.append(item)
        elif count_unread:
            conv.unread += 1
        if count_unread and not self._focused:
            self._bg_unread += 1
        self._update_title()
        self.conv_list.redraw()

    # ---- user actions ---------------------------------------------------- #
    def on_connect(self) -> None:
        if self.connect_btn.instate(["disabled"]):
            return  # already connecting
        name, err = _check(validate_username, self.username_var.get())
        if err is None:
            password, err = _check(validate_password, self.password_var.get())
        if err is None:
            host_port, err = _check(validate_host_port, self.host_var.get(), self.port_var.get())
        if err:
            self.connect_error.config(text=err)
            return
        host, port = host_port
        self.username = name
        self._pending_error = ""
        self.connect_error.config(text="")
        self.connect_btn.state(["disabled"])
        self.connect_btn.configure(text="Connecting...")
        self.set_status(f"Connecting to {host}:{port}...", "connecting")
        # connect() blocks on the TCP handshake: never run it on the Tk thread.
        self._spawn(self.network.connect, username=name, password=password, host=host, port=port)

    def on_send(self) -> None:
        if self.client_id is None:
            self.set_status("Not connected.")
            return
        conv = self.active
        if not conv.online:
            self.set_status(f"{conv.title} is offline.")
            return
        if self.role == ROLE_VIEWER:
            self.set_status("Viewer accounts are read-only.")
            return
        text, err = _check(validate_message_text, self.message_var.get())
        if err:
            if self.message_var.get().strip():  # silent on empty input
                self.set_status(err)
            return
        if self.network.send_chat_message(text, recipient_id=conv.client_id) is False:  # None -> broadcast
            return  # the network layer already queued a local_error
        # Server does not echo our own message back, so show it locally.
        target = EVERYONE_LABEL if conv.client_id is None else f"{conv.title} ({conv.client_id})"
        self._post(conv, {"kind": "own", "sender": "You", "text": text, "time": format_time(None)},
                   f"You: {text}", f"You -> {target}: {text}")
        self.message_var.set("")

    def on_kick(self) -> None:
        conv = self.active
        if self.role != ROLE_ADMIN or conv.client_id is None or not conv.online:
            return
        if self.network.send_kick(conv.client_id, reason="Removed by administrator") is not False:
            self.set_status(f"Kick requested for {conv.title} ({conv.client_id})")

    def on_disconnect(self) -> None:
        self._spawn(self.network.disconnect)
        self._end_session()
        self.show_connect_screen()
        self.set_status("Disconnected", "disconnected")

    def on_close(self) -> None:
        self._closing = True
        try:
            self.network.disconnect()
        finally:
            self.root.after_cancel(self._poll_job)
            if self.chat_view._redraw_job:
                self.chat_view.after_cancel(self.chat_view._redraw_job)
            self.root.destroy()

    @staticmethod
    def _spawn(func: Callable, *args, **kwargs) -> None:
        """Run a blocking network call off the Tk thread (tests replace this)."""
        threading.Thread(target=func, args=args, kwargs=kwargs, daemon=True).start()

    def _on_focus_in(self, _event=None) -> None:
        self._focused = True
        self._bg_unread = 0
        self._update_title()

    # ---- queue polling (main thread only) -------------------------------- #
    def poll_queue(self) -> None:
        try:
            while True:
                self.handle_event(self.events.get_nowait())
        except queue.Empty:
            pass
        if not self._closing:
            self.root.after_cancel(self._poll_job)  # no duplicate loops if called manually
            self._poll_job = self.root.after(self.poll_ms, self.poll_queue)

    def handle_event(self, event: dict) -> None:
        handler = getattr(self, f"_on_{event.get('type')}", None)
        if handler is None:
            return  # unknown/ignored event type, never crash the GUI
        handler(event)

    def _on_status(self, ev: dict) -> None:
        state, detail = ev.get("state", ""), ev.get("detail", "")
        self.set_status(state.capitalize() + (f" - {detail}" if detail else ""), state)
        if state != "disconnected":
            return
        reason = self._pending_error or detail or "Connection closed."
        if self.client_id is not None:  # connection dropped during a session
            self._end_session()
            self.show_connect_screen(reason)
        elif self.connect_btn.instate(["disabled"]):  # failed while connecting / logging in
            self.show_connect_screen(reason)
        self._pending_error = ""

    def _on_welcome(self, ev: dict) -> None:
        self.client_id = ev.get("client_id")
        self.username = ev.get("sender_name") or self.username
        self.role = ev.get("role")
        role = f" · {self.role}" if self.role else ""
        self.me_label.config(text=f"Signed in as {self.username} ({self.client_id}){role}")
        self.password_var.set("")
        self.transcript.clear()
        self._reset_conversations()
        self.show_chat_screen()
        self.set_status(f"Connected as {self.username} ({self.role or self.client_id})", "connected")
        self._post(self.conversations[EVERYONE_ID],
                   {"kind": "system", "text": "You joined the chat", "time": format_time(ev.get("timestamp"))},
                   "You joined the chat", "* You joined the chat")
        self.select_conversation(EVERYONE_ID)

    def _on_user_list(self, ev: dict) -> None:
        self.users = list(ev.get("users") or [])
        online = {u.get("client_id"): user_name(u) for u in self.users
                  if u.get("client_id") and u.get("client_id") != self.client_id}
        for cid, name in online.items():
            self._ensure_private(cid, name).online = True
        for cid, conv in list(self.conversations.items()):
            if cid != EVERYONE_ID and cid not in online:
                if conv.items:
                    conv.online = False  # keep history, show as offline
                else:
                    del self.conversations[cid]
        if self.active_id not in self.conversations:
            self.select_conversation(EVERYONE_ID)
        self._refresh_header()
        self.conv_list.redraw()

    def _on_message(self, ev: dict) -> None:
        name, sid = ev.get("sender_name", "?"), ev.get("sender_id", "?")
        text = ev.get("message", "")
        key = conversation_key(ev, self.client_id)
        if key == EVERYONE_ID:
            conv, preview, line = self.conversations[EVERYONE_ID], f"{name}: {text}", f"{name} ({sid}): {text}"
        else:
            conv, preview, line = self._ensure_private(sid, name), text, f"[Private] {name} ({sid}): {text}"
        self._post(conv, {"kind": "in", "sender": f"{name} ({sid})", "sender_id": sid, "text": text,
                          "time": format_time(ev.get("timestamp")), "show_name": key == EVERYONE_ID},
                   preview, line, count_unread=True)

    def _on_system(self, ev: dict) -> None:
        text = ev.get("message", "")
        self._post(self.conversations[EVERYONE_ID],
                   {"kind": "system", "text": text, "time": format_time(ev.get("timestamp"))}, text, f"* {text}")
        if ev.get("event") == "server_shutdown":
            self.set_status("Server is shutting down", "connecting")
            self._pending_error = "Server stopped."
        elif ev.get("event") == "kicked" and ev.get("client_id") == self.client_id:
            self._pending_error = text or "You were removed by the administrator."

    def _on_error(self, ev: dict) -> None:
        code, msg = ev.get("code", "ERROR"), ev.get("message", "")
        if code in CLOSING_ERROR_CODES:  # server closes the socket after these
            self._pending_error = f"{code}: {msg}"
            self._spawn(self.network.disconnect)
            self._end_session()
            self.show_connect_screen(f"{code}: {msg}")
            self.set_status("Disconnected", "disconnected")
        else:
            self._post(self.active, {"kind": "error", "text": f"{code}: {msg}",
                                     "time": format_time(ev.get("timestamp"))},
                       self.active.preview, f"! {code}: {msg}")
            self.set_status(f"Warning: {code}")

    def _on_local_error(self, ev: dict) -> None:
        code, msg = ev.get("code", "ERROR"), ev.get("message", "")
        if self.client_id is None:  # not logged in yet: show it on the login screen
            self._pending_error = msg or code
            self.connect_error.config(text=self._pending_error)
            if code in FATAL_LOCAL_ERRORS:
                self.show_connect_screen(self._pending_error)
            return
        if code in FATAL_LOCAL_ERRORS:
            self._end_session()
            self.show_connect_screen(f"{code}: {msg}")
            self.set_status("Disconnected", "disconnected")
        else:
            self._post(self.active, {"kind": "error", "text": f"{code}: {msg}", "time": format_time(None)},
                       self.active.preview, f"! {code}: {msg}")
            self.set_status(f"Warning: {code}")

    # ---- helpers --------------------------------------------------------- #
    def _end_session(self) -> None:
        self.client_id = None
        self.role = None
        self.users = []
        self._reset_conversations()
        self._refresh_header()
        self.chat_view.show([], "")
        self.conv_list.redraw()
        self._update_title()

    def _update_counter(self) -> None:
        n = len(self.message_var.get())
        if self.role == ROLE_VIEWER:
            text = "Read-only account (viewer)"
        else:
            text = f"{n}/{config.MAX_MESSAGE_LENGTH}" if n else "Enter to send"
        self.counter_label.config(text=text)

    def _update_title(self) -> None:
        total = max(sum(c.unread for c in self.conversations.values()), self._bg_unread)
        self.root.title(f"({total}) {APP_TITLE}" if total else APP_TITLE)

    def _paint_dot(self) -> None:
        color = self.colors[STATE_COLOR_KEY.get(self._dot_state, "bad")]
        self.status_dot.itemconfigure(self._dot, fill=color)

    def set_status(self, text: str, state: str | None = None) -> None:
        self.status_var.set(text)
        if state in STATE_COLOR_KEY:
            self._dot_state = state
            self._paint_dot()

    def conversation_text(self, conv_id: str) -> str:
        """Plain text of one conversation (used by tests)."""
        return "\n".join(f"{i.get('sender', '*')}: {i['text']}" for i in self.conversations[conv_id].items)

    def log_text(self) -> str:
        """Plain-text transcript of the whole session (used by tests)."""
        return "\n".join(self.transcript)


def _pick_network(force_fake: bool) -> Callable[[queue.Queue], object]:
    """Factory ``event_queue -> network``. Real TCP client unless ``--fake``."""
    if force_fake:
        from client.fake_network import ChatNetwork as FakeChatNetwork
        return FakeChatNetwork
    from client.network import ClientNetwork  # Member 4
    return lambda event_queue: ClientNetwork(event_queue=event_queue)


def _enable_hidpi() -> None:
    if sys.platform == "win32":  # crisp text on scaled Windows displays
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Simple Chat client")
    parser.add_argument("--fake", action="store_true", help="use the fake network layer")
    parser.add_argument("--light", action="store_true", help="start in light theme")
    args = parser.parse_args(argv)
    _enable_hidpi()
    root = tk.Tk()
    ChatApp(root, _pick_network(args.fake), theme="light" if args.light else "dark")
    root.mainloop()


if __name__ == "__main__":
    main()
