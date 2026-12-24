#!/usr/bin/env python3
"""LOTTO-0007 (d): a board too big for one line is never scored as one, and a
ticket with no board line at all, or with a draw nothing could read, is never
read as a loss (LOTTO-0172).

    python3 tools/verify_boards.py            # every case
    python3 tools/verify_boards.py --list
    python3 tools/verify_boards.py --break oversized_misfiled   # RED-TEST: must FAIL

Locks LOTTO-0001 INV-67 (parse, gate, report), INV-165 to INV-167, INV-191,
INV-192 and INV-155's over-long numbers, LOTTO-0002 INV-68 (the entry's
reason and the banner) and LOTTO-0009 INV-7's oversized half (price_counts()).
One line holds six numbers on PowerBall, the PowerBall counted, and five on
Daily Lotto; a Lotto board over six is Multiplay, and is oversized only past
tickets.MAX_MULTIPLAY numbers, where expanding it would fill the memory.

CI lane: it reads neither the dump nor the archive. Its fixtures are
synthetic, carry only the sentinel reference, and its draw record is a seeded
history._cache - check.py imports all_draws by name, so patching
history.all_draws would not reach it. One draw per pool on the fixtures' start
date, so a normal ticket is scorable and only the size rule can make an entry
unscorable: that is what makes each case test the rule it names.

The dump holds no oversized board (measured 2026-10-15), so nothing on the
local lane exercises this rule; these fixtures are the only cover it has.

The breaks patch production functions, never their output, and each fires
only inside the case it names (verify_payouts.py's ACTIVE_CASE rule). This
item is greenfield, so the breaks are what make every case observed red.
"""

import contextlib
import io
import os
import subprocess
import re
import sys
import tempfile
import time
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

import check  # noqa: E402
import history  # noqa: E402
import page  # noqa: E402
import serve  # noqa: E402
import tickets  # noqa: E402
import verify_coverage  # noqa: E402
import verify_pools  # noqa: E402

SENTINEL = "VAS00000000000"
# The SMS's printed date is impossible (1970, before the lottery), because
# verify_privacy.py reports a fixture date a real SMS carries; BOUGHT, which
# no pattern reads, keeps the real era that prices the boards.
START = "1970-01-01"
BOUGHT = datetime(2020, 1, 1)   # the Ithuba era: R5.00 a PowerBall line

# One draw per pool on the fixtures' start date, every pool the fixtures enter.
_ROW = {"date": START, "main": [1, 2, 3, 4, 5, 6], "special": 7,
        "issue": None, "source": "stub"}
_STUB = {(g, pf): [dict(_ROW)] for g, pfs in
         (("lotto", (0, 1, 2)), ("powerball", (0, 1)), ("daily", (0, 1)))
         for pf in pfs}

# The pinned wording (LOTTO-0002 s4.5): the reason, and the banner's bit.
REASON = "board A: more numbers than one line of this game holds"
BANNER = "on a ticket whose board holds more numbers than one line of its game"


def _sms(price, name, board):
    return (f"Standard Bank: Played R{price} {name} for 1 draw(s)\n"
            f"Date 01/01/1970 to 01/01/1970\nA: {board}\nRef:{SENTINEL}.")


def _parse(price, name, board):
    t = tickets.parse(_sms(price, name, board), BOUGHT)
    assert t is not None, f"fixture did not parse: {name} {board}"
    return t


PB_SEVEN = ("5.00", "Powerball", "01 02 03 04 05 06 07")      # 6 mains + PB
PB_SIX = ("5.00", "Powerball", "01 02 03 04 05 06")           # 5 mains + PB
DAILY_SIX = ("3.00", "Daily Lotto", "01 02 03 04 05 06")
LOTTO_SEVEN = ("35.00", "Lotto", "01 02 03 04 05 06 07")      # Multiplay, 7 lines


def oversized_not_scored():
    for fx, want in ((PB_SEVEN, ["A"]), (DAILY_SIX, ["A"]),
                     (PB_SIX, []), (LOTTO_SEVEN, [])):
        t = _parse(*fx)
        assert t.oversized == want, f"{fx[1]} {fx[2]!r}: oversized {t.oversized}, want {want}"
        flags = {pf: history.scorable(t, pf) for pf, _ in t.pools}
        if want:
            assert not any(flags.values()), f"{fx[1]} {fx[2]!r} scorable: {flags}"
        else:
            assert all(flags.values()), f"{fx[1]} {fx[2]!r} not scorable: {flags}"
    return "7-number PowerBall and 6-number Daily unscorable; 6-number PowerBall and Multiplay scorable"


