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
message and each file as it wrote it - because a leak one pushed commit adds
and a later one removes is not in the tree at all (LOTTO-0109). local-CI.sh
passes the pushed ranges. `--message FILE` reads one commit message and no
tracked file; .githooks/commit-msg passes it.

Three things here exist because a run that checks NOTHING must not look like a
clean one -- the failure this file is least able to afford:

  * `tracked()` fails on a git that did not run, and on an empty file list.
  * every IDENTIFYING pattern must still match the dump, or it has stopped
    working and the content half is silently inert.
  * a tracked file that cannot be read is named and counted, never skipped.
"""

import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DUMP = os.path.join(ROOT, "lotto_sms_raw.txt")

# Sample references must be obviously fake. Case-insensitive: a reference
# written lowercase in prose is still a reference, and both earlier leaks got
# past because of formatting rather than because the shape was wrong.
SENTINEL = "VAS00000000000"
REFERENCE = re.compile(r"\bVAS[0-9]{6,}", re.I)

# Shapes that carry ticket identity: played board lines, and purchase headers
# with their amount and game. The last four carry the bank's side (LOTTO-0154):
# a payout, an account number, a balance, and the dump's own record header.
IDENTIFYING = (
    re.compile(r"A: (?:\d\d[ -]?)+"),
    re.compile(r"B: (?:\d\d[ -]?)+"),
    re.compile(r"Played R[\d.]+ [A-Za-z0-9 ]+"),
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
        with open(os.path.join(ROOT, rel), encoding="utf-8", errors="replace") as fh:
            return fh.read()
    out = subprocess.run(
        ["git", "-C", ROOT, "show", f":{rel}"], capture_output=True
    )
    if out.returncode != 0:
        # An OSError, so main() names and counts it like any unreadable file.
        raise OSError(f"git show :{rel} failed (rc={out.returncode})")
    return out.stdout.decode("utf-8", errors="replace")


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
    found = set()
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


def pushed_texts(spec):
    """(name, text) for every commit `spec` selects: its message, and each
    file as that commit wrote it (LOTTO-0109).

    `spec` is git rev-list arguments, whitespace-separated ("a..b", or
    "b --not --remotes"). The tree at the tip is not enough: a leak one commit
    adds and a later one removes is absent from the tip and present in what
    is pushed. A file a commit deletes carries nothing; a gitlink is skipped.
    """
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
            yield (f"commit {short} {path}",
                   git_out("cat-file", "blob", fields[3]).decode("utf-8", "replace"))


def message_text(path):
    """A commit message as git will record it: comment lines dropped, and
    nothing below the scissors line `git commit -v` adds."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    kept = []
    for line in text.splitlines():
        if line.startswith("# ") and ">8" in line:
            break
        if not line.startswith("#"):
            kept.append(line)
    return "\n".join(kept)


def main(argv=()):
    argv = list(argv)
    require_content = "--require-content" in argv
    staged = "--staged" in argv
    # --commits SPEC, repeatable: also read every commit SPEC selects.
    specs = [argv[i + 1] for i, a in enumerate(argv[:-1]) if a == "--commits"]
    # --message FILE: read one commit message and nothing else (commit-msg).
    message = next((argv[i + 1] for i, a in enumerate(argv[:-1])
                    if a == "--message"), None)

    dump = None
    if os.path.exists(DUMP):
        with open(DUMP, encoding="utf-8", errors="replace") as fh:
            dump = fh.read()
    if dump is None and require_content:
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
