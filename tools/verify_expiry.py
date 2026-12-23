#!/usr/bin/env python3
"""LOTTO-0034 INV-49..INV-56, LOTTO-0007(r) INV-61, LOTTO-0066 INV-64,
LOTTO-0007(p)(q) INV-65 and INV-66: the re-buy warning, from the calendar
alone, in South African time.

    python3 tools/verify_expiry.py                       # every case
    python3 tools/verify_expiry.py --list
    python3 tools/verify_expiry.py --break no_lower_bound   # RED-TEST: must FAIL

This item is greenfield, so there was no pre-fix code to red-test against.
`--break` is what makes "every case observed failing" reproducible rather than
a one-off hand edit, exactly as .claude/rules/verifiers.md records for verify_page.py.

IT GOES IN local-CI.sh's DATA-DEPENDENT LANE, and it has no weak mode. Three
cases need real data and not the same data:

    calendar_matches_history    the merged draw record, via history.all_draws()
    calendar_matches_real_draws the merged draw record AND lotto_sms_raw.txt
    expired_tickets_are_silent  lotto_sms_raw.txt - the point of the case is the
                                real dump of mostly-finished tickets

A verifier that silently skipped its three most rot-prone cases on a public
runner would be the degraded-mode trap verify_privacy.py already carries and
local-CI.sh's header warns about. These three FAIL without their inputs.

PRIVACY. No message content and no ticket reference is printed, for the reason
verify_payouts.py states: this runs in a lane whose output is read, and a
verifier echoing real content puts it where verify_privacy.py cannot see it.
The two constructed fixtures use the one sentinel reference and a name that is
not reference-shaped at all.

Every case that calls expiry_notices() passes a temporary state_path -
expired_tickets_are_silent, notice_is_said_once, notice_names_nothing_else,
state_file_is_pruned, unknown_game_is_loud, unsaved_state_pauses_warnings,
malformed_ticket_is_named, implausible_start_is_refused,
tickets_load_from_any_directory, two_trays_warn_once, tables_share_games and
lock_refused_still_warns. The isolation is that injected
argument, never $XDG_CONFIG_HOME: _tmp_state() returns a path under
tempfile.mkdtemp() and nothing here touches the environment.

This said "two cases" and named $XDG_CONFIG_HOME until 2026-08-31, as did
LOTTO-0034 §7. Isolating only two leaves the rest defaulting to the user's
real expiry_warned.json, and expired_tickets_are_silent runs against the REAL
dump - so one run would record every live ticket as already warned and the
user would never be told. Do not narrow this.
"""

import datetime
import json
import os
import shutil
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import clock  # noqa: E402
import expiry  # noqa: E402
import supervise  # noqa: E402
from history import all_draws, covered  # noqa: E402
from tickets import HANDOVER, Ticket, load  # noqa: E402

SENTINEL = "VAS00000000000"
SECOND_REF = "second-ticket"  # deliberately NOT reference-shaped (CLAUDE.md)

GAMES = ("lotto", "powerball", "daily")
TODAY = datetime.date(2026, 8, 22)


def ticket(game="powerball", start=datetime.datetime(2026, 8, 1), ndraws=10,
           ref=SENTINEL):
    """A Ticket carrying only what the warning reads. No real data anywhere."""
    return Ticket(game, 0, 100, start, ndraws, [("A", [1, 2, 3, 4, 5], None)], ref,
                  60.0, [(0, 100)], start, True)


_TEMP_DIRS = []  # drained by main() after the cases run


def _tmp_state():
    """A fresh state-file path, registered for removal.

    Nothing removed these, so a green run left eight directories in /tmp and
    the pre-push gate runs on every push. One of them is passed the REAL dump,
    so supervise._write_warned() writes real VAS references into it - outside
    the repository, where verify_privacy.py (which compares TRACKED files)
    structurally cannot see them.
    """
    d = tempfile.mkdtemp(prefix="lotto-expiry-")
    _TEMP_DIRS.append(d)
    return os.path.join(d, "warned.json")


# ------------------------------------------------------------------- the cases


def calendar_matches_history():
    """INV-49: DRAW_DAYS agrees with observed history in BOTH directions.

    The second half is not decoration: checking only that draws land on listed
    days passes a REMOVED draw day forever. And the record is the MERGED one,
    with the window measured from its newest draw rather than from today -
    archive_results.json only advances when backfill.py is re-run by hand, so a
    case reading the archive alone could never see a change made after the last
    scrape and would decay to wholesale failure as the file aged.
    """
    out = []
    for game in GAMES:
        rows = all_draws(game, 0)
        assert rows, f"{game}: no draw record - run backfill.py"
        days = expiry.DRAW_DAYS[game]

        # BOTH directions over the SAME 90-day window. The added-day direction
        # used to divide by the whole merged record, which dilutes it to
        # uselessness: a genuinely added weekly draw day contributes about one
        # row a week against a denominator in the hundreds, so it needs MONTHS
        # to cross a 2% floor - while every projected final draw date is wrong
        # from the first day. Measured 2026-09-02: lotto was 485/486 over the
        # archive and is 26/26 over 90 days, so one off-day draw is 4% here
        # against 0.2% there.
        newest = datetime.date.fromisoformat(rows[-1]["date"])
        window = newest - datetime.timedelta(days=90)
        recent = [r for r in rows
                  if datetime.date.fromisoformat(r["date"]) >= window]
        assert recent, f"{game}: no draw at all in the 90 days to {newest}"

        on = sum(1 for r in recent
                 if datetime.date.fromisoformat(r["date"]).weekday() in days)
        share = on / len(recent)
        assert share >= 0.98, (
            f"{game}: only {on}/{len(recent)} draws in the 90 days to "
            f"{newest} fell on a listed day - an ADDED draw day")

        seen = {datetime.date.fromisoformat(r["date"]).weekday() for r in recent}
        missing = sorted(days - seen)
        assert not missing, (
            f"{game}: table lists weekday(s) {missing} with no draw in the 90 "
            f"days to {newest} - a removed draw day"
        )
        # Stated rather than hidden: for daily, DRAW_DAYS lists all seven days,
        # so BOTH directions are unconditionally true and this case asserts
        # nothing about it. A game that draws every day has no calendar to get
        # wrong; the check is real for lotto and powerball.
        out.append(f"{game} {on}/{len(recent)} in 90d")
    return ", ".join(out)


def expiry_is_pure():
    """INV-50: expiry.py imports no project module, opens no file, no network.

    Two halves, because either alone is weak. The source scan catches an import
    added at module scope; the call with open() disabled catches one made
    lazily inside a function - which is how "let me just consult the known
    draws" actually gets written.
    """
    here = os.path.join(os.path.dirname(__file__), "..")
    imported = set()
    for line in open(os.path.join(here, "expiry.py")):
        line = line.strip()
        if line.startswith("import "):
            imported.add(line.split()[1].split(".")[0])
        elif line.startswith("from ") and " import " in line:
            imported.add(line.split()[1].split(".")[0])
    assert imported == {"datetime"}, f"expiry.py imports {sorted(imported)}"

    args = ("lotto", datetime.date(2026, 8, 1), 10)
    want = expiry.final_draw_date(*args)

    import builtins
    real_open = builtins.open

    def no_open(*a, **k):
        raise AssertionError(f"expiry opened {a[0]!r}")

    builtins.open = no_open
    try:
        got = expiry.final_draw_date(*args)
        left = expiry.draws_left(*args, TODAY)
    finally:
        builtins.open = real_open
    assert got == want, f"{got} != {want} with open() disabled"
    return f"imports only datetime; {want} and {left} draws left with no I/O"


