#!/usr/bin/env python3
"""Parse Standard Bank lottery ticket SMSes into tickets. Scoring is check.py.

Two SMS eras exist, because the bank changed its wording when Sizekhaya took
over the licence on 2026-06-01:

  old  Played R99.00 Lotto Plus 2 for 1 draw(s)      new  Played R99.00 Powerball
       Date 01/01/1970 to 01/01/1970                      Date 01 Jan 1970 (for 10 draws)
       A: 07 11 19 23 31 44                               A: 08 14 27 33 41 -07

The trap: in the OLD format a PowerBall ticket's final number is the PowerBall
itself with nothing to mark it, while the NEW format prefixes it with "-".
Treating that last number as a main number scores every PowerBall ticket wrong.

The second trap is what the game name does NOT say. A PLUS game cannot be
bought on its own: the operator runs a separate draw with its own prize pool
for each tier and requires the tiers below it, so "Lotto Plus 2" is three
entries with three prize pools, not one. The name states only the highest tier
- and after the 2026-06-01 handover the bank stopped printing even that - so
the tiers are derived from what the ticket cost. See entered_pools().

This file reads TWO message kinds, and they are disjoint. parse() reads a
purchase; parse_payout() reads the bank's own statement of a prize it paid
(LOTTO-0029). Their loaders, load() and load_payouts(), both split the dump
with rows(). Neither parser accepts the other's shape -
a purchase debit names a game, a payout names none, and counting one as the
other turns money spent into money won.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from itertools import combinations
from math import comb
from typing import Iterable, List, Optional, Tuple

import clock


MONTHS: "tuple[str, ...]" = tuple("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())

# SMS game name -> (API game key, plusFlag, winPoolId)
GAME_MAP = {
    "lotto": ("lotto", 0, 100),
    "lotto game": ("lotto", 0, 100),
    "lotto plus 1": ("lotto", 1, 101),
    "lotto plus 2": ("lotto", 2, 102),
    "powerball": ("powerball", 0, 100),
    "powerball plus": ("powerball", 1, 101),
    # The June 2026 rebrand's names (LOTTO-0031). Aliases, not replacements:
    # the old names are still all over the archive era. A rename touches every
    # per-pool table: this one, TIER_PRICES, history.POOL_NAMES,
    # backfill.SLUGS, SHAPE and PAYOUT_SLUG, page.POOL_NAMES, and the README's
    # game list. Missing this one left a ticket silently never scored.
    "lotto 5 max": ("lotto", 2, 102),
    "powerball xtra": ("powerball", 1, 101),
    "daily lotto": ("daily", 0, 100),
    # No results source carries this pool, so it resolves to a pool with no
    # draws and is reported as uncheckable. Aliasing it onto plain Daily
    # Lotto would score 11 tickets against a different game.
    "daily lotto plus": ("daily", 1, 101),
}

# Sizekhaya replaced Ithuba as licence holder here and PowerBall's board price
# changed with it. A datetime rather than a date because `bought` is built from
# an epoch, and the two types do not compare.
HANDOVER = datetime(2026, 6, 1)

# One board line: its label, its main numbers, and its special ball or None.
Board = Tuple[str, List[int], Optional[int]]
# One pool a ticket is entered in: (plus_flag, pool_id).
Pool = Tuple[int, int]
# One dump record as records() returns it: (address, received, body).
Record = Tuple[str, datetime, str]


def era(bought: datetime) -> str:
    """The price era a ticket bought at `bought` belongs to: TIER_PRICES' second key."""
    return "sizekhaya" if bought >= HANDOVER else "ithuba"


# The most draws one ticket may claim (LOTTO-0034 §4.1). The user buys ten at a
# time; this is far above any real ticket. A message claiming more parses to
# None: unbounded, expiry.draw_dates() walks one day per draw on the tray's GUI
# thread, and a sender we do not know is still read (LOTTO-0062).
MAX_DRAWS = 100

