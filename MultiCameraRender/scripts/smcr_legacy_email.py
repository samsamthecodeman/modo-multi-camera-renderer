"""Python 2 bridge: modern helper owns SMTP/TLS and encrypted credentials."""
import io
import json
import os
import subprocess
import uuid
from smcr_compat import text, replace


def data_directory():
    return os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'MultiCameraRender')


def load_settings():
    settings = {'enabled': False, 'on_complete': True, 'on_error': True}
    path = os.path.join(data_directory(), 'email.json')
    if os.path.exists(path):
        with io.open(path, encoding='utf-8') as stream:
            settings.update(json.load(stream))
    return settings


def password_from_settings(settings):
    # No credentials are decrypted by the legacy interpreter.
    return ''


def validate_settings(settings, password):
    if settings.get('username') and not settings.get('password_encrypted'):
        raise ValueError('Open Email Settings and remember the password for this Windows account before native rendering.')
    return settings


def notification_needed(settings, status, mode='render'):
    return (mode == 'render' and bool(status.get('exited', True)) and settings.get('enabled', False)
            and ((status.get('state') == 'complete' and settings.get('on_complete', True))
                 or (status.get('state') == 'failed' and settings.get('on_error', True))))


def safe_error(error, password):
    return text(error).replace(password, '[redacted]') if password else text(error)


class EmailTask(object):
    def __init__(self, settings, password, context, status):
        directory = os.path.join(data_directory(), 'notifications')
        if not os.path.isdir(directory):
            os.makedirs(directory)
        self.path = os.path.join(directory, uuid.uuid4().hex + '.json')
        job_path = self.path + '.job'
        payload = {'settings': dict((key, val) for key, val in settings.items() if key != 'password_encrypted'),
                   'context': context, 'status': status, 'result_path': self.path}
        with io.open(job_path, 'w', encoding='utf-8') as stream:
            stream.write(text(json.dumps(payload, ensure_ascii=True)))
        kit = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        candidates = [os.path.join(kit, 'tools', 'Multi-Camera Render.exe'),
                      os.path.join(os.path.dirname(kit), 'dist', 'Multi-Camera Render.exe')]
        executable = next((p for p in candidates if os.path.isfile(p)), None)
        if not executable:
            raise RuntimeError('Install the complete kit to send email notifications.')
        with open(os.devnull, 'wb') as sink:
            self.process = subprocess.Popen([executable, '--notify-native', job_path], stdin=sink, stdout=sink, stderr=sink)

    def poll(self):
        try:
            with io.open(self.path, encoding='utf-8') as stream:
                return json.load(stream)
        except (IOError, ValueError):
            if self.process.poll() is not None:
                return {'state': 'failed', 'error': 'Notification helper exited without a result.'}
            return {'state': 'sending'}
