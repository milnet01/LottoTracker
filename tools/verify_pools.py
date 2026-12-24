#!/usr/bin/env python3
"""LOTTO-0009 INV-7 and INV-11: every ticket's price resolves to real tiers,
and a ticket checkable in one pool is never reported as wholly uncheckable.

A PLUS game cannot be bought alone - each tier draws separately for its own
prize pool - so a ticket's price per board per draw is the running sum of the
tiers it bought. That makes the price a complete statement of what was bought,
where the printed game name states only the top tier and, after the 2026-06-01
handover, not even that.

The price table below is transcribed independently rather than imported from
tickets.py. This check exists to catch a wrong derivation there, and importing
the thing under test makes the check agree with the bug -- the same lesson
verify_coverage.py already carries about history.scorable().

Two failures it must catch, both silent otherwise:

  1. the operator changes a board price, so prices match no tier and every
     affected ticket quietly reverts to name-only scoring
  2. the uncheckable report is written per ticket again, so the 11 Daily Lotto
     Plus tickets are declared uncheckable in the same run that scores their
     Daily Lotto entries

Counts move as messages arrive; what this asserts is the zero-terms and the
exit code. The name/price disagreement figure is reported, not asserted: it is
a property of the bank's wording, not of this code. It is split by era because
a post-handover disagreement means something different -- the bank stopped
printing the tier at all, so the name cannot state it even in principle.
"""

import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import check  # noqa: E402
import clock  # noqa: E402
import history  # noqa: E402
import results  # noqa: E402
from check import uncheckable_report  # noqa: E402
from history import all_draws  # noqa: E402
from tickets import GAME_MAP, load  # noqa: E402
from verify_coverage import covers_hole  # noqa: E402

DUMP = os.path.join(os.path.dirname(__file__), "..", "lotto_sms_raw.txt")

HANDOVER = datetime(2026, 6, 1)

# CUMULATIVE cost per board per draw, in whole cents: what a ticket topping out
# at that tier was charged. Not the per-tier increment -- conflating the two
# prices a R10.00 Lotto ticket at R22.50. Cheapest tier first.
CUMULATIVE = {
    ("lotto", "ithuba"): [(0, 100, 500), (1, 101, 750), (2, 102, 1000)],
    ("lotto", "sizekhaya"): [(0, 100, 500), (1, 101, 750), (2, 102, 1000)],
    ("powerball", "ithuba"): [(0, 100, 500), (1, 101, 750)],
    ("powerball", "sizekhaya"): [(0, 100, 1000), (1, 101, 1500)],
    ("daily", "ithuba"): [(0, 100, 300), (1, 101, 450)],
    ("daily", "sizekhaya"): [(0, 100, 300)],  # Daily Lotto Plus was withdrawn
}


# This file's OWN copy of how many numbers one line holds, the PowerBall
# counted (LOTTO-0001 INV-67). Not tickets.LINE_SIZE and not Ticket.oversized:
# both are the thing under test, and reading either would agree with a
# regression in it. parse() expands a Multiplay board into six-number lines, so
# a stored Lotto board over six is one it left whole as too big to expand.
OWN_LINE_SIZE = {"lotto": 6, "powerball": 6, "daily": 5}


def oversized(ticket):
    """Whether any board is too big for one line of its game, from the boards.

    A board's size is its mains plus its separately stored PowerBall, so a
    seven-number PowerBall board reads as seven, never six (LOTTO-0009 s7).
    """
    limit = OWN_LINE_SIZE.get(ticket.game)
    return limit is not None and any(
        len(b[1]) + (b[2] is not None) > limit for b in ticket.boards
    )


def short(ticket):
    """Whether any board holds fewer numbers than one line (LOTTO-0001 INV-191)."""
    limit = OWN_LINE_SIZE.get(ticket.game)
    return limit is not None and any(
        len(b[1]) + (b[2] is not None) < limit for b in ticket.boards
    )


