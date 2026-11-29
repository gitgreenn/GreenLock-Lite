<div align="center">

# 🔒 Green Lock Lite
### Ultra-Light Cross-Platform Context-Menu Encryption Utility

[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-0078D6?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/gitgreenn)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Cipher](https://img.shields.io/badge/Cipher-AES--256--GCM-00B0FF?style=for-the-badge&logo=security&logoColor=white)](https://en.wikipedia.org/wiki/Galois/Counter_Mode)
[![KDF](https://img.shields.io/badge/KDF-Argon2id-10B981?style=for-the-badge)](https://en.wikipedia.org/wiki/Argon2)
[![Size](https://img.shields.io/badge/Size-~15%20MB%20Standalone-10B981?style=for-the-badge)](https://github.com/gitgreenn)
[![Signed](https://img.shields.io/badge/Signed-Authenticode%20(gitgreen)-2ea44f?style=for-the-badge&logo=shield)](https://github.com/gitgreenn)

<p align="center">
  <b>Green Lock Lite</b> is a lightweight, zero-bloat encryption utility for <b>Windows</b>, <b>macOS</b>, and <b>Linux</b>.<br/>
  No heavy desktop dashboard. No CLI commands. Just right-click any file or folder to <b>Encrypt / Decrypt</b>, or double-click any <code>.glk</code> file to unlock, edit, and <b>auto-relock</b>.
</p>

</div>

---

## ✨ Features

- **🖱️ Strictly Context-Menu Driven**: Right-click any file or folder &rarr; **Green Lock** &rarr; **Encrypt with Green Lock** / **Decrypt with Green Lock**.
- **🔓 Double-Click & Auto-Relock**: Double-clicking any `.glk` file asks for your password, opens the file in your default app (e.g. Notepad, Photos, PDF viewer), and **automatically re-locks & wipes the temp copy** when you save and close.
- **📁 Visual Folder Lock Icon (`🔒`)**: Encrypting a folder locks all files in-place and updates the folder icon to a padlock (`🔒`) via Windows `SHGetSetFolderCustomSettings` / Linux `.directory` + `gio` — restoring the original icon on decrypt.
- **🪟 Compact Black Acrylic Glass Popup**: Borderless, draggable, pure-black frosted blur popup (`340×174 px`) with smooth fade-in, focus glow, inline `Password` / `Confirm Password` placeholders, and a thin straight-line progress bar.
- **🛡️ Military-Grade Cryptography**: **Argon2id** (64 MB RAM, 3 iterations, 4 threads) + **1 MB chunked AES-256-GCM** AEAD with atomic `.tmp` writes so your original data is never corrupted on power loss or low disk space.
- **🌍 Cross-Platform**: Supports **Windows 10/11**, **macOS** (Finder Quick Actions), and **Linux** (Nautilus, Nemo, KDE Dolphin).

---

## 🚀 Installation

### Option 1: Windows (One-Click Installer — No Python Required)
1. Download **`GreenLockLiteSetup.exe`** (~25.9 MB, signed by `gitgreen`).
2. Run it and click **Install**.
3. Done — installs to `%LOCALAPPDATA%\Programs\GreenLockLite\` (no admin rights required) and registers right-click menus + `.glk` file icons.

*(Tip: On Windows 11, right-click items appear under **Shift + Right-Click** or **Show more options** without altering your native Windows 11 menu).*

### Option 2: macOS & Linux (Auto-Detecting Installer)
```bash
chmod +x install.sh
./install.sh
```
Automatically detects **macOS** vs. **Linux**, checks/installs `python3` & `tkinter`, creates an isolated `venv` with `cryptography` and `argon2-cffi`, and registers:
- **macOS**: Finder Quick Actions in `~/Library/Services/` (`Green Lock - Encrypt` / `Decrypt`).
- **Linux**: Context menus for **Nautilus**, **Nemo**, and **KDE Dolphin**, plus `.glk` MIME handler.

### Option 3: Run Directly From Source
```bash
pip install -r requirements.txt
python main.py --install-menu
```

---

## 🔐 How It Works

### Cryptographic Format (`GLKL v1`)
- **Key Derivation**: `Argon2id` (`memory_cost=65536 KiB`, `time_cost=3`, `parallelism=4`, `hash_len=32`) with a unique random 16-byte salt per file.
- **Cipher**: `AES-256-GCM` streaming in **1 MB chunks** (`CHUNK_SIZE = 1048576`), using a monotonically incremented 96-bit nonce and authenticated AAD (`header + chunk_index`) per block.
- **Crash-Safe Atomic Writes**: Always writes to `<target>.tmp` first and only swaps (`os.replace`) and removes the source after every chunk passes authentication.
- **Memory & File Size Limits**: Constant ~68 MB RAM usage regardless of file size; supports multi-gigabyte files (up to 4 PB per file).

### Double-Click Auto-Relock Flow
1. Double-click `notes.txt.glk` &rarr; enter password in the mini popup.
2. Popup hides immediately and opens `notes.txt` in your OS default app (`os.startfile` on Windows, `open -W` on macOS, `xdg-open` on Linux).
3. Background watcher monitors window title, exclusive file lock (`CreateFileW`), and file modification time.
4. When you save and close the editor (or after 15s idle for read-only viewers), any changes are re-encrypted back into `.glk`, the temporary plaintext is zero-wiped and deleted, and the process exits cleanly.

---

## 🏗️ Project Structure

```text
GreenLock-Lite/
├── .github/
│   └── workflows/
│       └── release.yml         # Automated Windows / macOS / Linux CI builds
├── assets/
│   ├── app.ico / app.png       # Application shield icon
│   ├── file.ico / file.png     # .glk encrypted file icon
│   └── folder_lock.ico / .png  # Locked folder padlock icon (🔒)
├── crypto_engine.py            # Streaming Argon2id + AES-256-GCM & folder lock icons
├── popup_ui.py                 # Compact Acrylic glass UI, placeholders & auto-relock watcher
├── shell_integration.py        # Windows (HKCU), macOS (Finder), Linux (Nautilus/Nemo/Dolphin)
├── main.py                     # Entrypoint (--encrypt / --decrypt / --open / --install-menu)
├── installer.py                # Cross-platform GUI & silent installer
├── install.sh                  # Auto-detecting macOS & Linux bootstrap script
├── requirements.txt            # cryptography, argon2-cffi
└── .gitignore
```

---

## 🛠️ Building Executables From Source

Install PyInstaller:
```bash
pip install pyinstaller
```

### Windows (`.exe` + Setup Wizard)
```cmd
pyinstaller --noconsole --onefile --clean --icon=assets/app.ico --add-data "assets;assets" --name GreenLockLite main.py
mkdir payload_build
copy dist\GreenLockLite.exe payload_build\
pyinstaller --noconsole --onefile --clean --icon=assets/app.ico --add-data "assets;assets" --add-data "payload_build;payload" --name GreenLockLiteSetup installer.py
```

### macOS (`.app` / Binary)
```bash
pyinstaller --windowed --onefile --icon=assets/app.png --add-data "assets:assets" --name GreenLockLite main.py
```

### Linux (Single Binary)
```bash
pyinstaller --noconsole --onefile --add-data "assets:assets" --name GreenLockLite main.py
```

---

## 🗑️ Uninstalling

- **Windows**: Run `%LOCALAPPDATA%\Programs\GreenLockLite\Uninstall.bat` (or uninstall **Green Lock Lite** from Windows Settings &rarr; Installed Apps).
- **macOS / Linux**: Run `~/.local/share/GreenLockLite/uninstall.sh` (Linux) or `~/Applications/GreenLockLite/uninstall.sh` (macOS).
- **From Source**: `python main.py --uninstall-menu`.

---

<div align="center">
  <sub>Green Lock Lite • Lightweight Cross-Platform Encryption</sub>
</div>
