"""
GreenLock Lite - Lightweight Cross-Platform Mini Popup UI (Tkinter)
Supports:
  - Encrypt popup (with Confirm Password)
  - Decrypt popup
  - Open & Auto-Relock popup (double-click .glk -> ask password -> open -> re-encrypt on save & exit)
  - Context-Menu Setup dialog (if launched directly with no file)
"""

import ctypes
import hashlib
import os
import platform
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import tkinter as tk
from tkinter import messagebox

from crypto_engine import (
    decrypt_file,
    decrypt_folder,
    decrypt_to_temp,
    encrypt_file,
    encrypt_folder,
    is_encrypted_file,
    is_locked_folder,
    reencrypt_from_temp,
)
from shell_integration import install_context_menu, uninstall_context_menu

# Pure Black Acrylic Glass + Emerald Theme
TRANSPARENT_KEY = "#010101"
BG_DARK = "#0C0C0C"
BG_CARD = "#161616"
BG_CARD_HOVER = "#222222"
FG_TEXT = "#F8FAFC"
FG_MUTED = "#9CA3AF"
ACCENT_GREEN = "#10B981"
ACCENT_GREEN_HOVER = "#059669"
ACCENT_CYAN = "#06B6D4"
ACCENT_CYAN_HOVER = "#0891B2"
ACCENT_AMBER = "#F59E0B"
ACCENT_AMBER_HOVER = "#D97706"
DANGER_RED = "#EF4444"
BORDER_COLOR = "#2A2A2A"


def _set_window_icon(root: tk.Tk) -> None:
    assets_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    ico = os.path.join(assets_dir, "app.ico")
    png = os.path.join(assets_dir, "app.png")
    try:
        if platform.system() == "Windows" and os.path.exists(ico):
            root.iconbitmap(ico)
        elif os.path.exists(png):
            img = tk.PhotoImage(file=png)
            root.iconphoto(True, img)
            root._icon_ref = img  # type: ignore[attr-defined]
    except Exception:
        pass


def _center_window(win: tk.Tk, width: int, height: int) -> None:
    win.update_idletasks()
    x = (win.winfo_screenwidth() // 2) - (width // 2)
    y = (win.winfo_screenheight() // 2) - (height // 2)
    win.geometry(f"{width}x{height}+{x}+{y}")


def _make_draggable(win: tk.Tk, widget: tk.Misc) -> None:
    def _start(event):
        win._drag_x = event.x_root - win.winfo_x()  # type: ignore[attr-defined]
        win._drag_y = event.y_root - win.winfo_y()  # type: ignore[attr-defined]

    def _move(event):
        x = event.x_root - getattr(win, "_drag_x", 0)
        y = event.y_root - getattr(win, "_drag_y", 0)
        win.geometry(f"+{x}+{y}")

    widget.bind("<ButtonPress-1>", _start)
    widget.bind("<B1-Motion>", _move)


def _attach_placeholder(entry: tk.Entry, var: tk.StringVar, text: str) -> None:
    """Overlay a muted placeholder inside `entry` without polluting `var`."""
    lbl = tk.Label(
        entry,
        text=text,
        bg=BG_CARD,
        fg="#6B7280",
        font=("Segoe UI", 9),
        cursor="xterm",
    )
    lbl.bind("<Button-1>", lambda _e: entry.focus_set())

    def _sync(*_args) -> None:
        if var.get():
            lbl.place_forget()
        else:
            lbl.place(x=1, rely=0.5, anchor="w")

    var.trace_add("write", _sync)
    _sync()


def _bind_hover(
    widget: tk.Widget,
    normal_bg: str,
    hover_bg: str,
    normal_fg: str | None = None,
    hover_fg: str | None = None,
) -> None:
    def _enter(_e):
        if str(widget.cget("state")) != "disabled":
            widget.config(bg=hover_bg)
            if hover_fg is not None:
                widget.config(fg=hover_fg)

    def _leave(_e):
        widget.config(bg=normal_bg)
        if normal_fg is not None:
            widget.config(fg=normal_fg)

    widget.bind("<Enter>", _enter)
    widget.bind("<Leave>", _leave)


def _draw_rounded_rect(
    canvas: tk.Canvas,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    r: int,
    fill: str,
    outline: str,
) -> None:
    pts = [
        x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
        x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
        x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
    ]
    canvas.create_polygon(pts, smooth=True, fill=fill, outline=outline, width=1.5)


def _enable_windows_acrylic(win: tk.Tk) -> bool:
    """Enable native Windows 10/11 Acrylic backdrop blur + Win11 rounded corners."""
    if platform.system() != "Windows":
        return False
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()

        # Windows 11 DWMWA_WINDOW_CORNER_PREFERENCE (33) = DWMWCP_ROUND (2)
        pref = ctypes.c_int(2)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))

        class ACCENTPOLICY(ctypes.Structure):
            _fields_ = [
                ("AccentState", ctypes.c_int),
                ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint32),
                ("AnimationId", ctypes.c_int),
            ]

        class WINCOMPATTRDATA(ctypes.Structure):
            _fields_ = [
                ("Attribute", ctypes.c_int),
                ("Data", ctypes.POINTER(ACCENTPOLICY)),
                ("SizeOfData", ctypes.c_ulong),
            ]

        # ACCENT_ENABLE_ACRYLICBLURBEHIND (4), ABGR pure black tint: 0xC8080808 (~78% black + frosted blur)
        accent = ACCENTPOLICY(4, 2, 0xC8080808, 0)
        data = WINCOMPATTRDATA(19, ctypes.pointer(accent), ctypes.sizeof(accent))
        res = ctypes.windll.user32.SetWindowCompositionAttribute(hwnd, ctypes.byref(data))
        return res != 0
    except Exception:
        return False