def huge_multiplay_is_not_expanded():
    """A Lotto board past the Multiplay limit adds no lines and is not checkable.

    Never a bigger board here than one over the limit: with the limit broken it
    is really expanded, and 55 numbers would take the machine's memory.
    """
    def numbers(n):
        return " ".join(f"{i:02d}" for i in range(1, n + 1))
    # Written out, not read from tickets.MAX_MULTIPLAY, which is under test.
    over = _parse("35.00", "Lotto", numbers(21))
    assert len(over.boards) == 1, f"21 numbers became {len(over.boards)} boards"
    assert over.oversized == ["A"], f"21 numbers: oversized {over.oversized}"
    assert not history.scorable(over, 0), "a 21-number Lotto ticket is scorable"
    assert verify_pools.oversized(over), "verify_pools' own copy calls it one line"
    reason = serve.entry_reason(over, [{"date": "1969-01-01"}])
    assert reason == REASON, f"entry_reason {reason!r}, want {REASON!r}"
    full = _parse("35.00", "Lotto", numbers(20))
    assert len(full.boards) == 38760 and full.oversized == [], \
        f"20 numbers: {len(full.boards)} boards, oversized {full.oversized}"
    assert not verify_pools.oversized(full), "verify_pools' own copy refuses 20 numbers"
    return "21 numbers: one board, not checkable; 20 numbers: 38,760 lines"


def overlong_numbers_are_refused():
    """INV-155: an amount or a ball too long to be one is refused and counted,
    never raised out of the parsers, which would lose every other ticket."""
    def answer(fn, *args):
        try:
            return fn(*args)
        except Exception as exc:  # noqa: BLE001 - raising is what is under test
            raise AssertionError(f"{fn.__name__}() raised {type(exc).__name__}") from exc

    good = _sms("5.00", "Powerball", PB_SIX[2])
    bad = {"100-digit amount": _sms("9" * 100, "Powerball", PB_SIX[2]),
           "320-digit amount": _sms("9" * 320, "Powerball", PB_SIX[2]),
           "4,400-digit ball": _sms("5.00", "Powerball", "1" * 4400 + " 02 03 04 05 06"),
           "3-digit ball": _sms("5.00", "Powerball", "123 02 03 04 05 06")}
    for what, body in bad.items():
        got = answer(tickets.parse, body, BOUGHT)
        assert got is None, f"{what}: parsed as a ticket"
    counted = tickets.unread_purchases(
        [("x", BOUGHT, b) for b in (good, "not a purchase", *bad.values())])
    assert counted == len(bad), f"{counted} refused purchases counted, want {len(bad)}"
    paid = "winnings of R{} for ticket ref: " + SENTINEL
    assert answer(tickets.parse_payout, paid.format("9" * 320)) is None, \
        "a 320-digit payout parsed"
    top = answer(tickets.parse_payout, paid.format("999,999,999.99"))
    assert top is not None and top.cents == 99999999999, "R999,999,999.99 was not read"
    return "over-long amount and balls refused and counted; R999,999,999.99 read"


def multiplay_lines_are_bounded_per_ticket():
    """INV-67: Multiplay boards that together make more lines than one board may
    are all left whole, and the ticket is not checkable.

    Two boards only: with the limit broken they are really expanded."""
    def numbers(n):
        return " ".join(f"{i:02d}" for i in range(1, n + 1))
    many = _parse("35.00", "Lotto", f"{numbers(20)}\nB: {numbers(20)}\nC: {numbers(6)}")
    assert [len(b[1]) for b in many.boards] == [20, 20, 6], \
        f"two 20-number boards became {len(many.boards)} lines"
    assert many.oversized == ["A", "B"], f"oversized {many.oversized}"
    assert not history.scorable(many, 0), "the ticket is scorable"
    assert verify_pools.oversized(many), "verify_pools' own copy calls it readable"
    few = _parse("35.00", "Lotto", f"{numbers(10)}\nB: {numbers(10)}\nC: {numbers(6)}")
    assert len(few.boards) == 421 and few.oversized == [], \
        f"two 10-number boards: {len(few.boards)} lines, oversized {few.oversized}"
    return "two 20-number boards left whole; two of 10 numbers make 421 lines with a plain one"


def crafted_message_costs_little():
    """INV-155: a message built to make the patterns retry is read at once.

    Processor time, so a busy machine cannot fail it. Each text took the
    unbounded patterns about a second, never much more."""
    def spent(fn, body):
        began = time.process_time()
        assert fn(body) is None, f"{fn.__name__}() read a crafted message"
        return time.process_time() - began
    for fn, body in ((tickets.parse, "Played R1 " * 120 + " " * 1200 + "!"),
                     (tickets.parse_payout, "winnings of R" + "1" * 12000)):
        took = spent(fn, body)
        assert took < 0.2, f"{fn.__name__}(): {took:.2f} s for {len(body)} characters"
    # Too long to read, but a purchase: said, not lost.
    padded = "x" * 200 + " " + _sms("5.00", "Powerball Plus", PB_SIX[2])
    trailing = _sms("5.00", "Lotto", "01 02 03 04 05 06").replace(" for 1", " " * 200 + "for 1")
    other = "x" * 200 + " Played R5.00 Chess"
    for body in (padded, trailing):
        assert tickets.parse(body, BOUGHT) is None, "an over-long first line was read"
    counted = tickets.unread_purchases([("x", BOUGHT, b) for b in (padded, trailing, other)])
    assert counted == 2, f"{counted} over-long purchases counted, want 2"
    return "two crafted messages cost nothing; two over-long purchases counted"


