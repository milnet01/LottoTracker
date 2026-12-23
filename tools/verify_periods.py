#!/usr/bin/env python3
"""LOTTO-0036 INV-57..INV-60 and INV-71: cost against winnings, per period.

    python3 tools/verify_periods.py                            # every case
    python3 tools/verify_periods.py --list
    python3 tools/verify_periods.py --break attribute_by_purchase  # must FAIL

This item is greenfield, so there was no pre-fix code to red-test against.
`--break` is what makes "every case observed failing" reproducible rather than
a one-off hand edit, exactly as .claude/rules/verifiers.md records for verify_page.py and
verify_expiry.py.

WHY THIS IS A NEW FILE AND NOT FOUR CASES IN verify_page.py.

Every case in verify_page.py is RENDERER-only: fixture_model() is a
hand-authored dict and render_pure() installs an all_draws double that RAISES,
to prove page.py performs no I/O. Nothing in that file calls
serve.build_model(). All four breaks below live in the BUILDER, so a case
placed there could not be observed failing under its own break and would assert
only what its author typed. (LOTTO-0002 INV-15's prose describes its fixture as
"built by running the real builder"; the shipped case does not, which is filed
against LOTTO-0007.)

serve.py::period_buckets() takes its two data sources as arguments precisely so
this file can drive the real rules over synthetic tickets. INV-57 additionally
reconciles against the real dump, so:

IT GOES IN local-CI.sh's DATA-DEPENDENT LANE, and it has no weak mode. One case
needs real data:

    periods_reconcile   lotto_sms_raw.txt AND the merged draw record

The others are synthetic and would pass on a bare runner - but a verifier
that silently skipped its one rot-prone case is the degraded-mode trap
verify_privacy.py already carries and local-CI.sh's header warns about, so the
file fails as a whole without its inputs rather than reporting a weaker pass.

PRIVACY. No message content and no ticket reference is printed. The fixtures
use the one sentinel reference and names that are not reference-shaped at all,
per CLAUDE.md.
"""

import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import history  # noqa: E402
import serve  # noqa: E402
from tickets import Ticket, load  # noqa: E402

SENTINEL = "VAS00000000000"
UNRESOLVED_REF = "unresolved-ticket"  # deliberately NOT reference-shaped

ACTIVE_CASE = None  # set by main(); a break fires only in its own case


def need(cond, msg):
    if not cond:
        raise AssertionError(msg)


def ticket(ref=SENTINEL, game="lotto", start="2026-03-28", ndraws=10,
           boards=1, resolved=True):
    """A Ticket carrying only what the bucketing reads. No real data anywhere."""
    d = datetime.datetime.strptime(start, "%Y-%m-%d")
    return Ticket(game, 0, 100, d, ndraws, [(chr(65 + i), [i, 1, 2, 3, 4, 5], None)
                                            for i in range(boards)],
                  ref, 5.0 * boards * ndraws, [(0, 100)], d, resolved)


def increments(_game, _era):
    """500c per board per draw - a round number so the arithmetic is readable."""
    return {0: 500}


def draws(*dates):
    """An entry_draws function returning fixed dates for every entry."""
    return lambda _t, _pf: list(dates)


def buckets_of(result, kind):
    return {b["key"]: b for b in result["buckets"] if b["kind"] == kind}


# --------------------------------------------------------------- the cases


