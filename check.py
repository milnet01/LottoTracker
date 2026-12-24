#!/usr/bin/env python3
"""Score every ticket against every draw it covers, across both eras.

Prize lookup differs by era, which is the only real complexity here:
  - API draws (2026-06-01 on) carry a draw number, so divisions() prices them
  - archive draws do not, so the payout page for that date is scraped instead
  - Daily Lotto takes the page in both eras, and the feed only as an estimate (INV-90)

Payout pages are cached on disk; feed divisions are memoised for one run, and
the page's build also keeps settled draws' on disk (results.kept_tables()).
"""

import http.client
from collections import Counter
from datetime import datetime, timedelta

import clock
import paths
from backfill import payouts
from history import (
    ARCHIVE_ONLY,
    FEED_FROM,
    POOL_NAMES,
    all_draws,
    covered,
    feed_rows,
    scorable,
)
from results import divisions
from tickets import load, load_payouts, records, terminal_safe, unread_purchases

CLAIM_DAYS = 365  # SA prizes expire a year after the draw

# Main balls drawn per game, which bounds INV-26's reach domain below.
MAINS = {"lotto": 6, "powerball": 5, "daily": 5}

# The first Lotto draw whose payout pages carry a plain "2" row (INV-79). All
# three pools change on this draw.
PLAIN_TWO_FROM = "2025-09-24"

# Memos, cleared by serve._clear_memos() before and after each build; a new
# memo must be added there.
_paying = {}  # paying_combinations(): {(game, plus_flag, pool_id): {label: division}}
_retired = {}
_drifted = {}


def paying_combinations(game, plus_flag=0, pool_id=100):
    """Match combinations that pay, read from a live draw rather than hardcoded.

    Per pool, not per game: Lotto 5 Max and PowerBall XTRA do not share the
    base pool's division set, so one lookup applied to all of them would drop
    a genuine win whose division exists only in the pool it was won in.

    Raises on both ways this can fail to be a complete answer: no draw to read
    the divisions from, and a division read but unnameable (INV-26).
    """
    key = (game, plus_flag, pool_id)
    if key not in _paying and (game, plus_flag) in ARCHIVE_ONLY:
        _paying[key] = archive_divisions(game, plus_flag)
    if key not in _paying:
        # ONE pool-name table, history.POOL_NAMES, and two filters that read
        # it: this one and history.all_draws(), both on winPoolName. Change how
        # feed rows are picked in one and change the other. The same feed read,
        # too: history's memo answers it, newest first (LOTTO-0133).
        want = POOL_NAMES[(game, plus_flag)].upper()
        rows = [x for x in feed_rows(game) if x["winPoolName"].upper() == want]
        if not rows:
            # Returning {} here would score every line in the pool as a loss
            # with no diagnostic - the "no data reads as no win" failure this
            # project exists to avoid.
            raise RuntimeError(
                f"no recent draw for {game} plusFlag={plus_flag}: cannot "
                f"establish which divisions pay, so nothing can be scored"
            )
        # The newest row may be a draw not yet held, whose division table is
        # still empty, and an empty table scores the whole pool as losses
        # (ADR-0010). The row before it has been drawn.
        levels = []
        # No date given, so a build never answers this from disk (INV-138).
        for row in rows[:2]:
            if levels := divisions(game, row["wagerIssue"], pool_id, plus_flag):
                break
        if not levels:
            raise RuntimeError(
                f"{game} plusFlag={plus_flag} pool {pool_id}: the feed's newest "
                f"draws carry no division table, so nothing can be scored"
            )
        table = {lvl["matches"].upper().strip(): lvl["winLevelName"] for lvl in levels}
        # INV-26. check()'s pay gate is a string join, so a division no label
        # this project can build will ever equal is a hole that scores exactly
        # its own winners as losers and leaves every other division looking
        # healthy - the same silent drop as the empty set above, one step
        # finer. A table with a hole in it is not a partial answer to return.
        if strays := sorted(set(table) - buildable_labels(game)):
            raise RuntimeError(
                f"{game} plusFlag={plus_flag} pool {pool_id} pays "
                f"{', '.join(repr(s) for s in strays)}, which no label this "
                f"project builds can equal: the feed's division grammar moved, "
                f"so every win in those divisions would be scored as a loss"
            )
        _paying[key] = table
    return _paying[key]


def archive_divisions(game, plus_flag):
    """paying_combinations() for a pool the feed never carried (ADR-0014).

    Read from the results page of the pool's newest draw, so the divisions are
    still read and never hardcoded (INV-5). A division's number is its place
    counted from the top match. Raises for paying_combinations()'s reasons, and
    on a page without its top row or with a gap below it: every win in the
    missing division would read as a loss. A missing BOTTOM row cannot be told
    from a game that pays nothing there.

    Builds labels with no special ball only, which fits daily/1, the one pool
    in ARCHIVE_ONLY. A Lotto or PowerBall pool added there would raise here.
    """
    rows = all_draws(game, plus_flag)
    page = payouts(game, plus_flag, rows[-1]["date"]) if rows else {}
    named = {
        site_label(game, hits, False): api_label(game, hits, False)
        for hits in range(MAINS[game] + 1)
    }
    ran = [label for label in reversed(named) if label in page]
    whole = list(reversed(named))[:len(page)]
    if not page or ran != whole:
        raise RuntimeError(
            f"{game} plusFlag={plus_flag}: its newest results page carries "
            f"divisions {sorted(page)}, which cannot be read as a complete set, "
            f"so nothing in this pool can be scored"
        )
    return {named[label]: f"DIV {n}" for n, label in enumerate(ran, 1)}