def odd_board_counted_first():
    over = [_parse(*PB_SEVEN), _parse(*DAILY_SIX)]
    lines, counts = check.uncheckable_report(over)
    n = counts["entries"]
    got = (counts["odd_board"], counts["too_old"], counts["no_pool"])
    assert got == (n, 0, 0), f"odd_board/too_old/no_pool {got}, want ({n}, 0, 0)"
    assert any("more numbers than one line of its game" in ln for ln in lines), \
        f"report does not name the reason: {lines!r}"
    return f"all {n} entries odd_board, none too_old or no_pool"


def oversized_not_unresolved():
    tk = [_parse("35.00", "Powerball", PB_SEVEN[2]),   # matches no tier
          _parse(*PB_SEVEN),                          # resolves by coincidence
          _parse(*PB_SIX)]                            # an ordinary ticket
    got = verify_pools.price_counts(tk)
    assert got == (0, 2), f"price_counts {got}, want (0, 2)"
    return "(unresolved 0, oversized 2)"


def odd_board_is_named():
    t = _parse(*PB_SEVEN)
    early = [{"date": "2019-01-01"}]     # carried pool, reaches back: no other reason
    for rows, why in ((early, "carried pool"), ([], "uncarried pool")):
        got = serve.entry_reason(t, rows)
        assert got == REASON, f"{why}: entry_reason {got!r}, want {REASON!r}"
    u = {"entries": 3, "uncheckable": 2, "odd_board": 2, "too_old": 0,
         "no_pool": 0, "wholly": 1, "partly": 0}
    html = page._uncheckable_banner(u)
    assert f"2 are {BANNER}" in html, f"banner lacks the reason and its count: {html!r}"
    assert "nothing exists" not in html, "banner still says nothing exists to score them"
    return "reason pinned in both pools; banner names it with its count"


def early_reason_reads_as_a_date():
    """The too-old reason names its earliest draw the way the page writes dates
    ("1 Jan 2099"), not as a serial number (LOTTO-0105 (d))."""
    t = _parse(*PB_SIX)
    got = serve.entry_reason(t, [{"date": "2099-01-01"}])
    assert got == "predates all draw data for this pool (earliest 1 Jan 2099)", \
        f"entry_reason {got!r}"
    return "earliest draw written 1 Jan 2099"


def boardless_not_checkable():
    """INV-165: a ticket whose board lines were all reworded is not checkable,
    with its own reason everywhere one is given, never a scored loss."""
    t = tickets.parse(_sms("5.00", "Lotto", "01 02 03 04 05 06").replace(
        "A: ", "Board one "), BOUGHT)
    assert t is not None and t.boards == [], "the reworded message is not the fixture"
    assert not history.scorable(t, 0), "a ticket with no boards is scorable"
    assert history.covered(t, 0) == [], "a ticket with no boards covers a draw"
    known = history.all_draws("lotto", 0)
    assert verify_coverage.not_checkable(t, known), "verify_coverage's own rule scores it"
    assert not verify_pools.reaches(t, 0), "verify_pools' own rule scores it"
    paid = tickets.Payout(t.ref, 500, datetime(1970, 1, 2))
    got = check.reconcile([t], [], [paid])[0]
    assert (got["computed_cents"], got["category"]) == (None, "unscored"), \
        f"reconcile() says {got['computed_cents']!r}, {got['category']}"
    lines, counts = check.uncheckable_report([t])
    split = {k: counts.get(k) for k in ("no_board", "odd_board", "too_old", "no_pool")}
    assert split == {"no_board": 1, "odd_board": 0, "too_old": 0, "no_pool": 0}, \
        f"the report counts it as {split}"
    assert any("no board line this app can read" in ln for ln in lines), \
        f"report does not name the reason: {lines!r}"
    for rows in (known, []):
        reason = serve.entry_reason(t, rows)
        assert reason == "no board line in the ticket's message could be read", \
            f"entry_reason {reason!r}"
    html = page._uncheckable_banner({**counts, "wholly": 1, "partly": 0})
    assert "1 is on a ticket whose message has no board line" in html, \
        f"banner lacks the reason and its count: {html!r}"
    return "not checkable, with its own reason in the report, the entry and the banner"


