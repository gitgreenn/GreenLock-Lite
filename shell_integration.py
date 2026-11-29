"""
GreenLock Lite - Cross-Platform Context Menu Integration
Supports Windows (HKCU Registry), macOS (Finder Quick Actions), and Linux (Nautilus/Nemo/Dolphin).
"""

import os
import platform
import plistlib
import shlex
import stat
import sys
import uuid


def _get_launch_command(action_flag: str, target_placeholder: str) -> str:
    """Return the OS-appropriate command to launch GreenLock Lite."""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        return f'"{exe}" {action_flag} "{target_placeholder}"'
    else:
        script = os.path.abspath(os.path.join(os.path.dirname(__file__), "main.py"))
        py = sys.executable
        if platform.system() == "Windows" and py.lower().endswith("python.exe"):
            pyw = py[:-10] + "pythonw.exe"
            if os.path.exists(pyw):
                py = pyw
        return f'"{py}" "{script}" {action_flag} "{target_placeholder}"'


# ==============================================================================
# WINDOWS (HKCU Registry - Zero Admin Required)
# ==============================================================================

def _install_windows() -> str:
    import winreg

    enc_cmd = _get_launch_command("--encrypt", "%1")
    dec_cmd = _get_launch_command("--decrypt", "%1")
    open_cmd = _get_launch_command("--open", "%1")
    base_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    icon_path = os.path.join(base_dir, "assets", "app.ico")
    file_icon_path = os.path.join(base_dir, "assets", "file.ico")
    if getattr(sys, "frozen", False):
        icon_val = f'"{sys.executable}",0'
        # Persist file.ico outside _MEIPASS temp dir so Explorer always finds the .glk file icon
        appdata = os.path.join(os.environ.get("LOCALAPPDATA", os.path.dirname(sys.executable)), "GreenLockLite")
        os.makedirs(appdata, exist_ok=True)
        persisted_file_ico = os.path.join(appdata, "file.ico")
        if os.path.exists(file_icon_path):
            import shutil
            shutil.copy2(file_icon_path, persisted_file_ico)
            file_icon_val = f'"{persisted_file_ico}"'
        else:
            file_icon_val = icon_val
    else:
        icon_val = f'"{icon_path}"' if os.path.exists(icon_path) else ""
        file_icon_val = f'"{file_icon_path}"' if os.path.exists(file_icon_path) else icon_val

    def reg_menu(shell_path: str, subkey: str) -> None:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, shell_path) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "Green Lock")
            winreg.SetValueEx(k, "MUIVerb", 0, winreg.REG_SZ, "Green Lock")
            winreg.SetValueEx(k, "ExtendedSubCommandsKey", 0, winreg.REG_SZ, subkey)
            if icon_val:
                winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, icon_val)

        enc_key_path = rf"Software\Classes\{subkey}\shell\01_Encrypt"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, enc_key_path) as ek:
            winreg.SetValueEx(ek, "", 0, winreg.REG_SZ, "Encrypt with Green Lock")
            if icon_val:
                winreg.SetValueEx(ek, "Icon", 0, winreg.REG_SZ, icon_val)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, enc_key_path + r"\command") as ecmd:
            winreg.SetValueEx(ecmd, "", 0, winreg.REG_SZ, enc_cmd)

        dec_key_path = rf"Software\Classes\{subkey}\shell\02_Decrypt"
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, dec_key_path) as dk:
            winreg.SetValueEx(dk, "", 0, winreg.REG_SZ, "Decrypt with Green Lock")
            if icon_val:
                winreg.SetValueEx(dk, "Icon", 0, winreg.REG_SZ, icon_val)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, dec_key_path + r"\command") as dcmd:
            winreg.SetValueEx(dcmd, "", 0, winreg.REG_SZ, dec_cmd)

    reg_menu(r"Software\Classes\*\shell\GreenLockLite", r"*\ContextMenus\GreenLockLite")
    reg_menu(r"Software\Classes\Directory\shell\GreenLockLite", r"Directory\ContextMenus\GreenLockLite")

    # Associate .glk files for double-click open (Ask password -> View/Edit -> Auto-Relock)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\.glk") as ext_k:
        winreg.SetValueEx(ext_k, "", 0, winreg.REG_SZ, "GreenLockLite.EncryptedFile")
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\GreenLockLite.EncryptedFile") as prog_k:
        winreg.SetValueEx(prog_k, "", 0, winreg.REG_SZ, "Green Lock Encrypted File")
    if file_icon_val:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\GreenLockLite.EncryptedFile\DefaultIcon") as ik:
            winreg.SetValueEx(ik, "", 0, winreg.REG_SZ, file_icon_val)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\GreenLockLite.EncryptedFile\shell\open\command") as ok:
        winreg.SetValueEx(ok, "", 0, winreg.REG_SZ, open_cmd)

    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)  # SHCNE_ASSOCCHANGED
    except Exception:
        pass

    return "Windows Explorer right-click menu & .glk double-click open registered (HKCU)."


