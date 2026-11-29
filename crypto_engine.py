"""
GreenLock Lite - Lightweight Cross-Platform Cryptographic Engine
Uses Argon2id (64 MB, 3 passes, 4 threads) + Chunked AES-256-GCM (1 MB blocks).
Supports single files, in-place folder encryption with lock icons, and temporary session unlock.
"""

import ctypes
import os
import platform
import shutil
import struct
import subprocess
from typing import Callable, Optional

from argon2.low_level import Type, hash_secret_raw
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"GLKL"
VERSION = 1
CHUNK_SIZE = 1024 * 1024  # 1 MB
SALT_LEN = 16
NONCE_LEN = 12
KEY_LEN = 32
HEADER_FMT = "<4sHH16s12sQ"
HEADER_SIZE = struct.calcsize(HEADER_FMT)
FOLDER_LOCK_MARKER = ".glk_locked"
LOCK_META_FILES = {FOLDER_LOCK_MARKER, "desktop.ini", ".glk_icon.ico", ".glk_icon.png", ".directory"}

ProgressCallback = Optional[Callable[[float, str], None]]


def _resource_path(rel_path: str) -> str:
    import sys
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel_path)


def derive_key(password: str, salt: bytes) -> bytes:
    """Derive a 256-bit key using Argon2id."""
    return hash_secret_raw(
        secret=password.encode("utf-8"),
        salt=salt,
        time_cost=3,
        memory_cost=65536,  # 64 MB
        parallelism=4,
        hash_len=KEY_LEN,
        type=Type.ID,
    )


def _chunk_nonce(base_nonce: bytes, index: int) -> bytes:
    """Compute a unique 96-bit nonce for chunk `index`."""
    prefix = base_nonce[:8]
    tail = int.from_bytes(base_nonce[8:12], "big") ^ (index & 0xFFFFFFFF)
    return prefix + tail.to_bytes(4, "big")


def is_encrypted_file(path: str) -> bool:
    return os.path.isfile(path) and path.lower().endswith(".glk")


def is_locked_folder(path: str) -> bool:
    return os.path.isdir(path) and os.path.exists(os.path.join(path, FOLDER_LOCK_MARKER))


def _encrypt_stream(
    src_path: str,
    dest_path: str,
    password: str,
    progress_cb: ProgressCallback = None,
    label: str = "Encrypting",
) -> None:
    tmp_path = f"{dest_path}.tmp"
    file_size = os.path.getsize(src_path)

    if progress_cb:
        progress_cb(5, "Deriving encryption key (Argon2id)...")

    salt = os.urandom(SALT_LEN)
    base_nonce = os.urandom(NONCE_LEN)
    key = derive_key(password, salt)
    aesgcm = AESGCM(key)
    header = struct.pack(HEADER_FMT, MAGIC, VERSION, 0, salt, base_nonce, file_size)

    try:
        processed = 0
        chunk_idx = 0
        with open(src_path, "rb") as fin, open(tmp_path, "wb") as fout:
            fout.write(header)
            while True:
                chunk = fin.read(CHUNK_SIZE)
                if not chunk and chunk_idx > 0:
                    break
                nonce = _chunk_nonce(base_nonce, chunk_idx)
                aad = header + struct.pack("<Q", chunk_idx)
                ct = aesgcm.encrypt(nonce, chunk, aad)
                fout.write(struct.pack("<I", len(ct)))
                fout.write(ct)

                processed += len(chunk)
                chunk_idx += 1
                if progress_cb and file_size > 0:
                    pct = 10 + (processed / file_size) * 85
                    progress_cb(pct, f"{label}... {int(pct)}%")
                if not chunk:
                    break

        os.replace(tmp_path, dest_path)
    except Exception:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        raise


