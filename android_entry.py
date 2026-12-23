"""The Android app's one way into the tracker (LOTTO-0106 §4.2).

The phone's counterpart of lottotracker.py: the Kotlin in android/ calls the
functions here and nothing else, and nothing on the desktop imports this file.
Kotlin holds no decision; it moves inbox rows, strings and clicks between
Android and this module, the split tray.py keeps with supervise.py. So every
rule stays in Python, where the verifiers reach it headless.

Imports no Qt and no D-Bus: watch_sms is imported for its writer path and
filter only, never connect(). Kotlin calls every function off the main thread.
"""

from __future__ import annotations

import datetime
import secrets
import threading
import time
from collections.abc import Iterable
from http.server import ThreadingHTTPServer

import clock
import paths
import serve
import supervise
import watch_sms

# Each fixed supervise notice that names a desktop thing, in its phone form
# (§4.5, INV-126). Every other string passes through unchanged.
PHONE_WORDING = {
    supervise.SMS_QUIET_NOTICE: (
        "No lottery SMS has reached this app for a while, so it cannot warn you "
        "about a ticket bought since then. Check that the app is still allowed "
        "to read SMS."
    ),
    supervise.WARN_STATE_NOTICE: (
        "Re-buy warnings are paused: the app could not save which tickets it has "
        "already warned you about. Closing and reopening the app will try again."
    ),
}

# What every re-buy notice becomes on the phone (§4.6, INV-132): a phone set
# to show notification content shows it on the locked screen whatever the
# app's public version says. The page names the ticket.
REMINDER = "Lotto Tracker has a reminder for you"

# Refresh results tapped before the first open has started the server.
STILL_STARTING = "The app is still starting. The page appears when it is ready."

DAY_MS = 24 * 60 * 60 * 1000

# import_messages()'s answer when the messages could not be saved. SmsReader
# answers the same when the inbox itself could not be read.
IMPORT_FAILED = -1

# Seconds since the last build after which returning to the app on Wi-Fi
# rebuilds, per supervise.WIFI_REFRESH choice. None: every return. "off" is
# absent: never. Kept by hand beside supervise.WIFI_REFRESH: a key added there
# needs a row here. Each build downloads results; on mobile data no return
# rebuilds (the user, 2026-11-23).
WIFI_INTERVAL_S = {
    "always": None,
    "hourly": 60 * 60,
    "daily": 24 * 60 * 60,
    "weekly": 7 * 24 * 60 * 60,
}

# Held by every read and write of _running and _built_at: Kotlin opens the app
# on one thread and runs the ⋮ menu on another. Re-entrant, because
# start_server() calls stop_server(). Never held across a download.
_lock = threading.RLock()
# The running server and its state, or None. Set by start_server() only.
_running: tuple[ThreadingHTTPServer, serve.State, int, str] | None = None
# _elapsed() when the last build started, or None before the first. Set by
# _build(), so a build the page's own button starts counts too.
_built_at: float | None = None
# The South African date the page on screen was last loaded on, or None. A page
# that reloaded itself after a build leaves it behind, which costs one reload.
_drawn_on: datetime.date | None = None
# Whether a message was imported that no build has read yet. A return that may
# not rebuild (mobile data, a build already running) leaves it for the next.
_unread = False
# The date of the newest inbox row this process has imported, in ms, or 0.
# In memory only: an update to the app that widens watch_sms.wanted() starts a
# new process, which must read again what the old filter refused.
_read_to = 0


def _elapsed() -> float:
    """Seconds since the phone started, its sleep included.

    Not time.monotonic(): that clock stops while a phone sleeps, so an
    interval measured by it runs long.
    """
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def battery_saver() -> bool:
    """Android's Battery Saver switch, now. False off the phone.

    Asked from here, not passed in by Kotlin: it can be switched while the app
    is open, and the page must name it as it stands (LOTTO-0002 INV-139).
    """
    try:
        from java import jclass  # type: ignore[import-not-found]  # Chaquopy's
    except ImportError:
        return False
    try:
        app = jclass("com.chaquo.python.Python").getPlatform().getApplication()
        return bool(app.getSystemService("power").isPowerSaveMode())
    except Exception as exc:  # noqa: BLE001 - a hint must never cost the page
        print(f"could not read Battery Saver: {type(exc).__name__}")
        return False


