#!/usr/bin/env python3
"""LOTTO-0003 INV-32..INV-39: the cable-free SMS path writes what adb would.

`watch_sms.py` is the second writer of `lotto_sms_raw.txt`. The dump has always
had exactly one producer, and the invariants this file checks are the ones that
statement used to make for free:

  INV-32  the two collection paths agree on what belongs in the dump
  INV-33  a record this path writes reads back through the dump's own reader
  INV-34  a message already in the dump is never written a second time
  INV-35  the thread state that makes catch-up possible survives a corrupt file
  INV-36  the watcher child is spawned, observed and reaped like the server
  INV-37  what the tray says about an arrival names an action the user can take
  INV-38  two watchers appending at once lose nothing and collide never
  INV-39  a KDE Connect restart is noticed rather than survived by half
  INV-88  a conversation list still empty is waited for, by both readers
  INV-133 the device holding messages is chosen, and only it writes; a
          signal-path write error is caught
  INV-134 history is asked a few threads per tick, replies written per tick
  INV-160 a catch-up cut short is finished by the next one
  INV-161 an adb import carries over every record the phone did not send
  INV-129 the Android app imports through the same writer path (LOTTO-0106)
  INV-181 a failed import on the phone is reported and read again, never raised

INV-32 is checked against SQLite rather than against a second transcription of
the WHERE clause in Python. The clause below is copied from LOTTO-0001 §4.1, but
the thing most likely to be got wrong is not the words - it is LIKE's semantics,
and specifically that it is case-insensitive across ASCII while Python's `in` is
not. Asking the same engine adb asks is the only way that half is checked at
all; a hand-written Python equivalent would agree with its own mistake, which
is the lesson verify_pools.py's price table already carries.

Runs with no phone, no KDE Connect and no dbus-python. The dump is READ (the
real records are the best possible input for the de-duplication case) and never
written: every write in here goes to a temporary file.
"""

import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import supervise  # noqa: E402
import tickets  # noqa: E402
import watch_sms  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
DUMP = os.path.join(ROOT, "lotto_sms_raw.txt")

# LOTTO-0001 §4.1's adb clause, verbatim in its own language.
WHERE = (
    "(body LIKE '%lotto%' OR body LIKE '%powerball%' OR body LIKE '%VAS00%') "
    "AND body NOT LIKE '%kWh%' AND body NOT LIKE '%Enter tokens%'"
)

# Synthetic bodies only - never a real message (CLAUDE.md §Privacy). Each is a
# shape the dump actually holds, written from the spec's descriptions, with the
# sentinel reference. The last four are the ones the filter has to get right:
# two utility shapes that must be excluded, a payout that names no game and must
# be included, and a plain bank SMS that must not be.
#
# The prices are R99.00 throughout, and that is not decoration: R10.00 is a
# real ticket price, so a "synthetic" body built with it matched the dump
# verbatim and `tools/verify_privacy.py` refused the push. R99.00 is the amount
# tickets.py's own docstring uses, already proven absent from real data. A
# sample here must be impossible, not merely invented.
#
# The DATES are impossible for the same reason, and were not until 2026-09-02.
# 01/01/2020 is merely invented, and verify_privacy.py's IDENTIFYING patterns
# match `Date DD/MM/YYYY` and `Date DD Mon YYYY` and then test them against the
# dump - so a real SMS carrying that date would make the privacy gate report
# THIS file as a leak and block every push until the fixture was edited. 1970
# predates the South African lottery, so no real message can carry it.
BODIES = [
    "Played R99.00 Lotto Plus 2 for 1 draw(s)\nDate 01/01/1970 to 01/01/1970\n"
    "A: 07 11 19 23 31 44\nRef:VAS00000000000",
    "Played R99.00 Powerball\nDate 01 Jan 1970 (for 10 draws)\n"
    "A: 08 14 27 33 41 -07\nRef:VAS00000000000",
    "Played R99.00 LOTTO 5 MAX for 2 draws\nRef:VAS00000000000",
    "Your lotto transaction was unsuccessful.",
    "R100.00 to VAS00000000000 LOTTO from Acc. 1234",
    # Included: names no game anywhere, which is what LOTTO-0030 was about.
    "The winnings of R99.00 for ticket ref: VAS00000000000 will be paid in "
    "your account within 24 hours.",
    # Excluded: prepaid electricity, which shares the VAS reference format.
    "R100.00 purchased for VAS00000000000. U: 52.3kWh. Token: 0000",
    # Excluded, and the reason one exclusion is not enough: the continuation
    # carries no kWh at all.
    "R100.00 for VAS00000000000. Enter tokens on SMS 1 first.",
    # KELVIN SIGN (U+212A), not a K. SQLite's LIKE folds ASCII only, so adb
    # keeps this; Python's str.lower() folds it to "k" (LOTTO-0120).
    "R99.00 Lotto for VAS00000000000. U: 52.3KWh",
    # Not lottery, not VAS: no marker, so neither path may take it.
    "Your account balance is R1,234.56 as at 01 Jan.",
    "Your OTP is 000000. Do not share it with anyone.",
]


def filter_matches_adb():
    """INV-32: wanted() accepts exactly what adb's WHERE clause accepts."""
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE sms (i INTEGER, body TEXT)")
    db.executemany("INSERT INTO sms VALUES (?, ?)", list(enumerate(BODIES)))
    sql = {i for (i,) in db.execute(f"SELECT i FROM sms WHERE {WHERE}")}
    py = {i for i, body in enumerate(BODIES) if watch_sms.wanted(body)}

    for i in sorted(sql ^ py):
        who = "adb only" if i in sql else "watcher only"
        print(f"  FILTER DISAGREEMENT on body {i} ({who})")
    # Anti-vacuity, the shape INV-3 and INV-6 carry: two empty sets agree, and
    # a filter that accepted nothing would pass this case in silence.
    if not sql:
        print("  NO ACCEPTED BODIES: the parity check passed over nothing")
    if len(sql) == len(BODIES):
        print("  EVERY BODY ACCEPTED: the exclusions were not exercised")
    return len(sql ^ py) + (not sql) + (len(sql) == len(BODIES))


def round_trip():
    """INV-33: what this path writes is what the dump's reader reads back."""
    bad = 0
    cases = [
        ("plain", "Std Bank", 1767936736696, BODIES[0]),
        ("multi-line body", "Std Bank", 1767936736697, BODIES[1]),
        # An address with a comma would swallow the date field whole.
        ("comma in address", "Bank, Std", 1767936736698, BODIES[2]),
        # An SMS body is outside data. A body carrying a record header must not
        # become a second record with a date nobody sent.
        ("header inside the body", "Std Bank", 1767936736699,
         "Played R99.00 Lotto for 1 draw(s)\nRow: 9 address=x, date=1, body=y"),
    ]
    for name, address, date_ms, body in cases:
        if os.environ.get("LOTTO_BREAK") == "blank_address":
            # RED-TEST (LOTTO-0130): a writer that loses the sender.
            row = watch_sms.format_row(0, "", date_ms, body)
        else:
            row = watch_sms.format_row(0, address, date_ms, body)
        got = tickets.rows(row)
        if len(got) != 1:
            print(f"  ROUND TRIP {name}: read back as {len(got)} records, not 1")
            bad += 1
            continue
        got_address, got_date, got_body = got[0]
        # The address decides sender_known (LOTTO-0062), so a writer that lost
        # or mangled it would flag every new record as from an unknown sender.
        # format_row turns a comma into a space by design, so that case's
        # stored form is written out here.
        want = {"comma in address": "Bank  Std"}.get(name, address)
        if got_address != want:
            print(f"  ROUND TRIP {name}: address {got_address!r} != {want!r}")
            bad += 1
        if got_date != date_ms:
            print(f"  ROUND TRIP {name}: date {got_date} != {date_ms}")
            bad += 1
        if "Row: " not in body:
            if got_body != body.strip():
                print(f"  ROUND TRIP {name}: body changed in the round trip")
                bad += 1
        else:
            # The header case, and the record count above does NOT assert this.
            # format_row neuters the shape with a leading space rather than
            # deleting it - and a format_row that DELETED it would also produce
            # exactly one record, while silently destroying part of a real
            # message. So the payload has to be checked for survival.
            payload = body.split("\n", 1)[1].strip()
            if payload not in got_body:
                print(f"  ROUND TRIP {name}: the neutered header's payload was "
                      f"destroyed rather than escaped")
                bad += 1
    return bad


def no_duplicates():
    """INV-34: a message the dump already carries is never appended again.

    Driven against the REAL dump's own records, copied to a temporary file. The
    catch-up pass re-offers history the dump already holds on every single run,
    so this is the normal path - and real records are the only input that can
    catch a de-duplication key that is wrong about real data.
    """
    bad = 0
    if os.path.exists(DUMP):
        real = tickets.rows(open(DUMP, errors="replace").read())[-40:]
    else:
        # Weaker input, not an absent check: the synthetic rows below still
        # exercise every branch. Said out loud rather than passed over, and NOT
        # counted as a failure - this file is in the CI lane precisely because
        # it needs no personal data, and a public runner has no dump to hold it
        # to. The local lane's four data-dependent verifiers are what fail
        # loudly when the dump is missing on this machine.
        print("  (no dump present: de-duplication ran on synthetic rows only)")
        real = []

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")
        # A fresh dump, built from the same writer under test.
        seed = [(a, d, b) for a, d, b in real] or [("Std Bank", 1767936736696, BODIES[0])]
        first = watch_sms.append_new(seed, path)
        if first != len(seed):
            print(f"  SEED: wrote {first} of {len(seed)} records into an empty dump")
            bad += 1
        again = watch_sms.append_new(seed, path)
        if again:
            print(f"  DUPLICATES: re-offering the same {len(seed)} records wrote {again}")
            bad += 1

        # A genuinely new message still gets through - the converse, without
        # which "wrote nothing" would pass this case for the wrong reason.
        fresh = [("Std Bank", 1767936736999, BODIES[5])]
        if watch_sms.append_new(fresh, path) != 1:
            print("  DEAF: a message the dump does not hold was not written")
            bad += 1
        # And an excluded shape never reaches the file at all.
        if watch_sms.append_new([("Std Bank", 1767936737000, BODIES[6])], path):
            print("  LEAK: an electricity SMS was written to the dump")
            bad += 1

        # Every record in the finished file still parses as one record.
        rows = tickets.rows(open(path, errors="replace").read())
        if len(rows) != len(seed) + 1:
            print(f"  SHAPE: file holds {len(rows)} records, expected {len(seed) + 1}")
            bad += 1
        indices = [int(m.group(1)) for m in
                   re.finditer(r"^Row: (\d+) address=", open(path).read(), re.M)]
        if indices != sorted(set(indices)):
            print(f"  INDICES: row numbers are not unique and ascending: {indices[:5]}…")
            bad += 1
    return bad


def thread_state():
    """INV-35: the catch-up state survives absence and corruption."""
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "threads.json")
        if watch_sms.read_threads(path) != set():
            print("  THREADS: a missing state file did not read as empty")
            bad += 1
        watch_sms.write_threads({2424, 17, 2424}, path)
        if watch_sms.read_threads(path) != {17, 2424}:
            print("  THREADS: ids did not survive a write/read round trip")
            bad += 1
        open(path, "w").write("{not json")
        if watch_sms.read_threads(path) != set():
            print("  THREADS: a corrupt state file did not read as empty")
            bad += 1
    return bad