# How long after its SMS arrived a ticket may start (LOTTO-0001 INV-155). A
# ticket starts within days of being bought. A start centuries ahead runs
# expiry.draw_dates() past the last date Python has, and one a few years ahead
# reads as a running ticket, which hides that the next one is due.
MAX_START_AHEAD = timedelta(days=366)

# The longest amount read, its commas dropped: "999999999.99" is 12. No prize
# or price is near it. Unbounded, 320 digits read as infinity, which round()
# raises on.
MAX_AMOUNT_CHARS = 12

# The longest first line read as a purchase, one plain SMS. A real one is far
# shorter: the bank's name, an amount, a game and a draw count. Unbounded, the
# pattern in _purchase_head() backtracks with the cube of the length: a crafted
# line of 1,526 characters took 0.26 s on 2026-12-24, and one of 39,000 would
# take about an hour, on every load.
MAX_HEAD_CHARS = 160

# No game draws a ball above 99. Unbounded, int() raises on 4,301 digits.
MAX_BALL_DIGITS = 2

# How many numbers one line of a game holds, the PowerBall counted. A board
# holding more cannot be one line, and its price per line is unknown, so the
# whole ticket is reported not checkable rather than scored (LOTTO-0001
# INV-67, LOTTO-0007 (d)). Lotto is absent on purpose: a Lotto board over six
# numbers is Multiplay and expands into lines (INV-2), up to MAX_MULTIPLAY.
LINE_SIZE = {"powerball": 6, "daily": 5}

# The fewest numbers a board may hold and still be one line of its game (INV-191).
# Fewer means the message was cut or reworded, so what was played is not known.
FULL_LINE = {**LINE_SIZE, "lotto": 6}

# The most numbers a Lotto board may hold and still be expanded (INV-67).
# Twenty make 38,760 lines, R193,800 a draw, which is above any real ticket.
# Unbounded, 55 numbers make 29 million lines, about 6.5 GB, on every load.
MAX_MULTIPLAY = 20

# The most lines one ticket's Multiplay boards may make together (INV-67): what
# one board at the limit above makes. Without it a single message holding many
# such boards makes over a million.
MAX_MULTIPLAY_LINES = 38_760

# What each tier ADDS to the board price, in whole cents, cheapest tier first,
# per (game, era). A ticket's price per board per draw is the running sum of
# the tiers it bought, and every running sum is distinct within a game and era
# - which is what makes the price a complete statement of what was bought.
# Not published in any results feed, so unlike prize divisions there is nothing
# to read these from at runtime; tools/verify_pools.py is the guard that makes
# a price change loud instead of silent.
TIER_PRICES = {
    ("lotto", "ithuba"): [(0, 100, 500), (1, 101, 250), (2, 102, 250)],
    ("lotto", "sizekhaya"): [(0, 100, 500), (1, 101, 250), (2, 102, 250)],
    ("powerball", "ithuba"): [(0, 100, 500), (1, 101, 250)],
    ("powerball", "sizekhaya"): [(0, 100, 1000), (1, 101, 500)],
    ("daily", "ithuba"): [(0, 100, 300), (1, 101, 150)],
    # Daily Lotto Plus ran 2025-09-21 to 2026-05-31 only, then was withdrawn.
    ("daily", "sizekhaya"): [(0, 100, 300)],
}


def entered_pools(game: str, bought: datetime, cost: float, paid_lines: int,
                  ndraws: int) -> tuple[list[Pool] | None, bool]:
    """Which pools this ticket's price paid for, base tier first.

    -> ([(plus_flag, pool_id), ...], resolved), or (None, False) when the price
    matches no tier. It never guesses: a price that does not divide evenly over
    the lines and draws, or whose unit matches no running total, comes back
    unresolved for the caller to report. Rounding one onto a valid tier is
    exactly the silent wrong answer this derivation exists to replace.
    """
    tiers = TIER_PRICES[(game, era(bought))]
    # A message with no board lines, or one claiming zero draws, must never
    # reach the divide - both are unresolved, not a crash.
    if paid_lines and ndraws:
        # Whole cents on both sides. A quotient taken in floats can arrive as
        # 7.499999... and miss its tier, which would degrade the ticket to
        # name-only scoring - the behaviour being fixed here.
        unit, remainder = divmod(round(cost * 100), paid_lines * ndraws)
        if remainder == 0:
            cumulative, pools = 0, []
            for plus_flag, pool_id, increment in tiers:
                cumulative += increment
                pools.append((plus_flag, pool_id))
                if cumulative == unit:
                    return pools, True
    return None, False