def short_board_not_checkable():
    """INV-191: a ticket with a board too short for one line is not checkable,
    with its own reason everywhere one is given, never a loss or a made-up win."""
    whole = "01 02 03 04 05 06"
    for price, name, board, labels in (
            ("5.00", "Lotto", "01 02 03", ["A"]),
            ("5.00", "Powerball", "01 02 03 04 07", ["A"]),   # the last main read as PB
            ("3.00", "Daily Lotto", "01 02 03 04", ["A"]),
            ("10.00", "Lotto", f"{whole}\nB: 01 02 03 04 05", ["B"]),
            ("5.00", "Lotto", whole, []), PB_SIX + ([],),
            ("3.00", "Daily Lotto", "01 02 03 04 05", [])):
        t = _parse(price, name, board)
        ok = {pf: history.scorable(t, pf) for pf, _ in t.pools}
        assert set(ok.values()) == {not labels}, f"{name} {board!r}: scorable {ok}"
        assert t.short_boards == labels, f"{name} {board!r}: short {t.short_boards}"
        known = history.all_draws(t.game, 0)
        assert verify_coverage.not_checkable(t, known) == bool(labels), \
            f"{name} {board!r}: verify_coverage's own rule disagrees"
        assert verify_pools.reaches(t, 0) == (not labels), \
            f"{name} {board!r}: verify_pools' own rule disagrees"
    t = _parse("5.00", "Lotto", "01 02 03")
    got = check.reconcile([t], [], [tickets.Payout(t.ref, 500, datetime(1970, 1, 2))])[0]
    assert (got["computed_cents"], got["category"]) == (None, "unscored"), \
        f"reconcile() says {got['computed_cents']!r}, {got['category']}"
    lines, counts = check.uncheckable_report([t, _parse(*PB_SEVEN)])
    split = {k: counts[k] for k in ("short_board", "odd_board", "no_board", "too_old",
                                    "no_pool", "unread_draw")}
    want = {**dict.fromkeys(split, 0), "short_board": 1, "odd_board": 1}
    assert split == want, f"the report counts them as {split}"
    assert any("fewer numbers than one line of its game" in ln for ln in lines), \
        f"report does not name the reason: {lines!r}"
    for rows in (history.all_draws("lotto", 0), []):
        reason = serve.entry_reason(t, rows)
        assert reason == "board A: fewer numbers than one line of this game holds", \
            f"entry_reason {reason!r}"
    html = page._uncheckable_banner({**counts, "wholly": 2, "partly": 0})
    assert "1 is on a ticket whose board holds fewer numbers than one line" in html, \
        f"banner lacks the reason and its count: {html!r}"
    return "4 short tickets not checkable, 3 whole ones scorable, the reason said"


# A break of check.py's own script, as (text, what replaces it), or None.
_SCRIPT_BREAK = None


def _run_check(bodies):
    """-> (exit code, output) of `python3 check.py` over an invented dump."""
    code = ("import sys; sys.path.insert(0, sys.argv[1]); "
            "src = open(sys.argv[1] + '/check.py', encoding='utf-8').read(); "
            "old, new = sys.argv[2:4]; assert old in src; "
            "exec(compile(src.replace(old, new), 'check.py', 'exec'))")
    with tempfile.TemporaryDirectory() as tmp:
        with open(os.path.join(tmp, "lotto_sms_raw.txt"), "w", encoding="utf-8") as fh:
            fh.write("".join(f"Row: {i} address=STDBANK, date={1577829600000 + i}, "
                             f"body={body}\n" for i, body in enumerate(bodies)))
        got = subprocess.run(
            [sys.executable, "-c", code, os.path.abspath(os.path.join(HERE, "..")),
             *(_SCRIPT_BREAK or ("", ""))],
            capture_output=True, text=True, timeout=60, cwd=tmp,
            env={**os.environ, "LOTTO_DATA_DIR": tmp, "XDG_CONFIG_HOME": tmp})
    return got.returncode, got.stdout + got.stderr


def terminal_says_nothing_was_read():
    """INV-155, INV-192: check.py names the purchases it could not read, and
    over messages that hold no ticket it prints no win count and no total."""
    refused = _sms("5.00", "Powerball", "123 02 03 04 05 06")
    for bodies, unread in ((["Your account balance is low."], None),
                           ([refused], "1 PURCHASE MESSAGE COULD"),
                           ([refused, refused + " "], "2 PURCHASE MESSAGES COULD")):
        code, out = _run_check(bodies)
        for bad in ("winning lines", "R0.00", "lifetime", "Traceback"):
            assert bad not in out, f"{bad!r} printed over no ticket: {out!r}"
        assert "NOT zero wins" in out and code == 1, f"exit {code}: {out!r}"
        assert (unread in out if unread else "PURCHASE" not in out), \
            f"unread purchases not said: {out!r}"
    return "no total over three dumps with no ticket; 1 and 2 unread purchases named"


def _one_pool_undrawn():
    """A Daily Lotto ticket in two pools, one with no draws, and a PowerBall one."""
    both = _parse("4.50", "Daily Lotto Plus", "01 02 03 04 05")
    assert [pf for pf, _ in both.pools] == [0, 1], f"entered pools {both.pools}"
    return both, _parse(*PB_SIX)


