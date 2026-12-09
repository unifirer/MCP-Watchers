"""Acceptance suite for the ported single-instance guard - beads mcpw-xeu.8, mcpw-xeu.7.

The two hazards this port must not drop are both about ORDERING and about a
SILENT success, so neither can be verified by "it acquired the lock":

  mcpw-xeu.8 - the exclusive file lock is taken BEFORE the named mutex, and a
  contender is refused AT THE FILE GATE. Both are asserted from an `events`
  trace, not inferred from the outcome: a mutex-first port would also acquire
  "successfully" in a single-process test and only misbehave under the real
  concurrent-creation race.

  mcpw-xeu.7 - WAIT_ABANDONED (128) grants ownership. Asserted twice: by unit
  test on wait_result_is_owned, and by a LIVE two-process reproduction that
  TerminateProcess-kills the owner while a second handle keeps the kernel object
  alive, because that is the only configuration in which 128 is observable at
  all (with a single handle the object is destroyed with the owner and the next
  CreateMutex reports a fresh object).
"""
import os
import random
import re
import subprocess
import sys

import pytest
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Modules import watcher_launcher_lock as lock  # noqa: E402

LAUNCHER_PS1 = ROOT / "###1.watchers_for_memtrace_grepai_graphenium_graphify-rs_repowise.ps1"


