"""Opt-in GitHub release checks; no downloads, installation, or scene data."""
import json
import os
from pathlib import Path
import queue
import re
import tempfile
import threading
import urllib.error
import urllib.request

from smcr_version import VERSION
REPOSITORY = 'https://github.com/samsamthecodeman/modo-multi-camera-renderer'
API_URL = 'https://api.github.com/repos/samsamthecodeman/modo-multi-camera-renderer/releases/latest'


def settings_path():
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'MultiCameraRender/updates.json'


def startup_enabled():
    try:
        data = json.loads(settings_path().read_text(encoding='utf-8'))
        return isinstance(data, dict) and data.get('check_on_startup') is True
    except (OSError, ValueError):
        return False


def save_startup(enabled):
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='updates-', suffix='.tmp', delete=False) as stream:
            temporary = stream.name
            json.dump({'check_on_startup': bool(enabled)}, stream)
        os.replace(temporary, path)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def version_tuple(value):
    match = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', str(value))
    if not match:
        raise ValueError('The release has an unsupported version number.')
    return tuple(int(part) for part in match.groups())


def check_latest(current=VERSION, opener=None):
    request = urllib.request.Request(API_URL, headers={
        'Accept': 'application/vnd.github+json',
        'User-Agent': 'MultiCameraRender/' + VERSION,
        'X-GitHub-Api-Version': '2022-11-28'})
    try:
        with (opener or urllib.request.urlopen)(request, timeout=10) as response:
            payload = response.read(1024 * 1024 + 1)
        if len(payload) > 1024 * 1024:
            raise ValueError('The update response was too large.')
        data = json.loads(payload)
        if not isinstance(data, dict) or data.get('draft') or data.get('prerelease'):
            raise ValueError('No published stable release was returned.')
        tag = data['tag_name']
        newer = version_tuple(tag) > version_tuple(current)
        # Build the destination from our fixed repository and validated tag.
        url = REPOSITORY + '/releases/tag/' + tag
        return {'state': 'update' if newer else 'current', 'current': current,
                'latest': tag.lstrip('v'), 'url': url}
    except urllib.error.HTTPError as error:
        if error.code in (403, 429):
            reason = 'GitHub temporarily refused the check (possibly a rate limit). Try again later.'
        elif error.code == 404:
            reason = 'GitHub did not return a published release. Try again later.'
        else:
            reason = 'GitHub returned HTTP {0}. Try again later.'.format(error.code)
        return {'state': 'error', 'error': reason}
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {'state': 'error', 'error': 'Could not check for updates. Check your connection and try again. ' + str(error)}


class UpdateTask:
    def __init__(self, current=VERSION):
        self.results = queue.Queue(maxsize=1)
        def run():
            try:
                result = check_latest(current)
            except Exception:
                result = {'state': 'error', 'error': 'Could not check for updates. Try again later.'}
            self.results.put(result)
        self.thread = threading.Thread(target=run, name='smcr-update-check', daemon=True)
        self.thread.start()

    def poll(self):
        try:
            return self.results.get_nowait()
        except queue.Empty:
            return None
