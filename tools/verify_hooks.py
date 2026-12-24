#!/usr/bin/env python3
"""LOTTO-0004: a commit carrying SMS content is refused at the commit, not
only at the push.

    python3 tools/verify_hooks.py
    python3 tools/verify_hooks.py --list
    python3 tools/verify_hooks.py --break hook_skips_check  # must FAIL

Every case builds a throwaway git repository or reads this clone's scripts, so
none needs the SMS dump, the scraped archive or this clone's history. That is why this runs in
local-CI.sh's CI lane.

PRIVACY. The leak planted is an INVENTED reference assembled at run time, so
this file holds no reference-shaped string for verify_privacy.py to report,
and nothing here prints it.
"""

import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import verify_privacy  # noqa: E402

# Invented, and assembled so that this source holds no reference-shaped string.
FAKE_REF = "VAS" + "1" * 11

ACTIVE_CASE = None  # set by main(); a break fires only in its own case


def need(cond, msg):
    if not cond:
        raise AssertionError(msg)


def _clean_env():
    """The environment minus git's own variables and the push gate's.

    local-CI.sh runs this from inside a hook, and a hook may export GIT_DIR or
    GIT_INDEX_FILE. Inherited, they point every git call below at THIS clone
    rather than at the scratch repository. The gate's own GATE_* describe this
    clone's push in the same way.
    """
    return {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GATE_"))}


# A break of a shell script or of ci.yml: the file, and the text replaced in the
# scratch copy. The files in this clone are never changed.
SCRIPT_BREAKS = {
    "hook_reads_working_copy": (".githooks/pre-commit", "verify_privacy.py --staged\n",
                                "verify_privacy.py\n"),
    "docs_push_unread": ("local-CI.sh", ' "${PRIVACY_ARGS[@]}" 2>&1); rc=$?', " 2>&1); rc=$?"),
    "code_push_unread": ("local-CI.sh", '--require-content "${PRIVACY_ARGS[@]}"\nelse',
                         "--require-content\nelse"),
    "other_tip_gated": ("local-CI.sh", 'if [ "$TIP_OK" -eq 0 ]; then', "if false; then"),
    "push_starts_no_gate": (".githooks/pre-push", "exec ./local-CI.sh", "exit 0"),
    "secret_scan_dropped": (".githooks/pre-push", 'if [ -x "$SHARED_HOOK" ]; then', "if false; then"),
    "secret_scan_ignored": (".githooks/pre-push", '--secrets-only "$1" || exit 1',
                            '--secrets-only "$1" || true'),
    "push_range_is_empty": (".githooks/pre-push", '"$ranges $remote_sha..$local_sha"',
                            '"$ranges $local_sha..$local_sha"'),
    "hook_mode_unchecked": ("local-CI.sh", 'elif [ -n "$unrunnable" ]; then', "elif false; then"),
    "ci_prints_the_match": ("local-CI.sh", '[ "$CI_ONLY" -eq 1 ] && [ "$label"',
                            '[ "$CI_ONLY" -eq 0 ] && [ "$label"'),
    "uncommitted_code_gated": ("local-CI.sh", 'if [ -n "$UNCOMMITTED" ]; then', "if false; then"),
    "untracked_code_unseen": ("local-CI.sh", "-- '*.py' '*.sh')", "-- '*.none')"),
    "renamed_code_unseen": ("local-CI.sh", "--no-renames ", ""),
    "apk_takes_unlisted_by_git": ("tools/stage_sources.sh", 'need_tracked "$', ': "$'),
    "last_source_line_dropped": ("tools/stage_sources.sh", ' || [ -n "$source" ]', ""),
    "appimage_takes_untracked": ("tools/stage_sources.sh", "    copy_tracked ':(glob)*.py' icons fonts",
                                 "    cp -r --parents -t \"$STAGE\" ./*.py icons fonts\n    copy_tracked"),
    "appimage_mounts_the_folder": ("tools/build_appimage.sh", '-v "$PWD/$STAGE:/src"', '-v "$PWD:/src"'),
    "appimage_has_network": ("tools/build_appimage.sh", "--network=none ", ""),
    "master_runs_share_a_group": (".github/workflows/ci.yml", "&& github.sha ||", "&& 'latest' ||"),
}


def script_text(rel):
    """This clone's copy of a script, with the active case's break applied."""
    with open(os.path.join(REPO, rel), encoding="utf-8") as fh:
        text = fh.read()
    broken_file, old, new = SCRIPT_BREAKS.get(BROKEN or "", ("", "", ""))
    if rel == broken_file and ACTIVE_CASE == BREAKS[BROKEN or ""]:
        if text.count(old) != 1:
            # Not an AssertionError: a break that never took effect proves nothing.
            raise RuntimeError(f"BREAK ANCHOR GONE: {rel} holds {old!r} {text.count(old)} times")
        text = text.replace(old, new)
    return text


def install(tmp, rel):
    """Put a script of this clone in the scratch repository, at the same path."""
    dest = os.path.join(tmp, rel)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        fh.write(script_text(rel))
    shutil.copymode(os.path.join(REPO, rel), dest)


@contextlib.contextmanager
def privacy_in(tmp, dump):
    """Point verify_privacy, run IN THIS PROCESS, at the scratch repository.

    Its git calls inherit os.environ, so git's own variables are removed for
    the duration as well as from git() above (LOTTO-0129): with GIT_DIR or
    GIT_INDEX_FILE exported they read this clone instead of `tmp`.
    """
    saved = verify_privacy.ROOT, verify_privacy.DUMP
    env = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith("GIT_")}
    verify_privacy.ROOT = tmp
    verify_privacy.DUMP = os.path.join(tmp, dump)
    try:
        yield
    finally:
        verify_privacy.ROOT, verify_privacy.DUMP = saved
        os.environ.update(env)


