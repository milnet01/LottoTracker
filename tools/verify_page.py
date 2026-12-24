#!/usr/bin/env python3
"""One case per invariant INV-12 to INV-21, INV-23 to INV-25 and
INV-27 to INV-30 — the local page, the tray that drives it, and (since
LOTTO-0019) the results transport underneath both.

Joins tools/verify_privacy.py, verify_sources.py, verify_coverage.py and
verify_pools.py. Exit code is the signal, as with the other four.

    python3 tools/verify_page.py            # every case
    python3 tools/verify_page.py --list
    python3 tools/verify_page.py --break host_endswith   # RED-TEST: must FAIL

Three constraints, inherited from LOTTO-0002 §7 and binding on every case:

  * No network. The seam is the BUILDER, not the model: make_server takes a
    callable, so POST /refresh has something to invoke.
  * No real data. Every case runs with BOTH $HOME and $XDG_CONFIG_HOME pointed
    at a fresh temporary directory, and tickets built from the VAS00000000000
    sentinel rather than lotto_sms_raw.txt. Both variables, because the config
    paths honour XDG_CONFIG_HOME first and KDE and GNOME both export it.
  * Recompute, don't import the judgement. INV-16 recomputes the compared spend
    from tickets.TIER_PRICES, never by calling serve.py's own tier_increments().

--break exists because this is greenfield: there is no pre-fix code to red-test
against, so the only way to know a case CAN fail is to break the rule it
guards and watch it. Each break is named in the invariant's *Test:* clause.
"""

import contextlib
import datetime
import http.client
import io
import json
import os
import re
import shutil
import signal
import site
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from html import unescape
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

import clock  # noqa: E402
import page  # noqa: E402
import serve  # noqa: E402
import supervise  # noqa: E402

SENTINEL = "VAS00000000000"
# Fixture numbers for INV-48. The two sets are DISJOINT on purpose: a renderer
# that shows the chosen numbers in both columns passes every per-number
# assertion if they overlap, and this is the case that catches it.
CHOSEN_MAIN = [3, 11, 24, 38, 45]
DRAWN_MAIN = [6, 17, 29, 41, 50]
# Read at import, while $HOME is still the real one: temp_home() moves $HOME for
# every case, and on this machine PySide6 lives in the USER site-packages under
# it — so the tray probe would find no Qt at all and report the wrong reason.
USER_SITE = site.getusersitepackages()
BREAK = os.environ.get("LOTTO_BREAK") or ""


def broken(name):
    return BREAK == name


