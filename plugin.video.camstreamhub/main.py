# -*- coding: utf-8 -*-
"""
Stream Hub — All My Services (plugin.video.camstreamhub)

One Netflix-style home screen for Cam's own subscriptions:
Netflix, Paramount+, Disney+ and Prime Video (Canada).

How it works (and why):
  * None of these services offer a public API, and all use Widevine DRM.
    Sign-in and playback therefore stay inside each service's own Kodi
    add-on (or its official Android TV app). This add-on NEVER asks for,
    sees, or stores a streaming password.
  * Discovery (poster rows, unified search, "which of my services has
    this in Canada?") comes from TMDB's watch-provider data, using a
    free API key the user pastes into Settings. Without a key the hub,
    My List and service launchers still work.
  * My List and Continue Watching are stored locally in the add-on
    profile folder only.
"""
import hashlib
import json
import os
import sys
import time
import urllib.parse
import urllib.request

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'resources', 'lib'))

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo('id')
HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
BASE_URL = sys.argv[0] if sys.argv else 'plugin://' + ADDON_ID + '/'
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
TMDB_BASE = 'https://api.themoviedb.org/3'
TMDB_IMG = 'https://image.tmdb.org/t/p/w500'
TMDB_FANART = 'https://image.tmdb.org/t/p/w1280'
CACHE_TTL = 6 * 60 * 60

# TMDB watch-provider IDs (Canada). Services split into tiers over time,
# so each entry lists every known variant ID for that service.
SERVICES = {
    'netflix': {
        'name': 'Netflix',
        'provider_ids': [8],
        'kodi_addons': ['plugin.video.netflix'],
        'android_packages': ['com.netflix.ninja', 'com.netflix.mediaclient'],
        'install_hint': 'Install the Netflix add-on from the CastagnaIT repository, '
                        'or the official Netflix app on Android TV. Note: the Kodi '
                        'Netflix add-on is community-made and its playback is '
                        'currently limited/unreliable on many devices.',
        'web': 'https://www.netflix.com/ca',
    },
    'paramount': {
        'name': 'Paramount+',
        'provider_ids': [531, 2303, 2304],  # incl. Basic with Ads (CA)
        'kodi_addons': ['slyguy.paramount.plus'],
        'android_packages': ['com.cbs.ott', 'com.cbs.ca'],
        'install_hint': 'Install Paramount+ from the SlyGuy repository '
                        '(k.slyguy.xyz), or the official Paramount+ app.',
        'web': 'https://www.paramountplus.com/ca',
    },
    'disney': {
        'name': 'Disney+',
        'provider_ids': [337],
        'kodi_addons': ['slyguy.disney.plus'],
        'android_packages': ['com.disney.disneyplus'],
        'install_hint': 'Install Disney+ from the SlyGuy repository '
                        '(k.slyguy.xyz), or the official Disney+ app.',
        'web': 'https://www.disneyplus.com/en-ca',
    },
    'prime': {
        'name': 'Prime Video',
        'provider_ids': [9, 119],
        'kodi_addons': ['plugin.video.amazon-test'],
        'android_packages': ['com.amazon.amazonvideo.livingroom',
                             'com.amazon.avod.thirdpartyclient'],
        'install_hint': 'Install Amazon VOD from the Sandmann79 repository, '
                        'or the official Prime Video app.',
        'web': 'https://www.primevideo.com',
    },
}
SERVICE_ORDER = ['netflix', 'paramount', 'disney', 'prime']


# ---------------------------------------------------------------- helpers
def log(msg):
    xbmc.log('[StreamHub] %s' % msg, xbmc.LOGINFO)


def enabled_services():
    out = []
    for key in SERVICE_ORDER:
        try:
            if ADDON.getSettingBool('show_' + key):
                out.append(key)
        except Exception:
            out.append(key)
    return out or list(SERVICE_ORDER)


def region():
    return (ADDON.getSetting('watch_region') or 'CA').strip().upper() or 'CA'


def tmdb_key():
    return (ADDON.getSetting('tmdb_api_key') or '').strip()


def build_url(**kwargs):
    return BASE_URL + '?' + urllib.parse.urlencode(kwargs)


def ensure_profile():
    if not xbmcvfs.exists(PROFILE):
        xbmcvfs.mkdirs(PROFILE)


def load_json(name, default):
    ensure_profile()
    path = os.path.join(PROFILE, name)
    try:
        with xbmcvfs.File(path) as f:
            return json.loads(f.read())
    except Exception:
        return default


