"""Bounded, allowlisted subprocess isolation runner for offline Stage 2/3 verifiers.

Never claims to make untrusted or arbitrary AI-generated code safe. Only pinned,
SHA-256-verified entrypoints inside an allowlisted read-only code directory may run.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Literal, get_args

if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--_sandbox-bootstrap":
    # Bootstrap runs in `python -B -I` before package imports; defined below via helper.
    _BOOTSTRAP_MAIN = True
else:
    _BOOTSTRAP_MAIN = False

if not _BOOTSTRAP_MAIN:
    from contracts.bank_ir import ContractError, canonical, decode, digest, field, need, sha
    from .ir import Engine, Role, Status, Visible, typed
    from .pipeline import Result

ROLES = () if _BOOTSTRAP_MAIN else get_args(Role)
STATUSES = () if _BOOTSTRAP_MAIN else get_args(Status)
Trust = Literal["trusted_fixed", "untrusted"]
IsolationMode = Literal["linux_ns_pivot", "posix_bounded", "none"]

FORBIDDEN_FLAGS = frozenset({
    "-c", "-e", "--eval", "-p", "--print", "-m", "-r", "--require", "--import",
    "--inspect", "--inspect-brk", "-i",
})
SAFE_ARG = re.compile(r"\A[A-Za-z0-9._:=+-]{1,128}\Z")
SYS_PIVOT_ROOT = {"x86_64": 155, "aarch64": 41}
PR_SET_NO_NEW_PRIVS = 38
MS_RDONLY = 1
MS_NOSUID = 2
MS_NODEV = 4
MS_NOEXEC = 8
MS_REMOUNT = 32
MS_BIND = 4096
MS_REC = 16384
MS_PRIVATE = 1 << 18
MNT_DETACH = 2


@dataclass(frozen=True)
class Limits:
    wall_seconds: float = 10.0
    cpu_seconds: int = 10
    memory_bytes: int = 256 * 1024 * 1024
    max_output_bytes: int = 262144
    max_file_bytes: int = 524288
    max_open_files: int = 64

    def validate(self) -> Limits:
        need(isinstance(self.wall_seconds, (int, float)) and not isinstance(self.wall_seconds, bool)
             and 0.05 <= float(self.wall_seconds) <= 60.0, "wall_limit")
        need(type(self.cpu_seconds) is int and 1 <= self.cpu_seconds <= 60, "cpu_limit")
        need(type(self.memory_bytes) is int and 16 * 1024 * 1024 <= self.memory_bytes <= 2 * 1024**3,
             "memory_limit")
        need(type(self.max_output_bytes) is int and 64 <= self.max_output_bytes <= 524288,
             "output_limit_cfg")
        need(type(self.max_file_bytes) is int
             and self.max_output_bytes <= self.max_file_bytes <= 2_000_000, "file_limit_cfg")
        need(type(self.max_open_files) is int and 16 <= self.max_open_files <= 512, "nofile_limit")
        return self


@dataclass(frozen=True)
class Entrypoint:
    role: Role
    name: str
    version: str
    executable: Path
    script: Path
    code_sha256: str
    args: tuple[str, ...] = ()
    trust: Trust = "trusted_fixed"


@dataclass(frozen=True)
class IsolationCapabilities:
    platform: str
    unshare_path: str | None
    linux_ns_pivot: bool
    network_namespace: bool
    pid_namespace: bool
    filesystem_pivot_ro: bool
    no_new_privs: bool
    enforced_rlimits: tuple[str, ...]
    held_guarantees: tuple[str, ...]


@dataclass(frozen=True)
class RunOutcome:
    status: Status
    reason: str
    isolation_mode: IsolationMode
    exit_code: int | None
    signal_number: int | None
    elapsed_ms: int
    stdout_bytes: int
    stderr_bytes: int
    stdout_sha256: str
    stderr_sha256: str
    enforced_limits: tuple[str, ...]
    held_guarantees: tuple[str, ...]
    payload: bytes = b""
    may_approve: bool = False

    def public_evidence(self) -> dict:
        """Safe metadata digest without raw stdout/stderr bytes."""
        return {
            "schema": "isolated-run-evidence/1",
            "status": self.status,
            "reason": self.reason,
            "isolation_mode": self.isolation_mode,
            "exit_code": self.exit_code,
            "signal": self.signal_number,
            "elapsed_ms": self.elapsed_ms,
            "stdout_bytes": self.stdout_bytes,
            "stderr_bytes": self.stderr_bytes,
            "stdout_sha256": self.stdout_sha256,
            "stderr_sha256": self.stderr_sha256,
            "enforced_limits": list(self.enforced_limits),
            "held_guarantees": list(self.held_guarantees),
            "may_approve": False,
        }


def _clamp_rlimit(res: int, target: int) -> bool:
    try:
        _, hard = resource.getrlimit(res)
        capped = target if hard == resource.RLIM_INFINITY else min(target, hard)
        if capped < 0:
            return False
        resource.setrlimit(res, (capped, capped))
        return True
    except (ValueError, OSError):
        return False


def _apply_rlimits(cfg: dict) -> list[str]:
    applied = []
    if _clamp_rlimit(resource.RLIMIT_CORE, 0):
        applied.append("RLIMIT_CORE")
    if _clamp_rlimit(resource.RLIMIT_FSIZE, int(cfg["max_file_bytes"])):
        applied.append("RLIMIT_FSIZE")
    if _clamp_rlimit(resource.RLIMIT_CPU, int(cfg["cpu_seconds"])):
        applied.append("RLIMIT_CPU")
    if _clamp_rlimit(resource.RLIMIT_NOFILE, int(cfg["max_open_files"])):
        applied.append("RLIMIT_NOFILE")
    if hasattr(resource, "RLIMIT_AS") and _clamp_rlimit(resource.RLIMIT_AS, int(cfg["memory_bytes"])):
        applied.append("RLIMIT_AS")
    return applied


def _clean_environment(work_dir: str, code_dir: str, extra_python_path: str | None = None) -> dict[str, str]:
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": work_dir,
        "TMPDIR": work_dir,
        "LC_ALL": "C.UTF-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTHONSAFEPATH": "1",
        "NO_COLOR": "1",
        "NODE_OPTIONS": "--disable-proto=throw",
    }
    paths = [p for p in (code_dir, extra_python_path) if p]
    if paths:
        env["PYTHONPATH"] = ":".join(paths)
    return env


def _overlaps(a: Path, b: Path) -> bool:
    return a == b or a.is_relative_to(b) or b.is_relative_to(a)


def _no_symlink_escape(root: Path, target: Path) -> bool:
    try:
        rel = target.relative_to(root)
    except ValueError:
        return False
    cur = root
    for part in rel.parts:
        cur = cur / part
        if cur.is_symlink():
            return False
    return cur.is_file()


def _pgid_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _sandbox_bootstrap(spec_path: str) -> int:
    """Executed inside `unshare -Urnmpf --mount-proc` before pivoting root."""
    cfg = json.loads(Path(spec_path).read_bytes().decode("utf-8"))
    machine = os.uname().machine
    if machine not in SYS_PIVOT_ROOT:
        return 126
    libc = ctypes.CDLL(None, use_errno=True)

    def mnt(src: bytes | None, dst: Path | str, fstype: bytes | None, flags: int,
            data: bytes | None = None) -> None:
        rc = libc.mount(src, str(dst).encode("utf-8"), fstype, ctypes.c_ulong(flags), data)
        if rc != 0:
            err = ctypes.get_errno()
            raise OSError(err, os.strerror(err))

    def bind_ro(src: Path, dst: Path) -> None:
        dst.mkdir(parents=True, exist_ok=True)
        mnt(str(src).encode("utf-8"), dst, None, MS_BIND | MS_REC)
        mnt(None, dst, None, MS_BIND | MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV)

    def bind_file_ro(src: Path, dst: Path) -> None:
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(b"")
        mnt(str(src).encode("utf-8"), dst, None, MS_BIND)
        mnt(None, dst, None, MS_BIND | MS_REMOUNT | MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC)

    mnt(None, "/", None, MS_REC | MS_PRIVATE)
    jail = Path(cfg["jail_dir"])
    mnt(b"tmpfs", jail, b"tmpfs", MS_NOSUID | MS_NODEV, b"size=32m,mode=0700")

    for top in ("usr", "bin", "lib", "lib64", "libx32"):
        host = Path("/" + top)
        dst = jail / top
        if host.is_symlink():
            os.symlink(os.readlink(host), dst)
        elif host.is_dir():
            bind_ro(host, dst)

    if Path("/etc/ld.so.cache").is_file():
        bind_file_ro(Path("/etc/ld.so.cache"), jail / "etc" / "ld.so.cache")

    for prefix_str in cfg["runtime_prefixes"]:
        prefix = Path(prefix_str)
        if prefix.is_dir() and not str(prefix).startswith("/usr"):
            bind_ro(prefix, jail / str(prefix).lstrip("/"))

    bind_ro(Path(cfg["code_dir"]), jail / "code")
    if cfg.get("foundation_dir"):
        bind_ro(Path(cfg["foundation_dir"]), jail / "foundation")
    bind_ro(Path(cfg["input_dir"]), jail / "input")

    for d in ("proc", "dev", "work", "old"):
        (jail / d).mkdir(mode=0o700, exist_ok=True)
    mnt(b"proc", jail / "proc", b"proc", MS_NOSUID | MS_NODEV | MS_NOEXEC)
    mnt(b"tmpfs", jail / "work", b"tmpfs", MS_NOSUID | MS_NODEV | MS_NOEXEC, b"size=16m,mode=0700")
    for dev in ("null", "zero", "urandom"):
        target = jail / "dev" / dev
        target.write_bytes(b"")
        mnt(("/dev/" + dev).encode("utf-8"), target, None, MS_BIND)

    os.chdir(jail)
    if libc.syscall(SYS_PIVOT_ROOT[machine], b".", b"old") != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))
    os.chdir("/")
    if libc.umount2(b"/old", MNT_DETACH) != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))
    os.rmdir("/old")
    os.chdir("/work")

    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))

    _apply_rlimits(cfg["limits"])
    argv = list(cfg["argv"])
    env = dict(cfg["env"])
    if cfg["probe_only"]:
        sys.stdout.write(json.dumps({
            "pid": os.getpid(),
            "root": sorted(os.listdir("/")),
            "cwd": os.getcwd(),
        }))
        sys.stdout.flush()
        return 0
    child = os.fork()
    if child == 0:
        os.execve(argv[0], argv, env)
        os._exit(127)
    _, status = os.waitpid(child, 0)
    if os.WIFSIGNALED(status):
        return 128 + os.WTERMSIG(status)
    if os.WIFEXITED(status):
        return os.WEXITSTATUS(status)
    return 125


@lru_cache(maxsize=1)
def probe_isolation() -> IsolationCapabilities:
    """Empirically verify which OS isolation primitives actually work on this host."""
    plat = f"{platform.system()}-{platform.machine()}"
    unshare = shutil.which("unshare")
    rlimits = []
    for name in ("RLIMIT_CORE", "RLIMIT_FSIZE", "RLIMIT_CPU", "RLIMIT_NOFILE", "RLIMIT_AS"):
        if hasattr(resource, name):
            rlimits.append(name)
    held = [
        "RLIMIT_NPROC_per_sandbox_without_cgroup_pids_max",
        "seccomp_bpf_syscall_filter",
        "untrusted_arbitrary_code_execution",
        "mathematical_or_domain_independence",
    ]
    if platform.system() != "Linux" or not unshare or os.uname().machine not in SYS_PIVOT_ROOT:
        held.extend(["network_namespace", "pid_namespace", "filesystem_pivot_ro"])
        return IsolationCapabilities(
            platform=plat, unshare_path=unshare, linux_ns_pivot=False,
            network_namespace=False, pid_namespace=False, filesystem_pivot_ro=False,
            no_new_privs=False, enforced_rlimits=tuple(rlimits), held_guarantees=tuple(held),
        )
    with tempfile.TemporaryDirectory(prefix="bank-iso-probe-") as tmp:
        base = Path(tmp)
        os.chmod(base, 0o700)
        code_dir = base / "code"
        in_dir = base / "in"
        jail_dir = base / "jail"
        for d in (code_dir, in_dir, jail_dir):
            d.mkdir(mode=0o700)
        exe = Path(sys.executable).resolve()
        prefixes = sorted({str(exe.parents[1]), str(Path(sys.base_prefix).resolve())})
        spec_file = base / "spec.json"
        spec_file.write_text(json.dumps({
            "jail_dir": str(jail_dir),
            "runtime_prefixes": prefixes,
            "code_dir": str(code_dir),
            "foundation_dir": None,
            "input_dir": str(in_dir),
            "limits": Limits().__dict__,
            "argv": [str(exe)],
            "env": _clean_environment("/work", "/code"),
            "probe_only": True,
        }), encoding="utf-8")
        try:
            proc = subprocess.run(
                [unshare, "-Urnmpf", "--mount-proc", str(exe), "-B", "-I",
                 str(Path(__file__).resolve()), "--_sandbox-bootstrap", str(spec_file)],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
                env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
            )
            info = json.loads(proc.stdout) if proc.returncode == 0 and proc.stdout else {}
            ok = (proc.returncode == 0 and info.get("pid") == 1 and info.get("cwd") == "/work"
                  and "home" not in info.get("root", ["home"]))
        except Exception:
            ok = False
    if not ok:
        held.extend(["network_namespace", "pid_namespace", "filesystem_pivot_ro"])
    return IsolationCapabilities(
        platform=plat, unshare_path=unshare, linux_ns_pivot=ok,
        network_namespace=ok, pid_namespace=ok, filesystem_pivot_ro=ok,
        no_new_privs=ok, enforced_rlimits=tuple(rlimits), held_guarantees=tuple(held),
    )


class IsolatedRunner:
    """Execute pinned fixed verifier entrypoints in an isolated subprocess."""

    def __init__(self, *, allowed_code_dir: Path,
                 allowed_executables: tuple[Path, ...] | None = None,
                 forbidden_paths: tuple[Path, ...] = (),
                 foundation_dir: Path | None = None,
                 capabilities: IsolationCapabilities | None = None):
        need(isinstance(allowed_code_dir, Path) and allowed_code_dir.is_absolute()
             and not allowed_code_dir.is_symlink(), "code_dir")
        resolved_code = allowed_code_dir.resolve()
        need(resolved_code.is_dir(), "code_dir")
        default_forbidden = [
            Path("/opt/antigravity/tokens"),
            Path.home() / ".ssh",
            Path.home() / ".config",
        ]
        resolved_forbidden = []
        for p in (*default_forbidden, *forbidden_paths):
            need(isinstance(p, Path) and p.is_absolute(), "forbidden_path")
            target = p.resolve() if p.exists() else p
            need(not _overlaps(resolved_code, target), "code_overlaps_forbidden")
            resolved_forbidden.append(target)
        resolved_foundation = None
        if foundation_dir is not None:
            need(isinstance(foundation_dir, Path) and foundation_dir.is_absolute()
                 and not foundation_dir.is_symlink(), "foundation_dir")
            resolved_foundation = foundation_dir.resolve()
            need(resolved_foundation.is_dir(), "foundation_dir")
            for target in resolved_forbidden:
                need(not _overlaps(resolved_foundation, target), "foundation_overlaps_forbidden")
        exes = allowed_executables or (Path(sys.executable),)
        resolved_exes = set()
        for exe in exes:
            need(isinstance(exe, Path) and exe.is_absolute(), "executable_not_absolute")
            real = exe.resolve()
            need(real.is_file() and os.access(real, os.X_OK), "executable_invalid")
            for target in resolved_forbidden:
                need(not _overlaps(real.parents[1], target), "runtime_overlaps_forbidden")
            resolved_exes.add(real)
        self.code_dir = resolved_code
        self.foundation_dir = resolved_foundation
        self.allowed_executables = frozenset(resolved_exes)
        self.forbidden_paths = tuple(resolved_forbidden)
        self.capabilities = capabilities or probe_isolation()

    def validate_entrypoint(self, ep: Entrypoint) -> tuple[Path, Path]:
        need(isinstance(ep, Entrypoint), "entrypoint")
        need(ep.role in ROLES and field(ep.name) and field(ep.version), "entrypoint_meta")
        digest(ep.code_sha256)
        need(ep.trust in ("trusted_fixed", "untrusted"), "trust_domain")
        need(isinstance(ep.executable, Path) and ep.executable.is_absolute(), "executable_path")
        real_exe = ep.executable.resolve()
        need(real_exe in self.allowed_executables, "executable_not_allowlisted")
        need(isinstance(ep.script, Path) and ep.script.is_absolute(), "script_path")
        need(_no_symlink_escape(self.code_dir, ep.script), "script_outside_code_dir")
        real_script = ep.script.resolve()
        need(real_script.is_relative_to(self.code_dir), "script_outside_code_dir")
        raw_code = real_script.read_bytes()
        need(0 < len(raw_code) <= 524288 and sha(raw_code) == ep.code_sha256, "code_sha256_mismatch")
        need(type(ep.args) is tuple and len(ep.args) <= 16, "args_bound")
        for arg in ep.args:
            need(type(arg) is str and SAFE_ARG.fullmatch(arg) is not None
                 and arg not in FORBIDDEN_FLAGS and ".." not in arg and not arg.startswith("/"),
                 "forbidden_arg")
        return real_exe, real_script

    @staticmethod
    def _build_argv(real_exe: Path, script_arg: str, args: tuple[str, ...], input_arg: str) -> list[str]:
        name = real_exe.name.lower()
        if name.startswith("python"):
            return [str(real_exe), "-B", "-s", script_arg, *args, input_arg]
        if name in ("node", "nodejs"):
            return [str(real_exe), "--disable-proto=throw", script_arg, *args, input_arg]
        return [str(real_exe), script_arg, *args, input_arg]

    def run(self, ep: Entrypoint, payload: bytes, *,
            limits: Limits | None = None, require_os_isolation: bool = True) -> RunOutcome:
        cfg = (limits or Limits()).validate()
        need(type(payload) is bytes and 0 < len(payload) <= 524288, "payload_size")
        empty_hash = sha(b"")
        caps = self.capabilities
        if ep.trust != "trusted_fixed":
            return RunOutcome(
                status="HOLD", reason="untrusted_code_refused", isolation_mode="none",
                exit_code=None, signal_number=None, elapsed_ms=0,
                stdout_bytes=0, stderr_bytes=0, stdout_sha256=empty_hash, stderr_sha256=empty_hash,
                enforced_limits=(), held_guarantees=caps.held_guarantees,
            )
        real_exe, real_script = self.validate_entrypoint(ep)
        if require_os_isolation and not caps.linux_ns_pivot:
            return RunOutcome(
                status="HOLD", reason="os_isolation_unavailable", isolation_mode="none",
                exit_code=None, signal_number=None, elapsed_ms=0,
                stdout_bytes=0, stderr_bytes=0, stdout_sha256=empty_hash, stderr_sha256=empty_hash,
                enforced_limits=(), held_guarantees=caps.held_guarantees,
            )
        use_ns = caps.linux_ns_pivot and (require_os_isolation or caps.unshare_path is not None)
        mode: IsolationMode = "linux_ns_pivot" if use_ns else "posix_bounded"

        with tempfile.TemporaryDirectory(prefix="bank-run-") as tmp:
            base = Path(tmp)
            os.chmod(base, 0o700)
            in_dir = base / "in"
            work_dir = base / "work"
            cap_dir = base / "cap"
            jail_dir = base / "jail"
            for d in (in_dir, work_dir, cap_dir, jail_dir):
                d.mkdir(mode=0o700)
            in_file = in_dir / "input.json"
            in_file.write_bytes(payload)
            os.chmod(in_file, 0o400)

            # Re-check script hash immediately before process spawn.
            need(sha(real_script.read_bytes()) == ep.code_sha256, "code_sha256_mismatch")

            if use_ns:
                rel_script = real_script.relative_to(self.code_dir)
                target_argv = self._build_argv(
                    real_exe, str(Path("/code") / rel_script), ep.args, "/input/input.json")
                child_env = _clean_environment(
                    "/work", "/code", "/foundation" if self.foundation_dir else None)
                prefixes = sorted({
                    str(real_exe.parents[1]),
                    str(Path(sys.executable).resolve().parents[1]),
                    str(Path(sys.base_prefix).resolve()),
                })
                spec_file = base / "spec.json"
                spec_file.write_text(json.dumps({
                    "jail_dir": str(jail_dir),
                    "runtime_prefixes": prefixes,
                    "code_dir": str(self.code_dir),
                    "foundation_dir": str(self.foundation_dir) if self.foundation_dir else None,
                    "input_dir": str(in_dir),
                    "limits": cfg.__dict__,
                    "argv": target_argv,
                    "env": child_env,
                    "probe_only": False,
                }), encoding="utf-8")
                os.chmod(spec_file, 0o400)
                launch_argv = [
                    str(caps.unshare_path), "-Urnmpf", "--kill-child", "--mount-proc",
                    str(Path(sys.executable).resolve()), "-B", "-I",
                    str(Path(__file__).resolve()), "--_sandbox-bootstrap", str(spec_file),
                ]
                launch_cwd = work_dir
                launch_env = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
                preexec = None
                enforced = ("wall_monotonic", "network_ns", "pid_ns", "pivot_root_ro",
                            "no_new_privs", *caps.enforced_rlimits)
                held = caps.held_guarantees
            else:
                target_argv = self._build_argv(real_exe, str(real_script), ep.args, str(in_file))
                launch_argv = target_argv
                launch_cwd = work_dir
                launch_env = _clean_environment(
                    str(work_dir), str(self.code_dir),
                    str(self.foundation_dir) if self.foundation_dir else None)
                limit_dict = dict(cfg.__dict__)
                preexec = lambda: _apply_rlimits(limit_dict)
                enforced = ("wall_monotonic", "process_group_kill", *caps.enforced_rlimits)
                held = (*caps.held_guarantees, "setsid_grandchild_escape_without_pid_ns",
                        "filesystem_and_network_not_os_isolated")

            out_path = cap_dir / "stdout.bin"
            err_path = cap_dir / "stderr.bin"
            with out_path.open("w+b") as out_f, err_path.open("w+b") as err_f:
                t0 = time.monotonic()
                proc = subprocess.Popen(
                    launch_argv, cwd=launch_cwd, stdin=subprocess.DEVNULL,
                    stdout=out_f, stderr=err_f, env=launch_env,
                    start_new_session=True, preexec_fn=preexec,
                )
                timed_out = False
                try:
                    rc = proc.wait(timeout=float(cfg.wall_seconds))
                except subprocess.TimeoutExpired:
                    timed_out = True
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    rc = proc.wait(timeout=5)
                finally:
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                elapsed_ms = max(0, int((time.monotonic() - t0) * 1000))
                orphan_alive = True
                for _ in range(50):
                    if not _pgid_alive(proc.pid):
                        orphan_alive = False
                        break
                    time.sleep(0.005)

                out_f.flush()
                err_f.flush()
                out_size = out_f.tell()
                err_size = err_f.tell()
                out_f.seek(0)
                err_f.seek(0)
                out_sample = out_f.read(cfg.max_output_bytes + 1)
                err_sample = err_f.read(cfg.max_output_bytes + 1)

        if rc is not None and rc < 0:
            sig = -rc
        elif rc is not None and 128 < rc <= 192:
            sig = rc - 128
        else:
            sig = None
        out_sha = sha(out_sample[:cfg.max_output_bytes])
        err_sha = sha(err_sample[:cfg.max_output_bytes])

        if orphan_alive:
            return RunOutcome(
                status="HOLD", reason="orphan_not_reaped", isolation_mode=mode,
                exit_code=rc, signal_number=sig, elapsed_ms=elapsed_ms,
                stdout_bytes=out_size, stderr_bytes=err_size,
                stdout_sha256=out_sha, stderr_sha256=err_sha,
                enforced_limits=enforced, held_guarantees=held,
            )
        if timed_out:
            return RunOutcome(
                status="TIMEOUT", reason="wall_deadline", isolation_mode=mode,
                exit_code=rc, signal_number=sig, elapsed_ms=elapsed_ms,
                stdout_bytes=out_size, stderr_bytes=err_size,
                stdout_sha256=out_sha, stderr_sha256=err_sha,
                enforced_limits=enforced, held_guarantees=held,
            )
        if sig == getattr(signal, "SIGXCPU", -1):
            return RunOutcome(
                status="TIMEOUT", reason="cpu_limit", isolation_mode=mode,
                exit_code=rc, signal_number=sig, elapsed_ms=elapsed_ms,
                stdout_bytes=out_size, stderr_bytes=err_size,
                stdout_sha256=out_sha, stderr_sha256=err_sha,
                enforced_limits=enforced, held_guarantees=held,
            )
        if (out_size > cfg.max_output_bytes or err_size > cfg.max_output_bytes
                or sig == getattr(signal, "SIGXFSZ", -1)):
            return RunOutcome(
                status="ERROR", reason="output_limit", isolation_mode=mode,
                exit_code=rc, signal_number=sig, elapsed_ms=elapsed_ms,
                stdout_bytes=out_size, stderr_bytes=err_size,
                stdout_sha256=out_sha, stderr_sha256=err_sha,
                enforced_limits=enforced, held_guarantees=held,
            )
        if rc != 0:
            return RunOutcome(
                status="ERROR", reason=f"nonzero_exit_{rc}", isolation_mode=mode,
                exit_code=rc, signal_number=sig, elapsed_ms=elapsed_ms,
                stdout_bytes=out_size, stderr_bytes=err_size,
                stdout_sha256=out_sha, stderr_sha256=err_sha,
                enforced_limits=enforced, held_guarantees=held,
            )
        return RunOutcome(
            status="PASS", reason="completed", isolation_mode=mode,
            exit_code=0, signal_number=None, elapsed_ms=elapsed_ms,
            stdout_bytes=out_size, stderr_bytes=err_size,
            stdout_sha256=out_sha, stderr_sha256=err_sha,
            enforced_limits=enforced, held_guarantees=held,
            payload=out_sample,
        )


class SubprocessAdapter:
    """Minimal isolated Adapter for pipeline.py's 6 verifier slots."""

    def __init__(self, runner: IsolatedRunner, entrypoint: Entrypoint, *,
                 limits: Limits | None = None, require_os_isolation: bool = True):
        runner.validate_entrypoint(entrypoint)
        self.runner = runner
        self.entrypoint = entrypoint
        self.limits = (limits or Limits()).validate()
        self.require_os_isolation = require_os_isolation
        self.engine: Engine = {
            "role": entrypoint.role,
            "name": entrypoint.name,
            "version": entrypoint.version,
            "code_sha256": entrypoint.code_sha256,
        }
        self.last_outcome: RunOutcome | None = None

    def check(self, visible: bytes) -> Result:
        # Enforce blind projection boundary before crossing into child process.
        typed(decode(visible), Visible)
        outcome = self.runner.run(
            self.entrypoint, visible,
            limits=self.limits, require_os_isolation=self.require_os_isolation,
        )
        self.last_outcome = outcome
        if outcome.status != "PASS":
            return Result(outcome.status)
        try:
            body = decode(outcome.payload, limit=self.limits.max_output_bytes)
            need(type(body) is dict and body.get("schema") == "isolated-check/1", "bad_schema")
            allowed_keys = {"schema", "role", "status", "evidence"}
            if self.entrypoint.role == "solver":
                allowed_keys.add("picks")
            need(set(body) <= allowed_keys and {"schema", "role", "status", "evidence"} <= set(body),
                 "bad_keys")
            need(body["role"] == self.entrypoint.role, "role_mismatch")
            status = body["status"]
            typed(status, Status)
            ev = body["evidence"]
            need(type(ev) in (str, dict), "bad_evidence")
            if type(ev) is str:
                need(field(ev), "empty_evidence")
            else:
                need(bool(ev), "empty_evidence")
            packed = canonical({
                "schema": "isolated-adapter-evidence/1",
                "run": outcome.public_evidence(),
                "verifier_evidence_sha256": sha(canonical(ev)),
            })
            need(len(packed) <= 524288, "evidence_size")
            if status in ("HOLD", "UNSUPPORTED", "TIMEOUT", "ERROR"):
                return Result(status)
            if status == "FAIL":
                return Result("FAIL", packed)
            picks: tuple[int, ...] = ()
            if self.entrypoint.role == "solver":
                raw_picks = body.get("picks")
                need(type(raw_picks) is list and 0 < len(raw_picks) <= 64
                     and all(type(x) is int and 1 <= x <= 5 for x in raw_picks), "bad_picks")
                picks = tuple(raw_picks)
            return Result("PASS", packed, picks)
        except Exception:
            return Result("ERROR")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--_sandbox-bootstrap":
        raise SystemExit(_sandbox_bootstrap(sys.argv[2]))
    raise SystemExit(2)
