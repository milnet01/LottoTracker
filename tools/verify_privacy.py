#!/usr/bin/env python3
"""LOTTO-0001 INV-4: no real SMS content is tracked by git.

This repository is public and the SMS dump is not. Two leaks got past earlier,
one per review loop, and each taught a different lesson:

  loop 2  a real ticket reference pasted into README.md as sample output.
          The check then in force grepped for `Ref:VAS…`, but pasted program
          output drops the `Ref:` prefix, so it reported clean.
  loop 3  the spec's and tickets.py's "example" messages were verbatim real
          messages -- correct numbers, dates and amounts -- with only the
          reference scrubbed. A reference-only check cannot see that: a
          lottery ticket is identified by its draw and numbers, not just its
          reference.

So this compares tracked files against the dump itself rather than against a
pattern someone guessed. When the dump is absent (a fresh clone) the content
comparison cannot run and only the pattern checks do.

**The exit code does NOT say which mode ran** -- it reports leaks, and nothing
else. A caller that needs the strong mode asks for it with `--require-content`,
which fails when the dump is absent. local-CI.sh's local lane passes it; the
public CI lane does not, because a public runner never has the dump. The
docstring claimed the opposite until 2026-09-02, which is the one place a
maintainer would look to learn whether a green tick means anything.

`--staged` reads each file's copy in git's index instead of its working copy.
.githooks/pre-commit passes it, because the index is what a commit records
(LOTTO-0004). Without it, a leak staged and then edited out of the working
copy is committed past a clean run.

`--commits SPEC` (repeatable) also reads every commit SPEC selects - its
message, each file as it wrote it and that file's name - and the message of
every annotated tag SPEC names, because a leak one pushed commit adds
and a later one removes is not in the tree at all (LOTTO-0109). local-CI.sh
passes the pushed ranges. A tracked file's name is read as its text is.
`--message FILE` reads one commit message and no
tracked file; .githooks/commit-msg passes it.

Three things here exist because a run that checks NOTHING must not look like a
clean one -- the failure this file is least able to afford:

  * `tracked()` fails on a git that did not run, and on an empty file list.
  * every IDENTIFYING pattern must still match the dump, or it has stopped
    working and the content half is silently inert.
  * a tracked file that cannot be read is named and counted, never skipped.
"""

import argparse
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DUMP = os.path.join(ROOT, "lotto_sms_raw.txt")

# Sample references must be obviously fake. Case-insensitive: a reference
# written lowercase in prose is still a reference, and both earlier leaks got
# past because of formatting rather than because the shape was wrong. No \b
# before it: "ticket_" and a reference have no word boundary between them.
SENTINEL = "VAS00000000000"
REFERENCE = re.compile(r"VAS[0-9]{6,}", re.I)
# A long number on its own: a reference pasted without its letters. Reported only
# when the dump holds a reference of that number.
BARE_NUMBER = re.compile(r"(?<![0-9])(?<!VAS)[0-9]{9,}", re.I)

# Shapes that carry ticket identity: played board lines, and purchase headers
# with their amount and game. The last four carry the bank's side (LOTTO-0154):
# a payout, an account number, a balance, and the dump's own record header.
# A board's label is any single letter, as tickets.parse() reads it.
IDENTIFYING = (
    re.compile(r"(?<![A-Za-z])[A-Z]: (?:\d\d[ -]?)+"),
    re.compile(r"Played R[\d.,]+ [A-Za-z0-9 ]+"),
    re.compile(r"Date \d{2}/\d{2}/\d{4}"),
    re.compile(r"Date \d{2} [A-Z][a-z]{2} \d{4}"),
    re.compile(r"winnings of R[\d.,]*\d"),
    re.compile(r"Acc\. ?\d{3,}"),
    re.compile(r"Acl bal R-?[\d.,]*\d"),
    re.compile(r"\bdate=\d{12,13}"),
)


def tracked():
    """Every path git tracks. Raises rather than returning an empty list.

    The return code is checked and an empty list is a failure. Without both, a
    git that cannot run returns empty stdout, the scan reads no file at all,
    and this prints "0 tracked files, 0 leak(s) [content+pattern]" and exits 0
    -- the one gate between real SMS content and a public repository reporting
    success having checked nothing. Worse, the mode string still reads
    content+pattern, so local-CI.sh's own full-strength assertion, which greps
    for exactly that, passes too: both guards defeated by one failure.
    Reproduced 2026-09-02 with a `git` that exits 127.
    """
    out = subprocess.run(
        ["git", "-C", ROOT, "ls-files"], capture_output=True, text=True
    )
    if out.returncode != 0:
        raise RuntimeError(
            f"git ls-files failed (rc={out.returncode}): "
            f"{out.stderr.strip()[:200]}"
        )
    files = [f for f in out.stdout.split("\n") if f.strip()]
    if not files:
        raise RuntimeError(
            "git tracks no files under this root, so nothing would be checked"
        )
    return files


