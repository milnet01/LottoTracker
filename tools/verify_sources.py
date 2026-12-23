#!/usr/bin/env python3
"""LOTTO-0001 INV-3: the two results sources agree wherever they overlap.

Set-based on purpose. The archive sorts numbers ascending; the API preserves
drawn order. Comparing them as lists reports every single draw as a conflict.
"""

import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import backfill  # noqa: E402
from backfill import parse_page  # noqa: E402
from history import ARCHIVE, POOL_NAMES, in_feed_era  # noqa: E402
from results import draws  # noqa: E402

# Pools the feed never carried from the handover on, so zero OVERLAP is the
# expected state and not the rot signal the floor below is looking for. The
# archive alone holds their draws (ADR-0014), and main() fails if it holds none.
EXPECTED_EMPTY = {("daily", 1)}


def parse_page_reads_months():
    """LOTTO-0001 §6: a month the scraper cannot read drops ONE row, loudly.

    It raised KeyError on an abbreviated month and lost the whole page
    (LOTTO-0007 (b)). Pure - no archive, no network - so it runs first.
    """
    row = ('<tr><a href="/lotto/results/{d}-{m}-2026">x</a>'
           '<ul class="balls"><li class="ball">1</li><li class="ball">2</li>'
           '<li class="ball">3</li><li class="ball">4</li>'
           '<li class="ball">5</li><li class="ball">6</li>'
           '<li class="ball bonus-ball">7</li></ul></tr>')
    html = "".join(row.format(d=d, m=m) for d, m in (
        (2, "september"), (5, "sep"), (9, "sept"), (12, "ma"), (16, "foo")))
    rows, unread = parse_page(html, "lotto")
    got = sorted(rows)
    want = ["2026-09-02", "2026-09-05", "2026-09-09"]
    if got != want or unread != 2:
        print(f"  MONTHS: parsed {got}, {unread} unread, expected {want}, 2 unread")
        return False
    return True


def build_asks_only_for_years_a_game_ran():
    """LOTTO-0085: a closed game's other years are 404s, and build() refuses on one.

    Pure, like the case above: fetch() is replaced and the cache is a temp
    folder, so nothing touches the site or the real cache.
    """
    with stub_archive({}, "2026-11-28") as asked:
        try:
            backfill.build(range(2022, 2028))
        except RuntimeError:
            pass  # every page is empty here; only the years asked are read
    got = sorted(y for slug, y in asked if slug == "daily-lotto-plus")
    full = sorted(y for slug, y in asked if slug == "daily-lotto")
    if got != [2025, 2026] or full != list(range(2022, 2028)):
        print(f"  YEARS: daily-lotto-plus asked {got}, daily-lotto asked {full}")
        return False
    return True


def feed_before_handover_is_ignored():
    """LOTTO-0098: a feed record dated before the handover never replaces the archive.

    Seen 2026-11-11: the feed began listing Daily Lotto and Daily Lotto Plus
    draws for 2026-02 to 2026-05, each dated a day early against its own draw
    number, and all_draws() let them overwrite the archive's correct draws.
    Pure: the feed and the archive are both stand-ins, so nothing is fetched.
    """
    import tempfile

    import history

    early, late = "2026-02-17", "2026-06-02"
    archive = {"daily:0": {early: {"main": [3, 17, 24, 26, 31], "special": None},
                           late: {"main": [5, 6, 7, 8, 9], "special": None}}}
    feed = [  # `early` is a misdated pre-handover row; `late` is after it
        {"winPoolName": "Daily Lotto", "drawTime": f"{early}T20:00:00Z",
         "winNumList": ["1", "9", "15", "16", "21"], "wagerIssue": "2531"},
        {"winPoolName": "DAILY LOTTO", "drawTime": f"{late}T19:00:00Z",
         "winNumList": ["5", "6", "7", "8", "9"], "wagerIssue": "2637"},
    ]

    def fake_feed(_game, _count=10, page=1):
        return feed if page == 1 else []

    saved = (history.ARCHIVE, history.api_draws, dict(history._cache))
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "archive.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(archive, fh)
        history.ARCHIVE = path
        history.api_draws = fake_feed
        history._cache.clear()
        history._feed.clear()  # a memoised real feed would answer for fake_feed
        try:
            got = {d["date"]: d for d in history.all_draws("daily", 0)}
        finally:
            history.ARCHIVE, history.api_draws = saved[0], saved[1]
            history._cache.clear()
            history._feed.clear()
            history._holes.clear()
            history._cache.update(saved[2])
    ok = True
    if got.get(early, {}).get("source") != "archive":
        print(f"  HANDOVER: {early} came from {got.get(early, {}).get('source')!r}"
              " - a pre-handover feed record replaced the archive")
        ok = False
    if got.get(late, {}).get("source") != "api":
        print(f"  HANDOVER: {late} came from {got.get(late, {}).get('source')!r}"
              " - the feed is no longer used after the handover")
        ok = False
    return ok


