#!/usr/bin/env python3
"""LOTTO-0015 INV-105 to INV-109: where a frozen build keeps things, and how it
starts its helpers. LOTTO-0106 INV-128: where the Android app keeps them.
LOTTO-0113: how every state file is written (paths.write_atomic()).
LOTTO-0106 INV-124: the phone's file list covers what its Python imports.
INV-162: the messages are readable by the owner alone.

    python3 tools/verify_paths.py            # every case
    python3 tools/verify_paths.py --list
    python3 tools/verify_paths.py --break own_dump_path   # RED-TEST: must FAIL

Needs no personal data and no built AppImage, so it runs on both lanes. Every
path is fixed at import, so each set-up runs in a FRESH interpreter that sets
sys.frozen and sys._MEIPASS before importing anything of the project's
(spec §5). A break is applied inside that interpreter, after the import it
simulates a defect in.
"""

import ast
import os
import shutil
import subprocess
import sys
import tempfile

import verify_apk

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BREAK = os.environ.get("LOTTO_BREAK") or ""

# The child: argv is ROOT, case, mode ("frozen", "android" or "source"), bundle
# folder.
# EXPECT_DATA in its environment is the data folder the case expects.
CHILD = r'''
import base64, os, sys
ROOT, CASE, MODE, BUNDLE = sys.argv[1:5]
BREAK = os.environ.get("LOTTO_BREAK", "")
EXPECT = os.environ.get("EXPECT_DATA", "")
if MODE == "frozen":
    sys.frozen = True
    sys._MEIPASS = BUNDLE
if MODE == "android":
    sys.platform = "android"
sys.path.insert(0, ROOT)


def need(cond, msg):
    if not cond:
        sys.stderr.write(msg + "\n")
        raise SystemExit(3)  # a failed check; a crash exits 1


def data_paths():
    import backfill, history, results, serve, supervise, watch_sms  # noqa: E401
    import paths
    if BREAK == "own_dump_path":
        watch_sms.DUMP = os.path.join(ROOT, "lotto_sms_raw.txt")
    need(paths.DATA == EXPECT, f"paths.DATA is {paths.DATA}, want {EXPECT}")
    aliases = {
        "backfill.CACHE": backfill.CACHE, "backfill.ARCHIVE": backfill.ARCHIVE,
        "history.ARCHIVE": history.ARCHIVE,
        "watch_sms.DUMP": watch_sms.DUMP, "watch_sms.THREADS": watch_sms.THREADS,
        "watch_sms.lock_path()": watch_sms.lock_path(watch_sms.DUMP),
        "serve.DUMP": serve.DUMP, "supervise.DUMP": supervise.DUMP,
        "paths.ACCEPTED": paths.ACCEPTED, "serve.ACCEPTED": serve.ACCEPTED,
        "paths.MODEL": paths.MODEL,
        "results.CACHE": results.CACHE,
    }
    for name, p in aliases.items():
        need(os.path.dirname(p) == EXPECT, f"{name} is {p}, not under {EXPECT}")
    if MODE == "frozen":
        need(not os.path.exists(EXPECT), "importing the modules created the data folder")


def paths_with(old, new):
    """Import paths.py with `old` replaced: its paths are fixed at import, so a
    break puts its defect into the source."""
    import types
    src = open(os.path.join(ROOT, "paths.py")).read()
    if old not in src:
        raise RuntimeError("BREAK ANCHOR GONE: paths.py changed")
    mod = types.ModuleType("paths")
    mod.__file__ = os.path.join(ROOT, "paths.py")
    exec(compile(src.replace(old, new), mod.__file__, "exec"), mod.__dict__)
    sys.modules["paths"] = mod


def data_override():
    anchor = {"override_ignored": ('_absolute_env("LOTTO_DATA_DIR")', "None"),
              "relative_xdg_kept": ('_absolute_env("XDG_DATA_HOME")',
                                    'os.environ.get("XDG_DATA_HOME")')}.get(BREAK)
    if anchor:
        paths_with(*anchor)
    import paths
    need(paths.DATA == EXPECT, f"paths.DATA is {paths.DATA}, want {EXPECT}")
    need(os.path.dirname(paths.DUMP) == EXPECT, f"paths.DUMP is {paths.DUMP}")


def resources_from_bundle():
    import paths
    if BREAK == "icon_from_data":
        paths.resource = lambda *p: os.path.join(paths.DATA, *p)
    import serve
    import tray
    icon = serve.APP_ICON and base64.b64decode(serve.APP_ICON.split(",", 1)[1])
    font = serve.APP_FONT and base64.b64decode(serve.APP_FONT.split(",", 1)[1])
    need(icon == b"<svg>bundle</svg>", f"the page icon was read from elsewhere: {icon!r}")
    need(font == b"bundle-font", f"the typeface was read from elsewhere: {font!r}")
    for name in ("ICON_RUNNING", "ICON_STOPPED"):
        p = getattr(tray, name)
        need(p.startswith(BUNDLE + os.sep), f"tray.{name} is {p}, not in the bundle")


def android_form():
    if BREAK == "android_data_is_code":
        # LOTTO-0106 INV-128's defect: DATA tests FROZEN alone.
        paths_with("if FROZEN or ANDROID else", "if FROZEN else")
    import paths
    need(paths.ANDROID and not paths.FROZEN, "sys.platform 'android' is not read as Android")
    here = os.path.realpath(ROOT)
    need(os.path.realpath(paths.RESOURCES) == here,
         f"paths.RESOURCES is {paths.RESOURCES}, not the code folder")
    need(os.path.realpath(paths.DATA) != here, "paths.DATA is the code folder")
    data_paths()


def child_commands():
    import paths
    import supervise
    calls = []

    class Child:
        def poll(self):
            return None

    def popen(cmd, **kw):
        calls.append((cmd, kw.get("cwd")))
        return Child()

    supervise.subprocess.Popen = popen
    if BREAK == "frozen_spawns_script":
        supervise.child_command = lambda name, *a: [
            sys.executable, os.path.join(supervise.HERE, supervise.SCRIPT[name]), *a]
    if BREAK == "cwd_is_code":
        paths.DATA = supervise.HERE
    supervise.Supervisor().start()
    supervise.SmsWatch().start()
    if MODE == "frozen":
        want = [[sys.executable, "serve"], [sys.executable, "watch"]]
    else:
        want = [[sys.executable, os.path.join(ROOT, "serve.py")],
                [sys.executable, os.path.join(ROOT, "watch_sms.py")]]
    need([c for c, _ in calls] == want, f"spawned {[c for c, _ in calls]}, want {want}")
    for cmd, cwd in calls:
        need(cwd == EXPECT, f"{cmd[1:]} started in {cwd}, want {EXPECT}")


def autostart_exec():
    import serve
    if BREAK == "autostart_names_mount":
        serve.autostart_exec = lambda: f'"{sys.executable}"'
    if BREAK == "autostart_path_raw":
        serve._exec_arg = lambda path: f'"{path}"'
    serve.write_settings({"autostart": True})
    with open(serve.autostart_path(), encoding="utf-8") as fh:
        lines = [ln for ln in fh.read().splitlines() if ln.startswith("Exec=")]
    want = os.environ.get("APPIMAGE") or sys.executable
    need([exec_path(ln[len("Exec="):]) for ln in lines] == [want],
         f"the autostart entry has {lines}, which does not name {want!r}")


def exec_path(value):
    """The one program a desktop reads from an Exec value, by the Desktop Entry
    rules: the string's own escapes, then the quoted argument's, then %%."""
    text = value.replace("\\\\", "\\")
    need(len(text) > 1 and text[0] == text[-1] == '"', f"Exec is not quoted: {value}")
    out, i, inner = "", 0, text[1:-1]
    while i < len(inner):
        ch = inner[i]
        if ch == "\\" or ch == "%":
            i += 1
            after = inner[i:i + 1]
            need(after and (after in '"`$\\' if ch == "\\" else after == "%"),
                 f"a bare {ch} in Exec: {value}")
            ch = after
        else:
            need(ch not in '"`$', f"an unescaped {ch} in Exec: {value}")
        out += ch
        i += 1
    return out


def autostart_follows():
    import serve
    if BREAK == "autostart_version_kept":
        serve.refresh_autostart = lambda: None
    if BREAK == "autostart_takes_source":
        serve.SOURCE_ENTRY = "no such name"

    class Server:
        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            pass

    os.environ["LOTTO_NO_BUILD"] = "1"
    serve.make_server = lambda *a, **k: (Server(), None)
    entry = serve.autostart_path()

    def after_start(text):
        with open(entry, "w", encoding="utf-8") as fh:
            fh.write(text)
        serve.main()
        with open(entry, encoding="utf-8") as fh:
            return fh.read()

    serve.main()
    need(not os.path.exists(entry), "starting the app turned start-at-login on")
    serve.write_settings({"autostart": True})
    with open(entry, encoding="utf-8") as fh:
        fresh = fh.read() + "Hidden=true\n"
    now = 'Exec="' + os.environ["APPIMAGE"] + '"'
    need(now in fresh, f"the entry does not hold {now}")
    old = fresh.replace(now, 'Exec="/opt/fixture/LottoTracker-older-x86_64.AppImage"')
    need(after_start(old) == fresh,
         "after an update the entry still names the old file, or lost another line")
    source = fresh.replace(now, 'Exec="/usr/bin/python3" "/src/tray.py"')
    need(after_start(source) == source, "the entry of a source checkout was taken over")


def host_env():
    import supervise
    os.environ["LD_LIBRARY_PATH"] = "/bundle/lib"
    os.environ["LD_LIBRARY_PATH_ORIG"] = "/host/lib"
    if MODE == "source":
        need(supervise.host_env() == dict(os.environ),
             "a source run changed the environment it hands on")
        return
    need(supervise.host_env().get("LD_LIBRARY_PATH") == "/host/lib",
         "the host's LD_LIBRARY_PATH was not restored from LD_LIBRARY_PATH_ORIG")
    del os.environ["LD_LIBRARY_PATH_ORIG"]
    need("LD_LIBRARY_PATH" not in supervise.host_env(),
         "with no LD_LIBRARY_PATH_ORIG, the bundle's LD_LIBRARY_PATH was kept")
    os.environ["LD_LIBRARY_PATH_ORIG"] = "/host/lib"
    # The runtime hooks' search paths: the bundle's entries go, the host's stay.
    os.environ["XDG_DATA_DIRS"] = os.pathsep.join(
        [os.path.join(BUNDLE, "share"), "/usr/local/share/", "/usr/share/"])
    os.environ["QT_PLUGIN_PATH"] = os.path.join(BUNDLE, "PySide6", "Qt", "plugins")
    if BREAK == "bundle_paths_kept":
        supervise.BUNDLE_PATH_VARS = ()
    got = supervise.host_env()
    need(got.get("XDG_DATA_DIRS") == os.pathsep.join(["/usr/local/share/", "/usr/share/"]),
         f"XDG_DATA_DIRS handed on as {got.get('XDG_DATA_DIRS')!r}")
    need("QT_PLUGIN_PATH" not in got, "the bundle's QT_PLUGIN_PATH was handed on")
    seen = {}

    class Child:
        def wait(self, timeout=None):
            return 0

    def popen(cmd, **kw):
        seen["env"] = kw.get("env")
        return Child()

    supervise.shutil.which = lambda name: "/usr/bin/" + name
    supervise.subprocess.Popen = popen
    if BREAK == "browser_bundle_env":
        supervise.host_env = lambda: None  # Popen's env=None: the bundle's own
    supervise.open_browser("http://127.0.0.1:1")
    env = seen.get("env")
    need(env is not None and env.get("LD_LIBRARY_PATH") == "/host/lib",
         "open_browser() handed the browser the bundle's library path")


def state_writes():
    if BREAK == "write_no_fsync":
        paths_with("os.fsync(fh.fileno())", "pass")
    import contextlib
    import io
    import json
    import stat
    import backfill, serve, supervise, watch_sms  # noqa: E401
    import paths
    os.makedirs(paths.DATA, exist_ok=True)
    os.umask(0o022)  # the common default, under which open() makes 0644
    key = {"ref": "VAS00000000000", "game": "lotto", "plus_flag": 0,
           "pool_id": 0, "line": "A", "date": "2026-07-01"}
    store = json.dumps({"version": 1, "accepted": [key]})
    backfill.build = lambda years=None: {}

    def keep_model():
        """It never raises: a write that failed is said on stderr instead."""
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            serve.keep_model(paths.MODEL, {"entries": []}, "2026-07-01")
        if said.getvalue():
            raise OSError(said.getvalue())

    if BREAK == "model_written_in_place":
        real_write = paths.write_atomic

        def in_place(path, text):
            if path != paths.MODEL:
                return real_write(path, text)
            with open(path, "w") as fh:
                fh.write(text)
        paths.write_atomic = in_place
    # (name, the file it replaces, what that file held, the write)
    writers = [
        ("supervise._write_warned", supervise.expiry_state_path(), "{}",
         lambda: supervise._write_warned(supervise.expiry_state_path(), [])),
        ("watch_sms.write_threads", watch_sms.THREADS, "[]",
         lambda: watch_sms.write_threads({1}, watch_sms.THREADS)),
        ("serve.write_accepted", serve.ACCEPTED, store,
         lambda: serve.write_accepted(key, False, [])),
        ("serve.write_settings", supervise.settings_path(), "{}",
         lambda: serve.write_settings({"open_on_start": True})),
        ("backfill.write_archive", backfill.ARCHIVE, "{}", backfill.write_archive),
        ("watch_sms.write_caught_up", watch_sms.caught_up_path(watch_sms.DUMP), "1",
         lambda: watch_sms.write_caught_up(5, watch_sms.DUMP)),
        ("serve.keep_model", paths.MODEL, "{}", keep_model),
    ]
    real_fsync = os.fsync
    for name, path, old, write in writers:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(old)
        modes = []

        def fsync(fd):
            modes.append(stat.S_IMODE(os.fstat(fd).st_mode))
            real_fsync(fd)

        os.fsync = fsync
        try:
            write()
        finally:
            os.fsync = real_fsync
        need(modes, f"{name}: nothing was fsynced before the rename")
        need(modes[0] == 0o600, f"{name}: the new file was {oct(modes[0])} "
             "when its bytes reached the disk, not 0600")
        got = stat.S_IMODE(os.stat(path).st_mode)
        need(got == 0o600, f"{name}: the file is {oct(got)}, not 0600")

        # A write that fails leaves the old file and nothing beside it.
        with open(path, "w") as fh:
            fh.write(old)
        before = sorted(os.listdir(os.path.dirname(path)))

        def failing(fd):
            raise OSError(28, "No space left on device")

        os.fsync = failing
        try:
            write()
        except OSError:
            pass
        else:
            need(False, f"{name}: a failed fsync was not reported")
        finally:
            os.fsync = real_fsync
        with open(path) as fh:
            need(fh.read() == old, f"{name}: a failed write changed the file")
        after = sorted(os.listdir(os.path.dirname(path)))
        need(after == before, f"{name}: a failed write left "
             f"{sorted(set(after) - set(before))} beside the file")


def private_files():
    import datetime
    import stat
    import backfill, paths, watch_sms  # noqa: E401
    os.umask(0o022)  # the common default, under which open() makes 0644
    if BREAK == "created_open":
        paths.PRIVATE_FILE, paths.PRIVATE_FOLDER = 0o666, 0o777
    if BREAK == "existing_left_open":
        paths._tighten = lambda path, mode: None
    if BREAK == "users_folder_closed":
        paths._data_home = lambda: paths.DATA

    def modes(when, folder):
        """The data folder, the cache folder and the dump, as they must be."""
        for path, want in ((paths.DATA, folder), (paths.CACHE, 0o700),
                           (paths.DUMP, 0o600)):
            got = stat.S_IMODE(os.stat(path).st_mode)
            need(got == want, f"{when}: {os.path.basename(path)} is {oct(got)}, "
                 f"not {oct(want)}")

    # EXPECT_OWN: the folder this program names itself, absent so far. Else a
    # folder the user made and named, which keeps the mode they gave it.
    own = os.environ["EXPECT_OWN"] == "1"
    need(os.path.exists(paths.DATA) != own, "the folder is not as the case needs it")
    paths.ensure_data()
    msg = ("Std Bank", 1767936736696, "Played R99.00 Lotto\nRef:VAS00000000000")
    need(watch_sms.append_new([msg]) == 1, "the message was not written")
    # A page fetched for a past year is cached, and makes the cache folder.
    backfill.fetch = lambda slug, year: "page"
    backfill.parse_page = lambda html, slug: ({"2024-01-03": {}}, 0)
    backfill.clock.today = lambda: datetime.date(2026, 1, 1)
    backfill.year_rows("lotto", 2024)
    modes("created", 0o700 if own else 0o755)
    # What an earlier version left: open to every account.
    with open(paths.DUMP, "rb") as fh:
        before = fh.read()
    for path, mode in ((paths.DATA, 0o755), (paths.CACHE, 0o755), (paths.DUMP, 0o644)):
        os.chmod(path, mode)
    paths.ensure_data()
    modes("already there", 0o700 if own else 0o755)
    with open(paths.DUMP, "rb") as fh:
        need(fh.read() == before, "closing the dump to others changed it")


globals()[CASE]()
'''


