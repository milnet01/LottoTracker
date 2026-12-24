# LOTTO-0002 — Local web page for tickets, results and winnings

**Status:** accepted (2026-08-02) — split out of the 1,161-line original, then
four cold-eyes loops on the post-split bytes; 103 verified findings fixed, 2
dismissed on evidence, none outstanding. The gate stopped after the second
re-gate loop by the user's decision rather than at the 3-loop cap, with
CRITICALs at 1 -> 0 and nothing verified left open. The third loop was postponed once and then run: §13's `3-skipped`
row records the postponement, and its loop `3` row is that read, carried out as
the re-gate the amendment's implementation forced.
**Amended 2026-10-15** for LOTTO-0007 (d), LOTTO-0011 and LOTTO-0062: the
title, the layman line, §1, §2, §3, §4.1, §4.5, INV-68, INV-70, §6, §7, §11
and §12. Gated by `review-contract` the same day (genre spec, §13 loops 8–9):
seven verified findings, six fixed, one surfaced to the user and then
decided by them (§4.6's "still unexpired" line removed, with
`won.unexpired_cents`), and one dismissed. Cap reached; calm. **Amended again
2026-10-15** with the user's decisions: §4.1 and §4.6 drop the unexpired
total, §4.1's builder reconciles payment over trusted payouts only (LOTTO-0001
INV-77), and §3's board size is confirmed. Gated the same day (§13 loop 10):
converged at one loop, nothing fixed; one finding surfaced to the user (§4.6's
"Winnings lifetime" line, which the page has never rendered) and two filed.
**Implemented and verified 2026-10-15**: the row is struck and the two filed
findings were folded into the build. INV-68
(`tools/verify_boards.py::odd_board_is_named`, three breaks) and INV-70
(`tools/verify_page.py::deadline_only_when_unpaid`) pass, each observed
failing under its own breaks.
**Amended 2026-11-18** for LOTTO-0104: §4.1, §4.3, §4.5, INV-63, INV-70,
INV-87, INV-89, INV-96, INV-115, §11, §13. Shipped in 1.0.0.
**Amended 2026-12-04** for LOTTO-0122, LOTTO-0123 and LOTTO-0125: §4.1, INV-62,
INV-135, §6, §7, §11.
**Amended 2026-12-23** for LOTTO-0136: §4.1, INV-87, INV-96, INV-143, §7, §11.
**Amended 2026-12-23** for LOTTO-0162: §4.1, §4.7, INV-145, §7, §11.
**Amended 2026-12-23** for LOTTO-0163: INV-62, §11.
**Amended 2026-12-23** for LOTTO-0164: §4.1, INV-93, INV-115, INV-146, §7, §11.
**Amended 2026-12-23** for LOTTO-0165: §4.1, §4.2, INV-139, INV-143, §7, §11.
**Amended 2026-12-07** for LOTTO-0147: §4.7, §10.
**Amended 2026-11-11** for LOTTO-0032: §4.5, INV-104, §7, §11.
**Amended 2026-11-05** for LOTTO-0021: §4.5, INV-101, §7, §11.
**Amended 2026-11-02** for LOTTO-0093: INV-100, §7, §11.
**Amended 2026-11-02** for LOTTO-0092: §4.1, §4.9, INV-63, INV-97, INV-98, §7, §13.
**Amended 2026-11-02** for LOTTO-0091: §4.1, INV-96, §7, §11.
**Amended 2026-11-02** for LOTTO-0090: §4.1, §4.5, INV-93 to INV-95, §7, §11.
**Amended 2026-11-02** for LOTTO-0087: §4.1, §4.5, INV-85 to INV-87, INV-89, §7
and §11.
**Kind:** implement.
**Source:** ROADMAP LOTTO-0002 (user-request-2026-08-01; three further choices
taken with the user 2026-08-02, recorded in §3).

**Blocked by:** LOTTO-0009 (shipped 2026-08-01). **Pairs with:** LOTTO-0008
(shipped inside LOTTO-0009 — `Ticket.cost` is what §4.6 spends) and
**LOTTO-0013** (the tray, the supervisor and the headless contract — the other
half of this split; they ship together).

*Layman: a page in your browser showing every ticket, what it won and which
wins the bank has not yet paid.*

## 1. Goal

After this ships, `http://127.0.0.1:4322` serves every ticket, what it cost,
which pools it was entered in, which of them could be checked, what it won, and
— the actionable part — which wins the bank has not paid, and when each of those
expires. A settings panel on
the page carries two switches: start the tray at login, and open the page when
the tray starts. `check.py` keeps working exactly as it does; this adds a second
face on the same data, and no new source of truth.

`serve.py` runs standalone with no Qt imported, so the page can be served
headless (systemd, SSH, a machine with no tray). What starts it, stops it and
opens a browser at it is LOTTO-0013, which owns that contract and the invariant
that keeps this file Qt-free.

## 2. Problem

`check.py::__main__` prints a flat list and nothing else. Three consequences,
all of them worse since LOTTO-0009 multiplied the data by 2.2×:

1. **The output no longer fits a screen.** 558 tickets hold 1,233 entries and
   86 winning lines, 62 of them still claimable
   (`python3 check.py | grep "winning lines"` → `86 winning lines total; 62 still claimable`,
   2026-08-02). There is no way to sort
   by expiry, filter to one game, or see a ticket's own history — the terminal
   shows one ordering, oldest first, and that is the ordering least useful for
   deciding what to claim next.
2. **`Ticket.cost` is captured and never displayed.** LOTTO-0008 shipped the
   field precisely so prizes could be read against spend, and its only consumer
   was always going to be this item — `docs/specs/LOTTO-0009-entered-pools.md`
   §4.7 states the apportionment rule and explicitly defers the display here.
   Its §11 carries the row *"§4.7 comparison drawn only over checkable entries |
   **nothing** — this spec sets the rule; LOTTO-0002 implements the display and
   owns its check"*. INV-16 below is that check, so this spec closes one of that
   spec's four `nothing` rows and §12 records the edit that follows.
3. **The honesty rules are carried by prose that a UI can drop.** The uncheckable
   report is four printed lines. A page that renders wins into a table and
   forgets those lines converts 974 unscorable entries into implied losses —
   the exact bug this project was built after hitting, arriving through a new
   door. §4.5 and INV-15 make the rendering carry the rule instead of the prose.

**A fourth problem the page itself introduced: "Claimable now" told the user to
collect money already in their account** (LOTTO-0011, a user correction of
2026-08-02). The bank pays wins automatically, so section 1 listed every
unexpired win as outstanding, including prizes banked months earlier. The
bank's own payout SMSes are the evidence of which were paid, and
`check.py::reconcile()` (LOTTO-0029) already reads them; the page did not.
The user's decisions are in §3; §4.5 item 1 and INV-70 carry them.

## 3. Scope decisions

**From the ROADMAP bullet, taken with the user 2026-08-01 — not re-litigated
here:** a long-running local server rather than a generated static file; no
database, tickets re-parsed from `lotto_sms_raw.txt` and results left in
`archive_results.json` / `archive_cache/`; spend compared against winnings over
checkable entries only, with lifetime spend shown separately and labelled. The
security constraints in that bullet are LOTTO-0014 §4.2–§4.4. That bullet's
tray decisions — the tray is required rather than optional, it is PySide6, and
`serve.py` must not import it — are LOTTO-0013 §3.

**Taken with the user 2026-08-02:**

- **The start-at-login toggle lives on the page, in a settings panel** — chosen
  over a tickable item in the tray menu, knowing the trade: it gives the server
  its first state-changing endpoint, and therefore LOTTO-0014 §4.3's token. The
  tray-menu option would have left the HTTP surface read-only.
- **Settings render as sliding on/off switches rather than square checkboxes** —
  user preference, stated 2026-08-02. This is about the *appearance*: §4.7 keeps
  a real `<input type="checkbox">` underneath, because that is what preserves
  keyboard and screen-reader behaviour.

**Taken with the user for LOTTO-0011:**

- **A claim deadline is shown only for a win the bank has not paid** — the
  user, 2026-09-25. Every other win reads as paid, never as still claimable.
  Whether a large prize must still be claimed in person is unverified and not
  assumed.
- **A short-paid win, and every win when no payout SMS parses at all, keep
  their deadline** — the user, 2026-10-08. A short-paid win reads "partly
  paid"; with no payout data, every win reads "payment unknown". Missing data
  never reads as paid.

**Taken with the user for LOTTO-0007 (d), 2026-09-28:** a non-Lotto board with
more than six numbers is reported not checkable with a reason, never scored as
one line. **Generalised by the author 2026-10-08, confirmed by the user
2026-10-15:** "oversized" means more numbers than one line of that game holds —
six for PowerBall counting the PowerBall, five for Daily Lotto — so a six-number
Daily Lotto board is not scored as one line either. It errs toward "not
checkable". LOTTO-0001 owns the rule; §4.5 renders it.

## 4. Design

### 4.1 Two files, the model between them, and the I/O boundary

```text
serve.py      stdlib only. Does ALL I/O: builds the model, serves it.
              Never imports PySide6.
page.py       Renders a model dict to one HTML string. Pure function, no I/O,
              no imports of check/history/results/tickets.
```