def price_counts(tickets):
    """-> (unresolved, oversized), the two figures the summary line prints.

    An oversized ticket is left out of `unresolved` (LOTTO-0009 INV-7, the
    user's decision of 2026-10-15): its price per line is unknown, so it
    normally matches no tier, and no price row could fix that without
    inventing one. It is counted apart instead, whether or not its price
    resolves, and nothing asserts that count - the page says why it cannot be
    checked.
    """
    over = [t for t in tickets if oversized(t)]
    unresolved = [
        t for t in tickets
        if not oversized(t)
        and expected_pools(t.game, t.bought, t.cost, len(t.boards), t.ndraws) is None
    ]
    return len(unresolved), len(over)


def expected_pools(game, bought, cost, paid_lines, ndraws):
    """The pools this price paid for, or None when it matches no tier."""
    tiers = CUMULATIVE[(game, "sizekhaya" if bought >= HANDOVER else "ithuba")]
    if not paid_lines:
        return None
    unit, remainder = divmod(round(cost * 100), paid_lines * ndraws)
    if remainder:
        return None  # not an exact multiple: never round onto a valid tier
    for i, (_, _, total) in enumerate(tiers):
        if total == unit:
            return [(pf, pool) for pf, pool, _ in tiers[: i + 1]]
    return None


def dump_facts():
    """{ticket ref: (printed game name, purchase datetime)}, read from the dump.

    Both are re-read here rather than taken from the parsed Ticket, because on
    this ticket both are the thing under test: `plus_flag` is the top tier the
    PRICE paid for, which the name cross-checks, and `bought` is what selects
    the era. Reading the parser's own answer for either would agree with a
    regression instead of catching it.
    """
    out = {}
    if not os.path.exists(DUMP):
        return out
    raw = open(DUMP, errors="replace").read()
    for row in re.split(r"^Row: \d+ address=", raw, flags=re.M)[1:]:
        if not (m := re.match(r"([^,]*), date=(\d+), body=(.*)", row, re.S)):
            continue
        body = m.group(3).strip()
        head = re.search(
            r"Played R[\d,.]+ ([A-Za-z0-9 ]+?)(?: for \d+ draw\(?s?\)?)?\s*$",
            body.split("\n")[0].strip(),
        )
        ref = re.search(r"Ref:(VAS\d+)", body)
        if head and ref:
            bought = clock.from_ms(int(m.group(2)))
            out[ref.group(1)] = (head.group(1).strip().lower(), bought)
    return out


def reaches(ticket, plus_flag):
    """Whether any source reaches back to this entry's first draw.

    Recomputed here rather than imported from history.scorable(): the report
    under test is built on that predicate, so importing it would let a
    regressed one pass this check as well. The size rule included: an
    oversized ticket is unscorable in every pool (LOTTO-0001 INV-67), and so
    is one with no board line (INV-165) or a short one (INV-191). So is an entry covering a draw no
    source could read (INV-166), by verify_coverage.py's own rule.
    """
    if oversized(ticket) or short(ticket) or not ticket.boards:
        return False
    rows = all_draws(ticket.game, plus_flag)
    holes = history._holes.get((ticket.game, plus_flag), ())
    return (bool(rows) and ticket.start.strftime("%Y-%m-%d") >= rows[0]["date"]
            and not covers_hole(ticket, rows, holes))


def gap_report_faults(tickets, counts):
    """INV-11 -> (partly checkable tickets, what the report says wrongly).

    Both lists are worked out here from reaches(), then the report's own must
    name the same tickets: one left out is as wrong as one put in the other.
    """
    want = {"partly": [], "wholly": []}
    for t in tickets:
        reached = [reaches(t, pf) for pf, _ in t.pools]
        if not all(reached):
            want["partly" if any(reached) else "wholly"].append(t)
    faults = []
    for kind, mine in want.items():
        theirs = counts[kind]
        faults += [f"{t.ref}: {kind} uncheckable, and not reported so"
                   for t in mine if t not in theirs]
        faults += [f"{t.ref}: reported {kind} uncheckable, and is not"
                   for t in theirs if t not in mine]
    return want["partly"], faults


def unreached_pools(tickets):
    """The pools a readable ticket was entered in and no ticket's draws reach.

    A pool that loses its draws leaves the sweep of live pools, so without
    this nothing would say its divisions went unchecked.
    """
    entered = {(t.game, pf, pool) for t in tickets
               if t.boards and not oversized(t) and not short(t)
               for pf, pool in t.pools}
    return sorted(entered - {(t.game, pf, pool) for t in tickets
                             for pf, pool in t.pools if reaches(t, pf)})


