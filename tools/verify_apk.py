#!/usr/bin/env python3
"""LOTTO-0106 INV-124 and INV-125: what the built APK carries and asks for.

    python3 tools/verify_apk.py [--break NAME] [APK]

Local lane only, by hand and before a release; not in ./local-CI.sh. It needs
the built file (tools/build_apk.sh) and podman with the build image, whose
aapt2 reads the manifest. Nothing here reads the phone or the dump.

INV-124: no member of the APK, nor of any archive inside it (Chaquopy packs
the app's Python into a zip), is a data file, by name or by content, and the
app's Python archive holds only what android/python-sources.txt lists.
INV-125: the merged manifest asks for exactly PERMISSIONS and sets allowBackup
to false.

--break NAME plants one defect in what was read, after reading it, and the
named case must then fail: `data_file` adds a dump, `renamed_in_python` a file
under another name beside the app's Python, `renamed_elsewhere` a ticket
reference in a file outside it, `known_content` a file with the content of a
data file, `extra_permission` and `sdk23_permission` a
permission in each form aapt2 prints, `backup_on` drops allowBackup="false".
"""

import glob
import hashlib
import io
import os
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMAGE = "localhost/lottotracker-android:36"  # tools/build_apk.sh builds it
PACKAGE = "za.co.antsprojectshub.lottotracker"

# Every file that holds the user's data (INV-124), and the cache folder.
DATA_FILES = {"lotto_sms_raw.txt", "archive_results.json", "accepted.json",
              "sms_threads.json", "sms_caught_up.json",
              "expiry_warned.json", "settings.json", "last_model.json"}
DATA_FOLDER = "archive_cache/"
# Below this many bytes a file is matched by name only: a near-empty JSON file
# can equal an innocent one.
MIN_CONTENT = 64

# A ticket reference, less the sentinel the code itself uses.
REFERENCE = re.compile(rb"VAS(?!0{11})\d{11}")

# Where Chaquopy puts the app's own Python.
APP_PYTHON = "assets/chaquopy/app.imy!/"
SOURCES = os.path.join(ROOT, "android", "python-sources.txt")

# The three the app asks for, plus what AndroidX WorkManager merges in, as
# measured on the first build (spec §14). Android grants these at install
# without asking; RECEIVE_BOOT_COMPLETED is what keeps the evening job after
# the phone restarts. The last is AndroidX's own, held by this app alone.
PERMISSIONS = {
    "android.permission.READ_SMS",
    "android.permission.INTERNET",
    "android.permission.POST_NOTIFICATIONS",
    "android.permission.WAKE_LOCK",
    "android.permission.ACCESS_NETWORK_STATE",
    "android.permission.RECEIVE_BOOT_COMPLETED",
    "android.permission.FOREGROUND_SERVICE",
    f"{PACKAGE}.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION",
}

BREAKS = ("data_file", "renamed_in_python", "renamed_elsewhere",
          "known_content", "extra_permission", "sdk23_permission", "backup_on")


class Fail(Exception):
    pass


def members(data, prefix=""):
    """Every (path, content) in a zip, and inside every zip it holds."""
    found = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if name.endswith("/"):
                continue
            inner = z.read(name)
            found.append((prefix + name, inner))
            if inner[:4] == b"PK\x03\x04":
                found.extend(members(inner, prefix + name + "!/"))
    return found


def python_sources():
    """The files android/python-sources.txt lists."""
    with open(SOURCES, encoding="utf-8") as fh:
        lines = [ln.strip() for ln in fh]
    listed = {ln for ln in lines if ln and not ln.startswith("#")}
    missing = sorted(p for p in listed if not os.path.isfile(os.path.join(ROOT, p)))
    if missing:
        raise Fail(f"python-sources.txt lists {', '.join(missing)}, which is no file")
    return listed


def digest(content):
    return hashlib.sha256(content).hexdigest()


def local_data(root=ROOT):
    """The digests of the data files in `root`, by default this machine's own;
    empty on a fresh clone."""
    files = [os.path.join(root, n) for n in DATA_FILES]
    files += glob.glob(os.path.join(root, DATA_FOLDER, "**"), recursive=True)
    digests = set()
    for path in files:
        if os.path.isfile(path) and os.path.getsize(path) >= MIN_CONTENT:
            with open(path, "rb") as fh:
                digests.add(digest(fh.read()))
    return digests


def data_leaks(found, listed, known):
    """INV-124: why each offending member is a leak. `found` is members()'s,
    `listed` python_sources()'s and `known` local_data()'s."""
    packed = {re.sub(r"\.py$", ".pyc", p) for p in listed} | set(listed)
    leaks = []
    for name, content in found:
        inner = name.rsplit("!/", 1)[-1]
        if os.path.basename(inner) in DATA_FILES or DATA_FOLDER in "/" + inner:
            leaks.append(f"{name} (a data file's name)")
        elif name.startswith(APP_PYTHON) and name[len(APP_PYTHON):] not in packed:
            leaks.append(f"{name} (not in python-sources.txt)")
        elif digest(content) in known:
            leaks.append(f"{name} (the content of a data file)")
        elif REFERENCE.search(content):
            leaks.append(f"{name} (holds a ticket reference)")
    return leaks