def phone(notice: str) -> str:
    """A notice in its phone form."""
    return PHONE_WORDING.get(notice, notice)


def import_messages(rows: Iterable[tuple[str, int, str]]) -> int:
    """Append the inbox rows the dump lacks; -> how many were written (INV-129).

    IMPORT_FAILED when the disk refuses them, never an exception: the page and
    the evening check must still run, on the messages already held (INV-181).
    _read_to stays, so the next import asks for the same rows.

    `rows` holds (address, date_ms, body) per inbox row. Through
    watch_sms.append_new(), the dump's one writer path and wanted()'s one
    filter. The dump is named at the call, not by append_new()'s default, so
    a test can point it elsewhere. Kotlin calls this before start_server().
    """
    global _read_to, _unread
    # Plain Python values whatever the bridge handed over.
    clean = [(str(a), int(d), str(b)) for a, d, b in rows]
    try:
        paths.ensure_data()
        written = watch_sms.append_new(clean, watch_sms.DUMP)
    except (OSError, ValueError) as exc:
        # The type only: the message could carry a path or a ticket.
        print(f"could not import messages: {type(exc).__name__}")
        return IMPORT_FAILED
    _read_to = max([_not_ahead(_read_to)] + [_not_ahead(d) for _a, d, _b in clean])
    if written:
        with _lock:
            _unread = True
    return written


def _not_ahead(date_ms: int) -> int:
    """`date_ms`, or 0 when it is later than now, as high_water() judges it.

    A row dated by a fast clock would hide every real message until its date.
    """
    return date_ms if date_ms <= int(time.time() * 1000) else 0


def since_ms() -> int:
    """The oldest inbox date Kotlin need ask for: a day before the newest row read.

    That is the newest record in the dump or, once this process has imported,
    the newest inbox row it was handed, wanted or not. 0 for an empty dump, so
    the first open reads the whole inbox. The day of overlap is absorbed by
    append_new()'s (date, body) key.
    """
    newest = max(watch_sms.high_water(watch_sms.DUMP), _not_ahead(_read_to))
    return max(0, newest - DAY_MS)


def start_server() -> tuple[int, str]:
    """serve.main()'s steps on a fresh port, serving in a daemon thread.

    -> (port, token). Every route needs the token (§4.4, INV-122). An open is
    the desktop's restart, so it clears the re-buy pause (LOTTO-0034 §3 item 5),
    and it builds afresh.
    """
    global _running, _drawn_on
    with _lock:
        replaced = _running[1] if _running is not None else None
        stop_server()
        supervise._warn_state_unsaved = False
        paths.ensure_data()
        port = supervise.free_port()
        token = secrets.token_urlsafe(32)
        server, state = serve.make_server(_build, token, port,
                                          token_on_every_route=True,
                                          battery_saver=battery_saver)
        state.restore(paths.MODEL)

        def first_build() -> serve.Record:
            # After the replaced server's build: side by side they would clear
            # each other's memos, and the older model could be saved last.
            if replaced is not None:
                replaced.wait_idle(None)
            return _build()

        # Bound before the build, as in serve.main(): the page answers at once.
        serve.refresh(state, first_build)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        _running = (server, state, port, token)
        _drawn_on = clock.today()
        return port, token


def _build() -> serve.Record:
    """serve.build_model(), noting that a build has started.

    The one builder every start uses, the page's POST /refresh included. Runs
    on the build's own thread, before the dump is read, so a message imported
    from here on is marked unread again."""
    global _built_at, _unread
    with _lock:
        _built_at = _elapsed()
        _unread = False
    return serve.build_model()


def should_rebuild(written: int, metered: bool, choice: str,
                   built_at: float | None, now: float,
                   failed: bool = False) -> bool:
    """Whether returning to the app rebuilds (LOTTO-0106 §4.4, INV-130).

    Never on a metered network or with the choice "off". Otherwise on a new
    lottery SMS, when the last build `failed`, or once the choice's interval has
    passed since the last build.
    """
    if metered or choice not in WIFI_INTERVAL_S:
        return False
    interval = WIFI_INTERVAL_S[choice]
    return (written > 0 or failed or interval is None or built_at is None
            or now - built_at >= interval)


