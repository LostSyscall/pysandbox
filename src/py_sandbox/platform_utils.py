"""Platform-specific resource limiting utilities.

Unix: resource.setrlimit via preexec_fn
Windows: Job Objects via ctypes + watchdog
All platforms: stdlib-based watchdog for memory/timeout (primary enforcement)
No external dependencies — uses only stdlib (os, signal, ctypes, threading).
"""

import os
import sys
import ctypes
from ctypes import wintypes
import threading
import time
import signal


def get_preexec_fn(memory_mb: int, timeout_seconds: int):
    """Return a preexec_fn for Unix subprocess.Popen that sets resource limits.

    Returns None on Windows (preexec_fn is not supported on Windows).
    """
    if sys.platform == "win32":
        return None

    def _set_limits():
        import resource
        memory_bytes = memory_mb * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
        resource.setrlimit(resource.RLIMIT_CPU, (timeout_seconds, timeout_seconds + 2))
        # RLIMIT_NPROC removed — it is per-UID, not per-process; would affect all processes for the same user
        resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))

    return _set_limits


def try_create_windows_job(memory_mb: int, timeout_seconds: int) -> "WindowsJobObject | None":
    """Attempt to create a Windows Job Object. Returns None on failure (non-Windows or error)."""
    if sys.platform != "win32":
        return None
    try:
        return WindowsJobObject(memory_mb, timeout_seconds)
    except OSError:
        return None


# ── Windows Job Object ctypes definitions ──
# Complete structure definitions matching the Windows SDK headers.
# Key: JOBOBJECT_EXTENDED_LIMIT_INFORMATION has 6 fields, not 3!
# Missing JobMemoryLimit, PeakProcessMemoryUsed, PeakJobMemoryUsed was
# causing ERROR_BAD_LENGTH (24) from SetInformationJobObject.

if sys.platform == "win32":
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)

    class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
            ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_ulonglong),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_ulonglong),
            ("WriteOperationCount", ctypes.c_ulonglong),
            ("OtherOperationCount", ctypes.c_ulonglong),
            ("ReadTransferCount", ctypes.c_ulonglong),
            ("WriteTransferCount", ctypes.c_ulonglong),
            ("OtherTransferCount", ctypes.c_ulonglong),
        ]

    class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    # Job Object limit flags
    JOB_OBJECT_LIMIT_PROCESS_TIME = 0x00000002
    JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
    JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    JobObjectExtendedLimitInformation = 9
    PROCESS_SET_QUOTA = 0x0200
    PROCESS_TERMINATE = 0x0001
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _get_memory_rss(pid: int) -> int | None:
    """Get the RSS (resident set size) in bytes for a process. Returns None if process not found."""
    if sys.platform == "win32":
        proc_handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not proc_handle:
            return None
        counters = _PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)
        result = psapi.GetProcessMemoryInfo(proc_handle, ctypes.byref(counters), counters.cb)
        kernel32.CloseHandle(proc_handle)
        if not result:
            return None
        return counters.WorkingSetSize
    elif os.path.exists(f"/proc/{pid}/statm"):
        # Linux: read /proc/<pid>/statm (pages)
        try:
            with open(f"/proc/{pid}/statm", encoding="utf-8") as f:
                fields = f.read().split()
                page_size = os.sysconf("SC_PAGE_SIZE")
                return int(fields[1]) * page_size
        except (OSError, ValueError, IndexError):
            return None
    else:
        # macOS and other Unix: use "ps" command
        import subprocess
        try:
            out = subprocess.run(
                ["ps", "-o", "rss=", "-p", str(pid)],
                capture_output=True, text=True, timeout=2,
            )
            if out.returncode == 0 and out.stdout.strip():
                return int(out.stdout.strip()) * 1024  # ps reports RSS in KB
            return None
        except (subprocess.TimeoutExpired, OSError, ValueError):
            return None


def _kill_process(pid: int) -> bool:
    """Kill a process. Returns True if successful, False if process no longer exists."""
    try:
        if sys.platform == "win32":
            proc_handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
            if not proc_handle:
                return False
            kernel32.TerminateProcess(proc_handle, 1)
            kernel32.CloseHandle(proc_handle)
            return True
        else:
            os.kill(pid, signal.SIGKILL)
            return True
    except (OSError, ProcessLookupError):
        return False