def calendar_matches_real_draws():
    """INV-51: never LATE against the real last draw, exact for >= 98%.

    Compared against every entry whose history.covered() is COMPLETE, which is
    the only population where the real final draw is known.

    The asymmetry is the invariant, not a tolerance. DRAW_DAYS is a weekly
    pattern and cannot express a schedule change, and the direction depends on
    the TICKET as well as the event. Spanning the original date, a draw
    cancelled or moved later lands the projection EARLY - safe, because the
    warning still arrives before the ticket runs out. Starting INSIDE the gap a
    later move leaves, the same event lands it LATE, because covered() counts
    the moved draw and the calendar does not. A draw moved earlier or added
    does the same. LATE warns too late to buy, and is what this asserts
    against.

    Bounding the absolute deviation instead was falsifiable by a public holiday
    rather than by a defect: measured 2026-08-31 over the full archive, there
    was no Lotto draw on 2024-12-25, which puts three tickets 3 days early, and
    the check went red on a fact about the world.

    Zero entries are late TODAY because no ticket starts in the one gap the
    archive's single later move leaves - a fact about the dump rather than a
    guarantee. A red run here is a diagnosis before it is a defect: confirm
    against the record which event occurred, checking the gap-ticket case
    first, before touching DRAW_DAYS. LOTTO-0034 §6 carries it as a live
    exposure.

    The >= 98% floor is what still stops the projection rotting silently: a
    DRAW_DAYS that has genuinely fallen out of date moves the exact count, and
    a skipped draw here and there does not.
    """
    exact = early = late = 0
    for t in load():
        for plus_flag, _pool_id in t.pools:
            rows = covered(t, plus_flag)
            if len(rows) != t.ndraws:
                continue
            real = datetime.date.fromisoformat(rows[-1]["date"])
            try:
                got = expiry.final_draw_date(t.game, t.start, t.ndraws)
            except KeyError:
                continue
            delta = (got - real).days
            if delta == 0:
                exact += 1
            elif delta < 0:
                early += 1
            else:
                late += 1
    total = exact + early + late
    assert total, "no fully-covered entry to compare - run backfill.py"
    assert not late, f"{late} of {total} entries project a LATER date than the real draw"
    assert exact / total >= 0.98, f"only {exact}/{total} exact"
    return f"{exact}/{total} exact, {early} early (skipped draws), 0 late"


def expired_tickets_are_silent():
    """INV-52: no notice, ever, for a ticket whose draws_left is zero.

    Run against the REAL dump, because that is where the failure lives: 561
    tickets, nearly all finished, and a qualifying test written as `<= 2`
    without the lower bound fires hundreds of notices on its first run.
    """
    real = load()
    assert real, "no tickets - lotto_sms_raw.txt is missing"
    eligible = [t for t in real
                if 0 < expiry.draws_left(t.game, t.start, t.ndraws, TODAY)
                <= supervise.WARN_AT]
    notices = supervise.expiry_notices(TODAY, real, _tmp_state())
    assert len(notices) == len(eligible), (
        f"{len(notices)} notices for {len(eligible)} live tickets out of "
        f"{len(real)} - expired tickets are being warned about"
    )

    # A POSITIVE CONTROL, because that equality compares two sizes: a selector
    # returning a different set of the same size passes it, and at size zero,
    # as at TODAY against most of the dump, every selector returns the same
    # set. One eligible ticket mixed into the real dump must add exactly one
    # notice, and it must be that ticket's. Counted RELATIVE to the real
    # dump's own notices, never as "exactly one": TODAY is fixed and the dump
    # grows, so a real one- or two-draw ticket bought after TODAY is eligible
    # at TODAY and adds a notice of its own (LOTTO-0128).
    live = ticket(start=datetime.datetime.combine(TODAY, datetime.time()),
                  ndraws=1)
    assert 0 < expiry.draws_left(live.game, live.start, live.ndraws, TODAY) \
        <= supervise.WARN_AT, "the control ticket is not itself eligible"
    mixed = supervise.expiry_notices(TODAY, real + [live], _tmp_state())
    added = list(mixed)
    for body in notices:
        if body in added:
            added.remove(body)
    assert len(mixed) == len(notices) + 1 and len(added) == 1, (
        f"{len(mixed)} notices with ONE eligible ticket added to the "
        f"{len(notices)} the real dump gives - the selector is not picking "
        f"the right set")
    assert expiry.DISPLAY_NAME[live.game] in added[0], (
        f"the added notice does not name the eligible ticket's game: {added[0]!r}")

    dead = ticket(start=datetime.datetime(2020, 1, 1), ndraws=10)
    assert expiry.draws_left(dead.game, dead.start, dead.ndraws, TODAY) == 0
    assert supervise.expiry_notices(TODAY, [dead], _tmp_state()) == []
    return f"{len(notices)} of {len(real)} tickets warned about"


def notice_is_said_once():
    """INV-53: one notice per reference, across calls and across restarts."""
    state = _tmp_state()
    live = [ticket(start=datetime.datetime(2026, 8, 21), ndraws=2)]
    assert expiry.draws_left(live[0].game, live[0].start, 2, TODAY) == 1

    first = supervise.expiry_notices(TODAY, live, state)
    assert len(first) == 1, f"first call gave {len(first)} notices"
    second = supervise.expiry_notices(TODAY, live, state)
    assert second == [], f"second call repeated it: {len(second)}"
    # A restart reads the same file from scratch; nothing is held in memory.
    third = supervise.expiry_notices(TODAY + datetime.timedelta(days=1), live, state)
    assert third == [], "a later day repeated it"
    return "said once, silent on the second and third call"


