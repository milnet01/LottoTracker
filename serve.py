"""Serve the local page. Standard library only, and NEVER imports PySide6.

Three specs govern this file:
  LOTTO-0002  the model, the build lifecycle, what the page shows
  LOTTO-0014  the HTTP surface and the security boundary
  LOTTO-0013  INV-19 - nothing here may import Qt, at any depth

Everything that binds, builds or serves sits behind `if __name__ == "__main__"`,
so importing this module is safe and starts nothing. INV-19's check depends on
that: without it the check hangs instead of failing, and a hanging check reads
as a broken test rather than a broken contract.

    python3 serve.py            # http://127.0.0.1:4322
    PORT=5000 python3 serve.py       # $PORT wins: the knob a process manager sets
    LOTTO_PORT=5000 python3 serve.py # unchanged; used when $PORT is not set
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import json
import os
import re
import secrets
import sys
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any, Callable, Dict, Iterable, Mapping

import clock
import expiry
import page
import paths

# Module scope, not lazy inside refresh()'s work(): GET /status reads
# results.requests_made on every poll, so it is needed outside a build too
# (LOTTO-0019 §4.2). results.py is stdlib-only, so this starts nothing and
# breaks no invariant - LOTTO-0013's INV-19 forbids Qt, not stdlib.
import results

if TYPE_CHECKING:
    from tickets import Ticket

# A JSON-shaped record: a model, a win, a draw, a store entry.
Record = Dict[str, Any]

HERE = os.path.dirname(os.path.abspath(__file__))
# ONE answer for where the dump is, and it is paths.py's (LOTTO-0015 INV-105),
# so a missing dump never reads as a failed build.
DUMP = paths.DUMP
# The accepted-wins store (LOTTO-0104 §4.2). Looked up at each call, so a test
# can point it into a temporary folder; this file is its one reader and writer.
ACCEPTED = paths.ACCEPTED
DEFAULT_PORT = 4322
MAX_BODY = 4096  # LOTTO-0014 §4.1: an unbounded rfile.read() is a hang
SETTINGS_BODY_KEYS = ("autostart", "open_on_start", "wifi_refresh")
# The keys settings.json holds; autostart is the desktop file's presence.
SETTINGS_FILE_KEYS = ("open_on_start", "wifi_refresh")

# Header values come from literals only. BaseHTTPRequestHandler does NOT
# validate CRLF in a header value - measured - so send_header() is never called
# with anything derived from a request (LOTTO-0014 INV-14).
SECURITY_HEADERS = (
    ("X-Frame-Options", "DENY"),
    ("Content-Security-Policy", "frame-ancestors 'none'"),
    ("Cache-Control", "no-store"),
)
# The stylesheet alone may be kept: it holds nothing of a ticket, and its address
# changes with its content (LOTTO-0014 INV-21, LOTTO-0002 INV-143).
KEPT_HEADERS = tuple(
    (k, "private, max-age=31536000, immutable" if k == "Cache-Control" else v)
    for k, v in SECURITY_HEADERS)
# The stylesheet needs no token on the desktop, so this is what stops another
# site's page loading it to learn that this app is running.
SAME_ORIGIN = (("Cross-Origin-Resource-Policy", "same-origin"),)
# What json.loads raises on a body it will not read. RecursionError is a deeply
# nested one, on the Pythons whose parser recurses.
BAD_JSON = (ValueError, RecursionError)
ALLOW = {"/": "GET", page.STYLE_PATH: "GET", "/status": "GET", "/refresh": "POST", "/settings": "POST",
         "/accept": "POST"}


def _data_address(mime: str, *path: str) -> str | None:
    """A file as a data: address, so it needs no route of its own (INV-87, INV-96).

    None if the file is unreadable: a missing tab icon or typeface is no reason to
    refuse to show anyone their tickets.
    """
    try:
        with open(paths.resource(*path), "rb") as fh:
            return f"data:{mime};base64," + base64.b64encode(fh.read()).decode()
    except OSError:
        return None


APP_ICON = _data_address("image/svg+xml", "icons", "tray-running.svg")
APP_FONT = _data_address("font/woff2", "fonts", "AtkinsonHyperlegibleNext-latin-wght.woff2")


# --------------------------------------------------------------- settings I/O
#
# The paths and the reader live in supervise.py, which tray.py can import and
# this file can too; writing stays here because POST /settings is a server
# route. Rule 3: one reader, not two that will disagree. The port bounds come
# from there for the same reason - one pair of numbers, two different policies
# about a bad value (resolve_port() below exits; Supervisor falls back).

from supervise import (  # noqa: E402
    MAX_PORT,
    MIN_PORT,
    WARN_AT,
    WIFI_REFRESH,
    autostart_path,
    day_label,
    read_settings,
    settings_path,
    sms_is_quiet,
)

DESKTOP_ENTRY = """[Desktop Entry]
Type=Application
Name=Lotto Tracker
Comment=Tray control for the local lottery page
Exec={exec}
Terminal=false
Categories=Utility;
X-GNOME-Autostart-enabled=true
"""


# What a source checkout's autostart entry names, and an AppImage's never does.
SOURCE_ENTRY = "/tray.py"


def _exec_arg(path: str) -> str:
    """`path` as one quoted argument of a .desktop Exec value.

    Two rules apply, the inner one first: inside the quotes " ` $ and \\ each
    take a backslash, then the value is a string, whose own backslashes double.
    % starts a field code, so a real one doubles too.
    """
    quoted = re.sub(r'(["`$\\])', r"\\\1", path)
    return '"' + quoted.replace("\\", "\\\\").replace("%", "%%") + '"'


def autostart_exec() -> str:
    """The autostart entry's Exec value (LOTTO-0015 §4.4, INV-108).

    The AppImage names its own file, $APPIMAGE: sys.executable there points into
    a temporary mount that is gone at the next login. An unpacked frozen build
    names its program. A source checkout writes the bytes it always has.
    """
    if paths.FROZEN:
        return _exec_arg(os.environ.get("APPIMAGE") or sys.executable)
    return f"{_exec_arg(sys.executable)} {_exec_arg(HERE + SOURCE_ENTRY)}"


def refresh_autostart() -> None:
    """Point an existing autostart entry at the AppImage now running (INV-108).

    The file's name carries its version, so after an update the entry names the
    old one while the switch still reads on. Only the Exec line changes: a
    desktop keeps its own keys in this file. A source checkout's entry is left
    alone, so trying an AppImage does not take over what starts at login. Never
    raises: the page matters more than the entry.
    """
    if not paths.FROZEN:
        return
    with _settings_lock:
        try:
            with open(autostart_path(), encoding="utf-8") as fh:
                before = fh.read()
            after = "".join(
                f"Exec={autostart_exec()}\n"
                if line.startswith("Exec=") and SOURCE_ENTRY not in line else line
                for line in before.splitlines(keepends=True))
            if after != before:
                paths.write_atomic(autostart_path(), after)
        except FileNotFoundError:
            pass  # start-at-login is off
        except (OSError, ValueError) as exc:
            print(f"could not update the autostart entry: {type(exc).__name__}",
                  file=sys.stderr)


def _settings_snapshot() -> dict[str, Any]:
    """read_settings() under the same lock write_settings() holds.

    That function writes two files and re-reads them; a read taken outside the
    lock can catch the pair half-updated and report a switch the user did not
    set - the failure the read-back exists to prevent, arriving from the other
    side. build_model() and do_GET() both read settings while a POST may be in
    flight.
    """
    with _settings_lock:
        return read_settings()


def write_settings(changes: dict[str, Any]) -> dict[str, Any]:
    """Apply the validated booleans, then re-read from disk.

    Under one lock: the server is threaded, this writes two files and then reads
    them back, and two concurrent toggles without it can each return the other's
    result - a switch snapping to a value the user did not choose, which is the
    failure the read-back exists to prevent.
    """
    with _settings_lock:
        if "autostart" in changes:
            path = autostart_path()
            if changes["autostart"]:
                paths.write_atomic(
                    path,
                    DESKTOP_ENTRY.format(exec=autostart_exec()),
                )
            else:
                # Delete it. Rewriting X-GNOME-Autostart-enabled to false would
                # leave the file present, and "presence IS the state" is what
                # stops this switch drifting from what the desktop does.
                try:
                    os.remove(path)
                except FileNotFoundError:
                    pass
        # settings.json holds both, so each write carries the other's stored
        # value: writing one key alone would reset the other to its default.
        kept = {k: changes[k] for k in SETTINGS_FILE_KEYS if k in changes}
        if kept:
            stored = read_settings()
            paths.write_atomic(
                settings_path(),
                json.dumps({k: kept.get(k, stored[k]) for k in SETTINGS_FILE_KEYS}),
            )
        return read_settings()


def _settings_body_ok(obj: dict[str, Any]) -> bool:
    """POST /settings: each key optional, each of its own type, nothing else."""
    return all(
        k in SETTINGS_BODY_KEYS
        and (isinstance(v, str) and v in WIFI_REFRESH if k == "wifi_refresh"
             else isinstance(v, bool))
        for k, v in obj.items()
    )


# --------------------------------------------------------- accepted wins I/O
#
# LOTTO-0104. The user's choice not to chase a win the bank has not fully paid.
# The store holds win keys only (page.ACCEPT_KEY's six fields), never an amount.

_accepted_lock = threading.Lock()


def _is_key(obj: object) -> bool:
    """A dict of exactly the six key fields, each a plain value."""
    return (isinstance(obj, dict) and set(obj) == set(page.ACCEPT_KEY)
            and all(v is None or isinstance(v, (str, int)) for v in obj.values()))


def _key_of(win: Record) -> tuple[object, ...]:
    return tuple(win.get(f) for f in page.ACCEPT_KEY)


def _accept_body_ok(obj: dict[str, Any]) -> bool:
    """POST /accept: {"win": <key>, "accepted": bool}, and nothing else."""
    return (set(obj) == {"win", "accepted"} and isinstance(obj["accepted"], bool)
            and _is_key(obj["win"]))


def read_accepted() -> tuple[list[Record], bool]:
    """-> (entries, unreadable). An absent file is an empty store. Anything
    else that cannot be read, or has the wrong shape, is empty AND unreadable:
    a lost store flags its wins again, never hides one (LOTTO-0104 §6), and
    write_accepted() refuses to write over it."""
    try:
        with open(ACCEPTED, encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return [], False
    except (OSError, ValueError):
        return [], True
    if (not isinstance(data, dict) or set(data) != {"version", "accepted"}
            or data["version"] != 1 or not isinstance(data["accepted"], list)
            or not all(_is_key(e) for e in data["accepted"])):
        return [], True
    return data["accepted"], False


def _flag(wins: list[Record], entries: list[Record]) -> list[Record]:
    """A copy of each win, `accepted: True` where its key is stored. The
    model's own wins are never changed: do_GET's view is a shallow copy."""
    keys = {_key_of(e) for e in entries}
    return [dict(w, accepted=True) if _key_of(w) in keys else dict(w) for w in wins]


def accepted_view(wins: list[Record]) -> tuple[list[Record], bool]:
    """-> (wins flagged from the store, unreadable). Read at every GET /, so an
    acceptance shows at the next page load with no rebuild."""
    entries, unreadable = read_accepted()
    return _flag(wins, entries), unreadable


def accept_target(wins: list[Record], key: Record) -> Record | None:
    """The win under Not yet paid, with the store applied, whose key is `key`;
    else None. page.waiting_wins() decides that list, so the route and the page
    cannot disagree about what may be accepted (INV-118)."""
    want = _key_of(key)
    return next((w for w in page.waiting_wins(wins) if _key_of(w) == want), None)


def current_wins(wins: list[Record], today: datetime.date) -> list[Record]:
    """Each win with `expired` and `expires_in_days` judged at `today` (INV-135).

    build_model() stamps both when it runs, and a model lives until the next
    build: a page served days later offered a win whose claim date had passed,
    and POST /accept took it. So GET / and POST /accept judge them again, by
    check.claim_deadline()'s rule: a win is claimable through `expires` and
    expired from the day after. A copy per win, as accepted_view() makes, since
    the model is shared between request threads. A win with no readable
    `expires` is left as it was built.
    """
    out = []
    for w in wins:
        try:
            expires = datetime.date.fromisoformat(w["expires"])
        except (KeyError, TypeError, ValueError):
            out.append(w)
            continue
        out.append(dict(w, expired=today > expires, expires_in_days=(expires - today).days))
    return out


def declared_length(raw: str | None) -> int | None:
    """The byte count a Content-Length value declares, or None.

    Plain ASCII digits only. int() also takes "+5", " 5" and "1_0", none of
    which is a length HTTP allows (LOTTO-0014 §4.1). A number too long to be
    under the cap is answered as just over it: int() refuses thousands of digits.
    """
    if raw is None or not (raw.isascii() and raw.isdigit()):
        return None
    digits = raw.lstrip("0") or "0"
    return int(digits) if len(digits) <= len(str(MAX_BODY)) else MAX_BODY + 1


def write_accepted(key: Record, accepted: bool,
                   wins: list[Record]) -> tuple[int, int | None]:
    """-> (status, entries now stored). 409 and 500 write nothing.

    Under one lock across the read, the change and the write, for the reason
    write_settings() holds one. The entry written is the matched model win's
    own fields, and Undo removes the store's own entry, so no request-derived
    string is ever written (LOTTO-0014 INV-14).

    A store that exists but cannot be read is 500, never rewritten
    (LOTTO-0111): it reads as empty, so a write would replace every earlier
    acceptance with this one, and a moment's read failure or a newer version's
    file would lose them all.
    """
    with _accepted_lock:
        entries, unreadable = read_accepted()
        if unreadable:
            return 500, None
        if accepted:
            target = accept_target(_flag(wins, entries), key)
            if target is None:
                return 409, None
            entries = entries + [{f: target.get(f) for f in page.ACCEPT_KEY}]
        else:
            kept = [e for e in entries if _key_of(e) != _key_of(key)]
            if len(kept) == len(entries):
                return 409, None
            entries = kept
        paths.write_atomic(ACCEPTED, json.dumps({"version": 1, "accepted": entries}, indent=1) + "\n")
        return 200, len(entries)


# ----------------------------------------------------------------- the model


def entry_reason(ticket: Ticket, rows: list[Record], hole: bool = False) -> str | None:
    """Why an entry cannot be scored, or None (LOTTO-0002 s4.5, INV-68).

    `rows` is history.all_draws(ticket.game, plus_flag) and `hole` is
    history.crosses_hole() of the same, passed in so a case can call this with
    no dump and no archive. The same split
    check.uncheckable_report() makes, in the same order: the boards FIRST,
    oversized, missing or short, because such a ticket is unscorable in every pool
    whatever its draws - checking the pool first would blame a pool for what
    the board caused. The labels are line letters, never numbers, so the reason carries
    no ticket data.

    The reverse of history.scorable(): a branch added to one must be added to
    the other in the same change, or an unscorable entry shows no reason.
    """
    if getattr(ticket, "oversized", None):
        labels = ", ".join(ticket.oversized)
        board = "board" if len(ticket.oversized) == 1 else "boards"
        return f"{board} {labels}: more numbers than one line of this game holds"
    if not ticket.boards:
        return "no board line in the ticket's message could be read"
    if getattr(ticket, "short_boards", None):
        labels = ", ".join(ticket.short_boards)
        board = "board" if len(ticket.short_boards) == 1 else "boards"
        return f"{board} {labels}: fewer numbers than one line of this game holds"
    if not rows:
        return "no results source carries this pool"
    if ticket.start.strftime("%Y-%m-%d") < rows[0]["date"]:
        # Written as the page writes every other date, not as stored.
        earliest = page.long_date(rows[0]["date"])
        return f"predates all draw data for this pool (earliest {earliest})"
    if hole:
        return "the result of a draw it covers could not be read"
    return None


def tier_increments(game: str, era: str) -> dict[int, int]:
    """The INCREMENT column of TIER_PRICES, keyed by plus_flag.

    A different column from the cumulative total entered_pools() matches on;
    conflating them prices a R10.00 Lotto ticket at R22.50.
    """
    import tickets

    return {pf: inc for pf, _cum, inc in tickets.TIER_PRICES[(game, era)]}


MONTH_NAMES = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def period_buckets(
    all_tickets: list[Ticket],
    wins: list[Record],
    entry_draws: Callable[[Ticket, int], list[str] | None],
    increments: Callable[[str, str], dict[int, int]],
) -> Record:
    """The per-period rows and the no-result residue (LOTTO-0036 §4.5).

    _entries_and_spend() totals the same spend for the whole history; the two
    must price an entry alike.

    Pure: no I/O, no globals, no clock. `entry_draws(ticket, plus_flag)` gives
    the ISO dates of the draws that entry covers, or None when nothing can
    score it; `increments(game, era)` gives that era's {plus_flag: per-board,
    per-draw cents}. Both are injected so tools/verify_periods.py can drive the
    rules over synthetic tickets with no results file (INV-57..INV-60) --
    tools/verify_page.py cannot: no case there calls build_model() for an
    assertion about money, since its model is the hand-authored fixture_model().

    Money belongs to the period of the DRAW, never of the purchase (§3.1),
    over INV-16's population: the scorable entries of RESOLVED tickets, BOTH
    conditions. check.py::check() gates on scorable() alone, so the resolved
    filter has to be applied to the win side here or an unresolved ticket's
    winnings land in a bucket whose cost was excluded (INV-59).

    The key set comes from the SPEND side; the win side only adds into keys
    that already exist. A win whose period carries no spend is dropped rather
    than conjuring a bucket, which would be an R0.00 spend against a real win
    (INV-60).
    """
    import tickets as tickets_mod

    months: dict[str, list[int]] = {}
    years: dict[str, list[int]] = {}
    no_result = 0
    resolved = [t for t in all_tickets if t.resolved]
    for t in resolved:
        inc = increments(t.game, tickets_mod.era(t.bought))
        for plus_flag, _pool_id in t.pools:
            dates = entry_draws(t, plus_flag)
            if dates is None:
                continue  # not scorable: not spend, and NOT residue either
            # Derived upward from the per-draw primitive, never by dividing the
            # entry cost -- LOTTO-0036 4.1. No remainder exists either way.
            per_draw = inc[plus_flag] * len(t.boards)
            no_result += per_draw * (t.ndraws - len(dates))
            for iso in dates:
                months.setdefault(iso[:7], [0, 0])[0] += per_draw
                years.setdefault(iso[:4], [0, 0])[0] += per_draw

    resolved_refs = {t.ref for t in resolved}
    for w in wins:
        if w["ref"] not in resolved_refs:
            continue  # INV-59, the win side of the same population
        cents = round(w["amount"] * 100)
        if w["date"][:7] in months:
            months[w["date"][:7]][1] += cents
        if w["date"][:4] in years:
            years[w["date"][:4]][1] += cents

    def row(key: str, kind: str, label: str, pair: list[int]) -> Record:
        # Always integers, never None: a bucket exists only where a draw was
        # scored, so R0.00 here always means "checked, won nothing" (4.5).
        return {"key": key, "kind": kind, "label": label,
                "spend_cents": pair[0], "won_cents": pair[1]}

    buckets = [row(k, "year", k, years[k]) for k in sorted(years, reverse=True)]
    buckets += [
        row(k, "month", f"{MONTH_NAMES[int(k[5:7]) - 1]} {k[:4]}", months[k])
        for k in sorted(months, reverse=True)
    ]
    return {"buckets": buckets, "no_result_cents": no_result}


def mark_current(periods: Record, today: datetime.date) -> Record:
    """Label the current year and month "so far" (LOTTO-0036 §4.6, INV-71).

    Pure, like period_buckets(): `today` is the caller's (clock.today() in
    build_model(), INV-64) and the argument is not modified. Only the two
    buckets keyed by today change, and only their label - a part-year beside a
    whole one must never read as whole (LOTTO-0051).

    When no month bucket carries today's key, the month is added as
    `current_month` and NOT as a bucket: nothing in it has been scored, so a
    bucket would be an R0.00 meaning "unknown", which INV-60 forbids. The
    page renders it as an option and a row with no money in it.
    """
    year, month = str(today.year), today.strftime("%Y-%m")
    out = dict(periods)
    out.pop("current_month", None)
    out["buckets"] = [
        dict(b, label=b["label"] + " so far") if b["key"] in (year, month)
        else dict(b)
        for b in periods["buckets"]
    ]
    if not any(b["kind"] == "month" and b["key"] == month for b in periods["buckets"]):
        out["current_month"] = {
            "key": month,
            "label": f"{MONTH_NAMES[today.month - 1]} {year} so far",
        }
    return out


def _entries_and_spend(
    all_tickets: list[Ticket], wins: list[Record],
) -> tuple[list[Record], dict[tuple[int, int], list[str] | None], dict[str, int]]:
    """-> (entries, drawn, spend): build_model()'s per-entry rows, each entry's
    covered draw dates (None when not scorable), and the spend totals.

    period_buckets() sums the same spend per period; both derive it from
    tier_increments(), and a change to one belongs in the other.
    """
    import history
    import tickets

    entries, spend_life, spend_cmp, unresolved_cents, unresolved_n = [], 0, 0, 0, 0
    # Each entry's covered draw dates, or None when it is not scorable: worked
    # out once here and read again by build_model()'s period_buckets() call.
    drawn: dict[tuple[int, int], list[str] | None] = {}
    won_by_entry: dict[tuple[str, int, int], int] = {}
    for w in wins:
        won_by_entry.setdefault(
            (w["ref"], w["plus_flag"], w["pool_id"]), 0
        )
        won_by_entry[(w["ref"], w["plus_flag"], w["pool_id"])] += round(
            w["amount"] * 100
        )

    for t in all_tickets:
        inc = tier_increments(t.game, tickets.era(t.bought))
        if not t.resolved:
            unresolved_n += 1
            unresolved_cents += round(t.cost * 100)
        for plus_flag, pool_id in t.pools:
            if t.resolved:
                cost_cents = inc[plus_flag] * len(t.boards) * t.ndraws
            else:
                # An UNRESOLVED ticket has exactly one pool - the fallback to
                # its printed name - and its price matched no row in the era's
                # table, so there is no increment to look up. inc[plus_flag]
                # raised KeyError for a post-handover Daily Lotto Plus, because
                # ('daily', 'sizekhaya') carries no plus_flag 1 row: the whole
                # build died and State.fail() rendered `{"what": "1"}`, blaming
                # the operator's API for a gap in a hardcoded table. What IS
                # known is the price the bank charged, and with one pool it all
                # belongs to this entry. INV-7: reported, never guessed at.
                cost_cents = round(t.cost * 100)
            spend_life += cost_cents
            ok = history.scorable(t, plus_flag)
            if ok and t.resolved:
                spend_cmp += cost_cents
            reason = entry_reason(t, history.all_draws(t.game, plus_flag),
                                  history.crosses_hole(t, plus_flag))
            dates: list[str] | None = None
            covered: int | None = None
            remaining: int | None = None
            if ok:
                dates = [d["date"] for d in history.covered(t, plus_flag)]
                covered = len(dates)
                remaining = t.ndraws - covered
            drawn[(id(t), plus_flag)] = dates
            entries.append(
                {
                    "ref": t.ref,
                    "bought": t.bought.strftime("%Y-%m-%d"),
                    "game": t.game,
                    "plus_flag": plus_flag,
                    "pool_id": pool_id,
                    "cost_cents": cost_cents,
                    "scorable": ok,
                    "reason": reason,
                    # None, never 0: "0 draws checked" on an unscorable entry
                    # is the cardinal failure one column left.
                    "won_cents": won_by_entry.get((t.ref, plus_flag, pool_id), 0)
                    if ok
                    else None,
                    "draws_covered": covered,
                    "draws_remaining": remaining,
                    # The numbers the user actually chose (LOTTO-0035). Every
                    # entry of one ticket carries the same boards - they are a
                    # property of the ticket, not of the pool - which is why
                    # this repeats across an entry's siblings rather than
                    # being looked up separately per pool.
                    "boards": [
                        {"line": b[0], "numbers": list(b[1]), "special": b[2]}
                        for b in t.boards
                    ],
                }
            )

    spend = {
        "compared_cents": spend_cmp,
        "lifetime_cents": spend_life,
        "unresolved_cents": unresolved_cents,
        "unresolved_tickets": unresolved_n,
    }
    return entries, drawn, spend


class ArchiveUnreadable(Exception):
    """The file of older results is there and cannot be read. str() is its path."""


def _load_archive() -> None:
    """Read the archive before anything asks the network, so a damaged file on
    this machine is not taken for a bad answer from the results site (INV-139).
    history.py keeps what this read, so it is read once."""
    import history

    try:
        pools = history.archive_pools()
    except (OSError, ValueError) as exc:
        raise ArchiveUnreadable(history.ARCHIVE) from exc
    if not isinstance(pools, dict):
        raise ArchiveUnreadable(history.ARCHIVE)


@results.kept_tables()
def build_model() -> Record:
    """Everything the page renders, computed here so page.py stays pure.

    Returns the DATA half of the model. built/stale/error belong to State and
    are overlaid at render time: State.fail() leaves the model untouched by
    design, so a `stale` key living inside it could never become true.
    """
    import check
    import tickets

    if not os.path.exists(DUMP):
        # data_dir so the notice can say where the file belongs (INV-110).
        return {"no_dump": True, "data_dir": paths.DATA,
                "settings": _settings_snapshot()}

    recs = tickets.records(DUMP)  # the dump read once per build (LOTTO-0133)
    all_tickets = tickets.load(DUMP, recs)
    if not all_tickets:
        # A dump with no ticket in it would build R0.00 totals and an empty
        # wins list, which read as "you won nothing" (LOTTO-0002 s6).
        return {"no_tickets": True, "data_dir": paths.DATA,
                "settings": _settings_snapshot()}
    _load_archive()

    # LOTTO-0002 s4.1: `ref` joins tickets[] <-> entries[] <-> wins[]. A ticket
    # whose SMS carried no `Ref:` falls back to "?", and two of those collapse
    # onto one key - won_by_entry here, resolved_refs below and period_buckets'
    # own join would each merge two tickets and render the merge as fact. The
    # spec says report it rather than render it, and nothing did.
    anonymous = [t for t in all_tickets if t.ref == "?"]
    if len(anonymous) > 1:
        raise RuntimeError(
            f"{len(anonymous)} tickets carry no Ref:, so they share the '?' "
            f"sentinel and every join keyed on ref would merge them into one. "
            f"Refusing to render the merge (LOTTO-0002 s4.1)."
        )
    wins = check.check(all_tickets)
    bank_paid = tickets.load_payouts(DUMP, recs)
    _lines, counts = check.uncheckable_report(all_tickets)
    today = clock.today()

    entries, drawn, spend = _entries_and_spend(all_tickets, wins)

    won_life = sum(round(w["amount"] * 100) for w in wins)
    resolved_refs = {t.ref for t in all_tickets if t.resolved}
    won_cmp = sum(
        round(w["amount"] * 100) for w in wins if w["ref"] in resolved_refs
    )

    # LOTTO-0011: the model's wins are payment_status()'s, which adds the
    # reference's payment state. The records come from the TRUSTED payouts
    # alone, so a forged "winnings paid" text cannot clear a real deadline
    # (LOTTO-0001 INV-77). No reference join of our own here (LOTTO-0002 s4.1).
    # The same records feed the Bank's record tab, so it and the wins' payment
    # states cannot disagree about which payouts count (LOTTO-0032).
    records = check.reconcile(all_tickets, wins, check.trusted_payouts(bank_paid))
    status = check.payment_status(wins, records)
    out_wins = []
    for w in status:
        d = dict(w)
        d["amount_cents"] = round(d.pop("amount") * 100)  # drop the rands key
        expires = datetime.date.fromisoformat(d["expires"])
        d["expires_in_days"] = (expires - today).days
        out_wins.append(d)

    return {
        "wins": out_wins,
        "bank": bank_view(records),
        "entries": entries,
        "tickets": [
            {
                "ref": t.ref,
                "game": t.game,
                "cost_cents": round(t.cost * 100),
                "boards": len(t.boards),
                "ndraws": t.ndraws,
                "resolved": t.resolved,
                "bought": t.bought.strftime("%Y-%m-%d"),
                # The first draw it can enter, which is what the calendar counts
                # from. Not `bought`: running_view() must agree with the tray.
                "start": t.start.strftime("%Y-%m-%d"),
            }
            for t in all_tickets
        ],
        "uncheckable": {
            "entries": counts["entries"],
            "uncheckable": counts["uncheckable"],
            "odd_board": counts["odd_board"],
            "no_board": counts["no_board"],
            "short_board": counts["short_board"],
            "too_old": counts["too_old"],
            "no_pool": counts["no_pool"],
            "unread_draw": counts["unread_draw"],
            "wholly": len(counts["wholly"]),
            "partly": len(counts["partly"]),
        },
        # LOTTO-0036. The scorable gate is the entries loop's `ok` rather
        # than inferred from an empty date list: covered() returns [] both for
        # an unscorable entry and for a scorable one whose draws have not
        # happened, and those two must not be conflated (INV-60 vs the residue).
        "periods": mark_current(
            period_buckets(
                all_tickets,
                wins,
                lambda t, pf: drawn[(id(t), pf)],
                tier_increments,
            ),
            today,
        ),
        "spend": spend,
        "won": {
            "compared_cents": won_cmp,
            "lifetime_cents": won_life,
        },
        # LOTTO-0062 s4.4: records from a sender the bank is not known to use.
        # Still counted everywhere above; listed so a forgery is visible.
        "unknown_senders": check.unknown_senders(all_tickets, bank_paid),
        # LOTTO-0105 (c): divisions whose wins check() cannot see (INV-31,
        # INV-121). Empty is the normal answer, and renders nothing.
        "division_gaps": check.division_gaps(all_tickets),
        # LOTTO-0001 INV-155: purchases the parser refused, which are in no list
        # above. running_view() says them with the tickets it cannot place.
        "unread_purchases": tickets.unread_purchases(recs),
        # LOTTO-0083. The date, not a verdict: sms_quiet_view() judges it each
        # time the page is shown, because a quiet phone triggers no rebuild.
        "newest_sms": _iso(tickets.newest_record_date(today, DUMP, recs)),
        # LOTTO-0015 INV-111: older tickets are "not checkable" until the tray's
        # "Fetch older results" has written the archive, and the page says so.
        "no_archive": not os.path.exists(paths.ARCHIVE),
        "settings": _settings_snapshot(),
    }


# How long after its last draw a game still says "buy again". After that the user
# has probably stopped playing it, and a standing nudge would be noise.
RAN_OUT_DAYS = 30


def _iso(day: datetime.date | None) -> str | None:
    return day.isoformat() if day else None


def bank_view(records: list[Record]) -> Record | None:
    """The Bank's record tab's data (LOTTO-0032), or None when there is none.

    `records` is check.reconcile()'s output. An empty list means no payout from
    a known sender parsed (INV-47), and that must reach the page as None - "nothing was
    compared" - never as an agreement on zero tickets.

    Agreements are counted, not listed (the user's call, 2026-11-11). Every
    other record is listed with both figures untouched: the bank's never
    replaces the app's (INV-43). The words come from check.py, so the terminal
    and the page describe a category the same way.
    """
    if not records:
        return None
    import check  # lazily, as build_model() does

    differ = [
        dict(
            r,
            first_win=str(r["first_win"])[:10] if r["first_win"] else None,
            meaning=check.CATEGORY_NOTE.get(r["category"], r["category"]),
            why=check.REASON_NOTE.get(r["reason"], r["reason"]) if r["reason"] else None,
        )
        for r in records
        if r["category"] != "agree"
    ]
    return {"agree": len(records) - len(differ), "differ": differ}


def sms_quiet_view(model: Record, today: datetime.date) -> Record | None:
    """What the page says about the phone going quiet, or None (LOTTO-0034 INV-84).

    Pure, like mark_current(). A model with no `newest_sms` key says nothing:
    those are the states with their own notice and no ticket data. A key holding
    None is a dump with no record in it, which is quiet with no date to name.
    """
    if "newest_sms" not in model:
        return None
    newest = model["newest_sms"]
    day = datetime.date.fromisoformat(newest) if newest else None
    if not sms_is_quiet(day, today):
        return None
    return {"newest": newest, "days": (today - day).days if day else None}


# What the calendar raises for a ticket it cannot place: an unknown game, a
# damaged field, or draws running past the last date Python has.
CANNOT_PLACE = (KeyError, TypeError, ValueError, OverflowError)


def running_view(model: Record, today: datetime.date) -> Record | None:
    """What the Overview says about buying again, or None (LOTTO-0002 INV-93).

    Pure, and judged each time the page is shown, like sms_quiet_view(): a ticket
    runs down with the calendar and no rebuild happens to mark that. It reads
    expiry.py, as the tray's warning does, so the two cannot name different dates
    (ADR-0008). It is not `draws_remaining`, which counts results fetched so far.

    A ticket whose game or draw count the calendar cannot place is counted, never
    dropped: leaving it out would read as "nothing is running" (INV-56). So is a
    purchase message the parser refused (LOTTO-0001 INV-155).
    """
    if "tickets" not in model:
        return None
    rows: list[tuple[datetime.date, str, int, int]] = []
    # A model saved by an earlier version has no such key.
    unknown = model.get("unread_purchases", 0)
    latest: dict[str, datetime.date] = {}
    for t in model["tickets"]:
        try:
            start = datetime.date.fromisoformat(t["start"])
            final = expiry.final_draw_date(t["game"], start, t["ndraws"])
            left = expiry.draws_left(t["game"], start, t["ndraws"], today)
        except CANNOT_PLACE:
            unknown += 1
            continue
        held = latest.get(t["game"])
        latest[t["game"]] = final if held is None else max(final, held)
        if left > 0:
            rows.append((final, t["game"], left, t["ndraws"]))
    running = []
    for final, game, left, ndraws in sorted(rows, key=lambda r: (r[0], r[1])):
        followed = latest[game] > final
        running.append({
            "game": game,
            "name": expiry.DISPLAY_NAME[game],
            "left": left,
            "ndraws": ndraws,
            "final": day_label(final),
            "final_in_days": (final - today).days,
            "followed": followed,
            "buy_soon": left <= WARN_AT and not followed,
        })
    ran_out = [
        {"game": game, "name": expiry.DISPLAY_NAME[game], "final": day_label(final)}
        for game, final in sorted(latest.items(), key=lambda kv: kv[1], reverse=True)
        if 0 < (today - final).days <= RAN_OUT_DAYS
    ]
    return {"running": running, "ran_out": ran_out, "unknown": unknown}


# ------------------------------------------------------------------- state


def _win_key(w: Record) -> tuple[object, ...]:
    """What makes two win records the same line (LOTTO-0019 §4.3).

    `line` is a board LABEL - tickets.py builds boards as (label, numbers,
    special) - so this key holds no drawn numbers.
    """
    return (w["ref"], w["plus_flag"], w["pool_id"], w["line"], w["date"])


def _compare(previous: Record | None, current: Record) -> dict[str, int] | None:
    """-> {"new_wins": int, "new_cents": int}, or None when there is nothing to
    compare against.

    The None is the contract, not a convenience: reporting a first build's every
    win as `new` would tell a user who just opened the app that they had won
    every prize the dump has ever held. The property is the predecessor's
    EXISTENCE, never its emptiness - a no_dump predecessor genuinely held no
    wins, so "everything is new" is true of it (INV-29).
    """
    if previous is None:
        return None
    was = {_win_key(w) for w in previous.get("wins", ())}
    fresh = [w for w in current.get("wins", ()) if _win_key(w) not in was]
    return {
        "new_wins": len(fresh),
        "new_cents": sum(w["amount_cents"] for w in fresh),
    }


# The kept file's shape number. Raise it when a model an older version kept would
# read wrongly on today's page; one the page cannot draw is dropped anyway.
KEPT_VERSION = 1


def read_kept_model(path: str) -> tuple[Record, str] | None:
    """-> (model, built) from an earlier run, or None when there is none usable
    (LOTTO-0002 INV-137). A damaged file reads as none: the build replaces it."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    if (not isinstance(data, dict) or data.get("version") != KEPT_VERSION
            or not isinstance(data.get("model"), dict)
            or not isinstance(data.get("built"), str)):
        return None
    return data["model"], data["built"]


