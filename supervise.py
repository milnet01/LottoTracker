"""Own the server child process: its token, its port, its life and its death.

No Qt at any depth (LOTTO-0013 INV-19), and otherwise the standard library
plus `paths`, `expiry` and `tickets`, and `backfill` inside fetch_older().
`expiry` and `tickets` are LOTTO-0034 §4.7's, so that the re-buy warning's
selection and wording sit where a headless script can reach them. `expiry` itself imports nothing from the project (INV-50). That is
the whole reason this is a separate module from tray.py: putting the spawn-and-reap
contract in the tray would make INV-20's check need a QApplication and a running
display, inside a script that has to sit beside four headless tools/verify_*.py.
Splitting it out costs one small module and buys a testable lifecycle.

Importing this module spawns nothing and mints nothing. Its one piece of
module state is _warn_state_unsaved, the re-buy warning's pause flag.
"""

import contextlib
import datetime
import fcntl
import http.client
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

import expiry
import paths
from tickets import load as load_tickets
from tickets import newest_record_date, unread_purchases
from tickets import records as read_records

HERE = os.path.dirname(os.path.abspath(__file__))
# From paths.py, never the working folder: a tray started at login does not
# run in the repository (LOTTO-0034 INV-81), and inside the AppImage the code
# folder is read-only (LOTTO-0015 INV-105).
DUMP = paths.DUMP
DEFAULT_PORT = 4322
MIN_PORT, MAX_PORT = 1024, 65535

# ------------------------------------------------------------ starting helpers
#
# LOTTO-0015 §4.2. A source checkout starts each helper as a script; a frozen
# build has no .py files and its sys.executable is the bundled program, which
# lottotracker.py dispatches on its first argument.

SCRIPT = {"serve": "serve.py", "watch": "watch_sms.py"}


def child_command(name, *args):
    """The command line that starts helper `name` ("serve" or "watch"). INV-107."""
    if paths.FROZEN:
        return [sys.executable, name, *args]
    return [sys.executable, os.path.join(HERE, SCRIPT[name]), *args]


# Search paths PyInstaller's runtime hooks for Qt and GLib point into the
# bundle, keeping no copy of the old value (measured at the first build).
BUNDLE_PATH_VARS = ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "GI_TYPELIB_PATH",
                    "XDG_DATA_DIRS")


def _in_bundle(path):
    path = os.path.abspath(path)
    return path == paths.RESOURCES or path.startswith(paths.RESOURCES + os.sep)


def host_env():
    """The environment for a program that is not ours, such as the browser. INV-109.

    PyInstaller's bootloader points LD_LIBRARY_PATH at the bundle and keeps the
    host's value in LD_LIBRARY_PATH_ORIG; a host program given the bundle's path
    can load the wrong libraries. Its runtime hooks also put the bundle on the
    BUNDLE_PATH_VARS search paths, so those lose every entry inside the bundle -
    on KDE, xdg-open can hand the page to a Qt program. The project's own
    children keep the bundle's environment: they are the bundle.
    """
    env = dict(os.environ)
    if paths.FROZEN:
        orig = env.get("LD_LIBRARY_PATH_ORIG")
        if orig is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = orig
        for name in BUNDLE_PATH_VARS:
            if name in env:
                kept = [p for p in env[name].split(os.pathsep) if p and not _in_bundle(p)]
                if kept:
                    env[name] = os.pathsep.join(kept)
                else:
                    del env[name]
    return env


# ------------------------------------------------------- fetch older results
#
# LOTTO-0015 §4.6. The tray's "Fetch older results" item. The wording lives
# here, Qt-free, for refresh_message()'s reason: a headless case can read it.
# A sentence carries no figure, date or game (CLAUDE.md § Privacy), and only
# FETCH_DONE's says "fetched" (INV-112).

FETCH_DONE, FETCH_FAILED = "done", "failed"
FETCH_MESSAGE = {
    FETCH_DONE: "Older results fetched. Older tickets can now be checked.",
    FETCH_FAILED: "Could not get the older results. Nothing was changed; "
                  "try again later.",
}


def fetch_older(write=None):
    """Run the older-results download; FETCH_DONE only if `write` returned.

    `write` defaults to backfill.write_archive, imported here rather than at
    module scope so importing this module stays as light as it was.
    """
    if write is None:
        import backfill
        write = backfill.write_archive
    try:
        write()
    except Exception as exc:  # noqa: BLE001 - any failure is reported as one outcome
        # The cause goes to the log (stderr), never into the notification,
        # whose sentence is fixed. Without it a failed fetch leaves no trace of why.
        print(f"Fetch older results failed: {exc!r}", file=sys.stderr, flush=True)
        return FETCH_FAILED
    return FETCH_DONE

# ------------------------------------------------------------ refresh outcomes
#
# LOTTO-0013 §4.6. The four things Supervisor.refresh() can report, and the one
# sentence each. The wording lives HERE rather than in tray.py for the reason
# port_fallback does (§4.5): this module is Qt-free, so a headless case can read
# it. INV-23 asserts the map is total and that only REFRESH_DONE reads as
# success - the other three name what is NOT known, and a user who reads only
# the first few words must not take any of them for a finished refresh.

REFRESH_DONE = "done"
REFRESH_FAILED = "failed"
REFRESH_RUNNING = "running"
REFRESH_BUSY = "busy"

POST_TIMEOUT = 30.0  # the refresh POST's own ceiling. It is answered without
                     # touching the build, so waiting longer on it only delays
                     # saying the server is not answering (§4.6).

REFRESH_MESSAGE = {
    REFRESH_DONE: "Results refreshed.",
    # Not "the previous results": a FIRST build that failed leaves no model at
    # all, and this sentence has to be true of that page too (§4.6).
    REFRESH_FAILED: (
        "The refresh failed. The page still shows what it had before, "
        "and says so."
    ),
    REFRESH_RUNNING: "Still refreshing. The page shows the result when it finishes.",
    REFRESH_BUSY: (
        "A refresh is already running. The page shows the result when it finishes."
    ),
}


