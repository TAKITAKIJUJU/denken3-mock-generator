"""Authenticated loopback practice with server-side grading and an offline export."""

import argparse
from base64 import b64encode
from hashlib import sha256
from hmac import compare_digest
import json
import os
from pathlib import Path
import re
from contextlib import nullcontext
import sqlite3
from secrets import randbits, token_urlsafe
from threading import Lock
from time import time
from wsgiref.simple_server import WSGIRequestHandler, make_server

from markupsafe import Markup

from .exam import ENV
from .personal_intake import read_json
from .personal_practice import make_attempt, marked, validate_courses
from .practice_assembly import LABELS
from .practice_state import PracticeJournal

ASSET = Path(__file__).resolve().parent.parent / "templates"


def _page(offline=None, *, public_online=False, unified_entry=False, formal_modes=False, production=False, retire_topic=False):
    if unified_entry and (offline is not None or not public_online):
        raise ValueError("unified entry is online only")
    if formal_modes and not unified_entry:
        raise ValueError("formal modes require the unified entry")
    if retire_topic and (not production or not unified_entry or offline is not None):
        raise ValueError("retired topic requires online production")
    script = (ASSET / "personal-practice.js").read_text()
    if public_online and not production:
        script = (ASSET / "online-study.js").read_text() + "\n" + script
    if formal_modes:
        # Read the same immutable presentation registry as the Worker build.
        contracts = (ASSET.parent / "online" / "contracts.mjs").read_text()
        match = re.search(r"export const modeTable=Object\.freeze\(\[([\s\S]*?)\]\.map", contracts)
        if not match:
            raise ValueError("formal mode registry unavailable")
        registry = json.loads("[" + match.group(1).strip().removesuffix(",") + "]")
        if len(registry) != 4 or any(len(row) != 3 or not all(isinstance(v, str) for v in row) for row in registry):
            raise ValueError("bad formal mode registry")
        script = '"use strict";\nconst formalModeRegistry = ' + json.dumps(registry).replace("<", r"\u003c") + ";\n" + script
    css = ""
    if production:
        if (offline is None and not unified_entry) or formal_modes:
            raise ValueError("production requires unified entry or an offline catalog")
        from tools.specialist.review_tabs import install
        style, script = install("</style>", script)
        css = style.removesuffix("</style>") + (ASSET / "production.css").read_text()
        script = '"use strict";\n' + ('const cp23RetireTopic = true;\n' if retire_topic else "") + (ASSET / "production.js").read_text() + "\n" + script
    inline_hash = b64encode(sha256(script.encode()).digest()).decode()
    # The JSON data block is inert. Only the application script is executable.
    policy = ("default-src 'none'; script-src 'sha256-" + inline_hash + "'; style-src 'unsafe-inline'; "
              "connect-src " + ("'none'" if offline else "'self'") + "; base-uri 'none'; form-action 'none'")
    if public_online:
        policy += "; manifest-src 'self'; worker-src 'self'; img-src data:"
    elif offline is not None and production:
        policy += "; img-src data:"
    body = ENV.get_template("personal-practice.html.j2").render(script=Markup(script), production=production,
        offline=offline, policy=policy, public_online=public_online, unified_entry=unified_entry, formal_modes=formal_modes)
    return body.replace("</style>", css + "</style>", 1).encode(), policy


def offline_page(courses, seal, *, history_key=None, assembly=None, edition=None):
    if edition:
        courses = [edition.apply(course) for course in courses]
    payload = {"key": (history_key or seal)[:20], "courses": [
        {"label": c.label, "note": c.note, "shuffled": c.shuffled, "view": view, "keys": keys}
        for c in courses for view, keys in [c.view(shuffle=False)]
    ]}
    if assembly is not None:
        payload["assembly"] = assembly
    return _page(payload)[0]


