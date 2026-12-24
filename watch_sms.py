#!/usr/bin/env python3
"""Append new lottery SMSes to the dump as they arrive over Wi-Fi (LOTTO-0003).

The second writer of `lotto_sms_raw.txt`, and the one that removes the USB
cable. adb still owns BULK HISTORY and still runs on demand (LOTTO-0001 §4.1);
this path owns NEW messages, which is the half a cable cannot do while it is
unplugged. Both write one file, so both must agree on what belongs in it -
see FILTER below, and INV-32.

    python3 watch_sms.py          # catch up, then listen until killed
    python3 watch_sms.py --once   # catch up, wait for quiet, then exit. It must
                                  # wait: requestConversation()'s answers arrive
                                  # as signals, so exiting straight after asking
                                  # would write none of the history it asked for

Everything above "the phone" is importable WITHOUT `dbus-python`, so
tools/verify_watch.py can drive the filter, the format and the de-duplication
with synthetic messages on a machine with no phone and no KDE Connect. The
D-Bus import is inside connect() for exactly that reason.

Nothing here prints a message body. A body is real personal data (CLAUDE.md
§Privacy) and this process's stdout is inherited from the tray, which on an
autostarted session is the desktop's log.
"""

import fcntl
import json
import os
import signal
import sys
import time
from typing import Any, Callable, Optional

import paths
import tickets

# From paths.py (LOTTO-0015 INV-105): the repository in a source checkout, the
# user's data folder in the AppImage, whose code folder is read-only.
DUMP = paths.DUMP
THREADS = paths.THREADS

# ------------------------------------------------------------------- the filter
#
# The adb WHERE clause of LOTTO-0001 §4.1, re-expressed in Python. The two
# collection paths append to ONE file, so a message this accepts that adb's SQL
# would reject - or the reverse - makes the dump's contents depend on which path
# happened to collect it, which is the same class of defect as LOTTO-0030 (a
# filter that silently excluded 366 payouts). INV-32 asserts the two agree.
#
# Body only, and lower-cased: adb matches `body LIKE`, never the address, and
# SQLite's LIKE is case-insensitive across ASCII. `find_lotto_sms.py` uses a
# WIDER list and also matches addresses - deliberately, because it only prints
# (§4.1). Do not unify them: that one is inspection, this one is the pipeline.
INCLUDE = ("lotto", "powerball", "vas00")
EXCLUDE = ("kwh", "enter tokens")

# A body-shaped header would split one record into two, the second carrying a
# forged date. No message has ever contained one (measured across all 951
# records on 2026-08-13) - the guard is here because an SMS body is outside
# data, the cost is one substitution, and the failure it prevents is a wrong
# ticket rather than a crash.
_HEADER = tickets.BOUNDARY

# ASCII only, as SQLite's LIKE folds: str.lower() also folds non-ASCII, so a
# KELVIN SIGN (U+212A) would read as "k" here and not in adb (LOTTO-0120).
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                             "abcdefghijklmnopqrstuvwxyz")


def say(text, stream=None):
    """Print `text`, on standard output unless `stream` is given.

    A line that cannot be written (a log on a full disk, a closed terminal) is
    dropped. Raised inside run()'s timer it would end the timer for good, and
    inside a signal handler it would read as a message that was not saved.
    """
    try:
        print(text, file=stream or sys.stdout, flush=True)
    except (OSError, ValueError):  # ValueError: the stream is closed
        pass


def wanted(body):
    """True if this message belongs in the dump. INV-32."""
    low = body.translate(_ASCII_LOWER)
    return any(k in low for k in INCLUDE) and not any(k in low for k in EXCLUDE)


def format_row(index, address, date_ms, body):
    """One record in adb's `content query` format. INV-33.

    The address is stripped of commas and line breaks because `tickets.rows()`
    reads the address as everything up to the first comma: one comma there
    would swallow the `date=` field and the record would be dropped whole.

    The body's CRs become newlines BEFORE the header guard, so a header behind
    a lone CR is guarded like any other and the dump holds no CR at all: what
    a text-mode reader sees is then what rows() sees (LOTTO-0108).
    """
    address = str(address)
    for ch in ",\r\n":
        address = address.replace(ch, " ")
    address = address.strip()
    body = str(body).replace("\r\n", "\n").replace("\r", "\n").strip()
    body = _HEADER.sub(lambda m: " " + m.group(0), body)
    return f"Row: {index} address={address}, date={int(date_ms)}, body={body}\n"


def lock_path(path=DUMP):
    """The sidecar file whose flock serialises writers of `path`. INV-38.

    A SIDECAR rather than the dump itself, and that is not a style choice.
    Locking the dump means opening it, and opening it in append mode CREATES
    it - while `serve.py::build()` keys its "no messages have been imported"
    notice on the dump's EXISTENCE, never its emptiness. A lock that created
    an empty dump would replace that notice with an empty results table, which
    is "no data" reading as "did not win": the one failure this project exists
    to prevent (CLAUDE.md, LOTTO-0009 INV-26).
    """
    return path + ".lock"