def aapt2(apk, *args):
    folder, base = os.path.split(apk)
    out = subprocess.run(
        ["podman", "run", "--rm", "--security-opt", "label=disable",
         "-v", f"{folder}:/apk:ro", IMAGE, "aapt2", *args, f"/apk/{base}"],
        capture_output=True, text=True, check=False)
    if out.returncode != 0:
        raise Fail(f"aapt2 {args[0]} failed: {out.stderr.strip()}")
    return out.stdout


def permissions(dump):
    """The names in `aapt2 dump permissions` output, in either form it prints:
    uses-permission-sdk-23 is one asked for on Android 6 and later only."""
    found = set()
    for line in dump.splitlines():
        if line.startswith(("uses-permission: name='", "uses-permission-sdk-23: name='")):
            found.add(line.split("'")[1])
    return found


def backup_off(xmltree):
    return any("allowBackup" in line and line.rstrip().endswith("=false")
               for line in xmltree.splitlines())


def main(argv):
    broken = None
    rest = []
    it = iter(argv)
    for a in it:
        if a == "--break":
            broken = next(it, None)
            if broken not in BREAKS:
                print(f"--break takes one of: {', '.join(BREAKS)}")
                return 2
        else:
            rest.append(a)
    with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as fh:
        version = fh.read().strip()
    apk = os.path.abspath(rest[0] if rest else os.path.join(
        ROOT, "dist", f"LottoTracker-{version}.apk"))
    if not os.path.isfile(apk):
        print(f"cannot run: no APK at {apk}; build it with tools/build_apk.sh")
        return 2
    with open(apk, "rb") as fh:
        data = fh.read()
    print(f"{os.path.basename(apk)}: {len(data) / 1e6:.1f} MB")

    failures = 0

    def case(inv, name, fn):
        nonlocal failures
        try:
            fn()
            print(f"  PASS  {inv}  {name}")
        except Fail as exc:
            failures += 1
            print(f"  FAIL  {inv}  {name}\n          {exc}")

    def no_data_file():
        found = members(data)
        if broken == "data_file":
            found.append((APP_PYTHON + "lotto_sms_raw.txt", b""))
        if broken == "renamed_in_python":
            found.append((APP_PYTHON + "notes.txt", b""))
        if broken == "renamed_elsewhere":
            # Joined here: a reference-shaped string may not be in this file.
            found.append(("assets/notes.txt", b"VAS" + b"1" * 11))
        if not any(name.startswith(APP_PYTHON) for name, _ in found):
            raise Fail(f"no {APP_PYTHON} in the APK, so its Python was not checked")
        known = local_data()
        if broken == "known_content":
            # A data file in a scratch folder, so local_data() must find it.
            planted = b"planted " * MIN_CONTENT
            found.append(("assets/notes.bin", planted))
            with tempfile.TemporaryDirectory() as root:
                with open(os.path.join(root, "accepted.json"), "wb") as out:
                    out.write(planted)
                known = known | local_data(root)
        elif not known:
            print("  NOTE  this folder holds no data file, so no content was compared")
        leaks = data_leaks(found, python_sources(), known)
        if leaks:
            raise Fail(f"data files in the APK: {', '.join(leaks)}")

    def exact_permissions():
        dump = aapt2(apk, "dump", "permissions")
        if broken == "extra_permission":
            dump += "\nuses-permission: name='android.permission.READ_CONTACTS'"
        if broken == "sdk23_permission":
            dump += "\nuses-permission-sdk-23: name='android.permission.READ_CONTACTS'"
        found = permissions(dump)
        extra, missing = found - PERMISSIONS, PERMISSIONS - found
        if extra or missing:
            raise Fail(f"permissions differ: extra {sorted(extra)}, missing {sorted(missing)}")

    def no_backup():
        tree = aapt2(apk, "dump", "xmltree", "--file", "AndroidManifest.xml")
        if broken == "backup_on":
            tree = tree.replace("allowBackup", "allowbackupRemoved")
        if not backup_off(tree):
            raise Fail('the manifest does not set allowBackup="false"')

    try:
        case("INV-124", "no_data_file", no_data_file)
        case("INV-125", "exact_permissions", exact_permissions)
        case("INV-125", "no_backup", no_backup)
    except FileNotFoundError:
        print("cannot run: podman is not installed")
        return 2
    print(f"\n{3 - failures}/3 cases passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