def match(ticket, board, draw):
    """-> (main hits, special hit)"""
    nums = board[1]
    hits = len(set(nums).intersection(draw["main"]))
    if ticket.game == "powerball":
        return hits, board[2] == draw["special"]
    if ticket.game == "lotto":
        return hits, draw["special"] in nums
    return hits, False


def api_label(game, hits, special):
    """The API's own division label for this match, in the API's grammar.

    check() gates on this string, so a label the feed never publishes drops
    every win in that division with no error (LOTTO-0027). Two of the three
    forms below were wrong until 2026-08-03: the feed spells the PowerBall out
    in full where this built an abbreviation, and it names the PowerBall-only
    division with no digit and no plus sign at all, where this built both. 53
    wins read as losses. tools/verify_pools.py asserts that every division the
    feed publishes is reachable from here, which is what caught it, and
    paying_combinations() now raises on one that is not (INV-26).
    """
    if not special:
        return f"MATCH {hits}"
    if game == "lotto":
        return f"MATCH {hits} + BONUS"
    return "MATCH POWERBALL" if hits == 0 else f"MATCH {hits} + POWERBALL"


def match_domain(game):
    """Every (hits, special) pair match() can return for this game.

    The domain is bounded on purpose, and both bounds carry weight: sweeping
    wider than the game's main-ball count weakens the guards that read it
    silently, and trying a special hit for Daily Lotto would too - match()
    returns special=False for it unconditionally, so "MATCH 3 + POWERBALL" is a
    label daily can never produce in production and must not count.
    """
    specials = (False, True) if game in ("lotto", "powerball") else (False,)
    return [(hits, special) for hits in range(MAINS[game] + 1) for special in specials]


def buildable_labels(game):
    """Every division label api_label() can return for this game (INV-26)."""
    return {api_label(game, hits, special) for hits, special in match_domain(game)}


def site_label(game, hits, special):
    tag = " + Bonus" if game == "lotto" else " + PowerBall"
    return f"{hits}" + (tag if special else "")


def paying_label(pays, game, hits, special, plain_two=False):
    """The label in `pays` this match is paid under, or None when it won nothing.

    Lotto's Division 8 is one division with two names, "2 + Bonus" and a plain
    "2", so a set naming either one names it (INV-31). Two mains without the
    bonus take it only where the draw's page says they were paid: `plain_two`,
    from plain_two_pays(). No other division has a second name.

    check() scores by this, priced() finds the feed's row by it and
    the retired_divisions() and drifted_divisions() reports ask it, so a
    division is reported exactly when its winners are dropped.
    """
    label = api_label(game, hits, special)
    if label in pays:
        return label
    if game == "lotto" and hits == 2 and (special or plain_two):
        other = api_label(game, hits, not special)
        return other if other in pays else None
    return None


def plain_two_pays(game, plus_flag, draw, hits, special):
    """Did two mains WITHOUT the bonus pay on this draw? (INV-79, LOTTO-0033)

    Lotto's bottom division (Division 8) paid "2 + Bonus" until 2025-09-20. From
    2025-09-24 to the June 2026 handover the payout pages call it a plain "2",
    and the bank paid two mains with no bonus on those draws: 56 of 57 draws
    matched one bank message to the cent, measured 2026-10-30. The current
    division set has no such tier, so check() would drop these as losses.

    PLAIN_TWO_FROM only says where to ask. The page still decides, and pages
    before it are never fetched: every losing line with two mains would cost a
    scrape, for a question the bank's record already answers for those years.
    """
    if game != "lotto" or hits != 2 or special:
        return False
    # Not by the source: an archive draw can fill a gap in the feed's own era.
    if not PLAIN_TWO_FROM <= draw["date"] < FEED_FROM:
        return False
    table = payouts(game, plus_flag, draw["date"])
    if "2" not in table and "2 + Bonus" not in table:
        # Every page carries Division 8 under one of its names (INV-31), so its
        # row was not read, and False here would score two mains as a loss.
        raise RuntimeError(
            f"lotto/{plus_flag} draw {draw['date']}: its payout page carries no "
            f"row for two numbers, so whether two mains paid cannot be read"
        )
    return "2 + Bonus" not in table


def retired_divisions(game, plus_flag=0, pool_id=100):
    """Divisions this pool's ARCHIVE era paid that the current set cannot name.

    paying_combinations() reads the division set from the pool's NEWEST draw,
    and check() drops any line whose label is absent from it. A division that
    existed before the June 2026 handover and has no current equivalent takes
    every one of its winners with it, silently: the cardinal rule in its
    omission form, one step earlier than INV-22's money path, where the line
    never reaches pricing at all (INV-31, LOTTO-0023).

    **Per pool, and one payout page - not one per draw.** What moves at a
    handover is the pool's division STRUCTURE, so the last archive draw before
    the break samples the era that ended. Asking the question per line instead
    would scrape a payout page per (pool, draw) scored, because every LOSING
    line reaches this same branch: hundreds of fetches to answer a structural
    question six of them settle.

    **Division 8's two names are one division.** Lotto archive pages call it
    "2 + Bonus" on some draws and a plain "2" on others; both state "eight
    prize divisions" and carry eight rows. paying_label() decides which current
    division a row is paid under, for this report and for check() alike.

    **A row label site_label() cannot build is reported too**, as the page
    spells it: no line can ever match it, so its winners would be dropped.
    """
    key = (game, plus_flag, pool_id)
    if key not in _retired:
        # Before the handover only: a later archive draw, filling a gap in the
        # feed, samples the era that follows the one asked about.
        old = [d for d in all_draws(game, plus_flag)
               if d["source"] == "archive" and d["date"] < FEED_FROM]
        if not old:
            _retired[key] = []
            return _retired[key]
        table = payouts(game, plus_flag, old[-1]["date"])
        if not table:
            # INV-31's own named break mode. An empty table misses every
            # site_label lookup below, so the gap comes back empty and the run
            # reads clean - the silence this report exists to prevent. priced()
            # raises on the identical condition.
            raise RuntimeError(
                f"{game}/{plus_flag} pool {pool_id}: the archive payout page "
                f"for {old[-1]['date']} carries no division rows, so no "
                f"retired division can be detected"
            )
        pays = paying_combinations(game, plus_flag, pool_id)
        tiers = {site_label(game, *tier): tier for tier in match_domain(game)}
        gap = set(table) - set(tiers)
        for row in set(table) & set(tiers):
            hits, special = tiers[row]
            plain_two = plain_two_pays(game, plus_flag, old[-1], hits, special)
            if paying_label(pays, game, hits, special, plain_two) is None:
                gap.add(api_label(game, hits, special))
        _retired[key] = sorted(gap)
    return _retired[key]


