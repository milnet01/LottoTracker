#!/usr/bin/env python3
"""Neutralise forged record boundaries in adb's `content query` output.

The dump's record boundary is a line beginning `Row: N address=`, and the
format has no escaping — so an SMS whose own body carries that shape on a line
splits into a second, fabricated record. A fabricated payout is the one that
matters: it would be counted as money the bank paid.

`tickets.py::rows()` cannot close this. After the fact a forged boundary is
byte-identical to a real one, so the guard has to sit on the writing side.
`watch_sms.py::format_row` has had one since LOTTO-0003; the documented adb
bulk import had none until this (LOTTO-0061).

What makes a real boundary knowable HERE is the index. adb numbers its result
set from 0 and every header is exactly one more than the last — measured
2026-09-02 across the 954 records in the live dump: zero non-sequential steps.
So a header carrying any other number is body text, and is given the same
leading space `watch_sms.py` gives it. One guard, in two writers, producing the
same bytes.

Usage — the README's import command pipes into this, naming the dump:

    adb shell "content query ..." | python3 tools/import_adb.py lotto_sms_raw.txt

It takes the path, never a `> lotto_sms_raw.txt` redirect: the shell empties
a redirect's target before a byte is read, so a phone that sent nothing left
an empty dump, and an empty dump that exists hides the page's "no messages
imported" notice (LOTTO-0107). The output goes to a temporary file beside the
dump and replaces it only when the stream is usable, under the same sidecar
lock as `watch_sms.append_new`, so a running watcher waits rather than
appending to a file about to be replaced.

Every record the old dump holds and the stream lacks is carried over after the
stream's own, compared on (date, body) as `append_new` compares them: a cable
pulled part-way, or a message deleted from the phone, loses nothing. How many
were kept is printed. One message is written once: a repeat is dropped, and so
is a copy cut short between two lines where the whole message is held.

Exit 0 clean, 2 if anything was neutralised (the dump is still written and
safe to use), 3 if the stream cannot be trusted, so nothing is written — it
does not start at record 0, repeats an index, ends part-way through a line, or
holds a record whose header does not read as one while later records run on
from it — 4 if the input holds no record (nothing is written), 1 on a usage
error.

Lines are split on newline alone, after every CR is read as a newline, so the
header guard sees exactly the boundaries `tickets.rows()` will split on: a
header behind a lone CR, or behind a separator rows() ignores, would
otherwise be judged on the wrong line (LOTTO-0108). And a header is accepted
only in its whole shape — index, address, date and body — so a body line
reading `Row: N address=` and nothing more is neutralised whatever its number.

What this does NOT do, stated because it is easy to assume otherwise. It stops
a forged RECORD — one carrying its own address and date. It does not stop
forged payout TEXT: a neutralised line stays in the body it was found in, and
`parse_payout()` searches a whole body, so the sentence still parses as a
payout of the legitimate record it sits in. That is not this tool's hole — any
message whose body carries that wording parses the same way, however it
arrives, because the admission filter reads the body and never the sender.
Measured 2026-09-02 and filed separately.

Nor can it catch a whole-shape header carrying the next index inside the LAST
record's body. A forgery anywhere else is caught when the real record of that
index follows; after the last record nothing follows, and adb's output carries
no record count to check against.
"""

import fcntl
import os
import re
import sys
import tempfile

# tickets.BOUNDARY, copied because this file imports nothing of the project
# (docs/design.md); tools/verify_watch.py holds the copy to the original.
BOUNDARY = re.compile(r"^Row: (\d+) address=", re.M)
# A whole header as tickets.rows() reads one: the address runs to the first
# comma and may cross a line (190 real addresses held a CR on 2026-11-28),
# but never into the next boundary.
SHAPE = re.compile(r"Row: (\d+) address=(?:(?!\nRow: \d+ address=)[^,])*, "
                   r"date=\d+, body=")
# What follows `Row: N address=`, as tickets.rows() reads it.
RECORD = re.compile(r"([^,]*), date=(\d+), body=(.*)", re.S)


def lock_path(path):
    """watch_sms.lock_path(), copied for BOUNDARY's reason (INV-38)."""
    return path + ".lock"


