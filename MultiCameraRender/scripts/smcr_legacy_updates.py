"""Python 2 bridge for update preferences; network checks run in the helper."""
import io
import json
import os
from smcr_version import VERSION


def startup_enabled():
    path = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'MultiCameraRender', 'updates.json')
    try:
        with io.open(path, encoding='utf-8') as stream:
            data = json.load(stream)
        return isinstance(data, dict) and data.get('check_on_startup') is True
    except (IOError, ValueError):
        return False