def personal_web(courses, password, *, clock=time, bank=None, journal=None, edition=None):
    if (bank is None) != (journal is None):
        raise ValueError("persistent practice requires a sealed bank and journal")
    if (not isinstance(password, str) or not password.isascii() or not 24 <= len(password) <= 100
            or not all(c.isalnum() or c in "-_" for c in password)):
        raise ValueError("a private generated password is required")
    credentials = "Basic " + b64encode(("owner:" + password).encode()).decode()
    html_bytes, policy = _page()
    descriptions = []
    for course in courses:
        listed = sum(len(q["parts"]) for q in course.questions)
        ungraded = sum(len(course.questions[i]["parts"]) for i in course.optional[1:])
        descriptions.append({"label": course.label, "note": course.note, "count": len(course.questions),
                             "seconds": course.seconds, "maximum": course.maximum, "listed": listed,
                             "graded": listed - ungraded, "optional": len(course.optional)})
    sessions = {}
    lock = Lock()

    def response(start, status, payload, *, html=False):
        data = payload if html else json.dumps(payload, ensure_ascii=False).encode()
        headers = [("Content-Type", "text/html; charset=utf-8" if html else "application/json; charset=utf-8"),
                   ("Content-Length", str(len(data))), ("Cache-Control", "private, no-store"),
                   ("Vary", "Authorization"), ("Referrer-Policy", "no-referrer"), ("Pragma", "no-cache"),
                   ("Content-Security-Policy", policy + "; frame-ancestors 'none'"),
                   ("X-Content-Type-Options", "nosniff")]
        if status.startswith("401"):
            headers.append(("WWW-Authenticate", 'Basic realm="Personal practice"'))
        start(status, headers)
        return [data]

    def app(env, start):
        auth = env.get("HTTP_AUTHORIZATION", "")
        if len(auth) > 256 or not auth.isascii() or not compare_digest(credentials, auth):
            return response(start, "401 Unauthorized", {"error": "本人認証が必要です。"})
        path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
        if (path, method) == ("/", "GET"):
            return response(start, "200 OK", html_bytes, html=True)
        if (path, method) == ("/api/courses", "GET"):
            try:
                with lock, (journal.transaction() if journal else nullcontext()) as db:
                    history = (journal.history(db, bank.revision) if journal else [
                        {"id": key, "label": s["view"]["label"], "started": s["started"], "result": s["result"]}
                        for key, s in reversed(sessions.items())])
                    subjects = {k: {"label": v, "count": len(bank.drills[k])}
                                for k, v in LABELS.items() if bank and bank.drills[k]}
                    return response(start, "200 OK", {"courses": descriptions, "history": history,
                                                       "assembly": subjects})
            except sqlite3.Error:
                return response(start, "503 Service Unavailable", {"error": "履歴を読み込めません。"})
        routes = {("/api/start", "POST"), ("/api/session", "POST"), ("/api/save", "POST"), ("/api/submit", "POST")}
        if (path, method) not in routes:
            return response(start, "404 Not Found", {"error": "対象の操作が見つかりません。"})
        try:
            origin = env.get("HTTP_ORIGIN")
            if env.get("HTTP_SEC_FETCH_SITE") == "cross-site" or (
                origin and origin != env["wsgi.url_scheme"] + "://" + env.get("HTTP_HOST", "")
            ):
                raise ValueError("cross-origin change")
            size = int(env.get("CONTENT_LENGTH", "0"))
            if not 1 <= size <= 8192 or env.get("CONTENT_TYPE") != "application/json":
                raise ValueError("invalid request")
            payload = json.loads(env["wsgi.input"].read(size))
            if not isinstance(payload, dict):
                raise ValueError("invalid request")
            with lock, (journal.transaction() if journal else nullcontext()) as db:
                now = clock()
                if journal:
                    key, state, view, keys, attempt = _open_persistent(
                        journal, db, bank, path, payload, now, edition)
                    if state is None:
                        return response(start, "200 OK", {"state": "insufficient", "shortage": payload["size"]})
                elif path == "/api/start":
                    index = payload.get("index")
                    if set(payload) - {"index", "request"} or type(index) is not int or not 0 <= index < len(courses):
                        raise ValueError("invalid course")
                    course = courses[index]
                    view, keys = (edition.apply(course) if edition else course).view()
                    key = token_urlsafe(18)
                    attempt = make_attempt(view, keys, deadline=now + view["seconds"])
                    state = sessions[key] = {"view": view, "keys": keys, "attempt": attempt, "selected": None,
                                             "flags": [], "started": now, "result": None}
                else:
                    key = payload.get("id")
                    state = sessions[key]
                    view, keys, attempt = (state[k] for k in ("view", "keys", "attempt"))
                if path != "/api/start":
                    if path == "/api/session" and set(payload) != {"id"}:
                        raise ValueError("invalid resume")
                    if path in {"/api/save", "/api/submit"}:
                        chosen = payload.get("selected")
                        answers = payload.get("answers")
                        alternatives = {q["number"] for q in view["questions"] if q["optional"]}
                        flags = payload.get("flags", state["flags"])
                        questions = {q["number"] for q in view["questions"]}
                        if (journal and (type(payload.get("write_version")) is not int
                                         or payload["write_version"] != state["write_version"])):
                            raise ValueError("stale practice edit")
                        if (set(payload) - {"id", "selected", "answers", "flags", "write_version"}
                                or not isinstance(answers, dict)
                                or not isinstance(flags, list) or any(f not in questions for f in flags)
                                or len(flags) != len(set(flags))
                                or (chosen is not None and (not isinstance(chosen, str) or chosen not in alternatives))
                                or (chosen is None and any(p["slot"] in answers for q in view["questions"]
                                                           if q["optional"] for p in q["parts"]))):
                            raise ValueError("invalid answers")
                        if state["result"] is not None:
                            raise ValueError("attempt is already final")
                        if path == "/api/save":
                            attempt.save(answers, selected=chosen, now=now, allow_unselected=True)
                            state["selected"], state["flags"] = chosen, flags
                        elif now < attempt.deadline:
                            state["result"] = attempt.submit(answers, selected=chosen, now=now)
                            state["selected"], state["flags"] = chosen, flags
                if state["result"] is None and now >= attempt.deadline:
                    state["result"] = attempt.submit({}, now=now, allow_unselected=True)
                progress = attempt.progress()
                if journal:
                    if path in {"/api/save", "/api/submit"}:
                        state["write_version"] += 1
                    state["answers"] = progress["answers"]
                    journal.save(db, key, state)
                result = {"id": key, "view": view, "answers": progress["answers"], "selected": state["selected"],
                          "remaining": max(0, attempt.deadline - now), "result": state["result"], "flags": state["flags"]}
                if journal:
                    result["write_version"] = state["write_version"]
                if state["result"] is not None:
                    result["review"] = marked(view, keys, progress["answers"], state["selected"])
            return response(start, "200 OK", result)
        except sqlite3.Error:
            return response(start, "503 Service Unavailable", {"error": "保存に失敗しました。再試行してください。"})
        except (TypeError, ValueError, KeyError, OverflowError):
            return response(start, "409 Conflict", {"error": "操作を保存できません。締切と選択内容を確認してください。"})

    return app