def _uninstall_windows() -> str:
    import winreg

    def delete_tree(root, subkey):
        try:
            with winreg.OpenKey(root, subkey, 0, winreg.KEY_ALL_ACCESS) as key:
                while True:
                    try:
                        child = winreg.EnumKey(key, 0)
                        delete_tree(root, f"{subkey}\\{child}")
                    except OSError:
                        break
            winreg.DeleteKey(root, subkey)
        except OSError:
            pass

    for path in [
        r"Software\Classes\*\shell\GreenLockLite",
        r"Software\Classes\*\ContextMenus\GreenLockLite",
        r"Software\Classes\Directory\shell\GreenLockLite",
        r"Software\Classes\Directory\ContextMenus\GreenLockLite",
        r"Software\Classes\.glk",
        r"Software\Classes\GreenLockLite.EncryptedFile",
    ]:
        delete_tree(winreg.HKEY_CURRENT_USER, path)

    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass

    return "Windows Explorer right-click menu removed."


# ==============================================================================
# macOS (Finder Quick Actions / Automator Services in ~/Library/Services)
# ==============================================================================

def _create_macos_workflow(name: str, action_flag: str) -> None:
    services_dir = os.path.expanduser("~/Library/Services")
    wf_dir = os.path.join(services_dir, f"{name}.workflow", "Contents")
    os.makedirs(wf_dir, exist_ok=True)

    if getattr(sys, "frozen", False):
        cmd_str = f'{shlex.quote(sys.executable)} {action_flag} "$f"'
    else:
        script = os.path.abspath(os.path.join(os.path.dirname(__file__), "main.py"))
        cmd_str = f'{shlex.quote(sys.executable)} {shlex.quote(script)} {action_flag} "$f"'

    shell_script = f'for f in "$@"; do\n  {cmd_str} &\ndone\n'

    info_plist = {
        "NSServices": [
            {
                "NSMenuItem": {"default": name},
                "NSMessage": "runWorkflowAsService",
                "NSSendFileTypes": ["public.item"],
            }
        ]
    }
    with open(os.path.join(wf_dir, "Info.plist"), "wb") as f:
        plistlib.dump(info_plist, f)

    doc_wflow = {
        "AMApplicationBuild": "523",
        "AMApplicationVersion": "2.10",
        "AMDocumentVersion": "2",
        "actions": [
            {
                "action": {
                    "AMAccepts": {"Container": "List", "Optional": True, "Types": ["com.apple.cocoa.string"]},
                    "AMActionVersion": "2.0.3",
                    "AMApplication": ["Automator"],
                    "AMParameterProperties": {
                        "COMMAND_STRING": {},
                        "CheckedForUserDefaultShell": {},
                        "inputMethod": {},
                        "shell": {},
                        "source": {},
                    },
                    "AMProvides": {"Container": "List", "Types": ["com.apple.cocoa.string"]},
                    "ActionBundlePath": "/System/Library/Automator/Run Shell Script.action",
                    "ActionName": "Run Shell Script",
                    "ActionParameters": {
                        "COMMAND_STRING": shell_script,
                        "CheckedForUserDefaultShell": True,
                        "inputMethod": 1,
                        "shell": "/bin/zsh",
                        "source": "",
                    },
                    "BundleIdentifier": "com.apple.RunShellScript",
                    "CFBundleVersion": "2.0.3",
                    "CanShowSelectedItemsWhenRun": False,
                    "CanShowWhenRun": False,
                    "Class Name": "RunShellScriptAction",
                    "InputUUID": str(uuid.uuid4()).upper(),
                    "Keywords": ["Shell", "Script"],
                    "OutputUUID": str(uuid.uuid4()).upper(),
                    "UUID": str(uuid.uuid4()).upper(),
                },
                "isViewVisible": True,
            }
        ],
        "connectors": {},
        "workflowMetaData": {
            "applicationBundleIDsByPath": {},
            "applicationPaths": [],
            "inputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "outputTypeIdentifier": "com.apple.Automator.nothing",
            "presentationMode": 15,
            "processesInput": 0,
            "serviceInputTypeIdentifier": "com.apple.Automator.fileSystemObject",
            "serviceOutputTypeIdentifier": "com.apple.Automator.nothing",
            "serviceProcessesInput": 0,
            "systemImageName": "NSActionTemplate",
            "useAutomaticInputType": 0,
            "workflowTypeIdentifier": "com.apple.Automator.servicesMenu",
        },
    }
    with open(os.path.join(wf_dir, "document.wflow"), "wb") as f:
        plistlib.dump(doc_wflow, f)


def _install_macos() -> str:
    _create_macos_workflow("Green Lock - Encrypt", "--encrypt")
    _create_macos_workflow("Green Lock - Decrypt", "--decrypt")
    return "macOS Finder Quick Actions installed in ~/Library/Services."


