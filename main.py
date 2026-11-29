"""
GreenLock Lite - Entry Point
Triggered via OS right-click context menu (--encrypt / --decrypt <path>),
double-clicking a .glk file (--open <path>), or launched directly to setup menus.
"""

import os
import sys

from popup_ui import ContextMenuSetupPopup, PasswordPopup
from shell_integration import install_context_menu, uninstall_context_menu


def main() -> None:
    args = sys.argv[1:]

    if "--install-menu" in args:
        print(install_context_menu())
        return

    if "--uninstall-menu" in args:
        print(uninstall_context_menu())
        return

    mode = "auto"
    target = None

    for arg in args:
        if arg == "--encrypt":
            mode = "encrypt"
        elif arg == "--decrypt":
            mode = "decrypt"
        elif arg == "--open":
            mode = "open"
        elif not arg.startswith("-") and target is None:
            cleaned = arg.strip('"')
            if len(cleaned) > 3:
                cleaned = cleaned.rstrip("\\/")
            target = cleaned

    if target and os.path.exists(target):
        PasswordPopup(target, mode).run()
    else:
        ContextMenuSetupPopup().run()


if __name__ == "__main__":
    main()