def keep_model(path: str, model: Record, built: str) -> None:
    """Write the model for the next run, or remove the file for one with no
    ticket in it: figures from a dump that is gone must not come back.

    Never raises: a build that worked is not failed by a full disk.
    """
    try:
        if "entries" not in model:
            if os.path.exists(path):
                os.remove(path)
            return
        # Not the settings: do_GET reads them fresh, so a kept copy is waste.
        kept = {k: v for k, v in model.items() if k != "settings"}
        paths.write_atomic(path, json.dumps(
            {"version": KEPT_VERSION, "built": built, "model": kept}))
    except (OSError, TypeError, ValueError) as exc:
        print(f"could not keep the results: {type(exc).__name__}", file=sys.stderr)


def failure_cause(exc: BaseException) -> str:
    """What stopped a build, for page.py to say in words (INV-139)."""
    if isinstance(exc, ArchiveUnreadable):
        return "archive"
    if isinstance(exc, urllib.error.HTTPError):
        return "refused"
    if isinstance(exc, json.JSONDecodeError):
        return "unreadable"
    return "unreachable" if isinstance(exc, results.TRANSPORT) else "other"


class State:
    """The one mutable thing in the server. All access under one lock."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._idle = threading.Condition(self._lock)
        self.model: Record | None = None
        self.building = False
        self.built: str | None = None
        self.stale = False
        self.error: Record | None = None
        # What the last COMPLETED build found that its predecessor did not, or
        # None when there was nothing to compare against (LOTTO-0019 INV-29).
        self.found: dict[str, int] | None = None
        # True while `model` is an earlier run's, read from disk (INV-137).
        self.restored = False
        self._keep_at: str | None = None

    def restore(self, path: str) -> None:
        """Show the last run's model until a build lands, and keep each good
        one at `path` from now on. Not done by make_server(), so a test's
        server never touches the real file."""
        kept = read_kept_model(path)
        with self._lock:
            self._keep_at = path
            if kept and self.model is None:
                self.model, self.built = kept
                self.restored = True

    def drop_restored(self) -> None:
        """Forget a restored model the page cannot draw. Does nothing once a
        build, or another request, has already replaced or dropped it."""
        with self._lock:
            if self.restored:
                self.model = self.built = None
                self.restored = False

    def get(self) -> tuple[Any, ...]:
        with self._lock:
            return (
                self.model,
                self.building,
                self.built,
                self.stale,
                self.error,
                self.found,
                self.restored,
            )

    def begin(self) -> bool:
        """True if this caller owns the build. Sets `building` before returning,
        which is what makes wait_idle() race-free."""
        with self._lock:
            if self.building:
                return False
            self.building = True
            return True

    def finish(self, model: Record) -> None:
        built = clock.now().isoformat(timespec="seconds")
        if self._keep_at:
            # Outside the lock, which every request takes: this waits on the disk.
            keep_model(self._keep_at, model, built)
        with self._lock:
            # BEFORE rebinding self.model - the diff is against the outgoing one.
            # A restored model is no baseline (LOTTO-0019 §3).
            self.found = _compare(None if self.restored else self.model, model)
            self.model = model
            self.restored = False
            self.built = built
            self.stale = False
            self.error = None
            self.building = False
            self._idle.notify_all()

    def fail(self, exc: BaseException, pools: Iterable[object] = ()) -> None:
        with self._lock:
            # model UNTOUCHED - that is what INV-18 rests on.
            self.stale = True
            self.error = {"what": str(exc), "pools": list(pools),
                          "cause": failure_cause(exc)}
            # A build that raised completed no comparison. Leaving an earlier
            # refresh's summary here would outlive the build it describes.
            self.found = None
            self.building = False
            self._idle.notify_all()

    def wait_idle(self, timeout: float | None) -> bool:
        with self._lock:
            if not self.building:
                return True
            return self._idle.wait_for(lambda: not self.building, timeout)


def _clear_memos() -> None:
    """Forget every per-build memo of results, archive and payout pages."""
    import backfill
    import check
    import history

    history._cache.clear()
    history._holes.clear()
    history._feed.clear()
    history._archive.clear()
    history._date_index.clear()
    results._divisions_cache.clear()
    backfill._pages.clear()
    check._paying.clear()
    # Both read _paying, so a stale answer would outlive the set it compared.
    check._retired.clear()
    check._drifted.clear()


def refresh(state: State, build_model_fn: Callable[[], Record]) -> bool:
    """Rebuild on a worker thread. Clears the memos FIRST, and again after.

    Clearing before is the contract: a second build in the same process makes
    zero requests and returns an identical result, so a refresh that skipped
    this would redraw the same numbers and report success. Worse, clearing some
    but not all would price new draws from the previous run's division tables.
    Clearing after frees them: the finished model holds everything the page
    reads, so the memos would only sit in memory until the next build.
    """
    if not state.begin():
        return False

    # SYNCHRONOUSLY, before the thread starts (LOTTO-0019 §4.2, INV-28).
    # begin() has already set `building`, and this function returns before
    # work() runs - so a reset inside work() would leave a window where
    # /status reports building:true beside the PREVIOUS build's total.
    # The memo clears stay on the worker thread: they satisfy
    # LOTTO-0002 §4.2's "cleared before the build" either way.
    results.requests_made = 0

    def work() -> None:
        try:
            _clear_memos()
            # Cleared again BEFORE finish() or fail(): either one lets the next
            # refresh begin, and a clear landing inside that build would drop
            # its memos half way through.
            try:
                model = build_model_fn()
            finally:
                _clear_memos()
            state.finish(model)
        except BaseException as exc:  # noqa: BLE001 - any failure keeps the model
            # BaseException, not Exception: SystemExit, KeyboardInterrupt and
            # MemoryError are none of them, and one escaping here leaves
            # begin()'s `building` flag set for the life of the process, with
            # /status reporting a build that ended long ago. The same class of
            # escape took the SMS watcher down at login (LOTTO-0050).
            state.fail(exc)

    try:
        threading.Thread(target=work, daemon=True).start()
    except Exception as exc:  # noqa: BLE001 - "can't start new thread", at the limit
        # work() will never run to clear `building`, so the failure is said here.
        state.fail(exc)
    return True


# -------------------------------------------------------------------- server


_settings_lock = threading.Lock()


def make_server(build_model_fn: Callable[[], Record], token: str, port: int, *,
                token_on_every_route: bool = False,
                battery_saver: Callable[[], bool] = lambda: False,
                run_id: str | None = None,
                ) -> tuple[ThreadingHTTPServer, State]:
    """Build the server. The seam is the BUILDER, not the model: handing this a
    finished model would leave POST /refresh nothing to invoke.

    `token_on_every_route` is the phone's boundary (LOTTO-0106 §4.4, INV-122):
    there every installed app is a separate party that can reach 127.0.0.1, so
    the GETs need the token too, in the header or the `lotto_token` cookie the
    app's own page view sets. Only android_entry.start_server() passes True;
    the desktop default leaves GET open (INV-123). A POST still needs the
    header: the cookie alone never satisfies one.

    `battery_saver` answers whether the phone's Battery Saver is on (INV-139).
    It is asked only for a page showing a failed connection.

    `run_id` is what GET /status answers as `run`, so the supervisor that
    started this server can tell it from another on the port (LOTTO-0013
    INV-168). Not a secret, and never the token. None leaves the key out."""
    state = State()
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    allowed_origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    style = page.stylesheet(APP_FONT).encode()
    style_query = "v=" + hashlib.sha256(style).hexdigest()[:16]

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        # On the HANDLER, not on the server. BaseServer.timeout is read only
        # by handle_request(), and serve_forever() ignores it outright - so
        # the `server.timeout = 30` that used to carry this comment protected
        # nothing, and the hang it names (a client declaring 4000 bytes and
        # sending one) was live. StreamRequestHandler.setup() applies this one
        # to the socket, which is what LOTTO-0014 §4.1 asks for.
        timeout = 30
        # The default is "BaseHTTP/0.6 Python/3.13.14" - a version fingerprint
        # of both the server and the interpreter, which a security boundary
        # should not volunteer.
        server_version = "lotto"
        sys_version = ""

        def log_message(self, format: str, *args: object) -> None:
            """Silenced. log_request passes self.requestline - a request-derived
            string - to stderr, which under the tray is inherited and under a
            unit lands in the journal."""

        # -- helpers ---------------------------------------------------------

        def _send(self, code: int, body: bytes = b"", ctype: str | None = None,
                  headers: tuple[tuple[str, str], ...] = SECURITY_HEADERS) -> None:
            # Close the connection whenever this response did NOT consume the
            # request body. Under HTTP/1.1 keep-alive the unread bytes are
            # parsed as the NEXT request line and headers on the same socket,
            # so a rebound origin could POST a body spelling out a request
            # with a Host we allowlist, draw a 421 on the outer request, and
            # have the smuggled one served in full - token and ticket rows -
            # as the next response on a connection it can read. That defeats
            # the Host allowlist, which is the whole of §2. Every early exit
            # answers without reading (421, 404, 405, 403, 413, 400) and so
            # does the accepted POST /refresh, which has no body to consume.
            if self._unread_body():
                self.close_connection = True
            if code >= 400:
                self.close_connection = True
            # NOT a `Connection: close` header, deliberately. Announcing the
            # close would be better HTTP - a client reusing the socket sees a
            # reset rather than an ordinary end - but §4.1 says "No response
            # carries any header outside its row", and INV-14's case asserts
            # the header-name set is EXACTLY the set for that response shape,
            # which is what catches a reflected header. Adding one reddened
            # that case, and re-fixturing a security assertion to fit a
            # cosmetic improvement is the wrong trade. Closing the socket is
            # what stops the desync; the announcement is not needed for it.
            # Whether §4.1's rule is meant to reach framing headers is a
            # question for the contract, not something to decide here.
            self.send_response(code)
            if ctype:
                self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            for k, v in headers:
                self.send_header(k, v)
            self.end_headers()
            if body and self.command != "HEAD":
                self.wfile.write(body)

        def _lengths(self) -> list[str]:
            """Every Content-Length the request carries: get() returns only the
            first, and a second can declare the body the first denies."""
            return self.headers.get_all("Content-Length") or []

        def _unread_body(self) -> bool:
            """True when the request declared a body this response did not
            read: any Content-Length above 0, or any Transfer-Encoding. A chunked
            body declares no length, so before LOTTO-0124 a chunked POST
            /refresh kept the socket open with its body unread."""
            declared = any(n not in ("", "0") for n in self._lengths())
            chunked = self.headers.get("Transfer-Encoding") is not None
            return (declared or chunked) and not self._body_read

        def send_error(self, code: int, message: str | None = None,
                       explain: str | None = None) -> None:
            """The stdlib's own refusals in §4.1's error shape: bodiless, closed,
            with SECURITY_HEADERS (INV-12, INV-21).

            BaseHTTPRequestHandler calls this before any route runs - 400 on a
            malformed request line, 414, 431, 501 for a method with no do_
            method, 505 - and its own version sends none of the three headers.
            `message` and `explain` are dropped: the stdlib builds them from
            the request, and nothing request-derived goes in a response
            (INV-14). Routes answer through _send(), never this.
            """
            self.close_connection = True
            self.send_response(code)
            self.send_header("Content-Length", "0")
            for k, v in SECURITY_HEADERS:
                self.send_header(k, v)
            self.end_headers()

        def _host_ok(self) -> bool:
            return (self.headers.get("Host") or "").lower() in allowed_hosts

        def _origin_ok(self) -> bool:
            origin = self.headers.get("Origin")
            # Absent is allowed: a top-level navigation carries none, and the
            # tray's own urllib POST sends none. The token covers that case.
            return origin is None or origin in allowed_origins

        def _token_ok(self) -> bool:
            return self._matches(self.headers.get("X-Lotto-Token") or "")

        def _cookie_token(self) -> str:
            for part in (self.headers.get("Cookie") or "").split(";"):
                name, _eq, value = part.strip().partition("=")
                if name == "lotto_token":
                    return value
            return ""

        def _get_token_ok(self) -> bool:
            """The phone's GET check: the header OR the cookie (INV-122)."""
            return self._token_ok() or self._matches(self._cookie_token())

        def _matches(self, got: str) -> bool:
            # compare_digest refuses a str carrying any code point above
            # U+007F, and http.client decodes headers as iso-8859-1 - so the
            # bytes 0x80-0xFF, which Fetch permits in a header value, reach
            # here as exactly such a string. It raised TypeError: the client
            # got no response at all, and a traceback reached the stderr
            # log_message() is silenced to keep clean.
            if not got.isascii():
                return False
            return secrets.compare_digest(got, token)

        def _read_body(
            self, valid: Callable[[dict[str, Any]], bool],
        ) -> tuple[dict[str, Any] | None, int]:
            self._body_read = True
            # A chunked body has no length to read to, so it is refused, never
            # read by Content-Length with its chunks left on the socket.
            if self.headers.get("Transfer-Encoding") is not None:
                return None, 400
            lengths = set(self._lengths())
            n = declared_length(lengths.pop()) if len(lengths) == 1 else None
            if n is None:
                return None, 400
            if n > MAX_BODY:
                return None, 413
            data = self.rfile.read(n) if n else b"{}"
            try:
                obj = json.loads(data or b"{}")
            except BAD_JSON:
                return None, 400
            if not isinstance(obj, dict) or not valid(obj):
                return None, 400
            return obj, 200

        # Set per request, before any handler runs. True once _read_body() has
        # been called, read or refused, so it means "a body read was
        # attempted": after a 400 or 413 nothing was read. The `code >= 400`
        # close in _send() is what keeps those connections safe.
        _body_read = False

        def _path(self) -> str:
            return self.path.split("?", 1)[0]

        def _route(self, method: str) -> str | None:
            """Fixed order; the first failure answers and no later check runs.
            Host first, or a rebound origin learns which paths exist."""
            # Reset per REQUEST, not per connection: handle() loops
            # handle_one_request() on one instance, so a class attribute left
            # True by an earlier POST would tell _send() a later request's
            # body had been consumed when it had not.
            self._body_read = False
            if not self._host_ok():
                self._send(421)
                return None
            path = self._path()
            if path not in ALLOW:
                self._send(404)
                return None
            if ALLOW[path] != method:
                self.close_connection = True
                self.send_response(405)
                self.send_header("Allow", ALLOW[path])  # fixed table, not the request
                self.send_header("Content-Length", "0")
                for k, v in SECURITY_HEADERS:
                    self.send_header(k, v)
                self.end_headers()
                return None
            return path

        # -- routes ----------------------------------------------------------

        def do_GET(self) -> None:
            path = self._route("GET")
            if path is None:
                return
            if token_on_every_route and not self._get_token_ok():
                self._send(403)
                return
            if path == page.STYLE_PATH:
                # Kept only under this content's own address: a page left open
                # from another version must not store this one under its name.
                current = self.path.partition("?")[2] == style_query
                self._send(200, style, "text/css; charset=utf-8",
                           (KEPT_HEADERS if current else SECURITY_HEADERS) + SAME_ORIGIN)
                return
            model, building, built, stale, error, found, restored = state.get()
            requests = results.requests_made
            if path == "/status":
                body = json.dumps(
                    {
                        "building": building,
                        "built": built,
                        "stale": stale,
                        # LOTTO-0019 §4.2. `requests` is the build in flight (or
                        # the last one); `found` is the last COMPLETED build.
                        "requests": requests,
                        "found": found,
                        **({"run": run_id} if run_id else {}),
                    }
                ).encode()
                self._send(200, body, "application/json")
                return
            try:
                view = dict(model or {})
                view.update(
                    {
                        "built": built,
                        "stale": stale,
                        "error": error,
                        "building": building,
                        "restored": restored,
                        "battery_saver": bool(error and error["cause"] == "unreachable"
                                              and battery_saver()),
                        # The HTML view too, not just /status: the opening-build page
                        # renders when model is None, so a key living only in the
                        # model could never reach it. `found` deliberately does NOT
                        # join it - nothing in page.py renders it (§4.2).
                        "requests": requests,
                        # Not over a restored model: the messages just imported
                        # are not in it, so "no SMS lately" could be false.
                        "sms_quiet": None if restored
                        else sms_quiet_view(model or {}, clock.today()),
                        "running": running_view(model or {}, clock.today()),
                        "icon": APP_ICON,
                        "style": f"{page.STYLE_PATH}?{style_query}",
                        # Which wording the page uses (LOTTO-0106 §4.5). Here, not in
                        # the model, so the states with no model carry it too.
                        "platform": "android" if paths.ANDROID else "desktop",
                        # The phone's refresh choices and labels, so page.py
                        # imports nothing of supervise's.
                        "wifi_choices": list(WIFI_REFRESH.items()),
                        # Over the model's own: a switch moved since the build
                        # would show its old state (INV-145). Every state with no
                        # model needs them too.
                        "settings": _settings_snapshot(),
                    }
                )
                if model is None and not error and not building:
                    view["no_build"] = True
                # LOTTO-0104 §4.4: a copy of each win, flagged from the store.
                # INV-135: deadlines judged now, before the store flags them.
                view["wins"], view["accepted_unreadable"] = accepted_view(
                    current_wins(view.get("wins") or [], clock.today()))
                body = page.render(view, token).encode()
            except Exception as exc:  # noqa: BLE001
                # An earlier version's kept model may lack what this page
                # reads: drop it and answer as a first run would (INV-137).
                if restored:
                    state.drop_restored()
                    self.do_GET()
                    return
                # do_POST guards its one raising call and this had none, so a
                # renderer failure reached ThreadingHTTPServer.handle_error and
                # the client got a reset connection rather than a response. The
                # 500 still carries SECURITY_HEADERS (INV-12). Only the
                # exception's TYPE is printed: log_message() is silenced
                # because request-derived text must not reach the journal, and
                # a rendering exception can quote model data.
                print(f"render failed: {type(exc).__name__}", file=sys.stderr)
                self._send(500)
                return
            self._send(200, body, "text/html; charset=utf-8")

        # Every other method routes through the same ladder. Without these,
        # BaseHTTPRequestHandler answers 501 from handle_one_request() before
        # a line of this class runs: no Host check, and send_error() emits
        # none of SECURITY_HEADERS - breaking INV-12's "every response,
        # including that 421" and INV-21's no-store clause. HEAD is
        # CORS-safelisted, so a hostile page reached that path with a plain
        # fetch(). _route() gives each of these a 421, a 404, or a 405 with
        # the Allow header from the fixed table, which is what §4.1 prescribes.
        # A method outside this list still gets the stdlib's 501, through
        # send_error() above, so it carries the security headers too.
        def do_HEAD(self) -> None:
            self._route("HEAD")

        def do_PUT(self) -> None:
            self._route("PUT")

        def do_DELETE(self) -> None:
            self._route("DELETE")

        def do_OPTIONS(self) -> None:
            self._route("OPTIONS")

        def do_PATCH(self) -> None:
            self._route("PATCH")

        def do_POST(self) -> None:
            path = self._route("POST")
            if path is None:
                return
            if not self._token_ok() or not self._origin_ok():
                self._send(403)
                return
            if path == "/refresh":
                self._send(202 if refresh(state, build_model_fn) else 409)
                return
            if path == "/accept":
                self._accept()
                return
            changes, code = self._read_body(_settings_body_ok)
            if changes is None:
                self._send(code)
                return
            try:
                now = write_settings(changes)
            except OSError:
                self._send(500)
                return
            self._send(200, json.dumps(now).encode(), "application/json")

        def _accept(self) -> None:
            body, code = self._read_body(_accept_body_ok)
            if body is None:
                self._send(code)
                return
            model = state.get()[0] or {}
            try:
                code, count = write_accepted(
                    body["win"], body["accepted"],
                    current_wins(model.get("wins") or [], clock.today()))
            except OSError:
                self._send(500)
                return
            if code != 200:
                self._send(code)
                return
            # A count, never ticket data, as GET /status carries only counts.
            self._send(200, json.dumps({"accepted": count}).encode(), "application/json")

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    # The read timeout lives on Handler (see its `timeout`), because
    # serve_forever() ignores BaseServer.timeout.
    return server, state


