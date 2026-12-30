# -*- coding: utf-8 -*-
"""
GitHub auto-update for Stream Hub.

Checks the version in addon.xml on the main branch of
MK-IV/plugin.video.camstreamhub. If it is greater than the installed
version, prompts the user; on "Install now" it downloads the repo
archive from GitHub, verifies it really is this add-on at that version,
and extracts it over the installed add-on folder (preserving the
generated icon/fanart, which are not committed to the repo).

NOTE: the GitHub repository must be PUBLIC for this to work — Kodi has
no GitHub credentials, so a private repo returns 404 and the check
quietly does nothing.
"""
import json
import os
import re
import shutil
import time
import urllib.request
import zipfile

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo('id')
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
ADDON_PATH = xbmcvfs.translatePath(ADDON.getAddonInfo('path'))
REPO = 'MK-IV/plugin.video.camstreamhub'
RAW_ADDON_XML = ('https://raw.githubusercontent.com/%s/main/'
                 'plugin.video.camstreamhub/addon.xml' % REPO)
ARCHIVE_URL = 'https://github.com/%s/archive/refs/heads/main.zip' % REPO
CHECK_INTERVAL = 12 * 60 * 60  # at most twice a day
STATE_FILE = 'update_state.json'


def log(msg):
    xbmc.log('[StreamHub updater] %s' % msg, xbmc.LOGINFO)


def parse_version(text):
    parts = []
    for chunk in str(text).strip().lstrip('v').split('.'):
        digits = re.match(r'\d+', chunk)
        parts.append(int(digits.group()) if digits else 0)
    return tuple(parts)


def installed_version():
    return ADDON.getAddonInfo('version')


def _state():
    try:
        with xbmcvfs.File(os.path.join(PROFILE, STATE_FILE)) as f:
            return json.loads(f.read())
    except Exception:
        return {}


def _save_state(state):
    if not xbmcvfs.exists(PROFILE):
        xbmcvfs.mkdirs(PROFILE)
    with xbmcvfs.File(os.path.join(PROFILE, STATE_FILE), 'w') as f:
        f.write(json.dumps(state))


def fetch_remote_version():
    """Version string from GitHub addon.xml, or None if unreachable/private."""
    try:
        req = urllib.request.Request(
            RAW_ADDON_XML, headers={'User-Agent': 'Kodi StreamHub updater'})
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml = resp.read().decode('utf-8')
    except Exception as exc:
        log('version check failed (private repo?): %s' % exc)
        return None
    match = re.search(r'<addon[^>]*\bversion="([^"]+)"', xml)
    return match.group(1) if match else None


def _download(url, dest):
    req = urllib.request.Request(
        url, headers={'User-Agent': 'Kodi StreamHub updater'})
    with urllib.request.urlopen(req, timeout=60) as resp, open(dest, 'wb') as out:
        shutil.copyfileobj(resp, out)