def _process_exists(pid: int) -> bool:
    """Check if a process exists and is still running."""
    if sys.platform == "win32":
        proc_handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not proc_handle:
            return False
        exit_code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(proc_handle, ctypes.byref(exit_code))
        kernel32.CloseHandle(proc_handle)
        STILL_ACTIVE = 0x103
        return exit_code.value == STILL_ACTIVE
    else:
        try:
            os.kill(pid, 0)  # Signal 0 just checks existence
            return True
        except (OSError, ProcessLookupError):
            return False


class WindowsJobObject:
    """Manages a Windows Job Object with resource limits for sandbox processes."""

    def __init__(self, memory_mb: int, timeout_seconds: int):
        self.memory_mb = memory_mb
        self.timeout_seconds = timeout_seconds
        self.job_handle = None

        if sys.platform != "win32":
            return

        # Create Job Object
        self.job_handle = kernel32.CreateJobObjectW(None, None)
        if not self.job_handle:
            raise OSError(f"CreateJobObjectW failed: {kernel32.GetLastError()}")

        # Set limits using the complete struct definition
        info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        # Watchdog enforces wall-clock timeout; Job Object enforces memory cap + kill-on-close
        info.BasicLimitInformation.LimitFlags = (
            JOB_OBJECT_LIMIT_PROCESS_MEMORY
            | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        )
        info.ProcessMemoryLimit = memory_mb * 1024 * 1024

        result = kernel32.SetInformationJobObject(
            self.job_handle,
            JobObjectExtendedLimitInformation,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not result:
            err = kernel32.GetLastError()
            kernel32.CloseHandle(self.job_handle)
            self.job_handle = None
            raise OSError(f"SetInformationJobObject failed: {err}")

    def assign_process(self, pid: int):
        """Assign a process to this Job Object."""
        if not self.job_handle or sys.platform != "win32":
            return

        proc_handle = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
        if not proc_handle:
            return  # Best effort

        kernel32.AssignProcessToJobObject(self.job_handle, proc_handle)
        kernel32.CloseHandle(proc_handle)

    def close(self):
        """Close the Job Object. With KILL_ON_JOB_CLOSE, all assigned processes are terminated."""
        if self.job_handle:
            kernel32.CloseHandle(self.job_handle)
            self.job_handle = None


class ResourceWatchdog:
    """Cross-platform resource monitor that kills a subprocess if it exceeds limits.

    Uses stdlib only (no psutil). On Unix, setrlimit provides kernel-level guarantees.
    On Windows, Job Objects provide kernel-level memory limits, and this watchdog
    supplements with timeout enforcement and memory tracking for reporting.
    """

    def __init__(
        self,
        pid: int,
        memory_limit_mb: int,
        timeout_seconds: int,
        poll_interval: float = 0.5,
    ):
        self.pid = pid
        self.memory_limit_bytes = memory_limit_mb * 1024 * 1024
        self.timeout_seconds = timeout_seconds
        self.poll_interval = poll_interval
        self._killed = False
        self._reason = None
        self._start_time = time.monotonic()
        self._stop_event = threading.Event()
        self._thread = threading.Thread(target=self._monitor, daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        self._thread.join(timeout=2)

    @property
    def killed(self) -> bool:
        return self._killed

    @property
    def reason(self) -> str | None:
        return self._reason

    def _monitor(self):
        if not _process_exists(self.pid):
            return

        while not self._stop_event.is_set():
            elapsed = time.monotonic() - self._start_time

            if elapsed > self.timeout_seconds:
                self._kill("timeout")
                return

            if not _process_exists(self.pid):
                return

            rss = _get_memory_rss(self.pid)
            if rss is not None and rss > self.memory_limit_bytes:
                self._kill("memory_exceeded")
                return

            self._stop_event.wait(self.poll_interval)

    def _kill(self, reason: str):
        self._killed = True
        self._reason = reason
        _kill_process(self.pid)