def dead_patterns(dump):
    """IDENTIFYING patterns that no longer match the dump at all.

    The positive control. The dump is real SMS traffic, so every shape here is
    present in it by construction -- one that matches nothing has stopped
    working, and a broken pattern leaves the content half detecting nothing
    while the run stays green and reads exactly like a clean one.
    """
    return [p.pattern for p in IDENTIFYING if not p.search(dump)]


def as_text(data):
    """The bytes of a file as text to search.

    Bytes that are not UTF-8 read as noise. Zero bytes are dropped, so plain text
    saved as UTF-16, which puts one beside each letter, is read as well. The
    inside of a compressed file is not read.
    """
    return data.replace(b"\0", b"").decode("utf-8", errors="replace")


def read_text(rel, staged):
    """The text of tracked file `rel`: its working copy, or with `staged`
    the copy in git's index.

    The index is what a commit records, and the working copy can differ from
    it: stage a leak, then edit it out of the file without re-staging, and the
    working copy is clean while the commit carries the leak. So
    .githooks/pre-commit asks for the staged copy (LOTTO-0004). `git show`
    honours $GIT_INDEX_FILE, which is how `git commit -a` and `git commit
    <path>` hand a hook the temporary index they are about to commit.
    """
    if not staged:
        with open(os.path.join(ROOT, rel), "rb") as fh:
            return as_text(fh.read())
    out = subprocess.run(
        ["git", "-C", ROOT, "show", f":{rel}"], capture_output=True
    )
    if out.returncode != 0:
        # An OSError, so main() names and counts it like any unreadable file.
        raise OSError(f"git show :{rel} failed (rc={out.returncode})")
    return as_text(out.stdout)


def dump_hits(dump):
    """For each IDENTIFYING pattern, the set of its matches in the dump.

    The other direction from the file's own matches (LOTTO-0131). A pattern
    is greedy, so a real line pasted with words after it ("... draw today")
    matches as a longer string the dump does not hold. A real line is caught
    when one of the DUMP's matches starts where the file's match starts.
    """
    return [{h for h in (m.strip() for m in p.findall(dump)) if h}
            for p in IDENTIFYING]


def scan(where, text, dump, hits):
    """Print each leak in `text` under the name `where`; return how many.

    `hits` is dump_hits(dump). Both directions run: a file match held in the
    dump catches a truncated paste, a dump match at the start of a file match
    catches a paste with words after it.
    """
    leaks = 0
    for ref in set(REFERENCE.findall(text)):
        if ref.upper() != SENTINEL:
            print(f"  LEAK {where}: ticket reference {ref}")
            leaks += 1
    if dump is None:
        return leaks
    found = {n for n in set(BARE_NUMBER.findall(text)) if "VAS" + n in dump}
    for pattern, real in zip(IDENTIFYING, hits):
        lengths = {len(h) for h in real}
        for hit in set(pattern.findall(text)):
            hit = hit.strip()
            if not hit:
                continue
            if hit in dump:
                found.add(hit)
            found.update(hit[:n] for n in lengths if hit[:n] in real)
    for hit in sorted(found):
        print(f"  LEAK {where}: verbatim from the SMS dump: {hit!r}")
        leaks += 1
    return leaks


def git_out(*args):
    """stdout of a git command in ROOT, as bytes; raises OSError on failure,
    so a caller names and counts it rather than reading nothing as clean."""
    out = subprocess.run(["git", "-C", ROOT, *args], capture_output=True)
    if out.returncode != 0:
        raise OSError(f"git {' '.join(args[:2])} failed (rc={out.returncode}): "
                      f"{out.stderr.decode('utf-8', 'replace').strip()[:200]}")
    return out.stdout


def tag_texts(spec):
    """(name, text) for each annotated tag `spec` pushes: the whole tag object,
    its name and message included.

    rev-list turns a tag into the commit it names, so the message is read here.
    A tag can name another tag, which is pushed with it. What stands before
    ".." or after --not is what the other side already has.
    """
    for word in spec.split():
        if word == "--not":
            return
        if word.startswith(("-", "^")):
            continue
        ref = word.split("..")[-1].lstrip(".") or "HEAD"
        while git_out("cat-file", "-t", ref).strip() == b"tag":
            text = git_out("cat-file", "tag", ref).decode("utf-8", "replace")
            yield f"tag {ref[:12]} message", text
            ref = text.split("\n", 1)[0].split()[1]  # "object <sha>"