def threads_are_not_forgotten():
    """LOTTO-0170, INV-35: a remembered thread survives a failed write and a
    second watcher.

    LOTTO_BREAK=thread_write_not_retried forgets that a write failed, and
    LOTTO_BREAK=threads_overwritten writes this watcher's own set alone.
    """
    brk = os.environ.get("LOTTO_BREAK")
    real_write = watch_sms.write_threads
    bad = 0

    def full_disk(ids, path=watch_sms.THREADS):
        raise OSError(28, "No space left on device")

    if brk == "threads_overwritten":
        def real_write(ids, path=watch_sms.THREADS):  # noqa: F811 - the defect
            watch_sms.paths.write_atomic(path, repr(sorted(ids)))
    try:
        with tempfile.TemporaryDirectory() as tmp:
            dump = os.path.join(tmp, "dump.txt")
            path = os.path.join(tmp, "threads.json")
            one, two = (watch_sms.Watch(dump, path) for _ in range(2))
            watch_sms.write_threads = full_disk
            try:
                one.consume(conv_msg(BODIES[0], 1700000000001, 11))
                print("  THREADS: a failed write was not raised")
                bad += 1
            except OSError:
                pass
            if brk == "thread_write_not_retried":
                one.threads_unsaved = False
            watch_sms.write_threads = real_write
            # The same thread again: already known, still not on disk.
            one.consume(conv_msg(BODIES[0], 1700000000001, 11))
            if watch_sms.read_threads(path) != {11}:
                print("  THREADS: a thread whose write failed was never saved")
                bad += 1
            two.consume(conv_msg(BODIES[0], 1700000000002, 12))
            if watch_sms.read_threads(path) != {11, 12}:
                print("  THREADS: a second watcher's write forgot the first's")
                bad += 1
    finally:
        watch_sms.write_threads = real_write
    return bad


def catch_up_targets():
    """INV-35: history is asked for exactly the threads that moved.

    The bound is the point. 543 of the phone's 2,325 threads match the filter
    (measured 2026-08-13), so a catch-up that asked all of them for 200
    messages would move a hundred thousand messages on every start. It must ask
    for the ones that moved and no others - and it must not answer "none" by
    being blind to the two shapes that need asking.
    """
    bad = 0
    water = 1_000
    # (date_ms, thread, matched)
    snapshot = [
        (2_000, 11, True),    # moved and lottery-shaped: ask
        (2_000, 12, False),   # moved, not lottery-shaped, but known: ask
        (2_000, 13, False),   # moved, not lottery-shaped, never seen: skip
        (900, 14, True),      # lottery-shaped but has not moved: skip
        (1_000, 15, True),    # exactly at the high-water mark: skip
    ]
    got = watch_sms.pull_targets(snapshot, {12, 14}, water)
    if got != {11, 12}:
        print(f"  TARGETS: asked for {sorted(got)}, expected [11, 12]")
        bad += 1
    if watch_sms.pull_targets([], {12}, water):
        print("  TARGETS: an empty snapshot still asked for history")
        bad += 1
    # A dump that holds nothing has no high-water mark, so everything lottery
    # shaped is fair game - the first-ever run must not be bounded to nothing.
    if watch_sms.pull_targets(snapshot, set(), 0) != {11, 14, 15}:
        print("  TARGETS: an empty dump did not open the catch-up up")
        bad += 1
    return bad


def watcher_lifecycle():
    """INV-36: the watcher child is spawned, observed and reaped.

    With an injected command, never the real `watch_sms.py`: that one talks to
    the phone and appends to the live dump, and a verifier must not do either.
    """
    bad = 0
    alive = supervise.SmsWatch([sys.executable, "-c", "import time; time.sleep(60)"])
    alive.start()
    if not alive.is_running():
        print("  LIFECYCLE: start() left nothing running")
        bad += 1
    if alive.died_early(timeout=1.0):
        print("  LIFECYCLE: a healthy child was reported as having died early")
        bad += 1
    child = alive.child
    alive.stop()
    if alive.is_running() or child is None or child.poll() is None:
        print("  LIFECYCLE: stop() did not reap the child")
        bad += 1

    dead = supervise.SmsWatch([sys.executable, "-c", "raise SystemExit(1)"])
    dead.start()
    if not dead.died_early(timeout=5.0):
        print("  LIFECYCLE: a child that exited at once was not reported")
        bad += 1
    dead.stop()

    if supervise.SmsWatch().command[-1] != os.path.join(supervise.HERE, "watch_sms.py"):
        print("  LIFECYCLE: the default command is not watch_sms.py")
        bad += 1
    return bad


def absent_dbus_is_named():
    """INV-36's other half: a watcher that cannot run says what it costs.

    Silence here is the project's cardinal failure arriving by a new road - no
    new tickets collected looks exactly like no new tickets won.
    """
    with tempfile.TemporaryDirectory() as tmp:
        open(os.path.join(tmp, "dbus.py"), "w").write(
            "raise ImportError('no dbus in this environment')"
        )
        # This is the ONLY case that runs the real watch_sms.py. Its data
        # folder is moved into `tmp` (paths.py's $LOTTO_DATA_DIR, LOTTO-0114),
        # so even if the dbus shadow above failed to take and a live collector
        # reached a paired phone, it would write a throwaway dump, never the
        # real one. The real dump is still measured either side, which is
        # what proves the move held.
        env = {**os.environ, "PYTHONPATH": tmp, "LOTTO_DATA_DIR": tmp}
        live = os.path.join(os.path.dirname(__file__), "..",
                            "lotto_sms_raw.txt")
        before = ((os.path.getsize(live), os.path.getmtime(live))
                  if os.path.exists(live) else None)
        done = subprocess.run(
            [sys.executable, os.path.join(os.path.dirname(__file__), "..",
                                          "watch_sms.py"), "--once"],
            capture_output=True, text=True, env=env, timeout=60,
        )
        after = ((os.path.getsize(live), os.path.getmtime(live))
                 if os.path.exists(live) else None)
        if before != after:
            print("  ABSENT DBUS: the real watcher TOUCHED the live dump - "
                  "the dbus shadow did not take")
            return 1
    said = (done.stdout + done.stderr).lower()
    if done.returncode == 0:
        print("  ABSENT DBUS: the watcher exited 0 with no way to collect anything")
        return 1
    if "cable" not in said:
        print(f"  ABSENT DBUS: the failure does not name the cost: {said.strip()[:120]}")
        return 1
    return 0


def concurrent_appends_serialise():
    """INV-38: two watchers appending at once lose nothing and collide never.

    A real race rather than a mock. N processes call append_new() on one dump
    at the same instant, each with its own messages. De-duplication is against
    the file's contents at READ time and the row index is max(existing) + 1, so
    without the lock every process that reads before any of them writes starts
    from the same index: records are lost and indices repeat. The workers
    synchronise on a barrier, because process start-up jitter alone would
    serialise them and the case would pass over a race it never ran. The
    barrier is the workers' own readiness files, not a wall-clock deadline: a
    deadline is missed by a worker that starts late on a loaded machine, which
    read as a race that never armed (LOTTO-0130).
    """
    bad = 0
    workers, per = 8, 15
    worker = (
        "import os, sys, time\n"
        f"sys.path.insert(0, {ROOT!r})\n"
        "import watch_sms\n"
        "base, path, n = int(sys.argv[1]), sys.argv[2], int(sys.argv[3])\n"
        f"msgs = [('Std Bank', 1700000000000 + base * 1000 + i, {BODIES[0]!r})\n"
        f"        for i in range({per})]\n"
        "open(path + '.ready.%d' % base, 'w').close()\n"
        # The barrier: every worker's readiness file exists. A worker never
        # released writes nothing, which the record count below reports.
        "end = time.time() + 50\n"
        "while not all(os.path.exists(path + '.ready.%d' % w) for w in range(n)):\n"
        "    if time.time() > end:\n"
        "        sys.exit(1)\n"
        "    time.sleep(0.001)\n"
        "go = time.time()\n"
        "watch_sms.append_new(msgs, path)\n"
        # Released, then finished: the parent compares the two across workers.
        "open(path + '.times.%d' % base, 'w').write('%r %r' % (go, time.time()))\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")
        running = [
            subprocess.Popen([sys.executable, "-c", worker, str(w), path,
                              str(workers)])
            for w in range(workers)
        ]
        try:
            for proc in running:
                proc.wait(timeout=60)
        finally:
            # One worker holds an exclusive flock on the sidecar, so a stuck
            # one blocks the rest and wait() raises TimeoutExpired. Without
            # this the exception escapes main(), the later cases never run, and
            # up to seven children are left alive holding a lock on a file in a
            # temp directory that is about to be deleted.
            for proc in running:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)

        # Did the race actually ARM? Every worker must be released before any
        # worker's append has finished; otherwise the appends serialised by
        # accident, every assertion below passes, and INV-38 reports green
        # having never put two writers inside append_new() at once - a silent
        # false pass, which no red run would surface.
        times = []
        for w in range(workers):
            mark = f"{path}.times.{w}"
            times.append(tuple(map(float, open(mark).read().split()))
                         if os.path.exists(mark) else None)
        raw = open(path, errors="replace").read() if os.path.exists(path) else ""

    if None in times:
        missing = [w for w, t in enumerate(times) if t is None]
        print(f"  CONCURRENT: worker(s) {missing} never finished an append")
        bad += 1
    elif sum(go < min(done for _go, done in times) for go, _done in times) < 2:
        # Two writers inside append_new() at once is the race; measured
        # 2026-12-04, all eight are released within a millisecond and an
        # append takes about half of one, so "all before any finished" is
        # stricter than the race needs and fails on a correct run.
        print("  CONCURRENT: no second worker was released before the first "
              "append finished, so the appends did not overlap - the race never armed")
        bad += 1

    records = tickets.rows(raw)
    indices = [int(m.group(1)) for m in
               re.finditer(r"^Row: (\d+) address=", raw, flags=re.M)]
    want = workers * per
    if len(records) != want:
        print(f"  CONCURRENT: {len(records)} records survived, expected {want}")
        bad += 1
    if len(set(indices)) != len(indices):
        dupes = len(indices) - len(set(indices))
        print(f"  CONCURRENT: {dupes} row index(es) collided")
        bad += 1
    if sorted(indices) != list(range(len(indices))):
        print("  CONCURRENT: row indices are not a gapless 0..n-1 run")
        bad += 1
    # Anti-vacuity: a worker that failed to start writes nothing, and a case
    # comparing zero against zero would report that as agreement.
    if not records:
        print("  CONCURRENT: nothing was written at all - the race never ran")
        bad += 1
    return bad


def lock_never_creates_the_dump():
    """INV-38: taking the lock must not bring the dump into existence.

    `serve.py::build()` keys its "no messages have been imported" notice on the
    dump's EXISTENCE, never its emptiness. So a lock taken on the dump itself -
    which means opening it, which in append mode CREATES it - would replace
    that notice with an empty results table, and "no data" would read as "did
    not win": the failure this project exists to prevent (INV-26). The lock is
    a sidecar for that reason and this case is what holds it there.
    """
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")
        if watch_sms.lock_path(path) == path:
            print("  LOCK: the lock path IS the dump path")
            bad += 1
        if watch_sms.append_new([], path):
            print("  LOCK: an empty batch reported writing something")
            bad += 1
        if os.path.exists(path):
            print("  LOCK: appending nothing CREATED the dump")
            bad += 1
        # A batch the filter rejects is the same case reached by another road.
        if watch_sms.append_new([("Std Bank", 1767936736700, BODIES[-1])], path):
            print("  LOCK: a filtered-out message was written")
            bad += 1
        if os.path.exists(path):
            print("  LOCK: a filtered-out message CREATED the dump")
            bad += 1
        # And the dump IS created once there is something to put in it.
        if not watch_sms.append_new([("Std Bank", 1767936736701, BODIES[0])],
                                    path):
            print("  LOCK: a wanted message was not written")
            bad += 1
        if not os.path.exists(path):
            print("  LOCK: a wanted message did not create the dump")
            bad += 1
    return bad


