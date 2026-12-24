#!/usr/bin/env python3
"""One view of every draw, across both eras.

Two sources, because neither alone covers the ticket history:
  - official Sizekhaya API  2026-06-01 onward (authoritative, has payouts)
  - za.national-lottery.com archive, earlier   (scraped, numbers only)
    back to backfill.FIRST_YEAR, the year of the earliest purchase SMS

Where they overlap the two agree exactly (148 draws across all six pools --
`python3 tools/verify_sources.py`), so the official one wins on conflict and
the archive fills in behind it.

Every draw is normalised to:
    {"date": "YYYY-MM-DD", "main": [int...], "special": int|None,
     "issue": int|None, "source": "api"|"archive"}
`issue` is the draw number, present only for API draws - it is what the
payout lookup needs, which is why archive-era wins cannot price themselves.
"""

import bisect
import datetime
import json
import os

import clock
from backfill import ARCHIVE, SHAPE, SLUGS
from results import draws as api_draws
from tickets import HANDOVER

# winPoolName as the API reports it, per (game, plusFlag)
POOL_NAMES = {
    ("lotto", 0): "LOTTO",
    ("lotto", 1): "LOTTO PLUS 1",
    ("lotto", 2): "LOTTO 5 MAX",
    ("powerball", 0): "PowerBall",
    ("powerball", 1): "PowerBall XTRA",
    ("daily", 0): "DAILY LOTTO",
    ("daily", 1): "DAILY LOTTO PLUS",  # none from the handover on: ARCHIVE_ONLY
}

# Pools the official feed never carried from the handover on, whose draws and
# prizes come from the scraped archive alone. Declared rather than inferred,
# because a pool with no feed rows is otherwise a renamed pool, which must stay
# loud (ADR-0014).
ARCHIVE_ONLY = {("daily", 1)}

# The feed is read only from the licence handover on; the archive owns every
# earlier draw. Seen 2026-11-11 (LOTTO-0098): the feed began listing Daily Lotto
# and Daily Lotto Plus for 2026-02 to 2026-05, every one dated a day before its
# own draw number says, and "official wins on overlap" let them replace the
# archive's correct draws. The user chose this cut over judging each record.
FEED_FROM = HANDOVER.date().isoformat()


# The feed is read a page at a time, newest first, until a page reaches back
# past the handover or runs short (LOTTO-0112). One page of 400 once held
# every feed-era draw, but the rows grow every week, and a single page would
# silently lose the oldest ones. The cap is a refusal, not a truncation: a
# feed that never reaches the handover is not one this code understands.
FEED_PAGE = 400
FEED_PAGES_MAX = 50

# Numbers per feed row, from the archive's own SHAPE: the mains, then the
# special ball where the game has one (§4.3, the special ball is last).
FEED_BALLS = {pool: SHAPE[slug][0] + int(SHAPE[slug][1])
              for slug, pool in SLUGS.items()}


def feed_date(row):
    """A feed record's draw date in SAST, "YYYY-MM-DD", or None where its
    drawTime is not a UTC timestamp. The feed reports UTC (measured
    2026-11-28: "2026-11-27T19:00:00Z" for a 21:00 draw)."""
    try:
        return clock.from_utc_iso(row.get("drawTime")).date().isoformat()
    except ValueError:
        return None


def in_feed_era(row):
    """True for a feed record dated on or after the handover."""
    date = feed_date(row)
    return date is not None and date >= FEED_FROM


# Per build, cleared by serve._clear_memos(): one feed read per game serves every
# pool of that game here and check.paying_combinations()'s newest rows too.
_feed: dict = {}


def _draw_number(row):
    """The feed row's draw number, or None where it is not one. It becomes part
    of a cache file name, so nothing but digits may pass."""
    issue = str(row.get("wagerIssue"))
    return row["wagerIssue"] if issue.isascii() and issue.isdigit() else None


def _ahead_of_feed(by_date, listed):
    """The archive's feed-era draws newer than every drawn row the feed lists.

    Their prizes may not be published yet, so they are still to come until the
    feed has them (LOTTO-0001 INV-167). An older one fills a feed gap and stays.
    """
    newest = max(listed, default="")
    return [d for d, draw in by_date.items()
            if draw["source"] == "archive" and d >= FEED_FROM and d > newest]


# The fields of a feed record anything here reads. The memo keeps these alone:
# whole records held about 1.4 MB through a build (measured 2026-12-05).
FEED_KEYS = ("drawTime", "wagerIssue", "winNumList", "winPoolName")