def listing(slug, dates):
    """A stand-in archive page: one row per date, the shape SHAPE wants."""
    n_main, special = backfill.SHAPE[slug]
    cls = "powerball" if slug.startswith("powerball") else "bonus-ball"
    months = {v: k for k, v in backfill.MONTHS.items()}
    out = []
    for date in dates:
        y, m, d = date.split("-")
        balls = "".join(f'<li class="ball">{n}</li>' for n in range(1, n_main + 1))
        if special:
            balls += f'<li class="ball {cls}">9</li>'
        out.append(f'<tr><a href="/{slug}/results/{int(d)}-{months[int(m)]}-{y}">x</a>'
                   f'<ul class="balls">{balls}</ul></tr>')
    return "".join(out)


@contextlib.contextmanager
def stub_archive(pages, today):
    """backfill with its cache in a temp folder, `today` fixed, and fetch()
    answering from `pages` ({(slug, year): html}). Yields the asks."""
    import datetime
    import tempfile
    asked = []
    saved = (backfill.CACHE, backfill.fetch, backfill.clock.today)
    with tempfile.TemporaryDirectory() as tmp:
        backfill.CACHE = tmp
        backfill.fetch = lambda slug, y: asked.append((slug, y)) or pages.get((slug, y), "")
        backfill.clock.today = lambda: datetime.date.fromisoformat(today)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                yield asked
        finally:
            backfill.CACHE, backfill.fetch, backfill.clock.today = saved


def archive_refuses_holes():
    """LOTTO-0112: a year whose page lists no draws, or is missing (404), is a
    hole, refused unless nothing has been drawn that year yet; a past year's page saved while that
    year was still running is fetched again. Pure: nothing touches the site."""
    ok = True

    def full(year):
        return {(s, year): listing(s, [f"{year}-03-04"]) for s in backfill.SLUGS}

    def outcome(pages, years, today):
        with stub_archive(pages, today) as asked:
            try:
                backfill.build(years)
            except RuntimeError as e:
                return str(e), asked
        return None, asked

    # A past year that answers with no draws.
    pages = full(2024)
    pages[("lotto", 2024)] = "<html>no rows</html>"
    err, _ = outcome(pages, range(2024, 2025), "2026-11-28")
    if not (err and "lotto 2024" in err):
        print(f"  HOLES: an empty lotto 2024 page was accepted ({err!r})")
        ok = False
    # The current year before any draw: nothing to list, nothing missing.
    err, _ = outcome({}, range(2027, 2028), "2027-01-01")
    if err:
        print(f"  HOLES: 1 January, before any draw, was refused: {err}")
        ok = False
    # The same day, when the site has no page for the new year yet. A 404 once
    # a draw has passed, and any other error, is still refused.
    import urllib.error

    def refused(code, today):
        def fetch(slug, year):
            raise urllib.error.HTTPError("", code, "", {}, None)  # type: ignore[arg-type]
        with stub_archive({}, today):
            backfill.fetch = fetch
            try:
                backfill.build(range(2027, 2028))
            except RuntimeError as e:
                return str(e)
        return None

    real_rule = backfill.nothing_drawn_yet
    if os.environ.get("LOTTO_BREAK") == "early_404_refused":
        backfill.nothing_drawn_yet = lambda slug, year: False
    if os.environ.get("LOTTO_BREAK") == "every_404_empty":
        backfill.nothing_drawn_yet = lambda slug, year: True
    try:
        for code, today, want in ((404, "2027-01-01", False),
                                  (404, "2027-01-20", True),
                                  (503, "2027-01-01", True)):
            err = refused(code, today)
            if bool(err) != want:
                print(f"  HOLES: HTTP {code} on {today} was "
                      f"{'refused: ' + err if err else 'accepted'}")
                ok = False
        # A Daily Lotto draw has passed by 2 January, a Lotto one has not.
        err = refused(404, "2027-01-02") or ""
        if "daily-lotto 2027" not in err or "lotto 2027" in err.replace(
                "daily-lotto 2027", ""):
            print(f"  HOLES: on 2 January the 404s refused were {err!r}")
            ok = False
    finally:
        backfill.nothing_drawn_yet = real_rule
    # The current year once draws have happened.
    err, _ = outcome({}, range(2027, 2028), "2027-01-20")
    if not err:
        print("  HOLES: an empty page for a year with draws behind it was accepted")
        ok = False

    # A past year's page cached while that year was running is asked again;
    # one cached after the year closed is not.
    import time
    for when, want in (("2024-06-01", True), ("2025-01-02", False)):
        with stub_archive(full(2024), "2026-11-28") as asked:
            os.makedirs(backfill.CACHE, exist_ok=True)
            path = os.path.join(backfill.CACHE, "lotto-2024.html")
            with open(path, "w") as fh:
                fh.write(listing("lotto", ["2024-01-03"]))
            stamp = time.mktime(time.strptime(when + " 12", "%Y-%m-%d %H"))
            os.utime(path, (stamp, stamp))
            backfill.build(range(2024, 2025))
        if (("lotto", 2024) in asked) != want:
            print(f"  STALE CACHE: a 2024 page saved {when} was "
                  f"{'not ' if want else ''}fetched again")
            ok = False
    return ok