LOTTO-0013 adds `supervise.py`, `tray.py` and `icons/` around them, and the
dependency runs one way — but *toward* that document's files, not away from
them. **`serve.py` imports the settings paths and reader, and the port bounds,
from `supervise.py`**
(LOTTO-0013 §4.1, which owns the reason: `tray.py` must read `open_on_start` and
may not import `serve`, so the reader lives where both can reach it and the
*writing* stays here, behind `POST /settings`'s lock). Nothing here imports
`tray.py` or `icons/`, and nothing there imports `serve.py` or `page.py`.
Reading this section as forbidding those imports is how an implementer ends up
writing a second settings reader — the duplicate LOTTO-0013 §11 records as
caught by nothing — or a second copy of the port bounds, which is the same
failure one file over: two pairs of numbers that agree until one of them is
edited (§4.1's environment block owns the bounds and the two policies).

**When the server is launched by the tray, `supervise.py` is the sole owner of
the token, the port and the child process** (LOTTO-0013 §4.2). A standalone
`python3 serve.py` with no `LOTTO_TOKEN` mints its own (LOTTO-0014 §4.3), which
is the headless case and the only time `serve.py` decides either for itself.

**`page.py` is pure, and that is load-bearing rather than tidy.** Every figure,
string and reason it renders is already in the model — it never calls
`all_draws()`, `scorable()` or anything else that touches disk or network. That
is what lets §7 render the whole page against a fixture with no socket and no
`archive_results.json`, and it is why the derivations §4.5 and §4.6 describe
happen in `serve.py`'s builder, not in the renderer.

**The model** is a plain dict, and it is the seam every §7 fixture is built to:

```text
# What build_model() returns — the data half.
{
  "wins":   [ {...check.py win dict, MINUS its rands "amount"...,
               "amount_cents": int,
               "expires_in_days": int,      # negative for an already-expired win;
                                            # GET / and POST /accept re-judge it
                                            # and "expired" on the day (INV-135)
               "payment": str,              # check.payment_status(), LOTTO-0001 §4.4
               "ref_paid_cents": int|None,  # what the bank paid on this REFERENCE
               "ref_computed_cents": int|None} ],  # what the app computed for it
  # Each win also carries "estimate": bool (LOTTO-0001 INV-90).
  "entries":[ {"ref", "bought", "game", "plus_flag", "pool_id", "cost_cents",
               "scorable": bool, "reason": str|None,   # serve.entry_reason(), §4.5
               "won_cents": int|None,                  # None iff not scorable
               "draws_covered": int|None,              # None iff not scorable
               "draws_remaining": int|None} ],         # None iff not scorable
  # `ref` joins tickets[] <-> entries[] <-> wins[]. Measured 2026-08-02:
  # 558 tickets, 558 distinct refs, none falling back to tickets.py's "?".
  # If a future SMS carries no `Ref:`, several tickets collapse onto "?" and
  # the join silently merges them — report it rather than rendering the merge.
  "tickets":[ {"ref", "game", "cost_cents", "boards": int, "ndraws",
               "resolved": bool, "bought": "YYYY-MM-DD",
               "start": "YYYY-MM-DD"} ],  # the first draw it can enter
  "uncheckable": {                          # from check.py::uncheckable_report()
    "entries": 1233, "uncheckable": 974,    # totals
    "too_old": 963, "no_pool": 11,          # the reasons, kept apart
    "odd_board": int,                       # LOTTO-0007 (d); decided first
    "no_board": int,                        # LOTTO-0001 INV-165; also first
    "short_board": int,                     # LOTTO-0001 INV-191; also first
    "unread_draw": int,                     # LOTTO-0001 INV-166; decided last
    "wholly": 426, "partly": 11,            # TICKET counts, len() of the lists
  },
  "unknown_senders": [ {...} ],             # LOTTO-0062 §4.3-§4.4 owns the shape
  "division_gaps": [ {...} ],               # LOTTO-0001 INV-121 owns the shape; [] normally
  "spend":  {"compared_cents", "lifetime_cents", "unresolved_cents",
             "unresolved_tickets": int},
  "won":    {"compared_cents", "lifetime_cents"},  # no unexpired total (§4.6)
            # compared_cents: wins on scorable entries of RESOLVED tickets only
  "settings": {"autostart": bool, "open_on_start": bool},
  "unread_purchases": int,                  # LOTTO-0001 INV-155; running_view() adds it to "unknown"
  "newest_sms": "2026-08-15" | None,        # newest record; LOTTO-0034 INV-82
}

# What `State` owns, and what serve.py overlays at render time.
{
  "sms_quiet": None | {"newest": str | None, "days": int | None},
  # serve.running_view(), judged at each GET like sms_quiet (INV-93). `final` is a
  # label such as "Fri 21 Nov". None when there are no tickets to ask about.
  "running": None | {"running": [{"game", "name", "left": int, "ndraws": int,
                                  "final": str, "final_in_days": int,
                                  "followed": bool, "buy_soon": bool}],
                     "ran_out": [{"game", "name", "final": str}], "unknown": int},
                                            # judged per GET; LOTTO-0034 INV-84.
                                            # Tells no empty state apart.
  "icon":     str | None,                    # the tab icon as a data: address (INV-87)
  "style":    str,                           # the stylesheet's address (INV-143)
  "built":    "2026-08-02T14:31:07" | None, # last SUCCESSFUL build (§4.2)
  "stale":    False,                        # last refresh attempt raised
  "error":    None | {"what": str, "pools": [str], "cause": str},
                                            # §6's results-unavailable. cause:
                                            # "unreachable", "refused",
                                            # "unreadable", "archive" (the file
                                            # of older results; `what` is its
                                            # path) or "other"
  "restored": False,                        # the model is an earlier run's,
                                            # read from disk (INV-137)
  "battery_saver": False,                   # the phone's Battery Saver is on and
                                            # error's cause is "unreachable" (INV-139)
  "building": False,                        # a build is running RIGHT NOW
  "no_build": True,                         # present ONLY when there is no
                                            # model, no error and no build in
                                            # flight — §6's third empty state
}

# And the OTHER shape build_model() can return, when the dump is absent (§6).
# It is not a stripped version of the model above: page.py branches on it and
# renders the notice, so a renderer expecting the full shape must not be handed
# this one and vice versa.
{"no_dump": True, "data_dir": paths.DATA, "settings": {...}}

# The same shape, keyed no_tickets, when the dump exists and holds no ticket.
{"no_tickets": True, "data_dir": paths.DATA, "settings": {...}}
```

The full model also carries `no_archive`: true when the dump exists and
`paths.ARCHIVE` does not (LOTTO-0015 §4.5).

**The two halves are separate because only one of them can carry the failure.**
`State.fail()` leaves the model *untouched* by design (§4.2 — that is what
INV-18 rests on), so a `stale` key living inside the model could never become
true: the object that would have to be edited is precisely the one the failure
path must not edit. Same for `error`, which by definition exists only when there
is no new model. So `build_model()` returns the data keys, `State` owns
`built`, `stale`, `error`, `building` and `restored`, `serve.py` derives
`no_build` at render time from the others rather than storing it (there is
nothing to store: it is the absence of all of them), and `serve.py` renders
`render({**model, "built": …, "stale": …, "error": …, "building": …}, token)`,
adding `no_build` when that third state holds. `page.py` stays
pure and sees one flat dict; §7's fixtures set all of them directly.

**All of these are overlaid, and the three empty-page states are told apart by
them** — which is why none may be dropped from a fixture. `building` true is
*ask again shortly*; `error` set is *the last fetch failed, these figures are
older*; `no_build` is *nothing was built and nothing is coming*. Collapse any
two and the page tells the user the wrong thing about why it is empty, which
§6 states as one rule and INV-15 as the cardinal one.

`State.fail(exc, pools)` takes the exception and, **where they are known**, the
pools it could not reach; `get()` returns the pair as `error`. Today's only
caller is `refresh()`'s `work()`, which passes the exception alone: the build
that raised touched many pools and the exception does not say which one lost,
so attributing it would be a guess. **`pools` is therefore optional, not
unpopulated-by-oversight**, and `page.py` renders the empty case as *"all
pools"* rather than as a blank — the whole point being that a failure names its
scope even when the scope is everything. The parameter stays because a
pool-attributable failure is exactly what a future caller would have, and a
signature that cannot carry it would force that caller to widen the contract.

**`settings` is in the model because `page.py` cannot go and look.** The
renderer is pure (below) and there is no `GET /settings` route — LOTTO-0014
§4.1's surface is a fixed set of routes and that is deliberate — so without this key the
panel has no way to know which way either switch is currently set, and would
render both in an arbitrary state on every load. They are read from
the two places §4.7 names: `autostart` is the *presence* of the `.desktop`
file, `open_on_start` is the key in `settings.json`. `do_GET` reads them again
over the builder's copy at every load, since a switch can move after the build
(INV-145). `POST /settings` returns the same shape, which is what the switches
snap back to.

**One state, three words, and they are deliberately not merged.**
**Unscorable** is the model's word and matches the code — `history.scorable()`
returns false, `reason` is set. **Uncheckable** is the *count's* word: §4.5's
banner and `check.py::uncheckable_report()` speak of uncheckable entries and
tickets, and a ticket can be *partly* uncheckable while no single entry can be
partly anything. **"Not checkable"** is the *page's* word — the string a reader
sees in a cell. So: unscorable entry, uncheckable count, "not checkable" on
screen. They describe the same underlying fact and are used at three different
altitudes; a fix that collapses them loses the entry/ticket distinction INV-11
rests on.

`reason` is `None` for a scorable entry and otherwise the §4.5 string;
`draws_remaining` **and `draws_covered`** are both `None` for an unscorable
entry, never `0` and never `ndraws` — the type carries the cardinal rule so a
renderer cannot lose it. `draws_covered` needs the same treatment as the others
and for the same reason: `history.py::covered()` returns `[]` by contract for an
entry nothing can score, so a bare `int` makes every unscorable entry read
"0 draws checked", which is the cardinal failure moved one column left.
`won_cents` is `None` for an entry nothing could score and an integer (possibly
`0`) for one that was scored: the same distinction, on the money column INV-15
asserts against.

**`reason` is set on exactly the entries `scorable()` rejects, and that is a
coupling rather than a coincidence.** `history.py::scorable()` returns false on
these grounds and no other — the ticket has an oversized board (LOTTO-0001
INV-67), no readable board (INV-165) or a board too short for one line
(INV-191), the pool has no rows at all, the ticket predates the first draw any
source carries, or a draw the entry covers could not be read (INV-166) — which
are precisely the branches §4.5's `serve.entry_reason()` takes. An unscorable
entry therefore always has a reason to show. If another ground is ever added to
`scorable()`, `entry_reason()` gains a branch in the same change, or the page
renders "not checkable" with nothing after it, which is half of INV-15 lost.

**The three payment keys on a win are the REFERENCE's, not the win's.**
`check.reconcile()` (LOTTO-0029) joins the bank's payouts to tickets per `VAS`
reference, never per winning line, so the builder runs
`tickets.load_payouts(DUMP)`, `check.reconcile()` over
`check.trusted_payouts()` and `check.payment_status()` (LOTTO-0001 §4.4,
INV-69 and INV-77 own the mapping, its values and which payouts count) and takes the wins
`payment_status()` returns as the model's wins, converting `amount` to
`amount_cents` as below. It does no reference join of its own. That is why a short-paid win reads "the bank paid
R p of R c **on this ticket**" rather than naming a figure for the line.
`ref_paid_cents` is `None` where the bank paid nothing on the reference and
`ref_computed_cents` is the record's own three-valued `computed_cents`; where
`reconcile()` returns no records (INV-47), both are `None` and `payment` is the
unknown value.

**Every money value in the model is an integer of cents**, and the builder
**drops `check.py`'s own `amount` key** when it adds `amount_cents`. That
deletion is the load-bearing part: `check.py::amount()` is documented as "What
this match paid, **in rands**", so spreading the win dict unchanged would leave a
rands float sitting beside a cents integer in the same record, and a renderer
picking the wrong one is a 100× error on a page whose whole subject is money.
`tickets[].cost_cents` is `round(Ticket.cost * 100)`, and
`won.*_cents` / `wins[].amount_cents` are `round(w["amount"] * 100)`.
`Ticket.cost` and `check.py`'s `amount` are both **rands**, so the conversion
happens once, at the boundary, and never again. LOTTO-0009 §4.7 records the same
rands-against-cents trap, on a spec whose whole subject is money; one unit in the
model is how this spec avoids re-deriving that. (§4.6 carries a *different* unit
warning — increments against cumulative totals, which misprices by roughly
2.25×, not by 100×. The two are worth keeping apart: they fail at different
magnitudes and neither one catches the other.)
`spend.unresolved_cents` is `Σ round(Ticket.cost * 100)` over unresolved
tickets — their raw price, not an apportionment, since apportioning is exactly
what fails for them (§4.6).

`uncheckable` holds **integers only**: the builder stores `len(counts["wholly"])`
and `len(counts["partly"])` rather than the ticket lists `uncheckable_report()`
returns, because the banner renders counts and because a model carrying `Ticket`
objects is not the plain dict every §7 fixture is written to.

**Environment** — the four variables this table owns. Every one is optional, and
the plain `python3 serve.py` case works with none of them set: 4322 is the
*resolution's* default rather than any one variable's, which is why both port
rows read "unset". Three of the names are this project's to define; **`PORT` is
not**, and that is the whole reason it is honoured — it is the name an external
process manager already sets, so a manager can move this server without knowing
anything about the project, which is also why it wins over the project's own
`LOTTO_PORT`. Two further variables are read and are nobody's to define here:
§4.7's two paths honour `$XDG_CONFIG_HOME` and fall back to `$HOME`, and §7
requires both to be redirected for every case.

| Variable | Default | Written by | Read by | Effect |
|---|---|---|---|---|
| `PORT` | unset | `supervise.py` (LOTTO-0013 §4.2), an external process manager, or the user | `serve.py`, and `supervise.py` itself (LOTTO-0013 §4.5) | bind port, **winning over `LOTTO_PORT`** (INV-24) |
| `LOTTO_PORT` | unset | `supervise.py` (LOTTO-0013), or the user on the standalone path | `serve.py`, and `supervise.py` itself (LOTTO-0013 §4.5) | bind port when `$PORT` is unset or empty |
| `LOTTO_TOKEN` | minted per run | `supervise.py` (LOTTO-0013) | `serve.py` | §4.4's write token; standalone `serve.py` mints its own |
| `LOTTO_RUN_ID` | unset | `supervise.py` (LOTTO-0013 INV-168) | `serve.py` | `GET /status` answers it as `run`; unset, the key is left out |
| `LOTTO_NO_BUILD` | unset | the caller | `serve.py` | bind and serve, build nothing — for LOTTO-0013's INV-20 case, LOTTO-0014's INV-13 child and INV-24's three children only, never for users; see §6 |

**The port is resolved once, before the bind** — `resolve_port(env=None)` in
`serve.py`, taking an environment mapping so §7 can drive it without touching
the process's own, and reading in this order: `$PORT`, `$LOTTO_PORT`, `4322`.
**The resolved number is the one that binds *and* the one that builds §4.4's
`Host` allowlist** — that duty belongs to the resolution, not to either variable,
and a server that bound one and allowlisted the other would 421 every request
(LOTTO-0013 §4.5 owns what that costs).

Three rules. The first two apply to whichever variable the resolution actually
reads, which the third defines:

- **Unset and empty are not values.** They mean "no preference" and fall through
  to the next source, which is why an empty `$PORT` beside a set `$LOTTO_PORT`
  yields the latter rather than an error.
- **A non-empty value that cannot be a port ends the process** — exiting
  **non-zero**, before the bind, with a message that names the variable and the
  value **joined** (`PORT='abc'`, `LOTTO_PORT=80`) and goes to **stderr**. The
  joined form and the stream are both part of the contract rather than
  incidental: a message naming only the value cannot be told from one naming the
  bounds, and `raise SystemExit("…")` is the one construct that delivers both
  the stream and the status (INV-24, §6).
  "Cannot be a port" means: not an integer, or outside **1024–65535** — the same
  bounds `supervise.py` holds, imported from there rather than restated, because
  below 1024 a non-root process cannot bind at all. The two files share one pair
  of numbers **and the same precedence**, and disagree only about the *policy* on
  a bad value: exit here, fall back under the tray. That divergence is deliberate
  and is stated at both call sites in the code as well as here — this side is
  machine-facing, where a manager must never be handed a port other than the one
  it asked for; the tray's is human-facing, where exiting means an icon that
  never appears and, on an autostarted run, no terminal to say why. LOTTO-0013
  §4.5 owns the other half — where the fallback's message lands on each of the
  tray's routes, and why it cannot mislead a manager.
  **`DEFAULT_PORT = 4322` is defined in both files and is not imported**, unlike
  the bounds. That is a deliberate exception to the rule one line up, and the
  reason is that it is not one fact: `serve.py`'s is the port this server binds
  when nothing asks otherwise, `supervise.py`'s is the port the tray falls back
  to when something asked and was wrong. They coincide today. If they ever
  diverge nothing breaks, which is the test the bounds fail and this passes.
- **Parsing is `int()`, and resolution short-circuits.** `int()` is what decides
  "is an integer", so surrounding whitespace and `_` separators are accepted and
  `4322.0` is not; a stricter form would be a rule this project has no reason to
  invent. Short-circuit means the first variable that yields a valid port is the
  answer and the next is never read — so a bad `$LOTTO_PORT` sitting behind a
  valid `$PORT` is not an error, because nothing looked at it.

**The token is not a model key** — `page.py`'s signature is
`render(model, token)`, so the model stays exactly what §7's fixtures are built
to. LOTTO-0014 §4.3 owns that rule and the reason for it.

`page.py` emits the page's inline JavaScript along with its markup. It has
exactly eight jobs and no others: the POSTs to `/refresh`, `/settings` and
`/accept`, the last for Accept and Undo (each must carry a custom header,
LOTTO-0014 §4.3), filtering the ticket table (which must not touch the
URL, LOTTO-0014 INV-21), sorting it under the same rule (INV-85), copying each
heading onto its cells for a narrow window's cards (INV-86), switching tabs
and keeping the open one across a reload (INV-89), applying a colour theme (INV-63), remembering which sections are
folded (INV-115), and **polling `GET /status` every 2 s while `building`
is true, or after a `POST /refresh` answered 202 or 409, reloading when `built`
changes** (INV-146). A request
that hangs is given up after ten seconds and asked again, and a page that comes
back on screen while it was waiting asks at once (INV-140). **The poll also
terminates on failure**: a refresh that raises leaves `built` unchanged and
`building` false, so a poll watching only `built` waits for a change that never
comes and the user is never told the fetch failed. When the poll sees
`building: false` with `built` unchanged and `stale: true`, it stops and shows
the stale notice INV-18 requires the page to carry, by reloading: the server's
notice says why the check failed. Without the poll the
opening *building* page never leaves that state. (The route has a second
consumer since LOTTO-0018: the tray waits on `building`, then reads `stale`,
for the same reason the poll above does not watch `built` alone —
LOTTO-0013 §4.6.) It is inline rather than a served asset
because it carries the run token, which only the page itself may hold
(LOTTO-0014 §4.3).

The one direction that must never appear is `serve.py → PySide6`. LOTTO-0013's
INV-19 asserts it, because it is what keeps the headless case working and it
would break silently — a developer machine has Qt installed, so an accidental
import is invisible until someone runs it over SSH.

`page.py` is separated from `serve.py` so rendering can be tested without a
socket, and so an HTML mistake cannot become an HTTP mistake.

### 4.2 The model is built once, because building it costs 27 requests

Run from the repository root, 2026-08-02, with `archive_results.json` and
`archive_cache/` already populated:

```console
$ python3 - <<'EOF'
import time, urllib.request
n = [0]; real = urllib.request.urlopen
def counted(*a, **k):
    n[0] += 1
    return real(*a, **k)
urllib.request.urlopen = counted
from check import check
from tickets import load
tickets = load()
t0 = time.time(); check(tickets)
print(f"build: {time.time()-t0:.1f}s, {n[0]} requests")
was = n[0]; t0 = time.time(); check(tickets)
print(f"again: {time.time()-t0:.2f}s, {n[0]-was} requests")
EOF
build: 43.0s, 27 requests
again: 0.03s, 0 requests
```

**Only the request counts are asserted.** Wall-clock was 32.1 s on one run and
43.0 s on another; it is network-bound against a third-party API and is not a
figure this spec can hold anyone to. The counts are what the design rests on:

- **Rendering per request is not an option.** 27 requests per page view against
  the operator's free public API is not a polite client, and half a minute is
  not a page load. The model is built once into memory and every request is
  served from it.
- **A refresh must clear the memos first, or it is a no-op that looks like it
  worked.** The second build made **zero** requests and returned an identical
  result in 0.03 s, because the project holds three module-level dicts that are
  never invalidated. A Refresh button wired straight to `check()` would redraw
  the same numbers, report success, and never fetch anything — the failure is
  invisible from the page, which is why INV-17 asserts the memos are empty at
  the moment the builder is called rather than checking that the button works.
  (Counting requests would be the obvious test and cannot work here — §5's
  INV-17 says why.)

All three, enumerated by command rather than by reading. The pattern was widened
before being trusted, so an annotated or `dict()`-built memo could not hide from
it, and the decorator forms were ruled out separately (2026-08-02):

```console
$ grep -nE "^[A-Za-z_]+ *(:[^=]+)? *= *(\{\}|dict\(\))" *.py
check.py:20:_struct = {}
history.py:37:_cache = {}
results.py:44:_divisions_cache = {}
$ grep -nE "lru_cache|@cache|functools|cached_property" *.py
$                      # no output: no decorator-based memo anywhere
```

`tickets.py` holds none, so re-parsing the dump is already unconditional — the
tickets half of a refresh needs no invalidation at all.

```python
class State:
    """The one mutable thing in the server. All access under one lock."""
    def get(self):        ...  # -> (model|None, building, built, stale, error, found, restored)
                               #    `found` added by LOTTO-0019 §4.3 - what the last
                               #    COMPLETED build found that its predecessor did not,
                               #    None when there was nothing to compare against
    def begin(self):      ...  # -> False if a build is already running (no concurrent builds)
    def finish(self, model):   # success: swap in, built=now, stale=False, building=False
    def fail(self, exc, pools=()):  # model UNTOUCHED; stale=True, building=False,
                               # error={"what": str(exc), "pools": [...], "cause": ...}
    def wait_idle(self, timeout): ...  # block until not building; -> False on timeout


def refresh(state, build_model_fn):
    """Rebuild from the sources on a worker thread. Clears the memos first.

    The previous model keeps serving throughout, and survives a failure — that
    is INV-18, and it is why `fail()` never touches `model`.
    """
    if not state.begin():
        return False  # already building; the route answers 409, not 202, so a
                      # second Refresh click is visibly declined, not silently lost
    results.requests_made = 0  # LOTTO-0019 INV-28: SYNCHRONOUSLY, before the thread.
                               # begin() has already set `building`, so a reset on the
                               # worker thread leaves a window where /status reports
                               # the PREVIOUS build's total. Not a memo: those
                               # still clear on the worker thread.
    def work():
        try:
            _clear_memos()                # every per-build memo, named below
            try:
                model = build_model_fn()
            finally:
                _clear_memos()            # before finish() or fail() lets the next build begin
            state.finish(model)           # atomic swap; readers never see a half-built model
        except BaseException as exc:      # SystemExit too, or `building` stays set
            state.fail(exc)               # keep the last good model, flag it stale
    try:
        threading.Thread(target=work, daemon=True).start()
    except Exception as exc:              # no thread to be had: work() never runs, so
        state.fail(exc)                   # nothing else would clear `building`
    return True
```

**`wait_idle()` exists for the tests, and they do not work without it.**
`refresh()` starts a daemon thread and returns at once, so INV-17's "every
memo is empty afterwards" and INV-18's "`stale: true`" are both races against
a build that may not have started, let alone finished. Every case that refreshes
calls `refresh()`, then blocks on `wait_idle(5)` **before asserting**, and fails
on a timeout rather than proceeding. Otherwise the suite passes or
fails for reasons unconnected to the contract, which is worse than having no
case. (Calling `wait_idle()` *before* the refresh is a no-op — nothing is
building yet — and that is the reading which reinstates the race.)

`stale` means **the last refresh attempt raised**; it is not an age. It is set
by `fail()`, cleared by the next `finish()`, and it is the flag the page reads
to tell the user the figures are from an earlier fetch. `built` is the
timestamp of the last *successful* build and is `None` until the first one
lands — which is what `GET /status` reports while the opening build runs.

`results._divisions_cache` is the one that is easy to miss and the one that
matters most: it holds the prize breakdown per draw, so a refresh that skipped
it would fetch new draws and price them from the previous run's division
tables. The other per-build memos: `history._holes`, `history._feed`,
`history._archive` and `history._date_index`, and `backfill._pages`, which
holds payout pages, an unpublished one included (LOTTO-0001 INV-90).
`serve.py::_clear_memos()` empties every one, before the build and again after
it, ahead of `finish()` or `fail()`, so no memo is held between builds and
none is cleared inside the next one.

**Two things outlive a build on disk, and neither is a memo** (LOTTO-0156).
A phone's builds are cut off often, and a new process used to know nothing.

- **The last good model**, `paths.MODEL`. `State.restore(path)` reads it before
  the opening build and turns on keeping: from then on `finish()` writes each
  model that holds tickets, with its `built` time, and removes the file when a
  build finds no ticket. `serve.main()` and `android_entry.start_server()` call
  it; `make_server()` does not, so a test never writes the real file, and
  `LOTTO_NO_BUILD` skips it. `settings` is left out, since a switch may have
  moved since. A file that cannot be read, or that the page cannot draw, is
  ignored: the page then behaves as on a first run. `found` is not computed
  against a restored model (LOTTO-0019 §3), and the phone-gone-quiet notice is
  held back over one, since it may lack messages the dump now holds.
- **The prize tables of settled draws**, one file each in `paths.CACHE`, beside
  the archive's payout pages. `results.divisions()` reads and writes them only
  inside `results.kept_tables()`, which `build_model()` opens, and only when
  its caller gives the draw's date and that is `results.SETTLED_DAYS` or more
  ago. The file name starts with `results.KEPT_NAME`, whose number is raised when
  tables already on disk could be wrong; files under an older name are never
  read, and nothing deletes them. `check.paying_combinations()` gives no date, so the set of divisions
  that pay is asked for on every build. The verifiers open nothing, so they
  ask the site or their recording as before.

**Bind the port before the first build, not after** — the pattern the user's
own `Ants_Projects_Hub_Website/serve.mjs` already uses ("Listen before
refreshing, not after"), read on 2026-08-02. It is JavaScript in a Python
project, so it is a shape rather than code to reuse; the ROADMAP bullet records
the same relationship for the tray. The server
starts answering immediately and serves a *building* page for the first
thirty-odd seconds, rather than leaving the browser to time out on a port
nothing is listening to yet. That opening build goes through the same
`refresh()` above, so it has one code path, one lock and one failure mode.

**Which makes the bind and the build two different functions' work, and that
division is part of the contract rather than an implementation detail.**
`make_server(build_model_fn, token, port)` creates the `State`, binds the
socket and returns `(server, state)`. It does **not** build. The opening
`refresh(state, build_model)` belongs to `main()`, between the bind and
`serve_forever()`, which is what "bind before the first build" means in code.
Two things follow, and the second is the one that is easy to read past:
a server that has been constructed but not run through `main()` holds no model
and is in the **no-build** state — `model is None`, `building` false, no error,
so the render carries `no_build: True` and the page says *no build was
performed* (§6). It is emphatically **not** the *building* state, and the
distinction is not academic: a page told it is building polls `/status` waiting
for a build that was never started. That no-build state is exactly what
`LOTTO_NO_BUILD` (§4.1's table, §6's third empty-page reason) produces on
purpose. And **anything driving `make_server()` directly must perform its own
first build**, because there is no opening `refresh()` to wait for. §7 carries
that as a constraint on the cases, since the cases are what drive it directly.

### 4.3 HTTP surface — LOTTO-0014

The routes, their bodies, their status codes and the 404/405 routing floor
moved to LOTTO-0014 §4.1 in the 2026-08-02 split. The three that this document's
sections depend on: `POST /refresh` drives §4.2's rebuild, `POST /settings`
writes §4.7's two files, and `POST /accept` writes LOTTO-0104's accepted-wins
store.

### 4.4 Security boundary — LOTTO-0014

The `Host` allowlist, the `Origin` rule, the per-run token, the anti-framing and
no-CORS rules, and the ban on request-derived data reaching a header or a file
moved to LOTTO-0014 §4.2–§4.4, along with INV-12, INV-13, INV-14 and INV-21.
Three of its rules bind this document's files:

- `page.py`'s signature is `render(model, token)` — the token is not a model
  key, so §4.1's model shape stays what every fixture is built to
  (LOTTO-0014 §4.3).
- §4.5's ticket filtering is client-side and must not touch the URL — no query
  parameter, no fragment, no `history.pushState()` (LOTTO-0014 INV-21).
- §4.7's `.desktop` bytes are asserted byte-for-byte by LOTTO-0014's INV-14,
  and this document remains the only place those bytes are written down.

### 4.5 What the page shows, and the rule it must not drop

Above the sections, after the page's notice, comes LOTTO-0015's older-results
notice while the archive is missing (INV-111). Then LOTTO-0062's *From a sender
not seen before* notice, when there is anything to list; LOTTO-0062 §4.4 owns
its contract and INV-75 checks it. Then *Some prize divisions cannot be
checked*, when `division_gaps` is non-empty: each pool and division, and that
its wins are not losses; LOTTO-0001 INV-121 owns it. Then the uncheckable banner below.

**The Overview opens the page**, because telling the user when to buy again is
the app's first job (`README.md` § How you would know it works). It says, in this
order: when to buy, as one sentence and one row per running ticket, soonest first;
how many wins wait on the bank; and the newest year's spend and winnings. Its two
buttons go to the tabs that hold the detail. INV-93 holds it.

Four sections follow, in this order — unpaid wins first, because they are the only
thing on the page with a deadline:

1. **Not yet paid** — every win that is unexpired **and** whose `payment` is
   not paid (§4.1, LOTTO-0001 §4.4), and that the user has not accepted
   (LOTTO-0104), latest draw first (INV-85), each naming
   its exact game (*Lotto Plus 1*, not *Lotto*; INV-95), its division, its amount, its deadline,
   and its payment state in words: *unpaid*; *partly paid — the bank paid R p
   of R c on this ticket*, from `ref_paid_cents` and `ref_computed_cents`; or
   *payment unknown*. A win with no `payment` key renders as *payment
   unknown*. A paid win does not appear here and carries no deadline
   anywhere on the page (INV-70). The section shows **no summed total**: the
   figures are per reference, and a sum of partly paid tickets would read as
   money owed. A deadline within 30 days is marked; one falling **today** is
   marked distinctly, because §6's build-time expiry makes today's the one the
   page can be wrong about. **Empty state:** *No unexpired win is waiting on
   the bank.* That sentence is true only because missing payout data puts
   every win here as *payment unknown* rather than emptying the section. It
   points at the uncheckable banner only when that banner is drawn.
   Where the user has accepted every waiting win, it and the Overview's read
   *No win is waiting on the bank that you have not accepted.* Each row has an
   **Accept** button.
   **Paid by the bank** follows in the same tab, with the same columns and no
   deadline (INV-94). **Accepted by you** follows that, only when the user has
   accepted a win; LOTTO-0104 §4.4 owns it.
2. **Still outstanding** — two groups under one heading, because both are
   "not finished", and neither is a loss. The heading is deliberately not "Live
   tickets": a 2019 ticket has no draws still to come, and filing 974 unscorable
   entries under a heading that asserts they do would be the cardinal error
   wearing the section title. The two groups are **draws still to come**, showing
   draws remaining, and **not checkable**, showing why. Two tickets have
   **draws still to come** today — the unit here is the ticket, not the entry, because a
   ticket is what has draws left to run; the unscorable entries below are also
   listed here and are not counted by this figure:

   ```console
   $ python3 -c "
   from history import covered, scorable
   from tickets import load
   print(sum(1 for t in load() if any(
       scorable(t, pf) and len(covered(t, pf)) < t.ndraws for pf, _ in t.pools)))"
   2
   ```

   **Draws remaining is only meaningful for a scorable entry**, which is why the
   expression above tests `scorable()` first. For an entry nothing can score
   `covered()` returns `[]` by contract, so a naive `ndraws - len(covered(...))`
   reports a 2019 ticket as having all ten draws still to come. That is the
   project's cardinal error wearing a new hat — "no data" rendered as "yet to
   be drawn" instead of as "did not win" — and INV-15 is what catches it.

   **Every unscorable entry renders in this section**, unconditionally, with
   "draws remaining unknown — not checkable" and `draws_remaining: None` per
   §4.1. No "is its window still open?" test gates it, because for an
   unscorable entry that predicate cannot be computed: `covered()` returns `[]`
   by contract, and for a `no_pool` entry such as `daily/1` there is no draw
   calendar at all to measure a window against. Omitting these would be the
   cardinal error a third time — a reader takes an absence for "nothing
   outstanding".
3. **Every ticket** — filterable by game, pool, year bought and checked state
   (LOTTO-0021), showing cost, boards, the
   pools its price paid for, and per pool one row with **two** cells that
   matter: what it won (`won_cents`, §4.1) and, when nothing could score it,
   the reason. The won cell is the one INV-15 asserts against, and it is why
   the entry shape carries `won_cents: int|None` rather than a bare integer —
   `0` and "not checkable" must not render the same.
   **Filtering is client-side**, over rows already in the document, and must
   leave the URL byte-identical — LOTTO-0014 §4.4 states that rule and INV-21
   asserts it, including the markup forms (a `href="?…"` link, a GET form) that
   are easier to reach for than a `pushState`.
   **A filter must never make "not checkable" disappear unnoticed** (INV-101).
   Every filter opens on "all". While any filter is on, a note above the table
   says how many entries are hidden and how many of those could not be checked.
4. **Spend against winnings** — §4.6.

**The Bank's record tab** (LOTTO-0032) follows *Wins*. It lists every
reference where `check.reconcile()` does not say `agree`, from the same
records the wins' payment states use. Each row shows the bank's figure and
the app's, and says what the difference means and why, in `check.py`'s
words. Agreements are counted, not listed (the user, 2026-11-11). With no
payout data the tab says nothing was compared — never a count of zero, and
never a table. INV-104 holds it.

**The uncheckable rule is structural here, not prose.** `check.py::uncheckable_report()`
returns `(lines, counts)`, and `counts["wholly"]` / `counts["partly"]` are the
ticket lists themselves — which is what the banner needs. **It is not the source
for the per-entry reason**: `counts["too_old"]` and `counts["no_pool"]` are
integers (`"too_old": len(too_old)`), and the `(ticket, plus_flag)` lists behind
them are local to the function. So **`serve.py`'s builder** derives each entry's
reason into `model["entries"][i]["reason"]` (§4.1); `page.py` only renders what
it finds there. Since LOTTO-0007 (d) the derivation is a pure function the
builder calls, so a case can call it with no dump and no archive:

```python
def entry_reason(ticket, rows, hole=False) -> str | None:     # in serve.py
    """`rows` is history.all_draws(ticket.game, plus_flag) and `hole` is
    history.crosses_hole(ticket, plus_flag), both passed in."""
    # 1. ticket.oversized (LOTTO-0001 INV-67)
    #    -> "board A: more numbers than one line of this game holds"
    #       ("boards A, B: ..." for more than one; labels joined by ", ")
    # 2. no boards (LOTTO-0001 INV-165)
    #    -> "no board line in the ticket's message could be read"
    # 3. ticket.short_boards (LOTTO-0001 INV-191)
    #    -> "board A: fewer numbers than one line of this game holds"
    # 4. not rows -> "no results source carries this pool"
    # 5. ticket.start before rows[0]["date"]
    #    -> "predates all draw data for this pool (earliest 1 Jan 2019)",
    #       the date written as page.py::long_date() writes it
    # 6. hole (LOTTO-0001 INV-166)
    #    -> "the result of a draw it covers could not be read"
    # 7. otherwise None
```

That is the same split `uncheckable_report()` makes, in the same
order — the boards first, because such a ticket is unscorable in
every pool whatever its draws — recomputed rather than imported, which §7
requires anyway. The banner's totals still come from `uncheckable_report()`,
so the page cannot disagree with `check.py` about how many entries are
excluded. The board labels in the oversized reason are line letters, never
numbers, so the reason carries no ticket data.

The page renders per entry:

- An entry nothing can score renders as **"not checkable"** with its reason —
  never as a blank cell, a dash, a zero, or an absence from the table. A blank
  cell in a money column reads as nil, which is the failure this project exists
  to prevent.
- A ticket checkable in one pool and not another renders **both** facts on the
  same row. A `Daily Lotto Plus` ticket older than that pool's first listed draw
  is this shape; a page that files
  each ticket under one heading would have to pick a wrong one.
- The counts banner (974 of 1,233 entries, 426 tickets wholly and 11 partly)
  renders above the wins, not below, and is not collapsible. It names each
  reason that has a non-zero count, `odd_board` included, and its explanation
  is worded to hold for every reason: the entries are not losses because none of
  them could be scored — never "nothing exists to score them against", which
  is false of an oversized board whose pool has draws (INV-68). As built: the
  sentence reads *They are not losses — none of them could be scored.*, and
  the oversized reason's part reads the count, then *is* or *are*, then *on a
  ticket whose board holds more numbers than one line of its game* —
  LOTTO-0009 §4.6's report wording. A ticket with no readable board reads *on a
  ticket whose message has no board line this app can read*, and an entry over an
  unread draw *covers a draw whose result could not be read*.

INV-15 asserts this against a fixture built for it, because it is the one rule
here that no compiler, linter or type check can see.

### 4.6 Spend against winnings

Per `docs/specs/LOTTO-0009-entered-pools.md` §4.7 — that spec owns the rule,
this one implements it and provides its check. Per-entry cost is that tier's own
board price, in cents:

```text
entry_cost_cents = tier_increments(game, era)[plus_flag] * paid_lines * ndraws
```

**`docs/specs/LOTTO-0036-period-totals.md` §4.1 decomposes this same formula**
to the share belonging to one draw, by removing the `ndraws` factor. The two are
one statement, not two: change the expression here and that section is wrong,
and it says so in its own text. Do not maintain them independently.

**`paid_lines` is `len(Ticket.boards)`.** There is no `paid_lines` attribute —
`tickets.py::entered_pools()` takes it as a parameter and `parse()` passes
`len(boards)`, under the comment *"Multiplay is already expanded above, so one
board here is one paid line"*. So the expansion has already happened by the
time anything here sees a ticket, and `len(t.boards)` is the count that was
charged for, including each Multiplay combination. Stating it matters because
the two readings differ **only** on Multiplay tickets, which is the one place
the error would not show up in a spot check.

`tier_increments(game, era)` lives in **`serve.py`**, module level, called by
`build_model()` — the only module that computes, per §4.1 — and its result
writes `cost_cents` onto each entry.
It is **plural and takes two arguments**, returning the whole `{plus_flag:
increment}` mapping for that game and era; the per-entry value is the
`[plus_flag]` lookup on it, which is why the formula above indexes rather than
passing a third argument.

**The builder also computes `spend.compared_cents` and `won.compared_cents`, and
`page.py` renders those two verbatim rather than summing anything.** This is the
one place the document insists on a single source, because both plausible
renderer-side sums are wrong: `entries[].cost_cents` carries no `resolved` flag
(only `tickets[]` does) and no `scorable` filter is implied by summing it, so a
renderer adding that column up produces exactly INV-16's failure. `cost_cents`
on an entry is a per-row display value and nothing else.

**Both sides of the comparison are scoped the same way**, which is what makes it
a comparison at all: spend over the scorable entries of resolved tickets, and
winnings over the wins on those same entries. `won.lifetime_cents` is *not* that
figure — `tickets.py::parse()` gives an unresolved ticket a fallback single tier
so `check.py::check()` scores it like any other, and its wins land in the
lifetime total while its cost is excluded from the spend side. Comparing the two
would put an unearned surplus on the page for the same reason comparing lifetime
spend would put a false loss on it.

`tier_increments()` reads the **increment** column of `tickets.py::TIER_PRICES`
— a different column from the cumulative total `entered_pools()` matches on,
and conflating them prices a R10.00 Lotto ticket at R22.50. It is written at
this call site, as LOTTO-0009 §4.7 says it should be.

**The comparison is drawn over the checkable entries of resolved tickets only** —
both conditions, and the snippet below carries both because it is the only
executable statement of the figure an implementer will copy. `and t.resolved`
changes nothing today (`unresolved tickets 0`, measured in the same run), which
is exactly why it has to be written down rather than left to the numbers: the
day one price fails to resolve, a snippet missing that clause keeps agreeing
with itself and stops agreeing with `serve.py`.

```console
$ python3 - <<'EOF'
from history import scorable
from tickets import HANDOVER, TIER_PRICES, load
life = chk = cost = 0
for t in load():
    era = "sizekhaya" if t.bought >= HANDOVER else "ithuba"
    inc = {pf: i for pf, _p, i in TIER_PRICES[(t.game, era)]}
    cost += round(t.cost * 100)
    for pf, _ in t.pools:
        c = inc[pf] * len(t.boards) * t.ndraws
        life += c
        if scorable(t, pf) and t.resolved:
            chk += c
print(f"lifetime R{life/100:,.2f}, checkable R{chk/100:,.2f}, sums back: {life == cost}")
EOF
lifetime R28,244.50, checkable R10,603.50, sums back: True
```

The winnings side, from the same run (all wins are on checkable entries by
construction — `check.py::check()` skips an entry `scorable()` rejects):

```console
$ python3 -c "
from check import check
from tickets import load
tickets = load(); wins = check(tickets)
live = [w for w in wins if not w['expired']]
print(f\"won lifetime R{sum(w['amount'] for w in wins):,.2f}, \"
      f\"unexpired R{sum(w['amount'] for w in live):,.2f}, \"
      f\"unresolved tickets {len([t for t in tickets if not t.resolved])}\")"
won lifetime R2,651.60, unexpired R2,418.90, unresolved tickets 0
```

| Figure | Value | Shown as |
|---|---|---|
| Spend on entries that could be scored | R10,603.50 | the comparison |
| Winnings on those entries (`won.compared_cents`) | R2,651.60 | the comparison |
| Lifetime spend, all 1,233 entries | R28,244.50 | a separate, labelled line |

`won.lifetime_cents` stays in the model and the page does not show it:
`page.py::_spend_section()` renders the two comparison figures and lifetime
spend only. The unexpired total the command prints is not shown and is not in the model:
it counts wins the bank already paid, so it would read as money still owed
(LOTTO-0011). `won.unexpired_cents` was removed by the user's decision of
2026-10-15.

**The identity holds only where the price resolved, and the display must say so.**
LOTTO-0009 §4.7 states it with that condition — *"the entry costs sum back to
it, and only when the price resolves"* — and the condition is load-bearing:
`tickets.py::parse()` falls back to `pools = [(plus_flag, pool_id)]`, a single
name-derived tier, when `entered_pools()` comes back unresolved, and that one
tier's increment cannot sum to what the SMS charged. So:

- **Lifetime spend is the sum of the per-entry costs over all 1,233 entries**,
  not `Σ round(Ticket.cost * 100)` over tickets. The two are the same number
  exactly when every price resolves — which is the case today, `unresolved
  tickets 0` above — and they part company on the one ticket whose price does
  not, because a name-derived single tier cannot sum back to what the SMS
  charged. The entry sum is what the builder computes and what the table row
  above labels, and it is the honest one to display beside a comparison that is
  also drawn over entries. **The gap does not go unreported**: an unresolved
  ticket's full `Ticket.cost` is carried on its own line (below), so the reader
  is told what the lifetime figure could not apportion rather than left with two
  totals that quietly differ.
- **The comparison is over resolved tickets' checkable entries only.** An
  unresolved ticket contributes to neither side of it.
- **Unresolved tickets get their own labelled line** — count and total cost —
  in the same spirit as INV-7's "reported, never guessed at". Silently dropping
  them from the comparison while their cost sits inside the lifetime figure
  would make the two lines disagree with no explanation.

`sums back: True` in the run above is the identity holding across all 558
tickets *today*, and it holds because **`unresolved tickets 0`** — measured in
the same breath, because the first figure means nothing without the second. One
unresolved ticket falsifies the identity without changing anything else on the
page, which is exactly the silent case INV-16 is scoped to exclude. Comparing R28,244.50 against R2,651.60 would convert 974 unscorable
entries into losses and put a false −R25,592.90 on the page; the two totals
never appear in the same subtraction. INV-16.

### 4.7 Settings panel

Two settings, both booleans, rendered as on/off switches. The phone's page adds
a third, its Wi-Fi refresh choice: `wifi_refresh` in the same `settings.json`,
owned by LOTTO-0106 §4.4.

| Setting | Stored as |
|---|---|
| Start the tray at login | presence of `~/.config/autostart/lotto-tracker-tray.desktop` |
| Open the page when the tray starts | `open_on_start` in `~/.config/lotto-tracker/settings.json` |

The autostart setting has no separate record — the file *is* the state, so the
switch cannot drift from whether an entry exists; which program it starts is
kept current by LOTTO-0015 §4.4. Both paths honour an absolute
`$XDG_CONFIG_HOME` and fall back to `~/.config`.

**Turning autostart off deletes the file**, and a file that was already gone is
success, not an error — `os.remove()` under `except FileNotFoundError`, this
project being `os`-based rather than `pathlib`-based throughout; it does
not rewrite `X-GNOME-Autostart-enabled` to `false`. That key is present in the
template below and is exactly what invites the wrong implementation — but a file
that exists with the key flipped breaks the "presence *is* the state" rule this
setting is built on, and leaves two places that can disagree. A failed unlink
returns 500, like a failed write. **That 500 carries no body** — LOTTO-0014
§4.1's header table gives it `Content-Length: 0` — so the reason reaches the
user by the switch snapping back to its true state on the re-read, not by text
in the response.

The written file, verbatim and entirely constant apart from the one derived
path — **this is the only place these bytes are written down**, and
LOTTO-0014's INV-14 asserts them byte-for-byte:

```ini
[Desktop Entry]
Type=Application
Name=Lotto Tracker
Comment=Tray control for the local lottery page
Exec=<serve.autostart_exec()>
Terminal=false
Categories=Utility;
X-GNOME-Autostart-enabled=true
```

In a source checkout `serve.autostart_exec()` is
`"<sys.executable>" "<dirname(abspath(serve.__file__))>/tray.py"`; in the
AppImage it is `"<$APPIMAGE>"`, the file's own path (LOTTO-0015 §4.4, INV-108).
Both fields are quoted, because a repository directory containing a space would
otherwise split into two arguments and the entry would silently do nothing;
LOTTO-0015 §4.4 owns the escaping of a path's special characters. The
interpreter is `sys.executable`, not the string `python3`: the autostart
session's `PATH` is not the one the server was installed under, and this is
precisely the launch path where that bites. (LOTTO-0013 §4.2 applies the same
rule to the child it spawns, for the same reason.) Both are substituted at write
time, so the bytes on disk are constant for a given install — which is what lets
LOTTO-0014's INV-14 assert them.

`open_on_start` defaults to **false** (LOTTO-0095: the tray autostarts at
login, and the user did not want a tab opened at every boot; it defaulted to
true until 2026-11-06), and it has **three** readers: `tray.py`
at startup (LOTTO-0013 §4.3 owns what the tray *does* with it), the page
at every build and load (§4.1's `settings` key), and `POST /settings` when it
re-reads after writing.
**The same fallback binds all three: a missing, unreadable or malformed
`settings.json` yields the default rather than raising, and so does a value of
the wrong kind** (`tools/verify_page.py::bad_settings_fall_back`). Stating it once, here,
matters because each reader fails differently if left to decide for itself — the
tray never appears, the build dies, or a toggle 500s — and all three would be
caused by one corrupt file that should simply have been ignored. This document
owns the file: its path, its key, that default and that fallback. Writing the file creates its directory idempotently —
`os.makedirs(dirname, exist_ok=True)` — and `exist_ok` is the load-bearing half:
without it the *second* enable raises `FileExistsError`, which is the **normal**
case, and would surface as §6's 500 on every toggle after the first.

**Accessible switch markup.** The switch is a styled
`<input type="checkbox" role="switch">`, not a `<div>` with a click handler:
`role="switch"` is the ARIA pattern for a two-state toggle, and building it on
a real checkbox keeps keyboard focus, Space to toggle, and the state a screen
reader announces. The visual is CSS; the semantics are the native control.

### 4.8 What starts and stops it — LOTTO-0013

The tray, `supervise.py`, the spawn-and-reap lifecycle and the headless
contract are LOTTO-0013. Two of its rules bear directly on this document's
files. The port rule moved: `serve.py` resolves its port once and uses that same
value both to bind and to build the `Host` allowlist, and since LOTTO-0024 that
is stated **in this document's §4.1**. INV-24 asserts the resolution and the
bind; **the allowlist half it does not assert** — §11 records that gap and why
no case can see it — and LOTTO-0014 §4.2 owns the allowlist itself. LOTTO-0013
§4.5 keeps the tray's own, deliberately different, policy on a bad value. The second
rule is still stated there rather than here: everything in `serve.py` that binds, builds or serves
sits behind `if __name__ == "__main__":` (LOTTO-0013 §4.4, which is what makes
its INV-19 observable).

### 4.9 Colour themes — LOTTO-0076

The page opened white, which its owner reads as glare rather than as a style.
So **dark is the default in the stylesheet itself** — the `:root` palette, not
a theme chosen by script. A page that never runs a line of JavaScript is
already dark, and there is no default paint for a stored choice to flash past.

Theme colour is stated once, as eleven named roles, and every rule using one
reads a variable. The game colours are fixed.
A theme is therefore a row in `page.py::THEMES` rather than a second
stylesheet, and **every theme must fill every role**: one left unset falls
through to whatever the browser paints, which is the white this section exists
to remove.

**Balls are coloured by game and role, and their colours do not move with the
theme.** Game and role is what the operator's own markup distinguishes — its
archive rows carry `lotto ball`, `lotto bonus-ball`, `pb ball` and `powerball`,
and no per-number colour — so it is the distinction that exists to follow.
Holding them still is a legibility decision rather than an aesthetic one: a
colour that moved with the theme would need its contrast re-checked against
every theme, and each ball states its own background *and* its own foreground
so that no theme can decide whether a number is visible. A number that did not
match (INV-97) is the one exception: a ring in its game's colour, with its figure in
the theme's foreground, which INV-62 holds readable in every theme.

**The choice lives in the browser, not in `settings.json`.** Routing it through
`POST /settings` would give that file a second writer for something the tray
never reads, against §4.7's one-reader rule. It is stored as a theme *name*,
applied in `<head>` before the body exists, and it reaches no URL — INV-21's
rule, which a preference kept in a query string would breach.

## 5. Invariants

This document holds **INV-15 to INV-18** — the honesty rules on the data the
page renders — **INV-48**, added 2026-08-20 with LOTTO-0035 and the same kind
of rule one column further right, **INV-62 and INV-63**, added 2026-09-06
with LOTTO-0076, **INV-68 and INV-70**, added 2026-10-15 with LOTTO-0007 (d)
and LOTTO-0011, **INV-78**, added 2026-10-30 with LOTTO-0082, **INV-137 to
INV-140**, added 2026-12-22 with LOTTO-0156, and **INV-24**,
which is an honesty rule
about the port the process binds rather than about the data, and lives here
because §4.1's environment table and §6's failure mode are both this
document's. LOTTO-0001
holds INV-1 to INV-6, INV-22 and INV-26, LOTTO-0009 INV-7 to INV-11,
LOTTO-0014 INV-12 to INV-14 and INV-21, and LOTTO-0013 INV-19, INV-20, INV-23
and INV-25. No
number moved in either 2026-08-02 split — CHANGELOG.md and sibling specs cite
them unqualified.

- **INV-48** — The page shows the numbers the user chose beside the numbers
  drawn, and a set it does not hold is said in words rather than rendered
  blank. Added 2026-08-20 (LOTTO-0035): the user's stated need is to compare
  what was played against what came up, and a blank cell where numbers belong
  asserts something about the ticket instead of about what is known — INV-15's
  rule, one column to the right.
  *Test:* `tools/verify_page.py`, case `numbers_chosen_and_drawn`. Its two
  fixture sets are **disjoint on purpose**: a renderer that puts the chosen
  numbers in both columns satisfies every per-number assertion when they
  overlap, so the case also asserts the two cells differ. Red-tested by
  `--break no_drawn_numbers` (renders the chosen half only, which is the shape
  a half-finished change leaves behind, since the drawn half needs the model to
  carry per-win draw detail) and `--break blank_numbers_cell` (renders an
  absent set as an empty cell).
  **Writing the second break found a defect in the case rather than in the
  code**, which is the second time this flag has done that (see §13 and
  CHANGELOG). The break first patched `page._balls` and the case stayed GREEN:
  `_boards_cell()` answers the empty case itself and never calls `_balls`, so
  the assertion was being satisfied by a path the break did not touch. A break
  aimed one function too low proves nothing and looks identical to one that
  works.
- **INV-62** — The page paints dark before any script runs, every theme it
  offers fills every colour role, and every one of them is readable. Added
  2026-09-06 (LOTTO-0076). The three clauses are not interchangeable:
  completeness is what stops a theme falling back to the browser's own white,
  the default living on `:root` is what makes dark the no-JavaScript state
  rather than a preference someone has to set, and the contrast floors are what
  stop a palette being adopted for its looks and leaving text unreadable. Body,
  secondary, accent and warning text each clear 4.5:1 against every surface
  the stylesheet draws them on: the page, a panel and both notice tints, and so
  does any other role the stylesheet writes text in. A win's amount and the note
  beside it clear it on every row of *Not yet paid*, at each layout's width. A
  ball clears 4.5:1 against its number, its shine included where the digits are;
  `--bad` and `--on` draw borders and fills and take the 3:1 non-text floor.
  *Test:* `tools/verify_page.py`, case `theme_is_dark_and_readable`.
  Red-tested by `--break theme_default_light` (a light `:root`),
  `--break ball_without_colour` (the disc keeps its background and the number
  inherits the theme foreground) , `--break theme_unreadable_palette` (one
  theme's secondary text set to its own background),
  `--break faint_text_on_panel` (Gruvbox's secondary text as it was before
  LOTTO-0123: readable on the page, 4.17:1 on a panel),
  `--break paid_stamp_faint` (the *Paid* stamp's word in `--on`),
  `--break amount_on_tint` (the white amount on a near deadline's tint),
  `--break note_white_on_card` (the note beside it white on a phone's card) and
  `--break shine_over_digits`. The contrast is calculated from the stylesheet;
  **nothing** measures a drawn page. **Writing the case found a
  defect in the case rather than in the code**, the third time this flag has
  done that: the option scrape was unscoped and collected the game, pool and
  period filters as well as the themes — so it failed wrongly *and* would have
  printed ticket data in its own failure message.
- **INV-63** — Choosing a theme writes one browser key holding a theme name,
  and touches nothing else. No query parameter, no fragment, no history entry,
  no ticket data, and no second writer for `settings.json`. Added 2026-09-06
  (LOTTO-0076). This is INV-21's rule reaching a control that did not exist
  when INV-21 was written, and §4.7's one-reader rule reaching a preference
  that had no reason to be shared with the tray. Settings shows one preview per
  theme, and a preview only moves the dropdown, so one place applies a theme. With
  no script the dropdown shows instead (LOTTO-0092). **What a click does runs in
  the browser and no case runs it**; it was checked in Chrome on 2026-11-02.
  *Test:* `tools/verify_page.py`, case `theme_is_dark_and_readable` — the
  rendered page must carry exactly one `setItem("lotto-theme"`, and none
  of the URL-writing calls INV-21 already forbids. Break `theme_preview_dropped`.

- **INV-15** — An entry nothing can score renders as "not checkable" with its
  reason, and never as a blank, a dash, a zero, or an omission; a ticket
  checkable in one pool and not another shows both facts.
  *Test:* `tools/verify_page.py`, case `uncheckable_not_a_loss` — hands the
  renderer a hand-authored model (`fixture_model()`, through `render_pure()`)
  carrying three synthetic entries: a Daily Lotto ticket's two pools, one
  scorable and one not (*partly* uncheckable), and a Lotto entry whose pool is
  unscorable (*wholly* uncheckable). It does **not** run `serve.build_model()`:
  no case in that file does, and `render_pure()` installs an `all_draws` double
  that raises, to prove `page.py` does no I/O. So this case sees renderer
  defects only; a builder that dropped an unscorable entry before the model
  was made would pass it (LOTTO-0007 (o), corrected 2026-09-28 — this clause
  had claimed the real builder ran).
  **Both are needed, and the second is the one that matters most.** With only
  the partly-uncheckable ticket, a renderer that iterates tickets which produced
  at least one scorable entry — and then appends their remaining pools — passes
  the case while silently dropping every wholly uncheckable ticket. That is 426
  tickets against 11 (§4.5), and it is precisely the failure this invariant's
  *Breaks when* names. A fixture that cannot see the bug its own clause
  describes is testing something else.
  The case asserts, for **both** tickets: every unscorable pool's row is
  present, its reason string is rendered, and the text of its amount cell is
  **not** in `{"", "-", "–", "—", "0", "0.00", "R0.00", "R0", "0,00", "R 0.00",
  "n/a", "N/A"}`. It also asserts the *scorable* pool's row of the partly
  uncheckable ticket is present with a real amount — otherwise the invariant's
  second clause, that a ticket checkable in one pool and not another shows
  **both** facts, has no assertion at all and a renderer dropping the checkable
  half passes.
  Naming the forbidden strings is the assertion; "no zero-amount cell" is not
  observable, and a blank or a dash is the likelier rendering than a literal
  zero.
  *Breaks when:* the renderer iterates wins rather than entries, so an entry
  with no win simply does not appear — the failure mode that needs no bug, only
  an omission.

- **INV-16** — The compared spend is the apportioned cost of the checkable
  entries of resolved tickets, and nothing else; lifetime spend appears only as
  a separately labelled figure.
  *Test:* `tools/verify_page.py`, case `spend_over_checkable` — over a fixture
  of **four** tickets (one fully checkable, one partly, one wholly unscorable,
  and one whose price resolves to no tier), asserting the unresolved one
  contributes to neither side of the comparison and appears on §4.6's separate
  labelled line. Without that fourth ticket the "of resolved tickets" clause
  cannot fail, and the real dump supplies no case — it currently holds
  **`unresolved tickets 0`**, so this fixture is the only place the rule is
  ever exercised. The case
  asserts the rendered compared-spend figure **equals** a recomputation the case
  performs itself from `tickets.py::TIER_PRICES` — `Σ increment × len(boards) ×
  ndraws` over the scorable entries of resolved tickets — **never by calling
  `serve.py`'s `tier_increments()`**, which is the code under test and would make
  the case agree with whatever the builder did (§7's third constraint), and that the rendered lifetime figure is a different, larger
  number. Equality against a recomputed value is the assertion; "the lifetime
  total never appears as an operand" is not something a test can observe.
  **The case holds the rendering half only**, and reports as
  `INV-16 (rendering)`: it writes the figure it recomputes into its own
  fixture model, so no change to `build_model()`'s derivation can turn it red.
  That derivation is checked by nothing (LOTTO-0129).
  *Breaks when:* the comparison uses `sum(t.cost for t in tickets)` — the
  obvious expression, and the lifetime figure — which puts a false loss of
  R25,592.90 on the page; or an unresolved ticket is folded into the compared
  spend, where its name-derived single tier cannot sum to what it cost (§4.6).

- **INV-17** — A refresh empties **every** memo §4.2 names before rebuilding,
  which is what makes it re-fetch rather than redraw, and again after the build,
  so none is held between builds. The files §4.2 keeps are not memos: INV-137
  and INV-138 say what they may hold.
  *Test:* `tools/verify_page.py`, case `refresh_refetches` — puts a sentinel
  entry in each memo `build_memos()` lists, runs a refresh with a stub builder
  that **records whether all were empty at the moment it was called** and then
  fills each, and asserts on that recording, that the builder was called exactly
  once, and that every memo is empty once the build is done. Breaks
  `clear_after_build`, `feed_kept` and `memos_held_after` each redden it.
  **Asserting they are empty *afterwards* does not test this invariant.** The
  contract is that the memos are cleared *before* the rebuild; an implementation
  that builds first and clears second satisfies "empty afterwards" perfectly
  while doing exactly what the invariant forbids — redrawing from the previous
  run's division tables, which §4.2 calls wrong money rather than stale money.
  The stub builder is the only thing that can observe the ordering, because it is
  the only code that runs at the moment in between.
  Counting `urlopen` calls would be the obvious test and cannot work here: §7's
  seam replaces the builder, so no request is ever issued and the count is zero
  on every refresh whether or not the memos were cleared — a case that can
  never pass, let alone fail for the right reason. Asserting the memos are
  empty tests the contract §4.2 actually states, and it is the assertion that
  distinguishes clearing three from clearing two.
  *Breaks when:* any memo §4.2 names is not cleared, before the build or after
  it. Measured: a
  second build in the same process makes 0 requests and returns an identical
  result, so this failure is invisible from the page. Clearing two of the three
  is the likelier bug than clearing none, and it is worse: the page would show
  new draws priced from the previous run's division tables, which is wrong
  money rather than stale money.

- **INV-18** — A failed refresh leaves the previous model serving and says so;
  it never serves an empty or zeroed page. After a restart the previous model
  is the one kept on disk (INV-137).
  *Test:* `tools/verify_page.py`, case `failed_refresh_keeps_model` — serves a
  fixture model, refreshes with a **stub builder that raises**, and asserts the
  original wins still render, that the page itself says the figures are from an
  **earlier fetch** — the "and says so" half of the invariant, which `stale` in
  a JSON route does not deliver to the person reading the page — read with the
  page's script removed, since the script holds the same words, and that it
  does not say no ticket could be checked, that
  `GET /status` reports `stale: true`, and that `built` is unchanged from before
  the failed attempt.
  *Breaks when:* the model is cleared before the rebuild, or an exception on
  the background thread leaves `state` empty. The operator's API failed with
  `URLError(SSL: UNEXPECTED_EOF_WHILE_READING)` on **four of the seven** build
  attempts made while measuring this spec (2026-08-02), so this is a routine
  path rather than a rare one, and it is the reason §6 treats a degraded page
  as a normal state instead of an error.

- **INV-24** — The bound port is `$PORT`, else `$LOTTO_PORT`, else 4322; a
  **non-empty** value that cannot be a port ends the process non-zero with a
  message naming **the variable and the value**, and never falls back to another
  port. Unset and empty are not values and fall through (§4.1).
  *Test:* `tools/verify_page.py`, case `port_from_environment` — three parts, in
  this order, because the invariant makes three different kinds of claim.
  **First, the resolution.** `resolve_port()` is
  called with **explicit environment dicts** for the resolution half: neither
  variable, both empty, each alone, both together (`$PORT` wins), an empty
  `$PORT` beside a set `$LOTTO_PORT`, and — the case that pins the
  short-circuit — a **bad `$LOTTO_PORT` behind a valid `$PORT`**, which must
  resolve rather than exit, because nothing read it. Without that last dict an
  implementation validating both variables eagerly passes every assertion while
  breaking §4.1's third rule. Explicit dicts rather than `os.environ`,
  or the case passes or fails according to how the developer's shell happens to
  be set. Then eight rejected values — `abc`, `80`, `0`, `65536`, `-1`,
  `4322.0` on `$PORT`, and `abc` and `80` on `$LOTTO_PORT` — each of which must
  raise `SystemExit` whose message contains **`<NAME>=<value>` joined** — the
  value quoted or bare, since the non-numeric path `repr()`s it so that
  `PORT='59 99'` reads unambiguously rather than as a stray space in the
  message; a
  resolution to any number is the failure, and the message assertion is what
  distinguishes this from a bare crash. The joined form is the assertion, not the
  value alone: the message also carries the bounds `1024-65535`, so a bare
  substring test passes trivially for `PORT=0` — the digit is in `1024` — and
  asserts nothing at all for the one value most likely to be mishandled.
  `$LOTTO_PORT` is in that list because the unhandled
  `ValueError` this invariant replaces was on *its* path, and fixing only the
  new variable would leave the traceback exactly where it was.
  **Third, three real children**, because resolving a number and binding it are
  different claims and only a process can settle the second: a
  `python3 serve.py` with `$PORT` set must answer on that port; a `Supervisor`
  constructed with an **explicit `port=`** while the session exports a
  *different* `$PORT` must still land its child on the port the tray is watching
  (LOTTO-0013 §4.5's 421 — and the explicit argument is load-bearing, since a
  bare `Supervisor()` resolves `$PORT` itself and the two ports would be the
  same one, making the assertion vacuous); and a `python3 serve.py` with a
  **bad** `$PORT` must exit **non-zero** having bound nothing. **That third
  child carries a valid `$LOTTO_PORT` pointing at a known-free port, and the
  case tries to connect to that port while the child is alive** (LOTTO-0129):
  a probe after exit sees a port nobody holds any more. The trap is what separates
  "exited" from "fell through to the next variable", which is the failure the
  invariant is about and which an exit-status check alone cannot see. The third is not redundant with the resolution half: everything
  above it tests `resolve_port()`, and an implementation whose `main()` caught
  the `SystemExit` and bound 4322 anyway would pass every one of those
  assertions while doing exactly what `--break port_silent_fallback` does.
  All three run under `LOTTO_NO_BUILD`, like `no_orphan_server` and for the same
  reasons (§7). The rejected child's message is read off its **stderr** pipe,
  which is where `SystemExit` puts it and is therefore part of what the case
  asserts.
  **Second, `supervise.py`'s resolver**, which shares this precedence and
  inverts the policy (LOTTO-0013 §4.5): eight `Supervisor()` constructions
  assert the same order — and that a bad value yields 4322 **with a
  `port_fallback` message naming the variable and the value, joined**, where
  this side exits, while every good value leaves `port_fallback` unset. All
  three are asserted, because the fallback is only defensible while the user is
  told: one that stopped saying so, or said so on a value that was fine, would
  pass a case checking the port alone. This part sets and restores
  `os.environ` rather than passing a dict — `_port_or_default()` takes no env
  mapping, unlike `resolve_port(env=None)` — which is the one exception to the
  explicit-dicts rule above and is why the restore is in a `finally`.
  *Breaks when:* a bad value warns and serves 4322 anyway — `--break
  port_silent_fallback`, which is the failure this invariant exists for, since a
  manager that asked for port 80 and silently got 4322 has been told nothing —
  or the precedence is the other way round (`--break lotto_port_wins`), which is
  indistinguishable from correct on every machine where only one of the two is
  ever set. Two more break the tray's half: `--break supervisor_ignores_port`
  has it read `LOTTO_PORT` only — the shape before LOTTO-0024, where a `$PORT`
  set for the whole session is silently dropped on the one path a human starts
  by hand — and `--break tray_silent_fallback` keeps the fallback and stops
  reporting it, which is the same silent substitution this invariant exists to
  forbid, arriving where there is no terminal to notice it in.

- **INV-68** — An entry of a ticket with an oversized board (LOTTO-0001 INV-67)
  carries a `reason` naming the oversized board, and the uncheckable banner
  names that reason with its own count. A Lotto board too big to expand gets
  the same reason and wording. A ticket with no readable board (LOTTO-0001
  INV-165) has its own reason and count in both places, and so have a ticket
  with a short board (INV-191) and an entry covering a draw that could not be
  read (INV-166). The banner's explanation holds for every reason. Added
  2026-10-15 (LOTTO-0007 (d)).
  *Test:* `tools/verify_boards.py`, case `huge_multiplay_is_not_expanded` for a
  Lotto board's reason; case `odd_board_is_named` — calls
  `serve.entry_reason()` on a fixture ticket whose `oversized` is set, twice:
  with `rows` non-empty and starting before the ticket does, so only the
  oversized branch can produce a reason; and with `rows == []`, where the
  pool branch would also fire, asserting the oversized reason both times.
  Then renders `page._uncheckable_banner()` over a counts dict with
  `uncheckable` and `odd_board` non-zero and the other two reasons zero, and
  asserts the reason and the count appear and "nothing exists" does not.
  It asserts the exact wording §4.5 pins — `entry_reason()` equal to
  `"board A: more numbers than one line of this game holds"`, and the banner
  containing `"2 are on a ticket whose board holds more numbers than one line
  of its game"` — so the case and the page cannot be built to different
  strings. Breaks `odd_board_unnamed`, which drops the oversized branch from
  `entry_reason()` alone; `odd_board_not_in_banner`, which drops it from the
  banner alone, so each half is seen failing on its own; and
  `pool_before_board`, which checks the pool first.
  Case `early_reason_reads_as_a_date` pins the too-old reason's wording:
  its earliest draw is written as `page.long_date()` writes it, so the
  page shows a date and not a stored `YYYY-MM-DD`. Break `reason_iso_date`.
  Case `boardless_not_checkable` pins the no-board reason and its banner part;
  break `boardless_unnamed`. Case `unread_draw_not_skipped` pins the unread
  draw's.
  *Breaks when:* the oversized branch is missing, so an oversized ticket in a
  carried pool returns `None` and renders as not checkable with nothing after
  it — INV-15's half lost; or `entry_reason()` checks the pool before the
  board, so an oversized ticket in an uncarried pool is blamed on the pool
  while the banner counts it as `odd_board`; or the banner omits the reason,
  so the count of excluded entries no longer adds up on screen.

- **INV-70** — A win appears in section 1 (§4.5), with its claim deadline,
  only when it is unexpired, its `payment` is not paid, and the user has not
  accepted it (LOTTO-0104 INV-116); every win shown
  names its payment state in words. Missing payout data never reads as paid.
  Added 2026-10-15 (LOTTO-0011).
  *Test:* `tools/verify_page.py`, case `deadline_only_when_unpaid` — renders a
  hand-authored model through `render_pure()` holding four unexpired wins
  differing only in `payment` (paid, partly paid, unpaid, unknown) and one
  expired unpaid win. It asserts that section 1 holds the unpaid, partly paid
  and unknown wins, each with its label and its deadline, and the partly paid
  one with both figures; that it holds neither the paid nor the expired win;
  and that a model whose only win is paid renders the empty-state sentence.
  Break `deadline_on_paid_win`, which filters section 1 on expiry alone.
  *Breaks when:* section 1 filters on expiry alone, which is the "Claimable
  now" page this invariant replaces, or renders an unknown payment without a
  label, which reads as an unremarked deadline and hides that the payout data
  is missing.

- **INV-78** — Every page state, including the ones that show no ticket data,
  carries `page.DISCLAIMER` once, and the README carries the same words.
  Added 2026-10-30 (LOTTO-0082).
  *Test:* `tools/verify_page.py`, case `disclaimer_on_every_state` — renders
  the full model and the building, no-dump, no-build and first-build-failed
  states through `render_pure()` and counts the sentence in each, then looks
  for it in `README.md`. Break `disclaimer_with_data_only`, which strips it
  from every state but the full page.
  *Breaks when:* the sentence moves into the full page's `<footer>`, which the
  no-data states do not render, so a first-time user never sees it.

- **INV-85** — Each of the four ticket tables opens latest first: *Not yet paid*
  by draw date, the other three by purchase date. Each offers every other order
  twice, by clicking a heading and from a dropdown. A cell with no value sorts
  last in both directions, so "not checkable" never sorts among the zeroes.
  Sorting touches no URL and stores nothing (INV-21, INV-63). Added 2026-11-02
  (LOTTO-0087).
  *Test:* `tools/verify_page.py`, case `latest_first_and_sortable` — the opening
  order and both controls, from the rendered HTML. Breaks `oldest_first` and
  `no_sort_dropdown`. **What a click does runs in the browser and no case runs
  it**; it was checked by hand in Firefox on 2026-11-02.
  *Breaks when:* a table is rendered in model order, or a phone's cards hide the
  headings with no dropdown left to sort by.

- **INV-86** — The page is a centred column, 75% of the window's width and never
  narrower than `99rem` while the window has room, which is what the widest
  table needs. Ticket-table cells stay on one line, except the *Payment* and *Why
  not* text. A window of `99rem` or narrower shows each row as a card of labelled
  lines. Added 2026-11-02 (LOTTO-0087); the figure was `90rem` until 2026-12-23,
  too narrow for the Accept and Undo buttons (LOTTO-0007 (z)).
  *Test:* `tools/verify_page.py`, case `page_follows_window_width` — the rules
  in the rendered CSS. Breaks `capped_width` and `no_cards`. **It reads the CSS;
  whether a table fits needs a browser**, and was measured in headless Chrome on
  2026-12-23, with a full Lotto 5 Max win, from 1280 to 2200 px.
  *Breaks when:* the column is capped below what the widest table needs, or the
  narrow rule stops stacking the rows.

- **INV-93** — The page opens on an Overview that says when to buy. Its dates come
  from `expiry.py`, as the tray's warning does, and are judged each time the page
  is shown. *Buy soon* uses the tray's `WARN_AT`, and is not said of a ticket whose
  game has a later-ending ticket. A game whose newest ticket ended within
  `serve.RAN_OUT_DAYS` with none running says *buy now*. A ticket the calendar cannot
  place is counted and said, and so is a purchase message the parser refused
  (LOTTO-0001 INV-155). No calendar answer, or such a ticket with none running
  and none just ended, reads as *not known*, never as nothing to buy. The newest year's figures are `periods` verbatim, and no scored
  year shows no figure. The Overview shows no ticket reference. Added 2026-11-02
  (LOTTO-0090).
  *Test:* `tools/verify_page.py`, case `buy_again_on_overview`. Breaks
  `rebuy_judged_at_build`, `unknown_ticket_dropped`, `followed_still_says_buy`,
  `no_overview_answer`, `unplaced_reads_as_none` and `overview_money_zero`.
  *Breaks when:* the Overview is built from `draws_remaining`, or its verdict is
  stored at build time.

- **INV-94** — A win the bank paid shows its numbers and the numbers drawn in
  *Paid by the bank*, with no deadline. Added 2026-11-02 (LOTTO-0090).
  *Test:* `tools/verify_page.py`, case `paid_wins_shown`. Break `no_paid_section`.
  *Breaks when:* a paid win is filtered out of every section that shows numbers.

- **INV-95** — The reader sees a game's name. The `game/plus_flag` key stays only in
  attributes the filter reads, and an unknown pool shows its key rather than a guess.
  Added 2026-11-02 (LOTTO-0090).
  *Test:* `tools/verify_page.py`, case `games_by_their_names`. Break `pool_keys_shown`.
  *Breaks when:* a section renders the key, or a new pool has no name.

- **INV-104** — *Bank's record* lists every reconciled reference that is not
  `agree`, with both figures as reconciled; neither replaces the other
  (LOTTO-0029 INV-43). A missing payment, an app figure of `None` and an app
  figure of `0` each render differently. Agreements are a count. No payout data
  renders as "nothing compared", with no table and no count. Added 2026-11-11
  (LOTTO-0032).
  *Test:* `tools/verify_page.py`, case `bank_record_shown`. Breaks
  `bank_figure_adopted`, `agreements_listed`, `no_data_as_agreement` and
  `bank_none_as_zero`. The case calls `serve.bank_view()` on synthetic
  records; it does not run `build_model()`.
  *Breaks when:* the bank's figure is written over the app's, an agreement is
  listed, or no data reads as agreement.

- **INV-89** — The sections sit in tabs under a sticky bar, in §4.5's order, with
  *Spending* holding both spend sections. Every notice sits above the tabs, so no
  tab can hide one. A refresh reports in the bar. Tabs touch no URL. A tab is
  kept in `sessionStorage`, under `lotto-tab`, so a reload stays on it, and
  nothing else is stored; a stored id is used only if it names a tab. A fresh
  visit opens on the Overview. With no script every section stays on the page. A page with no
  tickets offers no tabs. Added 2026-11-02 (LOTTO-0087); the kept tab
  2026-11-18 (LOTTO-0104).
  *Test:* `tools/verify_page.py`, case `tabs_never_hide_a_warning` — the markup,
  and the script's one `sessionStorage` write and its tab-id check.
  Break `warning_in_a_tab`. **What a click does runs in the browser and no case
  runs it**; it was checked by hand in Firefox on 2026-11-02.
  *Breaks when:* a notice moves into a panel, or a refresh failure is written to
  `#settings-msg` inside a hidden tab.

- **INV-87** — Every page state names the tray's running icon as its tab icon, as
  a `data:` address in the page: a few hundred bytes are not worth a route.
  `serve.py` reads the file; `page.py` still reads no disk. Added 2026-11-02
  (LOTTO-0087).
  *Test:* `tools/verify_page.py`, case `app_icon_in_page` — fetches the page before
  and after a build and compares the address with the file. Break `no_icon`.
  *Breaks when:* the icon is passed only once a model exists.

- **INV-96** — The stylesheet carries the page's own typeface, Atkinson
  Hyperlegible Next, as a `data:` address: in a file of its own the text would
  draw once in the system's font and then change (INV-143 keeps both).
  `serve.py` reads the file; `page.py` still reads no disk. An unreadable file
  leaves the system's font and a working page. `fonts/OFL.txt` ships beside it.
  Added 2026-11-02 (LOTTO-0091).
  *Test:* `tools/verify_page.py`, case `typeface_in_page`. Break `no_font`.
  **The look itself is not tested**; it was checked by eye in Firefox on
  2026-11-02, on invented tickets: Dark, Light, High contrast and Sepia, and at
  three window widths, though not every pairing.
  *Breaks when:* the typeface moves to a remote address, or the font stack loses
  its system fallback.

- **INV-143** — The browser may keep the stylesheet between loads, and nothing
  else. The page links `/style.css?v=<hash of its content>` and carries no
  styles itself; only that address is answered as storable, so changed styles
  get a new address and a kept copy is never stale. `page.stylesheet()` takes no
  model, so it can hold nothing of a ticket. Added 2026-12-23 (LOTTO-0136).
  On the phone the port changes with each start of the app, so a kept copy
  serves the loads of one run.
  *Test:* `tools/verify_page.py`, case `style_is_kept`. Breaks
  `style_not_kept`, `style_never_stored`, `style_address_fixed` and `style_open_to_other_sites`
  (LOTTO-0014 §4.1's header on it).
  *Breaks when:* the page itself becomes storable, or the address stops following
  the content.

- **INV-97** — On a win, a number that matched is a filled ball and one that did not
  is a ring, in both the chosen and the drawn cell, by `check.py::match()`'s rule: a
  PowerBall meets only a PowerBall, and a Lotto bonus ball counts against every number
  on the board. With either set unknown nothing is marked, and a ball with no draw
  beside it is never marked. The Wins tab says what the two looks mean. `page.py` may
  not import `check.py`, so the rule is written twice and this case holds the two
  together. Added 2026-11-02 (LOTTO-0092).
  *Test:* `tools/verify_page.py`, case `matched_balls_marked`, against `check.match()`.
  Breaks `powerball_read_as_bonus`, `unknown_set_marked_miss` and `no_ball_key`.
  *Breaks when:* a new game or special is scored in `check.match()` and not here.

- **INV-98** — A period's row draws its two figures as bars, from those two figures
  alone, the larger filling the track. R0.00 draws an empty track, and a month nothing
  has checked draws no bar. The bars are hidden from a screen reader, because the cells
  say the same. Added 2026-11-02 (LOTTO-0092).
  *Test:* `tools/verify_page.py`, case `period_bars_say_the_figures`. Break
  `bars_ignore_zero`. **The look is not tested**; it was checked by eye in Chrome on
  2026-11-02, on invented tickets: Dark at four window widths, and Light and High
  contrast at one.
  *Breaks when:* a bar is drawn for a month with no bucket, or a zero gets a sliver.

- **INV-100** — A date in a table reads as `9 May 2026`, and a table sorted by date
  orders on the cell's `data-sort`, which holds the ISO date. Added 2026-11-02
  (LOTTO-0093). A reason in the *Why not* column is out of scope: `check.py` writes it
  and the terminal output shares it, so it can still hold an ISO date.
  *Test:* `tools/verify_page.py`, case `dates_read_as_words`. Breaks `iso_dates_shown`
  and `sort_reads_the_words`. **What a click does is not tested**; it was checked in
  Firefox on 2026-11-02, on the Every entry table in both directions. So was the look:
  Dark at three window widths, Light at one, with no table overflowing at the widest.
  *Breaks when:* the sort goes back to reading the cell's words, which do not order.

- **INV-101** — While any filter on *Every entry* is on, a note says how many
  entries it hides and how many of those are not checkable. Each row's
  `data-check` follows its Won cell's own test (`won_cents is None`), so the
  filter and the cell cannot disagree. Every filter opens on "all". Added
  2026-11-05 (LOTTO-0021).
  *Test:* `tools/verify_page.py`, case `filters_say_what_they_hide`. Breaks
  `uncheckable_marked_checked`, `no_filter_note` and `filter_hides_silently`.
  **The case reads the markup and the script's text; it does not run the
  script.** What a filter does when chosen was checked by hand in Firefox.
  *Breaks when:* a row's `data-check` is taken from anything but `won_cents`, or
  the note stops counting the hidden uncheckable entries.
- **INV-115** — Every section on every tab folds from its title, and every fold
  opens by default, so a first visit and a page with no script show everything.
  A folded section still shows a count, never a sum of money; *Money*, *Settings*
  and the two *Spend against winnings* sections list nothing to count, and show
  their title alone. What says to act
  never folds: the notices above the tabs, and the Overview's headline and
  ticket slips. The page stores which sections are folded in one browser key,
  holding fold ids and nothing else, and checks a stored id before using it.
  Added 2026-11-18 (LOTTO-0101).
  *Test:* `tools/verify_page.py`, case `sections_fold`. Its fixture holds an
  accepted win, so *Accepted by you* (`fold-accepted`) is among the folds it
  checks, and it counts `localStorage` writes only. Breaks
  `section_not_folded`, `fold_starts_closed`, `headline_in_a_fold` and
  `fold_count_missing`. **What a
  click does runs in the browser and no case runs it.**
  *Breaks when:* a new section is written without `_fold()`, or a notice moves
  into a fold.
- **INV-135** — A win's `expired` and `expires_in_days` are judged on the day
  the page is served, and again when `POST /accept` runs, never only when the
  model was built. A win is claimable through its `expires` date and expired
  from the day after, as `check.claim_deadline()` rules. Added 2026-12-04
  (LOTTO-0122).
  *Test:* `tools/verify_page.py`, case `deadline_judged_when_served`: a model
  built with six days left, served on the last claim day and on the day after.
  Break `deadline_frozen_at_build`.
  *Breaks when:* `serve.current_wins()` is dropped from `do_GET` or `_accept`.

- **INV-146** — The page says each answer to its Refresh button for what it is. 202
  and 409 both mean a build is running, so the page waits for it and reloads when
  it ends; 403 says the page is from an earlier session; no answer at all says the
  tracker is no longer running.
  *Test:* `tools/verify_page.py`, case `refresh_button_answers`, which reads the
  script; **nothing** runs it. Breaks `busy_refresh_not_followed`,
  `stale_page_declined` and `lost_server_declined`.
  *Breaks when:* an answer falls through to "Refresh was declined."

- **INV-145** — The page's switches show the settings as stored when the page is
  served, never as they were when the model was built.
  *Test:* `tools/verify_page.py`, case `settings_read_when_served`: both switches
  moved on and off through `POST /settings`, with no rebuild between. Break
  `settings_frozen_at_build`.
  *Breaks when:* `do_GET` renders the model's own `settings`.

- **INV-137** — The last good model survives a restart, and is never shown as
  new: the page names the date it was checked and says a newer check is
  running, or that the last one failed.
  *Test:* `tools/verify_page.py`, case `last_model_survives_restart` — one
  `State` builds and keeps a model; a second restores it, serves it dated while
  its opening build is held, still serves it when that build fails, and reports
  `found` as null when one succeeds. A build with no ticket removes the file,
  and a damaged file, or one the page cannot draw, reads as a first run. Breaks
  `model_not_kept`, `restored_reads_as_new` and `undrawable_model_kept`.
  *Breaks when:* `finish()` stops writing, or the notice loses its date.

- **INV-138** — Only a settled draw's prize table is remembered between builds:
  a draw under `results.SETTLED_DAYS` old, a caller that gives no date, and an
  empty or incomplete table are all asked for again, and so is a table kept
  under any name but `results.KEPT_NAME`'s.
  *Test:* `tools/verify_page.py`, case `only_settled_tables_kept` — counts
  requests through a stubbed transport on each side of the limit. Breaks
  `recent_table_kept`, `empty_table_kept` and `old_table_trusted`.
  *Breaks when:* the date test is dropped, so a table read before its prizes
  were final is priced from for ever.

- **INV-139** — A failed check says in plain words what stopped it, never
  Python's text for a network failure, and names Battery Saver when that is on
  and the site could not be reached. A damaged file of older results is named by
  its path, with the menu item that replaces it, and is never blamed on the site.
  *Test:* `tools/verify_page.py`, case `failure_said_in_words`. Breaks
  `raw_network_error`, `battery_saver_unnamed` and `archive_blamed_on_site`.
  *Breaks when:* the page prints `error["what"]` for every cause.

- **INV-140** — A hung `/status` request never ends the poll: each has a time
  limit and a timeout asks again, a newer `poll()` replaces an older one, and a
  page returning to the screen while waiting asks at once.
  *Test:* `tools/verify_page.py`, case `status_poll_survives_a_hang`, which reads
  the script; **nothing** runs it. Breaks `poll_without_timeout` and
  `wake_does_not_ask`.
  *Breaks when:* the timeout or the `visibilitychange` listener is dropped.

## 6. Failure modes

- **The operator's API is unreachable.** Four of seven build attempts on
  2026-08-02 failed with `SSL: UNEXPECTED_EOF_WHILE_READING` — this is the
  common failure, not an edge case. **The whole build fails; there is no
  archive-only mode, and this document does not promise one.** An earlier draft
  said the page would serve from `archive_results.json` alone, which nothing in
  scope can deliver: `check.py::paying_combinations()` *raises* when the live
  feed yields no recent draw — deliberately, so an empty division table cannot
  score a pool as losses — and `history.py::all_draws()` reaches the API for
  every pool regardless of what the archive holds. Building an archive-only
  degraded mode means changing how tickets are scored, which §9 puts out of
  scope, and LOTTO-0012 (bounded retry in `results.py`) is the item that reduces
  how often this happens.
  - **On refresh:** INV-18 — the previous model keeps serving and is flagged
    stale.
  - **On the *first* build, with no model kept on disk (INV-137), there is no
    previous model to keep.** The page
    renders a **"results unavailable"** state naming what went wrong and the pools it
    could not reach. It says explicitly that no ticket could be checked, and it
    does **not** render a ticket table, a zero total, or an empty wins list —
    all three read as "you have won nothing", which is this project's cardinal
    failure arriving through the network layer. It draws the **Refresh
    results** button its notice tells the reader to press.
- **The resolved port is already in use** (4322 unless a variable said
  otherwise). `serve.py` exits with the port in the message rather
  than tracebacking. `$PORT`, else `$LOTTO_PORT`, overrides it (§4.1's
  precedence); LOTTO-0013 §4.5 owns the latter and how the tray surfaces the
  failure. (4322 chosen as free on this
  machine and adjacent to the user's stats dashboard on 4321 — `ss -ltn`,
  2026-08-02.)
- **The server stops while a page is open and polling.** The tray's Stop, a
  Quit, a crash, or a logout all leave a tab whose `GET /status` now fails. The
  poll must treat a failed request as *stop polling and say the connection was
  lost*, not as "still building": a page that keeps showing the building notice
  is asserting that work is in progress on a server that no longer exists, which
  is a false statement about missing data — the cardinal rule arriving through
  the one part of this page that keeps running after the process behind it has
  gone. The notice is browser-side, so nothing mechanical checks it (§11).
- **`PORT` or `LOTTO_PORT` is set to something that is not a port**, on the
  standalone `python3 serve.py` path. This is the one launch path LOTTO-0013
  §4.5's fallback does **not** cover — that fallback lives in `Supervisor`, and
  nothing constructs one here — so `serve.py` resolves the port itself and a
  non-numeric or out-of-range value **exits non-zero before the bind, naming the
  variable and the value it rejected** (INV-24). Ending the process is the
  answer, not falling back: silently serving on 4322 puts the page somewhere
  nobody is looking, and the caller — a user one command ago, or a process
  manager that asked for a specific port — is told nothing. It is not a
  traceback either, which was what this path did until LOTTO-0024: an unhandled
  `ValueError` names the variable only by accident of the stack, and reads as a
  crash rather than as a rejected setting. Under the tray, where there is no
  terminal to read either one in, §4.5's fallback is what runs instead, for
  **both** variables — `Supervisor` reads the same two in the same order and
  falls back to 4322 rather than exiting, and says so — as a notification where
  there is an icon, and on stdout under a process manager, where the reader is
  its log (LOTTO-0013 §4.5, §4.7). So a bad value
  never reaches the child on that path at all: LOTTO-0013 §4.2 writes both
  variables into the child's environment as the port the supervisor resolved,
  overwriting whatever the session held before `resolve_port()` sees it. Two
  policies, one input, deliberately — LOTTO-0013 §4.5 owns why, and why the
  tray's fallback cannot mislead a manager.
- **`lotto_sms_raw.txt` is absent.** The page renders its empty state and says
  the dump is missing and how to produce it — never "0 tickets, R0.00", which
  reads as "you have never won". The notice names the data folder by its full
  path and only ways in that write the file: the tray's watcher with KDE
  Connect paired, or copying a dump in (LOTTO-0015 INV-110).
- **`lotto_sms_raw.txt` holds no ticket.** `build_model()` returns the
  `no_tickets` shape, and the page says the file holds no ticket purchase
  message and that this is not zero wins, with nothing beneath the notice.
- **`archive_results.json` is absent, the dump present.** The page renders in
  full, with a notice above the tabs that older results have not been fetched
  and that the tray's **Fetch older results** fetches them (LOTTO-0015 INV-111).
- **`LOTTO_NO_BUILD` is set** (§4.1 — it exists for LOTTO-0013's INV-20 case,
  LOTTO-0014's INV-13 child and INV-24's three, never for users). The page renders the empty
  state with an explicit *"no build was performed"* notice. It is not an
  exception to INV-18: nothing was ever built, so there is no previous model to
  lose.

**There are exactly four states in which the page shows no ticket data, and
each is correct only because it says why**: the dump is missing, it holds no
ticket, the first build failed, or `LOTTO_NO_BUILD` was set. That is one rule rather than three
exceptions — **an empty page is correct only when it carries a notice naming the
reason**, and the reason is never "you have no wins". A page rendering zero
tickets, a zero total or an empty wins list without that notice is the cardinal
failure, whatever produced it.
- **`~/.config/autostart/` does not exist.** §4.7 states the rule; a write
  failure returns 500 — bodiless, per LOTTO-0014 §4.1 — and leaves the switch
  showing its true state, not the requested one.
- **A prize expires while the page is open.** Expiry is judged against
  `clock.today()` (the SAST date, LOTTO-0066) each time the page is served and
  each time `POST /accept` runs (INV-135) — day granularity, which is what
  makes "anything expiring today" coherent. A page left open across midnight
  still shows the day it loaded until it is reloaded, and its Accept button is
  then refused with 409. The claimable line
  count and total move as a win crosses the 365-day boundary — observed when
  they changed between two runs a few hours apart. (No amount or date is given for it: a single
  win's amount and its draw date identify one real ticket, which CLAUDE.md's
  privacy rule forbids in a public repo, and `tools/verify_privacy.py` cannot
  catch it because it compares against the dump's text rather than against what
  the text implies.) The page therefore marks anything expiring today, and its
  footer says to reload a page open since an earlier day.
- **No payout SMS parses** — the bank's wording moved, or the dump holds none.
  `check.reconcile()` returns no records (LOTTO-0029 INV-47), every win reads
  *payment unknown*, and section 1 lists every unexpired win with its deadline.
  That is the safe direction: the page falls back to the deadlines it showed
  before LOTTO-0011, labelled, rather than reading as all paid (INV-70).
- **A payment arrives after the build.** Section 1 still lists the win until
  the next refresh, for the same build-time reason as expiry above.
- **A tab left open across a server restart holds a stale token** — its next
  toggle gets a 403 and renders as "this page is from an earlier session —
  reload it". LOTTO-0014 §6 owns that behaviour; it is listed here only because
  the toggle the user clicks is §4.7's.

## 7. Tests

`tools/verify_page.py` joins `tools/verify_privacy.py`, `tools/verify_sources.py`,
`tools/verify_coverage.py` and `tools/verify_pools.py`. Exit code is the signal,
as with the other four. **One script covers all three parts of the split**:
this document owns the cases below,
LOTTO-0014 §7 owns `host_allowlist`, `token_required`, `no_reflected_headers`
and `nothing_in_the_url`, and LOTTO-0013 §7 owns `serve_is_headless`,
`no_orphan_server`, `refresh_reports_the_build` and
`tray_headless_when_managed`. One script rather than three because the cases
share their fixtures, their temporary-directory setup and their stub builder.

| Case | Locks |
|---|---|
| `uncheckable_not_a_loss` | INV-15 |
| `spend_over_checkable` | INV-16, rendering half |
| `refresh_refetches` | INV-17 |
| `failed_refresh_keeps_model` | INV-18 |
| `first_failure_offers_refresh` | §6, a failed first build |
| `last_model_survives_restart` | INV-137 |
| `settings_read_when_served` | INV-145 |
| `refresh_button_answers` | INV-146 |
| `unstarted_refresh_fails` | §4.2, a build that cannot start |
| `only_settled_tables_kept` | INV-138 |
| `failure_said_in_words` | INV-139 |
| `status_poll_survives_a_hang` | INV-140 |
| `empty_dump_names_why` | §6, a dump with no ticket |
| `port_from_environment` | INV-24 |
| `deadline_only_when_unpaid` | INV-70 |
| `disclaimer_on_every_state` | INV-78 |
| `latest_first_and_sortable` | INV-85 |
| `page_follows_window_width` | INV-86 |
| `app_icon_in_page` | INV-87 |
| `typeface_in_page` | INV-96 |
| `style_is_kept` | INV-143 |
| `matched_balls_marked` | INV-97 |
| `period_bars_say_the_figures` | INV-98 |
| `dates_read_as_words` | INV-100 |
| `filters_say_what_they_hide` | INV-101 |
| `tabs_never_hide_a_warning` | INV-89 |
| `sections_fold` | INV-115 |
| `buy_again_on_overview` | INV-93 |
| `refused_purchase_on_overview` | LOTTO-0001 INV-155 |
| `paid_wins_shown` | INV-94 |
| `bank_record_shown` | INV-104 |
| `games_by_their_names` | INV-95 |
| `deadline_judged_when_served` | INV-135 |
| `page_values_escaped` | INV-96's typeface address; §4.5's escaping |
| `missing_dates_in_words` | §4.5, a win missing a date |
| `status_poll_stops_on_error` | §6, a refused `/status` |

**Added 2026-10-15.** INV-70's case joins `tools/verify_page.py`, with break
`deadline_on_paid_win`. INV-68's case, `odd_board_is_named`, lives in the new
CI-lane `tools/verify_boards.py` that LOTTO-0001 INV-67 also uses, because it
calls `serve.entry_reason()` — a builder-side function, which this file's
cases deliberately never reach (INV-15's *Test* clause says why). Its breaks
are `odd_board_unnamed`, `odd_board_not_in_banner` and `pool_before_board`. **One existing case moves with the rename:**
`numbers_chosen_and_drawn` finds section 1 by its `Claimable now` heading; it
must look for `Not yet paid`. Its fixture win carries no `payment`, so it
renders as *payment unknown* (§4.5). `tools/demo_page.py`'s fixture wins carry
none either, so without one each reads *payment unknown*.

Three constraints on the script, each following from something in the existing
suite, and all three binding on every case, LOTTO-0013's and LOTTO-0014's included:

- **It must not need the network.** The seam is the **builder**, not the model:
  `make_server(build_model_fn, token, port)` takes a callable. Handing it a
  finished model would leave `POST /refresh` with nothing to invoke, so INV-17
  (observe the memos at the moment of a rebuild) and INV-18 (make a rebuild raise) would
  have no rebuild to exercise — two cases untestable by
  construction. A stub builder gives each case what it needs: one that counts
  its calls, one that raises, one that returns a fixture.
  **`make_server()` binds but does not build (§4.2), so a case that needs a
  populated model builds one itself** — `refresh()` followed by `wait_idle()`,
  before the first assertion. Two cases need it and neither can be written
  without it: `failed_refresh_keeps_model`, whose subject is the *previous*
  model surviving a failure and which therefore has to have a previous model,
  and `nothing_in_the_url`, which needs a rendered page to find ticket data
  absent from. Read the seam the other way — as though constructing the server
  built the model — and both cases still run, still pass, and assert against
  the empty *no-build* page (§4.2) instead of the thing the invariant is about.
  **`uncheckable_not_a_loss` is NOT an exception**, though this paragraph said
  it was until 2026-09-28 (LOTTO-0007 (o)): it renders a hand-authored model
  through `render_pure()` and never runs the builder, so §4.5's `reason`
  derivation is not what it checks — see INV-15's *Test* clause for the gap
  that leaves. No case issues an outbound request, so a whole run costs well
  under a second against the 27 requests a real build makes. (`urllib` is not
  untouched — every case that drives a real socket speaks HTTP to it, and
  LOTTO-0013's `is_ready()` and `post()` use it too. The rule is that nothing
  leaves the loopback interface, not that the module is unimported.)

  **`render_pure()` installs a raising `all_draws` double before `render()` is
  called.** (This paragraph described a second, returning double for INV-15's
  build step; that case has no build step, so there is none.) The double
  lives in one place — the `render_pure()` helper every case that
  renders `page.py` **directly** goes through — which is what makes §11's
  "`page.py` performs no I/O" row true. Scope it honestly: cases that render by
  driving the real server over HTTP (`failed_refresh_keeps_model`,
  `nothing_in_the_url`) call `render()` inside the server process, where no
  double is installed, so the guarantee those cases give is about the *response*
  and not about `page.py`'s purity. The double must RAISE: a returning one
  would let a renderer that calls `all_draws()` pass unnoticed.
- **It must not touch real data.** Cases run with **both `$HOME` and
  `$XDG_CONFIG_HOME`** pointed at a
  temporary directory and tickets built from the `VAS00000000000` sentinel, not
  from `lotto_sms_raw.txt`. **Both variables, not just `$HOME`** — §4.7's paths
  honour `$XDG_CONFIG_HOME` first, and KDE and GNOME both export it, so
  redirecting `$HOME` alone leaves every case writing to the user's real
  `~/.config/autostart/`: a test that changes the system it measures, in the
  configuration this project is actually developed on.
- **It must not import the thing it tests where the thing is the judgement.**
  `tools/verify_coverage.py` and `tools/verify_pools.py` both carry this rule:
  INV-15 and INV-16 recompute what should be rendered rather than importing the
  renderer's own opinion of it.

**Each case is observed failing before the invariant is accepted, and the
breakage is a flag rather than a hand edit.** LOTTO-0009 §7's practice was to
red-test against pre-fix code; there is no pre-fix code here, because this is
greenfield. The equivalent is to break the rule deliberately — clear the model
before a rebuild, return the lifetime total from the comparison, render an
unscorable amount as a dash — confirm the named case fails, then restore.

**`tools/verify_page.py --break <name>` is that mechanism, and it is part of the
contract rather than a debugging aid.** Each break applies exactly one
deliberate defect and asserts the named case goes **red**; `--list` prints the
cases and the available breaks. A hand edit proves the same thing once, for the
person who made it; a named break proves it on every run, which is what "every
case was observed failing" has to mean on greenfield code where no case can be
red-tested against its own history. It has already earned this: one break turned
up a defect in a *case* rather than in the code — an em-dash for an unscorable
amount did not turn INV-15 red, because the assertion compared raw markup and
excluded the empty string from its own forbidden set. Adding a case means adding
its break in the same change; a case with no break is a case nobody has seen
fail. A case never seen failing is a case
that proves nothing, and on a greenfield spec that is the *only* way to know it
can fail at all.

## 8. Alternatives considered (and rejected)

- **A generated static HTML file.** Rejected by the user 2026-08-01. It cannot
  offer a Refresh button or a settings toggle without a server behind it, and a
  file on disk holding every ticket is a second copy of the data
  `tools/verify_privacy.py` exists to keep out of the repository.
- **Settings in the tray menu instead of the page.** Rejected 2026-08-02. It
  would have kept the HTTP surface read-only and removed the write token
  entirely (LOTTO-0014 §4.3, which now owns it — §4.4 here is a pointer stub);
  the user chose the panel knowing that.
- **A `<div role="switch">` toggle.** Rejected: rebuilding focus, keyboard and
  announcement on a div is how toggles become unreachable. Same visual on a real
  checkbox (§4.7).

(The alternatives about the *tray* — a systemd user unit, a detached child,
Electron — are LOTTO-0013 §8. Those about the *security boundary* — `Origin`
instead of `Host`, `SimpleHTTPRequestHandler`, a token in a query string — are
LOTTO-0014 §8.)

## 9. Out of scope

- The HTTP surface, the `Host` allowlist, the token and the response-header
  rules — LOTTO-0014.
- The tray, the supervisor, the spawn-and-reap lifecycle and the headless
  contract — LOTTO-0013.
- Marking a prize as claimed, which needs persistent state — deferred; ROADMAP
  LOTTO-0002 names `sqlite3` and a separate item for it.
- Picking up new SMSes without the phone plugged in — LOTTO-0003.
- Any change to how tickets are parsed, scored or priced. This item adds a face
  on `check.py`'s output and no new source of truth; a wrong number on the page
  is a bug in this spec's rendering or in LOTTO-0001/LOTTO-0009, never a third
  opinion.
- Serving to any host but the loopback interface, now or later.

## 10. Resource cost

- **Memory:** one model in memory, plus one being built during a refresh. The
  model is the 558 tickets, 1,233 entries and 86 wins already held by
  `check.py`; the process holds at most two models briefly at swap time, and
  no history of them. The HTML is rendered for each `GET /` and not held. No unbounded growth: the
  cap is the dump's size.
- **Network:** 27 requests per build (measured, §4.2), and a build happens at
  startup and on explicit refresh only — never per page view. `check.py` makes
  as many per run. A build asks for less once settled draws' prize tables are
  kept (§4.2, INV-138). §4.1's `GET /status` poll is
  loopback-only and runs at 2 s **only while a build is in flight**, so it costs
  the operator nothing and the machine one loopback request per two seconds of
  build; an idle page polls nothing. Not stated as a count, because the count is
  a function of the wall-clock §4.2 explicitly declines to assert.
- **Disk:** two files under `$XDG_CONFIG_HOME` (§4.7), both a few hundred bytes.
  In the data folder (`paths.DATA`, which is the repository in a source
  checkout): the last good model, kept prize tables and the accepted wins, all
  gitignored. `tools/verify_privacy.py` asserts that none is tracked.
- **Dependencies:** none. `serve.py` and `page.py` are standard library, which
  keeps the project's "Python 3.9+ stdlib" claim in README.md true for the
  headless path. PySide6 enters through LOTTO-0013's `tray.py` alone.

## 11. What checks this

| Rule | What catches a breach |
|------|----------------------|
| INV-15 uncheckable never a loss | `tools/verify_page.py::uncheckable_not_a_loss` |
| INV-16 spend over checkable only | `tools/verify_page.py::spend_over_checkable`, the rendering half only. The derivation in `serve.py::build_model()` is checked by **nothing** (LOTTO-0129) |
| INV-17 refresh re-fetches | `tools/verify_page.py::refresh_refetches` |
| INV-18 failed refresh keeps the model | `tools/verify_page.py::failed_refresh_keeps_model` — red-tested by `--break clear_model_on_failure` and `--break stale_says_nothing_checked` |
| INV-135 deadlines judged on the day served | `tools/verify_page.py::deadline_judged_when_served` — red-tested by `--break deadline_frozen_at_build` |
| INV-145 the switches show the stored settings | `tools/verify_page.py::settings_read_when_served` — red-tested by `--break settings_frozen_at_build` |
| INV-146 each answer to the Refresh button said for what it is | `tools/verify_page.py::refresh_button_answers` — red-tested by three breaks. It reads the script; **nothing** runs it in a browser |
| INV-137 the last good model survives a restart, dated | `tools/verify_page.py::last_model_survives_restart` — red-tested by three breaks |
| INV-138 only a settled draw's prize table is remembered | `tools/verify_page.py::only_settled_tables_kept` — red-tested by `--break recent_table_kept`, `--break empty_table_kept` and `--break old_table_trusted` |
| §4.2 a build whose thread cannot start is a failed refresh | `tools/verify_page.py::unstarted_refresh_fails` — red-tested by `--break failed_start_keeps_building` |
| INV-139 a failed check said in plain words | `tools/verify_page.py::failure_said_in_words` — red-tested by `--break raw_network_error`, `--break battery_saver_unnamed` and `--break archive_blamed_on_site`. Reading Android's own Battery Saver switch is checked by **nothing** but the phone |
| INV-140 a hung request never ends the poll | `tools/verify_page.py::status_poll_survives_a_hang` — red-tested by `--break poll_without_timeout` and `--break wake_does_not_ask`. It reads the script; **nothing** runs it in a browser |
| INV-96 only a woff2 `data:` address reaches the stylesheet; `draws_remaining` escaped | `tools/verify_page.py::page_values_escaped` — red-tested by `--break font_unchecked` |
| §4.5 a missing draw or claim date said in words, never `None` or `9999` | `tools/verify_page.py::missing_dates_in_words` — red-tested by `--break missing_date_as_none` |
| §6 the `/status` poll stops on any answer but 200 | `tools/verify_page.py::status_poll_stops_on_error` — red-tested by `--break poll_rearms_on_error` and `--break poll_refusal_rearms`. It reads the script; **nothing** runs it in a browser |
| §6 a failed first build draws the Refresh button its notice names | `tools/verify_page.py::first_failure_offers_refresh` — red-tested by `--break first_failure_no_button` |
| §6 a dump with no ticket shows only a notice naming why | `tools/verify_page.py::empty_dump_names_why`, which calls `build_model()` over an empty throwaway dump — red-tested by `--break no_tickets_notice_dropped` |
| INV-24 the port comes from `$PORT`, then `$LOTTO_PORT`, then 4322, and a bad non-empty value exits | `tools/verify_page.py::port_from_environment` — which also covers `supervise.py`'s matching precedence and its opposite policy on a bad value (LOTTO-0013 §4.5) |
| INV-24's `$LOTTO_PORT` and bare-4322 legs reaching the **bind** | **nothing** — both are asserted at `resolve_port()` level only; the three children cover the `$PORT` leg, the rejected leg and the supervised one. A `main()` that resolved correctly and then bound `DEFAULT_PORT` on the `$LOTTO_PORT` path alone would pass |
| INV-62 dark before any script; every theme complete and readable | `tools/verify_page.py::theme_is_dark_and_readable` — reads `page.THEMES` and one pure render; red-tested by `--break theme_default_light`, `--break ball_without_colour`, `--break theme_unreadable_palette`, `--break faint_text_on_panel`, `--break paid_stamp_faint`, `--break amount_on_tint`, `--break note_white_on_card` and `--break shine_over_digits`. Calculated, not measured on a drawn page |
| INV-63 the theme reaches no URL and writes one browser key | `tools/verify_page.py::theme_is_dark_and_readable` — the same case; it counts the theme key's `setItem(` and re-checks INV-21's forbidden calls against the pure render |
| INV-68 an oversized board named as the reason, on the entry and in the banner | `tools/verify_boards.py::odd_board_is_named` — red-tested by `--break odd_board_unnamed`, `--break odd_board_not_in_banner` and `--break pool_before_board`; the too-old wording by `tools/verify_boards.py::early_reason_reads_as_a_date`, red-tested by `--break reason_iso_date`; a ticket with no readable board by `tools/verify_boards.py::boardless_not_checkable`, and an unread draw by `tools/verify_boards.py::unread_draw_not_skipped` |
| INV-70 a deadline only on an unexpired win the bank has not paid, its payment state in words | `tools/verify_page.py::deadline_only_when_unpaid` — red-tested by `--break deadline_on_paid_win`. It renders a hand-authored model, so a wrong mapping is LOTTO-0001 INV-69's to catch, not this case's |
| INV-78 the disclaimer on every page state and in the README | `tools/verify_page.py::disclaimer_on_every_state` — red-tested by `--break disclaimer_with_data_only` |
| INV-85 every ticket table opens latest first, with two ways to sort | `tools/verify_page.py::latest_first_and_sortable` — red-tested by `--break oldest_first` and `--break no_sort_dropdown`. **Nothing** runs a click |
| INV-86 a centred column at 75% of the window, turning to cards when narrow | `tools/verify_page.py::page_follows_window_width` — red-tested by `--break capped_width` and `--break no_cards`. **Nothing** measures a table against a real window |
| INV-87 the tab icon on every page state, with no route for it | `tools/verify_page.py::app_icon_in_page` — red-tested by `--break no_icon` |
| INV-96 the page's own typeface, with a system fallback | `tools/verify_page.py::typeface_in_page` — red-tested by `--break no_font`. **Nothing** judges the look |
| INV-143 the stylesheet kept, the page never | `tools/verify_page.py::style_is_kept` — red-tested by `--break style_not_kept`, `--break style_never_stored`, `--break style_address_fixed` and `--break style_open_to_other_sites`. A browser using its copy was seen by hand in Chrome, 2026-12-23 |
| INV-97 a win's balls say what matched, by the engine's rule | `tools/verify_page.py::matched_balls_marked` — red-tested by three breaks |
| INV-98 a period's bars draw its figures, and a zero draws nothing | `tools/verify_page.py::period_bars_say_the_figures` — red-tested by `--break bars_ignore_zero`. **Nothing** judges the look |
| INV-100 a table's dates read as words and sort on their ISO form | `tools/verify_page.py::dates_read_as_words` — red-tested by `--break iso_dates_shown` and `--break sort_reads_the_words` |
| INV-93 the Overview says when to buy, from the tray's calendar, judged when shown | `tools/verify_page.py::buy_again_on_overview` — red-tested by six breaks. **Layout and the buttons run in the browser and no case runs them**; checked by hand in Firefox on 2026-11-02 |
| INV-94 a paid win shows its numbers and no deadline | `tools/verify_page.py::paid_wins_shown` — red-tested by `--break no_paid_section` |
| INV-104 the bank's record beside the app's figure | `tools/verify_page.py::bank_record_shown` — red-tested by four breaks |
| §4.1 the builder passing `reconcile()`'s records to `bank_view()` | **nothing** — no case runs `build_model()`; checked by hand over the real dump on 2026-11-11 |
| INV-95 game names, never pool keys | `tools/verify_page.py::games_by_their_names` — red-tested by `--break pool_keys_shown` |
| INV-89 tabs under a sticky bar, with every notice above them | `tools/verify_page.py::tabs_never_hide_a_warning` — red-tested by `--break warning_in_a_tab`. **Nothing** runs a click |
| INV-115 every section folds, nothing that says to act does, one fold key | `tools/verify_page.py::sections_fold` — red-tested by four breaks. **Nothing** runs a click or reads the stored key back |
| INV-48 the numbers chosen beside the numbers drawn, absence said in words | `tools/verify_page.py::numbers_chosen_and_drawn` — two disjoint fixture sets, so a renderer echoing the chosen numbers into both columns fails; red-tested by `--break no_drawn_numbers` and `--break blank_numbers_cell` |
| §4.1 the *resolved* port being what builds LOTTO-0014 §4.2's `Host` allowlist, not either variable read again | **nothing** — and the gap is structural rather than an omission: `port_from_environment`'s probes count **any** HTTP status as an answer, deliberately, because the question they ask is whether something bound. A server that bound the resolved port and allowlisted a different one answers 421 to everything and passes both. The breach is loud to a *user* — every request fails — and invisible to the suite |
| §4.1 `page.py` performing no I/O | `tools/verify_page.py` — a *raising* `all_draws` double that `render_pure()` installs before `render()` is called, for every case that renders `page.py` directly (§7 scopes it). Absent the raising double the row would be false: with no `archive_results.json`, `history.all_draws()` falls straight through to `api_draws()`, which **succeeds** on a connected machine, so a renderer calling it would pass |
| §4.1 `settings` in the model, so both switches render their real state | **nothing** — a switch rendered in the wrong state looks identical to one rendered right until the user toggles it; no case reads the panel's initial state |
| §6 the first-build failure rendering "results unavailable" rather than an empty page | **nothing** — reproducing it needs the operator's API to be down, which the suite cannot arrange and must not depend on |
| §4.7 autostart-off deleting the file rather than rewriting a key | **nothing** — LOTTO-0014's cases assert the file's *bytes* and its presence after a write, not its absence after a toggle-off; a server that rewrote the key to `false` would pass every one of them |
| §4.1 the model's key set | **nothing** — a builder and a renderer that agree on a wrong shape are consistent with each other, and every fixture is written to the same shape |
| §4.1 the page's `GET /status` poll — its cadence, its two exit conditions, and that it stops rather than spinning | **nothing** — it is browser-side JavaScript; `failed_refresh_keeps_model` asserts the rendered HTML and the `/status` JSON, neither of which exercises the poll that reads them |
| §4.2 the 27-request figure staying true | **nothing** — a dated measurement; a larger dump or an API paging change moves it without failing anything |
| §4.5 the page being *readable* — ordering, filters, marking near-expiry | **nothing** — no check can tell a clear layout from a cluttered one |
| INV-101 the filter note's counts once a filter is chosen | **nothing** — it is browser-side JavaScript; `filters_say_what_they_hide` reads the script's text and the markup it works from, not what it prints |
| §4.7 the written `.desktop` file actually autostarting on this desktop | **nothing mechanical** — it depends on the session's XDG implementation; verified by logging out once |
| §4.1 the builder taking `payment_status()`'s wins as the model's wins | **nothing** — no case runs `build_model()` (INV-15's *Test* clause); the mapping itself is LOTTO-0001 INV-69's |

The parent's table held twenty-two rows and six `nothing`. The three parts now
hold **57 rows and 32 `nothing` between them** — counted 2026-08-03, sixteen and
ten here, eighteen and six in LOTTO-0014 §11, twenty-three and sixteen in
LOTTO-0013 §11. (The 2026-08-02 figures this paragraph carried were 44 and 23,
and its per-document breakdown disagreed with the line above it by a row; these
are counted from the tables rather than tracked by hand.)

**That the totals grew is the point, not a regression.** The partition itself
was clean; the growth is rules the parent never tabulated at all — Qt and
desktop-session behaviours, the check order, the write lock, the settings state
— surfaced by three cold reads at a size a cold read can actually hold. A
`nothing` row is an honest gap recorded, not a gap created, and this process's
error budget is the number of them a reader can see.

## 12. Cross-doc impact

- `docs/specs/LOTTO-0013-tray-and-supervisor.md` — the other half of this split;
  it holds §4.8's subject, INV-19 and INV-20. Written 2026-08-02.
- `README.md` — a new section for the page: how to start it, the optional
  autostart switch, and the port. Shared with LOTTO-0013, which writes the tray
  half of the same section and adds PySide6 as a tray-only requirement to the
  "Needs Python 3.9+ and a Linux desktop" line.
- `CLAUDE.md` — **done 2026-08-02**: the Commands block carries `python3
  serve.py`, the verification list carries `tools/verify_page.py`, and the
  architecture diagram carries the second consumer of `check.py` (and, since the
  fold-back, the `serve.py → supervise.py` settings edge).
- `CHANGELOG.md` — an `Added` entry citing LOTTO-0002.
- `ROADMAP.md` — LOTTO-0002 flips to shipped; its "Spec:" line already points
  at this file.
- `docs/specs/LOTTO-0009-entered-pools.md` — **two edits to its §11, both in the
  same change**, or that table contradicts itself. The row
  *"§4.7 comparison drawn only over checkable entries | **nothing** — this spec
  sets the rule; LOTTO-0002 implements the display and owns its check"* gains
  `tools/verify_page.py` (INV-16) as its catcher; and the tally line beneath it,
  *"Twelve rows, four `nothing`."*, becomes *"Twelve rows, three `nothing`."* —
  that spec states its own `nothing` count, which is the figure its §0 checklist
  calls the honest error budget, so leaving it at four would misreport the one
  number the convention exists to track.
- `docs/specs/LOTTO-0001-lottery-ticket-tracker.md` — unaffected. This item adds
  no parsing, scoring or pricing behaviour, so none of INV-1 to INV-6 moves.

**Added by the LOTTO-0024 amendment (2026-08-03), which introduced INV-24:**

- `docs/specs/LOTTO-0013-tray-and-supervisor.md` — its §4.2 pins both port
  variables in the child and its §4.5 states the `$PORT` precedence that made
  that necessary; its new §4.7 and INV-25 own the managed run. That document's
  §12 holds the rest of this amendment's impact.
- `docs/specs/LOTTO-0014-http-surface-and-security.md` — two citations of the
  shared script's case count, **and one sentence of contract**: its §4.2 said the
  allowlist's port was "read once from `LOTTO_PORT`", which after the amendment
  names the losing variable. It now names the resolved value. The rule did not
  change — the allowlist has always come from whatever `serve.py` bound — but
  the sentence stating it had one variable's name in it.
- `CHANGELOG.md` — `Added` and `Fixed` entries citing LOTTO-0024.
- `ROADMAP.md` — LOTTO-0024's bullet.
- `CLAUDE.md` — **done 2026-08-03**: the port precedence, `LWSM_MANAGED`, the
  verifier's invariant range and break count, and PySide6 as a `verify_page.py`
  requirement.

**Added by the 2026-10-15 amendment (LOTTO-0007 (d), LOTTO-0011, LOTTO-0062),
which introduced INV-68 and INV-70:**

- `docs/specs/LOTTO-0001-lottery-ticket-tracker.md` — owns `Ticket.oversized`,
  the scorable gate and the `odd_board` count (INV-67), and
  `check.payment_status()` with its values (§4.4, INV-69). This document only
  renders them. Its `check.py` terminal line `STILL CLAIMABLE` becomes a
  `NOT YET PAID` list there, not here.
- `docs/specs/LOTTO-0009-entered-pools.md` — its §4.6 counts gain `odd_board`.
- `docs/specs/LOTTO-0062-sender-pinning.md` — owns the unknown-senders model
  key and notice that §4.1 and §4.5 point at.
- `README.md` — any "still claimable" wording follows section 1's rename.
- `tools/demo_page.py` and `docs/screenshots/page-top.png` — the demo fixture
  gains `payment` on its wins and the screenshot is re-shot, since it shows the
  retiring heading (LOTTO-0058).
- `.claude/rules/architecture.md` — `serve.entry_reason()` joins the `serve.py`
  note.
- `CHANGELOG.md` — `Changed` and `Fixed` entries citing LOTTO-0011 and
  LOTTO-0007.

**The split this section recommended was taken on 2026-08-02**, by the user —
and then taken a second time, because the first cut did not do enough.

| Part | Sections | Invariants |
|---|---|---|
| this document — the model, the build lifecycle, what the page shows | §4.1, §4.2, §4.5–§4.7 | INV-15 – INV-18 |
| LOTTO-0014 — the HTTP surface and the security boundary | its §4.1–§4.4 | INV-12 – INV-14, INV-21 |
| LOTTO-0013 — the tray, the supervisor, the headless contract | its §4.1–§4.5 | INV-19, INV-20 |

(That table records the split **as taken on 2026-08-02** and is not maintained
as an ownership index — three invariants have been added since, INV-23 and
INV-25 to LOTTO-0013 and INV-24 here. Each document's §5 is the authority on
what it holds.)

**Why twice.** The seam this section originally proposed was the one the
invariants fell along, and it moved only 66 of the parent's 1,161 lines — the
tray was never the weight. Measured after the first cut: §4 Design held 31,533
of the remaining 73,087 bytes (43%), §5 a further 11,673, and §13's historical
loop log 10,917 (15%). The second cut is along **subject** rather than
invariant count — web-security rules on one side, lottery-data honesty rules on
the other, which need different expertise to review — and the loop log was
archived to `LOTTO-0002-pre-split-review-log.md`. Together those took this
document well below the size at which the parent capped out.

Sections were **not renumbered**. §4.3 and §4.4 remain in place as pointers to
LOTTO-0014, because ROADMAP LOTTO-0011 and sibling specs cite §4.5 and §4.7 by
number, and renumbering would silently redirect every one of those citations.

All three parts run the gate from loop 1 on their own bytes.

## 13. Cold-eyes loop log

The three cold-eyes loops run against the undivided 1,161-line document are
archived at [`LOTTO-0002-pre-split-review-log.md`](LOTTO-0002-pre-split-review-log.md).
**They confer no review credit here** — they were run against bytes this
document no longer has. Review loops below number from 1 on these bytes.

| Loop | Date | Lanes | CRIT | HIGH | MED | LOW | Outcome |
|------|------|-------|------|------|-----|-----|---------|
| 0165-fix | 2026-12-23 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0165: INV-139 tells a damaged file of older results from a bad answer by the site; §4.2 says a build that cannot start has failed; §4.1 gives the live reason the script is inline. |
| 0164-fix | 2026-12-23 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0164: INV-146 added for the Refresh button's answers; INV-93 covers a ticket the calendar cannot place with none running; INV-115 names the folds that show no count. |
| 0163-fix | 2026-12-23 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0163: INV-62 also covers a win's amount on a tinted row, the ball's shine and any role text is written in, all calculated in `theme_is_dark_and_readable`. |
| 0162-fix | 2026-12-23 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0162: INV-145 added, so the switches are read at each load; §4.7 hands the autostart entry's program and its escaping to LOTTO-0015 §4.4. |
| 0007-z-fix | 2026-12-23 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0007 (z): INV-86's column floor and card width move from `90rem` to `99rem`, measured, because the Accept and Undo buttons were cut off; §4.5's empty *Not yet paid* names the banner only when one is drawn (case `empty_wins_name_a_real_banner`). |
| 0156-impl | 2026-12-22 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0156: the last good model and settled draws' prize tables are kept on disk (INV-137, INV-138), a failure is said in words (INV-139), and the poll survives a hung request (INV-140). INV-17 and INV-18 say how they meet the kept files. |
| 0136-impl | 2026-12-23 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0136: the styles and typeface move from the page to `/style.css`, which the browser may keep, as the user decided on 2026-12-05. INV-143 added; INV-87 and INV-96 no longer rest on the page needing no route. |
| 0147-fix | 2026-12-07 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0147, from review-code 2026-11-28: §4.7 names the phone's third setting, `wifi_refresh`; §10 says the HTML is rendered per request, not held. |
| 0133-fix | 2026-12-05 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0133, from review-code 2026-11-28: §4.2 names the memos LOTTO-0133 added, and `refresh()` clears every memo before the build and again after it. INV-17 covers all of them; breaks `feed_kept` and `memos_held_after` added. |
| 0129-fix | 2026-12-04 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0129, from review-tests 2026-11-28: INV-16's test clause and §11 say `spend_over_checkable` holds the rendering half only, and the derivation is checked by nothing; INV-24's third child is probed while it lives, after a stand-in child that bound the port and exited passed the old probe. |
| 0105-fix-c | 2026-11-21 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0105 (c): §4.1 gains `division_gaps`; when it is non-empty, a notice above the tabs names each pool and division and says its wins are not losses. LOTTO-0001 INV-121 owns the rule and names this page's case. |
| 0105-fix | 2026-11-21 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0105 (d): §4.5's too-old reason writes its earliest draw as the page writes dates. INV-68's *Test:* clause and §11 row name the new case `early_reason_reads_as_a_date`, seen red on the old code and under `--break reason_iso_date`. |
| 0104-impl | 2026-11-18 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0104: a win under *Not yet paid* can be accepted, which moves it to *Accepted by you* and out of the Overview's count. INV-70 excludes accepted wins; INV-89 keeps the open tab in `sessionStorage` across a reload; INV-115's case counts `localStorage` writes only and folds *Accepted by you*. §4.1's script jobs, §4.3's route list and §4.5's sections and empty state follow. INV-63's test clause now names the theme's key, which the page's other storage writes had made false. INV-87 and INV-96 no longer count LOTTO-0014's routes. |
| 0101-impl | 2026-11-18 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0100 and LOTTO-0101: the user approved a mock-up of the new look, every section now folds, and the page script gained an eighth job, remembering folds. INV-115 added. INV-63's case now checks the theme's own key, since the page writes a second one. |
| 0095-fix | 2026-11-06 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** LOTTO-0095: §4.7's `open_on_start` default moved from true to false at the user's request, because the autostarted tray opened a browser tab at every boot. `supervise.read_settings()` changed with it. No invariant moved. |
| amend-0092 | 2026-11-02 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** Origin: LOTTO-0092, the user's request to keep improving the look. Adds matched balls, period bars and theme previews; INV-97, INV-98. |
| amend-0091 | 2026-11-02 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** Origin: LOTTO-0091, the user's request to make the page look pretty. Adds the typeface; INV-96. |
| amend-0090 | 2026-11-02 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** Origin: LOTTO-0090, the user's request to improve the page's look and flow. Adds the Overview, the paid wins and game names; INV-93 to INV-95. |
| amend-0087-b | 2026-11-02 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** Origin: LOTTO-0087, the user's two further requests that day. INV-86 now holds a centred 75% column; INV-89 adds the tabs and sticky bar. |
| amend-0087 | 2026-11-02 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** Origin: LOTTO-0087, the user's request of 2026-11-02. Adds INV-85 to INV-87, and §4.5 item 1 now opens latest first rather than soonest deadline first. |
| amend-0082 | 2026-10-30 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** Origin: LOTTO-0082, the user's request for a disclaimer. Adds INV-78 and its case `disclaimer_on_every_state`. The spec is past two review loops, so no gate re-arms. |
| 10 | 2026-10-15 | 2, cold, via `neutral-lane` — genre pinned `spec`; every lane held every question; new run, armed by commit 99f6ea9 (the user's decisions) | — | — | — | — | **First loop of a new run: Q1 1 · Q2 0 · Q3 1 · Q4 1 (verified 3, fixed 0, surfaced 1, filed 2; dismissed 0). Converged: nothing this loop could act on remained in the subject, so no second read.** Surfaced to the user, inside the armed span [Q1]: §4.6's table rewritten today keeps "Winnings lifetime" as a separate labelled line, while `page.py::_spend_section()` has never rendered `won.lifetime_cents` — an implementer following §4.6 would add a row the shipped page lacks. Whether the page should show it is the user's call. Filed, outside the armed span (the blast-radius exit; both on INV-68, written by the earlier run's amendment): [Q3] the banner's `odd_board` wording is not pinned, so `tools/verify_boards.py::odd_board_is_named` and the banner may be built to different strings; [Q4] `odd_board_unnamed` breaks `entry_reason()` and the banner together, so the banner half of INV-68 is never seen red on its own. Open questions resolved clean: `serve.py` and `supervise.py` import no PySide6, so INV-68's case can run on the CI lane; the `unexpired_cents` key still in `tools/verify_page.py` and `tools/demo_page.py` fixtures is read by nothing and changes no render. Code windows were cut from HEAD copies because the working tree held unrelated in-progress edits. Second share: 1 of 3 verified inside the armed span. |
| 9 | 2026-10-15 | 2, cold, via `neutral-lane` — identical brief, packet rebuilt from disk; every lane held every question | — | — | — | — | **Second loop of the run: Q1 0 · Q2 1 · Q3 0 · Q4 0 (verified 1, fixed 0, surfaced 1; dismissed 0). Cap reached (2 for a spec); the run ships.** One lane returned no finding. The other found, and the first raised as an open question, that §4.6's table still shows "Winnings lifetime and still unexpired" as a labelled line, while §3 and §4.5 item 1 now forbid a summed claimable total; `won.unexpired_cents` includes paid wins, and `page.py::_spend_section()` does not render it today, so an implementer following §4.6 would add the line LOTTO-0011 retires. **Surfaced to the user, not fixed**: whether that figure stays in the model is their call. **A calm cap**: the one verified finding sits in text this run did not write (0 of 1). Second share: 5 of the run's 7 verified findings fall inside the amendment's span. Corrected by deletion, outside the tally: loop 8's fix pointed §11's INV-70 row at "the row below" for builder defects, which is INV-48's row — the clause is gone. Open questions resolved clean: `serve.py` and `supervise.py` import only the standard library and project modules, so `tools/verify_boards.py` can import `serve` on the CI lane; no case besides `numbers_chosen_and_drawn` reads section 1's heading. The final loop's one deletion is read by no lane. |
| 8 | 2026-10-15 | 2, cold, via `neutral-lane` — genre pinned `spec`; every lane held every question | — | — | — | — | **First loop of a new `review-contract` run, armed by the `amend-d-0011-0062` amendment; this gate tags by question, not severity: Q1 0 · Q2 1 · Q3 3 · Q4 2 (verified 6, fixed 6; dismissed 1).** **Both lanes found INV-68's test blind to the ordering its *Breaks when* names**: with `rows` non-empty and early, a pool-first `entry_reason()` still reaches the board branch, so the case could not see the order §4.5 and LOTTO-0009 §4.6 require; it now also calls with `rows == []`, and gains the break `pool_before_board`. **Both lanes found §11's "two doubles" row contradicting §7 and INV-15** — no case has a build phase; fixed as an exempt record of `render_pure()`'s one raising double. Q3: a win with no `payment` key had no defined rendering, so fixtures and `tools/demo_page.py` would pass or fail on the implementer's guess — it now reads *payment unknown*; the builder's "copies each reference's record" read as a second join beside `payment_status()`, which already returns the wins with the keys added — it now takes those wins and joins nothing; and `load_payouts()` was named with no path while its default is relative — now `load_payouts(DUMP)`. Q4: INV-68's banner fixture set only `odd_board`, and `_uncheckable_banner()` renders nothing unless `uncheckable` is non-zero. Dismissed: §3's "Every other win reads as paid" has no paid label on the page — §3 records the user's words and §4.5 states the build. Corrected by deletion, outside the tally: §7's stale case counts ("thirteen", "the five below"). Collateral handed on: LOTTO-0001 §7 names only `odd_board_unnamed` for `odd_board_is_named`. |
| amend-d-0011-0062 | 2026-10-15 | — | — | — | — | — | **Amendment row — no reviewer was dispatched, and this is not a review loop.** Origin: three roadmap items written in from their 2026-10-08 design notes. LOTTO-0011 renames section 1 to *Not yet paid*, shows a deadline only on an unexpired win the bank has not paid, and adds `payment`, `ref_paid_cents` and `ref_computed_cents` to `wins[]` (INV-70). LOTTO-0007 (d) adds the oversized-board reason through a pure `serve.entry_reason()`, an `odd_board` banner count and a banner sentence true of all three reasons (INV-68). LOTTO-0062 adds the `unknown_senders` key and its notice, pointing at that spec. Sections touched: title, layman line, §1, §2, §3, §4.1, §4.5, §5, §6, §7, §11, §12. The stale *Sixteen rows, ten `nothing`* tally under §11 was deleted rather than recounted (`spec-format.md` § 5.8). **A `review-contract` gate is owed before any of it is built.** |
| 7 | 2026-08-03 | 1 | 0 | 2 | 5 | 4 | **Third and final gate loop on the LOTTO-0024 amendment — converged at the 3-loop cap, not clean.** All 11 verified findings fixed; 0 unverified, 0 deferred. **No CRITICAL for the second loop running; HIGHs 4 → 3 → 2.** Origin split: roughly 8 draft defects against 3 fix collateral. **The first HIGH is a test description that, built literally, asserts nothing.** INV-24's second half says "a `Supervisor` started while the session exports a *different* `$PORT`" — but since loop 10 of the sibling spec a bare `Supervisor()` resolves `$PORT` itself, so the two ports would be the same one and the assertion is vacuous. The shipped case works only because it passes an explicit `port=`, which this document had never mentioned; it now does, with the reason. **The second predates the amendment by four loops and is the sharper kind of error:** §4.2 and §7 both told an implementer INV-17 "counts requests", while §5's own INV-17 explains at length that counting requests *cannot work* here — the builder seam means no request is ever issued and the count is zero on every refresh. Three passages, one invariant, and the two casual mentions send a reader at the test the careful one proves impossible. Both now name the memo-emptiness assertion the case actually makes (verified against `tools/verify_page.py::refresh_refetches`). **One finding was an example that cannot happen:** the justification for `repr()`-ing a rejected value used `PORT=' 5999 '`, which §4.1's own `int()` rule accepts — whitespace and all — so it resolves to 5999 and no message is ever produced. Replaced with `PORT='59 99'`, which is genuinely non-numeric. Also fixed: the *Test:* clause announced "two halves" and then opened a third, in an order the case does not run; the third child's **trap** — a valid `$LOTTO_PORT` on a known-free port, proved still free afterwards — went unstated, and it is what separates "exited" from "fell through to the next variable"; the supervisor part's `os.environ` save/restore was undocumented although it is the one exception to the explicit-dicts rule; the fallback was called "a notification" unqualified where a managed run prints to a log; and §11 gained a row for INV-24's `$LOTTO_PORT` and bare-4322 legs, which are asserted at resolution level and never at the bind. Doc grew 1,370 -> 1,389 lines (measured, `wc -l`). |
| 6 | 2026-08-03 | 1 | 0 | 3 | 3 | 5 | Second gate loop on the LOTTO-0024 amendment; one lane here, two on the sibling, where the composition defect turned out to be (that document's loop 10 holds it, and the resolution — the tray now shares this document's precedence — is recorded in §4.1 and §6 here). All 11 verified findings fixed; 0 unverified, 0 deferred. **The sharpest finding is a claim this document made about its own test.** §4.8 said the rule that the *resolved* port builds the `Host` allowlist is "asserted by INV-24" — it is not, and cannot be by that case: `port_from_environment`'s probes count **any** HTTP status as an answer, deliberately, because what they ask is whether something bound. A server that bound the resolved port and allowlisted a different one answers 421 to everything and passes. §11 has the honest row now; the claim is gone. Loop 1 had fixed the *rule* (the table cell attributing the allowlist to `LOTTO_PORT`) and then overclaimed its coverage in the same pass — the fix and its own overstatement, one loop apart. **The second: two constraints the case enforces lived only in its *Test:* clause.** The rejection message must name the variable and value **joined**, and must go to **stderr** — the case reads the child's stderr pipe — while §4.1 and §6 required neither. An implementation built from the normative rules alone, printing `rejected PORT: 'abc'` to stdout, satisfies every stated rule and fails a green suite, which is the most expensive shape of spec gap there is. Both are now in §4.1's rule, with `raise SystemExit("…")` named as the one construct delivering the stream and the status together. **A third was a rule contradicting itself two bullets down:** "Three rules, all of them applying to both variables" above a third rule that short-circuits, so a bad `$LOTTO_PORT` behind a valid `$PORT` is deliberately never read. The enumerated test dicts had no case for that combination either, so an implementation validating both eagerly passed everything; the dict was added in the same pass. Also fixed: `LOTTO_NO_BUILD`'s "exists for these two cases only" enumeration, stale in two places 700 lines apart now INV-24 spawns three children under it; `DEFAULT_PORT`'s duplication across `serve.py` and `supervise.py` went undocumented beside a paragraph warning against exactly that shape — now stated as a deliberate exception, with the reason it is not one fact; §6's "Port 4322 is in use" heading naming a port the resolution may not have chosen; and the environment paragraph's own count of what it owns. Doc grew 1,327 -> 1,370 lines (measured, `wc -l`). |
| 5 | 2026-08-03 | 2 | 1 | 4 | 5 | 3 | Gate for the LOTTO-0024 amendment (§4.1's `PORT` row and resolution paragraph, INV-24, §6's rewritten failure mode), run **after** implementation at the user's request; the amendment records what was built. All 13 verified findings fixed; 0 unverified, 0 deferred. **Both lanes led on the same CRITICAL, and it was one table cell.** §4.1's environment table left "also builds §4.4's `Host` allowlist" attached to the `LOTTO_PORT` **row** while the paragraph below it correctly gave that duty to the *resolved* value — so an implementer building from the table binds `$PORT` and allowlists `$LOTTO_PORT`, which is a 421 on every request, the exact failure the amendment's pinning exists to prevent. The table is what gets copied. **The most useful HIGH is one no reviewer could have raised before this pass: the accepted range appears nowhere in this document.** §4.1, INV-24 and §6 all said "cannot be a port" without defining it, and the bounds live in LOTTO-0013 §4.5 with nothing here pointing there — from INV-24's rejected list an implementer can derive the upper bound and not the lower one. **A second HIGH was the invariant contradicting its own test case:** INV-24 said "a value that is set and cannot be a port ends the process", and an *empty* value is set and cannot be a port, while `resolve_port()` deliberately falls through and `port_from_environment` asserts exactly that. Now "non-empty", with the carve-out named. **Two findings were the test being weaker than it reads.** Its message assertion was a bare substring test, so `PORT=0` was satisfied by the `0` in `1024-65535` and asserted nothing for the value most likely to be mishandled — now the joined `<NAME>=<value>` form. And its end-to-end half spawned only children carrying *valid* values, so "exits non-zero before the bind" had no process-level assertion at all: an implementation whose `main()` caught the `SystemExit` and bound 4322 anyway passed every assertion while doing exactly what `--break port_silent_fallback` does. A third child now runs a bad `$PORT` beside a *valid* `$LOTTO_PORT` and asserts the exit status, the message and that the fallback port was never bound. Both are code fixes, applied in the same pass. Also fixed: §6's older "Port 4322 is in use" bullet still named `LOTTO_PORT` as the override two sections after `$PORT` became the winner; §6's new bullet promised §4.5's fallback for both variables when `Supervisor` reads only one, and a bad `$PORT` is overwritten in the child rather than fallen back from; §4.8 said the port rule was "stated there rather than here" while citing this document's own §4.1; the `PORT` row's *Written by* omitted `supervise.py`, which pins it; the import-edge paragraph omitted the port bounds; `int()`'s leniency and the short-circuit between the two variables were left to be invented; and both port rows now read "unset", 4322 being the resolution's default rather than either variable's. Doc grew 1,282 -> 1,327 lines (measured, `wc -l`). |
| 4 | 2026-08-02 | 2 | 0 | 4 | 6 | 9 | Second re-gate loop. All 19 verified findings fixed; **2 dismissed on evidence**, 0 deferred. **No CRITICAL, down from one.** Origin split: roughly 5 fix collateral against 14 draft defects — the healthy direction, and the reason this loop was worth running. Dismissed: two "`§13` does not exist" findings, an artefact of the orchestrator's scrubbed review copy dropping the section number from the heading it withholds; the document numbers it §13 and always has. **The most valuable finding is one no reviewer of this document had made in four loops: §4.6's worked snippet — the only executable statement of the compared figure — filtered on `scorable()` and omitted `t.resolved`,** the clause INV-16 exists to protect and which `serve.py` applies. It reproduces R10,603.50 either way *today*, because `unresolved tickets 0`, so nothing about the number could reveal it; the day one price fails to resolve, the snippet an implementer copied keeps agreeing with itself and stops agreeing with the code. Re-run with the clause: identical figures, now for the right reason. **Its neighbour was the same shape:** the summary table labelled the *lifetime* win total as "the comparison" while §4.6's prose two paragraphs down says `won.lifetime_cents` is explicitly not that figure — split into two rows. **One HIGH was loop 3's collateral:** "`State` owns the five above" followed loop 3's addition of `no_build`, which `State` does not own — `serve.py` derives it at render time from the absence of the other three, and an implementer adding a `no_build` attribute to `State` collapses the three empty states at the seam this section calls the one every fixture is built to. Also fixed: the `uncheckable` sub-dict was the one part of the model shape left as an ellipsis, while §4.5's banner needs four of its keys and §11 records the key set as checked by nothing — now enumerated; `reason` was said to be `None` exactly for scorable entries without stating why that biconditional holds (`history.py::scorable()` rejects on exactly the two grounds §4.5 derives `reason` from, so a third ground added there silently renders "not checkable" with nothing after it — half of INV-15); §6 had no failure mode for the server stopping while a page polls `/status`, which leaves a tab asserting a build is in progress on a process that no longer exists; §7 described red-testing as a hand edit when the shipped mechanism is `--break <name>`, undocumented in any spec despite CLAUDE.md carrying it, and §11 gained the row for the browser-side poll that nothing checks — thirteen rows and eight `nothing`. Smaller: a 100× unit warning cited §4.6, whose warning is a different ~2.25× one; "two scorable tickets" where the snippet counts tickets with draws still to come; `datetime.now()` where the builder uses `date.today()`; and §12's CLAUDE.md row left in the future tense after the edit had landed. Doc grew 1,148 -> 1,201 lines. |
| 3 | 2026-08-02 | 2 | 1 | 4 | 4 | 6 | Re-gate of the `2-impl` amendment, and the third cold read the `3-skipped` row below deferred rather than declined. All 15 verified findings fixed; 0 unverified, 0 deferred. **Both lanes led on the same CRITICAL and it was this session's own collateral:** §4.1 said "nothing in this document's two files imports anything in that one's three", which the settings-reader move made false — `serve.py` imports `supervise.py`, deliberately, and LOTTO-0013 §4.1 requires it. Left standing, the sentence tells an implementer to re-implement the reader inside `serve.py`: the duplicate that shipped in `b3d6be1` and was deleted the same day. Now stated as a one-way edge *toward* LOTTO-0013's files, with the reason pointed at rather than copied. **A second finding was also mine:** the `2-impl` paragraph called a constructed-but-unrun server "building" and said `LOTTO_NO_BUILD` leaves it there. It does not — `model is None` with no error and no build in flight sets `no_build`, and §6 requires a *no build was performed* notice; a page told it is building polls `/status` forever for a build nobody started. Two states one word apart, on the rule this project calls cardinal. **The remaining HIGHs are draft defects the two prior loops walked past, all on the model seam §4.1 calls "the seam every §7 fixture is built to".** Three keys reach `page.py` that the shape block never listed — `building`, `no_build`, and `build_model()`'s entirely separate `{"no_dump": True, "settings": …}` return — and two of the three are the carriers of §6's "an empty page is correct only when it names why". Lifetime spend was defined twice in one section, as `Σ Ticket.cost` in a bullet and as the entry sum in the table two paragraphs above; the builder computes the entry sum, they diverge on any ticket whose price does not resolve, and this is a money figure on a page. And `State.fail(exc, pools)` had no producer for `pools` while §6 promised a failure "naming the pools it could not reach" — resolved by stating what the code honestly does: `pools` is optional, today's caller cannot attribute the failure, and `page.py` renders the empty case as "all pools" rather than as a blank. Also fixed: `tier_increment(game, era, plus_flag)` named at three sites including INV-16's test clause, where the function is `tier_increments(game, era)` returning a dict; §4.7 citing `pathlib` spellings against `os`-based code; no failure mode for a malformed `LOTTO_PORT` on the standalone path, which is the one launch path LOTTO-0013 §4.5's fallback does not cover; §7 and §11 claiming the raising `all_draws` double is installed "in every case" when it lives in `render_pure()` and the two socket-driven cases never see it; the environment table crediting `serve.py` as `LOTTO_PORT`'s only reader; `refresh(state, build_model)` where the parameter is `build_model_fn`; INV-18's clause omitting the "and says so" assertion its case actually makes; and unscorable / uncheckable / not-checkable used for one state at three altitudes, now glossed rather than merged — collapsing them would lose the entry-versus-ticket distinction INV-11 rests on. §11 unchanged at twelve rows and seven `nothing`. Doc grew 1,063 -> 1,148 lines. |
| 2-impl | 2026-08-02 | — | — | — | — | — | **Implementation row — no reviewer was dispatched, and this is not a review loop.** Origin is building the thing (commit `b3d6be1`), which is the reader the `3-skipped` row below said it was deferring to; this is that mechanism firing rather than a fourth opinion. **Nothing in this document said which function builds the model.** §4.2 required the bind to precede the first build and left the division of labour implicit, so an implementer could read `make_server()` as producing a ready server. It does not: it creates the `State`, binds and returns `(server, state)`, and the opening `refresh()` is `main()`'s. **Two of `tools/verify_page.py`'s cases were written to the other reading and had to run an explicit first refresh** — `failed_refresh_keeps_model`, which needs a previous model for the failure to preserve, and `nothing_in_the_url`, which needs a rendered page to find ticket data absent from. **The reason this is a contract amendment and not a note is that the wrong reading is silent**: both cases still run and still pass, asserting against the empty *building* state instead of against the thing their invariants are about — a case passing for a reason unconnected to what it locks, which is the `3-skipped` row's predicted "a fixture weaker than the one that ships", arriving exactly where it predicted. §4.2 now states the division and both of its consequences, including that `LOTTO_NO_BUILD` leaves a server in that same legitimate no-model state. **§7 carries the case-facing half inside its existing builder-seam constraint rather than as a fourth one**, deliberately: LOTTO-0014 §7 cites "the three constraints that bind all ten cases" by count, and a fourth bullet here would falsify a sibling document's sentence to say something the first bullet already owns. No invariant moved, no case was renumbered, and no shipped behaviour changed — the cases already do the right thing, and the document now says why they must. A sibling amendment landed the same day in `docs/specs/LOTTO-0013-tray-and-supervisor.md` §4.1 (the settings reader), with one real code defect fixed alongside it; that document's `3-impl` row holds the account. |
| 1-post-split | 2026-08-02 | 2 | 3 | 6 | 10 | 14 | All 33 verified findings fixed; 0 unverified, 0 deferred. First loop on the post-split bytes, and every finding was a draft defect — the split removed the collateral churn but not the document's own gaps. **Both lanes led on the same CRITICAL: §6 promised a degraded startup that nothing in scope can build.** It said the page would serve "from `archive_results.json` alone with a visible notice that live results are missing", but `check.py::paying_combinations()` *raises* when the live feed yields no recent draw — deliberately, so an empty division table cannot score a pool as losses — and `history.py::all_draws()` reaches the API for every pool regardless of what the archive holds. So the whole build fails, and §9 puts changes to scoring out of scope: the implementer would have had to either ship nothing or edit `check.py`. Replaced with the achievable behaviour, plus the case nobody had defined — **a failed FIRST build has no previous model to keep**, so INV-18's "never serves an empty or zeroed page" had no answer for the commonest failure this project sees (four of seven attempts). It now renders a named "results unavailable" state, explicitly not a zero total. **Two further CRITICALs, one per lane.** The settings panel — the feature §1 names in its first paragraph — had no state in the model at all: `page.py` is pure, there is no `GET /settings` route, so both switches would render in an arbitrary state on every load; the model gains a `settings` key. And **INV-15's fixture could not see the bug its own *Breaks when* names.** It held only a *partly* uncheckable ticket, so a renderer iterating tickets that produced at least one scorable entry, then appending their other pools, passes — while silently dropping every *wholly* uncheckable ticket. That is 426 tickets against 11, on the rule this project calls cardinal. The fixture now holds both shapes, and asserts the checkable half renders too, which the second clause of the invariant previously had no assertion for at all. **Three findings came from reading the real source rather than the document:** "Every money value in the model is an integer of cents" was false, because the win dict is spread verbatim and `check.py::amount()` returns **rands** — a 100× error waiting on a money page, now fixed by having the builder drop the key; `draws_covered` was a bare `int` while `history.py::covered()` returns `[]` for an unscorable entry, so every uncheckable row would have read "0 draws checked" — the cardinal failure moved one column left; and the winnings side of §4.6's comparison had no resolved-scoped figure, so an unresolved ticket's wins counted while its cost did not. Also fixed: turning autostart *off* was never stated as deleting the file, while the template ships `X-GNOME-Autostart-enabled=true` and actively invites rewriting the key instead — which breaks the "presence *is* the state" rule the setting is built on; a failed refresh left an open page with no way to learn it failed, since the poll watched `built` and `built` does not change on failure; §11 credited one `all_draws` double with two incompatible jobs; and the "Live tickets" heading asserted draws-still-to-come of 974 entries that by definition have none. §11 grew to twelve rows and six `nothing`. Doc grew 875 -> 980 lines. |
| 3-skipped | 2026-08-02 | — | — | — | — | — | **No reviewer was dispatched, and this is not a review loop.** The gate stopped at two post-split loops rather than the three-loop cap, on the user's decision, so the session's remaining capacity went to implementation. **What this does and does not mean:** loop 2's 36 verified findings were all fixed, so no verified finding is outstanding and nothing is deferred — what was skipped is one further cold read, not a known defect. The two loops that did run found 69 verified findings between them and the trend was falling. The document is accepted on that basis. **Implementation is the next reader**, and it catches a class no reviewer can: a signature that cannot hold its own state, a cost claim that contradicts the algorithm elsewhere in the same document, a fixture weaker than the one that ships. Anything it proves false comes back here as an amendment plus its own loop row, per the fold-back rule — that is the mechanism this stop is relying on, and it is why stopping at two is a deferral of the third read rather than a decision to do without one. |
| 2-post-split | 2026-08-02 | 2 | 6 | 8 | 9 | 13 | All 36 verified findings fixed; 0 unverified, 0 deferred. Origin split: roughly 8 fix collateral against 6 draft defects. **Both lanes led on the same CRITICAL, and loop 1 created it**: loop 1's prose established that `draws_covered` must be `None` for an unscorable entry — the cardinal rule moved one column left — and left the model literal 24 lines above it typed as a bare `int`. The literal is the artefact an implementer copies, so the document forbade a failure in prose and encoded it in the shape block. **The other CRITICALs were the same shape.** Loop 1 added an `error` key for §6's new results-unavailable state and gave it no writer: `State.fail()` takes no arguments and `get()` returns no error, so the state §6 now promises was unbuildable. `fail(exc, pools)` now carries both. And a draft defect neither earlier pass had seen — **`model["stale"]` could never become true**, because `fail()` leaves the model *untouched* by design, which is the very thing INV-18 rests on: the object that would have to be edited is the one the failure path must not edit. The model is now explicitly two halves — the data `build_model()` returns, and the `built`/`stale`/`error` triple `State` owns and `serve.py` overlays at render time — which keeps `page.py` pure while letting a failure be visible. **One HIGH was a genuine tautology, present since the parent:** INV-17 says the memos are cleared *before* rebuilding, and its case asserted they were empty *afterwards* — which a build-first-clear-second implementation satisfies perfectly while doing exactly what the invariant forbids, pricing new draws from the previous run's division tables. The stub builder now records emptiness at the moment it is called, because it is the only code that runs in between. Also fixed: three different empty-page states each carrying a mutually exclusive "this is the only one" claim, replaced by the single rule that an empty page is correct only when it names its reason; loop 1's own addition of the builder as an `open_on_start` reader left §4.7 still saying "its only reader is `tray.py`", so a corrupt settings file had no defined behaviour on a path that runs on every build; INV-16's recomputation was to use `serve.py`'s own `tier_increment()`, which is the code under test and violates §7's third constraint; a §11 row credited a LOTTO-0014 case with asserting the autostart file's *absence* after a toggle-off, which that case does not do — now an honest `nothing`; and §4.7's 500-with-a-reason contradicted LOTTO-0014's header table, which gives a 500 no body. §11 stands at twelve rows and seven `nothing`. Doc grew 980 -> 1,035 lines. |
| 0-split | 2026-08-02 | — | — | — | — | — | **Provenance row — no reviewer was dispatched, and this is not a review loop.** The split §12 recommended was taken by the user on the seam it proposed: §4.8, INV-19 and INV-20 moved to `docs/specs/LOTTO-0013-tray-and-supervisor.md`, and this document kept §4.1–§4.7 with INV-12–18 and INV-21. Invariant numbers did not move — CHANGELOG.md and sibling specs cite them unqualified. What was rewritten rather than merely cut: §4.4's token paragraph now states only `serve.py`'s side of the channel (the `Popen`, and the argv-versus-environment reasoning, are LOTTO-0013 §4.2), §4.8 became a pointer carrying the two rules that bind this document's files, §7 records that one script serves every part, and §11 lost two named-catcher rows. **A second cut followed the same day**, once the first was measured as removing only 66 of 1,161 lines: §4.3 and §4.4 became pointers to `docs/specs/LOTTO-0014-http-surface-and-security.md`, which took INV-12, INV-13, INV-14 and INV-21 with them, and §13's three historical loop rows were archived to `LOTTO-0002-pre-split-review-log.md`. Sections were deliberately not renumbered — external citations name §4.5 and §4.7 by number. One defect was found while copying rather than by review: the parent's INV-13 clause said "four POSTs" and listed five; the successor states five. §11 now reads nine rows and four `nothing`, and the three parts' tables partition the parent's twenty-two and six without overlap. The three loops below produced 83 verified findings and **converged by cap rather than clean**, with collateral outnumbering draft defects in two of them — which is what made the split the next action instead of a fourth loop. |
