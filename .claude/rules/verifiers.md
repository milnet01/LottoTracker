---
paths:
  - "tools/**"
  - "local-CI.sh"
  - ".githooks/**"
  - ".github/**"
---

# Verifiers — what each one checks, and which lane runs it

Moved out of `CLAUDE.md` § Commands so it loads only when the verifiers
are being touched. `CLAUDE.md` keeps the rules about running them.

Verification — there is no test runner; these scripts *are* the test
suite, and each maps to a numbered invariant in the specs. Run from the
repository root, after `backfill.py`, with `lotto_sms_raw.txt` present. The CI
lane is the verifiers that still run honestly on a fresh clone; the rest FAIL
there on missing input, and that failure is what puts a verifier on the local
lane. `verify_page.py` needs neither input, `verify_hooks.py` builds a
throwaway repository instead, `verify_senders.py` a throwaway dump, and
`verify_boards.py` synthetic tickets over a seeded draw record; `verify_watch.py` needs no phone
and no `dbus-python` either, and reads the dump only if it is there;
`verify_privacy.py` drops to its weaker pattern-only mode. So
`verify_sources.py` is on the local lane despite needing no dump — it reads the
archive:

```bash
python3 tools/verify_sources.py   # INV-3: the two results sources agree on overlap.
                                  # LOTTO-0112: an archive year or feed page that
                                  # would leave a hole is refused, and so is a year
                                  # with one past draw it cannot read (LOTTO-0172)
python3 tools/verify_coverage.py  # INV-6: each entry scored over exactly its draws
python3 tools/verify_privacy.py   # INV-4: no real SMS content is tracked by git
python3 tools/verify_pools.py     # INV-7/11/22/26/31/121: prices resolve; partly-checkable
                                  # tickets are never written off whole
python3 tools/verify_page.py      # the page, its security boundary, the tray's
                                  # spawn-and-reap lifecycle, what it reports after a
                                  # refresh, the port it binds, the managed (no-icon)
                                  # run, the colour themes, and the results transport
                                  # underneath them. Its own CASES table names the
                                  # invariant each case covers — read it there, not
                                  # from a list here, which went stale twice
python3 tools/verify_periods.py   # INV-57..INV-60, INV-71: cost against winnings
                                  # per period. Money belongs to the period of the
                                  # DRAW, never of the purchase; both sides are
                                  # drawn over the scorable entries of RESOLVED
                                  # tickets; a period nothing scored gets no
                                  # bucket at all; the current year and month
                                  # read "so far". --break/--list like
                                  # verify_page
python3 tools/verify_payouts.py   # INV-40..INV-47: the bank's own payout SMSes,
                                  # reconciled per VAS reference against every
                                  # computed win; --break/--list like verify_page
python3 tools/verify_expiry.py    # INV-49..INV-56, INV-61, INV-64: the re-buy
                                  # warning - the draw calendar against real
                                  # history in BOTH directions, that an EXPIRED
                                  # ticket is never warned about, that a notice
                                  # is said once and names nothing but game,
                                  # date and count, and that dates are SAST
                                  # whatever $TZ says. INV-81..INV-83: it finds the
                                  # dump from any folder, and says when no SMS
                                  # has arrived for 14 days. INV-126: no phone
                                  # notice names a desktop thing. LOTTO-0119: two
                                  # trays warn once, and a game in one table only
                                  # reads as unknown. LOTTO-0127: a message
                                  # claiming too many draws is not a ticket.
                                  # INV-155: nor is one starting far in the
                                  # future, and the tray says so;
                                  # --break/--list like verify_page
python3 tools/verify_watch.py     # INV-32..INV-39: the cable-free SMS path writes
                                  # what adb would, never twice, and its child is
                                  # spawned, observed and reaped; two watchers
                                  # appending at once collide never; and a KDE
                                  # Connect restart is read as one. INV-129: the
                                  # Android app imports through the same writer;
                                  # its red test is LOTTO_BREAK=import_own_writer.
                                  # LOTTO-0107/0108: the adb import never empties
                                  # the dump, and a CR in a message forges nothing.
                                  # INV-133/134: another device's signals and a
                                  # failed signal-path write are handled, and
                                  # history is asked a few threads per tick.
                                  # LOTTO-0134: a caught-up watcher runs no timer.
                                  # LOTTO-0137: run()'s state sets every field it
                                  # reads when it is made. INV-160: a catch-up cut
                                  # short is finished by the next one. INV-190: a
                                  # long thread is asked range by range. INV-161: the
                                  # adb import keeps every record the phone did not send
                                  # and writes one message once
python3 tools/verify_senders.py   # INV-72..INV-75: a lottery SMS from a sender
                                  # the bank is not known to use is KEPT and
                                  # flagged on the page and in check.py, never
                                  # dropped; --break/--list like verify_page
python3 tools/verify_boards.py    # INV-67, INV-68, INV-7's oversized half: a
                                  # board too big for one line of its game is
                                  # reported not checkable and named, never
                                  # scored, and never counted unresolved; a
                                  # huge Lotto board is never expanded.
                                  # INV-155: over-long numbers never raise.
                                  # INV-165: a ticket with no readable board
                                  # is not checkable, never a loss. INV-166:
                                  # nor is one over a draw that could not be read.
                                  # INV-191: nor is one with too few numbers.
                                  # INV-192: check.py prints no total over no ticket.
                                  # INV-167: an archive draw ahead of the feed waits;
                                  # INV-11: a ticket checkable in one pool only is
                                  # reported so. verify_pools names a pool that lost
                                  # its draws; --break/--list like verify_page
python3 tools/verify_hooks.py     # LOTTO-0004: .githooks/pre-commit refuses a
                                  # commit carrying a reference, reading the
                                  # STAGED copy; commit-msg refuses one in the
                                  # message. LOTTO-0109/0110: the push gate
                                  # reads the pushed commits. LOTTO-0131: a
                                  # pasted real line is found with words after
                                  # it. LOTTO-0174: every board line, file name,
                                  # tag and message line is read, and code pushed
                                  # from a changed folder is refused. The build
                                  # containers are handed tracked files alone.
                                  # A real git push must start the gate, a hook
                                  # that is not executable fails it, and the CI
                                  # lane never prints what the privacy check
                                  # matched. LOTTO-0178: a refused secret scan
                                  # stops the push; a UTF-16 leak is read;
                                  # --break/--list like verify_page
python3 tools/verify_paths.py     # INV-105..INV-109: a frozen build keeps its data
                                  # in the user's data folder and its icons in the
                                  # bundle, starts its helpers by name in that
                                  # folder, names the .AppImage in autostart, and
                                  # hands a browser the host's environment.
                                  # INV-128: on Android the data lies under
                                  # $XDG_DATA_HOME. INV-124: the phone's file
                                  # list covers what its Python imports.
                                  # LOTTO-0114: an absolute
                                  # $LOTTO_DATA_DIR moves the data folder; a
                                  # relative $XDG_DATA_HOME is ignored.
                                  # LOTTO-0113: every state
                                  # file is written owner-only and fsynced,
                                  # and a failed write leaves no temp file.
                                  # INV-162: the messages are the owner's alone. Each
                                  # set-up runs in a fresh interpreter; needs no
                                  # data, so both lanes; --break/--list like
                                  # verify_page
```