def _launcher_source():
    return LAUNCHER_PS1.read_text(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------------------
# 1. Equivalence: names pinned against the launcher text
# ---------------------------------------------------------------------------

def test_lock_file_name_matches_launcher():
    """The '###1-launcher.lock' literal is matched by pane tailers and tests."""
    assert lock.LOCK_FILE_NAME == "###1-launcher.lock"
    assert "'###1-launcher.lock'" in _launcher_source()


def test_mutex_name_templates_match_launcher():
    src = _launcher_source()
    assert 'Global\\VAD_Watchers_Launcher_' in src
    assert 'Global\\VAD_Watchers_Takeover_' in src
    assert lock.launcher_mutex_name("ad90e3fb") == "Global\\VAD_Watchers_Launcher_ad90e3fb"
    assert lock.takeover_mutex_name("ad90e3fb") == "Global\\VAD_Watchers_Takeover_ad90e3fb"


def test_absent_workspace_key_falls_back_to_default_not_bare_name():
    """An empty key must not silently restore the machine-global hazard."""
    assert lock.launcher_mutex_name("") == "Global\\VAD_Watchers_Launcher_default"


# ---------------------------------------------------------------------------
# 2. mcpw-xeu.8: the ordering
# ---------------------------------------------------------------------------

class _FakeWin32Error(Exception):
    pass


def test_mutex_is_created_after_the_file_lock(monkeypatch, tmp_path):
    """The ordering itself, not the outcome: file gate first, mutex under it."""
    path = str(tmp_path / lock.LOCK_FILE_NAME)
    events = []
    monkeypatch.setattr(lock, "_open_exclusive", lambda p: object())
    monkeypatch.setattr(lock, "_write", lambda h, d: None)
    monkeypatch.setattr(lock, "_create_mutex", lambda n, o: object())

    result = lock.acquire_launcher_lock(path, "###1", events=events)

    assert result is not None
    kinds = [e[0] for e in events]
    assert kinds.index("file-lock") < kinds.index("mutex"), events


def test_second_launcher_is_refused_at_the_file_gate(monkeypatch, tmp_path):
    """A LIVE holder refuses the contender at the file gate, mutex untouched."""
    path = str(tmp_path / lock.LOCK_FILE_NAME)
    events = []
    monkeypatch.setattr(lock, "_open_exclusive", lambda p: (_ for _ in ()).throw(_FakeWin32Error(32)))
    monkeypatch.setattr(lock, "_read_holder_pid", lambda p: 4242)
    monkeypatch.setattr(lock, "_pid_alive", lambda pid: True)

    result = lock.acquire_launcher_lock(path, "###1", events=events)

    assert result is None
    assert ("refused-at", "file-gate", 4242) in events
    assert not [e for e in events if e[0] == "mutex"], events


def test_stale_lock_is_broken_and_retried(monkeypatch, tmp_path):
    """A DEAD holder is not first-wins: retry and acquire."""
    path = str(tmp_path / lock.LOCK_FILE_NAME)
    events = []
    state = {"n": 0}

    def _flaky(p):
        state["n"] += 1
        if state["n"] == 1:
            raise _FakeWin32Error(32)
        return object()

    monkeypatch.setattr(lock, "_open_exclusive", _flaky)
    monkeypatch.setattr(lock, "_read_holder_pid", lambda p: 4242)
    monkeypatch.setattr(lock, "_pid_alive", lambda pid: False)
    monkeypatch.setattr(lock, "_write", lambda h, d: None)
    monkeypatch.setattr(lock, "_create_mutex", lambda n, o: object())
    monkeypatch.setattr(lock, "_sleep_ms", lambda ms: None)

    result = lock.acquire_launcher_lock(path, "###1", events=events)

    assert result is not None
    assert ("stale-lock", "retry", 4242) in events
    assert ("file-lock", "acquired", 1) in events


def test_gives_up_rather_than_spinning_forever(monkeypatch, tmp_path):
    path = str(tmp_path / lock.LOCK_FILE_NAME)
    events = []
    monkeypatch.setattr(lock, "_open_exclusive", lambda p: (_ for _ in ()).throw(_FakeWin32Error(32)))
    monkeypatch.setattr(lock, "_read_holder_pid", lambda p: 0)
    monkeypatch.setattr(lock, "_sleep_ms", lambda ms: None)

    assert lock.acquire_launcher_lock(path, "###1", events=events) is None
    assert ("give-up", "after-retries", lock.MAX_RETRIES + 1) in events


def test_release_order_is_stream_then_mutex_then_file(monkeypatch, tmp_path):
    path = tmp_path / lock.LOCK_FILE_NAME
    path.write_text("held", encoding="utf-8")
    calls = []
    monkeypatch.setattr(lock, "_close", lambda h: calls.append("stream"))
    monkeypatch.setattr(lock, "_release_mutex", lambda h: calls.append("mutex"))
    monkeypatch.setattr(lock, "_dispose", lambda h: None)

    lock.release_launcher_lock(lock.LauncherLock(mutex=object(), file_handle=object(), lock_file=str(path)))

    assert calls == ["stream", "mutex"], calls
    assert not path.exists()


@pytest.mark.skipif(sys.platform != "win32", reason="named mutex / win32event are Windows-only")
def test_real_second_process_is_refused_at_the_file_gate(tmp_path):
    """Not a mock: a real second process is refused by the real file gate.

    The child holds an exclusive handle; this process must fail to open it for
    write, read the child's PID back out through the FILE_SHARE_READ slot, see
    it alive, and return None WITHOUT ever creating the mutex.
    """
    path = str(tmp_path / lock.LOCK_FILE_NAME)
    holder = (
        "import os, sys, time\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from Modules import watcher_launcher_lock as lock\n"
        "held = lock.acquire_launcher_lock(sys.argv[2], 'child-holder')\n"
        "assert held is not None, 'child could not acquire'\n"
        "print('HELD %d' % os.getpid(), flush=True)\n"
        "time.sleep(30)\n"
    )
    proc = subprocess.Popen(
        [sys.executable, "-c", holder, str(ROOT), path],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        banner = proc.stdout.readline().strip()
        assert banner.startswith("HELD "), "child never acquired the lock: %r" % banner
        # The PID the lock file records is the child's OWN os.getpid(). It is not
        # necessarily proc.pid: under this sandbox the spawned interpreter is not
        # always the process Popen reports, so assert on what the guard actually
        # read, not on what the parent believes it spawned.
        holder_pid = int(banner.split()[1])

        events = []

        def _no_mutex(n, o):  # pragma: no cover - must never be reached
            raise AssertionError("mutex must not be created when refused at the file gate")

        original_create = lock._create_mutex
        lock._create_mutex = _no_mutex
        try:
            result = lock.acquire_launcher_lock(path, "###1", events=events)
        finally:
            lock._create_mutex = original_create

        assert result is None
        assert any(e[0] == "file-lock" and e[1] == "refused" for e in events), events
        assert ("refused-at", "file-gate", holder_pid) in events, events
    finally:
        proc.kill()
        proc.wait(timeout=15)


# ---------------------------------------------------------------------------
# 3. mcpw-xeu.7: WAIT_ABANDONED
# ---------------------------------------------------------------------------

def test_wait_result_is_owned_treats_abandoned_as_ownership():
    assert lock.WAIT_ABANDONED == 128
    assert lock.wait_result_is_owned(lock.WAIT_OBJECT_0) is True
    assert lock.wait_result_is_owned(lock.WAIT_ABANDONED) is True
    assert lock.wait_result_is_owned(lock.WAIT_TIMEOUT) is False


def test_the_naive_check_is_what_makes_128_a_bug():
    """Pin the failure being guarded against, so nobody 'simplifies' it back."""
    rc = lock.WAIT_ABANDONED
    assert (rc == 0) is False          # what the naive check sees: not held
    assert lock.wait_result_is_owned(rc) is True  # what is actually true: held


def test_wait_for_takeover_mutex_accepts_abandoned(monkeypatch):
    class _StubEvent:
        @staticmethod
        def WaitForSingleObject(handle, ms):
            return lock.WAIT_ABANDONED

    monkeypatch.setitem(sys.modules, "win32event", _StubEvent)
    assert lock.wait_for_takeover_mutex(object(), 15000) is True


def test_ps1_still_catches_abandoned_mutex_exception():
    """If the PowerShell side ever stops catching this, the pin must fail."""
    assert re.search(r"catch\s+\[System\.Threading\.AbandonedMutexException\]", _launcher_source())


@pytest.mark.skipif(sys.platform != "win32", reason="named mutex / win32event are Windows-only")
def test_live_abandoned_mutex_returns_128():
    """Real kernel reproduction: kill the owner while a second handle exists.

    With only one handle the mutex object dies with its owner and the next
    CreateMutex reports a fresh object (GetLastError 0, wait result 0), so
    abandonment is unobservable. Two handles are what make 128 appear - and two
    handles is exactly the two-launcher case ###1...ps1:283 exists to handle.
    """
    name = "Local\\MCPW_TEST_ABANDONED_%d_%s" % (os.getpid(), uuid.uuid4().hex[:8])
    owner = (
        "import sys, time, win32event\n"
        "h = win32event.CreateMutex(None, True, sys.argv[1])\n"
        "assert win32event.WaitForSingleObject(h, 0) == 0, 'owner did not get it'\n"
        "print('OWNED', flush=True)\n"
        "time.sleep(60)\n"
    )
    waiter = (
        "import sys, win32event\n"
        "h = win32event.CreateMutex(None, False, sys.argv[1])\n"
        "print('OPENED', flush=True)\n"
        "print('RC=%d' % win32event.WaitForSingleObject(h, 20000), flush=True)\n"
    )

    proc_owner = subprocess.Popen(
        [sys.executable, "-c", owner, name],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    proc_waiter = None
    try:
        assert proc_owner.stdout.readline().strip() == "OWNED"
        proc_waiter = subprocess.Popen(
            [sys.executable, "-c", waiter, name],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        assert proc_waiter.stdout.readline().strip() == "OPENED"

        import psutil

        psutil.Process(proc_owner.pid).terminate()  # TerminateProcess: no cleanup
        proc_owner.wait(timeout=15)

        line = proc_waiter.stdout.readline().strip()
        assert line == "RC=%d" % lock.WAIT_ABANDONED, line
        assert lock.wait_result_is_owned(int(line.split("=")[1])) is True
    finally:
        for proc in (proc_owner, proc_waiter):
            if proc is None:
                continue
            if proc.poll() is None:
                proc.kill()
            try:
                proc.wait(timeout=15)
            except Exception:
                pass


def test_random_jitter_is_bounded():
    for _ in range(200):
        value = random.randint(lock._JITTER_MIN_MS, lock._JITTER_MAX_MS)
        assert 50 <= value <= 199
