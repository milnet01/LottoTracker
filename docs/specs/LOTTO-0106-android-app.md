<!-- ants-spec-format: 1 -->
# LOTTO-0106 — Run the tracker as an Android app on the phone itself

**Status:** accepted (2026-11-21).
**Kind:** feature.
**Source:** ROADMAP LOTTO-0106 (user-request-2026-11-21). The scope decisions
in §3 were taken with the user on 2026-11-21.

**Pairs with:** LOTTO-0014 (the HTTP surface, whose boundary §4.4 changes on
the phone only), LOTTO-0015 (`paths.py`, which §4.3 gives a third form),
LOTTO-0034 (the re-buy warning, whose notice §4.6 replaces with a fixed
sentence on the phone) and
LOTTO-0083 (the stale-data notice, which needs phone wording).

*Layman: an app your friend installs on their Android phone that reads their
lottery SMSes, shows the same page the computer shows, and warns them when a
ticket is about to run out — with no computer involved.*

## 1. Goal

After this ships, one file, `LottoTracker-<version>.apk`, attached to the
GitHub release, installs on an Android phone through an app-store installer
(§4.7). Opened, it reads the phone's
lottery SMSes, fetches results, and shows the same page `serve.py` serves on
the desktop, fitted to the phone's width. Each evening it imports new messages
and, when a ticket is running out (LOTTO-0034), posts a notification that
names no ticket; the page names it. Nothing
leaves the phone except the results fetches the desktop app already makes. The
desktop app behaves as it does today.

## 2. Problem

The tracker runs only on a Linux desktop. Four things stop it running on a
phone, found by reading the code on 2026-11-21:

1. **Messages reach it over KDE Connect from a phone it is not running on.**
   `watch_sms.py::connect()` speaks D-Bus to the KDE Connect daemon. On the
   phone the messages are local, in Android's SMS store, and there is no D-Bus.
2. **The interface is a desktop tray and a desktop browser.** `tray.py` imports
   PySide6, and `supervise.Supervisor` spawns `serve.py` as a child process and
   opens a browser at it. Android has neither a tray nor a separate browser the
   app can trust with ticket data.
3. **The data folder is chosen for a desktop.** `paths.py` has two forms: the
   repository folder, or `$XDG_DATA_HOME/LottoTracker` when `paths.FROZEN`.
   An Android app may write only inside its own private folder.
4. **The page and the notices name desktop things.** `supervise.SMS_QUIET_NOTICE`
   tells the user to check KDE Connect; `supervise.WARN_STATE_NOTICE` tells them
   to restart Lotto Tracker; `page.py`'s missing-archive notice points at "the
   tray menu". On the phone none of those exist.

The security boundary also changes. LOTTO-0014 §2 defends `serve.py`'s
loopback port against the user's own browser being aimed at it. On a desktop
every local process belongs to the same user. **On Android every installed app
is a separate party, and any app holding the `INTERNET` permission can connect
to `127.0.0.1`.** `serve.py`'s `GET /` answers without the token today
(`make_server()`'s `do_GET` passes through `_route()`, which checks the
`Host`, the path and the method, and never the token), so on a phone any app
could read every ticket off the page.

## 3. Scope decisions (agreed with the user)

All four taken by the user on 2026-11-21, offered as choices with their
consequences.

- **Reuse the existing Python, not a rewrite.** The phone runs `tickets.py`,
  `check.py`, `history.py`, `results.py`, `backfill.py`, `expiry.py`,
  `serve.py` and `page.py` as they are, with the modules they import, through
  Chaquopy. One copy of the
  bank's wording and the scoring means a fix lands in both apps. The cost
  accepted: a larger download and a slower first open (§13).
- **Install from a file on GitHub, signed under Google's free "limited
  distribution" developer account.** It reads SMS itself, so it cannot go on
  Google Play (ROADMAP LOTTO-0106 records why). The account keeps it
  installable once Android's developer verification reaches South Africa,
  which Google has announced for 2027.
  Source: https://developer.android.com/blog/posts/android-developer-verification-2027
- **The re-buy notice names no ticket.** It is a fixed reminder, and the page
  it opens names the ticket (§4.6, INV-132). The desktop's notice names the
  game and the date; a locked phone can show a notice to anyone (settled by the
  user 2026-11-23).
- **The page is the desktop page, fitted to the phone.** `page.py` already
  carries width breakpoints down to `max-width:36rem`. No second set of
  screens.

Three narrower calls made while drafting, each reversible at review:

- **No new-ticket or new-win notification in this item.** The phone's evening
  job imports messages and checks expiry; it does not refresh results. The
  re-buy warning is the app's primary job (`CLAUDE.md` § What this is), the
  bank pays most small wins back by itself (LOTTO-0011), and a nightly results
  fetch costs network and battery for a secondary sign.
- **`READ_SMS` only, no `RECEIVE_SMS`.** The app reads the inbox when it opens
  and once each evening. Nothing time-critical waits on a message arriving
  sooner.
- **The app's folder lives at `android/` in this repository**, so a release
  builds both artifacts from one commit.

## 4. Design

### 4.1 The shape

