#!/usr/bin/env python3
"""LOTTO-0001 INV-6: every ticket is scored over exactly the draws it covers.

The obvious version of this check is a tautology and was one until 2026-08-01:
asking `len(covered(t)) == t.ndraws` compares a slice against the length it was
sliced to, so it passes for any implementation, including one returning ten
entirely wrong dates. It could not see that 426 tickets predating all known
draw data were being scored against January 2025.

So the properties below are asserted against the draw records directly, never
against the shape of what covered() returned:

  1. an unscorable entry gets NO draws (not the wrong ones)
  2. every covered draw falls on or after the ticket's start date
  3. no known draw sits between the start date and the first covered draw
  4. the window is contiguous - no known draw is skipped inside its span
  5. the parsed ticket count matches the raw dump
  6. an entry whose draws include one no source could read gets NO draws

Property 5 exists because a regex that quietly matched nothing once dropped
552 of 558 tickets while every downstream number still looked plausible.

The unit is the ENTRY, not the ticket: a ticket is entered in every pool its
price paid for, each pool draws separately, and one can reach back far enough
to be scorable while another does not. Checking only the top tier would leave
the other 675 entries unexamined - which is the bug LOTTO-0009 fixed.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import history  # noqa: E402
from history import all_draws, covered  # noqa: E402
from tickets import load  # noqa: E402

DUMP = os.path.join(os.path.dirname(__file__), "..", "lotto_sms_raw.txt")

# This file's OWN copy of one line's size, the PowerBall counted (LOTTO-0001
# §4.4): tickets.LINE_SIZE is under test, so reading it would agree with a
# regression in it. parse() expands a Multiplay board into six-number lines, so
# a stored Lotto board over six is one it left whole as too big to expand.
OWN_LINE_SIZE = {"lotto": 6, "powerball": 6, "daily": 5}


def covers_hole(ticket, known, holes):
    """Whether one of this entry's draws is one no source could read.

    LOTTO-0001 INV-166, by a different route from history.crosses_hole(),
    which is under test: put the unread draws among the known ones and look
    for one in the entry's own run.
    """
    start = ticket.start.strftime("%Y-%m-%d")
    timeline = sorted([d["date"] for d in known] + list(holes))
    return bool(set([d for d in timeline if d >= start][:ticket.ndraws]) & set(holes))


def not_checkable(ticket, known, holes=()):
    """Whether no draw may be scored for this entry, by this file's own rule.

    Recomputed here, NOT via history.scorable(). Importing the predicate under
    test makes the check agree with the bug: a scorable() that regressed to
    `bool(rows)` would hand a 2022 ticket the first draws of 2025 and every
    property below would still pass.
    The board rules too (LOTTO-0001 INV-67, INV-165, INV-191), from the boards
    and this file's own copy of the line sizes - never Ticket.oversized or
    Ticket.short_boards, which are under test. A PowerBall board's size counts
    its PowerBall.
    """
    limit = OWN_LINE_SIZE.get(ticket.game)
    if not ticket.boards or limit is not None and any(
        len(b[1]) + (b[2] is not None) != limit for b in ticket.boards
    ):
        return True
    return (not known or ticket.start.strftime("%Y-%m-%d") < known[0]["date"]
            or covers_hole(ticket, known, holes))


def main():
    tickets = load()
    bad = 0

    # An anti-vacuity floor, and the sibling verifiers all carry one. A dump
    # that EXISTS but yields nothing - truncated, or recreated empty by a
    # failed append - gives 0 tickets and 0 entries, so the PARSE GAP check
    # below sees 0 == 0 and the 90% floor is guarded off by `entries` being
    # empty. The run then prints all zeroes and exits 0, reporting INV-6 green
    # having verified nothing. (A MISSING dump is already safe: load() raises.)
    if not tickets:
        print("  NO TICKETS: the dump parsed to nothing, so nothing was checked")
        bad += 1

    if os.path.exists(DUMP):
        expected = open(DUMP, encoding="utf-8", errors="replace").read().count("Played R")
        if len(tickets) != expected:
            print(f"  PARSE GAP: {expected} purchase SMSes, {len(tickets)} parsed")
            bad += 1

    entries = [(t, pf) for t in tickets for pf, _ in t.pools]
    unscorable = 0
    for t, plus_flag in entries:
        who = f"{t.ref} {t.game}/{plus_flag}"
        rows = covered(t, plus_flag)
        known = all_draws(t.game, plus_flag)
        start = t.start.strftime("%Y-%m-%d")

        holes = history._holes.get((t.game, plus_flag), ())
        if not_checkable(t, known, holes):
            unscorable += 1
            if rows:
                print(f"  {who}: not checkable but got {len(rows)} draws")
                bad += 1
            continue

        if any(d["date"] < start for d in rows):
            print(f"  {who}: covers a draw before its start date")
            bad += 1
            continue

        # Recomputed from the draw records, not from covered()'s output shape.
        after = [d for d in known if d["date"] >= start]
        if not after:
            continue  # bought since the last draw; nothing to score yet
        if not rows:
            print(f"  {who}: no draws covered but {len(after)} available")
            bad += 1
            continue
        if rows and rows[0]["date"] != after[0]["date"]:
            print(f"  {who}: skipped {after[0]['date']}, started {rows[0]['date']}")
            bad += 1
            continue
        span = [d for d in known if rows[0]["date"] <= d["date"] <= rows[-1]["date"]]
        if len(span) != len(rows):
            print(f"  {who}: window has a gap ({len(span)} known, {len(rows)} used)")
            bad += 1
            continue
        if len(rows) != t.ndraws and rows[-1]["date"] != known[-1]["date"]:
            print(f"  {who}: wants {t.ndraws} draws, got {len(rows)}, not at end")
            bad += 1
            continue

        # The DECISIVE property, and the reason the four above are not enough:
        # each of them compares only the `date` key. Every pool of a game is
        # drawn in one event and therefore shares its dates - POOL_NAMES maps
        # ("lotto", 0/1/2) onto one feed keyed on the same drawTime, and the
        # archive keys them by the same date string. So a covered() that lost
        # its plus_flag, or a caller passing the ticket's top tier instead of
        # the entry's pool, returns the WRONG POOL'S records on the RIGHT
        # dates: every date property above still passes, and every Plus entry
        # is scored against the base game's numbers. That is INV-6's own
        # failure, and it is what this project was built after hitting.
        # Comparing the records carries main, special, issue and source too.
        want = after[: t.ndraws]
        if rows != want:
            print(f"  {who}: the {len(rows)} records covered are not the "
                  f"{len(want)} on record for this pool - same dates, "
                  f"different draws?")
            bad += 1

    # A floor, because "everything is unscorable" is what a missing
    # archive_results.json looks like, and it would otherwise report 0 bad.
    if entries and unscorable / len(entries) > 0.90:
        print(
            f"  FLOOR: {unscorable}/{len(entries)} entries unscorable — draw "
            f"data is probably missing; run `python3 backfill.py`"
        )
        bad += 1

    print(
        f"{len(tickets)} tickets, {len(entries)} entries, "
        f"{unscorable} unscorable (excluded), {bad} with wrong draw coverage"
    )
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