def daemon_restart_is_read():
    """INV-39: a KDE Connect restart is read as a restart.

    Measured 2026-08-15 by killing kdeconnectd under a running watcher, and the
    result splits: the HELD conversations proxy DIES (`ServiceUnknown: The name
    is not activatable`) while the signal match rule SURVIVES - 69 signals from
    the restarted daemon reached a receiver registered before the restart,
    because the rule carries an interface and a member and no sender.

    So the watcher never went deaf; it went MUTE. Live arrivals kept landing
    and everything that CALLS the phone failed, and since steady state makes no
    such call the loss was silent - a backlog that simply never arrives.

    This case covers the READING of the signal only. That the watcher then
    reconnects and re-runs its catch-up needs a live daemon and is checked by
    running it, not by a case - LOTTO-0003 §11 says so rather than implying
    coverage this file does not have.
    """
    bad = 0
    cases = [
        ("came back", (watch_sms.KDECONNECT, "", ":1.404"), "back"),
        ("went away", (watch_sms.KDECONNECT, ":1.404", ""), "gone"),
        ("replaced in place", (watch_sms.KDECONNECT, ":1.404", ":1.900"),
         "back"),
        ("a different service", ("org.kde.somethingelse", "", ":1.1"), None),
    ]
    for name, args, want in cases:
        got = watch_sms.daemon_change(*args)
        if got != want:
            print(f"  RESTART {name}: read as {got!r}, expected {want!r}")
            bad += 1
    return bad


class FakeDBusException(Exception):
    pass


class FakePhone:
    """A stand-in conversations proxy: what run() calls, counted."""

    object_path = "/modules/kdeconnect/devices/phone"

    def __init__(self, ready=True, threads=(), on_request=None):
        self.ready, self.asked = ready, 0
        self.threads = list(threads)
        self.requests = []
        self.ranges = []        # (thread, start, end) of each request
        self.on_request = on_request

    def requestAllConversationThreads(self):
        self.asked += 1
        if not self.ready:
            raise FakeDBusException(
                "org.freedesktop.DBus.Error.UnknownInterface")

    def activeConversations(self):
        return list(self.threads)

    def requestConversation(self, thread, start, end):
        self.requests.append(thread)
        self.ranges.append((thread, start, end))
        if self.on_request:
            self.on_request(thread)


def conv_msg(body, date_ms, thread, address="Std Bank", uid=0):
    """One ConversationMessage in KDE Connect's field order (watch_sms.py)."""
    return (0, body, [(address,)], date_ms, 1, 1, thread, uid, 0, [])


def deliver(receivers, signal, *args, path=None):
    """Emit one signal to every receiver run() registered for it."""
    for fn, kw in receivers.get(signal, ()):
        extra = {kw["path_keyword"]: path} if "path_keyword" in kw else {}
        fn(*args, **extra)


def _run_with_fakes(connect, drive, once=False, folder=None, now=None,
                    timeouts=None, quits=None):
    """Run the real watch_sms.run() against stand-in dbus, GLib and clock.

    Needs no phone, no KDE Connect and no dbus-python. `drive(tick, now,
    receivers)` plays the main loop: it advances `now[0]`, calls `tick()` and
    stops when it returns False, and can emit signals through `receivers`
    (signal name -> [(handler, keyword arguments)]). `timeouts`, if given,
    gets one entry per timer run() starts, and `quits` one per loop.quit(),
    so a case can count them.
    """
    import contextlib
    import io
    import types

    now = now if now is not None else [1000.0]
    receivers: dict = {}
    ticks: list = [None]
    loop_ran = [False]

    class MainLoop:
        def run(self):
            loop_ran[0] = True
            drive(lambda: ticks[0](), now, receivers)

        def quit(self):
            if quits is not None:
                quits.append(True)

    def add_signal_receiver(fn, **kw):
        receivers.setdefault(kw.get("signal_name"), []).append((fn, kw))

    def timeout_add_seconds(_n, fn):
        ticks[0] = fn
        if timeouts is not None:
            timeouts.append(fn)

    glib = types.SimpleNamespace(
        MainLoop=MainLoop, timeout_add_seconds=timeout_add_seconds)
    bus = types.SimpleNamespace(add_signal_receiver=add_signal_receiver)
    # Namespaces rather than ModuleType: the import system takes any object
    # already in sys.modules, and a namespace lets the checkers see the names.
    glib_mod = types.SimpleNamespace(DBusGMainLoop=lambda **_k: None)
    mainloop = types.SimpleNamespace(glib=glib_mod)
    fake_dbus = types.SimpleNamespace(DBusException=FakeDBusException,
                                      SessionBus=lambda: bus,
                                      mainloop=mainloop)
    repo = types.SimpleNamespace(GLib=glib)
    gi = types.SimpleNamespace(repository=repo)
    fakes: dict = {"dbus": fake_dbus, "dbus.mainloop": mainloop,
                   "dbus.mainloop.glib": glib_mod, "gi": gi,
                   "gi.repository": repo}

    saved_mods = {k: sys.modules.get(k) for k in fakes}
    saved = (watch_sms.connect, watch_sms.time)
    sys.modules.update(fakes)
    watch_sms.connect = connect
    watch_sms.time = types.SimpleNamespace(
        monotonic=lambda: now[0], time=time.time, sleep=time.sleep)
    out = io.StringIO()
    got = {"died": None, "written": None, "receivers": receivers,
           "loop_ran": False}
    try:
        with tempfile.TemporaryDirectory() as tmp, \
                contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(out):
            where = folder or tmp
            try:
                got["written"] = watch_sms.run(
                    once=once, path=os.path.join(where, "dump.txt"),
                    threads_path=os.path.join(where, "threads.json"))
            except Exception as exc:  # noqa: BLE001 - the defect under test
                got["died"] = type(exc).__name__
    finally:
        watch_sms.connect, watch_sms.time = saved
        for k, v in saved_mods.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    got["loop_ran"] = loop_ran[0]
    got["out"] = out.getvalue()
    return got


def retry_waits_a_minute_after_gone():
    """INV-39, LOTTO-0120: a daemon that went away is left alone a minute.

    The first retry after "gone" used to come 5 s later (RETRY_GRACE), and
    reaching for KDE Connect starts it, so a daemon the user stopped on
    purpose was back within seconds. LOTTO-0003 s4.8 says 60 s.
    """
    calls = []
    now = [1000.0]

    def connect():
        calls.append(now[0])
        return FakePhone()

    gone_at = []

    def drive(tick, clock, receivers):
        for _ in range(3):
            clock[0] += 2
            tick()
        gone_at.append(clock[0])
        deliver(receivers, "NameOwnerChanged", watch_sms.KDECONNECT,
                ":1.404", "")
        for _ in range(45):
            clock[0] += 2
            tick()

    got = _run_with_fakes(connect, drive, now=now)
    after = [t for t in calls if gone_at and t > gone_at[0]]
    if got["died"] or not gone_at:
        print(f"  RETRY: the run did not reach the test ({got['died']})")
        return 1
    if not after:
        print("  RETRY: KDE Connect was never reached for again after it went")
        return 1
    waited = after[0] - gone_at[0]
    if waited < watch_sms.RETRY_EVERY:
        print(f"  RETRY: reached for KDE Connect {waited:.0f}s after it went, "
              f"not {watch_sms.RETRY_EVERY:.0f}s")
        return 1
    return 0


def other_device_is_dropped():
    """LOTTO-0120: a signal from a second paired device never reaches the dump.

    The match rule has no object path, so it hears every device; the watcher
    reads only the one connect() chose, and only its messages belong here.
    """
    phone = FakePhone()
    ours = ("Played R99.00 Lotto for 1 draw(s)\nRef:VAS00000000000")
    theirs = ("Played R99.00 Powerball for 1 draw(s)\nRef:VAS00000000000")

    def drive(tick, clock, receivers):
        clock[0] += 2
        tick()
        deliver(receivers, "conversationUpdated",
                conv_msg(theirs, 1700000000001, 7),
                path="/modules/kdeconnect/devices/someone-else")
        deliver(receivers, "conversationUpdated",
                conv_msg(ours, 1700000000002, 8), path=phone.object_path)
        for _ in range(3):
            clock[0] += 2
            tick()

    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        got = _run_with_fakes(lambda: phone, drive, folder=tmp)
        dump = os.path.join(tmp, "dump.txt")
        bodies = ([b for _a, _d, b in tickets.rows(tickets.read_dump(dump))]
                  if os.path.exists(dump) else [])
    if got["died"]:
        print(f"  DEVICE: the run died ({got['died']})")
        return 1
    if theirs in bodies:
        print("  DEVICE: another device's message was written to the dump")
        bad += 1
    if ours not in bodies:
        print("  DEVICE: the paired phone's own message was not written")
        bad += 1
    return bad


def _with_find_lotto_sms(devices, use):
    """Import find_lotto_sms on a stand-in dbus, call `use(module, asked)`.

    `devices` maps each reachable id, in the daemon's order, to its
    conversation list: a list, a callable giving one, or None for a device
    with no conversations interface. `asked` collects every other method
    called. The module binds dbus at import, so it is imported afresh here
    and forgotten after.
    """
    import types

    class FakeDBusException(Exception):
        def get_dbus_name(self):
            return "org.freedesktop.DBus.Error.UnknownObject"

    asked = []

    def interface(obj, _name):
        def conversations():
            held = devices[obj]
            if held is None:
                raise FakeDBusException("no such interface")
            return held() if callable(held) else held
        return types.SimpleNamespace(
            device=obj, activeConversations=conversations,
            devices=lambda *_a: list(devices),
            requestAllConversationThreads=lambda: None,
            requestConversation=lambda *a: asked.append(a))

    bus = types.SimpleNamespace(
        get_object=lambda _name, path: path.rsplit("/", 1)[1])
    fake: dict = {"dbus": types.SimpleNamespace(
        DBusException=FakeDBusException, SessionBus=lambda: bus,
        Interface=interface)}
    saved = {k: sys.modules.pop(k, None) for k in ("dbus", "find_lotto_sms")}
    sys.modules.update(fake)
    try:
        import find_lotto_sms
        return use(find_lotto_sms, asked)
    finally:
        for k, v in saved.items():
            sys.modules.pop(k, None)
            if v is not None:
                sys.modules[k] = v


def device_with_messages_is_chosen():
    """INV-133: of several reachable devices, the one holding messages is watched.

    A tablet listed first answers with an empty list, or has no conversations
    interface at all; the phone comes after it. With nothing listed anywhere,
    a device that answers is still better than one that cannot.
    LOTTO_BREAK=first_device_only takes whichever is listed first.
    """
    one = [conv_msg("hello", 1700000000001, 7)]
    bad = 0
    for name, devices, want in (
            ("an empty tablet first", {"tablet": [], "phone": one}, "phone"),
            ("a PC first", {"pc": None, "phone": one}, "phone"),
            ("nothing listed yet", {"pc": None, "phone": []}, "phone"),
            ("no device answers", {"pc": None, "tv": None}, "pc"),
            ("one device, not ready", {"phone": None}, "phone")):
        def chosen(module, _asked):
            if os.environ.get("LOTTO_BREAK") == "first_device_only":
                every = module.device_ids
                module.device_ids = lambda bus: every(bus)[:1]
            return module.conversations_iface().device
        got = _with_find_lotto_sms(devices, chosen)
        if got != want:
            print(f"  CHOICE {name}: chose {got}, not {want}")
            bad += 1
    return bad