```
android/                      Gradle project, Kotlin, Chaquopy plugin
  app/src/main/
    AndroidManifest.xml       permissions: READ_SMS, INTERNET, POST_NOTIFICATIONS
    kotlin/.../MainActivity   WebView; starts the server; ⋮ menu
    kotlin/.../SmsReader      queries Telephony.Sms.Inbox, hands rows to Python
    kotlin/.../EveningWorker  WorkManager job, once a day after 22:00 SAST
    res/xml/network_security_config.xml   cleartext to 127.0.0.1 only
android_entry.py              repo root, beside lottotracker.py: the ONLY
                              Python module Kotlin calls
```

Kotlin holds no decision: it moves rows, strings and clicks between Android and
`android_entry.py`, the same split `tray.py` keeps with `supervise.py`. Every
rule stays in Python, where the existing verifiers can reach it headless.

### 4.2 `android_entry.py`

The phone's counterpart of `lottotracker.py`: nothing on the desktop imports
it, and it imports no Qt and no D-Bus.

```python
def import_messages(rows: list[tuple[str, int, str]]) -> int
    # (address, date_ms, body) per inbox row; returns how many were written,
    # or IMPORT_FAILED (-1) when the disk refuses them (INV-181).
    # Calls paths.ensure_data(), then watch_sms.append_new() — the dump's one
    # writer path and wanted()'s one filter. Imports watch_sms only, never
    # watch_sms.connect(). Kotlin calls it before start_server() on each
    # open, so the first build reads what was just imported.

def since_ms() -> int
    # A day before the newest inbox row this process has read or, before it has
    # read any, before watch_sms.high_water(); 0 for an empty dump. Kotlin asks
    # the inbox only for rows newer than this. So the first open ever reads the
    # whole inbox, a new process reads from the newest lottery SMS on, and a
    # return reads a day's worth. append_new()'s (date, body) key absorbs the
    # overlap. What was read is not stored: an app update that widens wanted()
    # must read again what the old filter refused.

def start_server() -> tuple[int, str]
    # serve.main()'s steps, on a free port, serving in a daemon thread:
    # paths.ensure_data(), serve.make_server(), then
    # state.restore(paths.MODEL), which shows the last run's figures while the
    # build runs (LOTTO-0002 INV-137), then
    # serve.refresh(state, serve.build_model), so each open builds afresh.
    # Clears supervise._warn_state_unsaved first, so an open is the
    # desktop's restart (LOTTO-0034 §3 item 5). Returns (port, token).
    # Requires the token on every route (§4.4).

def resume(written: int, metered: bool) -> tuple[int, str, bool] | None
    # The app came back with its server running: (port, token, reload),
    # or None when no server runs (§4.4). reload is True when the page was
    # drawn on an earlier day (INV-180). Clears the re-buy pause, as
    # start_server() does.

def should_rebuild(written, metered, choice, built_at, now, failed=False) -> bool
    # §4.4's return rule; pure, so INV-130 tests it with no server.

def battery_saver() -> bool
    # Android's Battery Saver switch, read when the page is drawn, for
    # LOTTO-0002 INV-139's notice. False off the phone.

def stop_server() -> None
    # start_server() calls it to replace a running server. Kotlin never does.

def refresh() -> str
    # The ⋮ menu's "Refresh results": serve.refresh() on the running
    # server's state. Returns at once with supervise.refresh_message() of
    # REFRESH_RUNNING when it started, or of REFRESH_BUSY when one was
    # already running; the page shows the result. Before the first open has
    # started a server, it says the app is still starting.

def fetch_older() -> str
    # The ⋮ menu's "Fetch older results": supervise.fetch_older(), waiting
    # for the download, then its FETCH_MESSAGE sentence. A success rebuilds,
    # after any build already running (INV-183). Kotlin gives it a thread of
    # its own, so it holds up neither a return nor "Refresh results".

def next_evening_ms() -> int
    # Milliseconds from clock.now() to the next supervise.CHECK_AT in South
    # African time: the evening job's first delay, and each next one (§4.6).

def evening(today_iso=None, can_show=True) -> list[str]
    # import is done by Kotlin first; this returns
    # supervise.expiry_notices(today) then supervise.sms_quiet_notices(today),
    # each string translated by PHONE_WORDING (§4.5). Nothing when can_show
    # is False (INV-182).
```

With `today_iso` left `None`, `today` is `clock.today()`, as everywhere else
(ADR-0009). Kotlin passes null; only a test passes a date. Kotlin calls
every function here off the main thread, from more than one: a lock covers the
running server and its last build's time, and is never held during a download.

### 4.3 Where the data lives: a third `paths.py` form

```python
ANDROID = sys.platform == "android"     # CPython 3.13+ (PEP 738)
DATA = _data_home() if FROZEN or ANDROID else _HERE
```

Kotlin sets `XDG_DATA_HOME` and `XDG_CONFIG_HOME` to folders under
`Context.getFilesDir()` before Python starts, so `paths.DATA` and
`supervise.config_home()` both land in the app's private storage with no other
change. Chaquopy is pinned to a Python of 3.13 or newer for `sys.platform`.
Source: https://peps.python.org/pep-0738/

`paths.RESOURCES` stays `_HERE` on Android: Chaquopy installs the Python files
and the `icons/` and `fonts/` folders together.

### 4.4 The page on a phone: the token on every request

`MainActivity` shows a `WebView` at `http://127.0.0.1:<port>/`. Before loading,
it sets a cookie `lotto_token=<token>` for that origin through
`CookieManager`. Another app cannot read the WebView's cookie store.