def notice_names_nothing_else():
    """INV-54: the game, the date and the count - and no other ticket field.

    The bound on §3.3's exception to the no-ticket-data rule. A desktop
    notification may be logged and synced off the machine, so "so the user
    knows what to spend" is exactly the addition this case exists to refuse.
    """
    t = ticket(start=datetime.datetime(2026, 8, 21), ndraws=2)
    body = supervise.expiry_notices(TODAY, [t], _tmp_state())[0]

    # EQUALITY, written out here rather than rebuilt from expiry_notice() -
    # rebuilding it from the function under test would assert only that the
    # function equals itself. This is the whole of INV-54: anything ADDED to
    # the notice fails, whatever form it takes. The blocklist below stays as a
    # second line of defence, but it is not the bound - a blocklist only
    # refuses the five spellings someone thought of, and the likeliest leak
    # escapes it, because expiry_notice() already formats dates by hand, so a
    # purchase date added the way it formats them reads "Fri 21 Aug" and
    # contains none of the forbidden strings.
    #
    # A wording change is expected to fail this and that is correct: the bound
    # on a privacy exception should be re-affirmed deliberately, not drift.
    expected = ("Your PowerBall ticket has 1 draw left — last draw "
                "Tue 25 Aug. Time to buy the next one.")
    assert body == expected, (
        f"the notice is not exactly the game, the date and the count:\n"
        f"  got      {body!r}\n  expected {expected!r}")

    for want in ("PowerBall", "1 draw left", "Tue 25 Aug"):
        assert want in body, f"notice omits {want!r}"
    forbidden = {
        "reference": SENTINEL, "board numbers": "1, 2, 3",
        "cost": "60", "purchase date": "2026-08-21", "plural draws": "draws",
    }
    for what, needle in forbidden.items():
        assert needle not in body, f"notice leaks the {what} ({needle!r})"

    # The unrecognised-game notice names no game at all.
    unknown = supervise.expiry_notices(
        TODAY, [ticket(game="scratchcard")], _tmp_state())
    assert len(unknown) == 1
    # Equality here too, for the same reason.
    assert unknown[0] == supervise.UNKNOWN_GAME_NOTICE, (
        f"the unrecognised-game notice is not the fixed sentence: {unknown[0]!r}")
    for name in expiry.DISPLAY_NAME.values():
        assert name not in unknown[0], f"unknown-game notice names {name}"
    assert "scratchcard" not in unknown[0], "unknown-game notice names the game"
    return "game, date and count only"


def state_file_is_pruned():
    """INV-55: records more than 90 days past their final draw are dropped."""
    state = _tmp_state()
    stale = (TODAY - datetime.timedelta(days=200)).isoformat()
    fresh = (TODAY - datetime.timedelta(days=10)).isoformat()
    os.makedirs(os.path.dirname(state), exist_ok=True)
    with open(state, "w") as fh:
        json.dump({"warned": [{"ref": SENTINEL, "final": stale},
                              {"ref": SECOND_REF, "final": fresh}]}, fh)

    live = [ticket(ref="third-ticket", start=datetime.datetime(2026, 8, 21),
                   ndraws=2)]
    supervise.expiry_notices(TODAY, live, state)
    kept = {r["ref"] for r in json.load(open(state))["warned"]}
    assert SENTINEL not in kept, "a record 200 days past its final draw survived"
    assert SECOND_REF in kept, "a record 10 days past its final draw was dropped"
    assert "third-ticket" in kept, "the ticket just warned about was not recorded"
    return f"{len(kept)} records kept, the 200-day one dropped"


def unknown_game_is_loud():
    """INV-56: a game the table does not know raises, and says so ONCE.

    LOTTO-0031's failure class from the other end: there a rebranded game name
    parsed to None and the ticket was silently never scored. A rebrand makes
    every new ticket unknown at once, so one notice per ticket would be a burst
    of hundreds - and it is deliberately not recorded, so it recurs until the
    table is updated.
    """
    try:
        expiry.final_draw_date("scratchcard", TODAY, 10)
    except KeyError:
        pass
    else:
        raise AssertionError("final_draw_date returned for an unknown game")

    many = [ticket(game="scratchcard", ref=f"unknown-{i}") for i in range(5)]
    state = _tmp_state()
    first = supervise.expiry_notices(TODAY, many, state)
    assert len(first) == 1, f"5 unknown tickets gave {len(first)} notices"
    second = supervise.expiry_notices(TODAY, many, state)
    assert second == first, "the unrecognised-game notice went quiet on repeat"

    # A known ticket beside them is still warned about normally.
    mixed = many + [ticket(start=datetime.datetime(2026, 8, 21), ndraws=2)]
    assert len(supervise.expiry_notices(TODAY, mixed, _tmp_state())) == 2
    return "one notice for 5 unknown tickets, and it recurs"


# One tray's expiry_notices(), held between its read and its write until the
# other tray has read too, or five seconds pass - which is what happens when a
# lock keeps the other out. A fixed sleep let import jitter hide the race.
# Prints how many notices it gave.
RACE_PROBE = r'''
import datetime, glob, os, sys, time
sys.path[:0] = [{tools!r}, {root!r}]
import supervise
import verify_expiry as v

real = supervise._read_warned


def slow(path):
    out = real(path)
    open(path + ".read-%d" % os.getpid(), "w").close()
    deadline = time.monotonic() + 5
    while (len(glob.glob(path + ".read-*")) < 2
           and time.monotonic() < deadline):
        time.sleep(0.02)
    return out


supervise._read_warned = slow
live = [v.ticket(start=datetime.datetime(2026, 8, 21), ndraws=2)]
print(len(supervise.expiry_notices(v.TODAY, live, {state!r})))
'''