def refresh_message(outcome: str, found=None) -> str:
    """The sentence for an outcome. Only REFRESH_DONE consults `found`.

    LOTTO-0019 §4.5, INV-29/INV-30. Three distinct DONE sentences, and the
    first two are this project's cardinal rule: "nothing was compared" and
    "compared, found nothing" are different facts and must not collapse into
    one string.

    .get(), not [], for the reason tray.py::refresh() used to record at its own
    call site: this is composed inside a Qt slot, where a KeyError kills the
    tray mid-notification. That comment moved here with the lookup. INV-23
    asserts the map is total, so the fallback is unreachable; it exists so that
    if it ever were, the user sees a bare outcome word instead of nothing.

    `found` is subscripted rather than .get()-ed on purpose: it is built by
    serve.py::_compare() and crosses no process boundary, so a missing key is
    a defect in this project's own code, not untrusted input.

    The body is composed from the two integers and nothing else - no ticket
    reference, no board label, no draw date, no division name. A desktop
    notification may be logged and synced off the machine, so the reasoning
    that keeps ticket data out of the URL (LOTTO-0014 INV-21) applies here
    with more force.
    """
    if outcome != REFRESH_DONE:
        return REFRESH_MESSAGE.get(outcome, outcome)
    line = REFRESH_MESSAGE[REFRESH_DONE]
    if found is None:
        # DONE with nothing to compare means exactly one thing: the first
        # successful build in this process. A failed build sets `stale` and is
        # reported as REFRESH_FAILED, so it never reaches here.
        return line + " First check this session — nothing to compare against."
    n, cents = found["new_wins"], found["new_cents"]
    if not n:
        return line + " No new wins."
    # Duplicates page.py::_rands() on purpose: this module is the Qt-free
    # lifecycle the tray imports, and importing the renderer to format one
    # number would couple the notification path to the page.
    return (
        f"{line} {n} new winning line{'' if n == 1 else 's'}, "
        f"R{cents / 100:,.2f}."
    )


def new_ticket_notice(running, busy):
    """What the tray says when the dump grew. LOTTO-0003 §4.7, INV-37.

    Here rather than in tray.py for refresh_message()'s reason: the wording is
    a decision, the tray is the only place a decision cannot be checked without
    constructing a QSystemTrayIcon, and LOTTO-0003 §11 records INV-37 as
    stated-but-unchecked because of exactly that. Moving the decision out makes
    it checkable from a headless script; the tray keeps only the call.

    Every branch has to name an action the user can actually take, which is
    what the stopped-server branch got wrong (LOTTO-0007 (k)): it said to use
    *Refresh results now*, and `tray.sync()` DISABLES that item while the
    server is stopped - deliberately, because asking to see a page is not
    asking to start something (LOTTO-0013). So the item it names had to give,
    not the enablement. *Start server* IS enabled in that state, and starting
    the server builds the model, so it does score the new ticket.

    The busy branch is unreachable through `sync()`, which returns early while
    busy (§4.7). It is kept as a guard against a second caller, and it claims
    only what is true of any caller: the next refresh will pick the ticket up.

    No ticket data in any branch, for refresh_message()'s reason - a desktop
    notification may be logged and synced off the machine.
    """
    if not running:
        return ("A new lottery SMS arrived. "
                "Use “Start server” to score it.")
    if busy:
        return ("A new lottery SMS arrived. "
                "It will be scored on the next refresh.")
    return "A new lottery SMS arrived — refreshing the page."


class Arrivals:
    """What a grown dump owes the user: a notice, a re-buy check, and a refresh
    whose build read the new ticket. LOTTO-0003 INV-37, INV-150.

    Qt-free for new_ticket_notice()'s reason. The tray supplies the dump's size
    and starts the refresh.
    """

    def __init__(self, size):
        self.size = size
        self.refresh_owed = False

    def grew(self, size):
        """True when the dump is bigger than last time: a ticket arrived."""
        grew = size > self.size
        self.size = size
        if grew:
            self.refresh_owed = True
        return grew

    def take_refresh(self, running, busy):
        """True when the owed refresh should start now; it is then not owed.

        A stopped server owes none: starting it builds from the whole dump.
        """
        if not running:
            self.refresh_owed = False
        if busy or not self.refresh_owed:
            return False
        self.refresh_owed = False
        return True

    def finished(self, outcome):
        """True when the refresh was declined, so it is owed again.

        The caller then says nothing: REFRESH_BUSY's sentence promises the
        running build's page, and that build may have read the dump before the
        ticket arrived.
        """
        if outcome != REFRESH_BUSY:
            return False
        self.refresh_owed = True
        return True


# LOTTO-0003 §4.7, INV-36, INV-152. Said once for each watcher that ends.
WATCHER_STOPPED_NOTICE = (
    "New tickets will NOT arrive on their own — the SMS watcher stopped. "
    "Import over the cable meanwhile."
)


# ------------------------------------------------------------ re-buy warnings
#
# LOTTO-0034. The project's primary job: tickets are bought ten draws at a time,
# and the app has to say when one is nearly finished so the next one gets
# bought. Here rather than in tray.py for new_ticket_notice()'s reason - the
# wording, the selection and the state file are all decisions, and a decision
# inside tray.py cannot be checked without constructing a QSystemTrayIcon.

WARN_AT = 2       # draws left, at or below which a ticket is warned about (§3.1)
PRUNE_DAYS = 90   # how long a warned ticket's record is kept (INV-55)

