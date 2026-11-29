#!/usr/bin/env python3
"""
GreenLock Lite - Universal Cross-Platform Installer
Detects Windows, macOS, or Linux automatically.
- When frozen as GreenLockLiteSetup.exe on Windows: extracts embedded GreenLockLite.exe + assets.
- When run from source on macOS/Linux/Windows: sets up isolated venv + dependencies + menus.
"""

import os
import platform
import shutil
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox

# Pure Black Acrylic Glass Theme (matches GreenLock Lite)
BG_DARK = "#0C0C0C"
BG_CARD = "#161616"
BG_CARD_HOVER = "#222222"
FG_TEXT = "#F8FAFC"
FG_MUTED = "#9CA3AF"
ACCENT_GREEN = "#10B981"
ACCENT_GREEN_HOVER = "#059669"
DANGER_RED = "#EF4444"
BORDER_COLOR = "#2A2A2A"


def _resource_dir() -> str:
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def get_install_dir() -> str:
    system = platform.system()
    if system == "Windows":
        base = os.environ.get("LOCALAPPDATA", os.path.expanduser("~\\AppData\\Local"))
        return os.path.join(base, "Programs", "GreenLockLite")
    if system == "Darwin":
        return os.path.expanduser("~/Applications/GreenLockLite")
    return os.path.expanduser("~/.local/share/GreenLockLite")


def _write_windows_uninstaller(install_dir: str, exe_path: str) -> None:
    uninst_bat = os.path.join(install_dir, "Uninstall.bat")
    content = rf'''@echo off
setlocal
set "INSTALL_DIR={install_dir}"
echo Uninstalling Green Lock Lite...
"{exe_path}" --uninstall-menu >nul 2>&1
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\GreenLockLite" /f >nul 2>&1
rmdir /s /q "%LOCALAPPDATA%\GreenLockLite" >nul 2>&1
echo Green Lock Lite uninstalled.
timeout /t 2 >nul
(goto) 2>nul & rmdir /s /q "%INSTALL_DIR%"
'''
    with open(uninst_bat, "w", encoding="utf-8") as f:
        f.write(content)

    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\GreenLockLite"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as k:
            winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, "Green Lock Lite")
            winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, "1.0.0")
            winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, "gitgreen")
            winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, install_dir)
            winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, exe_path)
            winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, f'cmd.exe /c ""{uninst_bat}""')
            winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)
    except Exception:
        pass


def _write_unix_uninstaller(install_dir: str, py_bin: str) -> None:
    uninst_sh = os.path.join(install_dir, "uninstall.sh")
    content = f'''#!/usr/bin/env bash
set -e
"{py_bin}" "{install_dir}/main.py" --uninstall-menu || true
rm -rf "{install_dir}"
echo "Green Lock Lite uninstalled."
'''
    with open(uninst_sh, "w", encoding="utf-8") as f:
        f.write(content)
    os.chmod(uninst_sh, 0o755)


def run_install(progress_cb=None) -> str:
    def report(pct: float, msg: str) -> None:
        if progress_cb:
            progress_cb(pct, msg)

    system = platform.system()
    res_dir = _resource_dir()
    install_dir = get_install_dir()
    os.makedirs(install_dir, exist_ok=True)

    report(15, f"Installing for {system}...")

    # Copy assets
    src_assets = os.path.join(res_dir, "assets")
    dest_assets = os.path.join(install_dir, "assets")
    if os.path.isdir(src_assets):
        shutil.copytree(src_assets, dest_assets, dirs_exist_ok=True)

    # Check if standalone GreenLockLite.exe payload is bundled (Windows Setup)
    bundled_exe = os.path.join(res_dir, "payload", "GreenLockLite.exe")
    if system == "Windows" and os.path.exists(bundled_exe):
        report(45, "Copying GreenLockLite.exe...")
        dest_exe = os.path.join(install_dir, "GreenLockLite.exe")
        shutil.copy2(bundled_exe, dest_exe)

        report(75, "Registering right-click menu & .glk icons...")
        subprocess.run([dest_exe, "--install-menu"], check=True)
        _write_windows_uninstaller(install_dir, dest_exe)
        report(100, "Installed successfully!")
        return install_dir

    # Source / Cross-platform installation (macOS, Linux, or Windows from source)
    report(30, "Copying application files...")
    for fname in ("main.py", "crypto_engine.py", "popup_ui.py", "shell_integration.py", "requirements.txt"):
        src_f = os.path.join(res_dir, fname)
        if os.path.exists(src_f):
            shutil.copy2(src_f, os.path.join(install_dir, fname))

    venv_dir = os.path.join(install_dir, "venv")
    report(50, "Creating isolated Python environment...")
    subprocess.run([sys.executable, "-m", "venv", venv_dir], check=True)

    if system == "Windows":
        py_bin = os.path.join(venv_dir, "Scripts", "pythonw.exe")
        pip_py = os.path.join(venv_dir, "Scripts", "python.exe")
    else:
        py_bin = os.path.join(venv_dir, "bin", "python3")
        pip_py = py_bin

    report(70, "Installing cryptography & argon2-cffi...")
    subprocess.run(
        [pip_py, "-m", "pip", "install", "--quiet", "--upgrade", "cryptography", "argon2-cffi"],
        check=True,
    )

    report(90, "Registering right-click context menu...")
    subprocess.run([py_bin, os.path.join(install_dir, "main.py"), "--install-menu"], check=True)

    if system == "Windows":
        _write_windows_uninstaller(install_dir, py_bin)
    else:
        _write_unix_uninstaller(install_dir, py_bin)

    report(100, "Installed successfully!")
    return install_dir


