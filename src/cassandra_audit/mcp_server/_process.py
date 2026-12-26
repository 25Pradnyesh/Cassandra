import ctypes
import os
import signal
import subprocess
from contextlib import suppress
from pathlib import Path
from threading import Event, Thread
from time import monotonic


OUTPUT_LIMIT = 1024 * 1024
TIMEOUT = 90
_running: set[subprocess.Popen] = set()


def stop_tools_on_sigterm() -> None:
    """For Linux and macOS: tools run in their own session there, so they would outlive a stopped server."""
    def stop(signum, _frame):
        for proc in list(_running):
            with suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
        os._exit(128 + signum)  # a normal exit would wait for the tool's thread

    signal.signal(signal.SIGTERM, stop)


def windows_job():
    import win32job

    job = win32job.CreateJobObject(None, "")
    limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    limits["BasicLimitInformation"]["LimitFlags"] = win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
    return job


def resume_in_job(proc: subprocess.Popen, job) -> None:
    import win32job

    # Enroll the suspended process before it can create any children.
    win32job.AssignProcessToJobObject(job, int(proc._handle))
    if ctypes.windll.ntdll.NtResumeProcess(ctypes.c_void_p(int(proc._handle))):
        raise OSError("Could not resume process in its Windows Job Object")


def run(exe: Path, args: list[str], cwd: Path, env: dict[str, str], limit: int = 0) -> dict:
    limit = limit or OUTPUT_LIMIT
    windows = os.name == "nt"
    job = windows_job() if windows else None
    proc = None
    captured = [bytearray(), bytearray()]
    overflow = Event()
    readers = []

    def drain(stream, buffer):
        with stream:
            while chunk := stream.read1(65536):
                available = limit - len(buffer)
                buffer.extend(chunk[:available])
                if len(chunk) > available:
                    overflow.set()
                    return

    try:
        proc = subprocess.Popen(
            [str(exe), *args],
            cwd=cwd, env=env, shell=False, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=0x00000004 if windows else 0,  # CREATE_SUSPENDED
            start_new_session=not windows,
        )
        _running.add(proc)
        if windows:
            resume_in_job(proc, job)

        for stream, buffer in zip((proc.stdout, proc.stderr), captured):
            reader = Thread(target=drain, args=(stream, buffer), daemon=True)
            reader.start()
            readers.append(reader)

        deadline = monotonic() + TIMEOUT
        while proc.poll() is None:
            if overflow.wait(min(0.05, max(0, deadline - monotonic()))):
                break
            if monotonic() >= deadline and proc.poll() is None:
                return {"ok": False, "error": "timeout", "message": f"{exe.stem} exceeded {TIMEOUT} seconds"}
    finally:
        if windows:
            job.Close()
        elif proc is not None:
            with suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)
        if proc is not None:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            _running.discard(proc)
            for reader in readers:
                reader.join()
            proc.stdout.close()
            proc.stderr.close()

    if overflow.is_set():
        return {"ok": False, "error": "output_limit", "message": f"{exe.stem} exceeded the output cap"}
    stdout, stderr = (data.decode("utf-8", errors="replace") for data in captured)
    result = {"ok": proc.returncode == 0, "returncode": proc.returncode, "stdout": stdout, "stderr": stderr}
    if not result["ok"]:
        result["error"] = "command_failed"
        result["message"] = (stderr or stdout).strip()[-500:] or f"{exe.stem} exited with {proc.returncode}"
    return result