def pushed_texts(spec):
    """(name, text) for every annotated tag `spec` names and every commit it
    selects: the messages, and each file as that commit wrote it with the
    file's name (LOTTO-0109).

    `spec` is git rev-list arguments, whitespace-separated ("a..b", or
    "b --not --remotes"). The tree at the tip is not enough: a leak one commit
    adds and a later one removes is absent from the tip and present in what
    is pushed. A file a commit deletes carries nothing; a gitlink is skipped.
    """
    yield from tag_texts(spec)
    for commit in git_out("rev-list", *spec.split()).decode().split():
        short = commit[:12]
        yield (f"commit {short} message",
               git_out("log", "-1", "--format=%B", commit).decode("utf-8", "replace"))
        raw = git_out("diff-tree", "-r", "--root", "--no-commit-id", "-m",
                      "--diff-filter=d", commit).decode("utf-8", "replace")
        seen = set()
        for line in raw.splitlines():
            meta, _, path = line.partition("\t")
            fields = meta.split()
            if len(fields) < 4 or fields[1] == "160000" or (path, fields[3]) in seen:
                continue
            seen.add((path, fields[3]))
            yield f"commit {short} file name", path
            yield (f"commit {short} {path}",
                   as_text(git_out("cat-file", "blob", fields[3])))


# The line `git commit -v` puts above the diff it shows, after a comment mark.
SCISSORS = re.compile(r"\S+ -{24} >8 -{24}")


def message_text(path):
    """Everything git may record of a commit message.

    A "#" line is kept: git drops it only when an editor was used, and not
    under every cleanup setting. The text below `git commit -v`'s scissors line
    is that commit's diff, which can show a leak being removed, so it is left
    out - but only when an editor was used. Without one git records every line,
    and it tells the hook so by setting GIT_EDITOR to ":".
    """
    with open(path, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    if os.environ.get("GIT_EDITOR") != ":":
        for n, line in enumerate(lines):
            if SCISSORS.fullmatch(line):
                return "\n".join(lines[:n])
    return "\n".join(lines)


def options(argv):
    """The command line, parsed. An unknown option, or one missing its value,
    exits 2: read as nothing, it would drop the check it asked for."""
    p = argparse.ArgumentParser(
        allow_abbrev=False, description="No real SMS content is tracked by git.")
    p.add_argument("--require-content", action="store_true",
                   help="fail when the SMS dump is absent")
    p.add_argument("--staged", action="store_true",
                   help="read git's index, not the working copy")
    p.add_argument("--commits", action="append", default=[], metavar="SPEC",
                   help="also read every commit and tag SPEC names; repeatable")
    p.add_argument("--message", metavar="FILE",
                   help="read one commit message and nothing else (commit-msg)")
    return p.parse_args(argv)


def main(argv=()):
    asked = options(list(argv))
    staged, specs, message = asked.staged, asked.commits, asked.message

    dump = None
    if os.path.exists(DUMP):
        with open(DUMP, encoding="utf-8", errors="replace") as fh:
            dump = fh.read()
    if dump is None and asked.require_content:
        print("  NO DUMP: lotto_sms_raw.txt is absent, so the content "
              "comparison cannot run and --require-content was asked for.")
        return 1
    hits = dump_hits(dump) if dump is not None else None
    mode = "content+pattern" if dump is not None else "pattern only (no dump present)"

    problems = 0
    if dump is not None:
        for pattern in dead_patterns(dump):
            print(f"  DEAD PATTERN {pattern!r} matches nothing in the dump - "
                  f"the content check it carries is inert")
            problems += 1

    if message is not None:
        leaks = scan("commit message", message_text(message), dump, hits)
        print(f"commit message, {leaks} leak(s) [{mode}]"
              + (f", {problems} problem(s)" if problems else ""))
        return 0 if leaks == 0 and problems == 0 else 1

    files = tracked()
    leaks = 0
    unreadable = []
    for rel in files:
        leaks += scan("a tracked file's name", rel, dump, hits)
        try:
            text = read_text(rel, staged)
        except IsADirectoryError:
            # A submodule: git tracks the gitlink, not files under it.
            continue
        except OSError as exc:
            # Named and counted, never skipped silently. A tracked file that
            # will not open is one whose leak would be reported as absent
            # while the summary still counted it as checked.
            unreadable.append(f"{rel} ({type(exc).__name__})")
            continue
        leaks += scan(rel, text, dump, hits)

    pushed = 0
    for spec in specs:
        try:
            for where, text in pushed_texts(spec):
                pushed += 1
                leaks += scan(where, text, dump, hits)
        except OSError as exc:
            # A range that cannot be listed is a check that did not run.
            unreadable.append(f"--commits {spec} ({exc})")

    for u in unreadable:
        print(f"  UNREADABLE {u}")
    problems += len(unreadable)

    print(f"{len(files)} tracked files, {leaks} leak(s) [{mode}]"
          + (f", {pushed} pushed text(s) read" if specs else "")
          + (f", {problems} problem(s)" if problems else "")
          + (" - staged copies" if staged else ""))
    return 0 if leaks == 0 and problems == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