class Fail(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Fail(msg)


# LOTTO-0104 §4.1: the six fields that name one win. Written out here, not
# imported from the code under test, so a field dropped there is seen here.
WIN_KEY = ("ref", "game", "plus_flag", "pool_id", "line", "date")


def accept_key(win):
    return {f: win.get(f) for f in WIN_KEY}


# --------------------------------------------------------------- fixtures


_TEMP_HOMES = []  # drained in main()'s finally; 15 cases call temp_home()


def temp_home():
    """A fresh $HOME and $XDG_CONFIG_HOME. Both, never just $HOME.

    Registered for removal rather than left behind. Two of the fifteen callers
    used to rmtree their own, so a green run left thirteen directories in /tmp
    - some carrying a written autostart .desktop entry - and the pre-push gate
    runs on every push.
    """
    d = tempfile.mkdtemp(prefix="lotto-verify-")
    _TEMP_HOMES.append(d)
    os.environ["HOME"] = d
    os.environ["XDG_CONFIG_HOME"] = os.path.join(d, ".config")
    # In a source checkout paths.DATA is the repository, so without this a case
    # posting to /accept would write the checkout's real store (LOTTO-0104 §4.2).
    serve.ACCEPTED = os.path.join(d, "accepted.json")
    return d


def fixture_model(**over):
    """A model in the §4.1 shape. No real ticket ever reaches this file."""
    m = {
        "wins": [
            {
                "ref": SENTINEL,
                "game": "lotto",
                "plus_flag": 0,
                "pool_id": 100,
                "date": "2026-07-01",
                "division": "Division 7",
                "matched": "MATCH 3",
                "amount_cents": 5000,
                "expires": "2027-07-01",
                "expires_in_days": 333,
                "expired": False,
                "source": "api",
            }
        ],
        "entries": [
            {
                "ref": SENTINEL,
                "bought": "2026-07-01",
                "game": "lotto",
                "plus_flag": 0,
                "pool_id": 100,
                "cost_cents": 500,
                "scorable": True,
                "reason": None,
                "won_cents": 5000,
                "draws_covered": 1,
                "draws_remaining": 0,
            }
        ],
        "tickets": [
            {
                "ref": SENTINEL,
                "game": "lotto",
                "cost_cents": 500,
                "boards": 1,
                "ndraws": 1,
                "resolved": True,
                "bought": "2026-07-01",
                "start": "2026-07-01",
            }
        ],
        "uncheckable": {
            "entries": 1,
            "uncheckable": 0,
            "too_old": 0,
            "no_pool": 0,
            "wholly": 0,
            "partly": 0,
        },
        "spend": {
            "compared_cents": 500,
            "lifetime_cents": 500,
            "unresolved_cents": 0,
            "unresolved_tickets": 0,
        },
        "won": {
            "compared_cents": 5000,
            "lifetime_cents": 5000,
        },
        # LOTTO-0036. Present so the period control is IN the bytes
        # nothing_in_the_url scans; without it that case covers a control it
        # never renders, which is empty cover (LOTTO-0036 §10).
        "periods": {
            "buckets": [
                {"key": "2026", "kind": "year", "label": "2026",
                 "spend_cents": 500, "won_cents": 5000},
                {"key": "2026-07", "kind": "month", "label": "July 2026",
                 "spend_cents": 500, "won_cents": 5000},
            ],
            "no_result_cents": 0,
        },
        "settings": {"autostart": False, "open_on_start": True},
        "built": "2026-08-02T12:00:00",
        "stale": False,
        "error": None,
        "building": False,
    }
    m.update(over)
    return m


def build_memos():
    """{name: dict} for every per-build memo serve.refresh() must clear."""
    import backfill
    import check
    import history
    import results

    return {
        "history._cache": history._cache, "history._feed": history._feed,
        "history._holes": history._holes,
        "history._archive": history._archive,
        "history._date_index": history._date_index,
        "results._divisions_cache": results._divisions_cache,
        "backfill._pages": backfill._pages, "check._paying": check._paying,
        "check._retired": check._retired, "check._drifted": check._drifted,
    }


class Stub:
    """A builder stub. Records whether the memos were empty WHEN IT WAS CALLED —
    which is the only moment that can distinguish clear-before from clear-after.
    With `fills`, it then leaves a sentinel in each, as a real build would."""

    def __init__(self, model=None, raises=False, fills=False):
        self.model = model if model is not None else fixture_model()
        self.raises = raises
        self.fills = fills
        self.calls = 0
        self.memos_empty_at_call = None

    def __call__(self):
        self.calls += 1
        memos = build_memos()
        self.memos_empty_at_call = not any(memos.values())
        if self.fills:
            for memo in memos.values():
                memo["sentinel"] = ["built"]
        if self.raises:
            raise RuntimeError("stub builder failure")
        return self.model


def serve_on(builder, token="tok", **kw):
    """A real server on an ephemeral port. Returns (server, state, port, thread)."""
    import threading

    port = supervise.free_port()
    srv, state = serve.make_server(builder, token, port, **kw)
    # The breaks below swap methods on the handler CLASS at runtime; typed as
    # Any so a type checker does not read it as the callable make_server
    # declares.
    handler: Any = srv.RequestHandlerClass
    if broken("host_endswith"):
        # RED-TEST for INV-12: the weaker comparison §4.2's table pairs with
        # evil.example.127.0.0.1:<port>.
        allow = f"127.0.0.1:{port}"
        handler._host_ok = lambda self: (
            (self.headers.get("Host") or "").lower().endswith(allow)
        )
    if broken("host_any_port"):
        # RED-TEST for INV-12: our name on any port.
        handler._host_ok = lambda self: (
            (self.headers.get("Host") or "").rsplit(":", 1)[0].lower()
            in ("127.0.0.1", "localhost"))
    if broken("origin_startswith"):
        # RED-TEST for INV-13: an origin that only begins like ours.
        handler._origin_ok = lambda self: (
            self.headers.get("Origin") or "http://127.0.0.1").startswith("http://127.0.0.1")
    if broken("post_answer_bare"):
        # RED-TEST for INV-12: a POST that worked answers with no security header.
        whole_send = handler._send
        handler._send = lambda self, code, *a, **kw: whole_send(
            self, code, *a, **(dict(kw, headers=()) if self.command == "POST" and code < 300
                               else kw))
    if broken("query_in_a_header"):
        # RED-TEST for INV-14: the query echoed into a header a page may carry.
        plain_send = handler._send
        handler._send = lambda self, code, body=b"", ctype=None, *a, **kw: plain_send(
            self, code, body, ctype and ctype + self.path.partition("?")[2], *a, **kw)
    if broken("no_security_headers"):
        # Dropped as each is sent: _send() took the tuple as a default when the
        # handler was made, so emptying the name here would change nothing.
        dropped = {k for k, _v in serve.SECURITY_HEADERS}
        real_send = handler.send_header

        def send_others(self, k, v):
            if k not in dropped:
                real_send(self, k, v)
        handler.send_header = send_others
    if broken("cors_echoes_origin"):
        # RED-TEST for INV-12: name the caller's origin, only when it sends one.
        real_end = handler.end_headers

        def echo_origin(self):
            if self.headers.get("Origin"):
                self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            real_end(self)
        handler.end_headers = echo_origin
    if broken("token_exempt_refresh"):
        # RED-TEST for INV-13: the likeliest breach — exempt the one route the
        # tray uses, leaving /settings guarded.
        real = handler._token_ok
        handler._token_ok = lambda self: (
            True if self.path.split("?")[0] == "/refresh" else real(self)
        )
    if broken("get_token_unchecked"):
        # RED-TEST for INV-122: the phone's GETs left open, as the desktop's are.
        handler._get_token_ok = lambda self: True
    if broken("cookie_ignored"):
        # RED-TEST for INV-122: the header alone, so the app's own page 403s.
        handler._cookie_token = lambda self: ""
    if broken("post_takes_cookie"):
        # RED-TEST for INV-122: a POST satisfied by the cookie alone.
        real_tok = handler._token_ok
        handler._token_ok = lambda self: (
            real_tok(self) or self._matches(self._cookie_token()))
    if broken("cookie_writes"):
        # RED-TEST for INV-122: the cookie alone opens the routes that write.
        strict_tok = handler._token_ok
        handler._token_ok = lambda self: strict_tok(self) or (
            self._path() != "/refresh" and self._matches(self._cookie_token()))
    if broken("stdlib_error_bare"):
        # RED-TEST for LOTTO-0124: the stdlib's own error page, no headers.
        handler.send_error = serve.BaseHTTPRequestHandler.send_error
    if broken("transfer_encoding_ignored"):
        # RED-TEST for LOTTO-0124: only a Content-Length marks an unread body.
        handler._unread_body = lambda self: (
            self.headers.get("Content-Length") not in (None, "", "0")
            and not self._body_read)
    if broken("second_length_ignored"):
        # RED-TEST for LOTTO-0165: only the first Content-Length is read.
        real_lengths = handler._lengths
        handler._lengths = lambda self: real_lengths(self)[:1]
    if broken("reflect_path"):
        # RED-TEST for INV-14: reflect self.path RAW. No X-Injected header
        # results, which is why the case asserts the whole header name set.
        real_send = handler._send

        def leaky(self, code, body=b"", ctype=None):
            self.send_response(code)
            self.send_header("X-Echo-Path", self.path)
            if ctype:
                self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in serve.SECURITY_HEADERS:
                self.send_header(k, v)
            self.end_headers()
            if body:
                self.wfile.write(body)

        handler._send = leaky
        del real_send
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, state, port, t


def req(port, method, path, host=None, headers=None, body=None, skip_host=False):
    """One request. skip_host is the only way to send NO Host header — urllib
    supplies one automatically, so a case written the obvious way tests nothing."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5) \
        if not skip_host else _no_host_conn(port)
    hdrs = dict(headers or {})
    if host is not None and not skip_host:
        hdrs["Host"] = host
    payload = json.dumps(body).encode() if body is not None else None
    if payload is not None:
        hdrs.setdefault("Content-Type", "application/json")
    if skip_host:
        conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        for k, v in hdrs.items():
            conn.putheader(k, v)
        conn.putheader("Content-Length", str(len(payload or b"")))
        conn.endheaders()
        if payload:
            conn.send(payload)
    else:
        if method == "POST":
            hdrs.setdefault("Content-Length", str(len(payload or b"")))
        conn.request(method, path, body=payload, headers=hdrs)
    r = conn.getresponse()
    data = r.read()
    out = (r.status, dict(r.getheaders()), data)
    conn.close()
    return out


def _no_host_conn(port):
    return http.client.HTTPConnection("127.0.0.1", port, timeout=5)


# ------------------------------------------------------------------ the cases


def host_allowlist():
    """INV-12 — a Host outside the allowlist gets 421 and no body; every
    response carries the anti-framing headers and never a CORS header."""
    temp_home()
    stub = Stub()
    srv, state, port, _t = serve_on(stub)
    try:
        good = [f"127.0.0.1:{port}", f"localhost:{port}", f"LOCALHOST:{port}"]
        poison = [
            f"evil.example:{port}",            # port-only check
            f"127.0.0.1.evil.example:{port}",  # startswith
            f"evil.example.127.0.0.1:{port}",  # endswith
            "127.0.0.1", f"127.0.0.1:{port + 1}",  # the port not compared
        ]
        routes = [("GET", "/"), ("GET", "/status"), ("POST", "/refresh"),
                  ("POST", "/settings"), ("POST", "/accept")]
        # What a page of another site sends. A server that answers by naming that
        # origin lets the site read the page, so each reply below is checked for it.
        evil = {"Origin": "http://evil.example"}
        for method, path in routes:
            for h in poison:
                st, hdrs, body = req(port, method, path, host=h,
                                      headers={"X-Lotto-Token": "tok", **evil},
                                      body={} if method == "POST" else None)
                need(st == 421, f"{method} {path} Host={h}: expected 421, got {st}")
                need(body == b"", f"{method} {path} Host={h}: 421 must have no body")
                check_headers(hdrs, f"{method} {path} Host={h}")
            # No Host header at all.
            st, hdrs, _ = req(port, method, path, skip_host=True,
                               headers={"X-Lotto-Token": "tok"},
                               body={} if method == "POST" else None)
            need(st == 421, f"{method} {path} with no Host: expected 421, got {st}")
            check_headers(hdrs, f"{method} {path} no Host")
        # The positive control, per route — a blanket 200 is unsatisfiable.
        state.wait_idle(5)
        for h in good:
            st, hdrs, _ = req(port, "GET", "/", host=h)
            need(st == 200, f"GET / Host={h}: expected 200, got {st}")
            check_headers(hdrs, f"GET / Host={h}")
            st, hdrs, _ = req(port, "GET", "/status", host=h)
            need(st == 200, f"GET /status Host={h}: expected 200, got {st}")
            check_headers(hdrs, f"GET /status Host={h}")
        for method, path in routes:
            st, hdrs, _ = req(port, method, path, host=good[0],
                               headers={"X-Lotto-Token": "tok", **evil},
                               body={} if method == "POST" else None)
            want = 403 if method == "POST" else 200
            need(st == want, f"{method} {path} from another site: expected {want}, got {st}")
            check_headers(hdrs, f"{method} {path} from another site")
        st, hdrs, _ = req(port, "POST", "/settings", host=good[0],
                           headers={"X-Lotto-Token": "tok"}, body={"autostart": False})
        need(st == 200, f"tokened POST /settings: expected 200, got {st}")
        check_headers(hdrs, "tokened POST /settings")
        state.wait_idle(5)
        st, hdrs, _ = req(port, "POST", "/refresh", host=good[0],
                           headers={"X-Lotto-Token": "tok"})
        need(st == 202, f"tokened POST /refresh: expected 202, got {st}")
        check_headers(hdrs, "tokened POST /refresh")
    finally:
        srv.shutdown()


def check_headers(hdrs, where):
    low = {k.lower(): v for k, v in hdrs.items()}
    need(low.get("x-frame-options") == "DENY", f"{where}: X-Frame-Options missing")
    need(
        low.get("content-security-policy") == "frame-ancestors 'none'",
        f"{where}: frame-ancestors missing",
    )
    need(low.get("cache-control") == "no-store", f"{where}: no-store missing")
    for k in low:
        need(
            not k.startswith("access-control-allow"),
            f"{where}: CORS header {k} present",
        )


def token_required():
    """INV-13 — a POST without the run's exact token is 403 and changes nothing."""
    home = temp_home()
    stub = Stub()
    srv, state, port, _t = serve_on(stub, token="realtoken-abcdefghij")
    host = f"127.0.0.1:{port}"
    ap = serve.autostart_path()
    try:
        state.wait_idle(5)
        # A proper PREFIX of the real token, so a startswith implementation is
        # actually caught; a random wrong token passes one.
        wrong = "realtoken-abcde"
        rejects = [
            ({}, "no token"),
            ({"X-Lotto-Token": wrong}, "prefix token"),
            (
                {"X-Lotto-Token": "realtoken-abcdefghij",
                 "Origin": "http://evil.example"},
                "wrong Origin with right token",
            ),
        ]
        # Near misses of our own origin, for the reason `wrong` is a prefix.
        rejects += [({"X-Lotto-Token": "realtoken-abcdefghij", "Origin": o},
                     f"right token, Origin {o}")
                    for o in ("http://127.0.0.1.evil.example", f"http://127.0.0.1:{port + 1}",
                              f"http://evil.example.127.0.0.1:{port}", "null")]
        # Every rejected POST runs BEFORE any accepted one, from a config dir
        # where the file does not exist: "still absent" is only an assertion in
        # that order.
        bodies = {"/settings": {"autostart": True}, "/refresh": None,
                  "/accept": {"win": accept_key(fixture_model()["wins"][0]),
                              "accepted": True}}
        for hdrs, label in rejects:
            for path in ("/settings", "/refresh", "/accept"):
                before = stub.calls
                st, _, _ = req(port, "POST", path, host=host, headers=hdrs,
                                body=bodies[path])
                need(st == 403, f"{path} ({label}): expected 403, got {st}")
                need(not os.path.exists(ap), f"{path} ({label}): wrote the autostart file")
                need(not os.path.exists(serve.ACCEPTED),
                     f"{path} ({label}): wrote the accepted-wins store")
                need(stub.calls == before, f"{path} ({label}): started a rebuild")
        accepts = [
            ({"X-Lotto-Token": "realtoken-abcdefghij"}, "right token, no Origin"),
            (
                {"X-Lotto-Token": "realtoken-abcdefghij", "Origin": f"http://127.0.0.1:{port}"},
                "right token, good Origin",
            ),
        ]
        for hdrs, label in accepts:
            st, _, _ = req(port, "POST", "/settings", host=host, headers=hdrs,
                            body={"autostart": True})
            need(st == 200, f"/settings ({label}): expected 200, got {st}")
            need(os.path.exists(ap), f"/settings ({label}): did not write the file")
            state.wait_idle(5)
            st, _, _ = req(port, "POST", "/refresh", host=host, headers=hdrs)
            need(st == 202, f"/refresh ({label}): expected 202, got {st}")
            state.wait_idle(5)
        # The rendered page must carry the token, or every toggle 403s while
        # every other case still passes.
        _st, _h, body = req(port, "GET", "/", host=host)
        need(b"realtoken-abcdefghij" in body, "the rendered page does not carry the token")
    finally:
        srv.shutdown()
        shutil.rmtree(home, ignore_errors=True)

    # The channel the tray depends on: a child spawned with LOTTO_TOKEN in its
    # environment accepts that token. LOTTO_NO_BUILD skips only the OPENING
    # build; what keeps this child off the network is that the case drives
    # /settings and never /refresh (see below).
    child_port = supervise.free_port()
    # A contained $HOME, because the route below WRITES settings. Without it
    # the child would write into whatever $HOME this process last set.
    child_home = tempfile.mkdtemp(prefix="lotto-childhome-")
    env = {**os.environ, "LOTTO_TOKEN": "childtoken-0123456789",
           "LOTTO_PORT": str(child_port), "LOTTO_NO_BUILD": "1",
           "HOME": child_home,
           "XDG_CONFIG_HOME": os.path.join(child_home, ".config")}
    child = subprocess.Popen([sys.executable, os.path.join(ROOT, "serve.py")],
                             cwd=ROOT, env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        deadline = time.time() + 10
        while time.time() < deadline:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{child_port}/status", timeout=1)
                break
            except (urllib.error.URLError, OSError):
                time.sleep(0.1)
        else:
            raise Fail("the LOTTO_TOKEN child never came up")
        # /settings, NOT /refresh. LOTTO_NO_BUILD gates only the OPENING
        # build: serve.py hands the real build_model to make_server
        # regardless, so POST /refresh started a REAL build in the child -
        # reading the live lotto_sms_raw.txt and calling the operator's API -
        # which the terminate() below then killed mid-flight. That is raced,
        # not prevented, and it falsified this file's own header ("No network
        # ... No real data"). /settings proves the same thing - the child
        # accepts the token it was spawned with - and starts nothing.
        st, _, _ = req(child_port, "POST", "/settings",
                       host=f"127.0.0.1:{child_port}",
                       headers={"X-Lotto-Token": "childtoken-0123456789"},
                       body={"open_on_start": False})
        need(st == 200, f"child did not accept its LOTTO_TOKEN: got {st}")
    finally:
        child.terminate()
        child.wait(timeout=5)
        shutil.rmtree(child_home, ignore_errors=True)


EXPECTED_HEADERS = {
    "server", "date", "content-length", "x-frame-options",
    "content-security-policy", "cache-control",
}


def android_routes_need_token():
    """LOTTO-0106 INV-122 — on the phone, a GET with no right token gets an empty 403.

    Another app on the phone can reach 127.0.0.1, so on Android the page and
    /status answer only the header or the `lotto_token` cookie. A POST still
    needs the header: the cookie alone is refused.
    """
    home = temp_home()
    stub = Stub()
    tok = "phonetoken-abcdefghij"
    srv, state, port, _t = serve_on(stub, token=tok, token_on_every_route=True)
    host = f"127.0.0.1:{port}"
    try:
        state.finish(fixture_model())  # a model with ticket rows to leak
        # A proper prefix, for token_required's reason: it catches startswith.
        refused = [({}, "bare"),
                   ({"Cookie": "lotto_token=phonetoken-abcde"}, "wrong cookie"),
                   ({"Cookie": "other=" + tok}, "right value, wrong cookie name"),
                   ({"X-Lotto-Token": "phonetoken-abcde"}, "wrong header")]
        for hdrs, label in refused:
            for path in ("/", "/status", "/style.css"):
                st, _h, body = req(port, "GET", path, host=host, headers=hdrs)
                need(st == 403, f"GET {path} ({label}): expected 403, got {st}")
                need(body == b"", f"GET {path} ({label}): the 403 carries a body")
        allowed = [({"Cookie": f"theme=x; lotto_token={tok}"}, "right cookie alone"),
                   ({"X-Lotto-Token": tok}, "right header alone")]
        for hdrs, label in allowed:
            st, _h, body = req(port, "GET", "/", host=host, headers=hdrs)
            need(st == 200, f"GET / ({label}): expected 200, got {st}")
            # The converse, so the refusals above are about the token and not
            # about a page that carried no ticket in the first place.
            need(SENTINEL.encode() in body, f"GET / ({label}): no ticket on the page")
            for path in ("/status", "/style.css"):
                st, _h, _b = req(port, "GET", path, host=host, headers=hdrs)
                need(st == 200, f"GET {path} ({label}): expected 200, got {st}")
        bodies = {"/refresh": None, "/settings": {"autostart": True},
                  "/accept": {"win": accept_key(fixture_model()["wins"][0]),
                              "accepted": True}}
        for path, sent in bodies.items():
            st, _h, _b = req(port, "POST", path, host=host, body=sent,
                             headers={"Cookie": f"lotto_token={tok}"})
            need(st == 403, f"POST {path} with the cookie alone: expected 403, got {st}")
        need(not os.path.exists(serve.autostart_path()) and not os.path.exists(serve.ACCEPTED),
             "a POST with the cookie alone wrote a file")
        need(stub.calls == 0, "POST /refresh with the cookie alone started a build")
    finally:
        srv.shutdown()
        shutil.rmtree(home, ignore_errors=True)


def desktop_get_needs_no_token():
    """LOTTO-0106 INV-123 — the desktop default still serves GET with no token."""
    home = temp_home()
    if broken("token_default_on"):
        # RED-TEST: the keyword's default flipped.
        defaults = serve.make_server.__kwdefaults__
        need(defaults is not None, "make_server has no keyword-only defaults")
        assert defaults is not None  # for the type checkers
        defaults["token_on_every_route"] = True
    srv, state, port, _t = serve_on(Stub())
    host = f"127.0.0.1:{port}"
    try:
        state.finish(fixture_model())
        for path in ("/", "/status"):
            st, _h, _b = req(port, "GET", path, host=host)
            need(st == 200, f"GET {path} with no token: expected 200, got {st}")
    finally:
        srv.shutdown()
        shutil.rmtree(home, ignore_errors=True)


def no_reflected_headers():
    """INV-14 — no request-derived string reaches a header or a written file."""
    home = temp_home()
    stub = Stub()
    srv, state, port, _t = serve_on(stub)
    host = f"127.0.0.1:{port}"
    ap = serve.autostart_path()
    try:
        state.wait_idle(5)
        # First write the file, so there is something to assert about: a
        # poisoned path is not /settings, it 404s, and nothing is written.
        st, _, _ = req(port, "POST", "/settings", host=host,
                        headers={"X-Lotto-Token": "tok"}, body={"autostart": True})
        need(st == 200, f"setup POST /settings: got {st}")
        need(os.path.exists(ap), "setup did not write the autostart file")
        before = open(ap, "rb").read()

        # PERCENT-ENCODED, not raw. Raw CRLF truncates the request line, the
        # handler sees "/a", and the case passes against a server with no
        # header hygiene at all — measured.
        poison = "/a%0d%0aX-Injected:+yes"
        # Every one names X-Injected, which the loop looks for; the last two are
        # answered with a page, not a 404.
        for method, path in [("GET", poison), ("GET", "/status%0d%0aX-Injected:+y"),
                             ("POST", poison), ("GET", "/?x=%0d%0aX-Injected:+y"),
                             ("GET", "/status?x=%0d%0aX-Injected:+y")]:
            st, hdrs, _ = req(port, method, path, host=host,
                               headers={"X-Lotto-Token": "tok"},
                               body={} if method == "POST" else None)
            names = {k.lower() for k in hdrs}
            need(
                "x-injected" not in names,
                f"{method} {path}: an X-Injected header appeared",
            )
            extra = names - EXPECTED_HEADERS - {"content-type", "allow"}
            need(not extra, f"{method} {path}: unexpected header(s) {sorted(extra)}")
            for k, v in hdrs.items():
                need(
                    poison not in v and "X-Injected" not in v,
                    f"{method} {path}: header {k} echoes the request path",
                )
        need(open(ap, "rb").read() == before, "the autostart file changed")

        # POST /accept with a poisoned string in its body. It names no current
        # win, so it is refused, nothing is written, and no header echoes it
        # (LOTTO-0104 INV-118): the route writes only values copied from the model.
        key = dict(accept_key(fixture_model()["wins"][0]), ref=poison)
        st, hdrs, _ = req(port, "POST", "/accept", host=host,
                          headers={"X-Lotto-Token": "tok"},
                          body={"win": key, "accepted": True})
        need(st == 409, f"POST /accept naming no win: expected 409, got {st}")
        names = {k.lower() for k in hdrs}
        need(not names - EXPECTED_HEADERS - {"content-type"},
             f"POST /accept: unexpected header(s) {sorted(names - EXPECTED_HEADERS)}")
        need(all(poison not in v and "X-Injected" not in v for v in hdrs.values()),
             "POST /accept: a header echoes the posted string")
        need(not os.path.exists(serve.ACCEPTED), "POST /accept wrote a posted string")

        # Assert the CONTENT outright, not merely that it did not change:
        # byte-equality passes a file that has been wrong since it was written,
        # which is exactly the __file__ trap. The Exec line must name tray.py.
        text = before.decode()
        need("/tray.py" in text, "the .desktop Exec does not name tray.py")
        need("serve.py" not in text, "the .desktop Exec names serve.py")
        need(sys.executable in text, "the .desktop Exec does not use sys.executable")
        for line in ("[Desktop Entry]", "Type=Application", "Name=Lotto Tracker",
                     "Terminal=false", "Categories=Utility;",
                     "X-GNOME-Autostart-enabled=true"):
            need(line in text, f"the .desktop file is missing {line!r}")

        # Body validation is what keeps "only two validated booleans are ever
        # written" true.
        for bad in ({"autostart": "yes"}, {"nonsense": True}, [1, 2, 3]):
            st, _, _ = req(port, "POST", "/settings", host=host,
                            headers={"X-Lotto-Token": "tok"}, body=bad)
            need(st == 400, f"body {bad!r}: expected 400, got {st}")
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        conn.request("POST", "/settings", body=b"{}",
                     headers={"Host": host, "X-Lotto-Token": "tok",
                              "Content-Length": str(serve.MAX_BODY + 1)})
        need(conn.getresponse().status == 413, "an over-long body was not 413")
        conn.close()
        st, _, _ = req(port, "POST", "/settings", host=host,
                        headers={"X-Lotto-Token": "tok"}, body={})
        need(st == 200, "an empty object should be a valid no-op")
    finally:
        srv.shutdown()
        shutil.rmtree(home, ignore_errors=True)


def uncheckable_not_a_loss():
    """INV-15 — an entry nothing can score never renders as a loss."""
    temp_home()
    forbidden = {"", "-", "–", "—", "0", "0.00", "R0.00",
                 "R0", "0,00", "R 0.00", "n/a", "N/A"}
    partly_reason = "no results source carries this pool"
    wholly_reason = "predates all draw data for this pool (earliest 1 Jan 2022)"
    model = fixture_model(
        entries=[
            # partly uncheckable: one pool scorable, one not
            {"ref": SENTINEL, "game": "daily", "plus_flag": 0, "pool_id": 100,
             "cost_cents": 300, "scorable": True, "reason": None,
             "won_cents": 0, "draws_covered": 3, "draws_remaining": 0},
            {"ref": SENTINEL, "game": "daily", "plus_flag": 1, "pool_id": 101,
             "cost_cents": 300, "scorable": False, "reason": partly_reason,
             "won_cents": None, "draws_covered": None, "draws_remaining": None},
            # WHOLLY uncheckable — 426 real tickets are this shape against 11
            # partly, and a renderer iterating tickets that scored at least once
            # drops them all while passing on the pair above.
            {"ref": SENTINEL, "game": "lotto", "plus_flag": 0, "pool_id": 100,
             "cost_cents": 500, "scorable": False, "reason": wholly_reason,
             "won_cents": None, "draws_covered": None, "draws_remaining": None},
        ],
        uncheckable={"entries": 3, "uncheckable": 2, "too_old": 1, "no_pool": 1,
                     "wholly": 1, "partly": 1},
        wins=[],
    )
    html = render_pure(model)
    import re

    # Unscorable entries deliberately render in BOTH the outstanding section and
    # the entries table (§4.5), so scope the per-cell assertions to the entries
    # table; the presence assertions below cover the other section separately.
    table = re.search(r'<table id="entries">.*?</table>', html, re.S)
    if table is None:
        raise Fail("the entries table is missing entirely")
    rows = [r for r in re.findall(r"<tr[^>]*>(.*?)</tr>", table.group(0), re.S)
            if "<td" in r]
    need(len(rows) == 3, f"expected 3 entry rows, found {len(rows)}")

    for reason in (partly_reason, wholly_reason):
        need(reason in html, f"the reason {reason!r} is not rendered")

    def cell_text(c):
        """Tags stripped, entities DECODED, whitespace collapsed.

        Decoding matters: a renderer emitting `&mdash;` produces a dash on
        screen, and comparing the raw markup against "—" would never match it —
        the case would go green against exactly the rendering it forbids.
        """
        import html as _h

        return " ".join(_h.unescape(re.sub(r"<[^>]+>", "", c)).split())

    unscorable_rows = [r for r in rows if wholly_reason in r or partly_reason in r]
    need(
        len(unscorable_rows) == 2,
        f"expected both unscorable entries in the entries table, found "
        f"{len(unscorable_rows)} — a renderer that iterates only tickets which "
        f"scored at least once drops the wholly uncheckable ones",
    )
    for r in unscorable_rows:
        cells = [cell_text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r, re.S)]
        need(len(cells) == 7, f"an entry row has {len(cells)} cells, expected 7")
        _ref, _bought, _pool, _cost, covered, won, reason = cells
        # The empty string is IN the forbidden set: a blank cell in a money
        # column reads as nil, which is the failure this project exists to stop.
        need(
            won not in forbidden,
            f"the amount cell of an unscorable entry rendered {won!r}, which is "
            f"one of the forbidden strings {sorted(forbidden)}",
        )
        need(
            covered not in forbidden,
            f"the draws-checked cell of an unscorable entry rendered {covered!r}",
        )
        need("not checkable" in won.lower(), f"the amount cell reads {won!r}")
        need(reason, "an unscorable row rendered no reason at all")

    # The scorable half of the partly-uncheckable ticket must render too, or the
    # invariant's second clause has no assertion at all.
    scorable_rows = [r for r in rows if '</span>Daily Lotto</td>' in r]
    need(scorable_rows, "the scorable pool of the partly uncheckable ticket is missing")
    need("R0.00" in scorable_rows[0], "a scored-but-lost entry should show R0.00")


def counts_read_as_english():
    """LOTTO-0007 (w): one entry is "1 entry", and money headings sit over money.

    Presentation only - no figure was ever wrong - but the primary user is
    partially sighted and scans labels, so "1 are" and a heading over the
    wrong column both cost more here than usual.
    """
    temp_home()
    reason = "no results source carries this pool"
    one = {"ref": SENTINEL, "game": "daily", "plus_flag": 1, "pool_id": 101,
           "cost_cents": 300, "scorable": False, "reason": reason,
           "won_cents": None, "draws_covered": None, "draws_remaining": None}
    for n, want in (
        (1, ("1 of 1 entry cannot", "1 is in a pool", "1 ticket wholly",
             "Not checkable (1 entry)")),
        (2, ("2 of 2 entries cannot", "2 are in a pool", "2 tickets wholly",
             "Not checkable (2 entries)")),
    ):
        html = render_pure(fixture_model(
            entries=[one] * n, wins=[],
            uncheckable={"entries": n, "uncheckable": n, "too_old": 0,
                         "no_pool": n, "wholly": n, "partly": 0},
        ))
        for phrase in want:
            need(phrase in html, f"with {n} unscorable, {phrase!r} is missing")
    table = re.search(r'<table id="periods">.*?</thead>', html, re.S)
    if table is None:
        raise Fail("the periods table is missing")
    for head in ("Spent", "Won"):
        need(f'<th class="money">{head}</th>' in table.group(0),
             f"the {head} heading is not right-aligned over its figures")


def empty_wins_name_a_real_banner():
    """LOTTO-0007 (z): Not yet paid points at the banner only when one is drawn."""
    temp_home()
    counts = {"entries": 3, "uncheckable": 0, "too_old": 0, "no_pool": 0,
              "wholly": 0, "partly": 0}
    clean = render_pure(fixture_model(wins=[], uncheckable=counts))
    need("cannot be checked." not in clean, "a banner is drawn with nothing uncheckable")
    need("see the banner above" not in clean,
         "Not yet paid points at a banner that is not on the page")
    some = render_pure(fixture_model(
        wins=[], uncheckable=dict(counts, uncheckable=1, no_pool=1, partly=1)))
    need("cannot be checked." in some, "the uncheckable banner is missing")
    need("see the banner above" in fold_of(some, "wins"),
         "Not yet paid does not point at the banner that explains it")


def deadline_only_when_unpaid():
    """LOTTO-0002 INV-70: a deadline only on an unexpired win the bank has not
    paid, and every win shown names its payment state in words (LOTTO-0011).

    Five wins differing only in payment and expiry. Each carries its own
    expiry date, which is what places it in section 1's rows.
    """
    base = fixture_model()["wins"][0]

    def win(payment, expires, expired=False, **extra):
        return dict(base, payment=payment, expires=expires, expired=expired,
                    expires_in_days=-1 if expired else 200, **extra)

    wins = [
        win("paid", "2027-01-01"),
        win("partly paid", "2027-02-01", ref_paid_cents=3000, ref_computed_cents=5000),
        win("unpaid", "2027-03-01"),
        win("unknown", "2027-04-01"),
        win("unpaid", "2026-01-01", expired=True),
    ]
    html = render_pure(fixture_model(wins=wins))
    sec = re.search(r"<h2>Not yet paid</h2>.*?</details>", html, re.S)
    if sec is None:
        raise Fail("section 1 is not headed 'Not yet paid'")
    rows = re.findall(r"<tr class=.*?</tr>", sec.group(0), re.S)

    def row(date):
        hits = [r for r in rows if date in r]
        return hits[0] if hits else None

    for date, label in (
        ("2027-02-01", "partly paid — the bank paid R30.00 of R50.00 on this ticket"),
        ("2027-03-01", "unpaid"),
        ("2027-04-01", "payment unknown"),
    ):
        r = row(date)
        need(r is not None, f"the win expiring {date} is missing from section 1")
        words = " ".join(re.sub(r"<[^>]+>", "", r or "").split())
        need(label in words, f"the win expiring {date} lacks its label {label!r}")
    need(row("2027-01-01") is None, "a paid win is listed with a deadline")
    need(row("2026-01-01") is None, "an expired win is listed")
    need("Claimable" not in html, "the retired 'Claimable' wording is still on the page")

    only_paid = render_pure(fixture_model(wins=[win("paid", "2027-01-01")]))
    need("No unexpired win is waiting on the bank" in only_paid,
         "a model whose only win is paid does not render the empty state")


def unscored_month_not_zero():
    """LOTTO-0036 INV-71, the page half: the unscored current month is offered,
    and its row carries no money.

    A figure in that row would read as "checked, won nothing" for a month
    nobody checked - the cardinal rule. The builder half (mark_current()) is
    tools/verify_periods.py::current_period_marked.
    """
    cur = {"key": "2026-08", "label": "August 2026 so far"}
    periods = dict(fixture_model()["periods"], current_month=cur)
    html = render_pure(fixture_model(periods=periods))
    need('<option value="2026-08">August 2026 so far</option>' in html,
         "the current month is not offered")
    months = re.search(r'<optgroup label="Months">(.*?)</optgroup>', html, re.S)
    need(months and months.group(1).startswith('<option value="2026-08">'),
         "the current month is not first among the months")
    row = re.search(r'<tr data-period="2026-08"[^>]*>.*?</tr>', html, re.S)
    need(row is not None, "the current month has no row")
    text = row.group(0) if row else ""
    need("August 2026" in text, "the row does not name the month")
    need(not re.search(r"R\d", text),
         f"the unscored month's row carries a money figure: {text!r}")
    # §4.7: with no bucket at all, the no-period notice stands alone.
    empty = render_pure(fixture_model(periods={"buckets": [], "no_result_cents": 0,
                                               "current_month": cur}))
    need('data-period="2026-08"' not in empty and 'value="2026-08"' not in empty,
         "current_month shown beside the no-period notice")


def render_pure(model, token="tok"):
    """Render with all_draws replaced by a double that RAISES.

    That is what makes "page.py performs no I/O" a real assertion: with no
    archive_results.json, history.all_draws() falls straight through to a live
    API call which SUCCEEDS on a connected machine, so a renderer calling it
    would otherwise pass unnoticed.
    """
    import history

    real = history.all_draws

    def explode(*a, **k):
        raise AssertionError("page.py called all_draws() — it must perform no I/O")

    history.all_draws = explode
    try:
        return page.render(model, token)
    finally:
        history.all_draws = real


def spend_over_checkable():
    """INV-16, the RENDERING half only - and the distinction is the point.

    What this holds: _spend_section puts the compared figure in the compared
    row and the lifetime figure in the lifetime row, and does not swap them.

    What it does NOT hold, despite the invariant's name: that `compared_cents`
    is the apportioned cost of the checkable entries of RESOLVED tickets. That
    derivation lives in serve.py::build_model(), which this file invokes only
    over a dump with no ticket - `expected_cmp` below is accumulated BY THIS CASE and
    then written into the model it renders, so the final check compares the
    case's arithmetic against the case's own fixture. The `spend_is_lifetime`
    break confirms it by mutating the FIXTURE, not any production code: no
    change to build_model() can turn this case red.

    Closing that gap needs the treatment period_buckets() already got - a pure
    function taking its data as arguments, asserted the way
    tools/verify_periods.py asserts INV-57..60. Until then this docstring
    claims only what it can.
    """
    temp_home()
    import tickets as tk

    # Four tickets: fully checkable, partly, wholly unscorable, and one whose
    # price resolves to no tier. Without the fourth the "of resolved tickets"
    # clause cannot fail, and the real dump supplies no case (0 unresolved).
    inc = {pf: i for pf, _c, i in tk.TIER_PRICES[("lotto", "ithuba")]}
    entries, spend_life, expected_cmp = [], 0, 0
    spec = [
        ("full", True, [(0, True), (1, True)]),
        ("partly", True, [(0, True), (1, False)]),
        ("wholly", True, [(0, False)]),
        ("unresolved", False, [(0, True)]),
    ]
    for ref, resolved, pools in spec:
        for pf, ok in pools:
            cost = inc[pf] * 1 * 1  # one board, one draw
            spend_life += cost
            if ok and resolved:
                expected_cmp += cost      # recomputed from TIER_PRICES directly
            entries.append({
                "ref": SENTINEL, "game": "lotto", "plus_flag": pf, "pool_id": 100 + pf,
                "cost_cents": cost, "scorable": ok,
                "reason": None if ok else "predates all draw data for this pool",
                "won_cents": 0 if ok else None,
                "draws_covered": 1 if ok else None,
                "draws_remaining": 0 if ok else None,
            })
    unresolved_cents = 999
    model = fixture_model(
        entries=entries, wins=[],
        spend={"compared_cents": expected_cmp, "lifetime_cents": spend_life,
               "unresolved_cents": unresolved_cents, "unresolved_tickets": 1},
        won={"compared_cents": 0, "lifetime_cents": 0},
        uncheckable={"entries": len(entries), "uncheckable": 2, "too_old": 2,
                     "no_pool": 0, "wholly": 1, "partly": 1},
    )
    if broken("spend_is_lifetime"):
        model["spend"]["compared_cents"] = spend_life

    html = render_pure(model)
    want = f"R{expected_cmp / 100:,.2f}"
    life = f"R{spend_life / 100:,.2f}"
    need(want in html, f"the compared spend {want} is not on the page")
    need(life in html, f"the lifetime spend {life} is not on the page")
    need(
        expected_cmp < spend_life,
        "the fixture is degenerate: compared and lifetime spend are equal",
    )
    need(
        f"R{unresolved_cents / 100:,.2f}" in html,
        "the unresolved ticket has no separate labelled line",
    )
    # And the rendered compared figure must EQUAL the independent recomputation.
    import re

    row = re.search(r"Spent on entries that could be scored.*?>([R0-9,.]+)<", html, re.S)
    if row is None:
        raise Fail("could not find the compared-spend figure on the page")
    need(
        row.group(1) == want,
        f"compared spend is {row.group(1)}, recomputed {want} from TIER_PRICES",
    )


def refresh_refetches():
    """INV-17 — a refresh empties every memo BEFORE rebuilding, and again
    after it (LOTTO-0133), so none is held between builds."""
    temp_home()
    import check
    import history
    import results

    for memo in build_memos().values():
        memo["sentinel"] = ["stale"]

    real_clear = serve._clear_memos
    if broken("feed_kept"):
        # RED-TEST: one memo forgotten. A stale feed redraws old draws as new.
        def keeps_feed():
            feed = dict(history._feed)
            real_clear()
            history._feed.update(feed)
        serve._clear_memos = keeps_feed
    elif broken("memos_held_after"):
        # RED-TEST: cleared before the build only, so its memos stay in memory.
        cleared = [0]

        def before_only():
            cleared[0] += 1
            if cleared[0] == 1:
                real_clear()
        serve._clear_memos = before_only

    state = serve.State()
    stub = Stub(fills=True)
    if broken("clear_after_build"):
        # RED-TEST: clear AFTER building. "Empty afterwards" is satisfied
        # perfectly while the build reads the previous run's division tables.
        def late(state_, fn):
            if not state_.begin():
                return False

            def work():
                try:
                    state_.finish(fn())
                finally:
                    history._cache.clear()
                    results._divisions_cache.clear()
                    check._paying.clear()

            import threading

            threading.Thread(target=work, daemon=True).start()
            return True

        need(late(state, stub), "refresh was declined")
    else:
        need(serve.refresh(state, stub), "refresh was declined")
    try:
        need(state.wait_idle(5), "the build did not finish within 5s")
    finally:
        serve._clear_memos = real_clear

    need(stub.calls == 1, f"the builder ran {stub.calls} times, expected 1")
    need(
        stub.memos_empty_at_call is True,
        "the memos were NOT empty when the builder was called — a build that "
        "clears afterwards prices new draws from the previous run's tables",
    )
    held = [name for name, memo in build_memos().items() if memo]
    need(not held, f"held after the build: {', '.join(held)}")


def failed_refresh_keeps_model():
    """INV-18 — a failed refresh keeps the previous model and says so."""
    temp_home()
    good = Stub()
    srv, state, port, _t = serve_on(good)
    host = f"127.0.0.1:{port}"
    try:
        # make_server does not build; main() does. Establish a good model first,
        # or "the previous model survived" has no previous model to be about.
        need(serve.refresh(state, good), "the opening refresh was declined")
        need(state.wait_idle(5), "the opening build did not finish")
        _st, _h, before = req(port, "GET", "/", host=host)
        built_before = json.loads(req(port, "GET", "/status", host=host)[2])["built"]
        need(built_before, "no successful build was recorded")

        bad = Stub(raises=True)
        real_fail = serve.State.fail
        if broken("clear_model_on_failure"):

            def wipe(self, exc, pools=()):
                self.model = None          # RED-TEST: lose the previous model
                real_fail(self, exc, pools)

            serve.State.fail = wipe
        try:
            need(serve.refresh(state, bad), "the refresh was declined")
            need(state.wait_idle(5), "the failed build did not finish")
            _st, _h, after = req(port, "GET", "/", host=host)
            status = json.loads(req(port, "GET", "/status", host=host)[2])
            need(status["stale"] is True, "GET /status does not report stale")
            need(
                status["built"] == built_before,
                "built moved on a FAILED refresh",
            )
            need(
                SENTINEL.encode() in after,
                "the previous model's wins are gone after a failed refresh",
            )
            need(b"R50.00" in after, "the previous model's amounts are gone")
            # The page's script holds "earlier fetch" too, so read the body
            # without it, or the notice could be missing and this still pass.
            shown = re.sub(rb"<script>.*?</script>", b"", after, flags=re.S)
            need(b"earlier fetch" in shown, "the page does not say the figures are stale")
            need(b"no ticket could be checked" not in shown,
                 "the page says nothing was checked over figures that were")
            del before
        finally:
            if broken("clear_model_on_failure"):
                serve.State.fail = real_fail
    finally:
        srv.shutdown()


def serve_is_headless():
    """INV-19 — importing serve or supervise pulls in no Qt, blocks, or spawns."""
    root = ROOT
    # RED-TEST: a shared helper grows a Qt import. Copy the tree and add one.
    # Two breaks, one per binding, because the predicate has to see both and a
    # PySide-shaped one cannot prove it does: PySide6 is what §3 pins, PyQt is
    # what a habit reaches for, and PyQt6 is importable on this machine
    # (LOTTO-0017). Only one break is ever applied at a time.
    if broken("qt_import") or broken("pyqt_import"):
        binding = "PySide6.QtCore" if broken("qt_import") else "PyQt6.QtCore"
        root = tempfile.mkdtemp(prefix="lotto-qt-")
        # Every module, not a list: with one missing, `import serve` in the
        # copied tree fails before the Qt check below runs, and the break
        # proves nothing. BREAK_SAYS holds these two breaks to that check.
        for f in os.listdir(ROOT):
            if f.endswith(".py"):
                shutil.copy(os.path.join(ROOT, f), root)
        with open(os.path.join(root, "serve.py"), "a") as fh:
            fh.write(f"\nimport {binding}  # noqa: F401\n")

    probe = (
        "import sys, os, json, re, glob\n"
        "import {mod}\n"
        # Three arms, one per binding this could arrive as. The PyQt arm is
        # LOTTO-0017: without it a `PyQt6.QtCore` import passes a check whose
        # invariant reads "no Qt" - the name holds no 'PySide' and its
        # top-level package is 'PyQt6', not 'Qt'. Matched on the top-level
        # package so a submodule (PyQt6.QtWidgets) counts and an unrelated
        # package merely containing the letters does not.
        "qt = [m for m in sys.modules if 'PySide' in m "
        "or re.fullmatch(r'Qt|PyQt\\d*', m.split('.')[0])]\n"
        # NOT `except OSError: pass`. This glob is the ONLY source of the data
        # the "spawns nothing" clause is asserted from, so swallowing to an
        # empty list made that clause pass having measured NOTHING - and a
        # kernel built without CONFIG_PROC_CHILDREN, or an unreadable /proc,
        # is indistinguishable from a real pass. `kids` comes back null when it
        # could not be observed, and the parent fails on that.
        "kids, seen = [], glob.glob('/proc/self/task/*/children')\n"
        "try:\n"
        "    for p in seen:\n"
        "        kids += open(p).read().split()\n"
        "    if not seen:\n"
        "        kids = None\n"
        "except OSError:\n"
        "    kids = None\n"
        "print(json.dumps({{'qt': qt, 'children': kids}}))\n"
    )
    for mod in ("serve", "supervise"):
        try:
            out = subprocess.run(
                [sys.executable, "-c", probe.format(mod=mod)],
                cwd=root, capture_output=True, text=True, timeout=30,
            )
        except subprocess.TimeoutExpired:
            raise Fail(f"importing {mod} blocked — it must start no server")
        need(out.returncode == 0, f"importing {mod} failed: {out.stderr.strip()[:300]}")
        data = json.loads(out.stdout.strip().splitlines()[-1])
        need(not data["qt"], f"importing {mod} pulled in Qt: {data['qt']}")
        need(data["children"] is not None,
             f"could not observe {mod}'s children: /proc/self/task/*/children "
             f"is absent or unreadable, so the 'spawns nothing' clause would "
             f"have passed having measured nothing")
        need(not data["children"], f"importing {mod} spawned {data['children']}")
    if root != ROOT:
        shutil.rmtree(root, ignore_errors=True)


def no_orphan_server():
    """INV-20 — a Supervisor that started a server and stopped it leaves no
    process holding the port."""
    temp_home()
    port = supervise.free_port()          # a concrete number, never LOTTO_PORT=0
    os.environ["LOTTO_NO_BUILD"] = "1"    # bind and serve, build nothing
    sup = supervise.Supervisor(port=port)
    if broken("terminate_only"):
        # RED-TEST: no kill(), no wait(), no poll() — nothing collects the
        # status, so the child is never reaped.
        def bare(self, timeout=5.0):
            self.token = None
            if self.child is not None and self.child.poll() is None:
                self.child.terminate()
                time.sleep(0.5)

        sup.stop = bare.__get__(sup, supervise.Supervisor)
    try:
        sup.start()
        # The readiness wait is what stops this being a tautology: a serve.py
        # that dies instantly on an import error satisfies both closing
        # assertions — it has certainly exited, and the port is certainly free.
        need(sup.is_ready(15), "the child never answered on its port")
        if sup.child is None:
            raise Fail("start() left no child to observe")
        pid = sup.child.pid
        sup.stop()

        # Order matters: os.kill(pid, 0) does NOT reap, while poll()/wait() do,
        # so checking exit through poll() first would make the returncode
        # assertion below always true.
        gone = False
        for _ in range(50):
            try:
                os.kill(pid, 0)
                time.sleep(0.1)
            except ProcessLookupError:
                gone = True
                break
            except PermissionError:
                gone = True
                break
        need(gone, f"pid {pid} is still in the process table after stop()")
        after = sup.child
        need(
            after is not None and after.returncode is not None,
            "the child's exit status was never collected — it was not reaped",
        )
        bound = False
        for _ in range(50):                # not TIME_WAIT: SO_REUSEADDR binds
                                           # over that (measured). This covers
                                           # the kernel's teardown window.
            s = socket.socket()
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                bound = True
                break
            except OSError:
                time.sleep(0.1)
            finally:
                s.close()
        need(bound, f"port {port} is still held after stop()")
    finally:
        os.environ.pop("LOTTO_NO_BUILD", None)
        if sup.child is not None and sup.child.poll() is None:
            sup.child.kill()
            sup.child.wait(timeout=5)



def first_failure_offers_refresh():
    """LOTTO-0002 §6 — a failed first build draws the Refresh its notice names."""
    temp_home()
    html = render_pure({"error": {"what": "unreachable", "pools": []},
                        "settings": {"autostart": False, "open_on_start": True}})
    shown = re.sub(r"<script>.*?</script>", "", html, flags=re.S)
    need("Results unavailable" in shown, "the first-failure notice is missing")
    need("Refresh results</strong> to try again" in shown,
         "the notice does not name the button to press")
    need('<button type="button" id="refresh">' in shown,
         "the notice says to press Refresh on a page with no Refresh button")


def empty_dump_names_why():
    """LOTTO-0002 §6 — a dump holding no ticket shows a notice naming why, alone.

    The one case here that calls build_model(): over an empty throwaway dump it
    returns before reading any result, so it needs no data and no network.
    """
    home = temp_home()
    dump = os.path.join(home, "lotto_sms_raw.txt")
    with open(dump, "w", encoding="utf-8"):
        pass
    real_dump = serve.DUMP
    serve.DUMP = dump
    try:
        model = serve.build_model()
    finally:
        serve.DUMP = real_dump
    need(model.get("no_tickets") is True, "an empty dump built a full model")
    html = render_pure(dict(model, built="2026-07-02T10:00:00"))
    body = re.sub(r"<script>.*?</script>", "", html, flags=re.S)
    need("No tickets found" in body, "no notice says the dump holds no ticket")
    need("not zero wins" in body, "the notice does not say this is not zero wins")
    for bad in ("<table ", "<table>", "R0.00", "No unexpired winning"):
        need(bad not in body, f"{bad!r} renders beneath the no-tickets notice")


def refresh_reports_the_build():
    """INV-23 - a refresh is reported as DONE only after its build finished,
    and a build that failed, is still running or was never started is never
    reported as a success."""
    temp_home()
    import threading

    # Two servers, because make_server() binds its builder at construction and
    # POST /refresh re-invokes that same callable: one cannot both block and
    # raise. The gate is an Event rather than a sleep so the case CONTROLS when
    # the build finishes - a machine under load cannot turn this into a flake.
    gate, building = threading.Event(), threading.Event()

    def gated():
        building.set()
        gate.wait(30)
        return fixture_model()

    srv, _state, port, _t = serve_on(gated)
    srv2, _state2, port2, _t2 = serve_on(Stub(raises=True))

    def driver(p):
        # start() is the only MINTER of the token, not the only writer: this
        # Supervisor talks to a server it did not spawn (LOTTO-0013 §4.1).
        sup = supervise.Supervisor(port=p)
        sup.token = "tok"
        return sup

    sup, bad_sup = driver(port), driver(port2)

    if broken("notify_on_202"):
        # RED-TEST: the shipped defect - treat the 202 as completion.
        def early(self, timeout=300.0, interval=2.0, wait_turn=False):
            self.post("/refresh", timeout=min(supervise.POST_TIMEOUT, timeout))
            return supervise.REFRESH_DONE

        supervise.Supervisor.refresh = early
    if broken("stale_is_success"):
        # RED-TEST: wait correctly, then ignore `stale`. A patient lie.
        real_refresh = supervise.Supervisor.refresh

        def blind(self, timeout=300.0, interval=2.0, wait_turn=False):
            out = real_refresh(self, timeout=timeout, interval=interval)
            return supervise.REFRESH_DONE if out == supervise.REFRESH_FAILED else out

        supervise.Supervisor.refresh = blind
    if broken("success_wording"):
        # RED-TEST: the timing half stays correct and the wording half lies.
        supervise.REFRESH_MESSAGE[supervise.REFRESH_RUNNING] = "Results refreshed."

    try:
        # 1. It must not have returned while the builder is still blocked. This
        #    is the assertion that separates REPORTED from FINISHED; a 202
        #    arrives in milliseconds.
        gate.clear()
        out = {}
        job = threading.Thread(
            target=lambda: out.update(r=sup.refresh(interval=0.2)), daemon=True
        )
        job.start()
        # Until the build runs, "still running" below would test nothing and the
        # second refresh would be the one accepted.
        need(building.wait(15), "the refresh never started a build")
        job.join(0.6)  # three poll intervals
        need(
            job.is_alive(),
            "refresh() returned while the build was still running - 202 means "
            "accepted, not finished",
        )

        # 5. A second refresh while that build is in flight: 409 -> BUSY, and
        #    returned at once rather than waiting on someone else's build.
        started = time.monotonic()
        busy = sup.refresh(interval=0.2)
        need(
            busy == supervise.REFRESH_BUSY,
            f"a refresh during a build reported {busy!r}, expected REFRESH_BUSY",
        )
        need(
            # 2s, not 0.2s. The failure this discriminates - a refresh that
            # POLLED instead of reporting at once - takes SECONDS, so the
            # margin is enormous either way; at 0.2s a loaded machine turns a
            # correct implementation red with a message naming a defect it
            # does not have.
            time.monotonic() - started < 2.0,
            "the 409 was polled on rather than reported at once",
        )

        # 2. Released, it reports DONE.
        gate.set()
        job.join(15)
        need(not job.is_alive(), "refresh() never returned after the build finished")
        need(
            out.get("r") == supervise.REFRESH_DONE,
            f"a finished build reported {out.get('r')!r}, expected REFRESH_DONE",
        )

        # 4. Still blocked when a short budget expires: RUNNING, and neither of
        #    the two verdicts nothing observed.
        gate.clear()
        running = sup.refresh(timeout=2.0, interval=0.2)  # the POST's budget too
        need(
            running == supervise.REFRESH_RUNNING,
            f"an unfinished build reported {running!r}, expected REFRESH_RUNNING",
        )
        gate.set()

        # 3. A build that raises reports FAILED. (That the previous model
        #    survives is INV-18's, and failed_refresh_keeps_model asserts it.)
        failed = bad_sup.refresh(interval=0.2)
        need(
            failed == supervise.REFRESH_FAILED,
            f"a failed build reported {failed!r}, expected REFRESH_FAILED",
        )

        # The wording half. No server needed, and checkable only because the
        # map lives in Qt-free supervise.py.
        outcomes = (
            supervise.REFRESH_DONE,
            supervise.REFRESH_FAILED,
            supervise.REFRESH_RUNNING,
            supervise.REFRESH_BUSY,
        )
        for outcome in outcomes:
            need(
                (supervise.REFRESH_MESSAGE.get(outcome) or "").strip(),
                f"outcome {outcome!r} has no sentence in REFRESH_MESSAGE",
            )
        for outcome in outcomes[1:]:
            said = supervise.REFRESH_MESSAGE[outcome].casefold()
            for word in ("refreshed", "updated", "up to date", "success"):
                need(
                    word not in said,
                    f"{outcome!r} reads as success: {word!r} in "
                    f"{supervise.REFRESH_MESSAGE[outcome]!r}",
                )
    finally:
        gate.set()  # or a server thread stays parked inside the builder
        srv.shutdown()
        srv2.shutdown()


def arrival_refresh_waits_its_turn():
    """INV-150 — a ticket that arrives while a build is running is in the model
    once the refresh it causes reports done."""
    temp_home()
    gate = threading.Event()
    reading = threading.Event()
    dump = ["old"]

    def build():
        read = list(dump)  # as build_model() does: read once, at the start
        reading.set()
        need(gate.wait(30), "the case never released the build")
        return fixture_model(wins=[], arrivals_read=read)

    if broken("arrival_not_retried"):
        # RED-TEST: the arrival's refresh gives up on the 409, like the menu's.
        real = supervise.Supervisor.refresh
        supervise.Supervisor.refresh = (
            lambda self, timeout=300.0, interval=2.0, wait_turn=False:
            real(self, timeout=timeout, interval=interval))

    srv, state, port, _t = serve_on(build)
    sup = supervise.Supervisor(port=port)
    sup.token = "tok"
    try:
        serve.refresh(state, build)  # stands for the opening build
        need(reading.wait(10), "the opening build never read the dump")
        dump.append("new")
        out = {}
        job = threading.Thread(target=lambda: out.update(
            r=sup.refresh(interval=0.05, wait_turn=True)), daemon=True)
        job.start()
        job.join(0.5)
        need(job.is_alive(), f"the refresh did not wait its turn: {out.get('r')!r}")
        gate.set()
        job.join(15)
        need(out.get("r") == supervise.REFRESH_DONE,
             f"the arrival's refresh reported {out.get('r')!r}")
        need(state.get()[0]["arrivals_read"] == ["old", "new"],
             "the refresh reported done and the page lacks the new ticket")

        # A build that outlasts the wait: declined, never reported as running
        # or done, and Arrivals keeps the refresh owed.
        gate.clear()
        serve.refresh(state, build)
        late = sup.refresh(timeout=0.3, interval=0.05, wait_turn=True)
        need(late == supervise.REFRESH_BUSY, f"an outlasted wait reported {late!r}")
    finally:
        gate.set()
        srv.shutdown()

    a = supervise.Arrivals(10)
    need(not a.grew(10) and not a.take_refresh(True, False), "no growth owed a refresh")
    need(a.grew(20) and a.take_refresh(True, False), "a grown dump owed no refresh")
    need(not a.take_refresh(True, False), "one arrival owed two refreshes")
    need(a.finished(supervise.REFRESH_BUSY) and not a.take_refresh(True, True)
         and a.take_refresh(True, False), "a declined refresh was not owed again")
    need(not a.finished(supervise.REFRESH_DONE), "a finished refresh was owed again")
    need(not a.grew(5) and not a.take_refresh(True, False), "a shrunk dump owed a refresh")
    a.grew(6)
    need(not a.take_refresh(False, False) and not a.take_refresh(True, False),
         "a stopped server still owed a refresh after its start built one")


def _raw_server(answers):
    """A loopback server sending each connection the next of `answers`, the last
    one repeatedly. Returns (socket to close, port, requests seen)."""
    srv = socket.create_server(("127.0.0.1", 0))
    seen = []

    def run():
        while True:
            try:
                conn, _addr = srv.accept()
            except OSError:
                return  # closed by the case
            with conn:
                conn.settimeout(5)
                try:
                    seen.append(conn.recv(65536))
                    conn.sendall(answers[min(len(seen), len(answers)) - 1])
                except OSError:
                    pass

    threading.Thread(target=run, daemon=True).start()
    return srv, srv.getsockname()[1], seen


def _raw_answer(body, length=None):
    return (f"HTTP/1.1 200 OK\r\nConnection: close\r\n"
            f"Content-Length: {len(body) if length is None else length}\r\n\r\n"
            f"{body}").encode()


def loopback_ignores_proxy():
    """INV-154 — a session's http_proxy never sees a request to our own server,
    nor its token."""
    temp_home()
    idle = json.dumps({"building": False, "stale": False, "found": None})
    proxy, proxy_port, leaked = _raw_server([_raw_answer(idle)])
    own, port, seen = _raw_server([_raw_answer(idle)])
    names = ("http_proxy", "HTTP_PROXY", "no_proxy", "NO_PROXY", "all_proxy", "ALL_PROXY")
    before = {n: os.environ.pop(n) for n in names if n in os.environ}
    os.environ["http_proxy"] = f"http://127.0.0.1:{proxy_port}"
    try:
        sup = supervise.Supervisor(port=port)
        sup.token = "tok"
        if broken("loopback_through_proxy"):
            sup._opener = urllib.request.build_opener()
        ready = sup.is_ready(timeout=5)
        outcome = sup.refresh(timeout=5, interval=0.05)
    finally:
        del os.environ["http_proxy"]
        os.environ.update(before)
        proxy.close()
        own.close()
    need(not leaked, f"{len(leaked)} requests went to the proxy")
    need(ready and outcome == supervise.REFRESH_DONE and len(seen) == 3,
         f"the server saw {len(seen)} requests, and refresh() gave {outcome!r}")


def broken_reply_is_not_the_end():
    """LOTTO-0013 §4.6 case 2 — a reply cut short, or one that is not HTTP, is
    waited past by is_ready() and refresh() alike."""
    temp_home()
    if broken("broken_reply_escapes"):
        supervise.NO_ANSWER = (urllib.error.URLError, OSError)
    idle = _raw_answer(json.dumps({"building": False, "stale": False, "found": None}))
    garbled = b"not http at all\r\n\r\n"
    # is_ready: garbled, answered. refresh: the POST, a short reply, the end.
    srv, port, _seen = _raw_server(
        [garbled, idle, idle, _raw_answer('{"build', length=500), idle])
    try:
        sup = supervise.Supervisor(port=port)
        sup.token = "tok"
        try:
            need(sup.is_ready(timeout=5), "a server that then answered read as not ready")
            outcome = sup.refresh(timeout=5, interval=0.05)
        except http.client.HTTPException as exc:
            raise Fail(f"one broken reply ended the wait: {exc!r}") from None
        need(outcome == supervise.REFRESH_DONE, f"refresh() gave {outcome!r}")
    finally:
        srv.close()


def only_our_child_is_ready():
    """INV-168 — with a child of our own, only an answer carrying this run's id
    is the child's. Another program on the port, or an older server, is not."""
    temp_home()
    from types import SimpleNamespace
    from typing import Any

    def answer(**extra):
        return _raw_answer(json.dumps({"building": False, "stale": False, **extra}))
    refused = b"HTTP/1.1 421 Misdirected\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"
    others = [answer(), answer(run="another-run"), answer(run=None), refused,
              _raw_answer("[]"), _raw_answer("a page")]

    def ready(answers, spawned=True, timeout=1.0):
        srv, port, seen = _raw_server(answers)
        sup = supervise.Supervisor(port=port)
        if spawned:
            loading: Any = SimpleNamespace(poll=lambda: None)  # alive, no answer yet
            sup.child = loading
            sup.run_id = "this-run"
        if broken("any_answer_is_ready"):
            sup.child = None
        try:
            return sup.is_ready(timeout=timeout), len(seen)
        finally:
            srv.close()

    for other in others:
        got, _n = ready([other], timeout=0.3)
        need(got is False, f"another program's answer read as our child: {other!r}")
    got, asked = ready([*others, answer(run="this-run")], timeout=5)
    need(got is True and asked == len(others) + 1,
         f"our child's own answer gave {got} after {asked} requests")
    # A server this Supervisor did not spawn has no id to match: any answer.
    for other in (answer(), refused):
        need(ready([other], spawned=False)[0] is True,
             "a server started by something else read as not ready")

    # What /status tells: the id where one was given, never the token.
    plain = {"building", "built", "stale", "requests", "found"}
    for kw, want in (({}, plain), ({"run_id": "this-run"}, plain | {"run"})):
        srv, _state, port, _t = serve_on(Stub(), token="the-write-token", **kw)
        try:
            _st, _h, body = req(port, "GET", "/status", host=f"127.0.0.1:{port}")
        finally:
            srv.shutdown()
            srv.server_close()
        got = json.loads(body)
        need(set(got) == want and got.get("run") == kw.get("run_id"),
             f"/status answers {sorted(got)} for a server given {kw}")
        need(b"the-write-token" not in body, "/status carries the token")


def bad_settings_fall_back():
    """LOTTO-0002 §4.7 — a value of the wrong kind in settings.json yields its
    default, and a relative $XDG_CONFIG_HOME is ignored."""
    temp_home()
    if broken("settings_value_unchecked"):
        # RED-TEST: the lookup alone, which a list or an object makes raise.
        real_read = supervise.read_settings

        def unchecked():
            with open(supervise.settings_path(), encoding="utf-8") as fh:
                hash(json.load(fh).get("wifi_refresh"))  # what the lookup does first
            return real_read()
        supervise.read_settings = unchecked
    if broken("relative_config_home"):
        supervise.config_home = lambda: (
            os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"))
    for bad in (["always"], {"always": 1}, 1, None, "sometimes"):
        supervise.paths.write_atomic(supervise.settings_path(), json.dumps(
            {"wifi_refresh": bad, "open_on_start": True}))
        try:
            got = supervise.read_settings()
        except TypeError as exc:
            raise Fail(f"wifi_refresh={bad!r} raised out of the reader: {exc}") from None
        need(got["wifi_refresh"] == supervise.WIFI_REFRESH_DEFAULT and got["open_on_start"],
             f"wifi_refresh={bad!r} read as {got}")
    os.environ["XDG_CONFIG_HOME"] = "relative"
    need(supervise.config_home() == os.path.expanduser("~/.config"),
         f"a relative $XDG_CONFIG_HOME was used: {supervise.config_home()!r}")


def nothing_in_the_url():
    """INV-21 — no ticket data in any URL, fragment or title; no-store on all."""
    temp_home()
    stub = Stub()
    srv, state, port, _t = serve_on(stub)
    host = f"127.0.0.1:{port}"
    try:
        need(serve.refresh(state, stub), "the opening refresh was declined")
        need(state.wait_idle(5), "the opening build did not finish")
        _s1, h1, plain = req(port, "GET", "/", host=host)
        _s2, h2, withq = req(port, "GET", "/?game=lotto&ref=" + SENTINEL, host=host)
        need(plain == withq, "GET / renders differently with a query string")
        j1 = json.loads(req(port, "GET", "/status", host=host)[2])
        j2 = json.loads(req(port, "GET", "/status?x=1", host=host)[2])
        need(set(j1) == set(j2), "GET /status key set differs with a query string")
        need(j1["stale"] == j2["stale"], "GET /status stale differs with a query")

        need(b"<title>Lotto Tracker</title>" in plain, "the title is not the constant")
        text = plain.decode()
        for forbidden in ("pushState", "replaceState", "location.hash",
                          "location.search", "location.href", "location.assign",
                          'href="?', "href='?", 'href="#', "<form"):
            need(
                forbidden not in text,
                f"the page contains {forbidden!r} — that puts ticket data in the URL",
            )
        for hdrs, where in ((h1, "GET /"), (h2, "GET /?…")):
            check_headers(hdrs, where)

        # The routing floor: both responses must name nothing from the request.
        st, hdrs, body = req(port, "GET", "/nope", host=host)
        need(st == 404, f"an unknown path returned {st}, expected 404")
        need(body == b"", "the 404 has a body")
        check_headers(hdrs, "404")
        st, hdrs, _ = req(port, "POST", "/", host=host,
                           headers={"X-Lotto-Token": "tok"}, body={})
        need(st == 405, f"POST / returned {st}, expected 405")
        need(hdrs.get("Allow") == "GET", f"405 Allow is {hdrs.get('Allow')!r}")
        check_headers(hdrs, "405")
    finally:
        srv.shutdown()


def _serve_child(env_extra, **kw):
    return subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "serve.py")],
        cwd=ROOT,
        env={**os.environ, "LOTTO_NO_BUILD": "1", **env_extra},
        **kw,
    )