def save_json(name, data):
    ensure_profile()
    path = os.path.join(PROFILE, name)
    with xbmcvfs.File(path, 'w') as f:
        f.write(json.dumps(data))


def add_folder(label, url, plot='', icon=None):
    item = xbmcgui.ListItem(label=label)
    if plot:
        item.setInfo('video', {'plot': plot})
    if icon:
        item.setArt({'icon': icon, 'thumb': icon})
    xbmcplugin.addDirectoryItem(HANDLE, url, item, isFolder=True)


def finish(content='videos'):
    xbmcplugin.setContent(HANDLE, content)
    xbmcplugin.endOfDirectory(HANDLE)


# ------------------------------------------------------------------- TMDB
def tmdb_get(path, params=None):
    key = tmdb_key()
    if not key:
        return None
    params = dict(params or {})
    params['api_key'] = key
    url = TMDB_BASE + path + '?' + urllib.parse.urlencode(params)
    cache_name = 'cache_' + hashlib.md5(url.encode('utf-8')).hexdigest() + '.json'
    cached = load_json(cache_name, None)
    if cached and time.time() - cached.get('_ts', 0) < CACHE_TTL:
        return cached.get('data')
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Kodi StreamHub/0.1.0'})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode('utf-8'))
    except Exception as exc:  # network / bad key / rate limit
        log('TMDB request failed: %s' % exc)
        xbmcgui.Dialog().notification('Stream Hub',
                                      'TMDB lookup failed — check the API key / connection',
                                      xbmcgui.NOTIFICATION_WARNING, 4000)
        return None
    save_json(cache_name, {'_ts': time.time(), 'data': data})
    return data


def provider_filter(service_keys):
    ids = []
    for key in service_keys:
        ids.extend(str(i) for i in SERVICES[key]['provider_ids'])
    return '|'.join(ids)


def discover(media_type, service_keys, page=1):
    data = tmdb_get('/discover/' + media_type, {
        'watch_region': region(),
        'with_watch_providers': provider_filter(service_keys),
        'with_watch_monetization_types': 'flatrate',
        'sort_by': 'popularity.desc',
        'include_adult': 'false',
        'page': page,
    })
    results = (data or {}).get('results', [])
    for r in results:
        r['media_type'] = media_type
    return results


def title_of(entry):
    return entry.get('title') or entry.get('name') or 'Unknown title'


def year_of(entry):
    date = entry.get('release_date') or entry.get('first_air_date') or ''
    return date[:4]


def add_title_item(entry, badge=''):
    media_type = entry.get('media_type') or ('movie' if entry.get('title') else 'tv')
    label = title_of(entry)
    year = year_of(entry)
    if year:
        label += ' (%s)' % year
    if badge:
        label += '  [COLOR gold]%s[/COLOR]' % badge
    item = xbmcgui.ListItem(label=label)
    info = {
        'title': title_of(entry),
        'plot': entry.get('overview') or '',
        'rating': entry.get('vote_average') or 0,
        'year': int(year) if year.isdigit() else 0,
        'mediatype': 'movie' if media_type == 'movie' else 'tvshow',
    }
    item.setInfo('video', info)
    art = {}
    if entry.get('poster_path'):
        art['poster'] = TMDB_IMG + entry['poster_path']
        art['thumb'] = art['poster']
    if entry.get('backdrop_path'):
        art['fanart'] = TMDB_FANART + entry['backdrop_path']
    if art:
        item.setArt(art)
    url = build_url(action='title', media_type=media_type, tmdb_id=entry.get('id'))
    mylist = load_json('mylist.json', [])
    in_list = any(str(m.get('id')) == str(entry.get('id')) and
                  m.get('media_type') == media_type for m in mylist)
    if in_list:
        ctx = [('Remove from My List',
                'RunPlugin(%s)' % build_url(action='remove_mylist',
                                            media_type=media_type,
                                            tmdb_id=entry.get('id')))]
    else:
        ctx = [('Add to My List',
                'RunPlugin(%s)' % build_url(action='add_mylist',
                                            media_type=media_type,
                                            tmdb_id=entry.get('id'),
                                            title=title_of(entry),
                                            poster=entry.get('poster_path') or '',
                                            backdrop=entry.get('backdrop_path') or '',
                                            year=year,
                                            plot=entry.get('overview') or ''))]
    item.addContextMenuItems(ctx)
    xbmcplugin.addDirectoryItem(HANDLE, url, item, isFolder=True)


