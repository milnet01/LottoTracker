#!/usr/bin/env python3
"""Fetch SA National Lottery draw results from the official site's own JSON API.

Discovered 2026-08-01 by reading the JS bundle of www.nationallottery.co.za,
which Sizekhaya rebuilt as a single-page app after taking over the licence on
2026-06-01. The endpoints below are the ones the site's own results page calls.
They need no login and no API key. Money values are in cents.
"""

import contextlib
import datetime
import hashlib
import http.client
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.request

import clock
import paths

API = "https://www.nationallottery.co.za/api"
HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/128.0",
    "Origin": "https://www.nationallottery.co.za",
    "Referer": "https://www.nationallottery.co.za/",
}

# From the site's own gameId enum.
GAMES = {"lotto": 11101, "powerball": 11201, "daily": 11001}


ATTEMPTS = 3    # >= 1; at 0 _post_live() never sends and raises "expected a JSON object"
BACKOFF = 1.0   # seconds; doubled per retry, so 1 s then 2 s
# HTTP answers that say "busy, try again" rather than "no": rate limiting and
# a gateway or server briefly down. Retried like a transport failure (INV-27);
# every other HTTPError is a real answer and raises at once.
RETRY_STATUS = frozenset({429, 502, 503, 504})
# The connection failed, as opposed to the server answering with an error.
# HTTPError is a URLError, so test for it first. socket.timeout explicitly: it
# is only an ALIAS of TimeoutError from Python 3.10, and this project pins 3.9+.
TRANSPORT = (urllib.error.URLError, ssl.SSLError, http.client.HTTPException,
             ConnectionError, socket.timeout, TimeoutError)

# The most one answer may hold, in bytes. A year's listing and a page of 400
# draws are far smaller, so only a broken or hostile site reaches it.
MAX_ANSWER = 10 * 1024 * 1024


class AnswerTooLong(http.client.HTTPException):
    """The site sent more than MAX_ANSWER bytes, so its answer is not used."""


def read_whole(reply):
    """The body of an open HTTP reply, all of it or an exception.

    read(n) does not say when the connection ended before the promised length,
    as read() does, so that is checked here: a page cut short would otherwise
    read as one with fewer draws or prizes.
    """
    body = reply.read(MAX_ANSWER + 1)
    if len(body) > MAX_ANSWER:
        raise AnswerTooLong(f"the site's answer is longer than {MAX_ANSWER} bytes")
    if missing := getattr(reply, "length", None):
        raise http.client.IncompleteRead(body, missing)
    return body


# Every HTTP attempt this module makes, for GET /status to read out
# (LOTTO-0019 §4.2, INV-28). Reset by serve.py::refresh() - SYNCHRONOUSLY,
# before the worker thread is started, not inside work(); §4.2 says why. Never
# by _post itself: a counter that reset itself would have no build to belong to.
requests_made = 0

# The push gate's shared fetch cache (LOTTO-0096). ./local-CI.sh sets this to
# a fresh directory for the data verifiers alone and deletes it when the gate
# ends, so six verifiers ask the API once between them instead of once each:
# fewer requests is both faster and fewer chances for the network to fail the
# gate. Nothing else sets it. It is read on each call rather than at import so
# verify_page.py's urlopen stub, which runs without it, is never answered
# from disk. Not a cache for the page: a served answer must be a live one.
GATE_CACHE_ENV = "LOTTO_GATE_FETCH_CACHE"

# Recorded answers for the data verifiers (LOTTO-0132, LOTTO-0019 INV-136).
# With this set to a folder tools/record_results.py made, every answer comes
# from that folder and the network is never asked - except inside live(),
# which the checks comparing code or sources with today's feed open. Nothing
# but the verifiers sets it: the page and check.py always ask the site.
REPLAY_ENV = "LOTTO_RESULTS_REPLAY"
MANIFEST = "manifest.json"


class ReplayError(Exception):
    """A replayed run asked for what its recording cannot answer.

    Either the recording never held that request, or a file it was recorded
    against has changed since, so it is stale. Deliberately NOT a RuntimeError
    or an OSError: callers read those as a source that was down or empty, and
    a gap in a recording must stop the check, never be scored.
    """


_live_depth = 0


@contextlib.contextmanager
def live():
    """Ask the real site inside this block, even in a replayed run."""
    global _live_depth
    _live_depth += 1
    try:
        yield
    finally:
        _live_depth -= 1


def _request_key(path, body):
    return hashlib.sha256(
        (path + "\0" + json.dumps(body, sort_keys=True)).encode()
    ).hexdigest()