def unread_row_refuses_year():
    """LOTTO-0172: a year with one past draw that cannot be read is refused
    whole, so the archive already held stays. A row for a draw not held yet
    refuses nothing. Red under LOTTO_BREAK=unread_row_dropped. Pure."""
    import tempfile
    good, bad = "2026-03-03", "2026-03-10"
    whole = listing("lotto", [good, bad])
    first, last = whole.split("<tr>")[1:]
    reworded = last.replace("bonus-ball", "bonus-ball new")
    pages = {(s, 2026): listing(s, [good]) for s in backfill.SLUGS}
    ok = True
    real_parse = backfill.parse_page
    if os.environ.get("LOTTO_BREAK") == "unread_row_dropped":
        backfill.parse_page = lambda html, slug: (real_parse(html, slug)[0], 0)
    real_archive, real_build = backfill.ARCHIVE, backfill.build

    def only_2026(years=None):
        return real_build(range(2026, 2027))

    backfill.build = only_2026
    try:
        for what, row, today, refused in (
                ("a past draw with changed ball markup", reworded, "2026-03-20", True),
                ("a past draw with an unknown month",
                 last.replace("-march-", "-foo-"), "2026-03-20", True),
                ("today's draw, half published", reworded, bad, False),
                ("a listed draw with no numbers yet",
                 last.split("<li")[0] + "</ul></tr>", "2026-03-20", False)):
            pages[("lotto", 2026)] = f"<tr>{first}<tr>{row}"
            with tempfile.TemporaryDirectory() as tmp, stub_archive(pages, today):
                backfill.ARCHIVE = os.path.join(tmp, "archive.json")
                with open(backfill.ARCHIVE, "w", encoding="utf-8") as fh:
                    fh.write("held before")
                why = ""
                try:
                    backfill.write_archive()
                except RuntimeError as exc:
                    why = str(exc)
                with open(backfill.ARCHIVE, encoding="utf-8") as fh:
                    kept = fh.read() == "held before"
                cached = os.path.exists(backfill.listing_path("lotto", 2026))
            if (kept, cached, "lotto 2026" in why) != (refused, not refused, refused):
                print(f"  UNREAD ROW: {what}: archive kept {kept}, page cached {cached}, "
                      f"refusal {why!r}")
                ok = False
    finally:
        backfill.parse_page = real_parse
        backfill.ARCHIVE, backfill.build = real_archive, real_build
    return ok