def services_for_title(media_type, tmdb_id):
    """Which of Cam's services stream this title in his region (TMDB/JustWatch data)."""
    data = tmdb_get('/%s/%s/watch/providers' % (media_type, tmdb_id))
    results = ((data or {}).get('results') or {}).get(region()) or {}
    found = []
    for offer_type in ('flatrate', 'free', 'ads'):
        for offer in results.get(offer_type, []):
            pid = offer.get('provider_id')
            for key in enabled_services():
                if pid in SERVICES[key]['provider_ids'] and key not in found:
                    found.append(key)
    return found


# ------------------------------------------------------------- launching
def has_kodi_addon(addon_id):
    return xbmc.getCondVisibility('System.HasAddon(%s)' % addon_id)


def is_android():
    return xbmc.getCondVisibility('System.Platform.Android')


def open_service(service_key):
    svc = SERVICES[service_key]
    prefer_app = False
    try:
        prefer_app = ADDON.getSettingBool('prefer_android_app')
    except Exception:
        pass

    def try_android():
        if not is_android():
            return False
        for pkg in svc['android_packages']:
            # StartAndroidActivity fails silently if the package is absent,
            # so only claim success for the first (primary) package attempt
            # when the user explicitly prefers apps or no Kodi add-on exists.
            xbmc.executebuiltin('StartAndroidActivity(%s)' % pkg)
            return True
        return False

    def try_kodi_addon():
        for addon_id in svc['kodi_addons']:
            if has_kodi_addon(addon_id):
                xbmc.executebuiltin(
                    'ActivateWindow(Videos,plugin://%s/,return)' % addon_id)
                return True
        return False

    if prefer_app and try_android():
        return
    if try_kodi_addon():
        return
    if try_android():
        return
    if xbmcgui.Dialog().yesno(
            svc['name'] + ' is not set up on this device yet',
            svc['install_hint'] + '\n\nInstall it now? Stream Hub downloads '
            'the repository and Kodi confirms the add-on install. Sign-in '
            'stays inside ' + svc['name'] + ' — Stream Hub never asks for '
            'your password.',
            yeslabel='Install now', nolabel='Later'):
        import setup as hub_setup
        hub_setup.install_services([service_key])


# ------------------------------------------------------------------ views
def view_root():
    try:
        import updater
        updater.check_for_update()
    except Exception as exc:
        log('update check skipped: %s' % exc)
    keys = enabled_services()
    try:
        import setup as hub_setup
        missing = hub_setup.missing_services(keys)
    except Exception:
        missing = []
    if missing:
        add_folder('[B]Install playback add-ons (%s)[/B]'
                   % ', '.join(SERVICES[k]['name'] for k in missing),
                   build_url(action='install_deps'),
                   'One tap: downloads the CastagnaIT / SlyGuy / Sandmann79 '
                   'repositories and installs each service add-on.')
    if not tmdb_key():
        add_folder('[B]Set up poster rows & unified search (free TMDB key)[/B]',
                   build_url(action='setup'),
                   'Two minutes, once. The service launchers below work without it.')
    else:
        add_folder('[B]Search all my services[/B]', build_url(action='search'),
                   'One search across Netflix, Paramount+, Disney+ and Prime Video.')
        add_folder('Popular Movies on My Services',
                   build_url(action='row', kind='popular_movies'))
        add_folder('Popular TV on My Services',
                   build_url(action='row', kind='popular_tv'))
    add_folder('My List', build_url(action='mylist'))
    add_folder('Continue Watching', build_url(action='history'))
    for key in keys:
        svc = SERVICES[key]
        try:
            import setup as hub_setup
            installed = any(hub_setup.has_addon(a) for a in svc['kodi_addons'])
        except Exception:
            installed = any(has_kodi_addon(a) for a in svc['kodi_addons'])
        status = 'Kodi add-on ready' if installed else (
            'tap to set up / open')
        add_folder('%s  [COLOR grey](%s)[/COLOR]' % (svc['name'], status),
                   build_url(action='service', service=key),
                   'Browse %s titles and open %s.' % (svc['name'], svc['name']))
    add_folder('Check for updates', build_url(action='update_check'))
    add_folder('Settings', build_url(action='settings'))
    finish('videos')