def _decrypt_stream(
    src_path: str,
    dest_path: str,
    password: str,
    progress_cb: ProgressCallback = None,
    label: str = "Decrypting",
) -> None:
    tmp_path = f"{dest_path}.tmp"

    with open(src_path, "rb") as fin:
        header = fin.read(HEADER_SIZE)
        if len(header) < HEADER_SIZE:
            raise ValueError("Invalid or corrupted .glk file header.")

        magic, version, _flags, salt, base_nonce, orig_size = struct.unpack(HEADER_FMT, header)
        if magic != MAGIC or version != VERSION:
            raise ValueError("Unsupported or invalid .glk file format.")

        if progress_cb:
            progress_cb(5, "Verifying password (Argon2id)...")

        key = derive_key(password, salt)
        aesgcm = AESGCM(key)

        try:
            processed = 0
            chunk_idx = 0
            with open(tmp_path, "wb") as fout:
                while True:
                    len_bytes = fin.read(4)
                    if not len_bytes:
                        break
                    if len(len_bytes) < 4:
                        raise ValueError("Truncated encrypted chunk.")
                    ct_len = struct.unpack("<I", len_bytes)[0]
                    ct = fin.read(ct_len)
                    if len(ct) < ct_len:
                        raise ValueError("Truncated encrypted payload.")

                    nonce = _chunk_nonce(base_nonce, chunk_idx)
                    aad = header + struct.pack("<Q", chunk_idx)
                    try:
                        pt = aesgcm.decrypt(nonce, ct, aad)
                    except InvalidTag as exc:
                        raise ValueError("Incorrect password or tampered file.") from exc

                    fout.write(pt)
                    processed += len(pt)
                    chunk_idx += 1
                    if progress_cb and orig_size > 0:
                        pct = 10 + (processed / orig_size) * 85
                        progress_cb(pct, f"{label}... {int(pct)}%")

            if processed != orig_size:
                raise ValueError("File integrity check failed (size mismatch).")
        except Exception:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
            raise

    os.replace(tmp_path, dest_path)


def encrypt_file(
    src_path: str,
    password: str,
    keep_original: bool = False,
    progress_cb: ProgressCallback = None,
) -> str:
    """Encrypt a single file in-place to `<src_path>.glk`."""
    if not os.path.isfile(src_path):
        raise FileNotFoundError(f"File not found: {src_path}")
    if src_path.lower().endswith(".glk"):
        raise ValueError("File is already encrypted (.glk).")

    dest_path = f"{src_path}.glk"
    if os.path.exists(dest_path):
        raise FileExistsError(f"Already exists: {os.path.basename(dest_path)}")
    _encrypt_stream(src_path, dest_path, password, progress_cb, "Encrypting")
    if not keep_original:
        os.remove(src_path)

    if progress_cb:
        progress_cb(100, "Encrypted successfully!")
    return dest_path


def decrypt_file(
    src_path: str,
    password: str,
    keep_encrypted: bool = False,
    progress_cb: ProgressCallback = None,
) -> str:
    """Decrypt a `.glk` file in-place back to its original filename."""
    if not os.path.isfile(src_path):
        raise FileNotFoundError(f"File not found: {src_path}")

    dest_path = src_path[:-4] if src_path.lower().endswith(".glk") else f"{src_path}.decrypted"
    if os.path.exists(dest_path):
        raise FileExistsError(f"Target already exists: {os.path.basename(dest_path)}")
    _decrypt_stream(src_path, dest_path, password, progress_cb, "Decrypting")
    if not keep_encrypted:
        os.remove(src_path)

    if progress_cb:
        progress_cb(100, "Decrypted successfully!")
    return dest_path


def decrypt_to_temp(
    src_path: str,
    password: str,
    temp_dir: str,
    progress_cb: ProgressCallback = None,
) -> str:
    """Decrypt a `.glk` file into `temp_dir` for live editing/viewing without deleting the `.glk`."""
    if not os.path.isfile(src_path):
        raise FileNotFoundError(f"File not found: {src_path}")
    base = os.path.basename(src_path)
    orig_name = base[:-4] if base.lower().endswith(".glk") else f"{base}.unlocked"
    dest_path = os.path.join(temp_dir, orig_name)
    _decrypt_stream(src_path, dest_path, password, progress_cb, "Unlocking")
    if progress_cb:
        progress_cb(100, "Unlocked!")
    return dest_path