def feed_rows_checked():
    """LOTTO-0112: a feed row with the wrong ball count or a drawTime that is
    not a UTC timestamp is skipped, and the feed is read past one page until
    it reaches the handover. Pure: the feed is a stand-in."""
    import datetime

    import history

    newest = datetime.date(2027, 12, 31)
    page_one = [{"winPoolName": "DAILY LOTTO",  # 400 days, all after the handover
                 "drawTime": f"{newest - datetime.timedelta(n)}T19:00:00Z",
                 "winNumList": ["1", "2", "3", "4", "5"], "wagerIssue": str(3000 - n)}
                for n in range(400)]
    page_one[0] = dict(page_one[0], winNumList=["1", "2", "3", "4"])      # one short
    page_one[1] = dict(page_one[1], drawTime="2027-13-45T19:00:00Z")      # no such day
    page_one[2] = dict(page_one[2], drawTime="2027-12-2/../../x")         # a path
    page_two = [{"winPoolName": "DAILY LOTTO", "drawTime": "2026-06-02T19:00:00Z",
                 "winNumList": ["5", "6", "7", "8", "9"], "wagerIssue": "2637"},
                {"winPoolName": "DAILY LOTTO", "drawTime": "2026-05-30T19:00:00Z",
                 "winNumList": ["5", "6", "7", "8", "9"], "wagerIssue": "2634"}]

    def fake_feed(_game, count=10, page=1):
        rows = {1: page_one, 2: page_two}.get(page, [])
        return rows[:count]

    saved = (history.ARCHIVE, history.api_draws, dict(history._cache))
    history.ARCHIVE = os.path.join(os.path.dirname(ARCHIVE), "no-such-archive.json")
    history.api_draws = fake_feed
    history._cache.clear()
    history._feed.clear()  # a memoised real feed would answer for fake_feed
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            got = {d["date"]: d for d in history.all_draws("daily", 0)}
    finally:
        history.ARCHIVE, history.api_draws = saved[0], saved[1]
        history._cache.clear()
        history._feed.clear()
        history._holes.clear()
        history._cache.update(saved[2])
    ok = True
    if "2027-12-31" in got:
        print("  FEED SHAPE: a Daily Lotto row with four numbers was kept")
        ok = False
    def real_day(text):
        try:
            return datetime.date.fromisoformat(text).isoformat() == text
        except ValueError:
            return False

    bad = sorted(k for k in got if not real_day(k))
    if bad:
        print(f"  FEED TIME: a drawTime that is not a timestamp became a date: {bad}")
        ok = False
    if "2026-06-02" not in got:
        print("  FEED PAGES: a feed-era draw on the second page was lost")
        ok = False
    if "2026-05-30" in got:
        print("  FEED PAGES: a pre-handover row on the second page was kept")
        ok = False
    return ok


def prize_tables_are_the_draws_own(by_game):
    """LOTTO-0001 INV-141: a prize table asked for by draw number is that draw's.

    The site answers an unknown field name with its newest draw's table and no
    error, so every past Lotto and PowerBall win was priced from the wrong draw
    (LOTTO-0157). Each game's oldest feed draw is compared with its own results
    page. A prize of 0 is a division nobody won, where the page shows the
    jackpot on offer instead, so those rows are left out.
    """
    import check
    from results import divisions

    ok = True
    for game, rows in by_game.items():
        pool = [r for r in rows if r["winPoolName"].upper() == POOL_NAMES[(game, 0)].upper()
                and r.get("winNumList")]
        old = min(pool, key=lambda r: r["drawTime"])
        date = old["drawTime"][:10]
        page = backfill.payouts(game, 0, date)
        fed = {lvl["matches"].upper().strip(): lvl["winAmount"]
               for lvl in divisions(game, old["wagerIssue"], 100, 0)}
        compared = 0
        for hits, special in check.match_domain(game):
            paid = fed.get(check.api_label(game, hits, special))
            shown = page.get(check.site_label(game, hits, special))
            if not paid or shown is None:
                continue
            compared += 1
            if round(shown * 100) != paid:
                print(f"  PRIZES {game} {date}: the feed's table for draw "
                      f"{old['wagerIssue']} is not that draw's ({hits} matched: "
                      f"{paid} cents against {round(shown * 100)})")
                ok = False
        if not compared:
            print(f"  PRIZES {game} {date}: nothing to compare")
            ok = False
    return ok


