"""Check that the repo venv is CAPABLE, not merely present.

Answers one question: can this interpreter actually do what the launcher's
Python port needs? Presence is not capability - a venv that imports psutil but
cannot create an exclusive lock file passes an import check and still breaks the
single-instance guard.

Run it with the pinned interpreter:

    .venv\\Scripts\\python.exe dev_tools\\check_venv.py

Exit 0 = every check passed. Exit 1 = at least one check failed and is named.

The three gating primitives are the ones the feasibility report identified
(reports/2026-09-23-python-conversion-feasibility.md), each verified by running
it rather than by reading docs:

  1. named mutex (win32event)          - secondary single-instance guard
  2. exclusive lock file + SHARE_READ  - the AUTHORITATIVE gate
  3. job object + KILL_ON_JOB_CLOSE    - pane lifetime, replaces the Add-Type
                                         C# P/Invoke block in
                                         Modules/watcher_job_helpers.ps1:844-931

It also checks that WAIT_ABANDONED is exposed, because mcpw-xeu.7 depends on it:
win32event has no AbandonedMutexException, and a naive `rc == 0` test silently
skips the prior-launcher takeover.

Tracked as mcpw-xeu.1.
"""
import gc
import os
import subprocess
import sys
import time

fails = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + (("  [" + str(detail) + "]") if detail else ""))
    if not ok:
        fails.append(name)


print("interpreter:", sys.executable)
print("version:    ", sys.version.split()[0])
print()

# 1. The imports the port cannot work without.
for mod in ["psutil", "win32api", "win32event", "win32file", "win32job", "pywintypes", "pytest"]:
    try:
        __import__(mod)
        check("import " + mod, True)
    except Exception as exc:
        check("import " + mod, False, repr(exc))

import psutil
import pywintypes
import win32api
import win32con
import win32event
import win32file
import win32job

print()

# 2. Named mutex - the secondary single-instance guard.
#    WAIT_ABANDONED (128) is the value the port must treat as "held".
name = "Local\\mcpw-venv-check"
mutex = win32event.CreateMutex(None, False, name)
rc = win32event.WaitForSingleObject(mutex, 5000)
check("mutex acquired", rc == win32event.WAIT_OBJECT_0, "rc=" + str(rc))
check("WAIT_ABANDONED is exposed", win32event.WAIT_ABANDONED == 128, "=" + str(win32event.WAIT_ABANDONED))
win32event.ReleaseMutex(mutex)
win32api.CloseHandle(mutex)

print()

# 3. Exclusive lock file with FILE_SHARE_READ - the AUTHORITATIVE gate.
#    One writer must exclude a second writer while still allowing readers.
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
OPEN_EXISTING = 3
SHARE_READ = 0x00000001
SHARE_WRITE = 0x00000002

lock_path = os.path.join(os.environ.get("TEMP", "."), "mcpw-venv-check.lock")
with open(lock_path, "w") as fh:
    fh.write('{"Pid":%d}' % os.getpid())

holder = None
second_writer_refused = False
reader_allowed = False
try:
    holder = win32file.CreateFile(lock_path, GENERIC_WRITE, SHARE_READ, None, OPEN_EXISTING, 0, None)
    check("first writer acquired the gate", True)

    try:
        probe = win32file.CreateFile(lock_path, GENERIC_WRITE, SHARE_READ, None, OPEN_EXISTING, 0, None)
        win32file.CloseHandle(probe)
        print("      second writer SUCCEEDED - gate is not exclusive")
    except pywintypes.error as exc:
        second_writer_refused = True
        print("      second writer refused: winerror", exc.args[0])

    try:
        reader = win32file.CreateFile(lock_path, GENERIC_READ, SHARE_READ | SHARE_WRITE, None, OPEN_EXISTING, 0, None)
        data = win32file.ReadFile(reader, 64)
        win32file.CloseHandle(reader)
        reader_allowed = True
        print("      reader allowed:", data[1])
    except pywintypes.error as exc:
        print("      reader refused: winerror", exc.args[0])
except pywintypes.error as exc:
    check("first writer acquired the gate", False, repr(exc))
finally:
    if holder is not None:
        win32file.CloseHandle(holder)

check("second writer refused (exclusive gate)", second_writer_refused)
check("reader allowed while writer holds", reader_allowed)
try:
    os.remove(lock_path)
except OSError:
    pass

print()

# 4. Job object with KILL_ON_JOB_CLOSE - the pane lifetime guarantee.
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
JobObjectExtendedLimitInformation = 9

job = win32job.CreateJobObject(None, "mcpw-venv-check-job")
info = win32job.QueryInformationJobObject(job, JobObjectExtendedLimitInformation)
info["BasicLimitInformation"]["LimitFlags"] = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
win32job.SetInformationJobObject(job, JobObjectExtendedLimitInformation, info)
check("KILL_ON_JOB_CLOSE set", True)

child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
hproc = win32api.OpenProcess(win32con.PROCESS_SET_QUOTA | win32con.PROCESS_TERMINATE, False, child.pid)
win32job.AssignProcessToJobObject(job, hproc)
time.sleep(1.0)
alive_before = psutil.pid_exists(child.pid)
check("child alive before job close", alive_before)

win32api.CloseHandle(hproc)
job.Close()
gc.collect()
time.sleep(1.5)

alive_after = psutil.pid_exists(child.pid)
check("child dead after job close", not alive_after)
if alive_after:
    child.kill()
    child.wait(timeout=10)

print()

# 5. psutil tree + command line - replaces Get-CimInstance Win32_Process.
me = psutil.Process()
try:
    kids = me.children(recursive=True)
    check("psutil children(recursive=True)", isinstance(kids, list), str(len(kids)) + " child(ren)")
except Exception as exc:
    check("psutil children(recursive=True)", False, repr(exc))
try:
    check("psutil cmdline()", bool(me.cmdline()))
except Exception as exc:
    check("psutil cmdline()", False, repr(exc))

print()
if fails:
    print("RESULT: FAILED - " + str(len(fails)) + " of the checks did not pass: " + ", ".join(fails))
    sys.exit(1)
print("RESULT: all checks passed")