def _open_persistent(journal, db, bank, path, payload, now, edition=None):
    if path == "/api/start":
        request = payload.get("request")
        kind = {k: payload[k] for k in payload if k != "request"}
        if (not isinstance(request, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{16,100}", request)
                or set(kind) not in ({"index"}, {"subject", "mode", "size"})):
            raise ValueError("invalid start request")
        key, state = journal.load(db, request=request)
        if state is not None and state["request"] != kind:
            raise ValueError("start request was already used for another selection")
        if state is None:
            if "index" in kind:
                plan = bank.fixed_plan(kind["index"], randbits(64))
            else:
                seen = journal.exposures(db)
                plan = bank.assemble(**kind, seed=randbits(64), seen_ids=seen["ids"], seen_families=seen["families"])
            if not plan["keys"]:
                return None, None, None, None, None
            course = bank.course(plan)
            key = token_urlsafe(18)
            state = {"plan": plan, "request": kind, "selected": None, "flags": [], "answers": {},
                     "started": now, "label": course.label, "result": None, "write_version": 0}
            exposures = ((bank.members[k].id, bank.members[k].family) for k in plan["keys"])
            journal.insert(db, key, request, state, exposures)
    else:
        key, state = journal.load(db, id=payload["id"])
        if state is None:
            raise ValueError("unknown practice session")
    course = bank.course(state["plan"])
    view, keys = (edition.apply(course) if edition else course).view()
    view["note"] = course.note
    attempt = make_attempt(view, keys, deadline=state["started"] + view["seconds"])
    attempt.save(state["answers"], selected=state["selected"], now=state["started"], allow_unselected=True)
    return key, state, view, keys, attempt


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, format, *args):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("allowlist", type=Path)
    parser.add_argument("seal", type=Path)
    parser.add_argument("--port", default=8765, type=int)
    parser.add_argument("--inventory", type=Path, help="directory containing the sealed revision 2 allowlist and inventory")
    parser.add_argument("--journal", type=Path, help="private SQLite path for the persistent revision 2 history")
    parser.add_argument("--password-file", type=Path, help="owner-readable local credentials for existing private access")
    parser.add_argument("--teaching", type=Path, help="private directory containing teaching.json and its seal")
    args = parser.parse_args()
    bank = journal = None
    if args.inventory and args.journal:
        from .practice_cli import open_bank
        bank = open_bank(args.inventory, args.seal)
        journal = PracticeJournal(args.journal)
        courses = bank.courses
    elif args.inventory or args.journal:
        parser.error("use both --inventory and --journal")
    else:
        courses = validate_courses(read_json(args.allowlist), args.seal.read_text().strip())
    if args.password_file and args.password_file.stat().st_mode & 0o077:
        parser.error("password file must have private permissions")
    password = args.password_file.read_text().strip() if args.password_file else token_urlsafe(32)
    edition = None
    if args.teaching:
        from .practice_teaching import TeachingEdition
        edition = TeachingEdition(read_json(args.teaching / "teaching.json"),
                                  (args.teaching / "teaching.sha256").read_text().strip(), courses)
    app = personal_web(courses, password, bank=bank, journal=journal, edition=edition)
    with make_server("127.0.0.1", args.port, app, handler_class=_QuietHandler) as server:
        print(f"http://127.0.0.1:{server.server_port}/\nUser: owner", flush=True)
        if not args.password_file:
            print(f"Password: {password}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
