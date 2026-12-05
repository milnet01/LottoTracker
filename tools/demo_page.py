"""Render the real page from an INVENTED model, for the project hub's screenshots.

    python3 tools/demo_page.py demo.html

Then screenshot it headless at 1280 wide and crop into docs/screenshots/.
No real ticket, reference or number is used: every value below is made up,
and ticket names are deliberately not reference-shaped.
"""
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import datetime  # noqa: E402

import page  # noqa: E402
import serve  # noqa: E402
import verify_page  # noqa: E402


# Each ticket's one bought date, which its entries and its ticket row share.
BOUGHT = {"demo-lotto": "2026-07-04", "demo-powerball": "2026-07-25",
          "demo-daily": "2026-08-10"}


def entry(ref, game, plus, *, cost, covered, remaining, won, boards,
          scorable=True, reason=None):
    """One entry row: the ticket `ref`'s tier `plus` (0 base, 1 Plus, 2 Plus 2).

    An unscorable entry gets None for its won and draw figures, as the real
    model does: "not checkable", never a zero.
    """
    return {"ref": ref, "bought": BOUGHT[ref], "game": game, "plus_flag": plus, "pool_id": 0,
            "cost_cents": cost, "scorable": scorable, "reason": reason,
            "won_cents": won if scorable else None,
            "draws_covered": covered if scorable else None,
            "draws_remaining": remaining if scorable else None, "boards": boards}


def ticket(ref, game, *, cost, boards, start):
    """One ticket row. `start` is its first draw, which the Overview's
    "running out" list counts ten draws on from; it is set so all three
    tickets are still running on the demo day."""
    return {"ref": ref, "game": game, "cost_cents": cost, "boards": boards,
            "ndraws": 10, "resolved": True, "bought": BOUGHT[ref], "start": start}


LOTTO_BOARDS = [{"line": "A", "numbers": [4, 11, 19, 27, 38, 52], "special": None},
                {"line": "B", "numbers": [2, 9, 23, 31, 44, 50], "special": None}]
POWERBALL_BOARDS = [{"line": "A", "numbers": [7, 14, 22, 35, 41], "special": 12}]
DAILY_BOARDS = [{"line": "A", "numbers": [3, 8, 17, 25, 33], "special": None}]

entries = [
    entry("demo-lotto", "lotto", 0, cost=2000, covered=10, remaining=0,
          won=5000, boards=LOTTO_BOARDS),
    entry("demo-lotto", "lotto", 1, cost=1000, covered=10, remaining=0,
          won=0, boards=LOTTO_BOARDS),
    entry("demo-lotto", "lotto", 2, cost=1000, covered=10, remaining=0,
          won=0, boards=LOTTO_BOARDS),
    entry("demo-powerball", "powerball", 0, cost=1500, covered=6, remaining=4,
          won=1500, boards=POWERBALL_BOARDS),
    entry("demo-powerball", "powerball", 1, cost=1000, covered=6, remaining=4,
          won=1200, boards=POWERBALL_BOARDS),
    entry("demo-daily", "daily", 0, cost=1500, covered=3, remaining=2,
          won=0, boards=DAILY_BOARDS),
    entry("demo-daily", "daily", 1, cost=750, covered=0, remaining=0,
          won=0, boards=DAILY_BOARDS, scorable=False,
          reason="predates all draw data for this pool (earliest 26 Sep 2025)"),
]