def periods_reconcile():
    """INV-57 - buckets plus the residue equal the compared spend, both kinds.

    Over the REAL dump, because the rule this locks is that no cent is lost or
    double-counted, and a synthetic fixture proves that only of itself. The
    expected figures are recomputed here from tickets.py::TIER_PRICES and
    history.covered() - never by calling serve.py's own tier_increments(),
    which is the code under test.
    """
    from tickets import HANDOVER, TIER_PRICES

    all_tickets = load()
    need(all_tickets, "lotto_sms_raw.txt yielded no tickets")
    import check

    wins = check.check(all_tickets)

    compared = held = 0
    for t in all_tickets:
        if not t.resolved:
            continue
        era = "sizekhaya" if t.bought >= HANDOVER else "ithuba"
        inc = {pf: i for pf, _c, i in TIER_PRICES[(t.game, era)]}
        for pf, _pool in t.pools:
            if history.scorable(t, pf):
                per_draw = inc[pf] * len(t.boards)
                compared += per_draw * t.ndraws
                # Counted here, not by history.covered(): the buckets and the
                # residue sum to `compared` whatever that function returns.
                start = t.start.strftime("%Y-%m-%d")
                known = sum(d["date"] >= start for d in history.all_draws(t.game, pf))
                held += per_draw * min(known, t.ndraws)

    got = serve.period_buckets(
        all_tickets, wins,
        lambda t, pf: ([d["date"] for d in history.covered(t, pf)]
                       if history.scorable(t, pf) else None),
        serve.tier_increments,
    )
    months = sum(b["spend_cents"] for b in got["buckets"] if b["kind"] == "month")
    years = sum(b["spend_cents"] for b in got["buckets"] if b["kind"] == "year")
    res = got["no_result_cents"]
    need(res == compared - held,
         f"residue {res}, but the draws not held cost {compared - held}")
    need(months == held, f"months {months} != {held}, the cost of the draws held")
    need(years == held, f"years {years} != {held}, the cost of the draws held")
    need(got["buckets"], "the real dump produced no buckets at all")

    # The WIN side carries an assertion too, so `wins` above - which is what
    # drags this case onto the network and makes it the slowest in the suite -
    # is load-bearing rather than computed and discarded. Each kind is held
    # against a total recomputed here over the same population (the wins of
    # resolved tickets), not only against the other kind: month == year alone
    # passes when a win is dropped from both (LOTTO-0130). Every such win falls
    # in a bucket, since its date is a draw its scorable entry covers.
    resolved = {t.ref for t in all_tickets if t.resolved}
    won_all = sum(round(w["amount"] * 100) for w in wins if w["ref"] in resolved)
    won_m = sum(b["won_cents"] for b in got["buckets"] if b["kind"] == "month")
    won_y = sum(b["won_cents"] for b in got["buckets"] if b["kind"] == "year")
    need(won_m == won_all and won_y == won_all,
         f"month buckets carry {won_m}c won and year buckets {won_y}c; the "
         f"wins of resolved tickets total {won_all}c")
    return (f"{len(got['buckets'])} buckets, {compared}c reconciled, "
            f"{won_m}c won filed consistently")


def undrawn_is_residue():
    """INV-57 - a paid-for draw with no result is reported beside the buckets.

    Synthetic, because the real dump holds such a draw only on some days.
    """
    t = ticket(start="2026-03-28", ndraws=10)
    got = serve.period_buckets([t], [], draws("2026-03-29", "2026-03-31", "2026-04-02"),
                               increments)
    for kind in ("month", "year"):
        spent = sum(b["spend_cents"] for b in buckets_of(got, kind).values())
        need(spent == 1500, f"{kind} buckets hold {spent}c, expected 1500 (3 draws held)")
    need(got["no_result_cents"] == 3500,
         f"residue {got['no_result_cents']}, expected 3500 (7 draws not held)")
    return "3 draws bucketed, 7 in the residue"


