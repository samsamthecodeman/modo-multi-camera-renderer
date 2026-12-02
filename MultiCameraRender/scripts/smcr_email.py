"""SMTP notifications shared by desktop and native Modo front ends."""
import base64
import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import format_datetime
import os
from pathlib import Path
import json
import smtplib
import ssl
import threading
import uuid


DEFAULTS = {'enabled': False, 'on_complete': True, 'on_error': True,
            'host': '', 'port': 587, 'security': 'STARTTLS', 'username': '',
            'sender': '', 'recipient': '', 'remember_password': False}


def settings_with_defaults(settings=None):
    return dict(DEFAULTS, **{key: value for key, value in (settings or {}).items()
                            if key in DEFAULTS or key == 'password_encrypted'})


def _address(value, label):
    value = str(value).strip()
    if not value or any(c in value for c in '\r\n\x00'):
        raise ValueError(label + ' must contain one email address.')
    try:
        address = Address(addr_spec=value)
        if not address.username or not address.domain or not value.isascii():
            raise ValueError()
    except (ValueError, IndexError):
        raise ValueError(label + ' must contain one address, such as name@example.com.')
    return value


def validate_settings(settings, password=None):
    result = settings_with_defaults(settings)
    result['host'] = str(result['host']).strip()
    if not result['host'] or any(c.isspace() or c in '/\\\x00' for c in result['host']):
        raise ValueError('Enter an SMTP host name without a URL or spaces.')
    try:
        result['port'] = int(result['port'])
    except (ValueError, TypeError):
        raise ValueError('SMTP port must be a whole number from 1 to 65535.')
    if not 1 <= result['port'] <= 65535:
        raise ValueError('SMTP port must be from 1 to 65535.')
    if result['security'] not in ('STARTTLS', 'SSL/TLS'):
        raise ValueError('Choose STARTTLS or SSL/TLS.')
    result['sender'] = _address(result['sender'], 'From')
    result['recipient'] = _address(result['recipient'], 'Recipient')
    result['username'] = str(result['username']).strip()
    if password is not None:
        if result['username'] and not password:
            raise ValueError('Enter the SMTP password, or clear the username for a server that does not require authentication.')
        if password and not result['username']:
            raise ValueError('Enter the SMTP username for this password.')
    return result


class _Blob(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]


def _windows_protect(data, decrypt=False):
    if os.name != 'nt':
        raise ValueError('Remembering email passwords is supported only on Windows.')
    buffer = ctypes.create_string_buffer(data)
    source = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = _Blob()
    crypt32 = ctypes.WinDLL('crypt32', use_last_error=True)
    function = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    function.argtypes = [ctypes.POINTER(_Blob), ctypes.c_void_p, ctypes.c_void_p,
                         ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob)]
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise OSError('Windows could not ' + ('decrypt' if decrypt else 'encrypt') + ' the saved email password. Re-enter it in Email Settings.')
    free = ctypes.WinDLL('kernel32').LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        free(target.data)


def password_from_settings(settings):
    encrypted = settings.get('password_encrypted')
    return _windows_protect(base64.b64decode(encrypted), decrypt=True).decode('utf-8') if encrypted else ''


def settings_for_storage(settings, password):
    result = settings_with_defaults(settings)
    result.pop('password_encrypted', None)
    if result['remember_password'] and password:
        result['password_encrypted'] = base64.b64encode(_windows_protect(password.encode('utf-8'))).decode('ascii')
    return result


def notification_needed(settings, status, mode='render'):
    return (mode == 'render' and bool(status.get('exited', True)) and settings.get('enabled', False)
            and ((status.get('state') == 'complete' and settings.get('on_complete', True))
                 or (status.get('state') == 'failed' and settings.get('on_error', True))))