def drifted_divisions(game, plus_flag=0, pool_id=100):
    """Divisions this pool's OLDEST feed draw paid that the current set cannot name.

    retired_divisions()'s question for the feed era (2026-06-01 on), which INV-31
    does not reach: paying_combinations() reads the newest draw, so a division
    the feed itself later dropped would take its older winners with it, silently
    (LOTTO-0105 (c), INV-121). One divisions() call per pool, memoised there.
    The oldest draw samples the start of the era, so a division that came and
    went between the two ends is not seen.

    Raises on an empty division list, as retired_divisions() does: an empty set
    names nothing and would read clean.
    """
    key = (game, plus_flag, pool_id)
    if key not in _drifted:
        fed = [d for d in all_draws(game, plus_flag) if d["issue"] is not None]
        if not fed:
            _drifted[key] = []
            return _drifted[key]
        levels = divisions(game, fed[0]["issue"], pool_id, plus_flag, fed[0]["date"])
        if not levels:
            raise RuntimeError(
                f"{game}/{plus_flag} pool {pool_id}: the feed's draw "
                f"{fed[0]['issue']} lists no divisions, so a division the feed "
                f"dropped since cannot be detected"
            )
        old = {lvl["matches"].upper().strip() for lvl in levels}
        pays = paying_combinations(game, plus_flag, pool_id)
        named = {api_label(game, *tier) for tier in match_domain(game)
                 if paying_label(pays, game, *tier)}
        _drifted[key] = sorted(old - named)
    return _drifted[key]


def daily_page_price(ticket, plus_flag, draw, hits, special):
    """A Daily Lotto draw's prize from its results page, or None (INV-90).

    The page equalled the bank's message when measured on 2026-10-30, and the
    feed's figure did not; LOTTO-0157 later found the feed had been asked for the
    wrong draw. None means the page cannot say yet, usually because the
    draw is too recent, and never that the prize was zero. A page carrying
    prizes but not this match raises: it has spoken, and the feed is wrong.
    """
    try:
        table = payouts(ticket.game, plus_flag, draw["date"])
    except (OSError, http.client.HTTPException):
        # URLError and HTTPError are both OSError: the page is not there. A page
        # cut off part way raises IncompleteRead, which is not.
        return None
    if not table:
        return None
    label = site_label(ticket.game, hits, special)
    if label not in table:
        raise RuntimeError(
            f"daily/{plus_flag} draw {draw['date']}: won {label!r} but its "
            f"results page lists prizes without that row - cannot price a known win"
        )
    return table[label]


def amount(ticket, plus_flag, pool_id, draw, hits, special):
    """What this match paid, in rands: priced() without its estimate flag.

    No production caller: check() prices through priced(). Kept as the seam
    tools/verify_pools.py's INV-22 probes call.
    """
    return priced(ticket, plus_flag, pool_id, draw, hits, special)[0]


def priced(ticket, plus_flag, pool_id, draw, hits, special):
    """(rands, estimate) for this match. Raises if the price cannot be read.

    `estimate` is True only for a Daily Lotto prize taken from the feed because
    its results page cannot say yet (INV-90), and the page says so beside it.

    The pool comes from the entry being scored, never from the ticket's top
    tier: each tier runs its own draw with its own prize pool, so pricing a
    lotto/0 win off a Lotto Plus 2 ticket's pool 102 table is wrong money in
    both directions.

    **There is no "did not win" answer here** (INV-22). check() calls this only
    after the combination matched a paying division, so every call prices a line
    already known to have won. A lookup that finds nothing therefore means the
    source could not be read - not that the prize was zero - and returning 0.0
    for it is the "no data reads as no win" failure on the money path itself,
    landing as a figure indistinguishable from a real losing line. A division
    that genuinely paid nothing is a different thing and still returns its own
    0.0, because the source stated it.
    """
    where = f"{ticket.game}/{plus_flag} pool {pool_id} draw {draw['date']}"
    estimate = False
    if draw["issue"] is not None:
        if ticket.game == "daily":
            price = daily_page_price(ticket, plus_flag, draw, hits, special)
            if price is not None:
                return price, False
            estimate = True
        want = api_label(ticket.game, hits, special)
        rows = divisions(ticket.game, draw["issue"], pool_id, plus_flag, draw["date"])
        names = {lvl["matches"].upper().strip() for lvl in rows}
        paid_as = paying_label(names, ticket.game, hits, special)
        for lvl in rows:
            if lvl["matches"].upper().strip() == paid_as:
                return lvl["winAmount"] / 100, estimate
        raise RuntimeError(
            f"{where}: won {want!r} but the API's division table "
            f"{'is empty' if not rows else 'does not carry that label'} - "
            f"cannot price a known win"
        )
    table = payouts(ticket.game, plus_flag, draw["date"])
    if (exact := site_label(ticket.game, hits, special)) in table:
        return table[exact], False
    # Pre-handover Lotto draws did not all share one division structure: some
    # list a bottom tier of "2 + Bonus", others a plain "2". When the
    # bonus-qualified label is absent, the plain match is the tier that paid.
    # Lotto only: a PowerBall page's plain row is a different, smaller division.
    plain = str(hits)
    if ticket.game == "lotto" and plain in table:
        return table[plain], False
    raise RuntimeError(
        f"{where}: won {exact!r} but the payout page "
        f"{'could not be parsed' if not table else f'carries no {exact!r} or {plain!r} row'}"
        f" - cannot price a known win"
    )


