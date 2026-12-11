"""Local synthetic session API. The factory deliberately has no exam-bank input."""

from hmac import compare_digest
import json
from threading import Lock
from time import monotonic

from .attempt_state import Attempt, ResponseSlot

_OPTIONS = ("1","2","3","4","5")


def synthetic_web(tokens, *, clock=monotonic):
    if not tokens or len(set(tokens)) != len(tokens) or any(not isinstance(token,str) or not token.isascii() or len(token)<24 for token in tokens):
        raise ValueError("use distinct private test tokens")
    attempts = {}
    lock = Lock()

    def response(start, status, payload):
        data=json.dumps(payload,ensure_ascii=False).encode()
        start(status,[("Content-Type","application/json; charset=utf-8"),
                      ("Content-Length",str(len(data))),("Cache-Control","no-store"),
                      ("Content-Security-Policy","default-src 'none'; frame-ancestors 'none'"),
                      ("X-Content-Type-Options","nosniff")])
        return [data]

    def app(env,start):
        presented=env.get("HTTP_AUTHORIZATION","")
        if not presented.isascii() or len(presented)>256:
            return response(start,"401 Unauthorized",{"error":"authentication required"})
        selected = next((token for token in tokens if compare_digest("Bearer "+token,presented)),None)
        if selected is None:
            return response(start,"401 Unauthorized",{"error":"authentication required"})
        path, method = env["PATH_INFO"],env["REQUEST_METHOD"]
        if (path,method) not in {("/session","GET"),("/session","PUT"),("/submit","POST")}:
            return response(start,"404 Not Found",{"error":"unknown route"})
        with lock:
            now=clock()
            if selected not in attempts:
                part=ResponseSlot("demo",100,frozenset(_OPTIONS),"2")
                attempts[selected]=Attempt([part],{},maximum=100,deadline=now+60)
            attempt=attempts[selected]
            if method=="GET":
                return response(start,"200 OK",{"mode":"synthetic","prompt":"合成の操作確認用",
                    "choices":_OPTIONS,"remaining":max(0,int(attempt.deadline-now)),**attempt.progress()})
            try:
                length=int(env.get("CONTENT_LENGTH") or "0")
                if not 1 <= length <= 2048 or env.get("CONTENT_TYPE")!="application/json":
                    raise ValueError("invalid request")
                payload=json.loads(env["wsgi.input"].read(length))
                if not isinstance(payload,dict) or set(payload)!={"answers"} or not isinstance(payload["answers"],dict):
                    raise ValueError("invalid request")
                if method=="PUT":
                    attempt.save(payload["answers"],now=now)
                    return response(start,"200 OK",attempt.progress())
                result=attempt.submit(payload["answers"],now=now)
                result["explanation"]="合成設問の採点後表示"
                return response(start,"200 OK",result)
            except (TypeError,ValueError):
                return response(start,"409 Conflict",{"error":"invalid or closed attempt"})

    return app