def gap_report_is_exact():
    """INV-11: a ticket checkable in one pool only is reported as partly
    uncheckable, and verify_pools' own comparison says when it is not."""
    both, whole = _one_pool_undrawn()
    kept = history._cache["daily", 1]
    history._cache["daily", 1] = []
    try:
        tk = [both, whole, _parse(*PB_SEVEN)]
        _lines, counts = check.uncheckable_report(tk)
        partly, faults = verify_pools.gap_report_faults(tk, counts)
    finally:
        history._cache["daily", 1] = kept
    assert partly == [both], f"{len(partly)} partly checkable tickets, want 1"
    assert not faults, f"the report is wrong: {faults}"
    assert counts["partly"] == [both], f"{len(counts['partly'])} reported partly, want 1"
    return "one ticket partly uncheckable, one wholly, one neither"


def lost_pool_is_named():
    """verify_pools names a pool tickets were entered in that has no draws,
    where dropping it from the sweep would check less and pass."""
    tk = list(_one_pool_undrawn())
    assert verify_pools.unreached_pools(tk) == [], "a pool with draws is called lost"
    kept = history._cache["powerball", 0]
    history._cache["powerball", 0] = []
    try:
        got = verify_pools.unreached_pools([*tk, _parse(*DAILY_SIX)])
    finally:
        history._cache["powerball", 0] = kept
    assert [g[:2] for g in got] == [("powerball", 0)], f"lost pools: {got}"
    return "a pool that lost its draws is named, a healthy one is not"


def _daily_row(day, numbers="1 2 3 4 5", when=None):
    return {"winPoolName": "DAILY LOTTO", "wagerIssue": str(9000 + day),
            "winNumList": numbers.split(),
            "drawTime": when or f"2099-01-{day:02d}T19:00:00Z"}


# Newest first, as the feed is. Dates no real ticket carries.
_HOLED_FEED = [
    _daily_row(10, "1 2 3"),                      # today: half published
    _daily_row(9),
    _daily_row(8, ""),                            # listed, never held
    _daily_row(7, when="7 January"),              # drawn, its date unreadable
    _daily_row(6),
    _daily_row(5, "1 2 3 4"),                     # drawn, a number missing
    _daily_row(4),
    _daily_row(3, "1 2 3 4 x"),                   # unreadable, the archive holds it
    _daily_row(2),
    _daily_row(1),
]


@contextlib.contextmanager
def daily_feed(rows, archive=()):
    """history over a stand-in Daily Lotto feed and archive, on 2099-01-10."""
    saved = (history.api_draws, history.archive_pools, history.clock.today,
             dict(history._cache))
    history._cache.clear()
    history._feed.clear()
    history._holes.clear()
    history.api_draws = lambda _game, _count=10, page=1: rows if page == 1 else []
    held = {f"2099-01-{day:02d}": {"main": [1, 2, 3, 4, 5], "special": None}
            for day in archive}
    history.archive_pools = lambda: {"daily:0": held, "daily:1": held}
    history.clock.today = lambda: date(2099, 1, 10)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            history.all_draws("daily", 0)
        yield
    finally:
        history.api_draws, history.archive_pools, history.clock.today = saved[:3]
        history._cache.clear()
        history._feed.clear()
        history._holes.clear()
        history._cache.update(saved[3])


def _daily(day, ndraws):
    start = datetime(2099, 1, day)
    return tickets.Ticket("daily", 0, 100, start, ndraws,
                          [("A", [1, 2, 3, 4, 5], None)], SENTINEL, 3.0,
                          [(0, 100)], start, True)


def unread_draw_not_skipped():
    """INV-166: an entry whose run of draws includes a past one that could not
    be read is not checkable, and never moves on to the draw after it."""
    with daily_feed(_HOLED_FEED, archive=(3,)):
        known = history.all_draws("daily", 0)
        holes = history._holes[("daily", 0)]
        # (first day, draws) -> the days covered, or None for not checkable.
        for (day, n), want in {
                (4, 1): [4], (4, 2): None, (5, 1): None, (2, 2): [2, 3],
                (6, 1): [6], (6, 2): None, (7, 1): None,
                (8, 1): [9],               # a draw never held is still passed over
                (9, 2): [9], (10, 1): []}.items():
            t = _daily(day, n)
            got = ([int(d["date"][-2:]) for d in history.covered(t, 0)]
                   if history.scorable(t, 0) else None)
            assert got == want, f"{n} draws from day {day}: covers {got}, want {want}"
        # The two copies of the rule agree on every run, not only on those.
        for day in range(1, 11):
            for n in range(1, 11):
                t = _daily(day, n)
                own = verify_coverage.not_checkable(t, known, holes)
                assert own != history.scorable(t, 0) and own != verify_pools.reaches(t, 0), \
                    f"{n} draws from day {day}: verify_coverage's own rule says {own}"
        t = _daily(5, 1)
        lines, counts = check.uncheckable_report([t])
        split = {k: counts[k] for k in ("unread_draw", "too_old", "no_pool", "no_board")}
        assert split == {"unread_draw": 1, "too_old": 0, "no_pool": 0, "no_board": 0}, \
            f"the report counts it as {split}"
        assert any("a draw whose result could not be read" in ln for ln in lines), \
            f"report does not name the reason: {lines!r}"
        entries, _drawn, _spend = serve._entries_and_spend([t], [])
        assert (entries[0]["won_cents"], entries[0]["reason"]) == (
            None, "the result of a draw it covers could not be read"), \
            f"the entry reads {entries[0]['won_cents']!r}, {entries[0]['reason']!r}"
        html = page._uncheckable_banner({**counts, "wholly": 1, "partly": 0})
        assert "1 covers a draw whose result could not be read" in html, \
            f"banner lacks the reason and its count: {html!r}"
    return "10 runs of draws, and both copies of the rule over 100"