`serve.make_server()` gains a keyword, `token_on_every_route`, default `False`.
When `True`, `GET /`, `GET /status` and `GET /style.css` accept the request only when the token
arrives in the existing header **or** that cookie, compared with
`secrets.compare_digest`; anything else gets `403` with no body. The POST
routes still require the header, as LOTTO-0014 §4.3 says: the cookie alone
never satisfies a POST.
`android_entry.start_server()` is the only caller that passes `True`. The
desktop server is unchanged, byte for byte.

The port is a fresh free port (`supervise.free_port()`); the token a fresh
`secrets.token_urlsafe(32)`. The server starts on the process's first
`onStart` and runs until the process ends, so switching away and back keeps
the page on screen as it was (the user, 2026-11-23: a page reset on every
return was the first device test's main fault). The token guards it while the
app is in the background as while it is on screen.

**Returning to the app.** Kotlin imports the inbox, then calls
`android_entry.resume(written, metered)`, with `metered` from
`ConnectivityManager.isActiveNetworkMetered`. `resume()` returns `None` when
no server runs, and Kotlin calls `start_server()`; otherwise it returns the
running port and token, and whether to reload the page. Kotlin reloads a page
drawn on an earlier South African day, rebuild or not: what is running out is
worked out when the page is drawn (INV-180). Any other page is
not reloaded. Kotlin then calls the page's `poll()`, whether or not a
rebuild started: it reloads the page if a build finished while the app was
away, and once a running one is done. Kotlin calls it again whenever a page
finishes loading, because a call made during a reload is lost. Whether to rebuild is
`android_entry.should_rebuild()`'s decision (INV-130). Each build downloads
results, so on a metered network a return never rebuilds; the user refreshes
from the ⋮ menu. On an unmetered one the page's *Updating results* choice
decides: every return (the default), at most hourly, daily or weekly, or
never. The interval is read from a clock that runs while the phone sleeps, and
runs from the last build however it was started, the page's button included. A
message imported when no rebuild may start is remembered for the next return. A newly imported lottery SMS, or a last build that failed, also
rebuilds, unless the choice is never. The choice is `wifi_refresh` in `settings.json`, read by
`supervise.read_settings()` and written by `serve.write_settings()`, which
keeps the file's other key (INV-131). Allowing SMS in the app's
prompt always starts a fresh server and build, whatever the network: the page
built before holds no tickets. An answer about notifications alone starts
nothing. A tapped notice counts as a return: the activity is `singleTop`, so
the tap reaches the page already open and opens no second one.

**Links.** Only the app's own page, address and port both, loads in the
`WebView`; another app may be serving a page on another port. Any other link
goes to the phone's browser, and a phone with no app for it says so.

The rest of LOTTO-0014 holds as written: the `Host` check, the routes, the
security headers, the body cap.

### 4.5 Phone wording

`serve.py`'s `do_GET` adds a `platform` key, `"desktop"` or `"android"` from
`paths.ANDROID`, to every view it renders, beside `icon` and `style`, so the
states with no model carry it too. `page.py` chooses its wording from it wherever the
desktop form names the tray, KDE Connect, a terminal command or a desktop file:
the phone form names the ⋮ menu or says nothing. The same holds for the
page's script, its comments included. The two settings switches
(`autostart`, `open_on_start`) and their "Tray" heading are not rendered on
Android — neither switch means anything there.

`android_entry.PHONE_WORDING` maps each fixed `supervise` notice that names a
desktop thing to its phone form, and passes every other string through:

| Desktop notice | Phone form |
|---|---|
| `SMS_QUIET_NOTICE` | "No lottery SMS has reached this app for a while, so it cannot warn you about a ticket bought since then. Check that the app is still allowed to read SMS." |
| `WARN_STATE_NOTICE` | "Re-buy warnings are paused: the app could not save which tickets it has already warned you about. Closing and reopening the app will try again." |

`supervise.expiry_notice()` is not in the table: its sentence names nothing on
the desktop. On the phone `evening()` replaces it with `REMINDER` (§4.6).

### 4.6 Notifications

One channel, "Ticket warnings". Each notice from `android_entry.evening()`
becomes one notification. **`evening()` turns every re-buy notice into
`android_entry.REMINDER`**, "Lotto Tracker has a reminder for you", said once
however many tickets qualify; tapping it opens the page, whose Overview names
the ticket (`serve.running_view()`). Only `supervise.FAULT_NOTICES`' fixed
sentences pass through, in their phone form (INV-132). A public version alone
does not hide the text: a phone set to show notification content shows the
full notice on the locked screen (measured on the user's phone, 2026-11-23). On Android 13 and later
the app asks for `POST_NOTIFICATIONS` at first open.

Kotlin asks Android whether a notice would be shown — the app's notices, the
channel and the permission — and hands `evening()` the answer. While it would
not, `evening()` makes none, because making a re-buy notice records the ticket
as warned (LOTTO-0034 INV-53). Allowing notices later still brings the warning
(INV-182).

The evening job is a `PeriodicWorkRequest` of 24 hours, first run after
`android_entry.next_evening_ms()`. Each run sets the next to the next evening,
because WorkManager counts a period from the run before and a late run would
make every later one late. Opening the app leaves the schedule alone, or an
open while a run is late would skip that evening. WorkManager may run it later than asked;
that is accepted, because a ticket warned about at 23:30 is still warned about
before its last draw.

### 4.7 First run and permissions

**The friend installs through Obtainium, an open-source app-store installer,
pointed at the GitHub release.** Google Play Protect blocks an app asking for
`READ_SMS` when it is installed from a downloaded file, a chat app or a
browser, with "App blocked to protect your device" and no way past. Through
Obtainium the same file installs, Android records it as a store install
(`packageSource=2`), and the SMS permission is asked for directly: no
restricted-settings step. Play Protect's scan of the new file still reads
"Harmful app blocked", with "Install anyway" (measured on the user's phone,
2026-11-23); an appeal to Google is the remedy (§14).

Until a lottery SMS has been imported, the page is the existing no-dump notice.
Its phone form names the one step outside the app:
*Settings → Apps → Lotto Tracker → Permissions → SMS*. The page has no separate permission state: to Python, a denied permission
and an inbox with no lottery SMS look the same. Never an empty ticket table (`CLAUDE.md`'s cardinal rule; LOTTO-0002
§6).

### 4.8 Build, signing and release

`tools/build_apk.sh` builds `dist/LottoTracker-<VERSION>.apk` inside a podman
container, as `tools/build_appimage.sh` does, from
`packaging/Containerfile.android`, which pins the JDK, the Android
command-line tools and Gradle. `versionName` is
`VERSION`'s text; `versionCode` is `major*10000 + minor*100 + patch`, so every
release is higher than the one before. A minor or patch of 100 or more would
repeat a code, so the build refuses it.

The container has network access, so the script hands it the copy
`tools/stage_sources.sh` makes of the files git tracks under `android/`,
`VERSION` and the listed Python sources, never the repository folder nor an
untracked file. A listed file git does not track stops the build.

**The Python sources are an explicit list**, `android/python-sources.txt` — every project module
`android_entry.py` reaches, directly or through another module, function-level
imports included (`serve.build_model()` imports `check`, `history` and
`tickets` inside its body), and `icons/` and `fonts/` — never the repository
folder. The working tree holds `lotto_sms_raw.txt`, `archive_results.json` and
`archive_cache/`, all gitignored and all real data, and a folder-wide source set
would ship them inside the APK.

`android:allowBackup="false"`, plus `dataExtractionRules` excluding every
domain: Android's cloud backup would otherwise copy the dump to Google Drive.

The signing key lives outside the repository, in the folder
`LOTTO_KEYSTORE_DIR` names (default `~/.config/LottoTracker-signing`), and the
user keeps a second copy off this machine.
**An app's updates must be signed with the key that signed its first install**;
a lost key means the friend uninstalls, which deletes their data.

Before 2027 the user registers the package name and the key's certificate on a
limited distribution account in the Android Developer Console.
`tools/verify_apk.py`, by hand before a release like `verify_appimage.py`,
checks the built file (§7).

The package name is `za.co.antsprojectshub.lottotracker`. It is permanent once
the friend installs.

## 5. Invariants

Numbered after LOTTO-0001's INV-121, the highest in the project before this
spec (`grep -oh "INV-[0-9]\+" docs/specs/*.md | sort -t- -k2 -n | tail -1` →
`INV-121`).

- **INV-122** — On the phone, every route refuses a request carrying no token:
  `GET /`, `GET /status` and `GET /style.css` with neither the header nor the
  cookie get `403` and
  a zero-length body, and no ticket field appears in any response to them.
  *Test:* `tools/verify_page.py::android_routes_need_token`, which starts
  `make_server(..., token_on_every_route=True)` on `fixture_model()` and requests
  each route bare, with a wrong cookie, with a wrong header, with the right
  cookie alone and with the right header alone; and each POST route with the
  right cookie and no header, which gets `403` and writes nothing. Red under
  `--break` `get_token_unchecked`, `cookie_ignored`, `post_takes_cookie` and
  `cookie_writes`.
  *Breaks when:* `do_GET` checks the token only for POST, or reads the cookie
  but not the header, or the reverse, or a POST accepts the cookie.

- **INV-123** — The desktop server is unchanged: with `token_on_every_route`
  unset, `GET /` with no token still gets `200`.
  *Test:* `tools/verify_page.py::desktop_get_needs_no_token`; red under
  `--break token_default_on`.
  *Breaks when:* the default flips, so the desktop page loaded from the tray's
  plain URL starts answering `403`.

- **INV-124** — The APK holds no data file: no member named
  `lotto_sms_raw.txt`, `archive_results.json`, `accepted.json`,
  `sms_threads.json`, `sms_caught_up.json`, `expiry_warned.json`, `last_model.json` or
  `settings.json`, and none under `archive_cache/`; none, whatever its name,
  with the content of this machine's own data files or holding a ticket
  reference; and nothing in the app's Python archive that
  `android/python-sources.txt` does not list. That list names every project
  module `android_entry.py` reaches, and no other.
  *Test:* `tools/verify_apk.py`, by hand, on the built APK — no arrow; it reads
  every member of the APK and of every archive inside it. Red under `--break`
  `data_file`, `renamed_in_python`, `renamed_elsewhere` and `known_content`. The list:
  `tools/verify_paths.py::phone_sources`, red under
  `--break phone_import_unlisted`.
  *Breaks when:* the Gradle source set names the repository folder instead of
  the explicit list, or `android_entry.py` comes to import a module the list
  lacks.

- **INV-125** — The APK asks for exactly `READ_SMS`, `INTERNET` and
  `POST_NOTIFICATIONS`, plus what AndroidX WorkManager merges in:
  `WAKE_LOCK`, `ACCESS_NETWORK_STATE`, `RECEIVE_BOOT_COMPLETED`,
  `FOREGROUND_SERVICE` and AndroidX's own
  `<package>.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`. Android grants those
  five at install without asking. Its manifest sets `allowBackup="false"`.
  *Test:* `tools/verify_apk.py`, reading the merged manifest with the SDK's
  `aapt2 dump permissions` and `aapt2 dump xmltree` inside the build
  container; `aapt2` prints a `uses-permission-sdk-23` request in a form of its
  own, and both forms count. Red under `--break` `extra_permission`,
  `sdk23_permission` and `backup_on`.
  *Breaks when:* a library merges in a permission not in the list, or backup
  is left at its default of on.

- **INV-126** — No phone notification carries ticket data (INV-132), and
  every phone notice that names a desktop thing is translated:
  no string `android_entry.evening()` can return contains "KDE Connect",
  "tray" or "restart".
  *Test:* `tools/verify_expiry.py::phone_wording`, which feeds every member of
  `supervise.FAULT_NOTICES` and an `expiry_notice()` through `PHONE_WORDING`,
  then calls `evening()` on a temporary data folder holding no dump, with one
  qualifying ticket and a settings folder that cannot be written, and checks
  it returns exactly the phone forms of `WARN_STATE_NOTICE` and
  `SMS_QUIET_NOTICE`. A pause already set would attempt no save, so it would
  never produce the paused notice. Red under `--break phone_wording_skipped`.
  *Breaks when:* a new desktop notice is added to `supervise` and not to the
  table, or `evening()` skips the table.

- **INV-127** — The phone's page never names a desktop thing: rendered with
  `platform: "android"`, the HTML, script included, contains none of "tray",
  "KDE Connect", "python3" or "autostart" in any letter case, in every notice
  state `fixture_model()` can produce.
  *Test:* `tools/verify_page.py::android_page_wording`; red under `--break`
  `android_tray_heading`, `android_notice_desktop_words`, `restored_says_tray` and
  `android_js_wires_switches`.
  *Breaks when:* `page.py` gains a desktop sentence with no `platform` branch.

- **INV-128** — On the phone, `paths.DATA` is under `$XDG_DATA_HOME` and never
  the code folder.
  *Test:* `tools/verify_paths.py::android_form`, which sets
  `sys.platform = "android"` and `XDG_DATA_HOME` in a subprocess before importing
  `paths`, as INV-105's frozen case does; red under
  `--break android_data_is_code`.
  *Breaks when:* `DATA` tests `FROZEN` alone.

- **INV-129** — The phone imports through the dump's one writer path: every
  message `android_entry.import_messages()` writes passes `watch_sms.wanted()`,
  and a second call with the same rows writes nothing. It next asks the inbox
  for a day before the newest row it was handed, kept or refused, ignoring a row
  dated ahead of now.
  *Test:* `tools/verify_watch.py::android_import`, on a temporary dump, with
  one wanted row, one `EXCLUDE` row, a repeat and a row dated ahead; red under
  `LOTTO_BREAK` `import_own_writer` and `since_newest_kept`, since that verifier
  has no `--break` flag.
  *Breaks when:* `import_messages()` writes the dump itself, or filters with its
  own keyword list, or `since_ms()` reads the dump alone.

- **INV-130** — Returning to the app while its server runs never downloads
  results on a metered network, nor with the choice `off`; on an unmetered one it rebuilds on a new
  lottery SMS, after a build that failed, or once the stored choice's interval has passed since the last
  build, and on every return with `always`, the default.
  *Test:* `tools/verify_page.py::android_return_rule`, a table of
  `should_rebuild()` rows on each side of each interval; red under `--break`
  `metered_rebuilds`, `interval_ignored` and `failure_not_retried`. That
  `resume()` passes the failure on: `::android_return_state`; red under
  `failure_not_passed`.
  *Breaks when:* the metered test is dropped, or a choice's interval is not
  read.

- **INV-131** — The Wi-Fi choice is stored beside `open_on_start` and writing
  either keeps the other; the phone's page marks the stored choice and wires
  it to save; the desktop page has no such control; `POST /settings` refuses a
  value that is not a choice.
  *Test:* `tools/verify_page.py::wifi_choice_stored`; red under `--break`
  `settings_write_one_key` and `wifi_choice_unmarked`.
  *Breaks when:* `write_settings()` writes only the key it was handed, as it
  did before this choice existed.

- **INV-132** — No string `android_entry.evening()` returns names a game, a
  date or a draw count: every notice that is not one of
  `supervise.FAULT_NOTICES` becomes `android_entry.REMINDER`, and two
  qualifying tickets give it once.
  *Test:* `tools/verify_expiry.py::phone_names_no_ticket`, which calls
  `evening()` with two qualifying tickets, no dump and a writable settings
  folder, and checks it returns exactly `REMINDER` and the phone form of
  `SMS_QUIET_NOTICE`. Red under `--break phone_shows_rebuy`.
  *Breaks when:* `evening()` passes a re-buy notice through `phone()` as the
  desktop does.

- **INV-142** — A return to the app clears the re-buy pause; an interval of the
  Wi-Fi choice counts the time the phone slept; a lottery SMS imported on a
  metered network is rebuilt for on the next unmetered return; and `resume()`,
  `refresh()` and `stop_server()` act on the server running once no other thread
  holds it.
  *Test:* `tools/verify_page.py::android_return_state`, which calls `resume()`
  on a stand-in server with a clock that moved only in sleep, imports on a
  metered network, then swaps the server under each of the three while it waits;
  red under `--break` `return_keeps_pause`, `clock_stops_asleep`,
  `import_forgotten` and `server_unlocked`.
  *Breaks when:* only `start_server()` clears the pause, the interval is read
  from `time.monotonic()`, `resume()` trusts its own import's count alone, or
  `_running` is read outside the lock.

- **INV-144** — A server that replaces a running one begins its build after the
  replaced one's build has ended, so the model saved last read the newest
  messages.
  *Test:* `tools/verify_page.py::android_fresh_start_waits`, which holds the
  first build open and starts a second server; red under
  `--break fresh_start_overlaps`.
  *Breaks when:* `start_server()` starts its build at once.

- **INV-180** — A return on another South African date than the one the page was
  last loaded on reloads it, whether or not a rebuild starts; a second return
  the same day does not.
  *Test:* `tools/verify_page.py::android_new_day_redraws`, three returns on a
  metered network across a change of day; red under `--break new_day_page_kept`.
  *Breaks when:* the page is reloaded only when a build ends.

- **INV-181** — A failed import never stops the page or the evening check.
  `import_messages()` answers `IMPORT_FAILED`, logs the error's type alone, and
  leaves the rows to be asked for again; `SmsReader.importNew()` answers the same
  when the inbox cannot be read.
  *Test:* `tools/verify_watch.py::android_import_failure`, an append that raises
  as on a full disk, then one that works; red under
  `LOTTO_BREAK=import_failure_escapes`. No case runs the Kotlin half.
  *Breaks when:* the error leaves `import_messages()`, or the rows are marked as
  read.

- **INV-182** — A re-buy notice is recorded as said only when the phone would
  show it: `evening()` with `can_show` false returns nothing and records nothing.
  *Test:* `tools/verify_expiry.py::unshown_notice_is_not_spent`, one evening with
  notices off and the next with them on; red under
  `--break unshown_notice_spent`. That `Notices.canShow()` answers truly is
  checked by nothing.
  *Breaks when:* `evening()` makes its notices before asking.

- **INV-183** — Older results fetched while a build runs reach the page:
  another build starts once that one ends, and `fetch_older()` waits for it
  without holding the lock. With no server running, `refresh()` says the app is
  still starting, never that a refresh failed.
  *Test:* `tools/verify_page.py::android_older_results_reach_page`, which holds a
  build open while the fetch ends; red under `--break`
  `fetch_refusal_ignored` and `starting_reads_as_failure`.
  *Breaks when:* a refused refresh is taken for a started one.

LOTTO-0014's invariants and LOTTO-0034's INV-52 to INV-56 hold unchanged on the
phone; this spec adds the boundary above and does not restate them.

## 6. Failure modes

- **The friend installs the downloaded APK directly.** Play Protect blocks it
  and nothing installs; the README sends them to Obtainium (§4.7).
- **The friend denies SMS.** `READ_SMS` stays denied; the page shows §4.7's
  notice, never an empty table. Nothing else is attempted.
- **New messages cannot be read or saved** — a full disk, say. The app says so
  in a passing message and opens the page on the tickets it already had; the
  evening job checks those same tickets. The next import asks for the same rows
  (INV-181).
- **The friend revokes SMS later.** The evening import reads nothing; after
  `SMS_QUIET_DAYS` the phone-worded quiet notice says to check the permission.
- **The results feed is unreachable.** As on the desktop: the page keeps the
  last good figures, dated, and says what stopped the check (LOTTO-0002 INV-137,
  INV-139). Battery Saver is the common cause: it cuts the app off from the
  network whenever it is off the screen (measured on the user's phone,
  2026-12-07).
- **HTTPS fails on the phone's Python.** The AppImage needed
  `lottotracker.use_host_certificates()` because its bundled OpenSSL did not find
  the host's certificates (LOTTO-0102). Whether Chaquopy's Python finds a
  certificate store on Android is **unverified**; the first device build must
  fetch results before anything else is built on it (§15).
- **Android kills the app while the page is open.** The server thread dies with
  it; the next open starts a new one with a new port and token. Nothing is lost:
  the dump is written in one append (`watch_sms.append_new()`), and the last
  good figures are on disk.
- **WorkManager defers the evening job for days** (battery saver, a manufacturer's
  task killer). The warning is late. The page's own Overview still says what is
  running out (`serve.running_view()`) whenever the app is opened.
- **The signing key is lost.** No update can install over the friend's copy;
  they must uninstall, losing their data, and import again from the inbox. The
  SMSes are still on the phone, so the ledger rebuilds; accepted wins and the
  warned-ticket record do not.
- **Developer verification reaches South Africa before the key is registered.**
  New installs and updates refuse, short of Android's advanced flow for
  unregistered apps. Register before shipping the first APK to the friend.
- **The friend's bank messages differ from the user's.** Same bank, so the
  same parser applies; any unparsed ticket surfaces through the existing
  malformed and unknown-game notices, never silently.

## 7. Tests

| Test | Locks | Where |
|---|---|---|
| `android_routes_need_token` | INV-122 | `tools/verify_page.py` |
| `desktop_get_needs_no_token` | INV-123 | `tools/verify_page.py` |
| `android_page_wording` | INV-127 | `tools/verify_page.py` |
| `android_return_rule` | INV-130 | `tools/verify_page.py` |
| `wifi_choice_stored` | INV-131 | `tools/verify_page.py` |
| `android_return_state` | INV-142 | `tools/verify_page.py` |
| `android_fresh_start_waits` | INV-144 | `tools/verify_page.py` |
| `android_new_day_redraws` | INV-180 | `tools/verify_page.py` |
| `android_import_failure` | INV-181 | `tools/verify_watch.py` |
| `unshown_notice_is_not_spent` | INV-182 | `tools/verify_expiry.py` |
| `android_older_results_reach_page` | INV-183 | `tools/verify_page.py` |
| `phone_names_no_ticket` | INV-132 | `tools/verify_expiry.py` |
| `phone_wording` | INV-126 | `tools/verify_expiry.py` |
| `android_form` | INV-128 | `tools/verify_paths.py` |
| `android_import` | INV-129 | `tools/verify_watch.py` |
| `verify_apk.py` | INV-124, INV-125 | `tools/`, by hand before a release |
| `phone_sources` | INV-124's file list | `tools/verify_paths.py` |

The Python cases run headless in `./local-CI.sh` on both lanes where their
verifier already does. Each needs a `--break` (or the verifier's equivalent)
showing it red: no pre-fix code exists for greenfield cases, as `CLAUDE.md`
§ Commands says of `verify_page.py`.

**What no test reaches: the Kotlin.** The WebView, the cookie, the inbox query,
WorkManager and the notification are checked by a manual recipe on the user's
own phone before the friend gets a copy: install the APK through Obtainium,
allow SMS, confirm the page lists the same tickets the desktop page does, then
set the phone's clock to the evening before a ticket's last-but-one draw and
run the job over adb with
`cmd jobscheduler run -f -n androidx.work.systemjobscheduler <package> 0`.
Without `-n` the job is not found. Pull the notification shade down on the
locked phone: it shows only the fixed sentence.

## 8. Alternatives considered (and rejected)

- **A Kotlin rewrite.** Smaller and faster, but the bank's wording, the
  admission filter and the scoring would exist twice, and INV-32's lesson is
  that two filters drift. The user chose reuse (§3).
- **BeeWare (Briefcase and Toga), all in Python.** Its interface is native
  widgets, which would mean a second interface beside `page.py`, the opposite
  of the user's screens choice. Briefcase uses Chaquopy underneath anyway.
- **No socket: hand the page to the WebView through `shouldInterceptRequest`.**
  It removes the port entirely, but Android's interception hook cannot read a
  POST body, so `page.py`'s `XMLHttpRequest` POSTs would need a JavaScript
  bridge and a phone branch in the page's script — more change to LOTTO-0002's
  script than §4.4's one keyword.
- **Google Play with share-to-app import.** Passes Play's SMS rule, but the
  friend would forward each SMS by hand, which defeats "on its own". Kept as a
  possible later route, not built.
- **`RECEIVE_SMS` to import each message as it arrives.** Rejected in §3.
- **A public version carrying the fixed sentence, the full notice inside.**
  The phone's own setting overrides it: shown content is shown on the locked
  screen (§4.6). The user chose a notice that never names the ticket.
- **Posting the notice as `VISIBILITY_SECRET`.** It hides it from the locked
  screen entirely, so the reminder is not seen until the phone is unlocked.
- **The APK as a plain download.** Play Protect blocks it in South Africa
  (§4.7).

## 9. Out of scope

- A Windows version — tracked by LOTTO-0099.
- An iPhone version — tracked by LOTTO-0103.
- Banks other than Standard Bank — tracked by LOTTO-0079.
- New-ticket and new-win notifications on the phone — deferred (§3); not yet
  queued.
- In-app update checks; the user tells the friend when a new APK is out —
  deferred; not yet queued.
- A Play Store or F-Droid listing — deferred; F-Droid's rules on SMS
  permissions were not found in its inclusion policy and are unchecked.

## 10. What checks this

| Rule | What catches a breach |
|------|----------------------|
| INV-122 | `tools/verify_page.py::android_routes_need_token` |
| INV-123 | `tools/verify_page.py::desktop_get_needs_no_token` |
| INV-124 | `tools/verify_apk.py`, by hand before a release; the file list by `tools/verify_paths.py::phone_sources` |
| The build container sees no data file (§4.8) | `tools/verify_hooks.py::builds_see_tracked_files_only`, which reads the `podman run` line as text |
| INV-125 | `tools/verify_apk.py`, by hand before a release |
| INV-126 | `tools/verify_expiry.py::phone_wording` |
| INV-127 | `tools/verify_page.py::android_page_wording` |
| INV-128 | `tools/verify_paths.py::android_form` |
| INV-129 | `tools/verify_watch.py::android_import` |
| INV-130 | `tools/verify_page.py::android_return_rule`, `::android_return_state` for the failed build |
| INV-131 | `tools/verify_page.py::wifi_choice_stored` |
| INV-132 | `tools/verify_expiry.py::phone_names_no_ticket` |
| INV-142 | `tools/verify_page.py::android_return_state` |
| INV-144 | `tools/verify_page.py::android_fresh_start_waits` |
| INV-180 | `tools/verify_page.py::android_new_day_redraws`; that Kotlin obeys it: **nothing** — a reviewer reading `MainActivity.kt` |
| INV-181 | `tools/verify_watch.py::android_import_failure`; its Kotlin half: **nothing** — a reviewer reading `SmsReader.kt` |
| INV-182 | `tools/verify_expiry.py::unshown_notice_is_not_spent`; what Android answers: **nothing** — a reviewer reading `Notices.kt` |
| INV-183 | `tools/verify_page.py::android_older_results_reach_page` |
| Each menu item has its own thread (§4.2) | **nothing** — a reviewer reading `MainActivity.kt` |
| A tapped notice opens no second page (§4.4) | **nothing** — a reviewer reading `AndroidManifest.xml` and `MainActivity.kt` |
| `start_server()` and `fetch_older()` hold the lock too (§4.2) | **nothing** — a reviewer reading `android_entry.py` |
| Which answer to the permission prompt starts a build, and which links stay in the app (§4.4) | **nothing** — a reviewer reading `MainActivity.kt` |
| The page kept, and a rebuild run, on a return (§4.4) | **nothing** — the manual recipe in §7 |
| Kotlin holds no decision (§4.1) | **nothing** — a reviewer reading the Kotlin |
| Signing key kept off the repo and backed up (§4.8) | **nothing** — no `.gitignore` pattern or `verify_privacy.py` check covers a key file, and nothing checks the backup exists |
| Evening job runs after 22:00 SAST, and a late run does not make the next one late (§4.6) | **nothing** — the manual recipe in §7 |

## 11. Cross-doc impact

- **LOTTO-0014** — amended in place: §4 gains the `token_on_every_route`
  keyword and INV-122's boundary, citing this spec as its origin.
- **LOTTO-0015** — §4.1's `paths.py` gains the Android form.
- **LOTTO-0083 / LOTTO-0034** — cite `PHONE_WORDING` as the phone's form of
  their fixed sentences.
- **`CLAUDE.md`** — § Commands gains `tools/build_apk.sh` and
  `tools/verify_apk.py`; § Architecture's diagram gains the phone's inbox as a
  third source into `append_new()`.
- **`.claude/rules/architecture.md`** — a note for `android_entry.py` and
  `android/`.
- **`.claude/rules/verifiers.md`** — `verify_apk.py`'s row.
- **`README.md`** — an "On an Android phone" install section, through
  Obtainium.
- **`CHANGELOG.md`** — the release that ships it.

## 12. Cold-eyes loop log

Rows live in `../reviews/LOTTO-0106-android-app-loop-log.md`, kept on this
machine only.

## 13. Resource cost

- **Download size.** Chaquopy bundles a Python runtime; the stdlib-only code
  adds little. 38.8 MB for 1.1.1 with both ABIs (`verify_apk.py`, which prints
  it, 2026-11-22).
- **Storage.** The archive download on the desktop holds `archive_cache/` at
  25M (`du -sh archive_cache`, this machine, 2026-11-21) and
  `archive_results.json` at about 450 KB (`ls -la`). The phone holds the same.
- **Memory and battery.** The Python runtime lives as long as Android keeps
  the app's process; in the background its server thread waits on a socket
  and uses no CPU. No service stays resident, no loop polls, and the WebView
  page runs no script while idle (`CLAUDE.md` § Working conventions).
- **New dependencies.** Chaquopy (Gradle plugin) and AndroidX WorkManager —
  build-time and on-phone only. The WebView and its cookie store are
  Android's own. The desktop gains none.

## 14. Open questions

- **Will Google clear the "Harmful app" label?** Play Protect's scan labels
  the APK harmful when Obtainium installs it (§4.7). Google takes developer
  appeals; whether it clears an app that reads SMS is unknown.
- **How long Obtainium keeps working.** Its own first-run notice, read
  2026-11-23, says it will stop working on certified Android devices once
  Google requires every app's developer to be verified. Registering this app's
  key (§4.8) does not register Obtainium.
- **Does HTTPS work out of the box on Chaquopy's Python?** Settled by the first
  device build fetching results (§6).
- **How a limited distribution account authorises a device** — Google's posts
  give the device cap but this spec has not read the registration steps.
  Settled before the friend's first install.
- **Whether `supervise.fetch_older()`'s scrape is acceptable on a phone's data
  plan.** One fetch per pool per year since `backfill.FIRST_YEAR` (2022);
  measure the bytes on the first build and say it on the page if large.
- **Whether a cold start on mobile data should download.** A return no longer
  rebuilds on a metered network (§4.4), but a process Android has ended starts
  a fresh build, and so a download, on the next open. Measure its bytes; showing
  the kept model (LOTTO-0002 INV-137) with no build is the alternative.