def _child_on(env_extra, port, timeout=15.0):
    """True once a `python3 serve.py` spawned with these variables answers on
    `port`. The seam is the PROCESS, not resolve_port(): the question this half
    of INV-24 asks is what main() actually binds. LOTTO_NO_BUILD skips only
    the opening build; this stays off the network because it polls /status
    and never POSTs /refresh, which would start a real build."""
    child = _serve_child(env_extra)
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if child.poll() is not None:
                return False       # it exited; it is not serving anywhere
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/status", timeout=1)
                return True
            except urllib.error.HTTPError:
                return True        # any status is an answer; 421 is still a bind
            except (urllib.error.URLError, OSError):
                time.sleep(0.1)
        return False
    finally:
        child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)


def port_from_environment():
    """INV-24 — $PORT wins, $LOTTO_PORT is unchanged, and a value meant as a
    port that cannot be one exits instead of binding something else."""
    temp_home()
    real = serve.resolve_port
    if broken("port_silent_fallback"):
        # RED-TEST: the exact shape the invariant forbids — a bad value falls
        # back to 4322, which every caller reads as "it did what I asked".
        def lenient(env=None):
            try:
                return real(env)
            except SystemExit:
                return serve.DEFAULT_PORT

        serve.resolve_port = lenient
    if broken("lotto_port_wins"):
        # RED-TEST: precedence the other way round. Indistinguishable from
        # correct on every machine where only one of the two is ever set.
        def swapped(env=None):
            env = os.environ if env is None else env
            flip = dict(env)
            flip["PORT"] = env.get("LOTTO_PORT") or ""
            flip["LOTTO_PORT"] = env.get("PORT") or ""
            return real(flip)

        serve.resolve_port = swapped

    # Explicit dicts, never the ambient environment: a case that reads os.environ
    # passes or fails according to how the developer's shell happens to be set.
    try:
        for env, want, why in (
            ({}, serve.DEFAULT_PORT, "neither variable set"),
            ({"PORT": "", "LOTTO_PORT": ""}, serve.DEFAULT_PORT, "both empty"),
            ({"LOTTO_PORT": "5001"}, 5001, "LOTTO_PORT alone"),
            ({"PORT": "5999"}, 5999, "PORT alone"),
            ({"PORT": "5999", "LOTTO_PORT": "5001"}, 5999, "PORT must win"),
            ({"PORT": "", "LOTTO_PORT": "5001"}, 5001, "an empty PORT is no value"),
            # Resolution SHORT-CIRCUITS: nothing looked at the bad one, so it is
            # not an error. An implementation that validates both eagerly exits
            # here, and passes every other assertion in this case.
            ({"PORT": "5999", "LOTTO_PORT": "abc"}, 5999, "a bad LOTTO_PORT behind a valid PORT"),
        ):
            got = serve.resolve_port(env)
            need(got == want, f"{why}: resolved to {got}, expected {want}")

        # Both variables, because the unhandled ValueError this replaces was in
        # the LOTTO_PORT path and fixing only the new one leaves it there.
        for name, value in (
            ("PORT", "abc"), ("PORT", "80"), ("PORT", "0"), ("PORT", "65536"),
            ("PORT", "-1"), ("PORT", "4322.0"),
            ("LOTTO_PORT", "abc"), ("LOTTO_PORT", "80"),
        ):
            try:
                got = serve.resolve_port({name: value})
            except SystemExit as exc:
                # The JOINED form, not the bare value: the message also carries
                # the bounds, so `"0" in msg` is satisfied by the 0 in "1024"
                # and asserts nothing for the value most likely to be mishandled.
                # Either spelling of the value - the non-numeric path reprs it,
                # which is what makes `PORT='59 99'` readable.
                joined = (f"{name}={value}", f"{name}={value!r}")
                need(
                    any(j in str(exc) for j in joined),
                    f"the message does not name {name}={value}: {exc}",
                )
            else:
                raise Fail(
                    f"{name}={value} resolved to {got} rather than exiting — "
                    "a caller that asked for a port it cannot have was told nothing"
                )
    finally:
        serve.resolve_port = real

    # The tray resolves the same two variables in the same order — one knob
    # across the project — and differs only in what a BAD value does: it falls
    # back with a message where serve.py exits (LOTTO-0013 §4.5). Both halves
    # are asserted, because the fallback is what makes the shared precedence
    # safe rather than a second silent substitution.
    saved = {k: os.environ.get(k) for k in ("PORT", "LOTTO_PORT")}
    real_pod = supervise._port_or_default
    if broken("supervisor_ignores_port"):
        # RED-TEST: the tray reads its own variable only — the shape before
        # LOTTO-0024, where a $PORT set for the whole project is silently
        # ignored on the one path a human starts by hand.
        def lotto_only(port):
            if port is None and not os.environ.get("LOTTO_PORT"):
                return supervise.DEFAULT_PORT, None
            return real_pod(port)

        supervise._port_or_default = lotto_only
    if broken("tray_silent_fallback"):
        # RED-TEST: it still falls back, and stops saying so. The fallback is
        # only defensible while the user is told — otherwise it is the silent
        # substitution serve.py exits to avoid, with no terminal to notice it in.
        def mute(port):
            return real_pod(port)[0], None

        supervise._port_or_default = mute
    try:
        for env, want, fallback, why in (
            ({}, supervise.DEFAULT_PORT, False, "neither set"),
            ({"LOTTO_PORT": "5001"}, 5001, False, "LOTTO_PORT alone"),
            ({"PORT": "5999"}, 5999, False, "PORT alone"),
            ({"PORT": "5999", "LOTTO_PORT": "5001"}, 5999, False, "PORT must win"),
            ({"PORT": "", "LOTTO_PORT": "5001"}, 5001, False, "an empty PORT is no value"),
            ({"PORT": "abc"}, supervise.DEFAULT_PORT, True, "a bad PORT falls back"),
            ({"PORT": "80"}, supervise.DEFAULT_PORT, True, "an out-of-range PORT"),
            ({"LOTTO_PORT": "abc"}, supervise.DEFAULT_PORT, True, "a bad LOTTO_PORT"),
        ):
            for key in ("PORT", "LOTTO_PORT"):
                os.environ.pop(key, None)
            os.environ.update(env)
            sup = supervise.Supervisor()
            need(sup.port == want, f"the tray, {why}: got {sup.port}, expected {want}")
            need(
                bool(sup.port_fallback) == fallback,
                f"the tray, {why}: port_fallback is {sup.port_fallback!r}",
            )
            if fallback:
                # Named, or the notification cannot say what was ignored - and a
                # fallback nobody can act on is the silent substitution again.
                name, value = next(iter(env.items()))
                said = sup.port_fallback or ""  # truthy: checked just above
                need(
                    f"{name}={value}" in said
                    or f"{name}={value!r}" in said,
                    f"the fallback message does not name {name}={value}: "
                    f"{sup.port_fallback}",
                )
    finally:
        supervise._port_or_default = real_pod
        for key, value in saved.items():
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value

    # End to end, three children: the resolved port is the port that gets bound;
    # a REJECTED value ends the process rather than binding something else; and a
    # supervised child lands on the port the tray is watching even when the
    # session exports a PORT of its own (LOTTO-0013 §4.5's 421).
    port = supervise.free_port()
    need(_child_on({"PORT": str(port)}, port), f"no server answered on PORT={port}")

    # Not redundant with the resolution half above: an implementation whose
    # main() caught the SystemExit and bound DEFAULT_PORT anyway passes every
    # assertion up there while doing exactly what port_silent_fallback does.
    idle = supervise.free_port()
    bad = _serve_child(
        {"PORT": "abc", "LOTTO_PORT": str(idle)},
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    # The valid LOTTO_PORT is the trap: a fallback would bind it happily. So
    # it is probed WHILE the child lives - a probe after exit sees only a port
    # nobody holds any more, and could fail only when something else took it
    # (LOTTO-0129). A child that binds and never exits is the timeout below.
    fell_back = False
    deadline = time.monotonic() + 30
    while bad.poll() is None and time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", idle), timeout=0.2).close()
            fell_back = True
            break
        except OSError:
            time.sleep(0.02)
    if fell_back:
        bad.kill()
    try:
        _out, err = bad.communicate(timeout=30)
    except subprocess.TimeoutExpired:
        bad.kill()
        bad.wait(timeout=5)
        raise Fail("a rejected PORT left a server running instead of exiting")
    need(not fell_back, f"a rejected PORT fell back and bound {idle}")
    need(bad.returncode != 0, f"a rejected PORT exited {bad.returncode}, expected non-zero")
    need("PORT='abc'" in err, f"the exit message does not name the value: {err.strip()[:200]}")

    decoy, wanted = supervise.free_port(), supervise.free_port()
    os.environ["PORT"] = str(decoy)
    sup = supervise.Supervisor(port=wanted)
    os.environ["LOTTO_NO_BUILD"] = "1"
    try:
        sup.start()
        need(
            sup.is_ready(15),
            f"the child ignored the supervisor's port {wanted}; an inherited "
            f"PORT={decoy} would 421 every request the tray makes",
        )
    finally:
        sup.stop()
        os.environ.pop("PORT", None)
        os.environ.pop("LOTTO_NO_BUILD", None)


# The probe runs in its own process because importing tray.py imports PySide6,
# and this file must stay importable by the four headless tools beside it.
# Qt is never CONSTRUCTED here: QApplication is replaced with something that
# raises, so reaching it at all is the failure.
TRAY_PROBE = r'''
import json, os, sys
sys.path.insert(0, {root!r})
import supervise, tray

calls = []


class FakeChild:
    def wait(self, timeout=None):
        calls.append("wait")
        return 0

    def poll(self):
        return None


class FakeSup:
    port_fallback = None
    url = "http://127.0.0.1:65000"

    def __init__(self, port=None):
        self.child = FakeChild()

    def start(self):
        calls.append("start")

    def is_ready(self, timeout=10.0):
        calls.append("is_ready")
        return True

    def stop(self, timeout=5.0):
        calls.append("stop")


def explode(*a, **k):
    raise RuntimeError("constructed a Qt object")


supervise.Supervisor = FakeSup
tray.QApplication = explode

brk = os.environ.get("LOTTO_BREAK") or ""
if brk == "tray_icon_when_managed":
    tray.managed = lambda: False
if brk == "headless_stops_server":
    inner = tray.run_headless

    def stopper(sup=None):
        sup = supervise.Supervisor() if sup is None else sup
        sup.stop()
        return inner(sup)

    tray.run_headless = stopper

out = {{"calls": calls, "error": None, "rc": None}}
try:
    out["rc"] = tray.main()
except BaseException as exc:
    out["error"] = "{{}}: {{}}".format(type(exc).__name__, exc)
out["calls"] = calls
print(json.dumps(out))
'''


def _tray_probe(env_extra):
    # A None value means UNSET, not empty: the absent case must be absent even
    # in a shell that exports LWSM_MANAGED itself.
    env = {**os.environ, **{k: v for k, v in env_extra.items() if v is not None}}
    for key, value in env_extra.items():
        if value is None:
            env.pop(key, None)
    env["PYTHONPATH"] = os.pathsep.join(
        p for p in (USER_SITE, env.get("PYTHONPATH")) if p
    )
    out = subprocess.run(
        [sys.executable, "-c", TRAY_PROBE.format(root=ROOT)],
        cwd=ROOT, capture_output=True, text=True, timeout=60, env=env,
    )
    need(out.returncode == 0, f"the tray probe died: {out.stderr.strip()[:400]}")
    return json.loads(out.stdout.strip().splitlines()[-1])


def tray_headless_when_managed():
    """INV-25 — LWSM_MANAGED=1 runs the tray with no icon and no path that can
    stop the server; every other value is the unchanged tray."""
    temp_home()
    run = _tray_probe({"LWSM_MANAGED": "1"})
    need(run["error"] is None, f"the managed run reached Qt: {run['error']}")
    need("start" in run["calls"], "the managed run never started the server")
    need("wait" in run["calls"], "the managed run did not wait on the child")
    need(
        "stop" not in run["calls"],
        "a headless path stopped a server the manager believes it owns",
    )
    need(run["rc"] == 0, f"the managed run returned {run['rc']}, expected the child's 0")

    # Absence is the unchanged path, and so is every value that is not "1" - a
    # presentation hint that anything truthy satisfies is one a stray
    # LWSM_MANAGED=0 turns on.
    for value in (None, "", "0", "true", "yes", "2"):
        other = _tray_probe({"LWSM_MANAGED": value})
        need(
            other["error"] is not None and "Qt" in other["error"],
            f"LWSM_MANAGED={value!r} did not take the tray path: {other}",
        )
        need(
            "start" not in other["calls"],
            f"LWSM_MANAGED={value!r} started a server on the headless path",
        )


# The real tray.main() with a real server child, on Qt's offscreen platform. The
# watcher is a stand-in because the real one talks to the phone and appends to
# the real dump. Offscreen reports no system tray, so that one answer is forced.
TRAY_SIGNAL_PROBE = r'''
import os, sys
sys.path.insert(0, {root!r})
import supervise, tray

report = open(os.environ["LOTTO_PROBE_PIDS"], "a", buffering=1)


def recording(cls, label):
    real = cls.start

    def start(self):
        real(self)
        if self.child is not None:  # a watcher that could not spawn has none
            report.write("{{}} {{}}\n".format(label, self.child.pid))

    cls.start = start


# LOTTO-0118: "startup_raise" makes the first sync() raise, as an unguarded
# table lookup once did; "no_watcher" names a watcher program that is not there.
mode = os.environ.get("LOTTO_PROBE_MODE", "")
recording(supervise.Supervisor, "server")
recording(supervise.SmsWatch, "watcher")
real_watch = supervise.SmsWatch
supervise.SmsWatch = lambda: real_watch(
    ["/nonexistent/lotto-watcher"] if mode == "no_watcher"
    else [sys.executable, "-c", "import time; time.sleep(120)"])
# None of the tray's checks may read real tickets or open a browser here.
if mode == "startup_raise":
    def explode(today):
        raise KeyError("a game one table does not carry")
    supervise.expiry_notices = explode
else:
    supervise.expiry_notices = lambda today: []
supervise.read_settings = lambda: {{"autostart": False, "open_on_start": False}}
tray.dump_size = lambda: 0
tray.QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: True)
# Nothing else may run Python on a timer, so only the signal's own wake can
# get it noticed (LOTTO-0134): the state poll waits past the case's deadline,
# and the watcher's early-death check answers at once.
tray.POLL_MS = 10 ** 7
real_watch.died_early = lambda self: False

if os.environ.get("LOTTO_BREAK") == "signal_orphans_children":
    tray.quit_on_signals = lambda app: None
if os.environ.get("LOTTO_BREAK") == "signal_not_woken":
    import signal
    signal.set_wakeup_fd = lambda fd: -1

raise SystemExit(tray.main())
'''


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def tray_signal_reaps_children():
    """INV-99 — a tray ended by a signal, not its menu, takes its server and SMS
    watcher with it (LOTTO-0089)."""
    home = temp_home()
    for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        pids_path = os.path.join(home, f"pids-{sig.name}")
        env = {
            **os.environ,
            "QT_QPA_PLATFORM": "offscreen",
            "LOTTO_NO_BUILD": "1",
            "LOTTO_PORT": str(supervise.free_port()),
            "LOTTO_PROBE_PIDS": pids_path,
            "PYTHONPATH": os.pathsep.join(
                p for p in (USER_SITE, os.environ.get("PYTHONPATH")) if p),
        }
        env.pop("PORT", None)
        env.pop("LWSM_MANAGED", None)
        # To DEVNULL: a surviving child holding a pipe would hang the read of it.
        tray_proc = subprocess.Popen(
            [sys.executable, "-c", TRAY_SIGNAL_PROBE.format(root=ROOT)],
            cwd=ROOT, env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        pids = {}
        try:
            deadline = time.monotonic() + 30
            while len(pids) < 2 and time.monotonic() < deadline:
                need(tray_proc.poll() is None,
                     f"the tray exited with {tray_proc.returncode} before its "
                     "children were up")
                if os.path.exists(pids_path):
                    with open(pids_path, encoding="utf-8") as fh:
                        pids = {k: int(v) for k, v in
                                (line.split() for line in fh if line.endswith("\n"))}
                time.sleep(0.05)
            need(len(pids) == 2, f"the children never started: {pids}")

            tray_proc.send_signal(sig)
            try:
                tray_proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                raise Fail(f"{sig.name} did not end the tray") from None
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and any(map(_pid_alive, pids.values())):
                time.sleep(0.05)
            left = [k for k, pid in pids.items() if _pid_alive(pid)]
            need(not left, f"{sig.name} to the tray left these running: {left}")
            need(tray_proc.returncode == 0,
                 f"{sig.name} ended the tray with {tray_proc.returncode}, not a clean quit")
        finally:
            if tray_proc.poll() is None:
                tray_proc.kill()
                tray_proc.wait()
            for pid in pids.values():
                if _pid_alive(pid):
                    os.kill(pid, signal.SIGKILL)


# The tray as main() builds it, on Qt's offscreen platform: does it carry an icon
# at the moment main() calls show()? Prints the answer as JSON.
TRAY_ICON_PROBE = r'''
import json, os, sys
sys.path.insert(0, {root!r})
from PySide6.QtWidgets import QApplication
import tray

app = QApplication([])
if os.environ.get("LOTTO_BREAK") == "tray_shown_blank":
    real_init = tray.LottoTray.__init__

    def blank_init(self, *a, **k):   # the constructor's own setIcon() undone
        real_init(self, *a, **k)
        self.setIcon(tray.QIcon())

    tray.LottoTray.__init__ = blank_init


class FakeSup:
    url = "http://127.0.0.1:65000"

    def is_running(self):
        return False


t = tray.LottoTray(FakeSup())
print(json.dumps({{"icon_null": t.icon().isNull()}}))
'''


def tray_has_icon_before_show():
    """LOTTO-0105 (b) — the tray carries an icon before main() shows it, not
    only after the status timer's first tick."""
    temp_home()
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "LOTTO_NO_BUILD": "1",
           "PYTHONPATH": os.pathsep.join(
               p for p in (USER_SITE, os.environ.get("PYTHONPATH")) if p)}
    out = subprocess.run(
        [sys.executable, "-c", TRAY_ICON_PROBE.format(root=ROOT)],
        cwd=ROOT, capture_output=True, text=True, timeout=60, env=env,
    )
    need(out.returncode == 0, f"the tray icon probe died: {out.stderr.strip()[:400]}")
    got = json.loads(out.stdout.strip().splitlines()[-1])
    need(not got["icon_null"], "the tray is shown with no icon until the timer ticks")


# ------------------------------------------- LOTTO-0118: the tray's lifecycle

def _probe_env(**extra):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "LOTTO_NO_BUILD": "1",
           "PYTHONPATH": os.pathsep.join(
               p for p in (USER_SITE, os.environ.get("PYTHONPATH")) if p),
           **extra}
    env.pop("PORT", None)
    env.pop("LWSM_MANAGED", None)
    return env


# A real LottoTray over a stand-in server, driven through the Start item and
# its worker thread; prints what the item looks like afterwards.
TRAY_TOGGLE_PROBE = r'''
import json, sys, time
sys.path.insert(0, {root!r})
from PySide6.QtWidgets import QApplication
import supervise, tray

app = QApplication([])
tray.dump_size = lambda: 0
supervise.expiry_notices = lambda today: []
supervise.sms_quiet_notices = lambda today: []


class FakeSup:
    url = "http://127.0.0.1:65000"
    found = None

    def __init__(self, fail):
        self.fail, self.on = fail, False

    def is_running(self):
        return self.on

    def start(self):
        if self.fail:
            raise OSError("no such program")
        self.on = True

    def is_ready(self, timeout=10.0):
        return self.on

    def stop(self, timeout=5.0, final=False):
        self.on = False


out = {{}}
for fail in (False, True):
    t = tray.LottoTray(FakeSup(fail))
    t.check_results_this_evening = lambda: None
    t.note = lambda *a, **k: None
    t.toggle()
    deadline = time.monotonic() + 10
    while t.busy and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    out["failed" if fail else "started"] = {{
        "busy": t.busy, "enabled": t.act_toggle.isEnabled(),
        "text": t.act_toggle.text()}}
print(json.dumps(out))
'''


def tray_toggle_stays_usable():
    """LOTTO-0118 — after Start from the menu, whether it worked or not, the
    Stop/Start item is enabled again and says what it will do."""
    temp_home()
    out = subprocess.run(
        [sys.executable, "-c", TRAY_TOGGLE_PROBE.format(root=ROOT)],
        cwd=ROOT, capture_output=True, text=True, timeout=60, env=_probe_env(),
    )
    need(out.returncode == 0, f"the toggle probe died: {out.stderr.strip()[:400]}")
    got = json.loads(out.stdout.strip().splitlines()[-1])
    for run, label in (("started", "Stop server"), ("failed", "Start server")):
        need(not got[run]["busy"], f"the {run} Start never finished")
        need(got[run]["enabled"], f"after a {run} Start the item stays greyed out")
        need(got[run]["text"] == label,
             f"after a {run} Start the item reads {got[run]['text']!r}, not {label!r}")


# A real LottoTray over a stand-in server whose first refresh is declined: a
# ticket arrives, and the state poll is stepped by hand.
TRAY_ARRIVAL_PROBE = r'''
import json, os, sys, time
sys.path.insert(0, {root!r})
from PySide6.QtWidgets import QApplication
import supervise, tray

app = QApplication([])
tray.POLL_MS = 10 ** 7
size = [100]
tray.dump_size = lambda: size[0]
expiry_checks, refreshes, said = [], [], []
supervise.expiry_notices = lambda today: expiry_checks.append(1) or []
supervise.sms_quiet_notices = lambda today: []
brk = os.environ.get("LOTTO_BREAK")
if brk == "arrival_forgotten":
    supervise.Arrivals.finished = lambda self, outcome: False
if brk == "arrival_skips_rebuy_check":
    real_check = tray.LottoTray.check_new_tickets

    def keeps_day(self):
        day = self.expiry_checked_on
        real_check(self)
        self.expiry_checked_on = day

    tray.LottoTray.check_new_tickets = keeps_day


class FakeSup:
    url = "http://127.0.0.1:65000"
    found = None

    def is_running(self):
        return True

    def refresh(self, wait_turn=False):
        refreshes.append(wait_turn)
        return supervise.REFRESH_BUSY if len(refreshes) == 1 else supervise.REFRESH_DONE


t = tray.LottoTray(FakeSup())
t.check_results_this_evening = lambda: None
t.note = lambda body, bad=False: said.append(body)


def step():
    t.sync()
    deadline = time.monotonic() + 10
    while t.busy and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)


step()
step()
before = len(expiry_checks)
size[0] = 200
for _ in range(3):
    step()
print(json.dumps({{"before": before, "after": len(expiry_checks),
                  "refreshes": refreshes, "said": said}}))
'''


def tray_scores_an_arrival():
    """INV-150, INV-151 — the tray keeps asking until an arrived ticket's
    refresh is accepted, and re-runs the day's re-buy check for it."""
    temp_home()
    out = subprocess.run(
        [sys.executable, "-c", TRAY_ARRIVAL_PROBE.format(root=ROOT)],
        cwd=ROOT, capture_output=True, text=True, timeout=60, env=_probe_env(),
    )
    need(out.returncode == 0, f"the arrival probe died: {out.stderr.strip()[:400]}")
    got = json.loads(out.stdout.strip().splitlines()[-1])
    need(got["before"] == 1, f"{got['before']} re-buy checks in a day with no arrival")
    need(got["after"] == 2, "the arrived ticket did not get a re-buy check that day")
    need(got["refreshes"] == [True, True],
         f"a declined arrival refresh was not asked for again: {got['refreshes']}")
    need(got["said"] == [supervise.new_ticket_notice(True, False),
                         supervise.refresh_message(supervise.REFRESH_DONE, None)],
         f"the tray said {got['said']}")


# A real LottoTray over stand-ins, taken through one failure of each kind.
# Prints the tooltip and every notice, each with its fault flag.
TRAY_FAULTS_PROBE = r'''
import json, os, sys, time
sys.path.insert(0, {root!r})
from PySide6.QtWidgets import QApplication
import supervise, tray

app = QApplication([])
tray.POLL_MS = 10 ** 7
tray.dump_size = lambda: 0
supervise.expiry_notices = lambda today: []
supervise.sms_quiet_notices = lambda today: []


def no_browser(url):
    raise RuntimeError("no display")


supervise.open_browser = no_browser
brk = os.environ.get("LOTTO_BREAK")
if brk == "tooltip_sticks":
    real_begin = tray.LottoTray._begin

    def keeps_shown(self, *a, **k):
        shown = self.shown_on
        real_begin(self, *a, **k)
        self.shown_on = shown

    tray.LottoTray._begin = keeps_shown
if brk == "refresh_failure_looks_fine":
    tray.LottoTray._say_refreshed = lambda self, ok, msg: self.note(
        supervise.refresh_message(msg, self.sup.found))
if brk == "browser_error_blames_server":
    tray.opened_in_browser = no_browser
if brk == "late_death_unsaid":
    tray.LottoTray.check_watcher = lambda self: None


class FakeSup:
    url = "http://127.0.0.1:65000"
    found = None

    def is_running(self):
        return True

    def is_ready(self, timeout=10.0):
        return True

    def refresh(self, wait_turn=False):
        return supervise.REFRESH_FAILED


def watcher():
    w = supervise.SmsWatch([sys.executable, "-c", "import time; time.sleep(60)"])
    w.start()
    return w


w = watcher()
t = tray.LottoTray(FakeSup(), w)
t.check_results_this_evening = lambda: None
said = []
t.note = lambda body, bad=False: said.append([body, bad])


def finish():
    deadline = time.monotonic() + 10
    while t.busy and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)


out = {{}}
try:
    t.sync()
    out["resting"] = t.toolTip()
    t.refresh()
    out["working"] = t.toolTip()
    finish()
    out["after"] = t.toolTip()
    out["refresh"], said[:] = list(said), []
    t.open_page()
    finish()
    out["browser"], said[:] = list(said), []
    w.child.kill()
    w.child.wait()
    t.sync()
    t.sync()
    out["died"], said[:] = list(said), []
    t.watch = w = watcher()
    w.stop()
    t.sync()
    out["stopped"] = list(said)
finally:
    w.stop()
print(json.dumps(out))
'''


def tray_says_what_failed():
    """INV-152, LOTTO-0013 §4.3 and §6 — the tooltip returns to rest after an
    action, a failure looks like one, and a watcher that dies late is said once."""
    temp_home()
    out = subprocess.run(
        [sys.executable, "-c", TRAY_FAULTS_PROBE.format(root=ROOT)],
        cwd=ROOT, capture_output=True, text=True, timeout=60, env=_probe_env(),
    )
    need(out.returncode == 0, f"the faults probe died: {out.stderr.strip()[:400]}")
    got = json.loads(out.stdout.strip().splitlines()[-1])
    need("refreshing" in got["working"], f"no in-flight tooltip: {got['working']!r}")
    need(got["after"] == got["resting"],
         f"after a refresh the tooltip still reads {got['after']!r}")
    need(got["refresh"] == [[supervise.REFRESH_MESSAGE[supervise.REFRESH_FAILED], True]],
         f"a failed refresh was not shown as a fault: {got['refresh']}")
    need(len(got["browser"]) == 1 and got["browser"][0][1]
         and "http://127.0.0.1:65000" in got["browser"][0][0]
         and "server" not in got["browser"][0][0],
         f"a browser that raised was reported as {got['browser']}")
    need(got["died"] == [[supervise.WATCHER_STOPPED_NOTICE, True]],
         f"a watcher that died later gave {got['died']}")
    need(got["stopped"] == [], f"a watcher that was stopped gave {got['stopped']}")


# Quit from the menu while an older-results download that lasts a minute runs.
TRAY_QUIT_PROBE = r'''
import os, sys, time
sys.path.insert(0, {root!r})
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import supervise, tray

app = QApplication([])
tray.POLL_MS = 10 ** 7
tray.dump_size = lambda: 0
supervise.fetch_older = lambda: time.sleep(60)
if os.environ.get("LOTTO_BREAK") == "quit_waits_for_fetch":
    real_async = tray.run_async
    tray.run_async = lambda fn, on_done, outlives_quit=False: real_async(fn, on_done)


class FakeSup:
    def stop(self, timeout=5.0, final=False):
        pass


t = tray.LottoTray(FakeSup())
t.fetch_older()
QTimer.singleShot(300, t.quit)
app.exec()
print("quit", flush=True)
raise SystemExit(0)
'''