def periods_by_draw_date():
    """INV-58 - a cost AND a win belong to the period of the draw.

    The ticket is bought in the last days of March and its draws run into
    April, so a purchase-dated implementation yields ONE bucket where the
    contract requires two. Its win falls in the SECOND month, which is what
    gives the "and a win" half of the invariant an assertion at all.
    """
    t = ticket(start="2026-03-28", ndraws=4)
    dates = ["2026-03-29", "2026-03-31", "2026-04-02", "2026-04-05"]
    win = {"ref": SENTINEL, "date": "2026-04-05", "amount": 20.0}
    got = serve.period_buckets([t], [win], draws(*dates), increments)
    m = buckets_of(got, "month")
    need(set(m) == {"2026-03", "2026-04"},
         f"expected March and April buckets, got {sorted(m)}")
    need(m["2026-03"]["spend_cents"] == 1000,
         f"March spend {m['2026-03']['spend_cents']}, expected 1000 (2 draws)")
    need(m["2026-04"]["spend_cents"] == 1000,
         f"April spend {m['2026-04']['spend_cents']}, expected 1000 (2 draws)")
    # The win half. A builder keying winnings on the purchase date puts this
    # in March, which is the whole point of the case.
    need(m["2026-04"]["won_cents"] == 2000,
         f"April won {m['2026-04']['won_cents']}, expected 2000")
    need(m["2026-03"]["won_cents"] == 0,
         f"March won {m['2026-03']['won_cents']}, expected 0 - the win was in April")

    # The same across a year end, for the year buckets.
    t = ticket(start="2025-12-29", ndraws=3)
    win = {"ref": SENTINEL, "date": "2026-01-03", "amount": 20.0}
    y = buckets_of(serve.period_buckets(
        [t], [win], draws("2025-12-31", "2026-01-03", "2026-01-07"), increments), "year")
    figures = {k: (b["spend_cents"], b["won_cents"]) for k, b in y.items()}
    need(figures == {"2025": (500, 0), "2026": (1000, 2000)},
         f"(spent, won) per year across a year end: {figures}")
    return "spend and win each filed under the draw's own month and year"


def periods_over_checkable():
    """INV-59 - both sides drawn over the scorable entries of RESOLVED tickets.

    The fixture carries an unresolved ticket that WINS. The live dump holds no
    such case (unresolved tickets is 0), so without it the win-side clause
    could never fail and would be an unfalsifiable assertion.
    """
    good = ticket(ref=SENTINEL, start="2026-05-01", ndraws=2)
    bad = ticket(ref=UNRESOLVED_REF, start="2026-05-01", ndraws=2,
                 resolved=False)
    wins = [
        {"ref": SENTINEL, "date": "2026-05-02", "amount": 10.0},
        {"ref": UNRESOLVED_REF, "date": "2026-05-02", "amount": 99.0},
    ]
    got = serve.period_buckets([good, bad], wins,
                               draws("2026-05-02", "2026-05-09"), increments)
    m = buckets_of(got, "month")
    need(set(m) == {"2026-05"}, f"expected one May bucket, got {sorted(m)}")
    need(m["2026-05"]["spend_cents"] == 1000,
         f"May spend {m['2026-05']['spend_cents']}, expected 1000 - the "
         "unresolved ticket's cost must not be in it")
    need(m["2026-05"]["won_cents"] == 1000,
         f"May won {m['2026-05']['won_cents']}, expected 1000 - the "
         "unresolved ticket's R99.00 win must not be in it")
    return "unresolved ticket excluded from both sides"


def empty_period_is_absent():
    """INV-60 - a bucket exists only where a scorable, resolved draw fell.

    Two halves, and both are the cardinal rule: a month the draws SKIP gets no
    bucket, and a month reachable only through an UNRESOLVED ticket gets none
    either. Either would render R0.00/R0.00, an R0.00 meaning "excluded".
    """
    t = ticket(start="2026-01-05", ndraws=2)
    # Draws in January and March. February is skipped entirely.
    got = serve.period_buckets([t], [], draws("2026-01-05", "2026-03-05"),
                               increments)
    m = buckets_of(got, "month")
    need("2026-02" not in m,
         "a February bucket exists, but no draw fell in February")
    need(set(m) == {"2026-01", "2026-03"}, f"unexpected buckets {sorted(m)}")

    # THE WIN SIDE of the same rule, and nothing exercised it. period_buckets()
    # says "the key set comes from the SPEND side; a win whose period carries
    # no spend is dropped rather than conjuring a bucket" - and every case here
    # passed wins=[] or a win in a month that already had spend, so replacing
    # both of its `if … in months/years` guards with setdefault left all four
    # green. A conjured bucket renders R0.00 spend against a real win: a period
    # the ledger never charged for, presented as one it won in.
    stray = [{"ref": t.ref, "date": "2026-02-11", "amount": 25.0}]
    got_stray = serve.period_buckets([t], stray,
                                     draws("2026-01-05", "2026-03-05"),
                                     increments)
    m_stray = buckets_of(got_stray, "month")
    need("2026-02" not in m_stray,
         "a win dated in February conjured a February bucket, which carries "
         "no spend - INV-60's win side")
    need(set(m_stray) == {"2026-01", "2026-03"},
         f"the stray win changed the key set: {sorted(m_stray)}")
    # And for years: draws in 2024 and 2026, with a win dated in 2025.
    stray = [{"ref": t.ref, "date": "2025-02-11", "amount": 25.0}]
    y_stray = buckets_of(serve.period_buckets(
        [t], stray, draws("2024-12-30", "2026-01-05"), increments), "year")
    need(set(y_stray) == {"2024", "2026"},
         f"no draw fell in 2025, yet the years are {sorted(y_stray)}")

    only_unresolved = ticket(ref=UNRESOLVED_REF, start="2026-06-01",
                             ndraws=1, resolved=False)
    got2 = serve.period_buckets([t, only_unresolved], [],
                                lambda _t, _pf: ["2026-06-02"] if
                                _t.ref == UNRESOLVED_REF else ["2026-01-05"],
                                increments)
    m2 = buckets_of(got2, "month")
    need("2026-06" not in m2,
         "June has a bucket, but only an unresolved ticket's draw fell in it")
    return "skipped month absent; unresolved-only month absent"