def lines_of(text):
    """Split on newline alone, keeping it, after reading each CR as one."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return re.findall(r"[^\n]*\n|[^\n]+\Z", text)


def sanitise(lines):
    """-> (output lines, neutralised, first index or None, repeats, misread).

    `repeats` counts whole-shape headers whose index was already used: a body
    forged the next record's header, and index order cannot say which of the
    two is real. `misread` counts the records whose header was not whole but
    whose index came in turn, with the next whole header running on from it:
    a real record this tool cannot read, not a line of a message, so every
    record after it would be neutralised into one body. A bare header line
    that nothing runs on from is body text. Pure, and takes its input as a list, so tools/verify_watch.py
    can drive it over a crafted stream with no adb and no phone.
    """
    out, neutralised, repeats, expect, first = [], 0, 0, None, None
    misread, run_on = 0, None  # run_on: the index after an unreadable header
    text, at = "".join(lines), 0
    for line in lines:
        start, at = at, at + len(line)
        if not BOUNDARY.match(line):
            out.append(line)
            continue
        m = SHAPE.match(text, start)
        if m is None:
            neutralised += 1
            n = int(line.split()[1])
            if expect is not None and n == (run_on or expect):
                run_on = n + 1
        else:
            n = int(m.group(1))
            if expect is None:
                first = expect = n
            if n == expect:
                out.append(line)
                expect += 1
                run_on = None
                continue
            if n == run_on:
                misread += 1
            if n < expect:
                repeats += 1
            else:
                neutralised += 1
        # Inside a body: one leading space, exactly what
        # watch_sms.py::format_row writes.
        out.append(" " + line)
    return out, neutralised, first, repeats, misread


def records_of(text):
    """-> [(key, the text after `Row: N address=`)] for each record in a dump.

    The key is the (date, body) tickets.rows() reads. A record that reader
    cannot read keys on its whole text, so it is still carried over.
    """
    out = []
    for record in BOUNDARY.split(text)[2::2]:  # [before, index, record, ...]
        plain = record.replace("\r\n", "\n").replace("\r", "\n")
        m = RECORD.match(plain)
        key = ((int(m.group(2)), m.group(3).strip()) if m
               else (None, plain.strip()))
        out.append((key, record))
    return out


def cut_short(part, whole):
    """True when `part` is the first lines of `whole`, which goes on.

    A cut a usable stream can carry falls between two lines, so what follows
    must start with a line end. The opening letters alone prove nothing: one
    reference can begin another, and those are two purchases.
    """
    rest = whole[len(part):]
    gap = rest[:len(rest) - len(rest.lstrip())]
    return whole.startswith(part) and "\n" in gap


def merged(text, old):
    """-> (the stream's records then those only `old` holds, how many of those).

    One message is written once, however often the two hold it, or its ticket
    would be counted twice. A copy cut short between two of its lines is left
    out where the whole message is held. Only two kinds can be cut: the
    stream's last record, and one an earlier import stored.
    """
    fresh = records_of(text)
    every = fresh + records_of(old)
    bodies = {}
    for (date, body), _record in every:
        if date is not None:
            bodies.setdefault(date, []).append(body)
    seen, records, kept = set(), [], 0
    for at, (key, record) in enumerate(every):
        date, body = key
        may_be_cut = at >= len(fresh) - 1
        if key in seen or may_be_cut and any(
                cut_short(body, whole) for whole in bodies.get(date, ())):
            continue
        seen.add(key)
        records.append(record if record.endswith("\n") else record + "\n")
        kept += at >= len(fresh)
    return ("".join(f"Row: {i} address={record}"
                    for i, record in enumerate(records)), kept)


def read_old(path):
    """The dump as stored, or "" when there is none: tickets.read_dump(), copied."""
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as fh:
            return fh.read()
    except FileNotFoundError:
        return ""


def replace_dump(path, text):
    """Write `text` beside `path`, then rename it over `path` in one step."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)),
                               prefix=os.path.basename(path) + ".",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def main(argv):
    if len(argv) != 1 or argv[0].startswith("-"):
        print("usage: adb shell \"content query ...\" | "
              "python3 tools/import_adb.py lotto_sms_raw.txt", file=sys.stderr)
        return 1
    path = argv[0]
    # Locked before stdin is read, so a message the watcher catches while adb
    # runs is appended to the NEW dump, and de-duplicated against it.
    with open(lock_path(path), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        text = sys.stdin.buffer.read().decode("utf-8", errors="replace")
        out, neutralised, first, repeats, misread = sanitise(lines_of(text))

        if first is None:
            print("import_adb: no records in the input. The dump was not "
                  "touched.", file=sys.stderr)
            return 4
        why = None
        if first != 0:
            why = f"the stream starts at record {first}, not 0"
        elif repeats:
            why = (f"{repeats} record index(es) appear twice, so a message "
                   "forged the next record's header")
        elif misread:
            why = (f"{misread} record(s) carry a sender or a date this tool "
                   "cannot read, and the records after them would be lost")
        elif not text.endswith(("\n", "\r")):
            why = ("the stream ends part-way through a line, so the transfer "
                   "was cut short; run it again")
        if why:
            print(f"import_adb: {why}. The dump was not touched.",
                  file=sys.stderr)
            return 3
        whole, kept = merged("".join(out), read_old(path))
        replace_dump(path, whole)
    if kept:
        print(f"import_adb: kept {kept} saved record(s) the phone did not "
              "send.", file=sys.stderr)
    if neutralised:
        print(
            f"import_adb: {neutralised} line(s) inside a message body claimed "
            "to be a record boundary and were neutralised. The dump was "
            "written and is safe to use. A message tried to forge a record — "
            "worth a look.",
            file=sys.stderr,
        )
        return 2
    print("import_adb: nothing neutralised; the dump was written.",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