def inspection_reads_a_whole_list():
    """INV-88: find_lotto_sms.py never reads an empty list as the phone's answer.

    The list stays empty for longer than the quiet spell, then fills: its one
    lottery message must be printed. A list that never fills is said to be
    unread, not to hold no lottery message. It asks for no history, whose
    answers it could not receive. LOTTO_BREAK=empty_list_settles counts an
    unchanged empty list as finished.
    """
    import contextlib
    import io
    import types

    def inspect(fills_at):
        now = [0.0]
        message = conv_msg(BODIES[0], 1700000000001, 7)

        def listed():
            return [message] if now[0] >= fills_at else []

        def use(module, asked):
            def sleep(s):
                now[0] += s
            module.time = types.SimpleNamespace(monotonic=lambda: now[0],
                                                sleep=sleep)
            if os.environ.get("LOTTO_BREAK") == "empty_list_settles":
                module.settled_conversations = lambda conv: []
            out = io.StringIO()
            died = None
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                try:
                    module.main()
                except RuntimeError as exc:
                    died = str(exc)
            return out.getvalue(), died, asked
        return _with_find_lotto_sms({"phone": listed}, use)

    bad = 0
    out, died, asked = inspect(fills_at=20)
    if died or BODIES[0].splitlines()[0] not in out:
        print("  INSPECT: a list that filled after 20 s was read as empty")
        bad += 1
    if asked:
        print(f"  INSPECT: asked for history {len(asked)} time(s)")
        bad += 1
    out, died, _asked = inspect(fills_at=10**9)
    if not died or "No lottery-looking" in out:
        print("  INSPECT: an unread list was reported as holding no lottery SMS")
        bad += 1
    return bad


def torn_tail_is_not_swallowed():
    """LOTTO-0120: an append after a torn, newline-less tail stays a record.

    A torn write leaves the last record with no final newline. The next header
    then starts mid-line, rows() cannot see it, and the new message is folded
    into the torn record's body.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")
        torn = watch_sms.format_row(0, "Std Bank", 1767936736696,
                                    BODIES[0])[:-12]
        with open(path, "w", encoding="utf-8", newline="") as fh:
            fh.write(torn)
        watch_sms.append_new([("Std Bank", 1767936736697, BODIES[1])], path)
        got = tickets.rows(tickets.read_dump(path))
    if [d for _a, d, _b in got] != [1767936736696, 1767936736697]:
        print(f"  TORN: the dump reads as {len(got)} record(s), not 2 - the "
              "new message was folded into the torn one")
        return 1
    if got[1][2] != BODIES[1].strip():
        print("  TORN: the appended message's body changed")
        return 1
    return 0


def failed_append_is_undone():
    """LOTTO-0170, INV-34: an append that fails part-way leaves the dump as it was.

    A real short write: the process's file-size limit is set inside the new
    record. The half written used to read back as a second ticket once the
    retry appended the whole one. LOTTO_BREAK=append_not_undone keeps the half.
    """
    import resource

    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    real_undo = (watch_sms.os.truncate, watch_sms.os.unlink)
    first = ("Std Bank", 1767936736696, BODIES[0])
    second = ("Std Bank", 1767936736697, BODIES[1])
    bad = 0

    def fails(path, room):
        """Append `second` with only `room` more bytes allowed."""
        if os.environ.get("LOTTO_BREAK") == "append_not_undone":
            watch_sms.os.truncate = watch_sms.os.unlink = lambda *_a: None
        resource.setrlimit(resource.RLIMIT_FSIZE, (room, limits[1]))
        try:
            watch_sms.append_new([second], path)
        except OSError:
            return True
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, limits)
            watch_sms.os.truncate, watch_sms.os.unlink = real_undo
        return False

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")
        if not fails(path, 60):
            print("  UNDONE: the short write did not fail - tested nothing")
            return 1
        if os.path.exists(path):
            print("  UNDONE: a failed first append left a dump behind")
            bad += 1
            real_undo[1](path)
        watch_sms.append_new([first], path)
        before = tickets.read_dump(path)
        if not fails(path, os.path.getsize(path) + 60):
            print("  UNDONE: the short write did not fail - tested nothing")
            return bad + 1
        if tickets.read_dump(path) != before:
            print("  UNDONE: a failed append left half a record in the dump")
            bad += 1
        watch_sms.append_new([second], path)
        n = len(tickets.rows(tickets.read_dump(path)))
        if n != 2:
            print(f"  UNDONE: after the retry the dump holds {n} records, not 2")
            bad += 1
    return bad


def signal_write_failure_is_caught():
    """LOTTO-0120: a disk error on the signal path is caught and acted on.

    dbus-python swallows an exception a handler raises, so the message is lost
    with no notice. It must be caught, named by type only, and the catch-up
    re-run, which collects the message again from the phone.
    """
    body = BODIES[0]
    phone = FakePhone(threads=[conv_msg(BODIES[2], 1700000000000, 3)])
    armed = [False]
    real_append = watch_sms.append_new

    def append_new(messages, path=watch_sms.DUMP):
        if armed[0]:
            armed[0] = False
            raise OSError(28, "No space left on device")
        return real_append(messages, path)

    raised, asked_before = [], []

    def drive(tick, clock, receivers):
        # Settle discovery and let the catch-up finish into listening.
        for _ in range(int(watch_sms.QUIET) * 2):
            clock[0] += 2
            tick()
        asked_before.append(phone.asked)
        armed[0] = True
        try:
            deliver(receivers, "conversationUpdated",
                    conv_msg(body, 1700000000009, 4), path=phone.object_path)
        except OSError as exc:
            raised.append(exc)
        for _ in range(3):
            clock[0] += 2
            tick()

    watch_sms.append_new = append_new
    try:
        got = _run_with_fakes(lambda: phone, drive)
    finally:
        watch_sms.append_new = real_append
    bad = 0
    if got["died"] or not asked_before:
        print(f"  SIGNAL WRITE: the run did not reach the test ({got['died']})")
        return 1
    if raised:
        print("  SIGNAL WRITE: the disk error escaped the signal handler, "
              "which dbus-python drops with no notice")
        bad += 1
    if "OSError" not in got["out"]:
        print("  SIGNAL WRITE: the failure was not reported")
        bad += 1
    if body in got["out"]:
        print("  SIGNAL WRITE: the report quotes the message body")
        bad += 1
    if phone.asked <= asked_before[0]:
        print("  SIGNAL WRITE: no catch-up was re-run to collect it again")
        bad += 1
    return bad


def history_requests_are_paced():
    """LOTTO-0121: a first run asks for history a few threads at a time.

    With an empty dump every matching thread is asked (INV-35). All at once,
    that flooded kdeconnectd, which crashed about a minute in. --once must
    still wait until every thread has been asked and answered.
    """
    count = 20
    phone = FakePhone(threads=[conv_msg(BODIES[2], 1700000000000 + t, t)
                               for t in range(count)])
    per_tick, ended = [], []

    def drive(tick, clock, _receivers):
        for step in range(2000):
            clock[0] += 2
            before = len(phone.requests)
            more = tick()
            per_tick.append(len(phone.requests) - before)
            if more is False:
                ended.append(step)
                return

    got = _run_with_fakes(lambda: phone, drive, once=True)
    cap = getattr(watch_sms, "PULL_PER_TICK", 4)
    bad = 0
    if got["died"]:
        print(f"  PACED: the run died ({got['died']})")
        return 1
    if sorted(phone.requests) != list(range(count)):
        print(f"  PACED: asked {sorted(phone.requests)}, not each of the "
              f"{count} threads once")
        bad += 1
    if max(per_tick, default=0) > cap:
        print(f"  PACED: {max(per_tick)} history requests in one tick, more "
              f"than {cap}")
        bad += 1
    last = max((i for i, n in enumerate(per_tick) if n), default=-1)
    if not ended or ended[0] - last < watch_sms.QUIET / 2:
        print("  PACED: --once ended before the last request's quiet window")
        bad += 1
    return bad


def interrupted_catch_up_is_finished():
    """LOTTO-0170, INV-160: history a cut-short catch-up still owed is asked for.

    The snapshot appends every thread's newest message before the history
    underneath is asked for, so the dump's newest record cannot say how far
    the catch-up got. Interrupted by KDE Connect going away, and again by the
    process ending, the next one must ask for every thread; once complete, no
    thread is asked again. LOTTO_BREAK=mark_is_dump_newest forgets the mark.
    """
    count = 8
    threads = [conv_msg(BODIES[2], 1700000000000 + t, t) for t in range(count)]
    every = list(range(count))
    saved = (watch_sms.read_caught_up, watch_sms.write_caught_up)
    if os.environ.get("LOTTO_BREAK") == "mark_is_dump_newest":
        watch_sms.read_caught_up = lambda path=None: None
        watch_sms.write_caught_up = lambda date_ms, path=None: None

    def round_of(folder, drive):
        phone = FakePhone(threads=threads)
        got = _run_with_fakes(lambda: phone, drive, folder=folder)
        return got, phone.requests

    def ticks(tick, clock, n):
        for _ in range(n):
            clock[0] += 2
            if tick() is False:
                return

    def part_way(tick, clock, _receivers, phone_box):
        # Up to the first few requests, and no further.
        for _ in range(200):
            if not phone_box[0].requests:
                ticks(tick, clock, 1)

    bad = 0
    try:
        with tempfile.TemporaryDirectory() as tmp:
            # KDE Connect goes away part-way; the retry asks for every thread.
            box = [FakePhone(threads=threads)]

            def gone(tick, clock, receivers):
                part_way(tick, clock, receivers, box)
                deliver(receivers, "NameOwnerChanged", watch_sms.KDECONNECT,
                        ":1.1", "")
                box[0].requests.clear()
                clock[0] += watch_sms.RETRY_EVERY
                part_way(tick, clock, receivers, box)

            got = _run_with_fakes(lambda: box[0], gone, folder=tmp)
            if got["died"] or not box[0].requests:
                print(f"  INTERRUPTED: no history asked after KDE Connect came "
                      f"back ({got['died']})")
                bad += 1
            # That run ended part-way too. A new process starts over.
            got, asked = round_of(tmp, lambda t, c, _r: ticks(t, c, 200))
            if got["died"] or sorted(asked) != every:
                print(f"  INTERRUPTED: a new run asked {sorted(asked)}, not "
                      f"all {count} threads ({got['died']})")
                bad += 1
            # That one completed: nothing has moved, so nothing is asked.
            got, asked = round_of(tmp, lambda t, c, _r: ticks(t, c, 200))
            if asked:
                print(f"  INTERRUPTED: asked {sorted(asked)} again after a "
                      "complete catch-up")
                bad += 1
            # The dump deleted: collect it all again, past a high mark.
            os.unlink(os.path.join(tmp, "dump.txt"))
            got, asked = round_of(tmp, lambda t, c, _r: ticks(t, c, 200))
            if sorted(asked) != every:
                print(f"  INTERRUPTED: with the dump gone, asked {sorted(asked)}")
                bad += 1
        with tempfile.TemporaryDirectory() as tmp:
            # An install from before the mark: bounded by the dump's newest.
            path = os.path.join(tmp, "dump.txt")
            watch_sms.append_new([("Std Bank", 1700000000005, BODIES[0])], path)
            got, asked = round_of(tmp, lambda t, c, _r: ticks(t, c, 200))
            if sorted(asked) != [6, 7]:
                print(f"  INTERRUPTED: with no saved mark, asked {sorted(asked)}, "
                      "not only the threads newer than the dump")
                bad += 1
            for text in ("{not json", '"x"', "-4", "true"):
                with open(watch_sms.caught_up_path(path), "w") as fh:
                    fh.write(text)
                if saved[0](path) is not None:
                    print(f"  MARK: {text!r} was read as a mark")
                    bad += 1
    finally:
        watch_sms.read_caught_up, watch_sms.write_caught_up = saved
    return bad


def long_thread_is_read_to_its_end():
    """INV-190: a thread longer than one request is asked for range by range.

    The phone's side is KDE Connect's: newest first, nothing from `end` on. A
    ticket below the first range must reach the dump, on a first run and from a
    saved mark, and no range is asked past the mark, past the thread's end or
    before the one above it was answered.
    LOTTO_BREAK=first_range_only asks once, as if every answer were short.
    """
    newest = 1700000000000
    page = 200      # written out: watch_sms.HISTORY_PAGE is under test
    real = watch_sms.Watch.note_history
    if os.environ.get("LOTTO_BREAK") == "first_range_only":
        watch_sms.Watch.note_history = (
            lambda self, thread, uid, date_ms: None)

    def ask(length, mark):
        """-> (the ranges asked, whether the thread's oldest ticket came)."""
        # Index 0 is the newest. Only the oldest and the newest are tickets.
        held = [conv_msg(BODIES[9], newest - i, 5, uid=1000 + i)
                for i in range(length)]
        held[0] = conv_msg(BODIES[2], newest, 5, uid=1000)
        held[-1] = conv_msg(BODIES[0], newest - length + 1, 5,
                            uid=1000 + length - 1)
        phone = FakePhone(threads=[held[0]])
        box: list = []

        def answer(_thread):
            _t, start, end = phone.ranges[-1]
            for msg in held[start:end]:
                deliver(box[0], "conversationUpdated", msg,
                        path=phone.object_path)

        phone.on_request = answer

        def drive(tick, clock, receivers):
            box.append(receivers)
            for _ in range(500):
                clock[0] += 2
                if tick() is False:
                    return

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "dump.txt")
            if mark:
                watch_sms.append_new([("Std Bank", mark, BODIES[1])], path)
            got = _run_with_fakes(lambda: phone, drive, once=True, folder=tmp)
            dates = {d for _a, d, _b in tickets.rows(tickets.read_dump(path))}
            saved = watch_sms.read_caught_up(path)
        if got["died"] or saved != newest:
            print(f"  LONG THREAD: the run did not complete ({got['died']}, "
                  f"mark {saved})")
        return [r[1:] for r in phone.ranges], newest - length + 1 in dates

    bad = 0
    first, second, third = (0, page), (page, 2 * page), (2 * page, 3 * page)
    try:
        for name, length, mark, ranges, oldest_in in (
            ("a first run", 450, 0, [first, second, third], True),
            ("short", 199, 0, [first], True),
            ("an exact page", 200, 0, [first, second], True),
            ("a mark in the first range", 450, newest - 150, [first], False),
            ("a mark in the second", 450, newest - 250, [first, second], False),
        ):
            got = ask(length, mark)
            if got != (ranges, oldest_in):
                print(f"  LONG THREAD {name}: asked {got[0]}, oldest ticket "
                      f"{'in' if got[1] else 'not in'} the dump; want {ranges}, "
                      f"{'in' if oldest_in else 'not in'}")
                bad += 1
    finally:
        watch_sms.Watch.note_history = real
    return bad