def feed_rows(game):
    """Every feed record for `game` back to the handover, newest first,
    holding FEED_KEYS only."""
    if game not in _feed:
        _feed[game] = [{k: r[k] for k in FEED_KEYS if k in r}
                       for r in _feed_rows(game)]
    return _feed[game]


def _feed_rows(game):
    rows = []
    for page in range(1, FEED_PAGES_MAX + 1):
        got = api_draws(game, FEED_PAGE, page=page)
        rows += got
        if len(got) < FEED_PAGE or any(not in_feed_era(r) and feed_date(r) for r in got):
            return rows
    raise RuntimeError(
        f"the {game} feed did not reach back to {FEED_FROM} in {FEED_PAGES_MAX} "
        f"pages of {FEED_PAGE}; refusing a draw list with its oldest draws missing")

# Every per-build memo here (_feed, _cache, _holes, _archive, _date_index) is cleared
# by serve._clear_memos(); a new one must be added there.
_cache: dict = {}

# (game, plus_flag) -> the dates of past draws whose feed row could not be read
# and which no other source holds, sorted. all_draws() fills it; an entry whose
# draws include one is not checkable (crosses_hole(), LOTTO-0001 INV-166).
_holes: dict = {}

# The archive file parsed once per build, keyed by its path, not once per pool.
_archive: dict = {}


def archive_pools():
    """The archive's {"game:plus_flag": {date: row}}, or {} with no archive."""
    if ARCHIVE not in _archive:
        if os.path.exists(ARCHIVE):
            with open(ARCHIVE, encoding="utf-8") as fh:
                _archive[ARCHIVE] = json.load(fh)
        else:
            _archive[ARCHIVE] = {}
    return _archive[ARCHIVE]


def all_draws(game, plus_flag):
    """Every known draw for one game/pool, oldest first.

    A past draw the feed lists but this cannot read goes into _holes instead,
    unless the archive holds it: leaving it out unmarked would let covered()
    slide an entry on to the next draw, which the ticket did not enter. A draw
    listed with no numbers has not been held, or never will be, and marks none.
    """
    key = (game, plus_flag)
    if key in _cache:
        return _cache[key]

    by_date = {}

    for date, row in archive_pools().get(f"{game}:{plus_flag}", {}).items():
        by_date[date] = {
            "date": date,
            "main": row["main"],
            "special": row["special"],
            "issue": None,
            "source": "archive",
        }

    want = POOL_NAMES[key]
    today = clock.today()
    skipped = set()
    newer = today  # the date of the feed row before this one: newest first
    # A pool the archive owns takes nothing from the feed (ADR-0014).
    for r in feed_rows(game) if key not in ARCHIVE_ONLY else ():
        if r["winPoolName"].upper() != want.upper():
            continue
        date = feed_date(r)
        if date is None:
            # Never let it reach a cache file name, a URL or strptime.
            print(f"  SKIPPED {want}: drawTime {r.get('drawTime')!r} is not a "
                  "UTC timestamp")
            if r.get("winNumList"):
                # Drawn, on an unknown day before the row above it. The latest
                # such day is marked, so an entry that may have covered the
                # draw is caught at the cost of one that starts just after it.
                skipped.add((newer - datetime.timedelta(days=1)).isoformat())
            continue
        newer = min(today, datetime.date.fromisoformat(date))
        if date < FEED_FROM:
            continue
        # A draw the feed lists before it happens carries no numbers, and a
        # malformed one carries numbers that will not parse. Neither is a draw,
        # and int() raising here takes out every consumer of this module at
        # once - check.py, the page's build and six verifiers.
        try:
            nums = [int(n) for n in r.get("winNumList") or []]
        except (TypeError, ValueError):
            print(f"  SKIPPED {want} {date}: winNumList "
                  f"{r.get('winNumList')!r} is not a list of numbers")
            skipped.add(date)
            continue
        if not nums:
            continue  # listed, not yet drawn
        if len(nums) != FEED_BALLS[key]:
            # backfill.parse_page() drops a wrong-shaped archive row for the
            # same reason: a wrong record is worse than no record. Too few
            # numbers would move the special ball into the mains.
            print(f"  SKIPPED {want} {date}: {len(nums)} numbers, expected "
                  f"{FEED_BALLS[key]}")
            skipped.add(date)
            continue
        issue = _draw_number(r)
        if issue is None:
            print(f"  SKIPPED {want} {date}: wagerIssue "
                  f"{r.get('wagerIssue')!r} is not a draw number")
            skipped.add(date)
            continue
        special = nums[-1] if game in ("lotto", "powerball") else None
        main = nums[:-1] if special is not None else nums
        by_date[date] = {  # official wins on overlap
            "date": date,
            "main": main,
            "special": special,
            "issue": issue,
            "source": "api",
        }

    if key not in ARCHIVE_ONLY:
        listed = skipped | {d for d, draw in by_date.items() if draw["source"] == "api"}
        for date in _ahead_of_feed(by_date, listed):
            del by_date[date]
    # Today's own row may only be half published, so it is still to come.
    _holes[key] = sorted(d for d in skipped
                         if FEED_FROM <= d < today.isoformat() and d not in by_date)
    _cache[key] = sorted(by_date.values(), key=lambda d: d["date"])
    if all(k in _cache for k in POOL_NAMES):
        _archive.clear()  # every pool is built from it, so free it now
    return _cache[key]


