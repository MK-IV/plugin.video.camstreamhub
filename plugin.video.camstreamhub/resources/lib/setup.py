# -*- coding: utf-8 -*-
"""
Playback add-on installer for Stream Hub.

Stream Hub itself cannot play Netflix/Paramount+/Disney+/Prime Video
(DRM + no public APIs), so each service needs its own Kodi add-on.
Those add-ons live in third-party repositories, which is why they
cannot be hard dependencies: Kodi would refuse to install Stream Hub
until the repositories existed.

This module closes that gap from inside Stream Hub:
  1. Downloads the official repository zip for each missing service
     (CastagnaIT for Netflix, SlyGuy for Disney+/Paramount+,
     Sandmann79 for Prime Video) and installs it.
  2. Refreshes Kodi's add-on repositories.
  3. Asks Kodi to install the service add-on itself (Kodi shows its
     own confirmation with the dependency list).

Nothing here asks for or stores a streaming password; sign-in stays
inside each service's own add-on.
"""
import json
import os
import urllib.request
import zipfile

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON = xbmcaddon.Addon()
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
ADDONS_DIR = xbmcvfs.translatePath('special://home/addons/')

# service key -> (display name, kodi add-on id, repository id, repository zip URL)
TARGETS = {
    'netflix': ('Netflix', 'plugin.video.netflix', 'repository.castagnait',
                'https://github.com/castagnait/repository.castagnait/raw/kodi/'
                'repository.castagnait-2.0.1.zip'),
    'disney': ('Disney+', 'slyguy.disney.plus', 'repository.slyguy',
               'https://k.slyguy.xyz/repository.slyguy.zip'),
    'paramount': ('Paramount+', 'slyguy.paramount.plus', 'repository.slyguy',
                  'https://k.slyguy.xyz/repository.slyguy.zip'),
    'prime': ('Prime Video', 'plugin.video.amazon-test',
              'repository.sandmann79.plugins',
              'https://github.com/Sandmann79/xbmc/releases/download/Repository/'
              'repository.sandmann79.plugins-1.0.4.zip'),
}


def log(msg):
    xbmc.log('[StreamHub setup] %s' % msg, xbmc.LOGINFO)


def has_addon(addon_id):
    # JSON-RPC is authoritative; the System.HasAddon condition can lag
    # behind a just-finished install, which caused an install loop.
    resp = _jsonrpc('Addons.GetAddonDetails',
                    {'addonid': addon_id, 'properties': ['enabled']})
    details = (resp.get('result') or {}).get('addon') or {}
    if details:
        return bool(details.get('enabled', True))
    if 'error' in resp:
        return False
    return xbmc.getCondVisibility('System.HasAddon(%s)' % addon_id)


def missing_services(service_keys):
    return [k for k in service_keys
            if k in TARGETS and not has_addon(TARGETS[k][1])]


def _jsonrpc(method, params):
    payload = json.dumps({'jsonrpc': '2.0', 'id': 1,
                          'method': method, 'params': params})
    try:
        return json.loads(xbmc.executeJSONRPC(payload))
    except Exception as exc:
        log('JSON-RPC %s failed: %s' % (method, exc))
        return {}


def _download(url, dest):
    req = urllib.request.Request(url, headers={'User-Agent': 'Kodi StreamHub'})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    with open(dest, 'wb') as f:
        f.write(data)
    return len(data)