def _bucket(key, label, spend=500, won=0):
    kind = "year" if len(key) == 4 else "month"
    return {"key": key, "kind": kind, "label": label,
            "spend_cents": spend, "won_cents": won}


def current_period_marked():
    """INV-71 - mark_current() labels exactly the current period.

    `today` is fixed and is NOT the newest period, so an implementation that
    reads the real clock, or marks the newest bucket, labels the wrong ones.
    """
    import copy

    today = datetime.date(2025, 6, 15)
    periods = {"buckets": [_bucket("2026", "2026"), _bucket("2025", "2025", won=300),
                           _bucket("2025-08", "August 2025"),
                           _bucket("2025-06", "June 2025", won=300)],
               "no_result_cents": 700}
    before = copy.deepcopy(periods)
    out = serve.mark_current(periods, today)
    need(periods == before, "mark_current() modified its argument")
    labels = [b["label"] for b in out["buckets"]]
    need(labels == ["2026", "2025 so far", "August 2025", "June 2025 so far"],
         f"wrong labels with today=2025-06-15: {labels}")
    strip = [{k: v for k, v in b.items() if k != "label"} for b in out["buckets"]]
    need(strip == [{k: v for k, v in b.items() if k != "label"} for b in before["buckets"]],
         "a key or a figure changed")
    need(out["no_result_cents"] == 700, "the residue changed")
    need("current_month" not in out,
         "current_month set although a bucket carries today's month")

    # The current month has no bucket: it is offered, never added as one.
    periods["buckets"] = periods["buckets"][:3]
    out2 = serve.mark_current(periods, today)
    labels2 = [b["label"] for b in out2["buckets"]]
    need(labels2 == ["2026", "2025 so far", "August 2025"],
         f"wrong labels with no current-month bucket: {labels2}")
    need(len(out2["buckets"]) == 3,
         f"{len(out2['buckets'])} buckets: the unscored month became one (INV-60)")
    need(out2.get("current_month") == {"key": "2025-06", "label": "June 2025 so far"},
         f"current_month wrong: {out2.get('current_month')!r}")
    return "current year and month marked; unscored month offered, not bucketed"


CASES = [
    ("periods_reconcile", "INV-57", periods_reconcile),
    ("undrawn_is_residue", "INV-57", undrawn_is_residue),
    ("periods_by_draw_date", "INV-58", periods_by_draw_date),
    ("periods_over_checkable", "INV-59", periods_over_checkable),
    ("empty_period_is_absent", "INV-60", empty_period_is_absent),
    ("current_period_marked", "INV-71", current_period_marked),
]

