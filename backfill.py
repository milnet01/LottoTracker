#!/usr/bin/env python3
"""Backfill pre-June-2026 draw results from za.national-lottery.com.

The official Sizekhaya feed only starts 2026-06-01 (the licence handover), so
tickets bought before that cannot be checked against it. This scrapes an
archive that still carries the Ithuba era.

One page fetch per pool per year, cached to disk so a re-run costs nothing.
build() scrapes the drawn numbers only. payouts() scrapes one draw's prize
page on demand, when check.py asks for it.

Ball roles come from the CSS class, not position:
    class="... ball"        main number
    class="... bonus-ball"  Lotto bonus
    class="... powerball"   PowerBall
"""

import datetime
import json
import http.client
import os
import re
import time
import urllib.error
import urllib.request

import clock
import expiry
import paths
import results

BASE = "https://za.national-lottery.com"
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/128.0 Safari/537.36"

# From paths.py, never from the working directory or this file's own folder:
# inside the AppImage this folder is read-only (LOTTO-0015 INV-105). history.py
# imports ARCHIVE from here rather than keeping a second copy, so one path
# cannot drift from itself.
CACHE = paths.CACHE
ARCHIVE = paths.ARCHIVE

# site slug -> (internal game key, plusFlag)
SLUGS = {
    "lotto": ("lotto", 0),
    "lotto-plus-1": ("lotto", 1),
    "lotto-plus-2": ("lotto", 2),
    "powerball": ("powerball", 0),
    "powerball-plus": ("powerball", 1),
    "daily-lotto": ("daily", 0),
    "daily-lotto-plus": ("daily", 1),
}

# The years a game ran, for a game that did not run in all of them. The site
# answers 404 for any other year's archive, and build() rightly refuses on a
# 404: Daily Lotto Plus's first draw here is 2025-09-26 and its last 2026-05-31
# (LOTTO-0085). Without the upper bound the whole backfill fails each January.
YEARS_RAN = {"daily-lotto-plus": (2025, 2026)}

MONTHS = {
    m: i
    for i, m in enumerate(
        "january february march april may june july august september "
        "october november december".split(),
        1,
    )
}


def month_number(word):
    """1-12 for a full or abbreviated month name ("sep", "sept"), else None.

    An abbreviation must be at least three letters and a prefix of exactly one
    month, so "ma" is refused rather than guessed as March or May.
    """
    word = word.lower()
    hits = [i for name, i in MONTHS.items()
            if len(word) >= 3 and name.startswith(word)]
    return hits[0] if len(hits) == 1 else None

# (main ball count, whether a special ball is expected), per site slug family.
# parse_page() checks every row against this. Ball ROLES come from the CSS
# class, and that is a free third-party site's markup: one appended class turns
# `... pb ball dark powerball` into something endswith() no longer matches, the
# PowerBall is filed as a sixth main number, `special` becomes None, and the
# record is WELL-FORMED. It then flows through history.py untouched and scores
# every archive-era PowerBall line one match high while never matching the PB -
# exactly the failure INV-1 exists to prevent, arriving from the side INV-3's
# overlap check cannot reach, in the era where 69 of 86 wins live. A wrong
# record is worse than no record, so a mismatch is skipped and said out loud.
SHAPE = {
    "lotto": (6, True),
    "lotto-plus-1": (6, True),
    "lotto-plus-2": (6, True),
    "powerball": (5, True),
    "powerball-plus": (5, True),
    "daily-lotto": (5, False),
    "daily-lotto-plus": (5, False),
}


# Every page and the archive are written through paths.write_atomic(), never
# open(path, "w"), which truncates BEFORE the write. Every reader here treats
# any file at the cache path as authoritative, with no length or provenance
# check, so an interrupted write would leave a short page indistinguishable
# from a good one: a truncated LISTING page yields fewer draws, which
# history.covered() then scores an entry over (INV-6 breached with no count
# going wrong), and a truncated PAYOUT page yields a partial table, which
# sends priced() down its plain-tier fallback and prices a win from the wrong
# division rather than raising under INV-22.


def listing_path(slug, year):
    return f"{CACHE}/{slug}-{year}.html"