UNKNOWN_GAME_NOTICE = (
    "A ticket names a lottery game this app does not recognise, so it cannot "
    "say when that ticket runs out. The draw calendar needs updating."
)
# LOTTO-0007 (q), INV-66: a ticket with ndraws < 1, or a purchase message the
# parser refused (LOTTO-0001 INV-155), is damaged, not a new game, so it must
# not send the user to update the draw calendar.
MALFORMED_TICKET_NOTICE = (
    "A ticket message in your records could not be read properly, so the app "
    "cannot say when that ticket runs out. The message may be damaged."
)
# LOTTO-0007 (p), INV-65: the warned-list could not be saved.
WARN_STATE_NOTICE = (
    "Re-buy warnings are paused until Lotto Tracker restarts: it could not "
    "save which tickets it has already warned you about. Check that your "
    "settings folder can be written to."
)
# LOTTO-0083. The user's choice, 2026-11-02, from the gaps between their
# purchases: long enough that most ordinary gaps stay quiet, short enough that a
# ticket bought during a gap may still be running.
SMS_QUIET_DAYS = 14
# How long a freshly started tray waits before judging. The watcher is still
# catching up then, so the notice could be false within a minute of being said.
SMS_QUIET_GRACE_S = 600
# A fixed sentence with no date or count: the newest SMS's date is a ticket's
# purchase date, and a notification carries no ticket data (CLAUDE.md, INV-83).
SMS_QUIET_NOTICE = (
    "No lottery SMS has reached this app for a while, so it cannot warn you "
    "about a ticket bought since then. Check that your phone is connected "
    "through KDE Connect."
)
# LOTTO-0028, the evening check. South African time: the draws are at about
# 21:00, and the user chose about an hour after them (2026-11-06, 2026-11-11).
CHECK_AT = datetime.time(22, 0)
# One check a night, so the second failure in a row is the user's "a full day of
# failures". Counted rather than timed: two checks a tick apart on consecutive
# nights are a few seconds either side of 24 hours.
CHECK_FAILURES_BEFORE_NOTICE = 2
# Names no menu item: a failure can be the server stopping, and that state
# disables Refresh results now (LOTTO-0003 §4.7's rule).
CHECK_FAILING_NOTICE = (
    "Lotto Tracker has not been able to check for new results for a day. It "
    "will keep trying each evening, and the page says when results were last "
    "checked."
)
# The notices that report a fault. tray.py shows these with note()'s failure
# icon, and asks this set rather than deciding which strings are faults itself.
FAULT_NOTICES = frozenset({UNKNOWN_GAME_NOTICE, MALFORMED_TICKET_NOTICE,
                           WARN_STATE_NOTICE, SMS_QUIET_NOTICE,
                           CHECK_FAILING_NOTICE})

# Set by the first failed state-file write; cleared only by a restart (s4.5).
_warn_state_unsaved = False


# Explicit, not %a/%b - see expiry_notice().
_DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def sms_is_quiet(newest, today):
    """Has the phone gone quiet? LOTTO-0034 INV-82.

    `newest` is the date of the dump's newest record. None means there is no
    record to be recent, so it counts as quiet.
    """
    return newest is None or (today - newest).days >= SMS_QUIET_DAYS


def sms_quiet_notices(today, path=None):
    """The stale-data notice, if one is owed today. LOTTO-0034 INV-82, INV-83.

    Recorded nowhere, so it recurs each day until an SMS arrives: the user chose
    that on 2026-11-02, and it is a report that collection may have stopped
    rather than a re-buy nudge. A missing dump is quiet too. Nothing may raise
    from here, because this runs in the tray's timer slot.
    """
    try:
        newest = newest_record_date(today, path or DUMP)
    except OSError:
        newest = None
    return [SMS_QUIET_NOTICE] if sms_is_quiet(newest, today) else []


def check_due(last, now):
    """Has a CHECK_AT passed since `last`? LOTTO-0013 INV-102.

    Both are naive South African times, as clock.now() returns. The newest CHECK_AT at or
    before `now` is yesterday's until tonight's arrives, so an evening the
    machine slept through is caught up on waking, not a day later.
    """
    newest = datetime.datetime.combine(now.date(), CHECK_AT, tzinfo=now.tzinfo)
    if newest > now:
        newest -= datetime.timedelta(days=1)
    return last < newest


class EveningCheck:
    """When the tray checks results by itself, and what it says. INV-102, INV-103.

    Here and Qt-free for refresh_message()'s reason: the tray supplies the time
    and displays strings, and every decision is checkable from a headless script.
    """

    def __init__(self, now):
        # Starting the tray counts as a check: the server's opening build
        # fetches results, so the first evening check is the next CHECK_AT.
        self.last = now
        self.failures = 0

    def due(self, now):
        return check_due(self.last, now)

    def started(self, now):
        self.last = now

    def finished(self, outcome, found):
        """The notices one check owes: a new win, or a day of failing, or none.

        BUSY means a refresh the user started is fetching anyway, so it counts
        as a check. RUNNING is a build still going past the wait; it is neither
        a success nor a failure, and moves nothing.
        """
        if outcome == REFRESH_RUNNING:
            return []
        if outcome != REFRESH_FAILED:
            self.failures = 0
            won = outcome == REFRESH_DONE and found and found["new_wins"]
            return [refresh_message(outcome, found)] if won else []
        self.failures += 1
        # == rather than >=: said once, until a check succeeds.
        return ([CHECK_FAILING_NOTICE]
                if self.failures == CHECK_FAILURES_BEFORE_NOTICE else [])


def day_label(day):
    """A date as a sentence reads it: "Fri 21 Nov". See expiry_notice()."""
    return f"{_DAY_NAMES[day.weekday()]} {day.day} {_MONTH_NAMES[day.month - 1]}"


def expiry_notice(game_name, final_draw, draws_left):
    """One ticket's re-buy warning, as a string. LOTTO-0034 §4.7, INV-54.

    The game name, the final draw date and the number of draws left, and NO
    other field of the ticket: not the reference, the board numbers, the cost,
    the prize or the purchase date. That bound is the whole of §3.3's exception
    to new_ticket_notice()'s "no ticket data in any branch" rule - the user was
    shown the trade and chose usefulness, because with two tickets running a
    notice that will not name the game cannot say what to go and buy. A desktop
    notification may be logged and synced off the machine, so the exception is
    bounded here rather than widened at the call site.

    The date is formatted by hand rather than with %-d: the zero-padded %d
    reads as a serial number in a sentence, and %-d is glibc-only. The day and
    month names come from day_label() and the tables above it rather than %a
    and %b, which go
    through LC_TIME - and Qt calls setlocale() when QApplication is built, so
    those two words would arrive in the desktop's language inside an otherwise
    English sentence.
    """
    return (
        f"Your {game_name} ticket has {draws_left} "
        f"draw{'' if draws_left == 1 else 's'} left — last draw "
        f"{day_label(final_draw)}. "
        "Time to buy the next one."
    )