# Each break must make exactly the named case fail. Named in the *Test:* clauses.
BREAKS = {
    "every_draw_counted": "periods_reconcile",
    "wins_dropped": "periods_reconcile",
    "fold_residue_into_bucket": "undrawn_is_residue",
    "attribute_by_purchase": "periods_by_draw_date",
    "year_by_purchase": "periods_by_draw_date",
    "period_spend_is_lifetime": "periods_over_checkable",
    "period_won_unfiltered": "periods_over_checkable",
    "zero_bucket_for_empty_period": "empty_period_is_absent",
    "conjure_bucket_from_win": "empty_period_is_absent",
    "conjure_year_from_win": "empty_period_is_absent",
    "current_unlabelled": "current_period_marked",
    "current_reads_clock": "current_period_marked",
    "current_month_always": "current_period_marked",
    "current_month_as_bucket": "current_period_marked",
}

# INV-71's breaks patch serve.mark_current(); every other break patches
# serve.period_buckets().
MARK_BREAKS = {"current_unlabelled", "current_reads_clock",
               "current_month_always", "current_month_as_bucket"}


def _break_mark_current(name):
    """Replace mark_current() with a deliberately wrong one, in its own case."""
    import clock

    real = serve.mark_current

    def patched(periods, today):
        if ACTIVE_CASE != BREAKS[name]:
            return real(periods, today)
        if name == "current_unlabelled":
            return periods                      # the identity
        if name == "current_reads_clock":
            return real(periods, clock.today())  # ignores its argument
        out = real(periods, today)
        key = today.strftime("%Y-%m")
        if name == "current_month_always":
            out["current_month"] = {"key": key, "label": "always"}
        elif name == "current_month_as_bucket" and "current_month" in out:
            out["buckets"].append({"key": key, "kind": "month",
                                   "label": out["current_month"]["label"],
                                   "spend_cents": 0, "won_cents": 0})
        return out

    serve.mark_current = patched


def _apply_break(name):
    """Replace period_buckets with a deliberately wrong one.

    Scoped to the case the break names: a defect injected globally reddens
    whichever other cases happen to share the code path, and then "exactly the
    named case fails" stops being checkable. Two of these did exactly that
    before the guard was added.
    """
    real = serve.period_buckets

    def patched(all_tickets, wins, entry_draws, incs):
        if ACTIVE_CASE != BREAKS[name]:
            return real(all_tickets, wins, entry_draws, incs)

        if name in ("conjure_bucket_from_win", "conjure_year_from_win"):
            # INV-60's WIN side. period_buckets() takes its key set from the
            # spend side and drops a win whose period carries none; this is
            # what keying the win side with setdefault would do instead, and
            # it conjures a period the ledger never charged for, rendered as
            # R0.00 spent against a real win. The case has asserted against
            # this since it was written and had never been observed failing,
            # because no break reached it - which is the state §7 forbids.
            out = real(all_tickets, wins, entry_draws, incs)
            refs = {t.ref for t in all_tickets if t.resolved}
            have = {(b["kind"], b["key"]) for b in out["buckets"]}
            for w in wins:
                if w["ref"] not in refs:
                    continue
                cents = round(w["amount"] * 100)
                for kind, key in (("year", w["date"][:4]),
                                  ("month", w["date"][:7])):
                    if kind == "month" and name == "conjure_year_from_win":
                        continue
                    if (kind, key) not in have:
                        out["buckets"].append(
                            {"key": key, "kind": kind, "label": key,
                             "spend_cents": 0, "won_cents": cents})
                        have.add((kind, key))
            return out

        if name == "every_draw_counted":
            # The whole pool instead of the ndraws the ticket paid for.
            def whole_pool(t, pf):
                d = entry_draws(t, pf)
                return None if d is None else [
                    r["date"] for r in history.all_draws(t.game, pf)]
            return real(all_tickets, wins, whole_pool, incs)

        if name in ("attribute_by_purchase", "year_by_purchase"):
            # Every draw filed under the ticket's purchase period.
            def by_purchase(t, pf):
                d = entry_draws(t, pf)
                return None if d is None else [
                    t.bought.strftime("%Y-%m-%d")] * len(d)
            out = real(all_tickets, wins, by_purchase, incs)
            if name == "year_by_purchase":  # the months stay right
                out["buckets"] = [b for b in out["buckets"] if b["kind"] == "year"] + [
                    b for b in real(all_tickets, wins, entry_draws, incs)["buckets"]
                    if b["kind"] == "month"]
            return out

        if name == "period_spend_is_lifetime":
            # Drop the resolved filter on the SPEND side.
            class _All(list):
                pass
            widened = _All(all_tickets)
            for t in widened:
                t.resolved = True
            return real(widened, wins, entry_draws, incs)

        if name == "period_won_unfiltered":
            # Keep the spend filter, drop it on the win side only.
            out = real(all_tickets, wins, entry_draws, incs)
            for b in out["buckets"]:
                extra = 0
                for w in wins:
                    if any(t.ref == w["ref"] and not t.resolved
                           for t in all_tickets):
                        key = w["date"][:7] if b["kind"] == "month" else w["date"][:4]
                        if key == b["key"]:
                            extra += round(w["amount"] * 100)
                b["won_cents"] += extra
            return out

        if name == "wins_dropped":
            # LOTTO-0130: every win lost from BOTH bucket kinds, which leaves
            # month and year agreeing with each other at zero.
            return real(all_tickets, [], entry_draws, incs)

        if name == "fold_residue_into_bucket":
            out = real(all_tickets, wins, entry_draws, incs)
            out["no_result_cents"] = 0  # dropped rather than reported
            return out

        if name == "zero_bucket_for_empty_period":
            out = real(all_tickets, wins, entry_draws, incs)
            months = [b for b in out["buckets"] if b["kind"] == "month"]
            if months:
                keys = sorted(b["key"] for b in months)
                lo, hi = keys[0], keys[-1]
                y, mth = int(lo[:4]), int(lo[5:7])
                have = {b["key"] for b in months}
                while f"{y:04d}-{mth:02d}" <= hi:
                    k = f"{y:04d}-{mth:02d}"
                    if k not in have:
                        out["buckets"].append(
                            {"key": k, "kind": "month", "label": k,
                             "spend_cents": 0, "won_cents": 0})
                    mth += 1
                    if mth == 13:
                        y, mth = y + 1, 1
            return out

        return real(all_tickets, wins, entry_draws, incs)

    serve.period_buckets = patched