def make_message(settings, context, status=None):
    message = EmailMessage()
    message['From'] = settings['sender']
    message['To'] = settings['recipient']
    message['Date'] = format_datetime(datetime.now(timezone.utc))
    if status is None:
        message['Subject'] = 'Multi-Camera Render: test email'
        body = 'Email notifications are configured successfully.\n'
    else:
        completed = status.get('state') == 'complete'
        scene = str(context.get('scene', 'Unknown scene'))
        message['Subject'] = 'Render {0}: {1}'.format('complete' if completed else 'failed', Path(scene).name)
        cameras = context.get('cameras', [])
        body = '\n'.join([
            'Multi-Camera Render: ' + ('completed successfully' if completed else 'render error'),
            '', 'Scene: ' + scene,
            'Frames: {0} to {1}, step {2}'.format(context.get('first', '?'), context.get('last', '?'), context.get('step', '?')),
            'Cameras: ' + ', '.join(str(c.get('name', c.get('id', '?'))) for c in cameras),
            'Completed camera frames: {0} / {1}'.format(status.get('completed', '?'), status.get('total', '?')),
            'Elapsed: ' + str(context.get('elapsed', 'Unknown')),
            'Output: ' + str(status.get('batch_dir') or context.get('output', 'Unknown')),
        ])
        if not completed:
            body += '\n\nError:\n' + str(status.get('error', 'Modo exited without a successful result.'))[:4000]
        body += '\n\nSent by Multi-Camera Render. No images or log files are attached.\n'
    message.set_content(body)
    return message


def send_email(settings, password, context=None, status=None):
    settings = validate_settings(settings, password)
    message = make_message(settings, context or {}, status)
    tls = ssl.create_default_context()
    if settings['security'] == 'SSL/TLS':
        connection = smtplib.SMTP_SSL(settings['host'], settings['port'], timeout=15, context=tls)
    else:
        connection = smtplib.SMTP(settings['host'], settings['port'], timeout=15)
    with connection as server:
        server.ehlo()
        if settings['security'] == 'STARTTLS':
            server.starttls(context=tls)
            server.ehlo()
        if settings['username']:
            server.login(settings['username'], password)
        refused = server.send_message(message, from_addr=settings['sender'], to_addrs=[settings['recipient']])
        if refused:
            raise RuntimeError('The mail server refused the recipient.')


def safe_error(error, password):
    text = str(error)
    return text.replace(password, '[redacted]') if password else text


def data_directory():
    return Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'MultiCameraRender'


def load_settings():
    path = data_directory() / 'email.json'
    if not path.exists():
        return settings_with_defaults()
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError('Expected email settings object.')
        return settings_with_defaults(data)
    except (OSError, ValueError) as error:
        raise ValueError('Cannot read Email Settings. Open Email Settings and save them again.') from error


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2), encoding='utf-8')
    os.replace(temporary, path)


def save_settings(settings, password):
    result = settings_for_storage(settings, password)
    _write_json(data_directory() / 'email.json', result)
    return result


class EmailTask:
    def __init__(self, settings, password, context=None, status=None):
        # Validate before starting a thread; errors never need to expose credentials.
        self.settings = validate_settings(dict(settings), password)
        self.path = data_directory() / 'notifications' / (uuid.uuid4().hex + '.json')
        initial = {'state': 'sending', 'kind': 'test' if status is None else 'render',
                   'recipient': self.settings['recipient'],
                   'started': datetime.now(timezone.utc).isoformat()}
        _write_json(self.path, initial)

        def deliver():
            result = dict(initial)
            try:
                send_email(self.settings, password, context, status)
                result.update(state='sent', finished=datetime.now(timezone.utc).isoformat())
            except Exception as error:
                result.update(state='failed', error=safe_error(error, password),
                              finished=datetime.now(timezone.utc).isoformat())
            try:
                _write_json(self.path, result)
            except OSError:
                # Keep an in-memory result so the UI can still show delivery errors.
                pass
            self.result = result

        self.result = initial
        self.thread = threading.Thread(target=deliver, name='RenderEmail', daemon=False)
        self.thread.start()

    def poll(self):
        return dict(self.result)
