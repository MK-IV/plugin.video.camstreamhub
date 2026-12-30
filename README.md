# Stream Hub — All My Services (Kodi add-on v0.3.0)

One Netflix-style home screen for your own subscriptions: **Netflix, Paramount+,
Disney+ and Prime Video** (Canada).

## The honest bit first

None of these services offer a public API, and every one uses Widevine DRM.
So no add-on can legally merge their actual video streams or logins into one
player. What Stream Hub does instead — the same approach as aggregators like
Whitelodge — is:

- **One home screen** with poster rows (Popular Movies / Popular TV across
  your four services, plus per-service rows)
- **One search** that tells you which of *your* services has a title in Canada
- **My List + Continue Watching** stored locally on the Kodi device
- **One-tap handoff**: tapping Watch opens that service's own Kodi add-on
  (or its official Android TV app), where you sign in and DRM playback happens

Stream Hub never asks for, sees, or stores any streaming password.

## Install

1. In Kodi: **Settings → System → Add-ons → Unknown sources = ON**
2. **Add-ons → Install from zip file** → pick
   `plugin.video.camstreamhub-0.3.0.zip`
3. Open **Video add-ons → Stream Hub — All My Services**

## One-time setup for poster rows + unified search (2 minutes)

Discovery data comes from TMDB (the same JustWatch-fed availability data
behind "where to watch" listings):

1. Free account at themoviedb.org → **Settings → API** → request a Developer key
2. In Stream Hub: **Settings → Poster rows & search** → paste the
   **API Key (v3 auth)**
3. Region defaults to **CA**

Without the key, the hub, My List and service launchers still work — you
just don't get poster rows or availability badges.

## Playback add-ons / apps it hands off to

| Service | Kodi add-on it looks for | Fallback |
|---|---|---|
| Netflix | `plugin.video.netflix` (CastagnaIT repo) | Official Netflix app. ⚠️ The Kodi Netflix add-on is community-made; its own project warns development is suspended and playback is limited to SD on some Linux/Android devices. On Android TV the official app is the reliable route — turn on "Prefer the Android TV app" in Stream Hub settings. |
| Paramount+ | `slyguy.paramount.plus` (SlyGuy repo, k.slyguy.xyz) | Official Paramount+ app |
| Disney+ | `slyguy.disney.plus` (SlyGuy repo, k.slyguy.xyz) | Official Disney+ app |
| Prime Video | `plugin.video.amazon-test` / Amazon VOD (Sandmann79 repo) | Official Prime Video app |

These four playback add-ons are declared as **optional dependencies** in `addon.xml`: if their repositories are already installed in Kodi, Kodi pulls them in automatically; if not, Stream Hub still installs and falls back to the official apps. They are not hard dependencies on purpose — hard dependencies from third-party repos would make Stream Hub refuse to install until every repo was added first.

Sign in inside each of those once; Stream Hub just opens the right door.
Your Netflix/Disney+/Prime may be billed through TELUS Stream+ — that
doesn't matter, you sign in with the same accounts. Paramount+ Basic with
Ads is included in the Canadian availability matching.

## Known limits of v0.3.0

- Tapping Watch opens the service; you search the title there. Deep-linking
  straight to a title inside each third-party add-on needs per-add-on URL
  schemes that change often — that's the v0.2 target once we see which
  playback add-ons/apps you actually install.
- Availability badges are TMDB/JustWatch data for Canada: very good, not
  gospel. A title can leave a service before the data updates.

## Tell Muse next

- What device Kodi runs on (Android TV box? Fire Stick? PC? Raspberry Pi?)
- Which playback add-ons/apps you installed
- Any error you hit, with the exact message

Then v0.2 can add direct title deep-links and tune the rows.

## Auto-update

Stream Hub checks the version in `addon.xml` on GitHub
(MK-IV/plugin.video.camstreamhub, main branch) at Kodi startup and when
you open the add-on, at most twice a day. If GitHub's version is greater
than the installed version, it prompts **Install now / Later**; installing
downloads the repo archive, verifies it is this add-on at that version,
and extracts it over the installed copy, keeping your settings, My List
and artwork. Restart Kodi after updating. There's also a manual
**Check for updates** item on the home screen, and the automatic check
can be turned off in Settings.

⚠️ The GitHub repo must be **public** for this to work — Kodi has no
GitHub login, so a private repo is invisible to the checker and it will
quietly do nothing.

## Building the zip from source

Binary art (icon/fanart) is generated, not committed:

    pip install pillow
    python3 tools/build_zip.py