def _uninstall_macos() -> str:
    import shutil
    for name in ("Green Lock - Encrypt.workflow", "Green Lock - Decrypt.workflow"):
        p = os.path.expanduser(f"~/Library/Services/{name}")
        if os.path.exists(p):
            shutil.rmtree(p, ignore_errors=True)
    return "macOS Finder Quick Actions removed."


# ==============================================================================
# LINUX (Nautilus, Nemo, and KDE Dolphin Service Menus)
# ==============================================================================

def _install_linux() -> str:
    if getattr(sys, "frozen", False):
        base_cmd = shlex.quote(sys.executable)
    else:
        script = os.path.abspath(os.path.join(os.path.dirname(__file__), "main.py"))
        base_cmd = f"{shlex.quote(sys.executable)} {shlex.quote(script)}"

    # 1. GNOME Nautilus scripts (~/.local/share/nautilus/scripts/Green Lock/)
    naut_dir = os.path.expanduser("~/.local/share/nautilus/scripts/Green Lock")
    os.makedirs(naut_dir, exist_ok=True)
    for label, flag in [("Encrypt with Green Lock", "--encrypt"), ("Decrypt with Green Lock", "--decrypt")]:
        sp = os.path.join(naut_dir, label)
        with open(sp, "w", encoding="utf-8") as f:
            f.write(f'#!/usr/bin/env bash\n{base_cmd} {flag} "$1"\n')
        os.chmod(sp, os.stat(sp).st_mode | stat.S_IEXEC)

    # 2. Cinnamon Nemo actions (~/.local/share/nemo/actions/)
    nemo_dir = os.path.expanduser("~/.local/share/nemo/actions")
    os.makedirs(nemo_dir, exist_ok=True)
    for fname, label, flag in [
        ("greenlock-encrypt.nemo_action", "Green Lock: Encrypt", "--encrypt"),
        ("greenlock-decrypt.nemo_action", "Green Lock: Decrypt", "--decrypt"),
    ]:
        with open(os.path.join(nemo_dir, fname), "w", encoding="utf-8") as f:
            f.write(
                f"[Nemo Action]\nName={label}\nExec={base_cmd} {flag} \"%F\"\n"
                "Selection=s\nExtensions=any;\n"
            )

    # 3. KDE Dolphin ServiceMenu (~/.local/share/kio/servicemenus/greenlock.desktop)
    kio_dir = os.path.expanduser("~/.local/share/kio/servicemenus")
    os.makedirs(kio_dir, exist_ok=True)
    desktop_path = os.path.join(kio_dir, "greenlock.desktop")
    with open(desktop_path, "w", encoding="utf-8") as f:
        f.write(
            "[Desktop Entry]\n"
            "Type=Service\n"
            "MimeType=application/octet-stream;inode/directory;all/allfiles;\n"
            "Actions=Encrypt;Decrypt;\n"
            "X-KDE-Submenu=Green Lock\n\n"
            "[Desktop Action Encrypt]\n"
            "Name=Encrypt with Green Lock\n"
            f"Exec={base_cmd} --encrypt %f\n\n"
            "[Desktop Action Decrypt]\n"
            "Name=Decrypt with Green Lock\n"
            f"Exec={base_cmd} --decrypt %f\n"
        )
    os.chmod(desktop_path, os.stat(desktop_path).st_mode | stat.S_IEXEC)

    # 4. XDG .glk double-click MIME association (~/.local/share/applications/greenlock-lite.desktop)
    apps_dir = os.path.expanduser("~/.local/share/applications")
    os.makedirs(apps_dir, exist_ok=True)
    app_desktop = os.path.join(apps_dir, "greenlock-lite.desktop")
    with open(app_desktop, "w", encoding="utf-8") as f:
        f.write(
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Green Lock Lite\n"
            f"Exec={base_cmd} --open %f\n"
            "MimeType=application/x-greenlock;\n"
            "NoDisplay=true\n"
        )
    return "Linux File Manager menus & .glk handler installed (Nautilus / Nemo / Dolphin)."


def _uninstall_linux() -> str:
    import shutil
    for p in [
        "~/.local/share/nautilus/scripts/Green Lock",
        "~/.local/share/nemo/actions/greenlock-encrypt.nemo_action",
        "~/.local/share/nemo/actions/greenlock-decrypt.nemo_action",
        "~/.local/share/kio/servicemenus/greenlock.desktop",
        "~/.local/share/applications/greenlock-lite.desktop",
    ]:
        full = os.path.expanduser(p)
        if os.path.isdir(full):
            shutil.rmtree(full, ignore_errors=True)
        elif os.path.isfile(full):
            os.remove(full)
    return "Linux File Manager menus removed."


# ==============================================================================
# PUBLIC CROSS-PLATFORM API
# ==============================================================================

def install_context_menu() -> str:
    system = platform.system()
    if system == "Windows":
        return _install_windows()
    if system == "Darwin":
        return _install_macos()
    return _install_linux()


def uninstall_context_menu() -> str:
    system = platform.system()
    if system == "Windows":
        return _uninstall_windows()
    if system == "Darwin":
        return _uninstall_macos()
    return _uninstall_linux()