def claim_deadline(drawn, today):
    """-> (expired, expires) for a win drawn on `drawn`, judged at `today`.

    `expires` is the LAST day a claim is accepted: CLAIM_DAYS after the draw.
    A win is expired only from the day after, so on its expiry date it still
    reads unexpired. Both boundaries are pinned by LOTTO-0058's case in
    tools/verify_payouts.py - a one-sided test passes a defect arriving from
    the other side.
    """
    return ((today - drawn).days > CLAIM_DAYS,
            (drawn + timedelta(days=CLAIM_DAYS)).date().isoformat())


def check(tickets=None, today=None):
    """-> list of win dicts, oldest first.

    One ticket is one entry per pool it was entered in, not one entry: a PLUS
    game cannot be bought alone, and each tier draws separately for its own
    prize pool. Scoring only the top tier checked 558 of 1,233 paid entries.
    """
    tickets = tickets if tickets is not None else load()
    today = today or clock.now()
    wins = []
    for t in tickets:
        for plus_flag, pool_id in t.pools:
            if not scorable(t, plus_flag):
                continue  # reported per entry; never scored, never a loss
            pays = paying_combinations(t.game, plus_flag, pool_id)
            # Per entry, not per board: covered() walks the pool's whole draw
            # list and returns the same answer for every board on the ticket.
            drawn_over = covered(t, plus_flag)
            for board in t.boards:
                for d in drawn_over:
                    hits, special = match(t, board, d)
                    plain_two = plain_two_pays(t.game, plus_flag, d, hits, special)
                    label = paying_label(pays, t.game, hits, special, plain_two)
                    if label is None:
                        continue
                    drawn = datetime.strptime(d["date"], "%Y-%m-%d")
                    expired, expires = claim_deadline(drawn, today)
                    rands, estimate = priced(t, plus_flag, pool_id, d, hits, special)
                    wins.append(
                        {
                            "ref": t.ref,
                            "game": t.game,
                            "plus_flag": plus_flag,
                            "pool_id": pool_id,
                            "line": board[0],
                            # The numbers themselves, both sides, reported by
                            # the engine that matched them rather than re-derived
                            # by a consumer: serve.py adds no second opinion
                            # about scoring (LOTTO-0035). board is
                            # (label, mains, special); special is None for any
                            # game without one.
                            "numbers": list(board[1]),
                            "special": board[2],
                            "drawn_main": list(d["main"]),
                            "drawn_special": d.get("special"),
                            "date": d["date"],
                            "division": pays[label],
                            "matched": site_label(t.game, hits, special),
                            "amount": rands,
                            "estimate": estimate,
                            "source": d["source"],
                            "expired": expired,
                            "expires": expires,
                        }
                    )
    return sorted(wins, key=lambda w: w["date"])