def view_setup():
    xbmcgui.Dialog().ok(
        'Free TMDB key (2 minutes)',
        '1. Go to themoviedb.org and create a free account.\n'
        '2. Open Settings > API and request a Developer key.\n'
        '3. Paste the API Key (v3 auth) into Stream Hub Settings > '
        'Poster rows & search.\n\n'
        'That unlocks Netflix-style poster rows and Canadian availability '
        'badges for your four services. No streaming passwords are ever '
        'entered here — sign-in stays in each service\'s own app/add-on.')
    ADDON.openSettings()
    finish()


def view_service(service_key):
    svc = SERVICES[service_key]
    add_folder('[B]Open %s[/B]' % svc['name'],
               build_url(action='open_service', service=service_key),
               svc['install_hint'])
    if tmdb_key():
        add_folder('Popular Movies on %s' % svc['name'],
                   build_url(action='row', kind='service_movies', service=service_key))
        add_folder('Popular TV on %s' % svc['name'],
                   build_url(action='row', kind='service_tv', service=service_key))
    finish()


def view_row(kind, service_key=None):
    if not tmdb_key():
        view_setup()
        return
    if kind == 'popular_movies':
        entries = discover('movie', enabled_services())
        content = 'movies'
    elif kind == 'popular_tv':
        entries = discover('tv', enabled_services())
        content = 'tvshows'
    elif kind == 'service_movies':
        entries = discover('movie', [service_key])
        content = 'movies'
    elif kind == 'service_tv':
        entries = discover('tv', [service_key])
        content = 'tvshows'
    else:
        entries, content = [], 'videos'
    if not entries:
        add_folder('Nothing came back — check the TMDB key in Settings',
                   build_url(action='settings'))
    for entry in entries:
        add_title_item(entry)
    finish(content)


def view_search():
    query = xbmcgui.Dialog().input('Search Netflix, Paramount+, Disney+, Prime Video')
    if not query:
        finish()
        return
    if not tmdb_key():
        # No-key fallback: hand the search to each service in turn.
        for key in enabled_services():
            add_folder('Search "%s" in %s (opens %s)' % (query, SERVICES[key]['name'],
                                                         SERVICES[key]['name']),
                       build_url(action='open_service', service=key))
        finish()
        return
    data = tmdb_get('/search/multi', {'query': query, 'include_adult': 'false',
                                      'region': region()})
    results = [r for r in (data or {}).get('results', [])
               if r.get('media_type') in ('movie', 'tv')][:20]
    shown = 0
    for entry in results:
        keys = services_for_title(entry['media_type'], entry['id'])
        if not keys:
            continue  # not on any of Cam's services in Canada
        badge = ' · '.join(SERVICES[k]['name'] for k in keys)
        add_title_item(entry, badge=badge)
        shown += 1
    if not shown:
        add_folder('Not on your four services in %s (per TMDB) — try another title'
                   % region(), build_url(action='search'))
    finish('videos')


def view_title(media_type, tmdb_id):
    data = tmdb_get('/%s/%s' % (media_type, tmdb_id)) or {}
    entry = dict(data)
    entry['media_type'] = media_type
    keys = services_for_title(media_type, tmdb_id) if tmdb_key() else []
    if keys:
        for key in keys:
            add_folder('[B]Watch on %s[/B]' % SERVICES[key]['name'],
                       build_url(action='play', service=key, media_type=media_type,
                                  tmdb_id=tmdb_id, title=title_of(entry)),
                       'Opens %s — search "%s" there to play. Sign-in and DRM '
                       'playback happen in %s itself.'
                       % (SERVICES[key]['name'], title_of(entry), SERVICES[key]['name']))
    else:
        add_folder('Availability unknown — open a service and search "%s"'
                   % title_of(entry), build_url(action='root'))
        for key in enabled_services():
            add_folder('Open %s' % SERVICES[key]['name'],
                       build_url(action='play', service=key, media_type=media_type,
                                  tmdb_id=tmdb_id, title=title_of(entry)))
    add_folder('Add to My List',
               build_url(action='add_mylist', media_type=media_type, tmdb_id=tmdb_id,
                         title=title_of(entry), poster=entry.get('poster_path') or '',
                         backdrop=entry.get('backdrop_path') or '',
                         year=year_of(entry), plot=entry.get('overview') or ''))
    if entry.get('overview'):
        add_folder('[I]%s[/I]' % entry['overview'][:300], build_url(action='root'))
    finish('movies' if media_type == 'movie' else 'tvshows')


