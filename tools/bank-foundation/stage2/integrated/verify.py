"""Bounded process runner for fixed Stage 2 test suites, never live CBT."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parents[2]
MAX_LOG_BYTES=2_000_000
MAX_DEADLINE=120
PROFILES={
    "production":("python","stage2.production.test_production"),
    "quality":("discover","stage2/quality"),
    "oss":("python-file","stage2/oss/test-guards.py"),
    "bench":("node-tests","stage2/bench"),
}
def environment(scratch):
    # Empty home/config, no API/Cloudflare/GitHub variables or proxy
    # forwarded. This is credential hygiene, not a network sandbox.
    return {"PATH":os.defpath,"HOME":str(scratch),"TMPDIR":str(scratch),
            "LC_ALL":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","PYTHONNOUSERSITE":"1",
            "GIT_TERMINAL_PROMPT":"0","NO_COLOR":"1","NODE_OPTIONS":"--disable-proto=throw"}
def limit():
    resource.setrlimit(resource.RLIMIT_FSIZE,(MAX_LOG_BYTES,MAX_LOG_BYTES))
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))

def command(prof,root,node=None):
    kind,target=PROFILES[prof]
    if kind=="python":
        return [sys.executable,"-B","-m","unittest","-v",target] if (root/Path(*target.split(".")).with_suffix(".py")).is_file() else None
    path=root/target
    if kind=="python-file":
        return [sys.executable,"-B",str(path)] if path.is_file() else None
    if kind=="discover":
        return [sys.executable,"-B","-m","unittest","discover","-s",str(path),"-t",str(root),"-p","test_*.py","-v"] if list(path.glob('test_*.py')) else None
    actual=node or shutil.which("node")
    tests=sorted(str(x) for x in path.glob("*.test.mjs") if x.is_file())
    return [str(Path(actual).resolve()),"--test",*tests] if actual and tests else None

def run(prof,argv,root,deadline,online=None):
    if not argv:return {"gate":prof,"status":"NOT_RUN","reason":"suite_or_runtime_unavailable","mayApprove":False}
    with tempfile.TemporaryDirectory(prefix="bank-stage2-") as p:
        path=Path(p)
        env=environment(path)
        if prof=="bench" and online is not None:
            env["BENCH_ONLINE"]=str(online)
        with (path/"test.log").open("w+b") as log:
            proc=subprocess.Popen(argv,cwd=root,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                            env=env,start_new_session=True,preexec_fn=limit)
            timeout=False
            try:code=proc.wait(timeout=deadline)
            except subprocess.TimeoutExpired:
                timeout=True
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                code=proc.wait(timeout=5)
            size=log.tell()
            log.seek(0)
            data=log.read(MAX_LOG_BYTES+1)
    text=data.decode("utf-8","replace")
    if prof!="bench":
        import re
        match=re.search(r"\bRan (\d+) tests? in",text)
        n=int(match.group(1)) if match else None
        match_skip=re.findall(r"skipped=(\d+)",text)
        skipped=sum(map(int,match_skip))
    else:
        import re
        match=re.search(r"(?:#|ℹ) tests\s+(\d+)",text)
        n=int(match.group(1)) if match else None
        match_skip=re.search(r"(?:#|ℹ) skipped\s+(\d+)",text)
        skipped=int(match_skip.group(1)) if match_skip else 0
    if timeout: status,reason="HOLD","deadline"
    elif size>=MAX_LOG_BYTES: status,reason="HOLD","output_limit"
    elif code!=0: status,reason="FAIL","test_failure"
    elif not n or skipped:status,reason="HOLD","zero_or_skipped"
    else:status,reason="PASS","tests_only"
    # Raw subprocess output is not released: prevent failure/trace output
    # from moving hidden input into a report. Run the individual suite
    # directly in the private environment when debugging it.
    return {"gate":prof,"status":status,"reason":reason,"exitCode":code,"tests":n,"skipped":skipped,
            "outputSha256":hashlib.sha256(data).hexdigest(),"outputBytes":size,
            "mayApprove":False}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--suite",action="append",choices=tuple(PROFILES))
    ap.add_argument("--deadline",type=int,default=45)
    ap.add_argument("--node",type=Path,help="absolute path to pinned node executable")
    ap.add_argument("--online",type=Path,help="explicit path to vetted Worker modules for bench fixtures")
    args=ap.parse_args()
    if not 1<=args.deadline<=MAX_DEADLINE:ap.error("deadline must be 1..120 seconds per process")
    if args.node and not args.node.is_absolute():ap.error("node path must be absolute")
    online=(args.online or HERE.parents[1]/"online").resolve()
    chosen=dict.fromkeys(args.suite or PROFILES)
    report=[run(x,command(x,HERE,args.node) if x!="bench" or (online/"empirical-d.mjs").is_file() else None,
                HERE,args.deadline,online=online) for x in chosen]
    print(json.dumps({"schema":"bank-stage2-suite/1","scope":"offline fixtures; never approval",
                      "deadlinePerSuite":args.deadline,"results":report},indent=2))
    return 0 if all(x["status"]=="PASS" for x in report) else 1

if __name__=="__main__":raise SystemExit(main())