# The Lotto divisions the probes below treat as the current set, and the
# archive page they read: Division 8 spelled as a plain "2", as all three Lotto
# pools' sampled pages spell it.
_LOTTO_TIERS = ((6, False), (5, True), (5, False), (4, True), (4, False),
                (3, True), (3, False), (2, True))
GAP_PROBE_COUNT = 8


def division_gap_probes():
    """INV-31's and INV-121's probes; returns how many were blind.

    Each runs on stub tables - the current set, the archive page, the feed's
    oldest division list - never the live feed (LOTTO-0130). Built from the
    real paying_combinations() after the memo was cleared, they fetched again,
    so a feed outage ended the whole run in a traceback.

    The two-names arm is not a hypothetical: all three Lotto pools
    sample a page whose bottom row reads "2" rather than "2 + Bonus", and
    both spellings are Division 8 (each page states "eight prize divisions"
    and carries eight rows). Read as a distinct "Match 2" division it would
    report a gap on every Lotto pool, which is not what happened: what that
    row paid is check.plain_two_pays()'s question (INV-79).
    """
    healthy = {check.api_label("lotto", h, s): f"DIV {i}"
               for i, (h, s) in enumerate(_LOTTO_TIERS, 1)}
    page = {check.site_label("lotto", h, s): 1.0 for h, s in _LOTTO_TIERS
            if (h, s) != (2, True)}
    page[check.site_label("lotto", 2, False)] = 1.0
    real = (check.paying_combinations, check.all_draws, check.payouts,
            check.divisions)
    blind = 0

    def current(drop=None):
        def pays(g, pf=0, pid=100):
            return {k: v for k, v in healthy.items() if k != drop}
        return pays

    try:
        check.all_draws = lambda *a, **k: [
            {"date": "2026-05-30", "source": "archive", "issue": None},
            {"date": "2026-06-03", "source": "api", "issue": 1}]
        check.payouts = lambda *a, **k: page
        check.divisions = lambda *a, **k: [
            {"matches": lbl, "winLevelName": lbl} for lbl in healthy]

        # INV-31, both arms, because each fails in the opposite direction and
        # only one of them is caught by the live half.
        gap_probes = [
            # A division the current set genuinely cannot name, in a pool
            # whose archive pages do carry it. Must be reported.
            ("a genuinely retired division", "MATCH 3 + BONUS", ["MATCH 3 + BONUS"]),
            # The plain "2" key when the current set carries neither reading
            # of it: no reading places it, so it is a real gap and must NOT be
            # swallowed by the two-names rule.
            ("the plain key when neither reading exists", "MATCH 2 + BONUS", ["MATCH 2"]),
            # The converse, and the arm that guards the live result: with the
            # whole set nothing may be reported, or every run cries wolf.
            ("a healthy pool", None, []),
            # A division whose row spells it in a way no label builds.
            ("a row in words", None, ["Three plus Bonus"]),
            # The page's "3" row is not another name for "3 + Bonus": check()
            # drops its winners, so it is reported.
            ("a plain row whose Bonus row is gone", "MATCH 3", ["MATCH 3"]),
        ]
        whole = dict(page)
        for name, drop, want in gap_probes:
            page.clear()
            page.update(whole)
            if name == "a row in words":
                page["Three plus Bonus"] = page.pop("3 + Bonus")
            elif drop == "MATCH 3":
                del page["3 + Bonus"]
            check.paying_combinations = current(drop)
            check._retired.clear()
            if (got := check.retired_divisions("lotto", 0, 100)) != want:
                print(f"  RETIRED PROBE WRONG, {name}: expected {want}, got {got}")
                blind += 1

        # INV-121: a division the newest draw no longer names is reported; a
        # healthy pool reports nothing.
        for name, drop, want in [("a dropped feed division", "MATCH 3", ["MATCH 3"]),
                                 ("a healthy pool", None, [])]:
            check.paying_combinations = current(drop)
            check._drifted.clear()
            if (got := check.drifted_divisions("lotto", 0, 100)) != want:
                print(f"  DRIFT PROBE WRONG, {name}: expected {want}, got {got}")
                blind += 1
        # An empty division list names nothing; it must raise, not read clean.
        check.divisions = lambda *a, **k: []
        check._drifted.clear()
        try:
            check.drifted_divisions("lotto", 0, 100)
            print("  SILENT on an empty feed division list")
            blind += 1
        except RuntimeError:
            pass
    finally:
        (check.paying_combinations, check.all_draws, check.payouts,
         check.divisions) = real
        check._retired.clear()
        check._drifted.clear()
    return blind