class Fail(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise Fail(msg)


_TEMP = []


def scratch():
    d = tempfile.mkdtemp(prefix="lotto-paths-")
    _TEMP.append(d)
    return d


def bundle():
    """A stand-in sys._MEIPASS whose icon and font are told apart by content."""
    b = scratch()
    for sub, name, body in (("icons", "tray-running.svg", b"<svg>bundle</svg>"),
                            ("icons", "tray-stopped.svg", b"<svg>bundle</svg>"),
                            ("fonts", "AtkinsonHyperlegibleNext-latin-wght.woff2",
                             b"bundle-font")):
        os.makedirs(os.path.join(b, sub), exist_ok=True)
        with open(os.path.join(b, sub, name), "wb") as fh:
            fh.write(body)
    return b


def run(case, mode, expect, extra=None):
    """One fresh interpreter, with $XDG_CONFIG_HOME in scratch.

    $HOME stays real unless `extra` moves it: on this machine PySide6 is in the
    user site-packages under it, and resources_from_bundle imports tray.
    """
    env = {k: v for k, v in os.environ.items()
           if k not in ("XDG_DATA_HOME", "LOTTO_DATA_DIR", "APPIMAGE", "LD_LIBRARY_PATH",
                        "LD_LIBRARY_PATH_ORIG")}
    env["XDG_CONFIG_HOME"] = os.path.join(scratch(), ".config")
    env["EXPECT_DATA"] = expect
    env.update(extra or {})
    r = subprocess.run([sys.executable, "-c", CHILD, ROOT, case, mode, bundle()],
                       env=env, cwd=scratch(), capture_output=True, text=True,
                       timeout=120)
    tail = (r.stderr.strip().splitlines() or [f"exit {r.returncode}"])[-1]
    need(r.returncode != 3, f"{mode}: {tail}")
    if r.returncode != 0:
        raise RuntimeError(f"{mode}: {tail}")


def frozen_xdg():
    xdg = scratch()
    return {"XDG_DATA_HOME": xdg}, os.path.join(xdg, "LottoTracker")


def data_paths():
    """INV-105 — every data path lies in the data folder of the form running."""
    extra, want = frozen_xdg()
    run("data_paths", "frozen", want, extra)
    # Unset: ~/.local/share, with $HOME redirected so nothing real is read.
    home = scratch()
    run("data_paths", "frozen", os.path.join(home, ".local", "share", "LottoTracker"),
        {"HOME": home})
    run("data_paths", "source", ROOT)


def data_override():
    """INV-105 — $LOTTO_DATA_DIR moves the data folder in every form; a relative
    $LOTTO_DATA_DIR or $XDG_DATA_HOME is ignored, as the XDG spec asks."""
    over = scratch()
    run("data_override", "source", over, {"LOTTO_DATA_DIR": over})
    extra, _ = frozen_xdg()
    run("data_override", "frozen", over, dict(extra, LOTTO_DATA_DIR=over))
    run("data_override", "source", ROOT, {"LOTTO_DATA_DIR": "relative/data"})
    home = scratch()
    run("data_override", "frozen", os.path.join(home, ".local", "share", "LottoTracker"),
        {"HOME": home, "XDG_DATA_HOME": "relative/share"})


def resources_from_bundle():
    """INV-106 — the icon and font come from sys._MEIPASS, never the data folder."""
    extra, want = frozen_xdg()
    # A decoy in the data folder, so a resource read from there is told apart.
    for sub, name in (("icons", "tray-running.svg"), ("icons", "tray-stopped.svg"),
                      ("fonts", "AtkinsonHyperlegibleNext-latin-wght.woff2")):
        os.makedirs(os.path.join(want, sub), exist_ok=True)
        with open(os.path.join(want, sub, name), "wb") as fh:
            fh.write(b"from-the-data-folder")
    run("resources_from_bundle", "frozen", want, extra)


def android_form():
    """LOTTO-0106 INV-128 — on Android the data lies under $XDG_DATA_HOME."""
    extra, want = frozen_xdg()
    run("android_form", "android", want, extra)


# Imported only by watch_sms.connect(), which the phone never calls.
NOT_ON_PHONE = {"find_lotto_sms"}


def imported(module):
    """The project modules `module`.py imports, inside a function or not."""
    with open(os.path.join(ROOT, module + ".py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return {n for n in names if os.path.isfile(os.path.join(ROOT, n + ".py"))}


def phone_sources():
    """LOTTO-0106 INV-124 — android/python-sources.txt lists every module
    android_entry.py reaches, and no other."""
    try:
        listed = {p[:-3] for p in verify_apk.python_sources() if p.endswith(".py")}
    except verify_apk.Fail as exc:
        raise Fail(str(exc)) from None
    if BREAK == "phone_import_unlisted":
        listed.discard("expiry")
    reached, todo = set(), ["android_entry"]
    while todo:
        module = todo.pop()
        if module not in reached:
            reached.add(module)
            todo.extend(imported(module) - NOT_ON_PHONE)
    need(not reached - listed, f"the phone lacks {sorted(reached - listed)}: "
         "add them to android/python-sources.txt")
    need(not listed - reached, f"nothing on the phone imports {sorted(listed - reached)}")


def child_commands():
    """INV-107 — the frozen build starts itself by name, in the data folder."""
    extra, want = frozen_xdg()
    run("child_commands", "frozen", want, extra)
    run("child_commands", "source", ROOT)


def autostart_exec():
    """INV-108 — the frozen autostart entry names the .AppImage file itself."""
    extra, want = frozen_xdg()
    run("autostart_exec", "frozen", want,
        dict(extra, APPIMAGE="/opt/fixture/LottoTracker-fixture-x86_64.AppImage"))
    run("autostart_exec", "frozen", want, extra)  # unpacked: sys.executable
    # Every character the Desktop Entry rules reserve inside a quoted argument.
    run("autostart_exec", "frozen", want,
        dict(extra, APPIMAGE='/opt/50% of $HOME `x` "q" back\\slash/Lotto.AppImage'))


def autostart_follows():
    """INV-108 — a frozen start re-points an entry left by another AppImage."""
    extra, want = frozen_xdg()
    run("autostart_follows", "frozen", want,
        dict(extra, APPIMAGE="/opt/fixture/LottoTracker-fixture-x86_64.AppImage"))


def host_env():
    """INV-109 — a program that is not ours gets the host's library path."""
    extra, want = frozen_xdg()
    run("host_env", "frozen", want, extra)
    run("host_env", "source", ROOT)


def state_writes():
    """LOTTO-0113 — every state file is private from creation, fsynced before
    its rename, and a failed write leaves the old file and no temp file."""
    extra, want = frozen_xdg()
    run("state_writes", "frozen", want, extra)


def private_files():
    """INV-162 — the messages, and the folders of data beside them, are the
    owner's alone, those already there included; a folder the user chose keeps
    its own mode."""
    extra, want = frozen_xdg()
    run("private_files", "frozen", want, dict(extra, EXPECT_OWN="1"))
    over = scratch()
    os.chmod(over, 0o755)
    run("private_files", "source", over, {"LOTTO_DATA_DIR": over, "EXPECT_OWN": "0"})


CASES = [
    ("data_paths", "INV-105", data_paths),
    ("data_override", "INV-105", data_override),
    ("state_writes", "LOTTO-0113", state_writes),
    ("private_files", "INV-162", private_files),
    ("resources_from_bundle", "INV-106", resources_from_bundle),
    ("child_commands", "INV-107", child_commands),
    ("autostart_exec", "INV-108", autostart_exec),
    ("autostart_follows", "INV-108", autostart_follows),
    ("host_env", "INV-109", host_env),
    ("android_form", "INV-128", android_form),
    ("phone_sources", "INV-124", phone_sources),
]

# Each break must make exactly the named case fail. Named in the *Test:* clauses.
BREAKS = {
    "own_dump_path": "data_paths",
    "override_ignored": "data_override",
    "relative_xdg_kept": "data_override",
    "icon_from_data": "resources_from_bundle",
    "frozen_spawns_script": "child_commands",
    "cwd_is_code": "child_commands",
    "autostart_names_mount": "autostart_exec",
    "autostart_path_raw": "autostart_exec",
    "autostart_version_kept": "autostart_follows",
    "autostart_takes_source": "autostart_follows",
    "browser_bundle_env": "host_env",
    "bundle_paths_kept": "host_env",
    "android_data_is_code": "android_form",
    "phone_import_unlisted": "phone_sources",
    "write_no_fsync": "state_writes",
    "model_written_in_place": "state_writes",
    "created_open": "private_files",
    "existing_left_open": "private_files",
    "users_folder_closed": "private_files",
}


def main(argv):
    global BREAK
    if "--list" in argv:
        for name, inv, _ in CASES:
            print(f"{inv}  {name}")
        print("\nbreaks:")
        for b, case in sorted(BREAKS.items()):
            print(f"  --break {b:24} -> {case} must FAIL")
        return 0
    for i, a in enumerate(argv):
        if a == "--break" and i + 1 < len(argv):
            os.environ["LOTTO_BREAK"] = argv[i + 1]
    BREAK = os.environ.get("LOTTO_BREAK") or ""
    only = None
    if BREAK:
        only = BREAKS.get(BREAK)
        if only is None:
            print(f"unknown break {BREAK!r}; --list shows them all")
            return 2
        print(f"RED TEST: break={BREAK} — {only} is expected to FAIL\n")

    failures = 0
    errors = 0
    ran = 0
    try:
        for name, inv, fn in CASES:
            if only and name != only:
                continue
            ran += 1
            try:
                fn()
                print(f"  PASS  {inv}  {name}")
            except Fail as exc:
                failures += 1
                print(f"  FAIL  {inv}  {name}\n          {exc}")
            except Exception as exc:  # noqa: BLE001 - report, do not mask
                failures += 1
                errors += 1
                print(f"  ERROR {inv}  {name}\n          {type(exc).__name__}: {exc}")
    finally:
        for d in _TEMP:
            shutil.rmtree(d, ignore_errors=True)

    if BREAK:
        if errors:
            print(f"\nRED TEST PROVED NOTHING: {only} crashed under {BREAK}, it did not fail a check")
            return 1
        if failures:
            print(f"\nred test OK: {only} failed as it should")
            return 0
        print(f"\nRED TEST DID NOT GO RED: {only} passed with {BREAK} applied")
        return 1
    print(f"\n{ran - failures}/{ran} cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