def once_says_the_list_was_cut():
    """INV-88: --once fails when the phone's list was still growing at the cap.

    It used to print a count and exit 0. The listening form says it instead.
    LOTTO_BREAK=cut_list_is_whole calls every list whole.
    """
    phone = FakePhone(threads=[conv_msg(BODIES[2], 1700000000000, 0)])

    def drive(tick, clock, _receivers):
        for step in range(3000):
            clock[0] += 2
            if clock[0] < 1000 + watch_sms.CATCHUP_CAP + 10:
                phone.threads.append(conv_msg(BODIES[9], 1600000000000 + step,
                                              step + 1))
            if tick() is False:
                return

    quiet = watch_sms.QUIET
    if os.environ.get("LOTTO_BREAK") == "cut_list_is_whole":
        watch_sms.QUIET = 0
    try:
        once = _run_with_fakes(lambda: phone, drive, once=True)
        # The same phone, now with a list that has stopped growing.
        steady = FakePhone(threads=phone.threads)
        fine = _run_with_fakes(lambda: steady, drive, once=True)
        del phone.threads[1:]
        live = _run_with_fakes(lambda: phone, drive)
    finally:
        watch_sms.QUIET = quiet
    bad = 0
    if once["died"] != "RuntimeError":
        print(f"  CUT LIST: --once ended as if complete ({once['died']})")
        bad += 1
    if fine["died"]:
        print(f"  CUT LIST: --once failed on a whole list ({fine['died']})")
        bad += 1
    if live["died"] or "still growing" not in live["out"]:
        print(f"  CUT LIST: the listening form did not say so ({live['died']})")
        bad += 1
    return bad


def unwritable_output_stops_nothing():
    """INV-39: a line the watcher cannot print never ends its timer.

    Standard output that refuses every line, as on a full disk, while KDE
    Connect goes away and comes back. The catch-up must still run to its end
    and the message must reach the dump. LOTTO_BREAK=print_raises lets the
    error out.
    """
    import types

    real = watch_sms.say
    if os.environ.get("LOTTO_BREAK") == "print_raises":
        watch_sms.say = lambda text, stream=None: print(
            text, file=stream or watch_sms.sys.stdout, flush=True)
    phones = []
    ended = []

    def connect():
        phones.append(FakePhone(threads=[conv_msg(BODIES[2], 1700000000000, 5)]))
        if len(phones) == 1:
            raise FakeDBusException("not yet")
        return phones[-1]

    def refuse(_text):
        raise OSError(28, "No space left on device")

    full = types.SimpleNamespace(write=refuse, flush=lambda: None)
    real_sys = watch_sms.sys

    def drive(tick, clock, _receivers):
        for _ in range(200):
            clock[0] += 2
            if tick() is False:     # raising here is GLib dropping the timer
                ended.append(True)
                return

    with tempfile.TemporaryDirectory() as tmp:
        watch_sms.sys = types.SimpleNamespace(stdout=full, stderr=full)
        try:
            got = _run_with_fakes(connect, drive, folder=tmp)
        finally:
            watch_sms.sys, watch_sms.say = real_sys, real
        path = os.path.join(tmp, "dump.txt")
        n = len(tickets.rows(tickets.read_dump(path))) if os.path.exists(path) else 0
    if got["died"] or not ended or n != 1:
        print(f"  UNWRITABLE: the watcher ended with {got['died']}, "
              f"{n} message(s) written, listening: {bool(ended)}")
        return 1
    return 0


def append_is_on_disk_before_the_mark():
    """INV-160: the dump is synced before the caught-up mark is saved.

    A power cut must not keep the mark and lose the messages it speaks for.
    LOTTO_BREAK=append_not_synced skips the append's own sync.
    """
    events = []
    real_sync, real_mark = watch_sms.os.fsync, watch_sms.write_caught_up
    skip = os.environ.get("LOTTO_BREAK") == "append_not_synced"

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")

        def sync(fd):
            real_sync(fd)
            if not skip and os.path.exists(path) and os.path.samestat(
                    os.fstat(fd), os.stat(path)):
                events.append(("synced", os.path.getsize(path)))

        def mark(date_ms, path=path):
            events.append(("mark", date_ms))
            real_mark(date_ms, path)

        phone = FakePhone(threads=[conv_msg(BODIES[2], 1700000000000, 5)])

        def drive(tick, clock, _receivers):
            for _ in range(200):
                clock[0] += 2
                if tick() is False:
                    return

        watch_sms.os.fsync, watch_sms.write_caught_up = sync, mark
        try:
            got = _run_with_fakes(lambda: phone, drive, once=True, folder=tmp)
        finally:
            watch_sms.os.fsync, watch_sms.write_caught_up = real_sync, real_mark
        size = os.path.getsize(path) if os.path.exists(path) else 0
    last = events.index(("mark", 1700000000000)) \
        if ("mark", 1700000000000) in events else -1
    if got["died"] or last < 0 or ("synced", size) not in events[:last]:
        print(f"  SYNC: the mark was saved with the dump not synced ({events}, "
              f"{size} bytes, {got['died']})")
        return 1
    return 0


def failing_disk_is_retried_slowly():
    """LOTTO-0170, INV-133: a disk that keeps failing is retried once a minute.

    Each retry makes the phone send its whole conversation list again. --once
    must give up rather than retry for ever. LOTTO_BREAK=failure_not_spaced
    takes the minute away.
    """
    snap = [conv_msg(BODIES[2], 1700000000000, 3)]
    minute = watch_sms.RETRY_EVERY
    real_append, real_high = watch_sms.append_new, watch_sms.high_water

    def no_space(*_args):
        raise OSError(28, "No space left on device")

    def tries(once, seconds, live=False):
        phone, ended = FakePhone(threads=snap), []

        def drive(tick, clock, receivers):
            for _ in range(int(seconds / 2)):
                clock[0] += 2
                if tick() is False:
                    ended.append(clock[0])
                    return
                if live:
                    deliver(receivers, "conversationUpdated", snap[0],
                            path=phone.object_path)

        got = _run_with_fakes(lambda: phone, drive, once=once)
        return phone.asked, ended, got

    bad = 0
    if os.environ.get("LOTTO_BREAK") == "failure_not_spaced":
        watch_sms.RETRY_EVERY = 0.0
    try:
        watch_sms.append_new = no_space
        for live in (False, True):
            asked, _ended, got = tries(False, 600, live)
            if got["died"] or not 2 <= asked <= 600 / minute + 1:
                print(f"  FAILING DISK: {asked} catch-ups in ten minutes "
                      f"(live messages: {live}, {got['died']})")
                bad += 1
        asked, ended, got = tries(True, 3 * watch_sms.CATCHUP_CAP)
        if not ended or got["died"] != "RuntimeError":
            print(f"  FAILING DISK: --once never gave up ({got['died']})")
            bad += 1
        watch_sms.append_new = real_append
        watch_sms.high_water = no_space
        asked, _ended, got = tries(False, 600)
        if got["died"] or not 2 <= asked <= 600 / minute + 1:
            print(f"  FAILING DISK: {asked} catch-ups in ten minutes when the "
                  f"dump cannot be read ({got['died']})")
            bad += 1
        if "OSError" not in got["out"]:
            print("  FAILING DISK: a dump that cannot be read was not reported")
            bad += 1
    finally:
        watch_sms.append_new, watch_sms.high_water = real_append, real_high
        watch_sms.RETRY_EVERY = minute
    return bad