class Ticket:
    def __init__(self, game: str, plus_flag: int, pool_id: int, start: datetime,
                 ndraws: int, boards: list[Board], ref: str, cost: float,
                 pools: list[Pool], bought: datetime, resolved: bool,
                 oversized: Iterable[str] = (), short_boards: Iterable[str] = ()) -> None:
        self.game, self.plus_flag, self.pool_id = game, plus_flag, pool_id
        self.start, self.ndraws, self.boards, self.ref = start, ndraws, boards, ref
        # cost is the total the SMS charged for the whole ticket - every board,
        # draw and tier - and is canonical. pools is what scoring iterates.
        self.cost, self.pools, self.bought = cost, pools, bought
        # False when the price matched no tier, so pools fell back to the game
        # name alone. Counted and printed rather than quietly accepted.
        self.resolved = resolved
        # Labels of boards too big for one line of the game (INV-67). Trailing
        # and defaulted, so a Ticket built directly - every verifier fixture -
        # is not oversized.
        self.oversized = list(oversized)
        # Labels of boards holding too few numbers for one line (INV-191).
        self.short_boards = list(short_boards)
        # Set by load() from the dump row (LOTTO-0062 s4.2). None means a
        # ticket built outside load() - a fixture - and never "known".
        self.sender: "str | None" = None
        self.sender_known: "bool | None" = None

    def __repr__(self) -> str:
        return f"<{self.ref} {self.game} x{self.ndraws} from {self.start.date()}>"


def _purchase_head(body: str) -> re.Match[str] | None:
    """The first line's match where it is a purchase of a game in GAME_MAP.

    Old format ends "... for 1 draw(s)"; new format ends at the game name.
    All three groups are named and read by name: Python numbers named groups
    alongside unnamed ones, so a positional read here breaks silently the
    moment another capture is added ahead of it - and a parse() that returns
    None for every message costs all 558 tickets with no error.

    None for a line over MAX_HEAD_CHARS too; _overlong_purchase() reads those.
    """
    line = body.split("\n")[0].strip()
    if len(line) > MAX_HEAD_CHARS:
        return None
    head = re.search(
        r"Played R(?P<cost>[\d,.]+) (?P<name>[A-Za-z0-9 ]+?)"
        r"(?: for (?P<ndraws>\d+) draw\(?s?\)?)?\s*$",
        line,
    )
    return head if head and head["name"].strip().lower() in GAME_MAP else None


# An amount and a game this app knows, wherever they stand in a line. No part
# can give back what another took, so its cost grows with the length alone.
_NAMES_A_GAME = re.compile(
    r"Played R[\d,.]+ +(?i:" + "|".join(sorted(GAME_MAP, key=len, reverse=True))
    + r")(?![A-Za-z0-9])")


def _overlong_purchase(body: str) -> bool:
    """True when the first line names a purchase but is too long to be read."""
    line = body.split("\n")[0].strip()
    return len(line) > MAX_HEAD_CHARS and _NAMES_A_GAME.search(line) is not None


def _rands(text: str) -> float:
    """"1,234.50" as a number. Raises ValueError on one that is not an amount."""
    digits = text.replace(",", "")
    if len(digits) > MAX_AMOUNT_CHARS:
        raise ValueError("an amount too long to be one")
    return float(digits)


def _ball(text: str) -> int:
    """One number of a board line. Raises ValueError on one too long to be one."""
    if len(text.lstrip("-")) > MAX_BALL_DIGITS:
        raise ValueError("a number too long to be a ball")
    return int(text)