def file_digest(path):
    """sha256 of a file's bytes, or None when it does not exist."""
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    except FileNotFoundError:
        return None


# (path, size, mtime_ns) -> digest, so a run hashes each input once, and again
# only if the file changes under it.
_digests = {}


def recording_stale(root):
    """Why the recording in folder root cannot be used, or None when it can.

    Its manifest lists the files it was recorded against with their digests:
    a changed dump or archive asks for draws the recording never held.
    """
    try:
        with open(os.path.join(root, MANIFEST), encoding="utf-8") as fh:
            inputs = json.load(fh)["inputs"]
        items = list(inputs.items())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return f"no readable recording in {root}"
    for path, want in items:
        try:
            st = os.stat(path)
            stamp = (path, st.st_size, st.st_mtime_ns)
        except FileNotFoundError:
            stamp = (path, None, None)
        if stamp not in _digests:
            _digests[stamp] = file_digest(path)
        if _digests[stamp] != want:
            return f"{os.path.basename(path)} has changed since it was recorded"
    return None


def _replayed(path, body):
    """The recorded answer, or raise ReplayError. Never touches the network."""
    root = os.environ[REPLAY_ENV]
    why = recording_stale(root)
    if why:
        raise ReplayError(f"{why}; re-record with python3 tools/record_results.py")
    try:
        with open(os.path.join(root, _request_key(path, body) + ".json"),
                  encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        raise ReplayError(
            f"{path} {json.dumps(body, sort_keys=True)} is not in the recording; "
            f"re-record with python3 tools/record_results.py") from None


def _gate_cache_file(path, body):
    root = os.environ.get(GATE_CACHE_ENV)
    if not root:
        return None
    return os.path.join(root, _request_key(path, body) + ".json")


def _post(path, body):
    if os.environ.get(REPLAY_ENV) and not _live_depth:
        return _replayed(path, body)
    cached = _gate_cache_file(path, body)
    if cached and os.path.exists(cached):
        with open(cached, encoding="utf-8") as fh:
            return json.load(fh)
    data = _post_live(path, body)
    if cached:
        # Written whole, then renamed, so a reader never sees a half-written
        # file, even if two processes ever share the directory.
        tmp = f"{cached}.{os.getpid()}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        os.replace(tmp, cached)
    return data


def _post_live(path, body):
    """POST to the API, retrying a transport failure (LOTTO-0019 INV-27).

    Four of seven build attempts failed with SSL: UNEXPECTED_EOF_WHILE_READING
    when LOTTO-0002 was measured, and one failure aborted the whole run - this
    is the single funnel every caller reaches the network through, so bounding
    it here fixes check.py, the page's build and the fetching verifiers at once.
    """
    global requests_made
    req = urllib.request.Request(
        API + path, json.dumps(body).encode(), HEADERS, method="POST"
    )
    payload = None  # always rebound or re-raised below; set for the reader
    for attempt in range(ATTEMPTS):
        requests_made += 1
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                payload = json.loads(read_whole(r))
            break
        except urllib.error.HTTPError as exc:
            # The server answered. A retry gets the same answer, and a 404
            # retried three times is 3 s of nothing - unless the answer is
            # "busy" (RETRY_STATUS), which a moment later may not be. Caught
            # BEFORE URLError, which it subclasses, or the arm below would
            # swallow every status alike.
            if exc.code not in RETRY_STATUS or attempt == ATTEMPTS - 1:
                raise          # the ORIGINAL error, unwrapped
            time.sleep(BACKOFF * 2**attempt)
        except AnswerTooLong:
            raise              # asking again would only fetch it all again
        except (*TRANSPORT, json.JSONDecodeError):
            # More than URLError since 2026-09-01, because the retry did not cover
            # the failure the docstring above names. urllib wraps a HANDSHAKE
            # error into URLError; nothing wraps one raised while the BODY is
            # read - and read_whole(r) sits inside this try. So SSLEOFError,
            # IncompleteRead, a bare ConnectionResetError and a truncated
            # JSON body all escaped on attempt 1 and aborted the run, while
            # UNEXPECTED_EOF_WHILE_READING - the very error this loop was
            # built for, at four of seven measured build attempts - is an EOF,
            # at least as likely mid-transfer as mid-handshake.
            if attempt == ATTEMPTS - 1:
                raise          # the ORIGINAL error, unwrapped
            time.sleep(BACKOFF * 2**attempt)
    if not isinstance(payload, dict):
        # .get() on a list raises AttributeError, which is outside both the
        # retry arms above and every caller's expectations.
        raise RuntimeError(
            f"{path}: expected a JSON object, got {type(payload).__name__}"
        )
    if payload.get("code") != 0:
        raise RuntimeError(f"{path}: {payload.get('msg', payload)}")
    return payload["data"]


def draws(game, count=10, page=1):
    """Recent draws for a game, newest first, `count` to a page; `page` 1 is
    the newest. One record per pool (e.g. LOTTO, LOTTO PLUS 1)."""
    return _post(
        "/engine/draw/issueWinPoolInfoPageQuery",
        {"gameId": GAMES[game], "pageNum": page, "pageSize": count},
    )["list"]


# Cleared by serve._clear_memos() before and after each build.
_divisions_cache = {}

# Prize tables kept on disk between builds (LOTTO-0156, LOTTO-0002 INV-138),
# one file each beside backfill's payout pages. Only a settled draw's: a table
# read on draw night may hold prizes not yet final.
CACHE = paths.CACHE
SETTLED_DAYS = 7
# The number says which way of asking a kept table came from. Files without it
# were saved while the site was asked by the wrong field name and answered with
# its newest draw's table (INV-141), so they are never read. Raise it whenever
# a table already on disk could be wrong.
KEPT_NAME = "divisions-v2-"
_kept_depth = 0


def settled(date, on):
    """Were the prizes of the draw of `date`, "YYYY-MM-DD", final by day `on`?"""
    return (on - datetime.date.fromisoformat(date)).days >= SETTLED_DAYS


@contextlib.contextmanager
def kept_tables():
    """Remember settled draws' prize tables on disk inside this block.

    serve.build_model() opens it. Nothing else does, so the verifiers go on
    asking the site, or their recording, for every table.
    """
    global _kept_depth
    _kept_depth += 1
    try:
        yield
    finally:
        _kept_depth -= 1


def _kept_path(key, date):
    """The file this table is kept in, or None where it must be asked for."""
    if not _kept_depth or date is None:
        return None
    if not settled(date, clock.today()):
        return None
    return os.path.join(CACHE, KEPT_NAME + "-".join(map(str, key)) + ".json")


def _whole_table(table):
    """True for a non-empty division list whose every row can be priced."""
    return (isinstance(table, list) and bool(table)
            and all(isinstance(row, dict) and isinstance(row.get("matches"), str)
                    and isinstance(row.get("winAmount"), int) for row in table))


def _read_kept(path):
    try:
        with open(path, encoding="utf-8") as fh:
            table = json.load(fh)
    except (OSError, ValueError):
        return None
    return table if _whole_table(table) else None


def divisions(game, issue, win_pool_id, plus_flag, date=None):
    """Prize breakdown for one draw: which division paid what, to how many.

    Every argument is required. The defaults were 100 and 0, which name the
    BASE pool - so a caller that forgot them priced a PLUS win off the base
    table and got a plausible wrong number rather than an error.

    Memoised: scoring asks for the same draw once per winning line, and a
    ticket running 10 draws across 7 Multiplay lines would otherwise issue
    70 identical POSTs to a free public endpoint.

    `date` is the draw's, "YYYY-MM-DD". Give it to let kept_tables() answer
    from disk; leave it out where the answer must be today's.
    """
    key = (game, issue, win_pool_id, plus_flag)
    if key not in _divisions_cache:
        kept = _kept_path(key, date)
        table = _read_kept(kept) if kept else None
        if table is None:
            table = _ask_divisions(game, issue, win_pool_id, plus_flag)
            if kept and _whole_table(table):
                try:
                    paths.write_atomic(kept, json.dumps(table))
                except OSError:
                    pass  # not kept, so the next build asks again
        _divisions_cache[key] = table
    return _divisions_cache[key]


def _ask_divisions(game, issue, win_pool_id, plus_flag):
    return _post(
        "/engine/draw/getIssueDrawResultDetail",
        {
            "gameId": GAMES[game],
            # Not "wagerIssue", the name the draw list uses: the site ignores
            # that here and answers with its newest draw's table (INV-141).
            "issue": issue,
            "winPoolId": win_pool_id,
            "plusFlag": plus_flag,
        },
    )["winNotice"]["winLevels"]


if __name__ == "__main__":
    for game in GAMES:
        print(f"\n--- {game.upper()} ---")
        for d in draws(game, 3):
            # A draw listed before it happens has no numbers yet, and the feed
            # may send them as ints - history.all_draws() handles both too.
            nums = " ".join(str(n) for n in d.get("winNumList") or [])
            print(
                f"  {d['winPoolName']:16} draw {d['wagerIssue']}"
                f"  {d['drawTime'][:10]}  {nums or '(not yet drawn)'}"
            )