def main(argv):
    if "--list" in argv:
        for name, inv, _ in CASES:
            print(f"{inv}  {name}")
        print("\nbreaks:")
        for b, case in sorted(BREAKS.items()):
            print(f"  --break {b:30} -> {case} must FAIL")
        return 0

    broken_name = None
    for i, a in enumerate(argv):
        if a == "--break":
            broken_name = argv[i + 1]
            if broken_name not in BREAKS:
                print(f"unknown break {broken_name!r}; --list shows them")
                return 2
            if broken_name in MARK_BREAKS:
                _break_mark_current(broken_name)
            else:
                _apply_break(broken_name)
            print(f"BREAK {broken_name}: {BREAKS[broken_name]} must FAIL\n")

    global ACTIVE_CASE
    failed = []
    for name, inv, fn in CASES:
        ACTIVE_CASE = name
        try:
            detail = fn()
            print(f"  {inv}  {name:24} PASS  {detail}")
        except AssertionError as e:
            failed.append(name)
            print(f"  {inv}  {name:24} FAIL  {e}")

    print()
    if broken_name:
        want = BREAKS[broken_name]
        # EXACTLY the named case - see verify_payouts.py's note. The
        # ACTIVE_CASE guard in _apply_break() is what makes this achievable
        # here; this is the assertion that holds it.
        if failed == [want]:
            print(f"RED-TEST OK: {want} failed under --break {broken_name}")
            return 0
        if want in failed:
            others = [f for f in failed if f != want]
            print(f"RED-TEST TOO COARSE: {broken_name} also reddened {others}")
            return 1
        print(f"RED-TEST FAILED: {want} still passes under --break {broken_name}")
        return 1
    if failed:
        print(f"{len(failed)} of {len(CASES)} FAILED: {', '.join(failed)}")
        return 1
    print(f"all {len(CASES)} cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