class SetupPopup:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("Green Lock Lite Setup")
        self.root.overrideredirect(True)
        self.root.resizable(False, False)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=BG_DARK)

        w, h = 360, 185
        self.root.update_idletasks()
        x = (self.root.winfo_screenwidth() // 2) - (w // 2)
        y = (self.root.winfo_screenheight() // 2) - (h // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

        self._busy = False
        self._done = False
        self._build_ui()

    def _build_ui(self) -> None:
        frame = tk.Frame(self.root, bg=BG_DARK, padx=18, pady=14, highlightbackground=BORDER_COLOR, highlightthickness=1)
        frame.pack(fill="both", expand=True)

        header = tk.Frame(frame, bg=BG_DARK)
        header.pack(fill="x", pady=(0, 8))

        def _start(e):
            self.root._dx = e.x_root - self.root.winfo_x()
            self.root._dy = e.y_root - self.root.winfo_y()

        def _move(e):
            self.root.geometry(f"+{e.x_root - self.root._dx}+{e.y_root - self.root._dy}")

        header.bind("<ButtonPress-1>", _start)
        header.bind("<B1-Motion>", _move)

        tk.Label(header, text=" SETUP ", bg=ACCENT_GREEN, fg="#FFFFFF", font=("Segoe UI", 7, "bold"), padx=4, pady=1).pack(side="left")
        tk.Label(header, text="  Green Lock Lite", bg=BG_DARK, fg=FG_TEXT, font=("Segoe UI", 10, "bold")).pack(side="left")
        tk.Button(
            header, text="✕", command=lambda: self.root.destroy() if not self._busy else None,
            bg=BG_DARK, fg=FG_MUTED, activebackground=BG_DARK, activeforeground=DANGER_RED,
            relief="flat", bd=0, font=("Segoe UI", 9, "bold"), cursor="hand2",
        ).pack(side="right")

        tk.Label(
            frame,
            text=f"Platform: {platform.system()} ({platform.machine()})",
            bg=BG_DARK,
            fg=FG_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        self.status_var = tk.StringVar(value="Ready to install context-menu encryption.")
        self.lbl_status = tk.Label(frame, textvariable=self.status_var, bg=BG_DARK, fg=FG_MUTED, font=("Segoe UI", 8), anchor="w")
        self.lbl_status.pack(fill="x", pady=(0, 4))

        self.progress = tk.Canvas(frame, height=3, bg=BG_DARK, highlightthickness=0, bd=0)
        self.progress.pack(fill="x", pady=(0, 14))
        self._bar = self.progress.create_rectangle(0, 0, 0, 3, fill=ACCENT_GREEN, width=0)

        btn_row = tk.Frame(frame, bg=BG_DARK)
        btn_row.pack(fill="x")

        self.btn_cancel = tk.Button(
            btn_row, text="Cancel", command=self.root.destroy,
            bg=BG_CARD, fg=FG_MUTED, activebackground=BG_CARD_HOVER,
            relief="flat", bd=0, font=("Segoe UI", 8, "bold"), padx=12, pady=6, cursor="hand2",
        )
        self.btn_cancel.pack(side="right", padx=(6, 0))

        self.btn_install = tk.Button(
            btn_row, text="Install", command=self._on_install,
            bg=ACCENT_GREEN, fg="#FFFFFF", activebackground=ACCENT_GREEN_HOVER,
            relief="flat", bd=0, font=("Segoe UI", 8, "bold"), padx=16, pady=6, cursor="hand2",
        )
        self.btn_install.pack(side="right")

    def _on_install(self) -> None:
        if self._done:
            self.root.destroy()
            return
        if self._busy:
            return
        self._busy = True
        self.btn_install.config(state="disabled")
        self.btn_cancel.config(state="disabled")
        threading.Thread(target=self._worker, daemon=True).start()

    def _worker(self) -> None:
        try:
            run_install(lambda pct, msg: self.root.after(0, lambda p=pct, m=msg: self._update(p, m)))
            self.root.after(0, self._finish)
        except Exception as exc:
            err = str(exc)
            self.root.after(0, lambda: self._error(err))

    def _update(self, pct: float, msg: str) -> None:
        w = self.progress.winfo_width() or 320
        self.progress.coords(self._bar, 0, 0, int(w * (pct / 100.0)), 3)
        self.status_var.set(msg)

    def _finish(self) -> None:
        self._busy = False
        self._done = True
        self.lbl_status.config(fg=ACCENT_GREEN)
        self.status_var.set("Installed! Right-click any file or folder.")
        self.btn_install.config(text="Done", state="normal")
        self.btn_cancel.pack_forget()

    def _error(self, err: str) -> None:
        self._busy = False
        self.lbl_status.config(fg=DANGER_RED)
        self.status_var.set(err[:50])
        self.btn_install.config(text="Retry", state="normal")
        self.btn_cancel.config(state="normal")

    def run(self) -> None:
        self.root.mainloop()


if __name__ == "__main__":
    if "--silent" in sys.argv or "/S" in sys.argv:
        run_install(lambda pct, msg: print(f"[{int(pct)}%] {msg}"))
    else:
        SetupPopup().run()