def main():
    if not parse_page_reads_months():
        return 1
    if not build_asks_only_for_years_a_game_ran():
        return 1
    if not feed_before_handover_is_ignored():
        return 1
    if not archive_refuses_holes():
        return 1
    if not unread_row_refuses_year():
        return 1
    if not feed_rows_checked():
        return 1
    if not os.path.exists(ARCHIVE):
        sys.exit(f"{ARCHIVE} missing - run `python3 backfill.py` first")
    archive = json.load(open(ARCHIVE))

    overlap = agree = 0
    starved, stale, unexpected = [], [], []
    # ONE fetch per GAME. draws() is not memoised (results.divisions is), and
    # POOL_NAMES has three lotto pools and two each for powerball and daily -
    # so the per-pool loop issued seven identical-per-game POSTs to a free
    # third-party endpoint for three distinct queries, and gave a transport
    # failure seven chances to abort the run instead of three.
    by_game = {}
    for (game, plus), pool in POOL_NAMES.items():
        before = overlap
        rows = archive.get(f"{game}:{plus}", {})
        if game not in by_game:
            # Only what history.all_draws() reads: before the handover the
            # archive owns the draw, and the feed's early rows are misdated
            # (LOTTO-0098), so comparing them reports the feed's error.
            by_game[game] = [r for r in draws(game, 400) if in_feed_era(r)]
        for r in by_game[game]:
            if r["winPoolName"].upper() != pool.upper():
                continue
            date = r["drawTime"][:10]
            if date not in rows:
                continue
            # Guarded the way history.all_draws() guards the same field, and
            # for its reason: a draw the feed lists before it happens carries
            # no numbers, and int() raising here aborts the run with a
            # traceback rather than a DISAGREE line.
            raw_nums = r.get("winNumList") or []
            try:
                nums = [int(n) for n in raw_nums]
            except (TypeError, ValueError):
                print(f"  SKIPPED {game}:{plus} {date}: winNumList "
                      f"{raw_nums!r} is not a list of numbers")
                continue
            if not nums:
                continue
            special = nums[-1] if game in ("lotto", "powerball") else None
            main = nums[:-1] if special is not None else nums
            overlap += 1
            got = rows[date]
            if sorted(got["main"]) == sorted(main) and got["special"] == special:
                agree += 1
            else:
                print(f"  DISAGREE {game}:{plus} {date} {got} vs {main}/{special}")

        if (game, plus) in EXPECTED_EMPTY:
            # The exemption is checked in BOTH directions. One-directional, an
            # entry here is never falsified: a pool silenced because it broke
            # stays silenced for good. This project forbids exactly that for
            # DRAW_DAYS and the same argument applies here.
            if overlap != before:
                unexpected.append(f"{game}:{plus} ({pool})")
            if not rows:
                starved.append(f"{game}:{plus} ({pool})")
            continue

        # A pool contributing nothing is the "game naming changed" breakage
        # this check exists to catch. Without a per-pool floor the run still
        # passes on the strength of the other five.
        if overlap == before:
            # Two causes, and they are not the same problem. The archive is
            # FROZEN until backfill.py is re-run by hand, while the API side is
            # the newest 400 records and slides forward with the calendar. Once
            # the window's oldest record passes the archive's newest draw the
            # two cannot overlap at all - so this gate eventually goes red as a
            # function of elapsed time since the last backfill, roughly a year
            # out, and "renamed pool" would name the wrong cause entirely.
            newest_archive = max(rows) if rows else None
            oldest_api = min(
                (r["drawTime"][:10] for r in by_game[game]
                 if r["winPoolName"].upper() == pool.upper()),
                default=None)
            if newest_archive and oldest_api and oldest_api > newest_archive:
                stale.append(f"{game}:{plus} (archive ends {newest_archive}, "
                             f"the API window starts {oldest_api})")
            else:
                starved.append(f"{game}:{plus} ({pool})")

    for s in stale:
        print(f"  NO OVERLAP {s} - the ARCHIVE IS STALE, not the pool: "
              f"re-run `python3 backfill.py`")
    for s in starved:
        print(f"  NO OVERLAP {s} - renamed pool, or archive missing this game")
    for s in unexpected:
        print(f"  UNEXPECTEDLY PRESENT {s} - EXPECTED_EMPTY says the feed "
              f"never carried this pool, and now it does: drop the exemption")

    print(f"{overlap} overlapping draws, {agree} agree, {overlap - agree} disagree")
    if not prize_tables_are_the_draws_own(by_game):
        return 1
    print("each game's oldest feed draw is priced from its own table")
    return (0 if overlap and agree == overlap
            and not starved and not stale and not unexpected else 1)


if __name__ == "__main__":
    sys.exit(main())