def git(root, *args):
    return subprocess.run(
        ["git", "-C", root, "-c", "user.name=verify",
         "-c", "user.email=verify@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        capture_output=True, text=True, env=_clean_env(),
    )


def scratch_repo(tmp):
    """A repository holding this clone's checker and pre-commit hook."""
    need(git(tmp, "init", "-q").returncode == 0, "git init failed")
    os.makedirs(os.path.join(tmp, "tools"))
    shutil.copy2(os.path.join(HERE, "verify_privacy.py"),
                 os.path.join(tmp, "tools", "verify_privacy.py"))
    install(tmp, os.path.join(".githooks", "pre-commit"))
    git(tmp, "config", "core.hooksPath", ".githooks")


def write(tmp, name, text):
    with open(os.path.join(tmp, name), "w", encoding="utf-8") as fh:
        fh.write(text)


def staged_copy_is_read():
    """--staged reads the index, which is what a commit records.

    The leak is staged and then edited out of the working copy without
    re-staging: the working copy is clean, the commit would not be.
    """
    with tempfile.TemporaryDirectory() as tmp:
        need(git(tmp, "init", "-q").returncode == 0, "git init failed")
        write(tmp, "notes.md", f"sample {FAKE_REF}\n")
        git(tmp, "add", "notes.md")
        write(tmp, "notes.md", "sample clean\n")

        with privacy_in(tmp, "no-dump-here.txt"), \
                contextlib.redirect_stdout(io.StringIO()):
            working = verify_privacy.main([])
            staged = verify_privacy.main(["--staged"])

    need(working == 0, "the working copy is clean, yet the default run failed "
         "- the scenario is not the one this case is about")
    need(staged == 1, "a leak in the index passed --staged")
    return "working copy clean (exit 0); staged leak refused (exit 1)"


def hook_refuses_commit():
    """A real `git commit` of a staged leak is refused by the hook, also once the
    working copy is clean again, and a clean commit is not."""
    with tempfile.TemporaryDirectory() as tmp:
        scratch_repo(tmp)
        if BROKEN == "hook_skips_check":
            write(tmp, os.path.join(".githooks", "pre-commit"),
                  "#!/bin/sh\nexit 0\n")

        write(tmp, "notes.md", f"sample {FAKE_REF}\n")
        git(tmp, "add", "notes.md")
        refused = git(tmp, "commit", "-q", "-m", "leak")
        need(refused.returncode != 0, "a commit carrying a reference went through")
        need(git(tmp, "rev-parse", "--verify", "-q", "HEAD").returncode != 0,
             "the hook failed but a commit was still recorded")

        write(tmp, "notes.md", "sample clean\n")
        refused = git(tmp, "commit", "-q", "-m", "leak")
        need(refused.returncode != 0,
             "a staged leak went through once the working copy was clean")
        git(tmp, "add", "notes.md")
        clean = git(tmp, "commit", "-q", "-m", "clean")
        need(clean.returncode == 0,
             "a clean commit was refused - the hook refuses everything: "
             + (clean.stdout + clean.stderr).strip()[-200:])
    return "leak refused, clean commit recorded"


# --- the push gate (LOTTO-0109, LOTTO-0110) ---------------------------------
# These copy local-CI.sh and .githooks/pre-push into the scratch repository.
# Most ask local-CI.sh --scope what the gate would do, which stops before any
# verifier runs; run_gate() runs it for real, with the other tools stubbed.

ZERO = "0" * 40
UNKNOWN = "1" * 40      # a remote sha this clone has never seen


def gate_repo(tmp):
    """A repository with the gate's scripts, one commit, and a remote-tracking
    ref at that commit, so `--not --remotes` has something to stop at."""
    scratch_repo(tmp)
    install(tmp, "local-CI.sh")
    install(tmp, os.path.join(".githooks", "pre-push"))
    write(tmp, "README.md", "readme\n")
    git(tmp, "add", "-A")
    need(git(tmp, "commit", "-q", "-m", "base").returncode == 0, "base commit failed")
    base = git(tmp, "rev-parse", "HEAD").stdout.strip()
    git(tmp, "update-ref", "refs/remotes/origin/master", base)
    return base


def commit(tmp, name, text, msg="change", hooks=True):
    write(tmp, name, text)
    git(tmp, "add", name)
    done = git(tmp, "commit", "-q", "-m", msg, *([] if hooks else ["--no-verify"]))
    need(done.returncode == 0, f"commit failed: {(done.stdout + done.stderr)[-200:]}")
    return git(tmp, "rev-parse", "HEAD").stdout.strip()


def run_gate(tmp, *args, **variables):
    """Run the scratch local-CI.sh for real. The linters and the job queue are
    stubs, and the verifiers the scratch repository lacks simply fail."""
    stubs = os.path.join(tmp, ".git", "stubs")
    os.makedirs(stubs, exist_ok=True)
    for tool in ("ruff", "yamllint", "typos", "pyright", "mypy", "quiet-machine"):
        with open(os.path.join(stubs, tool), "w", encoding="utf-8") as fh:
            fh.write("#!/bin/sh\nexit 0\n")
        os.chmod(os.path.join(stubs, tool), 0o755)
    env = _clean_env()
    env.update(variables, PATH=stubs + os.pathsep + env["PATH"],
               XDG_CACHE_HOME=os.path.join(tmp, ".git", "cache"))
    return subprocess.run(["bash", "local-CI.sh", *args], cwd=tmp,
                          capture_output=True, text=True, env=env)


def scope(tmp, ranges, tips=None):
    env = _clean_env()
    env["GATE_RANGES"] = ranges
    if tips is not None:
        env["GATE_TIPS"] = tips
    out = subprocess.run(["bash", "local-CI.sh", "--scope"], cwd=tmp,
                         capture_output=True, text=True, env=env)
    return out.stdout + out.stderr


def new_ref_reads_its_commits():
    """A new ref is classified by what its commits carry, not by a diff
    against the working tree, where a dirty .md hid the code commit."""
    with tempfile.TemporaryDirectory() as tmp:
        gate_repo(tmp)
        tip = commit(tmp, "code.py", "x = 1\n")
        write(tmp, "README.md", "dirty, not committed\n")
        out = scope(tmp, tip, tip)
    need("scope: full" in out, f"a new ref carrying code.py was not gated in full: {out.strip()!r}")
    return "new ref with code.py and a dirty README.md -> full gate"


def unknown_remote_sha_runs_all():
    """A range whose remote end this clone cannot resolve runs everything;
    its failed listing used to add no files at all."""
    with tempfile.TemporaryDirectory() as tmp:
        base = gate_repo(tmp)
        docs = commit(tmp, "notes.md", "notes\n")
        code = commit(tmp, "code.py", "x = 1\n")
        out = scope(tmp, f"{base}..{docs} {UNKNOWN}..{code}", code)
        control = scope(tmp, f"{base}..{docs}", docs)
    need("scope: full" in out, f"an unresolvable range read as docs only: {out.strip()!r}")
    need("scope: docs" in control,
         f"a docs-only range was not read as docs only - the gate says full for everything: {control.strip()!r}")
    return "unknown remote sha -> full gate; docs-only range -> docs"


def long_file_list_keeps_its_code():
    """LOTTO-0007 (aa): a code file among thousands of .md files is still seen.

    Under pipefail, `printf | grep -q` reads as "no match" when grep stops at
    an early hit and printf is still writing. The list must outgrow a pipe."""
    with tempfile.TemporaryDirectory() as tmp:
        base = gate_repo(tmp)
        write(tmp, "a.py", "x = 1\n")
        for n in range(3000):
            write(tmp, f"note-{n:04d}-{'x' * 100}.md", "note\n")
        git(tmp, "add", "-A")
        # No hooks: the privacy check over this many files is not the subject.
        done = git(tmp, "commit", "-q", "-m", "many files", "--no-verify")
        need(done.returncode == 0, f"commit failed: {done.stderr[-200:]}")
        out = scope(tmp, f"{base}..HEAD")
    need("scope: full" in out, f"a code file in a long list read as docs only: {out.strip()!r}")
    return "a.py among 3,000 .md files -> full gate"


def deletion_only_runs_scan_only():
    """A push that only deletes a ref runs the secret scan and no gate; it
    used to fall back to upstream..HEAD and gate unrelated work. The scan is a
    stand-in that writes down what it was given; its refusal stops the push."""
    with tempfile.TemporaryDirectory() as tmp:
        base = gate_repo(tmp)
        marker = os.path.join(tmp, "gate-ran")
        write(tmp, "local-CI.sh", f"#!/bin/sh\ntouch '{marker}'\nexit 1\n")
        env = _clean_env()
        env["ANTS_GLOBAL_HOOKS"] = os.path.join(tmp, "shared-hooks")
        os.mkdir(env["ANTS_GLOBAL_HOOKS"])
        scan = os.path.join("shared-hooks", "pre-push")
        said = os.path.join(tmp, "scan-said")
        refs = f"(delete) {ZERO} refs/heads/gone {base}\n"

        def push(scan_answer):
            write(tmp, scan, f"#!/bin/sh\n{{ echo \"$@\"; cat; }} > '{said}'\nexit {scan_answer}\n")
            os.chmod(os.path.join(tmp, scan), 0o755)
            return subprocess.run(
                ["bash", os.path.join(".githooks", "pre-push"), "origin", "x"],
                cwd=tmp, input=refs, capture_output=True, text=True, env=env)
        hook, refused = push(0), push(1)
        ran = os.path.exists(marker)
        given = ""
        if os.path.exists(said):
            with open(said, encoding="utf-8") as fh:
                given = fh.read().rstrip("\n")
    need(not ran, "a deletion-only push started the gate")
    need(hook.returncode == 0, f"a deletion-only push was refused: {hook.stderr.strip()[-200:]!r}")
    need(given == f"--secrets-only origin\n{refs}".rstrip("\n"),
         f"the secret scan was not run on the pushed refs: {given!r}")
    need(refused.returncode != 0, "a push the secret scan refused went through")
    return "deletion-only push: scanned, gate not started; the scan can refuse it"


def push_starts_the_gate():
    """A real `git push` runs the gate with what is being pushed, and lands only
    if the gate passes. The remote is a scratch folder, the gate a stand-in that
    writes down what it was given."""
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as remote:
        base = gate_repo(tmp)
        need(git(remote, "init", "-q", "--bare").returncode == 0, "git init failed")
        git(tmp, "remote", "add", "origin", remote)
        env = _clean_env()
        env["ANTS_GLOBAL_HOOKS"] = os.path.join(tmp, "no-shared-hooks")
        said = os.path.join(tmp, ".git", "gate-said")

        def push(target, gate_answer):
            """-> (did the push land, the ranges and tips the gate was given)"""
            write(tmp, "local-CI.sh", f'#!/bin/sh\necho "$GATE_RANGES|$GATE_TIPS" > "{said}"\n'
                                      f"exit {gate_answer}\n")
            if os.path.exists(said):
                os.remove(said)
            done = subprocess.run(["git", "-C", tmp, "push", "-q", "origin", f"HEAD:{target}"],
                                  capture_output=True, text=True, env=env)
            if not os.path.exists(said):
                return done.returncode == 0, None
            with open(said, encoding="utf-8") as fh:
                return done.returncode == 0, fh.read().strip()

        new_refused = push("refs/heads/main", 1)
        new_passed = push("refs/heads/main", 0)
        tip = commit(tmp, "code.py", "x = 1\n")
        later = push("refs/heads/main", 1)
        os.chmod(os.path.join(tmp, ".githooks", "pre-push"), 0o644)
        skipped = push("refs/heads/other", 1)
    need(new_refused == (False, f"{base}|{base}"), f"a push of a new branch: {new_refused}")
    need(new_passed == (True, f"{base}|{base}"), f"a push the gate passed: {new_passed}")
    need(later == (False, f"{base}..{tip}|{tip}"), f"a push to a known branch: {later}")
    need(skipped == (True, None), "git ran a hook that is not executable, so the gate "
         "need not check for one")
    return "gate given the pushed range and tip; its refusal stops the push"


def unrunnable_hook_is_reported():
    """git skips a hook that is not executable, so the gate must not call the
    push hook wired."""
    with tempfile.TemporaryDirectory() as tmp:
        base = gate_repo(tmp)
        install(tmp, os.path.join(".githooks", "commit-msg"))
        wired = run_gate(tmp, "--force", GATE_RANGES=f"{base}..HEAD").stdout
        os.chmod(os.path.join(tmp, ".githooks", "pre-push"), 0o644)
        skipped = run_gate(tmp, "--force", GATE_RANGES=f"{base}..HEAD").stdout
    line = "push hook wired                  "
    need(line + "PASS" in wired, "three executable hooks were not called wired")
    need(line + "FAIL" in skipped, "a hook git skips was called wired")
    return "executable hooks pass; one that is not fails the gate"


def pushed_commits_are_read():
    """A leak committed and removed by a later commit in the same push is
    refused: each pushed commit is read, not only the tree at the tip."""
    with tempfile.TemporaryDirectory() as tmp:
        base = gate_repo(tmp)
        # Past the commit hook: the case is a leak that reached history anyway.
        commit(tmp, "notes.md", f"sample {FAKE_REF}\n", hooks=False)
        commit(tmp, "notes.md", "sample clean\n")
        with privacy_in(tmp, "no-dump-here.txt"), \
                contextlib.redirect_stdout(io.StringIO()):
            tree = verify_privacy.main([])
            commits = verify_privacy.main(["--commits", f"{base}..HEAD"])
        out = scope(tmp, f"{base}..HEAD")

        # The gate itself, with a dump beside it as on this machine. Only the
        # pushed commits hold the leak, on a docs push and on a full run.
        write(tmp, "lotto_sms_raw.txt", SYNTH_DUMP)
        docs = run_gate(tmp, GATE_RANGES=f"{base}..HEAD")
        code = run_gate(tmp, "--force", GATE_RANGES=f"{base}..HEAD")
        clean = run_gate(tmp, GATE_RANGES="HEAD~1..HEAD")
    need(clean.returncode == 0, f"a clean docs push was refused: {clean.stdout.strip()[-200:]!r}")
    need("verify_privacy.py                FAIL" in docs.stdout,
         "a docs push carried a leak that a later commit removed")
    need("verify_privacy.py                FAIL" in code.stdout,
         "a full run did not read the pushed commits")
    need(tree == 0, "the tip's tree is clean, yet the plain run failed - wrong scenario")
    need(commits == 1, "a leak in a pushed commit, removed later, passed --commits")
    need(f"commits: {base}..HEAD" in out,
         f"the gate does not hand the pushed range to the privacy check: {out.strip()!r}")
    return "leak added then removed: tree clean (0), pushed commits refused (1)"


def tip_not_head_refused():
    """The verifiers read the checked-out tree, so a push whose tip is not
    HEAD is refused rather than gated against the wrong code."""
    with tempfile.TemporaryDirectory() as tmp:
        base = gate_repo(tmp)
        git(tmp, "checkout", "-q", "-b", "other")
        other = commit(tmp, "code.py", "x = 1\n")
        git(tmp, "checkout", "-q", "-")
        head = commit(tmp, "lib.py", "y = 2\n")
        away = scope(tmp, f"{base}..{other}", other)
        real = run_gate(tmp, GATE_RANGES=f"{base}..{other}", GATE_TIPS=other)
        here = scope(tmp, f"{base}..{head}", head)
        git(tmp, "tag", "-a", "v9", "-m", "release")
        tag = git(tmp, "rev-parse", "v9").stdout.strip()
        need(tag != head, "the scratch tag is not annotated - wrong scenario")
        tagged = scope(tmp, f"{base}..{head} {tag}", f"{head} {tag}")
        git(tmp, "tag", "-a", "v8", "-m", "release", other)
        old = git(tmp, "rev-parse", "v8").stdout.strip()
        old_tag = scope(tmp, old, old)
    need("refuse" in away, f"a tip that is not HEAD was gated: {away.strip()!r}")
    need(real.returncode == 1 and "REFUSED - a ref being pushed is not HEAD" in real.stdout,
         f"the gate ran on a tip that is not HEAD: {real.stdout.strip()[-200:]!r}")
    need("refuse" not in here, f"a tip that IS HEAD was refused: {here.strip()!r}")
    need("refuse" not in tagged, f"an annotated tag on HEAD was refused: {tagged.strip()!r}")
    need("refuse" in old_tag, f"an annotated tag off HEAD was gated: {old_tag.strip()!r}")
    return "tip or tag not at HEAD refused; tip or tag at HEAD gated"


def uncommitted_code_refused():
    """A code push from a folder that is not what HEAD holds is refused: the
    verifiers would test the uncommitted code. A documentation-only push, a
    hand run and --force are not."""
    with tempfile.TemporaryDirectory() as tmp:
        base = gate_repo(tmp)
        docs = commit(tmp, "notes.md", "notes\n")
        tip = commit(tmp, "code.py", "x = 1\n")
        push = {"GATE_RANGES": f"{base}..{tip}", "GATE_TIPS": tip}
        write(tmp, "scratch.txt", "not source\n")
        clean = scope(tmp, push["GATE_RANGES"], tip)
        write(tmp, "helper.py", "y = 2\n")
        untracked = scope(tmp, push["GATE_RANGES"], tip)
        os.remove(os.path.join(tmp, "helper.py"))
        write(tmp, "code.py", "x = 2\n")
        real = run_gate(tmp, **push)
        by_hand = scope(tmp, push["GATE_RANGES"])
        forced = run_gate(tmp, "--force", "--scope", **push).stdout
        git(tmp, "checkout", "-q", "-B", "docs", docs)
        write(tmp, "README.md", "dirty\n")
        docs_push = scope(tmp, f"{base}..{docs}", docs)
    need("tree: ok" in clean, f"a tree with only a stray text file was refused: {clean.strip()!r}")
    need("tree: refuse" in untracked, f"an untracked .py was not seen: {untracked.strip()!r}")
    need(real.returncode == 1 and "REFUSED" in real.stdout and "code.py" in real.stdout,
         f"code was gated with an uncommitted change beside it: {real.stdout.strip()[-200:]!r}")
    for what, said in (("hand run", by_hand), ("--force run", forced), ("docs push", docs_push)):
        need("tree: ok" in said, f"a {what} was refused: {said.strip()!r}")
    return "changed and untracked code refused; docs, hand and --force runs not"


def renamed_code_is_not_docs():
    """A .py renamed to .md removes code, so the push is not documentation only."""
    with tempfile.TemporaryDirectory() as tmp:
        gate_repo(tmp)
        base = commit(tmp, "code.py", "x = 1\n")
        git(tmp, "mv", "code.py", "code.md")
        need(git(tmp, "commit", "-q", "-m", "rename").returncode == 0, "commit failed")
        out = scope(tmp, f"{base}..HEAD")
    need("scope: full" in out, f"a renamed .py read as docs only: {out.strip()!r}")
    return "code.py renamed to code.md -> full gate"


def every_master_commit_keeps_its_run():
    """GitHub drops a waiting run when a newer one joins its group, so on the
    default branch the group must hold the commit. Read as text: no YAML
    parser is in the standard library."""
    text = script_text(os.path.join(".github", "workflows", "ci.yml"))
    group = re.search(r"^  group: (.*)$", text, re.M)
    need(group is not None, "ci.yml has no concurrency group")
    assert group is not None
    need("github.event.repository.default_branch) && github.sha ||" in group.group(1),
         f"runs on the default branch share one group: {group.group(1)!r}")
    return "the default branch's group names the commit"


def builds_see_tracked_files_only():
    """tools/stage_sources.sh copies files git tracks and nothing else, and each
    build script mounts that copy, never the folder with the SMS dump in it."""
    tracked = ["android/app/Main.kt", "android/python-sources.txt", "VERSION", "serve.py",
               "page.py", "icons/a.svg", "fonts/a.woff2", "packaging/app.spec"]
    private = ["lotto_sms_raw.txt", "android/private.txt", "fonts/private.txt"]

    def stage(tmp, kind):
        done = subprocess.run(["bash", "tools/stage_sources.sh", kind], cwd=tmp,
                              capture_output=True, text=True, env=_clean_env())
        if done.returncode:
            return done.returncode, []
        top = os.path.join(tmp, done.stdout.strip())
        return 0, sorted(os.path.relpath(os.path.join(folder, name), top)
                         for folder, _, names in os.walk(top) for name in names)

    with tempfile.TemporaryDirectory() as tmp:
        need(git(tmp, "init", "-q").returncode == 0, "git init failed")
        install(tmp, "tools/stage_sources.sh")
        for name in tracked + private:
            os.makedirs(os.path.dirname(os.path.join(tmp, name)), exist_ok=True)
            write(tmp, name, "x\n")
        # No newline after the last line, which a plain read loop drops.
        write(tmp, "android/python-sources.txt", "# a comment\n\nserve.py\nicons/a.svg")
        git(tmp, "add", *tracked)
        android, appimage = stage(tmp, "android"), stage(tmp, "appimage")
        write(tmp, "new.py", "x\n")
        app_new, _ = stage(tmp, "appimage")
        write(tmp, "android/python-sources.txt", "serve.py\nnew.py\n")
        apk_new, _ = stage(tmp, "android")
    need(android == (0, sorted(["android/app/Main.kt", "android/python-sources.txt", "VERSION",
                                "serve.py", "icons/a.svg"])),
         f"the phone build was handed {android}")
    need(appimage == (0, sorted(["serve.py", "page.py", "icons/a.svg", "fonts/a.woff2",
                                 "packaging/app.spec"])),
         f"the AppImage build was handed {appimage}")
    need(apk_new == 1, "a listed file git does not track did not stop the phone build")
    need(app_new == 1, "an untracked module did not stop the AppImage build")

    for name, kind in (("build_apk.sh", "android"), ("build_appimage.sh", "appimage")):
        text = script_text(os.path.join("tools", name))
        need(f"STAGE=$(tools/stage_sources.sh {kind})" in text, f"{name} does not stage its sources")
        runs = re.findall(r"^podman run (?:.*\\\n)*.*", text, re.M)
        need(len(runs) == 1, f"{name} holds {len(runs)} podman runs, not one")
        mounts = re.findall(r'-v "([^"]*):/src"', runs[0])
        need(mounts == ["$PWD/$STAGE"] and '"$PWD:' not in runs[0], f"{name} mounts {mounts} as /src")
        need(name == "build_apk.sh" or "--network=none" in runs[0], f"{name} gives the build a network")
    return "untracked files left out or refused; both builds mount the copy"


def message_with_reference_refused():
    """A commit MESSAGE carrying a reference is refused by commit-msg."""
    with tempfile.TemporaryDirectory() as tmp:
        scratch_repo(tmp)
        hook = os.path.join(REPO, ".githooks", "commit-msg")
        if os.path.exists(hook):
            shutil.copy2(hook, os.path.join(tmp, ".githooks", "commit-msg"))
        write(tmp, "notes.md", "clean\n")
        git(tmp, "add", "notes.md")
        refused = git(tmp, "commit", "-q", "-m", f"see {FAKE_REF}")
        need(refused.returncode != 0, "a commit message carrying a reference went through")
        clean = git(tmp, "commit", "-q", "-m", "clean message")
        need(clean.returncode == 0,
             "a clean message was refused: " + (clean.stdout + clean.stderr).strip()[-200:])
    return "reference in message refused, clean message recorded"


def every_message_line_is_read():
    """A "#" line, or text below a scissors line, that git records is read.

    With -m no editor runs and git records both. After an editor, the text
    below the scissors line is only the diff being shown, so a commit that
    removes a leak must still go through.
    """
    cut = "# " + "-" * 24 + " >8 " + "-" * 24
    with tempfile.TemporaryDirectory() as tmp:
        write(tmp, "comment.txt", f"fix\n\n# see {FAKE_REF}\n")
        write(tmp, "below.txt", f"fix\n\n{cut}\nsee {FAKE_REF}\n")

        def answer(name, editor):
            with privacy_in(tmp, "no-dump-here.txt"), \
                    contextlib.redirect_stdout(io.StringIO()):
                os.environ["GIT_EDITOR"] = editor
                try:
                    return verify_privacy.main(["--message", os.path.join(tmp, name)])
                finally:
                    del os.environ["GIT_EDITOR"]
        need(answer("comment.txt", ":") == 1, "a reference on a # line passed")
        need(answer("below.txt", ":") == 1,
             "a reference below a scissors line passed, with no editor used")
        need(answer("below.txt", "vi") == 0, "the diff an editor showed was read as the message")

        # The same through git, whose GIT_EDITOR the rule rests on.
        scratch_repo(tmp)
        write(tmp, "notes.md", f"sample {FAKE_REF}\n")
        git(tmp, "add", "notes.md")
        git(tmp, "commit", "-q", "-m", "leak", "--no-verify")
        shutil.copy2(os.path.join(REPO, ".githooks", "commit-msg"),
                     os.path.join(tmp, ".githooks", "commit-msg"))
        refused = git(tmp, "commit", "-q", "--allow-empty", "-m", f"fix\n\n# see {FAKE_REF}")
        need(refused.returncode != 0, "git recorded a # line carrying a reference")
        write(tmp, "notes.md", "sample clean\n")
        git(tmp, "add", "notes.md")
        write(tmp, "editor.sh", 'printf "remove it\\n" | cat - "$1" > "$1.new" && mv "$1.new" "$1"\n')
        editor = "sh " + os.path.join(tmp, "editor.sh")
        done = git(tmp, "-c", f"core.editor={editor}", "commit", "-q", "-v")
        need(done.returncode == 0, "a commit -v that removes a leak was refused: "
             + (done.stdout + done.stderr).strip()[-200:])
    return "# line and text below scissors refused; commit -v removing a leak recorded"


def names_and_tags_are_read():
    """A reference in a file's name or an annotated tag's message is refused:
    both leave the machine with the push."""
    def run(*args):
        with privacy_in(tmp, "no-dump-here.txt"), \
                contextlib.redirect_stdout(io.StringIO()):
            return verify_privacy.main(list(args))

    with tempfile.TemporaryDirectory() as tmp:
        base = gate_repo(tmp)
        commit(tmp, f"{FAKE_REF}.txt", "clean\n", hooks=False)
        named = run()
        git(tmp, "rm", "-q", f"{FAKE_REF}.txt")
        git(tmp, "commit", "-q", "-m", "remove it")
        need(run() == 0, "the tree is clean, yet the plain run failed - wrong scenario")
        pushed = run("--commits", f"{base}..HEAD")

        # No commit is new to the remote: only the tags are.
        git(tmp, "update-ref", "refs/remotes/origin/master", "HEAD")
        git(tmp, "tag", "-a", "v1", "-m", "release")
        git(tmp, "tag", "-a", "v2", "-m", f"see {FAKE_REF}")
        git(tmp, "tag", "-a", "v3", "-m", "outer", "v2")
        tags = {t: run("--commits", f"{git(tmp, 'rev-parse', t).stdout.strip()} --not --remotes")
                for t in ("v1", "v2", "v3")}
        moved = run("--commits", f"{base}..{git(tmp, 'rev-parse', 'v3').stdout.strip()}")
    need(named == 1, "a tracked file named after a reference passed")
    need(pushed == 1, "a file name one pushed commit adds and another removes passed")
    need(tags["v1"] == 0, "a clean tag was refused")
    need(tags["v2"] == 1, "a reference in a pushed tag's message passed")
    need(tags["v3"] == 1 and moved == 1, "a tag that names a leaking tag passed")
    return "file name refused in the tree and in a push; tag messages read"


def unknown_option_refused():
    """A mistyped option, or one with no value, stops the run. Read as nothing,
    it would drop the check it asked for and pass."""
    with tempfile.TemporaryDirectory() as tmp:
        need(git(tmp, "init", "-q").returncode == 0, "git init failed")
        write(tmp, "clean.md", "clean\n")
        git(tmp, "add", "clean.md")
        for args in (["--require-contents"], ["--require"], ["--message"], ["--commits"], ["x"]):
            with privacy_in(tmp, "no-dump-here.txt"), \
                    contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                try:
                    code = verify_privacy.main(args)
                except SystemExit as exc:
                    code = exc.code
            need(code == 2, f"{args} exited {code}, not 2")
    return "five bad command lines each exit 2"


# --- the content match (LOTTO-0131) ----------------------------------------
# A synthetic dump holding every IDENTIFYING shape, with values no real SMS can
# carry (R99.00, 1970, the ball 99), as verify_watch.py's fixtures do.

SYNTH_DUMP = ("Played R99.00 Lotto for 1 draw(s)\nDate 01/01/1970 to 01/01/1970\n"
              "A: 99 99 99 99 99 99\nB: 99 99 99 99 99 99\n"
              "Played R99.00 Powerball\nDate 01 Jan 1970\n"
              "Row: 0 address=x, date=000000000000, body=The winnings of R99.00\n"
              "R99.00 paid from Acc. 0000 to x. Acl bal R99.00\n")


def pasted_line_with_extra_words_found():
    """A real header pasted with words after it is still found: the dump's
    match is searched for in the file, not only the file's in the dump."""
    with tempfile.TemporaryDirectory() as tmp:
        need(git(tmp, "init", "-q").returncode == 0, "git init failed")
        write(tmp, "dump.txt", SYNTH_DUMP)
        write(tmp, "notes.md", "Played R99.00 Lotto for 1 draw today\n")
        write(tmp, "clean.md", "nothing from the dump\n")
        git(tmp, "add", "notes.md", "clean.md")
        buf = io.StringIO()
        with privacy_in(tmp, "dump.txt"), contextlib.redirect_stdout(buf):
            rc = verify_privacy.main([])
    out = buf.getvalue()
    need("DEAD PATTERN" not in out, f"the synthetic dump misses a pattern: {out.strip()!r}")
    need(rc == 1 and "notes.md" in out,
         f"a dump header with a word after it was not found: {out.strip()!r}")
    need("clean.md" not in out, f"a clean file was reported: {out.strip()!r}")
    return "header plus ' today' found; clean file not reported"


def every_board_and_amount_found():
    """A board line is found whatever its letter, a header whatever its commas,
    and a reference whatever stands before it."""
    dump = (SYNTH_DUMP + f"C: 99 99 99 99 99 -99\nZ: 99 98 99 98 99 98\nRef:{FAKE_REF}\n"
            "Played R9,999.00 Lotto for 1 draw(s)\n")
    leaks = {
        "third.md": "C: 99 99 99 99 99 -99\n",
        "last.md": "my line _Z: 99 98 99 98 99 98_\n",
        "comma.md": "Played R9,999.00 Lotto for 1 draw(s)\n",
        "joined.md": f"ticket_{FAKE_REF}\n",
        "bare.md": f"my number is {FAKE_REF[3:]}\n",
    }
    with tempfile.TemporaryDirectory() as tmp:
        need(git(tmp, "init", "-q").returncode == 0, "git init failed")
        write(tmp, "dump.txt", dump)
        write(tmp, "clean.md", "D: 11 12 13 14 15 16\nUTC: 99 99\nPlayed R8,888.00 Lotto\n"
                               "22222222222\n")
        for name, text in leaks.items():
            write(tmp, name, text)
        git(tmp, "add", "clean.md", *leaks)
        buf = io.StringIO()
        with privacy_in(tmp, "dump.txt"), contextlib.redirect_stdout(buf):
            verify_privacy.main([])
    out = buf.getvalue()
    missed = [name for name in leaks if f"LEAK {name}" not in out]
    need(not missed, f"text from the dump was not found in {missed}")
    need("clean.md" not in out, f"values the dump does not hold were reported: {out.strip()!r}")
    return "lines C and Z, a comma amount, a joined and a bare reference each found"


def other_encoding_is_read():
    """A leak saved as UTF-16, which some editors and exports write, is refused
    in the working copy, the index and a pushed commit."""
    with tempfile.TemporaryDirectory() as tmp:
        base = gate_repo(tmp)
        with open(os.path.join(tmp, "notes.txt"), "w", encoding="utf-16") as fh:
            fh.write(f"sample {FAKE_REF}\n")
        git(tmp, "add", "notes.txt")

        def answer(*args):
            with privacy_in(tmp, "no-dump-here.txt"), \
                    contextlib.redirect_stdout(io.StringIO()):
                return verify_privacy.main(list(args))
        got = {"working copy": answer(), "index": answer("--staged")}
        git(tmp, "commit", "-q", "-m", "leak", "--no-verify")
        git(tmp, "rm", "-q", "notes.txt")
        git(tmp, "commit", "-q", "-m", "remove it")
        need(answer() == 0, "the tree is clean, yet the plain run failed - wrong scenario")
        got["pushed commit"] = answer("--commits", f"{base}..HEAD")
    passed = [where for where, code in got.items() if code != 1]
    need(not passed, f"a UTF-16 leak passed in the {passed}")
    return "UTF-16 leak refused in the working copy, the index and a push"


def bank_line_without_reference_found():
    """A payout, account number, balance or dump header is found with its
    reference scrubbed: none of them is a board, a price or a draw date."""
    leaks = {
        "payout.md": "The winnings of R99.00 for ticket ref: (scrubbed)\n",
        "account.md": "paid from Acc. 0000 to (scrubbed)\n",
        "balance.md": "Acl bal R99.00\n",
        "header.md": "address=x, date=000000000000, body=(scrubbed)\n",
    }
    with tempfile.TemporaryDirectory() as tmp:
        need(git(tmp, "init", "-q").returncode == 0, "git init failed")
        write(tmp, "dump.txt", SYNTH_DUMP)
        write(tmp, "clean.md", "winnings of R98.00, Acc. 1111, Acl bal R98.00\n")
        for name, text in leaks.items():
            write(tmp, name, text)
        git(tmp, "add", "clean.md", *leaks)
        buf = io.StringIO()
        with privacy_in(tmp, "dump.txt"), contextlib.redirect_stdout(buf):
            verify_privacy.main([])
    out = buf.getvalue()
    missed = [name for name in leaks if f"LEAK {name}" not in out]
    need(not missed, f"bank text from the dump was not found in {missed}")
    need("clean.md" not in out, f"values the dump does not hold were reported: {out.strip()!r}")
    return "payout, account, balance and dump header each found"


def ci_output_is_withheld():
    """On the CI lane the gate never prints what verify_privacy.py matched: that
    log is public. The local run is the control that it would have."""
    with tempfile.TemporaryDirectory() as tmp:
        base = gate_repo(tmp)
        commit(tmp, "notes.md", f"sample {FAKE_REF}\n", hooks=False)
        public = run_gate(tmp, "--ci")
        write(tmp, "lotto_sms_raw.txt", SYNTH_DUMP)
        local = run_gate(tmp, "--force", GATE_RANGES=f"{base}..HEAD")
    # The message must not quote the output: this case runs on that same runner.
    need(FAKE_REF not in public.stdout + public.stderr, "the CI lane printed the text it matched")
    need(FAKE_REF in local.stdout, "the local run did not show the match - wrong scenario")
    need("output withheld" in public.stdout and public.returncode == 1,
         "the CI lane did not fail and say its output is withheld")
    return "leak fails both lanes; only the local one shows it"


def privacy_label_is_one_constant():
    """local-CI.sh withholds verify_privacy's output on the CI lane by
    comparing its label. Typed by hand in several places, a rename of one
    copy silently turned the withholding off; it must be one constant."""
    with open(os.path.join(REPO, "local-CI.sh"), encoding="utf-8") as fh:
        text = fh.read()
    count = text.count('"verify_privacy.py"')
    need(count == 1, f'the label "verify_privacy.py" is typed {count} times in local-CI.sh, not once')
    need("PRIVACY_LABEL=" in text, "local-CI.sh defines no PRIVACY_LABEL")
    return "label typed once, as PRIVACY_LABEL"


CASES = [
    ("staged_copy_is_read", "LOTTO-0004", staged_copy_is_read),
    ("hook_refuses_commit", "LOTTO-0004", hook_refuses_commit),
    ("new_ref_reads_its_commits", "LOTTO-0110", new_ref_reads_its_commits),
    ("unknown_remote_sha_runs_all", "LOTTO-0110", unknown_remote_sha_runs_all),
    ("long_file_list_keeps_its_code", "0007(aa)", long_file_list_keeps_its_code),
    ("deletion_only_runs_scan_only", "LOTTO-0110", deletion_only_runs_scan_only),
    ("push_starts_the_gate", "LOTTO-0174", push_starts_the_gate),
    ("unrunnable_hook_is_reported", "LOTTO-0174", unrunnable_hook_is_reported),
    ("pushed_commits_are_read", "LOTTO-0109", pushed_commits_are_read),
    ("tip_not_head_refused", "LOTTO-0109", tip_not_head_refused),
    ("uncommitted_code_refused", "LOTTO-0174", uncommitted_code_refused),
    ("renamed_code_is_not_docs", "LOTTO-0174", renamed_code_is_not_docs),
    ("every_master_commit_keeps_its_run", "LOTTO-0174", every_master_commit_keeps_its_run),
    ("builds_see_tracked_files_only", "LOTTO-0174", builds_see_tracked_files_only),
    ("message_with_reference_refused", "LOTTO-0109", message_with_reference_refused),
    ("every_message_line_is_read", "LOTTO-0174", every_message_line_is_read),
    ("names_and_tags_are_read", "LOTTO-0174", names_and_tags_are_read),
    ("unknown_option_refused", "LOTTO-0174", unknown_option_refused),
    ("every_board_and_amount_found", "LOTTO-0174", every_board_and_amount_found),
    ("other_encoding_is_read", "LOTTO-0178", other_encoding_is_read),
    ("pasted_line_with_extra_words_found", "LOTTO-0131", pasted_line_with_extra_words_found),
    ("bank_line_without_reference_found", "LOTTO-0154", bank_line_without_reference_found),
    ("ci_output_is_withheld", "LOTTO-0174", ci_output_is_withheld),
    ("privacy_label_is_one_constant", "LOTTO-0131", privacy_label_is_one_constant),
]

# Each break must make exactly the named case fail.
BREAKS = {
    "staged_reads_working_copy": "staged_copy_is_read",
    "hook_skips_check": "hook_refuses_commit",
    "hook_reads_working_copy": "hook_refuses_commit",
    "docs_push_unread": "pushed_commits_are_read",
    "code_push_unread": "pushed_commits_are_read",
    "other_tip_gated": "tip_not_head_refused",
    "secret_scan_dropped": "deletion_only_runs_scan_only",
    "secret_scan_ignored": "deletion_only_runs_scan_only",
    "push_starts_no_gate": "push_starts_the_gate",
    "push_range_is_empty": "push_starts_the_gate",
    "hook_mode_unchecked": "unrunnable_hook_is_reported",
    "ci_prints_the_match": "ci_output_is_withheld",
    "uncommitted_code_gated": "uncommitted_code_refused",
    "untracked_code_unseen": "uncommitted_code_refused",
    "renamed_code_unseen": "renamed_code_is_not_docs",
    "master_runs_share_a_group": "every_master_commit_keeps_its_run",
    "apk_takes_unlisted_by_git": "builds_see_tracked_files_only",
    "last_source_line_dropped": "builds_see_tracked_files_only",
    "appimage_takes_untracked": "builds_see_tracked_files_only",
    "appimage_mounts_the_folder": "builds_see_tracked_files_only",
    "appimage_has_network": "builds_see_tracked_files_only",
    "comment_lines_skipped": "every_message_line_is_read",
    "scissors_always_cut": "every_message_line_is_read",
    "diff_read_as_message": "every_message_line_is_read",
    "file_names_skipped": "names_and_tags_are_read",
    "tag_messages_skipped": "names_and_tags_are_read",
    "options_guessed": "unknown_option_refused",
    "two_board_letters_only": "every_board_and_amount_found",
    "amount_without_commas": "every_board_and_amount_found",
    "reference_needs_a_space": "every_board_and_amount_found",
    "bare_reference_unread": "every_board_and_amount_found",
    "zero_bytes_kept": "other_encoding_is_read",
}

BROKEN = None


def _apply_break(name):
    """Scoped to the case the break names, as in verify_periods.py."""
    if name == "staged_reads_working_copy":
        real = verify_privacy.read_text

        def patched(rel, staged):
            if ACTIVE_CASE != BREAKS[name]:
                return real(rel, staged)
            return real(rel, False)

        verify_privacy.read_text = patched
    elif name in ("comment_lines_skipped", "scissors_always_cut", "diff_read_as_message"):
        real_message = verify_privacy.message_text

        def misread(path):
            if name == "scissors_always_cut":
                editor = os.environ.get("GIT_EDITOR")
                os.environ["GIT_EDITOR"] = "vi"
                try:
                    return real_message(path)
                finally:
                    if editor is not None:
                        os.environ["GIT_EDITOR"] = editor
            if name == "diff_read_as_message":
                with open(path, encoding="utf-8") as fh:
                    return fh.read()
            return "\n".join(line for line in real_message(path).splitlines()
                             if not line.startswith("#"))
        verify_privacy.message_text = misread
    elif name == "file_names_skipped":
        real_scan = verify_privacy.scan
        verify_privacy.scan = lambda where, *rest: (
            0 if where.endswith("name") else real_scan(where, *rest))
    elif name == "tag_messages_skipped":
        verify_privacy.tag_texts = lambda spec: iter(())
    elif name == "options_guessed":
        real_options = verify_privacy.options
        verify_privacy.options = lambda argv: real_options(
            [] if ACTIVE_CASE == BREAKS[name] else argv)
    elif name in ("two_board_letters_only", "amount_without_commas"):
        board, amount, *rest = verify_privacy.IDENTIFYING
        if name == "two_board_letters_only":
            board = re.compile(r"[AB]: (?:\d\d[ -]?)+")
        else:
            amount = re.compile(r"Played R[\d.]+ [A-Za-z0-9 ]+")
        verify_privacy.IDENTIFYING = (board, amount, *rest)
    elif name == "reference_needs_a_space":
        verify_privacy.REFERENCE = re.compile(r"\bVAS[0-9]{6,}", re.I)
    elif name == "bare_reference_unread":
        verify_privacy.BARE_NUMBER = re.compile(r"(?!)")
    elif name == "zero_bytes_kept":
        verify_privacy.as_text = lambda data: data.decode("utf-8", "replace")
    # hook_skips_check is applied inside its case, and SCRIPT_BREAKS by
    # script_text(), both to the scratch repository's copy.


def main(argv):
    if "--list" in argv:
        for name, inv, _ in CASES:
            print(f"{inv}  {name}")
        print("\nbreaks:")
        for b, case in sorted(BREAKS.items()):
            print(f"  --break {b:30} -> {case} must FAIL")
        return 0

    global ACTIVE_CASE, BROKEN
    for i, a in enumerate(argv):
        if a == "--break":
            BROKEN = argv[i + 1]
            if BROKEN not in BREAKS:
                print(f"unknown break {BROKEN!r}; --list shows them")
                return 2
            _apply_break(BROKEN)
            print(f"BREAK {BROKEN}: {BREAKS[BROKEN]} must FAIL\n")

    failed = []
    for name, inv, fn in CASES:
        ACTIVE_CASE = name
        try:
            detail = fn()
            print(f"  {inv}  {name:34} PASS  {detail}")
        except AssertionError as e:
            failed.append(name)
            print(f"  {inv}  {name:34} FAIL  {e}")

    print()
    if BROKEN:
        want = BREAKS[BROKEN]
        if failed == [want]:
            print(f"RED-TEST OK: {want} failed under --break {BROKEN}")
            return 0
        if want in failed:
            others = [f for f in failed if f != want]
            print(f"RED-TEST TOO COARSE: {BROKEN} also reddened {others}")
            return 1
        print(f"RED-TEST FAILED: {want} still passes under --break {BROKEN}")
        return 1
    if failed:
        print(f"{len(failed)} of {len(CASES)} FAILED: {', '.join(failed)}")
        return 1
    print(f"all {len(CASES)} cases pass")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