In the gate, `verify_coverage`, `verify_pools`, `verify_periods`,
`verify_payouts` and `verify_expiry` read the results site's answers from a
recording, not the site (LOTTO-0132, LOTTO-0019 INV-136).
`verify_sources` still asks the site, because it compares the two results
sources. `verify_pools`' division-label reach check does too, because it
compares the code with what the feed publishes today. To replay one by hand:

```bash
python3 tools/record_results.py --if-stale   # remake it when the dump or archive changed
LOTTO_RESULTS_REPLAY="$(python3 tools/record_results.py --where)" python3 tools/verify_pools.py
```

Run without that variable, every verifier asks the site, as before. A
replayed request the recording lacks fails naming `record_results.py`.

`tools/verify_appimage.py` (INV-113, INV-114) is on **neither** lane. It runs
the built AppImage in the desktop session against copies of the real dump and
archive, with the phone unreachable, and is run by hand before a release:

```bash
tools/build_appimage.sh                     # dist/LottoTracker-<VERSION>-x86_64.AppImage
python3 tools/verify_appimage.py [--scratch DIR]
```

`tools/verify_apk.py` (INV-124, INV-125) is on **neither** lane either. It reads
the built APK and, through the build image's `aapt2`, its merged manifest; it
needs podman and no phone. Each `--break` its docstring names plants one
defect after reading, and the named case must fail:

```bash
tools/build_apk.sh                          # dist/LottoTracker-<VERSION>.apk
python3 tools/verify_apk.py [--break NAME] [APK]
```

## How `./local-CI.sh` decides what to run

It runs the verifiers above plus `ruff` and a syntax pass, and on the local
lane `yamllint`, `typos`, `pyright` and `mypy` (LOTTO-0059) — but none of the
`python3 -c` invariant commands, which stay hand-run. It is what
`.github/workflows/ci.yml` invokes (as `./local-CI.sh --ci`), so the runner and
this machine cannot drift apart — there is no second list of checks to forget.
On a local run, a documentation-only push (every changed file `.md`) still runs
`verify_privacy.py` at full strength — prose is its subject — and skips the
rest; it fails if that check fails. `--force` runs everything. **Under `--ci`
that branch is skipped entirely**, and `ci.yml` carries no `paths-ignore`, so
the whole CI lane runs on a docs push too.

It classifies the push from the refs being pushed (`$GATE_RANGES`, which
`.githooks/pre-push` passes in), falling back to `upstream..HEAD` on a hand
run. Either way the unit is COMMITTED changes, so it is a push gate and not a
pre-commit check. It lists each range's files from its commits, a new ref's
as what no remote has; a range it cannot list runs everything (LOTTO-0110).
Each range also goes to `verify_privacy.py --commits`, which reads every
pushed commit's files, file names and message, and every pushed annotated
tag's message (LOTTO-0109). A push whose tip
(`$GATE_TIPS`) is not HEAD is refused unless it is documentation only,
because the verifiers test the checked-out tree. So is a code push while a
tracked file has an uncommitted change or a `.py` or `.sh` is untracked; a
hand run and `--force` gate such a tree (LOTTO-0174). A deletion-only push runs
the secret scan and no gate. `./local-CI.sh --scope` prints the
classification and runs nothing.

Before the data verifiers it runs `record_results.py --if-stale`, which asks
the site only when the recording is stale. A replayed verifier that fails
for a missing answer is run once more, after one re-record.

`verify_page.py`'s `--break <name>` flag applies one deliberate defect and
asserts the named case goes red; `--list` shows the breaks. It is not a
debugging aid: there was no pre-fix code to red-test against, and the flag is
what makes "every case observed failing" reproducible rather than a one-off
hand edit. A case that crashes under its break proves nothing, and
`verify_page.py` and `verify_paths.py` then report the red test as failed.
It caught a real defect in a *case* rather than in the code — see
CHANGELOG.

`verify_page.py` and `verify_paths.py` need PySide6 installed — the first's
`tray_headless_when_managed` case and the second's `resources_from_bundle`
import `tray.py` in a subprocess. Neither needs a display.