def two_trays_warn_once():
    """LOTTO-0119: two trays checking at the same moment say a notice once."""
    import subprocess
    state = _tmp_state()
    here = os.path.dirname(os.path.abspath(__file__))
    code = RACE_PROBE.format(tools=here, root=os.path.dirname(here), state=state)
    procs = [subprocess.Popen([sys.executable, "-c", code], text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
             for _ in range(2)]
    counts = []
    for p in procs:
        out, err = p.communicate(timeout=60)
        assert p.returncode == 0, f"a tray probe died: {err.strip()[:300]}"
        counts.append(int(out.strip().splitlines()[-1]))
    assert sum(counts) == 1, f"two trays gave {counts} notices for one ticket"
    return "two concurrent trays, one notice"


def lock_refused_still_warns():
    """LOTTO-0168: a filesystem with no working locks costs no warning."""
    import errno
    real = supervise.fcntl.flock

    def refused(fd, op):
        raise OSError(errno.ENOLCK, "No locks available")

    state = _tmp_state()
    due = [ticket(start=datetime.datetime(2026, 8, 21), ndraws=2)]
    supervise.fcntl.flock = refused
    try:
        first = supervise.expiry_notices(TODAY, due, state)
        second = supervise.expiry_notices(TODAY, due, state)
    finally:
        supervise.fcntl.flock = real
    assert len(first) == 1 and first[0] not in supervise.FAULT_NOTICES, f"gave {first!r}"
    assert second == [], f"the unlocked call kept no record: {second!r}"
    return "warned once with the lock refused"


def tables_share_games():
    """LOTTO-0119: DISPLAY_NAME names every DRAW_DAYS game, and a game in one
    table only is reported as unknown rather than raising."""
    assert set(expiry.DISPLAY_NAME) == set(expiry.DRAW_DAYS), (
        f"the tables differ: {sorted(set(expiry.DISPLAY_NAME) ^ set(expiry.DRAW_DAYS))}")
    expiry.DRAW_DAYS["newgame"] = expiry.DRAW_DAYS["powerball"]
    state = _tmp_state()
    try:
        out = supervise.expiry_notices(
            TODAY, [ticket(game="newgame", start=datetime.datetime(2026, 8, 21),
                           ndraws=2)], state)
    finally:
        del expiry.DRAW_DAYS["newgame"]
    assert out == [supervise.UNKNOWN_GAME_NOTICE], f"gave {out!r}"
    assert supervise._read_warned(state) == [], "an unnamed game was recorded as warned"
    return "tables agree; a game with no display name reads as unknown"


WARN_STATE_TEXT = (
    "Re-buy warnings are paused until Lotto Tracker restarts: it could not "
    "save which tickets it has already warned you about. Check that your "
    "settings folder can be written to.")
MALFORMED_TEXT = (
    "A ticket message in your records could not be read properly, so the app "
    "cannot say when that ticket runs out. The message may be damaged.")


def _unwritable_state():
    """A state path whose directory cannot be created, whoever runs this.

    It sits under a regular FILE, so makedirs() fails with NotADirectoryError
    even as root - a read-only directory would not stop root.
    """
    d = os.path.dirname(_tmp_state())
    blocker = os.path.join(d, "not-a-directory")
    open(blocker, "w").close()
    return os.path.join(blocker, "warned.json")


def unsaved_state_pauses_warnings():
    """INV-65 (LOTTO-0007 p): a failed write pauses re-buy notices, says so once.

    The tray calls expiry_notices() from its timer slot, where an exception
    kills it. The fixture holds a QUALIFYING ticket, so the write is actually
    attempted (it runs only when the records change), beside an unknown-game
    ticket, whose defect notice must keep recurring while paused.
    """
    supervise._warn_state_unsaved = False
    try:
        state = _unwritable_state()
        tks = [ticket(start=datetime.datetime(2026, 8, 21), ndraws=2),
               ticket(game="scratchcard", ref=SECOND_REF)]
        first = supervise.expiry_notices(TODAY, tks, state)
        assert first == [supervise.WARN_STATE_NOTICE, supervise.UNKNOWN_GAME_NOTICE], (
            f"first failing call: {first!r}")
        second = supervise.expiry_notices(TODAY, tks, state)
        assert second == [supervise.UNKNOWN_GAME_NOTICE], (
            f"a later call repeated the pause or warned anyway: {second!r}")
        # Equality, for notice_names_nothing_else's reason: anything added fails.
        assert supervise.WARN_STATE_NOTICE == WARN_STATE_TEXT, (
            f"the paused notice is not the fixed sentence: {supervise.WARN_STATE_NOTICE!r}")
        assert supervise.WARN_STATE_NOTICE in supervise.FAULT_NOTICES
    finally:
        supervise._warn_state_unsaved = False
    return "paused once with no re-buy notice; the defect notice still recurs"


def malformed_ticket_is_named():
    """INV-66 (LOTTO-0007 q): ndraws < 1 is a malformed ticket, not a new game.

    Telling the user the draw calendar needs updating would send them after the
    wrong fault, which is the misdiagnosis LOTTO-0031 is cited against.
    """
    bad = [ticket(ndraws=0, ref=f"malformed-{i}") for i in range(3)]
    state = _tmp_state()
    first = supervise.expiry_notices(TODAY, bad, state)
    assert first == [supervise.MALFORMED_TICKET_NOTICE], (
        f"3 malformed tickets gave {first!r}")
    second = supervise.expiry_notices(TODAY, bad, state)
    assert second == first, "the malformed-ticket notice went quiet on repeat"
    assert supervise.MALFORMED_TICKET_NOTICE == MALFORMED_TEXT, (
        f"the malformed notice is not the fixed sentence: {supervise.MALFORMED_TICKET_NOTICE!r}")
    assert supervise.MALFORMED_TICKET_NOTICE in supervise.FAULT_NOTICES
    return "one notice for 3 malformed tickets, never the unknown-game one"


def huge_draw_count_is_refused():
    """LOTTO-0127: a message claiming an absurd number of draws parses to None.

    Unbounded, expiry.draw_dates() walks a day per draw on the tray's GUI
    thread; three million draws ran it into year 9999 and OverflowError.
    """
    import tickets

    def message(n):
        return (f"Played R99.00 Powerball\nDate 01 Jan 1970 (for {n} draws)\n"
                f"A: 01 02 03 04 05 -06\nRef: {SENTINEL}\n")

    at_cap = tickets.parse(message(tickets.MAX_DRAWS))
    assert at_cap is not None and at_cap.ndraws == tickets.MAX_DRAWS, (
        f"a ticket at the cap did not parse: {at_cap!r}")
    began = time.monotonic()
    huge = tickets.parse(message(3_000_000))
    if huge is not None:
        expiry.draws_left(huge.game, huge.start, huge.ndraws, TODAY)
    took = time.monotonic() - began
    assert huge is None, f"3,000,000 draws parsed to {huge!r} and took {took:.1f} s"
    return f"cap {tickets.MAX_DRAWS} parses; 3,000,000 draws refused in {took:.3f} s"


def implausible_start_is_refused():
    """LOTTO-0001 INV-155: a ticket starting centuries ahead is not a ticket
    whose draws can be counted, and it is said rather than lost.

    Its draws run past the last date Python has. The OverflowError stopped the
    tray at every start, because the message stays in the dump.
    """
    import tickets

    bought = datetime.datetime(2026, 8, 1, 12)

    def message(day):
        return (f"Played R99.00 Powerball for 1 draw(s)\n"
                f"Date {day:%d/%m/%Y} to {day:%d/%m/%Y}\n"
                f"A: 99 99 99 99 99 99\nRef: {SENTINEL}\n")

    # Written out, not read from tickets.MAX_START_AHEAD, which is under test.
    year = bought + datetime.timedelta(days=365)
    assert tickets.parse(message(year), bought) is not None, "a start a year ahead was refused"
    far = message(datetime.datetime(9999, 12, 31))
    assert tickets.parse(far, bought) is None, "a start in 9999 parsed as a ticket"
    assert tickets.parse(far) is None, "a start in 9999 parsed with no receipt date"

    folder = tempfile.mkdtemp()
    _TEMP_DIRS.append(folder)
    real, supervise.DUMP = supervise.DUMP, os.path.join(folder, "dump.txt")
    try:
        with open(supervise.DUMP, "w", encoding="utf-8") as fh:
            fh.write(f"Row: 0 address=STDBANK, "
                     f"date={int(bought.timestamp() * 1000)}, body={far}\n")
        said = supervise.expiry_notices(TODAY, None, _tmp_state())
    finally:
        supervise.DUMP = real
    assert said == [supervise.MALFORMED_TICKET_NOTICE], f"a refused purchase gave {said!r}"

    # A phone clock far ahead dates the SMS late too, and the ticket parses.
    late = ticket(start=datetime.datetime(9999, 12, 31))
    try:
        said = supervise.expiry_notices(TODAY, [late], _tmp_state())
    except OverflowError as exc:
        raise AssertionError("a start in 9999 raised out of expiry_notices()") from exc
    assert said == [supervise.MALFORMED_TICKET_NOTICE], f"a 9999 ticket gave {said!r}"
    return "9999 refused and said; a year ahead parses; a 9999 ticket never raises"


def tickets_load_from_any_directory():
    """INV-81: the warning reads the real dump whatever folder the tray started in.

    A tray started at login does not run in the repository, and the autostart
    entry sets no working folder. A relative path then raises, the catch in
    expiry_notices() turns that into no tickets, and the project's primary job
    stops in silence. The spy is what makes that visible: no notice is a normal
    answer, so the return value alone could not tell the two apart.
    """
    real, loaded = supervise.load_tickets, []

    def spy(*args, **kwargs):
        out = real(*args, **kwargs)
        loaded.append(len(out))
        return out

    here, away = os.getcwd(), tempfile.mkdtemp()
    _TEMP_DIRS.append(away)
    supervise.load_tickets = spy
    try:
        os.chdir(away)
        supervise.expiry_notices(TODAY, None, _tmp_state())
    finally:
        os.chdir(here)
        supervise.load_tickets = real
    assert loaded and loaded[0] > 0, (
        "started outside the repository, the warning loaded no tickets")
    return "the dump is found from a folder that is not the repository"


def _dump_with(*days):
    """A temporary dump holding one record per date. No real data."""
    folder = tempfile.mkdtemp()
    _TEMP_DIRS.append(folder)
    path = os.path.join(folder, "dump.txt")
    with open(path, "w", encoding="utf-8") as fh:
        for i, day in enumerate(days):
            noon = datetime.datetime(day.year, day.month, day.day, 12,
                                     tzinfo=clock.SAST)
            fh.write(f"Row: {i} address=STDBANK, "
                     f"date={int(noon.timestamp() * 1000)}, body=not a ticket\n")
    return path, folder


def sms_quiet_rule():
    """INV-82: 14 days without a record of any kind is quiet; so is no record.

    Every record here has a body neither parser reads, so a rule looking only at
    tickets or payouts sees an empty dump and fails the 13-day line. A record
    dated in the future must not count, or one skewed phone clock silences this.
    """
    quiet = [supervise.SMS_QUIET_NOTICE]
    ago = lambda n: TODAY - datetime.timedelta(days=n)  # noqa: E731
    path, folder = _dump_with(ago(13))
    assert supervise.sms_quiet_notices(TODAY, path) == [], "quiet at 13 days"
    path, _ = _dump_with(ago(14))
    assert supervise.sms_quiet_notices(TODAY, path) == quiet, "not quiet at 14 days"
    path, _ = _dump_with(ago(20), TODAY + datetime.timedelta(days=30))
    assert supervise.sms_quiet_notices(TODAY, path) == quiet, (
        "a record dated in the future silenced the notice")
    path, _ = _dump_with()
    assert supervise.sms_quiet_notices(TODAY, path) == quiet, "an empty dump is not quiet"
    missing = os.path.join(folder, "absent.txt")
    assert supervise.sms_quiet_notices(TODAY, missing) == quiet, "a missing dump is not quiet"
    return "13 days silent, 14 days said; future, empty and missing handled"


SMS_QUIET_TEXT = (
    "No lottery SMS has reached this app for a while, so it cannot warn you "
    "about a ticket bought since then. Check that your phone is connected "
    "through KDE Connect."
)


def sms_quiet_notice_is_fixed():
    """INV-83: the notice is one fixed sentence, reported as a fault, and recurs.

    The newest SMS's date is a ticket's purchase date, so naming it would break
    the rule that a notification carries no ticket data. Compared whole, for
    notice_names_nothing_else's reason: anything added fails.
    """
    path, _ = _dump_with(TODAY - datetime.timedelta(days=79))
    for _call in range(2):
        got = supervise.sms_quiet_notices(TODAY, path)
        assert got == [SMS_QUIET_TEXT], f"the notice is not the fixed sentence: {got!r}"
    assert supervise.SMS_QUIET_NOTICE in supervise.FAULT_NOTICES, "not shown as a fault"
    return "one fixed sentence, a fault, and it is not said only once"


# LOTTO-0106 INV-126: what no phone notice may say, in any letter case.
DESKTOP_WORDS = ("kde connect", "tray", "restart")


def phone_wording():
    """INV-126 (LOTTO-0106): no phone notice names a desktop thing.

    Every fault notice and a re-buy notice through the table, then evening()
    itself, on a data folder holding no dump and a settings folder that cannot
    be written. The re-buy record then fails to save, so evening() returns the
    paused notice and the quiet notice, the two the table must translate.
    """
    import android_entry

    for notice in sorted(supervise.FAULT_NOTICES) + [
            supervise.expiry_notice("PowerBall", TODAY, 2)]:
        said = android_entry.phone(notice).lower()
        for word in DESKTOP_WORDS:
            assert word not in said, f"a phone notice says {word!r}: {said!r}"
    rebuy = supervise.expiry_notice("PowerBall", TODAY, 2)
    assert android_entry.phone(rebuy) == rebuy, "the re-buy notice was reworded"

    real = (supervise.DUMP, supervise.load_tickets, os.environ.get("XDG_CONFIG_HOME"))
    blocked = os.path.dirname(_unwritable_state())  # a file, not a folder
    supervise._warn_state_unsaved = False
    try:
        supervise.DUMP = os.path.join(os.path.dirname(_tmp_state()), "no-dump.txt")
        def one_qualifying(path):
            return [ticket(start=datetime.datetime(2026, 8, 21), ndraws=2)]
        supervise.load_tickets = one_qualifying
        os.environ["XDG_CONFIG_HOME"] = blocked
        got = android_entry.evening(TODAY.isoformat())
    finally:
        supervise.DUMP, supervise.load_tickets = real[0], real[1]
        if real[2] is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = real[2]
        supervise._warn_state_unsaved = False
    want = [android_entry.PHONE_WORDING[supervise.WARN_STATE_NOTICE],
            android_entry.PHONE_WORDING[supervise.SMS_QUIET_NOTICE]]
    assert got == want, f"evening() returned {got!r}"
    return "fault and re-buy notices, and evening() itself, name no desktop thing"


def phone_names_no_ticket():
    """INV-132 (LOTTO-0106): no phone notice names a game or a date.

    A phone set to show notification content shows it on the locked screen,
    whatever the app's public version says (measured 2026-11-23). So evening()
    turns every re-buy notice into one fixed sentence: two tickets qualifying
    at once still give it once. The state folder is writable here, so the
    re-buy notices are recorded and returned rather than paused.
    """
    import android_entry

    real = (supervise.DUMP, supervise.load_tickets, os.environ.get("XDG_CONFIG_HOME"))
    supervise._warn_state_unsaved = False
    try:
        supervise.DUMP = os.path.join(os.path.dirname(_tmp_state()), "no-dump.txt")
        def two_qualifying(path):
            start = datetime.datetime(2026, 8, 21)
            return [ticket(start=start, ndraws=2),
                    ticket(game="lotto", start=start, ndraws=2, ref="second")]
        supervise.load_tickets = two_qualifying
        os.environ["XDG_CONFIG_HOME"] = os.path.dirname(_tmp_state())
        got = android_entry.evening(TODAY.isoformat())
    finally:
        supervise.DUMP, supervise.load_tickets = real[0], real[1]
        if real[2] is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = real[2]
        supervise._warn_state_unsaved = False
    want = [android_entry.REMINDER,
            android_entry.PHONE_WORDING[supervise.SMS_QUIET_NOTICE]]
    assert got == want, f"evening() returned {got!r}"
    return "two re-buy notices reach the phone as one sentence naming no ticket"


def unshown_notice_is_not_spent():
    """INV-182 (LOTTO-0106): a phone that may not show notices spends none.

    A re-buy notice is recorded as said when it is made, so evening() makes
    none while the phone would drop it. Once notices are allowed, the same
    ticket is still warned about.
    """
    import android_entry

    real = (supervise.DUMP, supervise.load_tickets, os.environ.get("XDG_CONFIG_HOME"))
    supervise._warn_state_unsaved = False
    try:
        supervise.DUMP = os.path.join(os.path.dirname(_tmp_state()), "no-dump.txt")
        def one_qualifying(path):
            return [ticket(start=datetime.datetime(2026, 8, 21), ndraws=2)]
        supervise.load_tickets = one_qualifying
        os.environ["XDG_CONFIG_HOME"] = os.path.dirname(_tmp_state())
        hidden = android_entry.evening(TODAY.isoformat(), False)
        shown = android_entry.evening(TODAY.isoformat(), True)
    finally:
        supervise.DUMP, supervise.load_tickets = real[0], real[1]
        if real[2] is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = real[2]
        supervise._warn_state_unsaved = False
    assert hidden == [], f"notices were made that nothing can show: {hidden!r}"
    # The quiet notice is recorded nowhere, so it says nothing about spending.
    quiet = {android_entry.phone(n) for n in supervise.sms_quiet_notices(TODAY)}
    assert set(shown) - quiet, "the warning was spent while notices were off"
    return "nothing made while notices are off; the ticket is warned about after"


def draws_left_today_boundary():
    """INV-61: draws_left is 1 on a ticket's own final draw day, 0 the day after.

    LOTTO-0007(r). §4.1's `today` boundary was pinned by nothing:
    `calendar_matches_real_draws` never calls `draws_left` and takes no
    `today` at all. Mutation-caught 2026-08-31 - flipping `d >= today` to
    `d > today` left all eight then-existing cases green, silently costing
    every ticket its final-day warning, the day it matters most.

    Both sides are pinned, because an assertion on only one side can go green
    against a defect arriving from the other direction: `d > today` (this
    case's own --break) fails the final-draw-day side but not the day-after
    side, while a hypothetical `d >= today - 1 day` would fail the reverse.
    Pinned across every game in GAMES too, since DRAW_DAYS differs per game
    and `daily` draws every day - a defect surviving only on a 7-day pattern
    would pass here on lotto or powerball alone.
    """
    for game in GAMES:
        final = expiry.final_draw_date(game, TODAY, 1)
        assert expiry.draws_left(game, TODAY, 1, final) == 1, (
            f"{game}: draws_left is not 1 on the ticket's own final draw day"
        )
        day_after = final + datetime.timedelta(days=1)
        assert expiry.draws_left(game, TODAY, 1, day_after) == 0, (
            f"{game}: draws_left is not 0 the day after the final draw"
        )
    return f"1 on the final draw day, 0 the day after, across {', '.join(GAMES)}"


# 2026-06-01 00:30 SAST is 2026-05-31 22:30 UTC: the first half-hour of the new
# era, and still the old era's date anywhere west of UTC+2.
HANDOVER_PLUS_30_MS = 1780266600000
# The two extremes of the zone range, with their UTC offsets in seconds. SAST
# is 14 hours ahead of the first and 12 behind the second, so at EVERY hour of
# the day at least one of them is on a different date from SAST - which is
# what lets the "today" half fail whenever the case runs. Zones nearer SAST
# (measured: New York, UTC, Tokyo at 12:09 UTC) share its date for most of the
# day and left a local-zone today() green.
FOREIGN_ZONES = (("Etc/GMT+12", -12 * 3600), ("Pacific/Kiritimati", 14 * 3600))


def clock_is_sast_anywhere():
    """INV-64: SMS timestamps and "today" are South African whatever $TZ says.

    LOTTO-0066. Every date used to be the machine's local one, so the calendar
    was right exactly while the machine was on SAST. The case sets $TZ to zones
    either side of SAST and one on it, and asserts the same wall-clock answer
    each time: a ticket bought half an hour into handover day is in the new
    era, and today is the SAST date. FOREIGN_ZONES says why those two zones.

    Each zone is confirmed to have TAKEN before anything is asserted: an
    unknown $TZ name falls back to UTC in silence, and a case running in the
    wrong zone proves nothing while reading as a pass.
    """
    saved = os.environ.get("TZ")
    try:
        for zone, offset in FOREIGN_ZONES:
            os.environ["TZ"] = zone
            time.tzset()
            assert time.localtime().tm_gmtoff == offset, (
                f"TZ={zone} did not take (offset {time.localtime().tm_gmtoff}s); "
                f"is the tz database installed?"
            )
            bought = clock.from_ms(HANDOVER_PLUS_30_MS)
            assert bought == datetime.datetime(2026, 6, 1, 0, 30), (
                f"TZ={zone}: a handover-day SMS reads as {bought}, not 00:30 SAST"
            )
            assert bought >= HANDOVER, f"TZ={zone}: handover-day ticket in the old era"
            want = (datetime.datetime.now(datetime.timezone.utc)
                    + datetime.timedelta(hours=2)).date()
            got = clock.today()
            # A run straddling SAST midnight can see the day change between the
            # two reads; re-read once before calling it a failure.
            if got != want:
                want = (datetime.datetime.now(datetime.timezone.utc)
                        + datetime.timedelta(hours=2)).date()
                got = clock.today()
            assert got == want, f"TZ={zone}: today is {got}, the SAST date is {want}"
    finally:
        if saved is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = saved
        time.tzset()
    return ("handover-day SMS and today both SAST under "
            + ", ".join(z for z, _ in FOREIGN_ZONES))


CASES = [
    ("calendar_matches_history", "INV-49", calendar_matches_history),
    ("expiry_is_pure", "INV-50", expiry_is_pure),
    ("calendar_matches_real_draws", "INV-51", calendar_matches_real_draws),
    ("expired_tickets_are_silent", "INV-52", expired_tickets_are_silent),
    ("notice_is_said_once", "INV-53", notice_is_said_once),
    ("notice_names_nothing_else", "INV-54", notice_names_nothing_else),
    ("state_file_is_pruned", "INV-55", state_file_is_pruned),
    ("unknown_game_is_loud", "INV-56", unknown_game_is_loud),
    ("draws_left_today_boundary", "INV-61", draws_left_today_boundary),
    ("clock_is_sast_anywhere", "INV-64", clock_is_sast_anywhere),
    ("unsaved_state_pauses_warnings", "INV-65", unsaved_state_pauses_warnings),
    ("malformed_ticket_is_named", "INV-66", malformed_ticket_is_named),
    ("huge_draw_count_is_refused", "0127", huge_draw_count_is_refused),
    ("implausible_start_is_refused", "INV-155", implausible_start_is_refused),
    ("tickets_load_from_any_directory", "INV-81", tickets_load_from_any_directory),
    ("sms_quiet_rule", "INV-82", sms_quiet_rule),
    ("sms_quiet_notice_is_fixed", "INV-83", sms_quiet_notice_is_fixed),
    ("phone_wording", "INV-126", phone_wording),
    ("phone_names_no_ticket", "INV-132", phone_names_no_ticket),
    ("unshown_notice_is_not_spent", "INV-182", unshown_notice_is_not_spent),
    ("two_trays_warn_once", "0119", two_trays_warn_once),
    ("tables_share_games", "0119", tables_share_games),
    ("lock_refused_still_warns", "0168", lock_refused_still_warns),
]

BREAKS = {
    "unlisted_draw_day": "calendar_matches_history",
    "impure_expiry": "expiry_is_pure",
    "exclusive_start": "calendar_matches_real_draws",
    "no_lower_bound": "expired_tickets_are_silent",
    "never_records": "notice_is_said_once",
    "notice_names_ref": "notice_names_nothing_else",
    "no_prune": "state_file_is_pruned",
    "swallow_unknown_game": "unknown_game_is_loud",
    "notice_per_unknown_ticket": "unknown_game_is_loud",
    "today_boundary_off_by_one": "draws_left_today_boundary",
    "clock_reads_local_zone": "clock_is_sast_anywhere",
    "write_failure_escapes": "unsaved_state_pauses_warnings",
    "pause_forgotten": "unsaved_state_pauses_warnings",
    "malformed_reads_as_unknown_game": "malformed_ticket_is_named",
    "unbounded_draws": "huge_draw_count_is_refused",
    "unbounded_start": "implausible_start_is_refused",
    "refused_purchase_unsaid": "implausible_start_is_refused",
    "far_draws_read_as_new_game": "implausible_start_is_refused",
    "relative_dump": "tickets_load_from_any_directory",
    "quiet_a_day_late": "sms_quiet_rule",
    "quiet_counts_future_records": "sms_quiet_rule",
    "quiet_ignores_no_record": "sms_quiet_rule",
    "quiet_counts_tickets_only": "sms_quiet_rule",
    "quiet_notice_names_date": "sms_quiet_notice_is_fixed",
    "phone_wording_skipped": "phone_wording",
    "phone_shows_rebuy": "phone_names_no_ticket",
    "unshown_notice_spent": "unshown_notice_is_not_spent",
    "lock_failure_escapes": "lock_refused_still_warns",
}


# Breaks whose collateral is CORRECT, and why each one is.
#
# verify_periods.py and verify_payouts.py scope their breaks to the named case,
# because those patch a FUNCTION and the other cases have no business seeing
# the patched one. Several breaks here are different in kind: they change a
# fact about the WORLD - the draw calendar, where a ticket's window starts -
# and the cases that read that fact SHOULD move with it. Scoping such a
# mutation away from a case that genuinely depends on it would be a weaker
# test, not a stronger one, so the collateral is declared instead.
#
# Measured 2026-09-02 by running every break in the project. The verdict below
# holds this in BOTH directions: an undeclared extra failure is too coarse, and
# a declared one that stops happening is a break that has narrowed.
ALSO_RED = {
    # Lotto gaining a Monday draw is a calendar change. The case checking the
    # table against history and the case checking projected dates against real
    # draws both rest on it.
    "unlisted_draw_day": ["calendar_matches_real_draws"],
    # `start` read as exclusive shifts every projected final draw date, so
    # every case that names one moves with it.
    "exclusive_start": ["notice_names_nothing_else", "draws_left_today_boundary"],
    # With nothing ever recorded there is nothing to prune either - and no
    # write is attempted, so INV-65's failing write never fails (and see the
    # phone collateral below).
    # A swallowed unknown game removes the notice the wording case inspects,
    # and the one INV-65 requires to keep recurring while paused.
    "swallow_unknown_game": ["notice_names_nothing_else",
                             "unsaved_state_pauses_warnings",
                             # A game in one table only must read as unknown;
                             # the swallow is exactly what it must not do.
                             "tables_share_games"],
    # The rule case compares against the notice itself, so changing what the
    # notice says moves that case too. The two phone cases expect evening() to
    # carry the fixed quiet sentence's phone form, which a dated one has none of.
    "quiet_notice_names_date": ["sms_quiet_rule", "phone_wording",
                                "phone_names_no_ticket"],
    # phone_wording expects the re-buy record's save to fail and pause the
    # warnings. Nothing written means nothing fails, so the re-buy notice
    # reaches evening() instead of the paused one.
    "never_records": ["state_file_is_pruned", "unsaved_state_pauses_warnings",
                      "phone_wording", "lock_refused_still_warns"],
    # The same failing save, uncaught: the OSError escapes evening() too.
    "write_failure_escapes": ["phone_wording"],
    # Both phone cases run with no dump and expect the quiet notice; an empty
    # table leaves it in its desktop words, and a rule ignoring a missing
    # record never raises it.
    "phone_wording_skipped": ["phone_names_no_ticket"],
    "quiet_ignores_no_record": ["phone_wording", "phone_names_no_ticket"],
}


def _apply_break(name):
    """Apply one deliberate defect. Most patch production code directly.

    Said plainly rather than implied, as verify_payouts.py does: only
    `notice_per_unknown_ticket` patches expiry_notices()' OUTPUT rather than
    the code path, because emitting one notice per ticket is a shape of the
    loop rather than a value any single function returns.
    """
    if name == "unlisted_draw_day":
        expiry.DRAW_DAYS["lotto"] = {2, 5, 0}          # a Monday Lotto draw
    elif name == "impure_expiry":
        real = expiry.draw_dates

        def peeking(*a, **k):
            open(os.path.join(os.path.dirname(__file__), "..", "expiry.py")).close()
            return real(*a, **k)
        expiry.draw_dates = peeking
        expiry.final_draw_date = lambda g, s, n: peeking(g, s, n)[-1]
    elif name == "exclusive_start":
        real = expiry.draw_dates
        # `start` read as exclusive - the off-by-one §4.1 pins the boundary
        # against, which shifts every projected date.
        expiry.final_draw_date = lambda g, s, n: real(
            g, expiry._as_date(s) + datetime.timedelta(days=1), n)[-1]
    elif name == "no_lower_bound":
        supervise._qualifies = lambda left, ref, warned: (
            left <= supervise.WARN_AT and ref not in warned)
    elif name == "never_records":
        supervise._write_warned = lambda path, records: None
    elif name == "notice_names_ref":
        real = supervise.expiry_notice
        supervise.expiry_notice = lambda g, f, n: real(g, f, n) + f" ({SENTINEL})"
    elif name == "no_prune":
        supervise.PRUNE_DAYS = 100000
    elif name == "swallow_unknown_game":
        real = expiry.draws_left
        # A bare except, written as a default: the ticket is dropped in silence.
        expiry.draws_left = lambda g, s, n, t: (
            real(g, s, n, t) if g in expiry.DRAW_DAYS else 0)

        # Both tables, since LOTTO-0119 reads DISPLAY_NAME too: defaulting only
        # draws_left left that lookup raising, and the break reddened nothing.
        class _Defaulted(dict):
            def __missing__(self, game):
                return game
        expiry.DISPLAY_NAME = _Defaulted(expiry.DISPLAY_NAME)
    elif name == "today_boundary_off_by_one":
        real = expiry.draw_dates
        # `d >= today` read as `d > today`: a draw ON today no longer counts
        # as not-yet-happened, so a ticket loses its final-day warning - the
        # exact mutation LOTTO-0007(r) was filed against.
        expiry.draws_left = lambda g, s, n, t: sum(
            1 for d in real(g, s, n) if d > expiry._as_date(t))
    elif name == "clock_reads_local_zone":
        # The pre-LOTTO-0066 behaviour: the machine's own zone, whatever it is.
        clock.from_ms = lambda ms: datetime.datetime.fromtimestamp(ms / 1000)
        clock.today = datetime.date.today
    elif name == "write_failure_escapes":
        # The catch removed: the OSError reaches the tray's timer slot.
        def unguarded(path, records):
            supervise._write_warned(path, records)
            return True
        supervise._save_or_pause = unguarded
    elif name == "pause_forgotten":
        # Caught but the flag never set, so every call fails and says it again.
        def forgetful(path, records):
            try:
                supervise._write_warned(path, records)
            except OSError:
                return False
            return True
        supervise._save_or_pause = forgetful
    elif name == "malformed_reads_as_unknown_game":
        # The ndraws test dropped: the calendar's ValueError falls to the
        # shared catch and reads as an unrecognised game.
        supervise._malformed = lambda t: False
    elif name == "unbounded_draws":
        # The behaviour before LOTTO-0127: no cap on the parsed draw count.
        import tickets
        tickets.MAX_DRAWS = 10**9
    elif name == "unbounded_start":
        import tickets
        tickets.MAX_START_AHEAD = datetime.timedelta.max
    elif name == "refused_purchase_unsaid":
        supervise.unread_purchases = lambda recs: 0
    elif name == "far_draws_read_as_new_game":
        # The overflow put in with the unknown games' errors.
        real = expiry.draws_left

        def as_value_error(g, s, n, t):
            try:
                return real(g, s, n, t)
            except OverflowError as exc:
                raise ValueError(str(exc)) from exc
        expiry.draws_left = as_value_error
    elif name == "relative_dump":
        # The defect LOTTO-0086 fixed: the path resolves against the working folder.
        supervise.DUMP = "lotto_sms_raw.txt"
    elif name == "quiet_a_day_late":
        supervise.SMS_QUIET_DAYS = 15
    elif name == "quiet_counts_future_records":
        real_newest = supervise.newest_record_date

        def counts_future(today, path="lotto_sms_raw.txt"):
            return real_newest(datetime.date.max, path)
        supervise.newest_record_date = counts_future
    elif name == "quiet_ignores_no_record":
        real = supervise.sms_is_quiet
        supervise.sms_is_quiet = lambda newest, today: (
            newest is not None and real(newest, today))
    elif name == "quiet_counts_tickets_only":
        def tickets_only(today, path):
            days = [t.bought.date() for t in load(path) if t.bought.date() <= today]
            return max(days, default=None)
        supervise.newest_record_date = tickets_only
    elif name == "quiet_notice_names_date":
        real = supervise.sms_quiet_notices
        supervise.sms_quiet_notices = lambda today, path=None: [
            f"{body} Last seen {today}." for body in real(today, path)]
    elif name == "lock_failure_escapes":
        # flock()'s own refusal left to escape, as only the open was guarded.
        import contextlib
        real = supervise._warn_lock

        @contextlib.contextmanager
        def unguarded_lock(path):
            with tempfile.TemporaryFile() as fh:
                supervise.fcntl.flock(fh, supervise.fcntl.LOCK_EX)
            with real(path):
                yield
        supervise._warn_lock = unguarded_lock
    elif name == "phone_wording_skipped":
        # A desktop notice with no phone form: the table left empty.
        import android_entry
        android_entry.PHONE_WORDING = {}
    elif name == "phone_shows_rebuy":
        # The re-buy notice passed through as the desktop words it.
        import android_entry
        def passes_rebuy(today_iso: str = TODAY.isoformat(), can_show: bool = True):
            if not can_show:
                return []
            today = datetime.date.fromisoformat(today_iso)
            return [android_entry.phone(n) for n in
                    supervise.expiry_notices(today) + supervise.sms_quiet_notices(today)]
        android_entry.evening = passes_rebuy
    elif name == "unshown_notice_spent":
        # The notices made, and so recorded, before anyone asks if they show.
        import android_entry
        real = android_entry.evening

        def spends(today_iso=None, can_show=True):
            made = real(today_iso, True)
            return made if can_show else []
        android_entry.evening = spends
    elif name == "notice_per_unknown_ticket":
        real = supervise.expiry_notices

        def per_ticket(today, tickets=None, state_path=None):
            out = real(today, tickets, state_path)
            if supervise.UNKNOWN_GAME_NOTICE in out:
                extra = sum(1 for t in (tickets or [])
                            if t.game not in expiry.DRAW_DAYS) - 1
                out += [supervise.UNKNOWN_GAME_NOTICE] * max(0, extra)
            return out
        supervise.expiry_notices = per_ticket


def main(argv):
    if "--list" in argv:
        for name, inv, _ in CASES:
            print(f"{inv}  {name}")
        print("\nbreaks:")
        for b, case in sorted(BREAKS.items()):
            print(f"  --break {b:26} -> {case} must FAIL")
        return 0

    broken = None
    for i, a in enumerate(argv):
        if a == "--break":
            broken = argv[i + 1]
            if broken not in BREAKS:
                print(f"unknown break {broken!r}; --list shows them")
                return 2
            _apply_break(broken)
            print(f"BREAK {broken}: {BREAKS[broken]} must FAIL\n")

    failed = []
    for name, inv, fn in CASES:
        try:
            detail = fn()
            print(f"  {inv}  {name:28} PASS  {detail}")
        except Exception as e:  # noqa: BLE001 - report the case, keep going
            failed.append(name)
            print(f"  {inv}  {name:28} FAIL  {e}")

    for d in _TEMP_DIRS:
        shutil.rmtree(d, ignore_errors=True)
    _TEMP_DIRS.clear()

    print()
    if broken:
        want = BREAKS[broken]
        # EXACTLY the cases this break is DECLARED to redden - the named one
        # plus whatever ALSO_RED says is legitimate collateral for it.
        expected = sorted({want, *ALSO_RED.get(broken, [])})
        if sorted(failed) == expected:
            print(f"RED-TEST OK: {' + '.join(expected)} failed "
                  f"under --break {broken}")
            return 0
        extra = sorted(set(failed) - set(expected))
        missing = sorted(set(expected) - set(failed))
        if extra:
            print(f"RED-TEST TOO COARSE: {broken} also reddened {extra}, "
                  f"which ALSO_RED does not declare")
        if missing:
            print(f"RED-TEST NARROWED: {broken} no longer reddens {missing}")
        return 1
    if failed:
        print(f"{len(failed)} of {len(CASES)} FAILED: {', '.join(failed)}")
        return 1
    print(f"all {len(CASES)} cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
