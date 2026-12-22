"""Cross-platform private file/directory permissions for Sprint 5 audit writers.

- POSIX (macOS, Linux, Colab, Cloud, WSL2): uses `os.fchmod(fd, 0o600)`,
  `os.chmod(path, 0o700)`, and `stat.S_IMODE` unchanged.
- Native Windows (`os.name == "nt"`): restricts the file/directory ACL to the
  current user SID via built-in `icacls.exe` with inheritance removed, and
  verifies owner-only ACEs on read. Fails closed with `OSError` on any error.
"""

from __future__ import annotations

import csv
import io
import os
import re
import stat
import subprocess
from functools import lru_cache
from pathlib import Path


_SID_PATTERN = re.compile(r"^S-1-\d+(?:-\d+)+$")
_SYSTEM_DIR = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"


@lru_cache(maxsize=1)
def _windows_current_user_identity() -> tuple[str, str]:
    """Resolve the current Windows user's (account_name, SID) via built-in whoami.exe."""
    whoami_exe = _SYSTEM_DIR / "whoami.exe"
    cmd = [str(whoami_exe if whoami_exe.is_file() else "whoami"), "/user", "/fo", "csv", "/nh"]
    result = subprocess.run(cmd, capture_output=True, text=True, shell=False, timeout=10, check=False)
    if result.returncode != 0 or not result.stdout.strip():
        raise OSError("windows_sid_lookup_failed")
    rows = list(csv.reader(io.StringIO(result.stdout.strip())))
    if not rows or len(rows[0]) < 2:
        raise OSError("windows_sid_parse_failed")
    account = rows[0][0].strip()
    sid = rows[0][1].strip()
    if not account or _SID_PATTERN.fullmatch(sid) is None:
        raise OSError("windows_sid_invalid")
    return account, sid


_REMOVED_DEFAULT_PRINCIPALS = (
    "*S-1-5-18",      # NT AUTHORITY\SYSTEM
    "*S-1-5-32-544",  # BUILTIN\Administrators
    "*S-1-3-4",       # OWNER RIGHTS
    "*S-1-5-11",      # Authenticated Users
    "*S-1-5-32-545",  # BUILTIN\Users
    "*S-1-1-0",       # Everyone
)


def _apply_windows_private_acl(path: Path, *, is_dir: bool) -> None:
    """Remove inherited and default ACL entries; grant Full Control only to current user SID."""
    _, sid = _windows_current_user_identity()
    icacls_exe = _SYSTEM_DIR / "icacls.exe"
    perm = f"*{sid}:(OI)(CI)(F)" if is_dir else f"*{sid}:(F)"
    remove_args: list[str] = []
    for principal in _REMOVED_DEFAULT_PRINCIPALS:
        if principal.casefold() != f"*{sid}".casefold():
            remove_args.extend(["/remove:g", principal])
    cmd = [
        str(icacls_exe if icacls_exe.is_file() else "icacls"),
        str(path),
        "/inheritance:r",
        "/grant:r",
        perm,
        *remove_args,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, shell=False, timeout=10, check=False)
    if result.returncode != 0:
        raise OSError("windows_acl_update_failed")


def _windows_acl_is_owner_only(path: Path) -> bool:
    """Return True iff icacls reports exactly one non-inherited ACE for the current user."""
    try:
        account, sid = _windows_current_user_identity()
    except OSError:
        return False
    icacls_exe = _SYSTEM_DIR / "icacls.exe"
    cmd = [str(icacls_exe if icacls_exe.is_file() else "icacls"), str(path)]
    result = subprocess.run(cmd, capture_output=True, text=True, shell=False, timeout=10, check=False)
    if result.returncode != 0:
        return False
    prefix = str(path)
    aces: list[str] = []
    for raw_line in result.stdout.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("Successfully processed "):
            continue
        if line.casefold().startswith(prefix.casefold() + " "):
            line = line[len(prefix) :].strip()
        aces.append(line)
    if len(aces) != 1:
        return False
    entry = aces[0]
    if "(I)" in entry or ":" not in entry:
        return False
    principal = entry.split(":", 1)[0].strip()
    return principal.casefold() in {account.casefold(), sid.casefold(), f"*{sid}".casefold()}


def restrict_private_file(fd: int, path: Path) -> None:
    """Restrict an open regular file to the current user (0600 on POSIX, owner-only ACL on Windows)."""
    if hasattr(os, "fchmod"):
        os.fchmod(fd, 0o600)
        return
    if os.name == "nt":
        _apply_windows_private_acl(path, is_dir=False)
        return
    raise OSError("unsupported_platform_file_permissions")


def restrict_private_dir(path: Path) -> None:
    """Restrict a directory to the current user (0700 on POSIX, owner-only ACL on Windows)."""
    if hasattr(os, "fchmod"):
        os.chmod(path, 0o700)
        return
    if os.name == "nt":
        _apply_windows_private_acl(path, is_dir=True)
        return
    raise OSError("unsupported_platform_dir_permissions")


def is_private_file(path: Path, st_mode: int) -> bool:
    """Verify a regular file is restricted to the current user (0600 on POSIX, owner-only ACL on Windows)."""
    if hasattr(os, "fchmod"):
        return stat.S_IMODE(st_mode) == 0o600
    if os.name == "nt":
        return _windows_acl_is_owner_only(path)
    return False


def is_private_dir(path: Path, st_mode: int) -> bool:
    """Verify a directory is restricted to the current user (0700 on POSIX, owner-only ACL on Windows)."""
    if hasattr(os, "fchmod"):
        return stat.S_IMODE(st_mode) == 0o700
    if os.name == "nt":
        return _windows_acl_is_owner_only(path)
    return False