def stop_signal_writes_what_is_held():
    """LOTTO-0170, INV-160: SIGTERM leaves the loop, so held replies are written.

    The tray stops the watcher with SIGTERM, whose default ends the process
    before run()'s last flush. LOTTO_BREAK=sigterm_kills installs no handler.
    """
    import signal
    import types

    phone = FakePhone(threads=[conv_msg(BODIES[2], 1700000009999, 5)])
    quits, handled = [], []

    def drive(tick, clock, receivers):
        for _ in range(200):
            if not phone.requests:
                clock[0] += 2
                tick()
        deliver(receivers, "conversationUpdated",
                conv_msg(BODIES[0], 1700000000001, 5), path=phone.object_path)
        # Sent only once it is known to be handled: the default would end
        # this verifier.
        handled.append(callable(signal.getsignal(signal.SIGTERM)))
        if handled[0]:
            os.kill(os.getpid(), signal.SIGTERM)

    bad = 0
    before = signal.getsignal(signal.SIGTERM)
    real_signal = watch_sms.signal
    if os.environ.get("LOTTO_BREAK") == "sigterm_kills":
        watch_sms.signal = types.SimpleNamespace(
            SIGTERM=signal.SIGTERM, signal=lambda *_a: None)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            got = _run_with_fakes(lambda: phone, drive, folder=tmp, quits=quits)
            dates = [d for _a, d, _b in tickets.rows(tickets.read_dump(
                os.path.join(tmp, "dump.txt")))]
    finally:
        watch_sms.signal = real_signal
    if got["died"] or handled != [True] or not quits:
        print(f"  SIGTERM: it does not leave the loop ({got['died']})")
        bad += 1
    if 1700000000001 not in dates:
        print("  SIGTERM: a reply still held was not written")
        bad += 1
    if signal.getsignal(signal.SIGTERM) != before:
        print("  SIGTERM: run() left its handler installed")
        bad += 1
    return bad


def idle_watcher_stops_its_timer():
    """LOTTO-0134: a listening watcher runs no timer, and a reconnect re-arms it.

    Once caught up, a live signal writes at once, so the two-second tick has
    nothing to do. It must stop (return False, which GLib reads as "remove
    me"), and both ways back to work must start one again: KDE Connect going
    away, and a failed write on the signal path.
    """
    phone = FakePhone(threads=[conv_msg(BODIES[2], 1700000000000, 3)])
    timeouts, stopped, armed = [], [], []
    real_append = watch_sms.append_new
    fail = [False]

    def append_new(messages, path=watch_sms.DUMP):
        if fail[0]:
            fail[0] = False
            raise OSError(28, "No space left on device")
        return real_append(messages, path)

    def until_stopped(tick, clock):
        for _ in range(200):
            clock[0] += getattr(watch_sms, "TICK_S", 2)
            if tick() is False:
                return True
        return False

    def drive(tick, clock, receivers):
        stopped.append(until_stopped(tick, clock))
        before = len(timeouts)
        deliver(receivers, "NameOwnerChanged", watch_sms.KDECONNECT,
                ":1.1", "")
        armed.append(len(timeouts) > before)
        # Back, caught up, and idle again; then a write fails.
        clock[0] += watch_sms.RETRY_EVERY
        stopped.append(until_stopped(tick, clock))
        before = len(timeouts)
        fail[0] = True
        deliver(receivers, "conversationUpdated",
                conv_msg(BODIES[0], 1700000000009, 4), path=phone.object_path)
        armed.append(len(timeouts) > before)

    watch_sms.append_new = append_new
    try:
        got = _run_with_fakes(lambda: phone, drive, timeouts=timeouts)
    finally:
        watch_sms.append_new = real_append
    if got["died"] or len(armed) < 2:
        print(f"  IDLE: the run did not reach the test ({got['died']})")
        return 1
    bad = 0
    if not all(stopped):
        print("  IDLE: the tick kept running after the catch-up "
              f"(stopped per round: {stopped})")
        bad += 1
    if not armed[0]:
        print("  IDLE: KDE Connect going away started no timer to reconnect")
        bad += 1
    if not armed[1]:
        print("  IDLE: a failed signal-path write started no timer to "
              "catch up again")
        bad += 1
    return bad


def history_replies_read_the_dump_once():
    """LOTTO-0121: a 200-message history reply is written in one pass.

    Each reply arrives as its own signal, and each used to re-read and
    re-parse the whole dump. The dump written must be the same either way.
    """
    replies = [conv_msg(BODIES[0], 1700000001000 + i, 5) for i in range(200)]
    snap = conv_msg(BODIES[2], 1700000009999, 5)
    phone = FakePhone(threads=[snap])
    receivers_box: list = []

    def answer(_thread):
        for msg in replies:
            deliver(receivers_box[0], "conversationUpdated", msg,
                    path=phone.object_path)

    phone.on_request = answer

    def drive(tick, clock, receivers):
        receivers_box.append(receivers)
        for _ in range(500):
            clock[0] += 2
            if tick() is False:
                return

    reads = [0]
    real_read = tickets.read_dump

    def counted(path="lotto_sms_raw.txt"):
        reads[0] += 1
        return real_read(path)

    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        tickets.read_dump = counted
        try:
            got = _run_with_fakes(lambda: phone, drive, once=True, folder=tmp)
        finally:
            tickets.read_dump = real_read
        with open(os.path.join(tmp, "dump.txt"), "rb") as fh:
            written = fh.read()
        ref = os.path.join(tmp, "ref.txt")
        watch_sms.append_new([watch_sms.decode(snap)[:3]], ref)
        watch_sms.append_new([watch_sms.decode(m)[:3] for m in replies], ref)
        with open(ref, "rb") as fh:
            expected = fh.read()
    if got["died"] or phone.requests != [5]:
        print(f"  ONE PASS: the run did not ask for the thread "
              f"({got['died']}, {phone.requests})")
        return 1
    if reads[0] > 5:
        print(f"  ONE PASS: {reads[0]} dump reads for one 200-message reply")
        bad += 1
    if written != expected:
        print("  ONE PASS: the dump differs from writing the same messages "
              "in one append")
        bad += 1
    return bad


def not_ready_at_start_is_waited_for():
    """INV-39: a daemon not ready at START is waited for, not a crash.

    Seen 2026-11-06 at boot (LOTTO-0097): the device object existed but its
    conversations plugin had not loaded, so connect() - which only builds a
    proxy and calls nothing - succeeded, and the FIRST real call raised
    `UnknownInterface`. That call was outside every retry guard, so the error
    left run() and the watcher stopped for the whole session.

    Drives the real run() through _run_with_fakes(). The first phone handle
    fails its first call; every later one answers. The watcher must survive
    that and reach for KDE Connect again.
    """
    handed = []

    def connect():
        handed.append(FakePhone(ready=bool(handed)))
        return handed[-1]

    def drive(tick, now, _receivers):
        for _ in range(5):
            now[0] += watch_sms.RETRY_EVERY + 1
            if tick() is False:
                break

    got = _run_with_fakes(connect, drive)

    bad = 0
    # Anti-vacuity: the fault was actually injected and fired.
    if not handed or handed[0].asked != 1:
        print("  NOT READY: the not-ready phone was never called - the case "
              "tested nothing")
        return 1
    if got["died"]:
        print(f"  NOT READY: the watcher stopped at start ({got['died']}) "
              "instead of waiting for KDE Connect")
        bad += 1
    if not got["loop_ran"]:
        print("  NOT READY: the watcher never started listening")
        bad += 1
    if not any(p.ready and p.asked for p in handed[1:]):
        print(f"  NOT READY: KDE Connect was never reached for again "
              f"({len(handed)} attempt(s))")
        bad += 1
    return bad


def empty_list_is_not_finished():
    """INV-88: a conversation list still empty has not finished filling.

    Measured 2026-11-02: on a phone holding thousands of conversations the list
    stayed empty for the first seconds after the request, then grew for ten
    minutes. "Unchanged for QUIET seconds" read those seconds as the end, and
    --once reported "0 threads ... 0 written" and exited 0.
    """
    bad = 0
    long_still = int(watch_sms.QUIET)  # comfortably past the quiet window
    cap = watch_sms.CATCHUP_CAP
    for name, args, want in (
        ("empty and quiet, just started", (0, long_still, 10.0), False),
        ("empty past the cap: stop waiting", (0, long_still, cap + 1), True),
        ("filled and quiet", (2371, long_still, 600.0), True),
        ("still growing", (900, 0, 300.0), False),
        ("growing past the cap", (900, 0, cap + 1), True),
    ):
        got = watch_sms.discovery_settled(*args)
        if got != want:
            print(f"  SETTLED {name}: {got}, expected {want}")
            bad += 1
    return bad


def run_state_is_complete():
    """LOTTO-0137: every field run() reads is set when its state is made.

    run()'s state was a dict whose literal lacked started, water and known;
    only begin_catchup() added them, so a read on any other path raised
    KeyError. The fields read are scraped from run()'s source, so a new one
    is checked the day it is added.
    """
    import inspect

    read = set(re.findall(r"\bstate\.(\w+)", inspect.getsource(watch_sms.run)))
    # Anti-vacuity: a scrape that finds nothing passes every check below.
    if len(read) < 5:
        print(f"  STATE: scraped only {sorted(read)} from run()")
        return 1
    bad = 0
    for conv in (None, object()):
        fresh = watch_sms.RunState(conv)
        missing = sorted(n for n in read if not hasattr(fresh, n))
        if missing:
            print(f"  STATE: a fresh state (conv={conv!r}) lacks {missing}")
            bad += 1
    return bad


def notice_names_a_live_action():
    """INV-37: the new-ticket notice names something the user can click.

    The stopped-server branch used to say *Refresh results now*, and
    `tray.sync()` DISABLES that item while the server is stopped - so the one
    instruction the user was given pointed at a greyed-out menu entry
    (LOTTO-0007 (k)).

    Which items are disabled in that state is read out of tray.py rather than
    repeated here, so re-enabling one, or renaming it, moves this case with it
    instead of leaving the notice quietly wrong again. A scrape by regex over
    the whole file, so it is not anchored to any position in it. tray.py
    names each label once as a *_LABEL constant (LOTTO-0140); an item's
    labels are the constants its addAction(), setText() and _begin() calls
    name, and any literal they still quote.
    """
    bad = 0
    src = open(os.path.join(ROOT, "tray.py"), errors="replace").read()
    named = dict(re.findall(r'^(\w+_LABEL)\s*=\s*"([^"]+)"', src, flags=re.M))

    label_of = {}
    for pattern in (r"self\.(act_\w+)\s*=\s*menu\.addAction\((.*?)\)",
                    r"self\.(act_\w+)\.setText\((.*?)\)",
                    r"self\._begin\(self\.(act_\w+),(.*?)\)"):
        for var, call in re.findall(pattern, src, flags=re.S):
            labs = label_of.setdefault(var, set())
            labs.update(re.findall(r'"([^"]+)"', call))
            labs.update(named[n] for n in re.findall(r"\b\w+_LABEL\b", call)
                        if n in named)
    # Everything gated on the server running is unavailable while it is not.
    gated = set(re.findall(r"self\.(act_\w+)\.setEnabled\(on\)", src))
    dead = {lab for var in gated for lab in label_of.get(var, ())}
    live = {lab for var, labs in label_of.items() if var not in gated
            for lab in labs}

    stopped = supervise.new_ticket_notice(False, False)
    for lab in sorted(dead):
        if lab in stopped:
            print(f"  NOTICE: the stopped-server notice names {lab!r}, "
                  "which that state disables")
            bad += 1
    if not any(lab in stopped for lab in live):
        print(f"  NOTICE: it names no available menu item at all: {stopped!r}")
        bad += 1
    # Three states, three sentences: a refresh that is running, one that will
    # not run, and one about to start must not collapse into one string.
    said = {supervise.new_ticket_notice(True, False),
            supervise.new_ticket_notice(True, True),
            stopped}
    if len(said) != 3:
        print(f"  NOTICE: {3 - len(said)} state(s) share a sentence")
        bad += 1
    # Anti-vacuity: read nothing out of tray.py and every check above passes.
    if not dead or not live:
        print(f"  NOTICE: scraped {len(dead)} disabled and {len(live)} live "
              "labels - the check passed over nothing")
        bad += 1
    return bad