def _drawn_earlier() -> bool:
    """Whether the page on screen was loaded on another day (INV-180)."""
    return _drawn_on != clock.today()


def resume(written: int, metered: bool) -> tuple[int, str, bool] | None:
    """The app came back to the screen with its server still running.

    `written` is what import_messages() just answered; `metered` is Android's
    word on the network. -> None when no server is running, so Kotlin calls
    start_server(); else (port, token, reload). `reload` is True for a page drawn
    on an earlier day: what is running out is worked out for the day the page
    is drawn. Otherwise the page stays as it is: a rebuild runs in the
    background and the page's own poll(), which Kotlin calls on every return,
    reloads it once the rebuild finishes.
    A return clears the re-buy pause, as PHONE_WORDING's sentence promises.
    """
    global _drawn_on
    with _lock:
        if _running is None:
            return None
        supervise._warn_state_unsaved = False
        _server, state, port, token = _running
        choice = supervise.read_settings()["wifi_refresh"]
        if should_rebuild(max(int(written), int(_unread)), bool(metered), choice,
                          _built_at, _elapsed(), failed=state.stale):
            serve.refresh(state, _build)
        reload = _drawn_earlier()
        _drawn_on = clock.today()
        return port, token, reload


def stop_server() -> None:
    global _running
    with _lock:
        if _running is None:
            return
        server = _running[0]
        _running = None
        server.shutdown()
        server.server_close()


def refresh() -> str:
    """The ⋮ menu's Refresh results. Returns at once; the page shows the result."""
    with _lock:
        if _running is None:
            # The menu is up while the first open is still under way.
            return STILL_STARTING
        started = serve.refresh(_running[1], _build)
    return supervise.refresh_message(
        supervise.REFRESH_RUNNING if started else supervise.REFRESH_BUSY)


def _refresh_running() -> serve.State | None:
    """Start a build on the running server; -> its state when one was already
    running, so none started. None when one started or no server runs."""
    with _lock:
        if _running is None or serve.refresh(_running[1], _build):
            return None
        return _running[1]


def fetch_older() -> str:
    """The ⋮ menu's Fetch older results: waits for the download, then says how
    it went. On success the page re-scores, as the tray's does.

    A build already running may have read the archive as it was, so another
    starts once it ends (INV-183). Any build that begins during that wait began
    after the download, so a second refusal needs nothing more.
    """
    outcome = supervise.fetch_older()
    if outcome == supervise.FETCH_DONE and (busy := _refresh_running()) is not None:
        busy.wait_idle(None)
        _refresh_running()
    return supervise.FETCH_MESSAGE[outcome]


def next_evening_ms() -> int:
    """Milliseconds until the next supervise.CHECK_AT, South African time (§4.6)."""
    now = clock.now()
    due = datetime.datetime.combine(now.date(), supervise.CHECK_AT)
    if due <= now:
        due += datetime.timedelta(days=1)
    return int((due - now).total_seconds() * 1000)


def evening(today_iso: str | None = None, can_show: bool = True) -> list[str]:
    """The evening job's notices, each in its phone form (§4.2, INV-126).

    Kotlin imports the inbox first. `today_iso` is for a test; Kotlin passes
    None, so today is clock.today() (ADR-0009). `can_show` is Android's word on
    whether a notice posted now is shown. When it is not, none is made: making
    a re-buy notice records it as said, and it is said once (INV-182).
    """
    if not can_show:
        return []
    today = (datetime.date.fromisoformat(today_iso) if today_iso
             else clock.today())
    notices = supervise.expiry_notices(today) + supervise.sms_quiet_notices(today)
    out = []
    for n in notices:
        # Only the fixed sentences pass; anything else is a re-buy notice,
        # and an unknown string defaults to naming nothing (INV-132).
        said = phone(n) if n in supervise.FAULT_NOTICES else REMINDER
        if said not in out:
            out.append(said)
    return out
