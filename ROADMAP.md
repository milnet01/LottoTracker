<!-- ants-roadmap-format: 1 -->
<!-- Generated from the Ants Terminal roadmap store. Edit it with roadmap_log; hand edits are discarded by the next write. -->
<!-- ants-roadmap-id-high-water: LOTTO=191 -->

# ROADMAP — LottoTracker

Status keys: 📋 planned · 🚧 in progress · ✅ shipped · 💭 considered

## Review fixes (2026-11-28)

Work this section before the rest of the roadmap. Each item comes from the four reviews of 2026-11-28 (records kept locally). Sessions in order; each closes its items and commits, nothing is pushed until the last.
1. Privacy gate: LOTTO-0109, LOTTO-0110, LOTTO-0131.
2. Message data loss: LOTTO-0107, LOTTO-0108.
3. Stored-data loss: LOTTO-0111, LOTTO-0113, LOTTO-0112.
4. Tests kept off real data: LOTTO-0114, LOTTO-0115.
5. Page and scoring honesty: LOTTO-0116, LOTTO-0117.
6. Tray: LOTTO-0118, LOTTO-0119.
7. KDE Connect watcher: LOTTO-0120, LOTTO-0121.
8. Server and page: LOTTO-0122, LOTTO-0123, LOTTO-0124, LOTTO-0125.
9. Results requests and input bounds: LOTTO-0126, LOTTO-0127.
10. Test accuracy: LOTTO-0128, LOTTO-0129, LOTTO-0130.
11. Recorded answers in the verifiers: LOTTO-0132.
12. Build requests and parses: LOTTO-0133.
13. Idle and paint cost: LOTTO-0134, LOTTO-0135.
14. Refactors: LOTTO-0137, LOTTO-0140, LOTTO-0141.
15. Refactors: LOTTO-0138, LOTTO-0139, LOTTO-0142.
16. Code comments: LOTTO-0143, LOTTO-0144, LOTTO-0145, LOTTO-0146.
17. Documents: LOTTO-0147, LOTTO-0148, LOTTO-0149, LOTTO-0150.
18. Run ./local-CI.sh --force, run close-findings' sweep over the whole batch, then make the one push.
19. Rewrite the public history to remove old real SMS content: LOTTO-0154 (user ruling 2026-11-28).
20. Prize tables a few at a time: LOTTO-0155.
21. Page caching: LOTTO-0136.
22. Android app fixes: LOTTO-0151, LOTTO-0152, LOTTO-0153 (user ruling 2026-12-05; the release steps stay paused).

- ✅ [LOTTO-0107] **Stop the adb import from emptying the SMS dump.**
  Review: Codebase
  - tools/import_adb.py::main: the documented `> lotto_sms_raw.txt`
    redirect truncates the dump before a byte is read; empty input then
    exits 0, and the exit-3 path has already overwritten it. An empty dump
    that exists hides the no-dump notice.
  - tools/import_adb.py: takes no lock, so a running watcher can append
    during a re-pull (INV-38 covers watchers only).
  Fix: an output-path argument, a temp file beside the dump renamed only
  on exit 0 with at least one record, non-zero exit on empty input, the
  same sidecar flock as watch_sms.append_new. README, the tool's
  docstring and docs/design.md change with it.
  Check: a verify_watch case feeds empty stdin against a non-empty dump —
  red (dump emptied, exit 0), then green (dump unchanged, non-zero).
  Fixed 2026-11-28. import_adb.py takes the dump's path, holds
  watch_sms's sidecar lock, writes a temp file beside the dump and
  renames it only on a usable stream (exit 0, or 2 with lines
  neutralised). Empty input exits 4, a stream not starting at 0 or
  repeating an index exits 3; both leave the dump untouched. Red then
  green: verify_watch::adb_import_keeps_the_dump; the old `> dump`
  redirect emptied a 51-byte dump with exit 0.
  **Layman:** Copying messages off the phone by cable can wipe your saved messages if the phone sends nothing, and this stops that.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0108] **Make the SMS record boundary impossible to forge from a message body.**
  Review: Codebase
  - watch_sms.py::format_row and every dump reader (tickets.rows/load,
    load_payouts, newest_record_date, append_new, high_water): text-mode
    reads turn a lone CR into a newline, so a body holding CR then a
    `Row:` header reads back as a second record; a CRLF body is
    re-appended every catch-up. The address strip also misses CR.
  - tools/import_adb.py::sanitise: a forged header carrying the next
    expected index is accepted, and splitlines() splits on separators
    rows() ignores; its docstring's "same bytes as format_row" is untrue.
  - The boundary pattern is hand-written four times (watch_sms twice,
    import_adb, tickets.rows). Share one where design.md's rule that
    import_adb imports nothing of the project allows.
  Fix: newline="" on the readers and the appender, CR treated as a
  boundary (or a space) in format_row, sanitise splits on \n only and
  checks the whole header shape.
  Check: verify_watch cases — a CR-forged body and a CRLF body each go red
  (second record / duplicate), then green; same for an import_adb stream.
  Fixed 2026-11-28. tickets.BOUNDARY is the one boundary pattern
  (import_adb keeps a copy that verify_watch holds to it);
  tickets.read_dump() reads with newline="" for every reader; rows()
  reads a record's CRs as newlines; format_row turns CRs into newlines
  before the header guard and strips CR from the address; sanitise
  splits on newline only, accepts a header only in its whole shape, and
  refuses a repeated index. Red then green:
  verify_watch::cr_cannot_forge_a_record. The real dump reads
  identically before and after (rows, tickets, payouts, newest date,
  high water). Known limit, in import_adb's docstring: a whole-shape
  forged header with the next index in the LAST record cannot be
  detected.
  **Layman:** A specially written text message could pretend to be a second bank message, and this closes that gap.
  Kind: security.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0109] **Make the push gate check the commits being pushed, not the working copy.**
  Review: Codebase
  - local-CI.sh privacy step and tools/verify_privacy.py::read_text: run
    without --staged or a range, so a leak in one pushed commit that a
    later commit removes passes. The pre-commit comment promises a
    full-strength re-check at push.
  - local-CI.sh: the verifiers test the checked-out tree, not the pushed
    tip; pushing another branch's tip runs nothing against it. Refuse (or
    warn) when the tip is not HEAD; --force stays for uncommitted work.
  - .githooks: no commit-msg hook checks messages for SMS content.
  May need a short spec first (a per-commit privacy mode is new
  behaviour; spec-format.md section 1 decides).
  Check: verify_hooks scratch-repo cases — a leak committed then removed
  goes red at the pre-push path, then green after; tip not HEAD refuses;
  a message with a reference-shaped string is refused.
  Done 2026-11-28. verify_privacy.py --commits reads every pushed
  commit's files and message, and local-CI.sh passes each pushed range.
  A push whose tip is not HEAD is refused unless it is documentation
  only. .githooks/commit-msg runs --message. No spec: one subsystem,
  cheap to redo (spec-format.md section 1). Proved red then green:
  verify_hooks pushed_commits_are_read, tip_not_head_refused,
  message_with_reference_refused.
  Fixed 2026-12-23: the gate compared an annotated tag's own sha with HEAD, so
  it refused the 1.2.0 release push. local-CI.sh now compares the commit the
  tag names; tools/verify_hooks.py tip_not_head_refused covers both ways.
  **Layman:** The safety check before publishing looks at your current files instead of what is actually sent, so a private detail added and later removed could slip out.
  Kind: security.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0110] **Classify a pushed range by what its commits carry.**
  Review: Codebase
  - .githooks/pre-push and local-CI.sh range diff: a new ref passes a
    bare sha, and `git diff --name-only <sha>` diffs it against the
    working tree, so a dirty .md can make a code push read as
    documentation only. Found by review-tests, review-code and
    review-readability.
  - local-CI.sh: a failed diff (unknown remote sha) is swallowed and adds
    no files.
  - .githooks/pre-push: a deletion-only push leaves GATE_RANGES empty and
    falls back to upstream..HEAD, so unrelated red work blocks a delete.
  Fix: list files with `git log --name-only --format= <sha> --not
  --remotes`; a failed listing means run everything; a deletion-only
  push runs only the secret scan.
  Check: verify_hooks cases for a new ref with a dirty .md, an unknown
  remote sha, and a deletion-only push — each red, then green.
  Done 2026-11-28. local-CI.sh lists files with git log over each range
  (a new ref: what no remote has). A range it cannot list runs
  everything. pre-push exits after the secret scan on a deletion-only
  push and passes GATE_TIPS. local-CI.sh --scope prints the
  classification. Proved red then green: verify_hooks
  new_ref_reads_its_commits, unknown_remote_sha_runs_all (with a
  docs-only control), deletion_only_runs_scan_only.
  **Layman:** A new branch can be mistaken for a documentation-only change and skip most checks, and this makes the check look at the right files.
  Kind: fix.
  Source: review-tests-2026-11-28, review-code-2026-11-28.

- ✅ [LOTTO-0111] **Never overwrite the accepted-wins file when it cannot be read.**
  Review: Codebase
  - serve.py::read_accepted / write_accepted: any OSError (transient
    included), a malformed file or an unknown version reads as empty, and
    the next accept writes a one-entry file over it. Also found by
    review-readability.
  - serve.py: accepted.json is written without fsync and with umask
    permissions.
  Fix: refuse the write (500, file untouched, or move the bad file
  aside), write with mode 0o600 and fsync. Amend LOTTO-0104 section 6,
  which reasons only about a hand-repaired file.
  Check: verify_page accept_route_guards with an unreadable store and
  with a version-2 store — POST /accept leaves the bytes unchanged (red,
  then green); the written file's mode is 0600.
  Fixed 2026-11-28. write_accepted() returns 500 and writes nothing
  when the store exists but cannot be read (malformed, an unknown
  version, or unopenable); the page's bar says "Could not save that."
  The store is written through paths.write_atomic() (LOTTO-0113): 0600,
  fsynced. Red then green: verify_page::accept_route_guards - on HEAD an
  accept against a malformed store got 200 and rewrote it. LOTTO-0104
  section 4.2, 4.3, 6 and INV-119 amended.
  **Layman:** If the file of wins you have accepted cannot be read for a moment, the next accept wipes all the earlier ones, and this stops that.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0112] **Refuse an archive year or feed page that would leave a hole in the record.**
  Review: Codebase
  - backfill.py::build: a 200 answer that parses to zero rows is written
    and, for a past year, cached forever; write_archive replaces the only
    copy with the hole. Exempt a year with nothing drawn yet.
  - backfill.py::fetch: a past-year page cached while that year was
    current is trusted forever.
  - backfill.py::_write_atomic: no fsync before rename; leaves the temp
    file on failure.
  - history.py::all_draws: feed rows get no ball-count shape check
    (backfill.SHAPE does this for the archive); drawTime is not validated
    before it reaches the cache path, URL and strptime.
  - history.py::all_draws: one 400-row page per game with no
    completeness check loses the oldest feed-era draws as rows grow.
  Live steps inside this item: does the API honour pageSize 400, and is
  drawTime in SAST.
  Check: verify_sources stub probes — zero-row year, wrong ball count,
  bad drawTime, exactly 400 rows newer than FEED_FROM — each red, then
  green; a write that raises leaves no temp file.
  Fixed 2026-11-28. backfill.build() refuses a year whose page lists
  no draws (exempt: the current year before any draw day has passed)
  and caches a page only once it parsed draws; a past year's page is
  trusted only if saved after that year ended. history.feed_rows()
  pages the feed until it reaches the handover (raises after
  FEED_PAGES_MAX pages); a feed row with the wrong ball count, or a
  drawTime that is not a UTC timestamp, is skipped and said aloud.
  Live 2026-11-28: pageSize 400 is honoured and pages; drawTime is UTC
  (19:00Z for a 21:00 SAST draw); still one request per game; every
  pool's draw list is identical to HEAD's; all 25 cached past-year
  pages stay trusted. Red then green:
  verify_sources::archive_refuses_holes and ::feed_rows_checked.
  LOTTO-0001 sections 4.3 and 6 amended.
  **Layman:** A results page that comes back blank or odd can leave a permanent gap in the draw history that the app then scores across, and this refuses it.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0113] **Make every state-file write durable and private from the moment it is created.**
  Review: Codebase
  - supervise.py::write_atomic: no fsync before os.replace, against its
    own docstring.
  - supervise.py::_write_warned: the temp file is opened with the umask's
    mode and chmod-ed to 0600 only after writing; it follows symlinks.
  - watch_sms.py::write_threads: the temp file is left behind when
    json.dump raises (review-readability lead).
  Fix: one helper — os.open with O_EXCL and mode 0o600, fsync, replace,
  remove the temp file on failure — used by all three (and by the
  accepted-wins store).
  Check: a verifier patches os.fsync and the open mode — fsync called and
  mode 0600 at creation; a raising write leaves no temp file. Red, then
  green.
  Fixed 2026-11-28. paths.write_atomic() is the one writer: mkstemp
  (O_EXCL, 0600) beside the target, fsync, rename, folder fsync; the
  temp file is removed on failure. supervise.write_atomic and
  backfill._write_atomic are gone; _write_warned, write_threads, the
  settings and autostart writes, the accepted-wins store, the archive
  and its cached pages all use it. Red then green:
  verify_paths::state_writes - on HEAD all five writers failed (0644
  at fsync, or no fsync at all). Break: write_no_fsync.
  **Layman:** Some of the app's small record files are written in a way a power cut can spoil, or that leaves them briefly readable by others, and this fixes that.
  Kind: security.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0114] **Give the verifiers their own data folder, and ignore a relative XDG_DATA_HOME.**
  Review: Test
  - tools/verify_watch.py::absent_dbus_is_named: runs the real watcher
    against paths.DUMP; only a shadow dbus module stops a real
    collection, and the size/mtime check sees a write only after it
    happened. paths.DATA is the repository folder in a source checkout,
    so no existing variable redirects it.
  - paths.py::_data_home (review-code): a relative XDG_DATA_HOME is
    accepted; the XDG spec says to ignore it.
  Fix: a data-folder override in paths.py for tests; the case runs its
  child with it pointed at its temp folder; only absolute XDG paths used.
  Check: verify_paths cases — override honoured, relative value ignored
  (red, then green); verify_watch's child never opens the real dump.
  Fixed 2026-11-28. paths.py takes an absolute $LOTTO_DATA_DIR as the data
  folder in every form, and ignores a relative $XDG_DATA_HOME or
  $LOTTO_DATA_DIR. verify_watch::absent_dbus_is_named runs its child with
  $LOTTO_DATA_DIR in its temp folder (before: the child's paths.DUMP was the
  real dump; after: the temp one). Red then green: verify_paths::data_override,
  --break override_ignored and --break relative_xdg_kept (the relative value
  gave paths.DATA relative/share/LottoTracker). LOTTO-0015 section 4.1 and
  INV-105 updated. Not fixed here: supervise.config_home() still accepts a
  relative $XDG_CONFIG_HOME.
  **Layman:** One automatic test runs the real message reader next to your real message file, and this points it at a throwaway folder instead.
  Kind: review-fix.
  Source: review-tests-2026-11-28, review-code-2026-11-28.

- ✅ [LOTTO-0115] **Keep large and private scratch off the RAM-backed /tmp.**
  Review: Test
  - tools/verify_appimage.py: the scratch folder defaults to the system
    temp folder and receives the AppImage, a copy of the dump and
    archive_cache/. On this machine /tmp is RAM.
  - local-CI.sh: the gate's fetch cache defaults to ${TMPDIR:-/tmp}
    (public answers only).
  Fix: default both under the project's scratch folder on disk; keep the
  existing scratch-parent argument and the clean-up on exit.
  Check: run each with TMPDIR unset and confirm the folder it creates is
  not under /tmp; it is removed on exit.
  Fixed 2026-11-28. verify_appimage.py's default scratch and local-CI.sh's
  fetch cache both sit under $XDG_CACHE_HOME (absolute only) or ~/.cache, in
  LottoTracker-verify. Before, with TMPDIR unset: /tmp/lotto-appimage-*,
  /tmp/lotto-gate-fetch.*; after: ~/.cache/LottoTracker-verify/...; both
  removed on exit. Seen in a real ./local-CI.sh --force run: cache under
  ~/.cache, none in /tmp, nothing left after.
  **Layman:** Two test steps put their working files in memory, one of them a copy of your private messages, and this moves them to disk.
  Kind: fix.
  Source: review-tests-2026-11-28.

- ✅ [LOTTO-0116] **Tell the truth on the page when a refresh fails or the dump holds no tickets.**
  Review: Codebase
  - page.py::_notice: serve.State.fail() sets stale and error together and
    _notice tests error first, so a failed refresh after a good build
    says "no ticket could be checked" over checked figures; the stale
    notice is unreachable. Also review-readability.
  - page.py::_notice: the first-build-failure notice says "Press Refresh"
    on a branch that draws no Refresh button.
  - page.py::render / serve.py::build_model: a dump that exists with zero
    tickets renders R0.00 totals and an empty wins list with no notice —
    the cardinal rule (LOTTO-0002 section 6).
  - page.py::_notice docstring says three states; there are five.
  Check: verify_page cases — built+stale+error page names the earlier
  fetch, not "nothing was checked"; the not-built error page has a Refresh
  button or does not say "Press Refresh"; an empty-dump model shows only
  a notice naming why. Each red, then green.
  Done 2026-11-28. _notice shows the earlier-fetch notice, naming what
  failed, whenever a build exists; a failed first build draws the
  Refresh results button; build_model returns a no_tickets shape for a
  dump with no ticket, rendered as a notice alone. verify_page:
  failed_refresh_keeps_model now reads the body without the script; new
  first_failure_offers_refresh and empty_dump_names_why; breaks
  stale_says_nothing_checked, first_failure_no_button,
  no_tickets_notice_dropped. All three red on a HEAD copy, green after.
  **Layman:** After a failed refresh the page says nothing was checked even though your earlier results are still shown, and an empty message file shows zero totals with no explanation.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0117] **Never score a pool as lost because a results source answered empty.**
  Review: Codebase
  - check.py::paying_combinations: an empty division table from an
    undrawn newest feed row scores the whole pool as losses (ADR-0010 and
    INV-22 forbid the silence). Also a review-readability lead.
  - check.py::plain_two_pays: an empty payout table returns False and
    drops an INV-79 win silently.
  - check.py::daily_page_price: a page with prizes but not this label
    falls back to the feed estimate; decide raise or flag in INV-90.
  - check.py::reconcile: a reference with no covered draw reads computed
    0, not None (ADR-0006).
  - check.py::priced plain fallback has no game test, so a missing
    "+ PowerBall" row can be priced from the plain row. Count (counts only)
    cached pages that would change before narrowing.
  Live step: does the feed return empty winLevels for an undrawn issue.
  Check: verify_pools / verify_payouts stub probes for each — red, then
  green (raise, or the older drawn row used; computed None).
  Done 2026-11-28. paying_combinations uses rows[1] when the newest
  row's division table is empty and raises with neither; plain_two_pays
  raises on a page with no prizes; daily_page_price raises on a page
  with prizes but not the won row (INV-90: raise, not flag); priced's
  plain-row fallback is Lotto only (0 cached PowerBall pages changed;
  counted before narrowing); reconcile reads computed None, category
  unscored, for a reference that covers no draw yet. Live 2026-11-28
  14:36 SAST: the feed listed no undrawn issue in any pool. verify_pools
  undrawn-row guard and verify_payouts::empty_source_is_not_a_loss,
  breaks empty_page_two_is_loss, daily_missing_row_estimate,
  plain_row_any_game, uncovered_reads_zero; red on HEAD, green after.
  **Layman:** If the results website lists a draw before it happens, or a prize page comes back blank, the app can quietly count winning tickets as losers, and this makes it stop and say so.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0118] **Fix the tray's Stop/Start item and its startup and shutdown paths.**
  Review: Codebase
  - tray.py::_begin / sync: _begin disables act_toggle and sync never
    re-enables it; after a failed Start the new-ticket notice names a
    disabled item.
  - tray.py::main: aboutToQuit fires only from a running loop, so an
    exception before app.exec() orphans the server and watcher; the
    comment there says otherwise. SmsWatch.start has no OSError guard.
  - tray.py::quit ignores busy: stop() can race a worker inside start()
    and miss the child.
  - supervise.py::Supervisor.stop: TimeoutExpired after kill() escapes,
    skipping the watcher stop and app.quit.
  - supervise.py::fetch_older discards the exception cause.
  - LOTTO-0007 (y): with no system tray, main() shows a modal
    QMessageBox.critical that SIGTERM does not end (reproduced headless).
  Check: headless verifier cases for each — act_toggle enabled after a
  stub start; child reaped after a startup raise and after a timing-out
  wait; a no-tray run exits on SIGTERM within a timeout. Red, then green.
  Done 2026-11-28. sync() re-enables the Stop/Start item; main() reaps
  both children when it raises before app.exec(); SmsWatch.start()
  leaves no child on a spawn failure; Supervisor start()/stop() share a
  lock and the tray's stops pass final=True; stop() never raises after
  kill(); fetch_older() logs its cause to stderr; the no-tray message
  runs inside app.exec(), so SIGTERM ends it (LOTTO-0007 (y)). Checks:
  verify_page.py cases tray_toggle_stays_usable,
  tray_startup_failures_reap, stop_never_raises_or_misses,
  no_tray_ends_on_signal and fetch_older_reports_outcome, each red on
  the pre-fix code and green after; each part of the fix removed alone
  turns a case red. LOTTO-0013 and LOTTO-0015 amended.
  **Layman:** After you start the app from its menu the Stop item stays greyed out, and a few rare start-up and shut-down problems can leave parts running.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0119] **Send each re-buy warning once, even with two trays running, and never crash on an unknown game.**
  Review: Codebase
  - tray.py::main / supervise.py::expiry_notices: no single-instance
    guard, so two trays both read expiry_warned.json before either writes
    and warn twice. (The two-watchers half is settled by LOTTO-0007 (i).)
  - supervise.py::expiry_notices: expiry.DISPLAY_NAME[t.game] is an
    unguarded subscript in the tray timer; LOTTO-0034 records it as
    checked by nothing.
  Fix: a flock around the read-then-write in expiry_notices (kept out of
  the children); a verifier asserting DISPLAY_NAME and DRAW_DAYS share
  their keys, or a guard to the unknown-game notice.
  Check: two processes call expiry_notices on one state file — both warn
  (red), then one does (green); a game in one table only goes red, then
  green.
  Done 2026-11-28. expiry_notices() runs its read, selection and write
  under an exclusive flock on expiry_warned.json.lock; the DISPLAY_NAME
  lookup sits inside the unknown-game guard. Checks: verify_expiry.py
  cases two_trays_warn_once (two processes, [1, 1] notices before, one
  after) and tables_share_games, each red on the pre-fix code and green
  after. LOTTO-0034 amended; the pair is in .claude/code-pairs.json.
  **Layman:** Starting the app twice can show the same buy-again warning twice, and a game missing from one table can stop the warnings.
  Kind: fix.
  Source: review-code-2026-11-28, review-readability-2026-11-28.

- ✅ [LOTTO-0120] **Reconnect to KDE Connect on the one-minute rule and harden the watcher's signal path.**
  Review: Codebase
  - watch_sms.py::owner_changed: the first retry after "gone" is
    RETRY_GRACE (5 s), which restarts a daemon the user stopped. User
    ruling 2026-11-28: use RETRY_EVERY (LOTTO-0003 section 4.8) and
    delete RETRY_GRACE.
  - watch_sms.py::run: the signal match has no object path, so a second
    paired phone's messages are written to the dump.
  - watch_sms.py::append_new: a torn append leaves no final newline, so
    the next record is folded into the torn body.
  - watch_sms.py::Watch.handle: an OSError on the signal path is dropped
    by dbus-python with no notice.
  - watch_sms.py::wanted: str.lower() maps non-ASCII to ASCII, so it can
    disagree with SQLite's ASCII LIKE (INV-32).
  Check: verify_watch cases — retry_at about 60 s after "gone"; a signal
  from another device path dropped; an append after a newline-less tail
  kept; a raising append caught and flagged; a U+212A keyword filtered
  the same both sides. Each red, then green.
  Shipped 2026-11-28. RETRY_GRACE deleted: the first retry after "gone"
  is RETRY_EVERY. handle() keeps only the chosen device's object path,
  catches an OSError (type printed, catch-up re-run). append_new() ends
  a newline-less tail first. wanted() folds ASCII only. verify_watch:
  retry_waits_a_minute_after_gone, other_device_is_dropped,
  torn_tail_is_not_swallowed, signal_write_failure_is_caught, and a
  U+212A body in filter_matches_adb; each red before, green after.
  LOTTO-0003 INV-34, INV-39 amended, INV-133 added.
  **Layman:** When you stop KDE Connect on purpose the app restarts it within seconds, and a few rarer cases can lose or mix up messages.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0121] **Pace the first-run history catch-up so KDE Connect is not flooded.**
  Review: Codebase
  - watch_sms.py::Watch.pull_history: with an empty dump it sends every
    requestConversation back to back with no pacing; kdeconnectd crashed
    once about a minute in (verify-delivery).
  - watch_sms.py::Watch.consume: each history-reply signal re-reads and
    re-parses the whole dump (LOTTO-0007 (j) batched only the snapshot).
  Fix: a queue of pending threads sent a few per tick; buffer replies
  during catch-up and append in one pass; --once and the catch-up end wait
  for an empty queue.
  Check: a stub proxy counts requests in flight (all at once, then at
  most N per tick) and dump reads per 200-message reply (about 200, then
  1, content identical). A real first run only with the user's consent.
  Shipped 2026-11-28. pull_history() queues; each tick sends
  PULL_PER_TICK (3, chosen, not measured). Replies are held during the
  catch-up and written once per tick; --once ends after the queue
  empties and QUIET passes. verify_watch: history_requests_are_paced (20
  at once before, at most 3 per tick after),
  history_replies_read_the_dump_once (202 dump reads before, at most 5
  after, dump bytes identical). LOTTO-0003 INV-134 added. A real first
  run against the phone was not done: it needs the user's consent.
  **Layman:** On a first run the app asks the phone for every old conversation at once, and KDE Connect crashed once doing it, so this asks a few at a time.
  Kind: fix.
  Source: verify-delivery-2026-11-28, review-code-2026-11-28.

- ✅ [LOTTO-0122] **Work out claim deadlines when the page is served, not when it was built.**
  Review: Codebase
  - serve.py::build_model: expired and expires_in_days are frozen at
    build time, so a lapsed win stays claimable and POST /accept takes it.
  Fix: recompute both from expires and clock.today() in the GET view copy
  and in _accept before accept_target; note it in LOTTO-0002 section 4.1.
  Check: verify_page — a win whose expires is before a patched today is
  not waiting and /accept answers 409. Red, then green.
  Fixed 2026-12-04. serve.current_wins() re-judges expired and
  expires_in_days from clock.today() in GET / (before the store flags the
  wins) and in POST /accept (before accept_target), by
  check.claim_deadline()'s rule. New INV-135 in LOTTO-0002; §4.1 and §6
  amended; LOTTO-0104 INV-118 notes it. Red then green:
  verify_page::deadline_judged_when_served (the lapsed win stayed under
  Not yet paid); break deadline_frozen_at_build. accept_route_guards now
  pins today, so its 2027 fixture dates do not lapse. The footer's
  "computed at build time" sentence now says to reload an old page.
  **Layman:** A page left open for days can still offer to accept a win whose claim deadline has passed.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0123] **Bring every theme's dim, accent and warning text up to 4.5:1 contrast.**
  Review: Codebase
  - page.py THEMES: accent on background, accent on panel, dim on panel and
    warn on panel fall below 4.5:1 in solarized-dark, solarized-light,
    light, sepia, gruvbox and tokyo (INV-62, WCAG 1.4.3). The default Dark
    theme passes.
  Check: extend verify_page::theme_is_dark_and_readable to those pairs
  — red on the current palette, green after retuning.
  Fixed 2026-12-04. theme_is_dark_and_readable now holds fg, dim,
  accent and warn at 4.5:1 on bg, panel, warn-bg and bad-bg. Red on HEAD:
  eleven colours in seven themes (gruvbox, tokyo, solarized-dark, light,
  solarized-light, sepia dim/accent/warn), worst 3.00:1. Each moved
  toward white or black by the least step to clear 4.6:1. INV-62
  amended; break faint_text_on_panel.
  **Layman:** In some colour themes the faint, highlighted and not-checkable text is too pale to read comfortably.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0124] **Close the small HTTP and page-escaping gaps in the local server.**
  Review: Codebase
  - serve.py: the stdlib send_error answers (400, 414, 431) carry no
    SECURITY_HEADERS or no-store (INV-12, INV-21).
  - serve.py::_read_body: int() accepts "+5", " 5", "1_0"; a
    Transfer-Encoding body is ignored and left on a kept-alive socket.
  - page.py: the font URL is HTML-escaped inside a CSS url().
  - page.py: draws_remaining is interpolated without _e().
  Check: verify_page raw-socket cases — a long path and too many headers
  get SECURITY_HEADERS; "Content-Length: +5" gets 400; a chunked POST
  closes; a font value with ")" is rejected. Red, then green.
  Fixed 2026-12-04. The handler's send_error() answers the stdlib's
  refusals bodiless, closed, with SECURITY_HEADERS (501 included, so the
  old residue comment went). declared_length() takes ASCII digits only;
  _read_body refuses any Transfer-Encoding; _unread_body() closes after a
  response that left a chunked body unread. page.py puts the font in
  url() only when it matches FONT_ADDRESS (a woff2 data: address), and
  escapes draws_remaining. Red then green: verify_page
  stdlib_errors_carry_headers (414 had no X-Frame-Options),
  request_framing_strict (+5 was 200; a chunked /refresh body was read
  as a second request), page_values_escaped. LOTTO-0014 §4.1, §7, §11.
  **Layman:** A few unusual web requests get answers without the server's usual protections.
  Kind: security.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0125] **Stop the page's status poll on an error, and never print None or 9999.**
  Review: Codebase
  - page.py status poll script: any 4xx from /status is read as still
    building and re-arms forever (403 is reachable on the phone).
  - page.py::_date_cell and _glance_wins: a missing date prints "None"
    and a missing expiry yields "9999" (defensive: serve does not send
    one today).
  Check: page.render with a win lacking date or expires shows neither
  string (red, then green); the poll stops on a non-200 answer (stubbed
  XHR check, or by reading if no harness runs the script).
  Fixed 2026-12-04. The poll stops on any non-200 answer and says to
  reload. _date_cell says "not recorded" for a missing date; the Overview
  counts wins with no known claim deadline instead of using 9999. Red
  then green: verify_page::missing_dates_in_words and
  status_poll_stops_on_error (reads the script); the poll was also run
  in node with a stubbed XHR: 403 and 421 re-armed once each on HEAD,
  none after.
  **Layman:** Two small page glitches: an endless background check after an error, and odd placeholder text where a date is missing.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0126] **Retry a rate-limited or briefly failing results request.**
  Review: Codebase
  - results.py::_post_live: 429, 502, 503 and 504 are never retried, so
    rate limiting aborts the build. INV-27 ("HTTPError is never
    retried", for 404) and its retry_http_error break pin today's
    behaviour, so amend INV-27 and its break in the same change.
  Check: verify_page post_retries_transport_failure gains a 503-then-200
  script (red, then green); the 404 one-attempt case stays green.
  Fixed 2026-12-04. results._post_live retries an HTTPError whose
  status is in RETRY_STATUS (429, 502, 503, 504) with the same backoff;
  any other status still raises at once. INV-27 amended. Red then green:
  a 503 then a payload aborted on attempt 1 on HEAD, succeeds on attempt
  2 after; verify_page post_retries_transport_failure gains a
  503-then-payload and an always-429 script, red under the new break
  no_retry_busy; the 404 one-attempt half stays green.
  **Layman:** When the results website is busy for a moment the whole refresh fails instead of trying again.
  Kind: fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0127] **Bound the number of draws read from a ticket message.**
  Review: Codebase
  - tickets.py::parse reads ndraws with an unbounded pattern, and
    expiry.py::draw_dates loops once per draw on the tray's GUI thread;
    unknown senders are kept.
  Fix: cap ndraws at parse (a bound well above any real ticket) and say
  where in LOTTO-0034.
  Check: verify_expiry — a ticket with a huge ndraws is rejected or
  bounded within a short time. Red, then green.
  Fixed 2026-12-04. tickets.parse returns None for a message claiming
  more than tickets.MAX_DRAWS (100) draws; LOTTO-0034 s4.1 says why and
  s10 names the check. Red then green: on HEAD 3,000,000 draws parsed
  and draw_dates walked for seconds into OverflowError; verify_expiry
  huge_draw_count_is_refused fails under --break unbounded_draws and
  passes after.
  **Layman:** A message claiming an absurd number of draws could freeze the tray while it counts them.
  Kind: security.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0128] **Make verify_expiry's red tests and positive control trustworthy again.**
  Review: Test
  - tools/verify_expiry.py ALSO_RED: five breaks (never_records,
    phone_wording_skipped, quiet_ignores_no_record,
    quiet_notice_names_date, write_failure_escapes) also turn
    phone_wording and/or phone_names_no_ticket red, undeclared, so each
    exits "RED-TEST TOO COARSE". The collateral is genuine: declare it
    with a reason, as the LOTTO-0068 ALSO_RED note does.
  - tools/verify_expiry.py::expired_tickets_are_silent: a fixed TODAY
    plus the live dump, so the next real 1- or 2-draw purchase makes the
    control hold more than one notice and accuse correct code.
  Check: `--break` on all five exits 0; add a synthetic one-draw ticket
  dated after TODAY — the control goes red before the fix, green after.
  Fixed 2026-12-04. The five breaks' collateral is genuine and is
  declared in ALSO_RED with reasons. The positive control counts
  relative to the real dump's own notices; a harness adding a one-draw
  ticket dated after TODAY turned it red before and green after.
  Found on the way: swallow_unknown_game reddened nothing, even at HEAD,
  because LOTTO-0119's DISPLAY_NAME lookup still raised; the break now
  defaults that table too. Every verify_expiry break: RED-TEST OK.
  **Layman:** Some of the expiry tests' self-checks fail, and one test will start failing on an ordinary future purchase.
  Kind: audit-fix.
  Source: review-tests-2026-11-28.

- ✅ [LOTTO-0129] **Isolate verify_page and verify_hooks from the caller's environment, and make their claims exact.**
  Review: Test
  - tools/verify_page.py::_stub_transport: the urlopen stub sits under
    results._post's gate cache and never clears LOTTO_GATE_FETCH_CACHE;
    with it set, INV-27 and INV-28 fail and stub answers poison the cache
    (confirmed by run).
  - tools/verify_hooks.py staged_copy_is_read: calls verify_privacy
    in-process with inherited GIT_DIR / GIT_INDEX_FILE (confirmed by run).
  - tools/verify_page.py port probe: binds after the child exited, so it
    cannot see its defect and can only false-red.
  - tools/verify_page.py spend_over_checkable prints PASS for INV-16 when
    only the rendering half is tested.
  Check: run verify_page with the cache variable set and verify_hooks with
  GIT_* exported — red now, green after; the probe connects while the
  child lives; INV-16's derivation gets its own pure-function case or the
  row is relabelled.
  Fixed 2026-12-04. verify_page drops LOTTO_GATE_FETCH_CACHE for the
  run (with it set: INV-27, INV-28 failed and a stub answer was cached;
  now 66/66, nothing cached). verify_hooks runs verify_privacy through
  privacy_in(), which strips GIT_* (3 of 10 failed with GIT_DIR and
  GIT_INDEX_FILE exported; now 10/10). The INV-24 probe connects while
  the child lives: a stand-in that bound the port and exited passed the
  old probe, fails the new. spend_over_checkable reports as INV-16
  (rendering); LOTTO-0002 and LOTTO-0009 say the derivation is checked
  by nothing.
  **Layman:** A few tests only pass because of how they happen to be started, and two report more than they check.
  Kind: review-fix.
  Source: review-tests-2026-11-28.

- ✅ [LOTTO-0130] **Make the data verifiers' assertions catch what they claim.**
  Review: Test
  - tools/verify_watch.py round trip: never compares the address read
    back, which decides sender_known.
  - tools/verify_watch.py race case: a 3 s wall-clock barrier, false red
    under load; barrier on readiness files instead.
  - tools/verify_periods.py::periods_reconcile: won_m == won_y passes when
    a win is dropped from both bucket kinds; compare with an independent
    total.
  - tools/verify_pools.py INV-31 / INV-121 probes: built from the real
    paying_combinations after the memo is cleared, so they hit the live
    feed and an outage ends in a traceback; give them a stub table.
  Check: a format_row break blanking the address goes red; a break
  dropping every win goes red; the probes pass with results._post raising.
  Fixed 2026-12-04. round_trip compares the address (0 to 4 failures
  under LOTTO_BREAK=blank_address). The race waits on readiness files:
  a worker started 3.5 s late was a false red, now green; with the lock
  removed it still reddens. periods_reconcile holds each kind's won
  against its own total; new --break wins_dropped passed the old case
  and fails the new. The INV-31 and INV-121 probes run on stub tables:
  with results._post raising they ended in a traceback, now exit 0.
  **Layman:** Several tests would still pass if the thing they guard broke, and this makes them able to fail.
  Kind: review-fix.
  Source: review-tests-2026-11-28.

- ✅ [LOTTO-0131] **Make the privacy check find a pasted real line, and stop fixtures colliding with real messages.**
  Review: Test
  - tools/verify_privacy.py IDENTIFYING loop: greedy matches are taken
    from the tracked file and looked up in the dump, so a real header with
    trailing words escapes. Match in the dump, then search tracked files.
  - tools/verify_senders.py PURCHASE and tools/verify_boards.py: realistic
    prices and 2020 dates can match a future real SMS and block pushes;
    use the impossible values verify_watch settled on (R99.00, 1970).
    Sweep every fixture for the same shapes.
  - local-CI.sh: the verify_privacy label is compared in run() and typed
    by hand elsewhere; a rename silently turns off the CI-lane output
    withholding. Use one constant.
  Check: a fixture holding a real-shaped header plus " today" goes red,
  then green; renaming the label in a scratch copy trips a guard.
  Done 2026-11-28. verify_privacy.py also checks whether a dump match
  starts where a file match starts, as well as the file match held in
  the dump. verify_senders PURCHASE now uses R99.00, 1970 and ball 99;
  the verify_boards and tickets.py sample dates use 1970. PRIVACY_LABEL
  is one constant in local-CI.sh. Proved red then green: verify_hooks
  pasted_line_with_extra_words_found, privacy_label_is_one_constant (a
  static count, in place of renaming a scratch copy). Left alone on
  purpose: spec examples with real prices (they show price-to-tier
  pricing), past dates absent from the dump, and 5-6 number sample
  boards (collision odds negligible).
  **Layman:** The check that stops your messages reaching the public copy can miss a pasted line with extra words, and two test samples could be mistaken for a real message.
  Kind: review-fix.
  Source: review-tests-2026-11-28, review-readability-2026-11-28.

- ✅ [LOTTO-0132] **Replay recorded results answers in the verifiers, keeping the source-comparison checks live.**
  Review: Test
  User ruling 2026-11-28 ("Mix"): checks comparing the two results
  sources stay live; every other verifier calling the live API replays
  recorded answers.
  - Stays live: verify_sources main() (INV-3 feed vs archive).
  - To recordings: verify_pools reach pass, verify_periods
    periods_reconcile, verify_payouts categories_partition,
    verify_expiry calendar_matches_history / calendar_matches_real_draws,
    verify_coverage main().
  - Open: verify_pools' published-label drift check compares code with
    the live feed, not two sources; a recording can never detect drift.
  - The gate time is live waits (verify_pools alone makes 18 distinct
    requests); the memo-clear repeats hit the gate cache.
  A recording goes stale as the dump grows, so this needs a re-record
  command and a staleness check; LOTTO_GATE_FETCH_CACHE is the base.
  Check: time the gate before and after; the moved cases pass with
  results._post raising; a stale recording is reported, not scored.
  Decided by the user 2026-11-28: verify_pools' published-label drift
  check stays live (it compares the code with the live feed, so a saved
  answer could never see a change).
  Fixed 2026-12-04. results.py replays from the folder named by
  LOTTO_RESULTS_REPLAY (LOTTO-0019 INV-136): no request reaches the
  site except inside results.live(); a request the recording lacks, or
  any once the dump or archive changed, raises ReplayError, which no
  caller reads as an empty or unreachable source.
  tools/record_results.py records by running the five verifiers live
  into a new folder; --if-stale, --check, --where. local-CI.sh records
  when stale, replays the five, and re-records once if a replay lacks an
  answer. verify_sources and verify_pools' division-label reach stay
  live. Proof: with the network cut off below the cache, all five
  failed before; replayed, all five pass and verify_pools' 12 requests
  are all inside live(). Gate data block 64.9 s before, 32.0 s after
  with a fresh recording. verify_page::replay_answers_from_recording
  red under its three breaks, then green.
  Open: a stale recording makes the gate as slow as before for that run.
  Corrected 2026-12-22 (close-findings sweep): LOTTO-0133's memos had made
  verify_pools' live division check read the recording's draw list. It now
  clears them first; a replayed run sends three live list requests where it
  sent none.
  **Layman:** Most of the pre-publish checking time is spent waiting on the results website, so tests that do not compare the two results sources will use saved answers instead.
  Kind: perf.
  Source: review-tests-2026-11-28.

- ✅ [LOTTO-0133] **Fetch and parse each results source once per build.**
  Review: Codebase
  - results.py::draws is not memoised: 13 list POSTs per build. User
    ruling: memoise per build. LOTTO-0001 section 10's "not memoised" is
    a stated fact in a request-count model (blame: the original text), not
    a recorded decision, so amend section 10 and its totals with it. A
    (game, count) key gives 6; 3 needs check's rows served from the 400
    fetch — live step: is page 1 at size 50 a prefix of size 400.
  - backfill.py::payouts: an unpublished Daily page is refetched, with a
    1 s sleep, per winning line per refresh (memo in memory only; INV-90).
  - history.py::all_draws parses the archive JSON once per pool.
  - tickets.py: the dump is read and split three times per build; one
    shared loader also removes the three copied loops.
  - history.py::covered scans every draw per entry, and serve.py calls it
    twice per entry (comment there says once); bisect and reuse it.
  - serve.py::refresh: the build memos stay held between builds.
  Then measure whether parallel requests are worth it.
  Check: results.requests_made, cProfile of build_model and VmRSS before
  and after; the model byte-identical.
  Fixed 2026-12-05. history.feed_rows() reads each game's feed once per
  build, keeping the four fields read, and check.paying_combinations()
  takes its newest rows from it (live: each game's 50-row page was the
  first 50 rows of its 400-row page). history.archive_pools() parses the
  archive once and drops it once every pool is built. tickets.records()
  reads the dump once for load(), load_payouts() and
  newest_record_date(). backfill.payouts() holds each answer, empty
  included, for the build. covered() bisects, and build_model() reuses
  its dates for the periods. serve.refresh() clears every memo before
  the build and again before finish() or fail(). Proof, one real refresh
  before then after: list requests 13 to 3, all requests 37 to 27, dump
  reads 3 to 1, archive parses 7 to 1, no memo held after; the model
  byte-identical. Replayed: build CPU 0.47 s to 0.28 s, covered() 0.188
  s to 0.019 s, peak RSS 35.1 to 35.7 MB (the dump's records held for
  the build). verify_payouts::daily_priced_from_its_page red (an
  unpublished page fetched twice in one build), then green;
  verify_page::refresh_refetches red under new breaks feed_kept and
  memos_held_after. Parallel requests measured live: the 24 detail
  requests took 28.7 s one at a time, 8.0 s four at a time; building it
  is put to the user.
  **Layman:** Each refresh downloads and reads the same results several times over, and doing it once makes refreshing faster and less likely to fail.
  Kind: optimize.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0134] **Cut the tray's and watcher's idle wakeups.**
  Review: Codebase
  - tray.py::quit_on_signals: a 250 ms wake timer all session; use
    signal.set_wakeup_fd with a QSocketNotifier (INV-99 must stay green).
  - watch_sms.py tick: the 2 s timer keeps firing after catch-up; stop it
    and re-arm on reconnect (--once still needs it). Name the interval
    once, since discovery_settled's "still * 2" depends on it.
  - tray.py::sync re-sets the icon and tooltip every 5 s unchanged.
  - tray.py::check_expiring_tickets parses the whole dump on the GUI
    thread; run it through run_async.
  - tray.py::check_new_tickets: a new ticket triggers a full results
    refetch; measure before choosing a re-score-only route (INV-37).
  Check: `perf stat -e sched:sched_wakeup` on an idle tray and watcher,
  before and after; tray_signal_reaps_children stays green.
  Note 2026-11-28 (LOTTO-0120, LOTTO-0121): the watcher's tick now also
  sends the paced history requests (Watch.send_some) and writes held
  replies (Watch.flush) while a catch-up runs, and Watch.on_failure
  re-runs a catch-up by setting the waiting phase. Stopping the tick
  after catch-up must re-arm it in both cases. verify_watch's
  history_requests_are_paced and signal_write_failure_is_caught hold it.
  Fixed 2026-12-05. tray.quit_on_signals() wakes through
  signal.set_wakeup_fd and a QSocketNotifier instead of a 250 ms timer.
  sync() sets the icon and tooltip only when the running state changes.
  watch_sms.run()'s tick (now TICK_S, which discovery_settled uses)
  stops once listening; wait_again() re-arms it, so a daemon going away
  and a failed signal-path write both restart it. Idle wakeups, context
  switches a second over 30 s on test copies: tray 4.03 to 0.23, watcher
  0.53 to 0.03 (live before: tray 4.92, watcher 0.60; perf's sched
  tracepoints need root, so /proc counts).
  verify_watch::idle_watcher_stops_its_timer red on HEAD (tick never
  stops, never re-armed), green after; with arm() removed from
  wait_again() it goes red on both re-arm checks.
  tray_signal_reaps_children now pushes the state poll past its
  deadline, so only the wake can end the tray; --break signal_not_woken
  goes red. Not changed, measured: check_expiring_tickets takes 17 ms
  once a day (570 tickets), so it stays on the GUI thread as LOTTO-0034
  section 10 records; a new ticket's refresh costs 27 requests and 0.19
  s CPU replayed, about once every two days (15 records in 30 days), so
  no re-score-only route (it would hold results between builds, which
  LOTTO-0133 chose not to).
  **Layman:** The tray and message reader wake the computer several times a second while doing nothing, and this lets them sleep.
  Kind: perf.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0135] **Measure and trim the page's repeated script and paint work.**
  Review: Codebase
  - page.py script: data-label is set on every cell of every card table on
    each load.
  - page.py CSS: a two-gradient mask on every card row in narrow windows;
    a double drop-shadow over the slips during the punch animation; a
    backdrop blur on the sticky header redone each scroll frame.
  None is measured and none runs on an idle page, so measure first and
  fix only what shows.
  Check: a browser performance profile (headless) of load and scroll,
  before and after.
  Fixed 2026-12-05. Measured in headless Chrome with the CPU slowed 4x,
  the real page, at 1400 and 400 px. Only one suspect showed: between
  36rem and 90rem every card row was masked to cut its notches, and
  scroll raster work fell 2,869 to 659 ms (slow frames 18 to 7, p95 33
  to 17 ms) once the notches became two discs in the page colour on a
  row :before, with overflow:hidden keeping the rounded corners the mask
  gave. Screenshots at seven scroll points per tab: 400 px identical;
  1000 and 1400 px the same shapes, only text anti-aliasing inside cards
  differs. Left alone, measured: the label script is 16 ms once per load
  (4x slowed); the header blur showed no repeatable cost; making the
  slips' drop-shadow its own layer saved about 90 ms of raster once per
  opening for a permanent extra layer.
  **Layman:** The page does some drawing and set-up work again and again that may slow scrolling on a slow machine.
  Kind: optimize.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0136] **Let the browser keep the page's font and theme styles between loads.**
  Review: Codebase
  - page.py / serve.py::do_GET: the base64 font and all theme CSS are
    re-sent and re-decoded on every GET under no-store. INV-21, INV-87
    and INV-96 require the inline, no-store form today, so a cacheable
    static route or a font subset is a contract change. 
  Check: `curl -s http://127.0.0.1:4322/ | wc -c` before and after.
  Decided by the user 2026-12-05: the browser may keep the font and
  theme styles between loads. INV-21, INV-87 and INV-96 change with it.
  Shipped 2026-12-23: serve.py answers GET /style.css, which the browser
  keeps until its content changes; the page stays no-store. In Chrome a
  second visit fetched only the page. Contract:
  docs/specs/LOTTO-0002-local-web-page.md INV-143 and
  docs/specs/LOTTO-0014-http-surface-and-security.md INV-21.
  **Layman:** Every time the page opens it re-sends its whole typeface and colour styles, and stopping that needs a design decision first.
  Kind: optimize.
  Source: review-code-2026-11-28.
  Priority: 4 — wasted work on each page load, little effect on one local reader.

- ✅ [LOTTO-0137] **Give watch_sms.py's run loop a typed state object and clear names.**
  Review: Debt
  - watch_sms.py::run: about 200 lines of nested closures sharing an
    untyped state dict; started, water and known are missing from its
    initial literal, so an early read raises KeyError. Use a small class
    with every field initialised.
  - watch_sms.py::pull_targets: the high_water parameter shadows the
    module function high_water().
  - watch_sms.py::Watch.accept reads as a pure filter but updates
    self.threads.
  - watch_sms.py catches SystemExit with no stated reason; drop it or say
    why.
  Do after the watcher fixes and idle-tick work, which touch the same
  loop.
  Check: verify_watch green; a fresh state object holds every key before
  begin_catchup.
  Fixed 2026-12-05. run()'s state is watch_sms.RunState, a class with
  __slots__ that sets every field when made; on HEAD the dict literal
  lacked started, water and known (KeyError on a fresh state).
  pull_targets()'s parameter is newest_held, no longer shadowing
  high_water(). Watch.accept is accept_and_note_thread. The SystemExit
  catches are gone: conversations_iface() raises RuntimeError since
  LOTTO-0050, and nothing else connect() reaches calls sys.exit.
  verify_watch::run_state_is_complete passes, and fails with a field's
  starting value removed; the 23 cases that drive the real run() still
  pass.
  **Layman:** The message reader's main loop is hard to follow and change safely, and this tidies it without changing what it does.
  Kind: refactor.
  Source: review-readability-2026-11-28.

- ✅ [LOTTO-0138] **Remove duplicated tables and rules from the scoring code.**
  Review: Debt
  - check.py __main__: the category print tuple and CATEGORY_NOTE are two
    hand-kept lists.
  - check.py::buildable_labels and retired_divisions write the (hits,
    special) domain twice.
  - The price-era rule ("sizekhaya" if bought after HANDOVER) is written
    in tickets.py and twice in serve.py; one tickets.era() helper.
  - backfill.py::parse_page: slug=None silently turns off the SHAPE
    guard; make it required.
  - check.py::_struct says nothing; rename (serve.refresh clears it).
  - check.py::amount has no production caller (only verify_pools); fold
    into priced() or mark it as the test seam.
  - check.py __main__ loads the dump by a relative default, not
    paths.DUMP.
  Check: verify_pools, verify_periods and verify_sources green; adding a
  category to CATEGORY_NOTE alone prints it; totals unchanged.
  **Layman:** Some scoring rules are written out in several places that must be kept in step by hand, and this keeps one copy of each.
  Kind: refactor.
  Source: review-readability-2026-11-28.

- ✅ [LOTTO-0139] **Remove copied values and private cross-calls from page.py and serve.py.**
  Review: Debt
  - page.py game colours are written twice (literal backgrounds and
    --g/--gs); keep verify_page's .ball rule check working.
  - page.py::_sorted_table callers hand-copy the default sort index 5,
    which must track "Draw" in WIN_COLUMNS; derive it once.
  - page.py: the empty-state sentence is built twice.
  - page.py::_spend_section's w means won totals, elsewhere one win.
  - page.py: a backslash-newline inside a CSS string reads like "\n".
  - serve.py::build_model: about 190 lines; spend totals computed in two
    places with no cross-pointer.
  - serve.py::accept_target calls page._waiting and page._long_date,
    whose names say private; _waiting decides what /accept allows.
  - serve.py::BODY_KEYS covers only the /settings body.
  Check: verify_page green and the rendered HTML byte-identical against
  the fixture model.
  **Layman:** The page and server code repeat a few values by hand and reach into each other's private parts, and this tidies that.
  Kind: refactor.
  Source: review-readability-2026-11-28.

- ✅ [LOTTO-0140] **Name the tray's menu labels once and import the dump path from paths.**
  Review: Debt
  - tray.py menu labels are hand-copied literals, and _end can restore an
    old text; verify_watch scrapes them, so update its anchors in the
    same edit.
  - tray.py imports watch_sms only for DUMP, which is paths.DUMP;
    verify_paths sets watch_sms.DUMP before importing tray, so check it
    first.
  Check: verify_watch's notice-vs-menu case and verify_paths green.
  Fixed 2026-12-05. tray.py names each menu label once as a *_LABEL
  constant; _begin() takes the busy label and _end() puts back the text
  the item had, so no copy can go stale. dump_size() reads paths.DUMP and
  tray.py no longer imports watch_sms; no verifier steered the tray
  through watch_sms.DUMP. verify_watch::notice_names_a_live_action failed
  on the new tray (scraped nothing), passes once its scrape resolves the
  constants, and still fails on a notice naming a disabled item.
  verify_paths 8 of 8.
  **Layman:** The tray's menu wording is typed out in several places, and this keeps one copy.
  Kind: refactor.
  Source: review-readability-2026-11-28.

- ✅ [LOTTO-0141] **Tidy tools/demo_page.py and write its page as UTF-8.**
  Review: Debt
  - tools/demo_page.py writes the page with no encoding (review-code).
  - tools/demo_page.py::entry takes eight positional arguments; its
    letters L, P, D say nothing; each ticket carries two different bought
    dates; fixture_model's origin in verify_page is unstated.
  Check: run it under LC_ALL=C with non-ASCII text (red, then green); the
  demo page's tickets show one date each; output otherwise unchanged.
  Fixed 2026-12-05. demo_page.py writes UTF-8: on HEAD, LC_ALL=C with
  PYTHONUTF8=0 and PYTHONCOERCECLOCALE=0 raised UnicodeEncodeError (the
  page holds a section sign); now it writes, identical to a UTF-8 run.
  entry() takes keyword arguments, the boards are LOTTO_BOARDS,
  POWERBALL_BOARDS and DAILY_BOARDS, a ticket() helper gives each ticket
  the one bought date its entries show (start stays its first draw), and
  fixture_model()'s origin is stated. The page is byte-identical to
  HEAD's.
  **Layman:** The screenshot page generator is awkward to read and writes its file in whatever text encoding the computer uses.
  Kind: refactor.
  Source: review-readability-2026-11-28.

- ✅ [LOTTO-0142] **Add type hints to the public functions of tickets.py and serve.py.**
  Review: Debt
  - tickets.py and serve.py public functions lack the type hints
    python.md asks for (android_entry.py is in the Android item).
    ruff.toml selects only E4, E7, E9 and F, so nothing checks hints;
    decide whether to enable ANN for these files.
  Check: `ruff check --select ANN` on both files goes from findings to
  clean; pyright and mypy stay green.
  **Layman:** Some code lacks the labels that say what kind of values a function takes and returns.
  Kind: refactor.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0143] **Correct the stale comments and docstrings in the scoring modules.**
  Review: Document
  - check.py: "ONE pool selector" (history.all_draws filters too); "Both
    are cached" (only payout pages are on disk); several comments say
    amount() where priced() is meant, and "name LOTTO-0029 fixes" reads as
    a planned rename; archive_divisions' no-special-ball assumption is
    unstated. LOTTO-0009 section 4.5 names amount() too (review-code).
  - backfill.py: the module docstring says prize amounts are not scraped
    here; "other five pools" (SLUGS holds seven).
  - expiry.py: "seven irregularities: five ... and one" adds to six.
  - tickets.py: the divisions sentence belongs to check.py; "Both go
    through rows()" is wrong; "section 4.1" names no document; "7 picks"
    where the branch takes more than six; the rebrand table list is stale.
  - results.py: the ATTEMPTS-0 comment names an error that is not raised.
  Check: check-doc-facts on the edited files; each claim re-read against
  the code.
  **Layman:** Notes inside the scoring code say things that are no longer true.
  Kind: doc-fix.
  Source: review-readability-2026-11-28.

- ✅ [LOTTO-0144] **Correct the stale comments and docstrings in page.py and serve.py.**
  Review: Document
  - page.py: "two POSTs" (there are three); browser storage holds more
    than the theme name (also check INV-63's "one browser key"); the JS
    string is an undocumented %-template; "every rule reads a variable"
    (game colours are fixed hex); a comment quotes old notice wording;
    several comments explain a rule through the bug it replaced.
  - serve.py: entry_reason and history.scorable must change together and
    neither says so; _body_read is also true after a 400 or 413; the
    caches refresh() clears carry no back-pointer, and "the three" are
    five; a comment tells an old bug's history.
  Check: check-doc-facts on the edited files; each claim re-read against
  the code.
  **Layman:** Notes inside the page and server code say things that are no longer true.
  Kind: doc-fix.
  Source: review-readability-2026-11-28.

- ✅ [LOTTO-0145] **Correct the stale comments in the app shells and the SMS watcher.**
  Review: Document
  - supervise.py: check_due says aware datetimes (clock.now is naive); the
    module docstring says no state and misses an import; "tables below"
    are above; "those four" invariants are six; "three callers" of
    read_settings are four (also review-code).
  - tray.py: "four details" are not named; the main() comment is a long
    history and is false (fix with LOTTO-0118).
  - android_entry.py::WIFI_INTERVAL_S is a second hand-kept list of the
    WIFI_REFRESH keys; say so at both, or assert they match.
  - watch_sms.py: append_new's comment narrates history; the cold fill is
    given as ten minutes, about twelve, and a 1200 s cap — name it once.
  Check: check-doc-facts on the edited files.
  **Layman:** Notes inside the tray, start-up and message-reader code say things that are no longer true.
  Kind: doc-fix.
  Source: review-readability-2026-11-28.

- ✅ [LOTTO-0146] **Correct the gate, CI and packaging comments.**
  Review: Document
  - .github/workflows/ci.yml: a stale "five checks" count, though the same
    file says no count is kept (both reviews); the PySide6 comment misses
    verify_paths' tray import.
  - local-CI.sh: the header and --help say four local-only checks; "the
    cheapest of the nine" has no referent; --help's sed range is tied by
    hand to the header; dated history sits before live rules.
  - packaging/Containerfile: a broken comment sentence, and "the versions
    the checkout was released with" says not where (it pins PySide6 while
    ci.yml does not).
  - tools/build_appimage.sh repeats the base image tag.
  Drop counts that change rather than re-taking them.
  Check: check-doc-facts; `./local-CI.sh --help` prints the whole option
  block.
  **Layman:** Comments in the pre-publish checks and packaging files give wrong counts and old history.
  Kind: doc-fix.
  Source: review-readability-2026-11-28, review-code-2026-11-28.

- ✅ [LOTTO-0147] **Bring the specs up to date with the shipped code.**
  Review: Document
  - LOTTO-0013 section 4.3 says open_on_start defaults true (False since
    LOTTO-0095); its section 4.2 sketch mints the token before Popen, the
    code deliberately after.
  - LOTTO-0034 section 4.6 lists three FAULT_NOTICES; there are five.
  - LOTTO-0014 INV-14 and LOTTO-0002 section 4.7 say two booleans;
    wifi_refresh is a checked string (write the table's own key).
  - LOTTO-0014: record the accepted threat of the open desktop GET /
    (any local process can read the token and the page), which INV-123
    chose and sections 9 and 10 only imply.
  - LOTTO-0002's memory section says the rendered HTML is held.
  Check: check-doc-facts on each spec; every amended INV keeps its "what
  checks this" row true.
  **Layman:** Some design documents describe older behaviour than the app now has.
  Kind: doc-fix.
  Source: review-code-2026-11-28.

- ✅ [LOTTO-0148] **Make two README sentences exact.**
  Review: Document
  - README.md re-buy warning: "two draws before your last one"; the rule
    is two draws or fewer left (LOTTO-0034 section 3.1, WARN_AT).
  - README.md server address: "refuses any request that does not name
    that address"; localhost on the same port is accepted by design
    (LOTTO-0014 section 4.1).
  Check: each sentence re-read against its spec section; check-doc-facts.
  **Layman:** Two sentences in the guide describe the warning time and the server address slightly wrongly.
  Kind: doc-fix.
  Source: verify-delivery-2026-11-28.

- ✅ [LOTTO-0149] **Say in CLAUDE.md that review records stay on this machine.**
  Review: Document
  - CLAUDE.md working conventions: "Every review-code sweep leaves a
    record file in docs/reviews/" must say the records are local only
    (.gitignore since 2026-11-28).
  - CLAUDE.md commands: "the one verify_page.py case that starts" the tray
    misses verify_paths' tray import (review-code).
  - CLAUDE.md "It gates COMMITTED changes": re-read once LOTTO-0109 lands.
  Check: check-doc-facts on CLAUDE.md.
  **Layman:** The project's instructions still say review records are kept in the public folder, and this says they stay local.
  Kind: doc-fix.
  Source: user-request-2026-11-28.

- ✅ [LOTTO-0150] **Remove the older review records from the public repository.**
  Review: Document
  - docs/reviews/: the records committed before 2026-11-28 are still
    tracked. `git rm --cached` each (local copies stay); new ones are
    already ignored.
  - .gitignore: drop "Records committed before that date are still
    tracked until removed" once done.
  - Links into docs/reviews/ from tracked files: CLAUDE.md (LOTTO-0149),
    shipped ROADMAP item notes and a released CHANGELOG entry. Those two
    are frozen records and keep their path, now naming a local record.
  Check: `git ls-files docs/reviews` prints nothing; the files still
  exist on disk; verify_privacy --require-content passes.
  Decided by the user 2026-11-28: shipped ROADMAP notes and the released
  CHANGELOG entry that name docs/reviews/ files stay as written
  (history); only live documents are fixed (LOTTO-0149).
  **Layman:** Old review notes are still published on GitHub, and this takes them off while keeping your local copies.
  Kind: doc-fix.
  Source: user-request-2026-11-28.

- ✅ [LOTTO-0151] **Fix the Android app's permission, refresh-clock and shutdown bugs.**
  Review: Codebase

  - MainActivity.kt::onRequestPermissionsResult: any result with SMS
    allowed opens a fresh server and download, ignoring metered networks
    (INV-130). Open fresh only when READ_SMS was just granted.
  - android_entry.py::resume never clears the re-buy pause that the
    phone notice says reopening clears.
  - android_entry.py: time.monotonic stops in suspend, so Wi-Fi refresh
    intervals run long on a sleeping phone.
  - android_entry.py: _running is shared by two executors without a lock.
  - MainActivity.kt: the in-app URL check ignores the port; ACTION_VIEW
    has no ActivityNotFoundException catch.
  - android_entry.py::since_ms rereads the whole inbox when no recent
    ticket exists (section 4.2 promises a day's worth).
  - build.gradle.kts versionCode collides once a part reaches 100.
  - android_entry.py public functions lack type hints.
  Check: verifier cases for the Python halves; Kotlin unit tests or a
  read-through for the rest.
  Decided by the user 2026-12-05: fix these now; the release steps stay
  paused.
  Built 2026-12-23; waits for the APK build to compile the Kotlin.
  Contract: docs/specs/LOTTO-0106-android-app.md INV-129, INV-130,
  INV-142.
  Shipped 2026-12-23: the APK builds with these changes. The Kotlin has
  no test and was not run on a phone.
  **Layman:** Several bugs in the paused phone app, to fix before it is ever released.
  Kind: fix.
  Source: review-code-2026-11-28.
  Priority: 3 — real faults, but in an app that is not released.

- ✅ [LOTTO-0152] **Tighten the APK build and its checks.**
  Review: Test

  - tools/verify_apk.py data check matches exact basenames, so a renamed
    copy of a data file passes (INV-124).
  - tools/verify_apk.py permission check reads only
    "uses-permission:" lines; confirm whether aapt2 prints a
    uses-permission-sdk-23 form (needs a built APK).
  - tools/build_apk.sh mounts the whole tree, real data included, into a
    networked build container; stage only the listed sources.
  - build.gradle.kts pythonSources: nothing checks it covers
    android_entry.py's imports (review-readability).
  Check: an APK carrying a renamed data file fails verify_apk; a fake
  import missing from the list fails the new check.
  Decided by the user 2026-12-05: fix these now; the release steps stay
  paused.
  Shipped 2026-12-23: the APK built from the staged copy passes
  tools/verify_apk.py. Contract: docs/specs/LOTTO-0106-android-app.md
  INV-124, INV-125.
  **Layman:** The phone app's build and its safety checks have gaps that could let a private file into the app package.
  Kind: audit-fix.
  Source: review-tests-2026-11-28, review-code-2026-11-28.
  Priority: 2 — every build hands the real data folder to a networked container, and the check meant to catch a leaked file misses a renamed one.

- ✅ [LOTTO-0153] **Correct the Android spec and comments.**
  Review: Document

  - LOTTO-0106 section 3 says the phone's re-buy notice names the game
    and date; section 4.6, INV-132 and the code say REMINDER. Section 4.1
    says Kotlin stops the server; it never does.
  - build.gradle.kts: versionNumber reads like versionText; the 0-99
    limit is unstated.
  - res/xml backup rules repeat five exclusions three times with no
    cross-reference; Notices.kt creates the channel before the permission
    check and replaces same-text notices, both unstated;
    MainActivity.kt's resumed == null means two things.
  Check: check-doc-facts on LOTTO-0106.
  Decided by the user 2026-12-05: fix these now; the release steps stay
  paused.
  Shipped 2026-12-23 with LOTTO-0151's commit.
  **Layman:** The phone app's design notes and code comments say a few things that are not true.
  Kind: doc-fix.
  Source: review-code-2026-11-28, review-readability-2026-11-28.
  Priority: 3 — false text that would mislead the next change.

- ✅ [LOTTO-0154] **Decide what to do about real SMS content already in the public git history.**
  Found 2026-11-28 by running the new per-commit privacy scan over all
  history: python3 tools/verify_privacy.py --require-content --commits HEAD
  reports matches in five commits from 2026-08-01 to 2026-08-19, every one
  already on origin (a public repository). Four hold dump lines (board,
  date, header) in tickets.py, the LOTTO-0001 spec and verify_watch.py,
  plus one commit message; one holds three reference-shaped strings in
  verify_payouts.py. The tree was scrubbed later (a8d545a, eaabfd3); the
  history was not. Fixing it means rewriting history and force-pushing,
  which is the user's call. Not scheduled until they decide.
  User ruling 2026-11-28: rewrite the history, in its own session after
  the review-fix sessions (after session 18's push). Back up first; the
  rewrite replaces the remote history, including the
  claude/eloquent-allen-4dhhz5 branch.
  Rewritten 2026-12-23 with git filter-repo, the user approving the
  force-push. Four commits' files and one commit message changed; every
  tip and release tree is identical. The scan over all rewritten history
  reports 0 leaks. Commit hashes quoted in the documents were moved to
  their new values. Still open: GitHub's read-only refs/pull/1/head keeps
  the old history, and only GitHub Support can remove it.
  Closed 2026-12-23 by the user, accepting what is left: GitHub still
  serves pull request 1's old commits by number, and Support is not needed.
  A scan of the backup found board or purchase details of four messages in
  them, and no real reference, account number or balance.
  To stop new leaks, verify_privacy.py now also matches payouts, account
  numbers, balances and the dump's record header, which passed before when
  the reference was scrubbed. Red then green:
  verify_hooks::bank_line_without_reference_found.
  **Layman:** Old versions of a few files on GitHub still hold copies of real lottery messages, even though today's files are clean.
  Kind: security.
  Source: LOTTO-0109-history-scan-2026-11-28.

- 🚫 [LOTTO-0155] **Ask the results site for prize tables a few at a time.**
  From LOTTO-0133's measurement: a refresh's 24 getIssueDrawResultDetail
  requests took 28.7 s one at a time and 8.0 s four at a time, live
  (2026-12-05), and are now most of a build's wait. Decided by the user
  2026-12-05: plan it, at most 4 at once. Keep results._post_live's retry
  and backoff per request; the memo, requests_made and the replay mode
  must stay correct under threads.
  Check: wall time of one refresh before and after; the model
  byte-identical; verify_page's transport cases still red under their
  breaks.
  Dropped by the user 2026-12-22: since LOTTO-0156 settled draws' prize
  tables are kept, so a refresh makes 9 requests, not 30 (56 s to 19 s), and
  parallel requests would save only a few seconds more.
  **Layman:** A refresh spends most of its time waiting for prize tables one by one, and asking for four at a time makes it about 20 seconds faster.
  Kind: optimize.
  Source: user-decision-2026-12-05.

- ✅ [LOTTO-0159] **Keep the phone page clear of the system bars.**
  Seen on the user's phone (Android 15), page scrolled to its top: the
  title bar covers the page's own header, and the navigation bar covers
  its last lines. An app targeting Android 15 or newer is drawn edge to
  edge, and MainActivity put the bare WebView in the window with no
  allowance for the bars.
  Check: a screenshot at scroll top shows the whole Refresh button, and
  one at scroll end shows the last line above the navigation bar.
  Fixed 2026-12-22: MainActivity puts the WebView in a FrameLayout with
  fitsSystemWindows. Checked on the user's phone by screenshot: at scroll top
  the whole Refresh button shows, and at scroll end the last line sits above
  the navigation bar.
  **Layman:** On the phone the Refresh button is half hidden behind the title bar, and the bottom of the page runs under the navigation buttons.
  Kind: fix.
  Source: user-report-2026-12-22.

- ✅ [LOTTO-0160] **Show how far a check or build has got in the machine queue.**
  local-CI.sh, build_appimage.sh and build_apk.sh report their steps to
  `quiet-machine tasks` where that tool exists. Checked 2026-12-23 with every
  command stubbed: the full lane and the --ci lane each count up to the
  total they announce. The two build scripts were syntax-checked, not run.
  **Layman:** The list of running jobs now shows how many steps of this project's check or build are finished.
  Kind: chore.
  Source: user-ruling-2026-12-23.

- ✅ [LOTTO-0161] **Allowing SMS again while the phone app is checking must not run two checks at once.**
  android_entry.start_server() replaces the running server without waiting
  for its build. When a dump already exists and SMS was revoked and is
  allowed again during that build, two builds run side by side: the first
  can clear results.py's, history.py's and check.py's memos under the
  second, and if it ends last it saves a model lacking the new tickets.
  Check: a case where the replaced state's build is held open; the new
  build must start after it ends, and the saved model must be the new one.
  Shipped 2026-12-23: the new server's build waits for the replaced
  one's to end. Contract: docs/specs/LOTTO-0106-android-app.md INV-144.
  **Layman:** If you turn the phone app's SMS permission off and on again at the wrong moment, it could briefly show an older list of tickets.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 4 — a narrow window in an app that is not released.

- ✅ [LOTTO-0162] **Settings and start-at-login must show and do what was saved.**
  Shipped 2026-12-24. Contract: docs/specs/LOTTO-0002-local-web-page.md
  INV-145 and docs/specs/LOTTO-0015-linux-appimage.md s4.4.
  **Layman:** The settings switches always show what is saved, and start-at-login keeps working after an update.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 2 — set by the review's calibrated severity.

- ✅ [LOTTO-0163] **Amounts, ball numbers and the Paid stamp must be readable in every theme.**
  Shipped 2026-12-24. Checked by calculation, not in a browser: the
  balls' shine is now a small spot near the top edge.
  **Layman:** Win amounts, ball numbers and the Paid stamp are readable in every colour theme.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 2 — set by the review's calibrated severity.

- ✅ [LOTTO-0164] **The page's messages must say what is true.**
  Shipped 2026-12-24. The Overview also says when it does not know
  whether to buy again. Contract: LOTTO-0002 INV-146.
  **Layman:** Refresh waits for a check already running and says plainly what went wrong.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- ✅ [LOTTO-0165] **The page's server must handle its edge cases.**
  Shipped 2026-12-24. Request framing, a refresh that cannot start, and
  the stylesheet's cross-origin header.
  **Layman:** A damaged file of older results is named, instead of blaming the results site.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- ✅ [LOTTO-0166] **A ticket that arrives during a build must reach the page.**
  Shipped 2026-12-24. It also gets its re-buy check that day.
  Contract: INV-150, INV-151.
  **Layman:** A ticket that arrives while the page is updating now appears on it.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 2 — set by the review's calibrated severity.

- ✅ [LOTTO-0167] **The tray's messages must match what happened, and Quit must quit.**
  Shipped 2026-12-24. Contract: INV-152, INV-153.
  **Layman:** The tray says if ticket collection stops, and Quit no longer waits for a download.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- ✅ [LOTTO-0168] **The tray must survive bad settings, broken replies and a proxy.**
  Shipped 2026-12-24. Contract: INV-154.
  **Layman:** A damaged settings file or a network proxy no longer stops the tray.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- ✅ [LOTTO-0169] **One odd text message must never stop the app.**
  Shipped 2026-12-24. A Lotto board over 20 numbers is not checkable; an
  impossible amount, ball or start date is refused and reported.
  The limits are the session's choice while the user was away.
  Contract: docs/specs/LOTTO-0001-lottery-ticket-tracker.md INV-155.
  **Layman:** One odd or damaged text message can no longer stop the app.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 1 — set by the review's calibrated severity.

- ✅ [LOTTO-0170] **An import must never lose messages.**
  Shipped 2026-12-24. A cable import merges (the session's choice while
  the user was away). Contract: INV-160, INV-161. Not run against a real
  phone.
  **Layman:** An interrupted import picks up where it left off, and importing by cable never drops messages you already have.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 1 — set by the review's calibrated severity.

- ✅ [LOTTO-0171] **Only the user's own account may read the saved messages.**
  Shipped 2026-12-24. An existing file is closed at the next app start.
  Contract: INV-162.
  **Layman:** Other accounts on your computer can no longer read your saved messages.
  Kind: security.
  Source: review-code-2026-12-23.
  Priority: 2 — set by the review's calibrated severity.

- ✅ [LOTTO-0172] **A ticket must never be judged on a draw it did not enter, nor called a loss unread.**
  Shipped 2026-12-24. A year page with an unreadable row leaves the held
  archive alone (the session's choice), and fetching older results works
  on 1 January. Contract: INV-165, INV-166, INV-167.
  **Layman:** A ticket whose numbers or draw could not be read now says not checkable.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 2 — set by the review's calibrated severity.

- ✅ [LOTTO-0173] **Prizes and the bank comparison must count only what is final and comparable.**
  Shipped 2026-12-24. A rebuild on the real data moved no figure.
  **Layman:** A prize is stored only once it is final, and unpaid wins no longer distort the bank totals.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- ✅ [LOTTO-0174] **The checks before publishing must read everything and fail when broken.**
  Shipped 2026-12-24. A code push from a folder with uncommitted changes
  is refused (the session's choice), and the build containers see tracked
  files only. tools/build_appimage.sh has not been run since: build and
  run verify_appimage.py before the next release.
  **Layman:** The checks before anything is published now read more and cannot pass by accident.
  Kind: security.
  Source: review-code-2026-12-23.
  Priority: 2 — set by the review's calibrated severity.

- ✅ [LOTTO-0175] **The app must pick the device that holds the messages.**
  Shipped 2026-12-24.
  **Layman:** With a tablet or second PC connected, the app picks the device that holds your messages.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- ✅ [LOTTO-0176] **The phone app must show today's answer and lose no reminder.**
  Built 2026-12-24; waits for a test build to compile the Kotlin.
  Contract: docs/specs/LOTTO-0106-android-app.md INV-180 to INV-183.
  Shipped 2026-12-24: the test build compiles the Kotlin and passes
  tools/verify_apk.py. Not run on a phone.
  **Layman:** The phone app shows the right day's answer and no longer loses a buy-again reminder.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- ✅ [LOTTO-0177] **The tray must recognise its own server.**
  Shipped 2026-12-24. Contract: INV-168.
  **Layman:** The tray no longer mistakes another program for its own page.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- ✅ [LOTTO-0178] **Tests that could not fail must be able to.**
  Shipped 2026-12-24. Each was proved by breaking the guarded code.
  **Layman:** The project's own checks now catch mistakes they used to miss.
  Kind: test.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- 📋 [LOTTO-0179] **A ticket with no result yet must not read as won nothing.**
  The entries table shows Won R0.00 for an entry with no draw covered, and
  the spend section compares it. LOTTO-0002 s4.1 prescribes the zero, so
  the spec changes with the code. Recommended: yes, say "no result yet".
  Waiting-on: user (should it say "no result yet"?, 2026-12-23)
  **Layman:** A new ticket shows R0.00 won before any draw has been checked, which looks like a loss.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 2 — set by the review's calibrated severity.

- 📋 [LOTTO-0180] **Every entry should show the numbers chosen.**
  Recommended: add a "Your numbers" column; drawn numbers for entries that
  did not win need new model data, or a corrected README.
  Waiting-on: user (add the column?, 2026-12-23)
  **Layman:** The All entries table does not show your numbers, though the README says it does.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- 📋 [LOTTO-0181] **The phone may use mobile data when its page holds no ticket.**
  INV-130 forbids a rebuild on mobile data. Recommended: allow it when the
  shown page has no ticket and messages were just read.
  Waiting-on: user (may it use mobile data then?, 2026-12-23)
  **Layman:** On mobile data a new phone install stays empty after you allow SMS.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- 📋 [LOTTO-0182] **The phone app must remember its colour theme.**
  The page's address changes at every start, so the browser store is lost.
  Recommended: keep the theme in the app's settings file; INV-63 changes.
  Waiting-on: user (store the theme there?, 2026-12-23)
  **Layman:** The phone app forgets your colour theme each time it restarts.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- 📋 [LOTTO-0183] **Check the results site's undrawn, short and old pages against the new refusals.**
  Run Fetch older results once: a past year page with one unreadable row
  now refuses every time. Also look at how a listed but undrawn row reads
  (backfill.py), and whether a short feed page can end the read early
  (history.py).
  Looked 2026-12-24 04:21, into a throwaway folder: Fetch older results
  completed for every game and year, and every draw already held matched.
  No listed row lacked a link, a ball list or numbers, so the site does
  not list undrawn draws; a linked past row with no numbers can count as
  unread in backfill.parse_page(). Still open: that change, and the short
  feed page (history.py).
  **Layman:** One look at the live results site is needed to be sure fetching older results still works.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- 📋 [LOTTO-0184] **One purchase message received twice must count once.**
  serve.py joins wins to tickets by reference, so two tickets with one
  reference each show both wins. No repeat exists in the real messages.
  **Layman:** If the bank sent the same purchase text twice, its win would show twice.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 4 — set by the review's calibrated severity.

- ✅ [LOTTO-0185] **One message holding many large boards needs a total limit.**
  The limit is 20 numbers per board (INV-67); nothing
  limits the boards one message expands to.
  Shipped 2026-12-24: the first line and the lines one ticket expands to
  are bounded (tickets.py, INV-67).
  **Layman:** A made-up text with dozens of big boards could still use a lot of memory.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 4 — set by the review's calibrated severity.

- 📋 [LOTTO-0186] **A phone that drops off Wi-Fi during an import must not count as finished.**
  KDE Connect stays up, so the catch-up ends and saves its mark. Stated in
  docs/specs/LOTTO-0003-live-sms-watch.md.
  **Layman:** If the phone loses Wi-Fi during an import, some older tickets could be missed.
  Kind: fix.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- 📋 [LOTTO-0187] **Small white text on two ticket cards must be readable.**
  Calculated at about 3.99:1 and 4.46:1 in the lightest corner; 4.5:1 is
  the floor.
  **Layman:** The small line on the Daily Lotto and PowerBall cards is slightly too faint in one corner.
  Kind: accessibility.
  Source: review-code-2026-12-23.
  Priority: 4 — set by the review's calibrated severity.

- 📋 [LOTTO-0188] **Finish the test review and run the readability review.**
  Not reviewed on 2026-12-23: the page content and tray cases of
  verify_page.py, verify_watch.py, verify_senders.py, verify_expiry.py,
  verify_boards.py, verify_coverage.py, verify_sources.py. review-readability
  has not run. The fixes LOTTO-0162 to LOTTO-0178 had no second reader.
  **Layman:** Part of the project's checks and its readability have not been reviewed yet.
  Kind: test.
  Source: review-code-2026-12-23.
  Priority: 3 — set by the review's calibrated severity.

- ✅ [LOTTO-0189] **A long message thread must be read to its end.**
  watch_sms.py asks each thread once for 200 messages, then marks it
  collected. Also: --once reports success while the list still grows, the
  saved mark reaches the disk before the messages do, and a failed print
  can leave the watcher collecting nothing.
  Shipped 2026-12-24. Contract: docs/specs/LOTTO-0003-live-sms-watch.md
  INV-190. Not run against a phone: that a request stops at 200 messages
  is from knowledge of KDE Connect, not measured here.
  **Layman:** If the bank's message thread is very long, a first import over Wi-Fi could miss the oldest tickets.
  Kind: fix.
  Source: review-code-2026-12-24.
  Priority: 2 — older tickets could be missed silently on a first import.

- ✅ [LOTTO-0190] **A cable import must not count a ticket twice.**
  tools/import_adb.py carries over a record the new stream holds in full,
  and repeats within the phone's own list are kept.
  Shipped 2026-12-24. A message the watcher collects whole after a cut
  import stays beside the cut copy until the next cable import.
  **Layman:** A message cut short by an earlier cable import could be kept beside its whole version, so the ticket counts twice.
  Kind: fix.
  Source: review-code-2026-12-24.
  Priority: 2 — the merge added by LOTTO-0170 can double a ticket.

- ✅ [LOTTO-0191] **A board or prize page that is short must not read as a loss.**
  history.py scores a board with too few numbers; check.py scores two
  matches as a loss when a page lacks its Division 8 row, and its terminal
  report prints R0.00 when no ticket could be read.
  Shipped 2026-12-24. Contract: INV-191. The real figures did not move.
  **Layman:** A ticket with a number missing, or a prize page with a row missing, could show as won nothing.
  Kind: fix.
  Source: review-code-2026-12-24.
  Priority: 2 — breaks the rule that no data never reads as did not win.

## Core

- ✅ [LOTTO-0001] **Parse Standard Bank ticket SMSes and score them against real draws.**
  Kind: implement. Source: user-request-2026-08-01.
  Layman: the PC reads your lottery texts and tells you whether any won.
  Spec: `docs/specs/LOTTO-0001-lottery-ticket-tracker.md`.
  Covers both SMS eras, both results sources, Multiplay expansion and prize
  pricing. 558 tickets parsed, 121 checkable (426 predate all draw data, 11
  are in a pool no source publishes); R700.10 found still claimable.
  Superseded 2026-08-01 by LOTTO-0009, which counts in entries rather than
  tickets: 1,233 entries, 259 checkable, R2,423.00 still claimable. Its §4.2,
  §4.4 and INV-6 are amended accordingly.
  Source: user-request-2026-08-01.

- ✅ [LOTTO-0002] **Local web page showing tickets, results and claimable winnings.**
  Kind: implement. Source: user-request-2026-08-01.
  Layman: a page in your browser instead of a wall of terminal text.
  Spec: `docs/specs/LOTTO-0002-local-web-page.md`. Unblocked 2026-08-01 —
  LOTTO-0009 shipped, so the page will render 1,233 entries rather than 558.
  Chosen by the user over a desktop app or CLI. Should show live tickets with
  draws remaining, wins with their expiry dates, and a claimable total.
  A local server bound to 127.0.0.1, driven by a PySide6 tray icon that starts
  and stops it and re-opens the page — pattern copied from the user's existing
  `Ants_Projects_Hub_Website/serve.mjs` + `tray/ants-stats-tray.py`, which is
  reused as a shape, not as code (that repo is public and deploys to Pages).
  Decisions taken with the user 2026-08-01, not to be re-litigated:
  - Long-running local server, not a statically generated file.
  - The tray icon is **required**, not optional — it is how the server is
    started, stopped and the page re-opened. PySide6 (already installed, and
    what the user's stats tray uses). `serve.py` must not import PySide6, so
    the server still runs headless under systemd.
  - No database. Tickets are re-parsed from `lotto_sms_raw.txt` each run;
    results stay in the existing `archive_results.json` / `archive_cache/`.
    `sqlite3` only if prizes ever need marking as claimed — a separate item.
  - Spend is compared against winnings over the **checkable** entries only;
    total lifetime spend is shown separately and labelled.
  Security constraints for the spec (researched 2026-08-01):
  - Bind `127.0.0.1` and validate the `Host` header against an exact allowlist
    (`127.0.0.1:PORT`, `localhost:PORT`), rejecting anything else with 421.
    A localhost bind stops the network, not the user's own browser being aimed
    at the port by a hostile page — CVE-2026-46611 (Glances) is this exact
    pattern. `Origin` is not a substitute: a top-level navigation carries none.
  - Subclass `BaseHTTPRequestHandler` and render HTML in memory; serving files
    via `SimpleHTTPRequestHandler` reintroduces the whole path-traversal class.
  - `ThreadingHTTPServer` (browsers pre-open sockets and hang a single-threaded
    server). `Cache-Control: no-store`. Generic `<title>`, no ticket data in
    the URL — browsers send URLs and titles to sync and search suggestions.
  - Never pass request-derived data to `send_header()` (no CRLF validation).
  Spec written and gated 2026-08-02: 3 cold-eyes loops, 2 lanes each, 83 findings
  verified and fixed, 0 deferred. Holds INV-12 to INV-21. Three further
  decisions taken with the user that day: the tray spawns `serve.py` as a child
  rather than driving a systemd unit (no install step); the start-at-login
  toggle lives in a settings panel **on the page**, which is what gives the
  server its one write endpoint and therefore its token; and settings render as
  sliding switches over a real checkbox.
  Two design holes the review closed, both of which an implementer would have
  patched by weakening security: the tray's Refresh button is a `POST /refresh`
  and had no way to obtain the token (now `LOTTO_TOKEN` in the child's
  environment), and there was no anti-framing header, so a hostile page could
  iframe the port — the `Host` allowlist passes, the framed page holds the
  token, and the user clicks the autostart switch through an overlay.
  Converged by cap, not clean — two of the three loops produced more defects
  from their own fixes than from the draft, which is the size signal, and §12
  recommended a split before implementation.
  **Split twice on 2026-08-02, on the user's decision.** The first cut took the
  tray and supervisor out to LOTTO-0013 along the seam §12 named, and moved only
  66 of 1,161 lines — the tray was never the weight. The second cut took the
  HTTP surface and security boundary out to LOTTO-0014, along a seam of
  *subject* rather than invariant count: web-security rules on one side, the
  lottery-data honesty rules on the other, which need different expertise to
  review. The three pre-split cold-eyes loops were archived to
  `docs/specs/LOTTO-0002-pre-split-review-log.md`; they confer no review credit
  on any part, and each part re-enters the gate at loop 1 on its own bytes.
  This item now holds **INV-15 to INV-18** and 875 lines: the model, the build
  lifecycle, what the page shows, spend against winnings, and the settings
  panel. Sections were deliberately not renumbered — §4.3 and §4.4 remain as
  pointers, because LOTTO-0011 and sibling specs cite §4.5 and §4.7 by number.
  Resolved (2026-08-02): shipped. `serve.py`, `page.py`, `supervise.py`,
  `tray.py`, `icons/` and `tools/verify_page.py`. Every one of the ten cases was
  observed FAILING against a deliberate break before its invariant was accepted
  — thirteen breaks, all red — and one of them found a defect in a *case* rather
  than in the code: an em-dash for an unscorable amount did not turn INV-15 red,
  because the assertion compared raw markup and excluded the empty string from
  its own forbidden set. Both are renderings the cardinal rule forbids.
  End to end against the real dump, reproducing the specs' figures
  independently: 974 of 1,233 entries uncheckable, R10,603.50 spent on checkable
  entries against R2,651.60 won, R28,244.50 lifetime, 62 claimable lines.
  Two contract gaps surfaced by building rather than by reading: `tray.py` needs
  to read `open_on_start` but may not import `serve.py`, so the settings reader
  moved to `supervise.py`; and `make_server()` does not build, which two cases
  had assumed. All five checks green.
  Folded back (2026-08-02): both gaps are now in the contracts rather than only
  in commit messages — §4.2 and §7 here, §4.1 in LOTTO-0013 — each with a §13
  row marked as originating in implementation. Re-gated with two further
  cold-eyes loops per spec: 65 verified findings fixed, 2 dismissed, 0 deferred.
  Loop 1's CRITICAL was the amendment's own collateral, and both LOTTO-0002
  lanes found it independently: §4.1 still denied the `serve.py → supervise.py`
  import the settings move had just created, which would have told the next
  implementer to rebuild the duplicate reader. Loop 2 found that §4.6's worked
  snippet — the only runnable statement of the compared-spend figure — omitted
  `t.resolved`, the clause INV-16 exists to protect; it reproduces the same
  R10,603.50 today only because no ticket is unresolved.
  **A real code defect came out of writing the amendment, not out of review:**
  `serve.py` imported `read_settings()` from `supervise` and redefined it twenty
  lines below, so the shipped file held the two readers the amendment claimed it
  had collapsed into one. Identical bodies, all five checks green over it —
  which is the shape of the failure, not a mitigation. Deleted; LOTTO-0013 §11
  now records that nothing mechanical catches it, and CLAUDE.md's architecture
  diagram carries the edge so a future session does not recreate it.
  Gate stopped at two re-gate loops by user decision rather than at the 3-loop
  cap: CRITICALs 1 → 0, nothing verified outstanding. One code gap found in
  passing is filed as LOTTO-0017.
  Source: user-request-2026-08-01.

- ✅ [LOTTO-0014] **The local page's HTTP surface and security boundary.**
  Kind: security. Source: split from LOTTO-0002 on 2026-08-02 (second cut).
  Layman: the rules that stop a website you happen to be visiting from reading
  your lottery tickets off the page running on your own machine.
  Spec: `docs/specs/LOTTO-0014-http-surface-and-security.md`. Holds INV-12,
  INV-13, INV-14 and INV-21.
  Four routes and nothing else; an exact `Host` allowlist answering 421
  otherwise (CVE-2026-46611, Glances, is this design without that check, and it
  was exploited by DNS rebinding); a per-run token in an `X-Lotto-Token` header
  on both write routes, with `Origin` checked in addition and never instead;
  `X-Frame-Options: DENY` plus `frame-ancestors 'none'`, without which the token
  guards a forged request but not a real one clicked through an invisible
  overlay; no `Access-Control-Allow-*` header ever; and nothing request-derived
  reaching a response header or a written file.
  Ships with LOTTO-0002 and LOTTO-0013 in one change; the three share
  `tools/verify_page.py`.
  Source: split from LOTTO-0002 on 2026-08-02 (second cut).

- ✅ [LOTTO-0013] **Tray icon and server supervisor for the local page.**
  Kind: implement. Source: split from LOTTO-0002 on 2026-08-02 (first cut, per
  that spec's §12).
  Layman: the icon next to the clock that starts the page, opens it, refreshes
  it and shuts it down again — and the guarantee that nothing is left running
  behind it.
  Spec: `docs/specs/LOTTO-0013-tray-and-supervisor.md`. Holds INV-19 and INV-20.
  `supervise.py` is Qt-free and owns the token, the port and the child process,
  which is what makes the spawn-and-reap lifecycle checkable from a headless
  exit-code script instead of needing a `QApplication` and a display. `tray.py`
  is PySide6 and nothing else. The token reaches the tray through the child's
  environment — not argv, which `ps` exposes — closing the gap that would
  otherwise be resolved by exempting `POST /refresh` from the token check.
  Two Qt details carried from the user's existing stats tray that the parent
  spec named the prior art for but never wrote down: a module-level set keeping
  each `QRunnable`'s Python wrapper alive while `QThreadPool` owns the C++ side,
  and `setQuitOnLastWindowClosed(False)` so dismissing a notification does not
  end the application and take the server with it.
  Source: split from LOTTO-0002 on 2026-08-02 (first cut, per that spec's §12).

- ✅ [LOTTO-0009] **Score every pool a ticket was entered in, not just the top tier.**
  Kind: fix. Source: in-session-2026-08-01 (found while sizing LOTTO-0008).
  Layman: you paid for three lottery draws and we were only checking one of them.
  Spec: `docs/specs/LOTTO-0009-entered-pools.md` (umbrella, covers LOTTO-0008).
  Blocks LOTTO-0002 — the page would otherwise display known-low totals.
  PLUS games cannot be bought alone: the operator's rules require the base game
  and run a separate draw with its own prize pool for each tier
  (LOTTO/PLUS 1/PLUS 2 Rules 21Sep25 §1.5, §1.16, §1.17). `tickets.py::GAME_MAP`
  maps an SMS to one pool, so a `Lotto Plus 2` ticket is scored against
  `lotto/2` alone and its `lotto/0` and `lotto/1` entries are never checked.
  449 of 558 tickets are entered in more than one pool (444 name a PLUS tier,
  5 more are priced as one); before this fix 558 of 1,233 paid entries were
  scored (45%).
  The printed game name is unreliable — the suffix is sometimes omitted, and
  Standard Bank dropped it entirely after the 2026-06-01 handover — so the
  entered tiers are derived from the ticket price, which resolves 558/558
  exactly once the handover price change is applied. Name is a cross-check.
  Also rescues the 11 `Daily Lotto Plus` tickets now reported as uncheckable:
  no source carries `daily/1`, but their base `daily/0` entry is checkable.
  Cold-eyes 2026-08-01: 3 loops, 2 lanes each, 51 findings verified and fixed,
  0 deferred; spec accepted. Converged by cap — collateral outnumbered draft
  defects for two loops running, so §4 is a split candidate before any further
  editing.
  Resolved (2026-08-01): implemented. The entered tiers come from the ticket
  price in whole cents — 1,233 of 1,233 entries derived, 0 unresolved, and the
  5 tickets whose printed name disagrees with their price are reported rather
  than silently reinterpreted. `scorable()`, `covered()` and `amount()` take
  the entry's pool; the uncheckable report moved out of `__main__` into
  `check.py::uncheckable_report()`, counts entries, and splits tickets into
  wholly and partly uncheckable so the 11 Daily Lotto Plus tickets are scored
  on `daily/0` instead of written off. New `tools/verify_pools.py` (INV-7,
  INV-11) recomputes the price table independently; `tools/verify_coverage.py`
  re-based on entries. All five invariants red-tested per spec §7.
  **30 new winning lines worth R1,790.40, of which R1,722.90 is still
  claimable** — claimable total R700.10 → R2,423.00. No previously reported
  win changed pool or disappeared.
  Cold-eyes after implementation: 2 further loops (5 total), 29 verified
  findings fixed, 0 deferred. Loop 4 found a real implementation gap both
  lanes agreed on — the spec cited `verify_pools.py --era-audit` and the flag
  did not exist, so the era guard was fixed rather than the claim deleted.
  Loop 5 converged and stopped on the collateral trigger: 6 of its 9 findings
  were loop 4's own fixes. §4 remains the split candidate before any further
  editing. LOTTO-0001 was retrofitted in the same pass (its own loop 4, 17
  findings) — its unit is now the entry.
  Source: in-session-2026-08-01 (found while sizing LOTTO-0008).

- ✅ [LOTTO-0010] **Read the payout SMSes and reconcile them against computed wins.**
  Kind: implement. Source: user-correction-2026-08-02.
  Layman: the bank already told you what it paid you — check our maths against it.
  The dump holds 575 messages: 558 ticket purchases and 17 others.
  `tickets.py::parse()` returns `None` for all 17, so they are read and
  discarded on every run. **14 of them carry a `Ref:VAS…` that matches a ticket
  we already parse**, which is the join — the same reference `Ticket.ref`
  already holds, so no new parsing key is needed. The remaining 3 are a
  different message shape and are not payouts.
  They are the only *external* ground truth this project has; every existing
  check verifies the code against itself or against the two results sources.
  **Measured 2026-08-02, and the result is not what it looks like:** all 14 paid
  tickets are from 2023, which predates the earliest draw data (2025-01-01), so
  every one is `scorable() == False` and we compute no win for any of them.
  Overlap with the 46 tickets we *do* report wins for is exactly zero.
  That makes this item worth doing for a different reason than expected:
  - **Today it validates the uncheckable logic, not the scoring.** The bank paid
    out on 14 tickets this project deliberately refuses to score. Had they been
    scored against the wrong draws — the bug this project was built after
    hitting — 14 real wins would have been reported as R0.00. That is external
    confirmation of INV-6 and of `history.py::scorable()`, and it is the only
    such confirmation available.
  - **It becomes a scoring check the moment LOTTO-0006 lands.** Backfill results
    to 2023 and these 14 stop being unscorable, at which point they are 14
    known-correct answers to test the whole engine against — ticket in, amount
    out, compared to what the bank actually paid.
  Build it as `tools/verify_payouts.py` beside the other four, exit-code style.
  Feeds LOTTO-0011; upgrades LOTTO-0006 from low-value to test-bearing.
  **Premise falsified 2026-08-12 — do not build from the description
  above.** The 14 `Ref:VAS…` messages this item calls payouts are DEBITS.
  Their text is "Standard Bank: R<amount> paid from Acc. NNNN to
  VAS00000000000 LOTTO. Acl bal R<amount> <date>" — money leaving the
  account to buy a ticket, with the direction stated in the message. They
  are purchase receipts duplicating the ticket SMS, not the bank paying
  winnings, so they are not external ground truth and they confirm nothing
  about scoring. The word this item's measurement keyed on, "paid", appears
  in both wordings and does not distinguish them.

  **But the REASONING above survives, and an intermediate note in this same
  session wrongly said it did not.** That note claimed three conclusions fell
  with the premise and that the source was "test-bearing now, not blocked
  behind LOTTO-0006". It was written from two payout messages visible in a
  partially-loaded thread list, both of which happened to post-date
  2025-01-01. Against the full population that generalisation is wrong, and
  this item's original shape is right.

  **The real payout SMSes: 149 of them, measured against the phone
  2026-08-12** (LOTTO-0030 fixed the filter that had always excluded them).
  Wording is "The winnings of R<amount> for ticket ref: VAS00000000000 will
  be paid in your account within two business days." — no game name, which is
  exactly why the import never saw one. Every one of the 149 carries both an
  amount and a VAS reference; 122 distinct refs, spanning 2022-11-23 to
  2026-01-14, R3,870.60 total.

  **The split is 146 before the archive window and 3 inside it**, so this
  item's central claim holds with better evidence than it was filed on:
  - **Today it validates the uncheckable logic, as written.** 146 payouts
    land on tickets `scorable()` refuses to score. Had those been scored
    against the wrong draws, 146 real wins would have read R0.00. That is
    external confirmation of INV-6, and still the only such confirmation.
  - **3 are scoreable now** — a small immediate cross-check on the engine,
    which the item did not know it had.
  - **LOTTO-0006 remains the unlock, and is now quantified:** backfilling to
    2022 turns 149 messages into 149 known-correct answers to test scoring
    against, ticket in, amount out.

  What actually changes: the 14 `Ref:VAS…` debits are NOT the input, so
  "the dump holds 575 messages: 558 purchases and 17 others" describes the
  purchase corpus and nothing about payouts. `tools/verify_payouts.py` is
  still the right shape and the VAS reference is still the join. Merged with
  LOTTO-0029 (same work); sequence is LOTTO-0030 (done) → re-pull the dump
  over USB → LOTTO-0029/0010.
  **Shipped 2026-08-19 with LOTTO-0029** — one spec, one piece of work.
  `tools/verify_payouts.py` is the shape this item predicted, and the VAS
  reference was the join, exactly as it argued.
  Source: user-correction-2026-08-02.

- ✅ [LOTTO-0011] **Stop saying "still claimable" — the bank pays automatically.**
  Kind: fix. Source: user-correction-2026-08-02.
  Layman: the wording implies you have to go and collect money that is already
  in your account.
  `check.py` prints `STILL CLAIMABLE:` and computes `expired` from
  `CLAIM_DAYS = 365`; README.md and `docs/specs/LOTTO-0002-local-web-page.md`
  §4.5 carry the same framing, and LOTTO-0002's whole first page section is
  called "Claimable now". The user is paid the winnings directly, so the figure
  is money **already received**, not money outstanding — the current wording
  invites a trip to a lottery office for a prize that was banked months ago.
  Two things to settle before rewording, neither of which should be guessed:
  (a) whether a threshold exists above which a South African prize must still be
  claimed in person, in which case expiry stays meaningful for that band only;
  (b) what the 365-day expiry then means for the rest — likely informational,
  not actionable. LOTTO-0010's payout messages are the evidence for both.
  Do not simply delete the expiry logic: an unpaid large prize is exactly the
  case where a deadline would matter, and that is the case this project exists
  to catch.
  Decided by the user 2026-09-25: surface the 365-day claim deadline
  ONLY for a win with no matching bank payout (LOTTO-0029's reconcile).
  Every other win reads as paid, never 'still claimable'. Whether large
  prizes must be claimed in person is unverified and not assumed. This
  unblocks LOTTO-0058: the boundary survives, for unpaid wins.
  When this ships: re-shoot docs/screenshots/page-top.png (python3
  tools/demo_page.py, headless Chrome at 1280x800) and send it to the
  ants-projects-hub-website session, which is waiting to swap it in at
  antsprojectshub.co.za/p/lotto-tracker.html. The current picture shows
  the retiring "Claimable now" heading.
  Decided by the user 2026-10-08, filling two gaps in the 2026-09-25
  decision. A win whose reference the bank paid LESS than the app computed
  (reconcile's `high`) keeps its claim deadline and reads "partly paid". When
  no payout SMS parses at all (reconcile returns no records, INV-47), every
  win reads "payment unknown" and keeps its deadline: missing data never reads
  as paid.
  Design drafted 2026-10-08, not yet written into a spec. check.py gains a
  pure payment_status(wins, records) over reconcile()'s records: agree or low
  is paid; high is partly paid; unpaid is unpaid; no records at all, or a ref
  absent from them, is unknown. Only an unexpired win that is not paid shows a
  deadline. Page section 1 "Claimable now" becomes "Not yet paid": those wins,
  soonest deadline first, each labelled unpaid, partly paid (the bank paid R p
  of R c on this ticket) or payment unknown. No summed claimable total. Empty
  state: "No unexpired win is waiting on the bank". Model wins[] gain payment,
  ref_paid_cents and ref_computed_cents; the builder runs load_payouts() and
  reconcile(). check.py's terminal STILL CLAIMABLE line becomes a NOT YET PAID
  list. Invariants: LOTTO-0001 INV-69 (the mapping; tools/verify_payouts.py case
  with breaks short_paid_reads_paid and no_records_reads_paid) and LOTTO-0002
  INV-70 (deadline only when not paid; tools/verify_page.py case with break
  deadline_on_paid_win). Specs to amend: LOTTO-0001 s4.4 and s5; LOTTO-0002
  title, s1, s2, s4.1, s4.5 item 1, s7, s11; README wording. LOTTO-0058 after.
  Shipped 2026-10-15. check.payment_status() and trusted_payouts(); the
  terminal's NOT YET PAID list; the page's section 1 is "Not yet paid";
  won.unexpired_cents removed (the user, 2026-10-15). A payout from an
  unknown sender never marks a win paid (LOTTO-0001 INV-77, the user's
  decision). On the live data: 330 winning lines, 7 not yet paid, all
  partly paid. LOTTO-0058 and the hub screenshot follow.
  Source: user-correction-2026-08-02.

- ✅ [LOTTO-0003] **Pick up new tickets automatically as the SMS arrives.**
  Kind: implement. Source: user-request-2026-08-01.
  Layman: new tickets appear by themselves, without plugging the phone in.
  KDE Connect emits `conversationCreated` / `conversationUpdated` over D-Bus;
  subscribe rather than polling.
  Resolved (2026-08-13): `watch_sms.py` collects new lottery SMSes over
  KDE Connect with no cable, `supervise.SmsWatch` owns it as a second
  child of the tray, and the tray re-scores the page when the dump grows.
  Specced in docs/specs/LOTTO-0003-live-sms-watch.md (INV-32..INV-37);
  checked by tools/verify_watch.py, seven cases, all observed failing.
  The roadmap line above said to subscribe rather than poll, and that is
  half right in a way worth recording: `conversationCreated` fires only
  the first time the daemon learns of a conversation - 202 signals on a
  first run, ZERO on every run after, against the same 2,325
  conversations. A discovery built on it works once per daemon lifetime,
  and the first live run duly reported "0 new" against a phone holding
  951 matching messages. Discovery now reads activeConversations()
  directly and waits for it to stop GROWING; the signals carry live
  arrivals and history answers, which they do reliably.
  Live proof, cable unplugged: 2,325 threads read in 21s, one thread
  asked for history, two new payout SMSes written (07:03 and 07:04 that
  morning, both after the last cable pull). The 951 records already held
  were left byte-identical.
  Not done here: LOTTO-0028 (scheduled refresh) is less pressing now that
  an arrival triggers one, and two invariant halves are stated but
  unchecked (INV-37, and INV-36's tray notification) - see
  LOTTO-0003 §11 for why, and LOTTO-0007 for the deferred reconnect gap.
  Source: user-request-2026-08-01.

- ✅ [LOTTO-0008] **Record what each ticket cost, so prizes can be compared against spend.**
  Kind: implement. Source: user-request-2026-08-01.
  Layman: show what you paid for a ticket next to what it won.
  Spec: `docs/specs/LOTTO-0009-entered-pools.md` (umbrella, covers this id).
  Every ticket SMS carries `Played R<amount>`; `tickets.py::parse()` matches it
  and discards it. Capturing it into `Ticket` is the whole change.
  Specified with LOTTO-0009 rather than alone: the price is also the signal for
  which pools a ticket was entered in, so one contract governs both readings.
  Feeds LOTTO-0002's spend-vs-prize display. The comparison must be drawn only
  over checkable entries: cost is known for all 1,233, winnings only where
  results exist, so a lifetime total would convert 974 unknowns into losses.
  Resolved (2026-08-01): shipped inside LOTTO-0009. `Ticket.cost` is the total
  rands the SMS charged for the whole ticket — every board, draw and tier
  (INV-10) — and the same price is what derives the entered pools. The display
  itself is LOTTO-0002; the checkable-entries-only rule is spec §4.7.
  Source: user-request-2026-08-01.

- ✅ [LOTTO-0015] **Ship a Linux AppImage, build-tested locally first.**
  Kind: package. Source: user-request-2026-08-02.
  Layman: One file you can double-click, instead of needing Python and PySide6 installed.
  Verified 2026-08-02: the project has no packaging manifest and no `.github/`
  at all, so this item adds the first of both.
  **Two entry points are platform-bound and one of them cannot cross.**
  `tray.py` needs PySide6, which bundles fine on both targets;
  `find_lotto_sms.py` needs `dbus-python` and KDE Connect, which is Linux-only.
  So a Windows build ships the page and the scoring but not the way tickets get
  in, and the decision to take before building is where its `lotto_sms_raw.txt`
  comes from. Whatever the answer, the absent fetcher must be *named* in the UI
  — an SMS import that silently does nothing renders an empty page, which is
  this project's cardinal failure ("no data" reading as "did not win") arriving
  through the packaging.
  **The local scripts must RUN the artifact, not just build it.** A bundler
  resolving imports proves nothing about the files this project opens at run
  time: `icons/`, `archive_results.json`, `archive_cache/` and the dump are all
  resolved relative to the process, and LOTTO-0013 §4.2 already had to fix that
  class once with `cwd=HERE` for the autostarted tray. A frozen build relocates
  every one of those paths, so the check is: build, run the artifact from a
  directory that is not the repository, and confirm the page renders real
  figures rather than the empty state.
  Publishing from CI would add the first workflow to a repo that has none. The
  repo is public, so runner minutes are free, but say so when it lands — the
  project's push cadence currently assumes no workflows exist.
  Correction (2026-08-12): three claims above have gone stale and the bullet
  now contradicts the tree. LOTTO-0025 added `.github/workflows/ci.yml`, so
  "no `.github/` at all" is false, "this item adds the first of both" is now
  only about the packaging manifest, and "publishing from CI would add the
  first workflow to a repo that has none" describes a repo that no longer
  exists. The push-cadence warning at the end is spent for the same reason:
  the workflow landed and the repo is public, so the free-minutes point was
  already made. What survives unchanged is everything about the artifact —
  the platform-bound entry points (`find_lotto_sms.py` cannot cross to
  Windows), the requirement that the absent fetcher be NAMED in the UI, and
  the rule that the local check must RUN the built artifact from outside the
  repository rather than merely build it. Those are the parts to design to.
  Note (2026-08-27), on why no release has been cut. `CHANGELOG.md` holds 49
  entries under `[Unreleased]` and `git tag -l` is empty — the project has never
  released. That is a consequence of this item rather than an oversight: there is
  no version-bearing file and no packaging, so cutting today would be a tag plus
  a changelog rotation and nothing a user could install. Considered and declined
  while choosing work on 2026-08-27, on the second ground too: with a sign of
  success still open, a version number records a claim the project cannot back.
  Sequencing that follows — do this item, or close sign 5, before reaching for
  `cut-release`. Not a ruling, and no user decision was taken; recorded so the
  next session weighing "shouldn't we release?" does not re-derive it.
  Note (2026-09-28): when the first release with a packaged Linux file is cut,
  message the antsprojectshub.co.za website session (Ants_Projects_Hub_Website)
  so its LottoTracker page can switch "Download source" to the release asset.
  Asked for by that session on 2026-09-28; until then the page stays source-only.
  Decision (user, 2026-11-11): Linux first, Windows later. This item
  builds the Linux AppImage only. The Windows build, and the question of
  where its `lotto_sms_raw.txt` comes from, waits until someone needs it.
  Offered alongside: a USB-cable import on Windows, a hand-copied file,
  and a page-only build that names the missing import.
  Decision (user, 2026-11-11): the AppImage keeps its data in
  `~/.local/share/LottoTracker`, not beside the .AppImage file. A source
  checkout keeps using the repository folder, unchanged. The first run of
  the AppImage names that folder and says it is empty. Found while scoping:
  the AppImage's code folder is read-only, yet backfill.py, serve.py,
  supervise.py and watch_sms.py write beside `__file__`, and supervise.py
  starts serve.py and watch_sms.py as `sys.executable <script>`, which a
  frozen PyInstaller build breaks. A spec comes first: the change crosses
  several subsystems.
  Spec gated (review-contract, 2026-11-11): docs/specs/LOTTO-0015-linux-appimage.md
  is accepted after two cold-eyes loops, the cap for a spec. 14 verified
  findings, all fixed; nothing deferred. The build is its next reader.
  Left to the first build, by hand: whether the AppImage keeps the host's
  LD_LIBRARY_PATH in LD_LIBRARY_PATH_ORIG, which other variables the
  bundle's hooks set, and whether a SIGTERM to the AppImage reaches the
  tray. Record: docs/reviews/LOTTO-0015-linux-appimage-loop-log.md.
  Linux half built and verified (2026-11-15). tools/build_appimage.sh
  builds dist/LottoTracker-<VERSION>-x86_64.AppImage, 65 MB at the first
  build. tools/verify_appimage.py passed both runs: the AppImage, run from
  outside the repository over copies of the real files, shows the same
  entry rows as the source checkout, and SIGTERM reaps both children. It
  failed both on a red build whose frozen spawn still named a script.
  Every --break in verify_paths.py and verify_page.py was seen red. The
  first build settled spec section 15 and amended section 4.3: the bundle
  also sets Qt and GLib search paths, which host_env() now strips. Still
  open: the Windows half, and publishing the AppImage at the first
  release.
  Split (user, 2026-11-18): this item closes on the Linux AppImage,
  published with the 0.2.0 release. The Windows half moved to
  LOTTO-0099, with the constraints above.

  Source: user-request-2026-08-02.

- ✅ [LOTTO-0016] **Run the CI locally before pushing, from the same script CI runs.**
  Kind: chore. Source: user-request-2026-08-02.
  Layman: Catch the breakage on your own machine instead of finding it on GitHub.
  Pairs with LOTTO-0015, which adds the first workflow this repo has ever had.
  **"Exactly replicates" is only achievable one way, and it is not by writing
  the steps twice.** Two files listing the same commands drift on the first
  edit, and the drift is invisible until CI fails on something the local run
  passed. So the steps live in ONE script — `tools/ci.sh` — which the workflow
  invokes as its single build step and which a developer runs by hand. Then
  "replicates" is structural rather than maintained.
  **Where the parity genuinely stops, and it must be said rather than implied:**
  the runner's OS and image are not reproducible locally. `tools/ci.sh` on this
  openSUSE box is not `ubuntu-24.04`, and nothing local reaches a Windows runner
  at all — so LOTTO-0015's Windows executable has its first real build in CI no
  matter what this item does. `podman run --rm ubuntu:24.04` closes the Linux
  half of that gap and is worth doing; the Windows half stays open, and the
  script should print that it is open rather than exiting 0 and reading as full
  coverage.
  The five `tools/verify_*.py` are the natural core of the run, but note that
  three of them need `lotto_sms_raw.txt` and `archive_results.json`, which are
  gitignored real data — so CI can run a subset the local script cannot, and
  vice versa. Decide that split explicitly; a check skipped for missing data
  must say so, not pass quietly.
  Resolved (2026-08-12): shipped by LOTTO-0025, verified against the tree
  rather than the record. `./local-CI.sh` holds the one list of checks and
  `.github/workflows/ci.yml` invokes it as `./local-CI.sh --ci` with no second
  copy of the steps — the structural property this bullet asked for. The
  script is `local-CI.sh`, not the `tools/ci.sh` proposed here; the name is
  the only thing that differs. The data split this bullet said to decide
  explicitly is decided and stated in the script header: three verifiers need
  the gitignored dump and archive, and `verify_privacy.py`'s degraded
  pattern-only mode is asserted against locally instead of trusted, so a
  skipped check cannot pass quietly.
  Two sub-asks did NOT ship and are recorded here rather than dropped.
  (a) There is no containerised `podman run --rm ubuntu:24.04` lane. The
  tool-drift risk it was aimed at did occur — ruff 0.15.11 here vs 0.16.1 on
  the runner, 71 errors against zero on identical bytes — and was closed by
  `ruff.toml` pinning the rule selection, which fixes the verdict rather than
  the image. The residual OS gap is narrow today: both lanes are Python 3.13.
  Worth reopening only if a divergence appears that a rule lock cannot fix.
  (b) "Print that the Windows half is uncovered" belongs to LOTTO-0015, which
  has not shipped. There is no Windows lane yet to disclaim.
  Source: user-request-2026-08-02.

- ✅ [LOTTO-0018] **The tray says "Results refreshed." before the refresh has happened, and even when it fails.**
  Kind: fix. Source: in-session-2026-08-02.
  Layman: The icon tells you it is done about a second in, while it is still working — and it says the same thing when the update actually failed.
  Verified 2026-08-02 by reading the path end to end.
  `serve.py::refresh()` starts a daemon thread and returns `True` at once, so
  `POST /refresh` answers **202 = accepted**, not *finished*. `tray.py::refresh()`
  treats the 202 as success and calls `note("Results refreshed.")` — roughly a
  second in, while the 27 requests behind it still have thirty-odd seconds to
  run. If that build then raises (four of seven attempts failed when LOTTO-0002
  was measured — see LOTTO-0012), the user has already been told it succeeded and
  is never told otherwise.
  **This is the cardinal rule in notification form**: a failure reported as a
  success is worse than a blank, because it actively stops the user looking.
  The page half is already honest — it polls `GET /status` and shows the stale
  notice on failure (INV-18) — so the defect is that the tray does not use the
  same signal it already has. Fix shape: after a 202, poll `/status` the way the
  page does and notify on the *transition*, reporting failure as failure.
  Pairs with LOTTO-0019, which is what the notification should say once it fires
  at the right time; do this one first, since a well-worded lie is still a lie.
  Resolved 2026-08-02. The wait lives in `supervise.Supervisor.refresh()`,
  which is Qt-free so `tools/verify_page.py` can drive it headlessly: POST,
  then poll `GET /status` every 2 s — the page's own cadence — until
  `building` clears, then report one of four outcomes. Only *done* reads as
  success. *Failed*, *still running* (the 300 s budget expired) and *already
  running* (the 409, which used to reach the user as `Refresh failed: HTTP
  Error 409: Conflict`) each name what is **not** known instead. The four
  sentences live in `supervise.REFRESH_MESSAGE` rather than in `tray.py`,
  following the precedent `port_fallback` set, and that is what lets a
  headless case assert that only one of them reads as success.
  Contract is LOTTO-0013 §4.6 and INV-23, written **before** implementation
  and gated over three cold-eyes loops (§13 loops 6, 7 and 8): 43 verified
  findings fixed, 0 deferred, no CRITICAL after the first loop, converged at
  the cap with nothing outstanding. Two of those loops caught this project's
  cardinal rule inside the fix for it — `REFRESH_FAILED` first promised "the
  previous results" on the path where a first build failed and there is no
  previous model, and §4.3's new composes-no-message rule would have silenced
  the raise path entirely.
  Checked by `tools/verify_page.py::refresh_reports_the_build`, with three
  breaks observed red: `notify_on_202` (the shipped defect itself),
  `stale_is_success` (a patient lie is still a lie) and `success_wording`.
  This unblocks LOTTO-0019.
  Source: in-session-2026-08-02.

- ✅ [LOTTO-0019] **Tell the user they won, instead of waiting for them to come and look.**
  Kind: feature. Source: in-session-2026-08-02.
  Layman: The icon pops up "2 new winning lines, R240" — the whole point of the app, delivered without you opening anything.
  The project exists to surface a win before it is discovered by accident, and
  today it still waits to be asked: the tray's only notification is the generic
  `note("Results refreshed.")` in `tray.py::refresh()`, and finding out what
  changed means opening the page and reading it.
  `POST /refresh` currently answers with an **empty body** (`self._send(202)`),
  so the tray has nothing to report even if it wanted to. Two ways to close
  that, and the choice is a real one:
    (a) the refresh response — or a new field on `GET /status` — carries a small
        summary of the completed build (new winning lines, their total);
    (b) the tray diffs nothing and simply links to the page.
  (a) is the feature; (b) is not worth building.
  **Two constraints, both already established, and both easy to breach here.**
  A desktop notification is *outside* the security boundary that LOTTO-0014
  draws around the page, so it must carry no ticket reference and no line
  numbers — a count and a total only; the same reasoning that keeps ticket data
  out of the URL (INV-21) applies to a notification body, which the desktop may
  log and sync. And "no new wins" must never render the same as "the build
  failed" or "nothing could be checked" — LOTTO-0018 owns the timing half of
  that, and this item must not undo it by summarising a build that did not
  finish.
  Blocked in practice on LOTTO-0018: a summary that arrives at the wrong moment
  is a more convincing wrong answer than the generic string it replaces.
  Spec: `docs/specs/LOTTO-0019-build-reporting.md` — an umbrella covering this item, LOTTO-0012 and LOTTO-0020, because all three change `results.py::_post()` and `GET /status`'s body. Accepted 2026-08-05 after a 3-loop cold-eyes gate: 77 findings verified, 77 fixed, 5 dismissed, nothing deferred. Unblocked by LOTTO-0018. The scheduling half is split out as LOTTO-0028 — this item makes a refresh REPORT what it found; nothing yet makes one HAPPEN unasked.
  Resolved 2026-08-05: `GET /status` carries `found` (new winning lines and their total) and `supervise.refresh_message()` turns it into the tray's sentence. Three DONE states kept distinct — "nothing was compared" never reads as "compared, found nothing" — and the body is two integers, no ticket data (INV-29, INV-30). Also fixed the counter freezing under a live "Checking your tickets…" notice when an opening build fails. Spec `docs/specs/LOTTO-0019-build-reporting.md`; 17/17 verifier cases green, 30/30 breaks red. Scheduling stays open as LOTTO-0028.
  Source: in-session-2026-08-02.

- ✅ [LOTTO-0020] **Show what the first build is actually doing instead of "building" for half a minute.**
  Kind: enhancement. Source: in-session-2026-08-02.
  Layman: A page that says "checking draw 9 of 27" instead of sitting there looking broken for thirty seconds.
  `serve.py` binds before it builds (LOTTO-0002 §4.2), so the first page answers
  immediately and then says *building* for the thirty-odd seconds the 27
  requests take. `GET /status` returns `{building, built, stale}` — enough to
  know that work is happening, nothing about how much is left — and the page's
  poll runs every 2 s with nothing new to show each time. A progress figure is
  the difference between a page that looks busy and one that looks broken,
  and this is the first thing a new user sees.
  The count already exists in the design: LOTTO-0002 §4.2 measures the build at
  **27 requests** and INV-17 counts them, so the denominator is known and
  asserted rather than guessed. `results.py::_post()` is the single funnel every
  API request passes through (which is also why LOTTO-0012 fixes retries there
  once for every caller), so a counter belongs in it, read out on `/status`.
  `backfill.py` caches to `archive_cache/` on disk and mostly makes no requests
  at all, so the figure is honest only if it counts what is actually fetched.
  **The denominator moves and must not be presented as fixed**: 27 is a dated
  measurement against today's dump, and LOTTO-0006 would change it. Show
  "fetched N" over a total only where the total is known for *this* build, and
  never let a stalled counter read as completion — the same rule that stops a
  blank cell reading as R0.00.
  Small, self-contained, and touches no scoring. Worth doing alongside
  LOTTO-0012, whose retries make the wait longer and therefore worth narrating.
  Specced under `docs/specs/LOTTO-0019-build-reporting.md` (umbrella; see LOTTO-0019). Resolved 2026-08-05: the figure ships with NO denominator — `check.py` fetches lazily, so this build's total is unknowable until it ends, and this bullet's own warning about 27 being a dated measurement is what rules it out. It counts HTTP *attempts*, which is what makes it move during the retry storms LOTTO-0012 introduces.
  Resolved 2026-08-05: `GET /status` reports `requests` and the opening page interpolates it. No denominator — the bullet's own warning about 27 being a dated measurement is what ruled it out, and `check.py` fetches lazily so this build's total is unknowable until it ends. Counts ATTEMPTS, so it keeps moving through LOTTO-0012's retries. Holds INV-28; three breaks observed red, including `reset_on_worker_thread` for the window where a late reset would report the previous build's total.
  Source: in-session-2026-08-02.

- ✅ [LOTTO-0021] **Extend the page's filter beyond game, reusing the pattern already there.**
  Kind: enhancement. Source: in-session-2026-08-02.
  Layman: Narrow 1,233 rows down to the year, or to just the ones that could be checked — not only by which game.
  **Not a new feature — an extension, and the existing one sets the pattern.**
  `page.py` already ships a client-side `#gamefilter` that shows and hides
  `#entries tbody tr` by `data-game`, and its comment already records the rule
  that makes it safe: *"It must not add a query parameter, a fragment or a
  history entry: all three put ticket data where the browser syncs it
  (INV-21)."* Any new filter obeys the same rule or it breaks a shipped
  security invariant.
  Worth adding, in rough order of use: by **year**, since 1,233 entries span
  2022 to now and the interesting ones are recent; and by **checkable state**,
  which is the split the whole project is built around.
  **The second one carries the trap.** A filter that hides uncheckable entries
  makes the page assert a smaller, tidier reality — 259 checkable entries of
  1,233 — and a user who forgets a filter is active reads the remainder as the
  whole truth. That is the cardinal rule arriving through the UI rather than
  through the data: filtering must never make "not checkable" *disappear*
  silently. Whatever is hidden gets a visible, persistent count of what the
  filter is holding back, and the default state stays unfiltered.
  Free-text search over ticket references is deliberately **excluded**: a
  reference identifies a real ticket, and putting one in a search box invites it
  into the places INV-21 exists to keep it out of.
  Shipped 2026-11-05. Year-bought and checked-state filters beside the
  game filters, both opening on "all". While any filter is on, a note
  above the table says how many entries it hides and how many of those
  are not checkable (LOTTO-0002 INV-101, case filters_say_what_they_hide,
  three breaks). Checked live in Firefox on real data: the note matched
  the hidden rows for every filter and the URL never changed.
  The figures in this item's body are dated: on 2026-11-05 only 2 of
  1,246 entries were not checkable, after LOTTO-0085.
  Source: in-session-2026-08-02.

- ✅ [LOTTO-0024] **The server takes its port from $PORT, and the tray runs without an icon under a process manager.**
  Two knobs, both read at startup, and one live bug fixed on the way.

  `serve.py::resolve_port()` — `$PORT`, then `$LOTTO_PORT`, then 4322.
  `$PORT` is the name a process manager already sets, so it wins; the
  `$LOTTO_PORT` path is what it was. A value that is *set* and cannot be
  a port (non-empty, and either non-numeric or outside 1024-65535) now exits non-zero naming
  the variable and the value, for BOTH variables — the bug being that
  `LOTTO_PORT=abc python3 serve.py` died with an unhandled `ValueError`
  traceback. Never a silent fallback: a manager that asked for port 80
  and got 4322 has been told nothing (LOTTO-0002 INV-24, §6).

  `supervise.py` resolves the same two variables in the same order (one
  knob whichever way the page is started) and diverges only on a BAD
  value, where it falls back to 4322 with a notification rather than
  exiting — a tray that exits just vanishes, and that is safe because a
  manager range-checks before it sets and launches serve.py directly. It
  pins both variables in the child, both
  to the port it already chose. Without that, a session exporting its own
  `$PORT` would send the child somewhere the tray is not watching — the
  421-on-every-request failure LOTTO-0013 §4.5 exists to prevent.

  `tray.py::managed()` — `LWSM_MANAGED=1` runs it with no tray icon,
  logging to stdout and waiting on the child. Anything else is the
  unchanged path, icon included. No headless path calls `stop()`: the
  menu it skips contains "Quit (stops the server)", and a manager that
  started the process owns the tree. The variable is a presentation hint
  with no security value — unauthenticated, forgeable, inherited, and
  readable from a process's environ — so nothing else hangs off it
  (LOTTO-0013 §4.7, INV-25).

  Two cases added to `tools/verify_page.py`, `port_from_environment` and
  `tray_headless_when_managed`, with four breaks; all thirteen cases and
  the other four verifiers green.

  Cold-eyes (2026-08-03): three loops on each of LOTTO-0002 and
  LOTTO-0013, converged at the 3-loop cap. 56 verified findings fixed
  across both, 1 dismissed on evidence, 1 deferred. CRITICAL 1 -> 1 -> 0
  and HIGH 4 -> 3 -> 2 on LOTTO-0002; the same shape on LOTTO-0013. Loop 2
  found the two halves failing to compose — a managed tray ignored $PORT —
  which the user resolved by having the tray share the server's
  precedence. Deferred tail: tray.py's module docstring says "Four details
  are copied from the user's existing stats tray" where LOTTO-0013 §4.3
  lists six and §11 says "four of the six"; pre-existing, code-side, one
  word, and not this run's to edit under a docs gate.

  **Layman:** An external manager can now put the page on whatever port it likes, and start it without an icon appearing next to the clock.
  Kind: feature.
  Source: user-request-2026-08-03.

- ✅ [LOTTO-0028] **Refresh on a schedule, so a win is found without the user clicking anything.**
  Split out of LOTTO-0019 rather than folded into it. LOTTO-0019 makes a
  refresh REPORT what it found; nothing in the project makes a refresh
  HAPPEN on its own. `tray.py::refresh()` is wired to a menu action only —
  verified 2026-08-05: `tray.py` constructs no QTimer and `supervise.py`
  schedules nothing.
  So after LOTTO-0019 the summary is real but only ever reaches a user who
  was already opening the menu, which leaves most of the gap its own
  headline names ("instead of waiting for them to come and look").
  Two things to settle before building, neither guessable:
  (a) the cadence, set against draw times rather than a round number of
  hours — Daily Lotto draws nightly, Lotto and PowerBall twice a week, so
  a fixed 6-hourly poll is mostly wasted requests against a free public
  API;
  (b) what a scheduled refresh does when it FAILS, since nobody is
  watching it — LOTTO-0018's rule (a failure reported as a success is
  worse than a blank) is harder to honour for a notification the user did
  not ask for.
  LOTTO-0019's comparison baseline is the other constraint: it lives in
  the server process and is reset by a restart, so a scheduled refresh is
  also what would make that baseline long-lived enough to be worth having.
  User decisions, 2026-11-06. How often: once each evening, about an hour
  after the draws, plus once when the tray starts. On a failed check:
  retry quietly at the next scheduled time; the page shows when results
  were last checked; a tray notice only after a full day of failures.
  Shipped 2026-11-11. User decisions, 2026-11-11: the check runs at
  22:00 SAST, and a scheduled check notifies only on a new win.
  The tray's opening build already fetched results, so the start-up
  check needed no new code. LOTTO-0013 §4.8, INV-102 and INV-103;
  tests verify_page.py::evening_check_when_due and
  evening_check_reports_only_wins. The "no QTimer" claim above was
  stale by build time: tray.py's state poll (POLL_MS) now runs it.
  **Layman:** The tray checks for new draws on its own, instead of only when you ask it to.
  Kind: feature.
  Source: in-session-2026-08-05 (split out while speccing LOTTO-0019).

- ✅ [LOTTO-0029] **A payout SMS would be a third results source, and the dump does not carry one today.**
  The user's point, and it is a good one: every ticket that paid out should
  have a message announcing it, and a message stating the amount beats a
  figure this project derives. It would be the only source authoritative
  about this user's own WINNINGS rather than about the draw — a cross-check
  on scoring, not merely another price feed, and it would price the archive
  era with no payout-page scrape at all.

  **Measured 2026-08-12 before filing, and the result is negative today.**
  `lotto_sms_raw.txt` holds 2,492 lines and contains ZERO case-insensitive
  matches for won, win, winner, winning, prize, congrat, claim, payout or
  credit. The one keyword present is "paid", 14 times, in a single uniform
  message shape — almost certainly the purchase wording, not a payout.

  **That is not proof the messages do not exist, and the distinction is the
  whole item.** `find_lotto_sms.py` filters on KEYWORDS (lotto, powerball,
  power ball, ithuba, sizekhaya, national lottery, nationallottery, jackpot)
  against body AND sender, then pulls FULL history for matching threads. So
  a payout arriving in the same thread as a ticket confirmation would
  already be in the dump, and its absence there is real evidence. A payout
  from a DIFFERENT sender whose text contains none of those eight words
  would never be fetched, and this project could not tell the two apart.

  **Cheap next step, before any parser is written:** `find_lotto_sms.py`
  already prints a "Senders seen" diagnostic. Run it and read the sender
  list, or widen KEYWORDS once and re-pull, to separate "no such message
  exists" from "the filter never looked". Only then is there anything to
  parse. Filed as investigate rather than implement for that reason — the
  parser is the easy half and it is downstream of a question nobody has put
  to the phone yet.

  **If the messages do exist, the design question is not how to parse
  them.** It is what happens when the SMS and the scored result disagree.
  This project's shape is that a wrong number is a bug in scoring or in a
  source, never a second opinion (CLAUDE.md: `serve.py` adds no third
  opinion) — so a payout SMS is either promoted to authoritative for its own
  ticket, or it becomes a verifier that makes a disagreement loud. Decide
  that before writing the parser.

  Not needed to close LOTTO-0023, which shipped 2026-08-12 having
  established that no archive-era division is unnameable.
  **Layman:** If the lottery texts you when you win, that text is proof of the amount — better than any figure this project works out for itself.
  Kind: investigate.
  Source: user-request-2026-08-12.
  Measured against the phone 2026-08-12, and the answer is the
  opposite of the filing: **the payout SMSes exist.** Standard Bank sends
  them, in the STDBANK thread, in one uniform shape — "Standard Bank: The
  winnings of R<amount> for ticket ref: VAS00000000000 will be paid in your
  account within two business days. T&C's apply. Query? 0860 123 000".
  They carry the VAS ticket reference, so the join key to a Ticket is
  already in the message; no fuzzy matching is needed.

  **Why the filing measured negative, and it is not a counting error.** The
  dump is built by the documented adb import, NOT by `find_lotto_sms.py`
  (which writes no file — LOTTO-0001 §4.1), and that import filtered
  `body LIKE '%lotto%' OR body LIKE '%powerball%'`. A payout SMS names no
  game; note "lotto" is not a substring of "lottery". So the dump was never
  capable of holding one, and "zero payout words in 2,492 lines" measured
  the game-naming subset of the corpus rather than the corpus. The bullet's
  own two hypotheses were the right pair, and the second one holds — at the
  import filter, which neither hypothesis had named. Fixed as LOTTO-0030.

  **The exact mechanism.** A purchase debit reads "R<amount> paid from Acc.
  NNNN to VAS00000000000 LOTTO" — it contains "LOTTO", so it clears the
  filter and lands in the dump. A payout reads "The winnings of R<amount>
  for ticket ref: VAS00000000000" — no game name anywhere, so it never
  crosses from the phone. That one word is the whole difference between the
  messages the dump has and the payouts it has never held.

  **Sender census, since a first pass here got it wrong.** That pass claimed
  all 575 dump messages were `address=STDBANK`, generalised from the file's
  first rows; the real split is 397 numeric senders and 178 STDBANK (in three
  spellings, one with a trailing space). Purchase SMSes arrive from rotating
  numeric addresses whose BODY says "Standard Bank:". There is no single
  sender to key a filter on, which is why the fix is on message content.

  **Reconciled with LOTTO-0010: its evidence is wrong, its reasoning is
  right.** That item (2026-08-02) reads the dump's 14 `Ref:VAS…` messages as
  payouts. They are debits — money leaving the account to BUY a ticket, the
  direction stated in the message text — so they are not external ground
  truth. But its conclusions hold against the REAL payouts, now that
  LOTTO-0030 can see them: 149 messages, 146 of which predate the archive
  window and therefore confirm `scorable()` rather than scoring, exactly as
  that item argues, plus 3 inside the window it did not know it had. An
  intermediate note in this session claimed the opposite — that the source
  was immediately test-bearing and LOTTO-0006 was not the unlock — on the
  strength of two messages seen in a partially-loaded thread list. Two
  samples are not a population; the retraction is recorded under LOTTO-0030.
  LOTTO-0010 and this item are one piece of work.

  Progress (2026-08-12): step 1 is done and the item survives it, upgraded
  from investigate-whether to design-how. The open design question in the
  body — authoritative vs verifier on disagreement — is untouched by this
  and is still what blocks a parser; with 149 payouts against 122 distinct
  refs, note that some tickets carry more than one payout, so the answer has
  to hold for a ticket paid across several draws or pools.
  The collection defect found on the way is LOTTO-0030 (shipped). **The
  remaining prerequisite is mechanical, not a decision: re-run the widened
  adb import over USB.** Until that happens `lotto_sms_raw.txt` holds the old
  575 records and no payouts, so there is nothing on disk to parse.
  Progress (2026-08-13): step 2 measured. The join WORKS and the
  reconciliation is worth building - it already found that scoring
  under-counts real money.
  Decision taken by the user 2026-08-13, and it settles what this item
  builds: when a payout SMS and the computed score disagree, the
  disagreement is FLAGGED LOUDLY - both figures shown - never resolved in
  the SMS's favour. A scoring bug that hides is the failure this project
  exists to prevent, and the measurement below is what that decision buys.
  Measured against the 953-record dump (368 payout messages parse, 224
  distinct refs, R8,312.70 paid lifetime):
  - ref is a clean join key: 561 tickets, 561 distinct refs, 223 of 224
    paid refs match a ticket. One paid ref has NO purchase SMS at all.
  - 77 refs carry more than one payout, so any design must sum per ref
    rather than expect one payment per ticket.
  - computed lifetime wins: R3,323.00 over 77 refs. Against the bank:
    60 refs agree exactly, 17 differ (15 of them computed LOW, by R315.50
    in total; 2 high by R11.40), and 147 refs were paid where the app
    found no win at all.
  - 142 of those 147 involve an entry nothing can score, so the silence is
    correct and is the uncheckable-is-not-a-loss rule working. FOUR are
    fully scorable and were still missed: R65.40, every one of them Lotto
    entered in all three tiers.
  - ZERO refs where the app claims a win the bank never paid. It errs
    downward only.
  Lead, not a conclusion: all four outright misses and 16 of the 17 amount
  disagreements are archive-era (pre-2026-06-01), which is exactly the era
  `tools/verify_sources.py` cannot cross-check because the official API
  does not reach back that far. The API era has only 7 paid refs (6 agree,
  1 differs), too few to clear it. Traced one miss fully - a 5-board
  single-draw ticket, paid R10.50 the morning after the draw - and no
  board reaches a paying division in ANY of its three pools, so either the
  stored archive numbers for that draw are wrong or the prize came from
  something this model does not represent. `paying_combinations()` was
  ruled out: the division table is complete and plain MATCH 2 correctly
  does not pay.
  Next step is therefore to check stored archive draw numbers for those
  four draws against an independent source, before building anything.
  Investigation (2026-08-13) into the four fully-scorable misses. Four
  causes ELIMINATED, each by a check that would have shown the defect:
  1. Not the division table. `paying_combinations()` returns all 8 Lotto
     divisions with the right labels, and plain MATCH 2 correctly does not
     pay - the traced ticket's best outcomes were MATCH 2 and MATCH
     1 + BONUS, which genuinely win nothing.
  2. Not a date offset in the archive. Scored the traced ticket against
     the two draws either side of its own: two chance hits appear (one
     BEFORE the purchase date, one AFTER the payout arrived, so neither
     can be the prize), and ~1 chance hit is expected across 75
     board-draw pairs at Lotto's P(match 3). No systematic shift.
  3. Not the archive parser or a corrupt store. Re-parsed the three
     cached year pages for the draw in question and compared against
     `archive_results.json`: all three tiers agree exactly, main numbers
     and bonus. The three tiers also carry distinct number sets, so no
     tier is duplicating another.
  4. Not the ticket parse. Every board in the dump carries exactly its
     game's pick count - 309 Lotto boards at 6, 312 PowerBall at 5, 130
     Daily at 5, zero exceptions across all 561 tickets. A dropped number
     would have made matches systematically low, which is what the
     under-counting looked like, and it is not happening.
  What remains: the traced ticket reaches no paying division in ANY of
  its three pools for the draw it was bought for, yet the bank paid the
  next morning. Either the results SOURCE is wrong for that draw (the
  project has one archive source and `tools/verify_sources.py` cannot
  cross-check it before 2026-06-01, which is exactly where all four
  misses sit), or a payout can arise from something this model does not
  represent. Distinguishing them needs an INDEPENDENT results source for
  those four archive-era draws - a second site, since the official API
  does not reach back. That is a new dependency and is the user's call;
  nothing further can be settled offline.
  Second source fetched (2026-08-13), and it CLEARS the archive rather
  than convicting it. The previous note named the archive era as the lead
  because nothing could cross-check it; that lead is now dead.
  Two archive-era draws were checked against sites the project does not
  scrape (`thesouthafrican.com`, `za.lottonumbers.com`; the archive is
  `za.national-lottery.com`). Both agree EXACTLY with
  `archive_results.json` - all three Lotto tiers, six main numbers and the
  bonus ball, on 2025-10-01 and 2025-09-24. The stored results are right.
  A wrong turn, recorded because the correction is the useful part: a
  range check over all 1,431 stored draws reported 133 Lotto draws
  carrying numbers of 53-58, which looked like archive corruption
  confined to the Ithuba era and ending exactly at the 2026-06-01
  handover. It is not corruption - the independent source shows the same
  values, and lottonumbers.com states 58 as the highest number drawn in
  that period. The premise "SA Lotto is 6/52" was the error, not the
  data. **Do not add a 1-52 range assertion anywhere**: it would fail on
  133 real draws.
  So five causes are now eliminated (division table, date offset, archive
  parser/store, ticket board parse, results data itself), plus a sixth
  checked here: no purchase SMS names more than one game, so a payout
  cannot be for a second game bought in the same transaction - all 561
  carry exactly one `Played R...` line.
  What that leaves is a conclusion about the DOMAIN, not the code: a
  payout SMS is not always attributable to a computed win. The traced
  ticket reaches no paying division against numbers now verified twice,
  and was paid R10.50 the next morning anyway. Consequences for the
  build, which are the point of this item:
  - an unexplained payout is its OWN category on the page, beside
    "app says won" and "bank paid" - never evidence that scoring is
    broken, and never silently dropped.
  - the 15 refs where the app computes LOW remain unexplained and are the
    better lead now, being a difference in AMOUNT on tickets that did win
    - a pricing question rather than a matching one.

  **Shipped 2026-08-19.** `tickets.py::parse_payout()` reads the bank's payout
  wording beside `parse()`, through the one dump reader; `check.py::reconcile()`
  joins them per VAS reference and sorts every reference into seven categories
  in a fixed order; `tools/verify_payouts.py` holds INV-40..INV-47 with eight
  cases, each observed failing under its own `--break`. Spec:
  `docs/specs/LOTTO-0029-payout-reconciliation.md`, gated to its cap - two
  loops, three cold lanes each, 18 verified findings, all fixed.
  Measured on shipping: the bank has paid R8,332.70 over 225 references against
  R3,343.20 computed. 61 agree exactly, 15 computed LOW (by R315.50), 2 high
  (by R11.60), 142 have an entry nothing can score, 1 has no purchase SMS, and
  **4 are fully checkable, paid, and reach no paying division** - the leads,
  now in a category of their own rather than buried in the 142. Zero references
  where the app claims a win the bank never paid: it errs downward only.
  The original headline was written before the dump could hold a payout at all
  and is left as filed; LOTTO-0030 is what made them collectable, and the body
  above records the correction. The page surface is LOTTO-0032, blocked on this.

- ✅ [LOTTO-0030] **The import filter matched game names, so it excluded every payout SMS.**
  **Layman:** The command that copies lottery texts off the phone only looked for messages naming a game. The bank's "you won" texts don't name one, so 149 of them were skipped every time. Now they come across.
  Kind: fix.
  Source: in-session-2026-08-12.
  Shipped 2026-08-12 alongside LOTTO-0029 step 1.

  **The defect, in one line.** The documented adb import ran
  `--where "body LIKE '%lotto%' OR body LIKE '%powerball%'"`, and a payout SMS
  — "The winnings of R*amount* for ticket ref: VAS00000000000 will be paid in
  your account…" — names no game anywhere. Note also that `lotto` is not a
  substring of `lottery`. Every other message shape happens to name a game
  (`Played R… Lotto Plus 2`, `… to VAS… LOTTO`, `Your lotto transaction was
  unsuccessful`), which is why the gap survived: the filter looked complete
  because the messages it could see were complete.

  **Fix.** A third clause, `OR body LIKE '%VAS00%'`, in both copies of the
  command (`README.md`, `docs/specs/LOTTO-0001` §4.1). The VAS reference is
  common to all four shapes — every one of the dump's 575 records carries one,
  formatted `VAS00` + 9 digits — so it is simultaneously the widest and the
  most precise clause of the three, and it is already `Ticket.ref`, the join
  key scoring uses. `find_lotto_sms.py` gets `vas00` in `KEYWORDS` for the
  same reason: one `matches()` drives both thread discovery and the
  within-thread filter there, so the single addition lets an inspection run
  see a payout without dumping the rest of the inbox.

  **Measured after the change, against the phone:** the old list matched 386
  of 2,324 threads, the new one matches 560, and **149 of the additions are
  payout SMSes** — every one carrying both an amount and a VAS reference, 122
  distinct refs, spanning 2022-11-23 to 2026-01-14, R3,870.60 in total. That
  is the dataset LOTTO-0010 and LOTTO-0029 need, and it has never been in the
  dump.

  **Two claims this bullet made on 2026-08-12 were WITHDRAWN the same day, and
  the reason is worth keeping.** An early draft asserted (a) that thread
  discovery matched "0 of 25 threads", and (c) that `requestConversation()`
  no longer delivered history. Both were artifacts of reading
  `activeConversations()` too early: `requestAllConversationThreads()` fills
  the list ASYNCHRONOUSLY, and a 6-second wait returned a partially-loaded
  snapshot of 25 threads where the phone actually has 2,324. Re-measured at
  5, 10, 20 and 30 seconds the count is stable at 2,324 and the ORIGINAL
  eight-keyword list matches 386 — so discovery was never broken, and neither
  was the history pull. **The lesson for the next session: this D-Bus API has
  no completion signal, so any count taken from it is a lower bound until it
  stops moving.** Sample at two waits and compare before believing one.

  **A sampling-bias warning, from the same session.** Working off the
  partial list, two payout messages were visible and both happened to fall
  inside the archive window, which produced a confident and wrong conclusion
  that the payout source was immediately test-bearing. Against the full 149
  the split is 3 inside the window and 146 before it. Two samples agreeing is
  not evidence about a population.

  Privacy: payout SMSes carry the VAS reference and a rand amount, which per
  CLAUDE.md identify a ticket on their own. The sentinel VAS00000000000 is
  used in every example above, and `tools/verify_privacy.py` passes at full
  strength. Re-run it after the first widened import — this change widens
  what the dump holds, and so widens what a leak would expose.

  **Re-pulled over USB 2026-08-13, and the first pull found a false positive
  worth recording.** `VAS` is not a lottery namespace — it is Standard Bank's
  *value-added services* platform, and prepaid **electricity** rides on it with
  an identically formatted reference (`VAS` + 11 digits, prefix `00`, on every
  shape alike, so the reference cannot discriminate). The unrestricted `VAS00`
  clause pulled 993 records, 42 of them electricity: a `U: <n>kWh` purchase
  plus a token continuation reading "Enter tokens on SMS 1" that carries no
  `kWh` at all, which is why one exclusion would not have been enough. Two
  `NOT LIKE` clauses now bound it. **The pre-fix check missed this because it
  was run against the wrong population** — five marketing messages that
  happened to be to hand, rather than the phone's real corpus. A matcher is
  only tested by the population it will actually run against.

  **Final numbers:** 951 records (from 575), a strict superset — 0 of the
  original 575 missing — spanning 2022-11-09 to 2026-08-10, carrying **366
  payout SMSes**, far more than the 149 the KDE Connect probe suggested,
  because that probe could only ever see the newest message per thread.
  Deliberately KEPT: seven VAS messages naming neither a game nor a utility
  (`R… purchased for VAS…`, `R… deposited into Acc. … from VAS…`) — they may
  be lottery refunds, and if they are not, `parse()` returns `None` and they
  are inert. So the honest guarantee is "no message without a lottery-or-VAS
  marker crosses, and no known utility message crosses", NOT "only lottery
  messages cross"; LOTTO-0001 §4.1 now says exactly that, having previously
  claimed the stronger version.

  The re-pull immediately exposed a latent parser bug (LOTTO-0031) that no
  test could have caught while the dump was stale.

- ✅ [LOTTO-0031] **The SMS wording adopted the rebrand names and GAME_MAP did not, so those tickets vanished.**
  Found the moment the widened import brought fresh messages in, which is
  the point of LOTTO-0030 and a good argument for re-pulling more often.

  **The defect.** `tickets.py::GAME_MAP` translates the game name an SMS
  prints into `(game, plus_flag, pool_id)`. `parse()` returns `None` for a
  name the map does not hold, and `load()` drops a `None` silently. The June
  2026 rebrand renamed Lotto Plus 2 to **Lotto 5 Max** and PowerBall Plus to
  **XTRA**; three of the project's four name tables were updated at the time
  — `PAYOUT_SLUG` (backfill.py), `POOL_NAMES` (history.py) and the README's
  game list — and `GAME_MAP` was not, because until now no SMS had used the
  new wording. The first one arrived **2026-08-08**: a R200.00 ten-draw
  two-board `LOTTO 5 MAX` ticket, which parsed to `None` and was therefore
  never scored, never counted and never shown. A silently-dropped ticket is
  the failure class this project was built after hitting.

  **Fix.** Two aliases, `"lotto 5 max"` and `"powerball xtra"`, carrying the
  same values as the pre-rebrand names they replace. Aliases rather than
  replacements: the old wording is all over the archive era and must keep
  parsing. `entered_pools()` still derives the real pool set from the price
  (INV-8/INV-9), so the map's `plus_flag`/`pool_id` remain the fallback they
  always were — what the map is load-bearing for is the BASE GAME, which
  drives board parsing and scoring, and both aliases keep it.

  **Before:** `PARSE GAP: 561 purchase SMSes, 560 parsed` / 1 with wrong draw
  coverage — `tools/verify_coverage.py` red.
  **After:** 561 tickets, 1,238 entries, 0 with wrong draw coverage.
  `./local-CI.sh` 9 checks PASS. Both symptoms were the one ticket.

  **Worth carrying: the verifier caught this, and nothing else would have.**
  No test failed before the re-pull because no message in the old dump used
  the new wording — the bug was latent in the code and only a data refresh
  could expose it. INV-6's coverage check is what turned a silent drop into a
  red build. It also means the *next* wording change will be silent again
  until someone re-pulls, which is an argument for LOTTO-0003 (automatic
  ingest) beyond convenience: a stale dump hides parser rot.
  **Layman:** A ticket bought on 8 August was quietly ignored because the bank's text now calls the game "Lotto 5 Max" and the code only knew the old name — now fixed, and the ticket is scored.
  Kind: fix.
  Source: in-session-2026-08-13 (surfaced by LOTTO-0030's first re-pull).

- ✅ [LOTTO-0032] **Show the bank's own payout record on the page, beside what the app computed.**
  Kind: feature. Source: in-session-2026-08-19 (split out while speccing LOTTO-0029).
  Layman: the page shows what the bank actually paid you next to what this app
  worked out, so a difference is visible instead of hidden.
  Split out of LOTTO-0029 rather than folded into it. LOTTO-0029 puts the
  bank's payouts into the model and reconciles them; nothing puts the result
  on the page. `page.py` is a pure function from a model dict to one HTML
  string, so this is a rendering item with its own security surface, its own
  `tools/verify_page.py` cases and its own `--break` red-tests — which is why
  it is not carried inside the reconciliation build.
  The user's decision of 2026-08-13 is what it must render: a disagreement is
  FLAGGED LOUDLY, both figures shown, never resolved in the SMS's favour.
  LOTTO-0029 §5 INV-43 holds that for the model; this item holds it for the
  page.
  Two constraints inherited, neither guessable from the model alone:
  (a) the cardinal rule arrives here as a SEVEN-way split rather than the
  page's current two — `_money_cell()`'s "not checkable" vs `R0.00` becomes
  "app says won", "bank paid", "both agree", "paid, nothing scored",
  "paid, unexplained", "paid, no purchase SMS" and "computed, not yet paid",
  and none of them may render as any other;
  (b) INV-21 forbids a filter or control that puts ticket data in a query
  parameter, a fragment or a history entry, and a payout amount is ticket data.
  **Blocked by:** LOTTO-0029.
  Shipped 2026-11-11. A "Bank's record" tab, after Wins, lists every
  reference reconcile() does not call `agree`, with the bank's figure and
  the app's side by side, the category's words and the reason where one
  is known. Agreements are counted, not listed; no payout data says
  nothing was compared (the user's choices, 2026-11-11: own tab, count
  agreements). The tab and the wins' payment states read one set of
  records. serve.bank_view(); LOTTO-0002 INV-104; case
  verify_page.py::bank_record_shown with four breaks. Over the real dump
  on 2026-11-11: 224 agree, 4 differ.
  Not done: a `low` win still reads "paid" on the Wins tab; the new tab
  is where that difference now shows.
  Source: in-session-2026-08-19 (split out while speccing LOTTO-0029).

- ✅ [LOTTO-0033] **The app under-counts real money on 15 references, and 4 paid tickets reach no paying division.**
  Kind: investigate. Source: in-session-2026-08-19 (measured by LOTTO-0029 on shipping).
  Layman: the bank paid you more than this app works out, on tickets that did
  win. We now know exactly which ones — this is finding out why.
  **Split out of LOTTO-0029, which shipped the measurement rather than the
  fix.** `check.py::reconcile()` now names the affected references every run.
  Two populations, and they are different questions:
  - **15 references computed LOW, by R315.50 in total** (2 high, by R11.60).
  These tickets DID win and the amount is wrong, so it is a **pricing**
  question, not a matching one — `check.py::amount()` and the two pricing
  paths its era asymmetry forces are where to look.
  - **4 references fully checkable, paid, reaching no paying division.**
  LOTTO-0029 eliminated six causes against these: the division table, a date
  offset, the archive parser and store, the ticket board parse, the stored
  results themselves (checked against two independent sites), and a second
  game bought in one transaction. What remains may be a fact about the domain
  rather than a defect — a payout is not always attributable to a computed
  win — which is why `unexplained` is its own category and not an error.
  **Do not re-run the six eliminations**; LOTTO-0029's body records each with
  its method. 16 of the 17 amount disagreements are archive-era, which is the
  era `tools/verify_sources.py` cannot cross-check.
  **Read `docs/specs/LOTTO-0029-payout-reconciliation.md` §2 first** — the
  populations, the categories and how to list them are all there.
  Progress 2026-08-31 (LOTTO-0006). The archive now reaches back to the
  earliest purchase SMS, which changes the ground under this item in two ways.
  The 14 payout messages for 2023 tickets that this item's oracle argument
  rested on are scorable at last, and they scored: `agree` went from 61 to
  198 over the same 225 references.
  The two populations named here have NOT been explained and are now the whole
  remaining gap. 15 references computed LOW is unchanged. The 4 fully-
  checkable references reaching no paying division are unchanged. Computed
  HIGH rose from 2 to 4, so the pricing question has two more cases than the
  bullet records - and they arrived with the archive-era pricing path, which
  is this bullet's own stated place to look.
  `tools/verify_sources.py` still cannot cross-check the archive era, so that
  limitation stands. Do not re-run LOTTO-0029's six eliminations.
  Shipped 2026-10-30. The cause was scoring, not pricing and not the
  domain: from the 2025-09-24 draw the Lotto payout pages carry a plain
  `2` row, and two mains without the bonus win it (LOTTO-0001 INV-79).
  check.py scored those lines as losses. All the `unexplained`
  references and most of the Lotto `low` ones now agree exactly. The six
  earlier eliminations stand; none of them tested a match the current
  division set does not name.
  Source: in-session-2026-08-19 (measured by LOTTO-0029 on shipping).

- ✅ [LOTTO-0034] **Tell the user a ticket is about to run out, before the last draw.**
  **The project's primary job, and the least built of the five signs of success**
  (README § How you would know it works, item 1). Settled with the user
  2026-08-20 during discovery: they buy for ten draws at a time, and knowing
  when to re-buy is the main reason the tool exists. The earlier framing —
  surface wins before the 365-day claim deadline — was never the main need.
  A tray notification a draw or two before the last one, NOT a page panel: the
  user's stated requirement is to find out without going to look. Reuses the
  notification path LOTTO-0019 built and LOTTO-0028 is extending; those two are
  the dependency, since a notification is only as timely as the refresh behind
  it.
  The data already exists: `draws_remaining` is in the model and rendered as a
  column by `page.py`. What is missing is the DATE of an entry's final draw and
  anything that reaches the user unprompted. Deriving the final-draw date needs
  the draw calendar per pool, which `history.py` has for past draws but not for
  future ones — that is the real unknown and should be measured before design.
  Not yet specced. spec-format.md §1 probably applies: it crosses the watcher,
  the supervisor and the tray, and gets the timing wrong in a way the user
  notices.
  Progress (2026-08-22): the stated unknown is measured and gone, and one
  stated dependency is false.

  The draw calendar IS projectable. Measured from `archive_results.json`
  rather than recalled: Lotto draws Wed and Sat, PowerBall Tue and Fri,
  Daily Lotto every day. Training the weekday rule on 2025 alone and
  predicting the 333 draws of Jan to Jul 2026 gives the right count in
  every pool, with one date wrong in 19 months (a Wed Lotto draw that ran
  on the Thursday) and one known hole (no Daily Lotto on 2025-12-25).

  The final-draw DATE needs no results data at all. It is fixed at
  purchase: the ndraws-th calendar draw on or after the ticket start.
  Computed both ways against the live dump - through `history.covered()`
  and from the ticket alone - the two agree exactly. So LOTTO-0028 is NOT
  a dependency of this item, contrary to the body above: a re-buy warning
  is a function of the calendar and the clock, not of the refresh behind
  it. LOTTO-0019's notification path is still the delivery route, and
  `tray.py`'s existing 5s QTimer only checks that the server is alive.

  Two tickets are mid-run today, so the feature has something to say on
  day one.

  User decisions (2026-08-22): warn when 2 draws remain, and say it once
  rather than repeating. Say-it-once introduces persistent state, which
  against 561 mostly-expired tickets is the edge case that needs deciding
  on paper - a naive first run either notifies for hundreds of dead
  tickets or silently seeds hundreds of already-told records.

  spec-format.md section 1: four of the five triggers fire (a contract
  something binds to, three or more subsystems, a real design choice,
  edge cases nobody can hold in their head), so this is specced before
  any code.
  Resolved (2026-08-22): shipped. `expiry.py` holds the draw calendar and two pure functions importing nothing of the project's (INV-50); `supervise.py` gained `expiry_notice()`, `expiry_notices()` and `expiry_state_path()`, so the wording, the selection and the state file are all checkable from a headless script; `tray.py` gained a date guard in `sync()` and five lines that decide nothing. `tools/verify_expiry.py` holds INV-49 to INV-56 - eight cases, all passing, each observed failing under its own `--break` (nine breaks). It joins local-CI.sh's data-dependent lane, taking that group from four to five and the test suite from seven scripts to eight. The spec's predicted figures came back unchanged from the verifier: the calendar matches history 170/171, 171/171 and 597/597, and matches real finished tickets 257/260 exactly with 3 off by one. Walked forward against the live dump, the first notice fires 2026-09-02 for the PowerBall ticket and 2026-09-03 for the Lotto one, each said exactly once - verbatim the specimen sentence §4.7 predicted. The lower bound proved load-bearing rather than theoretical: `--break no_lower_bound` produces 559 notices against the real 561-ticket dump.
  **Layman:** The app tells you your ticket is nearly used up so you can buy the next one, instead of you having to remember.
  Kind: feature.
  Source: user-discovery-2026-08-20.

- ✅ [LOTTO-0035] **Show the numbers chosen beside the numbers drawn.**
  Sign of success 2 (README § How you would know it works). **Correction (2026-08-20, before any code was written): this was filed as "the cheapest item, a rendering change alone" and that was wrong.** The claim came from grepping `serve.py` for `"boards":`, which exists — as `len(t.boards)`. The model carries the board COUNT, never the numbers. `page.py` does render `boards` nowhere, so that half of the grep held; the conclusion drawn from it did not. Both halves therefore need `build_model()` work, and the item is not free. Recorded rather than quietly corrected, because "the data is already there" is exactly the kind of claim that gets planned around.
  The drawn half is not: `history.py` holds `main` and `special` per draw, but
  the model carries no per-entry draw detail, so `serve.py::build_model()` has
  to put it there first. Keep the two halves in one item — a page showing your
  numbers with nothing to compare them against is worse than showing neither.
  Watch the cardinal rule: an entry that could not be scored has no drawn
  numbers to show, and the cell must say so rather than rendering blank
  (page.py `_money_cell` and `_draws_cell` are the pattern to copy).
  Resolved (2026-08-20): shipped. `check.py::check()` reports the numbers it
  matched — the board's mains, its special, and the draw's mains and special —
  so `serve.py` re-derives nothing about scoring. `build_model()` carries each
  entry's boards; `page.py` gains `_balls()`, `_numbers_cell()` and
  `_boards_cell()`, and renders "Your numbers" and "Drawn" on the wins table and
  "Your numbers" on both outstanding tables. The special is styled apart from
  the mains, or a PowerBall ticket reads as a six-main-number ticket.
  Numbers are left in ticket and draw order rather than sorted: that is what was
  actually played and actually drawn, and LOTTO-0001 already records that the two
  results sources differ in ordering, so sorting would invent an agreement.
  Holds INV-48 (LOTTO-0002 §5, §11 row added). `tools/verify_page.py` goes 17
  cases to 18 and 31 breaks to 33, both new breaks red-tested.
  The filing claim that this was "a rendering change alone" was wrong and is
  corrected in the body above rather than deleted.
  Second time `--break` has found a defect in a CASE rather than in the code: the
  absence break first patched `page._balls` and the case stayed GREEN, because
  `_boards_cell()` answers the empty case itself and never calls it. The
  assertion was being satisfied by a path the break did not touch, which is
  indistinguishable from a working red test until you look.
  `./local-CI.sh --force`: PASS, all eleven checks, privacy at full strength.
  **Layman:** The page shows the numbers on your ticket next to the numbers that actually came up.
  Kind: feature.
  Source: user-discovery-2026-08-20.

- ✅ [LOTTO-0036] **Total cost against winnings over a period the user chooses.**
  Sign of success 4 (README § How you would know it works), and **the one with
  nothing built at all** — verified 2026-08-20: no occurrence of year, month or
  any period concept in `page.py`, `serve.py` or `check.py`.
  The user asked for a specific year, year to date, a specific month, month to
  date, and similar. Today § Spend against winnings reports exactly three
  lifetime figures: spent on scorable entries, won on those same entries, and
  lifetime spend across every entry.
  The hard part is not the arithmetic, it is which date a figure belongs to.
  A ticket bought in January covering ten draws wins in February: the cost falls
  in one period and the winnings in another, and summing both by purchase date
  quietly misstates every period. Decide that with the user before building.
  INV-16's compared-spend rule (spend is compared over CHECKABLE entries only)
  has to survive the split, or a period total silently becomes lifetime-shaped.
  Resolved (2026-08-27): shipped. `serve.py::period_buckets()` (pure, both data
  sources injected), `page.py::_periods_section()` with the client-side selector,
  and a new data-dependent verifier `tools/verify_periods.py` — INV-57..INV-60,
  four cases, five breaks, each observed failing under exactly its own break.
  Specced first at `docs/specs/LOTTO-0036-period-totals.md`, gated by
  review-contract: two loops, three cold lanes each, 18 verified findings all
  fixed, cap reached.
  The attribution rule was the user's call on 2026-08-27, shown three options:
  money belongs to the period of the DRAW, never of the purchase.
  Measured against the live dump: 22 buckets (2 years, 20 months, 2025-01 to
  2026-08); months and years each reconcile exactly to the compared spend of
  1106350c with 16000c held as the no-result residue.
  Two things NOT done, deliberately. The periods start 2025-01 because the
  comparison keeps INV-16's population, which is ~38% of lifetime spend —
  LOTTO-0006 is the unlock, and earlier periods are absent rather than shown as
  R0.00. And the cases went in a NEW verifier rather than `tools/verify_page.py`,
  because nothing in that file calls `build_model()` at all; see LOTTO-0007 (o).
  **Layman:** See what you spent and won in any month or year, not just over all time.
  Kind: feature.
  Source: user-discovery-2026-08-20.

- ✅ [LOTTO-0037] **Explain the 15 references where the app computes low, and the 4 scorable tickets it missed.**
  Sign of success 5 (README § How you would know it works). **The bar settled
  with the user 2026-08-20 is NOT that the figures match — it is that nothing is
  a mystery.** Every disagreement falls into a named reason and the unexplained
  pile is empty. That is deliberately compatible with LOTTO-0029 §7's refusal to
  assert a count that is true today and is not a contract.
  The population, from LOTTO-0029 §2: lifetime R3,343.20 computed against
  R8,332.70 paid, a gap of R4,989.50. Most of it is honest — 142 of 147 silent
  references involve an entry nothing can score, and LOTTO-0006 is the unlock.
  What this item owns is the residue: 15 references where the app computes LOW,
  and 4 fully scorable tickets that reached no paying division.
  The one figure that must not move: ZERO references where the app claims a win
  the bank never paid. The app may under-report; it may never over-report. If a
  fix makes that number non-zero it is the wrong fix.
  Overlaps LOTTO-0033, which owns the same residue from the pricing side —
  check it before starting, and merge rather than duplicating.
  Progress 2026-08-31 (LOTTO-0006). The unlock this bullet names has landed,
  and it did what the bullet predicted: the 142 silent references it called
  honest are now 3, and the unexplained difference fell from R4,989.50 to
  R338.40. The figure this item says must not move has not moved - `unpaid`
  is still ZERO.
  The residue this item OWNS is unchanged, and is now the whole of the gap:
  `low` still 15, `unexplained` still 4. One number moved the wrong way and it
  is new evidence rather than a regression - `high` rose from 2 to 4 (the bank
  paid, but less than the app computes). That is not a breach of the never-
  over-report rule, which is about a win the bank never paid at all, but it is
  two more cases for the pricing question LOTTO-0033 owns.
  Re-measure before starting: `python3 check.py` prints the census, and the
  archive era is now priced from real payout pages rather than being skipped.
  Shipped 2026-10-30. Sign 5's bar is met with one limit: every
  remaining `low` and `high` carries a named reason (LOTTO-0029 INV-80),
  and `python3 check.py` prints them. `unexplained` and `unpaid` are
  empty. The limit is the `no_message_for_draw` reason: the app computes
  a win and the dump holds no bank message, which only a bank statement
  can settle. Follow-ups are filed for the Daily Lotto reasons and for
  stale SMS data.
  **Layman:** Work out why the app's figures disagree with what the bank actually paid, so nothing is left unexplained.
  Kind: investigate.
  Source: user-discovery-2026-08-20.

- ✅ [LOTTO-0038] **Migrate the roadmap to the Ants store and make it the source of truth.**
  **Four commits on 2026-08-20 carry the prefix `LOTTO-0034` and this is the
  item they mean.** That id was written into commit subjects before any item was
  filed, and the allocator later gave `LOTTO-0034` to the re-buy notification.
  The commits are pushed and are not being rewritten; read `LOTTO-0034:` in
  `git log` for 2026-08-20 as this item. Filed as the correction rather than
  left as a silent mismatch.

  Migrated with `roadmap_migrate` (ants-v1, 33 items, `store_backed: true`).
  `roadmap_query` now answers `source: "store"`. Writes go through `roadmap_log`,
  reads through `roadmap_query` by id.

  Measured before touching the real file, in an isolated throwaway copy: all 33
  ids and statuses survive the render identically, nested sub-bullets keep their
  indentation, and the file grows 1603 to 1631 lines as the two id dialects
  normalise into one.

  One real defect found that way and pre-empted: the renderer keeps only the
  FIRST sentence of a `Layman:` line and discards the rest permanently. This
  item's own predecessor line was rewritten to one sentence before rendering, so
  nothing was lost. Filed as Ants MCP feedback with a repro, along with the
  misleading `file_ahead_of_store` flag and the absence of any deregister verb.

  CLAUDE.md's conventions were rewritten to match and gated with
  `review-contract` (genre standard, 3 loops, 16 verified findings, all fixed) —
  `docs/reviews/CLAUDE-md-review-2026-08-20.md`. The gate reached a VIOLENT cap:
  4 of loop 3's 6 findings landed on text the run itself wrote, so the document's
  review is closed rather than continued.
  **Layman:** The roadmap now lives in a database and the file is generated from it, so every project follows one format.
  Kind: chore.
  Source: user-request-2026-08-20.

- ✅ [LOTTO-0051] **Two of sign 4's four promised period kinds are not really on offer.**
  Found by RUNNING the page against real data on 2026-09-01, not by reading.
  README s4 promises four kinds: a given year, year to date, a given month,
  month to date. The dropdown offers 5 years and 46 months, and two of the
  four are missing in substance.

  - "Month to date" is not offered AT ALL on a day before the current
    month's first draw has been scored. Measured on 2026-09-01: the newest
    month in the list is August 2026. That is the deliberate "a period
    nothing can score is not offered" rule working correctly, but the
    promised choice is simply absent and nothing on the page says why.
  - "Year to date" is offered only as `2026`, immediately above `2025`. The
    label reads as a complete year. A user comparing the two is comparing
    eight months against twelve, and nothing says so - which matters more
    here than usual, because the primary user is partially sighted and
    scans labels.

  The fix is a labelling and an empty-state decision, not arithmetic: the
  figures themselves reconcile (INV-57 to INV-60 all hold). Options worth
  weighing: label the current period "2026 so far" / "September 2026 so
  far", and decide whether a current month with nothing scored yet should
  appear with a reason rather than not appear.
  Decided by the user 2026-09-28: label the current year and month "so
  far" ("2026 so far", "September 2026 so far"), and show the current
  month even before a draw in it is scored, with a note saying nothing
  has been checked yet.
  Design drafted 2026-10-08, not yet written into a spec. LOTTO-0036 INV-60
  stands: no bucket for a period nothing scored. A new pure
  serve.py::mark_current(periods, today) relabels the buckets keyed by today's
  SAST year and month to "2026 so far" and "October 2026 so far", and touches
  no other label. When no month bucket carries today's key it adds
  periods["current_month"] = {key, label} and NO bucket. page._periods_section()
  renders that as an option and a row saying nothing in that month has been
  checked yet, with no money cell. Month only, per the decision; an unscored
  current year gets nothing. LOTTO-0036 INV-71 (tools/verify_periods.py case,
  break current_unlabelled) plus a tools/verify_page.py case with break
  unscored_month_shows_zero. Specs: LOTTO-0036 s3, s4.5 to s4.7, s5, s7, s10.
  Shipped 2026-10-15. serve.mark_current() labels the current year and
  month "so far"; an unscored current month is offered with a no-money
  row (LOTTO-0036 INV-71). With nothing scored at all, only the
  no-period notice shows (the user, 2026-10-15).
  **Layman:** The page cannot show you this month so far, and last year sits next to a part-year labelled as if it were whole.
  Kind: fix.
  Source: verify-delivery-2026-09-01 sign 4.

- ✅ [LOTTO-0052] **The README's unexplained-difference figure is stale, and the figure itself is measured wrongly.**
  Two separate things, found by running check.py on 2026-09-01.

  The README (line 44) says the unexplained difference fell to R338.40.
  The run today reports R336.90, over 4 unexplained references plus 1
  no_ticket. Small, but it is the headline number for sign 5 - the one
  sign the project openly reports as OPEN - so it is the figure a reader
  checks progress against.

  More importantly the figure is measured in a way LOTTO-0042's deferred
  MEDIUM says is wrong: check.py:462 folds `computed_cents: None` -
  meaning nothing could be scored - into the printed computed total via
  `or 0`, and check.py:473 then labels the whole remainder "unexplained".
  LOTTO-0029 s2 says most of that difference is in fact explained. So
  closing LOTTO-0042 will change the number sign 5 is judged by, and the
  README should be updated from the corrected figure rather than from
  this one. Do them in that order.
  Resolved 2026-09-02 with LOTTO-0042, in the order this item asked for. The
  measure was corrected first; the README then dropped the figure rather than
  re-taking it, because it is re-measured on every run and goes stale the same
  way (documentation.md 2.3). It now points at `python3 check.py`. The dated
  LOTTO-0006 records in CHANGELOG.md, ROADMAP.md and the LOTTO-0029 spec are
  left as written; the spec carries a new dated note saying the two figures are
  not comparable.
  **Layman:** The number quoted for what we cannot explain is out of date, and the way it is calculated overstates it.
  Kind: doc-fix.
  Source: verify-delivery-2026-09-01 sign 5.

- ✅ [LOTTO-0053] **Document parse_page's second failure mode in LOTTO-0001 s6.**
  LOTTO-0001 s6 says of a markup change: "backfill.py::parse_page() returns
  an empty dict, which surfaces as a game with 0 draws", and cites the
  slug rename as the case that already happened. That is still true and is
  now incomplete.

  LOTTO-0050 added ball-shape validation, so there is a second, more
  dangerous mode s6 does not describe: a row whose ball ROLES no longer
  parse (one appended CSS class demoting the PowerBall into the main
  numbers) is now SKIPPED with a printed "SKIPPED <slug> <date>: N main
  ball(s)..." line, where previously it was accepted as a well-formed
  record and scored every archive-era PowerBall line one match high.

  The spec should carry that mode and the new SHAPE table, so a future
  reader knows the skip line exists and what it means. Not fixed in the
  LOTTO-0050 pass because adding a failure mode is authoring rather than a
  mechanical correction, and this project gates authoring edits to a spec.
  Resolved 2026-09-06. LOTTO-0001 section 6 now carries both markup
  failure modes. The first is unchanged (a row that stops parsing yields an
  empty dict and a game with 0 draws). The second is new prose: a ball whose
  CSS class no longer identifies its ROLE produces a WELL-FORMED wrong
  record, which is INV-1's failure arriving where INV-3's overlap check
  cannot see it. The bullet names `backfill.py::SHAPE` as the guard, what it
  is keyed on, and the printed skip line, so a reader meeting that line knows
  the draw is absent from the archive rather than wrong in it.

  CLAUDE.md rule 14: checked. The edit describes behaviour the code already
  has, so no conformer builds anything different from it; no gate run.
  **Layman:** The spec lists one way the results scraper can go wrong; there are now two.
  Kind: doc.
  Source: review-code-2026-09-01 lane results-sources; verify-delivery follow-up.

- ✅ [LOTTO-0054] **Two contract conflicts the review lanes surfaced and could not resolve.**
  Both need a decision rather than an edit, so neither was fixed. Both
  want `review-contract`, not a code change.

  1. LOTTO-0036 s6 says that when the period record is empty "The section
     renders its caption and no table". page.py:299 returns "" and renders
     NEITHER. Returning nothing is arguably the safer reading of the
     cardinal rule - a caption over no table still invites "so I won
     nothing" - so the code may be right and the spec wrong. Nobody can
     tell from the documents.

  2. CLAUDE.md states the cardinal rule as "An empty page is correct only
     when it carries a notice naming why", which reads as a SUFFICIENT
     condition. LOTTO-0002 s6 adds prohibitions CLAUDE.md does not carry:
     no ticket table, no zero total, no empty wins list. That gap is what
     let LOTTO-0050's CRITICAL ship - a page that had the notice and
     rendered R0.00 underneath it satisfied CLAUDE.md's phrasing exactly.
     Whichever wording survives, the two must say the same thing.
  Progress 2026-09-02. Half 1 is CLOSED by a user decision: the periods section
  renders its heading plus a sentence saying no period has a scored draw yet and
  that this is not a total of zero. Neither document was right - the spec asked
  for a bare caption, the code rendered nothing, and both invite the reading the
  cardinal rule forbids. page.py and LOTTO-0036 s6 now say the same thing, and
  the gate that edit owes is LOTTO-0064.

  Half 2 is split out as LOTTO-0063, because it needs a `review-contract` run on
  CLAUDE.md and this session did not run one. (This said LOTTO-0062, which is the
  unrelated SMS-sender item; LOTTO-0063's own body names itself as this half.)
  Resolved 2026-09-06. Both halves are now owned elsewhere, so this item
  holds nothing of its own. Half 1 was settled by the user and built; the gate
  that edit owes is LOTTO-0064. Half 2 is LOTTO-0063, which carries the same
  conflict and the `review-contract` run it needs. Closing this rather than
  leaving it open as a pointer to two live items: an open bullet whose whole
  content is "see those two" reads as unstarted work.
  **Layman:** Two places where two of our own documents disagree and someone has to choose.
  Kind: investigate.
  Source: review-code-2026-09-01 lanes page-renderer and build-and-periods.

- ✅ [LOTTO-0055] **The nine verifier scripts have never been audited, and they are half the tree.**
  `tools/verify_*.py` is 4,491 lines across nine scripts - 51% of the
  repository - and it IS this project's entire test suite; there is no test
  runner behind it. It was deliberately excluded from the 2026-09-01
  review-code sweep, because test-suite quality is `review-tests`' question
  rather than review-code's, and that skill has never been run here.

  So nothing has ever asked of these scripts: does each verify what it
  claims, does it run at all, and does running it hurt. That matters more
  than usual because the project's own convention is that the exit code is
  the signal and the printed counts are dated snapshots - a verifier that
  exits 0 having asserted nothing would be invisible, and it is the exact
  shape of the failure the whole project is built to avoid.

  `tools/verify_page.py` alone is 2,068 lines and would need splitting
  across lanes. Run `review-tests`; it also runs the suite once for a
  baseline, which review-code does not.
  Resolved 2026-09-02. The audit this item asked for ran. Its lane
  reports are in `docs/reviews/` (the five `chunk-*.md` files plus
  `test-audit-2026-09-02-measurements.md`), and its findings were filed as
  LOTTO-0067 to LOTTO-0075, all now closed. The item stayed open only
  because nothing flipped it when the audit landed; corrected here rather
  than left as a false open.
  **Layman:** The tests that check everything else have never themselves been checked.
  Kind: test.
  Source: review-code-2026-09-01 coverage gap.

- ✅ [LOTTO-0056] **Documents the project is expected to have and does not.**
  Checked on 2026-09-01. Each is absent; each is a separate decision, so
  this bullet is a list rather than one job.

  - **`docs/design.md`** - `~/.claude/workflow.md` s 4 makes a project's
    design document the output of its design gate, and s 8's table names
    that path. This project has eleven specs and no design document, so
    there is nowhere that says what the whole thing is FOR at a level above
    one feature. The README's "How you would know it works" is the closest
    thing and is doing that job informally. Authored directly and gated
    with `review-contract --genre adr`, per CLAUDE.md 14a.
  - **`LICENSE`** - the repository is public and has none, so by default
    nobody may legally reuse it. A deliberate choice is fine; the absence
    of one is not.
  - **`docs/decisions/`** - no ADR directory. Several load-bearing choices
    currently live only as prose inside CLAUDE.md's "Load-bearing
    decisions" section: money in whole cents, the reference as the unit,
    the three-valued `computed_cents`, draw-period rather than
    purchase-period attribution. Those are ADRs in everything but filing.
  - **`.claude/code-pairs.json`** - the pair list `close-findings` walks
    every sweep. Absent, so that step is skipped. This project HAS such
    pairs and knows it: `watch_sms.py::INCLUDE` with LOTTO-0001 s4.1's adb
    WHERE clause, `TIER_PRICES` with LOTTO-0009 s4.2's table, `DRAW_DAYS`
    with the real draw calendar. Writing them down makes the next sweep
    check them for free.
  - **an audit config** - `check-code` found none at any of its three
    paths, so every run uses defaults. LOTTO-0007 (u) is the related
    question of which lint contracts this project actually wants.
  Progress 2026-09-02. LICENSE is DONE: the user chose MIT and the file is in
  the repository, so the public repo is now legally reusable rather than
  reserved by default.

  .claude/code-pairs.json is confirmed absent - `close-findings` looked for it
  this session and skipped that step, exactly as this bullet predicts.

  Still open: docs/design.md, docs/decisions/, the pair list itself, and an
  audit config.
  Progress 2026-09-06. `.claude/code-pairs.json` is DONE. Seven pairs, each
  site verified to exist on the day it was written: the SMS admission filter
  against LOTTO-0001's adb clause, `TIER_PRICES` against LOTTO-0009's table,
  `DRAW_DAYS` against observed history, the four game-name tables that the
  June 2026 rebrand desynchronised, the port precedence in `serve.py` and
  `supervise.py`, the ball-colour selectors against `GAME_MAP`'s game strings
  (new with LOTTO-0076), and each verifier's break names against the spec
  clauses citing them. Four of the seven have a recorded failure behind them
  rather than a guess.

  Still open: `docs/design.md`, `docs/decisions/`, and an audit config. Each
  is a separate decision, and the first two are authoring jobs that owe a
  `review-contract` gate of their own.
  Decided by the user 2026-09-28: write all three - an audit config,
  docs/design.md (gated as an ADR), and docs/decisions/ with the
  load-bearing choices moved out of CLAUDE.md prose.
  Decided by the user 2026-10-15, refining the 2026-09-28 decision now
  that the load-bearing decisions live in .claude/rules/architecture.md
  (the 2026-10-08 trim): each gets its own record in docs/decisions/ with
  the full reasoning, and architecture.md keeps a one-line rule per
  decision with a link, so a session opening code still sees every rule.
  Shipped 2026-10-15; the last three parts landed. docs/design.md,
  gated by review-contract (genre adr, three loops, calm cap, nothing
  deferred; log in docs/reviews/design-loop-log.md). docs/decisions/
  ADR-0001 to ADR-0013, moved verbatim from .claude/rules/architecture.md,
  which keeps one rule line per decision with a link (the user's
  2026-10-15 choice). tools/audit/ holds check-code's config.
  **Layman:** A few standard files are missing, including a licence on a public repository.
  Kind: doc.
  Source: session-audit-2026-09-01 missing-documents sweep.

- ✅ [LOTTO-0057] **A nested archive_cache/archive_cache/ exists and nothing in the code can produce it.**
  Still present on 2026-09-01: `archive_cache/archive_cache/` holding 14
  `payout-lotto-5-max-*.html` files whose names also appear one level up.

  The results-sources review lane tried to account for it and could not.
  No module calls `os.chdir` (0 hits repo-wide), and running any documented
  command from inside `archive_cache/` does not explain it: `payouts()` is
  reached only for archive-source draws, and with no `archive_results.json`
  and no dump in that directory `tickets.load()` would raise before any
  draw was scored. That leaves an ad-hoc `python3 -c`, an older revision of
  the path construction, or a hand copy.

  What can be said without diagnosing it: nothing in the code can DETECT
  it, and if the working directory ever were that folder those files would
  be read as authoritative cache and never expire. That is the concrete
  argument for LOTTO-0041's path-anchoring fix. Decide whether to delete
  the directory, and anchor the paths either way.
  Resolved 2026-09-06, on the user's decision to delete it. Both halves of
  this item turned out to be already-answered or answerable by measurement.

  The path anchoring is ALREADY DONE and was when this item was written:
  `backfill.py` derives its cache and archive paths from the module's own
  directory, so no run of this code can create a nested copy whatever the
  working directory is. LOTTO-0041 closed that. Nothing further was needed.

  The directory itself was NOT what this item assumed. Its files were said to
  be copies of files one level up; they are not - all fourteen differ from
  their outer namesakes. Measured before deleting anything: the differences are
  site chrome only - the advertising client id, the current jackpot banner and
  its countdown - and the PAYOUT DIVISION TABLES, the only thing `check.py`
  reads these pages for, are byte-identical across all fourteen pairs. So the
  nested set was the same pages re-fetched on a later day.

  That also dates it. The nested copies carry a promo for a draw about eleven
  days after the one the outer copies carry, so whatever made them ran roughly
  eleven days after the outer set was fetched, from a working directory inside
  `archive_cache/`. Consistent with the ad-hoc `python3 -c` this item guessed
  at, and it cannot recur now the paths are anchored.

  Deleted. Nothing was lost: the outer copies remain and are what the code
  reads. No refetch cost, because the deleted files were duplicates rather
  than cache entries the code would go looking for.
  **Layman:** There is a duplicate cache folder inside the cache folder, and we do not know what made it.
  Kind: investigate.
  Source: review-code-2026-09-01 lane results-sources open question.

- ✅ [LOTTO-0060] **Nothing on disk says what v1.0.0 contains, so no session can work toward it.**
  Searched every tracked `.md` and `.py` on 2026-09-02 for a version scope,\nmilestone or release grouping: NO match anywhere, and the project carries no\nversion string at all. LOTTO-0015 is described as \"still why no release is\ncut\", which is a clue and not a definition.\n\nSo an instruction to \"work on what gets us to v1.0.0\" cannot be executed. A\nsession either stops and asks, or guesses - and a guessed release scope is\nthe kind of decision that is expensive to reverse once items have been\nworked in its order.\n\nWHAT THIS ITEM NEEDS FROM THE USER, not from a session: which of the open\nitems are v1.0.0 and which are later. A reasonable starting proposal, for\nthe user to accept or redraw rather than for a session to adopt: LOTTO-0015\n(packaging) is the obvious gate, since an unpackaged tool has no release to\ncut; the five signs of success in `README.md` are the project's own\ndefinition of working, so any sign still open is a candidate; and the\nreview-fix backlog is quality rather than scope, so it does not obviously\nbelong to any one version.\n\nOnce settled, record it where a session will find it without asking - a\nversion field on the items themselves, or a section per release - and give\nthe project a version string so `cut-release` has something to bump.\n\nSTANDING WORK ORDER, set by the user 2026-09-02 and recorded here because\nit governed no document before. In order:\n  1. outstanding fixes from any and all reviews, backlogged items included -\n     that is LOTTO-0007's open letters and LOTTO-0040..0049;\n  2. open roadmap items that get us to v1.0.0 - BLOCKED by this item;\n  3. open roadmap items toward the version after that - blocked for the same\n     reason.\nPriority 1 is startable today and is where a session should go while 2 and 3\nare undefined. This order is the user's current call, not a permanent rule;\ncheck with them before treating it as settled far in the future.
  SETTLED by the user 2026-09-06, answering this item's one question.

  **v1.0.0 is all five signs of success, packaging, and the review backlog.**
  Everything currently open belongs to it. The user was shown four options -
  sign 5 plus packaging, packaging alone, tagging today's state, or the whole
  board - and chose the whole board.

  Two consequences a session can act on immediately. The standing work order's
  priorities 2 and 3 are no longer blocked and no longer distinct: every open
  item is v1.0.0 work, so after priority 1 there is no scope question left to
  ask. And nothing needs a per-item version field, because the partition is
  "open" against "shipped", which the roadmap already carries.

  What remains of THIS item is the smaller half: the project still carries no
  version string anywhere, so `cut-release` has nothing to bump. That is why
  this is in-progress rather than closed. It is not urgent - LOTTO-0015
  (packaging) is in scope for the same release and is where a version string
  naturally lands.
  CLOSED 2026-11-05. Both halves are done.
  The version string: LOTTO-0081 added `VERSION` and `.claude/bump.json`,
  and 0.1.0 was cut on 2026-10-30. This item was not closed then.
  The scope: the user confirmed the 2026-09-06 decision on 2026-11-05, with
  one change. v1.0.0 is LOTTO-0015, LOTTO-0021, LOTTO-0028 and LOTTO-0032.
  LOTTO-0079, filed after the decision, goes to the version after 1.0.0.
  An item filed from now on is not v1.0.0 work unless the user says so.
  Scope changed by the user, 2026-11-18: the four items named on
  2026-11-05 all shipped by 0.2.0, but v1.0.0 now also waits for the page
  to look professional and production-ready: LOTTO-0100 and LOTTO-0101.
  Until then each release raises the MINOR number
  (docs/standards/versioning-overrides.md).
  Changed by the user, 2026-11-18, later the same day: releases before
  1.0.0 follow the machine-wide versioning standard. A feature raises
  the MINOR; fixes alone raise the PATCH. The project's own every-0.x-
  raises-the-MINOR rule is withdrawn.
  **Layman:** We have never written down which jobs have to be finished before we can call this version 1.0.
  Kind: release.
  Source: user-decision-2026-09-02.

- ✅ [LOTTO-0076] **Dark by default, thirteen themes, and balls coloured by game.**
  The user tested the page and reported the white background as blinding, and
  asked for a dark theme, the coloured balls the operator uses, and several
  themes applied instantly from a settings control.

  Dark is the default IN THE STYLESHEET - the `:root` palette, not a theme
  chosen by script - so a page that runs no JavaScript is already dark and
  there is no white first paint to flash past. Colour is stated once as eleven
  named roles and every rule reads a variable, so a theme is a row in
  `page.py::THEMES` rather than a second stylesheet.

  Thirteen themes: Dark, High contrast, Warm dark, Nord, Dracula, Gruvbox,
  Tokyo Night, Catppuccin Mocha, Monokai, Solarized Dark, Light, Solarized
  Light, Sepia. The named ones take their background, foreground and accent
  hexes from the palettes they are named after; the two notice surfaces are
  derived tints in every theme, because no palette publishes a warning
  background and claiming provenance for an invented one would be false.

  Balls are coloured by GAME and ROLE, which is the distinction the operator's
  own archive markup makes - its rows carry `lotto ball`, `lotto bonus-ball`,
  `pb ball` and `powerball`, and no per-number colour. Their colours are held
  still across themes, and each ball states its own background and its own
  foreground, so no theme can decide whether a number is visible.

  The choice is stored in the browser as a theme NAME and applied in `head`
  before the body exists. It is deliberately not routed through
  `POST /settings`: that would give `settings.json` a second writer for
  something the tray never reads. It reaches no URL, so INV-21 is untouched.

  INV-62 and INV-63 are new, checked by `tools/verify_page.py`'s
  `theme_is_dark_and_readable` and red-tested by three breaks. Writing the case
  found a defect in the case rather than in the code for the third time: the
  option scrape was unscoped and collected the game, pool and period filters
  too, which are ticket data - so it both failed wrongly and would have printed
  ticket data in its own failure message.

  Two of the author's own palettes were caught below the readability floor by
  the case's contrast assertions and were corrected before it went green.
  **Layman:** The page opened white and was painful to look at; it now opens dark and you can pick from thirteen colour schemes.
  Kind: accessibility.
  Source: user-request-2026-09-06.

- 🚧 [LOTTO-0079] **Ask contributors for their own bank's lottery SMSes, so banks other than Standard Bank can be read.**
  Requested by the user 2026-10-15. Today the parser, the admission filter
  (watch_sms.py::INCLUDE and LOTTO-0001 s4.1's adb clause) and LOTTO-0062's
  sender rule all know only Standard Bank (README.md says so).

  Two parts, in order:
  1. A way to ask. A GitHub issue template (.github/ISSUE_TEMPLATE/) and a
     README section saying which messages are needed: a purchase and a
     payout, per era if the bank changed its wording.
  2. Per-bank reading. Each bank gets its own parser, admission terms and
     sender names. Likely three or more subsystems, so it needs a spec.

  Privacy is the hard part, because the repo is public. A real SMS identifies
  a ticket by its numbers, date and amount alone (CLAUDE.md s Privacy). The
  template must ask for a REDACTED sample: reference replaced by the
  sentinel VAS00000000000 (or that bank's equivalent shape), numbers,
  dates and amounts changed, account digits removed. Keep the wording and
  layout exactly, since that is what the parser needs. A maintainer still
  runs tools/verify_privacy.py on any sample before it is tracked, and
  never pastes an unredacted one.

  Not yet decided: whether samples land as test fixtures in the repo or stay
  in issues only; and how a bank's sender name is confirmed as genuine
  before it joins LOTTO-0062's known list.
  Scoped by the user 2026-10-15: South African banks only. The app scores
  South Africa's National Lottery games, so a bank outside SA has nothing
  for it to read. The template and README say so up front.
  NOT v1.0.0 work: the user, 2026-11-05 (LOTTO-0060). It depends on
  strangers sending in samples, so it could hold the release back for an
  open-ended time. It is the first item of the version after 1.0.0.
  Part 1 done 2026-11-18, at the user's request: README.md, Adding your
  bank, asks for samples, and .github/ISSUE_TEMPLATE/new-bank.md is the
  form, both spelling out what to change before posting. Samples stay in
  issues until part 2 decides otherwise. Part 2, per-bank reading, is open.
  **Layman:** People who bank elsewhere could send in their bank's lottery texts, so the app can learn to read those too.
  Kind: feature.
  Source: user-request-2026-10-15.

- 💭 [LOTTO-0080] **Support lotteries in countries other than South Africa.**
  Decided by the user 2026-12-05: start once a country's results source
  and real ticket SMSes from it can be had; until then it stays
  considered. Each country would need its own results source
  (today results.py and backfill.py), game map and price table (GAME_MAP,
  TIER_PRICES), draw calendar (expiry.DRAW_DAYS), time zone (clock.py),
  claim rule (check.CLAIM_DAYS) and bank SMS formats, and real tickets to
  test against. LOTTO-0079 covers other South African banks.
  **Layman:** Letting people in other countries use the app is an idea for after the first full release.
  Kind: feature.
  Source: user-decision-2026-10-15.

- ✅ [LOTTO-0081] **Cut the first release, then record the trailer clips from it.**
  Decided by the user 2026-10-15: cut the first release next session.
  The repository has no tag and no GitHub release yet. Use cut-release.
  Then record 3-6 trailer clips per the ants-projects-hub-website brief
  (~/.local/share/claude-handoff/ants-projects-hub-website-trailers-2026-10-10.md):
  demoreel at 1920x1080, demo data only, released features only, plus a
  notes.md, into /mnt/Games/Trailers/incoming/lottotracker/, then message
  ants-projects-hub-website. Tell that session the version, and whether it
  is 1.0.0.
  The user chose 0.1.0 on 2026-10-30. Recipe: .claude/bump.json, with a
  new VERSION file as the version source.
  Released as v0.1.0 on 2026-10-30. Five clips and notes.md delivered to
  /mnt/Games/Trailers/incoming/lottotracker/.
  **Layman:** The app gets its first official version, so the website can make its video from it.
  Kind: release.
  Source: user-decision-2026-10-15.

- ✅ [LOTTO-0082] **Say on the page and in the README that the app is independent of the lottery and the bank.**
  Asked for by the user through the ants-projects-hub-website session on
  2026-10-16; the wording is the site's and trailers' house style. Every
  page state carries it, including the ones that show no ticket data.
  Checked by tools/verify_page.py, case disclaimer_on_every_state (INV-78).
  The invariant lives in docs/specs/LOTTO-0002-local-web-page.md.
  **Layman:** The app now says plainly that it has no connection to the lottery or the bank, and to check results with the official lottery.
  Kind: doc.
  Source: user-request-2026-10-16.

- ✅ [LOTTO-0083] **Say when the SMS data has gone stale, so a silent gap cannot hide a ticket running out.**
  Measured 2026-10-30: the newest record in `lotto_sms_raw.txt` was dated 2026-08-15 and no `tray.py` or `watch_sms.py` was running. A search of `page.py`, `serve.py`, `supervise.py`, `tray.py` and `watch_sms.py` found no notice about the age of the dump; `serve.py`'s `stale` means a failed rebuild, not old data. The re-buy warning reads the tickets it has, so a ticket bought during such a gap gets no warning and nothing says so. This is sign 1's failure in its quietest form. To settle before building: how old counts as stale, given how often this user buys.
  Settled 2026-11-02 with the user: 14 days, and the tray repeats once a
  day. Spec: `docs/specs/LOTTO-0034-ticket-expiry-warning.md` §3 item 7,
  INV-82 to INV-84. It cannot speak while no tray is running; the
  start-at-login switch covers that, and LOTTO-0086 made that route warn
  correctly.
  **Layman:** The app warns you when it has not heard from your phone for a long time, because it cannot warn about tickets it never saw.
  Kind: fix.
  Source: in-session-2026-10-30 (found by LOTTO-0037).

- ✅ [LOTTO-0084] **Price Daily Lotto from the results page, because the feed's Daily table is not what a draw paid.**
  Measured 2026-10-30: the feed returned the same Daily Lotto prize table for two draws weeks apart, while the results page differed per draw and equalled the bank's message on all six wins checked. Today these read `high` with the reason `feed_price` (LOTTO-0029 INV-80). `check.py::amount()` prices every API-era draw from the feed. To settle before building: what the app shows when the page is not published yet, since INV-22 forbids a zero. Lotto and PowerBall feed prices agree with the bank, so the change is Daily Lotto's alone.
  Shipped 2026-11-02; contract LOTTO-0001 INV-90. The open question is
  settled: a page not yet published means the feed's figure, marked
  "estimate" on the page, since INV-22 forbids a zero. Measured
  2026-11-02 on the real data: the page differed from the feed on 9 of
  10 Daily Lotto win lines. Records agreeing with the bank rose from 210
  to 214, and the feed_price and unnamed reasons fell to none.
  **Layman:** The app shows the real Daily Lotto prize instead of a slightly wrong one from the official feed.
  Kind: fix.
  Source: in-session-2026-10-30 (found by LOTTO-0037).

- ✅ [LOTTO-0085] **Check whether Daily Lotto Plus can be scored from the results site now.**
  ADR-0011 maps Daily Lotto Plus to a pool no source carries. The saved results pages' own menu lists a Daily Lotto Plus section, seen 2026-10-30; its results were not read. These entries are the `unscorable_entry` reason and likely some `unscored` references. If the section holds that game's draws and prices, the ADR's premise has changed. Check first that it is the same game the tickets bought, since aliasing the wrong one is what the ADR exists to stop.
  Answered yes and built, 2026-11-02. The results site lists the game's
  draws from 2025-09-26 to 2026-05-31, with prizes. Same game: every
  reference with a Plus win now agrees with the bank to the cent, and no
  Plus win falls on a reference the bank paid nothing on. All `low`
  references with reason `unscorable_entry` and all `unscored`
  references are gone. Entries older than the first listed draw stay not
  checkable, because the site has no page for them. ADR-0014 supersedes
  ADR-0011.
  **Layman:** Tickets with Daily Lotto Plus could be checked in full, instead of that part being marked not checkable.
  Kind: investigate.
  Source: in-session-2026-10-30 (found by LOTTO-0037).

- ✅ [LOTTO-0086] **A tray started at login gives no re-buy warnings, because it looks for the dump in the wrong folder.**
  Measured 2026-11-02: `supervise.expiry_notices()` calls `tickets.load()` with its default relative path. The autostart entry `serve.py` writes sets no working folder, so outside the repository the load raises `FileNotFoundError`, the catch turns that into no tickets, and no re-buy notice is ever selected. Run from `/tmp`, the call returned no notices and said nothing.
  Spec: `docs/specs/LOTTO-0034-ticket-expiry-warning.md` INV-81.
  **Layman:** Re-buy warnings now work when the tray icon starts by itself at login, not only when it is started from the project folder.
  Kind: fix.
  Source: in-session-2026-11-02 (found while building LOTTO-0083).

- ✅ [LOTTO-0087] **Fit the page to the window, open its tables latest first, offer other orders, and show the app icon in the browser tab.**
  Asked for by the user 2026-11-02, with a screenshot of the Payment column wrapping inside a page capped at 64rem. Contract: docs/specs/LOTTO-0002-local-web-page.md INV-85 to INV-87. This reverses that spec's soonest-deadline-first order for Not yet paid, at the user's request: a deadline within 30 days stays marked, and the Expires heading sorts by it.
  Later on 2026-11-02 the user corrected the width: a centred column at
  75% of the screen, not edge to edge, and asked for a more modern look
  with a sticky bar or tabs, leaving the choice open. Built as a sticky
  bar with tabs, because one table holds over a thousand rows. Every
  notice stays above the tabs (INV-89).
  **Layman:** The page uses your whole screen, shows the newest tickets first, sorts however you choose, turns into cards on a phone, and has its icon in the browser tab.
  Kind: ux.
  Source: user-request-2026-11-02.

- ✅ [LOTTO-0088] **The SMS catch-up read a conversation list still empty as finished, and reported nothing to collect.**
  Measured 2026-11-02: python3 watch_sms.py --once printed 0 threads and 0 written and exited 0, while the same list then grew to thousands of conversations over about ten minutes. Run again on the filled list, it wrote the SMSes missed since 2026-08-15. Contract: docs/specs/LOTTO-0003-live-sms-watch.md INV-88.
  **Layman:** When the phone is slow to answer, the app now waits for it instead of deciding there were no new tickets.
  Kind: fix.
  Source: in-session-2026-11-02.

- ✅ [LOTTO-0089] **A terminate signal to the tray leaves its server and SMS watcher running, and the next tray collides with them.**
  Measured 2026-11-02: kill -TERM on tray.py left serve.py and watch_sms.py alive, re-parented. The next tray could not bind the port, so the old server kept answering, and two watchers ran. The dump's flock (INV-38) and its de-duplication should keep two watchers safe, but that pair was not examined. Whether a real session logout delivers this signal was not measured, and it decides how urgent this is. The menu's Quit was not tested in this run; LOTTO-0013 INV-20 covers reaping.
  Measured 2026-11-02 with a stand-in parent and child under a service
  with the autostart unit's settings (Type=exec, ExitType=cgroup,
  KillMode=control-group): stopping the unit, which is how the user
  manager ends a session, delivered the terminate signal to both, and
  neither survived. A signal to the parent alone left the child alive,
  as first measured. So a logout should not leave children behind, which
  makes this less urgent. A real logout was not run. Separately, a tray
  started from a terminal lives in that terminal's service, so closing
  the terminal takes it down.
  Fixed 2026-11-02: tray.py::quit_on_signals() turns SIGTERM, SIGHUP and
  SIGINT into an ordinary quit, so the existing reap runs. The managed
  path is unchanged (INV-25). INV-99, case tray_signal_reaps_children,
  was observed failing before the fix.
  **Layman:** If the tray is shut down from outside instead of from its menu, the page and the SMS collector keep running, so the next start shows the old page and collects twice.
  Kind: fix.
  Source: in-session-2026-11-02.

- ✅ [LOTTO-0090] **Open the page on an overview that says when to buy, with every win and plain game names.**
  The page opened on "Not yet paid", though buying again is the app's first job, and nothing on the first screen answered it.
  Now: an Overview tab first (when to buy, one row per running ticket, prizes, this year's money). Wins the bank paid show their numbers, which appeared nowhere before. Game names replace pool keys. Text is larger, and the standing "cannot be checked" banner no longer uses warning colours.
  Contract: LOTTO-0002 INV-93 to INV-95.
  For the release that carries this: the Ants Projects Hub website session asked to be told, and retakes its screenshots then. Its trailer shows the old look.
  **Layman:** The page now opens by telling you when to buy your next ticket, and shows game names and larger text.
  Kind: ux.
  Source: user-request-2026-11-02.

- ✅ [LOTTO-0091] **Make the page look pretty: tickets drawn as lottery slips, a low-vision typeface and a richer dark theme.**
  The Overview listed running tickets as plain rows, in the system's font, on a generic dark palette.
  Now: each ticket is a slip with a stub in its game's colour, a tear line and notches, and one ball per draw, punched out once drawn. Text is Atkinson Hyperlegible Next, carried in the page. The Dark theme, tabs, tables, buttons and cards are restyled; italics are gone. Figures and wording are unchanged.
  Contract: LOTTO-0002 INV-96.
  **Layman:** Each running ticket now looks like a real lottery slip, with used draws punched out, and the page uses a typeface made for low vision.
  Kind: ux.
  Source: user-request-2026-11-02.

- ✅ [LOTTO-0092] **Carry the look past the Overview: wins show what matched, spending draws bars, themes show previews.**
  The Overview looked finished and every other tab was a plain table. A win showed the same balls for numbers that matched and numbers that did not.
  Now: on a win, a matched number is a filled ball and a missed one a ring. Money headings sit over their figures, each row has a dot in its game's colour, prizes are bold and a checked R0.00 steps back. A period draws Spent and Won as bars. Settings shows one preview per theme. The buy-soon slip is tinted, used draws punch out once on opening, and ten balls fit on a phone's line. Narrow-window cards lay their fields across, with labels above. Figures are unchanged.
  Contract: docs/specs/LOTTO-0002-local-web-page.md, INV-63, INV-97, INV-98.
  **Layman:** The wins now show at a glance which numbers matched, spending has bars, and you choose a colour theme by seeing it.
  Kind: ux.
  Source: user-request-2026-11-02.

- ✅ [LOTTO-0093] **Read dates as words, keep the wins table on one screen and give the buy-again slips more room.**
  The Expires column of the wins table was cut off in Firefox at a 1510-pixel window (measured 2026-11-02: 18 pixels of overflow at the first attempt, 0 after). Table dates keep their ISO form in data-sort, so sorting is unchanged (INV-100). The standing notice keeps its place above the tabs (INV-89) and loses its box.
  **Layman:** Dates read like 9 May 2026, the widest table no longer cuts off its last column, and the ticket slips and money figures are larger.
  Kind: ux.
  Source: user-request-2026-11-02.

- 📋 [LOTTO-0099] **Ship a Windows executable, build-tested locally first.**
  Split from LOTTO-0015 on 2026-11-18, when its Linux half shipped
  in 0.2.0 (user decision). The design constraints recorded in
  LOTTO-0015 carry over unchanged: find_lotto_sms.py and watch_sms.py
  need dbus-python and KDE Connect, which are Linux-only, so a Windows
  build must NAME the missing SMS import on the page rather than show
  an empty page. Where its lotto_sms_raw.txt comes from is still the
  open question; LOTTO-0015 lists the options offered on 2026-11-11.
  Decision (user, 2026-11-11): Windows waits until someone needs it.
  **Layman:** One file a Windows user can double-click, the Windows half of the app-file work.
  Kind: package.
  Source: user-request-2026-11-18.
  Splits-from: LOTTO-0015.

- ✅ [LOTTO-0100] **Make the page look professional and production-ready, the gate for v1.0.0.**
  The user, 2026-11-18: v1.0.0 waits until the page looks professional
  and production-ready. The design is left to the session; propose it to
  the user before building. Every tab, not only the Overview. Keep the
  cardinal rule (CLAUDE.md: no data never reads as did not win) and the
  low-vision theme option. The app must stay light on RAM, CPU and GPU
  (CLAUDE.md, Working conventions): no heavy framework, no animation
  that runs while idle. Collapsible sections are LOTTO-0101.
  The user, 2026-11-18: this is the next item to start. Show a mock-up
  for approval before building. Once it ships, re-film the website
  trailer from the new look (the user chose to wait for the redesign),
  then message ants-projects-hub-website.
  Built 2026-11-18 from the mock-up the user approved that day: every
  win and entry is a slip in its game's colour, payment shows as a
  stamp, and not checkable is a dashed badge. LOTTO-0002 INV-115 and
  §4.1 amended.
  **Layman:** The page gets a polished, finished look before the app is called version 1.0.
  Kind: ux.
  Source: user-request-2026-11-18.

- ✅ [LOTTO-0101] **Let every section on every tab of the page collapse and expand.**
  The user, 2026-11-18. v1.0.0 work, with LOTTO-0100. Prefer the browser's
  own details/summary element: it needs no script and costs nothing
  while idle. Whether a fold is remembered between visits is a design
  choice to put to the user. A warning above the tabs must never be
  foldable out of sight: it is what tells the user to buy again.
  Built 2026-11-18. Every section folds from a draw ball beside its
  title and opens by default; folds are remembered in one browser key.
  The notices and the Overview's headline and slips never fold (the
  user, 2026-11-18). LOTTO-0002 INV-115, case sections_fold.
  **Layman:** Each part of the page can be folded away, so you see only what you want.
  Kind: ux.
  Source: user-request-2026-11-18.

- ✅ [LOTTO-0102] **Build the AppImage so it runs on older Linux systems, not only very new ones.**
  Found 2026-11-18 while writing the README: the 0.2.0 AppImage was built
  on openSUSE Tumbleweed, whose GNU C library is 2.44 (ldd --version), and
  tools/build_appimage.sh says it runs only on systems at least as new.
  The usual fix is to build inside an older distribution's container.
  README.md, Getting started, tells users how to check their version.
  Shipped 2026-11-21: PyInstaller now runs in an Ubuntu 22.04 container
  (packaging/Containerfile), so the bundle needs glibc 2.35 at most
  (objdump over every bundled file). Two fixes the older bundle needed:
  the host's certificate file for HTTPS
  (lottotracker.py::use_host_certificates) and the host's fontconfig,
  freetype and harfbuzz. verify_appimage.py passes on openSUSE; the page
  serves inside plain ubuntu:22.04.
  **Layman:** The download will not start on most Ubuntu or Mint computers yet; this fixes that.
  Kind: package.
  Source: user-request-2026-11-18.

- 💭 [LOTTO-0103] **Find out whether an iPhone can feed lottery SMSes to the app, through an Apple Shortcuts automation.**
  The user asked 2026-11-18 how the app could work with Apple phones.
  Today it cannot: both import routes (adb, KDE Connect) are Android-only,
  and KDE Connect's iOS app has no SMS support because iOS gives other
  apps no access to messages (KDE forum and mailing-list replies, 2022-2023).
  The one candidate route: an iOS Shortcuts personal automation with a
  Message trigger (sender or Message Contains) that appends the text to a
  file the computer can read. Unverified: whether the automation can read
  the message body, and whether it runs without a tap. Needs a real iPhone
  to test. The dump format and its one reader (tickets.py) would need a
  third writer, under the same forged-record rule as watch_sms.py.
  **Layman:** iPhones cannot share their text messages with the app today; this asks whether a workaround exists.
  Kind: research.
  Source: user-request-2026-11-18.

- ✅ [LOTTO-0104] **Let the user accept a draw the bank has not fully paid, so it stops being highlighted.**
  The user, 2026-11-18, while reviewing the LOTTO-0100 mock-up: "I
  should be able to accept draws where the app says the bank hasn't fully
  paid me and thus it doesn't need to be highlighted anymore."
  Today such a draw is listed under Wins > Not yet paid (payment
  "unpaid" or "partly paid", page.py::_waiting()), is counted in the
  Overview's "waiting on the bank" figure, and its ticket appears on
  the Bank's record tab (check.py CATEGORY_NOTE "unpaid" or "high").
  An accepted draw must stay visible somewhere and be undoable: it is
  the user's choice not to chase it, never the app deciding it was
  paid. Sign 5 (README) still holds: the bank's figure is never
  replaced. The choice has to persist across rebuilds, so it is stored
  under paths.py's data folder, and the page needs a way to send it.
  Spec docs/specs/LOTTO-0104-accept-underpaid-wins.md gated by
  review-contract on 2026-11-18: 2 loops (the cap for a spec), 18
  verified findings, 17 fixed, 1 surfaced to the user; Status accepted.
  Open for the user: a reload after Accept lands on the Overview tab,
  because LOTTO-0002 INV-89 says tabs store nothing. Loop log in the
  spec's section 12.
  Built 2026-11-18 from the accepted spec (commit 90c7028): Accept and
  Undo on the Wins tab, an Accepted by you fold, POST /accept, and
  accepted.json in the data folder (gitignored). A reload keeps the open
  tab (the user, 2026-11-18). LOTTO-0002 and LOTTO-0014 amended.
  **Layman:** You can mark a prize the bank underpaid or never paid as accepted, and the app stops flagging it.
  Kind: feature.
  Source: user-request-2026-11-18.

- 📋 [LOTTO-0106] **Build an Android app that reads the ticket SMSes on the phone itself.**
  The user, 2026-11-21: a friend (a Standard Bank customer) wants to
  use the app, and asked for Windows and Android versions; they chose
  Android first, because the friend would then need only the phone.
  None of the current code runs on Android: it is desktop Python with
  PySide6, and it reads SMSes over KDE Connect on Linux. So this is a
  new app, and it needs a design (write-spec) first.
  Open questions for the design: which toolkit; how the app is
  installed, since Google Play is understood to limit which apps may
  read SMS (unverified: check the current Play policy before
  designing); how results are fetched on the phone; and how the
  re-buy warning (the app's primary job) works as a phone notification
  within the notification privacy rule in CLAUDE.md.
  Checked 2026-11-21 against Google's help pages: Play allows the SMS
  permissions mainly to the default SMS, Phone or Assistant handler;
  other uses need a Permissions Declaration Form and an extended review
  of up to several weeks, so a tracker reading SMS would very likely be
  refused (support.google.com/googleplay/android-developer/answer/9047303,
  /9214102). A new personal developer account must also run a closed
  test with 12 testers for 14 days (/answer/14151465). Routes for the
  design: install from a file on GitHub (reads SMS, no review); a Play
  version where the user shares each message into the app (no SMS
  permission); F-Droid (rules not yet checked). The user asked
  2026-11-21 whether it can go on the Play Store.
  2026-11-21: the design is docs/specs/LOTTO-0106-android-app.md,
  accepted after its two-loop contract review (record:
  docs/reviews/LOTTO-0106-android-app-loop-log.md). Seventeen findings
  were fixed and none deferred. Its §14 lists what the first device
  build must settle: HTTPS on Chaquopy, the permissions WorkManager
  adds, and the cost of rebuilding on each open.
  **Layman:** A phone app that tracks your tickets on its own, with no computer needed.
  Kind: feature.
  Source: user-request-2026-11-21.

- ✅ [LOTTO-0156] **Keep the phone app working under Battery Saver.**
  - Measured 2026-12-07 on the user's phone (APK 1.1.1): Battery Saver was on, and Android blocked every DNS request the app made while it was off screen (netd "isBlocked=true", blocked=BATTERY_SAVER). On screen every request succeeded.
  - A phone check took about 3 minutes; leaving the app or letting the screen sleep in that time failed it. A fresh process keeps no earlier result, so one failure showed "no ticket could be checked".
  - The error notice shows Python's raw urlopen text.
  - During the test the page's progress counter stopped at 18 and never reloaded after the build ended, while the server still answered /status.
  - Fix: (1) keep the last good results on disk and show them, dated, after a restart or a failed check; (2) say in plain words what stopped the check, naming Battery Saver when it is on, and retry on the next return to the app; (3) make the page's progress poll survive a hung request and re-poll when the app returns; (4) remember prize tables of past draws so a check fetches only new ones (overlaps LOTTO-0155).
  Check: verifier cases for each Python half; on the phone with Battery Saver on, a check finishes and a failed one keeps the earlier figures.
  Decided by the user 2026-12-07: all four now; the release steps stay paused.
  Built 2026-12-22, all four parts (LOTTO-0002 INV-137 to INV-140,
  LOTTO-0106 INV-130). Desktop refresh with tables kept: 30 requests and
  56 s became 9 and 19 s, same model. Still to do: the test on the phone
  with Battery Saver on.
  Phone test 2026-12-22, Battery Saver on: a restart shows the kept
  figures within 13 s; with no network the notice names Battery Saver; a
  check that failed off screen is retried on return and its result
  replaces the notice (32 s in the run that showed the notice). That
  last one failed first: the page reloading on return lost Kotlin's
  poll(), so MainActivity now calls it again when a page finishes
  loading.
  **Layman:** With Battery Saver on, the phone app often showed "Results unavailable" instead of your tickets.
  Kind: fix.
  Source: user-report-2026-12-07.

- ✅ [LOTTO-0157] **Price feed-era wins from their own draw, not the newest one.**
  Found 2026-12-22 while testing LOTTO-0156's kept prize tables.
  results.divisions() named the draw in the field wagerIssue; the site
  reads issue, and answers any other name with its newest draw's table
  and no error. With issue, 210 of 230 prizes over 30 draws in 6 pools
  equalled the results pages; the other 20 were jackpots nobody won.
  Check: tools/verify_sources.py, live (LOTTO-0001 INV-141).
  Fixed 2026-12-22: results.divisions() sends issue. verify_sources
  compares each game's oldest feed draw with its results page; red with
  wagerIssue put back. The user's 434 winning lines kept their amounts:
  all are fixed prizes.
  **Layman:** Lotto and PowerBall prizes since June 2026 could show the newest draw's amount instead of your draw's.
  Kind: fix.
  Source: in-session-2026-12-22.

- ✅ [LOTTO-0158] **README checked against release 1.1.1.**
  Asked for by the user 2026-12-22, through the ants-projects-hub-website session.
  Added: who it is for and the download link at the top, a current Overview
  picture, the colour themes, python3-gi for running from source, and the
  missing files in the file table. Corrected: the sample report no longer
  says its counts are real. Removed: two pictures of an old design that
  nothing used.
  **Layman:** The README now opens with who the app is for, where to get it and a current picture.
  Kind: doc.
  Source: in-session-2026-12-22.

## Hardening

- ✅ [LOTTO-0025] **A pre-push gate, and the CI that mirrors it.**
  `./local-CI.sh` runs before every push; `.github/workflows/ci.yml` runs the
  same script with `--ci` on GitHub. One list of checks, in one file, so the
  runner and this machine cannot drift apart.

  **The two lanes are deliberately unequal, and the inequality is the point.**
  Three verifiers need `lotto_sms_raw.txt` and the scraped archive, and neither
  may reach a public runner — measured in a fresh clone: `verify_sources`,
  `verify_coverage` and `verify_pools` all exit 1 on missing input. Worse,
  `verify_privacy.py` *passes* there, because without the dump it falls back to
  pattern-only checks and still exits 0. A green tick on GitHub therefore means
  less than a green `./local-CI.sh`, and pretending otherwise would be this
  project's cardinal failure wearing a CI badge: absence of a finding read as
  absence of a leak. So `local-CI.sh` asserts the privacy check ran in
  `content+pattern` mode rather than trusting its exit code, and both the
  script header and the workflow say which checks a runner cannot perform.

  The CI lane is `ruff`, a `compileall` syntax pass, `verify_page.py` (no
  network, sentinel data, needs PySide6 plus four system libraries) and
  `verify_privacy.py` in its weaker mode. A documentation-only push — every
  changed file `.md` — skips the gate, and `paths-ignore` mirrors that on the
  runner so the two agree about what needs no gating.

  Red-tested rather than assumed: the full gate run in a dump-less clone goes
  red on all four data-dependent checks including the degraded-privacy
  assertion; `--ci` in the same clone goes green; a docs-only commit skips; a
  docs+code commit does not; and `--force` overrides the skip.

  **The first real run went red, and the cause was this item's own blind
  spot.** One shared script guarantees one *list of checks*; it does not
  guarantee one *set of tools*. `ruff` was unpinned, so the runner installed
  0.16.1 against 0.15.11 here — and 0.16 widened its default rule set to
  include SIM, EXE, RUF, FURB, DTZ, PLW, B, PIE and I. 71 errors there, zero
  here, on identical bytes. The fix is `ruff.toml` stating the selection the
  project was actually written against (`E4`, `E7`, `E9`, `F` — ruff's
  pre-0.16 default), verified clean under both versions, so the verdict no
  longer depends on which release `pip` resolves. The version pair is now
  printed in the gate's header so a future divergence is visible rather than
  latent. Deliberately *not* fixed by adopting the new defaults: all 71 are
  style opinions on working code, and closing them is a real change that
  deserves its own diff rather than arriving as a side effect of a linter
  release.

  Left open deliberately: `ruff.toml` locks the *rules*, but the two machines
  still run different ruff *builds* (0.15.11 here, whatever `pip` resolves
  there). Pinning the version would satisfy "identical" more literally at the
  cost of a pin that rots; the rule lock is what makes the verdict identical,
  and the version pair printed in the gate header is what makes any residual
  difference visible. Revisit if a release ever diverges *within* the selected
  rule families.
  **Layman:** One command now checks everything before your work leaves the machine, and GitHub runs the half it is allowed to see.
  Kind: chore.
  Source: user-request-2026-08-03.

- ✅ [LOTTO-0004] **Automated guard that no SMS content can be committed.**
  Kind: security. Source: in-session-2026-08-01.
  Layman: make it impossible to accidentally publish your messages.
  `tools/verify_privacy.py` now does the checking, but someone must remember
  to run it. A pre-commit hook would make it structural.
  **Partly advanced by LOTTO-0025 (2026-08-03), which does not close this.**
  The `.githooks/pre-push` gate runs `verify_privacy.py` automatically before
  every push, so "someone must remember" is no longer true at the push
  boundary. It is still true at the *commit* boundary, which is what this item
  asks for: content committed and then inspected locally has already been
  written to history, and a pre-push gate that a `--no-verify` skips is a
  seatbelt rather than a lock. Keep this item open for the pre-commit half.
  **A second, separate gap found 2026-08-02, and the hook does not close it.**
  `verify_privacy.py` compares tracked files against the dump's *text*, so it
  catches content that was copied. It cannot catch content that merely
  *identifies*: LOTTO-0002's spec drafts twice stated facts that pin a single
  real ticket while quoting nothing from it — a purchase week plus draw count
  over a two-ticket population, and one win's exact amount with a derivable
  draw date. Both passed the checker cleanly; both were caught by a human-style
  read in review.
  So the hook is worth building and must not be mistaken for completeness. Note
  it in the README as "catches copied content, not inferred identity", and keep
  the reviewer's eye on aggregates in any prose that quotes figures.
  Resolved (2026-10-08): `.githooks/pre-commit` runs `verify_privacy.py
  --staged`, reading the index rather than the working copy. Shown red first:
  the old checker passed a staged leak that was edited out of the working copy.
  `tools/verify_hooks.py` covers it, with a `--break` per case observed red.
  `git commit -a` and `git commit <path>` were both checked refused. The README
  now says the check catches copied content, not inferred identity.
  Source: in-session-2026-08-01.

- ✅ [LOTTO-0012] **Retry the results API instead of dying on its first refusal.**
  Kind: fix. Source: in-session-2026-08-02.
  Layman: the lottery website drops connections a lot; try again instead of
  giving up.
  `results.py::_post()` calls `urlopen` once with no retry. Measured while
  writing LOTTO-0002's spec: **four of seven** build attempts failed with
  `URLError(SSL: UNEXPECTED_EOF_WHILE_READING)`, and each failure aborts the
  whole run — `check.py`, `tools/verify_*.py` and (once it exists) the page's
  refresh alike, since all of them reach the API through this one function.
  A bounded retry with backoff in `_post()` fixes every caller at once, which is
  the reason to put it there rather than in each script.
  Bound it: 3 attempts, exponential backoff, and re-raise the original error on
  exhaustion. Never a bare `except: pass` — a silently empty result set is the
  "no data reads as no win" failure this project exists to prevent, arriving
  through the network layer.
  LOTTO-0002 §6 and INV-18 already specify the page's behaviour when this fails,
  so that item does not block on this one; this reduces how often it happens.
  Specced under `docs/specs/LOTTO-0019-build-reporting.md` (umbrella; see LOTTO-0019), as INV-27. Bounded to 3 attempts with 1 s/2 s backoff, re-raising the ORIGINAL exception on exhaustion. `HTTPError` is never retried — the server answered. `socket.timeout` is caught explicitly because it is only an alias of `TimeoutError` from Python 3.10 and this project pins 3.8+.
  Resolved 2026-08-05: `results.py::_post()` retries a transport failure up to 3 attempts with 1 s/2 s backoff and re-raises the ORIGINAL exception on exhaustion. `HTTPError` is caught first and never retried — the server answered. Holds INV-27; `tools/verify_page.py::post_retries_transport_failure` checks it, with `no_retry` and `retry_http_error` observed red.
  Source: in-session-2026-08-02.

- 💭 [LOTTO-0005] **Support other banks' ticket SMS formats.**
  Kind: feature. Source: user-request-2026-08-01.
  Layman: let people at other banks use this too.
  Only `tickets.py::parse()` is bank-specific. Needs a sample message per
  bank; see the "Adding your bank" section of README.md.
  Source: user-request-2026-08-01.

- ✅ [LOTTO-0007] **Close the cold-eyes deferred tail.**
  Kind: review-fix. Source: cold-eyes-2026-08-01 loop 3.
  Layman: a short list of known rough edges, written down so they are not
  rediscovered by another expensive review.
  Verified but unfixed at the loop cap; each has a §11 row in
  `docs/specs/LOTTO-0001-lottery-ticket-tracker.md`:
  (a) ✅ **fixed 2026-08-02.** An unscrapable payout page priced every
  archive-era win at R0.00 instead of raising, unlike `paying_combinations()`
  which does raise — the project's cardinal rule violated by shipped code on a
  money path, and by then visible on the page as well as in the terminal.
  `check.py::amount()` runs only after a combination matched a paying
  division, so it has no "did not win" answer to give: both its branches now
  raise when the price cannot be looked up, while a division the source states
  as R0.00 still returns 0.0. Holds **INV-22** (LOTTO-0001 §5), checked by four
  blind-lookup probes in `tools/verify_pools.py` and red-tested by reverting
  the archive branch (2 mispriced, exit 1). Measured before the change: 86
  wins, 69 archive-era, 0 at R0.00, all 67 archive draws parsing — so the
  figures are unchanged (R2,651.60, 62 claimable lines) and this closed a
  latent hole rather than repricing anything. What remains unchecked is
  narrower: a page that parses into a *wrong* table;
  (b) `backfill.py::parse_page()` raises `KeyError` on an abbreviated month
  in a href rather than skipping the row;
  (c) ✅ **closed by LOTTO-0026 (INV-26); marker recorded 2026-09-02.** INV-5's grep sees only a double-quoted `"MATCH <digit>` literal — it
  cannot see the label grammar in `api_label()`/`site_label()`, so a
  feed-side rename of `MATCH n` would drop every win silently.
  **Superseded 2026-08-03 by LOTTO-0026, which owns the runtime half** —
  this bullet describes a blind spot in a *check*, and the same grammar has
  a matching hole in the *code* that is the more serious of the two. They were closed together: LOTTO-0026 shipped the runtime guard, and the grep half was resolved by DECIDING NOT to widen it. LOTTO-0001 §11's INV-5 row records why — `api_label()` builds three of its four forms with f-strings, so a pattern broad enough to see them fires on correct code — and names INV-26 as what catches a rename "in place of a wider glob". Nothing further is owed here;
  (d) Multiplay expansion is Lotto-only; a >6-number PowerBall or Daily
  board would silently collapse to one line (no such ticket exists today);
  (e) §8's "~30 lookups a month" is not recomputed from §10's request model.
  Progress (2026-08-12): one more rough edge for the tail, found while
  closing LOTTO-0017 and deliberately not fixed there.
  (f) `docs/specs/LOTTO-0013-tray-and-supervisor.md` line 9 says
  `verify_page.py` "runs **thirteen and twenty-two today**". It runs
  **seventeen cases and thirty-one breaks**. The sentence is inside a dated
  parenthetical about the LOTTO-0024 amendment ("...today, after the LOTTO-0024
  amendment below"), so it was true when written on 2026-08-03 and went stale
  when LOTTO-0019 added eight breaks and LOTTO-0017 a ninth. Left alone on
  purpose: rewriting the number in place would back-date a record of what that
  amendment did, which is the thing the loop log exists to preserve. The fix, if
  taken, is to re-date the clause rather than edit the figures — e.g. state the
  2026-08-03 numbers in the past tense and give the current ones separately.
  Cheap, and worth doing next time that file is open for another reason.
  Progress (2026-08-12): a second documentation edge, surfaced while measuring
  LOTTO-0029 and deliberately not fixed there.
  (g) `docs/specs/LOTTO-0014` §351–353 carries an invariant-ownership map that
  omits **INV-22** and **INV-26**. It was already stale before 2026-08-12, and
  LOTTO-0023 adding **INV-31** makes it staler — three missing rows now. Unlike
  (f) this is not a dated record and rewriting it would destroy nothing, so the
  only reason it is deferred is cost: LOTTO-0014 is an authoring edit away from
  re-arming its own `review-contract` gate, and a three-row map fix is not worth
  a full cold-read loop on its own. Fold it into the next change that opens
  LOTTO-0014 for another reason, and let the one gate cover both.
  Progress (2026-08-13): a third, found while writing LOTTO-0030/0031's entries.
  (h) `CHANGELOG.md`'s `[Unreleased]` section is **out of Keep-a-Changelog
  order and carries two `### Security` headings**. Current order is Added,
  Changed, Security, Fixed, Security; canonical is Added, Changed, Deprecated,
  Removed, Fixed, Security. Pre-existing — the duplicate predates 2026-08-13
  and neither heading was created by this session's entries (`changelog_log`
  created only `### Changed`, and placed it correctly). Deferred rather than
  fixed because the two fixes differ in kind: reordering is mechanical and
  `changelog_log op:"normalize"` does it in one call, but MERGING the duplicate
  `### Security` blocks is an editorial judgement about which entries belong
  together, and doing the first without the second leaves the file still
  malformed while looking tidied. Do both in one pass, or neither.
  Progress (2026-08-13): four more, all from LOTTO-0003's review gate.
  Each is CODE rather than prose, which is why the gate surfaced them
  instead of fixing them, and each is stated in the spec at the section
  named. None is a regression: (i) and (k) shipped with the item, (j) is a
  cost, (l) predates it.
  (i) `watch_sms.py::append_new()` reads the dump then appends with no
  lock, so two concurrently running watchers can both append the same
  message, with colliding row indices. Reachable: `SmsWatch.start()`
  guards only its own second spawn, and `python3 watch_sms.py` is a
  documented hand invocation. A lockfile or abstract socket is the fix.
  LOTTO-0003 §6.
  (j) `Watch.snapshot()` calls `append_new()` per message, so a catch-up
  re-reads and re-parses the whole 210 KB dump once per accepted message -
  543 times on this phone, ~114 MB inside the measured 21 seconds.
  Batching the snapshot into one `append_new()` makes it one read. The
  per-message shape exists because the same function serves the signal
  path, where one message is all there is. LOTTO-0003 §10.
  (k) When the server is stopped, the new-ticket notification says to use
  "Refresh results now" - but `tray.py::sync()` DISABLES that menu item
  while the server is stopped, so the instruction points at something the
  user cannot click. Found by a review lane reading past the document into
  the code. The wording or the enablement has to give. LOTTO-0003 §4.7.
  (l) `watch_sms.py` holds its D-Bus proxy from start-up, so if KDE
  Connect restarts the watcher stays alive and stops hearing anything,
  silently - quitting and reopening the tray is the only fix today. Filed
  here rather than left only in LOTTO-0003 §9, which is where it was
  recorded as out of scope.
  Progress (2026-08-15): (i), (j), (k) and (l) are DONE - the four code
  items LOTTO-0003's review gate surfaced. (b) to (h) remain open.
  (i) `append_new()` now holds an exclusive flock spanning the read AND the
  append, so the critical section is the whole of what de-duplication
  depends on. A single-instance guard was the other candidate and is
  weaker: it makes a second watcher REFUSE to run, where this makes it
  CORRECT. The lock is a SIDECAR file, and that is load-bearing rather
  than tidy - locking the dump means opening the dump, an open in append
  mode CREATES it, and `serve.py::build()` keys its "nothing has been
  imported" notice on the dump's EXISTENCE, so a lock on the dump would
  have turned that notice into an empty results table. Measured with the
  lock removed: 105 of 120 row indices collided, three runs out of three.
  (j) `snapshot()` now batches into ONE `append_new()`. Measured after the
  change: 543 messages produce 1 call and all 543 are still written; it
  was 543 calls and ~114 MB re-read on every start.
  (k) The wording gave, not the enablement. The stopped-server notice now
  names "Start server", which that state leaves enabled and which does
  score the ticket. The decision moved into
  `supervise.new_ticket_notice()` so it is checkable without a
  QSystemTrayIcon - INV-37 was recorded as unchecked for exactly that
  reason, and now has a case.
  (l) WAS FILED WRONG, and the correction is the useful half. Measured
  2026-08-15 by killing kdeconnectd under a running watcher: the held
  proxy DIES (`ServiceUnknown`) while the signal match rule SURVIVES (69
  signals still arrived), because the rule carries an interface and a
  member and no sender. So the watcher never went deaf - it went MUTE.
  Live arrivals kept landing and only the calls failed, which is exactly
  why nobody would notice. Second correction: NOTHING brings the daemon
  back. The watcher has to reach for it, the bus name being D-Bus
  activatable, every 60s rather than 2s so it cannot resurrect a daemon
  the user stopped on purpose. A third defect surfaced while testing and
  is fixed with it: a daemon merely not READY YET killed the watcher at
  start-up, which is the normal case at login when the tray starts before
  the phone re-pairs. Observed end to end: catch-up, kill, "stopped",
  self re-activation, "back", second full catch-up (2328 threads).
  New invariants INV-38 and INV-39; `tools/verify_watch.py` goes 7 cases
  to 11, each red-tested. Spec amended at LOTTO-0003 4.7, 4.8 (new), 5,
  6, 7, 9, 10, 11.
  Progress (2026-08-20): one more, surfaced by CLAUDE.md's review-contract gate
  in all three loops and deliberately not fixed there, because a docs gate never
  edits code.
  (m) `local-CI.sh`'s header (lines 16-23) says "Three of the five verifiers
  read data that is deliberately not in the repo" and calls `verify_privacy.py`
  "the fourth"; `.github/workflows/ci.yml` lines 6-7 say the same "three". The
  tree has SEVEN verifiers and the script gates FOUR - sources, coverage, pools
  and payouts (lines 125-131), the last of which the same file calls "the one
  thing that must never reach one". Both comments predate `verify_payouts.py`.
  The reason this is worth more than a stale count: `CLAUDE.md` line 51 sends
  the reader to that header as the authoritative statement of the two lanes'
  asymmetry, so someone adding a fifth data-dependent verifier updates a comment
  that is already wrong and reasons from it. The document's own numbers are
  correct; only the two comments it delegates to are stale. Fix is two comment
  edits, and worth folding into the next change that opens either file.
  Progress (2026-08-20): (m) is DONE. (b) to (h) remain open.
  (m) `local-CI.sh`'s header now says "Four of the seven verifiers" and names
  all four gated ones including `verify_payouts.py`, plus the three that are the
  CI lane; `.github/workflows/ci.yml` says "four of the seven" to match. The
  header also records that it read "three of the five" until today and why that
  mattered — CLAUDE.md points the reader there as authoritative, so the stale
  count was reasoned from rather than merely read.
  Two further sites were checked and deliberately NOT changed. `LOTTO-0029` §7's
  "the five verifiers that need the dump" counts the four that FAIL without it
  plus `verify_privacy.py`, which needs it for full strength; that is a different
  claim from the header's and it is true. And `CHANGELOG.md`'s LOTTO-0016 entry
  says three because three is what was true when LOTTO-0016 shipped —
  `verify_payouts.py` arrived with LOTTO-0029. Editing it would back-date a
  record, which is the same reason (f) above is left alone on purpose.
  Found by the `review-contract` gate on CLAUDE.md, which surfaced it in all
  three of its loops and fixed it in none of them, because a docs gate does not
  edit code. `./local-CI.sh --force`: PASS.
  (n) README audit, 2026-08-22 — started at the user's request, findings
  recorded before implementation. Four items, the first two real:

  - **The Wi-Fi path in § Getting your messages tells the user to run
    `find_lotto_sms.py`, which writes nothing.** It prints, by design
    (CLAUDE.md: "INSPECT ... prints, writes nothing"). The importer is
    `watch_sms.py` (LOTTO-0003). A user following the README over KDE
    Connect imports zero tickets and has no way to tell. Worst defect in
    the file.
  - **§ Setup omits `dbus-python`.** Both `find_lotto_sms.py` and
    `watch_sms.py` import `dbus`, and neither zypper nor apt line
    installs it, so the KDE Connect path fails at import for anyone
    following the instructions.
  - **The entry count is stale: 1,233 in two places, 1,238 today.**
    Re-measured with `python3 check.py`.
  - **§ How it fits together omits `watch_sms.py`, `serve.py`, `page.py`,
    `supervise.py` and `tray.py`** — the whole cable-free import path and
    the whole page/tray half, both of which the prose above the table
    describes at length.

  Unrelated drift noticed while measuring: the reconcile total moved from
  R3,343.20 (LOTTO-0029/0033/0037) to R3,342.30. The bank side is
  unchanged at R8,332.70 over 225 references. Divisions are read live, so
  a figure moving is not by itself a defect — but LOTTO-0033 quotes the
  old one.
  Resolved (2026-08-22): (n)'s four README items are fixed. The Wi-Fi
  path now names `watch_sms.py` (`--once` and the listening form), says the
  tray starts it, and keeps `find_lotto_sms.py` as the inspect-only tool it
  is. Setup installs the D-Bus binding, named per Python version on
  openSUSE (`python313-dbus-python`) and `python3-dbus` on Debian. The
  entry count is 1,238 in both places, re-measured with `check.py`. The
  `How it fits together` table gained `watch_sms.py`, `serve.py`,
  `page.py`, `supervise.py` and `tray.py`. One item beyond the four: the
  sign-5 status line called 15 references `unexplained` when the report
  prints 15 `low` and 4 `unexplained`, so it now names both by what they
  mean. The reconcile-total drift is NOT addressed here — LOTTO-0033 still
  quotes R3,343.20 against today's R3,342.30. `./local-CI.sh --force`:
  PASS.
  (o) LOTTO-0002 INV-15 describes a fixture it does not have. Its prose says
  the case is "built by running the *real* builder over them under a doubled
  `all_draws` ... not by handing a finished model to the renderer", and the
  shipped `tools/verify_page.py::uncheckable_not_a_loss` calls `fixture_model()`
  (a hand-authored dict) and `render_pure()`. No case in that file calls
  `serve.build_model()` at all — `render_pure()` installs an `all_draws` double
  that RAISES, to prove `page.py` does no I/O. So the file cannot observe any
  builder-side defect, and the invariant's *Breaks when* (a renderer that
  iterates wins rather than entries) is the one thing it can see. Found by the
  LOTTO-0036 review-contract gate on 2026-08-27, where two cold lanes each
  pointed at this case as the real-builder pattern to copy. Fix is either to
  correct INV-15's prose or to give the case the fixture it claims; not decided.
  (p) The re-buy warning's state file has no WRITE-failure contract, and the
  tray binds to that. `supervise.py::_write_warned()` calls `os.makedirs()` and
  `open(path, "w")` unguarded, and `tray.py` calls `expiry_notices()` with no
  `try` — so a read-only home, an unwritable `$XDG_CONFIG_HOME` or a full disk
  puts the exception in the tray's timer slot and kills the tray. That is the
  outcome LOTTO-0034 §6 names the READ-side catch to prevent; only one of the
  two I/O paths was ever pinned. The remedy is a decision, not a default:
  swallowing it turns "say it once" into a repeated notice, which §3.2 records
  the user rejecting, while letting it propagate loses the tray. Documented as
  shipped in LOTTO-0034 §4.5 and §6 rather than resolved. Found by the
  review-contract loop 3 on that spec, 2026-08-31.

  (q) A ticket with `ndraws < 1` is reported to the user as an UNRECOGNISED
  GAME. `expiry.draw_dates()` raises `ValueError` for it and
  `supervise::expiry_notices()` catches `(KeyError, ValueError)` together, so
  the notice says the draw calendar needs updating when the real defect is a
  malformed ticket — a wrong diagnosis, the class LOTTO-0031 is cited against.
  Not known to be reachable from real dump data; the binding is real either
  way. Widening the catch is NOT the fix — the fix is a second wording, or a
  reason the case cannot arise. LOTTO-0034 §4.1 now states the precondition and
  the exception. Same origin as (p).
  (r) ✅ **fixed 2026-09-02.** `draws_left`'s `today` boundary was checked by nothing, and LOTTO-0034
  §4.1 credited INV-51 with pinning it. INV-51's case never calls `draws_left`
  and takes no `today` at all. Confirmed 2026-08-31 by mutation: changing
  `expiry.py::draws_left`'s `d >= today` to `d > today` leaves **all eight**
  cases of `tools/verify_expiry.py` green — the one fixture whose draw falls on
  `TODAY` (`expiry_is_pure`) interpolates the value into its message and never
  asserts it. A flip there silently costs every ticket its final-day warning,
  which is the day the warning matters most, and the whole suite still reports
  PASS. Closed by a ninth case, `draws_left_today_boundary` (INV-61), and a tenth break, `today_boundary_off_by_one`. It pins BOTH sides — the final draw day and the day after — across every game in `GAMES`, since a one-sided assertion goes green against a defect arriving from the other direction and a 7-day pattern hides one a weekly pattern shows. Observed red under its own break, and `mutation_probe` on `expiry.py` killed all four boundary routes with that case alone (a control mutation survived). LOTTO-0034 §4.1, §5 and §10 now record it as covered. Found by the review-contract loop 4 on that spec.

  (s) A ticket bought in the gap left by a draw moved LATER is warned about too
  late. The moved draw sits on a day `DRAW_DAYS` does not list, so the calendar
  misses it while `history.covered()` counts it (`date >= start`), and the
  record runs a draw ahead. Measured against the archive's one such move
  (2026-04-29 → 2026-04-30): a Lotto ticket bought 2026-04-30 for 10 draws
  projects 2026-06-03 against a real last draw of 2026-05-30 — four days LATE,
  the direction INV-51 forbids. It does not fire today only because no ticket
  in the dump starts in that gap. Not fixable from the calendar alone, which is
  the whole design (INV-50), so this is a known bound rather than a defect to
  patch; LOTTO-0034 §4.2 and §6 carry it. Same origin as (r).
  (t) Three files state how many verifiers need the private data, and no
  two agree. `local-CI.sh` line 16 says "Six of the nine" and names the
  six; `.github/workflows/ci.yml` line 6 says "four of the seven";
  `CLAUDE.md` says "Five verifiers need `lotto_sms_raw.txt` and the
  scraped archive" while also saying three of the nine need no dump,
  which implies six. The script's figure is the corrected one (2026-08-20)
  and the other two were not moved with it. Surfaced again by the
  check-code sweep of 2026-08-31, which is the fourth time it has been
  raised. Not fixed here because the repair is a consolidation rather
  than a count: `CLAUDE.md` already names `local-CI.sh` as the
  authoritative statement of the asymmetry, so the question is whether
  the other two should carry a number at all, and "needs the dump AND the
  archive" may honestly be five where "needs data not in the repo" is
  six. Deciding that is what the fix is.

  (u) `ruff.toml` is the only declared lint contract, and three other
  tool families have none — so their defaults decide the verdict, which
  is the exact failure `ruff.toml`'s own header was written to stop.
  Measured 2026-08-31: `yamllint` on defaults reports three style
  findings on `.github/workflows/ci.yml` and `.github/FUNDING.yml`, one
  of which (`truthy` on the mandatory `on:` key) cannot be acted on
  without breaking the workflow; `typos` reports 119 findings of which
  112 are the bank's own reference prefix `VAS`; and `pyright` reports 38
  diagnostics and `mypy` one against a project with no annotations, all
  38 triaged as narrowing the checker cannot do. None of the four tools
  runs in `local-CI.sh`, so nothing is gated on any of it today. The
  decision is per tool: declare a contract, or record that the tool is
  not this project's and stop re-triaging it every sweep.
  (v) Three CODE comments restate wording the 2026-09-06 `review-contract` gate
  on CLAUDE.md corrected, and were deliberately left alone because a docs gate
  never edits code. `expiry.py` (above `DRAW_DAYS`) and `serve.py`
  (`period_buckets`'s docstring) both quote CLAUDE.md's retired phrasings — "the
  one hardcoded table in the project" and "renderer-only by design". The third
  matters more: `tools/verify_page.py`'s comment above the `LOTTO_TOKEN` child
  says "LOTTO_NO_BUILD keeps it off the network", and `_child_on`'s docstring
  says the same. It does not — that flag gates only the OPENING build
  (`serve.py::main()` binds it as a local; the `/refresh` route is handed the
  real `build_model`). What keeps that child off the network is that the case
  drives `/settings`, never `/refresh`. The same false claim was live in
  LOTTO-0014 section 4.3 and was fixed there in the same run. A maintainer
  trusting the surviving comments could reintroduce a real build against the live
  dump and the operator's API. Fixing these is an edit to three comments and
  changes no behaviour.
  (t) decided by the user 2026-09-25: remove the verifier counts from
  ci.yml and CLAUDE.md and point both at local-CI.sh, which keeps the
  explanation. No file carries a count.
  (v) fixed 2026-09-25 (3e76fd2): the three comments now say
  LOTTO_NO_BUILD skips only the opening build, and that /settings and
  /status, never /refresh, keep the children offline. (t) fixed
  2026-09-25 (89fc86e): the counts are gone from ci.yml, local-CI.sh and
  CLAUDE.md; local-CI.sh names the set.
  (u) fixed 2026-09-25 at the user's request ("please resolve"): all
  four tools now report zero, and each has a contract. yamllint:
  .yamllint (bare `on:` key allowed) plus the missing `---` markers.
  typos: _typos.toml (VAS, mis-, pre-empted, unparseable). pyright and
  mypy: pyrightconfig.json and mypy.ini at the 3.9 floor. The 40 type
  findings were read, none was a bug, and each was resolved without
  changing behaviour: explicit raises where need() hid a None check,
  saved references lifted out of their `if broken(...)`, an Any alias
  for the handler class the breaks patch, and three narrow guards. None
  of the four tools is in local-CI.sh yet, so nothing stops them
  drifting.
  (w) Seen 2026-09-25 while rendering demo screenshots: the page does
  not pluralise. The uncheckable banner says "1 are in a pool no results
  source carries" and the outstanding section says "Not checkable (1
  entries)". And the per-period table's Spent and Won headers sit left
  while their figures are right-aligned, so each figure lands under the
  next column's heading. Presentation only; no figure is wrong.
  (x) Seen 2026-09-28 while checking the project hub page against the
  README: README.md § What it does still leads with the old framing. Its list
  ends on "Flags what is still claimable, and when each prize expires" and
  omits the re-buy warning (LOTTO-0034), the local page and tray, spend
  against winnings by period (LOTTO-0036) and the payout reconciliation
  (LOTTO-0029). The README's opening and § How you would know it works are
  already current; only that list lags. The hub site's copy was corrected the
  same day (its commit 913c69e), so the README is now the staler of the two.
  Documentation only.
  Decided by the user 2026-09-28. (p): keep the tray alive; show ONE
  notice that the warn state cannot be saved, then suppress re-buy
  notices until restart. (q): give ndraws < 1 its own wording, carrying
  no ticket data. (o): correct INV-15's prose to what the case does; do
  not move a builder case into verify_page. (d): a >6-number non-Lotto
  board is reported not checkable with a reason, never scored as one
  line. (s): close as a known limit; LOTTO-0034 s4.2 and s6 already
  carry it.
  Resolved 2026-09-28. (b) backfill.py::month_number() reads full or
  abbreviated months; an unreadable one drops that row with a SKIPPED
  line. Checked by tools/verify_sources.py::parse_page_reads_months,
  observed red (KeyError) on the old parser. (e) LOTTO-0001 s8
  recomputed from s10: over 50 requests a month, not ~30; the rejection
  stands on cost. (f) LOTTO-0013's dated counts now read as dated, and
  point at CASES and --list for the current set. (g) LOTTO-0014 s5 names
  only what the splits moved and says how to find any other invariant's
  owner. (h) CHANGELOG [Unreleased] has one Security block, in canonical
  order; the only line lost is the duplicate heading. (o) INV-15's Test
  clause and LOTTO-0002 s7 now say the case renders a hand-authored
  model and never runs the builder, and name the gap. (s) closed as a
  known limit, per the user; LOTTO-0034 s4.2 and s6 carry it. (w) the
  page says "1 entry" and "1 is", and the Spent and Won headings sit
  over their figures; checked by verify_page.py::counts_read_as_english,
  red under --break plural_ignored and on the old page.py. (x) README's
  What it does list now leads with the re-buy warning and names the
  page, periods and payout check. Still open: (d), (p), (q), which need
  spec amendments first.
  (d) design drafted 2026-10-08, not yet written into a spec. Oversized means
  more numbers than one line of the game holds: PowerBall 6 counting the
  PowerBall, Daily Lotto 5. That generalises the user's ">6" so a 6-number
  Daily board is not scored as one line either; tell the user when presenting.
  parse() records the labels in Ticket.oversized. history.scorable() returns
  False for every entry of that ticket, because the price per line is unknown
  so the whole ticket cannot be priced. check.uncheckable_report() gains a
  count odd_board, decided BEFORE too_old and no_pool. serve.py's per-entry
  reason moves into a pure serve.entry_reason() so a case can call it. The
  page banner names the reason, and its sentence "nothing exists to score them
  against" is reworded to hold for all three reasons. verify_coverage.py
  recomputes scorability itself, so it applies the size rule too. LOTTO-0009
  INV-7 stays loud on such a ticket. New CI-lane verifier tools/verify_boards.py
  with breaks oversized_scored_as_line, oversized_misfiled, odd_board_unnamed.
  Invariants: LOTTO-0001 INV-67 (parse, gate, report) and LOTTO-0002 INV-68
  (reason and banner). Specs to amend: LOTTO-0001 s4.2, s5, s11; LOTTO-0009
  s4.6 counts, INV-7, s9; LOTTO-0002 s4.1 model and s4.5.
  (p) and (q): written into LOTTO-0034 2026-10-08 as INV-65 and INV-66; gate
  owed, then build.
  Closed 2026-10-15: the last three open letters shipped. (d) oversized
  boards - LOTTO-0001 INV-67, LOTTO-0002 INV-68, LOTTO-0009 INV-7's
  oversized half; tools/verify_boards.py (CI lane, four cases, six
  breaks). (p) and (q) - LOTTO-0034 INV-65 and INV-66 in
  tools/verify_expiry.py. The user's 2026-10-15 decisions: per-game
  board size confirmed; an oversized ticket is reported apart from
  verify_pools' unresolved count.
  (y) Seen 2026-11-21 while testing LOTTO-0102 in a bare ubuntu:22.04
  container: on a desktop with no system tray, `tray.py::main()` shows a
  modal `QMessageBox.critical` and SIGTERM does not end it.
  `quit_on_signals()` queues `app.quit`, which does not close a dialog's
  own event loop; the process outlived `timeout 8` by minutes. Spawns no
  child, so nothing is orphaned. Not from LOTTO-0102: the same code path
  on any build.
  2026-11-28: (y) is still open (reproduced headless) and is now filed
  as part of LOTTO-0118, with the tray's other startup and shutdown
  fixes.
  2026-11-28: (y) is DONE in LOTTO-0118. The no-tray message is shown
  inside app.exec(), so the queued quit ends it;
  verify_page.py::no_tray_ends_on_signal was red (SIGTERM did not end
  it) before the fix and green after.
  (z) Seen 2026-12-23 while recording trailer clips of 1.2.0. Two page flaws,
  neither fixed.
  - **The Undo button is cut off on a common window size.** On the Wins tab,
    Accepted by you is 1428 px wide in a 1400 px box, so Undo needs a
    sideways scroll. Measured with demo_page.py's model at window widths
    1441, 1536, 1600, 1707 and 1920; fine at 1280, 1440 and 2560. The
    Not yet paid and Paid tables fit at every one.
  - **Not yet paid says "see the banner above" when there is no banner.**
    With every entry checkable and no win waiting, the sentence still ends
    that way, and page.py draws no banner.
  (aa) Reported by shellcheck SC2337 on 2026-12-23, not seen happening:
  local-CI.sh decides "documentation only" from `printf | grep -qv` under
  pipefail. If grep exits early on a very long file list, printf can fail
  and the pipe reads as "no code file", so a code push would skip the
  gate. The three other hits can only fail a good run or skip a retry.
  Fix: feed grep with `<<<`.
  (z) and (aa) fixed 2026-12-23. (z): the column floor and the card
  width move from 90rem to 99rem (LOTTO-0002 INV-86). Measured in
  headless Chrome, a full Lotto 5 Max win needed 1517 px of a 1400 px
  box, so Accept was cut off too; every table now fits from 1280 to
  2200 px. Not yet paid names the banner only when one is drawn:
  verify_page.py::empty_wins_name_a_real_banner. (aa): local-CI.sh feeds
  every grep -q with <<<. The defect is real: with a.py among 3,000 .md
  files the old script said docs only
  (verify_hooks.py::long_file_list_keeps_its_code, red then green).
  Source: cold-eyes-2026-08-01 loop 3.

- ✅ [LOTTO-0026] **A feed-side rename of `MATCH n` scores every line as a loss.**
  Kind: fix. Source: in-session-2026-08-03; approach approved by the user
  before the CI work interrupted it.
  Layman: if the lottery site renames its prize categories, every win would
  quietly turn into "you didn't win" — with no error anywhere.

  **This is the cardinal rule broken by shipped code on a money path**, and
  the direct sibling of LOTTO-0007(a): the same failure, one function
  earlier. `check.py::check()` decides a line won by
  `label = api_label(...)` then `if label not in pays: continue`. `pays`
  comes from `paying_combinations()`, which raises when a pool has no recent
  draw — but *not* when the division table parses into labels that simply do
  not match. Rename `MATCH 3` to anything else upstream and `pays` is full
  of valid keys, every lookup misses, every line `continue`s, and the run
  reports zero wins with no diagnostic. **INV-22 cannot reach this**:
  `amount()` runs only after a match, so the 2026-08-02 guard never fires —
  there is nothing to price because nothing was recognised as a win.
  LOTTO-0001 §11 already carries the row (`§4.4 label grammar | **nothing**`).

  **Revised 2026-08-03: the failure arrived before the guard did.** Reading
  the grammar off the live feed to write step 1 found the API had already
  moved — or had never been read correctly — and 53 PowerBall wins were being
  scored as losses. LOTTO-0027 fixed the labels and shipped the check; this
  item still owns the **runtime** half, because a check that runs when someone
  runs it does not stop the next rename from being silent in between. Two
  things changed here as a result:
  the rule is now **reachability, not conformance** — the approved
  "raise when *no* label conforms to `MATCH n`" would have sat quiet through
  LOTTO-0027, since the plain labels conformed and only the PowerBall-qualified
  ones moved (user decision, 2026-08-03); and step 1's §11 row 547 is already
  written, so what remains for the spec is INV-26 itself and its §6 failure
  mode.

  Agreed approach, in this order:
  1. Amend `docs/specs/LOTTO-0001-lottery-ticket-tracker.md` — a new
     invariant for the grammar check, its §6 failure mode, and the §11 rows
     (542 for INV-5, 547 for the label grammar). Gate with `/cold-eyes`
     before implementing, per the cold-eyes-then-implement ordering.
  2. Implement the guard in `paying_combinations()`, mirroring its existing
     raise: a division table carrying a division **no label this project can
     build will ever equal** means the grammar moved — raise rather than
     return a dict with a hole in it. Reuse `tools/verify_pools.py`'s reach
     rule rather than writing a second one, and mind its direction (LOTTO-0001
     §4.4). Red-test first; LOTTO-0027's `+ PB` labels are a real red state to
     test against rather than a contrived one.
  3. ~~Widen INV-5's grep so it can see the f-string grammar in
     `api_label()`/`site_label()`.~~ **Revised 2026-08-03: there is no
     widening that works, and the spec now says so instead.** The labels are
     built with f-strings, so any pattern broad enough to see the grammar
     fires on the correct code that constructs it — a check that is red on a
     healthy tree is worse than the blind spot it replaces. LOTTO-0007(c)
     therefore closes against **INV-26**, which detects a rename by reading
     the feed rather than by reading the source, and INV-5's §11 row records
     both the limit and where the cover actually comes from. INV-5 keeps its
     production-only glob and its original job: catching an inlined division
     table.

  **Do not "fix" this by returning `{}` or a default** — that is the exact
  failure the guard exists to prevent, and `paying_combinations()`'s
  docstring already says so for the no-draw case.
  Progress (2026-08-03): **step 1 done.** LOTTO-0001 §5 carries **INV-26**
  (reachability, with its direction and why conformance is not a substitute),
  §6 carries the matching failure mode, and §11's INV-5 and label-grammar rows
  are rewritten. Step 3 was revised rather than done, above. The document goes
  to `/cold-eyes` before step 2 touches `paying_combinations()`, per the
  cold-eyes-then-implement ordering.
  **Loop 7 is closed** (2026-08-03). All 19 distinct findings across its two
  lanes were verified against current files; all 19 were true, all 19 are
  fixed, 0 dismissed. The record is LOTTO-0001 §13's loop-7 row, and
  `docs/reviews/LOTTO-0001-cold-eyes-loop7.md` is now a pointer at it rather
  than a findings list.
  **The fork both lanes raised is settled, the way the default said.**
  INV-26's runtime raise is marked *pending* in §4.4, §5, §6 and §11 rather
  than step 2 being landed first — because three of loop 7's own findings are
  precisely the contract holes step 2 must build against: the `(hits,
  special)` domain, whether the raise aborts the run or fails one pool, and
  whether "publishes for a pool" means the pool's history or its newest draw.
  Landing step 2 first would have built from the gaps the gate had just found.
  **The pending markers come off with step 2, which is all this item still
  owes.**
  Two of the fixes landed in code rather than prose, both in
  `tools/verify_pools.py`: INV-26's reach check gained the anti-vacuity floor
  INV-3 and INV-6 both carry — zero live pools, or any live pool whose
  division table is empty, now fail, where before both states printed
  `0 unreachable` and passed (red-tested on both branches) — and the comment
  justifying the check's direction carried the wrong counter-example verbatim
  (`MATCH 6` for Daily Lotto, which the domain caps at five and so never
  builds; the real buildable-but-unpublished daily labels are `MATCH 0` and
  `MATCH 1`). `./local-CI.sh` 9 checks PASS.
  **The gate is closed: converged by cap at three loops (7, 8, 9).**
  51 distinct findings across the three loops (19 + 14 + 18), 50 verified,
  50 fixed, 1 dismissed on evidence, **0 deferred** — there is no findings tail to fold
  in. Each loop's row in LOTTO-0001 §13 carries the detail.
  Loop 9's two structural results are the ones that outlive this item.
  **§4.3 never stated `history.py::POOL_NAMES`**, the table `all_draws()`
  filters the API response on — and two of its seven strings are June-2026
  rebrand names (`LOTTO 5 MAX`, `PowerBall XTRA`), so an implementer
  rebuilding `history.py` from the spec would get zero API draws for `lotto/2`
  and `powerball/1` with no error at all. It is now stated. That it surfaced
  only at loop 3, after two cold reads had passed over it, is the evidence
  behind the second result: **the document is 831 lines and should be split.**
  Recommended, not done — the call is the user's, and LOTTO-0001 is the
  project's root contract, so the split needs its own item.
  A third thing worth carrying: §7's path-resolution paragraph produced a
  finding in **all three loops** (a false exception, then the hazard written
  backwards, then the wrong scripts). It is now a four-row table. Prose that
  fails three independent cold reads is a shape problem, not a wording one.
  Resolved (2026-08-04): **step 2 landed, and the item is closed.**
  `check.py::paying_combinations()` now builds its division table, subtracts
  `check.py::buildable_labels()` from it, and raises on anything left over —
  the same abort as the no-recent-draw raise beside it, for the same reason.
  The domain lives in `buildable_labels()` bounded by `check.py::MAINS` and by
  which games `match()` can report a special hit for, exactly as INV-26 states.
  `tools/verify_pools.py` keeps its own transcription of that domain rather
  than importing the new function — the same reason its price table is
  transcribed — so a domain widened by mistake still fails the sweep, and its
  live-pool loop now catches the raise and reports it instead of aborting
  mid-sweep. Three probes drive the raise itself: the `+ PB` state that
  actually shipped, the daily-domain bound, and the converse that a feed
  publishing a subset of the buildable labels must **not** raise.
  Red-tested both ways (LOTTO-0001 §7): guard disabled → 2 probes `NO RAISE`,
  exit 1; direction reversed to set equality → `FALSE RAISE` plus 6 unreachable
  divisions across three live pools, exit 1. The pending markers are off §4.4,
  §5, §6 and §11, and §7 now records the red test. `./local-CI.sh` PASS,
  `python3 check.py` unchanged at R2,731.60 claimable.
  Source: in-session-2026-08-03; approach approved by the user before the CI work interrupted it.

- ✅ [LOTTO-0027] **The API's PowerBall division labels never matched, so 53 wins read as losses.**
  Kind: fix. Source: in-session-2026-08-03, found while writing LOTTO-0026's
  spec amendment — the grammar was read off the live feed rather than out of
  the document, and the document was wrong.
  Layman: every PowerBall prize that needed the PowerBall number itself was
  reported as "did not win". The tool was asking for a prize category spelled
  a way the lottery does not spell it.
  `check.py::api_label()` built `MATCH 5 + PB`, and `MATCH 0 + PB` for a line
  matching only the PowerBall. The feed publishes `MATCH 5 + POWERBALL`, and
  names the PowerBall-only division `MATCH POWERBALL` — no digit, no `+`.
  `check()`'s pay gate is `if api_label(...) not in pays: continue`, so every
  such line continued past as a loss, with no error anywhere and no figure on
  the page distinguishing it from a real miss.
  **This is LOTTO-0026's failure, already arrived** — and the guard approved
  for that item would not have caught it: the plain `MATCH n` labels still
  conformed to the grammar, and only the PowerBall-qualified ones had moved.
  That is why LOTTO-0026's rule became *reachability* rather than conformance,
  decided with the user 2026-08-03.
  Measured on the current dump: **86 → 139 wins**, lifetime R2,650.60 →
  R3,213.30, claimable 62 lines / R2,417.90 → 92 lines / R2,730.40. Nothing
  was repriced — 53 wins that were there all along are now reported. The
  archive branch needed no change: `site_label()` already built the payout
  table's own `0 + PowerBall` grammar, so these lines priced correctly the
  moment the gate stopped dropping them.
  Red-tested first, per the project's rule that a case is observed failing
  before it is trusted: the new division-label reach case in
  `tools/verify_pools.py` reported 12 unreachable divisions across the two
  PowerBall pools and exited 1 against the shipped labels, 0 after the fix.
  Its direction is load-bearing and stated at the site — every *feed* division
  must be buildable, never the converse, since `api_label()` legitimately
  builds `MATCH 6` for Daily Lotto and `MATCH 0` for a line that hit nothing.
  Noted, not chased: the pre-fix lifetime measured R2,650.60 today against the
  R2,651.60 recorded on 2026-08-02, one win R1.00 apart. `results.py` holds
  divisions in memory only, so API prize amounts are re-read every run and are
  not frozen the way the archive cache is; an operator-side revision fits, and
  it predates this change either way.
  LOTTO-0001 §4.4's grammar table had the wrong API column and is corrected
  from the live feed; §7 and §11 follow.
  Left alone deliberately: `docs/specs/LOTTO-0002-local-web-page.md` §7's
  worked example and its figure table are a dated snapshot of one run
  (R2,651.60 lifetime, 86 wins) and now understate by these 53 wins. They
  illustrate what the page displays rather than stating a contract, so they
  are refreshed the next time that document is gated rather than edited here
  — an edit would owe it a cold-eyes loop of its own for no design benefit.
  Source: in-session-2026-08-03, found while writing LOTTO-0026's spec amendment — the grammar was read off the live feed rather than out of the document, and the document was wrong.

- ✅ [LOTTO-0006] **Backfill results earlier than 2025-01-01.**
  Kind: enhancement. Source: in-session-2026-08-01; re-valued 2026-08-02.
  Layman: check really old tickets too — and it would prove the maths is right.
  The 2025-01-01 floor is a configured default in
  `backfill.build(years=(2025, 2026))`, not a limit of the archive itself.
  **Promoted from 💭 to 📋 on 2026-08-02.** Both reasons it was parked have gone:
  it was "low value" because prizes expire after 365 days and could no longer be
  claimed, but the bank pays winnings out automatically (LOTTO-0011), so an old
  win is money already received rather than money forfeited — and reporting it
  correctly still matters.
  The stronger reason is that it now comes with a **test oracle**. LOTTO-0010
  found 14 payout messages, all for 2023 tickets, all currently unscorable.
  Backfilling to 2023 converts them into 14 tickets whose correct answer is
  already known from the bank's own record — the only end-to-end check of
  parsing, pool derivation, matching and pricing this project can have.
  Do LOTTO-0010 first: without the reconciliation script the oracle is unread.
  **Unblocked 2026-08-19** — LOTTO-0010/0029 shipped, and `check.py::reconcile()`
  is that script. 142 references sit in `unscored` because an entry nothing
  can score may be what the bank paid on; backfilling converts them into
  known-correct answers. That is this item's value, now measurable.
  Resolved 2026-08-31. `backfill.build()` now scrapes from `FIRST_YEAR`
  (2022, the year of the earliest purchase SMS) to the current year, replacing
  the literal `(2025, 2026)`. The top end is computed so it cannot silently
  stop fetching each January. The floor is data-driven rather than a limit of
  the archive, which carries earlier years: `history.scorable()` reports an
  older ticket as UNCHECKABLE rather than scoring it against the wrong draws,
  so a floor set too high fails safe.
  Purely additive: every previously-known draw is byte-identical.
  The test oracle this item promised paid out. Uncheckable entries fell from
  974 to 11, and those 11 are the `daily/1` pool no source carries, so no
  ticket is now excluded wholly. Reconciliation against the bank: `unscored`
  142 -> 3, `agree` 61 -> 198, computed lifetime R3,343.20 -> R7,994.30
  against the same R8,332.70 paid, and the unexplained difference R4,989.50 ->
  R338.40. `unpaid` is still ZERO - the figure LOTTO-0037 says must not move.
  The residue is NOT explained by this and stays with LOTTO-0033/0037: `low`
  still 15, `unexplained` still 4, and `high` rose from 2 to 4.
  LOTTO-0036's period view widened with it: 20 month buckets from 2025-01
  became 46 from 2022-11, and the compared share of lifetime spend went from
  38.5% to 98.7%.
  One contract change fell out, and it was a fact about the world rather than
  a defect. There was no Lotto draw on 2024-12-25, so INV-51's "within one
  day" bound went red on three tickets spanning it. `DRAW_DAYS` is a weekly pattern and cannot express a schedule change, so a cancelled or later-moved draw lands the projection EARLY - the safe direction for a warning, since it still arrives before the ticket runs out. A draw moved EARLIER would land it late, which is not safe; nothing in the archive has ever done that, and the spec carries it as a live exposure rather than an impossibility.
  INV-51 now asserts the SIGN (never later than the real draw) with the 98%
  exact floor unchanged; measured zero late. User's call, 2026-08-31, shown
  four options. LOTTO-0034 amended and re-gated.
  Verified: `./local-CI.sh` 13/13 PASS, and INV-51's own `--break
  exclusive_start` still reddens it (1213 late) with no new collateral.
  Source: in-session-2026-08-01; re-valued 2026-08-02.

- ✅ [LOTTO-0017] **INV-19 says "no Qt" but cannot see a PyQt import.**
  Kind: fix. Source: cold-eyes-2026-08-02 (LOTTO-0013 re-gate, loop 4).
  Layman: A safety check has a blind spot: it would miss one of the two ways of importing the graphics library.
  `tools/verify_page.py::serve_is_headless` collects the child interpreter's
  `sys.modules` and flags a name containing `PySide`, or a module whose
  top-level package is exactly `Qt`. `PyQt6.QtCore` is neither — so an import
  of it in `serve.py` or `supervise.py` passes a case whose invariant reads
  "pulls in no Qt or PySide6 module".
  Not theoretical: measured 2026-08-02, **PyQt6 is importable on this machine**
  (`~/.local/lib/python3.13/site-packages/PyQt6/`), so the breach is reachable
  today by anyone reaching for the wrong binding out of habit.
  The fix is one arm on the predicate — also flag a top-level package matching
  `^PyQt\d*$`. Do it under the project's own rule that a case must be observed
  failing first: add a `--break pyqt_import` alongside the existing
  `qt_import`, confirm `serve_is_headless` goes red, then widen the predicate
  and confirm it goes green. That takes the break count from thirteen to
  fourteen; CLAUDE.md and LOTTO-0013 §7 both state it and must move together.
  Documented meanwhile in LOTTO-0013's INV-19 clause, which names the gap
  rather than papering over it — so this item closes a stated gap, not a
  silent one.
  Resolved 2026-08-12: the probe predicate gained a third arm —
  `re.fullmatch(r'Qt|PyQt\d*', top_level)` — so a `PyQt6.QtCore` import in
  `serve.py` or `supervise.py` now fails INV-19's case instead of passing it.
  Observed failing first, per the project's rule: `--break pyqt_import` appends
  a real `import PyQt6.QtCore` and the case reported PASS before the widening,
  red after. PyQt6 measured at 6.10.2 on this machine, so the breach was live.
  Two bullet claims did not survive checking and are corrected here: the break
  count went from **thirty to thirty-one**, not thirteen to fourteen (LOTTO-0019
  had added eight since this was written), and CLAUDE.md was already correct at
  thirty. LOTTO-0013 §5 and §11 updated in the same change; the §11 row now
  names both red-tests instead of naming the gap.
  Source: cold-eyes-2026-08-02 (LOTTO-0013 re-gate, loop 4).

- ✅ [LOTTO-0022] **LOTTO-0001 owes a cold-eyes loop for INV-22.**
  Kind: doc. Source: in-session-2026-08-02 (LOTTO-0007a).
  Layman: A safety review that is due on the spec we just changed, so it does not quietly go unread.
  LOTTO-0007(a) added **INV-22** to
  `docs/specs/LOTTO-0001-lottery-ticket-tracker.md` §5 and rewrote two §11
  rows. The amendment has not been through the gate: it was written, checked
  against the code and red-tested, but no independent reader has seen it.
  Small and self-contained — one invariant, its test clause and two table rows
  — so one loop should settle it, the same shape as the LOTTO-0002 and
  LOTTO-0013 re-gates on 2026-08-02.
  Filed rather than run because that session had just stopped a gate by
  decision, and spending four more reviewers without asking would have been
  the wrong call. It is recorded here so the obligation outlives the
  transcript: the fix is shipped and checked, what is outstanding is the cold
  read of the contract describing it.
  Worth folding in with LOTTO-0001's next amendment rather than running alone,
  if one is coming soon.
  Resolved 2026-08-02: two loops, recorded as LOTTO-0001 §13 loops 5 and 6.
  23 verified findings fixed, 2 dismissed on evidence, 1 filed as LOTTO-0023,
  1 surfaced code-side. Accepted at two loops, not stopped by the cap.
  "One loop should settle it" was wrong, and the reason is worth keeping: the
  amendment itself was sound, but it had left **§6 still describing the
  pre-INV-22 behaviour** — so the failure-modes section an implementer reads
  for the unhappy path licensed exactly the R0.00 default INV-22 forbids. The
  contradiction sat five sections from the new invariant, which is the distance
  the author cannot see and a cold reader can. Second: **INV-5's recorded test
  was red against correct code**, because its glob swept the `tools/` doubles
  and one of those doubles is INV-22's own probe — so the obvious repair
  deletes a guard on the cardinal money rule. Both were found independently by
  both lanes. Loop 6 found no CRITICAL, confirming the fixes held.
  Source: in-session-2026-08-02 (LOTTO-0007a).

- ✅ [LOTTO-0023] **A win in a retired prize division is dropped silently, with no count.**
  Found by a cold-eyes lane on LOTTO-0001 during the LOTTO-0022 gate, and
  verified against the code.

  `check.py::check()` tests every line's label against
  `paying_combinations()`, which reads the division set from the pool's
  **newest** draw. A pre-handover division with no current equivalent
  therefore fails the gate and the line is dropped before `amount()` runs.
  LOTTO-0001 §4.4 has always called that "a known limit, not an oversight",
  and §11's label-grammar row reads `nothing`.

  The cardinal rule in its *omission* form: the win leaves no row, no count
  and no diagnostic, and reads exactly like a losing line. INV-22 closed the
  same shape on the money path one step later (an unpriceable win raises);
  this is the step before it, where the line never reaches pricing at all.

  **It is not unreportable by construction**, which is why this is filed
  rather than accepted. The gate uses the newest draw's division set; the
  draw being scored carries its **own** set (`results.py::divisions()` for
  API draws, the payout page for archive draws), and a label absent from the
  current set but present in that draw's own set is a retired-division win
  rather than a loss. The two cases are separable with one extra lookup,
  already memoised per draw.

  Scope decision needed before building: report a count beside the
  uncheckable report (cheap, honest, no repricing), or score and price such
  lines (changes the totals, and the prize is almost certainly past the
  365-day claim window anyway — every archive draw predates 2026-06-01). The
  count is probably the whole fix.

  Not a regression and not urgent: no such line is known to exist. What is
  known is that if one does, nothing says so.
  **Layman:** If an old ticket won in a prize category the lottery no longer runs, it vanishes from the report instead of being flagged — it looks exactly like a losing line.
  Kind: fix.
  Source: cold-eyes-2026-08-02 (LOTTO-0022 loop 6).
  Costed 2026-08-12 while picking the next item, and NOT built — the note
  is here so the next session does not redo the analysis. The bullet says the
  extra per-draw lookup is "already memoised per draw"; it is not memoised in a
  way that helps. `check.py::check()` drops a line at `if label not in pays`,
  and separating a retired-division win from a loss means consulting **that
  draw's own** division set. Every non-winning line reaches that branch, and a
  losing label ("MATCH 1") is absent from both sets, so the lookup cannot be
  bounded to near-wins — `buildable_labels(game) - set(pays)` contains every
  losing label too. So the honest implementation fetches one division table per
  (pool, draw) actually scored: `divisions()` for API draws, and
  `backfill.payouts()` — a page scrape per draw DATE — for archive ones. Daily
  Lotto alone draws nightly since 2025-01-01, so that is several hundred new
  payout-page fetches on a cold cache, against today's zero (the table is
  fetched only when a line has already won).
  That does not kill the item, but it makes the scope question in the bullet a
  real design decision with a fetch budget attached, not a "count is probably
  the whole fix" tidy-up. Two ways out worth weighing first: confine the check
  to archive-era draws (the handover is the only division-structure break known
  to exist, and LOTTO-0026 already raises on a mid-API-era grammar move), or
  compare division SETS per pool-era once rather than per line. Either wants
  deciding before code.
  Resolved (2026-08-12) as INV-31, after the user chose "flag it, don't
  price it" over scoring such wins. `check.py::retired_divisions()` compares
  each pool's archive-era division structure against the current set,
  `retired_report()` names any gap, and `tools/verify_pools.py` sweeps every
  live pool with three probes.
  **The costing note above was right that a per-line answer is unaffordable,
  and wrong about what the question is.** It is structural, not per-line:
  what moves at a handover is a pool's division set, so the last archive
  draw before the break samples the era that ended — six payout pages, one
  per live pool, cached thereafter, against the several hundred a per-(pool,
  draw) lookup needed. That reframing is what made the item buildable
  without a scope decision about fetch budget.
  **The finding that matters: there is no retired division.** All six live
  pools compare clean. The premise LOTTO-0023 was filed on — "if one exists,
  nothing says so" — held, but no instance existed, and now something says
  so. That is why the report is pool-level: with no gap there are no dropped
  lines to count, and counting them is the follow-up worth building once
  there is something to count.
  **A near-miss worth recording, because it nearly shipped backwards.**
  Lotto archive pages spell Division 8 as `2 + Bonus` on some draws and a
  bare `2` on others, and all three Lotto pools sample a bare-`2` page. Read
  as a distinct "Match 2" division, the check reports a retired division on
  every Lotto pool and flags every match-2-without-bonus line in the archive
  era as a possible win — a loss reading as a win, the cardinal failure
  inverted. Settled from the pages themselves rather than by reasoning: both
  shapes state "eight prize divisions" in prose and carry exactly eight
  rows, so it is one division inconsistently labelled. `amount()` already
  leaned on that equivalence from the other direction, though its comment
  described it as a structural difference rather than a labelling one.
  Both failure directions were observed red before the case was believed: a
  detector stubbed to return nothing misses both gap probes, and the
  ambiguity rule deleted reports a false gap on all three Lotto pools.
  `./local-CI.sh` PASS on both lanes.
  **Gate owed:** LOTTO-0001 gained INV-31 and a rewritten §11 row, which is
  an authoring edit under global rule 14, so `review-contract` on that spec
  has not yet run.
  **Still owed, and now larger — updated 2026-08-13.** The user was asked and
  chose to defer it again, on the standing argument that the document is past
  the size a cold read covers (its own loop-9 log says so). Since then §4.1 has
  been substantially rewritten twice by LOTTO-0030: the adb `WHERE` clause and
  its two `NOT LIKE` exclusions, the VAS-is-not-lottery reasoning, the
  asynchronous-`activeConversations()` warning, and — the part that most wants
  a cold read — a **weakened guarantee**, where "only lottery messages ever
  cross to the PC" became the narrower claim the filter can actually make.
  A downgraded guarantee is exactly the kind of change a gate exists to catch,
  so whoever runs it should start there. The split argument is unchanged and
  still the user's call.

- ✅ [LOTTO-0039] **Pin the CI actions to commits and narrow the runner's token.**
  A whole-tree `check-code` run produced 191 raw findings across twelve
  tools. 182 were false positives and are recorded with their reasoning in
  `.ants_review_falsepos.jsonl`; five were real and are fixed here.

  Three were `zizmor` findings on `.github/workflows/ci.yml`.
  `actions/checkout` and `actions/setup-python` were pinned to `@v7`, a
  tag the publisher can repoint at other code after the line was
  reviewed — both now name the commit `v7` resolved to on 2026-08-31
  (checkout v7.0.1, setup-python v7.0.0), with the readable version kept
  beside them as a comment. The job declared no permissions, so its token
  took the repository default; it is now `contents: read`, which is all a
  gate that pushes nothing and uploads no artifact needs. And checkout
  left its credentials in `.git/config`, which is what turns a later
  artifact upload into a leak — `persist-credentials: false` now.

  Two were internal. `serve.py::log_message` overrode its base with a
  signature that dropped the `format` parameter; it stays the no-op
  LOTTO-0014 requires and now matches what the standard library calls it
  with. `watch_sms.py` carried a `seen_signals` counter that was
  incremented on every signal and read nowhere in the tree — its sibling
  `last_signal` is the one `idle_for()` actually uses.

  Verified: `zizmor` 4 findings to 0, `pyright` on `serve.py` 3 to 2 (the
  two remaining are the guarded `int(raw)` false positive), `vulture` on
  `watch_sms.py` 2 to 0, and `./local-CI.sh` green across all twelve
  checks with both lanes running and the privacy check at full strength.
  **Layman:** The automated check on GitHub now runs with the least power it needs, and against exactly the code that was reviewed.
  Kind: security.
  Source: check-code-tree-2026-08-31.

- ✅ [LOTTO-0040] **Deferred review findings in the SMS parser.**
  From the 2026-09-01 review-code sweep. The lane's HIGH (the uncaught
  ValueError family) was fixed; these are its MEDIUM and LOW tail.

  - MEDIUM tickets.py:170 - the board-line regex `(?:-?\d+\s*)+` can
    backtrack catastrophically because `\s*` matches empty. One crafted SMS
    hangs every later run, permanently, because the record stays in the dump.
    Fix: `^([A-Z]): (-?\d+(?:\s+-?\d+)*)\s*$`.
  - MEDIUM tickets.py:263 - the `^Row: N address=` boundary guard is applied
    by watch_sms.py only; the adb bulk path sanitises nothing and rows() does
    not defend, so a crafted body can fabricate a payout record.
  - LOW tickets.py:271,291 - file handles left to refcount collection, and
    the dump is read twice per run.
  - LOW tickets.py:166 - the comment names indentation as what excludes
    Multiplay lines; the code strips first, so it is the single-letter label.
  - INFO tickets.py:158 - the old format is read DD/MM/YYYY, correct for ZA,
    but every fixture uses 01/01/2020, which cannot distinguish it from MM/DD.
  Resolved 2026-09-02, local-CI.sh green on both lanes.

  Fixed: the board-line regex no longer nests a quantifier over an optional
  separator, so a crafted SMS cannot hang every later run (measured 1.2s at 24
  digits before, and the strict form rejects no board line in the dump); load()
  and load_payouts() close the dump through a context manager; and the comment
  at the board loop named indentation as what excludes a Multiplay combination
  when the line is stripped first - it is the absent "X: " label.

  Documented, because no code fix exists: the `Row: N address=` boundary is not
  escaped, so rows() cannot tell a forged record from a real one after the fact.
  The guard has to sit on the writing side, watch_sms.py has one and the adb
  import has no project code to put one in. Said so in rows() and at both copies
  of the adb command. The fix needs a decision and is filed as LOTTO-0061.

  Dismissed: the dump being read twice per run. It is about a megabyte, read
  once per process, and a cache would need invalidating whenever watch_sms.py
  appends - state bought for nothing.

  Carried to the test audit: the old date format is read DD/MM/YYYY, correct for
  ZA, but the only fixture is 01/01/2020, which cannot tell DD/MM from MM/DD. It
  needs a test written, not an edit here.
  **Layman:** Smaller robustness fixes in the code that reads ticket messages.
  Kind: review-fix.
  Source: review-code-2026-09-01 lane sms-parsing.

- ✅ [LOTTO-0041] **Deferred review findings in the two results sources.**
  From the 2026-09-01 review-code sweep. The lane's three HIGHs (retry arms,
  atomic writes, parse_page shape validation) were fixed; these remain.

  - MEDIUM history.py:64 - an empty or non-numeric winNumList raises and
    aborts every consumer; the pool filter does not exclude a not-yet-drawn
    record.
  - MEDIUM backfill.py:52 - the current year's listing page is cached
    permanently on first fetch and can never be refreshed.
  - MEDIUM backfill.py:27 and history.py:25 - CACHE and ARCHIVE are
    cwd-relative. supervise.py works around this per-caller with cwd=HERE and
    verify_privacy.py resolves from __file__, so the project holds both
    patterns. Anchor them to __file__.
  - MEDIUM backfill.py:57 - one HTTPError aborts the whole backfill; with
    FIRST_YEAR now 2022, one 404 discards five successful pools.
  - LOW backfill.py:149 - "Rollover" passes startswith("R") and float() then
    raises. LOW results.py:68 - a non-dict payload raises AttributeError.
    LOW results.py:84 - divisions()'s defaults silently mean the base pool.
    LOW - no encoding= on any open() while the wire is decoded as UTF-8.
  Resolved 2026-09-02, local-CI.sh green on both lanes. All eight findings fixed.

  all_draws() skips a record whose winNumList is absent, empty or unparsable
  rather than raising out of int() and taking every consumer with it - a draw
  the feed lists before it happens carries no numbers. A malformed one is said
  out loud, the way backfill.parse_page() already does; a record with no main
  numbers is dropped for the same reason.

  CACHE and ARCHIVE are anchored to __file__, and history.py imports ARCHIVE
  from backfill.py rather than keeping a second copy - the scraper owns where it
  writes. Proved from /tmp: 486 lotto draws load with the working directory
  elsewhere. backfill's __main__ writes through the same constant instead of a
  literal.

  fetch() no longer caches the CURRENT year's listing page. A past year is
  closed, so a cached copy is good for ever; the current one is still growing,
  and caching it froze the archive at whatever day it was first fetched.

  build() collects HTTP failures instead of aborting on the first, and then
  REFUSES to write. Skipping a year would leave a hole covered() scores an entry
  straight across, which is worse than no archive at all.

  Smaller: a payout row whose amount will not parse ("Rollover" passes
  startswith("R")) is skipped rather than raising; _post() rejects a non-dict
  payload with a clear error instead of AttributeError from .get(); divisions()
  takes all four arguments, its defaults having silently named the base pool;
  and every file this lane reads is opened as UTF-8, which is how the wire is
  decoded and how the cache is written.

  Collateral, fixed in the same pass: supervise.py's comment on cwd=HERE listed
  three cwd-relative paths, two of which are now anchored.
  **Layman:** Smaller robustness fixes in the code that fetches draw results.
  Kind: review-fix.
  Source: review-code-2026-09-01 lane results-sources.

- ✅ [LOTTO-0042] **Deferred review findings in scoring and reconciliation.**
  From the 2026-09-01 review-code sweep. This lane produced no CRITICAL and
  no HIGH, but two of its MEDIUMs are the cardinal rule one layer below the
  page and are the most valuable items in this batch.

  - MEDIUM check.py:462,473 - `sum(r["computed_cents"] or 0 ...)` folds None
    (nothing scorable) into the printed total, then labels the remainder
    "unexplained" when LOTTO-0029 s2 says most of it is correct. Sum only the
    non-None records, print the excluded count, and rename the gap line.
  - MEDIUM check.py:155 - payouts() returns {} for an unparsable page, so
    retired_report() prints nothing and the run reads as clean. That is
    INV-31's own named break mode producing silence; both sibling call sites
    raise on the identical condition.
  - MEDIUM check.py:545 - `except OSError` whose stated reason cannot occur
    (load() already raised); what it actually does is delete INV-47's loud
    NO PAYOUT DATA notice on any I/O error.
  - MEDIUM check.py:39 - a second, undocumented pool selector on plusFlag,
    where history.py selects on winPoolName. Nothing asserts they agree.
  - LOW check.py:168 one-directional ambiguity guard; check.py:238 covered()
    recomputed per board; check.py:556 feed labels printed raw (CWE-150).
  Resolved 2026-09-02. All seven findings fixed and local-CI.sh green on both
  lanes. reconcile_report() draws both totals over the SCORED references and
  counts the unscorable ones beside them, and the gap line now says what it
  measures; retired_divisions() raises on an unreadable archive payout page
  instead of reporting a clean run; __main__'s `except OSError` is gone, so
  INV-47's notice cannot be swallowed; the second pool selector is gone, with
  history.py's winPoolName the project's only one (measured identical on all six
  live pools before removal); the archive-key ambiguity is read both ways round;
  covered() is hoisted out of the board loop; and feed and SMS text printed to
  the terminal goes through tickets.terminal_safe(). Collateral, fixed in the
  same pass: verify_pools.py's draws double carried no winPoolName, so it was
  not a feed row.
  **Layman:** The terminal report can fold "nothing could be checked" into a money total.
  Kind: review-fix.
  Source: review-code-2026-09-01 lane scoring-and-pricing.

- ✅ [LOTTO-0043] **Deferred review findings in the model builder and period totals.**
  From the 2026-09-01 review-code sweep. No CRITICAL or HIGH in this lane.

  - MEDIUM serve.py:232 - `inc[plus_flag]` raises KeyError for a Daily Lotto
    Plus purchase dated on or after HANDOVER, because plus_flag 1 is absent
    from that era's TIER_PRICES row. The whole build dies and State.fail()
    renders `{"what": "1"}`, blaming the operator's API for a table gap. The
    ticket class that crashes is the one INV-7 exists to REPORT.
  - MEDIUM serve.py:207,210 - the dump guard is absolute and the loader is
    relative, so started from any other directory the page renders
    "first build failed" instead of "the dump is missing" - two distinct
    named states of the cardinal rule, collapsed into one.
  - MEDIUM serve.py:172,277 - LOTTO-0002 s4.1 requires a ref collision on "?"
    to be reported rather than rendered; nothing detects one.
  - LOW serve.py:211,214 two clock reads across a 30-63s build; serve.py:466
    `except Exception` is not total so `building` can stick true forever;
    serve.py:338 read_settings() runs outside _settings_lock; serve.py:246
    history.covered() is walked three times per entry.
  Resolved 2026-09-02, local-CI.sh green on both lanes. All findings fixed.

  The KeyError is gone: an UNRESOLVED ticket has exactly one pool - the fallback
  to its printed name - and no increment to look up, so its entry is priced at
  the ticket's own cost. ('daily', 'sizekhaya') carries no plus_flag 1 row, so a
  post-handover Daily Lotto Plus killed the whole build and rendered
  State.fail()'s `{"what": "1"}`, blaming the operator's API for a gap in a
  hardcoded table. Measured before the fix: 0 entries currently take that path.

  serve.DUMP is one answer for where the dump is, used by the guard and by
  tickets.load() alike - started from another directory the page reported "the
  first build failed" for a dump that was merely missing.

  build_model() refuses to render a ref collision: two tickets with no Ref: share
  the "?" sentinel and every join keyed on ref would merge them. LOTTO-0002 s4.1
  said report it rather than render it, and nothing did.

  Smaller: work()'s guard is BaseException, so a SystemExit can no longer leave
  `building` set for the life of the process; settings are read under the write
  lock through _settings_snapshot(); covered() is called once per entry.

  Dismissed - two clock reads across a build. build_model() reads the clock ONCE
  (`today`); the other read is State.finish()'s timestamp, which is a different
  quantity and has to be taken when the build ends. Not reproducible in current
  source.
  **Layman:** A missing price-table row can crash the whole page build.
  Kind: review-fix.
  Source: review-code-2026-09-01 lane build-and-periods.

- ✅ [LOTTO-0044] **Deferred review findings in the page renderer.**
  From the 2026-09-01 review-code sweep. The lane's CRITICAL (three empty
  states rendering R0.00), both HIGHs on the poll, the pool-filter zombie and
  the switch labels were all fixed; these remain.

  - MEDIUM page.py:528 - json.dumps escapes for a JSON parser, not for an
    HTML script context: `<` and `/` stay bare. Calibrated to LOW on current
    reachability (the only writers of LOTTO_TOKEN are secrets.token_urlsafe
    and supervise.py) but it is one new writer away from live.
  - MEDIUM page.py:357,505 - #settings-msg and #progress are script-updated
    status regions with no aria-live, so nothing they say is announced.
  - LOW page.py:148 - a win with no expiry sorts to the FRONT as soonest.
  - LOW page.py:159 - any negative expires_in_days renders as "today", and
    the branch discards the actual date s4.5 requires each win to name.
  - LOW page.py:49 - the one interpolation not passing through _e().
  - LOW page.py:368 - 12.75px ball glyphs, the page's most-scanned content.
  - LOW page.py:26 - en-US money grouping for a ZA audience (R1 234,50).
  Resolved 2026-09-02, local-CI.sh green on both lanes.

  _js() escapes `<`, `>` and `&` for the HTML script context json.dumps() does
  not cover. Still unreachable - the token is secrets.token_urlsafe and `built`
  is an ISO timestamp - which is why it was LOW, and it is now one writer safer.

  #settings-msg and #progress carry role=status and aria-live=polite, so what
  they say is announced rather than written silently into the page.

  A win with no expiry sorts LAST: "" compares below every real date, so an
  absent value was rendering as the most urgent line on the page. A negative
  expires_in_days is no longer flattened to "today" - it names its date, which
  s4.5 requires of every win, and says the claim date has passed.

  _draws_cell() escapes its value, the one interpolation that did not.

  Dismissed - en-US money grouping. The bank's own SMSes write R1,234.50 (comma
  thousands, dot decimal): tickets.py's PAYOUT and parse() patterns both read
  that form, so the page matches the messages it reports on. Switching to
  R1 234,50 would make the page disagree with its own source.

  Corrected - the ball glyphs were cited at 12.75px, which assumed rem tracks
  body's 15px. `rem` is root-relative and only body is set, so they were 13.6px.
  Raised to 1rem either way; the concern was right and the figure was not.
  **Layman:** Smaller display and accessibility fixes on the local page.
  Kind: review-fix.
  Source: review-code-2026-09-01 lane page-renderer.

- ✅ [LOTTO-0045] **Deferred review findings on the HTTP surface.**
  From the 2026-09-01 review-code sweep. The lane's CRITICAL (request
  smuggling past the Host allowlist) and both HIGHs (the inert timeout, the
  501 path) were fixed; these remain.

  - MEDIUM serve.py:523 - secrets.compare_digest raises TypeError instead of
    returning False when the client sends a non-ASCII token header
    (http.client decodes headers as iso-8859-1, and Fetch permits bytes
    0x80-0xFF). The client gets NO response and a traceback reaches the very
    stderr surface log_message was silenced to keep clean. Fails closed, so
    nothing is written - which is why it is not higher.
  - LOW serve.py:608 - do_GET has no exception guard where do_POST does, so a
    renderer failure yields a reset connection rather than the degraded page.
  - LOW serve.py:90,107 - settings.json and the .desktop file are written
    non-atomically. A truncated .desktop reads as "autostart on" and
    autostarts nothing, because presence IS the state.

  Open question for the contract, not a code fix: s4.1 says "No response
  carries any header outside its row", and INV-14's case asserts the header
  name set is exactly that row's. That is why the smuggling fix closes the
  socket WITHOUT sending `Connection: close` - adding it reddened INV-14. A
  well-behaved client therefore sees a reset rather than a clean close.
  Whether s4.1 is meant to reach framing headers needs deciding.
  Resolved 2026-09-02, local-CI.sh green on both lanes.

  _token_ok() rejects a non-ASCII token header instead of raising out of
  compare_digest(), which refuses any code point above U+007F. http.client
  decodes headers as iso-8859-1 and Fetch permits 0x80-0xFF, so the client got
  no response at all and a traceback reached the stderr log_message() is
  silenced to keep clean.

  do_GET() guards its render and answers 500, which still carries
  SECURITY_HEADERS (INV-12). It had no guard where do_POST does, so a renderer
  failure gave the client a reset connection. Only the exception's TYPE is
  printed, because request-derived text must not reach the journal.

  settings.json and the autostart .desktop entry are written through
  supervise.write_atomic(): temp file then rename. A truncated .desktop reads as
  "autostart on" and autostarts nothing, because presence IS the state.

  The contract question is SETTLED by the user, 2026-09-02: leave it as it is.
  s4.1's "no response carries any header outside its row" stands as written, and
  the smuggling fix keeps closing the socket without announcing it. Relaxing
  INV-14 to admit Connection: close would loosen the assertion that catches a
  reflected header, for politeness. A well-behaved client sees a reset in that
  one rejection case, which is harmless.
  **Layman:** Smaller robustness fixes on the local web server.
  Kind: review-fix.
  Source: review-code-2026-09-01 lane http-security.

- ✅ [LOTTO-0046] **Deferred review findings in the supervisor.**
  From the 2026-09-01 review-code sweep. The lane's HIGH (the state file
  truncated in place) was fixed, and the 0700/0600 permissions went with it.

  - MEDIUM supervise.py:436 - the token is minted BEFORE the Popen, so a
    spawn failure leaves token set and child None. post()'s guard then passes
    and issues a real request instead of the prescribed RuntimeError, and
    refresh()'s dead-child branch is False so it polls the full 300-second
    deadline holding the tray's one-job flag, about a build never started.
  - MEDIUM supervise.py:470 - is_ready() cannot succeed for a Supervisor that
    owns no child, a shape s4.1 and s4.6 case 3 sanction and refresh() guards
    for by hand. The two methods in one class disagree.
  - LOW supervise.py:265,287 - the prune is a lexical compare on an
    unvalidated field, and it compares against the FILTERED re-read, so an
    unreadable record is neither kept nor removed and the file never shrinks.
  - LOW supervise.py:636 died_early races stop; supervise.py:513 post()
    authenticates to whatever holds the port; supervise.py:179 %a/%b go
    through LC_TIME and Qt calls setlocale.
  Resolved 2026-09-02, local-CI.sh green on both lanes.

  start() mints the token into a local and assigns self.token and self.child
  together, only once Popen has returned; a failed spawn clears both and
  re-raises. Minting into self.token first left a token beside no child, so
  post()'s `if not self.token` guard passed and sent the token to whatever holds
  the port, and refresh() polled its full 300-second deadline - holding the
  tray's one-job flag - over a build never started.

  is_ready() uses refresh()'s guard: only a child of OURS that has died ends it
  early. A Supervisor that spawned nothing is s4.1 and s4.6 case 3, and a bare
  is_running() test returned False for a server answering perfectly. post()
  carries the same guard, so a dead child is caught before the token is sent.

  _read_warned() drops a record whose `final` is not a date. It is compared
  lexically against an ISO cutoff, so junk was never older than it, never pruned
  - and its ref stayed in the warned set for good, silencing the one notice this
  project exists to give. expiry_notices() reads the file once instead of twice,
  so the write test compares against what it actually read.

  expiry_notice() takes its day and month names from explicit tables. %a and %b
  go through LC_TIME and Qt calls setlocale(), so those two words would have
  arrived in the desktop's language inside an English sentence.

  died_early() no longer reports a stopped watcher as one that died at startup:
  stop() raises a flag before it terminates.

  Residual, stated rather than closed: a malformed record the reader drops is
  still left on disk. It is invisible to every reader, and spotting it here
  would need a second reader of that file, which s4.5 forbids.
  **Layman:** Smaller robustness fixes in the code that runs the server and watcher.
  Kind: review-fix.
  Source: review-code-2026-09-01 lane supervisor-lifecycle.

- ✅ [LOTTO-0047] **Deferred review findings in the SMS watcher.**
  From the 2026-09-01 review-code sweep. The lane's CRITICAL (SystemExit
  escaping both guards) and HIGH (--once hanging forever) were fixed.

  - MEDIUM watch_sms.py:270 - nothing validates date_ms, so ONE record with a
    future date makes high_water() return a value no thread can exceed and
    the catch-up bound is disabled permanently. The printed line then reads
    "catch-up: N threads, 0 asked, 0 written", which s4.5 calls the NORMAL
    case - health and total failure are the same output.
  - MEDIUM watch_sms.py:167 - write_threads() uses a fixed .tmp path outside
    append_new()'s flock, so INV-38's critical section covers the dump and
    not the thread state. Two watchers truncate each other's partial JSON and
    read_threads() swallows the ValueError; s4.5 says that loss does not heal.
  - MEDIUM watch_sms.py:545 - tick() guards only dbus.DBusException in a
    callback the code documents as fatal-if-it-raises. An OSError makes GLib
    drop the source: no reconnect, no catch-up, while the process looks alive.
  - MEDIUM watch_sms.py:140 - the stated rationale is false. tickets.rows()
    matches `body=(.*)` with re.S, so a torn append is ACCEPTED as a complete
    record with a mutilated body, not dropped.
  - LOW - sms_threads.json.tmp matches no .gitignore rule, and CLAUDE.md
    tells you to `git add -A` before the privacy check, which compares
    CONTENT and would not catch ~543 staged phone-derived thread ids.
  Resolved 2026-09-02, local-CI.sh green on both lanes. All findings fixed.

  high_water() is bounded by now. `date=(\d+)` is unbounded, so ONE record from
  a skewed clock returned a value no real message could exceed and pull_targets()
  asked for nothing thereafter - printing "catch-up: N threads, 0 asked, 0
  written", which s4.5 calls the NORMAL case. Records outside [0, now] are now
  counted and named on stderr.

  write_threads() puts the pid in its temp path, as every other atomic write
  here does. A fixed one is shared by two watchers - INV-38 calls that reachable
  rather than theoretical - and they truncated each other's partial JSON, which
  read_threads() swallows into an empty set; s4.5 says that loss does not heal.
  .gitignore now covers the temp sibling too, which matched no rule while
  CLAUDE.md tells you to `git add -A` before a privacy check that compares
  against the dump's CONTENT and would not recognise thread ids as personal
  data.

  tick()'s discovery arm catches more than dbus.DBusException. Its own comment
  argues that an escaping exception removes the GLib source permanently, and
  that argument is not about D-Bus: snapshot(), pull_history() and the append
  all touch the disk, so an OSError killed the watcher while the process went on
  looking alive.

  The append comment is corrected. It claimed a torn record is dropped by the
  reader; rows() matches `body=(.*)` under re.S, so a truncated tail parses as a
  COMPLETE record with a mutilated body and is scored like any other.
  **Layman:** Smaller robustness fixes in the cable-free message collector.
  Kind: review-fix.
  Source: review-code-2026-09-01 lane sms-watcher.

- ✅ [LOTTO-0048] **Deferred review findings in the tray, calendar and inspector.**
  From the 2026-09-01 review-code sweep. Both HIGHs (the sys.exit in a
  library function, the orphan window at startup) were fixed, as were the
  notification icons.

  - MEDIUM find_lotto_sms.py:73 - an SMS body and sender are attacker-
    controlled and printed raw, so a UCS-2 message carrying U+001B reaches
    the terminal emulator (CWE-150). watch_sms.py:21 says "Nothing here
    prints a message body"; this is the one path that does. No tool in the
    check-code set looks for this class.
  - MEDIUM tray.py:109 - the done receiver is a bare lambda with no context
    QObject, emitted from a QThreadPool worker, and every handler touches GUI
    state. Qt's own rule is that such a functor runs in the EMITTING thread.
    Settle it first with the one-line assertion the lane proposed.
  - MEDIUM expiry.py:80 - an empty DRAW_DAYS[game] makes the loop never
    terminate, on the GUI thread. The function raises loudly on its two other
    preconditions and hangs on this one.
  - MEDIUM find_lotto_sms.py:59 - ids[0] is the first REMEMBERED device with
    no paired/reachable filter, while watch_sms.py claims "the first paired
    device". A stale entry binds the production watcher to the wrong phone.
  - MEDIUM find_lotto_sms.py:80,96 - fixed sleeps where the project's own
    measured answer (and watch_sms.py) is a stop-growing poll; on a slow link
    it prints a confident negative from an incomplete read.
  - LOW - no timezone pinned anywhere against a South African draw calendar;
    tray icons hardcode colours (~2.8:1 on a dark panel) though the two
    glyphs do differ in SHAPE, so colour-blindness is already handled.
  Resolved 2026-09-02, local-CI.sh green on both lanes.

  expiry.draw_dates() raises on an empty DRAW_DAYS entry. The loop advances a
  day at a time until it has ndraws of them, so an empty entry never terminated
  - on the GUI thread, in the tray's timer slot. Its two other preconditions
  already raised.

  find_lotto_sms.py: bodies and senders go through tickets.terminal_safe(), the
  helper LOTTO-0042 added, so this - the one path in the project that prints a
  message body on purpose - cannot be driven by an escape sequence in one. The
  device comes from the daemon's own paired-and-reachable query rather than
  ids[0] off the devices node, which lists every REMEMBERED device: verified
  against the live daemon, same device id both ways. Both fixed sleeps are
  replaced by the stop-growing poll watch_sms.py already uses.

  The running tray icon's fill went from #2d7a2d to #3a9440: about 3.9:1 against
  a black panel before, about 5.5:1 after, with the white glyph still above 3:1
  against the fill. The stopped icon needed no change - #8a8a8a was already near
  6:1 - and the two glyphs already differ in SHAPE, which is the half that
  matters for colour blindness.

  DISMISSED, and measured rather than argued: the tray's done-signal handler.
  The finding said a bare lambda with no context QObject runs in the emitting
  thread, so every handler would touch GUI state from a QThreadPool worker.
  Measured 2026-09-02 with a real QCoreApplication, QRunnable and thread pool:
  it runs on the MAIN thread, and passing Qt.QueuedConnection explicitly changes
  nothing. _JobSignals is constructed on the GUI thread, so it has GUI-thread
  affinity and AutoConnection queues the emit. The code is unchanged and the
  measurement is recorded at the call site, including the condition it rests on.

  Deferred: the timezone question, as LOTTO-0066. It is a design decision.
  **Layman:** Smaller fixes in the tray icon and the message-finding tool.
  Kind: review-fix.
  Source: review-code-2026-09-01 lane tray-calendar-tools.

- ✅ [LOTTO-0049] **Deferred review findings in the pre-push gate.**
  From the 2026-09-01 review-code sweep. Both HIGHs were fixed: a
  documentation-only push now runs verify_privacy.py before skipping the
  rest, ci.yml's paths-ignore is gone, and .githooks/pre-push now reads git's
  stdin protocol and passes the real ref ranges as $GATE_RANGES.

  - MEDIUM - nothing asserts core.hooksPath is wired, though CLAUDE.md calls
    it once per clone because git does not track hooks. A clone that skips
    that one command has an entirely inert push gate with no signal at all.
    local-CI.sh's existing fail() helper is the right shape, one line.
  - MEDIUM ci.yml:46 - the runner proves 3.13 only while the project claims
    3.8+, and ruff.toml sets no target-version. Measured 2026-09-01: no
    match/case, no PEP 585 generics and no PEP 604 unions in production code,
    so the claim is currently TRUE and simply unenforced.
  - MEDIUM ci.yml - no timeout-minutes on the job; verify_page.py spawns
    subprocesses and does localhost HTTP, so a hang takes the 360-minute
    default.
  - LOW local-CI.sh:119 - PRIVACY_OUT depends on textual adjacency to the run
    above it; insert any check between them and the full-strength assertion
    silently grades the wrong command.
  - LOW ci.yml:58 unpinned pip install (check-dependencies' question);
    local-CI.sh empty-array under set -u on bash 3.2; tail -20 publishes
    verifier output, which is how a dump-dependent verifier moved into the CI
    lane would print personal data into a public Actions log.
  Resolved 2026-09-02, local-CI.sh green on both lanes.

  The local lane asserts core.hooksPath. git does not track hooks, so that is
  local config set once per clone, and nothing checked it - a clone that skipped
  the one command had an entirely inert push gate with no signal at all. It uses
  the existing fail() helper, and reads PASS on this machine.

  ci.yml carries timeout-minutes: 20, against the 360-minute default; the shape
  that hangs is verify_page.py, which spawns subprocesses and talks HTTP to
  localhost. ruff is pinned to 0.16.4 on the runner and PySide6 is not: ruff
  decides a verdict and ruff.toml's header records what an unpinned one cost (0
  errors here, 71 there, same tree), while PySide6 only has to import.

  verify_privacy.py's failure output is WITHHELD on the CI lane. It reports what
  it matched, and what it matches is real SMS content, so printing it into a
  public Actions log publishes the leak it has just caught.

  PRIVACY_OUT's capture no longer depends on textual adjacency alone. run()
  records the label it ran, and a mismatch fails the gate by name - the
  adjacency is still what makes it right, and this is what says so when it stops
  being true.

  The version floor: ruff.toml sets target-version = "py38", which makes newer
  syntax an error on both machines - verified against ruff 0.16.4, which reports
  "Cannot use `match` statement on Python 3.8" for a file it passes under py313.
  And the claim itself was MEASURED rather than reasoned about: every module
  compiles under CPython 3.8.20 and 3.9.25, 22 files, no failures. Library use
  at that floor is still unproven and is LOTTO-0065.

  DISMISSED: the empty-array expansion under set -u on bash 3.2. `${#FAILED[@]}`
  is the length operator and is legal on an empty array; the only `${FAILED[*]}`
  expansion sits after an early return that fires when the array is empty. Not
  reproducible as stated, and this project is Linux-only.
  **Layman:** Smaller fixes to the checks that run before a push.
  Kind: review-fix.
  Source: review-code-2026-09-01 lane shell-gate.

- ✅ [LOTTO-0050] **Close the three critical and fifteen high findings from the cold review sweep.**
  A ten-lane `review-code` sweep over 4,322 lines of production code, one
  subsystem per lane, each briefed against its own contracts. It produced
  about 130 findings; the CRITICAL and HIGH ones are closed here and the
  MEDIUM/LOW tail is filed as LOTTO-0040 to LOTTO-0049, one item per
  subsystem. All ten lanes re-read CLAUDE.md from disk and all ten found the
  injected copy identical, so the stale-context risk did not materialise.

  Three CRITICAL. `serve.py` answered every early exit - 421, 404, 405, 403,
  413 - without reading the request body, under HTTP/1.1 keep-alive: the
  unread bytes were then parsed as the NEXT request on the same socket, so a
  rebound origin could POST a body spelling out a request with an allowlisted
  Host and have the page, token and all, served as the next response. That
  defeats the Host allowlist, which is the whole of LOTTO-0014. The socket
  now closes whenever a response did not consume the body; reproduced end to
  end before and after. `page.py` branched only on `building`, so all three
  empty-page states rendered R0.00, an empty wins list and an empty entries
  table - the cardinal failure, on the path LOTTO-0002 s6 records as the
  common one. And a `sys.exit` inside `find_lotto_sms.conversations_iface()`
  raised SystemExit past both of the watcher's `except Exception` guards, on
  the ordinary login path those guards were written for.

  Fifteen HIGH, across every subsystem: an uncaught ValueError family in
  `tickets.py` where one malformed record took out all 558 tickets; retry
  arms in `results.py` that missed the very failure their docstring names;
  three non-atomic writes in `backfill.py`; `parse_page()` validating no ball
  count or role, where one CSS class demotes the PowerBall; an inert
  `server.timeout`; methods outside GET/POST escaping the whole check ladder;
  a poll that never read its status and re-armed forever; a reload test that
  could never fire on a first failed build; a `data-pool` attribute with no
  consumer; `expiry_warned.json` truncated in place; `--once` hanging forever
  behind an unreachable guard; the tray connecting `aboutToQuit` after
  spawning its children; a documentation-only push running no privacy check
  anywhere; and a pre-push hook that discarded git's own ref protocol.

  Two MEDIUMs were calibrated UP to HIGH against this project's actual user,
  who is partially sighted: both settings switches had an empty accessible
  name, and every tray notification carried the success icon including the
  failures.

  The sweep found one defect in this batch's own fixes: the new empty-state
  page called `_settings_section()` on a view that carries no settings key
  when there is no model, so both switches would have rendered unchecked
  whatever was stored - a page misreporting state, on the page whose whole
  job is not doing that. Fixed in the same pass.

  One fix was reverted on purpose. Announcing the connection close with a
  `Connection: close` header is better HTTP, and it reddened INV-14's case,
  which asserts the header-name set is exactly its row's. The contract was
  not changed deliberately, so the test was doing its job; closing the socket
  is what stops the desync and the header is not needed for it.

  Three DOCUMENT fixes landed in the same pass, all mechanical corrections of
  statements the code had already overtaken, all on CLAUDE.md rule 14's No
  branch and recorded in the commit body as that rule requires. `CLAUDE.md`
  line 63 said five verifiers need the private data where `local-CI.sh` names
  six. `LOTTO-0009` s6 said neither renamed game string was in `GAME_MAP` and
  that no such message was in the dump, both untrue since LOTTO-0031 shipped
  on 2026-08-08. And `LOTTO-0003` INV-37 still named *Refresh results now*,
  the menu item the same document's s4.7 records `tray.sync()` as DISABLING -
  the direction that gets fixed backwards, since reconciling code to invariant
  would have reintroduced LOTTO-0007 (k). `ci.yml`'s own header count went
  with them, in the code half.

  Two document defects were deliberately NOT fixed and are filed instead:
  LOTTO-0053 (LOTTO-0001 s6 needs parse_page's second failure mode, which is
  authoring rather than correction) and LOTTO-0054 (two contract conflicts
  that need a decision). Two records that this pass made false - CHANGELOG
  line 187 and the ROADMAP bullet at line 1260, both saying `paths-ignore`
  mirrors the local docs-only skip - were left as written, because they are
  dated records of what was true when made; the new CHANGELOG entry says so
  instead.
  **Layman:** A ten-lane independent review found three serious faults and fifteen more; all are fixed.
  Kind: review-fix.
  Source: review-code-2026-09-01.

- ✅ [LOTTO-0058] **Nothing tests the 365-day claim boundary, and nothing tracked that.**
  `docs/specs/LOTTO-0001-lottery-ticket-tracker.md` §11 carries the row
  `§4.4 expiry / CLAIM_DAYS | **nothing** - no test covers the 365-day
  boundary, and nothing tracks the gap`. The second clause was true when
  written and is what this item fixes: the gap now has an owner.

  Two things to settle before writing anything, in this order.

  FIRST, whether LOTTO-0011 already absorbs it. That item retires the "still
  claimable" framing on the grounds that the bank pays most small wins back
  automatically, and LOTTO-0029 records it as owning `CLAIM_DAYS` semantics.
  If the deadline stops being surfaced at all, the boundary may not need a
  test so much as a decision - and that decision is LOTTO-0011's, not this
  item's. Do not write the test before that is settled, or it locks a
  contract that is being retired.

  SECOND, if the boundary survives, the test is the ordinary one: a win whose
  draw date is exactly `CLAIM_DAYS` old, and one a day either side. Same
  shape as INV-61's `today` boundary in `tools/verify_expiry.py`, and for the
  same reason - a one-sided assertion goes green against a defect arriving
  from the other direction.

  Whichever way it goes, §11's row is updated in the same change so it stops
  saying nothing tracks the gap.
  Unblocked 2026-09-25: LOTTO-0011 keeps the deadline for unpaid wins,
  so the boundary test is owed. Write it with or after LOTTO-0011.
  Shipped 2026-10-15. The deadline moved into the pure
  check.claim_deadline(drawn, today), which check() calls; the case
  tools/verify_payouts.py::claim_deadline_boundary asserts the day before,
  the deadline late in the day (unexpired) and the day after (expired), red
  under deadline_day_expired and deadline_never_expires. LOTTO-0001 s11's
  row now names it.
  **Layman:** The app works out when a prize can no longer be claimed, and no test checks that date is right.
  Kind: test.
  Source: session-audit-2026-09-02 backlog tally.
  Lanes: check.py, tools.

- ✅ [LOTTO-0059] **The 2026-09-01 review-code sweep left no record file, so its own claims are unverifiable.**
  `docs/reviews/` holds a record for the cold-eyes loop and for the CLAUDE.md
  review, and every spec carries its own loop log. The `review-code` sweep of
  2026-09-01 - the single largest source of open findings here, spread across
  LOTTO-0040 to LOTTO-0049 - has none. Its findings exist only as ROADMAP
  bullets.

  Why that matters rather than being untidy: each of those ten bodies opens
  by stating that its lane's CRITICAL and HIGH findings were already closed
  by LOTTO-0050. With no record file, that claim is checkable only against
  LOTTO-0050's own body and against git - both of which are the same session
  speaking. There is no independent statement of what each lane found, how
  many were verified, and how many were dismissed. A dismissed finding in
  particular leaves no trace at all.

  The deliverable is a record of what that sweep found, per lane, written
  from whatever evidence survives - the ten bullets, LOTTO-0050's body, the
  commit, and `.ants_review_falsepos.jsonl`. Where the evidence does not
  support a number, say so rather than reconstructing one: a back-filled
  record that reads as contemporaneous is worse than the gap it fills.

  Then decide whether a record file is owed by every sweep from now on, and
  write that down wherever the answer belongs - the gap recurs otherwise, and
  this item only closes the one instance.
  Decided by the user 2026-09-28: every future review-code sweep leaves
  a record file in docs/reviews/. Also decided: yamllint, typos, pyright
  and mypy join ./local-CI.sh so they stay at zero.
  Shipped 2026-10-15. docs/reviews/review-code-2026-09-01.md is the
  sweep's record, written from surviving evidence and labelled as such: per
  lane CRITICAL/HIGH counts and closing commits are supported; raw and
  dismissed counts per lane are not, and the file says so. CLAUDE.md now
  says every review-code sweep leaves a record file in docs/reviews/. The
  four linters joined ./local-CI.sh's local lane (aac4ccb).
  **Layman:** The biggest code review this project has run left no report - only to-do items - so nobody can check what it actually found.
  Kind: doc.
  Source: session-audit-2026-09-02 backlog tally.
  Lanes: docs.

- ✅ [LOTTO-0061] **The adb bulk import writes to the dump with no record-boundary guard.**
  Split out of LOTTO-0040 because it needs a decision, not an edit.

  The dump's record boundary is `^Row: N address=` and the format has no
  escaping, so a body carrying that shape on a line of its own forges a second
  record - a fabricated payout, say. `watch_sms.py::format_row` neutralises the
  shape as it writes; the adb command in README.md pipes the phone's output
  straight to the file with nothing in between.

  `tickets.py::rows()` cannot close this. After the fact a forged boundary is
  byte-identical to a real one, so the guard has to sit on the writing side, and
  the adb path has no project code in it to put one in. LOTTO-0040 documented
  the asymmetry at both command sites and in rows(); this item is the fix.

  The decision: build a small import filter the README pipes through (it would
  be `format_row` re-used, so one guard rather than two), or accept the exposure
  on the grounds that the bulk import is a one-off already performed. Measured
  2026-09-02: no body in the dump carries the shape.
  Resolved 2026-09-02 - the user chose to build the filter rather than accept the
  exposure (2026-09-02).

  tools/import_adb.py sits in the README's import pipe. It decides a real record
  boundary by INDEX: adb numbers its result set from 0 and each header is one
  more than the last - measured across 954 records in the live dump, zero
  non-sequential steps - so a header carrying any other number is body text and
  gets the same leading space watch_sms.py::format_row gives it. One guard, two
  writers, identical bytes.

  Proved: the live dump passes through byte-identical and exits 0; a crafted
  stream carrying a forged header goes from 3 records to 2 and exits 2.

  Bounded honestly in its own docstring: it stops a forged RECORD, not forged
  payout TEXT. A neutralised line stays in the body it was found in, and
  parse_payout() searches a whole body - so the sentence still parses as a
  payout of the record it sits in. That is not this tool's hole and is filed
  separately.
  **Layman:** Importing messages over the USB cable trusts the phone's output completely, unlike the wireless path.
  Kind: security.
  Source: review-code-2026-09-01 lane sms-parsing, deferred out of LOTTO-0040.

- ✅ [LOTTO-0062] **A payout SMS is admitted on its wording alone, never on who sent it.**
  Found next door while proving LOTTO-0061's filter, and out of its scope.

  `watch_sms.py::wanted()` admits a message on keywords in its BODY. The sender
  is captured into the dump and read by nobody: `rows()` returns it, `load()`
  and `load_payouts()` both discard it. So any message whose body carries the
  bank's payout wording parses as a Payout, whoever sent it.

  Measured 2026-09-02: a crafted body reconciles as a real payment even after
  LOTTO-0061's boundary guard has neutralised the forged record around it,
  because `parse_payout()` searches a whole body and the neutralised line stays
  in the body it was found in.

  The blast radius is bounded by an existing decision and that is why this is
  not critical: `reconcile()` never resolves a disagreement in the SMS's favour,
  so a fake payment surfaces as a `no_ticket` or `high` row rather than as money
  the app believes. It still inflates "the bank paid" and adds noise to the one
  figure sign 5 is judged by.

  The decision this needs: pin the sender. The dump holds the real address on
  every record, so the allowlist can be read off the existing data rather than
  guessed - but a bank changing its sending number would then silently stop
  every import, which is the failure mode this project cares most about. Weigh
  that before building it.
  Measured 2026-09-06, against the live dump, because the user asked how a
  sender can be pinned when a third-party provider sends the messages. The
  answer is in the data and it is not what either of us assumed.

  Of the records that parse as a purchase or a payout, the older era used a
  DIFFERENT NUMBER ALMOST EVERY MESSAGE - hundreds of distinct numeric senders
  for a few hundred records, all sharing one short South African mobile prefix.
  An exact-number allowlist could never have worked there. That era ends in
  February 2025.

  From September 2024 the bank switched to an alphanumeric sender ID, and
  every record since is one of three spellings of a single name differing only
  by a trailing space or newline. They all collapse to ONE token under
  uppercase-and-strip-non-alphanumerics. So the current era needs a
  one-entry allowlist, not a list of numbers.

  The design that follows: NORMALISE, then match. Uppercase and strip
  non-alphanumeric characters, accept the one known name, and for the legacy
  era accept the numeric prefix rather than the number. Both rules are read off
  the dump rather than guessed.

  The thing that must NOT be built: a filter that drops an unrecognised sender
  silently. The failure this project cares most about is imports stopping with
  no signal. An unknown sender on a body that parses is ADMITTED and FLAGGED -
  the user is told a payout arrived from a sender not seen before, and the name
  is added once.

  Stated plainly so nobody oversells this later: an SMS sender ID is not an
  authentication boundary. Anyone able to deliver a message to the phone can
  usually set the sender ID to any name. Pinning raises the bar and makes a
  forgery visible; it does not make one impossible. The real containment is
  still the existing rule that reconcile() never resolves a disagreement in the
  message's favour.
  Decided by the user 2026-10-08: a lottery text from a sender not seen
  before is KEPT and FLAGGED, never dropped, so a bank renaming its sender
  cannot silently stop imports. The check covers BOTH kinds, purchases and
  payouts, because a forged purchase adds a ticket never bought. Sender
  pinning makes a forgery visible, not impossible.
  Plan 2026-10-08: a new spec docs/specs/LOTTO-0062-<topic>.md through
  write-spec, gated before building. Contract: normalise the sender (uppercase,
  strip non-alphanumerics); accept the one current sender name and the legacy
  numeric prefix, both read off the dump; an unknown sender on a parsed
  purchase or payout is kept and FLAGGED on the page and in check.py's output,
  never in a desktop notification. rows() already returns the sender; load()
  and load_payouts() must carry it. Run verify_privacy before committing any
  sender value. Next free invariant is INV-72.
  Shipped 2026-10-15 per docs/specs/LOTTO-0062-sender-pinning.md (gated,
  converged loop 2). tools/verify_senders.py: 4 cases, 5 breaks, each
  observed red alone; CI lane. Live dump: 0 records from an unknown
  sender. The forged-payout half (an unknown sender's payout never marks a
  win paid) is LOTTO-0001 INV-77 and lands with LOTTO-0011, whose
  payment_status() it guards.
  **Layman:** Anyone who can text the phone could add a fake winnings message to the ledger.
  Kind: security.
  Source: in-session-2026-09-02, found while building LOTTO-0061's import filter.

- ✅ [LOTTO-0063] **CLAUDE.md states the cardinal rule as a sufficient condition; LOTTO-0002 adds prohibitions it does not carry.**
  LOTTO-0054's second half, filed on its own because it needs a gate this
  session did not run.

  CLAUDE.md says "An empty page is correct only when it carries a notice naming
  why", which reads as SUFFICIENT. LOTTO-0002 s6 adds prohibitions it does not
  carry: no ticket table, no zero total, no empty wins list. That gap is what
  let LOTTO-0050's CRITICAL ship - a page that had the notice and rendered R0.00
  under it satisfied CLAUDE.md's phrasing exactly.

  The recommended fix is to DELETE the restatement rather than reconcile it:
  have CLAUDE.md point at LOTTO-0002 s6 as the owner and name the three
  prohibitions in one clause. Two copies of one rule is two rules that will
  disagree again.

  Why it is filed rather than done: CLAUDE.md is a contract document, and this
  edit changes what a conformer builds - a session reading only CLAUDE.md would
  now refuse a page it previously shipped. CLAUDE.md rule 14 owes it a
  `review-contract` gate before anyone builds under it, and that is a cold read
  of the whole file rather than of this diff.
  Progress 2026-09-06. This item's `review-contract` run on CLAUDE.md now
  owes a SECOND change as well, and both want one cold read rather than two.

  LOTTO-0065 moved the project's Python floor from 3.8+ to 3.9+ in CLAUDE.md.
  That meets rule 14's trigger on its own terms - a conformer may now write 3.9
  library calls the old floor forbade - so it owes a gate and did not get one.

  So the run this item asks for should cover the whole file, not just the
  cardinal-rule restatement: that restatement against LOTTO-0002 section 6's
  three prohibitions, and the new Python floor. Neither is urgent; both are
  recorded here so the obligation cannot be lost between two items.
  Progress 2026-09-06, second note. The `review-contract` run this item owns
  now covers a THIRD change to CLAUDE.md, made the same day: § Commands gained
  the fact that `./local-CI.sh` decides its documentation-only skip from
  `upstream..HEAD`, so it is a push gate rather than a pre-commit check and
  reports a clean skip over uncommitted code. A conformer now reaches for
  `--force` when gating work not yet committed, which is rule 14's trigger.

  So one cold read of CLAUDE.md is owed for three things, not one: the
  cardinal-rule restatement against LOTTO-0002 section 6, the Python floor
  moving to 3.9+, and this. Listing them here rather than filing a third item,
  because they want the same single run.
  Resolved 2026-09-06. The owed `review-contract` gate ran: genre standard,
  three loops, three cold lanes each, converging at the cap. Eighteen verified
  findings, all fixed. Loop rows are in docs/reviews/, not in CLAUDE.md, which
  every session loads in full.

  This item's OWN premise did not reproduce. Nine cold lanes, each holding
  LOTTO-0002 section 6 including its first-build branch, read the two documents
  against each other and none raised a conflict: "correct only when" states
  necessity, not sufficiency. The requested edit was applied regardless, as this
  item's request rather than as a gate finding — the prohibition on a ticket
  table, a zero total or an empty wins list is now named in one clause, with
  LOTTO-0002 section 6 pointed at as its owner.

  What the gate did find, in the three changes it was owed for: the push-gate
  paragraph filed under this item was wrong twice over. A documentation-only
  push does NOT skip the gate — local-CI.sh runs verify_privacy.py at full
  strength on that branch and fails if it fails — and the classifier reads
  GATE_RANGES under the hook, not upstream..HEAD.

  The sharpest finding of the run was outside this item and outside the subject:
  LOTTO-0014 section 4.3 licensed a POST /refresh against a LOTTO_NO_BUILD child,
  claiming the flag suppresses every build. It does not, and restoring the case
  that spec described would run a real build against the live SMS dump and the
  operator's API. Corrected there.

  Two code-side copies surfaced and deliberately not fixed, a docs gate never
  editing code: expiry.py, serve.py and verify_page.py's own comment restate
  wording this run corrected.
  Confirmed by the user 2026-09-25: keep the applied CLAUDE.md edit; the
  premise was a misreading and needs no further action.
  **Layman:** Two of our own documents describe the same safety rule differently, and the shorter one is the one that gets read.
  Kind: doc-fix.
  Source: review-code-2026-09-01, split out of LOTTO-0054 on 2026-09-02.

- ✅ [LOTTO-0064] **LOTTO-0036's empty-period row was changed by decision and owes its gate.**
  LOTTO-0036 s6's failure-mode row said the periods section renders "its caption
  and no table"; page.py rendered NEITHER. The user settled it on 2026-09-02: it
  renders the heading plus a sentence saying no period has a scored draw yet and
  that this is not a total of zero. Both the spec row and page.py now say that,
  and local-CI.sh is green over the change.

  What is outstanding is the gate, not the work. LOTTO-0036 is a spec, the edit
  changes what a conformer renders, and CLAUDE.md rule 14's trigger is therefore
  met. The gate was NOT run - recorded here rather than left implicit, because a
  considered skip and never having thought about it look identical otherwise.

  Run `review-contract docs/specs/LOTTO-0036-period-totals.md`. It caps at 2
  loops for a spec, and the implementation already exists, so the cold read is
  checking a contract against code rather than guarding code not yet written.
  Resolved 2026-09-06. The gate ran: `review-contract` on
  `docs/specs/LOTTO-0036-period-totals.md`, genre pinned spec, two loops of
  three cold lanes, twelve verified findings all fixed, and a CALM cap. Rows 3
  and 4 of that document's loop log carry the detail.

  One thing this item did not anticipate. LOTTO-0036's previous run ended at a
  VIOLENT cap, which under `review-contract` ends the review of the text it was
  measured against and forbids re-running the gate on the document AS IT THEN
  STOOD. That bar lapses with the text, and the 2026-09-02 edit to section 6's
  first row is an authoring edit that changes what a conformer renders - so the
  gate was legitimately re-armed and this run was owed rather than wasteful.
  Worth recording because the two rules read as opposites until you notice which
  text each is about.

  The run's best finding came back from two lanes and the code had already
  written it down: INV-60's WIN side could not be falsified. The assertion was in
  the case, but no break reached it, so it had never been observed failing -
  which the verifier's own comment said out loud. A sixth break now injects that
  defect and was observed failing only its own case.

  Two of the twelve findings fell inside the span that armed the gate. The other
  ten were pre-existing, so this was mostly an audit of text nobody had re-read.
  That is recorded rather than treated as a problem: the audit found a real hole
  in the test suite.
  **Layman:** A spec was corrected to match what the page now does, and the usual review of that spec has not been run.
  Kind: doc-fix.
  Source: in-session-2026-09-02, user decision on LOTTO-0054.

- ✅ [LOTTO-0065] **The Python 3.8 floor is proven for syntax and not for library use.**
  Split out of LOTTO-0049, which asked why the runner proves 3.13 while the
  project claims 3.8+.

  What is now settled. Every module compiles under CPython 3.8.20 and 3.9.25 -
  measured 2026-09-02 with `uv run --python`, 22 files, no failures - so the
  claim is true today. `ruff.toml` sets `target-version = "py38"`, which makes
  newer syntax a lint error on both machines: verified against ruff 0.16.4,
  which reports "Cannot use `match` statement on Python 3.8" for a file it
  passes silently under py313.

  What is NOT settled is library use. `str.removeprefix` is 3.9, `dict |` merge
  is 3.9, `zoneinfo` is 3.9; none is a syntax error and none of the rules this
  project selects would catch one. A compile is not an import and neither is a
  run.

  No CI matrix closes it: 3.8 is past end of life and setup-python no longer
  offers it on ubuntu-latest. Two routes are open. Run the CI lane's verifiers
  under a `uv`-fetched 3.8 locally, which is what proved the syntax half and
  would prove this half too but adds `uv` to the gate's dependencies. Or decide
  the floor is now 3.9 and change the claim in CLAUDE.md and README.md - which
  is a contract edit and owes rule 14's gate.
  Resolved 2026-09-06 on the user's decision: the floor moves to 3.9+.

  Of the two routes this item named, the user took the second. The first -
  running the CI lane under a `uv`-fetched 3.8 - would have proven a claim
  nobody needs and added `uv` to the gate's dependencies to do it.

  Measured before changing anything, which is what makes the new claim safe: no
  3.9-or-later library call or syntax construct appears anywhere in the project,
  and every module compiles under CPython 3.9.25. So nothing was using 3.8's
  extra reach and the move costs nothing. It also unblocks LOTTO-0066, which
  needs `zoneinfo`.

  Changed in CLAUDE.md, README.md, `ruff.toml` (target-version now py39, with
  the reasoning), the CI workflow's comment, two inline code comments, and the
  floor statements in LOTTO-0001, LOTTO-0009 and LOTTO-0002. Dated records -
  CHANGELOG entries and loop-log rows - were left as written.

  The gate this owes is NOT skipped and NOT run here. A conformer may now write
  3.9 library calls the old floor forbade, so CLAUDE.md rule 14's trigger is
  met. LOTTO-0063 already requires a `review-contract` run on CLAUDE.md for a
  different conflict, and both changes want one cold read of that file rather
  than two. Recorded on both items.
  **Layman:** We know the code parses on the oldest Python we claim to support, but not that every function it calls exists there.
  Kind: test.
  Source: review-code-2026-09-01 lane shell-gate, narrowed by measurement 2026-09-02.

- ✅ [LOTTO-0066] **No timezone is pinned anywhere against a South African draw calendar.**
  Deferred out of LOTTO-0048 because it is a design question, not an edit.

  Every date in this project is a naive local one. `tickets.load()` reads the
  SMS timestamp with `datetime.fromtimestamp()`, and its comment argues local
  time is correct there - reading it as UTC would put a ticket bought between
  00:00 and 02:00 SAST on handover day in the wrong era. `expiry.draws_left()`
  takes `today` from the caller. `check.py` compares against `datetime.now()`.

  So the whole calendar is correct exactly while the machine is set to SAST, and
  nothing states that or checks it. On a machine set elsewhere - travelling, a
  server, a container with TZ unset - a draw falling today reads as yesterday or
  tomorrow, and LOTTO-0034's boundary rules (start inclusive, a draw falling
  today has not yet happened) shift with it.

  The decision: pin SAST explicitly with `zoneinfo` (3.9+, so LOTTO-0065 has to
  settle first), or state the assumption and check it once at startup. The
  second is cheaper and matches how this project handles a hardcoded table
  elsewhere - DRAW_DAYS is checked against observed history rather than assumed.
  Progress 2026-09-06. UNBLOCKED. This item said `zoneinfo` needs LOTTO-0065
  to settle first; LOTTO-0065 shipped today and the floor is now 3.9+, so
  `zoneinfo` is available.

  That removes the reason to prefer the cheaper option. Both routes this item
  names are now open, and the choice between pinning the timezone explicitly and
  stating-plus-checking the assumption is a design decision rather than a
  constraint. Still needs the user.
  Decided by the user 2026-09-25: pin South African time as a fixed
  UTC+2 offset (datetime.timezone), not zoneinfo. SAST has no daylight
  saving, so a fixed offset is exact and needs no tz database. Every
  place that reads today's date or converts an SMS timestamp uses it.
  Resolved 2026-09-25: clock.py pins SAST as a fixed UTC+2 and returns
  naive values; tickets.py, check.py, tray.py, serve.py, backfill.py,
  find_lotto_sms.py and verify_pools.py read through it. INV-64 in
  LOTTO-0034, checked by tools/verify_expiry.py::clock_is_sast_anywhere
  under Etc/GMT+12 and Pacific/Kiritimati. Each half (from_ms, today)
  was broken alone and went red; an unknown $TZ is caught too.
  **Layman:** On a machine set to the wrong timezone, a draw date could be read as the day before or after.
  Kind: investigate.
  Source: review-code-2026-09-01 lane tray-calendar-tools, deferred out of LOTTO-0048.

- ✅ [LOTTO-0067] **The --break red tests are the project's only failure evidence, and nothing holds them.**
  The strongest theme of the test audit. This project is greenfield on most
  items, so `--break <name>` - apply one deliberate defect, assert the named case
  goes red - is the ONLY evidence a case can be observed failing. Three separate
  failures, found by three lanes that could not see each other.

  1. **local-CI.sh never runs --break at all.** 33 breaks in verify_page, 10 in
     verify_expiry, 8 in verify_payouts, 5 in verify_periods: none is executed by
     the gate. The evidence is a one-off historical claim, not a standing one.
     Fix: a --breaks mode that loops every entry in a subprocess and asserts each
     reddens its target, plus one row in local-CI.sh's data-dependent lane.

  2. **--break qt_import passes on the WRONG failure. Reproduced 2026-09-02.**
     verify_page.py:783 copies eight modules into a temp dir and omits expiry.py,
     which supervise.py:27 imports at module level. `import serve` therefore dies
     with ModuleNotFoundError before the Qt detection at :799 is reached, and the
     run still prints "red test OK: serve_is_headless failed as it should" and
     exits 0. INV-19 - serve.py must never import Qt - is the one invariant with
     no other verifier, and it has no working red test.
     Fix: add "expiry.py" to the copy list.

  3. **`if want in failed` accepts collateral** in verify_payouts:371,
     verify_expiry:465 and verify_periods' main(). A break that reddens three
     cases still reports success, so it stops proving the case is sensitive to
     its OWN defect. verify_expiry --break unlisted_draw_day demonstrably does
     this: it mutates the shared DRAW_DAYS dict, which also reddens
     calendar_matches_real_draws.
     Fix: `if failed == [want]`.

  Full reports: scratchpad/lanes/chunk-1-page.md, chunk-3, chunk-5.
  Resolved 2026-09-03. All 56 breaks in the project now run and every one
  reddens EXACTLY what it is declared to.

  expiry.py joins verify_page.py's copy list. Reproduced first: the copied tree
  failed `import serve` with ModuleNotFoundError before the Qt check ran, and
  --break qt_import still printed "red test OK" and exited 0. INV-19 is the one
  invariant with no other verifier and its only evidence was void.

  The verdict in verify_payouts, verify_periods and verify_expiry is now exact
  rather than membership. Running every break under it surfaced five that were
  too coarse - none of which anything had ever detected - and they split into two
  different problems:

    * compare_in_rands (payouts) rewrote every record's category, so it also
      reddened unscored_is_not_unexplained. That is a defect in the break, and
      verify_payouts now carries the ACTIVE_CASE guard verify_periods already
      had: a break fires only inside the case it names.
    * four in verify_expiry change a fact about the WORLD rather than the code -
      a Monday Lotto draw, an exclusive start date - and the cases that read that
      fact SHOULD move with it. Scoping the mutation away from them would be a
      weaker test, not a stronger one, so ALSO_RED declares the collateral with
      a reason per entry, and the verdict holds it in BOTH directions: an
      undeclared extra failure is too coarse, and a declared one that stops
      happening means the break has narrowed.

  Still open, and NOT fixed: local-CI.sh does not run --break. Doing so costs 56
  subprocess runs, several of them over the real dump, on every push. The sweep
  is reproducible by hand and was run twice today; whether it belongs in the gate
  is a cost question rather than a correctness one.
  **Layman:** The checks that prove our tests can actually catch a bug are themselves not being run.
  Kind: test.
  Source: review-tests-2026-09-02, cross-cutting: lanes 1, 3 and 5 independently.

- ✅ [LOTTO-0068] **Six verifiers reach the live lottery API, so a third-party outage blocks every push.**
  Needs a decision, not just an edit - filed accordingly.

  verify_coverage, verify_pools, verify_sources, verify_periods, verify_payouts
  and verify_expiry all reach https://www.nationallottery.co.za/api through
  history.all_draws -> results.draws -> results._post. There is no mock, no
  recorded fixture, no on-disk cache for the API path and no env gate. All six
  sit in local-CI.sh's local lane, which .githooks/pre-push runs - so an outage,
  a rate limit, a TLS failure past three attempts or a schema change blocks every
  push, and _post's 3 attempts behind a 20s timeout cost up to ~63s per call
  before it aborts.

  What is already bounded: the payout-page scrape is disk-cached under
  archive_cache/, and results.divisions is memoised. What is not bounded at all
  is the draw feed, refetched every run.

  The asymmetry worth acting on: verify_periods PROVED synthetic cases can be
  network-free - three of its four inject draws() and increments() and touch
  nothing external. verify_payouts' five equivalent synthetic cases are dragged
  onto the network only because _scorable_start() calls all_draws for a date.

  Measured 2026-09-02: verify_payouts' categories_partition alone is 27.8s and 30
  POSTs of that file's 35.5s.

  The decision: seed history._cache with a stub for the synthetic cases and let
  only the real-data cases fetch; or record a fixture; or accept the dependency
  and DECLARE it in each module docstring, the way verify_periods:28-36 declares
  why it has no weak mode. Today it is undeclared.
  Resolved 2026-09-03 by the user's decision: stop the SYNTHETIC cases using the
  live feed, and leave the real-data cases fetching, because comparing against
  real data is their whole subject.

  verify_payouts was the only file where this was accidental. Its five synthetic
  cases reached a third party's production API purely to look up a start date -
  via _scorable_start(), and via check.reconcile() reading history.scorable()
  directly. They now seed history's MEMO instead (patching a name in the verifier
  would not be seen, because reconcile reaches history itself). categories_
  partition, whose subject IS the real data, gets the live path back.

  Proven: 7 of 7 non-real-data cases run to completion with results._post
  replaced by one that raises. All 8 still pass normally, and the category census
  is unchanged from check.py's own report, which uses no verifier code.

  The other files were already right: verify_periods' three synthetic cases
  inject their data sources, verify_expiry's seven pure cases touch nothing, and
  verify_page stubs the transport.

  WHAT THIS DOES NOT DO, stated plainly: a lottery-site outage still blocks a
  push, because verify_coverage, verify_pools, verify_sources, verify_periods'
  reconciliation case, verify_payouts' census and verify_expiry's calendar cases
  all genuinely compare against real draw data. Removing that would need the
  cached-feed option the user considered and did not take.
  **Layman:** Our tests talk to the real lottery website, so if that site is down we cannot push code.
  Kind: test.
  Source: review-tests-2026-09-02, cross-cutting: lanes 3, 4 and 5 independently.

- ✅ [LOTTO-0069] **The privacy gate can report success having read no file at all.**
  Two HIGH and four smaller findings on tools/verify_privacy.py - the single
  control between real SMS content and a public repository.

  **HIGH :45-49, reproduced 2026-09-02.** tracked() never inspects git's return
  code. With a git that fails, stdout is empty, the loop runs zero times, and it
  prints "0 tracked files, 0 leak(s) [content+pattern]" and exits 0 - AND
  local-CI.sh's own full-strength assertion, which greps that line for
  "content+pattern", passes on the same output. Both guards defeated by one
  failure. Every sibling verifier carries an anti-vacuity guard
  (verify_watch:97, :358, :485); this one carries none.
  Fix: fail when out.returncode != 0 or the list is empty.

  **HIGH :18-19.** The docstring claims "the exit code says which mode ran". It
  does not - the mode string reaches stdout only. The public CI lane, which does
  not grep, cannot distinguish a degraded run from a full one.
  Fix: a --require-content flag that exits non-zero when the dump is absent;
  correct the docstring.

  **MEDIUM :36-42.** No positive control: nothing asserts the five IDENTIFYING
  patterns still match anything. A broken regex leaves the run permanently green
  while the content half detects nothing.
  Fix: assert each pattern matches the dump at least once.

  **MEDIUM :60-63.** A tracked path that will not open is skipped with no message
  and no counter, while the summary still counts it.

  **LOW :58-61.** git ls-files gives the INDEX's paths; the content read is the
  worktree's. A file staged with a leak and cleaned in the worktree passes.

  **LOW :32.** REFERENCE is case-sensitive; a lowercase reference-shaped string
  in prose is not seen. Fix: add re.I.

  Full report: scratchpad/lanes/chunk-2-watch-privacy.md
  Resolved 2026-09-03. The gate can no longer report success having checked
  nothing.

  tracked() raises on a non-zero git return code and on an empty file list.
  Reproduced before and after: with a `git` that exits 127, the old code printed
  "0 tracked files, 0 leak(s) [content+pattern]" and exited 0 - and local-CI.sh's
  own full-strength assertion, which greps that line for content+pattern, passed
  on the same output. Both guards defeated by one failure. It now exits 1.

  The docstring no longer claims the exit code says which mode ran, because it
  does not. --require-content is the caller's way to demand the strong mode, and
  local-CI.sh passes it on the local lane only - a public runner never has the
  dump. That is the verifier's OWN guard; the grep stays as the second.

  A positive control: every IDENTIFYING pattern must still match the dump, or it
  has stopped working and the content half is inert while the run stays green.
  An unreadable tracked file is named and counted rather than skipped silently.
  The reference pattern is case-insensitive.

  DISMISSED - reading the worktree while listing the index. To ship a leak you
  would have to stage leaking content, then clean the worktree, then commit: a
  deliberate sequence rather than an accident, and CLAUDE.md's `git add -A` first
  convention keeps the two identical at the moment it matters. A check firing on
  every uncommitted edit would train the user to ignore it, which costs more than
  it buys.
  **Layman:** The check that stops real message data reaching the public repo can pass without checking anything.
  Kind: test.
  Source: review-tests-2026-09-02 lane 2.

- ✅ [LOTTO-0070] **INV-6 compares only draw dates, so a wrong-pool substitution passes.**
  INV-6 is the invariant this project was built after getting wrong, and this is
  the strongest single finding of the audit after the red-test one.

  **HIGH verify_coverage.py:81-89.** All five properties compare only the `date`
  key of a draw record. Nothing in the file ever reads main, special, issue or
  source. Within a game the pools are drawn in one event and therefore SHARE
  DATES - history.POOL_NAMES maps ("lotto",0/1/2) onto one feed keyed on the same
  drawTime, and the archive keys them by the same date string. So a covered()
  that dropped its plus_flag, or a caller passing the ticket's top tier instead
  of the entry's pool, returns the WRONG POOL'S RECORDS ON THE RIGHT DATES: start
  matches, first-covered matches, len(span) matches, and it prints "0 with wrong
  draw coverage". Every Plus entry would be scored against base-game numbers.
  Confirmed by inspection: grep returns only ["date"] comparisons at :61, :68,
  :74, :81, :85, :90.
  Fix: `rows == after[:t.ndraws]` - dict equality carries every key and subsumes
  properties 2, 3 and 4.

  **HIGH verify_pools.py:120-149.** The ERA cross-check is guarded by
  `bought is not None`, and bought comes from dump_facts() - a SECOND,
  independent reader of the dump format, against tickets.py:273's explicit
  "the dump format's ONE reader" rule. If that regex ever misses, every
  comparison is skipped and the run prints "0 name/price disagreements" and exits
  0. Measured 2026-09-02: facts covers 561/561 today, so the check IS firing -
  this is a missing floor, not a live blind spot.
  Fix: if len(facts) < len(tickets), count the shortfall into bad.

  **MEDIUM verify_pools.py:186-203.** The whole INV-11 half dies with its own
  population: `wrong` cannot fire unless `partly` is non-empty, and partly is the
  11 Daily Lotto Plus tickets - which a GAME_MAP regression (LOTTO-0031's exact
  shape) would empty. Measured: partly is 11 today. Also `double` cannot fire at
  all, since uncheckable_report builds partly and wholly as complementary
  comprehensions.

  **LOW verify_coverage.py:96.** An empty-but-present dump gives 0 tickets, 0
  entries, and a green exit. Mitigated at suite level by verify_pools' floor.

  **LOW verify_coverage.py:54.** 11.2s, essentially all network; three of the six
  POSTs are exact duplicates.

  Full report: scratchpad/lanes/chunk-4-pools-coverage.md
  Resolved 2026-09-03, and this is the most valuable fix of the audit.

  verify_coverage.py compares the RECORDS covered, not their dates. Proven both
  ways: 0 flagged on the real dump, and 677 entries flagged when covered() is
  replaced by one that ignores plus_flag. Under the old date-only properties that
  substitution passed silently - every pool of a game is drawn in one event and
  shares its dates, so the wrong pool's records on the right dates satisfied
  start, contiguity and count alike, and every Plus entry would have been scored
  against the base game's numbers. That is INV-6's own failure, which is what
  this project was built after hitting.

  Floors added where a sweep could report zeroes having checked nothing: an
  empty-but-present dump in verify_coverage, dump_facts() covering fewer tickets
  than exist in verify_pools (which guards the ERA check and is a SECOND reader
  of the dump format), and an empty `partly` population in the INV-11 sweep.
  Measured first: facts covers 561/561 and partly is 11, so all three were firing
  today - these are missing floors, not live blind spots.

  RECORDED rather than fixed: verify_pools' `double` list cannot fire against the
  current implementation, because uncheckable_report builds partly and wholly as
  complementary comprehensions over one list. Kept, with a comment saying so, so
  it is not mistaken for cover.
  **Layman:** The check that each ticket was scored against the right draws only compares dates, and every game's pools share dates.
  Kind: test.
  Source: review-tests-2026-09-02 lane 4.

- ✅ [LOTTO-0071] **The three-valued money rule is asserted in one direction only.**
  **HIGH verify_payouts.py:188-192.** The fixture at :188 is the file's only
  reference that is paid, fully scorable and won nothing - the only place
  `computed_cents == 0` is produced. Nothing asserts it. Across all eight cases
  the only three-valued assertion is `assert n["computed_cents"] is None` (:170),
  which pins one direction.

  Change check.py:415-416's `elif any(scorable(...)): computed = 0` to
  `computed = None` and EVERY case still passes, because category is decided by
  an independent ordered if-chain that never reads computed. Downstream,
  reconcile_report() then moves that reference into `unscorable` and prints
  "nothing could be scored, which is not a zero" about a reference that WAS
  checked and won nothing - the cardinal rule broken on the money line, in the
  direction it exists to prevent. LOTTO-0029 INV-43 names three values; two are
  held.
  Fix: `assert a["computed_cents"] == 0` beside :190, plus a zero_becomes_none
  break.

  **MEDIUM verify_periods.py:198.** INV-60's "a win cannot conjure a bucket" half
  is never exercised - no case supplies a win dated in a period with no spend.
  Replace both guards in serve.py:193-196 with setdefault and all four cases stay
  green. Consequence: a bucket rendering R0.00 spend against a real win.
  Fix: pass a win for the sentinel dated in an empty month and assert its key is
  absent; register a bucket_from_win_only break.

  **MEDIUM verify_payouts.py:168.** The unscorable fixture uses lotto/1 - a pool
  every source carries - so unscorability rests entirely on the date 2020-01-01
  preceding the archive. backfill.FIRST_YEAR is a knob and the archive has
  already been pushed backwards once (LOTTO-0006). Re-running backfill with an
  earlier floor turns the case red with a FALSE cardinal-rule accusation. The
  same file already knows the durable technique and says so at :182-184: use
  daily/1, the pool no source carries.

  **MEDIUM verify_periods.py:105 and verify_payouts.py:244-246.** Two cost
  findings, measured. periods_reconcile's `wins = check.check(all_tickets)` is
  the file's dominant cost and no assertion reads it. verify_payouts:244-246
  runs a SECOND full scoring pass plus three extra dump parses for a number the
  line itself says is not asserted, and categories_partition two cases earlier
  already computed it.

  Full report: scratchpad/lanes/chunk-3-payouts-periods.md
  Resolved 2026-09-03.

  The missing half of the three-valued rule is asserted: a paid, fully scorable
  reference with no winning line must report computed_cents == 0. Proven - with
  check.reconcile patched to return None where it means 0, the case now fails;
  before, every case in the file passed, because `category` is decided by an
  ordered if-chain that never reads `computed`.

  The unscorable fixture is built from daily/1, the pool no source carries,
  instead of lotto/1 with a 2020 date. Pinned to a date, unscorability rested on
  backfill.FIRST_YEAR - a knob already turned once - and the next turn would have
  reddened the case with a FALSE accusation against the cardinal rule.

  INV-60's win side is exercised: a win dated in a period with no spend must not
  conjure a bucket. No case supplied one, so replacing both guards in
  period_buckets() with setdefault left all four green.

  Two cost fixes. verify_payouts' second full scoring pass is gone - three extra
  dump parses and a complete check.check() over 1,233 entries for a number the
  line itself said was not asserted, and which categories_partition had already
  computed (measured: that case is 27.8s of the file's 35.5s). verify_periods'
  `wins` now carries a conservation assertion - the same wins filed by month and
  by year must total the same - so the call that makes it the slowest verifier in
  the suite is load-bearing rather than computed and discarded.
  **Layman:** Our tests check that "could not be scored" is not zero, but never that zero is not "could not be scored".
  Kind: test.
  Source: review-tests-2026-09-02 lane 3.

- ✅ [LOTTO-0072] **The re-buy notice's privacy bound is a blocklist, and its selector asserts 0 == 0.**
  **HIGH verify_expiry.py:256-261.** The case is named notice_names_nothing_else
  and INV-54 is "the game, the final draw date and the number of draws left, and
  NOTHING else". The assertion is a BLOCKLIST of five literal strings. The most
  likely leak escapes it: supervise.expiry_notice() already formats dates by hand
  via _DAY_NAMES/_MONTH_NAMES, so a purchase date added the way that function
  formats dates renders "Fri 21 Aug" and does not contain "2026-08-21". Same for
  board numbers without commas. This is the one test holding LOTTO-0034 s3.3's
  deliberate privacy exception, in a repo intended to be public.
  Fix: assert the notice EQUALS the constructed expected sentence - it is a pure
  function of three values - and keep the blocklist as a second line.

  **MEDIUM/escalated verify_expiry.py:218.** `assert len(notices) ==
  len(eligible)` compares counts. Measured 2026-09-02: at the frozen TODAY =
  2026-08-22, the number of real tickets with 0 < draws_left <= 2 is ZERO, so
  this is 0 == 0. The selection rule - which tickets get a re-buy warning, this
  project's PRIMARY job - has no live assertion from the real dump. The case is
  not vacuous overall (the constructed `dead` ticket at :223-225 does fire), but
  this assertion is.
  Fix: reconstruct the expected notice strings from `eligible` and compare as
  multisets; and move TODAY to a date where the real dump has eligible tickets,
  or construct them.

  **MEDIUM verify_expiry.py:96.** INV-49's two directions are not measured over
  the same window. The removed-day direction is correctly scoped to 90 days; the
  added-day direction divides by the whole merged record. Measured: lotto
  485/486, powerball 487/487, daily 1701/1701 - so a newly added weekly lotto
  draw day needs ~10 rows against 486 to cross the 2% floor, about two and a half
  months, while every projected final_draw_date is wrong from day one. For daily
  (all seven days listed) that half asserts nothing at all.
  Fix: compute the ratio over the same 90-day window.

  **MEDIUM verify_expiry.py:460.** main() catches AssertionError only, so a
  network blip in the FIRST case aborts the run and the eight later cases - seven
  of them pure - never execute.

  **MEDIUM verify_expiry.py:71.** Eight mkdtemp directories per run, never
  removed. The one at :217 is passed the real dump, so supervise._write_warned()
  writes REAL VAS REFERENCES into /tmp - outside the repo, where verify_privacy
  structurally cannot see them.

  **MEDIUM verify_sources.py:26/33.** The archive is frozen; the API side is the
  newest 400 records and slides forward. Once the window passes the archive's
  newest draw, every pool reports NO OVERLAP and the gate goes red - in roughly
  13 months for daily, 15 for lotto - naming "renamed pool, or archive missing
  this game" rather than the real cause, a stale archive.

  **LOW verify_sources.py:20, :33, :39.** EXPECTED_EMPTY is never falsified; 7
  POSTs for 3 distinct queries; winNumList unguarded where history.py guards it.

  Full report: scratchpad/lanes/chunk-5-expiry-sources.md
  Resolved 2026-09-03.

  INV-54 is an EQUALITY, not a blocklist. Proven: a purchase date added in the
  same house format expiry_notice() itself uses renders "Fri 21 Aug", contains
  none of the five forbidden strings, and now fails. This is the bound on a
  deliberate privacy exception in a public repository, and it was five literal
  strings. The unrecognised-game notice is compared for equality too.

  INV-49's added-day direction is measured over the same 90-day window as the
  removed-day one. Over the whole archive it was diluted to uselessness - lotto
  485/486, so one added weekly draw day needed months to cross a 2% floor while
  every projected date was wrong from day one. Measured after: 26/26, 26/26,
  91/91, so one off-day draw is now 4% rather than 0.2%. Stated in the code
  rather than hidden: for daily, DRAW_DAYS lists all seven days, so both
  directions are unconditionally true and that case asserts nothing about it.

  A POSITIVE CONTROL for the re-buy selector. Measured: at the frozen TODAY no
  real ticket is eligible, so `len(notices) == len(eligible)` was 0 == 0. That
  still asserts INV-52's own claim (561 finished tickets, no notice), but said
  nothing about the selector picking the right set. One eligible ticket mixed
  into the real 561 must now produce exactly one notice naming its game - proven
  to catch a selector that warns nobody.

  Also: main() catches Exception per case, so a transport blip in the first case
  no longer aborts the eight later ones, seven of which are pure. The eight temp
  directories are removed - one of them was being written REAL VAS references by
  supervise._write_warned(), outside the repository where verify_privacy.py
  structurally cannot see them.

  verify_sources distinguishes a STALE ARCHIVE from a renamed pool. The archive
  is frozen until backfill.py is re-run; the API side is the newest 400 records
  and slides forward, so the two would eventually stop overlapping and the gate
  would go red about a year out naming the wrong cause. EXPECTED_EMPTY is now
  falsifiable - a pool exempted as carried by no source fails if one starts
  carrying it - the winNumList read is guarded the way history.py guards it, and
  the feed is fetched once per GAME rather than once per pool: 7 POSTs to 3.
  **Layman:** The test guarding what the re-buy reminder may reveal checks five exact strings rather than the rule itself.
  Kind: test.
  Source: review-tests-2026-09-02 lane 5.

- ✅ [LOTTO-0073] **Three robustness gaps in the SMS watcher's verifier.**
  **MEDIUM verify_watch.py:334 (worker at :329).** The 8-worker barrier arms the
  race but nothing verifies it fired. Eight interpreters must each start, import
  watch_sms and reach the barrier inside 3.0s of wall clock; on a loaded machine
  a late worker simply runs after the others and the eight appends serialise by
  accident. Every assertion then passes and INV-38 reports green having never put
  two writers inside append_new() at once. The failure direction is a silent
  false pass. The anti-vacuity guard at :360 only catches nothing-written-at-all.
  Also a hard >=3.0s floor on every suite run.
  Fix: each worker writes its pre-barrier timestamp to a side file; assert every
  one is <= the deadline, and report "the race never armed" otherwise.

  **MEDIUM verify_watch.py:340-341.** `for proc in running: proc.wait(timeout=60)`
  with no try/finally. One hung worker holds the exclusive flock, wait raises
  TimeoutExpired, the exception escapes main(), the remaining children are never
  terminated, and the four later cases never execute - leaving orphaned processes
  holding a lock on a file in an already-deleted temp directory.
  Fix: try/finally that terminates and reaps every entry.

  **MEDIUM verify_watch.py:294-298.** The only case that runs the REAL
  watch_sms.py, whose dump path is the live personal-data file and which cannot
  be redirected from the command line. The sibling case states the prohibition in
  its own docstring at :253-254. The only thing preventing it today is the
  shadowing dbus.py at :290 being reached first - true because `import dbus` is
  the first statement of run(), but nothing asserts it.
  Fix: record the dump's size and mtime before the subprocess and assert both are
  unchanged after.

  **LOW verify_watch.py:65.** The fixture uses "Date 01/01/2020", which
  verify_privacy's own IDENTIFYING patterns match. If a real SMS ever carries
  that date, the privacy gate reports this file as a leak and blocks every push.
  The price in the same fixture was deliberately made impossible; the date was
  not.

  Full report: scratchpad/lanes/chunk-2-watch-privacy.md
  Resolved 2026-09-03.

  The 8-worker race is now VERIFIED to have armed. Each worker records its
  readiness before the barrier and the parent asserts every one reached it in
  time; a late worker means the appends serialised by accident and INV-38 would
  have reported green having never put two writers inside append_new() at once -
  a silent false pass no red run would surface. It arms on this machine.

  The wait loop has a try/finally that kills and reaps every child. One worker
  holds an exclusive flock, so a stuck one blocked the rest, TimeoutExpired
  escaped main(), the four later cases never ran, and orphans were left holding a
  lock on a file in a temp directory about to be deleted.

  The one case that runs the REAL watch_sms.py now measures the live dump's size
  and mtime either side. That file cannot be redirected from the command line,
  and the only thing keeping the real collector off it is a shadowing dbus.py
  being imported first - true today, asserted by nothing until now.

  The header-inside-the-body case compares the BODY. The record count does not
  assert survival: a format_row that DELETED the forged header rather than
  escaping it would also produce exactly one record, while destroying part of a
  real message.

  The fixture dates are 1970 rather than 2020. verify_privacy.py's own patterns
  match `Date DD/MM/YYYY`, so a real SMS carrying 01/01/2020 would have made the
  privacy gate report this file as a leak and block every push. The price in the
  same fixture was made impossible for that reason; the dates were not.
  **Layman:** The test for two collectors writing at once may never actually make them collide.
  Kind: test.
  Source: review-tests-2026-09-02 lane 2.

- ✅ [LOTTO-0074] **Four gaps in the page verifier, including a real build against the live API.**
  The Qt red-test finding from this lane is filed separately with the other
  red-test failures. These are the rest.

  **MEDIUM :416-418.** The one place this file leaves its own no-network,
  no-real-data box, and it starts a REAL build. serve.py:826 passes the real
  build_model to make_server unconditionally; LOTTO_NO_BUILD gates only the
  OPENING build. So this POST enters serve.refresh(state, build_model) in the
  child, which reads the real lotto_sms_raw.txt and calls check.check() ->
  results._post() -> the live API. The child is SIGTERMed milliseconds later, so
  the blast radius is small - but it is RACED rather than prevented. This
  falsifies the file's own header ("No network... No real data") and CLAUDE.md's
  "nothing in that file calls build_model()".
  Fix: assert the child's token on a route that starts no build.

  **MEDIUM :609-673.** INV-16's case asserts a number it computed itself and
  placed in its own fixture: expected_cmp is accumulated at :631 and written into
  the model at :643. Nothing under test decides compared_cents - that derivation
  lives in build_model, which this file never invokes for an assertion. The break
  confirms it: spend_is_lifetime mutates the FIXTURE. No build_model change can
  redden this case.
  Fix: apportionment needs period_buckets' treatment - a pure function taking its
  data as arguments; meanwhile narrow the docstring to the rendering clause it
  actually holds.

  **MEDIUM :802-806.** `except OSError: pass` around the only source of the data
  one of INV-19's three clauses is asserted from. If /proc/self/task/*/children
  is absent or unreadable, kids stays empty and "importing it spawns nothing"
  passes vacuously, indistinguishable from a real pass. No positive control, in a
  file otherwise scrupulous about them.

  **LOW :961-970.** A 0.2s wall-clock budget on one localhost round-trip, where
  the failure it discriminates would take seconds. Raise to ~2s.

  **LOW :324 and 5 more.** srv.shutdown() without server_close() leaves ~9
  listening sockets bound for the life of the process; :1690 already shows the
  correct pairing.

  **LOW :79-84.** temp_home() is called by 15 cases and rmtree'd by 2, leaving 13
  directories per run.

  Also recorded by this lane, for the record: 31 of 33 breaks were traced against
  source and correctly target the thing their case names.

  Full report: scratchpad/lanes/chunk-1-page.md
  Resolved 2026-09-03.

  The token case posts to /settings, not /refresh. LOTTO_NO_BUILD gates only the
  OPENING build - serve.py hands the real build_model to make_server regardless -
  so that POST started a real build in the child, reading the live dump and
  calling the operator's API, which the terminate() then killed mid-flight. Raced
  rather than prevented, and it falsified this file's own header. /settings
  proves the same thing and starts nothing; the child gets a contained $HOME
  because that route writes.

  The children probe fails when it cannot observe anything. `except OSError: pass`
  sat around the only source of the data one of INV-19's three clauses is
  asserted from, so an unreadable /proc made that clause pass having measured
  nothing - indistinguishable from a real pass, in a file otherwise scrupulous
  about positive controls.

  temp_home()'s directories are drained in main(). Two of fifteen callers cleaned
  up, so a green run left thirteen behind and the gate runs on every push;
  verified that a run now leaves none. The 409 timing budget is 2s rather than
  0.2s - the failure it discriminates takes seconds, so the margin was never the
  point and a loaded machine could redden correct code.

  NARROWED rather than fixed, and said so in the docstring: INV-16's case asserts
  a number it computed itself and wrote into its own fixture, so no change to
  build_model() can redden it. What it really holds is the RENDERING clause - the
  compared figure goes in the compared row. Closing the rest needs build_model's
  apportionment extracted as a pure function the way period_buckets already was,
  which is a change to the code under test and a different scope.
  **Layman:** The page test says it never touches the network or real data, and in one place it does both.
  Kind: test.
  Source: review-tests-2026-09-02 lane 1.

- ✅ [LOTTO-0075] **Two stale counts about the page verifier, one of them in CLAUDE.md.**
  Measured 2026-09-02 by importing the module: verify_page.CASES has 18 entries
  and verify_page.BREAKS has 33; `--list` prints 33 lines.

  - tools/verify_page.py:2 says "Seventeen cases", :9 says "all seventeen", and
    :13 says "binding on all thirteen".
  - CLAUDE.md:120 says "`--list` shows the thirty-one breaks".

  No dimension of the test audit covers a stale count, which is why the lane
  recorded it rather than filing it. It is a doc-fact defect and belongs here.

  Prefer dropping the numbers to re-taking them - documentation.md s2.3 says a
  census figure should be dropped rather than refreshed, and these two have gone
  stale once already.
  Resolved 2026-09-03. Measured by importing the module: 18 cases and 33 breaks,
  against "Seventeen cases", "all seventeen", "all thirteen" and CLAUDE.md's
  "the thirty-one breaks".

  The numbers are dropped rather than re-taken - documentation.md s2.3's rule,
  and these two had gone stale once already. The docstring now says "one case per
  invariant" and "every case", and CLAUDE.md says "--list shows the breaks".
  **Layman:** Two places state how many test cases and deliberate defects there are, and both numbers are out of date.
  Kind: doc-fix.
  Source: review-tests-2026-09-02 lane 1, confirmed by measurement.

- 🚫 [LOTTO-0077] **Make a green ./local-CI.sh print one line per verifier.**
  A green run today prints every verifier's counts into the session's
  context, where every later request pays for them again. Print one
  line per passing verifier; keep full output for a red one. Exit code
  stays the signal.
  Dropped (2026-10-15): already true. local-CI.sh's run() prints one PASS line per
  check and shows output only on a FAIL. The idea was filed without
  reading the script first.
  **Layman:** The pre-push check stops filling the AI's memory with passing output, which lowers the cost of every later step.
  Kind: perf.
  Source: token-ideas-2026-10-15 (ants-terminal-95 round).

- ✅ [LOTTO-0078] **Move CLAUDE.md's verifier catalogue into an on-demand rules file.**
  CLAUDE.md loads on every request of every session; the per-verifier
  catalogue and privacy detail are needed only when touching tools/ or
  the page. Move them into .claude/rules/ files that load on demand,
  as architecture.md already does, and leave a pointer behind. CLAUDE.md
  is built under, so rule 14's question is owed in the commit.
  Shipped (2026-10-15): the verifier catalogue moved verbatim to
  .claude/rules/verifiers.md, path-scoped to tools/, local-CI.sh,
  .githooks/ and .github/. CLAUDE.md keeps the lane rules, the --break
  rule and a pointer; it went from 18,402 to about 14,800 bytes.
  **Layman:** The instructions loaded into every session get shorter, so each session starts cheaper.
  Kind: perf.
  Source: token-ideas-2026-10-15 (ants-terminal-95 round).

- ✅ [LOTTO-0094] **Stopping the tray must not close the user's browser.**
  Measured 2026-11-06: the desktop runs the autostarted tray as a systemd
  user service with KillMode=control-group, and webbrowser.open() started
  Firefox inside that service's cgroup. Stopping the service killed
  everything in it, Firefox included. The fix launches the browser in its
  own transient scope through systemd-run, so the service's stop cannot
  reach it.
  **Layman:** Stopping Lotto Tracker no longer closes Firefox; it stops only itself.
  Kind: fix.
  Source: user-request-2026-11-06.

- ✅ [LOTTO-0095] **Do not open the page when the tray starts, unless the user turns it on.**
  open_on_start defaulted to true, so an autostarted tray opened a browser
  tab at every boot. The user asked for the service to start without
  opening the page (2026-11-06). The default is now false; the switch on
  the page still turns it on.
  **Layman:** Lotto Tracker starts quietly at boot and no longer opens a web page by itself.
  Kind: fix.
  Source: user-request-2026-11-06.

- ✅ [LOTTO-0096] **Make the push gate faster without making it flaky.**
  Measured 2026-11-06: about 160 s, of which the three slowest verifiers
  spent most waiting on the lottery API, each fetching the same draws
  separately. A per-run fetch cache shared by the data verifiers, and a
  capped parallel run of the independent checks. Also pins the runner to
  ubuntu-24.04 (ci_report runner_latest).
  Measured 2026-11-06: the full gate went from about 160 s to 54 s.
  Running checks in parallel was considered and not done: after the
  cache it would save about 8 s, and verify_page.py's timing-sensitive
  cases would share the CPU.
  **Layman:** The checks that run before each upload finish sooner and ask the lottery website for the same data once instead of six times.
  Kind: perf.
  Source: user-request-2026-11-06.

- ✅ [LOTTO-0097] **The SMS watcher must wait for KDE Connect at boot instead of giving up.**
  Seen 2026-11-06 in the tray unit's journal: at the 07:27 boot the watcher
  exited with org.freedesktop.DBus.Error.UnknownInterface (no
  org.kde.kdeconnect.device.conversations on the device object), so no SMS
  was collected for that run. Started again at 10:13 the same morning, it
  listened normally. Likely the device object exists before its
  conversations plugin loads; LOTTO-0003 §4.8's retry covers a daemon
  restart, not this. The user chose this as the next task.
  Shipped 2026-11-11. Cause: connect() only builds a proxy, so the first
  real call - begin_catchup() at startup in watch_sms.run() - sat
  outside every retry guard and its UnknownInterface left run(). Now
  guarded like tick()'s retry: waiting phase, retried every RETRY_EVERY.
  Checked by tools/verify_watch.py::not_ready_at_start_is_waited_for
  (seen red first).
  **Layman:** New tickets keep arriving after a reboot, even when the phone connects a little after the tray starts.
  Kind: fix.
  Source: user-request-2026-11-06.

- ✅ [LOTTO-0098] **The results feed now disagrees with the archive on Daily Lotto Plus, and the pre-push gate is red.**
  Seen 2026-11-11 in ./local-CI.sh --force; the gate was green
  2026-11-06 with the same archive_results.json (dated 2026-11-02).
  Two checks fail, neither touching code changed since:
  - verify_sources.py: DISAGREE rows for daily:1 - the feed's draw for one
    date holds the archive's numbers for the NEXT date (2026-02 rows read).
    verify_sources.EXPECTED_EMPTY and history.ARCHIVE_ONLY both say the feed
    never carried daily:1 (ADR-0014), so the feed appears to carry it now.
  - verify_expiry.py INV-51 calendar_matches_real_draws: 65 of 1240 entries
    project a later date than the real draw.
  Unconfirmed: that the two share one cause, and which source's dates are
  right. Blocks every push, since the pre-push hook runs the gate.
  Shipped 2026-11-11. Confirmed: the new feed rows are titled "Daily
  Lotto" and "Daily Lotto Plus" (mixed case), and all but one in each is
  dated a day before its own draw number says; the established "DAILY
  LOTTO" series and the archive agree. history.all_draws() matched them
  case-insensitively and let them win on overlap, so those months were
  scored against the next night's draw. The user chose to read the feed
  only from the handover (history.FEED_FROM, in_feed_era()). Both
  failing checks, INV-3 and INV-51, are green. Checked by
  tools/verify_sources.py::feed_before_handover_is_ignored (seen red
  first).
  **Layman:** The two places the app reads lottery results from now disagree about Daily Lotto Plus, so pushing is blocked until that is sorted out.
  Kind: investigate.
  Source: gate-run-2026-11-11.

- ✅ [LOTTO-0105] **Close four small rough edges left open at 1.0.0.**
  (a) A `low` win (the bank paid MORE than the app computed) reads
  "paid" on the Wins tab. check.py PAYMENT_OF maps low to paid, which
  LOTTO-0001 §4.4 and INV-69 record as the user's design of 2026-10-08;
  the Bank's record tab shows the difference. Open: ask the user whether
  that design still stands.
  (b) The tray is shown with no icon: tray.py sets its first icon only
  in sync(), on the status timer's first tick, after main() has called
  show(). Fixed 2026-11-21: the constructor sets the stopped icon.
  Checked by tools/verify_page.py::tray_has_icon_before_show, red on the
  old tray.py and under --break tray_shown_blank.
  (c) check.py::paying_combinations() reads a pool's divisions from its
  newest draw only, and applies them to every draw of that pool.
  retired_divisions() (INV-31) reports archive-era divisions the current
  set cannot name; nothing compares older API-era draws. Measured
  2026-11-21: retired_divisions() is empty for all seven pools, so
  nothing is scored wrongly today. Open: ask the user.
  (d) The "Why not" reason for a too-old entry wrote its earliest draw
  as 2025-09-26. Fixed 2026-11-21: serve.py::entry_reason() writes it as
  page.py::_long_date() does. Checked by
  tools/verify_boards.py::early_reason_reads_as_a_date, red on the old
  code and under --break reason_iso_date; LOTTO-0002 INV-68 amended.
  Closed 2026-11-21 with the user's answers. (a) kept: a low win
  still reads "paid" (the user, 2026-11-21, confirming the 2026-10-08
  design); the Bank's record tab shows the gap. (c) built as the user
  chose: check.py::drifted_divisions() and division_gaps(), printed by
  check.py and named on the page as not losses; LOTTO-0001 INV-121.
  Checked by verify_pools.py's feed-era guard (three probes, two red
  under a stubbed detector) and verify_page.py::division_gap_shown (red
  under --break division_gap_hidden). Costs 6 requests and about 4.7 s
  per build (measured 2026-11-21). A refresh now also clears
  check._retired and check._drifted.
  **Layman:** Four small things look or read wrong: a blank tray icon at start, dates written as numbers, and two payment and prize-table questions.
  Kind: fix.
  Source: in-session-2026-11-18 (the 1.0.0 session's open list).