def _boards(game: str, body: str) -> tuple[list[Board], list[str], list[str]]:
    """-> (paid lines, labels of oversized boards, labels of short boards).

    Raises ValueError as _ball() does.

    Board lines read "A: 08 14 27 33 41 -07". A Multiplay ticket also lists its
    derived 6-number combinations on their own lines; what excludes those is
    the absent "X: " label, NOT their indentation - the line is stripped
    first. They are re-derived from the board below instead.

    Each number is separated from the next rather than `(?:-?\\d+\\s*)+`, whose
    `\\s*` matches empty: that form partitions a digit run every way there is
    before failing, so one crafted SMS hangs every later run for good - the
    record stays in the dump. Measured 2026-09-02: 1.2s at 24 digits, and the
    strict form rejects no board line in the dump.
    """
    boards: list[Board] = []
    oversized: list[str] = []
    short: list[str] = []
    found = [(bm.group(1), bm.group(2).split()) for line in body.split("\n")
             if (bm := re.match(r"^([A-Z]): (-?\d+(?:\s+-?\d+)*)\s*$", line.strip()))]
    # The most numbers a board may hold here. A ticket whose Multiplay boards
    # make too many lines together expands none of them (INV-67).
    most = LINE_SIZE.get(game, MAX_MULTIPLAY)
    if game == "lotto" and MAX_MULTIPLAY_LINES < sum(
            comb(len(nums), 6) for _label, nums in found if 6 < len(nums) <= most):
        most = 6
    for label, nums in found:
        # Counted before the split below, so a PowerBall board's size
        # includes its PowerBall - mains plus special, as INV-67 defines.
        too_big = len(nums) > most
        if too_big:
            oversized.append(label)
        if len(nums) < FULL_LINE[game]:
            short.append(label)
        if game == "powerball":
            # New format marks the PowerBall with "-"; old format doesn't,
            # but it is always the final number either way.
            boards.append(
                (label, [_ball(n) for n in nums[:-1]], _ball(nums[-1].lstrip("-")))
            )
        elif game == "lotto" and len(nums) > 6 and not too_big:
            # Multiplay: more than 6 picks, played as every 6-number combination of
            # them, each a separate paid line that wins independently.
            picks = [_ball(n) for n in nums]
            for i, combo in enumerate(combinations(picks, 6), 1):
                boards.append((f"{label}{i}", list(combo), None))
        else:
            boards.append((label, [_ball(n) for n in nums], None))
    return boards, oversized, short