def resolve_port(env: Mapping[str, str] | None = None) -> int:
    """$PORT, then $LOTTO_PORT, then 4322 - and a bad value exits before the bind.

    $PORT is the knob an external process manager sets, so it wins; $LOTTO_PORT
    keeps working exactly as it did, and is what supervise.py writes into the
    child (LOTTO-0013 §4.5). Unset and empty are not values - they mean "no
    preference" and fall through to the next source.

    **A value that was meant as a port and cannot be one is fatal**, for either
    variable. Falling back would put the page on a port the caller was never
    told about: a manager that asked for 80 and silently got 4322 has been lied
    to, and the user who typed the variable one command ago is not looking at
    4322 either. That is why this exits rather than warning, and why the message
    names the value it rejected (LOTTO-0002 §6).

    **supervise.py::_port_or_default() reads the same two variables in the same
    order and FALLS BACK instead of exiting. Do not "unify" the two.** This one
    is MACHINE-facing - an external manager must never be silently handed a port
    other than the one it asked for. That one is HUMAN-facing, where exiting
    means a tray that vanishes with no window and no terminal to explain itself,
    so it falls back and raises a notification instead. Two behaviours for one
    input, on purpose; that docstring carries the other half of the reasoning.
    """
    env = os.environ if env is None else env
    for name in ("PORT", "LOTTO_PORT"):
        raw = env.get(name)
        if not raw:
            continue
        try:
            port = int(raw)
        except ValueError:
            raise SystemExit(
                f"{name}={raw!r} is not a number — expected {MIN_PORT}-{MAX_PORT}"
            )
        if not MIN_PORT <= port <= MAX_PORT:
            raise SystemExit(f"{name}={port} is outside {MIN_PORT}-{MAX_PORT}")
        return port
    return DEFAULT_PORT


def main() -> None:
    paths.ensure_data()  # LOTTO-0015 §4.1: the AppImage's folder may be new
    port = resolve_port()
    token = os.environ.get("LOTTO_TOKEN") or secrets.token_urlsafe(32)
    no_build = bool(os.environ.get("LOTTO_NO_BUILD"))
    try:
        server, state = make_server(build_model, token, port,
                                    run_id=os.environ.get("LOTTO_RUN_ID"))
    except OSError as exc:
        raise SystemExit(f"cannot bind 127.0.0.1:{port} — {exc}")
    refresh_autostart()
    # Bind before the first build, not after: the server answers immediately
    # with a "building" page rather than leaving the browser to time out.
    if not no_build:
        state.restore(paths.MODEL)  # the last figures, while the build runs
        refresh(state, build_model)
    print(f"serving http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