def android_import():
    """INV-129: the phone's import writes through append_new() and wanted().

    One wanted row, one EXCLUDE row and the wanted row again: one record
    written, and a second call writes nothing. This file has no --break flag,
    so its red test is LOTTO_BREAK=import_own_writer, which swaps in a writer
    of the phone's own that skips the filter. LOTTO_BREAK=since_newest_kept is
    since_ms()'s: it forgets the newest row read.
    """
    import android_entry

    bad = 0
    real_dump = watch_sms.DUMP
    with tempfile.TemporaryDirectory() as tmp:
        watch_sms.DUMP = os.path.join(tmp, "dump.txt")
        real_import = android_entry.import_messages
        if os.environ.get("LOTTO_BREAK") == "import_own_writer":
            def own_writer(rows):
                with open(watch_sms.DUMP, "a", encoding="utf-8") as fh:
                    for i, (a, d, b) in enumerate(rows):
                        fh.write(watch_sms.format_row(i, a, d, b))
                return len(rows)
            android_entry.import_messages = own_writer
        try:
            rows = [("Std Bank", 1767936736696, BODIES[0]),
                    ("Std Bank", 1767936736697, BODIES[6]),  # EXCLUDE: kWh
                    ("Std Bank", 1767936736696, BODIES[0])]
            first = android_entry.import_messages(rows)
            if first != 1:
                print(f"  WROTE: the first import wrote {first} of 1 wanted row")
                bad += 1
            written = tickets.rows(open(watch_sms.DUMP, errors="replace").read())
            if [b for _a, _d, b in written if not watch_sms.wanted(b)]:
                print("  LEAK: the phone's import wrote a row wanted() refuses")
                bad += 1
            again = android_entry.import_messages(rows)
            if again:
                print(f"  DUPLICATES: importing the same rows again wrote {again}")
                bad += 1
            # The newest row READ, not the newest kept: row two is newer and
            # refused, and asking from the kept one would read it again and
            # again. A row dated ahead of now moves nothing (LOTTO-0151).
            ahead = int(time.time() * 1000) + 30 * android_entry.DAY_MS
            android_entry.import_messages([("Std Bank", ahead, BODIES[6])])
            if os.environ.get("LOTTO_BREAK") == "since_newest_kept":
                android_entry._read_to = 0
            since = android_entry.since_ms()
            if since != 1767936736697 - android_entry.DAY_MS:
                print(f"  SINCE: since_ms() is {since}, not a day before the newest read")
                bad += 1
            # A clock set right after a message was read by a fast one.
            android_entry._read_to = ahead
            since = android_entry.since_ms()
            if since != 1767936736696 - android_entry.DAY_MS:
                print(f"  SINCE: a new process asks from {since}, not the dump's newest")
                bad += 1
        finally:
            android_entry.import_messages = real_import
            android_entry._read_to = 0
            watch_sms.DUMP = real_dump
    return bad


def android_import_failure():
    """INV-181: an import the disk refuses is reported, and read again later.

    append_new() raises as it does on a full disk. import_messages() answers
    IMPORT_FAILED, so the page still opens and the evening check still runs, and
    the next import asks the inbox for the same rows.
    LOTTO_BREAK=import_failure_escapes lets the error out.
    """
    import contextlib
    import io

    import android_entry

    bad = 0
    real = (watch_sms.DUMP, watch_sms.append_new, android_entry.import_messages)
    rows = [("Std Bank", 1767936736696, BODIES[0])]

    def disk_full(messages, path=""):
        raise OSError(28, "No space left on device", path)

    with tempfile.TemporaryDirectory() as tmp:
        watch_sms.DUMP = os.path.join(tmp, "dump.txt")
        if os.environ.get("LOTTO_BREAK") == "import_failure_escapes":
            android_entry.import_messages = lambda rows: disk_full(rows)
        android_entry._read_to = 0
        said = io.StringIO()
        try:
            watch_sms.append_new = disk_full
            try:
                with contextlib.redirect_stdout(said):
                    got = android_entry.import_messages(rows)
            except OSError:
                print("  IMPORT: a full disk raised, so the app closes on every open")
                return 1
            if got != android_entry.IMPORT_FAILED or android_entry.IMPORT_FAILED >= 0:
                print(f"  IMPORT: a failed import answered {got}")
                bad += 1
            if tmp in said.getvalue() or "OSError" not in said.getvalue():
                print("  IMPORT: the failure is not logged by its type alone")
                bad += 1
            if android_entry.since_ms() != 0:
                print("  IMPORT: rows that were not kept will not be asked for again")
                bad += 1
            watch_sms.append_new = real[1]
            if android_entry.import_messages(rows) != 1:
                print("  IMPORT: the next import did not write the row")
                bad += 1
        finally:
            watch_sms.DUMP, watch_sms.append_new, android_entry.import_messages = real
            android_entry._read_to, android_entry._unread = 0, False
    return bad


IMPORT_ADB = os.path.join(ROOT, "tools", "import_adb.py")


def _import_adb(stream, path, patch=None):
    """Run the bulk importer as the README does, on `stream` (bytes).

    `patch` is a red test's defect: a statement run on the imported module.
    """
    cmd = [sys.executable, IMPORT_ADB, path]
    if patch:
        cmd = [sys.executable, "-c",
               f"import sys; sys.path.insert(0, {os.path.dirname(IMPORT_ADB)!r})\n"
               f"import import_adb\n{patch}\n"
               "sys.exit(import_adb.main(sys.argv[1:]))", path]
    return subprocess.run(cmd, input=stream, capture_output=True, timeout=30)


def adb_import_carries_records_over():
    """LOTTO-0170, INV-161: a record only the old dump holds survives an import.

    A cable pulled part-way, and a message deleted from the phone, both send a
    usable stream that lacks records the dump holds.
    LOTTO_BREAK=import_replaces writes the stream alone.
    """
    patch = None
    if os.environ.get("LOTTO_BREAK") == "import_replaces":
        patch = "import_adb.merged = lambda text, old: (text, 0)"
    base = 1767936736000
    msgs = [("Std Bank", base + i, BODIES[i % 3]) for i in range(10)]

    def stream(chosen):
        return "".join(watch_sms.format_row(i, *m) for i, m in enumerate(chosen))

    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")

        def check(name, sent, want, want_rc=0, said=None):
            """Import `sent`; the dump must then hold exactly `want`."""
            got = _import_adb(sent.encode(), path, patch)
            raw = tickets.read_dump(path)
            held = sorted((d, b) for _a, d, b in tickets.rows(raw))
            indices = [int(m.group(1)) for m in tickets.BOUNDARY.finditer(raw)]
            err = got.stderr.decode()
            if got.returncode != want_rc:
                print(f"  CARRY {name}: exited {got.returncode}, not {want_rc}")
                return 1
            if held != sorted((d, b.strip()) for _a, d, b in want):
                print(f"  CARRY {name}: the dump holds {len(held)} records, "
                      f"not the {len(want)} expected")
                return 1
            if want_rc == 0 and indices != list(range(len(want))):
                print(f"  CARRY {name}: the row numbers are {indices}")
                return 1
            if said is not None and (f"kept {said} saved" in err) != bool(said):
                print(f"  CARRY {name}: it did not say {said} were kept: {err!r}")
                return 1
            return 0

        # The dump as the watcher wrote it, its last line torn off.
        watch_sms.append_new(msgs, path)
        with open(path, "rb+") as fh:
            fh.truncate(os.path.getsize(path) - 1)
        fresh = ("Std Bank", base + 99, BODIES[0])
        whole = msgs + [fresh]
        bad += check("short stream", stream([fresh, *msgs[:2]]), whole, said=8)
        bad += check("same stream again", stream([fresh, *msgs[:2]]), whole,
                     said=8)
        bad += check("full stream", stream(whole), whole, said=0)
        # Cut between two lines of the last message: the whole copy stays.
        cut = stream(msgs[:4])
        cut = cut[:cut.rindex("\n", 0, -1) + 1]
        bad += check("cut between lines", cut, whole)
        # Cut inside a line: refused, nothing written.
        bad += check("cut inside a line", stream(msgs[:4])[:-9], whole, 3)
        # A record rows() cannot read is carried as it stands.
        odd = "Row: 11 address=Bank, Std, date=5, body=Played Lotto\n"
        with open(path, "a", encoding="utf-8", newline="") as fh:
            fh.write(odd)
        _import_adb(stream(msgs[:2]).encode(), path, patch)
        if odd.split("address=")[1] not in tickets.read_dump(path):
            print("  CARRY: a record the reader cannot read was dropped")
            bad += 1
    return bad


def adb_import_writes_a_message_once():
    """INV-161: one message is one record, however the phone or a cut sent it.

    A stream cut between two lines of its last message is accepted, and the
    short copy stored; the next import must put the whole message in its place.
    A message the phone holds twice is written once. Two messages of one
    moment that only begin alike are two purchases, and both stay.
    LOTTO_BREAK=cut_copy_kept keeps the short copy, repeats_kept writes a first
    stream as it came, and cut_by_letters drops the purchase that begins alike.
    """
    patch = {
        "cut_copy_kept": "import_adb.cut_short = lambda part, whole: False",
        "repeats_kept": ("import_adb.merged = lambda text, old, real="
                         "import_adb.merged: real(text, old) if old else (text, 0)"),
        "cut_by_letters": ("import_adb.cut_short = lambda part, whole: "
                           "part != whole and whole.startswith(part)"),
    }.get(os.environ.get("LOTTO_BREAK", ""))
    when = 1767936736000
    first = ("Std Bank", when, BODIES[0])
    whole = ("Std Bank", when + 1, BODIES[1])
    alike = [("Std Bank", when, "Played R99.00 Lotto\nRef:FIRST"),
             ("Std Bank", when, "Played R99.00 Lotto\nRef:FIRST-B")]

    def stream(*msgs):
        return "".join(watch_sms.format_row(i, *m) for i, m in enumerate(msgs))

    cut = stream(first, whole)
    cut = cut[:cut.rindex("\n", 0, -1) + 1]
    bad = 0
    for name, streams, want in (
        ("a cut copy, then the whole", [cut, stream(first, whole)],
         [first, whole]),
        ("a cut copy, the whole now older", [cut, stream(whole, first)],
         [first, whole]),
        ("the phone holds it twice", [stream(first, whole, first)],
         [first, whole]),
        ("held twice, the last one cut", [stream(first, whole) + cut.replace(
            "Row: 1 ", "Row: 3 ").replace("Row: 0 ", "Row: 2 ")],
         [first, whole]),
        ("two that begin alike", [stream(*alike)], alike),
        ("two that begin alike, one import each",
         [stream(alike[0]), stream(alike[1])], alike),
        ("two that begin alike, longer first",
         [stream(alike[1], alike[0])], alike),
    ):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "dump.txt")
            codes = [_import_adb(s.encode(), path, patch).returncode
                     for s in streams]
            held = sorted((d, b) for _a, d, b in tickets.rows(tickets.read_dump(path)))
        if any(codes) or held != sorted((d, b) for _a, d, b in want):
            print(f"  ONCE {name}: {len(held)} record(s), exits {codes}; want "
                  f"the {len(want)} whole messages")
            bad += 1
    return bad