def uncheckable_report(tickets):
    """-> (lines, counts) for the entries nothing can score.

    Never let "no results available" read as "did not win". At entry
    granularity that rule has a case it did not have before: a ticket can be
    checkable in one pool and not another, so the count of uncheckable ENTRIES
    is reported, and the tickets behind it are split into wholly and partly
    uncheckable. A partly uncheckable ticket is still scored on its remaining
    pools and must never be counted as excluded.

    counts["wholly"] and counts["partly"] are the ticket lists themselves, so
    a caller can check that they do not overlap without recomputing them.
    """
    # scorable() once per entry; everything below reads these verdicts.
    verdicts = [(t, [(pf, scorable(t, pf)) for pf, _ in t.pools]) for t in tickets]
    entries = [(t, pf) for t, v in verdicts for pf, _ in v]
    bad = [(t, pf) for t, v in verdicts for pf, ok in v if not ok]
    # The boards FIRST (LOTTO-0001 INV-67, INV-165, INV-191): they are the cause
    # whatever the pool's draws, and filing one under too_old would blame the
    # archive. One reason each, in serve.entry_reason()'s order.
    odd_board, no_board, short_board, rest = [], [], [], []
    for t, pf in bad:
        (odd_board if getattr(t, "oversized", None)
         else no_board if not t.boards
         else short_board if getattr(t, "short_boards", None)
         else rest).append((t, pf))
    no_pool = [(t, pf) for t, pf in rest if not all_draws(t.game, pf)]
    too_old, unread_draw = [], []
    for t, pf in rest:
        if rows := all_draws(t.game, pf):
            early = t.start.strftime("%Y-%m-%d") < rows[0]["date"]
            # A draw that could not be read is the only ground left
            # (LOTTO-0001 INV-166).
            (too_old if early else unread_draw).append((t, pf))

    hurt = [(t, v) for t, v in verdicts if not all(ok for _, ok in v)]
    partly = [t for t, v in hurt if any(ok for _, ok in v)]
    wholly = [t for t, v in hurt if not any(ok for _, ok in v)]

    lines = []
    if bad:
        lines.append(
            f"{len(bad)} of {len(entries)} ENTRIES CANNOT BE CHECKED. "
            f"They are not counted below, and are NOT losses."
        )
        if odd_board:
            lines.append(
                f"  {len(odd_board)} on a ticket whose board holds more numbers "
                f"than one line of its game"
            )
        if no_board:
            lines.append(
                f"  {len(no_board)} on a ticket whose message has no board line "
                f"this app can read"
            )
        if short_board:
            lines.append(
                f"  {len(short_board)} on a ticket whose board holds fewer numbers "
                f"than one line of its game"
            )
        if too_old:
            earliest = min(all_draws(t.game, pf)[0]["date"] for t, pf in too_old)
            lines.append(
                f"  {len(too_old)} predate all draw data for their pool "
                f"(earliest: {earliest})"
            )
        if no_pool:
            # Per entry, not per ticket: the ticket's own plus_flag is its top
            # paid tier, so a ticket uncheckable only in lotto/1 would name
            # lotto/2 here.
            pools = sorted({f"{t.game}/{pf}" for t, pf in no_pool})
            lines.append(
                f"  {len(no_pool)} in a pool no results source carries: "
                f"{', '.join(pools)}"
            )
        if unread_draw:
            lines.append(
                f"  {len(unread_draw)} covering a draw whose result could not be read"
            )
        lines.append(
            f"  affecting {len(wholly)} tickets wholly and {len(partly)} "
            f"tickets partly"
        )
        lines.append("    a partly-checkable ticket IS scored on its remaining pools, below")

    counts = {
        "entries": len(entries),
        "uncheckable": len(bad),
        "odd_board": len(odd_board),
        "no_board": len(no_board),
        "short_board": len(short_board),
        "too_old": len(too_old),
        "no_pool": len(no_pool),
        "unread_draw": len(unread_draw),
        "wholly": wholly,
        "partly": partly,
    }
    return lines, counts


def disagreement_reason(category, gap, tix, ref_wins, ref_payouts, newest_paid):
    """Why a `low` or `high` reference differs: a REASON_NOTE key (INV-80).

    `gap` is paid minus computed, in cents. Each answer must be read from the
    data, and a reference that fits none reads "unnamed", which is the pile
    sign of success 5 wants empty. It names the disagreement and settles nothing:
    no figure or category moves (INV-43).

    The estimate is asked last, after every reason the figures can show
    exactly, and only for a gap smaller than the estimated prizes themselves:
    an estimate elsewhere on the ticket does not explain a missing payment.
    """
    estimated = sum(round(w["amount"] * 100) for w in ref_wins if w.get("estimate"))
    otherwise = "feed_price" if abs(gap) < estimated else "unnamed"
    if category == "low":
        if not all(scorable(t, pf) for t in tix for pf, _ in t.pools):
            return "unscorable_entry"
        same = Counter((p.cents, str(p.received)[:10]) for p in ref_payouts)
        if gap == sum(cents * (n - 1) for (cents, _), n in same.items()):
            return "repeated_message"
        return otherwise
    per_draw = {}
    for w in ref_wins:
        per_draw[w["date"]] = per_draw.get(w["date"], 0) + round(w["amount"] * 100)
    if -gap == sum(c for date, c in per_draw.items() if date >= newest_paid):
        return "after_last_message"
    if -gap in per_draw.values():
        return "no_message_for_draw"
    return otherwise


