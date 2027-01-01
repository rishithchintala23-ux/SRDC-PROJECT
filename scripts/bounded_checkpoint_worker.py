"""Run the restricted validator under Windows process resource limits."""
import argparse
import ctypes as C
from ctypes import wintypes as W
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from threading import Thread

OUTPUT_LIMIT = 2 * 1024**2
MIB = 1024**2


class BasicLimit(C.Structure):
    _fields_ = [
        ("process_time", C.c_longlong), ("job_time", C.c_longlong),
        ("flags", W.DWORD), ("min_working_set", C.c_size_t),
        ("max_working_set", C.c_size_t), ("active_processes", W.DWORD),
        ("affinity", C.c_size_t), ("priority", W.DWORD), ("scheduling", W.DWORD),
    ]


class ExtendedLimit(C.Structure):
    _fields_ = [
        ("basic", BasicLimit), ("io", C.c_ulonglong * 6),
        ("process_memory", C.c_size_t), ("job_memory", C.c_size_t),
        ("peak_process", C.c_size_t), ("peak_job", C.c_size_t),
    ]


def run_bounded(code, args, *, memory_bytes, seconds):
    """Start a gated process and release it only after job assignment."""
    if os.name != "nt":
        return {"error": "windows_job_required"}
    kernel = C.WinDLL("kernel32", use_last_error=True)
    signatures = {
        "CreateJobObjectW": ([C.c_void_p, W.LPCWSTR], W.HANDLE),
        "SetInformationJobObject": ([W.HANDLE, C.c_int, C.c_void_p, W.DWORD], W.BOOL),
        "OpenProcess": ([W.DWORD, W.BOOL, W.DWORD], W.HANDLE),
        "AssignProcessToJobObject": ([W.HANDLE, W.HANDLE], W.BOOL),
        "CloseHandle": ([W.HANDLE], W.BOOL),
    }
    for name, (parameters, result) in signatures.items():
        function = getattr(kernel, name)
        function.argtypes, function.restype = parameters, result
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        return {"error": "job_creation_failed"}
    process = None
    reader = None
    try:
        limits = ExtendedLimit()
        # ACTIVE_PROCESS, PROCESS_MEMORY, JOB_MEMORY, KILL_ON_JOB_CLOSE.
        limits.basic.flags = 0x8 | 0x100 | 0x200 | 0x2000
        limits.basic.active_processes = 1
        limits.process_memory = limits.job_memory = memory_bytes
        if not kernel.SetInformationJobObject(job, 9, C.byref(limits), C.sizeof(limits)):
            return {"error": "job_limits_failed"}
        environment = dict(os.environ, CUDA_VISIBLE_DEVICES="-1", HF_HUB_OFFLINE="1",
                           TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
        # The Windows venv redirector creates a second process. Launch the
        # base interpreter directly and attach only the selected venv packages.
        packages = str(Path(sys.prefix) / "Lib" / "site-packages")
        process = subprocess.Popen(
            [sys._base_executable, "-ISB", "-c",
             "import sys\nif sys.stdin.buffer.read(1) != b'1': sys.exit(1)\n"
             "sys.path.append(sys.argv.pop(1))\n" + code, packages, *args],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=environment, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        handle = kernel.OpenProcess(0x0100 | 0x0001, False, process.pid)
        if not handle:
            return {"error": "job_assignment_failed"}
        try:
            if not kernel.AssignProcessToJobObject(job, handle):
                return {"error": "job_assignment_failed", "windows_error": C.get_last_error()}
        finally:
            kernel.CloseHandle(handle)
        output = bytearray()

        def collect():
            output.extend(process.stdout.read(OUTPUT_LIMIT + 1))
            if len(output) > OUTPUT_LIMIT:
                process.kill()

        reader = Thread(target=collect, daemon=True)
        reader.start()
        process.stdin.write(b"1")
        process.stdin.close()
        process.wait(timeout=seconds)
        reader.join()
        if len(output) > OUTPUT_LIMIT:
            return {"error": "output_limit"}
        if process.returncode:
            return {"error": "validation_rejected", "exit_code": process.returncode}
        result = json.loads(output)
        if not isinstance(result, dict):
            return {"error": "invalid_worker_output"}
        return {"result": result}
    except subprocess.TimeoutExpired:
        return {"error": "timeout"}
    except (OSError, ValueError):
        return {"error": "worker_io_or_output_failed"}
    finally:
        kernel.CloseHandle(job)
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.wait()
            if reader is not None:
                reader.join()
            process.stdin.close()
            process.stdout.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--isolated", action="store_true")
    parser.add_argument("--approve-load", action="store_true")
    parser.add_argument("--head-smoke", type=int, default=0)
    parser.add_argument("--expected-head", choices=("development-binary", "development-family"))
    parser.add_argument("--memory-mib", type=int, default=4096)
    parser.add_argument("--seconds", type=int, default=120)
    args = parser.parse_args()
    if not args.isolated or not args.approve_load or not re.fullmatch("[a-fA-F0-9]{64}", args.sha256):
        parser.error("independent hash pin, load approval and external isolation attestation required")
    if not (64 <= args.memory_mib <= 4096 and 1 <= args.seconds <= 120 and 0 <= args.head_smoke <= 100):
        parser.error("limits outside supported range")
    script = Path(__file__).with_name("validate_checkpoints.py").resolve()
    code = """
import runpy
def deny_socket(event, arguments):
    if event.startswith("socket."):
        raise PermissionError("network disabled for Python socket operations")
sys.addaudithook(deny_socket)
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    arguments = [
        str(script), "--inspect", str(args.artifact.resolve()), "--sha256", args.sha256,
        "--isolated", "--approve-load", "--head-smoke", str(args.head_smoke), "--threads", "1",
    ]
    if args.expected_head:
        arguments.extend(["--expected-head", args.expected_head])
    result = run_bounded(code, arguments, memory_bytes=args.memory_mib * MIB, seconds=args.seconds)
    print(json.dumps(result))
    return int("error" in result)


if __name__ == "__main__":
    sys.exit(main())