def _apply_glass_window(win: tk.Tk, width: int, height: int, border_color: str) -> tuple[tk.Frame, str]:
    """Configure real Windows Acrylic black blur + draggable header."""
    is_win = platform.system() == "Windows"
    surface_bg = BG_DARK

    if is_win:
        try:
            win.configure(bg=TRANSPARENT_KEY)
            win.attributes("-transparentcolor", TRANSPARENT_KEY)
            if _enable_windows_acrylic(win):
                surface_bg = TRANSPARENT_KEY
        except tk.TclError:
            win.configure(bg=BG_DARK)
    else:
        win.configure(bg=BG_DARK)

    try:
        win.attributes("-alpha", 0.0)
    except tk.TclError:
        pass

    if surface_bg == TRANSPARENT_KEY:
        inner = tk.Frame(
            win,
            bg=surface_bg,
            padx=18,
            pady=14,
            highlightbackground=border_color,
            highlightthickness=1,
        )
        inner.pack(fill="both", expand=True)
        _make_draggable(win, inner)
        target_alpha = 1.0
    else:
        canvas = tk.Canvas(win, width=width, height=height, bg=BG_DARK, highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        _draw_rounded_rect(canvas, 1, 1, width - 2, height - 2, 14, fill=BG_DARK, outline=border_color)
        inner = tk.Frame(canvas, bg=BG_DARK, padx=18, pady=14)
        canvas.create_window(width // 2, height // 2, window=inner, width=width - 12, height=height - 12)
        _make_draggable(win, canvas)
        _make_draggable(win, inner)
        target_alpha = 0.92

    def _fade(step: int = 1) -> None:
        try:
            alpha = min(target_alpha, step * 0.14)
            win.attributes("-alpha", alpha)
            if alpha < target_alpha:
                win.after(14, lambda: _fade(step + 1))
        except tk.TclError:
            pass

    win.after(10, _fade)
    return inner, surface_bg


def _file_sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(65536)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _secure_delete_dir(temp_dir: str) -> None:
    for root, _dirs, files in os.walk(temp_dir):
        for name in files:
            p = os.path.join(root, name)
            try:
                sz = os.path.getsize(p)
                if sz > 0:
                    with open(p, "r+b") as f:
                        f.write(b"\x00" * min(sz, 1024 * 1024))
                        f.flush()
            except OSError:
                pass
    shutil.rmtree(temp_dir, ignore_errors=True)


def _is_file_in_use_windows(path: str) -> bool:
    """Return True only if another process holds an open handle preventing exclusive access."""
    try:
        # GENERIC_READ = 0x80000000, dwShareMode = 0 (exclusive), OPEN_EXISTING = 3
        handle = ctypes.windll.kernel32.CreateFileW(path, 0x80000000, 0, None, 3, 0x80, None)
        if handle == ctypes.c_void_p(-1).value or handle == -1:
            err = ctypes.windll.kernel32.GetLastError()
            return err == 32  # ERROR_SHARING_VIOLATION
        ctypes.windll.kernel32.CloseHandle(handle)
        return False
    except Exception:
        return False


def _is_window_open_with_title(substring: str) -> bool:
    """Return True if any visible top-level Windows window title contains `substring`."""
    if platform.system() != "Windows":
        return False
    target = substring.lower()
    found = [False]
    user32 = ctypes.windll.user32
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def _cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buf, length + 1)
                if target in buf.value.lower():
                    found[0] = True
                    return False
        return True

    try:
        user32.EnumWindows(WNDENUMPROC(_cb), 0)
    except Exception:
        pass
    return found[0]


class PasswordPopup:
    def __init__(self, target_path: str, mode: str) -> None:
        self.target_path = os.path.abspath(target_path)
        self.is_dir = os.path.isdir(self.target_path)

        if mode == "auto":
            if is_encrypted_file(self.target_path):
                self.mode = "open"
            elif is_locked_folder(self.target_path):
                self.mode = "decrypt"
            else:
                self.mode = "encrypt"
        else:
            self.mode = mode

        self.root = tk.Tk()
        self.root.title("Green Lock")
        self.root.overrideredirect(True)
        self.root.resizable(False, False)
        self.root.attributes("-topmost", True)
        _set_window_icon(self.root)

        self._win_width = 340
        self._win_height = 224 if self.mode == "encrypt" else 174
        _center_window(self.root, self._win_width, self._win_height)

        self._show_pw = False
        self._busy = False
        self._relock_triggered = False
        self._queue: queue.Queue = queue.Queue()
        self._session_dir: str | None = None
        self._session_file: str | None = None
        self._session_pw: str | None = None
        self._orig_hash: str | None = None

        self._build_ui()
        self.root.after(30, self._poll_queue)

    def _build_ui(self) -> None:
        if self.mode == "encrypt":
            badge_color, hover_color, badge_text = ACCENT_GREEN, ACCENT_GREEN_HOVER, "ENCRYPT"
        elif self.mode == "open":
            badge_color, hover_color, badge_text = ACCENT_AMBER, ACCENT_AMBER_HOVER, "OPEN"
        else:
            badge_color, hover_color, badge_text = ACCENT_CYAN, ACCENT_CYAN_HOVER, "DECRYPT"

        self.badge_color = badge_color
        self.pad_frame, bg_surf = _apply_glass_window(self.root, self._win_width, self._win_height, BORDER_COLOR)

        header = tk.Frame(self.pad_frame, bg=BG_DARK, padx=4, pady=3)
        header.pack(fill="x", pady=(0, 8))
        _make_draggable(self.root, header)

        lbl_badge = tk.Label(
            header,
            text=f" {badge_text} ",
            bg=badge_color,
            fg="#FFFFFF",
            font=("Segoe UI", 7, "bold"),
            padx=4,
            pady=1,
        )
        lbl_badge.pack(side="left")
        _make_draggable(self.root, lbl_badge)

        target_name = os.path.basename(self.target_path) or self.target_path
        if len(target_name) > 24:
            target_name = target_name[:21] + "..."

        lbl_name = tk.Label(
            header,
            text=f"  {target_name}",
            bg=BG_DARK,
            fg=FG_TEXT,
            font=("Segoe UI", 9, "bold"),
        )
        lbl_name.pack(side="left")
        _make_draggable(self.root, lbl_name)

        btn_close = tk.Button(
            header,
            text="✕",
            command=lambda: self.root.destroy() if not self._busy else None,
            bg=BG_DARK,
            fg=FG_MUTED,
            activebackground=BG_DARK,
            activeforeground=DANGER_RED,
            relief="flat",
            bd=0,
            font=("Segoe UI", 9, "bold"),
            cursor="hand2",
            padx=4,
        )
        btn_close.pack(side="right")
        _bind_hover(btn_close, BG_DARK, BG_DARK, FG_MUTED, DANGER_RED)

        # Password Input
        pw_row = tk.Frame(self.pad_frame, bg=BG_CARD, highlightbackground=BORDER_COLOR, highlightthickness=1)
        pw_row.pack(fill="x", pady=(0, 7))

        self.pw_var = tk.StringVar()
        self.entry_pw = tk.Entry(
            pw_row,
            textvariable=self.pw_var,
            show="•",
            bg=BG_CARD,
            fg=FG_TEXT,
            disabledbackground=BG_CARD,
            disabledforeground=FG_MUTED,
            insertbackground=badge_color,
            relief="flat",
            font=("Segoe UI", 10),
        )
        self.entry_pw.pack(side="left", fill="x", expand=True, padx=(8, 4), pady=5)
        _attach_placeholder(self.entry_pw, self.pw_var, "Password")
        self.entry_pw.bind("<FocusIn>", lambda _e: pw_row.config(highlightbackground=badge_color))
        self.entry_pw.bind("<FocusOut>", lambda _e: pw_row.config(highlightbackground=BORDER_COLOR))
        self.root.after(60, lambda: (self.root.lift(), self.root.focus_force(), self.entry_pw.focus_set()))

        self.btn_eye = tk.Button(
            pw_row,
            text="Show",
            command=self._toggle_pw,
            bg=BG_CARD,
            fg=FG_MUTED,
            activebackground=BG_CARD,
            activeforeground=FG_TEXT,
            relief="flat",
            bd=0,
            font=("Segoe UI", 8),
            cursor="hand2",
            padx=6,
        )
        self.btn_eye.pack(side="right")
        _bind_hover(self.btn_eye, BG_CARD, BG_CARD, FG_MUTED, FG_TEXT)

        # Confirm Password (Encrypt mode only)
        self.confirm_var = tk.StringVar()
        self.entry_confirm = None
        if self.mode == "encrypt":
            cf_row = tk.Frame(self.pad_frame, bg=BG_CARD, highlightbackground=BORDER_COLOR, highlightthickness=1)
            cf_row.pack(fill="x", pady=(0, 7))

            self.entry_confirm = tk.Entry(
                cf_row,
                textvariable=self.confirm_var,
                show="•",
                bg=BG_CARD,
                fg=FG_TEXT,
                disabledbackground=BG_CARD,
                disabledforeground=FG_MUTED,
                insertbackground=badge_color,
                relief="flat",
                font=("Segoe UI", 10),
            )
            self.entry_confirm.pack(fill="x", expand=True, padx=8, pady=5)
            _attach_placeholder(self.entry_confirm, self.confirm_var, "Confirm Password")
            self.entry_confirm.bind("<FocusIn>", lambda _e: cf_row.config(highlightbackground=badge_color))
            self.entry_confirm.bind("<FocusOut>", lambda _e: cf_row.config(highlightbackground=BORDER_COLOR))

        # Status (blank until active or error — zero unwanted text)
        self.status_var = tk.StringVar(value="")
        self.lbl_status = tk.Label(
            self.pad_frame,
            textvariable=self.status_var,
            bg=bg_surf,
            fg=FG_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
        )
        self.lbl_status.pack(fill="x", pady=(0, 2))

        # Transparent Straight-Line Progress Bar
        self.progress = tk.Canvas(
            self.pad_frame,
            height=3,
            bg=bg_surf,
            highlightthickness=0,
            bd=0,
        )
        self.progress.pack(fill="x", pady=(0, 10))
        self._progress_bar_id = self.progress.create_rectangle(0, 0, 0, 3, fill=badge_color, width=0)

        btn_row = tk.Frame(self.pad_frame, bg=bg_surf)
        btn_row.pack(fill="x")

        self.btn_cancel = tk.Button(
            btn_row,
            text="Cancel",
            command=self.root.destroy,
            bg=BG_CARD,
            fg=FG_MUTED,
            activebackground=BG_CARD_HOVER,
            activeforeground=FG_TEXT,
            relief="flat",
            bd=0,
            font=("Segoe UI", 8, "bold"),
            padx=12,
            pady=5,
            cursor="hand2",
        )
        self.btn_cancel.pack(side="right", padx=(6, 0))
        _bind_hover(self.btn_cancel, BG_CARD, BG_CARD_HOVER, FG_MUTED, FG_TEXT)

        action_label = "Encrypt" if self.mode == "encrypt" else ("Open" if self.mode == "open" else "Decrypt")
        self.btn_go = tk.Button(
            btn_row,
            text=action_label,
            command=self._on_submit,
            bg=badge_color,
            fg="#FFFFFF",
            activebackground=hover_color,
            activeforeground="#FFFFFF",
            relief="flat",
            bd=0,
            font=("Segoe UI", 8, "bold"),
            padx=14,
            pady=5,
            cursor="hand2",
        )
        self.btn_go.pack(side="right")
        _bind_hover(self.btn_go, badge_color, hover_color)

        self.root.bind("<Return>", lambda _e: self._on_submit())
        self.root.bind("<Escape>", lambda _e: self.root.destroy() if not self._busy else None)

    def _toggle_pw(self) -> None:
        self._show_pw = not self._show_pw
        char = "" if self._show_pw else "•"
        self.entry_pw.config(show=char)
        if self.entry_confirm:
            self.entry_confirm.config(show=char)
        self.btn_eye.config(text="Hide" if self._show_pw else "Show")

    def _on_submit(self) -> None:
        if self._busy:
            return

        pw = self.pw_var.get()
        if not pw:
            self.lbl_status.config(fg=DANGER_RED)
            self.status_var.set("Password cannot be empty.")
            return

        if self.mode == "encrypt" and pw != self.confirm_var.get():
            self.lbl_status.config(fg=DANGER_RED)
            self.status_var.set("Passwords do not match.")
            return

        self._busy = True
        self.btn_go.config(state="disabled")
        self.btn_cancel.config(state="disabled")
        self.entry_pw.config(state="disabled")
        if self.entry_confirm:
            self.entry_confirm.config(state="disabled")
        self.lbl_status.config(fg=self.badge_color)

        threading.Thread(target=self._run_crypto, args=(pw,), daemon=True).start()

    def _poll_queue(self) -> None:
        try:
            while True:
                kind, a, b = self._queue.get_nowait()
                if kind == "progress":
                    self._apply_progress(a, b)
                elif kind == "done":
                    self.root.after(250, self._safe_destroy)
                    return
                elif kind == "session":
                    self._enter_session_mode()
                elif kind == "error":
                    self._on_error(a)
        except queue.Empty:
            pass
        try:
            if self.root.winfo_exists():
                self.root.after(30, self._poll_queue)
        except tk.TclError:
            pass

    def _safe_destroy(self) -> None:
        try:
            self.root.quit()
            self.root.destroy()
        except tk.TclError:
            pass
        os._exit(0)

    def _update_progress(self, pct: float, msg: str) -> None:
        self._queue.put(("progress", pct, msg))

    def _apply_progress(self, pct: float, msg: str) -> None:
        try:
            clamped = max(0.0, min(100.0, pct))
            w = self.progress.winfo_width()
            if w <= 1:
                w = 390
            self.progress.coords(self._progress_bar_id, 0, 0, int(w * (clamped / 100.0)), 4)
            self.status_var.set(msg)
        except tk.TclError:
            pass

    def _run_crypto(self, pw: str) -> None:
        try:
            if self.mode == "encrypt":
                if self.is_dir:
                    encrypt_folder(self.target_path, pw, self._update_progress)
                else:
                    encrypt_file(self.target_path, pw, keep_original=False, progress_cb=self._update_progress)
                self._queue.put(("done", None, None))
            elif self.mode == "decrypt":
                if self.is_dir:
                    decrypt_folder(self.target_path, pw, self._update_progress)
                else:
                    decrypt_file(self.target_path, pw, keep_encrypted=False, progress_cb=self._update_progress)
                self._queue.put(("done", None, None))
            else:
                # Open & Auto-Relock mode
                session_dir = tempfile.mkdtemp(prefix="gl_session_")
                temp_file = decrypt_to_temp(self.target_path, pw, session_dir, self._update_progress)
                self._session_dir = session_dir
                self._session_file = temp_file
                self._session_pw = pw
                self._orig_hash = _file_sha256(temp_file)
                self._queue.put(("session", None, None))
        except Exception as exc:
            self._queue.put(("error", str(exc), None))

    def _enter_session_mode(self) -> None:
        """Immediately hide the password popup, open the file, and auto-relock silently on save & exit."""
        assert self._session_file is not None
        self.root.withdraw()
        threading.Thread(target=self._launch_and_watch, daemon=True).start()

    def _launch_and_watch(self) -> None:
        assert self._session_file is not None
        system = platform.system()
        proc = None

        try:
            if system == "Windows":
                # Use os.startfile so Windows opens the exact same default app as Explorer (e.g., Notepad for .txt)
                os.startfile(self._session_file)  # type: ignore[attr-defined]
            elif system == "Darwin":
                proc = subprocess.Popen(["open", "-W", self._session_file])
            else:
                proc = subprocess.Popen(["xdg-open", self._session_file])
        except Exception:
            if self._session_dir:
                _secure_delete_dir(self._session_dir)
            self._queue.put(("done", None, None))
            return

        if system == "Darwin" and proc is not None:
            proc.wait()
            self._finish_relock()
            return

        # Watch open window title, file lock, and edits until user closes the editor
        fname = os.path.basename(self._session_file)
        time.sleep(2.0)
        saw_window = False
        saw_lock = False
        saw_edit = False
        prev_mtime = os.path.getmtime(self._session_file)
        idle_after_edit = 0
        no_activity_ticks = 0

        while not self._relock_triggered:
            time.sleep(1.0)
            if not os.path.exists(self._session_file):
                break

            if system == "Windows":
                win_open = _is_window_open_with_title(fname)
                in_use = _is_file_in_use_windows(self._session_file)
                if win_open:
                    saw_window = True
                if in_use:
                    saw_lock = True

                if saw_window and not win_open and not in_use:
                    break
                if saw_lock and not in_use and not win_open:
                    break

                cur_mtime = os.path.getmtime(self._session_file)
                if cur_mtime != prev_mtime:
                    prev_mtime = cur_mtime
                    saw_edit = True
                    idle_after_edit = 0
                    no_activity_ticks = 0
                elif saw_edit and not win_open and not in_use:
                    idle_after_edit += 1
                    if idle_after_edit >= 3:
                        break
                elif not win_open and not in_use:
                    # For viewers that neither lock the file nor expose a Win32 title (e.g. UWP Photos/browser tabs)
                    no_activity_ticks += 1
                    if no_activity_ticks >= 15:
                        break
                else:
                    no_activity_ticks = 0
            else:
                cur_mtime = os.path.getmtime(self._session_file)
                if cur_mtime != prev_mtime:
                    prev_mtime = cur_mtime
                    saw_edit = True
                    idle_after_edit = 0
                elif saw_edit:
                    idle_after_edit += 1
                    if idle_after_edit >= 3:
                        break
                else:
                    no_activity_ticks += 1
                    if no_activity_ticks >= 15:
                        break

        self._finish_relock()

    def _finish_relock(self) -> None:
        if self._relock_triggered:
            return
        self._relock_triggered = True
        try:
            if self._session_file and os.path.exists(self._session_file) and self._session_pw:
                new_hash = _file_sha256(self._session_file)
                if new_hash != self._orig_hash:
                    reencrypt_from_temp(self._session_file, self.target_path, self._session_pw)
        finally:
            if self._session_dir:
                _secure_delete_dir(self._session_dir)
            self._queue.put(("done", None, None))

    def _on_error(self, err_msg: str) -> None:
        self._busy = False
        self.progress.coords(self._progress_bar_id, 0, 0, 0, 3)
        self.lbl_status.config(fg=DANGER_RED)
        self.status_var.set(err_msg[:48])
        self.btn_go.config(state="normal")
        self.btn_cancel.config(state="normal")
        self.entry_pw.config(state="normal")
        if self.entry_confirm:
            self.entry_confirm.config(state="normal")

    def run(self) -> None:
        self.root.mainloop()


class ContextMenuSetupPopup:
    """Mini setup popup shown ONLY when opened directly with no file argument."""

    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("Green Lock Lite")
        self.root.overrideredirect(True)
        self.root.resizable(False, False)
        _set_window_icon(self.root)
        _center_window(self.root, 350, 155)
        self._build_ui()

    def _build_ui(self) -> None:
        frame, bg_surf = _apply_glass_window(self.root, 350, 155, BORDER_COLOR)

        lbl_setup = tk.Label(
            frame,
            text="Green Lock Lite",
            bg=BG_DARK,
            fg=ACCENT_GREEN,
            font=("Segoe UI", 10, "bold"),
            padx=4,
            pady=2,
        )
        lbl_setup.pack(anchor="w")
        _make_draggable(self.root, lbl_setup)

        tk.Label(
            frame,
            text=f"{platform.system()} ({platform.machine()}) · Right-Click Integration",
            bg=bg_surf,
            fg=FG_MUTED,
            font=("Segoe UI", 8),
            justify="left",
        ).pack(anchor="w", pady=(4, 14))

        btn_row = tk.Frame(frame, bg=bg_surf)
        btn_row.pack(fill="x", pady=(4, 0))

        b_inst = tk.Button(
            btn_row,
            text="Install Menu",
            command=self._install,
            bg=ACCENT_GREEN,
            fg="#FFFFFF",
            activebackground=ACCENT_GREEN_HOVER,
            relief="flat",
            bd=0,
            font=("Segoe UI", 8, "bold"),
            padx=12,
            pady=6,
            cursor="hand2",
        )
        b_inst.pack(side="left", padx=(0, 6))
        _bind_hover(b_inst, ACCENT_GREEN, ACCENT_GREEN_HOVER)

        b_rem = tk.Button(
            btn_row,
            text="Remove",
            command=self._uninstall,
            bg=BG_CARD,
            fg=FG_MUTED,
            activebackground=BG_CARD_HOVER,
            relief="flat",
            bd=0,
            font=("Segoe UI", 8),
            padx=10,
            pady=6,
            cursor="hand2",
        )
        b_rem.pack(side="left")
        _bind_hover(b_rem, BG_CARD, BG_CARD_HOVER, FG_MUTED, FG_TEXT)

        b_close = tk.Button(
            btn_row,
            text="Close",
            command=self.root.destroy,
            bg=BG_CARD,
            fg=FG_TEXT,
            activebackground=BG_CARD_HOVER,
            relief="flat",
            bd=0,
            font=("Segoe UI", 8),
            padx=10,
            pady=6,
            cursor="hand2",
        )
        b_close.pack(side="right")
        _bind_hover(b_close, BG_CARD, BG_CARD_HOVER)

    def _install(self) -> None:
        try:
            msg = install_context_menu()
            messagebox.showinfo("Green Lock Lite", msg, parent=self.root)
        except Exception as exc:
            messagebox.showerror("Error", str(exc), parent=self.root)

    def _uninstall(self) -> None:
        try:
            msg = uninstall_context_menu()
            messagebox.showinfo("Green Lock Lite", msg, parent=self.root)
        except Exception as exc:
            messagebox.showerror("Error", str(exc), parent=self.root)

    def run(self) -> None:
        self.root.mainloop()