def archive_waits_for_the_feed():
    """INV-167: a draw only the archive holds, newer than the feed's newest, is
    still to come. An older one fills a gap in the feed, and so does one whose
    feed row has no usable draw number."""
    feed = [_daily_row(8), dict(_daily_row(7), wagerIssue="1/../x"),
            dict(_daily_row(6), wagerIssue=None), _daily_row(4),
            dict(_daily_row(2), winPoolName="DAILY LOTTO PLUS")]
    with daily_feed(feed, archive=(1, 5, 7, 9)):
        got = {int(d["date"][-2:]): d["source"] for d in history.all_draws("daily", 0)}
        want = {1: "archive", 4: "api", 5: "archive", 7: "archive", 8: "api"}
        assert got == want, f"the draws are {got}, want {want}"
        holes = [int(h[-2:]) for h in history._holes[("daily", 0)]]
        assert holes == [6], f"the unread draws are {holes}, want [6]"
        t = _daily(9, 1)
        assert history.scorable(t, 0) and history.covered(t, 0) == [], \
            "a ticket for the archive's newest draw is not simply waiting"
        # ADR-0014: the feed row of a pool the archive owns is never read.
        plus = {int(d["date"][-2:]): d["source"] for d in history.all_draws("daily", 1)}
        assert plus == dict.fromkeys((1, 5, 7, 9), "archive"), f"daily/1 holds {plus}"
    return "newest archive draw waits, older ones fill in, a bad draw number is refused"


def gap_draw_is_not_the_old_era():
    """INV-31, INV-79: an archive draw filling a gap in the feed's era is never
    read by the rules of the era before the handover."""
    old, gap = "2026-05-30", "2099-01-05"
    asked = []

    def page_of(_game, _plus_flag, day):
        asked.append(day)
        return {"3": 1.0}
    real = check.all_draws, check.payouts, check.paying_combinations
    check.all_draws = lambda *_a: [
        {"date": d, "source": "archive", "issue": None} for d in (old, gap)]
    check.payouts = page_of
    check.paying_combinations = lambda *_a: {"MATCH 3": "DIV 7"}
    check._retired.clear()
    try:
        assert check.retired_divisions("lotto") == [], "a division reads as retired"
        assert asked == [old], f"the old era was sampled from {asked}"
        assert not check.plain_two_pays(
            "lotto", 0, {"date": gap, "issue": None}, 2, False), "two mains paid"
        assert asked == [old], "a page of the feed's era was asked about two mains"
    finally:
        check.all_draws, check.payouts, check.paying_combinations = real
        check._retired.clear()
    return "the old era is sampled before the handover only"


CASES = [
    ("oversized_not_scored", "INV-67", oversized_not_scored),
    ("huge_multiplay_is_not_expanded", "INV-67", huge_multiplay_is_not_expanded),
    ("multiplay_lines_are_bounded_per_ticket", "INV-67",
     multiplay_lines_are_bounded_per_ticket),
    ("overlong_numbers_are_refused", "INV-155", overlong_numbers_are_refused),
    ("crafted_message_costs_little", "INV-155", crafted_message_costs_little),
    ("odd_board_counted_first", "INV-67", odd_board_counted_first),
    ("oversized_not_unresolved", "INV-7", oversized_not_unresolved),
    ("odd_board_is_named", "INV-68", odd_board_is_named),
    ("early_reason_reads_as_a_date", "INV-68", early_reason_reads_as_a_date),
    ("boardless_not_checkable", "INV-165", boardless_not_checkable),
    ("short_board_not_checkable", "INV-191", short_board_not_checkable),
    ("terminal_says_nothing_was_read", "INV-192", terminal_says_nothing_was_read),
    ("gap_report_is_exact", "INV-11", gap_report_is_exact),
    ("lost_pool_is_named", "INV-26", lost_pool_is_named),
    ("unread_draw_not_skipped", "INV-166", unread_draw_not_skipped),
    ("archive_waits_for_the_feed", "INV-167", archive_waits_for_the_feed),
    ("gap_draw_is_not_the_old_era", "INV-31", gap_draw_is_not_the_old_era),
]

