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
  INV-129 the Android app imports through the same writer path (LOTTO-0106)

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
    "The winnings of R50.00 for ticket ref: VAS00000000000 will be paid in "
    "your account within 24 hours.",
    # Excluded: prepaid electricity, which shares the VAS reference format.
    "R100.00 purchased for VAS00000000000. U: 52.3kWh. Token: 0000",
    # Excluded, and the reason one exclusion is not enough: the continuation
    # carries no kWh at all.
    "R100.00 for VAS00000000000. Enter tokens on SMS 1 first.",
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
        row = watch_sms.format_row(0, address, date_ms, body)
        got = tickets.rows(row)
        if len(got) != 1:
            print(f"  ROUND TRIP {name}: read back as {len(got)} records, not 1")
            bad += 1
            continue
        _address, got_date, got_body = got[0]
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
        env = {**os.environ, "PYTHONPATH": tmp}
        # This is the ONLY case that runs the real watch_sms.py, whose dump
        # path is the LIVE personal-data file and cannot be redirected from
        # the command line. The sibling case states the prohibition outright.
        # What stops it writing today is the shadowing dbus.py above being
        # reached first - true because `import dbus` is the first statement of
        # run(), and asserted by nothing. If that shadow ever fails to take, a
        # live collector runs against a paired phone and appends real messages
        # here, and the timeout kills it only AFTER the writes. So the dump is
        # measured either side.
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
    synchronise on a wall-clock deadline because process start-up jitter alone
    would serialise them and the case would pass over a race it never ran.
    """
    bad = 0
    workers, per = 8, 15
    worker = (
        "import sys, time\n"
        f"sys.path.insert(0, {ROOT!r})\n"
        "import watch_sms\n"
        "base, path, go = int(sys.argv[1]), sys.argv[2], float(sys.argv[3])\n"
        f"msgs = [('Std Bank', 1700000000000 + base * 1000 + i, {BODIES[0]!r})\n"
        f"        for i in range({per})]\n"
        # Readiness is recorded BEFORE the barrier, so the parent can tell an
        # overlap that happened from one it merely hoped for.
        "open(path + '.ready.%d' % base, 'w').write(repr(time.time()))\n"
        "time.sleep(max(0.0, go - time.time()))\n"
        "watch_sms.append_new(msgs, path)\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "dump.txt")
        go = time.time() + 3.0
        running = [
            subprocess.Popen([sys.executable, "-c", worker, str(w), path,
                              str(go)])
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

        # Did the race actually ARM? Eight interpreters must each start, import
        # watch_sms and reach the barrier within the window; on a loaded machine
        # a late worker simply runs after the others and the appends serialise
        # by accident. Every assertion below then passes and INV-38 reports
        # green having never put two writers inside append_new() at once - a
        # silent false pass, which no red run would surface.
        ready = []
        for w in range(workers):
            mark = f"{path}.ready.{w}"
            ready.append(float(open(mark).read()) if os.path.exists(mark) else None)
        raw = open(path, errors="replace").read()

    late = [w for w, r in enumerate(ready) if r is None or r > go]
    if late:
        print(f"  CONCURRENT: worker(s) {late} reached the barrier after it "
              f"opened, so their appends did not overlap - the race never armed")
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


def not_ready_at_start_is_waited_for():
    """INV-39: a daemon not ready at START is waited for, not a crash.

    Seen 2026-11-06 at boot (LOTTO-0097): the device object existed but its
    conversations plugin had not loaded, so connect() - which only builds a
    proxy and calls nothing - succeeded, and the FIRST real call raised
    `UnknownInterface`. That call was outside every retry guard, so the error
    left run() and the watcher stopped for the whole session.

    Drives the real run() against stand-in dbus and GLib modules and a stand-in
    clock, so it needs no phone, no KDE Connect and no dbus-python. The first
    phone handle fails its first call; every later one answers. The watcher
    must survive that and reach for KDE Connect again.
    """
    import contextlib
    import io
    import types

    class DBusException(Exception):
        pass

    class Phone:
        def __init__(self, ready):
            self.ready, self.asked = ready, 0

        def requestAllConversationThreads(self):
            self.asked += 1
            if not self.ready:
                raise DBusException(
                    "org.freedesktop.DBus.Error.UnknownInterface")

        def activeConversations(self):
            return []

    handed = []

    def connect():
        handed.append(Phone(ready=bool(handed)))
        return handed[-1]

    now = [1000.0]
    loop_ran = [False]

    class MainLoop:
        def run(self):
            loop_ran[0] = True
            self.stop = False
            for _ in range(5):
                now[0] += watch_sms.RETRY_EVERY + 1
                if ticks[0]() is False or self.stop:
                    break

        def quit(self):
            self.stop = True

    ticks: list = [None]
    glib = types.SimpleNamespace(
        MainLoop=MainLoop,
        timeout_add_seconds=lambda _n, fn: ticks.__setitem__(0, fn))
    bus = types.SimpleNamespace(add_signal_receiver=lambda *a, **k: None)
    # Namespaces rather than ModuleType: the import system takes any object
    # already in sys.modules, and a namespace lets the checkers see the names.
    glib_mod = types.SimpleNamespace(DBusGMainLoop=lambda **_k: None)
    mainloop = types.SimpleNamespace(glib=glib_mod)
    fake_dbus = types.SimpleNamespace(DBusException=DBusException,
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
    died = None
    try:
        with tempfile.TemporaryDirectory() as tmp, \
                contextlib.redirect_stdout(io.StringIO()):
            try:
                watch_sms.run(path=os.path.join(tmp, "dump.txt"),
                              threads_path=os.path.join(tmp, "threads.json"))
            except Exception as exc:  # noqa: BLE001 - the defect under test
                died = type(exc).__name__
    finally:
        watch_sms.connect, watch_sms.time = saved
        for k, v in saved_mods.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v

    bad = 0
    # Anti-vacuity: the fault was actually injected and fired.
    if not handed or handed[0].asked != 1:
        print("  NOT READY: the not-ready phone was never called - the case "
              "tested nothing")
        return 1
    if died:
        print(f"  NOT READY: the watcher stopped at start ({died}) instead of "
              "waiting for KDE Connect")
        bad += 1
    if not loop_ran[0]:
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


def notice_names_a_live_action():
    """INV-37: the new-ticket notice names something the user can click.

    The stopped-server branch used to say *Refresh results now*, and
    `tray.sync()` DISABLES that item while the server is stopped - so the one
    instruction the user was given pointed at a greyed-out menu entry
    (LOTTO-0007 (k)).

    Which items are disabled in that state is read out of tray.py rather than
    repeated here, so re-enabling one, or renaming it, moves this case with it
    instead of leaving the notice quietly wrong again. A scrape by regex over
    the whole file, so it is not anchored to any position in it.
    """
    bad = 0
    src = open(os.path.join(ROOT, "tray.py"), errors="replace").read()

    label_of = {}
    for pattern in (r"self\.(act_\w+)\s*=\s*menu\.addAction\((.*?)\)",
                    r"self\.(act_\w+)\.setText\((.*?)\)"):
        for var, call in re.findall(pattern, src, flags=re.S):
            label_of.setdefault(var, set()).update(
                re.findall(r'"([^"]+)"', call))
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
    of the phone's own that skips the filter.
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
            since = android_entry.since_ms()
            if since != 1767936736696 - android_entry.DAY_MS:
                print(f"  SINCE: since_ms() is {since}, not a day before the newest")
                bad += 1
        finally:
            android_entry.import_messages = real_import
            watch_sms.DUMP = real_dump
    return bad


IMPORT_ADB = os.path.join(ROOT, "tools", "import_adb.py")


def _import_adb(stream, path):
    """Run the bulk importer as the README does, on `stream` (bytes)."""
    return subprocess.run([sys.executable, IMPORT_ADB, path], input=stream,
                          capture_output=True, timeout=30)


def adb_import_keeps_the_dump():
    """LOTTO-0107: the adb import replaces the dump only with a usable stream.

    Empty input and a stream that does not start at record 0 must leave the
    dump byte-identical and exit non-zero. A good stream replaces it, under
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
        if rc != 0 or after != good:
            print(f"  REPLACE: a good stream exited {rc} and the dump "
                  f"{'was' if after == good else 'was not'} replaced")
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
    payout = ("The winnings of R50.00 for ticket ref: VAS00000000000 will be "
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
                n = len(tickets.rows(tickets.read_dump(path)))
                if n != want_records:
                    print(f"  ADB {name}: the dump reads as {n} records, "
                          f"not {want_records}")
                    bad += 1
    return bad


CASES = (
    ("filter_matches_adb", filter_matches_adb),
    ("round_trip", round_trip),
    ("no_duplicates", no_duplicates),
    ("thread_state", thread_state),
    ("catch_up_targets", catch_up_targets),
    ("watcher_lifecycle", watcher_lifecycle),
    ("absent_dbus_is_named", absent_dbus_is_named),
    ("concurrent_appends_serialise", concurrent_appends_serialise),
    ("lock_never_creates_the_dump", lock_never_creates_the_dump),
    ("daemon_restart_is_read", daemon_restart_is_read),
    ("not_ready_at_start_is_waited_for", not_ready_at_start_is_waited_for),
    ("notice_names_a_live_action", notice_names_a_live_action),
    ("empty_list_is_not_finished", empty_list_is_not_finished),
    ("android_import", android_import),
    ("adb_import_keeps_the_dump", adb_import_keeps_the_dump),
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