def install_update(remote_version):
    """Download the GitHub archive and extract the add-on over itself."""
    tmp_zip = os.path.join(PROFILE, 'streamhub-update.zip')
    tmp_dir = os.path.join(PROFILE, 'streamhub-update')
    try:
        _download(ARCHIVE_URL, tmp_zip)
        if os.path.isdir(tmp_dir):
            shutil.rmtree(tmp_dir)
        os.makedirs(tmp_dir)
        with zipfile.ZipFile(tmp_zip) as z:
            # Path-traversal guard: every member must stay inside tmp_dir.
            root = os.path.realpath(tmp_dir)
            for name in z.namelist():
                target = os.path.realpath(os.path.join(tmp_dir, name))
                if not (target == root or target.startswith(root + os.sep)):
                    raise ValueError('unsafe path in update zip: %s' % name)
            z.extractall(tmp_dir)
        # Archive layout: <repo>-main/plugin.video.camstreamhub/...
        candidates = [os.path.join(tmp_dir, d, ADDON_ID)
                      for d in os.listdir(tmp_dir)]
        source = next((c for c in candidates
                       if os.path.isfile(os.path.join(c, 'addon.xml'))), None)
        if not source:
            raise ValueError('add-on folder not found in update zip')
        with open(os.path.join(source, 'addon.xml'), encoding='utf-8') as f:
            xml = f.read()
        if 'id="%s"' % ADDON_ID not in xml:
            raise ValueError('update zip is a different add-on')
        match = re.search(r'<addon[^>]*\bversion="([^"]+)"', xml)
        if not match or parse_version(match.group(1)) != parse_version(remote_version):
            raise ValueError('update zip version does not match the prompt')
        # Preserve generated art (not committed to the repo).
        for art in ('icon.png', 'fanart.jpg'):
            old = os.path.join(ADDON_PATH, 'resources', art)
            new = os.path.join(source, 'resources', art)
            if os.path.isfile(old) and not os.path.isfile(new):
                os.makedirs(os.path.dirname(new), exist_ok=True)
                shutil.copyfile(old, new)
        # Copy over the installed add-on (settings live in the profile,
        # so they survive untouched).
        for dirpath, _dirs, files in os.walk(source):
            rel = os.path.relpath(dirpath, source)
            dest_dir = ADDON_PATH if rel == '.' else os.path.join(ADDON_PATH, rel)
            if not os.path.isdir(dest_dir):
                os.makedirs(dest_dir)
            for name in files:
                shutil.copyfile(os.path.join(dirpath, name),
                                os.path.join(dest_dir, name))
        return True
    except Exception as exc:
        log('update install failed: %s' % exc)
        xbmcgui.Dialog().ok('Stream Hub update failed',
                            'Could not install v%s.\n%s\n\n'
                            'You can update manually from the GitHub repo.'
                            % (remote_version, exc))
        return False
    finally:
        try:
            if os.path.isfile(tmp_zip):
                os.remove(tmp_zip)
            if os.path.isdir(tmp_dir):
                shutil.rmtree(tmp_dir)
        except Exception:
            pass


def check_for_update(force=False, notify_if_current=False):
    """Prompt if GitHub has a newer version. Returns True if updated."""
    try:
        if not force and not ADDON.getSettingBool('auto_update_check'):
            return False
    except Exception:
        pass
    state = _state()
    now = time.time()
    if not force and now - state.get('last_check', 0) < CHECK_INTERVAL:
        return False
    remote = fetch_remote_version()
    state['last_check'] = now
    _save_state(state)
    if not remote:
        if notify_if_current:
            xbmcgui.Dialog().ok(
                'Stream Hub updates',
                'Could not reach the GitHub version file. If the repo is '
                'still private, Kodi cannot see it — make '
                'MK-IV/plugin.video.camstreamhub public to enable '
                'auto-updates.')
        return False
    if parse_version(remote) <= parse_version(installed_version()):
        if notify_if_current:
            xbmcgui.Dialog().notification(
                'Stream Hub', 'You are on the latest version (v%s)'
                % installed_version(), xbmcgui.NOTIFICATION_INFO, 3000)
        return False
    # Don't nag about the same version more than once a day.
    if (not force and state.get('prompted_version') == remote
            and now - state.get('prompted_at', 0) < 24 * 60 * 60):
        return False
    state['prompted_version'] = remote
    state['prompted_at'] = now
    _save_state(state)
    install = xbmcgui.Dialog().yesno(
        'Stream Hub update available',
        'Version %s is available on GitHub (you have v%s).\n'
        'Install it now? Your settings and My List are kept.'
        % (remote, installed_version()),
        yeslabel='Install now', nolabel='Later')
    if not install:
        return False
    if install_update(remote):
        xbmcgui.Dialog().ok(
            'Stream Hub updated',
            'Version %s is installed. Restart Kodi to finish updating.'
            % remote)
        return True
    return False