def adb_import_refuses_an_unreadable_record():
    """LOTTO-0170: a real record with an unreadable header writes nothing.

    Every record after it used to be folded into the message before it. A bare
    header line inside a message is still neutralised, not refused.
    LOTTO_BREAK=misread_folded forgets the refusal.
    """
    patch = None
    if os.environ.get("LOTTO_BREAK") == "misread_folded":
        patch = ("import_adb.sanitise = lambda lines, real=import_adb.sanitise:"
                 " real(lines)[:4] + (0,)")
    row = "Row: {} address={}, date={}, body=Played R99.00 Lotto {}\n".format
    tail = "".join(row(i, "a", i, i) for i in range(3, 6))
    head = row(0, "a", 1, 0)
    bad = 0
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")
        for name, middle, want_rc in (
            ("comma in the sender", row(1, "a", 1, 1) + row(2, "b, c", 2, 2), 3),
            ("date not a number", row(1, "a", 1, 1) + row(2, "a", "x", 2), 3),
            ("two in a row", row(1, "a", "x", 1) + row(2, "b, c", 2, 2), 3),
            ("a line of a message", "Row: 1 address=x\n" + row(1, "a", 1, 1)
             + row(2, "a", 2, 2), 2),
        ):
            with open(path, "w", encoding="utf-8", newline="") as fh:
                # The dump as the watcher wrote it, so nothing is carried over.
                fh.write(head if want_rc == 3 else watch_sms.format_row(
                    0, "a", 1, "Played R99.00 Lotto 0\nRow: 1 address=x"))
            got = _import_adb((head + middle + tail).encode(), path, patch)
            n = len(tickets.rows(tickets.read_dump(path)))
            want = 1 if want_rc == 3 else 6
            if got.returncode != want_rc or n != want:
                print(f"  UNREADABLE {name}: exited {got.returncode} with {n} "
                      f"records, not {want_rc} with {want}")
                bad += 1
    return bad


def adb_import_keeps_the_dump():
    """LOTTO-0107: the adb import replaces the dump only with a usable stream.

    Empty input and a stream that does not start at record 0 must leave the
    dump byte-identical and exit non-zero. A good stream is written, with
    the record only the old dump held after it (INV-161), under
    the same sidecar lock as watch_sms.append_new (INV-38).
    """
    import fcntl

    import import_adb

    bad = 0
    seed = watch_sms.format_row(0, "Std Bank", 1767936736696, BODIES[0])
    good = watch_sms.format_row(0, "Std Bank", 1767936736697, BODIES[1])
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")
        for name, stream in (("empty input", b""),
                             ("starts at record 1", good.replace(
                                 "Row: 0 ", "Row: 1 ", 1).encode())):
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(seed)
            got = _import_adb(stream, path)
            with open(path, encoding="utf-8") as fh:
                after = fh.read()
            if got.returncode == 0:
                print(f"  EXIT: {name} exited 0")
                bad += 1
            if after != seed:
                print(f"  LOST: {name} changed the dump ({len(after)} bytes left)")
                bad += 1

        if import_adb.lock_path(path) != watch_sms.lock_path(path):
            print("  LOCK: import_adb locks a different sidecar from append_new")
            bad += 1
        # Hold the watcher's lock: the import must wait for it, then land.
        stream = os.path.join(tmp, "stream.txt")
        with open(stream, "w", encoding="utf-8") as fh:
            fh.write(good)
        with open(watch_sms.lock_path(path), "w") as lock, \
                open(stream, "rb") as stdin:
            fcntl.flock(lock, fcntl.LOCK_EX)
            proc = subprocess.Popen([sys.executable, IMPORT_ADB, path],
                                    stdin=stdin, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
            time.sleep(1.0)
            with open(path, encoding="utf-8") as fh:
                if fh.read() != seed:
                    print("  UNLOCKED: the import wrote while a watcher held the lock")
                    bad += 1
            fcntl.flock(lock, fcntl.LOCK_UN)
        rc = proc.wait(timeout=30)
        os.unlink(stream)
        with open(path, encoding="utf-8") as fh:
            after = fh.read()
        want = good + seed.replace("Row: 0 ", "Row: 1 ", 1)
        if rc != 0 or after != want:
            print(f"  REPLACE: a good stream exited {rc} and the dump "
                  f"{'was' if after == want else 'was not'} replaced")
            bad += 1
        if [n for n in os.listdir(tmp) if n not in ("dump.txt", "dump.txt.lock")]:
            print(f"  LITTER: left behind {sorted(os.listdir(tmp))}")
            bad += 1
    return bad


def cr_cannot_forge_a_record():
    """LOTTO-0108: a CR in a message body never forges or repeats a record.

    Through the watcher's writer and the dump's readers, and through the adb
    import. A forged record here carries a later date and a sender of `x`.
    """
    import import_adb

    bad = 0
    real, forged = 1767936736696, 1767936799999
    payout = ("The winnings of R99.00 for ticket ref: VAS00000000000 will be "
              "paid in your account within 24 hours.")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")
        body = f"Played R99.00 Lotto\rRow: 9 address=x, date={forged}, body={payout}"
        watch_sms.append_new([("Std Bank", real, body)], path)
        if watch_sms.high_water(path) != real:
            print("  FORGED (lone CR): high_water() read a date nobody sent")
            bad += 1
        if [p for p in tickets.load_payouts(path)
                if p.sender == tickets.normalise_sender("x")]:
            print("  FORGED (lone CR): load_payouts() read a forged sender")
            bad += 1
        if watch_sms.append_new([("Std Bank", real, body)], path):
            print("  REPEATED (lone CR): the same message was appended again")
            bad += 1

        path = os.path.join(tmp, "crlf.txt")
        msg = [("Std Bank", real, BODIES[0].replace("\n", "\r\n"))]
        watch_sms.append_new(msg, path)
        if watch_sms.append_new(msg, path):
            print("  REPEATED (CRLF): the same message was appended again")
            bad += 1

        # import_adb imports nothing of the project (docs/design.md), so it
        # keeps a copy of the boundary; this is what holds the copy to it.
        if getattr(import_adb, "BOUNDARY", None) is None or \
                import_adb.BOUNDARY.pattern != tickets.BOUNDARY.pattern:
            print("  SHAPE: import_adb's record boundary is not tickets.BOUNDARY")
            bad += 1
        # And its reader reads what rows() reads, a CR in the address included.
        raw = ("Row: 0 address=a\rb, date=1, body= x\r\ny \n"
               "Row: 1 address=c, date=2, body=z")
        if [k for k, _r in import_adb.records_of(raw)] != \
                [(d, b) for _a, d, b in tickets.rows(raw)]:
            print("  SHAPE: import_adb reads a record otherwise than rows()")
            bad += 1

        # The adb stream. Each case names what a wrong split would cost.
        head = "Row: 0 address=a, date=1, body=Played R99.00 Lotto"
        cases = (
            # A forged header with the NEXT index, behind a lone CR. Index
            # order cannot say which of the two record 1s is real: refuse.
            ("lone CR, next index", f"{head}\rRow: 1 address=x, date=2, body=f\n"
             "Row: 1 address=b, date=3, body=real\n", 3, None),
            # A separator rows() does not split on. Accepting the forged half
            # as record 1 would neutralise the real record 1 into a body.
            ("vertical tab", f"{head}\x0bRow: 1 address=x\n"
             "Row: 1 address=b, date=3, body=real\n", 0, 2),
            # A header with no date field is not a header, whatever its index.
            ("short header", f"{head}\nRow: 1 address=x\n"
             "Row: 1 address=b, date=3, body=real\n", 2, 2),
            # A real header whose address holds a CR, as 190 in the dump do:
            # it crosses a line and is still whole.
            ("CR in an address", f"{head}\nRow: 1 address=Std\rBank, date=3, "
             "body=real\n", 0, 2),
        )
        for name, stream, want_rc, want_records in cases:
            path = os.path.join(tmp, "adb.txt")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(watch_sms.format_row(0, "Std Bank", real, BODIES[0]))
            got = _import_adb(stream.encode(), path)
            if got.returncode != want_rc:
                print(f"  ADB {name}: exited {got.returncode}, not {want_rc}")
                bad += 1
            if want_records is not None:
                # Less the one the dump held before, which is carried over.
                n = len(tickets.rows(tickets.read_dump(path))) - 1
                if n != want_records:
                    print(f"  ADB {name}: the stream reads as {n} records, "
                          f"not {want_records}")
                    bad += 1
    return bad


CASES = (
    ("filter_matches_adb", filter_matches_adb),
    ("round_trip", round_trip),
    ("no_duplicates", no_duplicates),
    ("thread_state", thread_state),
    ("threads_are_not_forgotten", threads_are_not_forgotten),
    ("catch_up_targets", catch_up_targets),
    ("watcher_lifecycle", watcher_lifecycle),
    ("absent_dbus_is_named", absent_dbus_is_named),
    ("concurrent_appends_serialise", concurrent_appends_serialise),
    ("lock_never_creates_the_dump", lock_never_creates_the_dump),
    ("daemon_restart_is_read", daemon_restart_is_read),
    ("not_ready_at_start_is_waited_for", not_ready_at_start_is_waited_for),
    ("retry_waits_a_minute_after_gone", retry_waits_a_minute_after_gone),
    ("other_device_is_dropped", other_device_is_dropped),
    ("device_with_messages_is_chosen", device_with_messages_is_chosen),
    ("torn_tail_is_not_swallowed", torn_tail_is_not_swallowed),
    ("failed_append_is_undone", failed_append_is_undone),
    ("signal_write_failure_is_caught", signal_write_failure_is_caught),
    ("history_requests_are_paced", history_requests_are_paced),
    ("interrupted_catch_up_is_finished", interrupted_catch_up_is_finished),
    ("long_thread_is_read_to_its_end", long_thread_is_read_to_its_end),
    ("once_says_the_list_was_cut", once_says_the_list_was_cut),
    ("unwritable_output_stops_nothing", unwritable_output_stops_nothing),
    ("append_is_on_disk_before_the_mark", append_is_on_disk_before_the_mark),
    ("failing_disk_is_retried_slowly", failing_disk_is_retried_slowly),
    ("stop_signal_writes_what_is_held", stop_signal_writes_what_is_held),
    ("idle_watcher_stops_its_timer", idle_watcher_stops_its_timer),
    ("history_replies_read_the_dump_once", history_replies_read_the_dump_once),
    ("run_state_is_complete", run_state_is_complete),
    ("notice_names_a_live_action", notice_names_a_live_action),
    ("empty_list_is_not_finished", empty_list_is_not_finished),
    ("inspection_reads_a_whole_list", inspection_reads_a_whole_list),
    ("android_import", android_import),
    ("android_import_failure", android_import_failure),
    ("adb_import_keeps_the_dump", adb_import_keeps_the_dump),
    ("adb_import_carries_records_over", adb_import_carries_records_over),
    ("adb_import_writes_a_message_once", adb_import_writes_a_message_once),
    ("adb_import_refuses_an_unreadable_record",
     adb_import_refuses_an_unreadable_record),
    ("cr_cannot_forge_a_record", cr_cannot_forge_a_record),
)


def main(argv=()):
    if "--list" in argv:
        for name, fn in CASES:
            print(f"{name}: {(fn.__doc__ or '').splitlines()[0]}")
        return 0
    failed = 0
    for name, fn in CASES:
        bad = fn()
        print(f"{name}: {'FAIL' if bad else 'ok'}" + (f" ({bad})" if bad else ""))
        failed += bad
    print(f"{len(CASES)} cases, {failed} failure(s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