wins = [
    {"ref": "demo-lotto", "game": "lotto", "plus_flag": 0, "pool_id": 0,
     "date": "2026-07-18", "division": "Division 7", "matched": "3",
     "amount_cents": 5000, "expires": "2027-07-18", "expires_in_days": 296,
     "expired": False, "source": "api",
     "numbers": [4, 11, 19, 27, 38, 52], "drawn_main": [4, 11, 19, 30, 46, 49],
     "drawn_special": 21,
     # Paid by the bank, so section 1 does not list it (LOTTO-0011).
     "payment": "paid", "ref_paid_cents": 5000, "ref_computed_cents": 5000},
    {"ref": "demo-powerball", "game": "powerball", "plus_flag": 0, "pool_id": 0,
     "date": "2026-09-05", "division": "Division 9", "matched": "1 + PowerBall",
     "amount_cents": 1500, "expires": "2027-09-05", "expires_in_days": 345,
     "expired": False, "source": "api",
     "numbers": [7, 14, 22, 35, 41], "special": 12,
     "drawn_main": [5, 14, 28, 39, 48], "drawn_special": 12,
     "payment": "unpaid", "ref_paid_cents": None, "ref_computed_cents": 2700},
    # Accepted on the page as not worth chasing, so it shows under Accepted by
    # you (LOTTO-0104). serve.py sets the flag from the store at each GET /.
    {"ref": "demo-powerball", "game": "powerball", "plus_flag": 1, "pool_id": 0,
     "line": "A", "date": "2026-09-01", "division": "Division 9", "matched": "1 + PowerBall",
     "amount_cents": 1200, "expires": "2027-09-01", "expires_in_days": 341,
     "expired": False, "source": "api",
     "numbers": [7, 14, 22, 35, 41], "special": 12,
     "drawn_main": [3, 14, 19, 27, 44], "drawn_special": 12,
     "payment": "unpaid", "ref_paid_cents": None, "ref_computed_cents": 2700,
     "accepted": True},
]

# verify_page.fixture_model() is the hand-made model the page verifier
# renders: every key page.render() reads, with invented values. This
# replaces the parts a screenshot shows.
model = verify_page.fixture_model()
model.update({
    "wins": wins,
    "entries": entries,
    "tickets": [
        ticket("demo-lotto", "lotto", cost=4000, boards=2, start="2026-09-05"),
        ticket("demo-powerball", "powerball", cost=2500, boards=1,
               start="2026-08-25"),
        ticket("demo-daily", "daily", cost=2250, boards=1, start="2026-09-21"),
    ],
    # The Bank's record tab: the Lotto win agrees, and two tickets differ. One
    # win has no payment; one payment has no win the app could score, because
    # its Daily Lotto Plus entry is not checkable.
    # serve.bank_view() supplies the words, so they are the real page's.
    "bank": serve.bank_view([
        {"ref": "demo-lotto", "first_win": "2026-07-18", "paid_cents": 5000,
         "computed_cents": 5000, "category": "agree", "reason": None},
        {"ref": "demo-powerball", "first_win": "2026-09-01", "paid_cents": None,
         "computed_cents": 2700, "category": "unpaid", "reason": None},
        {"ref": "demo-daily", "first_win": None, "paid_cents": 1000,
         "computed_cents": 0, "category": "unscored", "reason": None},
    ]),
    "uncheckable": {"entries": 7, "uncheckable": 1, "too_old": 0, "no_pool": 1,
                    "wholly": 0, "partly": 1},
    "spend": {"compared_cents": 8000, "lifetime_cents": 8750,
              "unresolved_cents": 0, "unresolved_tickets": 0},
    "won": {"compared_cents": 7700, "lifetime_cents": 7700},
    "periods": {"buckets": [
        {"key": "2026", "kind": "year", "label": "2026", "spend_cents": 8000, "won_cents": 7700},
        {"key": "2026-09", "kind": "month", "label": "September 2026", "spend_cents": 3750, "won_cents": 2700},
        {"key": "2026-08", "kind": "month", "label": "August 2026", "spend_cents": 1000, "won_cents": 0},
        {"key": "2026-07", "kind": "month", "label": "July 2026", "spend_cents": 3250, "won_cents": 5000},
    ], "no_result_cents": 0},
    "built": "2026-09-25T09:30:00",
})
model["running"] = serve.running_view(model, datetime.date(2026, 9, 25))

out = sys.argv[1]
# UTF-8 whatever the locale: the page holds non-ASCII text, and the page
# declares UTF-8 (LOTTO-0141).
with open(out, "w", encoding="utf-8") as fh:
    fh.write(page.render(model, "demo-token"))
print("wrote", out)