def _forget_answers():
    """Drop every memo of a results answer, so the next question is asked anew."""
    history._feed.clear()
    check._paying.clear()
    results._divisions_cache.clear()


def main(argv=()):
    tickets = load()
    facts = dump_facts()
    bad = 0
    disagree = {"pre": 0, "post": 0}

    # An anti-vacuity floor for the ERA check below, which is guarded by
    # `bought is not None` - and `bought` comes from dump_facts(), a SECOND
    # reader of the dump format with its own split and its own copy of the head
    # regex, against tickets.py::rows()' "the dump format's ONE reader" rule.
    # If that regex ever misses - which is the very event the era check exists
    # for - every comparison is skipped, `disagree` stays at zero, and the
    # summary reports "0 name/price disagreements" and exits 0. A run that
    # checked nothing would be byte-identical to a healthy one. This file
    # already floors its other sweeps the same way.
    if len(facts) < len(tickets):
        print(f"  FACTS GAP: dump_facts() resolved {len(facts)} of "
              f"{len(tickets)} tickets, so the era and name checks below are "
              f"skipped for the rest")
        bad += 1

    for t in tickets:
        name, bought = facts.get(t.ref, (None, None))
        # The era decides the tier table, so a parser that stopped reading the
        # SMS timestamp - falling back to the first DRAW date, which is 1-4
        # days later on most tickets - would price a handover-week ticket in
        # the wrong era. Compared against the dump, not against itself.
        if bought is not None and bought != t.bought:
            print(f"  ERA {t.ref}: parser has {t.bought}, dump says {bought}")
            bad += 1

        if oversized(t):
            continue  # counted apart by price_counts(); never priced (INV-7)
        want = expected_pools(t.game, t.bought, t.cost, len(t.boards), t.ndraws)
        if want is None:
            print(
                f"  UNRESOLVED {t.ref}: {t.game} priced over {len(t.boards)} "
                f"line(s) x {t.ndraws} draw(s) matches no tier total"
            )
            bad += 1
            continue
        if t.pools != want:
            print(f"  POOLS {t.ref}: parser says {t.pools}, price says {want}")
            bad += 1
        elif not t.resolved:
            # The right pools reached by the wrong road: a fallback that
            # happens to agree still means the price did not resolve.
            print(f"  UNFLAGGED {t.ref}: pools correct but reported unresolved")
            bad += 1

        named = GAME_MAP.get(name or "")
        if named and named[1] != want[-1][0]:
            disagree["post" if t.bought >= HANDOVER else "pre"] += 1

    entries = sum(len(t.pools) for t in tickets)
    unresolved, n_over = price_counts(tickets)
    print(
        f"{len(tickets)} tickets, {entries} entries, {unresolved} unresolved, "
        f"{disagree['pre'] + disagree['post']} name/price disagreements "
        f"({disagree['pre']} pre-handover, {disagree['post']} post-handover)"
        + (f", {n_over} oversized (not priced)" if n_over else "")
    )

    if "--era-audit" in argv:
        # Why the era comes from the purchase moment rather than Ticket.start:
        # most tickets are bought days before their first draw, so the two
        # readings can straddle a price change. They agree on every ticket in
        # the dump today, which makes this a latent boundary case, not a live
        # miscount - and this is what says so.
        lag = [
            (t.start.date() - t.bought.date()).days
            for t in tickets
            if t.start.date() != t.bought.date()
        ]
        differ = sum(
            1 for t in tickets
            if (t.bought >= HANDOVER) != (t.start >= HANDOVER)
        )
        # Reported as a difference with its signed range, not as "later": the
        # comparison is an inequality, and a negative day count would mean a
        # start date BEFORE the purchase, which is a different anomaly.
        span = f" (by {min(lag)} to {max(lag)} days)" if lag else ""
        print(
            f"era audit: {len(lag)} of {len(tickets)} tickets have a start date "
            f"differing from the purchase date{span}, {differ} where the two "
            f"readings select different eras"
        )

    # INV-11, asserted against check.py's actual report rather than against the
    # derivation: a ticket with one checkable pool and one uncheckable one must
    # be reported as partly uncheckable and still scored on the rest.
    _, counts = uncheckable_report(tickets)
    partly, faults = gap_report_faults(tickets, counts)
    for fault in faults:
        print(f"  GAP REPORT {fault}")
    # And a floor for this sweep, because `wrong` cannot be non-empty unless
    # `partly` is. The known population is the Daily Lotto Plus tickets older
    # than that pool's first listed draw (LOTTO-0085) - so a GAME_MAP or parse()
    # regression that drops them (LOTTO-0031's exact shape, a rebranded name
    # parsing to None) empties `partly`, and this
    # whole INV-11 sweep reports zeroes and passes. The detector would be
    # killed by the same event that most needs one.
    if not partly:
        print("  NO PARTLY-UNCHECKABLE TICKETS: the population this sweep "
              "needs is empty, so nothing below was checked")
        bad += 1

    wrong = [t for t in partly if t in counts["wholly"]]
    # NOTE: `double` cannot fire against the current implementation -
    # check.uncheckable_report() builds `partly` and `wholly` as complementary
    # comprehensions over one list, so their intersection is empty by
    # construction. Kept because it costs nothing and would catch a rewrite
    # that made them independent; recorded so it is not mistaken for cover.
    double = [t for t in counts["wholly"] if t in counts["partly"]]
    for t in wrong:
        print(f"  WHOLLY {t.ref}: checkable in one pool, reported as excluded")
    for t in double:
        print(f"  DOUBLE-COUNTED {t.ref}: reported both wholly and partly")

    print(
        f"{len(partly)} partly-uncheckable tickets, {len(wrong)} reported as "
        f"wholly uncheckable, {len(double)} double-counted"
        + (f", {len(faults)} misreported" if faults else "")
    )

    # INV-22 (LOTTO-0007a): a known win whose price cannot be looked up must
    # RAISE, never price as R0.00. check.py::amount() is called only after the
    # combination matched a paying division, so there is no "did not win"
    # answer for it to return - an empty or unrecognised division table means
    # the source could not be read, and R0.00 for that is indistinguishable
    # from a real losing line in every consumer, the page included.
    #
    # Driven with doubles rather than against real data on purpose: today all
    # 67 archive draws parse and no win prices at R0.00 (measured 2026-08-02),
    # so real data cannot exercise this at all. That is exactly why it needs a
    # case - the failure arrives the day a payout page changes shape.
    unpriceable = 0
    real_payouts, real_divisions = check.payouts, check.divisions

    class _T:
        game = "lotto"

    archive = {"date": "2025-03-01", "issue": None, "source": "archive"}
    api = {"date": "2026-07-01", "issue": 2500, "source": "api"}
    probes = [
        ("archive payout page unparseable", lambda: {}, None, archive),
        ("archive table lacks the won label", lambda: {"6": 1.0}, None, archive),
        ("API division table empty", None, lambda: [], api),
        ("API table lacks the won label", None,
         lambda: [{"matches": "MATCH 6", "winAmount": 100}], api),
    ]
    try:
        for name, pay, div, draw in probes:
            check.payouts = (lambda *a, **k: pay()) if pay else real_payouts
            check.divisions = (lambda *a, **k: div()) if div else real_divisions
            try:
                got = check.amount(_T(), 0, 100, draw, 5, True)
                print(f"  PRICED A BLIND WIN at R{got:,.2f}: {name}")
                unpriceable += 1
            except RuntimeError:
                pass
        # The converse, and it must not be broken by the guard: a division the
        # source DOES carry and states as zero is a real answer, not a gap.
        check.payouts, check.divisions = lambda *a, **k: {"5 + Bonus": 0.0}, real_divisions
        if check.amount(_T(), 0, 100, archive, 5, True) != 0.0:
            print("  a division the source states as R0.00 no longer prices as 0.0")
            unpriceable += 1
    finally:
        check.payouts, check.divisions = real_payouts, real_divisions

    print(f"unpriceable-win guard: {len(probes)} blind-lookup probes, {unpriceable} mispriced")

    # LOTTO-0027: every division the feed publishes must be REACHABLE by a
    # label check.py can build. check()'s pay gate is a string join --
    # `if api_label(...) not in pays: continue` -- so a division this project
    # can never name is one whose wins are all scored as losses, silently.
    # Not hypothetical: the feed pays "MATCH 5 + PowerBall" and "MATCH
    # PowerBall", api_label() built "MATCH 5 + PB" and "MATCH 0 + PB", and 53
    # PowerBall wins read as losses until this case was written.
    #
    # The direction is the whole check and must not be reversed: every FEED
    # division must be constructible. The converse is false -- for Daily Lotto
    # api_label() builds "MATCH 0" and "MATCH 1" while its published divisions
    # start at two matches, and "MATCH 0" is unpublished on every game.
    # ("MATCH 6" is NOT the example to reach for: mains caps daily at five, so
    # that label is never built for it in the first place.)
    #
    # Live pools only, derived from the tickets rather than listed here. daily/1
    # is one since LOTTO-0085, its divisions read from its archive page: its
    # "feed pays" below means that page.
    unreachable = vacuous = 0
    mains = {"lotto": 6, "powerball": 5, "daily": 5}
    pools = sorted(
        {(t.game, pf, pool) for t in tickets for pf, pool in t.pools if reaches(t, pf)}
    )
    # Anti-vacuity floor, the same shape INV-3 and INV-6 carry. The pool set is
    # derived, so a partial archive shrinks what is checked without failing,
    # and every division in an EMPTY division set is trivially reachable -- so
    # a feed that returned no divisions at all would report 0 unreachable and
    # pass. Both are asserted rather than left to the printed count, which §7
    # of the spec has already demoted to a non-asserted figure.
    if not pools:
        print("  NO LIVE POOLS: nothing was checked for division-label reach")
        vacuous += 1
    for game, plus_flag, pool_id in unreached_pools(tickets):
        print(f"  NO DRAWS {game}/{plus_flag} pool {pool_id}: tickets were entered "
              f"in it and no draw reaches one, so it is not swept")
        vacuous += 1
    # The checks above filled the memos, from the recording in a replayed run,
    # and live() cannot reach past a memo.
    _forget_answers()
    for game, plus_flag, pool_id in pools:
        # (False, True) only where match() can report a special hit at all.
        # Derived here rather than imported from check.buildable_labels(), for
        # the reason the header gives about the price table: that function is
        # what decides whether the runtime raise fires, so importing it would
        # let a domain widened by mistake pass this check as well. A domain
        # narrowed by mistake shows up the other way, as a raise below on a
        # healthy pool.
        buildable = {
            check.api_label(game, hits, special)
            for hits in range(mains[game] + 1)
            for special in ((False, True) if game in ("lotto", "powerball") else (False,))
        }
        try:
            # Always the live site, even in a replayed run (LOTTO-0132, the
            # user's decision of 2026-11-28): this compares the code with what
            # the feed publishes today, and a recording could never see the
            # feed change.
            with results.live():
                published = check.paying_combinations(game, plus_flag, pool_id)
        except RuntimeError as exc:
            # INV-26's runtime half got there first, which is the design. It is
            # reported rather than allowed to abort, so the remaining pools are
            # still swept and the exit code stays the signal. Tagged by what
            # happened rather than by which raise it was: the other one a live
            # pool can hit is "no recent draw", which is also a pool that could
            # not be swept, and the message below names which it was.
            print(f"  RAISED {game}/{plus_flag} pool {pool_id}: {exc}")
            unreachable += 1
            continue
        if not published:
            print(
                f"  NO DIVISIONS {game}/{plus_flag} pool {pool_id}: the division "
                f"table is empty, so reach passes over nothing"
            )
            vacuous += 1
        for label in published:
            if label not in buildable:
                print(
                    f"  UNREACHABLE {game}/{plus_flag} pool {pool_id}: the feed pays "
                    f"{label!r}, which no label this project builds can equal"
                )
                unreachable += 1
    _forget_answers()  # the checks below read the recording again
    print(
        f"division-label reach: {len(pools)} live pools, {unreachable} unreachable "
        f"divisions, {vacuous} vacuous"
    )

    # INV-26's runtime half (LOTTO-0026 step 2): paying_combinations() must
    # refuse a division table it cannot fully name, rather than returning one
    # with a hole in it. The sweep above only sees the pools the dump reaches,
    # and only when someone runs this; the raise covers whatever pool a scoring
    # run touches, in the run that would otherwise have mis-scored it.
    #
    # Driven with doubles for the same reason the unpriceable-win probes above
    # are: the live feed is healthy, so real data cannot exercise any of it.
    unguarded = 0
    real_draws, real_divs = check.feed_rows, check.divisions
    reach_probes = [
        # The state that actually shipped until 2026-08-03: api_label() built
        # "MATCH 5 + PB" against a feed paying "MATCH 5 + PowerBall", and 53
        # wins read as losses (LOTTO-0027). Read from the feed's side here.
        ("powerball pays a division this project cannot name",
         "powerball", ["MATCH 5 + PB"], True),
        # The converse, which must NOT raise: the direction is one-way, and a
        # feed publishing fewer divisions than api_label() can build is the
        # normal case, not a grammar move. Reversing this raises on every pool.
        ("lotto publishes a subset of the buildable labels",
         "lotto", ["MATCH 6", "MATCH 5 + BONUS", "MATCH 3"], False),
        # The domain bound. The same string is buildable for powerball and not
        # for daily, because match() never reports a special hit for daily.
        ("daily pays a division outside its own domain",
         "daily", ["MATCH 3 + POWERBALL"], True),
    ]
    try:
        for name, game, labels, want_raise in reach_probes:
            # The double has to carry every field paying_combinations reads.
            # It selects the pool by winPoolName - the one selector history.py
            # also uses - so a row without that key is not a feed row.
            check.feed_rows = lambda *a, _g=game, **k: [
                {"winPoolName": check.POOL_NAMES[(_g, 0)],
                 "plusFlag": 0, "wagerIssue": 1}
            ]
            check.divisions = lambda *a, **k: [
                {"matches": lbl, "winLevelName": lbl} for lbl in labels
            ]
            check._paying.clear()  # the answer is memoised per pool
            try:
                check.paying_combinations(game, 0, 100)
                raised = False
            except RuntimeError:
                raised = True
            if raised != want_raise:
                print(f"  {'NO RAISE' if want_raise else 'FALSE RAISE'}: {name}")
                unguarded += 1
    finally:
        check.feed_rows, check.divisions = real_draws, real_divs
        check._paying.clear()

    print(
        f"unnameable-division guard: {len(reach_probes)} probes, "
        f"{unguarded} unguarded"
    )

    # LOTTO-0117, ADR-0010: the feed's newest row may be a draw not yet held,
    # with an empty division table. The drawn row before it answers; with no
    # table anywhere the pool raises. Never {} - that scores every line lost.
    undrawn = 0
    tables = {2: [], 1: [{"matches": "MATCH 6", "winLevelName": "DIV 1"}]}
    try:
        check.feed_rows = lambda *a, **k: [
            {"winPoolName": check.POOL_NAMES[("lotto", 0)], "plusFlag": 0, "wagerIssue": i}
            for i in (2, 1)]
        check.divisions = lambda _g, issue, *a, **k: tables[issue]
        check._paying.clear()
        try:
            if check.paying_combinations("lotto", 0, 100) != {"MATCH 6": "DIV 1"}:
                print("  the drawn row's divisions were not used")
                undrawn += 1
        except RuntimeError as e:
            print(f"  RAISED where the drawn row answers: {e}")
            undrawn += 1
        tables[1] = []
        check._paying.clear()
        try:
            got = check.paying_combinations("lotto", 0, 100)
            print(f"  NO RAISE with no division table anywhere: {got!r}")
            undrawn += 1
        except RuntimeError:
            pass
    finally:
        check.feed_rows, check.divisions = real_draws, real_divs
        check._paying.clear()
    unguarded += undrawn
    print(f"undrawn-row guard: 2 probes, {undrawn} unguarded")

    # ADR-0014: the same refusal for a pool whose divisions come from a page. And
    # the bypass must stay declared: a pool the feed dropped by RENAME has no rows
    # either, and it must still raise (ADR-0010) rather than read old pages.
    real_all, real_payouts = check.all_draws, check.payouts
    page_probes = [
        ("a page with no prize rows", ("daily", 1, 101), {}, True),
        ("a page with a division it cannot name", ("daily", 1, 101),
         {"5": 1.0, "2 + Star": 2.0}, True),
        ("a page with a gap in its divisions", ("daily", 1, 101),
         {"4": 3.0, "3": 2.0, "2": 1.0}, True),
        ("a page with a gap lower down", ("daily", 1, 101),
         {"5": 9.0, "4": 3.0, "2": 1.0}, True),
        ("a good page", ("daily", 1, 101),
         {"5": 9.0, "4": 3.0, "3": 2.0, "2": 1.0}, False),
        ("a good page, lowest match first", ("daily", 1, 101),
         {"2": 1.0, "3": 2.0, "4": 3.0, "5": 9.0}, False),
        ("a feed pool with no rows, with draws in the archive", ("lotto", 2, 102),
         {"3": 1.0}, True),
    ]
    named_wrong = 0
    try:
        check.all_draws = lambda *a: [{"date": "2026-05-31", "source": "archive"}]
        check.feed_rows = lambda *a, **k: []
        for name, (game, plus_flag, pool_id), page, want_raise in page_probes:
            check.payouts = lambda *a, _p=page: _p
            check._paying.clear()
            try:
                got = check.paying_combinations(game, plus_flag, pool_id)
            except RuntimeError:
                got = None
            if (got is None) != want_raise or (
                got is not None and got.get(check.api_label(game, 2, False)) != "DIV 4"
            ):
                print(f"  PAGE PROBE WRONG: {name}")
                named_wrong += 1
    finally:
        check.all_draws, check.payouts = real_all, real_payouts
        check.feed_rows = real_draws
        check._paying.clear()
    print(f"archive-page divisions: {len(page_probes)} probes, {named_wrong} wrong")

    # INV-31 (LOTTO-0023): the reach check above asks whether every division
    # the feed publishes TODAY can be named. This asks the same question of the
    # era that ended - a division the archive era paid and the current set does
    # not carry drops every one of its winners at check()'s pay gate, one step
    # before INV-22's money path can refuse.
    #
    # Live half first: no pool may currently carry such a gap. It passes today
    # (measured 2026-08-12: six pools, none), which is exactly why the probes
    # below exist - a check that can only ever print zero proves nothing about
    # whether it can still see.
    stale = 0
    for game, plus_flag, pool_id in pools:
        if gone := check.retired_divisions(game, plus_flag, pool_id):
            print(
                f"  RETIRED DIVISION {game}/{plus_flag} pool {pool_id}: archive "
                f"draws paid {', '.join(repr(g) for g in gone)}, which the "
                f"current set does not name - those wins are scored as losses"
            )
            stale += 1

    # INV-121 (LOTTO-0105 (c)): INV-31's question for the FEED era. The newest
    # draw sets what pays; a division the pool's oldest feed draw paid and the
    # newest does not name would drop its winners the same way. Live half
    # first (measured 2026-11-21: none).
    drifted = 0
    for game, plus_flag, pool_id in pools:
        if gone := check.drifted_divisions(game, plus_flag, pool_id):
            print(
                f"  DRIFTED DIVISION {game}/{plus_flag} pool {pool_id}: the "
                f"feed's oldest draw paid {', '.join(repr(g) for g in gone)}, "
                f"which the current set does not name"
            )
            drifted += 1
    stale += drifted
    # Both live halves pass today, which is exactly why the probes exist: a
    # check that can only ever print zero proves nothing about whether it can
    # still see.
    blind = division_gap_probes()
    print(f"retired and drifted divisions: {len(pools)} live pools, {stale} "
          f"carrying a gap, {GAP_PROBE_COUNT} probes, {blind} blind")

    return (
        0
        if bad == 0
        and not faults
        and not wrong
        and not double
        and not unpriceable
        and not unreachable
        and not vacuous
        and not unguarded
        and not named_wrong
        and not stale
        and not blind
        else 1
    )


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