ACTIVE_CASE = None  # set by main(); a break fires only in its own case

BREAKS = {
    "oversized_scored_as_line": "oversized_not_scored",
    "multiplay_limit_raised": "huge_multiplay_is_not_expanded",
    "ticket_lines_unbounded": "multiplay_lines_are_bounded_per_ticket",
    "unbounded_head": "crafted_message_costs_little",
    "unbounded_payout_amount": "crafted_message_costs_little",
    "overlong_purchase_unsaid": "crafted_message_costs_little",
    "unbounded_amount": "overlong_numbers_are_refused",
    "unbounded_ball": "overlong_numbers_are_refused",
    "refused_not_counted": "overlong_numbers_are_refused",
    "oversized_misfiled": "odd_board_counted_first",
    "oversized_counted_unresolved": "oversized_not_unresolved",
    "odd_board_unnamed": "odd_board_is_named",
    "odd_board_not_in_banner": "odd_board_is_named",
    "pool_before_board": "odd_board_is_named",
    "reason_iso_date": "early_reason_reads_as_a_date",
    "boardless_scored": "boardless_not_checkable",
    "boardless_misfiled": "boardless_not_checkable",
    "boardless_unnamed": "boardless_not_checkable",
    "short_board_scored": "short_board_not_checkable",
    "short_board_misfiled": "short_board_not_checkable",
    "short_board_unnamed": "short_board_not_checkable",
    "totals_over_no_ticket": "terminal_says_nothing_was_read",
    "terminal_unread_unsaid": "terminal_says_nothing_was_read",
    "partly_unreported": "gap_report_is_exact",
    "lost_pool_unsaid": "lost_pool_is_named",
    "hole_slid_over": "unread_draw_not_skipped",
    "undated_row_unmarked": "unread_draw_not_skipped",
    "unread_draw_misfiled": "unread_draw_not_skipped",
    "archive_ahead_scored": "archive_waits_for_the_feed",
    "draw_number_unchecked": "archive_waits_for_the_feed",
    "archive_pool_reads_feed": "archive_waits_for_the_feed",
    "era_read_from_source": "gap_draw_is_not_the_old_era",
}


