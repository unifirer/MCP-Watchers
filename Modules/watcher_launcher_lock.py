"""Port of the launcher's single-instance guard - beads mcpw-xeu.8, mcpw-xeu.7.

UNLIKE the other ported modules, the source of truth here is INLINE in the
launcher rather than a Modules\\watcher_*.ps1 sibling:

    Acquire-LauncherLock          ###1.watchers_for_...ps1:143-235
    Release-LauncherLock          ###1.watchers_for_...ps1:237-243
    Stop-PriorLauncherInstances   ###1.watchers_for_...ps1:261-334

That makes this file the FIRST extraction of launcher-inline logic into Python,
so the equivalence pinning is thinner than in test_ported_leaf_modules.py: the
functions cannot be dot-sourced standalone. tests/test_ported_launcher_lock.py
instead pins the two facts that are cheap to read back out of the .ps1 text -
the lock file name and the mutex name templates - and holds the Python to the
ORDERING documented at ###1...ps1:130-142.

TWO HAZARDS THIS FILE EXISTS TO CARRY, both verified by running code on
2026-09-23 (dev_tools/check_venv.py):

  mcpw-xeu.8 - ORDERING. The exclusive file lock is the authoritative gate and
  the named mutex is created UNDER it. The .NET Mutex(Boolean, String, Boolean&)
  constructor has a documented race under concurrent creation: two processes can
  both observe createdNew=true. Python has no such race, which is exactly why the
  ordering must be preserved DELIBERATELY rather than "naturally" - a Python-
  idiomatic rewrite would put the mutex first because it is the more obvious
  primitive, and that silently reintroduces mcpw-ybs-class double-launch. The
  failure mode is a second launcher running, which a green test run does not
  reveal.

  mcpw-xeu.7 - WAIT_ABANDONED. At ###1...ps1:283 PowerShell catches
  AbandonedMutexException. win32event raises no such exception; WaitForSingleObject
  returns 128 instead. A naive `rc == 0` therefore reads an ABANDONED mutex as
  "not held", Stop-PriorLauncherInstances returns early at :285, and the takeover
  plus its PID-scoped orphan reap are silently skipped - while WAIT_ABANDONED has
  in fact granted ownership, which is then leaked, so every SUBSEQUENT launch
  repeats the skip. Stealthy orphan leak, not a deadlock. `wait_result_is_owned`
  below is the single place that knowledge lives.

SAFE TO IMPORT: pywin32 is imported lazily inside the helpers, so importing this
module never fails on a machine without it.

TWO REPRESENTATIONS EXIST UNTIL THE LAUNCHER IS PORTED. The PowerShell is still
live and nothing in the launcher calls this file yet.
"""
import json
import os
import random
import time
from typing import NamedTuple, Optional

# --- Constants pinned to the .ps1 -------------------------------------------

LOCK_FILE_NAME = "###1-launcher.lock"
LAUNCHER_MUTEX_TEMPLATE = "Global\\VAD_Watchers_Launcher_{key}"
TAKEOVER_MUTEX_TEMPLATE = "Global\\VAD_Watchers_Takeover_{key}"

# WaitForSingleObject return codes. win32event exposes WAIT_OBJECT_0 but not
# WAIT_ABANDONED; 128 is what the API actually returns (verified, mcpw-xeu.7).
WAIT_OBJECT_0 = 0x0
WAIT_ABANDONED = 0x80  # 128
WAIT_TIMEOUT = 0x102  # 258

MAX_RETRIES = 3
_JITTER_MIN_MS = 50
_JITTER_MAX_MS = 199  # Get-Random -Maximum 200 is exclusive


class LauncherLock(NamedTuple):
    """What a successful acquisition holds - mirrors the .ps1 PSCustomObject."""

    mutex: Optional[object]
    file_handle: Optional[object]
    lock_file: str


# --- Monkeypatchable seams --------------------------------------------------
#
# Every Windows call goes through one of these so the suite can assert the
# ORDERING and the refusal path without racing real processes. The orchestration
# around them - which is where both hazards live - is not injectable.