def reconcile(tickets, wins, payouts):
    """-> records, one per reference the bank paid OR the app computed a win for.

    The bank's own statement of what it paid is the only external ground truth
    this project has; everything else verifies the code against its own inputs.
    So a disagreement is FLAGGED, never resolved in the SMS's favour: `wins` is
    read and returned untouched (LOTTO-0029 INV-43, user decision 2026-08-13).

    `wins` is the WHOLE of check()'s output, expired lines included - not the
    unexpired lines alone - because the bank's
    payouts are lifetime and a prize paid in 2025 is still money it paid.

    Each record: ref, paid_cents, computed_cents, category, first_win, reason.
    `reason` is set on `low` and `high` only (INV-80).
    `computed_cents` is THREE-valued and the three must not converge, which is
    this project's cardinal rule at this layer (INV-43):
        None  no entry could be scored - not checkable, and not a zero
        0     checked; total prize zero, either nothing won or a division the
              source itself priced at R0.00
        int   the summed prize of its winning lines
    So `computed_cents` never answers "did it win?" - `first_win` does.

    NOTE the `payouts` parameter shadows `backfill.payouts` (the archive price
    scraper this module imports and priced() calls) for the length of this
    function. Nothing here needs it, so there is no bug; LOTTO-0029 §4.3 sets
    the name. Reach for a price inside here and you get a list.
    """
    # No payout parsed at all means the bank's wording moved, and every scored
    # reference would otherwise satisfy `unpaid` - announcing prizes nobody was
    # ever paid. The guard lives HERE and not only in the report, so the page
    # (LOTTO-0032) cannot render the fictions either. INV-47.
    if not payouts:
        return []

    paid, ref_payouts = {}, {}
    for p in payouts:
        paid[p.ref] = paid.get(p.ref, 0) + p.cents  # 77 refs are paid twice+
        ref_payouts.setdefault(p.ref, []).append(p)
    newest_paid = max((str(p.received)[:10] for p in payouts if p.received), default="")

    # A ticket with no Ref: parses to the "?" sentinel. No payout can carry
    # that string, so such tickets never join - but two of them would sum under
    # one key and surface as a spurious `unpaid`. Dropped from both sides.
    by_ref = {}
    for t in tickets:
        if t.ref != "?":
            by_ref.setdefault(t.ref, []).append(t)

    won, first, ref_wins = {}, {}, {}
    for w in wins:
        if w["ref"] == "?":
            continue
        ref_wins.setdefault(w["ref"], []).append(w)
        # Whole cents. priced() returns float rands, and a sum of divisions
        # compared in rands can miss its equal by one part in 10^13 (INV-42).
        won[w["ref"]] = won.get(w["ref"], 0) + round(w["amount"] * 100)
        if w["ref"] not in first or w["date"] < first[w["ref"]]:
            first[w["ref"]] = w["date"]

    out = []
    for ref in sorted(set(paid) | set(won)):
        tix = by_ref.get(ref, [])
        p = paid.get(ref)
        if not tix:
            computed = None
        elif ref in won:
            computed = won[ref]
        elif any(covered(t, pf) for t in tix for pf, _ in t.pools):
            # covered, not scorable: a ticket whose draws are all still to
            # come was checked against nothing, so it is None (ADR-0006).
            computed = 0
        else:
            computed = None

        # ORDER IS THE CONTRACT (INV-45). As an unordered set these overlap: a
        # reference with no ticket has no entries, so "every entry is scorable"
        # is vacuously true of it and it would match `unexplained` too.
        if not tix:
            category = "no_ticket"
        elif p is None:
            category = "unpaid"
        elif ref in won:
            # On the PRESENCE of a winning line, never its value: a division
            # the source prices at R0.00 is still a win, and a `0 < computed`
            # bound would drop it out of every category.
            category = "agree" if p == computed else "low" if computed < p else "high"
        elif all(covered(t, pf) for t in tix for pf, _ in t.pools):
            category = "unexplained"
        else:
            # An entry nothing can score MAY be what the bank paid on, so this
            # is not a verdict that the app was right. Keeping it apart from
            # `unexplained` is what stops the real leads being buried (INV-44).
            category = "unscored"

        reason = None
        if category in ("low", "high"):
            reason = disagreement_reason(category, paid[ref] - won[ref], tix, ref_wins[ref],
                                         ref_payouts[ref], newest_paid)
        out.append({
            "ref": ref,
            "paid_cents": p,
            "computed_cents": computed,
            "category": category,
            "first_win": first.get(ref),
            "reason": reason,
        })
    return out


def trusted_payouts(bank_paid):
    """The payouts from a sender the bank is known to use (LOTTO-0001 INV-77).

    `is True`, not truthiness: None means a payout built outside load_payouts()
    - nobody checked who sent it - and that must count as unknown, never as
    trusted. Only payment_status()'s records are built from this list; the
    reconciliation report still runs over every payout, and LOTTO-0062 still
    lists the unknown ones.
    """
    return [p for p in bank_paid if p.sender_known is True]


# Category -> payment state (LOTTO-0001 s4.4, INV-69). Every category not
# named here reads "unknown", so a reordering of reconcile() can never make a
# win read as paid.
PAYMENT_OF = {"agree": "paid", "low": "paid", "high": "partly paid", "unpaid": "unpaid"}


def payment_status(wins, records):
    """-> a copy of each win, in order, with payment, ref_paid_cents and
    ref_computed_cents added (LOTTO-0011). Pure; neither input is modified.

    The unit is the REFERENCE (LOTTO-0029 INV-41): every win on one reference
    shares its answer. No record for the reference - including every reference
    when `records` is empty, INV-47's no-payout-data case - reads "unknown":
    missing data never reads as paid.
    """
    by_ref = {r["ref"]: r for r in records}
    out = []
    for w in wins:
        r = by_ref.get(w["ref"])
        d = dict(w)
        d["payment"] = PAYMENT_OF.get(r["category"], "unknown") if r else "unknown"
        d["ref_paid_cents"] = r["paid_cents"] if r else None
        d["ref_computed_cents"] = r["computed_cents"] if r else None
        out.append(d)
    return out


# Printed in this order, newest concern first; reconcile_report() walks it, so a
# category added here is printed. Every category is REPORTED; none is asserted -
# tools/verify_payouts.py says why.
CATEGORY_NOTE = {
    "unpaid": "computed a win the bank has no record of paying",
    "low": "the app computed LESS than the bank paid",
    "high": "the app computed MORE than the bank paid",
    "unexplained": "paid, every entry checkable, and no win found",
    "no_ticket": "paid on a reference with no purchase SMS",
    "unscored": "paid, but an entry nothing can score may be why",
    "agree": "the bank and this app agree exactly",
}

# Why a `low` or `high` reference differs (INV-80). "unnamed" is the one to fix.
REASON_NOTE = {
    "unscorable_entry": "an entry nothing can score, such as Daily Lotto Plus, may have won",
    "repeated_message": "the bank sent the same amount twice on one day",
    "feed_price": "a Daily Lotto prize is an estimate until its results page is out",
    "after_last_message": "drawn after the newest bank message in the dump",
    "no_message_for_draw": "the dump holds no bank message for one draw",
    "unnamed": "NO REASON FOUND",
}