def cached(slug, year):
    """The year's listing page from the cache, or None where it must be asked for.

    Only a CLOSED year's page is trusted, and only one saved after that year
    ended (LOTTO-0112). The current year's page is still growing, and a past
    year's saved while it was current stops at the day it was saved; every
    reader here treats a cached page as authoritative for all time, so either
    would freeze the archive at that day with nothing saying so.
    """
    path = listing_path(slug, year)
    if year >= clock.today().year or not os.path.exists(path):
        return None
    if clock.from_ms(os.path.getmtime(path) * 1000).year <= year:
        return None
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def fetch(slug, year):
    """The year's listing page from the site. Writes nothing: build() caches
    a page once it has parsed draws from it."""
    req = urllib.request.Request(
        f"{BASE}/{slug}/results/{year}-archive", headers={"User-Agent": UA}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        html = results.read_whole(r).decode("utf-8", "replace")
    time.sleep(1)  # be polite to a free source
    return html


def nothing_drawn_yet(slug, year):
    """True when `year` is the current one and no draw of the game has fallen
    before today, so a page listing no draws is the truth rather than a hole.
    Today's own draw may not be published yet, so it does not count."""
    today = clock.today()
    if year != today.year:
        return False
    days = expiry.DRAW_DAYS[SLUGS[slug][0]]
    first = datetime.date(year, 1, 1)
    return not any((first + datetime.timedelta(n)).weekday() in days
                   for n in range((today - first).days))


def year_rows(slug, year):
    """-> (draws, None), or (None, why) for a year that would be a hole.

    A cached page that lists nothing, or a row that cannot be read, is asked
    for again. A fresh page is cached only when it lists draws and every one
    was read: a 200 carrying none (a changed layout, an error page) cached for
    a closed year would be a hole for ever (LOTTO-0112), and one unread row is
    a hole too, which covered() would score an entry straight across.
    """
    html = cached(slug, year)
    rows, unread = parse_page(html, slug) if html is not None else ({}, 0)
    if rows and not unread:
        return rows, None
    html = fetch(slug, year)
    rows, unread = parse_page(html, slug)
    if unread:
        return None, f"{unread} of its past draws could not be read"
    if rows:
        paths.write_atomic(listing_path(slug, year), html)
        return rows, None
    if nothing_drawn_yet(slug, year):
        return {}, None
    return None, "the page lists no draws"


def parse_page(html, slug):
    """-> ({'YYYY-MM-DD': {'main': [...], 'special': int|None}}, unread)

    `unread` counts the rows dropped that are, or may be, a past draw. A row
    dated today or later is dropped without counting: its draw may not be held
    or fully published yet, so nothing is missing.
    """
    out, unread = {}, 0
    for row in html.split("<tr>")[1:]:
        # The link slug is not always the page slug: since the June 2026
        # rebrand, /lotto-plus-2/ rows link to /lotto-5-max/ and
        # /powerball-plus/ rows to /powerball-xtra/. Match any game slug.
        m = re.search(r'href="/[a-z0-9\-]+/results/(\d{1,2})-([a-z]+)-(\d{4})"', row)
        balls = re.search(r'<ul class="balls">(.*?)</ul>', row, re.S)
        if not (m and balls):
            continue
        month = month_number(m.group(2))
        if month is None:
            # Said out loud and dropped, SHAPE's rule below: an absent draw is
            # safer than a crash that loses the whole page (LOTTO-0007 (b)).
            print(f"  SKIPPED {slug} {m.group(0)}: month {m.group(2)!r} is "
                  "not a month name. The site's link format has changed.")
            unread += 1
            continue
        date = f"{m.group(3)}-{month:02d}-{int(m.group(1)):02d}"
        main, special = [], None
        for cls, val in re.findall(
            r'<li class="([^"]*)">\s*(\d+)\s*</li>', balls.group(1)
        ):
            if cls.endswith("bonus-ball") or cls.endswith("powerball"):
                special = int(val)
            else:
                main.append(int(val))
        if not main:
            continue
        # SHAPE is keyed on the PAGE slug, which is why parse_page requires
        # one: a slug SHAPE does not hold raises rather than skip the check.
        n_main, want_special = SHAPE[slug]
        if len(main) != n_main or (special is not None) != want_special:
            print(f"  SKIPPED {slug} {date}: {len(main)} main ball(s), "
                  f"special={special!r} - expected {n_main} and "
                  f"{'a' if want_special else 'no'} special. The site's"
                  " ball markup has changed; do not trust this page.")
            if date < clock.today().isoformat():
                unread += 1
            continue
        out[date] = {"main": main, "special": special}
    return out, unread


# The archive is scraped from the year of the earliest purchase SMS to the
# current one. 2022 is not a limit of the site (it carries 2021 and earlier) -
# it is where this dump's tickets start. An older ticket arriving later reads
# as UNCHECKABLE rather than being scored against the wrong draws, because
# history.scorable() gates on the first date a source actually reaches, so the
# floor being too high fails safe. The top end is computed, not written down,
# or the last year silently stops being fetched each January.
FIRST_YEAR = 2022


def build(years=None):
    if years is None:
        years = range(FIRST_YEAR, clock.today().year + 1)
    archive, failed = {}, []
    for slug, (game, plus) in SLUGS.items():
        rows = {}
        first, last = YEARS_RAN.get(slug, (min(years), max(years)))
        for y in (y for y in years if first <= y <= last):
            try:
                got, why = year_rows(slug, y)
            except urllib.error.HTTPError as e:
                if e.code == 404 and nothing_drawn_yet(slug, y):
                    # Early January: the site has no page for the year until
                    # its first draw, and there is no draw for it to miss.
                    continue
                # Collected rather than raised on the spot, so one 404 does not
                # hide the state of the other pools. NOT skipped either: a
                # missing middle year is a hole in the draw list, and covered()
                # takes the first N draws on or after a start date - so it
                # would score an entry straight across the gap, against real
                # draws that are the wrong ones (INV-6). Hence the refusal
                # below rather than a partial write.
                failed.append(f"{slug} {y}: HTTP {e.code}")
                continue
            if got is None:
                # A 200 with no draws, or with a draw nobody can read, is the
                # same hole as a 404.
                failed.append(f"{slug} {y}: {why}")
                continue
            rows.update(got)
        archive[f"{game}:{plus}"] = rows
        print(f"  {slug:15} {len(rows):4} draws")
    if failed:
        raise RuntimeError(
            "archive incomplete, refusing to write: " + "; ".join(failed)
            + ". A missing year is a hole covered() would score straight "
            "across; the pages that did fetch are cached, so a re-run is cheap."
        )
    return archive


# Per-draw payout pages use the CURRENT game slug even for old draws, because
# the site renamed Lotto Plus 2 -> Lotto 5 Max and PowerBall Plus -> XTRA at
# the June 2026 rebrand and rewrote its archive links to match.
PAYOUT_SLUG = {
    ("lotto", 0): "lotto",
    ("lotto", 1): "lotto-plus-1",
    ("lotto", 2): "lotto-5-max",
    ("powerball", 0): "powerball",
    ("powerball", 1): "powerball-xtra",
    ("daily", 0): "daily-lotto",
    ("daily", 1): "daily-lotto-plus",
}


# Every answer payouts() gave in this build, an empty one included, so a page
# is read or fetched once per build however many winning lines ask for it. A
# failed fetch is kept as its exception: each more try could wait 30 s.
# Memory only, and cleared by serve._clear_memos() before and after each build.
_pages = {}


def payouts(game, plus_flag, date):
    """{'3': 19.40, '2 + Bonus': 30.00, ...} in rands, for one draw.

    A page is kept on disk only when it has prizes on it and was fetched
    results.SETTLED_DAYS or more after the draw. Sooner, its prizes may be
    missing or not yet final, and a kept page is priced from for good, so the
    next build asks again; never twice in one build (LOTTO-0001 INV-90).
    """
    key = (game, plus_flag, date)
    if key not in _pages:
        try:
            _pages[key] = _payouts(game, plus_flag, date)
        except (OSError, http.client.HTTPException) as exc:
            _pages[key] = exc
    if isinstance(_pages[key], Exception):
        raise _pages[key]
    return dict(_pages[key])


def _payouts(game, plus_flag, date):
    y, m, d = date.split("-")
    slug = PAYOUT_SLUG[(game, plus_flag)]
    month = [k for k, v in MONTHS.items() if v == int(m)][0]
    path = f"{CACHE}/payout-{slug}-{date}.html"
    if _kept_when_settled(path, date):
        with open(path, encoding="utf-8", errors="replace") as fh:
            out = _prize_rows(fh.read())
        if out:
            return out
    url = f"{BASE}/{slug}/results/{int(d):02d}-{month}-{y}"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        html = results.read_whole(r).decode("utf-8", "replace")
    time.sleep(1)
    out = _prize_rows(html)
    if out and results.settled(date, clock.today()):
        try:
            paths.write_atomic(path, html)
        except OSError:
            pass  # the prizes are in hand; not kept, so the next build asks again
    return out


def _kept_when_settled(path, date):
    """Is there a page at `path`, saved once the draw's prizes were final?"""
    try:
        saved = os.path.getmtime(path)
    except OSError:
        return False
    return results.settled(date, clock.from_ms(saved * 1000).date())


def _prize_rows(html):
    """A payout page's division rows: {label: rands}. {} when it carries none."""
    out = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        cells = [
            re.sub(r"<[^>]*>", "", c).strip()
            for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)
        ]
        cells = [c for c in cells if c]
        if len(cells) >= 3 and cells[0].isdigit() and cells[2].startswith("R"):
            try:
                out[cells[1]] = float(cells[2][1:].replace(",", ""))
            except ValueError:
                # "Rollover" passes startswith("R") too. A row whose amount
                # will not parse is not a division row, and letting float()
                # raise here aborts check.py entirely.
                continue
    return out


def write_archive():
    """build(), then write ARCHIVE whole. Returns the draw count.

    The one writer: this file's __main__ and the tray's "Fetch older results"
    (LOTTO-0015 §4.6) both call it. Atomic for the reason above fetch(), with
    more force: this replaces the ONLY copy, and a failure inside json.dump
    would leave unparseable JSON that makes history.py raise on every later run.
    build() raises rather than return a partial archive, so a failure leaves
    the previous one as it was.
    """
    paths.ensure_data()
    data = build()
    paths.write_atomic(ARCHIVE, json.dumps(data, indent=1, sort_keys=True))
    return sum(len(v) for v in data.values())


if __name__ == "__main__":
    print("Backfilling archive results...")
    print(f"\nwrote archive_results.json ({write_archive()} draws)")