def _read_warned(path):
    """The state file's records, or none of them.

    A missing, unreadable or malformed file yields an empty list rather than
    raising - read_settings()'s rule, for read_settings()'s reason. The cost is
    a REPEATED notice rather than a lost one, which is the right way round for
    a file the user may delete.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict) or not isinstance(data.get("warned"), list):
        return []

    def usable(r):
        if not (isinstance(r, dict) and isinstance(r.get("ref"), str)
                and isinstance(r.get("final"), str)):
            return False
        try:
            datetime.date.fromisoformat(r["final"])
        except ValueError:
            # `final` is compared LEXICALLY against an ISO cutoff, so a value
            # that is not a date is never older than it and is never pruned -
            # and its `ref` then stays in the warned set for good, silencing
            # the one notice this project exists to give (INV-55, INV-56).
            return False
        return True

    return [r for r in data["warned"] if usable(r)]


def _write_warned(path, records):
    """The state file's one writer (LOTTO-0034 §4.5).

    Through paths.write_atomic(): temp file then rename, 0600. open(path, "w")
    empties the file BEFORE json.dump runs, so a failure between the two
    destroyed every record rather than one - which inverts the crash direction §4.5 chose on purpose. That
    section accepts a crash costing a MISSED notice; losing the history costs
    the opposite, re-warning every live ticket and breaching §3.2's "say it
    once", which is a user decision rather than an implementation detail. It
    also gives §6's full-disk case a bound: the tray dies, but the record of
    what has already been said survives.

    Owner-only, because the records carry VAS references and CLAUDE.md's
    privacy rule treats a reference as identifying on its own.
    """
    paths.write_atomic(path, json.dumps({"warned": records}))


def _save_or_pause(path, records):
    """Write the warned-list, or pause re-buy notices if it cannot be written.

    -> True when saved. On OSError - an unwritable config directory, a
    read-only home, a full disk - it sets the pause flag and returns False
    rather than raising: this runs in the tray's timer slot, where an exception
    kills the tray (LOTTO-0034 s4.5, INV-65).
    """
    global _warn_state_unsaved
    try:
        _write_warned(path, records)
    except OSError:
        _warn_state_unsaved = True
        return False
    return True


def _malformed(t):
    """ndraws below 1: both calendar functions raise ValueError for it, and the
    shared catch would call it an unknown game (INV-66)."""
    return t.ndraws < 1


def _qualifies(draws_left, ref, warned):
    """§4.4's test: is this ticket owed a re-buy notice right now?

    Both halves matter. The upper bound is the user's decision (§3.1); the
    LOWER bound is what stops a first run against a dump of 561 mostly-finished
    tickets firing hundreds of notices, and it is what makes INV-52 true - an
    expired ticket is never warned about however recently it expired, because
    "two draws remain" would then be false.
    """
    return 0 < draws_left <= WARN_AT and ref not in warned


@contextlib.contextmanager
def _warn_lock(path):
    """An exclusive flock on a sidecar of the state file, for the read-then-write.

    Two trays (a second launch, an autostart beside a hand start) both read
    before either wrote, and both warned (LOTTO-0119). A sidecar for
    watch_sms.lock_path()'s reason: the state file is replaced by a rename,
    and a lock on a replaced file locks nothing. Python opens it close-on-exec,
    so no child holds it. Where it cannot be opened, the call goes on unlocked:
    the write beside it fails too and pauses the warnings (INV-65). Where the
    filesystem has no working locks, it goes on unlocked too: a second tray
    might repeat a notice, which beats no notice at all.
    """
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), mode=0o700, exist_ok=True)
        fd = os.open(path + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        yield
        return
    try:
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def expiry_notices(today, tickets=None, state_path=None):
    """Every notice owed right now, and the state write that makes it once.

    LOTTO-0034 §4.7; INV-52, INV-53, INV-55, INV-56, INV-65, INV-66.

    This owns loading, selection and the state file; tray.py owns none of them
    and holds no decision, which is what makes those invariants reachable
    from a headless script. `tickets` and `state_path` are injectable so a
    verifier can supply constructed tickets and a temporary file.

    Which tickets qualify is _qualifies()'s rule, and its docstring says why.

    The unit is the TICKET, not the entry: a Lotto ticket is entered in up to
    three pools sharing one start and one ndraws, so all three expire together
    and warning per entry would say the same thing three times. Ticket.ref is
    the key - measured 2026-08-22, 561 tickets carry 561 distinct references.

    The record is written BEFORE the notices are returned, not after. A crash
    between the two then costs a missed notice rather than a repeated one,
    which is the OPPOSITE direction to _read_warned()'s rule and is deliberate:
    "say it once" is a user decision, so a duplicate contradicts the contract
    directly, while a missed notice is a cost the spec already accepts. Do not
    harmonise the two.
    """
    unread = 0
    if tickets is None:
        # tickets.load() opens the dump directly and RAISES on a missing one,
        # so the catch is here rather than left to the caller: this runs inside
        # the tray's timer slot, where an exception kills the tray.
        try:
            tickets = load_tickets(DUMP)
        except (OSError, ValueError):
            tickets = []
        with contextlib.suppress(OSError, ValueError):
            unread = unread_purchases(read_records(DUMP))
    path = state_path or expiry_state_path()
    with _warn_lock(path):
        return _expiry_notices(today, tickets, path, unread)


def _expiry_notices(today, tickets, path, unread):
    # Pruned on every write, keyed on the ticket's own final draw rather than
    # on the write date, so the file cannot grow without bound (INV-55).
    cutoff = (today - datetime.timedelta(days=PRUNE_DAYS)).isoformat()
    # Read ONCE. The write test at the end compared against a SECOND call, so
    # a record the reader had dropped was absent from both sides and never
    # triggered the rewrite that would clear it from disk. Such a record is
    # still left there: it is invisible to every reader, and spotting it here
    # would need a second reader of this file, which s4.5 forbids.
    on_disk = _read_warned(path)
    records = [r for r in on_disk if r["final"] >= cutoff]
    warned = {r["ref"] for r in records}

    # Paused by an earlier failed write: select nothing for a re-buy notice
    # and attempt no write, until a restart clears the flag (s4.5).
    paused = _warn_state_unsaved
    # A purchase message the parser refused is in no ticket list, so it is
    # said here or nowhere (LOTTO-0001 INV-155).
    notices, unknown, malformed = [], False, unread > 0
    for t in tickets:
        if _malformed(t):
            malformed = True
            continue
        try:
            left = expiry.draws_left(t.game, t.start, t.ndraws, today)
            # A game in DRAW_DAYS but not DISPLAY_NAME is the same defect from
            # the other table, and raised in the tray's timer (LOTTO-0119).
            name = expiry.DISPLAY_NAME[t.game]
        except OverflowError:
            # Its draws run past the last date Python has: damage, not a new game.
            malformed = True
            continue
        except (KeyError, ValueError):
            # LOTTO-0031's failure class: a rebrand makes every new ticket
            # unknown at once. Loud, but ONCE per call however many tickets
            # carry it - one per ticket would be a burst of hundreds.
            unknown = True
            continue
        if paused or not _qualifies(left, t.ref, warned):
            continue
        final = expiry.final_draw_date(t.game, t.start, t.ndraws)
        warned.add(t.ref)
        records.append({"ref": t.ref, "final": final.isoformat()})
        notices.append(
            expiry_notice(name, final, left)
        )

    if not paused and records != on_disk and not _save_or_pause(path, records):
        # These records were not saved, so showing their notices now would
        # repeat them on the next call. Said once instead.
        notices = [WARN_STATE_NOTICE]

    # Defect notices are not re-buy notices: they recur, paused or not.
    if malformed:
        notices.append(MALFORMED_TICKET_NOTICE)
    if unknown:
        # Deliberately NOT recorded, so it recurs every day until the table is
        # updated. Mechanically it cannot be: §4.5's record needs a `final` and
        # final_draw_date() raises for exactly these games. And it should not
        # be - this reports a DEFECT rather than nudging a re-buy, and "say it
        # once" is a decision about re-buy notices. Going quiet about a game
        # the app cannot score is LOTTO-0031 exactly (INV-53, INV-56).
        notices.append(UNKNOWN_GAME_NOTICE)
    return notices


# --------------------------------------------------------------- settings I/O
#
# These live here rather than in serve.py because tray.py needs to READ them and
# may not import serve (LOTTO-0013 §4.1's one-way arrow), while serve.py owns
# WRITING them because POST /settings is a server route. One reader, called
# by the tray at startup, serve.py (the model builder and the settings route)
# and android_entry.py.
# LOTTO-0002 §4.7 owns the format: the paths, the key, the default and the
# fallback below.


def config_home():
    # A relative value is ignored, as paths.py ignores one: the tray and the
    # server run in different folders, so each would read its own settings.
    base = os.environ.get("XDG_CONFIG_HOME") or ""
    return base if os.path.isabs(base) else os.path.join(
        os.path.expanduser("~"), ".config"
    )


def autostart_path():
    return os.path.join(config_home(), "autostart", "lotto-tracker-tray.desktop")


def settings_path():
    return os.path.join(config_home(), "lotto-tracker", "settings.json")


def expiry_state_path():
    """Which tickets have already had their re-buy warning (LOTTO-0034 §4.5).

    Beside settings.json and resolved the same way, but a SEPARATE file, and
    that is deliberate. settings.json is read here and written only by
    serve.py::write_settings() behind its lock, because POST /settings is a
    server route (LOTTO-0013 §4.1). Putting warn-state in it would give it a
    second writer that is not the server - the exact arrangement that rule
    exists to prevent. This file has one writer, expiry_notices(), which only
    the tray process calls.
    """
    return os.path.join(config_home(), "lotto-tracker", "expiry_warned.json")


def read_settings():
    """The settings as currently stored.

    A missing, unreadable or malformed settings.json yields the default rather
    than raising. Every caller shares that rule, because each fails
    differently otherwise - the tray never appears, the build dies, or a toggle
    500s - and all would be caused by one corrupt file that should simply
    have been ignored.

    open_on_start defaults to False (LOTTO-0095): the tray autostarts at login,
    and a browser tab opening at every boot was the user's complaint. The
    switch on the page still turns it on.
    """
    open_on_start = False
    wifi_refresh = WIFI_REFRESH_DEFAULT
    try:
        with open(settings_path(), encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, dict) and isinstance(data.get("open_on_start"), bool):
            open_on_start = data["open_on_start"]
        # isinstance first: a list or an object cannot be looked up in a dict.
        choice = data.get("wifi_refresh") if isinstance(data, dict) else None
        if isinstance(choice, str) and choice in WIFI_REFRESH:
            wifi_refresh = choice
    except (OSError, ValueError):
        pass
    return {
        "autostart": os.path.exists(autostart_path()),
        "open_on_start": open_on_start,
        "wifi_refresh": wifi_refresh,
    }


# The phone's one setting (LOTTO-0106 §4.4): how often returning to the app on
# Wi-Fi downloads results again, with the page's label for each. The interval
# behind each choice is android_entry's decision: every key here but "off"
# needs a row in android_entry.WIFI_INTERVAL_S, or the phone treats it as
# "off". The desktop stores the default and reads nothing from it.
WIFI_REFRESH = {
    "always": "Every time I open the app",
    "hourly": "At most once an hour",
    "daily": "At most once a day",
    "weekly": "At most once a week",
    "off": "Never (I refresh by hand)",
}
WIFI_REFRESH_DEFAULT = "always"


BROWSER_WAIT = 10  # seconds open_browser() waits for the opener to report


def open_browser(url):
    """Open url in the user's browser, OUTSIDE this process's systemd unit.

    LOTTO-0094. The desktop runs the autostarted tray as a systemd user
    service whose KillMode is control-group, and webbrowser.open() started
    Firefox inside it: stopping the service then closed the user's browser.
    systemd-run --scope gives the opener, and the browser it starts, a unit of
    its own, which no stop of ours can reach. xdg-open honours the desktop's
    default browser, as webbrowser.open() did.

    Without systemd-run there is no unit to escape, so webbrowser.open() is
    safe there. A non-zero exit is reported as False, never retried through
    webbrowser.open(), which would put the browser back inside our unit.
    Blocks up to BROWSER_WAIT seconds: call it off the GUI thread.
    """
    if shutil.which("systemd-run") is None or shutil.which("xdg-open") is None:
        return webbrowser.open(url)
    try:
        child = subprocess.Popen(
            ["systemd-run", "--user", "--scope", "--quiet", "--collect",
             "--", "xdg-open", url],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=host_env(),  # not the bundle's library path (INV-109)
        )
    except OSError:
        return False
    try:
        return child.wait(timeout=BROWSER_WAIT) == 0
    except subprocess.TimeoutExpired:
        # Some openers stay in the foreground with the browser. It is in its
        # own scope already; reap it whenever it ends.
        threading.Thread(target=child.wait, daemon=True).start()
        return True


def _port_or_default(port):
    """$PORT, then $LOTTO_PORT, then 4322 - and a bad value FALLS BACK, saying so.

    Same precedence as serve.py::resolve_port(), deliberately: one predictable
    knob across the project, so a tool setting $PORT does not also have to learn
    this project's own variable name.

    **The behaviour on a bad value diverges from serve.py's, and that divergence
    is deliberate. Do not "unify" these two functions.**

      * `serve.py` is MACHINE-facing. An external process manager must never be
        silently handed a port other than the one it asked for, so an unusable
        value is fatal there.
      * this is HUMAN-facing. A tray that exits just vanishes - no window, no
        terminal, no icon - so a typo in a shell profile would look exactly like
        the application being broken. It falls back and says so instead, the
        same rule read_settings() follows for a corrupt settings.json.

    That asymmetry is safe rather than merely tolerable, because the fallback
    cannot deceive a manager: a manager range-checks a port before it sets it,
    and it launches `serve.py` directly - so the unusable case is unreachable on
    the managed path, and the path where it IS reachable is the one with a human
    reading the notification. Below 1024 a non-root tray cannot bind, so
    accepting it only defers the failure to a confusing "port in use".

    Returns (port, fallback_message_or_None). The message names whichever source
    was bad, and tray.py raises it as a NOTIFICATION - never a print, which an
    autostarted tray has no terminal to carry (LOTTO-0013 §4.5).
    """
    if port is not None:
        source, raw = "port", port
    else:
        source, raw = next(
            ((n, os.environ[n]) for n in ("PORT", "LOTTO_PORT") if os.environ.get(n)),
            ("PORT", None),
        )
    if raw in (None, ""):
        return DEFAULT_PORT, None
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_PORT, f"{source}={raw!r} is not a number; using {DEFAULT_PORT}"
    if not MIN_PORT <= n <= MAX_PORT:
        return DEFAULT_PORT, (
            f"{source}={n} is outside {MIN_PORT}-{MAX_PORT}; using {DEFAULT_PORT}"
        )
    return n, None


# What a request that got no usable HTTP answer raises. HTTPException is in
# neither of the others: it is a reply cut short, or one that is not HTTP.
NO_ANSWER = (urllib.error.URLError, OSError, http.client.HTTPException)


class Supervisor:
    """Owns the token, the port and the child process. No Qt anywhere."""

    def __init__(self, port=None):
        self.port, self.port_fallback = _port_or_default(port)
        self.url = f"http://127.0.0.1:{self.port}"
        self.token = None
        self.child = None
        # Names this run's child in its /status answer, so is_ready() cannot
        # take another program on the port for it (INV-168). Not a secret.
        self.run_id = None
        # For every request to our own server. urlopen() would obey the
        # session's http_proxy and send the token off the machine (INV-154).
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        # What the last refresh THIS Supervisor waited out found (LOTTO-0019
        # §4.5). Initialised here rather than on first use: refresh() returns
        # REFRESH_BUSY on a 409 WITHOUT polling, so a first-ever refused
        # refresh would otherwise reach an attribute that was never assigned -
        # and an AttributeError inside a Qt slot is the failure refresh_message's
        # .get() guards against one line further on. Only DONE consults it.
        self.found = None
        # start() runs on a worker thread and stop() on the GUI thread. The lock
        # makes a stop() that lands mid-spawn wait for the child and reap it;
        # `closed`, set by the tray's final stop, refuses a start() that a
        # worker reaches after Quit (LOTTO-0118).
        self._lock = threading.Lock()
        self.closed = False

    # -- lifecycle -----------------------------------------------------------

    def start(self):
        """Spawn the child. No-op if one is already running; RuntimeError
        after the final stop()."""
        with self._lock:
            if self.closed:
                raise RuntimeError("the tray is quitting")
            self._spawn()

    def _spawn(self):
        if self.is_running():
            return
        # Per start(), not per process: a Stop then Start is a new run and gets
        # a new token, so a tab left open across the restart is told to reload
        # rather than staying silently authorised.
        token = secrets.token_urlsafe(32)
        run_id = secrets.token_urlsafe(16)
        try:
            child = subprocess.Popen(
                child_command("serve"),
                # Not optional. tickets.load()'s default dump path is relative
                # to the working directory, and an autostart session's cwd is
                # not the data folder, so without this the child finds no
                # messages and renders an empty page. paths.DATA is the
                # repository in a source checkout (LOTTO-0015 §4.2).
                cwd=paths.DATA,
                env={
                    **os.environ,
                    "LOTTO_TOKEN": token,
                    "LOTTO_RUN_ID": run_id,
                    # BOTH port variables, both set to the port this object
                    # already decided on. serve.py::resolve_port() reads $PORT
                    # first, and a $PORT inherited from the session would send the
                    # child somewhere the tray is not looking - which is the
                    # 421 on every request that §4.5 exists to prevent.
                    "LOTTO_PORT": str(self.port),
                    "PORT": str(self.port),
                },
            )
        except OSError:
            # A failed spawn must leave NOTHING behind. Minting into
            # self.token first left a token set beside no child, so post()'s
            # `if not self.token` guard passed and sent the token to whatever
            # holds the port - and refresh() polled its full 300-second
            # deadline, holding the tray's one-job flag, over a build that was
            # never started.
            self.token, self.child, self.run_id = None, None, None
            raise
        # All three, and only once the spawn has actually returned a child.
        self.token, self.child, self.run_id = token, child, run_id

    def is_running(self):
        return self.child is not None and self.child.poll() is None

    def is_ready(self, timeout=10.0):
        """True once the child is ANSWERING, not merely alive.

        Popen returns before the child has bound anything, so is_running() is
        true during a window in which the port refuses connections, or in
        which another program is answering on it: our child finds the port
        taken only once it has loaded. So only an answer carrying this run's id
        counts (INV-168). A Supervisor that spawned nothing has no id to match,
        and any HTTP status counts, including a 421: the question is then
        whether something is listening.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            # Only a child of OURS that has died ends this early. A Supervisor
            # that spawned nothing - s4.1 and s4.6 case 3, the managed run
            # where something else started serve.py - has no child to be dead,
            # and a bare `not self.is_running()` returned False for a server
            # answering perfectly. refresh() already guards it this way; two
            # methods of one class disagreed about the same shape.
            if self.child is not None and not self.is_running():
                return False
            try:
                if self.child is None:
                    self._opener.open(self.url + "/status", timeout=1).close()
                    return True
                answer = self.status(timeout=1)
                if isinstance(answer, dict) and answer.get("run") == self.run_id:
                    return True
            except urllib.error.HTTPError:
                if self.child is None:
                    return True
            except (*NO_ANSWER, ValueError):
                pass
            time.sleep(0.1)
        return False

    def stop(self, timeout=5.0, final=False):
        """terminate(), then kill() after the timeout, then wait().

        terminate() alone is not enough: the server may be mid-build inside a
        non-interruptible fetch, and a child ignoring SIGTERM while blocked in a
        socket read keeps the port. The wait() is what actually reaps it, and it
        is what INV-20 observes - `child` is deliberately left set afterwards so
        the case can inspect returncode.

        `final=True` is the tray quitting: no later start() may spawn. Never
        raises, so a caller's next step (the watcher's stop, the quit) still runs.
        """
        with self._lock:
            if final:
                self.closed = True
            self.token = None
            _reap(self.child, timeout)

    # -- talking to it -------------------------------------------------------

    def post(self, path, timeout=300.0):
        """POST to the child carrying the token. Raises on anything but 2xx.

        The long default is deliberate: a rebuild is 27 requests against a
        third-party API that failed four of seven attempts when measured. A
        timeout is still required, because without one a single hung POST wedges
        the tray's one-job-at-a-time guard permanently.
        """
        if not self.token:
            raise RuntimeError("the server is not running")
        # A child of OURS that has died means the port may now belong to
        # something else, and this request carries the token. Same shape as
        # is_ready() and refresh(): a Supervisor that spawned nothing has no
        # child to test and is not covered by this.
        if self.child is not None and not self.is_running():
            raise RuntimeError("the server stopped")
        req = urllib.request.Request(
            self.url + path, method="POST", headers={"X-Lotto-Token": self.token}
        )
        with self._opener.open(req, timeout=timeout) as res:
            return res.read().decode()

    def status(self, timeout=5.0):
        """GET /status, parsed. No token - it is a GET (LOTTO-0014 §4.1).

        is_ready() uses this for our own child only. For a server this did not
        spawn it counts ANY HTTP status as an answer, including the 421 and 500
        this raises on, so using it there would make a server that answers 421
        look like one that is not listening (§4.1).
        """
        with self._opener.open(self.url + "/status", timeout=timeout) as res:
            return json.loads(res.read().decode())

    def refresh(self, timeout=300.0, interval=2.0, wait_turn=False):
        """POST /refresh, then WAIT for the build. Returns one of the four
        outcomes above (LOTTO-0013 §4.6, INV-23).

        202 means ACCEPTED, not finished: serve.py::refresh() starts a daemon
        thread and returns, so reporting on the POST's return says "Results
        refreshed." milliseconds into a thirty-second build - and says it just
        as readily when the build then raises, which four of seven measured
        attempts did. The completion is observable from outside the process
        because State.begin() sets `building` before the POST is answered and
        State.fail() sets `stale` without touching the model (INV-18), so this
        is a wait on a signal that already exists, not a second opinion.

        `wait_turn` is for a ticket that has just arrived: a build already
        running read the dump before it, so its page would lack the ticket.
        This call then waits that build out and asks again (LOTTO-0003
        INV-150).

        `timeout` is ONE deadline over the whole call, never one for the POST
        and another for the poll.
        """
        deadline = time.monotonic() + timeout
        while True:
            left = max(0.1, deadline - time.monotonic())
            try:
                self.post("/refresh", timeout=min(POST_TIMEOUT, left))
                break
            except urllib.error.HTTPError as err:
                # 409 alone: a refresh declined because one is already running
                # is not a failure, and the build it names is not this call's.
                # Everything else (403, 500, a timeout) still raises and is
                # still reported as a failure.
                if err.code != 409:
                    raise
            if not wait_turn or self._wait_for_build(deadline, interval) is None:
                return REFRESH_BUSY
        answer = self._wait_for_build(deadline, interval)
        if answer is None:
            return REFRESH_RUNNING
        # The build is over, so this answer is the one that describes it
        # (LOTTO-0019 §4.5). BUSY and RUNNING never reach here, so neither
        # disturbs `found`.
        self.found = answer.get("found")
        return REFRESH_FAILED if answer.get("stale") else REFRESH_DONE

    def _wait_for_build(self, deadline, interval):
        """Poll /status until no build is running. The answer that said so, or
        None if the deadline came first."""
        while True:
            # Clamped to what is left, which is what keeps `timeout` one
            # deadline. A poll with nothing left simply fails, and the check
            # below then reports it as still running.
            left = deadline - time.monotonic()
            try:
                answer = self.status(timeout=max(0.0, min(5.0, left)))
            except (*NO_ANSWER, ValueError):
                # One dropped response, or one malformed body, is not evidence
                # that a thirty-second build failed. Only a child of OURS that
                # has died ends the wait early (§4.6 case 1); a Supervisor that
                # spawned nothing cannot ask, and keeps polling (case 3).
                if self.child is not None and not self.is_running():
                    raise RuntimeError("the server stopped while refreshing")
            else:
                if not answer.get("building"):
                    return answer
            # The deadline is tested AFTER a poll attempt, never before, so None
            # is never returned about a build nothing tried to look at.
            if time.monotonic() >= deadline:
                return None
            time.sleep(min(interval, max(0.0, deadline - time.monotonic())))


