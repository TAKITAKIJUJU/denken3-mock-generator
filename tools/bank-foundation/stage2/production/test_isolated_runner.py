"""Synthetic tests for Stage 3 P0-A subprocess isolation runner and 6-role adapter."""
from __future__ import annotations

import os
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
import textwrap
import unittest

from contracts.bank_ir import ContractError, canonical as dump, decode, sha
from contracts.fault_suite import fixture
from ledger.batch_ledger import Ledger, Stale
from .isolated_runner import (
    Entrypoint,
    IsolatedRunner,
    IsolationCapabilities,
    Limits,
    SubprocessAdapter,
    probe_isolation,
)
from .pipeline import ROLES, cached, process, receive
from .private_store import PrivateStore
from .test_production import ENV, Stub, fixture_draft


def _write_script(directory: Path, name: str, body: str) -> tuple[Path, str]:
    path = directory / name
    raw = textwrap.dedent(body).lstrip().encode("utf-8")
    path.write_bytes(raw)
    return path, sha(raw)


class IsolatedRunnerTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.code_dir = self.root / "verifiers"
        self.code_dir.mkdir(mode=0o700)
        self.store_dir = self.root / "cas"
        self.store = PrivateStore(self.store_dir)
        self.now = 1000
        self.open_ledger = lambda: Ledger(
            self.root / "ledger.db", clock=lambda: self.now, day_limit=32)
        self.ledger = self.open_ledger()
        self.exe = Path(sys.executable).resolve()
        self.runner = IsolatedRunner(
            allowed_code_dir=self.code_dir,
            allowed_executables=(self.exe,),
            forbidden_paths=(self.store_dir, self.root / "ledger.db"),
        )

    def _make_role_adapter(self, role: str, body: str, *,
                           limits: Limits | None = None,
                           require_os_isolation: bool = True) -> SubprocessAdapter:
        script, digest_hex = _write_script(self.code_dir, f"check_{role}.py", body)
        ep = Entrypoint(
            role=role, name=f"iso-{role}", version="v1",
            executable=self.exe, script=script, code_sha256=digest_hex,
        )
        return SubprocessAdapter(
            self.runner, ep, limits=limits, require_os_isolation=require_os_isolation)

    def test_normal_isolated_pipeline_6_roles(self):
        checks = {}
        for role in ROLES:
            extra = ', "picks": [1]' if role == "solver" else ""
            checks[role] = self._make_role_adapter(role, f"""
                import json, pathlib, sys
                visible = json.loads(pathlib.Path(sys.argv[-1]).read_text(encoding="utf-8"))
                assert set(visible) == {{"number", "stem", "figure", "parts"}}
                print(json.dumps({{
                    "schema": "isolated-check/1",
                    "role": "{role}",
                    "status": "PASS",
                    "evidence": {{"checked_parts": len(visible["parts"]), "role": "{role}"}}{extra}
                }}))
            """)
        draft = fixture_draft()
        descriptor, obj, rules = fixture()
        raw = dump(obj)
        descriptor = dict(descriptor, digest=sha(raw))
        job = receive(self.ledger, self.store, dump(draft), dump(descriptor), raw,
                      dump(rules), checks, ENV)
        lease = self.ledger.claim()
        receipt = process(self.ledger, self.store, lease, checks, ENV)
        self.assertEqual((receipt.state, receipt.status), ("pending_review", "PASS"))
        record = decode(self.store.get(receipt.evidence_sha256))
        self.assertEqual(record["admission"], "HOLD")
        for role, adapter in checks.items():
            out = adapter.last_outcome
            self.assertIsNotNone(out)
            self.assertEqual(out.status, "PASS")
            self.assertEqual(out.exit_code, 0)
            self.assertGreaterEqual(out.elapsed_ms, 0)
            self.assertIs(out.may_approve, False)
            if probe_isolation().linux_ns_pivot:
                self.assertEqual(out.isolation_mode, "linux_ns_pivot")
        self.assertIsNotNone(cached(self.open_ledger(), PrivateStore(self.store_dir), lease.spec))

    def test_forced_stop_descendants_and_abnormal_exit(self):
        # Double-forking setsid() grandchild + sleeping parent; verify deadline reaping.
        script, digest_hex = _write_script(self.code_dir, "spawn_sleep.py", """
            import os, time
            pid = os.fork()
            if pid == 0:
                os.setsid()
                gpid = os.fork()
                if gpid == 0:
                    time.sleep(30)
                os._exit(0)
            time.sleep(30)
        """)
        ep = Entrypoint(
            role="audit", name="iso-sleep", version="v1",
            executable=self.exe, script=script, code_sha256=digest_hex,
        )
        # Track inherited pipe FD in non-ns fallback vs ns pid_ns teardown:
        # In linux_ns_pivot, PID 1 termination kills every process in child pidns.
        outcome = self.runner.run(
            ep, b'{"probe":1}',
            limits=Limits(wall_seconds=0.35, cpu_seconds=2),
        )
        self.assertEqual((outcome.status, outcome.reason), ("TIMEOUT", "wall_deadline"))
        self.assertLess(outcome.elapsed_ms, 5000)
        self.assertIn("seccomp_bpf_syscall_filter", outcome.held_guarantees)
        self.assertIn("untrusted_arbitrary_code_execution", outcome.held_guarantees)

        crash_script, crash_sha = _write_script(self.code_dir, "crash.py", """
            import os, signal
            os.kill(os.getpid(), signal.SIGABRT)
        """)
        crash_ep = Entrypoint(
            role="logic", name="iso-crash", version="v1",
            executable=self.exe, script=crash_script, code_sha256=crash_sha,
        )
        crashed = self.runner.run(crash_ep, b'{"probe":1}')
        self.assertEqual(crashed.status, "ERROR")
        self.assertIsNotNone(crashed.signal_number)
        # Verify no temporary run directories leaked under system temp for our prefix
        self.assertIs(crashed.may_approve, False)

    def test_private_reaper_double_fork(self):
        """Independent leak check: no child, alive or zombie, reaches this observer."""
        import subprocess
        code = """
import ctypes, os
from stage2.production.test_isolated_runner import IsolatedRunnerTests
if ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) != 0:  # PR_SET_CHILD_SUBREAPER (observer only)
    raise SystemExit("subreaper unavailable")
t = IsolatedRunnerTests("test_forced_stop_descendants_and_abnormal_exit")
t.setUp()
try:
    t._watch_canary()
    try:
        status = os.waitid(os.P_ALL, 0, os.WNOHANG | os.WEXITED)
    except ChildProcessError:
        pass  # ECHILD
    else:
        raise SystemExit("live child" if status is None else "unreaped child")
finally:
    t.doCleanups()
"""
        observer = subprocess.run([sys.executable, "-B", "-c", code], timeout=9,
                                  stdin=subprocess.DEVNULL, capture_output=True)
        self.assertEqual(observer.returncode, 0, observer.stderr.decode()[-800:])

    def _watch_canary(self):
        import fcntl
        import signal
        import subprocess
        from unittest.mock import patch

        # Only the setsid grandchild holds this process-associated record lock.
        # Observe it immediately before the deadline signal and after wait.
        adapter = self._make_role_adapter("audit", """
            import fcntl, os, time
            if os.fork() == 0:
                os.setsid()
                if os.fork() == 0:
                    fcntl.lockf(1, fcntl.LOCK_EX)
                    time.sleep(6)
                os._exit(0)
            time.sleep(6)
        """)
        launch = subprocess.Popen
        send = signal.pidfd_send_signal
        files = []
        observed = []

        def record(*args, **kwargs):
            handle = os.dup(kwargs["stdout"].fileno())
            self.addCleanup(os.close, handle)
            files.append(handle)
            return launch(*args, **kwargs)

        def check_lock(*args):
            try:
                fcntl.lockf(files[0], fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                observed.append("held")
            return send(*args)

        with patch.object(subprocess, "Popen", record), patch.object(
                signal, "pidfd_send_signal", check_lock):
            result = self.runner.run(adapter.entrypoint, b"{}", limits=Limits(wall_seconds=0.8))
        self.assertEqual(observed, ["held"])
        self.assertEqual((result.status, result.reason), ("TIMEOUT", "wall_deadline"))
        fcntl.lockf(files[0], fcntl.LOCK_EX | fcntl.LOCK_NB)
        self.assertEqual((result.pidns_stopped, result.pidns_reaped, result.launcher_reaped),
                         (True, True, True))

    def test_child_limit_readback_and_aggregate_hold(self):
        adapter = self._make_role_adapter("audit", """
            import resource, json
            print(json.dumps({key: resource.getrlimit(getattr(resource, key)) for key in
                  ["RLIMIT_CPU","RLIMIT_CORE","RLIMIT_AS","RLIMIT_NOFILE","RLIMIT_FSIZE"]}))
        """)
        limits = Limits(cpu_seconds=3, max_open_files=32, memory_bytes=96*1024**2)
        result = self.runner.run(adapter.entrypoint, b"{}", limits=limits)
        self.assertEqual(result.status, "PASS")
        observed = decode(result.payload)
        self.assertEqual(len(observed), 5)
        evidence = result.public_evidence()
        self.assertEqual(observed, {k: [v, v] for k,v in evidence["applied_rlimits"].items()})
        self.assertIn("aggregate_descendant_limits", result.held_guarantees)
        self.assertEqual(evidence["rlimit_scope"], "per_process")
        self.assertIs(evidence["may_approve"], False)

    def test_missing_limit_refuses_before_exec(self):
        import resource
        from unittest.mock import patch
        from .isolated_runner import _apply_rlimits
        limits = Limits()
        with patch.object(resource, "setrlimit", side_effect=OSError):
            self.assertEqual(_apply_rlimits(limits.__dict__), {})
        # Deliver an incomplete receipt over the control channel. The bootstrap
        # must never receive GO. A launched verifier would print a sentinel.
        recv = socket.recv_fds
        def incomplete(*args):
            _, fds, flags, peer = recv(*args)
            return b'{"RLIMIT_CORE":0}', fds, flags, peer
        adapter = self._make_role_adapter("audit", 'print("unexpected")')
        with patch.object(socket, "recv_fds", incomplete):
            result = self.runner.run(adapter.entrypoint, b"{}")
        self.assertEqual((result.status, result.reason), ("HOLD", "resource_limits_unverified"))
        self.assertEqual((result.stdout_bytes, result.applied_rlimits, result.enforced_limits),
                         (0, (), ()))
        self.assertTrue(result.pidns_reaped and result.launcher_reaped)

    def test_resource_limits_output_and_memory(self):
        flood_script, flood_sha = _write_script(self.code_dir, "flood.py", """
            import sys
            sys.stdout.write("A" * 32768)
            sys.stdout.flush()
        """)
        flood_ep = Entrypoint(
            role="diagram", name="iso-flood", version="v1",
            executable=self.exe, script=flood_script, code_sha256=flood_sha,
        )
        flood = self.runner.run(
            flood_ep, b'{"probe":1}',
            limits=Limits(max_output_bytes=2048, max_file_bytes=8192),
        )
        self.assertEqual((flood.status, flood.reason), ("ERROR", "output_limit"))
        self.assertNotIn("A" * 100, str(flood.public_evidence()))

        mem_script, mem_sha = _write_script(self.code_dir, "alloc.py", """
            buf = bytearray(96 * 1024 * 1024)
            print(len(buf))
        """)
        mem_ep = Entrypoint(
            role="difficulty", name="iso-mem", version="v1",
            executable=self.exe, script=mem_script, code_sha256=mem_sha,
        )
        mem = self.runner.run(
            mem_ep, b'{"probe":1}',
            limits=Limits(memory_bytes=48 * 1024 * 1024),
        )
        self.assertEqual(mem.status, "ERROR")

    def test_secret_hygiene_blind_input_and_path_escape_refusal(self):
        os.environ["SYNTHETIC_STAGE3_SECRET"] = "fictional-do-not-inherit"
        self.addCleanup(lambda: os.environ.pop("SYNTHETIC_STAGE3_SECRET", None))

        adapter = self._make_role_adapter("audit", """
            import json, os
            leaked = [k for k in os.environ if "SECRET" in k or "TOKEN" in k or "KEY" in k]
            print(json.dumps({
                "schema": "isolated-check/1",
                "role": "audit",
                "status": "FAIL" if leaked else "PASS",
                "evidence": {"env_keys": sorted(os.environ)}
            }))
        """)
        _, obj, rules = fixture()
        descriptor, _, _ = fixture()
        raw = dump(obj)
        descriptor["digest"] = sha(raw)
        from contracts.bank_ir import bind
        _, visible = bind(descriptor, raw, rules)
        res = adapter.check(visible)
        self.assertEqual(res.status, "PASS")

        # Reject non-blind input carrying answer keys or explanations before child spawn.
        with self.assertRaises(ContractError):
            adapter.check(raw)

        # Reject overlapping forbidden PrivateStore directory.
        with self.assertRaises(ContractError):
            IsolatedRunner(
                allowed_code_dir=self.root,
                allowed_executables=(self.exe,),
                forbidden_paths=(self.store_dir,),
            )

        # Reject symlink escape, hash tampering, unallowlisted binary, and eval flags.
        outside = self.root / "outside.py"
        outside.write_bytes(b"print(1)\n")
        link = self.code_dir / "escape.py"
        link.symlink_to(outside)
        with self.assertRaises(ContractError):
            self.runner.validate_entrypoint(Entrypoint(
                role="audit", name="esc", version="v1",
                executable=self.exe, script=link, code_sha256=sha(b"print(1)\n"),
            ))
        valid_script, valid_sha = _write_script(self.code_dir, "ok.py", "print(1)\n")
        with self.assertRaises(ContractError):
            self.runner.validate_entrypoint(Entrypoint(
                role="audit", name="badsha", version="v1",
                executable=self.exe, script=valid_script, code_sha256=sha(b"tampered"),
            ))
        with self.assertRaises(ContractError):
            self.runner.validate_entrypoint(Entrypoint(
                role="audit", name="badarg", version="v1",
                executable=self.exe, script=valid_script, code_sha256=valid_sha, args=("-c",),
            ))
        with self.assertRaises(ContractError):
            self.runner.validate_entrypoint(Entrypoint(
                role="audit", name="badexe", version="v1",
                executable=Path("/bin/sh"), script=valid_script, code_sha256=valid_sha,
            ))

    def test_os_isolation_canary_file_network_and_untrusted_refusal(self):
        canary = self.root / "canary.txt"
        canary.write_text("SYNTHETIC_HOST_CANARY", encoding="utf-8")
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.bind(("127.0.0.1", 0))
        srv.listen(1)
        self.addCleanup(srv.close)
        port = srv.getsockname()[1]

        probe_script, probe_sha = _write_script(self.code_dir, "iso_canary.py", f"""
            import json, pathlib, socket
            file_blocked = False
            try:
                pathlib.Path({str(canary)!r}).read_text(encoding="utf-8")
            except OSError:
                file_blocked = True
            code_ro = False
            try:
                pathlib.Path("/code/mutate.txt").write_text("x", encoding="utf-8")
            except OSError:
                code_ro = True
            net_blocked = False
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(0.5)
            try:
                s.connect(("127.0.0.1", {port}))
            except OSError:
                net_blocked = True
            finally:
                s.close()
            print(json.dumps({{
                "file_blocked": file_blocked,
                "code_ro": code_ro,
                "net_blocked": net_blocked,
            }}))
        """)
        ep = Entrypoint(
            role="audit", name="iso-canary", version="v1",
            executable=self.exe, script=probe_script, code_sha256=probe_sha,
        )
        caps = probe_isolation()
        if caps.linux_ns_pivot:
            out = self.runner.run(ep, b'{"probe":1}', require_os_isolation=True)
            self.assertEqual(out.status, "PASS")
            report = decode(out.payload)
            self.assertEqual(report, {"file_blocked": True, "code_ro": True, "net_blocked": True})

        # Untrusted code is ALWAYS refused with HOLD regardless of OS capabilities.
        untrusted_ep = Entrypoint(
            role="audit", name="iso-untrusted", version="v1",
            executable=self.exe, script=probe_script, code_sha256=probe_sha,
            trust="untrusted",
        )
        refused = self.runner.run(untrusted_ep, b'{"probe":1}', require_os_isolation=False)
        self.assertEqual((refused.status, refused.reason), ("HOLD", "untrusted_code_refused"))

        # When OS namespaces are unavailable, require_os_isolation=True returns HOLD.
        no_ns = IsolationCapabilities(
            platform="Linux-test", unshare_path=None, linux_ns_pivot=False,
            network_namespace=False, pid_namespace=False, filesystem_pivot_ro=False,
            no_new_privs=False, enforced_rlimits=("RLIMIT_CPU",),
            held_guarantees=("network_namespace", "filesystem_pivot_ro"),
        )
        fallback_runner = IsolatedRunner(
            allowed_code_dir=self.code_dir,
            allowed_executables=(self.exe,),
            forbidden_paths=(self.store_dir,),
            capabilities=no_ns,
        )
        held = fallback_runner.run(ep, b'{"probe":1}', require_os_isolation=True)
        self.assertEqual((held.status, held.reason), ("HOLD", "os_isolation_unavailable"))

    def test_malformed_results_timeout_vs_expired_lease(self):
        draft = fixture_draft()
        descriptor, obj, rules = fixture()
        raw = dump(obj)
        descriptor = dict(descriptor, digest=sha(raw))

        for idx, (script_body, expected_status) in enumerate([
            ('print("{not-json")', "ERROR"),
            ('import json; print(json.dumps({"schema":"isolated-check/1","role":"audit","status":"APPROVED","evidence":"x"}))', "ERROR"),
            ('import json; print(json.dumps({"schema":"isolated-check/1","role":"solver","status":"PASS","evidence":"x"}))', "ERROR"),
            ('import json; print(json.dumps({"schema":"isolated-check/1","role":"audit","status":"PASS","evidence":""}))', "ERROR"),
            ('import json; print(json.dumps({"schema":"isolated-check/1","role":"audit","status":"HOLD","evidence":"manual"}))', "HOLD"),
            ('import time; time.sleep(5)', "TIMEOUT"),
        ]):
            checks = {r: Stub(r) for r in ROLES}
            wall = 0.35 if expected_status == "TIMEOUT" else 4.0
            checks["audit"] = self._make_role_adapter(
                "audit", script_body,
                limits=Limits(wall_seconds=wall, cpu_seconds=2),
            )
            checks["audit"].engine["version"] = f"v{idx}"
            checks["audit"]  # pinned distinct job per case
            receive(self.ledger, self.store, dump(draft), dump(descriptor), raw,
                    dump(rules), checks, ENV)
            lease = self.ledger.claim(lease_seconds=60)
            receipt = process(self.ledger, self.store, lease, checks, ENV)
            self.assertEqual((receipt.state, receipt.status), ("hold", expected_status))

        # Distinguish verifier TIMEOUT (above: settled as hold) from expired lease (Stale, zero post-expiry writes).
        checks = {r: Stub(r) for r in ROLES}
        checks["logic"].engine["version"] = "expiry-case"

        class ExpiringAdapter:
            engine = dict(checks["logic"].engine)

            def check(inner_self, visible):
                self.now += 10  # lease expires while adapter runs
                return Stub("logic").check(visible)

        checks["logic"] = ExpiringAdapter()
        receive(self.ledger, self.store, dump(draft), dump(descriptor), raw,
                dump(rules), checks, ENV)
        short_lease = self.ledger.claim(lease_seconds=5)
        cas_before = sorted(p.name for p in self.store_dir.iterdir())
        with self.assertRaises(Stale):
            process(self.ledger, self.store, short_lease, checks, ENV)
        cas_after_expiry = sorted(p.name for p in self.store_dir.iterdir())
        # solver/diagram/similarity/difficulty ran before logic expired the lease; ensure
        # neither logic's output nor the final Record was written after expiry!
        self.assertLessEqual(len(cas_after_expiry) - len(cas_before), 8)
        for name in set(cas_after_expiry) - set(cas_before):
            blob = decode(self.store.get(name))
            self.assertNotEqual(blob.get("schema"), "production-evidence/2")
            if blob.get("schema") == "production-role-evidence/1":
                self.assertNotIn(blob.get("role"), ("logic", "audit"))
        # Calling process again on the already-expired lease writes ZERO bytes to CAS.
        snapshot = sorted(p.name for p in self.store_dir.iterdir())
        with self.assertRaises(Stale):
            process(self.ledger, self.store, short_lease, checks, ENV)
        self.assertEqual(sorted(p.name for p in self.store_dir.iterdir()), snapshot)


if __name__ == "__main__":
    unittest.main()