def _open_exclusive(path):
    """CREATE_ALWAYS + GENERIC_WRITE + FILE_SHARE_READ. The atomic gate.

    FILE_SHARE_READ is deliberate: a contender must still be able to OPEN the
    file to read the holder's PID. Only sole WRITE access is exclusive.
    """
    import win32con
    import win32file

    return win32file.CreateFile(
        path,
        win32con.GENERIC_WRITE,
        win32file.FILE_SHARE_READ,
        None,
        win32con.CREATE_ALWAYS,
        win32con.FILE_ATTRIBUTE_NORMAL,
        None,
    )


def _open_shared(path):
    """OPEN_EXISTING for read, sharing read AND write (holder may be writing)."""
    import win32con
    import win32file

    return win32file.CreateFile(
        path,
        win32con.GENERIC_READ,
        win32file.FILE_SHARE_READ | win32file.FILE_SHARE_WRITE,
        None,
        win32con.OPEN_EXISTING,
        win32con.FILE_ATTRIBUTE_NORMAL,
        None,
    )


def _write(handle, data):
    import win32file

    win32file.WriteFile(handle, data)


def _close(handle):
    import win32file

    try:
        win32file.CloseHandle(handle)
    except Exception:
        pass


def _create_mutex(name, owned):
    import win32event

    return win32event.CreateMutex(None, bool(owned), name)


def _release_mutex(handle):
    import win32event

    try:
        win32event.ReleaseMutex(handle)
    except Exception:
        pass


def _dispose(handle):
    try:
        handle.Close()
    except Exception:
        pass


def _pid_alive(pid):
    try:
        import psutil

        return bool(pid) and psutil.pid_exists(int(pid))
    except Exception:
        return False


def _sleep_ms(ms):
    time.sleep(ms / 1000.0)


def _now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime())


# --- Names ------------------------------------------------------------------

def launcher_lock_dir(key=None, local_app_data=None):
    """%LOCALAPPDATA%\\watchers\\<key> - same shape as the teardown state dir."""
    if key is None:
        from Modules import watcher_workspace

        key = watcher_workspace.get_watchers_workspace_key()
    base = local_app_data if local_app_data is not None else os.environ.get("LOCALAPPDATA", ".")
    return os.path.join(base, "watchers", key)


def launcher_lock_path(key=None, local_app_data=None):
    return os.path.join(launcher_lock_dir(key, local_app_data), LOCK_FILE_NAME)


def launcher_mutex_name(key=None):
    if not key:
        # An absent OR EMPTY key would otherwise produce the bare
        # "Global\VAD_Watchers_Launcher_" name, which is machine-global and is
        # exactly the mcpw-ybs.4 hazard (###1...ps1:149-156).
        key = os.environ.get("VAD_WATCHERS_WORKSPACE_KEY") or "default"
    return LAUNCHER_MUTEX_TEMPLATE.format(key=key)


def takeover_mutex_name(key=None):
    # Review fix (mw-9to): fall back to "default" for an absent key, matching
    # launcher_mutex_name, so an empty key never yields a bare mutex name.
    if not key:
        key = os.environ.get("VAD_WATCHERS_WORKSPACE_KEY") or "default"
    return TAKEOVER_MUTEX_TEMPLATE.format(key=key)


# --- mcpw-xeu.7: the abandoned-mutex rule, in exactly one place -------------

def wait_result_is_owned(rc):
    """True when a WaitForSingleObject result means "you now own it".

    WAIT_ABANDONED (128) DOES grant ownership - the previous owner died while
    holding it - so it must be treated as acquired. Treating it as a failure is
    the mcpw-xeu.7 bug: the takeover is skipped AND the granted ownership is
    leaked, so the skip repeats on every later launch.
    """
    return rc in (WAIT_OBJECT_0, WAIT_ABANDONED)


def wait_for_takeover_mutex(handle, timeout_ms=15000):
    """Bounded wait on the takeover mutex. Returns True when we may proceed."""
    import win32event

    rc = win32event.WaitForSingleObject(handle, int(timeout_ms))
    return wait_result_is_owned(rc)


# --- Acquisition ------------------------------------------------------------