def append_new(messages, path=DUMP):
    """Append the wanted messages the dump does not already carry.

    Returns how many were written. De-duplication is on (date, body): the
    catch-up pass re-reads history the dump already holds every single run, so
    this is the normal path and not an edge case. Measured 2026-08-13: the
    key is unique across all 951 records, and adb's own re-pull relies on the
    same pair. INV-34.

    The read and the append are ONE critical section, held under an exclusive
    flock on the sidecar. De-duplication is against the file's contents at
    READ time, so without the lock two watchers that both read before either
    wrote would both append the same message - and their row indices would
    collide too, since each takes max(existing) + 1. The case is reachable
    rather than theoretical: `supervise.SmsWatch.start()` guards only against
    its own second spawn, and `python3 watch_sms.py` is a documented hand
    invocation. INV-38.
    """
    with open(lock_path(path), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            raw = tickets.read_dump(path)
        except FileNotFoundError:
            raw = ""

        seen = {(date_ms, body) for _a, date_ms, body in tickets.rows(raw)}
        index = max((int(m.group(1)) for m in tickets.BOUNDARY.finditer(raw)),
                    default=-1) + 1

        out = []
        for address, date_ms, body in messages:
            row = format_row(index + len(out), address, date_ms, body)
            # Read the record back through the dump's own reader before
            # accepting it: what is de-duplicated is then exactly what will
            # later be scored, and a record the reader cannot see (a negative
            # date, say) is dropped here rather than written and silently
            # ignored forever.
            parsed = tickets.rows(row)
            if not parsed:
                continue
            _a, key_date, key_body = parsed[0]
            if not wanted(key_body) or (key_date, key_body) in seen:
                continue
            seen.add((key_date, key_body))
            out.append(row)

        if out:
            # One append, opened and closed around it. serve.py may read the
            # dump at any moment - its rebuild is on a timer the user can also
            # click. A torn record is NOT dropped by the reader: rows() matches `body=(.*)` under
            # re.S, so a truncated tail parses as a COMPLETE record with a
            # mutilated body, and that record is then scored like any other.
            # Keeping the write to a single call is what makes it unlikely;
            # nothing downstream would notice if it happened.
            # A torn tail has no final newline, and a header that does not
            # start a line is no boundary: end it first, or the first new
            # record is folded into the torn body (LOTTO-0120).
            if raw and not raw.endswith("\n"):
                out[0] = "\n" + out[0]
            _append_whole(path, "".join(out))
    return len(out)


def _append_whole(path, text):
    """Append `text` to the dump, or leave the dump as it was and raise.

    A full disk can take the first half of a write. That half reads back as a
    message cut short, and the retry would write the whole one beside it: one
    ticket counted twice. Call it with the lock held. A dump this call created
    is removed again, since an empty one hides the page's "no messages have
    been imported" notice (lock_path()).

    On disk before it returns: the caught-up mark is, and one that outlived
    the messages it speaks for in a power cut would hide them for good.
    """
    size = os.path.getsize(path) if os.path.exists(path) else None
    try:
        with open(path, "a", encoding="utf-8", newline="",
                  opener=paths.open_private) as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
    except BaseException:
        # After the file is closed, or its buffer would be written again.
        if size is not None:
            os.truncate(path, size)
        elif os.path.exists(path):
            os.unlink(path)
        raise


def read_threads(path=THREADS):
    """Thread ids that have ever carried a lottery message. INV-35."""
    try:
        with open(path, encoding="utf-8") as fh:
            got = json.load(fh)
        return {int(t) for t in got} if isinstance(got, list) else set()
    except (OSError, ValueError, TypeError):
        # Never a reason to exit - the rule supervise.read_settings() follows.
        # But the cost is NOT just a slower run, and saying so here was wrong:
        # with no remembered set, pull_targets() keeps only threads matching
        # NOW, so a ticket sitting under a newer non-matching message is
        # neither asked for nor visible in the snapshot - and it does not heal,
        # because consume() re-adds a thread only on a message that matches.
        # Those are reachable over the cable until the thread matches again.
        # LOTTO-0003 §4.5.
        return set()


def write_threads(ids, path=THREADS):
    """Add `ids` to the remembered thread set, through paths.write_atomic().

    Added to what the file holds, under a lock of its own: a second watcher
    (INV-38) learns threads this one has not seen, and writing only our own
    would forget them.

    write_atomic()'s temp name is unique per write. A FIXED one is shared by two watchers - a case INV-38 calls reachable
    rather than theoretical - and they truncate each other's partial JSON.
    read_threads() then swallows the ValueError and returns an empty set, and
    s4.5 says that loss does NOT heal: a ticket under a newer non-matching
    message is neither asked for nor visible in the snapshot until its thread
    matches again.
    """
    with open(lock_path(path), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        every = read_threads(path) | {int(i) for i in ids}
        paths.write_atomic(path, json.dumps(sorted(every)))


def caught_up_path(path=DUMP):
    """The file holding how far catch-ups of `path` have reached: beside it."""
    return os.path.join(os.path.dirname(path), "sms_caught_up.json")


def read_caught_up(path=DUMP):
    """The date (ms) up to which a catch-up has collected everything, or None.

    None for a missing or unreadable file, never an error: catch_up_bound()
    then starts from the dump's newest record.
    """
    try:
        with open(caught_up_path(path), encoding="utf-8") as fh:
            got = json.load(fh)
    except (OSError, ValueError):
        return None
    return got if type(got) is int and got >= 0 else None


def write_caught_up(date_ms, path=DUMP):
    """Remember that everything up to `date_ms` is in the dump."""
    paths.write_atomic(caught_up_path(path), json.dumps(int(date_ms)))


# --------------------------------------------------------------------- the phone
#
# KDE Connect's ConversationMessage struct, in its own field order:
#   0 event, 1 body, 2 addresses, 3 date(ms), 4 type, 5 read,
#   6 threadID, 7 uID, 8 subID, 9 attachments
BODY, ADDRS, DATE, THREAD, UID = 1, 2, 3, 6, 7

# The daemon's well-known bus name, watched so a restart can be recovered from
# rather than survived by half (INV-39).
KDECONNECT = "org.kde.kdeconnect"

QUIET = 8.0     # seconds of silence that count as "the phone has finished"
# Ceiling on the whole catch-up, in case it never quiets. A cold daemon's
# conversation list grows for about ten minutes (measured 2026-11-02), so the
# cap leaves room above that.
CATCHUP_CAP = 1200.0
RETRY_EVERY = 60.0     # how often to reach for KDE Connect once it has gone
# Seconds between ticks of run()'s timer. It runs only while there is work:
# waiting, discovering or catching up. Listening needs none (LOTTO-0134).
TICK_S = 2
# History requests sent per tick. Sent all at once on a first run,
# kdeconnectd crashed about a minute in (LOTTO-0121). Three is a guess, not a
# measured safe rate: 543 threads then take about six minutes.
PULL_PER_TICK = 3
# Messages asked for per history request. requestConversation(thread, start,
# end) counts from the newest message, 0, and answers nothing from `end` on.
HISTORY_PAGE = 200


def discovery_settled(count, still, elapsed):
    """True once the conversation list has finished filling (INV-88).

    An empty list has not started, so it is never "finished" before the cap:
    a cold daemon's list stays empty for the first seconds after the request
    and then grows for the time noted at CATCHUP_CAP.
    """
    return (count > 0 and still * TICK_S >= QUIET) or elapsed > CATCHUP_CAP


def decode(msg):
    """One ConversationMessage -> (address, date_ms, body, thread_id).

    Only the FIRST address: a record has one `address=` field, and a group
    thread's second address would have to be joined with a separator the
    format has no room for.
    """
    addresses = [str(a[0]) for a in msg[ADDRS]]
    return (
        addresses[0] if addresses else "",
        int(msg[DATE]),
        str(msg[BODY]),
        int(msg[THREAD]),
    )


def connect():
    """The conversations interface of the phone find_lotto_sms.py picks."""
    import find_lotto_sms  # imports dbus; one device-discovery implementation

    return find_lotto_sms.conversations_iface()


def daemon_change(name, old_owner, new_owner):
    """One NameOwnerChanged, read as what it means here: "back", "gone", None.

    Measured 2026-08-15 by killing kdeconnectd under a running watcher, and
    the result SPLITS - which is why this is not "the watcher goes deaf":

      * the held conversations proxy DIES. Every later call on it raises
        `ServiceUnknown: The name is not activatable`, because dbus-python
        resolves a well-known name to a unique connection at get_object()
        time and stays pinned to it.
      * the signal match rule SURVIVES. It carries an interface and a member
        and no sender, so it matches whoever emits next: 69 signals from the
        restarted daemon reached a receiver registered before the restart.

    So live arrivals keep landing, and what is lost is everything that CALLS
    the phone - the catch-up and the history requests. Steady state makes no
    such call, which is exactly why the loss was silent: it shows up only as a
    backlog that never arrives. INV-39.
    """
    if str(name) != KDECONNECT:
        return None
    return "back" if str(new_owner) else "gone"


def pull_targets(snapshot, known, newest_held):
    """Which threads to ask for history, given the newest message in each.

    `snapshot` is (date_ms, thread_id, matched) per thread, from
    activeConversations(). `newest_held` is the date everything has been
    collected up to (catch_up_bound()). A thread earns a history request when
    it has MOVED since then - its newest message is newer - and it is either
    lottery-shaped now or has been before.

    That bound is the whole point. 543 of the phone's 2,325 threads match the
    filter (measured 2026-08-13, the bank sends from many shortcodes), so
    asking all of them for a full page each would be a hundred thousand
    messages on every start. Asking only the threads that moved is usually
    asking for nothing at all.

    The `known` half is not redundant with `matched`: a bank thread whose
    newest message is now an ordinary balance notice does not match, and its
    lottery message underneath would be unreachable without it.

    An EMPTY or absent dump has no high-water mark (high_water() returns 0), so
    every matching thread is asked - and that is deliberate, not an escaped
    edge case. A first run has no other way to rebuild history over Wi-Fi, and
    a bound applied there would make the cable mandatory for the one case with
    no alternative. The bound is a steady-state economy. INV-35.
    """
    return {
        thread
        for date_ms, thread, matched in snapshot
        if date_ms > newest_held and (matched or thread in known)
    }


def high_water(path=DUMP):
    """The newest message date the dump holds, or 0 for an empty one.

    Bounded by NOW, and that bound is the whole of it. `date=(\\d+)` is
    unbounded, so ONE record written from a skewed phone clock or a shifted
    KDE Connect struct returns a value no real message can exceed - and
    pull_targets() then asks for nothing, for ever. What that prints is
    "catch-up: N threads, 0 asked, 0 written", which s4.5 calls the NORMAL
    case: total failure and perfect health read identically.
    """
    try:
        raw = tickets.read_dump(path)
    except FileNotFoundError:
        return 0
    now_ms = int(time.time() * 1000)
    dates = [d for _a, d, _b in tickets.rows(raw)]
    usable = [d for d in dates if 0 <= d <= now_ms]
    if len(usable) != len(dates):
        say(f"{len(dates) - len(usable)} dump record(s) are dated outside "
            f"[0, now] and are ignored when working out how far the "
            f"catch-up has already reached.", sys.stderr)
    return max(usable, default=0)


def catch_up_bound(path=DUMP):
    """The date everything in the dump is complete up to; saves it when lower.

    Not high_water() alone. A catch-up appends each thread's newest message
    before it asks for the history underneath, so the dump's newest record
    already covers threads whose history was never fetched if it is
    interrupted. The saved mark rises only when a catch-up completes.

    With no saved mark this is high_water(), saved at once, so a first
    catch-up that is cut short starts again from the same place. A dump older
    than the mark (deleted, or put back from a copy) lowers it.
    """
    held, mark = high_water(path), read_caught_up(path)
    bound = held if mark is None else min(mark, held)
    if bound != mark:
        write_caught_up(bound, path)
    return bound


class HistoryAsked:
    """How far back one thread's history has been asked for, and what came."""

    __slots__ = ("end", "uids", "oldest")

    def __init__(self):
        self.end = HISTORY_PAGE     # the request in hand stops here
        self.uids: set = set()      # the thread's messages received so far
        self.oldest: Optional[int] = None   # the earliest date among them


class Watch:
    """Listen, filter, append. No Qt and no HTTP - it talks to the phone only.

    Two ways in, because KDE Connect gives two and neither is sufficient alone:

      * activeConversations() - a SNAPSHOT of the newest message per thread,
        which is what discovery has to read. `conversationCreated` cannot serve
        that purpose: measured 2026-08-13, it fires only the first time the
        daemon learns of a conversation, so a first run saw 202 signals in 60s
        and every later run saw ZERO while the same list held 2,325 entries.
        A discovery built on it works once per daemon lifetime and then
        silently finds nothing, which is how the first live run here reported
        "0 new" against a phone holding 951 matching messages.
      * the signals - `conversationUpdated` fires for genuinely new messages
        AND for every message delivered in answer to requestConversation()
        (measured: 25 for one thread), so one handler serves live arrivals and
        history alike.

    The completion problem §4.1 warns about is still real and is answered by
    watching the snapshot STOP GROWING rather than by sleeping on it: a cold
    daemon fills the list over the time noted at CATCHUP_CAP, a warm one is complete on the first
    read, and neither case needs a guessed wait.
    """

    def __init__(self, path=DUMP, threads_path=THREADS):
        self.path = path
        self.threads_path = threads_path
        self.threads = read_threads(threads_path)
        # True from a new thread until the set is safely on disk, so a failed
        # write is tried again with the next one.
        self.threads_unsaved = False
        self.pulled = set()
        self.queue = []         # threads whose next history request is due
        self.asked = {}         # thread -> HistoryAsked, while one may go on
        self.newest_held = 0    # history is wanted back to this date (ms)
        self.written = 0
        self.last_signal = time.monotonic()
        # The object path of the device connect() chose. The match rule has
        # no path, so it hears every paired device; only this one's messages
        # are ours (LOTTO-0120). None until a device is chosen.
        self.device: Optional[str] = None
        # While a catch-up runs, replies are held and written once per tick
        # by flush(), not one dump read per message (LOTTO-0121).
        self.buffering = False
        self.held: list = []
        # Called when a signal's write fails; run() re-runs the catch-up.
        self.on_failure: Optional[Callable[[], None]] = None

    def handle(self, msg, path=None):
        """Signal handler for conversationCreated and conversationUpdated.

        Catches a disk error itself: dbus-python drops an exception a handler
        raises, with no notice. Only the type is printed (a body is personal
        data), and on_failure re-runs the catch-up, which collects the lost
        message from the phone again (LOTTO-0120).
        """
        if self.device is None or str(path) != self.device:
            return
        self.last_signal = time.monotonic()
        try:
            self.consume(msg)
        except OSError as exc:
            say(f"writing a new SMS failed: {type(exc).__name__} - catching "
                "up again", sys.stderr)
            if self.on_failure:
                self.on_failure()

    def accept_and_note_thread(self, decoded):
        """Filter one decoded message; a wanted one adds its thread to
        self.threads. No dump I/O.

        Splitting the filter from the WRITE is what lets snapshot() batch: the
        caller decides when to persist, and the thread set is updated here but
        deliberately not saved, for the same reason.
        """
        address, date_ms, body, thread = decoded
        if not wanted(body):
            return None
        if thread not in self.threads:
            self.threads.add(thread)
            self.threads_unsaved = True
        return (address, date_ms, body)

    def record(self, batch):
        """Persist what accept_and_note_thread() collected: ONE append, one thread-state write.

        An unchanged thread set is not rewritten (threads_unsaved). This is LOTTO-0007 (j)'s fix in one line: `append_new()`
        re-reads and re-parses the whole 210 KB dump on every call, so calling
        it once per accepted message made a catch-up ~543 reads (~114 MB)
        against this phone instead of one. LOTTO-0003 §10.

        Nothing is written until the batch is complete, which also means a
        watcher killed mid-snapshot leaves the thread state claiming no
        knowledge of threads whose messages were never appended. The next run
        redoes the snapshot, which is idempotent, so that is the safe half.
        """
        if self.threads_unsaved:
            write_threads(self.threads, self.threads_path)
            self.threads_unsaved = False
        if not batch:
            return 0
        n = append_new(batch, self.path)
        self.written += n
        if n:
            # The count, never the message (see the module docstring).
            say(f"+{n} new lottery SMS (total this run: {self.written})")
        return n

    def consume(self, msg):
        """Take one message from a SIGNAL and write it straight away.

        Outside a catch-up the signal path carries one message, so there is
        nothing to batch and delaying it would only postpone the tray's
        notice. During one, a history reply is up to HISTORY_PAGE signals, so
        they are held for flush() instead.
        """
        try:
            decoded, uid = decode(msg), int(msg[UID])
        except (IndexError, TypeError, ValueError):
            return  # a struct we do not recognise is not a reason to die
        self.note_history(decoded[3], uid, decoded[1])
        got = self.accept_and_note_thread(decoded)
        if self.buffering:
            if got:
                self.held.append(got)
            return
        self.record([got] if got else [])

    def flush(self):
        """Write what consume() held: one append, one thread-state write.

        Let go of only once written, so a failed write is tried again.
        """
        n = self.record(self.held)
        self.held = []
        return n

    def idle_for(self):
        return time.monotonic() - self.last_signal

    def snapshot(self, conv):
        """Read activeConversations(), consume it, and describe what moved.

        Returns (thread_count, [(date_ms, thread, matched), ...]) - the second
        being what pull_targets() needs. Consuming here is what collects a new
        ticket in the ordinary case: a purchase SMS is the newest message in
        its thread, so the snapshot alone carries it and no history request is
        needed at all.

        ONE append for the whole snapshot rather than one per message, which
        is what record() exists for (LOTTO-0003 §10).
        """
        rows, batch = [], []
        for msg in conv.activeConversations():
            try:
                decoded = decode(msg)
            except (IndexError, TypeError, ValueError):
                continue
            _address, date_ms, body, thread = decoded
            rows.append((date_ms, thread, wanted(body)))
            got = self.accept_and_note_thread(decoded)
            if got:
                batch.append(got)
        self.record(batch)
        return len(rows), rows

    def note_history(self, thread, uid, date_ms):
        """Count one message of a thread being asked, and ask further if due.

        A request that came back full may have left older messages unsent, so
        the next range is queued while the oldest received is still newer than
        newest_held (INV-190). Every message counts, wanted or not: what is
        being measured is how much of the thread has come. A live arrival
        counts too, which can only ask sooner. Never past what KDE Connect
        holds: a range is asked only once that many messages have come.
        """
        asked = self.asked.get(thread)
        if asked is None:
            return
        asked.uids.add(uid)
        asked.oldest = date_ms if asked.oldest is None else min(asked.oldest, date_ms)
        if len(asked.uids) < asked.end or thread in self.queue:
            return
        if asked.oldest > self.newest_held:
            asked.end += HISTORY_PAGE
            self.queue.append(thread)
        else:
            del self.asked[thread]

    def forget_history(self):
        """Drop every request still owed, and what the answers have counted."""
        self.pulled.clear()
        self.queue.clear()
        self.asked.clear()

    def pull_history(self, conv, ids, newest_held=0):
        """Ask for the threads that have moved, back to `newest_held` (ms).

        New messages arrive live while we run; the ones that arrived while we
        did not are reachable two ways. The snapshot above carries each
        thread's NEWEST message, which is the whole story for a thread that
        received one lottery SMS. This closes the rest: a thread that received
        two, or one whose latest message is now an ordinary bank notice sitting
        on top of a ticket. pull_targets() decides which, and bounds it.

        This only queues them and sends the first few; send_some() sends the
        rest, PULL_PER_TICK per tick (LOTTO-0121). Returns how many queued.
        """
        asked = sorted(ids - self.pulled)
        self.pulled.update(asked)
        self.newest_held = newest_held
        self.queue.extend(asked)
        self.send_some(conv)
        return len(asked)

    def send_some(self, conv):
        """Send the next PULL_PER_TICK queued history requests."""
        batch, self.queue = (self.queue[:PULL_PER_TICK],
                             self.queue[PULL_PER_TICK:])
        for thread in batch:
            end = self.asked.setdefault(thread, HistoryAsked()).end
            conv.requestConversation(thread, end - HISTORY_PAGE, end)
        if batch:
            # Quiet is counted from the last request, not the last signal.
            self.last_signal = time.monotonic()
        return len(batch)



class RunState:
    """What run()'s tick() and its helpers share, every field set at birth.

    A class with __slots__ rather than a dict, so a field read before
    begin_catchup() sets it holds its starting value instead of raising
    KeyError, and a misspelt field raises at once (LOTTO-0137).
    """

    __slots__ = ("phase", "conv", "list_len", "still_ticks", "started",
                 "retry_at", "run_began", "ticking", "threads_listed",
                 "newest_held", "known_threads", "list_whole",
                 "newest_listed")

    def __init__(self, conv):
        # waiting, discovering, catching-up or listening.
        self.phase = "discovering" if conv else "waiting"
        # The conversations proxy, or None. A D-Bus proxy's methods exist only
        # at run time, hence Any.
        self.conv: Any = conv
        # Discovery: the list's length at the last tick, and how many ticks
        # it has not changed (discovery_settled()). -1: not yet read.
        self.list_len = -1
        self.still_ticks = 0
        self.started = 0.0              # when this catch-up began (monotonic)
        self.retry_at = 0.0             # no reconnect attempt before this
        # When run() began (monotonic): what bounds --once.
        self.run_began = time.monotonic()
        # Whether tick()'s timer is running. It stops once listening.
        self.ticking = False
        # Threads the snapshot listed; None until one is read. --once reads
        # 0 as "the phone listed nothing".
        self.threads_listed: Optional[int] = None
        # The bound pull_targets() applies, read when a catch-up begins.
        self.newest_held = 0
        self.known_threads: set = set()
        # Whether the list had stopped growing when it was read, and the
        # newest date in it: what a completed catch-up may claim to cover.
        self.list_whole = False
        self.newest_listed = 0


def run(once=False, path=DUMP, threads_path=THREADS):
    """Catch up, then listen. Returns the number of messages written."""
    import dbus
    import dbus.mainloop.glib
    from gi.repository import GLib  # pyright: ignore[reportAttributeAccessIssue]  (generated at runtime)

    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    watch = Watch(path, threads_path)

    # A daemon that is not ready is NOT a watcher that cannot run, and the two
    # were the same thing until 2026-08-15. `connect()` needs KDE Connect's
    # DEVICE object, which appears only once the phone re-pairs - so starting
    # the tray at login, before the phone is back, killed the watcher outright
    # and the user got one notification and no collector. That is transient and
    # belongs in the retry loop below. An ImportError is the other thing
    # entirely - dbus-python or KDE Connect is absent and nothing will ever
    # work - and it is re-raised so main() still names the cable (INV-36).
    try:
        conv = connect()
    except ImportError:
        raise
    except Exception as err:  # noqa: BLE001 - transient
        conv = None
        say(f"KDE Connect is not answering yet ({err.__class__.__name__}) - "
            "waiting for it.")

    state = RunState(conv)

    def arm():
        """Start tick()'s timer unless it runs already."""
        if not state.ticking:
            state.ticking = True
            GLib.timeout_add_seconds(TICK_S, tick)

    def wait_again(retry_at):
        """Back to waiting, until `retry_at` (monotonic). Live signals write straight away meanwhile; what
        a catch-up held is flushed by the next one, or at exit. Re-arms the
        timer, which a listening watcher has stopped."""
        state.phase = "waiting"
        watch.buffering = False
        state.retry_at = retry_at
        arm()

    def write_failed():
        """A signal's write failed: catch up again, at once (LOTTO-0120).

        Already waiting, the wait stands: on a full disk every message fails,
        and each would otherwise start another catch-up straight away.
        """
        if state.phase != "waiting":
            wait_again(0.0)

    watch.on_failure = write_failed

    bus = dbus.SessionBus()
    for name in ("conversationCreated", "conversationUpdated"):
        bus.add_signal_receiver(
            watch.handle,
            signal_name=name,
            dbus_interface="org.kde.kdeconnect.device.conversations",
            path_keyword="path",  # handle() keeps only watch.device's
        )

    def begin_catchup():
        """Start - or RESTART - the discover-then-catch-up cycle.

        Everything the cycle is bounded by is re-read here rather than closed
        over once, and that is what makes it re-runnable after a reconnect:
        the bound may have moved, the known-thread set has grown, and
        the watch has to forget what it asked the now-dead proxy for or the
        replacement asks for nothing.

        The phase is set last, so a failure anywhere here leaves the watcher
        in the state it was in, and tick() waits before trying again.
        """
        path_of = getattr(state.conv, "object_path", None)
        watch.device = str(path_of) if path_of else None
        state.conv.requestAllConversationThreads()
        state.list_len = -1
        state.still_ticks = 0
        state.started = time.monotonic()
        state.newest_held = catch_up_bound(path)
        state.known_threads = set(watch.threads)
        watch.forget_history()
        watch.buffering = True
        state.phase = "discovering"

    def owner_changed(name, old_owner, new_owner):
        """KDE Connect stopped or came back (INV-39, LOTTO-0007 (l))."""
        change = daemon_change(name, old_owner, new_owner)
        if change == "gone":
            # The full minute, from the moment it went: reaching for it
            # starts it, so a shorter wait restarts a daemon the user stopped
            # on purpose (s4.8, LOTTO-0120).
            wait_again(time.monotonic() + RETRY_EVERY)
            say("KDE Connect stopped - no new tickets will be collected "
                "until it is back.")
        elif change == "back":
            # Not a reconnect on its own - the proxy is still the dead one.
            # It only says the next attempt need not wait out the interval.
            wait_again(0.0)

    bus.add_signal_receiver(
        owner_changed,
        signal_name="NameOwnerChanged",
        dbus_interface="org.freedesktop.DBus",
        arg0=KDECONNECT,
    )

    loop = GLib.MainLoop()

    def tick():
        """Two seconds at a time: reconnect, fill, catch up, then idle."""
        if state.phase == "waiting":
            # One state, not two: "the daemon went away" and "the daemon came
            # back" both mean "try to connect again", and NameOwnerChanged is
            # only what makes the next attempt immediate.
            # --once is a CATCH-UP, so waiting forever is not one of its
            # outcomes. Without this ceiling the RuntimeError at the end of
            # run() is unreachable - every path through this branch returns
            # True before the loop.quit() that would let the run end - so
            # `--once` against an absent daemon hung silently and
            # indefinitely, which is neither of the two answers §4.8 allows
            # it. Same cap as the catch-up's own, counted from the start of
            # the run: a connect that succeeds and then fails to write would
            # restart any shorter clock for ever.
            if once and time.monotonic() - state.run_began > CATCHUP_CAP:
                loop.quit()
                return False
            if time.monotonic() < state.retry_at:
                return True
            try:
                state.conv = connect()
                begin_catchup()
            except Exception as exc:  # noqa: BLE001 - means "not yet"
                if isinstance(exc, OSError):
                    # The disk, not KDE Connect, and it may not mend itself.
                    say(f"catch-up could not start: {type(exc).__name__} - "
                        "retrying", sys.stderr)
                # Reaching for it is also what BRINGS IT BACK: the bus name is
                # D-Bus activatable, so the attempt starts the daemon. Measured
                # 2026-08-15 - NOTHING else did. A watcher that only listened
                # for it to return sat here indefinitely, which is the same
                # silence this handler exists to end. Slowly, though: the same
                # call every two seconds would resurrect a daemon the user
                # stopped on purpose. Its DEVICE object also appears only once
                # the phone re-pairs, so an early failure is the normal case
                # rather than the answer.
                state.retry_at = time.monotonic() + RETRY_EVERY
                return True
            say("KDE Connect is back - catching up on what it missed.")
        try:
            if state.phase == "discovering":
                discover()
            elif state.phase == "catching-up":
                catch_up()
        except dbus.DBusException:
            # The daemon went away mid-catch-up. NameOwnerChanged will bring
            # us back; what matters here is returning True, because GLib
            # REMOVES a timeout source whose callback raised - an escaping
            # exception would stop the watcher permanently, which is a worse
            # version of the defect this handler exists to fix.
            wait_again(time.monotonic() + RETRY_EVERY)
        except Exception as exc:  # noqa: BLE001
            # And that argument has nothing to do with D-Bus. snapshot(),
            # flush() and the append underneath them all touch the disk, so
            # an OSError removed this source just as surely - no reconnect, no
            # catch-up, and a process that still looks alive. Only the
            # exception's TYPE is printed: this module's header rule is that
            # nothing here prints a message body, and an exception raised
            # while handling one can quote it.
            say(f"catch-up failed: {type(exc).__name__} - retrying", sys.stderr)
            # A minute, not the next tick: a full disk fails every time, and
            # each try makes the phone send its whole list again.
            wait_again(time.monotonic() + RETRY_EVERY)
        if state.phase == "listening":
            # Nothing left to do on a timer: a live signal writes at once,
            # and wait_again() re-arms for a reconnect or a failed write.
            state.ticking = False
            if once:
                loop.quit()
            return False
        return True

    def discover():
        """Wait for the snapshot to stop GROWING, then consume it once.

        A cold daemon fills it slowly (see CATCHUP_CAP); a warm one is already
        complete, and both end here without a guessed sleep. The snapshot is
        read for its length only until it settles - consuming a half-filled
        list would be harmless but pointless.
        """
        watch.flush()
        count = len(state.conv.activeConversations())
        state.still_ticks = (state.still_ticks + 1 if count == state.list_len
                             else 0)
        state.list_len = count
        if not discovery_settled(count, state.still_ticks,
                                 time.monotonic() - state.started):
            return
        state.list_whole = state.still_ticks * TICK_S >= QUIET
        seen, rows = watch.snapshot(state.conv)
        state.threads_listed = seen
        now_ms = int(time.time() * 1000)
        state.newest_listed = max(
            (date_ms for date_ms, _t, _m in rows if date_ms <= now_ms),
            default=0)
        watch.last_signal = time.monotonic()
        asked = watch.pull_history(
            state.conv,
            pull_targets(rows, state.known_threads, state.newest_held),
            state.newest_held)
        say(f"catch-up: {seen} threads, {asked} asked for history, "
            f"{watch.written} written")
        if not state.list_whole:
            say("the phone's conversation list was still growing, so some "
                "messages may not have been seen. The next start looks again.",
                sys.stderr)
        state.phase = "catching-up"

    def catch_up():
        """Send the next few history requests, write the replies held.

        Ends - and only then lets --once exit - once every request is sent
        and QUIET seconds have passed since the last request or reply. Only
        then does the saved mark rise, and only if the list was whole: a list
        cut off by CATCHUP_CAP may lack threads nothing has asked for.
        """
        watch.send_some(state.conv)
        watch.flush()
        if not watch.queue and watch.idle_for() >= QUIET:
            if state.list_whole and state.newest_listed > state.newest_held:
                write_caught_up(state.newest_listed, path)
            watch.forget_history()
            watch.buffering = False
            state.phase = "listening"

    # Below tick(), because a failure here arms the timer that runs it.
    if conv:
        # With one device, connect() only builds a proxy and calls nothing,
        # so it succeeds against a daemon that is up but not ready. This is
        # then the FIRST call, and at boot it raised UnknownInterface: the device object was there
        # before its conversations plugin was (LOTTO-0097). Unguarded, that
        # left run() and stopped the watcher for the session - the INV-39
        # breach the guard above exists to prevent. Same wait as tick()'s.
        try:
            begin_catchup()
        except Exception as err:  # noqa: BLE001 - "not yet"
            wait_again(time.monotonic() + RETRY_EVERY)
            say(f"KDE Connect is not ready yet ({err.__class__.__name__}) "
                "- waiting for it.")
    arm()
    if not once:
        say("listening for new lottery SMSes over KDE Connect "
            f"(known threads: {len(watch.threads)})")
    # The tray stops this process with SIGTERM, which would end it with replies
    # still held. Leaving the loop reaches the flush below instead.
    old_handler = signal.signal(signal.SIGTERM, lambda *_: loop.quit())
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    try:
        watch.flush()  # what a catch-up cut short still held
    except OSError as exc:
        say(f"writing held SMSes failed: {type(exc).__name__}", sys.stderr)
    finally:
        signal.signal(signal.SIGTERM, old_handler)
    if once and (state.phase != "listening" or state.threads_listed == 0
                 or not state.list_whole):
        # --once is a catch-up, so ending it before it reached "listening", or
        # with a phone that listed nothing, or was still listing at the cap,
        # means the catch-up did not finish. Exiting 0 here would be the project's cardinal
        # failure by the shortest road: nothing collected, reported as fine.
        raise RuntimeError("the catch-up did not finish. Run it again, or "
                           "import over the cable.")
    return watch.written


def main():
    once = "--once" in sys.argv[1:]
    paths.ensure_data()  # the dump and its lock are written here (LOTTO-0015)
    try:
        written = run(once=once)
    except ImportError as err:
        # dbus-python or the GLib bindings are absent. Say which, and say what
        # it costs: this is the difference between "no new tickets" and "no new
        # tickets are being COLLECTED", and the two must never look alike.
        sys.exit(f"cannot watch for new tickets: {err}. "
                 "Tickets will only arrive when you import over the cable.")
    except Exception as err:  # noqa: BLE001 - the caller is a tray, not a shell
        sys.exit(f"the SMS watcher stopped: {err}")
    if once:
        print(f"{written} new lottery SMS(es) written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