def parse(body: str, bought: datetime | None = None) -> Ticket | None:
    """Return a Ticket, or None if this SMS is not a ticket purchase.

    None also answers a purchase whose date, draw count, amount or numbers
    cannot be read; unread_purchases() counts those, so none is lost in silence.

    `bought` is when the ticket was paid for, which selects the price era. It
    falls back to the first draw date for callers holding a message without its
    dump row - but the two differ by 1-4 days on most tickets, so load() passes
    the real thing rather than relying on the fallback.
    """
    head = _purchase_head(body)
    if not head:
        return None
    game, plus_flag, pool_id = GAME_MAP[head["name"].strip().lower()]

    # The regexes settle the SHAPE, never the values: `(\w{3})` admits
    # "Xyz", `(\d{2})/(\d{2})` admits 32/13, and `[\d,.]+` admits "1.2.3".
    # Each of those raises ValueError out of parse(), and LOTTO-0001 §4.1 promises the
    # opposite - "if they are not, tickets.py::parse() returns None and they
    # are inert". Nothing upstream catches it, so one malformed record took
    # out the whole ledger: every ticket, on the page and in the terminal.
    # The admission filter deliberately does not guarantee only lottery
    # messages arrive, so an ordinary VAS message or a bank wording change is
    # enough to trigger it. Same shape parse_payout() already uses.
    try:
        cost = _rands(head["cost"])
        boards, oversized, short = _boards(game, body)

        if m := re.search(r"Date (\d{2})/(\d{2})/(\d{4})", body):  # old format
            start = datetime(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            ndraws = int(head["ndraws"] or 1)
        elif m := re.search(
                r"Date (\d{2}) (\w{3}) (\d{4}) \(for (\d+) draws?\)", body):
            start = datetime(
                int(m.group(3)), MONTHS.index(m.group(2)) + 1, int(m.group(1))
            )
            ndraws = int(m.group(4))
        else:
            return None
    except ValueError:
        return None
    # Subtracted, not added to: a skewed phone clock can date the SMS itself so
    # late that adding a year to it raises.
    if ndraws > MAX_DRAWS or start - (bought or clock.now()) > MAX_START_AHEAD:
        return None

    bought = start if bought is None else bought
    # Multiplay is already expanded above, so one board here is one paid line -
    # which is what the price was charged per, and what it must be divided by.
    pools, resolved = entered_pools(game, bought, cost, len(boards), ndraws)
    if pools is None:
        pools = [(plus_flag, pool_id)]  # unresolved: fall back to the name
    # The top tier the PRICE paid for, which is not always the tier the SMS
    # names. These two are for display and per-ticket summaries; scoring
    # iterates pools, never these.
    plus_flag, pool_id = pools[-1]

    ref = m.group(0) if (m := re.search(r"Ref:(VAS\d+)", body)) else "?"
    return Ticket(
        game, plus_flag, pool_id, start, ndraws, boards,
        ref.replace("Ref:", ""), cost, pools, bought, resolved, oversized, short,
    )


# A prize payment. The bank sends one per paying draw, so a ticket entered in
# several draws is paid several times - the unit of reconciliation is the
# REFERENCE, never the payment (LOTTO-0029 INV-41). The amount's length is
# bounded, commas included, because an endless run of digits makes the pattern
# try every way to split it; _rands() refuses less than this lets through.
PAYOUT = re.compile(r"winnings of R([\d,]{1,20}\.?\d{0,20}) for ticket ref:\s*(VAS\d+)", re.I)


class Payout:
    def __init__(self, ref: str, cents: int, received: datetime | None) -> None:
        # Whole cents, and an int on purpose: this is the figure a computed win
        # is compared against, and money compared in rands disagrees with
        # itself (LOTTO-0029 INV-42).
        self.ref, self.cents, self.received = ref, cents, received
        self.sender: "str | None" = None         # load_payouts() sets both
        self.sender_known: "bool | None" = None

    def __repr__(self) -> str:
        return f"<paid {self.ref} {self.cents}c>"


def parse_payout(body: str, received: datetime | None = None) -> Payout | None:
    """Return a Payout, or None if this SMS is not a prize payment.

    The mirror of parse(), and the two are disjoint by construction. A purchase
    debit reads "R<amount> paid from Acc. NNNN to VAS... LOTTO" - money LEAVING
    the account - and names a game, which is why it cleared the old import
    filter while a payout, which names no game, never did (LOTTO-0030).

    Do NOT widen this toward "paid" or a bare "R... VAS...": that counts the 14
    debits in this dump as winnings, so lifetime "paid" grows by what the user
    SPENT. LOTTO-0010 made exactly that mistake against those debits before the
    real payouts existed to compare them with. LOTTO-0029 INV-40.
    """
    m = PAYOUT.search(body)
    if not m:
        return None
    try:
        cents = round(_rands(m.group(1)) * 100)
    except ValueError:
        # A body matching the shape whose amount will not parse is a corrupt
        # record, not a prize of R0.00. Dropping it routes it to INV-47's
        # census; returning 0 would price it, which is the mistake INV-22
        # already forbids on the scoring side (LOTTO-0029 §6).
        return None
    return Payout(m.group(2), cents, received)


# The dump's record boundary: adb's `Row: N address=` at the start of a line.
# Every writer guards it and every reader splits on it, so there is one copy
# (tools/import_adb.py keeps its own, held to this one by verify_watch.py,
# because it imports nothing of the project).
BOUNDARY = re.compile(r"^Row: (\d+) address=", re.M)


def rows(raw: str) -> list[tuple[str, int, str]]:
    """Split a dump into (address, date_ms, body) triples, unparsed.

    The dump format's ONE reader. `watch_sms.py` appends to the same file and
    has to know what is already in it to avoid writing a message twice, so the
    split lives here rather than in load(): two readers of one format agree
    today and drift later, and a drifted reader would silently duplicate every
    record it failed to recognise (LOTTO-0003 INV-34).

    A record runs from its `Row: N address=` header to the line before the next
    one, so a body may span lines - 561 of the 951 records held on 2026-08-13
    do. Rows that do not match the shape are dropped, as they always were.

    A body carrying its OWN `Row: N address=` line therefore forges a record,
    and this reader cannot tell one from a real boundary: the format has no
    escaping, so the guard has to sit on the writing side.
    Both writers guard it. `watch_sms.py::format_row` does so as it appends,
    and the adb bulk import pipes through `tools/import_adb.py` (LOTTO-0061),
    which decides by the record index adb numbers from 0. Measured 2026-09-02:
    no body in the dump carries the shape.

    A boundary follows a newline and nothing else, so `raw` must come from
    read_dump(): a text-mode read turns a lone CR into a newline, and a body
    holding CR then a header would read back as a second record (LOTTO-0108).
    A record's own CRs are then read as newlines, which is what the text-mode
    read did, so a message that reached the dump with CRLF or CR line breaks
    keys exactly as the same message written with LF - otherwise append_new()
    would re-append it on every catch-up. 190 records held on 2026-11-28
    carry a CR in the address.
    """
    out = []
    for row in BOUNDARY.split(raw)[2::2]:  # [before, index, record, ...]
        row = row.replace("\r\n", "\n").replace("\r", "\n")
        if m := re.match(r"([^,]*), date=(\d+), body=(.*)", row, re.S):
            out.append((m.group(1), int(m.group(2)), m.group(3).strip()))
    return out


def read_dump(path: str = "lotto_sms_raw.txt") -> str:
    """-> The dump's text exactly as stored: no newline translation.

    The one way to read the dump for rows(); see its docstring for why
    newline="" matters. Raises OSError on a missing dump, as open() does.
    """
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
        return fh.read()


# Who the bank sends from, read off the dump on 2026-10-15 (LOTTO-0062 s2). A
# new name the bank starts using is added here BY HAND, once the page has
# flagged it and the user has judged it the bank's: learning senders by
# itself would teach the app to trust a forger after their first message.
# This makes a forgery visible, not impossible - an SMS sender ID is not
# authenticated, and reconcile() never trusting the SMS is the containment.
KNOWN_SENDERS = frozenset({"STDBANK"})
LEGACY_PREFIX = "27839"               # the numeric era's shared prefix
LEGACY_DIGITS = 16                    # every numeric sender's length, after "+"
LEGACY_UNTIL = datetime(2025, 3, 1)   # naive SAST, exclusive; the era ended 2025-02-26


def normalise_sender(address: object) -> str:
    """Uppercase, every non-alphanumeric character removed (INV-72).

    The current sender reaches the dump in three spellings that differ only by
    a trailing space or newline; all three must read as one name. A letter or
    digit of any script is kept, so another name never reads as the bank's.
    """
    return "".join(c for c in str(address).upper() if c.isalnum())


def sender_known(address: object, received: datetime) -> bool:
    """Is this one of the senders the bank is known to use? (INV-73)

    The one current name, or the legacy era's numeric shape received before
    the era closed. `received` is the phone's receipt time, which a sender
    cannot choose. False for anything else, an empty address included - and
    False never drops a record: it only flags it (INV-74).
    """
    n = normalise_sender(address)
    if n in KNOWN_SENDERS:
        return True
    return (len(n) == LEGACY_DIGITS and n.isascii() and n.isdigit()
            and n.startswith(LEGACY_PREFIX) and received < LEGACY_UNTIL)


def terminal_safe(s: object) -> str:
    """Third-party text, safe to print to a terminal (CWE-150).

    SMS bodies and feed labels are outside this project's control and reach
    stdout verbatim, where a C0 escape or a bidi override drives the terminal
    emulator instead of being read. Tab and newline survive because they are
    layout; everything unprintable becomes U+FFFD.
    """
    return "".join(
        c if c in "\t\n" or c.isprintable() else "�" for c in str(s)
    )


def records(path: str = "lotto_sms_raw.txt") -> list[Record]:
    """-> [(address, received, body)], the dump read once for all three loaders.

    `received` is the SAST datetime of Android's SMS timestamp. Pass the list
    as `recs` to load(), load_payouts() and newest_record_date() to read the
    dump once per build (LOTTO-0133). Raises OSError on a missing dump.
    """
    out = []
    for address, date_ms, body in rows(read_dump(path)):
        # Android's SMS timestamp, in milliseconds since the epoch. SAST on
        # both sides of the era comparison: HANDOVER is a naive SAST
        # datetime, and reading this as UTC - or as the machine's own zone,
        # which is what fromtimestamp() alone did - would put a ticket bought
        # between 00:00 and 02:00 SAST on handover day in the wrong era, the
        # one case this field exists to get right (clock.py, INV-64).
        # `date=(\d+)` is unbounded, so a skewed phone clock or a shifted
        # KDE Connect struct can carry a value clock.from_ms() cannot
        # represent. Skipping the record keeps the other tickets; letting
        # it raise loses all of them.
        try:
            out.append((address, clock.from_ms(date_ms), body))
        except (ValueError, OverflowError, OSError):
            continue
    return out


def load(path: str = "lotto_sms_raw.txt", recs: list[Record] | None = None) -> list[Ticket]:
    out = []
    for address, bought, body in records(path) if recs is None else recs:
        if t := parse(body, bought):
            # Kept whatever the sender: a filter here would turn a bank
            # renaming its sender into imports silently stopping (INV-74).
            t.sender = normalise_sender(address)
            t.sender_known = sender_known(address, bought)
            out.append(t)
    return out


def unread_purchases(recs: list[Record]) -> int:
    """How many records are a purchase of a known game that parse() refused.

    Such a ticket is in no list, so without this count it would vanish
    (LOTTO-0001 INV-155). The page and the tray's notice both say it.
    """
    return sum(1 for _address, bought, body in recs
               if (_purchase_head(body) or _overlong_purchase(body))
               and parse(body, bought) is None)


def newest_record_date(today: date, path: str = "lotto_sms_raw.txt",
                       recs: list[Record] | None = None) -> date | None:
    """-> The SAST date of the dump's newest record of ANY kind, or None.

    Every kind counts, because this answers "is the phone still reaching us?",
    and a payout proves that as well as a purchase does (LOTTO-0034 INV-82). A
    record dated after `today` is ignored: one skewed phone clock would otherwise
    silence the stale-data notice for as long as that date stays in the future.
    Raises OSError on a missing dump, as load() does.
    """
    days = [r[1].date() for r in (records(path) if recs is None else recs)]
    return max((d for d in days if d <= today), default=None)


def load_payouts(path: str = "lotto_sms_raw.txt",
                 recs: list[Record] | None = None) -> list[Payout]:
    """-> [Payout], every prize the bank says it paid.

    Reads through rows() - the dump format's ONE reader (LOTTO-0003 INV-34) -
    exactly as load() does. A second reader of one format agrees today and
    drifts later, and this file now has two message kinds to keep in step.
    """
    out = []
    for address, paid, body in records(path) if recs is None else recs:
        if p := parse_payout(body, paid):
            p.sender = normalise_sender(address)        # kept either way, as
            p.sender_known = sender_known(address, paid)  # load() keeps tickets
            out.append(p)
    return out