def _ensure_parent_dir(path):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        try:
            os.makedirs(parent, exist_ok=True)
        except Exception:
            pass


def _read_holder_pid(path):
    """Read the holder's PID out of a locked lock file. 0 when unreadable."""
    try:
        handle = _open_shared(path)
    except Exception:
        return 0
    try:
        import win32file

        chunks = []
        while True:
            rc, data = win32file.ReadFile(handle, 4096)
            if not data:
                break
            chunks.append(data)
            if rc != 0:
                break
        raw = b"".join(chunks).decode("utf-8", errors="replace")
    except Exception:
        return 0
    finally:
        _close(handle)

    if not raw:
        return 0
    try:
        payload = json.loads(raw)
    except Exception:
        return 0
    try:
        return int(payload.get("Pid") or 0)
    except Exception:
        return 0


def acquire_launcher_lock(lock_file, launcher_name, mutex_name=None, *,
                          max_retries=MAX_RETRIES, pid=None, events=None):
    """FIRST-WINS single-instance acquisition. Returns LauncherLock or None.

    None means "a LIVE launcher already holds the lock - exit 0". The caller
    must not treat that as an error.

    Ordering is the whole point (mcpw-xeu.8): the exclusive file lock is taken
    FIRST and the named mutex is created UNDER it. Pass `events` (a list) to have
    the ordering recorded for assertions; the entries are appended by this
    function around the injectable seams, not by the seams themselves.
    """
    if not mutex_name:
        mutex_name = launcher_mutex_name()
    if pid is None:
        pid = os.getpid()

    def note(*entry):
        if events is not None:
            events.append(entry)

    for attempt in range(max_retries + 1):
        if attempt > 0:
            _sleep_ms(random.randint(_JITTER_MIN_MS, _JITTER_MAX_MS))

        _ensure_parent_dir(lock_file)

        # --- Authoritative atomic gate. ---
        try:
            handle = _open_exclusive(lock_file)
        except Exception:
            note("file-lock", "refused", attempt)
            holder_pid = _read_holder_pid(lock_file)
            if holder_pid > 0 and _pid_alive(holder_pid):
                note("refused-at", "file-gate", holder_pid)
                return None
            note("stale-lock", "retry", holder_pid)
            continue

        note("file-lock", "acquired", attempt)

        # We hold the gate: write our PID for the observability / stale-break.
        payload = json.dumps(
            {"Pid": int(pid), "StartedAt": _now_iso(), "Launcher": launcher_name},
            separators=(",", ":"),
        ).encode("utf-8")
        try:
            _write(handle, payload)
        except Exception:
            _close(handle)
            note("pid-write", "failed", attempt)
            continue

        # --- Secondary signal, created UNDER the file lock. ---
        # Failure here is non-fatal: the file lock is authoritative, so we are
        # still the live launcher (###1...ps1:221-225).
        mutex = None
        try:
            mutex = _create_mutex(mutex_name, True)
            note("mutex", "created", attempt)
        except Exception:
            note("mutex", "unavailable", attempt)

        return LauncherLock(mutex=mutex, file_handle=handle, lock_file=lock_file)

    note("give-up", "after-retries", max_retries + 1)
    return None


def release_launcher_lock(lock_obj):
    """Release in the .ps1's order: stream, then mutex, then the file."""
    if lock_obj is None:
        return
    try:
        if lock_obj.file_handle is not None:
            # Flush is best-effort. A missing pywin32 must not skip the close:
            # the pinned order is stream, then mutex, then the file, and only
            # the close itself advances that sequence.
            try:
                import win32file

                win32file.FlushFileBuffers(lock_obj.file_handle)
            except Exception:
                pass
            _close(lock_obj.file_handle)
    except Exception:
        pass
    try:
        if lock_obj.mutex is not None:
            _release_mutex(lock_obj.mutex)
            _dispose(lock_obj.mutex)
    except Exception:
        pass
    try:
        if lock_obj.lock_file and os.path.exists(lock_obj.lock_file):
            os.remove(lock_obj.lock_file)
    except Exception:
        pass