def scorable(ticket, plus_flag):
    """False when this ticket's draws in this pool are not all known.

    Without this, a ticket bought before the archive reaches back silently
    takes the first N draws it does reach -- real draws, wrong ones -- and
    every check downstream reports it as fine because the count matches.
    LOTTO-0006 pushed the archive back to the earliest purchase SMS, so the
    window is now empty of whole tickets; what remains is a few daily/1 entries
    older than that pool's first listed draw. The guard stays: the window reopens
    the moment an older ticket is imported, which is the safe failure this
    exists for.

    The pool is passed in rather than read off the ticket: a ticket is entered
    in every tier its price paid for, and one of them can be checkable while
    another is not. A Daily Lotto Plus ticket older than daily/1's first listed
    draw is exactly that: its daily/0 entry still scores normally.

    serve.entry_reason() states the reason for each False here; a branch added
    to one must be added to the other.
    """
    # A board too big for one line of its game makes every entry of the
    # ticket unscorable, whatever its draws (LOTTO-0001 INV-67). getattr, so a
    # stand-in ticket a verifier builds without the attribute is not oversized.
    if getattr(ticket, "oversized", None):
        return False
    # No board line could be read, so no numbers are known to compare with any
    # draw: scoring it would call the ticket a loss (LOTTO-0001 INV-165).
    if not ticket.boards:
        return False
    # A board too short for one line: matching what is left could miss a prize
    # or, on PowerBall, invent one (LOTTO-0001 INV-191).
    if getattr(ticket, "short_boards", None):
        return False
    rows = all_draws(ticket.game, plus_flag)
    return (bool(rows) and ticket.start.strftime("%Y-%m-%d") >= rows[0]["date"]
            and not crosses_hole(ticket, plus_flag))


def crosses_hole(ticket, plus_flag):
    """True when a draw this entry covers could not be read (INV-166).

    A hole is one of the entry's draws when fewer known draws than it paid for
    lie between its start and the hole.
    """
    rows = all_draws(ticket.game, plus_flag)
    holes = _holes.get((ticket.game, plus_flag))
    if not holes:
        return False
    dates = _dates(ticket.game, plus_flag, rows)
    start = ticket.start.strftime("%Y-%m-%d")
    first = bisect.bisect_left(dates, start)
    return any(bisect.bisect_left(dates, hole) - first < ticket.ndraws
               for hole in holes if hole >= start)


def covered(ticket, plus_flag):
    """The draws one entry actually covers: first N on or after its start.

    Empty for an entry predating all known draws -- see scorable(). Callers
    must treat empty as "cannot be checked", never as "did not win".
    """
    if not scorable(ticket, plus_flag):
        return []
    rows = all_draws(ticket.game, plus_flag)
    first = bisect.bisect_left(_dates(ticket.game, plus_flag, rows),
                               ticket.start.strftime("%Y-%m-%d"))
    return rows[first:first + ticket.ndraws]


# (game, plus_flag) -> (rows, their dates), for covered()'s bisect. The rows are
# kept and compared by identity because verifiers seed _cache with their own.
_date_index: dict = {}


def _dates(game, plus_flag, rows):
    held = _date_index.get((game, plus_flag))
    if held is None or held[0] is not rows:
        held = _date_index[(game, plus_flag)] = (rows, [d["date"] for d in rows])
    return held[1]