def _apply_break(name):
    """Patch one production function, live only while its own case runs."""
    def scoped(real, broken):
        return lambda *a: (broken if ACTIVE_CASE == BREAKS[name] else real)(*a)

    if name == "oversized_scored_as_line":
        real = tickets.parse

        def broken_parse(body, bought=None):   # parse() stops recording the label
            t = real(body, bought)
            if t is not None:
                t.oversized = []
            return t
        tickets.parse = scoped(real, broken_parse)
    elif name == "multiplay_limit_raised":
        tickets.MAX_MULTIPLAY = 21           # one more, never unbounded
        tickets.MAX_MULTIPLAY_LINES = 54264  # what 21 numbers make
    elif name == "ticket_lines_unbounded":
        tickets.MAX_MULTIPLAY_LINES = 10**9
    elif name == "unbounded_head":
        tickets.MAX_HEAD_CHARS = 10**6
    elif name == "unbounded_payout_amount":
        tickets.PAYOUT = re.compile(
            r"winnings of R([\d,]+\.?\d*) for ticket ref:\s*(VAS\d+)", re.I)
    elif name == "overlong_purchase_unsaid":
        tickets._overlong_purchase = lambda body: False
    elif name == "unbounded_amount":
        tickets.MAX_AMOUNT_CHARS = 10**6
    elif name == "unbounded_ball":
        tickets.MAX_BALL_DIGITS = 10**6
    elif name == "refused_not_counted":
        tickets.unread_purchases = lambda recs: 0
    elif name == "oversized_misfiled":
        real = check.uncheckable_report

        def broken_report(tk):               # the odd_board split dropped
            lines, counts = real(tk)
            counts["too_old"] += counts["odd_board"]
            counts["odd_board"] = 0
            return [ln for ln in lines if "one line of its game" not in ln], counts
        check.uncheckable_report = scoped(real, broken_report)
    elif name == "oversized_counted_unresolved":
        verify_pools.oversized = scoped(verify_pools.oversized, lambda t: False)
    elif name in ("odd_board_unnamed", "pool_before_board"):
        real = serve.entry_reason

        def broken_reason(ticket, rows):
            if name == "pool_before_board" and not rows:
                return "no results source carries this pool"
            if name == "odd_board_unnamed" and getattr(ticket, "oversized", None):
                if not rows:
                    return "no results source carries this pool"
                return None if ticket.start.strftime("%Y-%m-%d") >= rows[0]["date"] \
                    else "predates all draw data for this pool"
            return real(ticket, rows)
        serve.entry_reason = scoped(real, broken_reason)
    elif name == "reason_iso_date":
        real = serve.entry_reason

        def iso_reason(ticket, rows):        # the earliest date left as stored
            got = real(ticket, rows)
            if got and got.startswith("predates") and rows:
                return f"predates all draw data for this pool (earliest {rows[0]['date']})"
            return got
        serve.entry_reason = scoped(real, iso_reason)
    elif name == "boardless_scored":
        real = history.scorable

        def by_draws_alone(ticket, plus_flag):   # the missing boards ignored
            return real(ticket, plus_flag) or not ticket.boards
        history.scorable = scoped(real, by_draws_alone)
    elif name == "boardless_misfiled":
        real = check.uncheckable_report

        def blames_archive(tk):
            lines, counts = real(tk)
            return lines, {**counts, "too_old": counts["no_board"], "no_board": 0}
        check.uncheckable_report = scoped(real, blames_archive)
    elif name == "boardless_unnamed":
        real = serve.entry_reason
        serve.entry_reason = scoped(
            real, lambda t, rows: real(t, rows) if t.boards else None)
    elif name == "short_board_scored":
        tickets.FULL_LINE = dict.fromkeys(tickets.FULL_LINE, 0)
    elif name == "short_board_misfiled":
        real = check.uncheckable_report

        def blames_draws(tk):
            lines, counts = real(tk)
            return lines, {**counts, "unread_draw": counts["short_board"], "short_board": 0}
        check.uncheckable_report = scoped(real, blames_draws)
    elif name == "short_board_unnamed":
        real = serve.entry_reason
        serve.entry_reason = scoped(
            real, lambda t, rows: None if t.short_boards else real(t, rows))
    elif name in ("totals_over_no_ticket", "terminal_unread_unsaid"):
        global _SCRIPT_BREAK
        _SCRIPT_BREAK = {
            "totals_over_no_ticket": ("        raise SystemExit(1)", "        pass"),
            "terminal_unread_unsaid": ("unread := unread_purchases(recs)", "unread := 0"),
        }[name]
    elif name == "partly_unreported":
        real = check.uncheckable_report

        def drops_partly(tk):
            lines, counts = real(tk)
            return lines, {**counts, "partly": []}
        check.uncheckable_report = scoped(real, drops_partly)
    elif name == "lost_pool_unsaid":
        verify_pools.unreached_pools = scoped(verify_pools.unreached_pools, lambda tk: [])
    elif name == "hole_slid_over":
        history.crosses_hole = scoped(history.crosses_hole, lambda t, pf: False)
    elif name == "undated_row_unmarked":
        # Read as a row with no numbers, which marks no hole.
        _HOLED_FEED[3]["winNumList"] = []
    elif name == "unread_draw_misfiled":
        real = check.uncheckable_report

        def blames_age(tk):
            lines, counts = real(tk)
            return lines, {**counts, "too_old": counts["unread_draw"], "unread_draw": 0}
        check.uncheckable_report = scoped(real, blames_age)
    elif name == "archive_ahead_scored":
        history._ahead_of_feed = scoped(history._ahead_of_feed, lambda *_a: [])
    elif name == "draw_number_unchecked":
        history._draw_number = scoped(history._draw_number,
                                      lambda row: str(row["wagerIssue"]))
    elif name == "archive_pool_reads_feed":
        history.ARCHIVE_ONLY = set()
    elif name == "era_read_from_source":
        check.FEED_FROM = "9999-12-31"
    elif name == "odd_board_not_in_banner":
        real = page._uncheckable_banner
        page._uncheckable_banner = scoped(real, lambda u: real({**u, "odd_board": 0}))


def main(argv):
    if "--list" in argv:
        for name, inv, _ in CASES:
            print(f"{inv}  {name}")
        print("\nbreaks:")
        for b, case in sorted(BREAKS.items()):
            print(f"  --break {b:30} -> {case} must FAIL")
        return 0

    broken = None
    for i, a in enumerate(argv):
        if a == "--break":
            broken = argv[i + 1] if i + 1 < len(argv) else None
            if broken not in BREAKS:
                print(f"unknown break {broken!r}; --list shows them")
                return 2
            _apply_break(broken)
            print(f"BREAK {broken}: {BREAKS[broken]} must FAIL\n")

    history._cache.update(_STUB)
    global ACTIVE_CASE
    failed = []
    for name, inv, fn in CASES:
        ACTIVE_CASE = name
        try:
            detail = fn()
            print(f"  {inv}  {name:26} PASS  {detail}")
        except AssertionError as e:
            failed.append(name)
            print(f"  {inv}  {name:26} FAIL  {e}")

    print()
    if broken:
        want = BREAKS[broken]
        if failed == [want]:
            print(f"RED-TEST OK: {want} failed under --break {broken}")
            return 0
        if want in failed:
            others = [f for f in failed if f != want]
            print(f"RED-TEST TOO COARSE: {broken} also reddened {others}")
            return 1
        print(f"RED-TEST FAILED: {want} still passes under --break {broken}")
        return 1
    if failed:
        print(f"{len(failed)} of {len(CASES)} FAILED: {', '.join(failed)}")
        return 1
    print(f"all {len(CASES)} cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