def reconcile_report(records):
    """-> (lines, counts), deliberately the shape uncheckable_report() returns.

    One convention for both consumers - the terminal here, and the page in
    LOTTO-0032 - rather than two that agree today.
    """
    if not records:
        return ([
            "NO PAYOUT DATA: no message in the dump parses as a prize payment.",
            "  Nothing below is compared against the bank. This is NOT agreement",
            "  - a change to the bank's wording looks exactly like never winning.",
        ], {})

    counts = {k: 0 for k in CATEGORY_NOTE}
    for r in records:
        counts[r["category"]] += 1

    # `computed_cents` is three-valued, and None means NOTHING COULD BE SCORED.
    # Folding it in as 0 prices those references at nothing and charges the
    # whole of their payout to the gap - the cardinal rule broken on the money
    # line, "not checkable" read as "checked, won nothing". The comparison is
    # therefore drawn over the references that are PAID and SCORED, on both
    # sides, and the rest are named rather than absorbed: an unpaid win has no
    # payment to compare with, so its prize is on a line of its own.
    paid = [r for r in records if r["paid_cents"] is not None]
    unpaid = [r for r in records if r["paid_cents"] is None]
    paid_total = sum(r["paid_cents"] for r in paid)
    scored = [r for r in paid if r["computed_cents"] is not None]
    unscorable = len(paid) - len(scored)
    paid_scored = sum(r["paid_cents"] for r in scored)
    computed_total = sum(r["computed_cents"] for r in scored)

    lines = [
        f"THE BANK PAID R{paid_total / 100:,.2f} over "
        f"{len(paid)} references.",
        f"  Of those, {len(scored)} could be scored: the bank paid "
        f"R{paid_scored / 100:,.2f} and this app computes "
        f"R{computed_total / 100:,.2f}.",
        "  Both figures are shown wherever they differ. Neither replaces the other.",
    ]
    if unscorable:
        lines.append(
            f"  {unscorable} reference{'s' if unscorable > 1 else ''} "
            f"{'are' if unscorable > 1 else 'is'} OUTSIDE that comparison: "
            f"nothing could be scored, which is not a zero"
        )
    if unpaid:
        unpaid_total = sum(r["computed_cents"] or 0 for r in unpaid)
        lines.append(
            f"  {len(unpaid)} more reference{'s' if len(unpaid) > 1 else ''} "
            f"with no payment, computed at R{unpaid_total / 100:,.2f}, "
            f"{'are' if len(unpaid) > 1 else 'is'} outside it too"
        )
    for key in CATEGORY_NOTE:
        if counts[key]:
            lines.append(f"  {counts[key]:4} {key:12} {CATEGORY_NOTE[key]}")
            if key in ("low", "high"):
                why = Counter(r["reason"] for r in records if r["category"] == key)
                lines += [f"       {n:4} {REASON_NOTE[k]}" for k, n in sorted(why.items())]
    gap = paid_scored - computed_total
    if gap:
        lines.append(f"  difference over the scored references: R{gap / 100:,.2f}")
    counts["paid_cents"] = paid_total
    counts["computed_cents"] = computed_total
    counts["scored"] = len(scored)
    counts["unscorable"] = unscorable
    return lines, counts


def unknown_senders(tickets, bank_paid):
    """Every purchase and payout whose sender is not one the bank is known to
    use, oldest first (LOTTO-0062 INV-75). Pure; reads no file.

    A record with sender_known None was built outside the loaders - a fixture
    - and is not listed: only load() and load_payouts() can say who sent it.
    """
    out = []
    for t in tickets:
        if t.sender_known is False:
            out.append({"kind": "purchase", "received": t.bought.strftime("%Y-%m-%d"),
                        "ref": t.ref, "sender": t.sender})
    for p in bank_paid:
        if p.sender_known is False:
            out.append({"kind": "payout", "received": p.received.strftime("%Y-%m-%d"),
                        "ref": p.ref, "sender": p.sender})
    return sorted(out, key=lambda d: d["received"])


def unknown_senders_report(flagged):
    """-> [str], the terminal lines for unknown_senders(); [] when none."""
    if not flagged:
        return []
    lines = [
        "FROM A SENDER NOT SEEN BEFORE - still counted below. If it is the bank,",
        "add the name to tickets.KNOWN_SENDERS; if not, treat the record as forged.",
    ]
    for f in flagged:
        # Both fields come from an SMS, outside this project's control (CWE-150).
        lines.append(f"  {f['received']}  {f['kind']:8}  "
                     f"{terminal_safe(f['ref'])}  from {terminal_safe(f['sender'])}")
    return lines


def division_gaps(tickets):
    """-> one record per pool with a division the current set cannot name.

    Each record: game, plus_flag, pool_id, era ("archive" for INV-31's question,
    "feed" for INV-121's) and labels. Empty is the normal answer.

    Pool-level rather than line-level, and deliberately so: the pool and the
    division label are what a reader can act on, and with no gap there are no
    dropped lines to count. If a gap ever does appear, counting the lines it
    swallows is the follow-up this makes possible - and it is only worth
    building once there is something to count (LOTTO-0023).

    A pool no source carries is skipped rather than reported here: nothing can
    be compared against an absent division set, and uncheckable_report() already
    owns that case (INV-11).
    """
    pools = sorted({(t.game, pf, pid) for t in tickets for pf, pid in t.pools})
    gaps = []
    for game, plus_flag, pool_id in pools:
        if not all_draws(game, plus_flag):
            continue
        for era, find in (("archive", retired_divisions), ("feed", drifted_divisions)):
            if labels := find(game, plus_flag, pool_id):
                gaps.append({"game": game, "plus_flag": plus_flag, "pool_id": pool_id,
                             "era": era, "labels": labels})
    return gaps


