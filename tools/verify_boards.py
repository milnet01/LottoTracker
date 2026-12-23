#!/usr/bin/env python3
"""LOTTO-0007 (d): a board too big for one line is never scored as one, and a
ticket with no board line at all is never read as a loss (LOTTO-0172).

    python3 tools/verify_boards.py            # every case
    python3 tools/verify_boards.py --list
    python3 tools/verify_boards.py --break oversized_misfiled   # RED-TEST: must FAIL

Locks LOTTO-0001 INV-67 (parse, gate, report), INV-165 and INV-155's over-long numbers, LOTTO-0002 INV-68 (the entry's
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

import os
import sys
from datetime import datetime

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
    bad = {"320-digit amount": _sms("9" * 320, "Powerball", PB_SIX[2]),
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


CASES = [
    ("oversized_not_scored", "INV-67", oversized_not_scored),
    ("huge_multiplay_is_not_expanded", "INV-67", huge_multiplay_is_not_expanded),
    ("overlong_numbers_are_refused", "INV-155", overlong_numbers_are_refused),
    ("odd_board_counted_first", "INV-67", odd_board_counted_first),
    ("oversized_not_unresolved", "INV-7", oversized_not_unresolved),
    ("odd_board_is_named", "INV-68", odd_board_is_named),
    ("early_reason_reads_as_a_date", "INV-68", early_reason_reads_as_a_date),
    ("boardless_not_checkable", "INV-165", boardless_not_checkable),
]

ACTIVE_CASE = None  # set by main(); a break fires only in its own case

BREAKS = {
    "oversized_scored_as_line": "oversized_not_scored",
    "multiplay_limit_raised": "huge_multiplay_is_not_expanded",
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