def _install_repository_zip(name, repo_id, url, progress):
    """Download a repository zip and unpack it into Kodi's addons folder."""
    if has_addon(repo_id):
        log('%s repository already installed' % name)
        return True
    if not xbmcvfs.exists(PROFILE):
        xbmcvfs.mkdirs(PROFILE)
    zip_path = os.path.join(PROFILE, repo_id + '.zip')
    progress.update(0, 'Downloading the %s repository…' % name)
    try:
        _download(url, zip_path)
    except Exception as exc:
        log('repository download failed (%s): %s' % (url, exc))
        return False
    try:
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            # Safety: only unpack a single top-level add-on folder, no
            # absolute paths or parent-directory escapes.
            for member in names:
                norm = member.replace('\\', '/')
                if norm.startswith('/') or '..' in norm.split('/'):
                    log('refusing unsafe zip member: %s' % member)
                    return False
            top = {n.split('/')[0] for n in names if n.strip('/')}
            if len(top) != 1:
                log('unexpected repository zip layout: %s' % top)
                return False
            zf.extractall(ADDONS_DIR)
    except Exception as exc:
        log('repository unpack failed: %s' % exc)
        return False
    finally:
        try:
            os.remove(zip_path)
        except OSError:
            pass
    # Register the new add-on with Kodi and enable it.
    xbmc.executebuiltin('UpdateLocalAddons')
    xbmc.sleep(1500)
    _jsonrpc('Addons.SetAddonEnabled', {'addonid': repo_id, 'enabled': True})
    xbmc.sleep(500)
    ok = has_addon(repo_id)
    log('%s repository install %s' % (name, 'ok' if ok else 'not detected'))
    return ok


def install_services(service_keys):
    """Install repositories + playback add-ons for the given services."""
    todo = missing_services(service_keys)
    dialog = xbmcgui.Dialog()
    if not todo:
        # Quietly do nothing: this path used to pop a dialog every time
        # the home screen refreshed, which read as notification spam.
        log('all playback add-ons already installed; nothing to do')
        return
    names = ', '.join(TARGETS[k][0] for k in todo)
    if not dialog.yesno(
            'Install playback add-ons?',
            'Stream Hub will download the official community repositories '
            'and install the playback add-ons for: %s.\n\n'
            'This is the only confirmation — all of them install after '
            'you tap Install. Sign-in happens inside each service '
            'add-on afterwards; Stream Hub never sees your passwords.'
            % names,
            yeslabel='Install', nolabel='Not now'):
        return

    progress = xbmcgui.DialogProgress()
    progress.create('Stream Hub setup', 'Preparing…')
    repos_done = {}
    failures = []
    try:
        for key in todo:
            name, addon_id, repo_id, url = TARGETS[key]
            if repo_id not in repos_done:
                repos_done[repo_id] = _install_repository_zip(
                    name, repo_id, url, progress)
            if not repos_done[repo_id]:
                failures.append('%s (repository download failed)' % name)
        progress.update(60, 'Refreshing add-on repositories…')
        xbmc.executebuiltin('UpdateAddonRepos')
        xbmc.sleep(4000)
    finally:
        progress.close()

    for key in todo:
        name, addon_id, repo_id, _url = TARGETS[key]
        if repo_id in repos_done and not repos_done[repo_id]:
            continue
        if has_addon(addon_id):
            continue
        # Silent install: the user already confirmed once above, so
        # suppress Kodi's per-add-on confirmation dialogs.
        _jsonrpc('Addons.InstallAddon',
                 {'addonid': addon_id, 'prompt': False})
        # Give the install dialog time to finish before the next one.
        for _ in range(60):
            xbmc.sleep(1000)
            if has_addon(addon_id):
                break

    still_missing = [TARGETS[k][0] for k in todo
                     if not has_addon(TARGETS[k][1])]
    if still_missing:
        dialog.ok(
            'Almost there',
            'Still not installed: %s.\n\n%s\n'
            'You can also install them manually: Add-ons > Install from '
            'repository, then pick the service add-on. Restarting Kodi '
            'and running "Install / repair playback add-ons" again '
            'often clears a stuck repository refresh.'
            % (', '.join(still_missing),
               ('Failures: ' + '; '.join(failures) + '\n') if failures else ''))
    else:
        dialog.ok('Stream Hub',
                  'Playback add-ons installed for: %s.\n\n'
                  'Open each service from Stream Hub and sign in there '
                  'once. After that, Watch buttons hand straight over.'
                  % names)