def reencrypt_from_temp(
    temp_plaintext_path: str,
    dest_glk_path: str,
    password: str,
    progress_cb: ProgressCallback = None,
) -> None:
    """Re-encrypt an edited temporary file back into `dest_glk_path`."""
    _encrypt_stream(temp_plaintext_path, dest_glk_path, password, progress_cb, "Re-locking")
    if progress_cb:
        progress_cb(100, "Saved & Re-locked!")


# ==============================================================================
# CROSS-PLATFORM LOCKED FOLDER ICON HELPERS
# ==============================================================================

def _win_notify_folder(folder_path: str) -> None:
    try:
        from ctypes import wintypes
        sh_notify = ctypes.windll.shell32.SHChangeNotify
        sh_notify.argtypes = [wintypes.LONG, wintypes.UINT, wintypes.LPCWSTR, wintypes.LPCWSTR]
        parent = os.path.dirname(folder_path)
        sh_notify(0x00002000, 0x0005, folder_path, None)  # SHCNE_UPDATEITEM
        sh_notify(0x00001000, 0x0005, folder_path, None)  # SHCNE_UPDATEDIR
        if parent:
            sh_notify(0x00001000, 0x0005, parent, None)
    except Exception:
        pass


def _win_set_folder_icon(folder_path: str, ico_path: Optional[str]) -> None:
    from ctypes import wintypes

    class SHFOLDERCUSTOMSETTINGS(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("dwMask", wintypes.DWORD),
            ("pvid", ctypes.c_void_p),
            ("pszWebViewTemplate", wintypes.LPWSTR),
            ("cchWebViewTemplate", wintypes.DWORD),
            ("pszWebViewTemplateVersion", wintypes.LPWSTR),
            ("pszInfoTip", wintypes.LPWSTR),
            ("cchInfoTip", wintypes.DWORD),
            ("pclsid", ctypes.c_void_p),
            ("dwFlags", wintypes.DWORD),
            ("pszIconFile", wintypes.LPWSTR),
            ("cchIconFile", wintypes.DWORD),
            ("iIconIndex", ctypes.c_int),
            ("pszLogo", wintypes.LPWSTR),
            ("cchLogo", wintypes.DWORD),
        ]

    fcs = SHFOLDERCUSTOMSETTINGS()
    fcs.dwSize = ctypes.sizeof(SHFOLDERCUSTOMSETTINGS)
    fcs.dwMask = 0x00000010  # FCSM_ICONFILE
    if ico_path:
        fcs.pszIconFile = ico_path
        fcs.cchIconFile = len(ico_path) + 1
        fcs.iIconIndex = 0
    else:
        fcs.pszIconFile = None
        fcs.cchIconFile = 0
        fcs.iIconIndex = 0

    # FCS_FORCEWRITE = 0x00000002
    ctypes.windll.shell32.SHGetSetFolderCustomSettings(ctypes.byref(fcs), folder_path, 0x00000002)


def _apply_folder_lock_icon(folder_path: str) -> None:
    system = platform.system()
    if system == "Windows":
        ico_src = _resource_path(os.path.join("assets", "folder_lock.ico"))
        if not os.path.exists(ico_src):
            ico_src = _resource_path(os.path.join("assets", "file.ico"))
        ico_dest = os.path.join(folder_path, ".glk_icon.ico")
        try:
            if os.path.exists(ico_src):
                shutil.copy2(ico_src, ico_dest)
                ctypes.windll.kernel32.SetFileAttributesW(ico_dest, 0x02 | 0x04)  # HIDDEN | SYSTEM
            _win_set_folder_icon(folder_path, ico_dest)
            _win_notify_folder(folder_path)
        except Exception:
            pass
    elif system == "Linux":
        png_src = _resource_path(os.path.join("assets", "folder_lock.png"))
        if not os.path.exists(png_src):
            png_src = _resource_path(os.path.join("assets", "file.png"))
        png_dest = os.path.join(folder_path, ".glk_icon.png")
        try:
            if os.path.exists(png_src):
                shutil.copy2(png_src, png_dest)
                with open(os.path.join(folder_path, ".directory"), "w", encoding="utf-8") as f:
                    f.write(f"[Desktop Entry]\nIcon={png_dest}\n")
                subprocess.run(
                    ["gio", "set", folder_path, "metadata::custom-icon", f"file://{png_dest}"],
                    capture_output=True,
                )
        except Exception:
            pass