def division_gap_report(gaps):
    """-> terminal lines for division_gaps(), or [] when there is none."""
    if not gaps:
        return []
    era_words = {"archive": "archive draws", "feed": "the feed's oldest draw"}
    lines = [
        "SOME PRIZE DIVISIONS ARE NOT IN THE CURRENT DIVISION SET. Wins in "
        "them are dropped below, and are NOT losses."
    ]
    for g in gaps:
        lines.append(
            f"  {g['game']}/{g['plus_flag']} pool {g['pool_id']}: "
            f"{era_words[g['era']]} paid "
            f"{', '.join(repr(x) for x in g['labels'])}, which the current "
            f"division set does not name"
        )
    return lines


def unread_report(recs, all_tickets):
    """-> [str], what the dump holds that could not be read as a ticket.

    INV-155's notice for the terminal, and INV-192's: with no ticket at all
    there is nothing to score, and the caller must print no total after it.
    """
    lines = []
    if unread := unread_purchases(recs):
        lines.append(
            f"{unread} PURCHASE MESSAGE{'S' if unread > 1 else ''} COULD NOT BE "
            f"READ. {'They are' if unread > 1 else 'It is'} not counted below, "
            f"and {'are NOT losses' if unread > 1 else 'is NOT a loss'}."
        )
    if not all_tickets:
        lines.append(
            "NO TICKET WAS FOUND in the imported messages, so nothing was "
            "checked. This is NOT zero wins: a change to the bank's wording "
            "looks like this."
        )
    return lines


if __name__ == "__main__":
    # paths.DUMP, not the loaders' relative default, so this runs from any folder.
    recs = records(paths.DUMP)
    all_tickets = load(paths.DUMP, recs)
    unread_lines = unread_report(recs, all_tickets)
    if unread_lines:
        print("\n".join(unread_lines))
        print()
    if not all_tickets:
        raise SystemExit(1)
    # Not `payouts`: that name is backfill's scraper, which priced() calls.
    bank_paid = load_payouts(paths.DUMP, recs)
    wins = check(all_tickets)

    # A price matching no known board price means the tiers could not be
    # derived and the ticket fell back to its printed name - the behaviour this
    # scoring replaced. Loud, because the fallback is invisible otherwise.
    # Not a ticket whose boards make it uncheckable: it is not scored at all, so
    # "only the pool their name states is scored" would be false of it.
    # uncheckable_report() names it instead.
    unresolved = [t for t in all_tickets
                  if not t.resolved and t.boards and not t.oversized
                  and not t.short_boards]
    if unresolved:
        print(
            f"{len(unresolved)} tickets have a price matching no board price on "
            f"record, so only the pool their name states is scored. Check the "
            f"price table in tickets.py against the operator's current prices."
        )
        print()

    # LOTTO-0062: before the wins, so a forged record is read before its effect.
    sender_lines = unknown_senders_report(unknown_senders(all_tickets, bank_paid))
    if sender_lines:
        print("\n".join(sender_lines))
        print()

    lines, _ = uncheckable_report(all_tickets)
    if lines:
        print("\n".join(lines))
        print()

    # Silent today by design: it prints only when a division actually went
    # missing, and none has (INV-31, INV-121).
    gone_lines = division_gap_report(division_gaps(all_tickets))
    if gone_lines:
        print("\n".join(gone_lines))
        print()

    # The bank's own record, against ours (LOTTO-0029). Every win, expired ones too:
    # the payouts are lifetime, so a prize paid in 2025 is still money paid.
    # No guard here on purpose. records() above reads the dump and raises if
    # it is missing, so the only OSError this could catch is a real I/O
    # failure - and swallowing it replaces INV-47's loud NO PAYOUT DATA notice
    # with silence, which is the one outcome that invariant forbids.
    paid_lines, _ = reconcile_report(reconcile(all_tickets, wins, bank_paid))
    if paid_lines:
        print("\n".join(paid_lines))
        print()

    # LOTTO-0011: only a win the bank has no record of paying in full keeps
    # its deadline. The records here are a SECOND reconcile() over the trusted
    # payouts alone, so a forged "winnings paid" text cannot hide an unpaid win
    # (LOTTO-0001 INV-77); the report above still covered every payout.
    status = payment_status(wins, reconcile(all_tickets, wins, trusted_payouts(bank_paid)))
    waiting = sorted((w for w in status if not w["expired"] and w["payment"] != "paid"),
                     key=lambda w: w["expires"])
    print(f"{len(wins)} winning lines total; {len(waiting)} not yet paid")
    print("NOT YET PAID - wins the bank has no record of paying in full, "
          "soonest deadline first:")
    for w in waiting:
        # ref comes from an SMS and division from the feed; both are outside
        # this project's control and go straight to a terminal (CWE-150).
        line = (
            f"  {w['date']}  {terminal_safe(w['ref'])}  "
            f"{w['game']}/{w['plus_flag']}  line {w['line']:3}  "
            f"{terminal_safe(w['division']):6} (match {w['matched']})  "
            f"R{w['amount']:>9,.2f}  {w['payment']}  expires {w['expires']}"
        )
        if w["payment"] == "partly paid":
            line += (f"  (the bank paid R{w['ref_paid_cents'] / 100:,.2f} of "
                     f"R{w['ref_computed_cents'] / 100:,.2f} on this ticket)")
        print(line)
    # No sum of the not-yet-paid amounts: a partly paid reference's unpaid
    # share is unknown, so any total would be a guess (LOTTO-0001 s4.4).
    print(f"(lifetime total incl. expired: R{sum(w['amount'] for w in wins):,.2f})")