def quit_does_not_wait_for_fetch():
    """INV-153 — quitting during Fetch older results ends the process inside
    the bound LOTTO-0013 §4.1 gives a quit."""
    temp_home()
    proc = subprocess.Popen(
        [sys.executable, "-c", TRAY_QUIT_PROBE.format(root=ROOT)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
        env=_probe_env(),
    )
    try:
        assert proc.stdout is not None
        need(proc.stdout.readline().strip() == "quit", "the event loop never ended")
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            raise Fail("the tray quit and its process stayed for the download") from None
        need(proc.returncode == 0, f"the quit exited {proc.returncode}")
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.communicate()


def _read_pids(path):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return {k: int(v) for k, v in
                (line.split() for line in fh if line.endswith("\n"))}


def _all_dead(pids, within=5.0):
    deadline = time.monotonic() + within
    while time.monotonic() < deadline and any(map(_pid_alive, pids.values())):
        time.sleep(0.05)
    return [k for k, pid in pids.items() if _pid_alive(pid)]


def tray_startup_failures_reap():
    """LOTTO-0118 — a tray that raises before its event loop runs takes its
    children with it, and a watcher that cannot spawn does not end the tray."""
    # The watcher alone first: a missing program is not an exception.
    w = supervise.SmsWatch(["/nonexistent/lotto-watcher"])
    try:
        w.start()
    except OSError as exc:
        raise Fail(f"SmsWatch.start() raised for a missing program: {exc}") from None
    need(w.died_early(timeout=0.1), "a watcher that never spawned did not read as died")

    home = temp_home()
    for mode in ("startup_raise", "no_watcher"):
        pids_path = os.path.join(home, f"pids-{mode}")
        proc = subprocess.Popen(
            [sys.executable, "-c", TRAY_SIGNAL_PROBE.format(root=ROOT)],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=_probe_env(LOTTO_PORT=str(supervise.free_port()),
                           LOTTO_PROBE_PIDS=pids_path, LOTTO_PROBE_MODE=mode),
        )
        pids = {}
        try:
            if mode == "startup_raise":
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    raise Fail("a tray whose first check raised never exited") from None
                pids = _read_pids(pids_path)
                need(len(pids) == 2, f"the children never started: {pids}")
                need(proc.returncode != 0, "a startup that raised exited 0")
                left = _all_dead(pids)
                need(not left, f"a startup that raised left these running: {left}")
            else:
                deadline = time.monotonic() + 30
                while "server" not in pids and time.monotonic() < deadline:
                    need(proc.poll() is None,
                         f"a missing watcher ended the tray ({proc.returncode})")
                    pids = _read_pids(pids_path)
                    time.sleep(0.05)
                need("server" in pids, "the server never started")
                time.sleep(4)  # past died_early()'s three seconds
                need(proc.poll() is None,
                     f"a missing watcher ended the tray ({proc.returncode})")
                proc.send_signal(signal.SIGTERM)
                proc.wait(timeout=20)
                left = _all_dead(pids)
                need(not left, f"SIGTERM left these running: {left}")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
            for pid in pids.values():
                if _pid_alive(pid):
                    os.kill(pid, signal.SIGKILL)


class _StuckChild:
    """A child that ignores SIGTERM and SIGKILL alike: wait() always times out."""
    pid = 0

    def __init__(self):
        self.killed = False

    def poll(self):
        return None

    def terminate(self):
        pass

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        raise subprocess.TimeoutExpired("stuck", timeout or 0.0)


def stop_never_raises_or_misses():
    """LOTTO-0118 — stop() returns even when the child outlives kill(), and a
    stop() that lands while start() is spawning still reaps what it spawned."""
    for owner in (supervise.Supervisor(port=supervise.free_port()),
                  supervise.SmsWatch(["true"])):
        child: Any = _StuckChild()
        owner.child = child
        try:
            owner.stop(timeout=0.01)
        except subprocess.TimeoutExpired:
            raise Fail(f"{type(owner).__name__}.stop() raised after kill()") from None
        need(child.killed, f"{type(owner).__name__}.stop() never sent kill()")

    real_popen, real_cmd = subprocess.Popen, supervise.child_command

    def slow_popen(*a, **k):
        time.sleep(0.5)  # the window a Quit can land in
        return real_popen(*a, **k)

    sleeper = [sys.executable, "-c", "import time; time.sleep(60)"]
    supervise.child_command = lambda name, *args: sleeper
    subprocess.Popen = slow_popen
    sup = supervise.Supervisor(port=supervise.free_port())
    try:
        worker = threading.Thread(target=sup.start)
        worker.start()
        time.sleep(0.1)
        sup.stop()  # the tray's Quit, while the worker is inside start()
        worker.join(10)
        c = sup.child
        alive = c is not None and c.poll() is None
        if c is not None and alive:
            c.kill()
            c.wait()
        need(not alive, "a stop() during start() left the new child running")

        # A Quit before the worker reached start(): nothing may spawn after it.
        late = supervise.Supervisor(port=supervise.free_port())
        late.stop(final=True)
        try:
            late.start()
        except RuntimeError:
            pass
        c = late.child
        spawned = c is not None
        if c is not None:
            c.kill()
            c.wait()
        need(not spawned, "start() after the final stop() spawned a child")
    finally:
        subprocess.Popen, supervise.child_command = real_popen, real_cmd


# main() on a desktop with no system tray: the probe refuses to spawn anything,
# so reaching a child at all is a failure too.
TRAY_NO_TRAY_PROBE = r'''
import sys
sys.path.insert(0, {root!r})
import supervise, tray

tray.QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)


def refuse(*a, **k):
    raise SystemExit(7)


supervise.Supervisor = refuse
supervise.SmsWatch = refuse
raise SystemExit(tray.main())
'''


def no_tray_ends_on_signal():
    """LOTTO-0118, LOTTO-0007 (y) — with no system tray, main() says so and
    exits non-zero, and SIGTERM ends it while the message is showing."""
    temp_home()
    proc = subprocess.Popen(
        [sys.executable, "-c", TRAY_NO_TRAY_PROBE.format(root=ROOT)],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        env=_probe_env(),
    )
    try:
        time.sleep(3)
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            raise Fail("SIGTERM did not end the no-tray message") from None
        need(proc.returncode == 1,
             f"no system tray ended with {proc.returncode}, not 1")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()


# ------------------------------------------------- LOTTO-0019: build reporting
#
# INV-27, INV-28, INV-29, INV-30. Two of these install a TRANSPORT seam beside
# the builder seam the other eleven cases use, which is a deliberate exception
# to §7's inherited constraints: an inert stub builder never enters
# results._post(), so requests_made would be 0 on every refresh and both of
# build_progress_is_visible's counter breaks would be unobservable. The
# no-network and no-real-data constraints are untouched — nothing here reaches
# the operator's API or reads the dump.

_OK_PAYLOAD = json.dumps({"code": 0, "data": {"list": []}}).encode()


def _stub_transport(fail_first=0):
    """Replace results' urlopen. Returns (restore, calls) — `calls` is a list
    appended to per ATTEMPT, so len(calls) is the true attempt count.

    PROCESS-GLOBAL and there is no narrower seam: results.py does
    `import urllib.request`, so this attribute IS the shared module's, _post()
    holds no opener object, and urllib.request.install_opener() is equally
    global. While installed it also intercepts supervise.Supervisor.status()
    and .post() — so every caller restores it in a `finally`. tools' req()
    uses http.client and is unaffected.
    """
    import io

    real = urllib.request.urlopen
    calls = []

    def stub(_req_or_url, *a, **k):
        calls.append(1)
        if len(calls) <= fail_first:
            raise urllib.error.URLError("SSL: UNEXPECTED_EOF_WHILE_READING")
        return io.BytesIO(_OK_PAYLOAD)

    urllib.request.urlopen = stub

    def restore():
        urllib.request.urlopen = real

    return restore, calls


def post_retries_transport_failure():
    """INV-27 — _post retries a transport failure, then re-raises the original.

    Two stub scripts in turn: raise twice then succeed, and raise on every
    attempt. An HTTPError is checked separately: it must cost exactly one.
    """
    import results

    real_backoff = results.BACKOFF
    real_attempts = results.ATTEMPTS
    real_retry_status = results.RETRY_STATUS
    real_http = urllib.error.HTTPError
    # Or the exhaustion path really sleeps 3 s, the way LOTTO-0013's INV-23
    # case budgets its own poll interval down.
    results.BACKOFF = 0.001
    if broken("no_retry"):
        # RED-TEST: the shipped behaviour before LOTTO-0012 — one attempt, and
        # the first URLError aborts the caller.
        results.ATTEMPTS = 1
    if broken("no_retry_busy"):
        # RED-TEST: the behaviour before LOTTO-0126 - no status is "busy".
        results.RETRY_STATUS = frozenset()
    if broken("retry_http_error"):
        # RED-TEST: shadow the class the ordering rule depends on, so the
        # `except HTTPError: raise` arm never fires and HTTPError — a URLError
        # subclass — falls into the retry arm below it.
        class _NeverMatches(Exception):
            pass

        urllib.error.HTTPError = _NeverMatches

    restore, calls = _stub_transport(fail_first=2)
    try:
        results.requests_made = 0
        got = results._post("/x", {})
        need(got == {"list": []}, f"payload not returned after retries: {got!r}")
        need(
            len(calls) == 3,
            f"took {len(calls)} attempts to survive 2 failures, expected 3",
        )
        need(
            results.requests_made == 3,
            f"counter says {results.requests_made} after 3 attempts (INV-28)",
        )
    finally:
        restore()

    # Script two: always raises. The ORIGINAL exception must escape, unwrapped.
    restore, calls = _stub_transport(fail_first=99)
    try:
        try:
            results._post("/x", {})
        except urllib.error.URLError as exc:
            need(
                "UNEXPECTED_EOF" in str(exc),
                f"exhaustion raised {exc!r}, not the original URLError",
            )
        else:
            raise Fail("an always-failing transport did not raise")
        need(
            len(calls) == real_attempts,
            f"exhaustion took {len(calls)} attempts, expected {real_attempts}",
        )
    finally:
        restore()

    import io

    # LOTTO-0126: a "busy" answer (429, 502, 503, 504) is retried like a
    # transport failure; once busy then fine must succeed on attempt two.
    real_urlopen = urllib.request.urlopen
    busy_calls = []

    def busy_then_ok(*a, **k):
        busy_calls.append(1)
        if len(busy_calls) == 1:
            raise real_http("http://x/", 503, "Service Unavailable",
                            http.client.HTTPMessage(), io.BytesIO(b""))
        return io.BytesIO(_OK_PAYLOAD)

    def always_busy(*a, **k):
        busy_calls.append(1)
        raise real_http("http://x/", 429, "Too Many Requests",
                        http.client.HTTPMessage(), io.BytesIO(b""))

    urllib.request.urlopen = busy_then_ok
    try:
        try:
            got = results._post("/x", {})
        except Exception as exc:
            raise Fail(f"a 503 then a 200 raised {exc!r} after "
                       f"{len(busy_calls)} attempt(s); a busy answer must be retried")
        need(got == {"list": []}, f"payload not returned after a 503: {got!r}")
        need(len(busy_calls) == 2,
             f"a 503 then a 200 took {len(busy_calls)} attempts, expected 2")
        busy_calls.clear()
        urllib.request.urlopen = always_busy
        try:
            results._post("/x", {})
        except real_http as exc:
            need(exc.code == 429, f"exhaustion raised {exc!r}, not the original 429")
        else:
            raise Fail("an always-busy server did not raise")
        need(len(busy_calls) == real_attempts,
             f"an always-busy server cost {len(busy_calls)} attempts, "
             f"expected {real_attempts}")
    finally:
        urllib.request.urlopen = real_urlopen

    # An HTTPError is an answer, not a transport failure: exactly one attempt.

    real_urlopen = urllib.request.urlopen
    http_calls = []

    def always_404(*a, **k):
        http_calls.append(1)
        raise real_http("http://x/", 404, "Not Found", http.client.HTTPMessage(),
                        io.BytesIO(b""))

    urllib.request.urlopen = always_404
    try:
        try:
            results._post("/x", {})
        except Exception:
            pass
        need(
            len(http_calls) == 1,
            f"a 404 cost {len(http_calls)} attempts, expected 1 — an HTTPError "
            "is an answer and a retry gets the same one",
        )
    finally:
        urllib.request.urlopen = real_urlopen
        urllib.error.HTTPError = real_http
        results.BACKOFF = real_backoff
        results.ATTEMPTS = real_attempts
        results.RETRY_STATUS = real_retry_status


def cut_recording_leaves_nothing():
    """LOTTO-0132 - a recording cut short leaves no half-made folder, which would
    say which draws were asked for, and the recording in place is untouched."""
    import record_results

    parent = os.path.join(temp_home(), "recordings")
    where = os.path.join(parent, "recording")
    real = record_results.subprocess, record_results.digests, record_results.shutil

    class Interrupted:
        DEVNULL = subprocess.DEVNULL

        @staticmethod
        def run(*_a, **_k):
            raise KeyboardInterrupt

    class KeepsAll:
        rmtree = staticmethod(lambda *a, **k: None)

    record_results.digests = dict
    try:
        os.makedirs(where)
        record_results.subprocess = Interrupted  # type: ignore[assignment]
        if broken("cut_recording_left"):
            record_results.shutil = KeepsAll  # type: ignore[assignment]
        try:
            record_results.record(where)
            raise Fail("the interrupted recording did not stop")
        except KeyboardInterrupt:
            pass
        need(os.listdir(parent) == ["recording"],
             f"an interrupted recording left {sorted(os.listdir(parent))}")
    finally:
        record_results.subprocess, record_results.digests, record_results.shutil = real


def oversized_answer_refused():
    """INV-27 - an answer past results.MAX_ANSWER is refused at the first
    try and one cut short is asked for again, so neither is read as whole."""
    import io

    import results

    class Sock:
        def __init__(self, raw):
            self.raw = raw

        def makefile(self, *_a, **_k):
            return io.BytesIO(self.raw)

    asked = []

    def site(length, body):
        def reply(*_a, **_k):
            asked.append(1)
            r = http.client.HTTPResponse(
                Sock(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % length + body))  # type: ignore[arg-type]
            r.begin()
            return r
        return reply

    real = (urllib.request.urlopen, results.MAX_ANSWER, results.BACKOFF, results.read_whole)
    results.BACKOFF = 0.001
    room = len(_OK_PAYLOAD)
    try:
        results.MAX_ANSWER = room
        if broken("answer_unbounded"):
            results.MAX_ANSWER = 10 * room
        if broken("short_answer_accepted"):
            whole = results.read_whole

            def lenient(reply):
                try:
                    return whole(reply)
                except http.client.IncompleteRead as exc:
                    return exc.partial

            results.read_whole = lenient
        urllib.request.urlopen = site(room, _OK_PAYLOAD)
        need(results._post_live("/x", {}) == {"list": []}, "a whole answer was not read")
        # Valid JSON after the cut too, or the parser would catch it instead.
        for what, length, body, tries in (
                ("too long", room + 1, _OK_PAYLOAD + b" ", 1),
                ("cut short", room + 1, _OK_PAYLOAD, results.ATTEMPTS)):
            asked.clear()
            urllib.request.urlopen = site(length, body)
            try:
                results._post_live("/x", {})
            except http.client.HTTPException:
                need(len(asked) == tries, f"{what}: asked {len(asked)} times, want {tries}")
            else:
                raise Fail(f"an answer {what} was used")
            if what == "too long":
                results.MAX_ANSWER = 10 * room
    finally:
        (urllib.request.urlopen, results.MAX_ANSWER, results.BACKOFF,
         results.read_whole) = real


def replay_answers_from_recording():
    """INV-136 (LOTTO-0132) - a replayed run answers from its recording alone.

    A recorded request is answered with the transport never reached; one the
    recording lacks, or any once an input file changed, raises ReplayError,
    which is neither a RuntimeError nor an OSError, so no caller can score it
    as an empty or unreachable source; inside results.live() the site is asked.
    """
    import results

    root = tempfile.mkdtemp(prefix="lotto-replay-")
    watched = os.path.join(root, "input.txt")
    with open(watched, "w", encoding="utf-8") as fh:
        fh.write("one")
    with open(os.path.join(root, results.MANIFEST), "w", encoding="utf-8") as fh:
        json.dump({"inputs": {watched: results.file_digest(watched)}}, fh)
    with open(os.path.join(root, results._request_key("/x", {"a": 1}) + ".json"),
              "w", encoding="utf-8") as fh:
        json.dump({"list": ["recorded"]}, fh)
    real = (results.REPLAY_ENV, results.ReplayError, results.recording_stale)
    if broken("replay_goes_live"):
        # RED-TEST: the variable is never read, so every request is live.
        results.REPLAY_ENV = "LOTTO_NO_SUCH_VARIABLE"
    if broken("replay_gap_reads_empty"):
        # RED-TEST: a gap raised as the error a down source raises.
        results.ReplayError = RuntimeError  # type: ignore[misc]
    if broken("replay_ignores_change"):
        # RED-TEST: the manifest is never compared with the files.
        results.recording_stale = lambda r: None
    restore, calls = _stub_transport()
    os.environ["LOTTO_RESULTS_REPLAY"] = root
    try:
        got = results._post("/x", {"a": 1})
        need(got == {"list": ["recorded"]} and not calls,
             f"a recorded request got {got!r} after {len(calls)} transport call(s)")
        try:
            results._post("/x", {"a": 2})
            raise Fail("a request the recording lacks was answered")
        except Fail:
            raise
        except (RuntimeError, OSError) as exc:
            raise Fail(f"a recording gap raised {type(exc).__name__}, which "
                       "callers read as a source that was down or empty")
        except Exception as exc:  # noqa: BLE001 - the type is the assertion
            need(type(exc).__name__ == "ReplayError" and not calls,
                 f"a recording gap raised {exc!r} after {len(calls)} call(s)")
        with results.live():
            got = results._post("/x", {"a": 1})
        need(len(calls) == 1 and got == {"list": []},
             f"inside live() the site was asked {len(calls)} time(s), got {got!r}")
        with open(watched, "w", encoding="utf-8") as fh:
            fh.write("changed")
        try:
            results._post("/x", {"a": 1})
            raise Fail("a recording whose input changed still answered")
        except Fail:
            raise
        except Exception as exc:  # noqa: BLE001 - the message is the assertion
            need("changed since it was recorded" in str(exc),
                 f"a changed input raised {exc!r}, not the stale-recording error")
    finally:
        restore()
        os.environ.pop("LOTTO_RESULTS_REPLAY", None)
        shutil.rmtree(root, ignore_errors=True)
        results.REPLAY_ENV, results.ReplayError, results.recording_stale = real


class _CountingStub:
    """A builder that really reaches results._post(), and blocks until released.

    An inert stub cannot exercise the counter at all — that is why these two
    cases add the transport seam.
    """

    def __init__(self, gate, fetches=2):
        self.gate = gate
        self.fetches = fetches
        self.calls = 0

    def __call__(self):
        import results

        self.calls += 1
        # Blocks BEFORE fetching, not after: the counter's value at the moment
        # the build is in flight but has issued nothing is the only observation
        # that separates a reset made before the thread started from one made
        # on it. Fetching first makes both readings converge on the same total.
        self.gate.wait(10)
        for _ in range(self.fetches):
            results.draws("lotto", 1)
        return fixture_model()


def build_progress_is_visible():
    """INV-28 — the counter counts attempts, resets before the thread starts,
    and is what /status reports and page.render() interpolates."""
    import threading

    import results

    temp_home()
    real_backoff = results.BACKOFF
    results.BACKOFF = 0.001
    gate = threading.Event()
    stub = _CountingStub(gate, fetches=2)
    # fail_first=1: the first fetch costs TWO attempts, so attempts (3) exceed
    # calls (2). Without a retry in the case the two are equal and
    # count_per_call cannot be observed failing.
    restore, _calls = _stub_transport(fail_first=1)
    real_refresh, real_post = serve.refresh, results._post
    srv = None

    if broken("no_counter_reset") or broken("reset_on_worker_thread"):
        late = broken("reset_on_worker_thread")

        def rigged(state_, fn):
            """RED-TEST: omit the reset entirely, or defer it onto the worker
            thread — where it runs AFTER begin() has set `building`, so /status
            reports the previous build's total while the new one is in flight."""
            if not state_.begin():
                return False

            def work():
                if late:
                    # The window the spec names, made deterministic rather than
                    # raced: the reset lives on the worker thread, and the
                    # worker thread has not reached it yet while /status is
                    # already answering `building: true`.
                    gate.wait(10)
                    results.requests_made = 0
                try:
                    state_.finish(fn())
                except Exception as exc:  # noqa: BLE001
                    state_.fail(exc)

            threading.Thread(target=work, daemon=True).start()
            return True

        serve.refresh = rigged

    if broken("count_per_call"):
        # RED-TEST: count calls, not attempts — the figure then freezes during
        # exactly the retry storm it exists to narrate.
        def once_per_call(path, body):
            before = results.requests_made
            try:
                return real_post(path, body)
            finally:
                results.requests_made = before + 1

        results._post = once_per_call

    try:
        srv, state, port, _t = serve_on(stub)
        host = f"127.0.0.1:{port}"

        # --- build 1: let it run to completion -----------------------------
        gate.set()
        need(serve.refresh(state, stub), "refresh 1 was declined")
        need(state.wait_idle(5), "build 1 did not finish within 5s")
        first = json.loads(req(port, "GET", "/status", host=host)[2])["requests"]
        need(
            first == 3,
            f"/status reported {first} requests for two fetches of which one "
            "retried once — expected 3 ATTEMPTS, not 2 calls",
        )

        # --- build 2: read /status WHILE it is still blocked ----------------
        # This is the assertion reset_on_worker_thread breaks and nothing else
        # can see: after wait_idle() a late reset has already run.
        gate.clear()
        # The stub's failure script is reset, or build 2 sees no retry and its
        # attempt count is legitimately lower than build 1's — a flaky
        # assertion rather than a wrong one (LOTTO-0019 §7).
        _calls.clear()
        need(serve.refresh(state, stub), "refresh 2 was declined")
        # Synchronous: refresh() resets before it starts the thread, so this
        # holds the instant it returns, whatever the scheduler does next.
        need(
            results.requests_made == 0,
            f"results.requests_made is {results.requests_made} the instant "
            f"refresh() returned, which is build 1's total ({first}) — the "
            "reset was omitted or deferred onto the worker thread (INV-28)",
        )
        answer = json.loads(req(port, "GET", "/status", host=host)[2])
        need(answer["building"], "build 2 was not in flight while gated")
        need(
            answer["requests"] == 0,
            f"/status reported {answer['requests']} requests for a build that "
            f"has issued none — build 1's total ({first}) is leaking into the "
            "build in flight (INV-28)",
        )
        gate.set()
        need(state.wait_idle(5), "build 2 did not finish within 5s")
        second = json.loads(req(port, "GET", "/status", host=host)[2])["requests"]
        need(
            second == first,
            f"build 2 reported {second} requests against build 1's {first} — "
            "the counter is accumulating across builds",
        )

        # --- the server-side half of the rendering clause -------------------
        html = page.render({"building": True, "built": None, "requests": 7}, "tok")
        need('id="progress"' in html, "the building page carries no progress span")
        need(
            "7 lookups so far" in html,
            f"the building page does not interpolate the count: {html[:400]!r}",
        )
        one = page.render({"building": True, "built": None, "requests": 1}, "tok")
        need("1 lookup so far" in one, "the count is not singularised at 1")
    finally:
        restore()
        serve.refresh, results._post = real_refresh, real_post
        results.BACKOFF = real_backoff
        gate.set()
        if srv is not None:
            srv.shutdown()
            srv.server_close()


def no_comparison_is_not_no_wins():
    """INV-29 — `found` is null when nothing was compared, an object with
    new_wins 0 when it was, and the two never read as the same sentence."""
    temp_home()
    win = {
        "ref": SENTINEL,
        "game": "lotto",
        "plus_flag": 0,
        "pool_id": 100,
        "line": "A",
        "date": "2026-07-04",
        "amount_cents": 24000,
    }
    other = dict(win, line="B", amount_cents=1000)

    models = [
        fixture_model(wins=[win]),
        fixture_model(wins=[win]),
        fixture_model(wins=[win, other]),
    ]
    seq = iter(models)
    state = serve.State()

    real_compare = serve._compare
    if broken("found_on_first_build"):
        # RED-TEST: compare against an empty model rather than declining to
        # compare — the first build then reports every existing win as new.
        serve._compare = lambda prev, cur: real_compare(prev or {}, cur)

    try:
        for i in range(3):
            need(serve.refresh(state, lambda: next(seq)), f"refresh {i + 1} declined")
            need(state.wait_idle(5), f"build {i + 1} did not finish within 5s")
            found = state.get()[5]
            if i == 0:
                need(
                    found is None,
                    f"the FIRST build reported {found!r} — with no predecessor "
                    "there is nothing to compare against, and reporting its "
                    "wins as new tells the user they won today (INV-29)",
                )
            elif i == 1:
                need(
                    found == {"new_wins": 0, "new_cents": 0},
                    f"an unchanged rebuild reported {found!r}, expected zeroes",
                )
            else:
                need(
                    found == {"new_wins": 1, "new_cents": 1000},
                    f"one added win reported {found!r}",
                )
    finally:
        if broken("found_on_first_build"):
            serve._compare = real_compare

    # The three sentences must be three sentences.
    real_msg = supervise.refresh_message
    if broken("null_found_reads_as_zero"):
        # RED-TEST: the cardinal rule in notification form — "could not
        # compare" rendered exactly like "compared, found nothing".
        supervise.refresh_message = lambda outcome, found=None: real_msg(
            outcome, found if found is not None else {"new_wins": 0, "new_cents": 0}
        )
    try:
        said = [
            supervise.refresh_message(supervise.REFRESH_DONE, None),
            supervise.refresh_message(
                supervise.REFRESH_DONE, {"new_wins": 0, "new_cents": 0}
            ),
            supervise.refresh_message(
                supervise.REFRESH_DONE, {"new_wins": 2, "new_cents": 24000}
            ),
        ]
        need(
            len(set(said)) == 3,
            "the three DONE states do not produce three distinct sentences — "
            f"{said!r}",
        )
    finally:
        if broken("null_found_reads_as_zero"):
            supervise.refresh_message = real_msg


# Every legitimate DONE sentence, and nothing else. Built from the two integers
# alone, so a widened `found` cannot smuggle a reference into it (INV-30).
NOTE_SHAPE = re.compile(
    r"^Results refreshed\. ("
    r"First check this session — nothing to compare against\."
    r"|No new wins\."
    r"|\d+ new winning lines?, R[\d,]+\.\d\d\."
    r")$"
)


def notification_carries_no_ticket_data():
    """INV-30 — the success notification is composed from found's two integers,
    or from nothing when found is null. No ticket data can reach it."""
    real_msg = supervise.refresh_message
    if broken("summary_names_a_ticket"):
        # RED-TEST: the well-meant version — name the ticket and the draw.

        def chatty(outcome, found=None):
            line = real_msg(outcome, found)
            if found and found.get("new_wins") and found.get("ref"):
                line += f" Your {found['game']} line {found['line']} won on {found['date']}."
            return line

        supervise.refresh_message = chatty
    try:
        # `found` widened to carry a whole win record beside the two integers:
        # if anything but the integers is read, it has something to leak.
        widened = {
            "new_wins": 2,
            "new_cents": 24000,
            "ref": SENTINEL,
            "game": "powerball",
            "line": "B",
            "date": "2026-07-04",
            "matched": "MATCH 5 + PB",
        }
        for found in (None, {"new_wins": 0, "new_cents": 0}, widened,
                      {"new_wins": 1, "new_cents": 24000}):
            said = supervise.refresh_message(supervise.REFRESH_DONE, found)
            need(
                NOTE_SHAPE.match(said) is not None,
                f"the notification is not the fixed shape: {said!r} — "
                "something other than new_wins/new_cents reached it (INV-30)",
            )
            for leak in (SENTINEL, "powerball", "2026-07-04", "MATCH 5"):
                need(
                    leak not in said,
                    f"the notification names {leak!r}: {said!r}",
                )
    finally:
        if broken("summary_names_a_ticket"):
            supervise.refresh_message = real_msg


def numbers_chosen_and_drawn():
    """INV-48 — the page shows the numbers chosen beside the numbers drawn, and
    an absent set is said in words rather than rendered blank.

    The second clause is the cardinal rule reaching the numbers columns: a
    blank cell where numbers should be reads as "no numbers", which is a
    statement about the ticket rather than about what is known.
    """
    temp_home()
    import re

    real_cells = page._win_number_cells
    real_boards = page._boards_cell
    if broken("no_drawn_numbers"):
        # Show what the user picked and not what came up. The likeliest real
        # regression: the chosen half is easy and the drawn half needs the
        # model to carry per-win draw detail, so the drawn half is what a
        # half-finished change drops.
        page._win_number_cells = lambda w: (
            page._numbers_cell(w.get("numbers"), w.get("special")) + "<td></td>"
        )
    if broken("blank_numbers_cell"):
        # Blank ONLY the absent case, leaving every real set rendered normally.
        # Two ways to get this break wrong, both found by writing it:
        # mangling present numbers trips assertion 1 first and never reaches
        # the cardinal-rule clause, and patching _balls misses entirely because
        # _boards_cell answers the empty case itself without calling it. The
        # break has to sit on the function that actually decides absence.
        page._boards_cell = lambda boards: (
            '<td class="nums"></td>' if not boards else real_boards(boards)
        )

    try:
        model = fixture_model(
            wins=[
                {
                    "ref": SENTINEL, "game": "powerball", "plus_flag": 0,
                    "pool_id": 100, "date": "2026-07-01",
                    "division": "Division 8", "matched": "MATCH 1 + PB",
                    "amount_cents": 1500, "expires": "2027-07-01",
                    "expires_in_days": 333, "expired": False,
                    "numbers": CHOSEN_MAIN, "special": 7,
                    "drawn_main": DRAWN_MAIN, "drawn_special": 7,
                },
            ],
            entries=[
                {"ref": SENTINEL, "game": "powerball", "plus_flag": 0,
                 "pool_id": 100, "cost_cents": 1000, "scorable": True,
                 "reason": None, "won_cents": 1500, "draws_covered": 2,
                 "draws_remaining": 3,
                 "boards": [{"line": "A", "numbers": CHOSEN_MAIN, "special": 7}]},
                # An entry whose boards never made it into the model. Not a
                # hypothetical: every entry built before LOTTO-0035 has none,
                # so a cached or older model reaches the renderer this way.
                {"ref": SENTINEL, "game": "lotto", "plus_flag": 0,
                 "pool_id": 100, "cost_cents": 500, "scorable": True,
                 "reason": None, "won_cents": 0, "draws_covered": 1,
                 "draws_remaining": 4, "boards": []},
            ],
            uncheckable={"entries": 2, "uncheckable": 0, "too_old": 0,
                         "no_pool": 0, "wholly": 0, "partly": 0},
        )
        html = render_pure(model)

        # 1. Both sides of the comparison reach the win row.
        for n in CHOSEN_MAIN:
            need(f">{n}</span>" in html, f"chosen number {n} is not rendered")
        for n in DRAWN_MAIN:
            need(f">{n}</span>" in html, f"drawn number {n} is not rendered")
        need("Your numbers" in html, "no 'Your numbers' column header")
        need("Drawn" in html, "no 'Drawn' column header")

        # 2. The special is rendered and marked as such, or a PowerBall ticket
        #    reads as a six-main-number ticket.
        need('class="ball special"' in html,
             "the special number is not distinguished from the mains")

        # 3. The cardinal rule: an absent set says so, and is never blank.
        need("not recorded" in html,
             "an entry with no boards rendered nothing at all")
        for empty in ('<td class="nums"></td>', "<td></td>"):
            need(empty not in html,
                 f"a numbers cell rendered as {empty!r} - blank is not an answer")

        # 4. The chosen and drawn sets must not be conflated: they differ here,
        #    so rendering one twice would pass every assertion above.
        wins_tbl = re.search(r"<h2>Not yet paid</h2>.*?</table>", html, re.S)
        if wins_tbl is None:
            raise Fail("the wins table is missing entirely")
        cells = re.findall(r'<td class="nums">(.*?)</td>', wins_tbl.group(0), re.S)
        need(len(cells) >= 2,
             f"expected two numbers cells on the win row, found {len(cells)}")
        need(cells[0] != cells[1],
             "the chosen and drawn cells rendered identically - one is a copy")
    finally:
        if broken("no_drawn_numbers"):
            page._win_number_cells = real_cells
        if broken("blank_numbers_cell"):
            page._boards_cell = real_boards


# WCAG 2.x relative luminance and contrast ratio. Written out rather than
# imported because this project has no third-party dependency for it and the
# formula is four lines; the constants are the specification's own.
def _luminance(hexcolour):
    h = hexcolour.lstrip("#")
    parts = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    parts = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
             for v in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def _contrast(a, b):
    la, lb = _luminance(a), _luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _css_rules(width):
    """(selector, declarations) for every BASE_CSS rule in force in a window
    `width` rem wide, in stylesheet order."""
    css = re.sub(r"/\*.*?\*/", "", page.BASE_CSS, flags=re.S)
    css = re.sub(r"@keyframes [^{]*\{(?:[^{}]*\{[^{}]*\})*\}", "", css)
    out = []
    for media, body, sel, decl in re.findall(
            r"@media([^{]*)\{((?:[^{}]*\{[^{}]*\})*)\s*\}|([^{}]+)\{([^{}]*)\}", css):
        if media:
            lows = [float(n) for n in re.findall(r"min-width:([\d.]+)rem", media)]
            highs = [float(n) for n in re.findall(r"max-width:([\d.]+)rem", media)]
            if not lows + highs or width < max(lows, default=0) or width > min(highs, default=1e9):
                continue
        for s, d in re.findall(r"([^{}]+)\{([^{}]*)\}", body) if media else [(sel, decl)]:
            decls = dict(p.split(":", 1) for p in d.replace("\n", "").split(";") if ":" in p)
            out += [(one.strip(), {k.strip(): v for k, v in decls.items()})
                    for one in s.split(",")]
    return out


def _css_value(rules, chain, prop):
    """What the cascade gives the last element of `chain` for `prop`, or None.
    `chain` lists the element and its ancestors, each as the simple selectors it
    answers to. A selector with a pseudo-class or a combinator other than a space
    is passed over."""
    best = None
    for order, (selector, decls) in enumerate(rules):
        if prop not in decls or ":" in selector or ">" in selector:
            continue
        parts = [re.findall(r"[#.]?[\w-]+|\[[^\]]*\]", p) for p in selector.split()]
        todo = list(parts)
        for i, element in enumerate(reversed(chain)):
            if todo and set(todo[-1]) <= element:
                todo.pop()
            elif i == 0:
                break
        if todo:
            continue
        flat = [s for p in parts for s in p]
        weight = (sum(s[0] == "#" for s in flat), sum(s[0] in ".[" for s in flat),
                  sum(s[0] not in "#.[" for s in flat), order)
        if best is None or weight > best[0]:
            best = (weight, decls[prop])
    return best and best[1]


def _amounts_readable():
    """INV-62 - a win's amount and the note beside it, on every row of Not yet
    paid, in every theme, at a desktop, tablet and phone width."""
    games = dict(re.findall(r'\[data-game="(\w+)"\]\{--g:(#[0-9a-f]{6})', page.BASE_CSS))
    need(len(games) == 3, f"found the colours of {sorted(games)}, not of three games")
    for width in (120, 80, 30):
        rules = _css_rules(width)
        for urgency in ("", ".soon", ".today"):
            row = [{"div", ".tablewrap", ".cards"}, {"table", "#wins"}, {"tbody"},
                   {"tr", "[data-game]", urgency}]
            cell = row + [{"td", ".money"}]
            behind = _css_value(rules, cell, "background")
            on_stub = _css_value(rules, cell, "grid-column") == "1"
            if behind in (None, "none"):
                behind = "stub" if on_stub else _css_value(rules, row, "background")
            text = _css_value(rules, cell, "color")
            note = _css_value(rules, cell + [{"span", ".muted"}], "color")
            for tid, _label, colours in page.THEMES:
                for game, stub in games.items():
                    def shade(value, inherited, colours=colours, stub=stub):
                        if value in (None, "inherit"):
                            return inherited
                        if value == "stub":
                            return stub
                        role = re.fullmatch(r"var\(--([\w-]+)\)", value)
                        return colours[role.group(1)] if role else value.replace("#fff", "#ffffff")
                    surface = shade(behind, colours["bg"])
                    amount = shade(text, colours["fg"])
                    for what, ink in (("amount", amount), ("note", shade(note, amount))):
                        got = _contrast(surface, ink)
                        need(got >= 4.5,
                             f"theme {tid!r}, {width}rem wide: the {what} on a "
                             f"{urgency or 'plain'} {game} row is {ink} on {surface}, "
                             f"{got:.2f}:1, below 4.5:1")


def _ball_shine_clears_digits():
    """INV-62 - white digits stay readable where the ball's shine is drawn over
    them. The digits of a two-figure number fill the middle of the ball: .15 to
    .85 across and .28 to .72 down, a little more than the glyphs cover."""
    found = re.search(
        r"\.ball:after\{[^}]*radial-gradient\(circle at (\d+)% (\d+)%,"
        r"rgba\(255,255,255,(\.\d+)\),rgba\(255,255,255,0\) (\d+)%\)", page.BASE_CSS)
    if found is None:
        raise Fail("the ball's shine is not the gradient this case knows how to read")
    cx, cy, alpha, stop = (float(g) for g in found.groups())
    cx, cy = cx / 100, cy / 100
    # A CSS circle with no size reaches the farthest corner.
    reach = stop / 100 * max(((cx - x) ** 2 + (cy - y) ** 2) ** .5
                             for x in (0, 1) for y in (0, 1))
    points = [(x / 100, y / 100) for x in range(15, 86) for y in range(28, 73)]
    worst = max(alpha * max(0, 1 - ((cx - x) ** 2 + (cy - y) ** 2) ** .5 / reach)
                for x, y in points)
    discs = {"#4a5568", *re.findall(r"--gs?:(#[0-9a-f]{6})", page.BASE_CSS)}
    for disc in sorted(discs):
        lit = "#" + "".join(
            f"{round(c + (255 - c) * worst):02x}" for c in bytes.fromhex(disc[1:]))
        got = _contrast(lit, "#ffffff")
        need(got >= 4.5, f"the shine lifts a {disc} ball to {lit} under its white "
             f"number, {got:.2f}:1, below 4.5:1")


def theme_is_dark_and_readable():
    """INV-62/INV-63 - the page paints dark before any script, and every theme
    it offers is readable.

    Renderer-only, like every other case in this file: it reads page.THEMES and
    one pure render, and touches no socket.

    The three assertions are not interchangeable. Completeness is what stops a
    theme falling back to the browser's own white. The luminance test is what
    makes DARK the no-JavaScript default rather than a preference someone has to
    set. The contrast floors are what stop a palette being adopted for its looks
    and leaving text unreadable - which for this page's owner is the whole
    point of the feature.
    """
    real_default = page.DEFAULT_THEME
    real_base = page.BASE_CSS
    real_css = page.CSS
    real_themes = page.THEMES
    try:
        if broken("theme_default_light"):
            page.DEFAULT_THEME = "light"
            page.CSS = page._themes_css() + page.BASE_CSS
        if broken("ball_without_colour"):
            # The sharpest break for ball legibility: keep the disc, drop the
            # number's own colour, so it inherits the theme foreground and goes
            # invisible on whichever theme happens to match.
            page.BASE_CSS = page.BASE_CSS.replace(
                "background:#4a5568;color:#fff;", "background:#4a5568;", 1)
            page.CSS = page._themes_css() + page.BASE_CSS
        if broken("paid_stamp_faint"):
            page.BASE_CSS = page.BASE_CSS.replace(
                "var(--on);border-radius:.4rem;color:var(--fg)",
                "var(--on);border-radius:.4rem;color:var(--on)")
        if broken("amount_on_tint"):
            page.BASE_CSS = page.BASE_CSS.replace(
                "#wins td.money{background:none}", "")
        if broken("note_white_on_card"):
            page.BASE_CSS = page.BASE_CSS.replace(
                "#wins td.money .muted,#accepted td.money .muted{color:inherit}", "")
        if broken("shine_over_digits"):
            page.BASE_CSS = page.BASE_CSS.replace(
                "circle at 34% 8%,rgba(255,255,255,.34),rgba(255,255,255,0) 18%",
                "circle at 34% 24%,rgba(255,255,255,.34),rgba(255,255,255,0) 48%")
        if broken("faint_text_on_panel"):
            # Gruvbox's dim before LOTTO-0123: 4.5:1 on the page, 4.17:1 on a panel.
            page.THEMES = [
                (tid, label, dict(c, dim="#a89984") if tid == "gruvbox" else c)
                for tid, label, c in page.THEMES
            ]
        if broken("theme_unreadable_palette"):
            page.THEMES = [
                (tid, label, dict(c, dim=c["bg"]) if tid == "nord" else c)
                for tid, label, c in page.THEMES
            ]

        # 1. Every theme fills every role.
        for tid, _label, colours in page.THEMES:
            missing = [r for r in page.THEME_ROLES if not colours.get(r)]
            need(not missing,
                 f"theme {tid!r} leaves {missing} unset — those surfaces fall "
                 "back to the browser default, which is white")

        # 2. The default is dark, and it is on :root rather than behind an
        #    attribute, so a page that runs no script is still dark.
        palette = dict((t, c) for t, _l, c in page.THEMES)[page.DEFAULT_THEME]
        need(_luminance(palette["bg"]) < 0.15,
             f"the default theme {page.DEFAULT_THEME!r} has background "
             f"{palette['bg']} — that is not a dark page")
        root = re.search(r":root\{([^}]*)\}", page.CSS)
        if root is None:
            raise Fail("the stylesheet defines no :root palette")
        need(f"--bg:{palette['bg']};" in root.group(1),
             ":root does not carry the default theme's background — the first "
             "paint would use whatever the browser chooses")

        # 3. Text stays readable in every theme. `bad` and `on` draw borders and
        #    fills and take the non-text floor. The text colours are read as words
        #    on every surface the stylesheet puts them on - the page, a panel
        #    (cards, hovered rows, the Overview) and both notice tints - not on
        #    the page alone, which passed six themes with faint text (LOTTO-0123).
        #    They are the roles the stylesheet writes text in, read from it, so
        #    a rule that starts writing in `on` has to clear the text floor.
        written = set(re.findall(r"(?<![\w-])color:var\(--([\w-]+)\)", page.BASE_CSS))
        need({"fg", "dim", "accent", "warn"} <= written, f"text is written only in {written}")
        for tid, _label, colours in page.THEMES:
            got = _contrast(colours["bg"], colours["bad"])
            need(got >= 3.0, f"theme {tid!r}: --bad {colours['bad']} on "
                 f"{colours['bg']} is {got:.2f}:1, below 3:1")
            for surface in ("bg", "panel"):
                got = _contrast(colours[surface], colours["on"])
                need(got >= 3.0, f"theme {tid!r}: --on {colours['on']} on "
                     f"--{surface} is {got:.2f}:1, below 3:1")
            # `bg` as text sits on `accent`, the pair `accent` on `bg` tests.
            for role in sorted(written - {"bg"}):
                for surface in ("bg", "panel", "warn-bg", "bad-bg"):
                    got = _contrast(colours[surface], colours[role])
                    need(got >= 4.5,
                         f"theme {tid!r}: --{role} {colours[role]} on --{surface} "
                         f"{colours[surface]} is {got:.2f}:1, below 4.5:1")

        # 4. Every ball states its own colours, so no theme decides whether a
        #    number is visible.
        base = re.search(r"\.ball\{([^}]*)\}", page.BASE_CSS)
        if base is None:
            raise Fail("there is no .ball rule at all")
        need("color:" in base.group(1) and "background:" in base.group(1),
             "the .ball rule does not state BOTH a background and a colour — "
             "the number takes the theme's foreground and can match its disc")
        for bg in sorted(set(re.findall(r"background:(#[0-9a-f]{6})",
                                        page.BASE_CSS))):
            got = _contrast(bg, "#ffffff")
            need(got >= 4.5,
                 f"a ball background {bg} is {got:.2f}:1 against its white "
                 "number, below 4.5:1")

        _ball_shine_clears_digits()
        _amounts_readable()

        # 5. The control offers exactly the themes that exist, and the stored
        #    choice is applied before the body — not after, which is the flash
        #    of the default this feature exists to remove.
        html = render_pure(fixture_model())
        need('<select id="theme">' in html, "the page offers no theme control")
        # Scoped to the theme control's own markup. Scraping <option> from the
        # whole page also collects the game, pool and period filters, whose
        # values are ticket data - so a wide match both fails wrongly and would
        # put ticket data in this assertion's failure message.
        picker = html.split('<select id="theme">', 1)[1].split("</select>", 1)[0]
        offered = re.findall(r'<option value="([a-z0-9-]+)"', picker)
        need(offered == [t for t, _l, _c in page.THEMES],
             f"the dropdown offers {offered}, not the themes that exist")
        need(html.index("lotto-theme") < html.index("<body>"),
             "the stored theme is applied after <body> — the page paints the "
             "default first and then jumps")

        # The previews offer the same themes, and only move the dropdown.
        previews = re.findall(r'data-pick="([a-z0-9-]+)"', html)
        need(previews == [t for t, _l, _c in page.THEMES],
             f"the previews offer {previews}, not the themes that exist")

        # 6. INV-63: the theme writes one browser key and nothing else. No URL
        #    is touched, and no ticket data is stored anywhere.
        # The fold key is INV-115's, and sections_fold holds the whole list.
        need(html.count('setItem("lotto-theme"') == 1
             and 'setItem("lotto-theme",th.value)' in html,
             "something other than the theme name is written under the theme's key")
        for forbidden in ("pushState", "replaceState", "location.hash",
                          "location.search", "location.href"):
            need(forbidden not in html,
                 f"the page contains {forbidden!r} — a theme must not reach the URL")
    finally:
        page.DEFAULT_THEME = real_default
        page.BASE_CSS = real_base
        page.CSS = real_css
        page.THEMES = real_themes


def disclaimer_on_every_state():
    """INV-78 — every page state says the app is independent, and so does the README.

    The states that show no ticket data count most: they are what a first-time
    user sees. The wording is spelled out here rather than read from page.py,
    so an edit to the constant has to be made on purpose in both places; the
    site and the trailers carry the same sentence.
    """
    temp_home()
    wording = (
        "LottoTracker is an independent app. It is not affiliated with or "
        "endorsed by the South African National Lottery, its operator, or "
        "Standard Bank. Always check results and claim prizes through the "
        "official lottery before relying on what the app shows."
    )
    states = {
        "full": fixture_model(),
        "building": {"building": True, "built": None, "requests": 0},
        "no dump": {"no_dump": True},
        "no build": {"no_build": True},
        "first build failed": {"error": {"what": "boom"}, "built": None},
    }
    for name, model in states.items():
        got = render_pure(model).count(wording)
        need(got == 1, f"{name}: the disclaimer appears {got} times, want 1")
    with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as fh:
        readme = " ".join(fh.read().replace(">", " ").split())
    need(wording in readme, "the README does not carry the disclaimer")


def sms_quiet_on_page():
    """INV-84 — the page says when the phone went quiet, judged as it is shown.

    A quiet phone triggers no rebuild, so a verdict stored at build time would
    never turn true on a page left running: that is the failure this item exists
    to end. So one build serves both requests, and only the clock moves.
    """
    import datetime

    import clock

    temp_home()
    real_today = clock.today
    newest = real_today() - datetime.timedelta(days=1)
    build = lambda: fixture_model(newest_sms=newest.isoformat())  # noqa: E731
    srv, state, port, _t = serve_on(build)
    host = f"127.0.0.1:{port}"
    try:
        need(serve.refresh(state, build), "the opening refresh was declined")
        need(state.wait_idle(5), "the opening build did not finish")
        fresh = req(port, "GET", "/", host=host)[2]
        need(b"No lottery SMS" not in fresh, "a recent SMS still drew the notice")

        clock.today = lambda: newest + datetime.timedelta(days=14)
        try:
            old = req(port, "GET", "/", host=host)[2]
        finally:
            clock.today = real_today
        need(b"No lottery SMS for 14 days." in old,
             "14 days on, with no rebuild, the page does not say so")
        need(newest.isoformat().encode() in old, "the notice names no date")
    finally:
        srv.shutdown()

    empty = render_pure(fixture_model(sms_quiet={"newest": None, "days": None}))
    need("No lottery SMS has been read yet." in empty,
         "a dump with no record draws no notice")
    need(serve.sms_quiet_view({"no_dump": True}, real_today()) is None,
         "a state with its own notice also drew this one")


def dates_read_as_words():
    """INV-100 — a table's dates read "1 Jul 2026", and sorting never reads them."""
    html = render_pure(fixture_model())
    tables = "".join(re.findall(r"<table id=.*?</table>", html, re.S))
    need(tables, "the fixture rendered no table")
    words = re.sub(r"<[^>]*>", " ", tables)
    left = re.findall(r"\b20[0-9]{2}-[0-9]{2}-[0-9]{2}\b", words)
    need(not left, f"a table still shows these dates as digits: {left}")
    need(">1 Jul 2026<" in tables, "a date did not come out as 1 Jul 2026")
    need('data-sort="2026-07-01"' in tables, "a date cell carries no sort key")
    need('getAttribute("data-sort")' in page.JS,
         "the table sort does not read the sort key, so it would order by the words")
    need(page.long_date("not a date") == "not a date",
         "text that is not a date did not come back unchanged")
    need(page.long_date(None) is None, "a missing date was turned into something")


def latest_first_and_sortable():
    """INV-85 — every ticket table opens latest first and offers other orders.

    Only the opening order and the controls are in the HTML. What a click does
    is browser-side and nothing here runs it; LOTTO-0002 §11 says so.
    """
    base: dict[str, Any] = fixture_model()["entries"][0]
    # A name that is not reference-shaped, as CLAUDE.md § Privacy requires.
    ents = [dict(base, ref=f"ticket-{d}", bought=d)
            for d in ("2025-03-01", "2026-05-01", "2024-01-01")]
    ents.append(dict(base, ref="ticket-undated", bought=None))
    coming = [dict(e, draws_remaining=3) for e in ents]
    unchecked = [dict(e, scorable=False, reason="why", won_cents=None,
                      draws_covered=None, draws_remaining=None) for e in ents]
    wins = [dict(fixture_model()["wins"][0], date=d, payment="unpaid")
            for d in ("2026-02-01", "2026-06-01", "2026-04-01")]
    want = ["2026-05-01", "2025-03-01", "2024-01-01", "undated"]

    def order(table_id, html):
        t = re.search(rf'<table id="{table_id}">.*?</table>', html, re.S)
        if t is None:
            raise Fail(f"the {table_id} table is missing")
        return t.group(0)

    html = render_pure(fixture_model(entries=ents + unchecked[:0], wins=wins))
    got = re.findall(r'<td class="ref">ticket-([0-9a-z-]+)</td>', order("entries", html))
    need(got == want, f"Every entry opens in the order {got}, want {want}")
    draws = re.findall(r'<td data-sort="(2026-[0-9-]+)">', order("wins", html))
    need(draws == ["2026-06-01", "2026-04-01", "2026-02-01"],
         f"Not yet paid opens in the order {draws}, want latest draw first")

    html = render_pure(fixture_model(entries=coming))
    got = re.findall(r'<td class="ref">ticket-([0-9a-z-]+)</td>', order("coming", html))
    need(got == want, f"Draws still to come opens in the order {got}")
    html = render_pure(fixture_model(entries=unchecked))
    got = re.findall(r'<td class="ref">ticket-([0-9a-z-]+)</td>', order("unchecked", html))
    need(got == want, f"Not checkable opens in the order {got}")
    need("not recorded" in order("unchecked", html),
         "a ticket with no purchase date does not say so")

    # Both ways to sort, for all four tables. A phone hides the headings, so a
    # dropdown missing here leaves a phone with no way to sort at all.
    html = render_pure(fixture_model(entries=coming + unchecked, wins=wins))
    for table_id in ("wins", "coming", "unchecked", "entries"):
        pick = re.search(rf'<select class="sortby" data-table="{table_id}">(.*?)</select>',
                         html, re.S)
        if pick is None:
            raise Fail(f"the {table_id} table has no sort dropdown")
        need(len(re.findall(r" selected>", pick.group(1))) == 1,
             f"the {table_id} dropdown does not name the opening order")
        need("sorthead" in order(table_id, html),
             f"the {table_id} table has no clickable heading")
        need('aria-sort="descending"' in order(table_id, html),
             f"the {table_id} table does not mark its opening order")
    # The dropdowns hold column names only, never a value from the data.
    for value in re.findall(r'<select class="sortby".*?</select>', html, re.S):
        need("ticket-" not in value, "a sort option carries ticket data")


def page_follows_window_width():
    """INV-86 — a centred column, 75% of a wide window; cards on a narrow one."""
    html = render_pure(fixture_model())
    css = page.stylesheet(None)
    column = re.search(r"\.column\{([^}]*)\}", css)
    if column is None:
        raise Fail("there is no column rule")
    need("margin:0 auto" in column.group(1), "the column is not centred")
    need("width:max(75%,99rem)" in column.group(1),
         "the column is not 75% of the window, floored at the widest table")
    need("max-width:100%" in column.group(1),
         "the column can run wider than a narrow window")
    need('<main class="column">' in html, "the page does not sit in the column")
    media = re.search(r"@media\(max-width:[0-9.]+rem\)\{(.*?)\n\}", css, re.S)
    if media is None:
        raise Fail("nothing changes the layout on a narrow window")
    need(".cards td{" in media.group(1) and "display:block" in media.group(1),
         "a narrow window does not stack the rows into cards")
    # A window between the two figures would get a table its column cannot hold.
    need(css.count("(max-width:99rem)") == 2,
         "the cards do not start where the column stops fitting the widest table")
    need("attr(data-label)" in media.group(1),
         "a card's lines carry no labels")
    need('class="tablewrap cards"' in html,
         "the ticket tables are not marked as cards")
    # The columns the user saw wrapping: dates and money must stay on one line.
    need(".cards th,.cards td{white-space:nowrap}" in css,
         "ordinary cells can still wrap")


def estimate_is_said():
    """INV-90, the page half: a prize still from the feed says it is an estimate."""
    base = dict(fixture_model()["wins"][0], payment="unpaid")
    said = render_pure(fixture_model(wins=[dict(base, estimate=True)]))
    need('<span class="muted">estimate</span>' in said,
         "a Daily Lotto prize from the feed is not marked as an estimate")
    plain = render_pure(fixture_model(wins=[dict(base, estimate=False)]))
    need('<span class="muted">estimate</span>' not in plain,
         "a prize read from its results page is marked as an estimate")


def tabs_never_hide_a_warning():
    """INV-89 — the sections sit in tabs, and no warning sits inside one.

    Only the markup is checked. Clicking a tab runs in the browser and no case
    runs it; LOTTO-0002 §11 says so.
    """
    quiet = {"newest": None, "days": None}
    html = render_pure(fixture_model(sms_quiet=quiet))
    first_panel = html.find('class="tabpanel')
    need(first_panel > 0, "the page has no tab panels")
    for warning in ("No lottery SMS", "cannot be checked"):
        if warning == "cannot be checked":
            u = dict(fixture_model()["uncheckable"], uncheckable=1, no_pool=1, partly=1)
            page_html = render_pure(fixture_model(uncheckable=u, sms_quiet=quiet))
        else:
            page_html = html
        at = page_html.find(warning)
        need(at != -1, f"the page does not say {warning!r}")
        need(at < page_html.find('class="tabpanel'),
             f"{warning!r} is inside a tab, where it can be hidden")
    panels = re.findall(r'id="panel-([a-z]+)"', html)
    tabs = re.findall(r'aria-controls="panel-([a-z]+)"', html)
    need(panels and panels == tabs, f"tabs {tabs} do not match panels {panels}")
    need(html.count('aria-selected="true"') == 1, "not exactly one tab is selected")
    need(html.count('class="tabpanel on"') == 1, "not exactly one panel starts open")
    # With no script, every section must stay on the page: only `.js` hides.
    need(".js .tabpanel:not(.on){display:none}" in page.stylesheet(None)
         and 'className="js"' in html.split("<body>", 1)[0],
         "the hiding rule does not depend on the script running")
    need('href="#' not in html, "a link would put a fragment in the URL")
    # A reload keeps the open tab (LOTTO-0104 §4.3): one sessionStorage write,
    # holding a tab id, and a stored id is used only if it names a tab.
    need(html.count("sessionStorage.setItem(") == 1
         and 'sessionStorage.setItem("lotto-tab",tab.id)' in html,
         "the open tab is not kept in exactly one sessionStorage key")
    need("if(t.id===kept)" in html, "a stored tab id is used without checking it names a tab")
    need('id="top-msg"' in html and "if(s.stale){location.reload();return}" in html,
         "a failed refresh does not bring back the notice above the tabs")
    for state in ({"building": True, "built": None, "requests": 0},
                  {"no_dump": True}, {"no_tickets": True}, {"no_build": True}):
        need('class="tab"' not in render_pure(state),
             "a page with no tickets offers tabs of nothing")


FOLD_OPEN = re.compile(r'<details class="[^"]*\bfold\b[^"]*" id="(fold-[a-z]+)"( open)?>')


def sections_fold():
    """INV-115 — every section on every tab folds; nothing that says to act does.

    Only the markup and the script's text are checked. What a click does runs in
    the browser and no case runs it; LOTTO-0002 §11 says so.
    """
    import datetime

    quiet = {"newest": None, "days": None}
    u = dict(fixture_model()["uncheckable"], uncheckable=1, no_pool=1, partly=1)
    # A ticket on its last draw day, so the Overview draws a slip and says buy.
    running = running_for([{"ref": SENTINEL, "game": "daily", "start": "2026-10-30",
                            "ndraws": 4}], datetime.date(2026, 11, 2))
    # A second win, accepted, so the Accepted by you fold is on the page too.
    wins = fixture_model()["wins"]
    wins = wins + [dict(wins[0], line="B", payment="unpaid", accepted=True)]
    html = render_pure(fixture_model(uncheckable=u, sms_quiet=quiet, running=running,
                                     wins=wins))
    need('id="fold-accepted"' in html, "the Accepted by you section does not fold")

    # 1. Every section heading is a fold's title, and every fold opens: with no
    #    script, or a first visit, the whole page shows.
    titles = re.findall(r"<h2>([^<]*)</h2>", html)
    need(titles, "the page has no section headings at all")
    for t in titles:
        need(re.search(r'<summary><span class="foldball" aria-hidden="true"></span>'
                       rf"<h2>{re.escape(t)}</h2>", html),
             f"the section {t!r} does not fold")
    folds = FOLD_OPEN.findall(html)
    ids = [i for i, _open in folds]
    need(len(ids) == len(set(ids)), f"two folds share an id: {ids}")
    need(all(o for _i, o in folds), "a fold starts closed, so a first visit hides it")

    #    A folded one still says how many it holds, except where the section
    #    lists nothing and holds only sums of money or controls.
    if broken("fold_count_missing"):
        html = html.replace('<span class="gist">1 win waiting</span>', "")
    for key in ids:
        shut = fold_of(html, key[len("fold-"):]).split("</summary>", 1)[0]
        if key in ("fold-money", "fold-spend", "fold-periods", "fold-settings"):
            need('class="gist"' not in shut, f"{key} says a figure while folded")
        else:
            need(re.search(r'<span class="gist">[^<]+</span>', shut),
                 f"{key} says nothing of what it holds while folded")

    # 2. Every tab holds at least one fold, the Overview included.
    panels = re.split(r'<div class="tabpanel[^"]*" id="panel-', html)[1:]
    need(panels, "the page has no tab panels")
    for p in panels:
        need(FOLD_OPEN.search(p), f"the {p.split(chr(34), 1)[0]!r} tab has nothing that folds")

    # 3. What says to act never folds: the notices above the tabs, and the
    #    Overview's headline and slips, all sit before the first fold.
    first = FOLD_OPEN.search(html)
    if first is None:
        raise Fail("the page has no folds")
    first_fold = first.start()
    for must in ("No lottery SMS", "cannot be checked", 'class="headline"', 'class="runs"'):
        at = html.find(must)
        need(at != -1, f"the page does not carry {must!r}")
        need(at < first_fold, f"{must!r} sits inside a fold, where it can be hidden")

    # 4. A fold remembers itself in one browser key, holding fold ids alone, and
    #    a stored value is checked before it is used.
    keys = re.findall(r'localStorage\.setItem\("([a-z-]+)"', html)
    need(sorted(keys) == ["lotto-folds", "lotto-theme"]
         and html.count("localStorage.setItem(") == 2,
         f"browser storage is written under {keys}, not the theme and the folds alone")
    need("/^fold-[a-z]+$/" in html, "a stored fold id is used unchecked")

    # 5. The pages with no tickets fold their Settings too, below the notice.
    for state in ({"no_dump": True}, {"no_build": True}):
        bare = render_pure(state)
        need('id="fold-settings"' in bare, f"{state}: Settings does not fold")
        fold = FOLD_OPEN.search(bare)
        if fold is None:
            raise Fail(f"{state}: the page has no folds")
        need(bare.find('class="notice') < fold.start(),
             f"{state}: the notice sits inside a fold")


def overview_html(model):
    found = re.search(r'<section class="overview">.*?</section>', render_pure(model), re.S)
    if found is None:
        raise Fail("the page has no Overview")
    return found.group(0)


def running_for(tickets, day):
    view = serve.running_view({"tickets": tickets}, day)
    if view is None:
        raise Fail("a model with tickets drew no answer at all")
    return view


def buy_again_on_overview():
    """INV-93 — the first thing shown is when to buy, on the tray's own calendar."""
    import datetime

    import clock
    import expiry
    import supervise

    temp_home()

    def ticket(game, start, ndraws):
        return {"ref": SENTINEL, "game": game, "start": start, "ndraws": ndraws}

    monday = datetime.date(2026, 11, 2)
    # Four daily draws from Friday: the last falls on `monday` itself.
    daily = ticket("daily", "2026-10-30", 4)
    view = running_for([daily], monday)
    row = view["running"][0]
    need((row["left"], row["final_in_days"], row["buy_soon"]) == (1, 0, True),
         f"a ticket on its last draw day reads {row}")
    final = expiry.final_draw_date("daily", datetime.date(2026, 10, 30), 4)
    need(row["final"] in supervise.expiry_notice("Daily Lotto", final, 1),
         "the page and the tray's notice name different dates")

    after = running_for([daily], monday + datetime.timedelta(days=1))
    need(not after["running"] and after["ran_out"], "the day after, it is not said to have ended")
    later = running_for([daily], monday + datetime.timedelta(days=31))
    need(not later["ran_out"], "a month on, a game given up still says buy again")

    # An old Lotto ticket ending soon, and its successor already bought.
    old, new = ticket("lotto", "2026-10-24", 4), ticket("lotto", "2026-11-01", 10)
    rows = running_for([new, old], monday)["running"]
    need(rows[0]["ndraws"] == 4, "the ticket ending soonest is not listed first")
    need(rows[0]["followed"] and not rows[0]["buy_soon"],
         "a ticket with its successor already bought still says to buy")

    lost = running_for([ticket("keno", "2026-11-01", 5), daily], monday)
    need(lost["unknown"] == 1, "a ticket the calendar cannot place was dropped silently")
    said = overview_html(fixture_model(running=lost))
    need("1 ticket could not be placed" in said, "the page does not say a ticket is missing")

    said = overview_html(fixture_model(running=view))
    need("Buy Daily Lotto soon. Last draw today." in said, f"the headline is wrong: {said[:200]}")
    need(SENTINEL not in said, "the Overview shows a ticket reference")
    gone = overview_html(fixture_model(running=after))
    need("Buy Daily Lotto now." in gone, "a ticket that has ended does not say to buy")
    calm = overview_html(fixture_model(
        running=running_for([ticket("lotto", "2026-11-01", 10)], monday)))
    need("Nothing to buy yet." in calm, "a long-running ticket does not say so")

    # Absence is not "nothing is running".
    unknown = overview_html(fixture_model(running=None))
    need("Not known" in unknown and "Nothing to buy" not in unknown,
         "no calendar answer reads as nothing to buy")
    none = running_for([], monday)
    empty = overview_html(fixture_model(running=none))
    need("No ticket on this page" in empty and "has not reached this app" in empty,
         "an empty list does not say why it may be empty")

    # Nothing running, and a ticket the calendar cannot place: it may be running.
    if broken("unplaced_reads_as_none"):
        real_headline = page._buy_headline
        page._buy_headline = lambda v: real_headline(dict(v, unknown=0))
    unplaced = overview_html(fixture_model(
        running=running_for([ticket("keno", "2026-11-01", 5)], monday)))
    need("Not known when your tickets run out." in unplaced
         and "No ticket on this page" not in unplaced
         and "has not reached this app" not in unplaced,
         "a ticket the calendar cannot place reads as no ticket still to draw")
    need("1 ticket could not be placed" in unplaced, "the page does not say why it is not known")

    # No scored year means no figure: R0.00 would claim it was checked.
    bare = overview_html(fixture_model(running=view, periods={"buckets": []}))
    need("R0.00" not in bare and "nothing to compare" in bare,
         "an unscored year reads as money won or spent")
    tabs = re.findall(r'aria-controls="panel-([a-z]+)"', render_pure(fixture_model()))
    need(tabs[0] == "overview", f"the page opens on {tabs[0]}")

    # One build, two days: a ticket runs down with no rebuild to mark it.
    real_today = clock.today
    start = real_today().isoformat()
    build = lambda: fixture_model(tickets=[ticket("daily", start, 1)])  # noqa: E731
    srv, state, port, _t = serve_on(build)
    host = f"127.0.0.1:{port}"
    try:
        need(serve.refresh(state, build), "the opening refresh was declined")
        need(state.wait_idle(5), "the opening build did not finish")
        need(b"Last draw today" in req(port, "GET", "/", host=host)[2],
             "the draw day does not say last draw today")
        clock.today = lambda: real_today() + datetime.timedelta(days=1)
        try:
            next_day = req(port, "GET", "/", host=host)[2]
        finally:
            clock.today = real_today
        need(b"Buy Daily Lotto now." in next_day,
             "a day on, with no rebuild, the page still counts the ticket as running")
    finally:
        srv.shutdown()


def refused_purchase_on_overview():
    """LOTTO-0001 INV-155 — a purchase message the parser refused is counted on
    the Overview, and a ticket dated past the calendar never raises.

    build_model() runs over an invented dump with a seeded draw record and no
    scoring, so it reads no real data and asks no site.
    """
    import datetime

    import check
    import history
    import tickets

    home = temp_home()
    ms = int(datetime.datetime(2026, 8, 1, 12).timestamp() * 1000)
    body = ("Played R99.00 Lotto for 1 draw(s)\nDate {0} to {0}\n"
            "A: 99 99 99 99 99 99\nRef:" + SENTINEL + ".")
    dump = os.path.join(home, "lotto_sms_raw.txt")
    with open(dump, "w", encoding="utf-8") as fh:
        for n, day in enumerate(("01/01/1970", "31/12/9999")):
            fh.write(f"Row: {n} address=x, date={ms}, body={body.format(day)}\n")
    if broken("refused_purchase_dropped"):
        tickets.unread_purchases = lambda recs: 0
    if broken("far_start_escapes"):
        serve.CANNOT_PLACE = (KeyError, TypeError, ValueError)
    row = {"date": "1970-01-01", "main": [1, 2, 3, 4, 5, 6], "special": 7,
           "issue": None, "source": "stub"}
    real = (serve.DUMP, serve._load_archive, check.check, check.division_gaps,
            dict(history._cache))
    try:
        serve.DUMP = dump
        serve._load_archive = lambda: None
        check.check = check.division_gaps = lambda tk: []
        history._cache.update({("lotto", pf): [row] for pf in (0, 1, 2)})
        model = serve.build_model()
    finally:
        serve.DUMP, serve._load_archive, check.check, check.division_gaps = real[:4]
        history._cache.clear()
        history._cache.update(real[4])
    need(len(model["tickets"]) == 1, "the ordinary ticket beside the refused one was lost")
    view = serve.running_view(model, datetime.date(2026, 8, 2))
    said = overview_html(fixture_model(running=view))
    need("1 ticket could not be placed" in said, "a refused purchase is not said on the page")

    far = {"ref": SENTINEL, "game": "daily", "start": "9999-12-31", "ndraws": 10}
    try:
        view = running_for([far], datetime.date(2026, 8, 2))
    except OverflowError as exc:
        raise Fail("a ticket starting in 9999 raised out of running_view()") from exc
    need(view["unknown"] == 1, "a ticket starting in 9999 is not counted")


def paid_wins_shown():
    """INV-94 — a paid win shows its numbers, and no deadline."""
    temp_home()
    base = fixture_model()["wins"][0]
    paid = dict(base, payment="paid", numbers=[1, 2, 3, 4, 5, 6], drawn_main=[1, 2, 3, 40, 41, 42],
                drawn_special=7, date="2026-06-06", expires="2027-06-06")
    unpaid = dict(base, payment="unpaid", numbers=[11, 12, 13, 14, 15, 16], date="2026-07-07")
    html = render_pure(fixture_model(wins=[paid, unpaid]))
    table = re.search(r'<table id="paid">.*?</table>', html, re.S)
    if table is None:
        raise Fail("a paid win has no table at all")
    need(re.search(r'<span class="ball[^"]*">42</span>', table.group(0)),
         "the paid win's drawn numbers are missing")
    need("Expires" not in table.group(0), "the paid table offers a deadline")
    need("2027-06-06" not in html, "a paid win's deadline is on the page")
    need("6 Jun 2027" not in html, "a paid win's deadline is on the page, in words")
    need('<span class="ball">16</span>' not in table.group(0), "an unpaid win is filed as paid")
    none = render_pure(fixture_model(wins=[unpaid]))
    need("No win here has a matching payment" in none, "no paid win leaves the section blank")


def fold_of(html, key):
    """One fold's markup, or "" when the page has no fold by that id."""
    found = re.search(rf'<details class="[^"]*" id="fold-{key}" open>.*?</details>', html, re.S)
    return found.group(0) if found else ""


def accept_fixture():
    """Four wins on one ticket, told apart by board line and draw date, and a
    Bank's record row for that ticket. Win A is unpaid, so only the accepted
    flag can move it, and its claim date is near, so a marking would show."""
    base = fixture_model()["wins"][0]
    wins = [
        dict(base, line="A", payment="unpaid", date="2026-07-01", expires_in_days=10),
        dict(base, line="B", payment="partly paid", ref_paid_cents=1000,
             ref_computed_cents=10000, date="2026-07-08", expires="2027-07-08"),
        dict(base, line="C", payment="paid", date="2026-06-03", expires="2027-06-03"),
        dict(base, line="D", payment="unpaid", date="2025-05-01", expires="2026-05-01",
             expired=True, expires_in_days=-30),
    ]
    bank = serve.bank_view([{"ref": SENTINEL, "paid_cents": 1000, "computed_cents": 10000,
                             "category": "high", "first_win": "2026-06-03",
                             "reason": None}])
    return wins, bank


def has_win(section, date):
    return f'data-sort="{date}"' in section


ACCEPT_EMPTY = "No win is waiting on the bank that you have not accepted."


def accepting_moves_a_win():
    """LOTTO-0104 INV-116, INV-117 — accepting moves one win out of Not yet paid
    and the Overview count, into Accepted by you, and changes nothing else."""
    wins, bank = accept_fixture()
    plain = render_pure(fixture_model(wins=wins, bank=bank))
    # A, the paid C and the expired D are flagged; B is not.
    flagged = [dict(w, accepted=True) if w["line"] != "B" else w for w in wins]
    taken = render_pure(fixture_model(wins=flagged, bank=bank))

    need(has_win(fold_of(plain, "wins"), "2026-07-01"), "win A is not under Not yet paid")
    need("data-win=" in fold_of(plain, "wins"), "Not yet paid offers no Accept button")
    need(not fold_of(plain, "accepted"), "Accepted by you shows with nothing accepted")

    waiting, accepted = fold_of(taken, "wins"), fold_of(taken, "accepted")
    need(not has_win(waiting, "2026-07-01"), "an accepted win is still under Not yet paid")
    need(has_win(waiting, "2026-07-08"), "a win nobody accepted left Not yet paid")
    need(has_win(accepted, "2026-07-01"), "an accepted win is not under Accepted by you")
    need('<span class="stamp acc">accepted</span>' in accepted,
         "an accepted win is not stamped accepted")
    need(">Undo</button>" in accepted, "an accepted win offers no Undo")
    need('class="soon"' not in accepted and 'class="today"' not in accepted,
         "an accepted win is marked for its near deadline")
    # INV-117: a paid win is never shown as accepted; an expired one in neither.
    need(not has_win(accepted, "2026-06-03"), "a paid win is shown as accepted")
    need(has_win(fold_of(taken, "paid"), "2026-06-03"), "a paid, flagged win left Paid by the bank")
    for sec in (waiting, accepted):
        need(not has_win(sec, "2025-05-01"), "an expired win is listed")

    need("<strong>2 wins</strong>" in fold_of(plain, "prizes"),
         "the Overview does not count both waiting wins")
    need("<strong>1 win</strong>" in fold_of(taken, "prizes"),
         "the Overview still counts an accepted win")

    # Nothing else moves: cut the three folds acceptance may change, and the
    # rest of the two pages must be the same bytes.
    def rest(html):
        return re.sub(r'<details class="[^"]*" id="fold-(wins|accepted|prizes)" open>.*?</details>',
                      "", html, flags=re.S)

    need(rest(plain) == rest(taken), "accepting a win changed the page outside its three sections")

    # With every waiting win accepted, both empty states say so.
    alone = render_pure(fixture_model(wins=[dict(wins[0], accepted=True)], bank=bank))
    need(alone.count(ACCEPT_EMPTY) == 2,
         "with every waiting win accepted, the two empty states do not say so")


def accept_route_guards():
    """LOTTO-0104 INV-116, INV-118 to INV-120 — POST /accept writes only a
    current win's key, the page reads the store at every GET /, and an
    unreadable store reads as empty."""
    temp_home()
    wins, bank = accept_fixture()
    stub = Stub(fixture_model(wins=wins, bank=bank))
    srv, state, port, _t = serve_on(stub)
    host = f"127.0.0.1:{port}"
    store = serve.ACCEPTED
    tok = {"X-Lotto-Token": "tok"}

    def post(body, headers=tok):
        st, _h, data = req(port, "POST", "/accept", host=host, headers=headers, body=body)
        return st, data

    def page_now():
        return req(port, "GET", "/", host=host)[2].decode()

    def stored():
        return open(store, "rb").read() if os.path.exists(store) else None

    # GET / and POST /accept judge deadlines on the day served (INV-135), so a
    # fixed day keeps the fixture's waiting wins waiting after their 2027 dates.
    real_today = clock.today
    clock.today = lambda: datetime.date(2026, 8, 1)
    try:
        need(serve.refresh(state, stub), "the opening refresh was declined")
        need(state.wait_idle(5), "the opening build did not finish")
        status = req(port, "GET", "/status", host=host)[2]
        html = page_now()
        # Win A's own button: the key the page carries is the one posted.
        keys = [json.loads(unescape(k))
                for k in re.findall(r'data-win="([^"]*)"', fold_of(html, "wins"))]
        key_a = next((k for k in keys if k.get("line") == "A"), None)
        if key_a is None:
            raise Fail("win A's row under Not yet paid carries no data-win key to post")
        need(set(key_a) == set(WIN_KEY), f"data-win holds {sorted(key_a)}, not the six fields")

        # Refused, each with the store untouched (absent, here).
        refused = [
            ({"win": key_a, "accepted": True}, {}, 403, "no token"),
            ({"win": accept_key(wins[2]), "accepted": True}, tok, 409, "a paid win"),
            ({"win": dict(key_a, line="Z"), "accepted": True}, tok, 409, "a key naming no win"),
            ({"win": key_a, "accepted": False}, tok, 409, "an undo of a key not stored"),
            ({"win": key_a}, tok, 400, "a body missing accepted"),
            ({"win": dict(key_a, extra=1), "accepted": True}, tok, 400, "a seventh field"),
        ]
        for body, hdrs, want, label in refused:
            st, _ = post(body, hdrs)
            need(st == want, f"{label}: expected {want}, got {st}")
            need(stored() is None, f"{label}: the store was written")

        st, data = post({"win": key_a, "accepted": True})
        need(st == 200, f"accepting a waiting win: expected 200, got {st}")
        need(json.loads(data) == {"accepted": 1}, f"the reply is {data!r}, not the count")
        saved = json.loads(stored() or b"null")
        need(isinstance(saved, dict) and set(saved) == {"version", "accepted"},
             f"the store holds {saved!r}")
        need(all(set(e) == set(WIN_KEY) for e in saved["accepted"]),
             "a store entry holds something other than the six key fields")
        need(saved["accepted"] == [accept_key(wins[0])],
             f"the store holds {saved['accepted']!r}, not win A's key")
        html = page_now()
        need(has_win(fold_of(html, "accepted"), "2026-07-01")
             and not has_win(fold_of(html, "wins"), "2026-07-01"),
             "after the accept, GET / does not list the win under Accepted by you alone")
        need(req(port, "GET", "/status", host=host)[2] == status,
             "GET /status changed with an accept")

        before = stored()
        for body, label in (({"win": key_a, "accepted": True}, "a second accept"),
                            ({"win": accept_key(wins[1]), "accepted": False},
                             "an undo of a key not stored")):
            st, _ = post(body)
            need(st == 409, f"{label}: expected 409, got {st}")
            need(stored() == before, f"{label}: the store changed")

        st, data = post({"win": key_a, "accepted": False})
        need(st == 200 and json.loads(data) == {"accepted": 0}, f"the undo: got {st} {data!r}")
        html = page_now()
        need(has_win(fold_of(html, "wins"), "2026-07-01")
             and not fold_of(html, "accepted"),
             "after the undo, GET / does not list the win under Not yet paid again")

        # An unreadable store reads as empty, and the page says so.
        st, _ = post({"win": key_a, "accepted": True})
        need(st == 200, f"the second accept after the undo: got {st}")
        with open(store, "w") as fh:
            fh.write("{")
        html = page_now()
        need(has_win(fold_of(html, "wins"), "2026-07-01"),
             "with the store unreadable, the win is not under Not yet paid")
        need(not fold_of(html, "accepted"), "an unreadable store still shows wins as accepted")
        need("Your accepted wins could not be read" in fold_of(html, "wins"),
             "the page does not say the store could not be read")

        # LOTTO-0111: an accept against a store that cannot be read is refused
        # and leaves its bytes as they were - malformed, a version this code
        # does not know, or a file it cannot open. Writing would replace every
        # earlier acceptance with the one just pressed.
        v2 = json.dumps({"version": 2, "accepted": [], "more": {}})
        for content, mode, label in (("{", None, "a malformed store"),
                                     (v2, None, "a version-2 store"),
                                     (json.dumps({"version": 1, "accepted": []}),
                                      0, "a store it cannot open")):
            with open(store, "w") as fh:
                fh.write(content)
            if mode is not None:
                os.chmod(store, mode)
            try:
                if mode is not None and os.access(store, os.R_OK):
                    print("  (skipped the unopenable store: this user reads a 000 file)")
                    continue
                for body in ({"win": key_a, "accepted": True},
                             {"win": key_a, "accepted": False}):
                    st, _ = post(body)
                    need(st == 500, f"{label}: an accept or undo got {st}, not 500")
            finally:
                os.chmod(store, 0o600)
            need(stored() == content.encode(), f"{label}: POST /accept rewrote it")
    finally:
        clock.today = real_today
        srv.shutdown()


def bank_record_shown():
    """INV-104 — every difference with the bank is listed with both figures;
    agreements are counted; no payout data never reads as agreement."""
    temp_home()

    def rec(category, paid, computed, first_win=None, reason=None):
        return {"ref": SENTINEL, "paid_cents": paid, "computed_cents": computed,
                "category": category, "first_win": first_win, "reason": reason}

    # The builder half, on synthetic records: agreements drop out, nothing is
    # adopted from the bank, and an empty list stays "no data".
    records = [rec("agree", 500, 500, "2026-06-06"),
               rec("low", 900, 400, "2026-07-07", "feed_price"),
               rec("unexplained", 300, 0)]
    def viewed(recs):
        v = serve.bank_view(recs)
        if v is None:
            raise Fail("records reached the page as no data")
        return v

    view = viewed(records)
    need(serve.bank_view([]) is None, "no payout data reached the page as agreement")
    need(view["agree"] == 1, f"agreements miscounted: {view}")
    lows = [r for r in view["differ"] if r["category"] == "low"]
    need(lows and lows[0]["paid_cents"] == 900 and lows[0]["computed_cents"] == 400,
         "the bank's figure replaced the app's")
    need(all(r["category"] != "agree" for r in view["differ"]), "an agreement is listed")
    need(lows[0]["why"] and lows[0]["why"] != "feed_price", "the reason is not in words")

    view["differ"] += [viewed([rec("unpaid", None, 700, "2026-05-05")])["differ"][0],
                       viewed([rec("no_ticket", 200, None)])["differ"][0]]
    html = render_pure(fixture_model(bank=view))
    table = re.search(r'<table id="bank">.*?</table>', html, re.S)
    if table is None:
        raise Fail("the differences have no table")
    rows = re.findall(r"<tr[ >].*?</tr>", table.group(0).split("<tbody>", 1)[1], re.S)
    need(len(rows) == 4, f"{len(rows)} rows for 4 differences")
    by_cat = {}
    for r in rows:
        for c in ("LESS", "no record of paying", "no win found", "no purchase SMS"):
            if c in r:
                by_cat[c] = r
    need(len(by_cat) == 4, f"a difference is not said in its own words: {sorted(by_cat)}")
    low = by_cat["LESS"]
    need("R9.00" in low and "R4.00" in low, "a disagreement does not show both figures")
    need("Why:" in low, "a disagreement does not say why")
    need("no payment in your messages" in by_cat["no record of paying"],
         "an unpaid win's missing payment is not said")
    need("R0.00" in by_cat["no win found"] and "not checkable" not in by_cat["no win found"],
         "a checked zero reads as not checkable")
    need("not checkable" in by_cat["no purchase SMS"]
         and "R0.00" not in by_cat["no purchase SMS"],
         "a reference nothing could score reads as a checked zero")
    need("agree on 1 ticket." in html, "the agreements are not counted")

    for empty in (None, {}):
        bare = render_pure(fixture_model(bank=empty))
        panel = bare.split('id="panel-bank"', 1)[1].split("</details>", 1)[0]
        need("nothing here has been compared" in panel,
             "no payout data does not say nothing was compared")
        need("agree" not in panel.replace("the bank agreeing", "")
             and "<table" not in panel,
             "no payout data reads as agreement")


def games_by_their_names():
    """INV-95 — the reader sees a game's name, never the internal pool key."""
    temp_home()
    entry = fixture_model()["entries"][0]
    entries = [dict(entry, game=g, plus_flag=f) for g, f in
               (("lotto", 2), ("powerball", 1), ("daily", 0))]
    html = render_pure(fixture_model(entries=entries))
    body = html.split("<body>", 1)[1].split("<script>", 1)[0]
    shown = re.sub(r"<[^>]+>", " ", body)
    found = re.findall(r"\b(?:lotto|powerball|daily)/[0-9]", shown)
    need(not found, f"the reader is shown pool keys: {found}")
    for name in ("Lotto 5 Max", "PowerBall XTRA", "Daily Lotto"):
        need(name in shown, f"{name} is not on the page")
    need('data-pool="lotto/2"' in html and 'value="lotto/2"' in html,
         "the filter no longer has a key to match on")
    odd = render_pure(fixture_model(entries=[dict(entry, game="lotto", plus_flag=9)]))
    need("lotto/9" in re.sub(r"<[^>]+>", " ", odd), "an unknown pool is given a guessed name")


def filters_say_what_they_hide():
    """INV-101 — a filter never hides "not checkable" without saying so.

    The page cannot be clicked from here, so this reads what the script works
    from: each row's data-check must agree with its Won cell, the note must be
    present and start hidden, and the script must count hidden uncheckable rows
    into it. The script's arithmetic is checked by hand in a browser.
    """
    temp_home()
    entry = fixture_model()["entries"][0]
    entries = [
        dict(entry, bought="2026-07-01", won_cents=0),
        dict(entry, bought="2025-03-04", won_cents=None, scorable=False,
             reason="no draw record", draws_covered=None),
        dict(entry, bought=None, won_cents=None, scorable=False,
             reason="no purchase date", draws_covered=None),
    ]
    html = render_pure(fixture_model(entries=entries))
    table = html.split('id="entries"', 1)[1].split("</table>", 1)[0]
    rows = re.findall(r"<tr [^>]*data-check=\"(\w+)\"[^>]*>(.*?)</tr>", table, re.S)
    need(len(rows) == 3, f"expected 3 entry rows carrying data-check, found {len(rows)}")
    for check, cells in rows:
        uncheckable = re.search(r"not checkable(</span>)?</td>", cells) is not None
        need(check == ("no" if uncheckable else "yes"),
             f"a row's data-check={check!r} disagrees with its Won cell")
    years = re.search(r'<select id="yearfilter">(.*?)</select>', html, re.S)
    need(years is not None, "there is no year filter")
    need(re.findall(r'value="(\d*)"', years.group(1) if years else "")
         == ["", "2026", "2025"],
         "the year filter is not 'all' then newest first, or offers an empty year")
    cf = re.search(r'<select id="checkfilter">(.*?)</select>', html, re.S)
    need(cf is not None, "there is no checked filter")
    need((cf.group(1) if cf else "").startswith('<option value="">'),
         "the checked filter does not open unfiltered")
    need(re.search(r'<p id="filternote"[^>]*\bhidden\b', html),
         "the filter note is missing, or is shown before any filter is on")
    js = page.JS
    need('getElementById("filternote")' in js, "the script never writes the note")
    need('if(r.getAttribute("data-check")==="no")hiddenNo++' in js,
         "the script does not count the hidden uncheckable entries")


def app_icon_in_page():
    """INV-87 — the browser tab shows the app's own icon, with no route for it."""
    import base64

    temp_home()
    build = lambda: fixture_model()  # noqa: E731
    srv, state, port, _t = serve_on(build)
    host = f"127.0.0.1:{port}"
    try:
        # Before any build: the states with no tickets carry the icon too.
        for when in ("before the build", "after the build"):
            page_bytes = req(port, "GET", "/", host=host)[2].decode()
            link = re.search(r'<link rel="icon" type="image/svg\+xml" '
                             r'href="data:image/svg\+xml;base64,([^"]+)">', page_bytes)
            if link is None:
                raise Fail(f"the page has no icon {when}")
            with open(os.path.join(ROOT, "icons", "tray-running.svg"), "rb") as fh:
                need(base64.b64decode(link.group(1)) == fh.read(),
                     "the tab icon is not the tray's icon")
            if when == "before the build":
                need(serve.refresh(state, build), "the opening refresh was declined")
                need(state.wait_idle(5), "the opening build did not finish")
        need(req(port, "GET", "/favicon.ico", host=host)[0] == 404,
             "the icon has a route: LOTTO-0014 §4.1 names none for it")
    finally:
        srv.shutdown()
    need('rel="icon"' not in render_pure(fixture_model()),
         "page.py found an icon nobody gave it, so it read the disk")


def typeface_in_page():
    """INV-96 — the stylesheet carries the page's own typeface, and works without."""
    import base64

    temp_home()
    srv, _state, port, _t = serve_on(lambda: fixture_model())
    try:
        style = req(port, "GET", "/style.css", host=f"127.0.0.1:{port}")[2].decode()
    finally:
        srv.shutdown()
    face = re.search(r'@font-face\{[^}]*src:url\(data:font/woff2;base64,([A-Za-z0-9+/=]+)\)',
                     style)
    if face is None:
        raise Fail("the stylesheet carries no typeface")
    font_dir = os.path.join(ROOT, "fonts")
    with open(os.path.join(font_dir, "AtkinsonHyperlegibleNext-latin-wght.woff2"), "rb") as fh:
        need(base64.b64decode(face.group(1)) == fh.read(),
             "the stylesheet's typeface is not the file in fonts/")
    need(os.path.exists(os.path.join(font_dir, "OFL.txt")),
         "the typeface ships without its licence, which its licence requires")
    bare = page.stylesheet(None)
    need("@font-face" not in bare,
         "page.py found a typeface nobody gave it, so it read the disk")
    need(re.search(r'body\{font:[^;}]*"Atkinson Hyperlegible Next",system-ui,sans-serif', bare),
         "with no typeface file the page has no system font to fall back on")


def style_is_kept():
    """INV-143 — the browser may keep the stylesheet, and nothing else.

    Only at the address the page names, which carries a hash of the content:
    a changed stylesheet gets a new address, so a kept one is never stale.
    """
    temp_home()
    if broken("style_not_kept"):
        serve.KEPT_HEADERS = serve.SECURITY_HEADERS
    if broken("style_never_stored"):
        serve.KEPT_HEADERS = tuple((k, "no-store, " + v if k == "Cache-Control" else v)
                                   for k, v in serve.KEPT_HEADERS)
    if broken("style_open_to_other_sites"):
        serve.SAME_ORIGIN = ()
    if broken("style_address_fixed"):
        import types
        serve.hashlib = types.SimpleNamespace(
            sha256=lambda data: types.SimpleNamespace(hexdigest=lambda: "0" * 64))

    def address_and(check):
        srv, state, port, _t = serve_on(lambda: fixture_model())
        host = f"127.0.0.1:{port}"
        try:
            state.finish(fixture_model())
            _st, hdrs, body = req(port, "GET", "/", host=host)
            check_headers(hdrs, "GET /")  # the page itself: no-store
            html = body.decode()
            need(SENTINEL in html, "the fixture page shows no ticket")
            need("<style" not in html and "@font-face" not in html,
                 "the page still sends its styles with every load")
            links = re.findall(r'<link rel="stylesheet" href="([^"]+)">', html)
            need(len(links) == 1, f"the page names {len(links)} stylesheets")
            if check:
                check(port, host, links[0])
            return links[0]
        finally:
            srv.shutdown()

    def served(port, host, address):
        st, hdrs, body = req(port, "GET", address, host=host)
        low = {k.lower(): v for k, v in hdrs.items()}
        need(st == 200, f"GET {address}: got {st}")
        need(low.get("content-type") == "text/css; charset=utf-8",
             f"the stylesheet is served as {low.get('content-type')!r}")
        kept = low.pop("cache-control", "")
        rules = {d.strip() for d in kept.split(",")}
        ages = [int(d[8:]) for d in rules if re.fullmatch(r"max-age=\d+", d)]
        need({"immutable", "private"} <= rules and not {"no-store", "no-cache"} & rules
             and ages and ages[0] >= 30 * 86400,
             f"the browser may not keep the stylesheet: {kept!r}")
        check_headers({**low, "Cache-Control": "no-store"}, "GET /style.css")
        need(low.get("cross-origin-resource-policy") == "same-origin",
             "another site's page may load the stylesheet, and so tell that this app runs")
        need(not set(low) - EXPECTED_HEADERS
             - {"content-type", "cross-origin-resource-policy"}, "an unexpected header")
        need(body.decode() == page.stylesheet(serve.APP_FONT), "not the page's stylesheet")
        need(SENTINEL.encode() not in body, "the stylesheet holds a ticket")
        for other in ("/style.css", "/style.css?v=old"):
            st, hdrs, _b = req(port, "GET", other, host=host)
            need(st == 200, f"GET {other}: got {st}")
            check_headers(hdrs, f"GET {other}")

    first = address_and(served)
    need(address_and(None) == first, "the address changes though the styles did not")
    real_css = page.CSS
    try:
        page.CSS = real_css + "/* changed */"
        need(address_and(None) != first,
             "changed styles keep the old address, so the browser shows the old ones")
    finally:
        page.CSS = real_css


def matched_balls_marked():
    """INV-97 - a win's balls say what matched, by the engine's own rule."""
    from types import SimpleNamespace

    import check

    def filled(cell):
        balls = re.findall(r'<span class="ball( special)?( miss)?">(\d+)</span>', cell)
        need(balls, "a numbers cell holds no balls")
        return ([int(n) for sp, miss, n in balls if not sp and not miss],
                [int(n) for sp, miss, n in balls if sp and not miss])

    combos = [
        # The PowerBall equal to a chosen MAIN number is the trap: it is no match.
        ("powerball", [12, 14, 22, 35, 41], 3, [5, 14, 28, 39, 48], 12),
        ("powerball", [7, 14, 22, 35, 41], 12, [5, 14, 28, 39, 48], 12),
        ("powerball", [5, 14, 28, 39, 48], 1, [5, 14, 28, 39, 48], 2),
        # The bonus counts against every number on the board, Multiplay included.
        ("lotto", [4, 11, 19, 21, 38, 52], None, [4, 11, 19, 30, 46, 49], 21),
        ("lotto", [4, 11, 19, 27, 38, 52], None, [4, 11, 19, 30, 46, 49], 21),
        ("lotto", [4, 11, 19, 21, 38, 52, 1, 2], None, [4, 11, 19, 30, 46, 49], 21),
        ("daily", [3, 8, 17, 25, 33], None, [3, 8, 18, 26, 34], None),
    ]
    for game, mine, special, drawn, drawn_special in combos:
        cells = page._win_number_cells({
            "game": game, "numbers": mine, "special": special,
            "drawn_main": drawn, "drawn_special": drawn_special})
        chosen, shown = re.findall(r'<td class="nums">(.*?)</td>', cells)
        hits, special_hit = check.match(
            SimpleNamespace(game=game), (None, mine, special),
            {"main": drawn, "special": drawn_special})
        my_main, my_special = filled(chosen)
        their_main, their_special = filled(shown)
        bonus = 1 if game == "lotto" and special_hit else 0
        need(len(my_main) == hits + bonus,
             f"{game}: {len(my_main)} chosen balls filled, the engine matched "
             f"{hits} and {bonus} bonus")
        need(len(their_main) == hits,
             f"{game}: {len(their_main)} drawn balls filled, the engine matched {hits}")
        if game == "powerball":
            need(bool(my_special) == special_hit,
                 f"chosen PowerBall filled={bool(my_special)}, engine says {special_hit}")
        if drawn_special is not None:
            need(bool(their_special) == special_hit,
                 f"{game}: drawn special filled={bool(their_special)}, "
                 f"engine says {special_hit}")

    # Against numbers nobody has, "did not match" cannot be said.
    for absent in ({"numbers": [1, 2, 3], "drawn_main": []},
                   {"numbers": [], "drawn_main": [1, 2, 3]}):
        unknown = page._win_number_cells(dict(absent, game="lotto"))
        need(" miss" not in unknown, "a ball is hollow against an unknown set")
        need("not recorded" in unknown, "an absent set is not said in words")
    # A ticket's own numbers, with no draw beside them, are not marked either way.
    boards = page._boards_cell([{"line": "A", "numbers": [1, 2, 3], "special": None}])
    need(" miss" not in boards, "a ball with no draw beside it is hollow")
    # The reader is told what the two looks mean, once, where they can appear.
    key = 'class="ballkey"'
    need(render_pure(fixture_model()).count(key) == 1, "the wins do not explain the balls")
    need(key not in render_pure(fixture_model(wins=[])), "a key explains balls that are not there")


def period_bars_say_the_figures():
    """INV-98 - a period's bars draw its two figures, and a zero draws nothing."""
    def widths(spend, won):
        bars = page._period_bars({"spend_cents": spend, "won_cents": won})
        need('aria-hidden="true"' in bars, "the bars repeat the figures to a screen reader")
        got = re.findall(r'class="fill (spent|gain)" style="width:([0-9.]+)%"', bars)
        need(len(got) == 2, "a period does not draw both its bars")
        return dict((k, float(v)) for k, v in got)

    even = widths(8000, 4000)
    need(even["spent"] == 100 and even["gain"] == 50,
         f"R80 against R40 draws {even}, not full and half")
    need(widths(4000, 8000)["gain"] == 100, "a win bigger than the spend overruns its track")
    need(widths(8000, 0)["gain"] == 0, "a checked R0.00 draws a bar")
    need(widths(0, 0) == {"spent": 0, "gain": 0}, "two zeroes draw a bar")
    need(0 < widths(10000000, 50)["gain"] < 5, "a small win beside a large spend vanishes")
    model = fixture_model()
    model["periods"] = dict(model["periods"], current_month={"key": "2031-01", "label": "January 2031"})
    row = re.search(r'<tr data-period="2031-01".*?</tr>', render_pure(model), re.S)
    if row is None:
        raise Fail("the unscored month has no row")
    need("fill" not in row.group(0), "a month nobody checked draws a bar")
    need('colspan="3"' in row.group(0), "the unscored month's sentence does not span the row")


def _sast(day, hour, minute=0):
    """A South African time on 2031-01-`day`. The rule reads no clock of its own."""
    return datetime.datetime(2031, 1, day, hour, minute, tzinfo=clock.SAST)


def evening_check_when_due():
    """INV-102 — the evening check runs once a 22:00 has passed since the last one.

    Keyed on the newest 22:00 rather than on today's, so an evening the machine
    slept through is caught up on waking rather than waiting a further day.
    """
    real_at, real_due = supervise.CHECK_AT, supervise.check_due
    if broken("check_an_hour_late"):
        supervise.CHECK_AT = datetime.time(23, 0)
    if broken("missed_evening_waits"):
        # RED-TEST: only TODAY's 22:00 counts, so a night slept through is lost.
        supervise.check_due = lambda last, now: last < now.replace(
            hour=supervise.CHECK_AT.hour, minute=0) <= now
    try:
        due = supervise.check_due
        need(not due(_sast(5, 21), _sast(5, 21, 59)), "due before 22:00")
        need(due(_sast(5, 21), _sast(5, 22)), "not due at 22:00")
        need(not due(_sast(5, 22, 1), _sast(5, 23, 30)), "due twice in one evening")
        need(not due(_sast(5, 22, 1), _sast(6, 21, 59)), "due before the next evening")
        need(due(_sast(5, 22, 1), _sast(6, 22)), "not due the next evening")
        need(due(_sast(5, 20), _sast(6, 1)), "an evening slept through is not caught up")
        # Starting the tray IS a check: the server's opening build fetches results.
        started = supervise.EveningCheck(_sast(5, 23))
        need(not started.due(_sast(5, 23, 5)), "due straight after a late start")
        need(started.due(_sast(6, 22)), "a late start never checks again")
    finally:
        supervise.CHECK_AT, supervise.check_due = real_at, real_due


def evening_check_reports_only_wins():
    """INV-103 — the evening check is quiet unless it finds a win or keeps failing.

    The user's decisions of 2026-11-06 and 2026-11-11: notify on a win only; on
    a failure, retry at the next evening and say so after a full day of failing,
    which is the second failed evening in a row. Said once, until one succeeds.
    """
    done, failed = supervise.REFRESH_DONE, supervise.REFRESH_FAILED
    won = {"new_wins": 1, "new_cents": 5000}
    real_finished = supervise.EveningCheck.finished
    real_after = supervise.CHECK_FAILURES_BEFORE_NOTICE
    if broken("evening_says_no_wins"):
        def chatty(self, outcome, found):
            said = real_finished(self, outcome, found)
            return said or ([supervise.refresh_message(outcome, found)]
                            if outcome == done else [])
        supervise.EveningCheck.finished = chatty
    if broken("evening_failure_said_at_once"):
        supervise.CHECK_FAILURES_BEFORE_NOTICE = 1
    try:
        check = supervise.EveningCheck(_sast(5, 9))
        need(check.finished(done, None) == [], "spoke with nothing to compare")
        need(check.finished(done, {"new_wins": 0, "new_cents": 0}) == [], "spoke with no new win")
        need(check.finished(done, won) == [supervise.refresh_message(done, won)],
             "a new win went unsaid")
        need(check.finished(failed, None) == [], "one failed evening was announced")
        notice = check.finished(failed, None)
        need(notice == [supervise.CHECK_FAILING_NOTICE], "two failed evenings went unsaid")
        need(notice[0] in supervise.FAULT_NOTICES, "the failure is not shown as a fault")
        need(not re.search(r"\d", notice[0]), "the failure notice carries a figure")
        need(check.finished(failed, None) == [], "the failure was said twice")
        need(check.finished(supervise.REFRESH_BUSY, None) == [], "a busy refresh spoke")
        need(check.finished(failed, None) == [], "a success did not restart the count")
        need(check.finished(supervise.REFRESH_RUNNING, None) == [], "a long build spoke")
        need(check.finished(failed, None) == [supervise.CHECK_FAILING_NOTICE],
             "a long build counted as a success")
    finally:
        supervise.EveningCheck.finished = real_finished
        supervise.CHECK_FAILURES_BEFORE_NOTICE = real_after


# ------------------------------------------------- LOTTO-0015: the AppImage


# Not this machine's folder, so a notice that printed the real data path
# instead of the model's would fail.
FIXTURE_DATA_DIR = "/home/fixture-user/.local/share/LottoTracker"


def no_dump_names_folder():
    """LOTTO-0015 INV-110 — the no-messages notice says where, and how to fill it."""
    temp_home()
    html = render_pure({"no_dump": True, "data_dir": FIXTURE_DATA_DIR,
                        "settings": {"autostart": False, "open_on_start": True}})
    need(FIXTURE_DATA_DIR in html, "the notice does not name the data folder")
    need("not zero wins" in html, "the notice does not say this is not zero wins")
    need("find_lotto_sms.py" not in html,
         "the notice names find_lotto_sms.py, which writes nothing")
    need("KDE Connect" in html, "the notice names no way in that writes the file")
    # LOTTO-0002 §6: nothing beneath it may read as "you have won nothing".
    # "<table " with the space: the page's script mentions "<table" as text.
    body = html.split("<script>")[0] + html.split("</script>")[-1]
    for bad in ("<table ", "<table>", "R0.00", "No unexpired winning"):
        need(bad not in body, f"{bad!r} renders beneath the no-messages notice")


# LOTTO-0106 INV-127: what the phone's page may never name, in any letter case.
DESKTOP_WORDS = ("tray", "kde connect", "python3", "autostart")


def android_page_wording():
    """LOTTO-0106 INV-127 — the phone's page names no desktop thing, script included.

    Every notice state fixture_model() can produce, each rendered twice: on the
    phone none of the words may appear, and on the desktop the same state must
    still say what it said, so a branch that dropped a sentence for both is seen.
    """
    temp_home()
    settings = {"autostart": False, "open_on_start": True}
    states = {
        "built": fixture_model(),
        "building": fixture_model(building=True, built=None),
        "no_dump": {"no_dump": True, "data_dir": FIXTURE_DATA_DIR, "settings": settings},
        "no_tickets": {"no_tickets": True, "data_dir": FIXTURE_DATA_DIR,
                       "settings": settings},
        "no_build": {"no_build": True, "settings": settings},
        "error": {"error": {"what": "unreachable", "pools": ["lotto"]},
                  "settings": settings},
        "stale": fixture_model(stale=True),
        "restored": fixture_model(restored=True),
        "battery_saver": fixture_model(stale=True, battery_saver=True),
        **{f"failed_{cause}": {"error": {"what": "archive_results.json", "cause": cause,
                                         "pools": ["lotto"]}, "settings": settings}
           for cause in ("unreachable", "refused", "unreadable", "archive")},
        "no_archive": fixture_model(no_archive=True),
        "quiet": fixture_model(sms_quiet={"newest": "2026-07-01", "days": 20}),
        "quiet_none": fixture_model(sms_quiet={"newest": None, "days": None}),
    }
    for name, model in states.items():
        html = render_pure(dict(model, platform="android")).lower()
        for word in DESKTOP_WORDS:
            need(word not in html, f"{name}: the phone's page says {word!r}")
    for word in DESKTOP_WORDS:
        need(word not in page.stylesheet(None).lower(),
             f"the phone's stylesheet says {word!r}")
    desktop = {n: render_pure(dict(m, platform="desktop")) for n, m in states.items()}
    need("KDE Connect" in desktop["no_dump"], "the desktop no-messages notice lost its way in")
    need("tray menu" in desktop["no_archive"], "the desktop older-results notice lost its menu")
    need("KDE Connect" in desktop["quiet"], "the desktop quiet notice lost its check")
    need('id="autostart"' in desktop["built"], "the desktop lost its autostart switch")
    phone_no_dump = render_pure(dict(states["no_dump"], platform="android"))
    need("Permissions → SMS" in phone_no_dump,
         "the phone's no-messages notice does not name the SMS permission")
    # An install through an app store never meets the restricted-settings
    # step, and a downloaded file is blocked before it (LOTTO-0106 §4.7).
    need("restricted" not in phone_no_dump.lower(),
         "the phone's no-messages notice names a step no install meets")


def android_return_rule():
    """LOTTO-0106 INV-130 — returning to the app downloads only on Wi-Fi, per the choice.

    should_rebuild() is the whole decision; Kotlin passes it the network and
    the count of messages just imported. Each row is one (written, metered,
    choice, seconds since the last build) and the answer it must give.
    """
    import android_entry
    rule = android_entry.should_rebuild
    if broken("metered_rebuilds"):
        def rule(written, metered, choice, built_at, now):
            return android_entry.should_rebuild(written, False, choice, built_at, now)
    if broken("interval_ignored"):
        def rule(written, metered, choice, built_at, now):
            return android_entry.should_rebuild(
                written, metered, "always" if choice != "off" else choice, built_at, now)
    hour, day = 60 * 60, 24 * 60 * 60
    rows = [
        (0, True, "always", day, False),   # mobile data: never by itself
        (5, True, "always", day, False),   # not even for a new SMS
        (5, False, "off", day, False),     # off on Wi-Fi: never
        (0, False, "always", 1, True),     # always: every return
        (0, False, "hourly", hour - 60, False),
        (0, False, "hourly", hour, True),
        (1, False, "hourly", 60, True),    # a new SMS on Wi-Fi rebuilds
        (0, False, "daily", day - 60, False),
        (0, False, "daily", day, True),
        (0, False, "weekly", 7 * day - 60, False),
        (0, False, "weekly", 7 * day, True),
        (0, False, "unknown", day * 30, False),
    ]
    now = 10_000_000.0
    for written, metered, choice, ago, want in rows:
        got = rule(written, metered, choice, now - ago, now)
        need(got is want, f"written={written} metered={metered} {choice} "
             f"{ago}s ago: rebuild={got}, want {want}")
    # LOTTO-0156: a failed build is retried on the next return, whatever the
    # interval, but never against "mobile data" or "off".
    for metered, choice, want in ((False, "weekly", True), (True, "weekly", False),
                                  (False, "off", False)):
        got = android_entry.should_rebuild(0, metered, choice, now - 60, now,
                                           failed=not broken("failure_not_retried"))
        need(got is want, f"after a failure, metered={metered} {choice}: rebuild={got}")
    # On Wi-Fi the default must be "every return", the user's choice.
    import supervise
    need(supervise.WIFI_REFRESH_DEFAULT == "always", "the Wi-Fi default is not 'always'")


def android_return_state():
    """LOTTO-0106 INV-142 — what returning to the app keeps, clears and measures.

    resume() with stand-in servers and serve.refresh() run on the spot: it
    clears the re-buy pause, counts an interval by a clock that runs while the
    phone sleeps, and remembers a message that a return on mobile data could
    not rebuild for. It, refresh() and stop_server() act on the server that is
    running once the lock is theirs, not on one they read before waiting.
    """
    import contextlib
    import threading
    import time
    import types

    import android_entry
    import supervise
    rebuilt = []

    def refresh_now(state, builder):
        rebuilt.append(state)
        builder()
        return True

    def running(name):
        closed = []
        server = types.SimpleNamespace(shutdown=lambda: closed.append(name),
                                       server_close=lambda: None)
        state = types.SimpleNamespace(stale=False, name=name, closed=closed)
        return (server, state, 1, name)

    asleep = [0]
    real = (serve.refresh, serve.build_model, supervise.read_settings,
            time.clock_gettime, android_entry._lock, android_entry._elapsed)
    try:
        serve.refresh = refresh_now
        serve.build_model = lambda: {}
        supervise.read_settings = lambda: {"wifi_refresh": "hourly"}
        # Only the clock that counts sleep moves while the phone is asleep.
        time.clock_gettime = lambda clock: time.monotonic() + (
            asleep[0] if clock == time.CLOCK_BOOTTIME else 0)
        if broken("clock_stops_asleep"):
            android_entry._elapsed = time.monotonic
        android_entry._running = running("first")
        android_entry._unread = False
        android_entry._build()
        supervise._warn_state_unsaved = True
        got = android_entry.resume(0, False)
        need(got is not None and got[:2] == (1, "first"), f"resume() returned {got!r}")
        if broken("return_keeps_pause"):
            supervise._warn_state_unsaved = True
        need(not supervise._warn_state_unsaved,
             "the re-buy pause survived a return to the app")
        need(not rebuilt, "an hourly choice rebuilt at once")
        asleep[0] = 2 * 60 * 60
        android_entry.resume(0, False)
        need(len(rebuilt) == 1, "an hourly choice did not rebuild after two hours asleep")
        android_entry.resume(0, False)
        need(len(rebuilt) == 1, "a build did not restart the hour")

        # A build that failed is retried on the next return, inside the hour.
        android_entry._running[1].stale = True
        real_rule = android_entry.should_rebuild
        if broken("failure_not_passed"):
            def without_failure(*args, failed=False):
                return real_rule(*args)
            android_entry.should_rebuild = without_failure
        try:
            android_entry.resume(0, False)
        finally:
            android_entry.should_rebuild = real_rule
            android_entry._running[1].stale = False
        need(len(rebuilt) == 2, "a return after a failed build did not rebuild")
        rebuilt.pop()

        # A ticket SMS read on mobile data waits for the next Wi-Fi return.
        real_append = android_entry.watch_sms.append_new

        def wrote_one(messages, path=""):
            return 1
        android_entry.watch_sms.append_new = wrote_one
        try:
            android_entry.import_messages([])
        finally:
            android_entry.watch_sms.append_new = real_append
        android_entry.resume(1, True)
        need(len(rebuilt) == 1, "a return on mobile data rebuilt")
        if broken("import_forgotten"):
            android_entry._unread = False
        android_entry.resume(0, False)
        need(len(rebuilt) == 2, "a ticket imported on mobile data never reached the page")

        if broken("server_unlocked"):
            android_entry._lock = contextlib.nullcontext()
        asleep[0] += 2 * 60 * 60  # so resume() rebuilds
        for fn, args in ((android_entry.resume, (0, False)), (android_entry.refresh, ()),
                         (android_entry.stop_server, ())):
            android_entry._running = running("old")
            before = len(rebuilt)
            with android_entry._lock:
                other = threading.Thread(target=fn, args=args, daemon=True)
                other.start()
                other.join(0.2)
                need(other.is_alive(), f"{fn.__name__}() did not wait for the other thread")
                android_entry._running = new = running("new")
            other.join(5)
            need(not other.is_alive(), f"{fn.__name__}() never finished")
            used = new[1].closed if fn is android_entry.stop_server else [
                s.name for s in rebuilt[before:]]
            need(used == ["new"], f"{fn.__name__}() acted on {used}, not the running server")
    finally:
        (serve.refresh, serve.build_model, supervise.read_settings,
         time.clock_gettime, android_entry._lock, android_entry._elapsed) = real
        android_entry._running = android_entry._built_at = None
        android_entry._unread = False
        supervise._warn_state_unsaved = False


def android_older_results_reach_page():
    """LOTTO-0106 INV-183 — older results fetched during a build are built in after it.

    The running build may have read the old archive, so one more must start
    once it ends; a returning app must not wait for that. Before any server
    runs, a refresh says the app is starting, not that a refresh failed.
    """
    import paths

    import android_entry
    import supervise
    home = temp_home()
    gate, began, said = threading.Event(), [], []

    def build():
        began.append(len(began))
        if len(began) == 1:
            gate.wait(10)
        return fixture_model()

    real = (serve.build_model, paths.MODEL, supervise.fetch_older)
    try:
        serve.build_model, paths.MODEL = build, os.path.join(home, "last_model.json")
        supervise.fetch_older = lambda write=None: supervise.FETCH_DONE
        android_entry._running = None
        early = (supervise.refresh_message(supervise.REFRESH_FAILED)
                 if broken("starting_reads_as_failure") else android_entry.refresh())
        need("starting" in early and "failed" not in early,
             f"a refresh before the page is up says: {early!r}")
        if broken("fetch_refusal_ignored"):
            start = android_entry._refresh_running
            android_entry._refresh_running = lambda: start() and None
        android_entry.start_server()
        running = android_entry._running
        if running is None:
            raise Fail("no server is running after start_server()")
        deadline = time.monotonic() + 5
        while not began and time.monotonic() < deadline:
            time.sleep(0.01)
        other = threading.Thread(target=lambda: said.append(android_entry.fetch_older()), daemon=True)
        other.start()
        other.join(0.2)
        free = android_entry._lock.acquire(timeout=1)
        if free:
            android_entry._lock.release()
        need(free, "the app cannot be returned to while the fetch waits")
        gate.set()
        other.join(5)
        need(said == [supervise.FETCH_MESSAGE[supervise.FETCH_DONE]], f"it said {said}")
        need(running[1].wait_idle(5), "a build never ended")
        need(len(began) == 2, f"{len(began)} build(s) ran: the page never read the "
             "older results")
    finally:
        gate.set()
        android_entry.stop_server()
        serve.build_model, paths.MODEL, supervise.fetch_older = real
        android_entry._built_at = None


def android_new_day_redraws():
    """LOTTO-0106 INV-180 — a page drawn on an earlier day is reloaded on return.

    What is running out is worked out for the day the page is drawn, so on a
    later day the page is reloaded though no build starts: the network here is
    metered. A second return that day keeps it, so the place read to is not lost.
    """
    import datetime
    import types

    import android_entry
    import clock
    import supervise
    day = [datetime.date(2026, 8, 21)]
    rebuilt = []
    server = types.SimpleNamespace(shutdown=lambda: None, server_close=lambda: None,
                                   serve_forever=lambda: None)
    state = types.SimpleNamespace(stale=False, restore=lambda path: None)
    real = (clock.today, serve.make_server, serve.refresh, supervise.read_settings)
    try:
        clock.today = lambda: day[0]
        serve.make_server = lambda *a, **k: (server, state)
        serve.refresh = lambda *a: bool(rebuilt.append(a)) or True
        supervise.read_settings = lambda: {"wifi_refresh": "always"}
        if broken("new_day_page_kept"):
            android_entry._drawn_earlier = lambda: False
        android_entry.start_server()
        del rebuilt[:]
        reloads = []
        for step in (0, 1, 0):
            day[0] += datetime.timedelta(days=step)
            got = android_entry.resume(0, True)
            if got is None or len(got) != 3:
                raise Fail(f"resume() does not say whether to reload: {got!r}")
            reloads.append(got[2])
        need(not rebuilt, "a return on mobile data rebuilt")
        need(reloads == [False, True, False],
             f"same day, next day, same day again: reload={reloads}")
    finally:
        clock.today, serve.make_server, serve.refresh, supervise.read_settings = real
        android_entry._running = android_entry._built_at = None


def android_fresh_start_waits():
    """LOTTO-0106 INV-144 — a server started over a running build builds after it.

    Allowing SMS replaces the server while the first build may still run. The
    first is held open here; the second may not begin until it ends, so the
    model saved last is the one that read the new messages.
    """
    import paths

    import android_entry
    home = temp_home()
    gate, began = threading.Event(), []

    def build():
        n = len(began)
        began.append(n)
        if n == 0:
            gate.wait(10)
        return fixture_model(marker=f"build-{n}")

    real = (serve.build_model, paths.MODEL, serve.State.wait_idle)
    wait_idle = serve.State.wait_idle
    try:
        serve.build_model, paths.MODEL = build, os.path.join(home, "last_model.json")
        if broken("fresh_start_overlaps"):
            serve.State.wait_idle = lambda self, timeout: True
        android_entry.start_server()
        first = android_entry._running
        if first is None:
            raise Fail("no server is running after start_server()")
        deadline = time.monotonic() + 5
        while not began and time.monotonic() < deadline:
            time.sleep(0.01)
        android_entry.start_server()
        second = android_entry._running
        if second is None:
            raise Fail("no server is running after a second start_server()")
        time.sleep(0.2)
        need(began == [0], "a second build began while the first was running")
        gate.set()
        need(wait_idle(first[1], 5) and wait_idle(second[1], 5), "a build never ended")
        with open(paths.MODEL, encoding="utf-8") as fh:
            need("build-1" in fh.read(), "the model saved last is the older one")
    finally:
        gate.set()
        android_entry.stop_server()
        serve.build_model, paths.MODEL, serve.State.wait_idle = real
        android_entry._built_at = None


def wifi_choice_stored():
    """LOTTO-0106 INV-131 — the phone's refresh choice is shown, saved, and keeps the other setting.

    settings.json holds open_on_start and wifi_refresh together, so writing one
    must keep the other; the phone's page marks the stored choice; the desktop
    page has no such control; and POST /settings refuses a value not offered.
    """
    temp_home()
    import supervise
    write = serve.write_settings
    if broken("settings_write_one_key"):
        # The writer before this change: only the key it was handed.
        def write(changes):
            supervise.paths.write_atomic(supervise.settings_path(), json.dumps(
                {k: v for k, v in changes.items() if k != "autostart"}))
            return supervise.read_settings()
    need(supervise.read_settings()["wifi_refresh"] == "always",
         "with no settings file the choice is not the default")
    write({"wifi_refresh": "weekly"})
    after = write({"open_on_start": True})
    need(after["wifi_refresh"] == "weekly", "saving open_on_start reset the Wi-Fi choice")
    after = write({"wifi_refresh": "off"})
    need(after["open_on_start"] is True, "saving the Wi-Fi choice reset open_on_start")
    for bad in ("sometimes", ["always"], 1, True, None):
        need(not serve._settings_body_ok({"wifi_refresh": bad}),
             f"POST /settings accepts wifi_refresh={bad!r}")
    need(serve._settings_body_ok({"wifi_refresh": "daily"}), "a real choice is refused")
    choices = list(supervise.WIFI_REFRESH.items())
    settings = {"autostart": False, "open_on_start": False, "wifi_refresh": "daily"}
    model = dict(fixture_model(), settings=settings, wifi_choices=choices)
    phone = render_pure(dict(model, platform="android"))
    if broken("wifi_choice_unmarked"):
        phone = phone.replace(' selected>', '>')
    need('<select id="wifi_refresh">' in phone, "the phone's page has no Wi-Fi choice")
    need('<option value="daily" selected>' in phone,
         "the phone's page does not mark the stored choice")
    need('wire("wifi_refresh")' in phone, "the phone's choice is not wired to save")
    desktop = render_pure(dict(model, platform="desktop"))
    need('id="wifi_refresh"' not in desktop, "the desktop page shows the phone's choice")


def no_archive_points_at_menu():
    """LOTTO-0015 INV-111 — a missing archive is said, above the tabs, beside the tickets."""
    temp_home()
    html = render_pure(fixture_model(no_archive=True))
    at = html.find("Fetch older results")
    need(at >= 0, "no notice names Fetch older results while the archive is missing")
    panel = html.find('class="tabpanel')
    need(0 <= at < panel, "the older-results notice is not above the tabs (INV-89)")
    table = re.search(r'<table id="entries">.*?</table>', html, re.S)
    need(table is not None and "<td" in table.group(0),
         "the tickets are gone beneath the older-results notice")
    need("Fetch older results" not in render_pure(fixture_model()),
         "the older-results notice shows while the archive is present")


def fetch_older_reports_outcome():
    """LOTTO-0015 INV-112 — the fetch says it failed when it did, with no figure."""
    def ok():
        return 1234

    def boom():
        raise RuntimeError("the archive site refused")

    need(supervise.fetch_older(write=ok) == supervise.FETCH_DONE,
         "a write that returned was not reported as done")
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        failed = supervise.fetch_older(write=boom)
    need(failed == supervise.FETCH_FAILED, "a write that raised was reported as done")
    # LOTTO-0118: the cause goes to the log, never into the notification.
    need("the archive site refused" in err.getvalue(),
         "a failed fetch left no trace of why in the log")
    msgs = supervise.FETCH_MESSAGE
    need(set(msgs) == {supervise.FETCH_DONE, supervise.FETCH_FAILED},
         f"FETCH_MESSAGE covers {sorted(msgs)}, not exactly the two outcomes")
    for outcome, text in msgs.items():
        need(not re.search(r"\d", text), f"the {outcome} sentence carries a figure: {text!r}")
        said = "fetched" in text.casefold()
        need(said == (outcome == supervise.FETCH_DONE),
             f"the {outcome} sentence {'says' if said else 'does not say'} 'fetched'")


def division_gap_shown():
    """INV-121 — a prize division check() cannot score is named on the page, as
    not a loss; with none, nothing renders (LOTTO-0105 (c))."""
    temp_home()
    gap = {"game": "lotto", "plus_flag": 1, "pool_id": 101, "era": "feed",
           "labels": ["MATCH 3"]}
    html = render_pure(fixture_model(division_gaps=[gap]))
    need("Some prize divisions cannot be checked" in html,
         "a pool with an uncountable division got no notice")
    need("Lotto Plus 1: MATCH 3" in html, "the notice does not name the pool and division")
    need("not losses" in html, "the notice does not say those wins are not losses")
    for empty in ([], None):
        quiet = render_pure(fixture_model(division_gaps=empty))
        need("Some prize divisions" not in quiet,
             f"division_gaps={empty!r} still rendered a notice")


def deadline_judged_when_served():
    """INV-135 — a win's claim deadline is judged when the page is served and
    when POST /accept runs, never only when the model was built (LOTTO-0122).

    The model says six days are left, as a build on 2027-06-25 would. The
    served page is asked on the last claim day, then the day after."""
    temp_home()
    base = fixture_model()["wins"][0]
    win = dict(base, line="A", payment="unpaid", date="2026-07-01",
               expires="2027-07-01", expired=False, expires_in_days=6)
    stub = Stub(fixture_model(wins=[win]))
    srv, state, port, _t = serve_on(stub)
    host = f"127.0.0.1:{port}"
    real_today = clock.today
    try:
        need(serve.refresh(state, stub), "the opening refresh was declined")
        need(state.wait_idle(5), "the opening build did not finish")
        clock.today = lambda: datetime.date(2027, 7, 1)
        html = req(port, "GET", "/", host=host)[2].decode()
        need(has_win(fold_of(html, "wins"), "2026-07-01"),
             "on its last claim day the win is not under Not yet paid")
        clock.today = lambda: datetime.date(2027, 7, 2)
        html = req(port, "GET", "/", host=host)[2].decode()
        need(not has_win(fold_of(html, "wins"), "2026-07-01"),
             "a win whose claim date passed after the build is still under Not yet paid")
        st, _h, _d = req(port, "POST", "/accept", host=host,
                         headers={"X-Lotto-Token": "tok"},
                         body={"win": accept_key(win), "accepted": True})
        need(st == 409, f"POST /accept took a lapsed win: expected 409, got {st}")
        need(not os.path.exists(serve.ACCEPTED), "POST /accept stored a lapsed win")
    finally:
        clock.today = real_today
        srv.shutdown()


def raw_exchange(port, data):
    """Send raw bytes; -> (status, headers, bytes after the first response,
    closed). For what http.client will not send, or reads past: a request line
    over the stdlib's limit, a hundred and one headers, a chunked body. The
    server is given nothing it will not read, so its close carries no reset."""
    s = socket.create_connection(("127.0.0.1", port), timeout=3)
    buf, closed = b"", False
    try:
        s.sendall(data)
        while True:
            try:
                chunk = s.recv(65536)
            except socket.timeout:
                break
            if not chunk:
                closed = True
                break
            buf += chunk
    finally:
        s.close()
    head, _sep, rest = buf.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    if not lines[0].startswith("HTTP/"):
        raise Fail(f"no HTTP response, got {buf[:60]!r}")
    hdrs = dict(line.split(": ", 1) for line in lines[1:] if ": " in line)
    length = int(hdrs.get("Content-Length", "0"))
    return int(lines[0].split()[1]), hdrs, rest[length:], closed


def stdlib_errors_carry_headers():
    """INV-12, INV-21 — the refusals BaseHTTPRequestHandler answers itself,
    before any route runs, carry the three security headers and close
    (LOTTO-0124). Its own send_error() emitted none of them."""
    temp_home()
    srv, _state, port, _t = serve_on(Stub())
    host = f"Host: 127.0.0.1:{port}\r\n".encode()
    try:
        for label, data, want in (
            ("a request line over 64 KiB", b"GET /" + b"a" * (65537 - 5), 414),
            ("a hundred and one headers",
             b"GET / HTTP/1.1\r\n" + host + b"".join(
                 b"X-N%d: 1\r\n" % i for i in range(100)), 431),
            ("a method nothing handles", b"FOO / HTTP/1.1\r\n" + host + b"\r\n", 501),
        ):
            st, hdrs, extra, closed = raw_exchange(port, data)
            need(st == want, f"{label}: expected {want}, got {st}")
            check_headers(hdrs, f"{label} ({st})")
            need(not extra and closed, f"{label}: the connection was not closed")
    finally:
        srv.shutdown()


def settings_read_when_served():
    """INV-145 — the switches show what is stored when the page is served, not
    what was stored when the model was built."""
    temp_home()
    built_with = fixture_model()["settings"]
    if broken("settings_frozen_at_build"):
        serve._settings_snapshot = lambda: built_with
    srv, state, port, _t = serve_on(lambda: fixture_model())
    host = f"127.0.0.1:{port}"

    def switches():
        html = req(port, "GET", "/", host=host)[2].decode()
        found = {}
        for name in ("autostart", "open_on_start"):
            tag = re.search(rf'<input[^>]*id="{name}"[^>]*>', html)
            if tag is None:
                raise Fail(f"the page has no {name} switch")
            found[name] = " checked" in tag.group(0)
        return found

    try:
        state.finish(fixture_model())
        for want in (True, False):
            st, _h, _b = req(port, "POST", "/settings", host=host,
                             headers={"X-Lotto-Token": "tok"},
                             body={"autostart": want, "open_on_start": want})
            need(st == 200, f"POST /settings: got {st}")
            got = switches()
            need(got == {"autostart": want, "open_on_start": want},
                 f"both settings are stored as {want}, and the page shows {got}")
    finally:
        srv.shutdown()


def request_framing_strict():
    """LOTTO-0014 §4.1 — a Content-Length that is not plain digits is 400, and
    a body sent with Transfer-Encoding is refused or the connection closed,
    never left on a kept-alive socket to be read as the next request
    (LOTTO-0124). The same holds for two Content-Lengths, and no length or body
    ends a request with no answer (LOTTO-0165)."""
    temp_home()
    if broken("deep_body_unanswered"):
        serve.BAD_JSON = (ValueError,)
    stub = Stub()
    srv, state, port, _t = serve_on(stub)
    host = f"Host: 127.0.0.1:{port}\r\nX-Lotto-Token: tok\r\n".encode()
    try:
        state.wait_idle(5)
        for raw in (b"+5", b"1_0"):
            body = b"{}" + b" " * (int(raw.replace(b"_", b"")) - 2)
            st, _h, _x, _c = raw_exchange(
                port, b"POST /settings HTTP/1.1\r\n" + host
                + b"Content-Length: " + raw + b"\r\n\r\n" + body)
            need(st == 400, f"Content-Length {raw.decode()!r}: expected 400, got {st}")
        st, _h, _x, _c = raw_exchange(
            port, b"POST /settings HTTP/1.1\r\n" + host
            + b"Content-Length: 2\r\nTransfer-Encoding: chunked\r\n\r\n2\r\n{}\r\n0\r\n\r\n")
        need(st == 400, f"a chunked body on /settings: expected 400, got {st}")
        st, _h, extra, closed = raw_exchange(
            port, b"POST /refresh HTTP/1.1\r\n" + host
            + b"Transfer-Encoding: chunked\r\n\r\n0\r\n\r\n")
        need(st in (202, 409), f"a chunked POST /refresh: got {st}")
        need(not extra and closed,
             "a chunked POST /refresh left its body on the socket: the server "
             f"answered it as a second request ({extra[:30]!r})")
        state.wait_idle(5)
        # Two lengths: the first says no body, and the second's is a request.
        inner = b"GET /status HTTP/1.1\r\n" + host + b"\r\n"
        st, _h, extra, closed = raw_exchange(
            port, b"POST /refresh HTTP/1.1\r\n" + host + b"Content-Length: 0\r\n"
            + b"Content-Length: %d\r\n\r\n" % len(inner) + inner)
        need(st in (202, 409), f"a POST /refresh with two lengths: got {st}")
        need(not extra and closed,
             "a second Content-Length was ignored: the server answered the body "
             f"as a second request ({extra[:30]!r})")
        state.wait_idle(5)
        st, _h, _x, _c = raw_exchange(
            port, b"POST /settings HTTP/1.1\r\n" + host
            + b"Content-Length: 2\r\nContent-Length: 3\r\n\r\n{} ")
        need(st == 400, f"two different lengths on /settings: expected 400, got {st}")
        # Longer than int() will read: Python 3.11 and later refuse 4300 digits.
        st, _h, _x, _c = raw_exchange(
            port, b"POST /settings HTTP/1.1\r\n" + host
            + b"Content-Length: " + b"9" * 5000 + b"\r\n\r\n")
        need(st == 413, f"a 5000-digit length: expected 413, got {st}")
        # An older Python's parser gives up on deep nesting this way; the one
        # running may not, so its answer is stood in for.
        real_loads = json.loads

        def too_deep(data, *a, **k):
            if data == b"[[[[":
                raise RecursionError("nested too deeply")
            return real_loads(data, *a, **k)
        json.loads = too_deep
        try:
            st, _h, _x, _c = raw_exchange(
                port, b"POST /settings HTTP/1.1\r\n" + host + b"Content-Length: 4\r\n\r\n[[[[")
        finally:
            json.loads = real_loads
        need(st == 400, f"a body nested too deeply: expected 400, got {st}")
    finally:
        srv.shutdown()


class _Shown(int):
    """An int that prints as markup. The model's counts are ints, so only a
    value like this can show whether the renderer escapes them."""

    def __str__(self):
        return "<i>9</i>"


def page_values_escaped():
    """LOTTO-0124 — the typeface reaches the stylesheet only as a woff2 data:
    address, and a ticket's count of draws to come is escaped."""
    hostile = 'data:font/woff2;base64,QUJD) format("woff2")}body{display:none}/*'
    need("body{display:none}" not in page.stylesheet(hostile),
         "a font value carrying ) and } rewrote the page's stylesheet")
    need("@font-face" in page.stylesheet("data:font/woff2;base64,QUJD"),
         "a well-formed font address was refused")
    entry = dict(fixture_model()["entries"][0], draws_remaining=_Shown(9))
    html = render_pure(fixture_model(entries=[entry]))
    need("<i>9</i>" not in html, "draws_remaining reached the page unescaped")


def missing_dates_in_words():
    """LOTTO-0125 — a win with no draw date or no claim date says so in words:
    never the string None, and never the placeholder year 9999."""
    base = fixture_model()["wins"][0]
    win = dict(base, payment="unpaid", date=None, expires=None, expires_in_days=None)
    html = render_pure(fixture_model(wins=[win]))
    # A cell holding only None, which is what str(None) printed. Not the bare
    # word: "None yet" is the Paid by the bank fold's own wording.
    need(not re.search(r"<td[^>]*>\s*None", html), "a missing date is printed as None")
    shown = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", html, flags=re.S)
    need("9999" not in shown, "a missing claim date reads as the year 9999")
    need("no known claim deadline" in fold_of(html, "prizes"),
         "the Overview does not say the waiting win has no known claim deadline")


def status_poll_stops_on_error():
    """LOTTO-0125 — the page's /status poll stops on any answer but 200. Read,
    not run: nothing in this suite runs the page's script. A 403 (the phone's
    cookie gone) or a 421 used to read as still building and re-arm forever."""
    js = page.JS.split("function poll(){", 1)[-1].split("x.send();", 1)[0]
    stop = js.find("x.status!==200")
    need(stop != -1, "the poll does not stop on a non-200 answer")
    need(stop < js.find("JSON.parse"), "the poll reads the body before the status")
    branch = js[stop:js.find("}", stop)]
    need("return" in branch, "the non-200 branch does not return")
    need("again(" not in branch and "setTimeout" not in branch,
         "the non-200 branch asks again")


def unstarted_refresh_fails():
    """LOTTO-0165 — a refresh whose worker thread cannot start is a failed
    refresh, never one that reads as running for the life of the process."""
    import types

    def cannot_start(*_a, **_k):
        raise RuntimeError("can't start new thread")

    def model():
        return fixture_model(wins=[])

    state = serve.State()
    state.finish(model())
    if broken("failed_start_keeps_building"):
        state.fail = lambda exc, pools=(): None
    real = serve.threading
    serve.threading = types.SimpleNamespace(
        Thread=lambda **_k: types.SimpleNamespace(start=cannot_start))
    try:
        started = serve.refresh(state, model)
    except RuntimeError:
        raise Fail("a thread that cannot start raises out of refresh()") from None
    finally:
        serve.threading = real
    need(started, "a failed start is reported as a refresh already running")
    need(not state.building, "the server still says a build is running")
    need(state.stale and state.error, "the failed start is not said")
    need(serve.refresh(state, model) and state.wait_idle(5) and not state.stale,
         "the next refresh does not run")


def _held(state, builder):
    """Start a build that waits; -> the function that lets it finish."""
    gate = threading.Event()

    def held():
        gate.wait(10)
        return builder()

    need(serve.refresh(state, held), "the held build was declined")

    def release():
        gate.set()
        need(state.wait_idle(5), "the held build did not finish")
    return release


def refresh_button_answers():
    """INV-146 — each answer to the Refresh button is said for what it is. Read,
    not run: nothing in this suite runs the page's script."""
    body = page.JS.split('post("/refresh",null,', 1)[-1].split("\n });", 1)[0]
    if broken("busy_refresh_not_followed"):
        body = body.replace("code===202||code===409", "code===202")
    if broken("stale_page_declined"):
        body = body.replace("code===403?", "false?")
    if broken("lost_server_declined"):
        body = body.replace("code===0", "false")
    need(re.search(r"if\(code===202\|\|code===409\)\{[^}]*busy=true;poll\(\);return\}", body),
         "a refresh already running is not waited for, so the page never updates")
    need('code===403?"This page is from an earlier session - reload it."' in body,
         "a page from an earlier session is told only that the refresh was declined")
    need("if(code===0){gone();return}" in body,
         "a refresh no server answered is reported as declined")


def last_model_survives_restart():
    """INV-137 — the last good model is kept on disk and shown after a restart,
    dated and never as new; a build with no ticket removes it, and a file that
    cannot be read or drawn reads as a first run."""
    home = temp_home()
    kept = os.path.join(home, "last_model.json")
    if broken("model_not_kept"):
        serve.keep_model = lambda path, model, built: None
    if broken("undrawable_model_kept"):
        real_get = serve.State.get

        def not_said_restored(self):
            got = real_get(self)
            drawable = isinstance((got[0] or {}).get("entries"), list)
            return (*got[:6], got[6] and drawable)
        serve.State.get = not_said_restored

    first = serve.State()
    first.restore(kept)
    need(first.model is None, "a first run restored something from no file")
    need(serve.refresh(first, Stub()) and first.wait_idle(5), "build 1 did not finish")
    need(os.path.exists(kept), "a good build kept nothing on disk")
    need("settings" not in json.load(open(kept, encoding="utf-8"))["model"],
         "the kept model holds the settings, which may have moved since")

    def restarted():
        srv, state, port, _t = serve_on(Stub())
        state.restore(kept)
        if broken("restored_reads_as_new"):
            state.restored = False

        def shown():
            st, _h, body = req(port, "GET", "/", host=f"127.0.0.1:{port}")
            need(st == 200, f"GET / answered {st}")
            return re.sub(r"<script>.*?</script>", "", body.decode(), flags=re.S)
        return srv, state, shown

    dated = "from an earlier fetch, on " + page._checked_at(first.built)
    srv, state, shown = restarted()
    try:
        release = _held(state, Stub(raises=True))
        html = shown()
        need("R50.00" in html, "the kept figures are not shown while the build runs")
        need(dated in html, "the kept figures do not say when they were checked")
        need("checking for newer results now" in html, "the page does not say a check is running")
        release()
        html = shown()
        need("R50.00" in html and dated in html, "a failed opening build lost the kept figures")
        need("The last refresh failed" in html, "the page does not say the check failed")
        need("Newer draws and tickets are not included" in html,
             "the page does not say what the kept figures lack")
        need(os.path.exists(kept), "a failed build removed the kept model")
        need(serve.refresh(state, Stub()) and state.wait_idle(5), "the good build did not finish")
        need("earlier fetch" not in shown(), "fresh figures still read as an earlier fetch")
        need(serve.refresh(state, Stub({"no_dump": True})) and state.wait_idle(5),
             "the empty build did not finish")
        need(not os.path.exists(kept), "a build with no ticket left the old figures on disk")
    finally:
        srv.shutdown()

    # The opening build after a restart has nothing to compare against.
    serve.keep_model(kept, fixture_model(wins=[]), "2026-08-02T12:00:00")
    again = serve.State()
    again.restore(kept)
    need(serve.refresh(again, Stub()) and again.wait_idle(5), "the build did not finish")
    need(again.found is None, f"a restored model was used as a baseline: {again.found!r}")

    def file_of(**model):
        return json.dumps({"version": serve.KEPT_VERSION, "built": "2026-08-02T12:00:00",
                           "model": model})

    for label, text in (("damaged", '{"version": 1, "mo'),
                        ("undrawable", file_of(entries=7, tickets=[])),
                        ("wrongly shaped", file_of(entries=[], tickets=[], wins=["x"]))):
        with open(kept, "w", encoding="utf-8") as fh:
            fh.write(text)
        srv, state, shown = restarted()
        try:
            release = _held(state, Stub())
            need("Checking your tickets" in shown(), f"a {label} file is not read as a first run")
            release()
        finally:
            srv.shutdown()


def only_settled_tables_kept():
    """INV-138 — a prize table is answered from disk only for a settled draw
    whose date was given, and an incomplete table is never kept. A file saved
    under the name used before the site was asked correctly is not read."""
    import results

    home = temp_home()
    real = results.CACHE, results._post, results.SETTLED_DAYS, results._whole_table
    results.CACHE = os.path.join(home, "archive_cache")
    asked = []
    table = [{"matches": "MATCH 3", "winLevelName": "DIV 7", "winAmount": 5000}]
    answer = {"winNotice": {"winLevels": table}}

    def post(path, body):
        asked.append(body)
        return answer

    results._post = post
    if broken("recent_table_kept"):
        results.SETTLED_DAYS = 0
    kept_name = results.KEPT_NAME
    if broken("old_table_trusted"):
        results.KEPT_NAME = "divisions-"
    if broken("empty_table_kept"):
        results._whole_table = lambda t: isinstance(t, list)

    def times_asked(issue, date, block=True):
        """Requests made by two builds' worth of the same question."""
        asked.clear()
        for _build in range(2):
            results._divisions_cache.clear()
            with results.kept_tables() if block else contextlib.nullcontext():
                got = results.divisions("lotto", issue, 100, 0, date)
            need(got == answer["winNotice"]["winLevels"], f"draw {issue}: wrong table {got!r}")
        return len(asked)

    def ago(days):
        return (clock.today() - datetime.timedelta(days=days)).isoformat()

    settled = real[2]
    try:
        need(times_asked(1, ago(settled)) == 1, "a settled draw's table was asked for twice")
        need(asked[0].get("issue") == 1, "the draw is not named by the field the site reads")
        with open(os.path.join(results.CACHE, "divisions-lotto-9-100-0.json"), "w",
                  encoding="utf-8") as fh:
            json.dump([dict(table[0], winAmount=1)], fh)
        need(times_asked(9, ago(settled)) == 1, "a table saved under the old name was used")
        need(times_asked(2, ago(settled - 1)) == 2, "a recent draw's table was kept")
        need(times_asked(3, None) == 2, "a table was kept with no date to judge it by")
        need(times_asked(4, ago(settled), block=False) == 2,
             "a table was kept outside kept_tables(), where the verifiers ask")
        for n, bad in enumerate(([], [{"matches": "MATCH 3", "winAmount": None}])):
            answer["winNotice"]["winLevels"] = bad
            need(times_asked(5 + n, ago(settled)) == 2, f"an incomplete table was kept: {bad!r}")
    finally:
        results._divisions_cache.clear()
        results.CACHE, results._post, results.SETTLED_DAYS, results._whole_table = real
        results.KEPT_NAME = kept_name


def failure_said_in_words():
    """INV-139 — a failed check says what stopped it in plain words, and names
    Battery Saver only when it is on and the site could not be reached."""
    temp_home()
    offline = urllib.error.URLError("[Errno -2] Name or service not known")
    refused = urllib.error.HTTPError("http://x", 503, "Busy", http.client.HTTPMessage(), None)
    if broken("raw_network_error"):
        page._why_failed = lambda m: f"with an error ({m['error']['what']})"
    if broken("battery_saver_unnamed"):
        page._battery_saver_note = lambda m: ""

    def shown(exc, saver, built):
        srv, state, port, _t = serve_on(Stub(), battery_saver=lambda: saver)
        try:
            if built:
                need(serve.refresh(state, Stub()) and state.wait_idle(5), "no opening build")

            def fails():
                raise exc
            need(serve.refresh(state, fails) and state.wait_idle(5), "the build did not end")
            body = req(port, "GET", "/", host=f"127.0.0.1:{port}")[2].decode()
            return re.sub(r"<script>.*?</script>", "", body, flags=re.S)
        finally:
            srv.shutdown()

    for built in (True, False):
        html = shown(offline, True, built)
        need("could not reach the results site" in html, "a lost connection is not said in words")
        need("Errno" not in html and "urlopen" not in html, "Python's own error text is shown")
        need("Battery Saver is on" in html, "Battery Saver is on and the page does not say so")
        need("Battery Saver" not in shown(offline, False, built),
             "the page names Battery Saver when it is off")
        html = shown(refused, True, built)
        need("answered with an error" in html, "a refusal is not told apart from no connection")
        need("Battery Saver" not in html, "Battery Saver is blamed for the site's own refusal")
        html = shown(json.JSONDecodeError("Expecting value", "", 0), False, built)
        need("could not be read" in html and "Expecting" not in html,
             "an unreadable answer is not said in words")
        need("no recent draw" in shown(RuntimeError("no recent draw for lotto"), True, built),
             "the project's own explanation was dropped")

    # A damaged archive on this machine, met by the real builder, is not the
    # site's fault. The one ticket stops it before any request is made.
    import history
    import tickets
    home = temp_home()
    real = (serve.DUMP, history.ARCHIVE, tickets.records, tickets.load)
    serve.DUMP = os.path.join(home, "dump.txt")
    history.ARCHIVE = os.path.join(home, "older.json")

    def no_records(path):
        return []

    def one_ticket(path, recs=None):
        return [object()]
    tickets.records, tickets.load = no_records, one_ticket
    if broken("archive_blamed_on_site"):
        serve._load_archive = history.archive_pools
    try:
        open(serve.DUMP, "w").close()
        for damage in ("{", "[]"):
            with open(history.ARCHIVE, "w", encoding="utf-8") as fh:
                fh.write(damage)
            history._archive.clear()
            try:
                serve.build_model()
            except Exception as exc:  # noqa: BLE001 - whichever it is, the page says it
                html = shown(exc, True, True)
            else:
                raise Fail("a damaged file of older results built a model")
            need("results it received" not in html and "results site" not in html,
                 "a damaged file on this machine is blamed on the results site")
            need("older results" in html and history.ARCHIVE in html
                 and "Fetch older results" in html,
                 "the page does not name the damaged file and what replaces it")
    finally:
        serve.DUMP, history.ARCHIVE, tickets.records, tickets.load = real
        history._archive.clear()


def status_poll_survives_a_hang():
    """INV-140 — a hung /status request never ends the poll. Read, not run."""
    js = page.JS
    body = js.split("function poll(){", 1)[-1].split("x.send();", 1)[0]
    need("x.timeout=" in body, "the progress request has no time limit")
    need("x.ontimeout=again" in body, "a timed-out request does not ask again")
    need("asked.abort()" in body and "clearTimeout(timer)" in body,
         "a new poll does not replace the one before it")
    need(re.search(r'addEventListener\("visibilitychange",function\(\)\{\s*'
                   r"if\(!document\.hidden&&\(busy\|\|lost\)\)poll\(\)\}\)", js),
         "a page back on the screen does not ask at once")


CASES = [
    ("host_allowlist", "INV-12", host_allowlist),
    ("token_required", "INV-13", token_required),
    ("android_routes_need_token", "INV-122", android_routes_need_token),
    ("desktop_get_needs_no_token", "INV-123", desktop_get_needs_no_token),
    ("android_return_rule", "INV-130", android_return_rule),
    ("android_return_state", "INV-142", android_return_state),
    ("android_new_day_redraws", "INV-180", android_new_day_redraws),
    ("android_older_results_reach_page", "INV-183", android_older_results_reach_page),
    ("android_fresh_start_waits", "INV-144", android_fresh_start_waits),
    ("wifi_choice_stored", "INV-131", wifi_choice_stored),
    ("no_reflected_headers", "INV-14", no_reflected_headers),
    ("uncheckable_not_a_loss", "INV-15", uncheckable_not_a_loss),
    # Only INV-16's rendering half; its derivation is checked by nothing
    # (LOTTO-0129) - the docstring says why.
    ("spend_over_checkable", "INV-16 (rendering)", spend_over_checkable),
    ("refresh_refetches", "INV-17", refresh_refetches),
    ("failed_refresh_keeps_model", "INV-18", failed_refresh_keeps_model),
    ("serve_is_headless", "INV-19", serve_is_headless),
    ("no_orphan_server", "INV-20", no_orphan_server),
    ("nothing_in_the_url", "INV-21", nothing_in_the_url),
    ("refresh_reports_the_build", "INV-23", refresh_reports_the_build),
    ("arrival_refresh_waits_its_turn", "INV-150", arrival_refresh_waits_its_turn),
    ("loopback_ignores_proxy", "INV-154", loopback_ignores_proxy),
    ("broken_reply_is_not_the_end", "0168", broken_reply_is_not_the_end),
    ("only_our_child_is_ready", "INV-168", only_our_child_is_ready),
    ("bad_settings_fall_back", "0168", bad_settings_fall_back),
    ("port_from_environment", "INV-24", port_from_environment),
    ("tray_headless_when_managed", "INV-25", tray_headless_when_managed),
    ("tray_signal_reaps_children", "INV-99", tray_signal_reaps_children),
    ("tray_has_icon_before_show", "0105(b)", tray_has_icon_before_show),
    ("tray_toggle_stays_usable", "0118", tray_toggle_stays_usable),
    ("tray_scores_an_arrival", "INV-151", tray_scores_an_arrival),
    ("tray_says_what_failed", "INV-152", tray_says_what_failed),
    ("quit_does_not_wait_for_fetch", "INV-153", quit_does_not_wait_for_fetch),
    ("tray_startup_failures_reap", "0118", tray_startup_failures_reap),
    ("stop_never_raises_or_misses", "0118", stop_never_raises_or_misses),
    ("no_tray_ends_on_signal", "0118", no_tray_ends_on_signal),
    ("post_retries_transport_failure", "INV-27", post_retries_transport_failure),
    ("replay_answers_from_recording", "INV-136", replay_answers_from_recording),
    ("cut_recording_leaves_nothing", "0132", cut_recording_leaves_nothing),
    ("oversized_answer_refused", "INV-27", oversized_answer_refused),
    ("build_progress_is_visible", "INV-28", build_progress_is_visible),
    ("no_comparison_is_not_no_wins", "INV-29", no_comparison_is_not_no_wins),
    ("notification_carries_no_ticket_data", "INV-30", notification_carries_no_ticket_data),
    ("numbers_chosen_and_drawn", "INV-48", numbers_chosen_and_drawn),
    ("theme_is_dark_and_readable", "INV-62", theme_is_dark_and_readable),
    ("counts_read_as_english", "0007(w)", counts_read_as_english),
    ("empty_wins_name_a_real_banner", "0007(z)", empty_wins_name_a_real_banner),
    ("division_gap_shown", "INV-121", division_gap_shown),
    ("deadline_only_when_unpaid", "INV-70", deadline_only_when_unpaid),
    ("unscored_month_not_zero", "INV-71", unscored_month_not_zero),
    ("disclaimer_on_every_state", "INV-78", disclaimer_on_every_state),
    ("sms_quiet_on_page", "INV-84", sms_quiet_on_page),
    ("latest_first_and_sortable", "INV-85", latest_first_and_sortable),
    ("dates_read_as_words", "INV-100", dates_read_as_words),
    ("page_follows_window_width", "INV-86", page_follows_window_width),
    ("app_icon_in_page", "INV-87", app_icon_in_page),
    ("typeface_in_page", "INV-96", typeface_in_page),
    ("style_is_kept", "INV-143", style_is_kept),
    ("tabs_never_hide_a_warning", "INV-89", tabs_never_hide_a_warning),
    ("sections_fold", "INV-115", sections_fold),
    ("estimate_is_said", "INV-90", estimate_is_said),
    ("buy_again_on_overview", "INV-93", buy_again_on_overview),
    ("refused_purchase_on_overview", "INV-155", refused_purchase_on_overview),
    ("paid_wins_shown", "INV-94", paid_wins_shown),
    ("accepting_moves_a_win", "INV-116", accepting_moves_a_win),
    ("accept_route_guards", "INV-118", accept_route_guards),
    ("bank_record_shown", "INV-104", bank_record_shown),
    ("games_by_their_names", "INV-95", games_by_their_names),
    ("matched_balls_marked", "INV-97", matched_balls_marked),
    ("period_bars_say_the_figures", "INV-98", period_bars_say_the_figures),
    ("filters_say_what_they_hide", "INV-101", filters_say_what_they_hide),
    ("evening_check_when_due", "INV-102", evening_check_when_due),
    ("evening_check_reports_only_wins", "INV-103", evening_check_reports_only_wins),
    ("no_dump_names_folder", "INV-110", no_dump_names_folder),
    ("first_failure_offers_refresh", "0116", first_failure_offers_refresh),
    ("empty_dump_names_why", "0116", empty_dump_names_why),
    ("no_archive_points_at_menu", "INV-111", no_archive_points_at_menu),
    ("android_page_wording", "INV-127", android_page_wording),
    ("fetch_older_reports_outcome", "INV-112", fetch_older_reports_outcome),
    ("deadline_judged_when_served", "INV-135", deadline_judged_when_served),
    ("stdlib_errors_carry_headers", "INV-12", stdlib_errors_carry_headers),
    ("settings_read_when_served", "INV-145", settings_read_when_served),
    ("request_framing_strict", "0124", request_framing_strict),
    ("page_values_escaped", "0124", page_values_escaped),
    ("missing_dates_in_words", "0125", missing_dates_in_words),
    ("status_poll_stops_on_error", "0125", status_poll_stops_on_error),
    ("refresh_button_answers", "INV-146", refresh_button_answers),
    ("unstarted_refresh_fails", "0165", unstarted_refresh_fails),
    ("last_model_survives_restart", "INV-137", last_model_survives_restart),
    ("only_settled_tables_kept", "INV-138", only_settled_tables_kept),
    ("failure_said_in_words", "INV-139", failure_said_in_words),
    ("status_poll_survives_a_hang", "INV-140", status_poll_survives_a_hang),
]

# Each break must make exactly the named case fail. Named in the *Test:* clauses.
BREAKS = {
    "android_tray_heading": "android_page_wording",
    "android_notice_desktop_words": "android_page_wording",
    "android_js_wires_switches": "android_page_wording",
    "restored_says_tray": "android_page_wording",
    "oldest_first": "latest_first_and_sortable",
    "iso_dates_shown": "dates_read_as_words",
    "sort_reads_the_words": "dates_read_as_words",
    "no_sort_dropdown": "latest_first_and_sortable",
    "capped_width": "page_follows_window_width",
    "no_cards": "page_follows_window_width",
    "no_icon": "app_icon_in_page",
    "no_font": "typeface_in_page",
    "style_not_kept": "style_is_kept",
    "style_never_stored": "style_is_kept",
    "style_address_fixed": "style_is_kept",
    "style_open_to_other_sites": "style_is_kept",
    "warning_in_a_tab": "tabs_never_hide_a_warning",
    "section_not_folded": "sections_fold",
    "division_gap_hidden": "division_gap_shown",
    "fold_starts_closed": "sections_fold",
    "headline_in_a_fold": "sections_fold",
    "estimate_unmarked": "estimate_is_said",
    "rebuy_judged_at_build": "buy_again_on_overview",
    "unknown_ticket_dropped": "buy_again_on_overview",
    "followed_still_says_buy": "buy_again_on_overview",
    "no_overview_answer": "buy_again_on_overview",
    "overview_money_zero": "buy_again_on_overview",
    "no_paid_section": "paid_wins_shown",
    "accept_hides_bank_row": "accepting_moves_a_win",
    "accept_any_key": "accept_route_guards",
    "store_unread_hides": "accept_route_guards",
    "bank_figure_adopted": "bank_record_shown",
    "agreements_listed": "bank_record_shown",
    "no_data_as_agreement": "bank_record_shown",
    "bank_none_as_zero": "bank_record_shown",
    "powerball_read_as_bonus": "matched_balls_marked",
    "unknown_set_marked_miss": "matched_balls_marked",
    "no_ball_key": "matched_balls_marked",
    "bars_ignore_zero": "period_bars_say_the_figures",
    "theme_preview_dropped": "theme_is_dark_and_readable",
    "pool_keys_shown": "games_by_their_names",
    "no_drawn_numbers": "numbers_chosen_and_drawn",
    "blank_numbers_cell": "numbers_chosen_and_drawn",
    "disclaimer_with_data_only": "disclaimer_on_every_state",
    "host_endswith": "host_allowlist",
    "host_any_port": "host_allowlist",
    "post_answer_bare": "host_allowlist",
    "no_security_headers": "host_allowlist",
    "cors_echoes_origin": "host_allowlist",
    "token_exempt_refresh": "token_required",
    "origin_startswith": "token_required",
    "get_token_unchecked": "android_routes_need_token",
    "cookie_ignored": "android_routes_need_token",
    "post_takes_cookie": "android_routes_need_token",
    "cookie_writes": "android_routes_need_token",
    "token_default_on": "desktop_get_needs_no_token",
    "metered_rebuilds": "android_return_rule",
    "interval_ignored": "android_return_rule",
    "clock_stops_asleep": "android_return_state",
    "return_keeps_pause": "android_return_state",
    "server_unlocked": "android_return_state",
    "import_forgotten": "android_return_state",
    "new_day_page_kept": "android_new_day_redraws",
    "fetch_refusal_ignored": "android_older_results_reach_page",
    "starting_reads_as_failure": "android_older_results_reach_page",
    "fresh_start_overlaps": "android_fresh_start_waits",
    "settings_write_one_key": "wifi_choice_stored",
    "wifi_choice_unmarked": "wifi_choice_stored",
    "reflect_path": "no_reflected_headers",
    "query_in_a_header": "no_reflected_headers",
    "blank_money_cell": "uncheckable_not_a_loss",
    "dash_for_unscorable": "uncheckable_not_a_loss",
    "drop_unscorable_rows": "uncheckable_not_a_loss",
    "spend_is_lifetime": "spend_over_checkable",
    "clear_after_build": "refresh_refetches",
    "feed_kept": "refresh_refetches",
    "memos_held_after": "refresh_refetches",
    "clear_model_on_failure": "failed_refresh_keeps_model",
    "stale_says_nothing_checked": "failed_refresh_keeps_model",
    "first_failure_no_button": "first_failure_offers_refresh",
    "no_tickets_notice_dropped": "empty_dump_names_why",
    "qt_import": "serve_is_headless",
    "pyqt_import": "serve_is_headless",
    "terminate_only": "no_orphan_server",
    "url_pushstate": "nothing_in_the_url",
    "notify_on_202": "refresh_reports_the_build",
    "stale_is_success": "refresh_reports_the_build",
    "success_wording": "refresh_reports_the_build",
    "arrival_not_retried": "arrival_refresh_waits_its_turn",
    "arrival_forgotten": "tray_scores_an_arrival",
    "arrival_skips_rebuy_check": "tray_scores_an_arrival",
    "tooltip_sticks": "tray_says_what_failed",
    "refresh_failure_looks_fine": "tray_says_what_failed",
    "browser_error_blames_server": "tray_says_what_failed",
    "late_death_unsaid": "tray_says_what_failed",
    "quit_waits_for_fetch": "quit_does_not_wait_for_fetch",
    "loopback_through_proxy": "loopback_ignores_proxy",
    "broken_reply_escapes": "broken_reply_is_not_the_end",
    "any_answer_is_ready": "only_our_child_is_ready",
    "settings_value_unchecked": "bad_settings_fall_back",
    "relative_config_home": "bad_settings_fall_back",
    "port_silent_fallback": "port_from_environment",
    "lotto_port_wins": "port_from_environment",
    "supervisor_ignores_port": "port_from_environment",
    "tray_silent_fallback": "port_from_environment",
    "tray_icon_when_managed": "tray_headless_when_managed",
    "headless_stops_server": "tray_headless_when_managed",
    "signal_orphans_children": "tray_signal_reaps_children",
    "signal_not_woken": "tray_signal_reaps_children",
    "tray_shown_blank": "tray_has_icon_before_show",
    "no_retry": "post_retries_transport_failure",
    "retry_http_error": "post_retries_transport_failure",
    "no_retry_busy": "post_retries_transport_failure",
    "replay_goes_live": "replay_answers_from_recording",
    "replay_gap_reads_empty": "replay_answers_from_recording",
    "replay_ignores_change": "replay_answers_from_recording",
    "cut_recording_left": "cut_recording_leaves_nothing",
    "answer_unbounded": "oversized_answer_refused",
    "short_answer_accepted": "oversized_answer_refused",
    "no_counter_reset": "build_progress_is_visible",
    "reset_on_worker_thread": "build_progress_is_visible",
    "count_per_call": "build_progress_is_visible",
    "found_on_first_build": "no_comparison_is_not_no_wins",
    "null_found_reads_as_zero": "no_comparison_is_not_no_wins",
    "summary_names_a_ticket": "notification_carries_no_ticket_data",
    "theme_default_light": "theme_is_dark_and_readable",
    "ball_without_colour": "theme_is_dark_and_readable",
    "theme_unreadable_palette": "theme_is_dark_and_readable",
    "plural_ignored": "counts_read_as_english",
    "banner_always_named": "empty_wins_name_a_real_banner",
    "deadline_on_paid_win": "deadline_only_when_unpaid",
    "unscored_month_shows_zero": "unscored_month_not_zero",
    "quiet_judged_at_build": "sms_quiet_on_page",
    "quiet_notice_hidden": "sms_quiet_on_page",
    "uncheckable_marked_checked": "filters_say_what_they_hide",
    "no_filter_note": "filters_say_what_they_hide",
    "filter_hides_silently": "filters_say_what_they_hide",
    "check_an_hour_late": "evening_check_when_due",
    "missed_evening_waits": "evening_check_when_due",
    "evening_says_no_wins": "evening_check_reports_only_wins",
    "evening_failure_said_at_once": "evening_check_reports_only_wins",
    "no_dump_hides_folder": "no_dump_names_folder",
    "no_dump_inspect_advice": "no_dump_names_folder",
    "archive_notice_always": "no_archive_points_at_menu",
    "archive_notice_hides_tickets": "no_archive_points_at_menu",
    "fetch_failure_is_done": "fetch_older_reports_outcome",
    "fetch_message_counts": "fetch_older_reports_outcome",
    "deadline_frozen_at_build": "deadline_judged_when_served",
    "faint_text_on_panel": "theme_is_dark_and_readable",
    "paid_stamp_faint": "theme_is_dark_and_readable",
    "amount_on_tint": "theme_is_dark_and_readable",
    "note_white_on_card": "theme_is_dark_and_readable",
    "shine_over_digits": "theme_is_dark_and_readable",
    "stdlib_error_bare": "stdlib_errors_carry_headers",
    "settings_frozen_at_build": "settings_read_when_served",
    "lenient_content_length": "request_framing_strict",
    "transfer_encoding_ignored": "request_framing_strict",
    "second_length_ignored": "request_framing_strict",
    "huge_length_unanswered": "request_framing_strict",
    "deep_body_unanswered": "request_framing_strict",
    "failed_start_keeps_building": "unstarted_refresh_fails",
    "font_unchecked": "page_values_escaped",
    "missing_date_as_none": "missing_dates_in_words",
    "poll_rearms_on_error": "status_poll_stops_on_error",
    "poll_refusal_rearms": "status_poll_stops_on_error",
    "busy_refresh_not_followed": "refresh_button_answers",
    "stale_page_declined": "refresh_button_answers",
    "lost_server_declined": "refresh_button_answers",
    "unplaced_reads_as_none": "buy_again_on_overview",
    "refused_purchase_dropped": "refused_purchase_on_overview",
    "far_start_escapes": "refused_purchase_on_overview",
    "fold_count_missing": "sections_fold",
    "model_not_kept": "last_model_survives_restart",
    "restored_reads_as_new": "last_model_survives_restart",
    "undrawable_model_kept": "last_model_survives_restart",
    "recent_table_kept": "only_settled_tables_kept",
    "empty_table_kept": "only_settled_tables_kept",
    "old_table_trusted": "only_settled_tables_kept",
    "raw_network_error": "failure_said_in_words",
    "archive_blamed_on_site": "failure_said_in_words",
    "battery_saver_unnamed": "failure_said_in_words",
    "poll_without_timeout": "status_poll_survives_a_hang",
    "wake_does_not_ask": "status_poll_survives_a_hang",
    "failure_not_retried": "android_return_rule",
    "failure_not_passed": "android_return_state",
}

# Words the failure must hold, for a break whose case can fail earlier for
# another reason.
BREAK_SAYS = {
    "qt_import": "pulled in Qt",
    "pyqt_import": "pulled in Qt",
}


def apply_render_breaks():
    # LOTTO-0106 INV-127: one phone branch each, rendered as the desktop's.
    real_settings, real_notice_a = page._settings_section, page._notice
    if broken("android_tray_heading"):
        page._settings_section = lambda m: real_settings(dict(m, platform="desktop"))
    if broken("android_notice_desktop_words"):
        page._notice = lambda m: real_notice_a(dict(m, platform="desktop"))
    if broken("android_js_wires_switches"):
        page._switch_wiring = lambda m: page.WIRE_SWITCHES
    """Breaks that live in the renderer rather than the server."""
    real_bank_view, real_bank_row, real_bank = serve.bank_view, page._bank_row, page._bank_section
    if broken("bank_figure_adopted"):
        # The SMS's figure resolving the disagreement, which INV-43 forbids.
        def adopted(records):
            v = real_bank_view(records)
            return v and dict(v, differ=[dict(r, computed_cents=r["paid_cents"])
                                         for r in v["differ"]])
        serve.bank_view = adopted
    if broken("agreements_listed"):
        def listed(records):
            v = real_bank_view(records)
            return v and dict(v, differ=v["differ"] + [
                r for r in records if r["category"] == "agree"])
        serve.bank_view = listed
    if broken("no_data_as_agreement"):
        page._bank_section = lambda m: real_bank(
            dict(m, bank=m.get("bank") or {"agree": 0, "differ": []}))
    if broken("bank_none_as_zero"):
        page._bank_row = lambda r, game=None: real_bank_row(
            dict(r, computed_cents=r.get("computed_cents") or 0), game)
    if broken("division_gap_hidden"):
        page._division_gap_section = lambda m: ""
    real_fold = page._fold
    if broken("section_not_folded"):
        # One section left as it was before LOTTO-0101.
        page._fold = lambda key, title, gist, body, *a: (
            f"<section><h2>{title}</h2>{body}</section>" if key == "entries"
            else real_fold(key, title, gist, body, *a))
    if broken("fold_starts_closed"):
        page._fold = lambda *a: real_fold(*a).replace(
            'id="fold-paid" open>', 'id="fold-paid">')
    if broken("headline_in_a_fold"):
        real_overview = page._overview_section
        page._overview_section = lambda m: real_fold(
            "buy", "When to buy", "", real_overview(m))
    if broken("oldest_first"):
        page._newest_first = lambda items, key: sorted(
            items, key=lambda i: i.get(key) or "")
    if broken("iso_dates_shown"):
        page.long_date = lambda iso: iso
    if broken("sort_reads_the_words"):
        page.JS = page.JS.replace('.getAttribute("data-sort")', ".textContent")
    if broken("no_sort_dropdown"):
        real_table = page._sorted_table
        page._sorted_table = lambda *a, **k: re.sub(
            r'<select class="sortby".*?</select>', "", real_table(*a, **k), flags=re.S)
    if broken("uncheckable_marked_checked"):
        real_entries = page._entries_section
        page._entries_section = lambda m: real_entries(m).replace(
            'data-check="no"', 'data-check="yes"')
    if broken("no_filter_note"):
        real_entries_n = page._entries_section
        page._entries_section = lambda m: re.sub(
            r'<p id="filternote".*?</p>', "", real_entries_n(m), flags=re.S)
    if broken("filter_hides_silently"):
        page.JS = page.JS.replace(
            'if(r.getAttribute("data-check")==="no")hiddenNo++', "")
    if broken("capped_width"):
        page.CSS = page.CSS.replace("width:max(75%,99rem)", "width:64rem")
    if broken("no_cards"):
        page.CSS = page.CSS.replace("@media(max-width:99rem)", "@media print")
    if broken("estimate_unmarked"):
        real_render_e = page.render
        page.render = lambda model, token: real_render_e(model, token).replace(
            ' <span class="muted">estimate</span>', "")
    if broken("warning_in_a_tab"):
        real_wins = page._wins_section
        real_quiet = page._sms_quiet_section
        page._wins_section = lambda m: real_quiet(m) + real_wins(m)
        page._sms_quiet_section = lambda m: ""
    if broken("rebuy_judged_at_build"):
        # The first answer for a model is kept, as a build-time verdict would be.
        real_running, judged = serve.running_view, {}
        serve.running_view = lambda model, today: (
            judged.setdefault(id(model), real_running(model, today))
            if "wins" in model else real_running(model, today))  # a built model
    if broken("unknown_ticket_dropped"):
        real_lost = serve.running_view

        def drops_unknown(model, today):
            view = real_lost(model, today)
            return view and dict(view, unknown=0)

        serve.running_view = drops_unknown
    if broken("followed_still_says_buy"):
        real_followed = serve.running_view

        def ignores_successor(model, today):
            view = real_followed(model, today)
            rows = view["running"] if view else []
            assert isinstance(rows, list)
            for row in rows:
                row["followed"] = False
                row["buy_soon"] = row["left"] <= serve.WARN_AT
            return view

        serve.running_view = ignores_successor
    if broken("no_overview_answer"):
        page._buy_headline = lambda view: "Your tickets"
    if broken("overview_money_zero"):
        real_money = page._glance_money
        page._glance_money = lambda model: real_money(model).replace(
            "No draw has been checked against a result yet, so there is nothing to compare.",
            "Spent R0.00, nothing to compare.")
    if broken("no_paid_section"):
        page._paid_section = lambda model: ""
    if broken("accept_hides_bank_row"):
        # Acceptance reaching the bank's record: the ticket's row dropped.
        real_bank_a = page._bank_section

        def hides_accepted(m):
            gone = {w["ref"] for w in m.get("wins", []) if w.get("accepted")}
            bank = m.get("bank")
            if bank:
                bank = dict(bank, differ=[r for r in bank["differ"] if r["ref"] not in gone])
            return real_bank_a(dict(m, bank=bank))

        page._bank_section = hides_accepted
    if broken("accept_any_key"):
        # The route trusting the posted key: no current-win check.
        serve.accept_target = lambda wins, key: dict(key)
    if broken("store_unread_hides"):
        # An unreadable store read as "accept everything".
        real_accepted_view = serve.accepted_view

        def accepts_all(wins):
            flagged, unreadable = real_accepted_view(wins)
            if unreadable:
                flagged = [dict(w, accepted=True) for w in flagged]
            return flagged, unreadable

        serve.accepted_view = accepts_all
    if broken("powerball_read_as_bonus"):
        real_cells = page._win_number_cells
        page._win_number_cells = lambda w: real_cells(dict(w, game="lotto"))
    if broken("unknown_set_marked_miss"):
        real_unknown = page._win_number_cells
        page._win_number_cells = lambda w: (
            real_unknown(w) if w.get("numbers") and w.get("drawn_main")
            else '<td class="nums">' + page._balls(
                w.get("numbers") or w.get("drawn_main"), None, set()) + "</td>not recorded")
    if broken("no_ball_key"):
        page._ball_key = lambda model: ""
    if broken("bars_ignore_zero"):
        real_bars = page._period_bars
        page._period_bars = lambda b: real_bars(dict(b, won_cents=b["won_cents"] or 1000))
    if broken("theme_preview_dropped"):
        real_settings = page._settings_section
        page._settings_section = lambda model: re.sub(
            r'<button type="button" class="swatch" data-pick="nord".*?</button>', "",
            real_settings(model), flags=re.S)
    if broken("pool_keys_shown"):
        page._pool_name = lambda game, plus_flag: f"{game}/{plus_flag}"
    if broken("no_icon"):
        serve.APP_ICON = None
    if broken("no_font"):
        serve.APP_FONT = None
    if broken("quiet_judged_at_build"):
        # The verdict frozen at the date the server started, not the date shown.
        import clock

        started, real_view = clock.today(), serve.sms_quiet_view
        serve.sms_quiet_view = lambda model, today: real_view(model, started)
    if broken("quiet_notice_hidden"):
        page._sms_quiet_section = lambda model: ""
    if broken("disclaimer_with_data_only"):
        # Where a footer-only disclaimer would land: on the full page and on
        # none of the states that show no ticket data.
        real_render = page.render
        page.render = lambda model, token: (
            real_render(model, token) if model.get("entries")
            else real_render(model, token).replace(page.DISCLAIMER, "")
        )
    if broken("blank_money_cell"):
        page._money_cell = lambda won: "<td></td>"
    if broken("dash_for_unscorable"):
        # The sharpest break for the cardinal rule: score normally, but render
        # "no data" as an em-dash. Nothing else on the page changes, and a dash
        # is the likelier real-world rendering than a literal zero.
        real_cell = page._money_cell
        page._money_cell = lambda won: (
            "<td>&mdash;</td>" if won is None else real_cell(won)
        )
    if broken("drop_unscorable_rows"):
        real = page._entries_section

        def only_scorable(model):
            m = dict(model)
            m["entries"] = [e for e in model.get("entries", []) if e.get("scorable")]
            return real(m)

        page._entries_section = only_scorable
    if broken("deadline_on_paid_win"):
        # The "Claimable now" page INV-70 replaces: section 1 on expiry alone.
        page.waiting_wins = lambda wins: [w for w in wins if not w.get("expired")]
    if broken("banner_always_named"):
        real_wins_b = page._wins_section
        page._wins_section = lambda m: real_wins_b(m).replace(
            "could be checked.", "could be checked &mdash; see the banner above.")
    if broken("plural_ignored"):
        page._count = lambda n, one, many: f"{n:,} {many}"
    if broken("unscored_month_shows_zero"):
        # The unscored current month rendered as a zero bucket, through
        # _rands(): R0.00 for a month nobody checked.
        real_periods = page._periods_section

        def zero_month(model):
            p = dict(model.get("periods") or {})
            cur = p.pop("current_month", None)
            if cur and p.get("buckets"):
                # First among the months, so the order assertions still pass
                # and the money assertion is the one that sees the defect.
                years = [b for b in p["buckets"] if b["kind"] == "year"]
                months = [b for b in p["buckets"] if b["kind"] == "month"]
                p["buckets"] = years + [
                    {"key": cur["key"], "kind": "month", "label": cur["label"],
                     "spend_cents": 0, "won_cents": 0}] + months
            return real_periods(dict(model, periods=p))

        page._periods_section = zero_month
    real_notice, real_archive = page._notice, page._archive_section
    if broken("restored_says_tray"):
        page._notice = lambda m: real_notice(m).replace(
            "The app is checking for", "The tray is checking for")
    if broken("no_dump_hides_folder"):
        page._notice = lambda m: real_notice({k: v for k, v in m.items() if k != "data_dir"})
    if broken("no_dump_inspect_advice"):
        page._notice = lambda m: real_notice(m) + (
            "Run <code>python3 find_lotto_sms.py</code>." if m.get("no_dump") else "")
    if broken("stale_says_nothing_checked"):
        # The order before LOTTO-0116: the error arm first, whatever was built.
        page._notice = lambda m: real_notice(dict(m, built=None) if m.get("error") else m)
    if broken("first_failure_no_button"):
        page.REFRESH_ACTIONS = ""
    if broken("no_tickets_notice_dropped"):
        page._notice = lambda m: real_notice({k: v for k, v in m.items() if k != "no_tickets"})
    if broken("archive_notice_always"):
        page._archive_section = lambda m: real_archive(dict(m, no_archive=True))
    if broken("archive_notice_hides_tickets"):
        real_entries = page._entries_section
        page._entries_section = lambda m: "" if m.get("no_archive") else real_entries(m)
    if broken("fetch_failure_is_done"):
        def swallowed(write):
            try:
                write()
            except Exception:  # noqa: BLE001 - the defect being simulated
                pass
            return supervise.FETCH_DONE
        supervise.fetch_older = swallowed
    if broken("fetch_message_counts"):
        supervise.FETCH_MESSAGE = dict(
            supervise.FETCH_MESSAGE,
            **{supervise.FETCH_DONE: "Older results fetched: 1234 draws."})
    if broken("deadline_frozen_at_build"):
        serve.current_wins = lambda wins, today: wins
    if broken("lenient_content_length"):
        def lenient(raw):
            try:
                return int(raw)
            except (TypeError, ValueError):
                return None
        serve.declared_length = lenient
    if broken("huge_length_unanswered"):
        serve.declared_length = lambda raw: int(raw) if raw and raw.isdigit() else None
    if broken("font_unchecked"):
        page.FONT_ADDRESS = re.compile(r".*", re.S)
    if broken("missing_date_as_none"):
        real_date_cell = page._date_cell
        page._date_cell = lambda iso, after="", cls="": (
            f"<td>{page._e(iso)}{after}</td>" if not iso else real_date_cell(iso, after, cls))
    if broken("poll_rearms_on_error"):
        page.JS = page.JS.replace("if(x.status!==200)", "if(false)")
    if broken("poll_refusal_rearms"):
        page.JS = page.JS.replace('"the page to try again.");return}',
                                  '"the page to try again.");again();return}')
    if broken("wake_does_not_ask"):
        page.JS = page.JS.replace("if(!document.hidden&&(busy||lost))", "if(false)")
    if broken("poll_without_timeout"):
        page.JS = page.JS.replace("x.timeout=10000;", "")
    if broken("url_pushstate"):
        page.JS = page.JS.replace(
            'if(busy)poll();', 'history.pushState({},"","?game=lotto");if(busy)poll();'
        )


def main(argv):
    if "--list" in argv:
        for name, inv, _ in CASES:
            print(f"{inv}  {name}")
        print("\nbreaks:")
        for b, case in sorted(BREAKS.items()):
            print(f"  --break {b:24} -> {case} must FAIL")
        return 0

    only = None
    for i, a in enumerate(argv):
        if a == "--only" and i + 1 < len(argv):
            only = argv[i + 1]
        if a == "--break" and i + 1 < len(argv):
            os.environ["LOTTO_BREAK"] = argv[i + 1]
    global BREAK
    BREAK = os.environ.get("LOTTO_BREAK") or ""
    # No case here may read or fill the push gate's fetch cache (LOTTO-0129).
    # The transport stubs sit UNDER results._post's cache, so with it set
    # results._post answers from disk without reaching the stub, and a stub's
    # canned answer is written there for the gate's real verifiers to read.
    # Dropped for the whole run, so the children the cases spawn lose it too.
    # Nor be answered from a recording (LOTTO-0132): the stubs would never be
    # reached, and the case that sets the variable sets it itself.
    import results
    os.environ.pop(results.GATE_CACHE_ENV, None)
    os.environ.pop(results.REPLAY_ENV, None)
    if BREAK:
        need_case = BREAKS.get(BREAK)
        if need_case is None:
            print(f"unknown break {BREAK!r}; --list shows them all")
            return 2
        only = only or need_case
        print(f"RED TEST: break={BREAK} — {need_case} is expected to FAIL\n")
    if only and only not in [c[0] for c in CASES]:
        print(f"unknown case {only!r}; --list shows them all")
        return 2
    apply_render_breaks()

    failures = ran = 0
    unproven = ""  # why a red under --break is not the break's own
    for name, inv, fn in CASES:
        if only and name != only:
            continue
        ran += 1
        try:
            fn()
            print(f"  PASS  {inv}  {name}")
        except Fail as exc:
            failures += 1
            if BREAK_SAYS.get(BREAK, "") not in str(exc):
                unproven = f"it did not say {BREAK_SAYS[BREAK]!r}"
            print(f"  FAIL  {inv}  {name}\n          {exc}")
        except Exception as exc:  # noqa: BLE001 - report, do not mask
            failures += 1
            unproven = "it crashed instead of failing a check"
            print(f"  ERROR {inv}  {name}\n          {type(exc).__name__}: {exc}")

    for d in _TEMP_HOMES:
        shutil.rmtree(d, ignore_errors=True)
    _TEMP_HOMES.clear()

    if BREAK:
        if unproven:
            print(f"\nRED TEST PROVED NOTHING: {BREAKS[BREAK]} with {BREAK} applied: {unproven}")
            return 1
        if failures:
            print(f"\nred test OK: {BREAKS[BREAK]} failed as it should")
            return 0
        print(f"\nRED TEST DID NOT GO RED: {BREAKS[BREAK]} passed with {BREAK} applied")
        return 1
    print(f"\n{ran - failures}/{ran} cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