def _remove_folder_lock_icon(folder_path: str) -> None:
    system = platform.system()
    if system == "Windows":
        try:
            _win_set_folder_icon(folder_path, None)
            attrs = ctypes.windll.kernel32.GetFileAttributesW(folder_path)
            if attrs != -1:
                ctypes.windll.kernel32.SetFileAttributesW(folder_path, attrs & ~0x01)
            for name in ("desktop.ini", ".glk_icon.ico"):
                p = os.path.join(folder_path, name)
                if os.path.exists(p):
                    ctypes.windll.kernel32.SetFileAttributesW(p, 0x80)  # NORMAL
                    os.remove(p)
            _win_notify_folder(folder_path)
        except Exception:
            pass
    elif system == "Linux":
        try:
            subprocess.run(["gio", "set", "-u", folder_path, "metadata::custom-icon"], capture_output=True)
            for name in (".directory", ".glk_icon.png"):
                p = os.path.join(folder_path, name)
                if os.path.exists(p):
                    os.remove(p)
        except Exception:
            pass


def encrypt_folder(
    folder_path: str,
    password: str,
    progress_cb: ProgressCallback = None,
) -> int:
    """Encrypt all non-encrypted files inside a folder in-place and apply lock icon."""
    if not os.path.isdir(folder_path):
        raise NotADirectoryError(f"Folder not found: {folder_path}")
    if is_locked_folder(folder_path):
        raise ValueError("Folder is already encrypted. Decrypt it first.")

    targets = []
    for root, _dirs, files in os.walk(folder_path):
        for name in files:
            if name in LOCK_META_FILES or name.lower().endswith(".glk") or name.lower().endswith(".tmp"):
                continue
            targets.append(os.path.join(root, name))

    if not targets:
        raise ValueError("No unencrypted files found in this folder.")

    if progress_cb:
        progress_cb(5, "Deriving folder key (Argon2id)...")

    total = len(targets)
    for idx, fpath in enumerate(targets):
        if progress_cb:
            pct = 10 + (idx / total) * 85
            progress_cb(pct, f"Encrypting ({idx + 1}/{total}): {os.path.basename(fpath)}")
        encrypt_file(fpath, password, keep_original=False)

    marker = os.path.join(folder_path, FOLDER_LOCK_MARKER)
    if platform.system() == "Windows" and os.path.exists(marker):
        try:
            ctypes.windll.kernel32.SetFileAttributesW(marker, 0x80)
        except Exception:
            pass
    with open(marker, "w", encoding="utf-8") as f:
        f.write("GreenLock Lite Protected Folder\n")
    if platform.system() == "Windows":
        try:
            ctypes.windll.kernel32.SetFileAttributesW(marker, 0x02)  # HIDDEN
        except Exception:
            pass

    _apply_folder_lock_icon(folder_path)

    if progress_cb:
        progress_cb(100, f"Encrypted {total} file(s) successfully!")
    return total


def decrypt_folder(
    folder_path: str,
    password: str,
    progress_cb: ProgressCallback = None,
) -> int:
    """Decrypt all `.glk` files inside a folder in-place and restore folder icon."""
    if not os.path.isdir(folder_path):
        raise NotADirectoryError(f"Folder not found: {folder_path}")

    targets = []
    for root, _dirs, files in os.walk(folder_path):
        for name in files:
            if name.lower().endswith(".glk"):
                targets.append(os.path.join(root, name))

    if not targets:
        raise ValueError("No encrypted (.glk) files found in this folder.")

    total = len(targets)
    for idx, fpath in enumerate(targets):
        if progress_cb:
            pct = 10 + (idx / total) * 85
            progress_cb(pct, f"Decrypting ({idx + 1}/{total}): {os.path.basename(fpath)}")
        decrypt_file(fpath, password, keep_encrypted=False)

    marker = os.path.join(folder_path, FOLDER_LOCK_MARKER)
    if os.path.exists(marker):
        os.remove(marker)

    _remove_folder_lock_icon(folder_path)

    if progress_cb:
        progress_cb(100, f"Decrypted {total} file(s) successfully!")
    return total