class SmsWatch:
    """Own the SMS-watcher child: `watch_sms.py`, and its death (LOTTO-0003).

    The same spawn-and-reap contract as Supervisor, deliberately in the same
    Qt-free module so the lifecycle stays checkable from a headless script -
    but with no token and no port, because this child talks to the phone over
    D-Bus and never to us. It is a SECOND child of the tray, not a second
    server.

    A failure to start is not fatal and must not be silent: without it new
    tickets simply stop arriving, which on the page is indistinguishable from
    not winning - the failure this project exists to prevent. `died_early()`
    is what lets the tray say so (INV-36).
    """

    def __init__(self, command=None):
        # The command is injectable for the same reason run_headless() takes a
        # supervisor: INV-36's case has to drive spawn-and-reap without running
        # the real watcher, which would talk to the phone and APPEND TO THE
        # REAL DUMP. A verifier with a side effect on live data is not one.
        self.command = command or child_command("watch")
        self.child = None
        # Raised by stop() before it terminates, so died_early() can tell a
        # watcher that was stopped from one that fell over at startup.
        self._stopped = False
        # True from start() until its end is asked for or reported, so
        # stopped_notice() speaks once.
        self._expected = False

    def start(self):
        """Spawn the watcher. No-op if one is already running."""
        if self.is_running():
            return
        self._stopped = False
        self._expected = True
        try:
            self.child = subprocess.Popen(
                self.command,
                # The same folder Supervisor.start() uses. watch_sms.py takes its
                # own paths from paths.py, so nothing here depends on it.
                cwd=paths.DATA,
            )
        except OSError as exc:
            # Not fatal: no child reads as died_early(), and the tray says
            # new tickets will not arrive (LOTTO-0118).
            print(f"The SMS watcher could not start: {exc}", file=sys.stderr, flush=True)
            self.child = None

    def is_running(self):
        return self.child is not None and self.child.poll() is None

    def died_early(self, timeout=3.0):
        """True if the child is already gone - the "dbus-python is missing" case.

        A short wait, not a poll of the exit code alone: Popen returns before
        the child has reached its own imports, so an immediate poll() reports a
        healthy process that is about to exit(1). Returns False while it lives,
        which is the answer for every healthy run.
        """
        if self.child is None:
            return True
        try:
            self.child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return False
        # A watcher the user STOPPED did not die at startup. stop() raises this
        # flag before it terminates, so a wait that returns because of a stop
        # is not reported as the "dbus-python is missing" case.
        return not self._stopped

    def stopped_notice(self):
        """The sentence owed when the watcher ended without stop(), else None.

        Covers a watcher that never spawned, one that failed at startup, and
        one that dies hours later. Said once per start(). INV-152.
        """
        if not self._expected or self.is_running():
            return None
        self._expected = False
        return WATCHER_STOPPED_NOTICE

    def stop(self, timeout=5.0):
        """terminate(), then kill() after the timeout, then wait().

        Same shape as Supervisor.stop() and for the same reason: the watcher
        sits in a GLib main loop and may be mid-write to the dump, and a child
        that ignores SIGTERM would outlive the tray holding a D-Bus name.
        """
        # Before the terminate(), not after: died_early() may already be inside
        # its wait() on another thread, and it reads this flag once the wait
        # returns to decide whether the exit was a death or a stop.
        self._stopped = True
        self._expected = False
        _reap(self.child, timeout)


def _reap(child, timeout):
    """Both children's stop: terminate(), kill() after `timeout`, then wait().

    Never raises. A child that outlives kill() too (stuck in the kernel) is
    left for init to reap; raising here skipped the watcher's stop and the
    tray's quit (LOTTO-0118)."""
    if child is None:
        return
    try:
        if child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=timeout)
                return
            except subprocess.TimeoutExpired:
                child.kill()
        child.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        print(f"Child {child.pid} did not exit after kill()", file=sys.stderr, flush=True)


def free_port():
    """A concrete free port, for callers that must not collide with 4322.

    Not LOTTO_PORT=0: serve.py builds its Host allowlist from the same value, so
    port 0 would produce {"127.0.0.1:0", "localhost:0"} and 421 everything, and
    nothing reports a kernel-assigned port back to the parent.
    """
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]
    finally:
        s.close()