def view_mylist():
    items = load_json('mylist.json', [])
    if not items:
        add_folder('My List is empty — long-press a title and choose "Add to My List"',
                   build_url(action='root'))
    for m in items:
        add_title_item({'id': m.get('id'), 'media_type': m.get('media_type'),
                        'title': m.get('title'), 'name': m.get('title'),
                        'poster_path': m.get('poster'), 'backdrop_path': m.get('backdrop'),
                        'release_date': (m['year'] + '-01-01') if m.get('year') else '',
                        'overview': m.get('plot') or ''})
    finish('videos')


def view_history():
    items = load_json('history.json', [])
    if not items:
        add_folder('Nothing here yet — titles you open land in Continue Watching',
                   build_url(action='root'))
    for h in items:
        label = '%s  [COLOR grey]via %s[/COLOR]' % (
            h.get('title'), SERVICES.get(h.get('service'), {}).get('name', h.get('service')))
        add_folder(label, build_url(action='title', media_type=h.get('media_type'),
                                    tmdb_id=h.get('id')))
    finish('videos')


# ---------------------------------------------------------------- actions
def record_history(service_key, media_type, tmdb_id, title):
    items = [h for h in load_json('history.json', [])
             if not (str(h.get('id')) == str(tmdb_id) and h.get('media_type') == media_type)]
    items.insert(0, {'id': tmdb_id, 'media_type': media_type, 'title': title,
                     'service': service_key, 'ts': int(time.time())})
    save_json('history.json', items[:50])


def router(paramstring):
    params = dict(urllib.parse.parse_qsl(paramstring.lstrip('?')))
    action = params.get('action', 'root')
    if action == 'root':
        view_root()
    elif action == 'setup':
        view_setup()
    elif action == 'service':
        view_service(params.get('service'))
    elif action == 'row':
        view_row(params.get('kind'), params.get('service'))
    elif action == 'search':
        view_search()
    elif action == 'title':
        view_title(params.get('media_type', 'movie'), params.get('tmdb_id'))
    elif action == 'mylist':
        view_mylist()
    elif action == 'history':
        view_history()
    elif action == 'open_service':
        open_service(params.get('service'))
        finish()
    elif action == 'play':
        record_history(params.get('service'), params.get('media_type'),
                       params.get('tmdb_id'), params.get('title'))
        xbmcgui.Dialog().notification(
            'Opening ' + SERVICES[params.get('service')]['name'],
            'Search "%s" there to play' % params.get('title'),
            xbmcgui.NOTIFICATION_INFO, 3500)
        open_service(params.get('service'))
        finish()
    elif action == 'add_mylist':
        items = load_json('mylist.json', [])
        entry = {'id': params.get('tmdb_id'), 'media_type': params.get('media_type'),
                 'title': params.get('title'), 'poster': params.get('poster'),
                 'backdrop': params.get('backdrop'), 'year': params.get('year'),
                 'plot': params.get('plot')}
        if not any(str(m.get('id')) == str(entry['id']) and
                   m.get('media_type') == entry['media_type'] for m in items):
            items.insert(0, entry)
            save_json('mylist.json', items)
        xbmcgui.Dialog().notification('Stream Hub', 'Added to My List',
                                      xbmcgui.NOTIFICATION_INFO, 2500)
        xbmc.executebuiltin('Container.Refresh')
    elif action == 'remove_mylist':
        items = [m for m in load_json('mylist.json', [])
                 if not (str(m.get('id')) == str(params.get('tmdb_id')) and
                         m.get('media_type') == params.get('media_type'))]
        save_json('mylist.json', items)
        xbmcgui.Dialog().notification('Stream Hub', 'Removed from My List',
                                      xbmcgui.NOTIFICATION_INFO, 2500)
        xbmc.executebuiltin('Container.Refresh')
    elif action == 'install_deps':
        import setup as hub_setup
        hub_setup.install_services(enabled_services())
        # Do NOT Container.Refresh here: refreshing re-runs this very
        # action URL, which looped the installer. Going back re-renders
        # the home screen, where the install item is now hidden.
        finish()
    elif action == 'update_check':
        import updater
        updater.check_for_update(force=True, notify_if_current=True)
        finish()
    elif action == 'settings':
        ADDON.openSettings()
        finish()
    else:
        view_root()


if __name__ == '__main__':
    router(sys.argv[2] if len(sys.argv) > 2 else '')
