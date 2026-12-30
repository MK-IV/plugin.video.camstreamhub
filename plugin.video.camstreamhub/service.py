# -*- coding: utf-8 -*-
"""Stream Hub background service: GitHub update check shortly after login."""
import os
import sys

import xbmc
import xbmcaddon

ADDON = xbmcaddon.Addon()
LIB = os.path.join(ADDON.getAddonInfo('path'), 'resources', 'lib')
if LIB not in sys.path:
    sys.path.insert(0, LIB)


def main():
    monitor = xbmc.Monitor()
    # Let Kodi finish starting up before showing any prompt.
    if monitor.waitForAbort(30):
        return
    try:
        import updater
        updater.check_for_update()
    except Exception as exc:
        xbmc.log('[StreamHub service] update check failed: %s' % exc,
                 xbmc.LOGWARNING)


if __name__ == '__main__':
    main()
