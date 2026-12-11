from contextlib import contextmanager
import json
from secrets import token_hex
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request,urlopen
from wsgiref.simple_server import make_server

from denken3.isolated_web import synthetic_web


@contextmanager
def server(app):
    with make_server("127.0.0.1",0,app) as handle:
        thread=Thread(target=handle.serve_forever,daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{handle.server_port}"
        finally:
            handle.shutdown()
            thread.join()


def test_local_http_hides_answers_and_separates_attempts():
    first,second=token_hex(16),token_hex(16)
    with server(synthetic_web([first,second])) as base:
        def send(path,method,token=None,body=None):
            headers={} if token is None else {"Authorization":"Bearer "+token}
            if body is not None:
                headers["Content-Type"]="application/json"
            request=Request(base+path,json.dumps(body).encode() if body is not None else None,headers,method=method)
            try:
                with urlopen(request,timeout=3) as result:
                    assert result.headers["Cache-Control"]=="no-store"
                    return result.status,json.load(result)
            except HTTPError as error:
                return error.code,json.load(error)
        assert send("/session","GET")[0]==401
        assert "explanation" not in send("/session","GET",first)[1]
        assert send("/session","PUT",first,{"answers":{"demo":"2"}})[0]==200
        assert send("/session","GET",second)[1]["answers"]=={}
        assert send("/submit","POST",first,{"answers":{"demo":"2"}})[1]["score"]==100
        assert send("/submit","POST",first,{"answers":{"demo":"1"}})[0]==409
        assert "correct" not in send("/session","GET",second)[1]
